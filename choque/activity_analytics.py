"""Read-only projections of canonical shifts; never manufacture timed adjustments."""

from bisect import bisect_right
from collections import defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from .database import Database
from .errors import ValidationError
from .shift_validation import countable_shift_clause

DAY_MS = 86_400_000
MAX_RECORDS = 50_000
MAX_BUCKETS = 400
PRESETS = {"24h": 1, "7d": 7, "30d": 30, "90d": 90, "180d": 180, "365d": 365}
HOUR_MS = 3_600_000
SESSION_BANDS = (
    ("under_1h", "<1h", 0, HOUR_MS),
    ("1_2h", "1–2h", HOUR_MS, 2 * HOUR_MS),
    ("2_4h", "2–4h", 2 * HOUR_MS, 4 * HOUR_MS),
    ("4_6h", "4–6h", 4 * HOUR_MS, 6 * HOUR_MS),
    ("6_8h", "6–8h", 6 * HOUR_MS, 8 * HOUR_MS),
    ("over_8h", "8h+", 8 * HOUR_MS, None),
)


def boundaries(start: int, end: int, zone: ZoneInfo, grain: str) -> list[int]:
    result = [start]
    while result[-1] < end:
        local = datetime.fromtimestamp(result[-1] / 1000, zone)
        if grain == "hour":
            # Advance on the UTC timeline: both repeated DST hours remain distinct.
            # Align only the initial edge, then use elapsed hours. Re-aligning
            # every bucket can stall in Lord Howe's repeated half-hour.
            aligned = int(local.replace(minute=0, second=0, microsecond=0).timestamp() * 1000)
            next_at = aligned + 3_600_000 if len(result) == 1 else result[-1] + 3_600_000
            if next_at <= result[-1]:
                next_at = result[-1] + 3_600_000
        else:
            midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
            if grain == "day":
                following = midnight + timedelta(days=1)
            elif grain == "week":
                following = midnight + timedelta(days=7 - midnight.weekday())
            else:
                following = midnight.replace(
                    day=1, year=local.year + (local.month == 12), month=local.month % 12 + 1
                )
            next_at = int(following.timestamp() * 1000)
        result.append(min(end, next_at))
        if len(result) > MAX_BUCKETS + 1:
            raise ValidationError(
                "O recorte excede 400 pontos. Use dia, semana ou mês, ou reduza o período."
            )
    return result


def summarize(rows, start: int, end: int) -> dict[str, int]:
    totals: dict[int, int] = defaultdict(int)
    members, sessions = set(), set()
    segment_ms = adjustment_ms = 0
    for row in rows:
        if row["kind"] == "segment":
            overlap = max(0, min(end, row["end_at"]) - max(start, row["start_at"]))
            if overlap:
                members.add(row["member_id"])
                sessions.add(row["shift_id"])
                segment_ms += overlap
                totals[row["member_id"]] += overlap
        elif start <= row["start_at"] < end:
            adjustment_ms += row["delta_ms"]
            totals[row["member_id"]] += row["delta_ms"]
    return {
        "segment_ms": segment_ms,
        "adjustment_ms": adjustment_ms,
        "total_ms": sum(max(0, value) for value in totals.values()),
        "member_count": len(members),
        "session_count": len(sessions),
    }


def session_statistics(rows, start: int, end: int) -> dict[str, object]:
    """Summarize valid session durations without counting pauses as service."""
    durations: dict[int, int] = defaultdict(int)
    for row in rows:
        if row["kind"] != "segment":
            continue
        overlap = max(0, min(end, row["end_at"]) - max(start, row["start_at"]))
        if overlap:
            durations[row["shift_id"]] += overlap
    values = sorted(duration for duration in durations.values() if duration > 0)
    count = len(values)
    if not count:
        median = average = longest = 0
    else:
        average = round(sum(values) / count)
        middle = count // 2
        median = values[middle] if count % 2 else round((values[middle - 1] + values[middle]) / 2)
        longest = values[-1]
    distribution = [
        {"key": key, "label": label, "count": sum(lower <= value < upper if upper else lower <= value for value in values)}
        for key, label, lower, upper in SESSION_BANDS
    ]
    return {
        "count": count,
        "average_ms": average,
        "median_ms": median,
        "max_ms": longest,
        "distribution": distribution,
    }


async def activity_analytics(
    database: Database,
    guild_id: int,
    *,
    now: int,
    timezone: str,
    period: str,
    granularity: str,
    start: str | None,
    end: str | None,
) -> dict[str, object]:
    if period not in {*PRESETS, "all", "custom"} or granularity not in {
        "hour",
        "day",
        "week",
        "month",
    }:
        raise ValidationError("Período ou granularidade inválidos.")
    zone = ZoneInfo(timezone)
    end_at = now
    if period == "custom":
        try:
            first, last = date.fromisoformat(start or ""), date.fromisoformat(end or "")
            if first > last:
                raise ValueError
            start_at = int(datetime.combine(first, datetime.min.time(), zone).timestamp() * 1000)
            end_at = min(
                now,
                int(
                    datetime.combine(
                        last + timedelta(days=1), datetime.min.time(), zone
                    ).timestamp()
                    * 1000
                ),
            )
        except (ValueError, OverflowError) as exc:
            raise ValidationError(
                "Informe datas válidas e ordenadas para o período personalizado."
            ) from exc
    elif period == "all":
        first = await database.fetchone(
            "SELECT MIN(started_at) AS first FROM shifts WHERE guild_id=?", (guild_id,)
        )
        start_at = int(first["first"]) if first and first["first"] is not None else now - DAY_MS
    else:
        start_at = now - PRESETS[period] * DAY_MS
    if start_at < 0 or start_at >= end_at or end_at - start_at > 3660 * DAY_MS:
        raise ValidationError(
            "Escolha um período passado de até 10 anos, com início anterior ao fim."
        )
    edges = boundaries(start_at, end_at, zone, granularity)
    previous_start = max(0, start_at - (end_at - start_at))
    query_start = start_at if period == "all" else previous_start
    countable = countable_shift_clause()
    # A single SQLite statement reads the current and prior windows consistently.
    # Private identities/reasons remain inside the service; only aggregates leave it.
    rows = await database.fetchall(
        f"""
        SELECT 'segment' AS kind, s.member_id, s.id AS shift_id,
               ss.started_at AS start_at, MIN(COALESCE(ss.ended_at, ?), ?) AS end_at,
               0 AS delta_ms
        FROM shift_segments ss JOIN shifts s ON s.id=ss.shift_id AND s.guild_id=ss.guild_id
        WHERE s.guild_id=? AND ss.started_at<? AND COALESCE(ss.ended_at, ?)>?
          AND {countable}
        UNION ALL
        SELECT 'adjustment', s.member_id, s.id, s.started_at, s.started_at, a.delta_ms
        FROM shift_adjustments a JOIN shifts s ON s.id=a.shift_id AND s.guild_id=a.guild_id
        WHERE s.guild_id=? AND s.started_at>=? AND s.started_at<? AND {countable}
        LIMIT ?
        """,
        (
            now,
            now,
            guild_id,
            end_at,
            now,
            query_start,
            now,
            guild_id,
            query_start,
            end_at,
            now,
            MAX_RECORDS + 1,
        ),
    )
    if len(rows) > MAX_RECORDS:
        raise ValidationError(
            "Mais de 50.000 registros no recorte com comparação. Reduza o período; os dados não foram truncados."
        )
    periods = [
        {"start_at": left, "end_at": right, "segment_ms": 0, "member_count": 0, "session_count": 0}
        for left, right in zip(edges, edges[1:], strict=False)
    ]
    member_sets, session_sets = [set() for _ in periods], [set() for _ in periods]
    for row in rows:
        if row["kind"] != "segment":
            continue
        index = max(0, bisect_right(edges, row["start_at"]) - 1)
        while index < len(periods) and edges[index] < row["end_at"]:
            overlap = max(
                0, min(edges[index + 1], row["end_at"]) - max(edges[index], row["start_at"])
            )
            if overlap:
                periods[index]["segment_ms"] += overlap
                member_sets[index].add(row["member_id"])
                session_sets[index].add(row["shift_id"])
            index += 1
    for index, bucket in enumerate(periods):
        bucket["member_count"] = len(member_sets[index])
        bucket["session_count"] = len(session_sets[index])
    summary = summarize(rows, start_at, end_at)
    session_stats = session_statistics(rows, start_at, end_at)
    previous = summarize(rows, previous_start, start_at)
    delta = summary["total_ms"] - previous["total_ms"]
    return {
        "generated_at": now,
        "timezone": timezone,
        "origin": "canonical.shift_segments",
        "period": period,
        "granularity": granularity,
        "start_at": start_at,
        "end_at": end_at,
        "has_records": any(
            (r["kind"] == "segment" and r["end_at"] > start_at and r["start_at"] < end_at)
            or (r["kind"] == "adjustment" and start_at <= r["start_at"] < end_at)
            for r in rows
        ),
        "summary": summary,
        "session_stats": session_stats,
        "periods": periods,
        "comparison": None
        if period == "all"
        else {
            "start_at": previous_start,
            "end_at": start_at,
            "previous": previous,
            "delta_ms": delta,
            "change_percent": round(delta / previous["total_ms"] * 100, 2)
            if previous["total_ms"]
            else None,
        },
        "coverage": "stored_records_only",
    }
