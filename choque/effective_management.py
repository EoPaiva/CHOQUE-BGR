"""Read-only, batched projection for the effective-management Discord panel.

The module deliberately owns no personnel or shift state.  It projects the
canonical members and validated shift ledgers and can therefore be removed
without migrating or rewriting operational data.
"""

from __future__ import annotations

import asyncio
import math
from calendar import monthrange
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from statistics import median
from typing import Literal
from zoneinfo import ZoneInfo

from .database import Database
from .errors import ValidationError
from .settings import SettingsService
from .shift_validation import countable_shift_clause
from .time_utils import utc_now_ms

DAY_MS = 86_400_000
DEFAULT_PAGE_SIZE = 10
MAX_PAGE_SIZE = 25
MAX_SEARCH_RESULTS = 25

ManagementSort = Literal[
    "hours_desc",
    "hours_asc",
    "name_asc",
    "name_desc",
    "recent_desc",
    "inactive_desc",
]

PERIOD_LABELS = {
    "today": "Hoje",
    "yesterday": "Ontem",
    "week": "Esta semana",
    "previous_week": "Semana passada",
    "7d": "Últimos 7 dias",
    "14d": "Últimos 14 dias",
    "30d": "Últimos 30 dias",
    "month": "Este mês",
    "previous_month": "Mês passado",
    "3m": "Últimos 3 meses",
    "6m": "Últimos 6 meses",
    "year": "Este ano",
    "previous_year": "Ano passado",
    "all": "Geral",
    "specific": "Data específica",
    "custom": "Intervalo personalizado",
}


@dataclass(frozen=True, slots=True)
class ActivityWindow:
    key: str
    label: str
    start_ms: int
    end_ms: int


def _local_midnight(value: datetime) -> datetime:
    return value.replace(hour=0, minute=0, second=0, microsecond=0)


def _month_start(value: datetime, months_delta: int = 0) -> datetime:
    absolute_month = value.year * 12 + value.month - 1 + months_delta
    year, month_index = divmod(absolute_month, 12)
    return value.replace(
        year=year,
        month=month_index + 1,
        day=1,
        hour=0,
        minute=0,
        second=0,
        microsecond=0,
    )


def _shift_calendar_months(value: datetime, months_delta: int) -> datetime:
    absolute_month = value.year * 12 + value.month - 1 + months_delta
    year, month_index = divmod(absolute_month, 12)
    month = month_index + 1
    return value.replace(year=year, month=month, day=min(value.day, monthrange(year, month)[1]))


def _parse_local_date(raw: str, field_name: str) -> date:
    try:
        return datetime.strptime(raw.strip(), "%d/%m/%Y").date()
    except (AttributeError, TypeError, ValueError) as exc:
        raise ValidationError(f"{field_name} deve usar o formato DD/MM/AAAA.") from exc


def resolve_activity_period(
    period: str,
    timezone_name: str,
    now_ms: int,
    *,
    start_date: str | None = None,
    end_date: str | None = None,
) -> ActivityWindow:
    """Resolve a supported range to ``[start, end)`` in the configured zone."""

    key = period.strip().lower()
    if key not in PERIOD_LABELS:
        raise ValidationError("Período de atividade inválido.")
    zone = ZoneInfo(timezone_name)
    now = datetime.fromtimestamp(now_ms / 1000, zone)
    midnight = _local_midnight(now)

    if key == "today":
        start, end = midnight, now
    elif key == "yesterday":
        start, end = midnight - timedelta(days=1), midnight
    elif key == "week":
        start, end = midnight - timedelta(days=now.weekday()), now
    elif key == "previous_week":
        end = midnight - timedelta(days=now.weekday())
        start = end - timedelta(days=7)
    elif key in {"7d", "14d", "30d"}:
        days = int(key[:-1])
        start, end = now - timedelta(days=days), now
    elif key == "month":
        start, end = _month_start(now), now
    elif key == "previous_month":
        end = _month_start(now)
        start = _month_start(now, -1)
    elif key in {"3m", "6m"}:
        start, end = _shift_calendar_months(now, -int(key[:-1])), now
    elif key == "year":
        start, end = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0), now
    elif key == "previous_year":
        end = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
        start = end.replace(year=end.year - 1)
    elif key == "all":
        return ActivityWindow(key, PERIOD_LABELS[key], 0, now_ms)
    else:
        if key == "specific":
            parsed_start = _parse_local_date(start_date or "", "A data")
            parsed_end = parsed_start
        else:
            parsed_start = _parse_local_date(start_date or "", "A data inicial")
            parsed_end = _parse_local_date(end_date or "", "A data final")
        if parsed_end < parsed_start:
            raise ValidationError("A data final não pode ser anterior à data inicial.")
        start = datetime.combine(parsed_start, time.min, tzinfo=zone)
        end = datetime.combine(parsed_end + timedelta(days=1), time.min, tzinfo=zone)

    start_ms = int(start.timestamp() * 1000)
    end_ms = int(end.timestamp() * 1000)
    if start_ms >= end_ms:
        raise ValidationError("O intervalo precisa conter algum tempo consultável.")
    return ActivityWindow(key, PERIOD_LABELS[key], start_ms, end_ms)


class EffectiveManagementService:
    """Efficient read model for rankings and member selection.

    Rankings are cached briefly.  Explicit invalidation is cheap and is expected
    after canonical shift/member/rank mutations.  Administrative details are
    intentionally kept out of this public cache.
    """

    def __init__(
        self,
        database: Database,
        settings: SettingsService,
        *,
        clock: Callable[[], int] = utc_now_ms,
        cache_ttl_ms: int = 45_000,
    ) -> None:
        self.database = database
        self.settings = settings
        self.clock = clock
        self.cache_ttl_ms = max(0, cache_ttl_ms)
        self._ranking_cache: dict[
            tuple[int, str, str | None, str | None, str],
            tuple[int, dict[str, object]],
        ] = {}
        self._cache_locks: dict[
            tuple[int, str, str | None, str | None, str], asyncio.Lock
        ] = {}

    def invalidate(self, guild_id: int | None = None) -> None:
        if guild_id is None:
            self._ranking_cache.clear()
            self._cache_locks.clear()
            return
        for key in [candidate for candidate in self._ranking_cache if candidate[0] == guild_id]:
            self._ranking_cache.pop(key, None)
            lock = self._cache_locks.get(key)
            if lock is not None and not lock.locked():
                self._cache_locks.pop(key, None)

    async def _window(
        self,
        guild_id: int,
        period: str,
        *,
        start_date: str | None = None,
        end_date: str | None = None,
        now_ms: int | None = None,
    ) -> ActivityWindow:
        timezone_name = str(await self.settings.get(guild_id, "timezone"))
        return resolve_activity_period(
            period,
            timezone_name,
            self.clock() if now_ms is None else now_ms,
            start_date=start_date,
            end_date=end_date,
        )

    async def _load_entries(
        self,
        guild_id: int,
        window: ActivityWindow,
        now_ms: int,
    ) -> list[dict[str, object]]:
        countable = countable_shift_clause("s", "validation_segment")
        rows = await self.database.fetchall(
            f"""
            WITH point_activity AS (
                SELECT s.member_id,
                       MAX(COALESCE(ss.ended_at, ss.started_at)) AS last_shift_at
                FROM shifts s
                JOIN shift_segments ss ON ss.shift_id=s.id AND ss.guild_id=s.guild_id
                WHERE s.guild_id=? AND {countable}
                GROUP BY s.member_id
            ),
            segment_totals AS (
                SELECT s.member_id,
                       COALESCE(SUM(MAX(
                           0,
                           MIN(COALESCE(ss.ended_at, ?), ?) - MAX(ss.started_at, ?)
                       )), 0) AS segment_ms,
                       MAX(CASE WHEN ss.ended_at IS NULL THEN 1 ELSE 0 END) AS has_open_shift
                FROM shifts s
                JOIN shift_segments ss ON ss.shift_id=s.id AND ss.guild_id=s.guild_id
                WHERE s.guild_id=? AND {countable}
                  AND ss.started_at < ? AND COALESCE(ss.ended_at, ?) > ?
                GROUP BY s.member_id
            ),
            adjustment_totals AS (
                SELECT s.member_id, COALESCE(SUM(sa.delta_ms), 0) AS adjustment_ms
                FROM shifts s
                JOIN shift_adjustments sa ON sa.shift_id=s.id AND sa.guild_id=s.guild_id
                WHERE s.guild_id=? AND {countable}
                  AND s.started_at >= ? AND s.started_at < ?
                GROUP BY s.member_id
            )
            SELECT m.id AS member_id, m.discord_id, m.discord_nick, m.mta_nick,
                   m.character_id, m.status, m.joined_at, m.last_activity_at,
                   pa.last_shift_at,
                   m.rank_id, COALESCE(r.name, 'Sem patente') AS rank_name,
                   COALESCE(r.level, 0) AS rank_level,
                   MAX(0, COALESCE(st.segment_ms, 0) + COALESCE(at.adjustment_ms, 0)) AS total_ms,
                   COALESCE(st.has_open_shift, 0) AS has_open_shift
            FROM members m
            LEFT JOIN ranks r ON r.id=m.rank_id AND r.guild_id=m.guild_id
            LEFT JOIN point_activity pa ON pa.member_id=m.id
            LEFT JOIN segment_totals st ON st.member_id=m.id
            LEFT JOIN adjustment_totals at ON at.member_id=m.id
            WHERE m.guild_id=? AND m.status NOT IN ('PENDING','DISMISSED')
            """,
            (
                guild_id,
                now_ms,
                now_ms,
                window.end_ms,
                window.start_ms,
                guild_id,
                now_ms,
                window.end_ms,
                now_ms,
                window.start_ms,
                guild_id,
                now_ms,
                window.start_ms,
                window.end_ms,
                guild_id,
            ),
        )
        return [dict(row) for row in rows]

    @staticmethod
    def _sort_entries(entries: list[dict[str, object]], sort: str) -> None:
        if sort == "hours_desc":
            entries.sort(
                key=lambda row: (
                    -int(row["total_ms"]),
                    str(row["mta_nick"]).casefold(),
                    int(row["discord_id"]),
                )
            )
        elif sort == "hours_asc":
            entries.sort(
                key=lambda row: (
                    int(row["total_ms"]),
                    str(row["mta_nick"]).casefold(),
                    int(row["discord_id"]),
                )
            )
        elif sort == "name_asc":
            entries.sort(key=lambda row: (str(row["mta_nick"]).casefold(), int(row["discord_id"])))
        elif sort == "name_desc":
            entries.sort(
                key=lambda row: (str(row["mta_nick"]).casefold(), int(row["discord_id"])),
                reverse=True,
            )
        elif sort == "recent_desc":
            entries.sort(
                key=lambda row: (
                    -int(row["last_shift_at"] or row["last_activity_at"] or 0),
                    str(row["mta_nick"]).casefold(),
                    int(row["discord_id"]),
                )
            )
        elif sort == "inactive_desc":
            entries.sort(
                key=lambda row: (
                    int(
                        row["last_shift_at"]
                        or row["last_activity_at"]
                        or row["joined_at"]
                        or 0
                    ),
                    str(row["mta_nick"]).casefold(),
                    int(row["discord_id"]),
                )
            )
        else:
            raise ValidationError("Ordenação de atividade inválida.")

    async def ranking(
        self,
        guild_id: int,
        *,
        period: str = "week",
        sort: ManagementSort | str = "hours_desc",
        page: int = 0,
        page_size: int = DEFAULT_PAGE_SIZE,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> dict[str, object]:
        if page_size < 1 or page_size > MAX_PAGE_SIZE:
            raise ValidationError(f"A página deve conter entre 1 e {MAX_PAGE_SIZE} membros.")
        now_ms = self.clock()
        window = await self._window(
            guild_id,
            period,
            start_date=start_date,
            end_date=end_date,
            now_ms=now_ms,
        )
        cache_key = (guild_id, window.key, start_date, end_date, str(sort))
        cached = self._ranking_cache.get(cache_key)
        if cached and now_ms - cached[0] <= self.cache_ttl_ms:
            projection = cached[1]
        else:
            lock = self._cache_locks.setdefault(cache_key, asyncio.Lock())
            async with lock:
                cached = self._ranking_cache.get(cache_key)
                if cached and now_ms - cached[0] <= self.cache_ttl_ms:
                    projection = cached[1]
                else:
                    entries = await self._load_entries(guild_id, window, now_ms)
                    self._sort_entries(entries, str(sort))
                    for position, entry in enumerate(entries, start=1):
                        entry["position"] = position
                    values = sorted(int(entry["total_ms"]) for entry in entries)
                    total_ms = sum(values)
                    projection = {
                        "window": window,
                        "sort": str(sort),
                        "entries": entries,
                        "summary": {
                            "member_count": len(entries),
                            "active_member_count": sum(value > 0 for value in values),
                            "inactive_member_count": sum(value == 0 for value in values),
                            "total_ms": total_ms,
                            "average_ms": total_ms // len(values) if values else 0,
                            "median_ms": int(median(values)) if values else 0,
                            "maximum_ms": values[-1] if values else 0,
                            "updated_at": now_ms,
                        },
                    }
                    self._ranking_cache[cache_key] = (now_ms, projection)

        all_entries = list(projection["entries"])
        page_count = max(1, math.ceil(len(all_entries) / page_size))
        safe_page = min(max(0, page), page_count - 1)
        offset = safe_page * page_size
        return {
            **projection,
            "entries": all_entries[offset : offset + page_size],
            "page": safe_page,
            "page_count": page_count,
            "page_size": page_size,
        }

    async def search_members(
        self,
        guild_id: int,
        query: str,
        *,
        limit: int = MAX_SEARCH_RESULTS,
    ) -> list[dict[str, object]]:
        needle = query.strip()
        if len(needle) < 2:
            raise ValidationError("Digite ao menos dois caracteres para pesquisar.")
        safe_limit = min(max(1, limit), MAX_SEARCH_RESULTS)
        like = f"%{needle}%"
        rows = await self.database.fetchall(
            """
            SELECT m.id AS member_id, m.discord_id, m.discord_nick, m.mta_nick,
                   m.character_id, m.status, m.rank_id,
                   COALESCE(r.name, 'Sem patente') AS rank_name
            FROM members m
            LEFT JOIN ranks r ON r.id=m.rank_id AND r.guild_id=m.guild_id
            WHERE m.guild_id=? AND m.status NOT IN ('PENDING','DISMISSED')
              AND (
                  m.mta_nick LIKE ? COLLATE NOCASE
                  OR COALESCE(m.discord_nick, '') LIKE ? COLLATE NOCASE
                  OR COALESCE(m.character_id, '') LIKE ? COLLATE NOCASE
                  OR CAST(m.discord_id AS TEXT) LIKE ?
              )
            ORDER BY
                CASE
                    WHEN m.mta_nick = ? COLLATE NOCASE THEN 0
                    WHEN COALESCE(m.character_id, '') = ? THEN 1
                    WHEN CAST(m.discord_id AS TEXT) = ? THEN 2
                    ELSE 3
                END,
                m.mta_nick COLLATE NOCASE,
                m.discord_id
            LIMIT ?
            """,
            (guild_id, like, like, like, like, needle, needle, needle, safe_limit),
        )
        return [dict(row) for row in rows]

    async def position(
        self,
        guild_id: int,
        discord_id: int,
        *,
        period: str = "week",
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> dict[str, object]:
        ranking = await self.ranking(
            guild_id,
            period=period,
            page_size=MAX_PAGE_SIZE,
            start_date=start_date,
            end_date=end_date,
        )
        cache_key = (guild_id, ranking["window"].key, start_date, end_date, "hours_desc")
        projection = self._ranking_cache[cache_key][1]
        entries = list(projection["entries"])
        for index, row in enumerate(entries):
            if int(row["discord_id"]) != discord_id:
                continue
            ahead = entries[index - 1] if index else None
            return {
                "member": row,
                "total_members": len(entries),
                "summary": ranking["summary"],
                "ahead": ahead,
                "gap_ms": max(0, int(ahead["total_ms"]) - int(row["total_ms"]))
                if ahead
                else 0,
                "window": ranking["window"],
            }
        raise ValidationError("O membro não participa do efetivo consultado.")

    async def _all_period_entries(
        self, guild_id: int, period: str
    ) -> tuple[list[dict[str, object]], dict[str, object]]:
        """Return the cached full projection without issuing one query per page."""

        result = await self.ranking(
            guild_id,
            period=period,
            sort="hours_desc",
            page_size=MAX_PAGE_SIZE,
        )
        key = (guild_id, result["window"].key, None, None, "hours_desc")
        projection = self._ranking_cache[key][1]
        return list(projection["entries"]), dict(projection["summary"])

    async def command_overview(self, guild_id: int) -> dict[str, object]:
        """Build command-level indicators from batched, factual projections."""

        (week_entries, week_summary), (previous_entries, _), (all_entries, _) = (
            await asyncio.gather(
                self._all_period_entries(guild_id, "week"),
                self._all_period_entries(guild_id, "previous_week"),
                self._all_period_entries(guild_id, "all"),
            )
        )
        previous_by_member = {
            int(row["member_id"]): int(row["total_ms"]) for row in previous_entries
        }
        all_by_member = {int(row["member_id"]): row for row in all_entries}
        average_ms = int(week_summary["average_ms"])
        rules = await self.database.fetchall(
            """
            SELECT from_rank_id, target_total_ms
            FROM career_progression_rules
            WHERE guild_id=? AND enabled=1
            """,
            (guild_id,),
        )
        rule_by_rank = {
            int(row["from_rank_id"]): int(row["target_total_ms"]) for row in rules
        }
        indicators: list[dict[str, object]] = []
        for row in week_entries:
            current = int(row["total_ms"])
            previous = previous_by_member.get(int(row["member_id"]), 0)
            if current == 0:
                activity_level = "none"
            elif average_ms and current >= average_ms * 1.5:
                activity_level = "high"
            elif current >= average_ms:
                activity_level = "medium"
            else:
                activity_level = "low"
            if (previous == 0 and current > 0) or current > previous * 1.10:
                trend = "increasing"
            elif previous > 0 and current < previous * 0.90:
                trend = "decreasing"
            else:
                trend = "stable"
            rank_id = row["rank_id"]
            target = rule_by_rank.get(int(rank_id)) if rank_id is not None else None
            overall_total = int(all_by_member[int(row["member_id"])]["total_ms"])
            if target is None:
                progression = "not_applicable"
            elif overall_total >= target:
                progression = "met"
            elif target - overall_total <= max(3_600_000, target // 10):
                progression = "near"
            else:
                progression = "below"
            indicators.append(
                {
                    **row,
                    "activity_level": activity_level,
                    "trend": trend,
                    "progression": progression,
                    "overall_total_ms": overall_total,
                    "progression_target_ms": target,
                }
            )

        return {
            "summary": week_summary,
            "entries": indicators,
            "regular_activity": sum(
                row["activity_level"] in {"high", "medium"} for row in indicators
            ),
            "low_activity": sum(row["activity_level"] == "low" for row in indicators),
            "inactive": sum(row["activity_level"] == "none" for row in indicators),
            "requirement_met": sum(row["progression"] == "met" for row in indicators),
            "near_requirement": sum(row["progression"] == "near" for row in indicators),
            "increasing": sum(row["trend"] == "increasing" for row in indicators),
            "decreasing": sum(row["trend"] == "decreasing" for row in indicators),
        }

    async def filter_command_members(
        self,
        guild_id: int,
        *,
        rank: str | None = None,
        activity: str | None = None,
        progression: str | None = None,
        trend: str | None = None,
    ) -> list[dict[str, object]]:
        overview = await self.command_overview(guild_id)
        rows = list(overview["entries"])
        rank_needle = (rank or "").strip().casefold()
        if rank_needle:
            rows = [row for row in rows if rank_needle in str(row["rank_name"]).casefold()]
        if activity:
            rows = [row for row in rows if row["activity_level"] == activity]
        if progression:
            rows = [row for row in rows if row["progression"] == progression]
        if trend:
            rows = [row for row in rows if row["trend"] == trend]
        return rows

    async def _member_intervals(
        self,
        guild_id: int,
        member_id: int,
        start_ms: int,
        end_ms: int,
        now_ms: int,
    ) -> list[tuple[int, int]]:
        countable = countable_shift_clause("s", "validation_segment")
        rows = await self.database.fetchall(
            f"""
            SELECT MAX(ss.started_at, ?) AS start_at,
                   MIN(COALESCE(ss.ended_at, ?), ?) AS end_at
            FROM shifts s
            JOIN shift_segments ss ON ss.shift_id=s.id AND ss.guild_id=s.guild_id
            WHERE s.guild_id=? AND s.member_id=? AND {countable}
              AND ss.started_at < ? AND COALESCE(ss.ended_at, ?) > ?
            ORDER BY ss.started_at, ss.id
            """,
            (
                start_ms,
                now_ms,
                end_ms,
                guild_id,
                member_id,
                now_ms,
                end_ms,
                now_ms,
                start_ms,
            ),
        )
        return [
            (int(row["start_at"]), int(row["end_at"]))
            for row in rows
            if int(row["end_at"]) > int(row["start_at"])
        ]

    async def member_consistency(
        self,
        guild_id: int,
        discord_id: int,
        *,
        days: int = 30,
    ) -> dict[str, int]:
        if days < 1 or days > 366:
            raise ValidationError("A consistência aceita entre 1 e 366 dias.")
        member = await self.database.fetchone(
            "SELECT id FROM members WHERE guild_id=? AND discord_id=?",
            (guild_id, discord_id),
        )
        if not member:
            raise ValidationError("Membro não cadastrado.")
        timezone_name = str(await self.settings.get(guild_id, "timezone"))
        zone = ZoneInfo(timezone_name)
        now_ms = self.clock()
        now = datetime.fromtimestamp(now_ms / 1000, zone)
        first_day = now.date() - timedelta(days=days - 1)
        start = datetime.combine(first_day, time.min, tzinfo=zone)
        start_ms = int(start.timestamp() * 1000)
        intervals = await self._member_intervals(
            guild_id, int(member["id"]), start_ms, now_ms, now_ms
        )
        daily: dict[date, int] = {}
        for interval_start, interval_end in intervals:
            cursor = interval_start
            while cursor < interval_end:
                local = datetime.fromtimestamp(cursor / 1000, zone)
                following = datetime.combine(local.date() + timedelta(days=1), time.min, tzinfo=zone)
                boundary = min(interval_end, int(following.timestamp() * 1000))
                daily[local.date()] = daily.get(local.date(), 0) + boundary - cursor
                cursor = boundary
        countable = countable_shift_clause("s", "validation_segment")
        adjustments = await self.database.fetchall(
            f"""
            SELECT s.started_at, COALESCE(SUM(sa.delta_ms), 0) AS adjustment_ms
            FROM shifts s
            JOIN shift_adjustments sa ON sa.shift_id=s.id AND sa.guild_id=s.guild_id
            WHERE s.guild_id=? AND s.member_id=? AND {countable}
              AND s.started_at>=? AND s.started_at<?
            GROUP BY s.id, s.started_at
            """,
            (guild_id, int(member["id"]), now_ms, start_ms, now_ms),
        )
        adjustment_ms = 0
        for row in adjustments:
            delta = int(row["adjustment_ms"])
            adjustment_ms += delta
            local_day = datetime.fromtimestamp(int(row["started_at"]) / 1000, zone).date()
            daily[local_day] = daily.get(local_day, 0) + delta
        daily = {day: max(0, total) for day, total in daily.items()}
        active_days = sorted(day for day, total in daily.items() if total > 0)
        longest = run = 0
        previous: date | None = None
        for active_day in active_days:
            run = run + 1 if previous and active_day == previous + timedelta(days=1) else 1
            longest = max(longest, run)
            previous = active_day
        current = 0
        cursor_day = now.date()
        while daily.get(cursor_day, 0) > 0:
            current += 1
            cursor_day -= timedelta(days=1)
        segment_ms = sum(end - start for start, end in intervals)
        total_ms = max(0, segment_ms + adjustment_ms)
        return {
            "days": days,
            "active_days": len(active_days),
            "current_streak": current,
            "longest_streak": longest,
            "segment_ms": segment_ms,
            "adjustment_ms": adjustment_ms,
            "total_ms": total_ms,
            "average_per_active_day_ms": total_ms // len(active_days) if active_days else 0,
        }

    async def administrative_summary(
        self, guild_id: int, discord_id: int
    ) -> dict[str, int]:
        """Return permission-gated administrative counts in one database round-trip."""

        now_ms = self.clock()
        row = await self.database.fetchone(
            """
            SELECT
              (SELECT COUNT(*) FROM punishments
               WHERE guild_id=? AND discord_id=? AND punishment_type='WARNING'
                 AND status IN ('SCHEDULED','ACTIVE')) AS active_warnings,
              (SELECT COUNT(*) FROM punishments
               WHERE guild_id=? AND discord_id=? AND created_at>=?) AS recent_punishments,
              (SELECT COUNT(*) FROM absence_requests
               WHERE guild_id=? AND discord_id=? AND status IN ('PENDING','APPROVED')
                 AND ends_at>=?) AS active_absences,
              (SELECT COUNT(*) FROM member_blacklists
               WHERE guild_id=? AND discord_id=? AND status='ACTIVE') AS active_blacklists,
              (SELECT COUNT(*) FROM disciplinary_occurrences
               WHERE guild_id=? AND discord_id=? AND status='OPEN') AS open_occurrences,
              ((SELECT COUNT(*) FROM punishments
                WHERE guild_id=? AND discord_id=? AND TRIM(COALESCE(observation,''))<>'')
               + (SELECT COUNT(*) FROM personnel_actions
                  WHERE guild_id=? AND discord_id=? AND TRIM(COALESCE(observations,''))<>'')
               + (SELECT COUNT(*) FROM absence_requests
                  WHERE guild_id=? AND discord_id=? AND TRIM(COALESCE(observation,''))<>''))
                AS observations
            """,
            (
                guild_id,
                discord_id,
                guild_id,
                discord_id,
                now_ms - 30 * DAY_MS,
                guild_id,
                discord_id,
                now_ms,
                guild_id,
                discord_id,
                guild_id,
                discord_id,
                guild_id,
                discord_id,
                guild_id,
                discord_id,
                guild_id,
                discord_id,
            ),
        )
        return {key: int(row[key] or 0) for key in row.keys()} if row else {}

    async def attention(
        self,
        guild_id: int,
        *,
        inactivity_days: int | None = None,
        zero_period: str | None = None,
    ) -> list[dict[str, object]]:
        period = zero_period or "30d"
        ranking = await self.ranking(guild_id, period=period, page_size=MAX_PAGE_SIZE)
        cache_key = (guild_id, ranking["window"].key, None, None, "hours_desc")
        entries = list(self._ranking_cache[cache_key][1]["entries"])
        now_ms = self.clock()
        result = []
        for row in entries:
            last_activity = int(
                row["last_shift_at"]
                or row["last_activity_at"]
                or row["joined_at"]
                or 0
            )
            if inactivity_days is not None and now_ms - last_activity < inactivity_days * DAY_MS:
                continue
            if zero_period is not None and int(row["total_ms"]) != 0:
                continue
            item = dict(row)
            item["days_inactive"] = max(0, (now_ms - last_activity) // DAY_MS)
            result.append(item)
        return result
