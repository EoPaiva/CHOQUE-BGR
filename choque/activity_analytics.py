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
MAX_HEATMAP_DAYS = 31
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
COHORT_5H_MS = 5 * HOUR_MS
COHORT_10H_MS = 10 * HOUR_MS
COHORT_CONTINUATION_MS = 30 * DAY_MS
FORM_ANALYSIS_SLA_MS = 7 * DAY_MS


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


def temporal_heatmap(rows, start: int, end: int, zone: ZoneInfo) -> dict[str, object]:
    """Aggregate valid service intervals into local calendar day × hour cells.

    The projection deliberately uses only validated segments.  Member and session
    identifiers are kept in-memory to produce counts and never leave this service.
    Long/all-time queries are bounded to the trailing month so the response remains
    safe to render; the truncation is explicit in the contract.
    """
    heatmap_start = max(start, end - MAX_HEATMAP_DAYS * DAY_MS)
    cells: dict[tuple[str, int], dict[str, object]] = {}
    for row in rows:
        if row["kind"] != "segment":
            continue
        cursor = max(heatmap_start, int(row["start_at"]))
        segment_end = min(end, int(row["end_at"]))
        while cursor < segment_end:
            local = datetime.fromtimestamp(cursor / 1000, zone)
            local_hour = local.replace(minute=0, second=0, microsecond=0)
            next_at = int((local_hour + timedelta(hours=1)).timestamp() * 1000)
            if next_at <= cursor:
                next_at = cursor + HOUR_MS
            piece_end = min(segment_end, next_at)
            key = (local.date().isoformat(), local.hour)
            cell = cells.setdefault(
                key,
                {"value_ms": 0, "member_ids": set(), "session_ids": set()},
            )
            cell["value_ms"] = int(cell["value_ms"]) + piece_end - cursor
            cell["member_ids"].add(row["member_id"])
            cell["session_ids"].add(row["shift_id"])
            cursor = piece_end

    first_date = datetime.fromtimestamp(heatmap_start / 1000, zone).date()
    last_date = datetime.fromtimestamp(max(heatmap_start, end - 1) / 1000, zone).date()
    dates = []
    current = first_date
    while current <= last_date:
        dates.append(
            {
                "key": current.isoformat(),
                "label": current.strftime("%d/%m"),
                "weekday": current.weekday(),
            }
        )
        current += timedelta(days=1)
    serialized = [
        {
            "date": date_key,
            "hour": hour,
            "value_ms": int(cell["value_ms"]),
            "member_count": len(cell["member_ids"]),
            "session_count": len(cell["session_ids"]),
        }
        for (date_key, hour), cell in sorted(cells.items())
    ]
    return {
        "metric": "valid_segment_ms",
        "unit": "milliseconds",
        "start_at": heatmap_start,
        "end_at": end,
        "truncated": heatmap_start > start,
        "dates": dates,
        "hours": list(range(24)),
        "cells": serialized,
        "max_value_ms": max((cell["value_ms"] for cell in serialized), default=0),
    }


def dimension_statistics(
    rows,
    member_catalog: dict[int, tuple[str, str]],
    start: int,
    end: int,
) -> dict[str, list[dict[str, object]]]:
    """Aggregate valid activity by the member's rank and primary position."""
    buckets: dict[str, dict[str, dict[str, object]]] = {
        "rank": {},
        "position": {},
    }
    for row in rows:
        if row["kind"] != "segment":
            continue
        overlap = max(0, min(end, row["end_at"]) - max(start, row["start_at"]))
        if not overlap:
            continue
        rank_name, position_name = member_catalog.get(
            int(row["member_id"]), ("Sem patente", "Sem setor")
        )
        for dimension, label in (("rank", rank_name), ("position", position_name)):
            bucket = buckets[dimension].setdefault(
                label,
                {"label": label, "segment_ms": 0, "member_ids": set(), "session_ids": set()},
            )
            bucket["segment_ms"] += overlap
            bucket["member_ids"].add(int(row["member_id"]))
            bucket["session_ids"].add(int(row["shift_id"]))

    result: dict[str, list[dict[str, object]]] = {}
    for dimension, values in buckets.items():
        ordered = sorted(
            values.values(),
            key=lambda item: (-int(item["segment_ms"]), str(item["label"])),
        )[:50]
        result[dimension] = [
            {
                "label": str(item["label"]),
                "segment_ms": int(item["segment_ms"]),
                "member_count": len(item["member_ids"]),
                "session_count": len(item["session_ids"]),
            }
            for item in ordered
        ]
    return result


async def activity_dimension_statistics(
    database: Database,
    guild_id: int,
    rows,
    start: int,
    end: int,
) -> dict[str, list[dict[str, object]]]:
    member_ids = sorted({int(row["member_id"]) for row in rows if row["kind"] == "segment"})
    if not member_ids:
        return {"rank": [], "position": []}
    placeholders = ",".join("?" for _ in member_ids)
    catalog_rows = await database.fetchall(
        f"""
        SELECT m.id AS member_id,
               COALESCE(r.name, 'Sem patente') AS rank_name,
               COALESCE(fp.name, 'Sem setor') AS position_name
        FROM members m
        LEFT JOIN ranks r ON r.id=m.rank_id AND r.guild_id=m.guild_id
        LEFT JOIN functional_positions fp
          ON fp.id=m.primary_position_id AND fp.guild_id=m.guild_id
        WHERE m.guild_id=? AND m.id IN ({placeholders})
        """,
        (guild_id, *member_ids),
    )
    catalog = {
        int(row["member_id"]): (str(row["rank_name"]), str(row["position_name"]))
        for row in catalog_rows
    }
    return dimension_statistics(rows, catalog, start, end)


def summarize_new_members(members, segments, now: int) -> dict[str, object]:
    """Build the factual registration-to-activity funnel for one cohort."""
    durations: dict[int, int] = defaultdict(int)
    continued: set[int] = set()
    joined_at = {int(row["member_id"]): int(row["joined_at"]) for row in members}
    for row in segments:
        member_id = int(row["member_id"])
        joined = joined_at.get(member_id)
        if joined is None:
            continue
        started = int(row["start_at"])
        ended = int(row["end_at"])
        overlap = max(0, min(now, ended) - max(joined, started))
        if overlap:
            durations[member_id] += overlap
        threshold = joined + COHORT_CONTINUATION_MS
        if max(threshold, started) < min(now, ended):
            continued.add(member_id)
    values = [durations.get(member_id, 0) for member_id in joined_at]
    eligible = {member_id for member_id, joined in joined_at.items() if joined + COHORT_CONTINUATION_MS <= now}
    return {
        "registered": len(joined_at),
        "started_service": sum(value > 0 for value in values),
        "reached_5h": sum(value >= COHORT_5H_MS for value in values),
        "reached_10h": sum(value >= COHORT_10H_MS for value in values),
        "eligible_after_30d": len(eligible),
        "active_after_30d": len(continued & eligible),
    }


def retention_periods(edges: list[int], active_sets: list[set[int]]) -> list[dict[str, object]]:
    """Compare each activity cohort with the immediately following period."""
    periods = []
    for index, (left, right) in enumerate(zip(edges, edges[1:], strict=False)):
        current = active_sets[index]
        following = active_sets[index + 1] if index + 1 < len(active_sets) else None
        retained = None if following is None else len(current & following)
        periods.append(
            {
                "start_at": left,
                "end_at": right,
                "active_count": len(current),
                "next_active_count": None if following is None else len(following),
                "retained_count": retained,
                "retention_percent": round(retained / len(current) * 100, 2)
                if retained is not None and current
                else None,
            }
        )
    return periods


def record_statistics(rows, start: int, end: int, zone: ZoneInfo) -> dict[str, object]:
    """Calculate bounded factual records from the selected valid segments."""
    daily_hours: dict[int, int] = defaultdict(int)
    weekly_hours: dict[int, int] = defaultdict(int)
    daily_members: dict[int, set[int]] = defaultdict(set)
    daily_sessions: dict[int, set[int]] = defaultdict(set)
    events: list[tuple[int, int, int]] = []
    for row in rows:
        if row["kind"] != "segment":
            continue
        left = max(start, int(row["start_at"]))
        right = min(end, int(row["end_at"]))
        if left >= right:
            continue
        day_edges = boundaries(left, right, zone, "day")
        week_edges = boundaries(left, right, zone, "week")
        for edge_left, edge_right in zip(day_edges, day_edges[1:], strict=False):
            overlap = max(0, min(edge_right, right) - max(edge_left, left))
            if overlap:
                daily_hours[edge_left] += overlap
                daily_members[edge_left].add(int(row["member_id"]))
                daily_sessions[edge_left].add(int(row["shift_id"]))
        for edge_left, edge_right in zip(week_edges, week_edges[1:], strict=False):
            overlap = max(0, min(edge_right, right) - max(edge_left, left))
            if overlap:
                weekly_hours[edge_left] += overlap
        events.extend(((left, 1, int(row["member_id"])), (right, -1, int(row["member_id"]))))
    active: set[int] = set()
    simultaneous = 0
    for _timestamp, kind, member_id in sorted(events, key=lambda item: (item[0], item[1])):
        if kind < 0:
            active.discard(member_id)
        else:
            active.add(member_id)
            simultaneous = max(simultaneous, len(active))
    active_days = sorted(day for day, total in daily_hours.items() if total > 0)
    streak = longest = 0
    previous = None
    for day in active_days:
        current = datetime.fromtimestamp(day / 1000, zone).date()
        if previous is not None and (current - previous).days == 1:
            streak += 1
        else:
            streak = 1
        longest = max(longest, streak)
        previous = current
    return {
        "max_hours_day_ms": max(daily_hours.values(), default=0),
        "max_simultaneous_members": simultaneous,
        "max_weekly_activity_ms": max(weekly_hours.values(), default=0),
        "max_active_members_day": max((len(value) for value in daily_members.values()), default=0),
        "max_sessions_day": max((len(value) for value in daily_sessions.values()), default=0),
        "longest_active_day_streak": longest,
    }


def anomaly_statistics(
    summary: dict[str, int], previous: dict[str, int],
    sessions: dict[str, object], previous_sessions: dict[str, object],
) -> list[dict[str, object]]:
    """Return conservative, informational signals with an explicit comparison base."""
    anomalies: list[dict[str, object]] = []
    previous_total = int(previous["total_ms"])
    current_total = int(summary["total_ms"])
    if previous_total and current_total <= previous_total * 0.66:
        anomalies.append({
            "code": "activity_below_expected",
            "message": "Atividade ajustada está pelo menos 34% abaixo da janela anterior.",
            "informational": True,
        })
    current_long = int(sessions["distribution"][-1]["count"])
    previous_long = int(previous_sessions["distribution"][-1]["count"])
    if current_long >= 3 and current_long > previous_long and current_long >= max(3, previous_long * 1.5):
        anomalies.append({
            "code": "long_sessions_increased",
            "message": "Sessões acima de 8h aumentaram significativamente na comparação.",
            "informational": True,
        })
    return anomalies


def pulse_statistics(rows, now: int, zone: ZoneInfo) -> dict[str, object]:
    """Produce a factual current pulse from rows already bounded by the query."""
    current_members = {
        int(row["member_id"])
        for row in rows
        if row["kind"] == "segment" and int(row["start_at"]) <= now < int(row["end_at"])
    }
    local = datetime.fromtimestamp(now / 1000, zone)
    day_start = int(local.replace(hour=0, minute=0, second=0, microsecond=0).timestamp() * 1000)
    today = summarize(rows, day_start, now)
    return {
        "active_now": len(current_members),
        "today_total_ms": today["total_ms"],
        "today_segment_ms": today["segment_ms"],
        "as_of": now,
        "basis": "canonical.valid_segments",
    }


async def retention_analytics(
    database: Database,
    guild_id: int,
    *,
    start: int,
    end: int,
    now: int,
    zone: ZoneInfo,
) -> dict[str, object]:
    """Measure month-to-month return using the explicit valid-segment criterion."""
    period_edges = boundaries(start, end, zone, "month")
    last_start = period_edges[-2]
    local = datetime.fromtimestamp(last_start / 1000, zone)
    following = local.replace(
        day=1, hour=0, minute=0, second=0, microsecond=0,
        year=local.year + (local.month == 12), month=local.month % 12 + 1,
    )
    next_edge = int(following.timestamp() * 1000)
    query_edges = period_edges + [next_edge] if next_edge > period_edges[-1] else period_edges
    query_end = min(now, next_edge)
    active_sets = [set() for _ in query_edges[:-1]]
    if query_end > start:
        countable = countable_shift_clause()
        rows = await database.fetchall(
            f"""
            SELECT s.member_id, ss.started_at AS start_at,
                   MIN(COALESCE(ss.ended_at, ?), ?) AS end_at
            FROM shift_segments ss
            JOIN shifts s ON s.id=ss.shift_id AND s.guild_id=ss.guild_id
            WHERE s.guild_id=? AND ss.started_at<? AND COALESCE(ss.ended_at, ?)>?
              AND {countable}
            ORDER BY ss.started_at, ss.id
            LIMIT ?
            """,
            (now, query_end, guild_id, query_end, now, start, now, MAX_RECORDS + 1),
        )
        if len(rows) > MAX_RECORDS:
            raise ValidationError(
                "Mais de 50.000 segmentos no recorte de retenção. Reduza o período; os dados não foram truncados."
            )
        for row in rows:
            index = max(0, bisect_right(query_edges, row["start_at"]) - 1)
            while index < len(active_sets) and query_edges[index] < row["end_at"]:
                overlap = max(
                    0,
                    min(query_edges[index + 1], row["end_at"])
                    - max(query_edges[index], row["start_at"]),
                )
                if overlap:
                    active_sets[index].add(int(row["member_id"]))
                index += 1
    return {
        "grain": "month",
        "criterion": "at_least_one_valid_segment",
        "periods": retention_periods(period_edges, active_sets),
    }


async def administrative_activity(
    database: Database, guild_id: int, *, start: int, end: int
) -> dict[str, object]:
    """Expose audit delivery health without leaking actors, reasons or payloads."""
    summary = await database.fetchone(
        """
        SELECT COUNT(*) AS total,
               SUM(delivery_status='DELIVERED') AS delivered,
               SUM(delivery_status='PENDING') AS pending,
               SUM(delivery_status='FAILED') AS failed
        FROM audit_logs
        WHERE guild_id=? AND created_at>=? AND created_at<?
        """,
        (guild_id, start, end),
    )
    actions = await database.fetchall(
        """
        SELECT action, COUNT(*) AS count
        FROM audit_logs
        WHERE guild_id=? AND created_at>=? AND created_at<?
        GROUP BY action ORDER BY count DESC, action LIMIT 20
        """,
        (guild_id, start, end),
    )
    return {
        "total": int(summary["total"] or 0),
        "delivered": int(summary["delivered"] or 0),
        "pending": int(summary["pending"] or 0),
        "failed": int(summary["failed"] or 0),
        "actions": [{"action": str(row["action"]), "count": int(row["count"])} for row in actions],
    }


async def tag_activity_analytics(
    database: Database, guild_id: int, *, start: int, end: int
) -> dict[str, object]:
    """Rank tag setters from immutable tag events, without exposing targets."""
    rows = await database.fetchall(
        """
        SELECT actor_id, COUNT(*) AS count
        FROM tag_request_events
        WHERE guild_id=? AND occurred_at>=? AND occurred_at<?
          AND event_type='TAG_SET_PERFORMED' AND actor_id IS NOT NULL
        GROUP BY actor_id ORDER BY count DESC, actor_id LIMIT 20
        """,
        (guild_id, start, end),
    )
    total = sum(int(row["count"]) for row in rows)
    return {
        "total": total,
        "responsibles": [
            {"responsible_id": str(row["actor_id"]), "count": int(row["count"])}
            for row in rows
        ],
    }


async def form_processing_analytics(
    database: Database, guild_id: int, *, start: int, end: int, now: int
) -> dict[str, object]:
    """Aggregate decided recruitment forms and review latency without candidate data."""
    rows = await database.fetchall(
        """
        SELECT decided_by, status, submitted_at, decided_at
        FROM recruitment_applications
        WHERE guild_id=? AND decided_at>=? AND decided_at<?
          AND decided_by IS NOT NULL AND submitted_at IS NOT NULL
        ORDER BY decided_at, id LIMIT ?
        """,
        (guild_id, start, end, MAX_RECORDS + 1),
    )
    if len(rows) > MAX_RECORDS:
        raise ValidationError(
            "Mais de 50.000 formulários decididos no recorte. Reduza o período; os dados não foram truncados."
        )
    by_responsible: dict[int, list] = defaultdict(list)
    durations = []
    for row in rows:
        duration = max(0, int(row["decided_at"]) - int(row["submitted_at"]))
        durations.append(duration)
        by_responsible[int(row["decided_by"])].append((str(row["status"]), duration))
    processors = []
    for responsible_id, items in by_responsible.items():
        values = sorted(duration for _status, duration in items)
        count = len(items)
        middle = count // 2
        median_ms = values[middle] if count % 2 else round((values[middle - 1] + values[middle]) / 2)
        accepted = sum(status == "APPROVED" for status, _duration in items)
        rejected = sum(status == "REJECTED" for status, _duration in items)
        processors.append({
            "responsible_id": str(responsible_id),
            "processed": count,
            "accepted": accepted,
            "rejected": rejected,
            "approval_rate_percent": round(accepted / count * 100, 2) if count >= 5 else None,
            "average_ms": round(sum(values) / count),
            "median_ms": median_ms,
        })
    processors.sort(key=lambda item: (-int(item["processed"]), str(item["responsible_id"])))
    sorted_durations = sorted(durations)
    duration_count = len(sorted_durations)
    duration_middle = duration_count // 2
    median = (
        sorted_durations[duration_middle]
        if duration_count % 2
        else round((sorted_durations[duration_middle - 1] + sorted_durations[duration_middle]) / 2)
    ) if duration_count else 0
    pending = await database.fetchone(
        """
        SELECT MIN(submitted_at) AS oldest,
               SUM(submitted_at<=?) AS above_sla
        FROM recruitment_applications
        WHERE guild_id=? AND submitted_at>=? AND submitted_at<?
          AND status IN ('SUBMITTED','UNDER_REVIEW','INTERVIEW_PENDING',
                         'INTERVIEW_SCHEDULED','INTERVIEW_COMPLETED','FINAL_REVIEW')
        """,
        (now - FORM_ANALYSIS_SLA_MS, guild_id, start, end),
    )
    top_three = sum(int(item["processed"]) for item in processors[:3])
    return {
        "total": duration_count,
        "processors": processors[:20],
        "average_ms": round(sum(sorted_durations) / duration_count) if duration_count else 0,
        "median_ms": median,
        "fastest_ms": sorted_durations[0] if sorted_durations else 0,
        "oldest_pending_ms": max(0, now - int(pending["oldest"])) if pending and pending["oldest"] else None,
        "above_sla": int(pending["above_sla"] or 0) if pending else 0,
        "sla_ms": FORM_ANALYSIS_SLA_MS,
        "top_three_share_percent": round(top_three / duration_count * 100, 2) if duration_count else None,
        "minimum_rate_sample": 5,
    }


async def administrative_profiles(
    database: Database, guild_id: int, *, start: int, end: int
) -> list[dict[str, object]]:
    """Group audited work by responsible and safe operational category."""
    rows = await database.fetchall(
        """
        SELECT actor_id, action
        FROM audit_logs
        WHERE guild_id=? AND created_at>=? AND created_at<? AND actor_id IS NOT NULL
        LIMIT ?
        """,
        (guild_id, start, end, MAX_RECORDS + 1),
    )
    if len(rows) > MAX_RECORDS:
        raise ValidationError("Mais de 50.000 eventos para perfis administrativos. Reduza o período.")
    profiles: dict[int, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for row in rows:
        action = str(row["action"]).upper()
        category = (
            "tags" if "TAG" in action else
            "transferencias" if "TRANSFER" in action else
            "cadastros" if "RECRUIT" in action or "REGISTRATION" in action else
            "cursos" if "TRAIN" in action or "COURSE" in action else
            "advs" if "PUNISH" in action or "ADV" in action else
            "promocoes" if "PROMOT" in action or "DEMOT" in action else
            "outros"
        )
        profiles[int(row["actor_id"])][category] += 1
    result = []
    for actor_id, counts in profiles.items():
        result.append({"responsible_id": str(actor_id), "total": sum(counts.values()), "categories": dict(counts)})
    return sorted(result, key=lambda item: (-int(item["total"]), str(item["responsible_id"])))[:20]


async def new_member_activity(
    database: Database, guild_id: int, *, start: int, end: int, now: int
) -> dict[str, object]:
    """Return a bounded, read-only conversion funnel for members joining in a window."""
    members = await database.fetchall(
        """
        SELECT id AS member_id, joined_at
        FROM members
        WHERE guild_id=? AND joined_at>=? AND joined_at<?
        ORDER BY joined_at, id
        LIMIT ?
        """,
        (guild_id, start, end, MAX_RECORDS + 1),
    )
    if len(members) > MAX_RECORDS:
        raise ValidationError(
            "Mais de 50.000 novos cadastros no recorte. Reduza o período; os dados não foram truncados."
        )
    if not members:
        return {
            "registered": 0,
            "started_service": 0,
            "reached_5h": 0,
            "reached_10h": 0,
            "eligible_after_30d": 0,
            "active_after_30d": 0,
        }
    countable = countable_shift_clause()
    segments = await database.fetchall(
        f"""
        SELECT m.id AS member_id, m.joined_at,
               ss.started_at AS start_at,
               MIN(COALESCE(ss.ended_at, ?), ?) AS end_at
        FROM members m
        JOIN shifts s ON s.member_id=m.id AND s.guild_id=m.guild_id
        JOIN shift_segments ss ON ss.shift_id=s.id
        WHERE m.guild_id=? AND m.joined_at>=? AND m.joined_at<?
          AND ss.started_at<? AND COALESCE(ss.ended_at, ?)>m.joined_at
          AND {countable}
        ORDER BY m.id, ss.started_at, ss.id
        LIMIT ?
        """,
        (now, now, guild_id, start, end, now, now, now, MAX_RECORDS + 1),
    )
    if len(segments) > MAX_RECORDS:
        raise ValidationError(
            "Mais de 50.000 segmentos no funil de novos cadastros. Reduza o período; os dados não foram truncados."
        )
    return summarize_new_members(members, segments, now)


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
    new_members = await new_member_activity(
        database, guild_id, start=start_at, end=end_at, now=now
    )
    retention = await retention_analytics(
        database, guild_id, start=start_at, end=end_at, now=now, zone=zone
    )
    records = record_statistics(rows, start_at, end_at, zone)
    pulse = pulse_statistics(rows, now, zone)
    previous = summarize(rows, previous_start, start_at)
    previous_session_stats = session_statistics(rows, previous_start, start_at)
    anomalies = anomaly_statistics(summary, previous, session_stats, previous_session_stats)
    admin_activity = await administrative_activity(
        database, guild_id, start=start_at, end=end_at
    )
    tags = await tag_activity_analytics(database, guild_id, start=start_at, end=end_at)
    forms = await form_processing_analytics(
        database, guild_id, start=start_at, end=end_at, now=now
    )
    profiles = await administrative_profiles(database, guild_id, start=start_at, end=end_at)
    dimensions = await activity_dimension_statistics(
        database, guild_id, rows, start_at, end_at
    )
    heatmap = temporal_heatmap(rows, start_at, end_at, zone)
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
        "new_member_activity": new_members,
        "retention": retention,
        "records": records,
        "pulse": pulse,
        "anomalies": anomalies,
        "administrative_activity": admin_activity,
        "tag_activity": tags,
        "form_processing": forms,
        "administrative_profiles": profiles,
        "dimensions": dimensions,
        "heatmap": heatmap,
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
