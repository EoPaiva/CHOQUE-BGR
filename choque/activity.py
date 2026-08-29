from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import aiosqlite

from .activity_analytics import activity_analytics
from .audit import AuditService
from .database import Database
from .dismissals import enqueue_dismissal_notification
from .errors import ConflictError, NotFoundError, ValidationError
from .models import MemberStatus, PunishmentType
from .rank_catalog import normalize_rank_name
from .settings import SettingsService
from .shift_validation import countable_shift_clause
from .shifts import ShiftService
from .time_utils import utc_now_ms

DAY_MS = 86_400_000
AUTOMATIC_DISMISSAL_MAX_BATCH = 10


def period_bounds_at(period: str, timezone_name: str, now_ms: int) -> tuple[int, int]:
    zone = ZoneInfo(timezone_name)
    now = datetime.fromtimestamp(now_ms / 1000, zone)
    if period == "today":
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elif period == "week":
        start = (now - timedelta(days=now.weekday())).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
    elif period == "month":
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    else:
        raise ValueError(f"Período inválido: {period}")
    return int(start.timestamp() * 1000), now_ms


def next_week_boundary(week_start_ms: int, timezone_name: str) -> int:
    zone = ZoneInfo(timezone_name)
    start = datetime.fromtimestamp(week_start_ms / 1000, zone)
    return int((start + timedelta(days=7)).timestamp() * 1000)


class ActivityService:
    def __init__(
        self,
        database: Database,
        settings: SettingsService,
        audit: AuditService,
        shifts: ShiftService,
        *,
        clock: Callable[[], int] = utc_now_ms,
    ) -> None:
        self.database = database
        self.settings = settings
        self.audit = audit
        self.shifts = shifts
        self.clock = clock

    async def _rules(self, guild_id: int) -> dict[str, int | str]:
        return {
            "goal_minutes": int(await self.settings.get(guild_id, "weekly_goal_minutes")),
            "near_percent": int(await self.settings.get(guild_id, "weekly_near_threshold_percent")),
            "low_days": int(await self.settings.get(guild_id, "low_activity_days")),
            "no_days": int(await self.settings.get(guild_id, "no_activity_days")),
            "timezone": str(await self.settings.get(guild_id, "timezone")),
            "signal_window_days": int(await self.settings.get(guild_id, "activity_signal_window_days")),
            "low_threshold": int(await self.settings.get(guild_id, "activity_low_threshold")),
            "possible_threshold": int(await self.settings.get(guild_id, "activity_possible_inactivity_threshold")),
            "inactive_threshold": int(await self.settings.get(guild_id, "activity_inactive_threshold")),
            "weight_voice": int(await self.settings.get(guild_id, "activity_weight_voice")),
            "weight_point": int(await self.settings.get(guild_id, "activity_weight_point")),
            "weight_message": int(await self.settings.get(guild_id, "activity_weight_message")),
            "weight_interaction": int(await self.settings.get(guild_id, "activity_weight_interaction")),
            "weight_weekly_hours": int(await self.settings.get(guild_id, "activity_weight_weekly_hours")),
            "weight_relevant": int(await self.settings.get(guild_id, "activity_weight_relevant")),
        }

    async def record_event(
        self,
        guild_id: int,
        discord_id: int,
        event_type: str,
        *,
        occurred_at: int | None = None,
        source: str | None = None,
        metadata: dict[str, object] | None = None,
    ) -> None:
        """Record an activity signal without making the caller's action fail."""
        normalized = str(event_type).upper()
        if normalized not in {"VOICE", "POINT", "MESSAGE", "INTERACTION", "RELEVANT"}:
            raise ValidationError("Sinal de atividade inválido.")
        now = int(occurred_at or self.clock())
        row = await self.database.fetchone(
            "SELECT id FROM members WHERE guild_id=? AND discord_id=?",
            (guild_id, discord_id),
        )
        if not row:
            return
        member_id = int(row["id"])
        async with self.database.transaction() as connection:
            await connection.execute(
                """
                INSERT INTO member_activity_events(
                    guild_id, member_id, discord_id, event_type, occurred_at,
                    source, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    guild_id,
                    member_id,
                    discord_id,
                    normalized,
                    now,
                    source,
                    json.dumps(metadata or {}, ensure_ascii=False, sort_keys=True),
                ),
            )
            await connection.execute(
                "UPDATE members SET last_activity_at=?, updated_at=? WHERE id=?",
                (now, now, member_id),
            )

    async def activity_health(
        self,
        guild_id: int,
        discord_id: int,
        *,
        weekly_total_ms: int | None = None,
        weekly_goal_minutes: int | None = None,
    ) -> dict[str, object]:
        rules = await self._rules(guild_id)
        now = self.clock()
        window_start = now - int(rules["signal_window_days"]) * DAY_MS
        rows = await self.database.fetchall(
            """
            SELECT event_type, MAX(occurred_at) AS latest_at
            FROM member_activity_events
            WHERE guild_id=? AND discord_id=?
            GROUP BY event_type
            """,
            (guild_id, discord_id),
        )
        latest = {str(row["event_type"]): row["latest_at"] for row in rows}
        member = await self.database.fetchone(
            "SELECT last_activity_at FROM members WHERE guild_id=? AND discord_id=?",
            (guild_id, discord_id),
        )
        if member and member["last_activity_at"]:
            latest.setdefault("RELEVANT", member["last_activity_at"])
        weights = {
            "VOICE": int(rules["weight_voice"]),
            "POINT": int(rules["weight_point"]),
            "MESSAGE": int(rules["weight_message"]),
            "INTERACTION": int(rules["weight_interaction"]),
            "RELEVANT": int(rules["weight_relevant"]),
        }
        signals: dict[str, bool] = {
            key: latest.get(key) is not None and int(latest[key]) >= window_start
            for key in weights
        }
        goal = int(weekly_goal_minutes if weekly_goal_minutes is not None else rules["goal_minutes"])
        total_ms = int(weekly_total_ms or 0)
        weekly_hours_ok = total_ms >= goal * 60_000
        score = sum(weight for key, weight in weights.items() if not signals[key])
        if not weekly_hours_ok:
            score += int(rules["weight_weekly_hours"])
        inactive_threshold = max(int(rules["inactive_threshold"]), int(rules["possible_threshold"]))
        possible_threshold = min(int(rules["possible_threshold"]), inactive_threshold)
        low_threshold = min(int(rules["low_threshold"]), possible_threshold)
        if score >= inactive_threshold:
            level = "INACTIVE_AFK"
        elif score >= possible_threshold:
            level = "POSSIBLE_INACTIVITY"
        elif score >= low_threshold:
            level = "LOW_ACTIVITY"
        else:
            level = "ACTIVE"
        return {
            "level": level,
            "score": score,
            "signals": signals,
            "latest": latest,
            "weekly_hours_ok": weekly_hours_ok,
            "window_days": int(rules["signal_window_days"]),
        }

    @staticmethod
    def _activity_status(
        total_ms: int, goal_minutes: int, near_percent: int, exemption_reason: str | None
    ) -> str:
        if exemption_reason:
            return "EXEMPT"
        goal_ms = goal_minutes * 60_000
        if total_ms >= goal_ms:
            return "FULFILLED"
        if total_ms * 100 >= goal_ms * near_percent:
            return "NEAR"
        return "NOT_MET"

    async def _exemption_reason(
        self,
        guild_id: int,
        member_id: int,
        member_status: str,
        start_ms: int,
        end_ms: int,
        *,
        connection: aiosqlite.Connection | None = None,
    ) -> str | None:
        if member_status == "RESERVE":
            return "RESERVE"
        if member_status == "AWAY":
            return "AWAY"
        sql = """
            SELECT 1 FROM absence_requests
            WHERE guild_id=? AND member_id=? AND status IN ('APPROVED','ENDED')
              AND starts_at < ? AND ends_at > ? LIMIT 1
        """
        if connection:
            cursor = await connection.execute(sql, (guild_id, member_id, end_ms, start_ms))
            row = await cursor.fetchone()
        else:
            row = await self.database.fetchone(sql, (guild_id, member_id, end_ms, start_ms))
        return "ABSENCE" if row else None

    async def current_dashboard(self, guild_id: int) -> list[dict[str, object]]:
        rules = await self._rules(guild_id)
        now = self.clock()
        start, end = period_bounds_at("week", str(rules["timezone"]), now)
        members = await self.database.fetchall(
            """
            SELECT m.id, m.discord_id, m.mta_nick, m.status, m.joined_at,
                   m.last_activity_at, r.name AS rank_name
            FROM members m LEFT JOIN ranks r ON r.id=m.rank_id
            WHERE m.guild_id=? AND m.status NOT IN ('PENDING','DISMISSED')
            ORDER BY COALESCE(r.level, 0) DESC, m.mta_nick COLLATE NOCASE
            """,
            (guild_id,),
        )
        result: list[dict[str, object]] = []
        for member in members:
            total_ms = await self.shifts.total_for_member(
                guild_id, int(member["discord_id"]), start, end
            )
            exemption = await self._exemption_reason(
                guild_id,
                int(member["id"]),
                str(member["status"]),
                start,
                end,
            )
            item = dict(member)
            health = await self.activity_health(
                guild_id,
                int(member["discord_id"]),
                weekly_total_ms=total_ms,
                weekly_goal_minutes=int(rules["goal_minutes"]),
            )
            item.update(
                {
                    "total_ms": total_ms,
                    "goal_minutes": int(rules["goal_minutes"]),
                    "activity_status": self._activity_status(
                        total_ms,
                        int(rules["goal_minutes"]),
                        int(rules["near_percent"]),
                        exemption,
                    ),
                    "exemption_reason": exemption,
                    "week_start_at": start,
                    "week_end_at": end,
                    "activity_level": health["level"],
                    "activity_score": health["score"],
                    "activity_signals": health["signals"],
                }
            )
            result.append(item)
        return result

    async def member_activity(self, guild_id: int, discord_id: int) -> dict[str, object]:
        rows = await self.current_dashboard(guild_id)
        for row in rows:
            if int(row["discord_id"]) == discord_id:
                return row
        member = await self.database.fetchone(
            "SELECT status FROM members WHERE guild_id=? AND discord_id=?",
            (guild_id, discord_id),
        )
        if not member:
            raise NotFoundError("Membro não cadastrado.")
        raise ValidationError("Seu status atual não participa do quadro semanal.")

    async def snapshot_history(self, guild_id: int, discord_id: int, *, limit: int = 12):
        return await self.database.fetchall(
            """
            SELECT * FROM weekly_activity_snapshots
            WHERE guild_id=? AND discord_id=?
            ORDER BY week_start_at DESC, id DESC LIMIT ?
            """,
            (guild_id, discord_id, limit),
        )

    async def weekly_history(
        self, guild_id: int, *, limit: int = 8
    ) -> list[dict[str, object]]:
        """Return bounded aggregate history from closed canonical weeks."""
        bounded_limit = max(1, min(int(limit), 12))
        rows = await self.database.fetchall(
            """
            SELECT
                week_start_at,
                week_end_at,
                SUM(total_ms) AS total_ms,
                COUNT(*) AS member_count,
                MAX(goal_minutes) AS goal_minutes,
                SUM(CASE WHEN status='FULFILLED' THEN 1 ELSE 0 END) AS fulfilled,
                SUM(CASE WHEN status='NEAR' THEN 1 ELSE 0 END) AS near,
                SUM(CASE WHEN status='NOT_MET' THEN 1 ELSE 0 END) AS not_met,
                SUM(CASE WHEN status='EXEMPT' THEN 1 ELSE 0 END) AS exempt
            FROM weekly_activity_snapshots
            WHERE guild_id=? AND week_end_at<=?
            GROUP BY week_start_at, week_end_at
            ORDER BY week_start_at DESC, week_end_at DESC
            LIMIT ?
            """,
            (guild_id, self.clock(), bounded_limit),
        )
        return [
            {
                "start_at": int(row["week_start_at"]),
                "end_at": int(row["week_end_at"]),
                "total_ms": int(row["total_ms"] or 0),
                "member_count": int(row["member_count"] or 0),
                "goal_minutes": int(row["goal_minutes"] or 0),
                "statuses": {
                    "FULFILLED": int(row["fulfilled"] or 0),
                    "NEAR": int(row["near"] or 0),
                    "NOT_MET": int(row["not_met"] or 0),
                    "EXEMPT": int(row["exempt"] or 0),
                },
            }
            for row in rows
        ]

    async def analytics(
        self, guild_id: int, *, period: str = "30d", granularity: str = "day",
        start: str | None = None, end: str | None = None,
    ) -> dict[str, object]:
        return await activity_analytics(
            self.database, guild_id, now=self.clock(),
            timezone=str(await self.settings.get(guild_id, "timezone")),
            period=period, granularity=granularity, start=start, end=end,
        )

    async def daily_history(
        self, guild_id: int, *, days: int = 31
    ) -> list[dict[str, object]]:
        """Return factual day buckets for the current month from canonical shifts."""
        rules = await self._rules(guild_id)
        now = self.clock()
        zone = ZoneInfo(str(rules["timezone"]))
        current = datetime.fromtimestamp(now / 1000, zone)
        first_local = current.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        first_ms = int(first_local.timestamp() * 1000)
        bucket_starts: list[tuple[int, int]] = []
        cursor = first_local
        bounded_days = max(1, min(int(days), 31))
        while len(bucket_starts) < bounded_days:
            start_ms = int(cursor.timestamp() * 1000)
            if start_ms >= now:
                break
            next_cursor = cursor + timedelta(days=1)
            end_ms = min(now, int(next_cursor.timestamp() * 1000))
            bucket_starts.append((start_ms, end_ms))
            cursor = next_cursor
        if not bucket_starts:
            return []
        month_end = bucket_starts[-1][1]
        countable = countable_shift_clause()
        segments = await self.database.fetchall(
            f"""
            SELECT ss.started_at, COALESCE(ss.ended_at, ?) AS ended_at, m.discord_id
            FROM shift_segments ss
            JOIN shifts s ON s.id=ss.shift_id
            JOIN members m ON m.id=s.member_id
            WHERE s.guild_id=? AND ss.started_at < ?
              AND COALESCE(ss.ended_at, ?) > ? AND {countable}
            """,
            (now, guild_id, month_end, now, first_ms, now),
        )
        totals: list[dict[int, int]] = [dict() for _ in bucket_starts]
        for row in segments:
            started = int(row["started_at"])
            ended = min(now, int(row["ended_at"]))
            discord_id = int(row["discord_id"])
            for index, (bucket_start, bucket_end) in enumerate(bucket_starts):
                overlap = max(0, min(ended, bucket_end) - max(started, bucket_start))
                if overlap:
                    totals[index][discord_id] = totals[index].get(discord_id, 0) + overlap
        adjustments = await self.database.fetchall(
            f"""
            SELECT s.started_at, sa.delta_ms, m.discord_id
            FROM shift_adjustments sa
            JOIN shifts s ON s.id=sa.shift_id
            JOIN members m ON m.id=s.member_id
            WHERE s.guild_id=? AND s.started_at >= ? AND s.started_at < ?
              AND {countable}
            """,
            (guild_id, first_ms, month_end, now),
        )
        for row in adjustments:
            started = int(row["started_at"])
            discord_id = int(row["discord_id"])
            for index, (bucket_start, bucket_end) in enumerate(bucket_starts):
                if bucket_start <= started < bucket_end:
                    totals[index][discord_id] = totals[index].get(discord_id, 0) + int(row["delta_ms"] or 0)
                    break
        return [
            {
                "start_at": start,
                "end_at": end,
                "total_ms": sum(max(0, value) for value in bucket.values()),
                "member_count": sum(value > 0 for value in bucket.values()),
            }
            for (start, end), bucket in zip(bucket_starts, totals, strict=True)
        ]

    async def _total_in_tx(
        self,
        connection: aiosqlite.Connection,
        guild_id: int,
        member_id: int,
        start_ms: int,
        end_ms: int,
        now: int,
    ) -> int:
        countable = countable_shift_clause()
        cursor = await connection.execute(
            f"""
            SELECT COALESCE(SUM(
                MAX(0, MIN(COALESCE(ss.ended_at, ?), ?) - MAX(ss.started_at, ?))
            ), 0) AS segment_ms
            FROM shift_segments ss JOIN shifts s ON s.id=ss.shift_id
            WHERE s.guild_id=? AND s.member_id=? AND {countable}
              AND ss.started_at < ? AND COALESCE(ss.ended_at, ?) > ?
            """,
            (now, end_ms, start_ms, guild_id, member_id, now, end_ms, now, start_ms),
        )
        segment_ms = int((await cursor.fetchone())["segment_ms"])
        cursor = await connection.execute(
            f"""
            SELECT COALESCE(SUM(sa.delta_ms), 0) AS adjustment_ms
            FROM shift_adjustments sa JOIN shifts s ON s.id=sa.shift_id
            WHERE s.guild_id=? AND s.member_id=? AND {countable}
              AND s.started_at >= ? AND s.started_at < ?
            """,
            (guild_id, member_id, now, start_ms, end_ms),
        )
        adjustment_ms = int((await cursor.fetchone())["adjustment_ms"])
        return max(0, segment_ms + adjustment_ms)

    async def close_completed_weeks(
        self, guild_id: int, *, actor_id: int | None = None
    ) -> list[dict[str, int]]:
        rules = await self._rules(guild_id)
        timezone_name = str(rules["timezone"])
        now = self.clock()
        current_start, _ = period_bounds_at("week", timezone_name, now)
        row = await self.database.fetchone(
            "SELECT MAX(week_start_at) AS latest FROM weekly_activity_snapshots WHERE guild_id=?",
            (guild_id,),
        )
        if row and row["latest"] is not None:
            week_start = int(row["latest"])
        else:
            zone = ZoneInfo(timezone_name)
            current_local = datetime.fromtimestamp(current_start / 1000, zone)
            week_start = int((current_local - timedelta(days=7)).timestamp() * 1000)
        closed: list[dict[str, int]] = []
        while week_start < current_start:
            week_end = next_week_boundary(week_start, timezone_name)
            inserted = await self._close_week(
                guild_id,
                week_start,
                week_end,
                int(rules["goal_minutes"]),
                int(rules["near_percent"]),
                actor_id,
            )
            if inserted:
                closed.append(
                    {"week_start_at": week_start, "week_end_at": week_end, "members": inserted}
                )
            week_start = week_end
        return closed

    async def _close_week(
        self,
        guild_id: int,
        week_start: int,
        week_end: int,
        goal_minutes: int,
        near_percent: int,
        actor_id: int | None,
    ) -> int:
        now = self.clock()
        inserted = 0
        counts = {"FULFILLED": 0, "NEAR": 0, "NOT_MET": 0, "EXEMPT": 0}
        async with self.database.transaction() as connection:
            cursor = await connection.execute(
                """
                SELECT id, discord_id, status FROM members
                WHERE guild_id=? AND joined_at < ? AND status NOT IN ('PENDING','DISMISSED')
                ORDER BY id
                """,
                (guild_id, week_end),
            )
            members = await cursor.fetchall()
            for member in members:
                total_ms = await self._total_in_tx(
                    connection,
                    guild_id,
                    int(member["id"]),
                    week_start,
                    week_end,
                    now,
                )
                exemption = await self._exemption_reason(
                    guild_id,
                    int(member["id"]),
                    str(member["status"]),
                    week_start,
                    week_end,
                    connection=connection,
                )
                status = self._activity_status(total_ms, goal_minutes, near_percent, exemption)
                cursor = await connection.execute(
                    """
                    INSERT OR IGNORE INTO weekly_activity_snapshots(
                        guild_id, member_id, discord_id, week_start_at, week_end_at,
                        total_ms, goal_minutes, status, exemption_reason,
                        member_status_at_close, closed_by, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        guild_id,
                        member["id"],
                        member["discord_id"],
                        week_start,
                        week_end,
                        total_ms,
                        goal_minutes,
                        status,
                        exemption,
                        member["status"],
                        actor_id,
                        now,
                    ),
                )
                if cursor.rowcount == 1:
                    inserted += 1
                    counts[status] += 1
            if inserted:
                await self.audit.record(
                    guild_id,
                    "WEEKLY_ACTIVITY_CLOSED",
                    actor_id=actor_id,
                    after={
                        "week_start_at": week_start,
                        "week_end_at": week_end,
                        "members": inserted,
                        "counts": counts,
                    },
                    connection=connection,
                )
        return inserted

    async def inactivity(self, guild_id: int, bucket: str) -> list[dict[str, object]]:
        rules = await self._rules(guild_id)
        low_days = int(rules["low_days"])
        no_days = int(rules["no_days"])
        now = self.clock()
        members = await self.database.fetchall(
            """
            SELECT m.discord_id, m.mta_nick, m.status, m.joined_at, m.last_activity_at,
                   r.name AS rank_name
            FROM members m LEFT JOIN ranks r ON r.id=m.rank_id
            WHERE m.guild_id=? AND m.status NOT IN ('PENDING','DISMISSED')
            ORDER BY COALESCE(m.last_activity_at, m.joined_at), m.mta_nick COLLATE NOCASE
            """,
            (guild_id,),
        )
        result: list[dict[str, object]] = []
        for member in members:
            last_activity = int(member["last_activity_at"] or member["joined_at"])
            days = max(0, (now - last_activity) // DAY_MS)
            member_bucket = "NORMAL"
            if days >= no_days:
                member_bucket = "NONE"
            elif days >= low_days:
                member_bucket = "LOW"
            if member_bucket == bucket:
                item = dict(member)
                health = await self.activity_health(guild_id, int(member["discord_id"]))
                item.update({"days_inactive": days, "activity_bucket": member_bucket})
                item.update({"activity_level": health["level"], "activity_score": health["score"]})
                result.append(item)
        return result

    async def scan_absence_alerts(self, guild_id: int) -> list[dict[str, object]]:
        """Create each 3/7/10-day command alert once and return pending deliveries.

        The cycle is anchored on the latest countable point (falling back to
        the latest activity/join for legacy records). Reaching a later point
        naturally starts a new cycle without deleting history.
        """
        now = self.clock()
        identity_source_guild_id = await self.settings.get(guild_id, "identity_source_guild_id")
        if identity_source_guild_id and int(identity_source_guild_id) != guild_id:
            # Linked recruitment/training guilds mirror identities, but they are
            # not an independent personnel authority.  Suppress any alert that
            # may have been staged there before this guard was deployed.
            await self.database.execute(
                """
                UPDATE activity_absence_alerts
                SET status='DISABLED', updated_at=?
                WHERE guild_id=? AND status='PENDING'
                """,
                (now, guild_id),
            )
            return []
        async with self.database.transaction() as connection:
            cursor = await connection.execute(
                """
                SELECT m.id AS member_id, m.discord_id, m.mta_nick,
                       m.joined_at, m.last_activity_at,
                       r.name AS rank_name,
                       CASE WHEN r.id IS NULL THEN COALESCE((
                           SELECT MAX(COALESCE(s.ended_at, s.started_at))
                           FROM shifts s
                           WHERE s.guild_id=m.guild_id AND s.member_id=m.id
                             AND {countable}
                       ), m.last_activity_at, m.joined_at) ELSE COALESCE((
                           SELECT MAX(COALESCE(s3.ended_at, s3.started_at))
                           FROM shifts s3
                           WHERE s3.guild_id=m.guild_id AND s3.member_id=m.id
                             AND {countable3}
                       ), m.joined_at) END AS cycle_started_at,
                       (
                           SELECT MAX(COALESCE(s2.ended_at, s2.started_at))
                           FROM shifts s2
                           WHERE s2.guild_id=m.guild_id AND s2.member_id=m.id
                             AND {countable2}
                       ) AS last_point_at,
                       COALESCE(su.unit_code, NULLIF(m.unit, 'BGR')) AS unit_code,
                       COALESCE(ac.disabled, 0) AS alerts_disabled
                FROM members m
                LEFT JOIN ranks r ON r.id=m.rank_id AND r.guild_id=m.guild_id
                LEFT JOIN special_unit_memberships su
                  ON su.canonical_guild_id=m.guild_id AND su.member_id=m.id
                 AND su.status='ACTIVE'
                LEFT JOIN activity_absence_controls ac
                  ON ac.guild_id=m.guild_id AND ac.member_id=m.id
                WHERE m.guild_id=? AND m.status='ACTIVE'
                ORDER BY m.id
                """.format(
                    countable=countable_shift_clause("s", "validation_segment"),
                    countable2=countable_shift_clause("s2", "validation_segment2"),
                    countable3=countable_shift_clause("s3", "validation_segment3"),
                ),
                (now, now, now, guild_id),
            )
            members = await cursor.fetchall()
            for member in members:
                member_id = int(member["member_id"])
                cycle_started_at = int(member["cycle_started_at"])
                cursor = await connection.execute(
                    """
                    SELECT 1 FROM absence_requests
                    WHERE guild_id=? AND member_id=? AND status='APPROVED'
                      AND starts_at<=? AND ends_at>?
                    LIMIT 1
                    """,
                    (guild_id, member_id, now, now),
                )
                justified = await cursor.fetchone() is not None
                if justified or bool(member["alerts_disabled"]):
                    terminal = "JUSTIFIED" if justified else "DISABLED"
                    await connection.execute(
                        """
                        UPDATE activity_absence_alerts
                        SET status=?, updated_at=?
                        WHERE guild_id=? AND member_id=? AND status='PENDING'
                        """,
                        (terminal, now, guild_id, member_id),
                    )
                    continue
                # Recrutas e soldados são tratados pela regra automática de
                # desligamento; o alerta humano fica reservado às demais
                # patentes. Registros sem patente continuam visíveis para o
                # Comando até que a identidade seja completada.
                if normalize_rank_name(str(member["rank_name"] or "")) in {"recruta", "soldado"}:
                    await connection.execute(
                        """
                        UPDATE activity_absence_alerts
                        SET status='DISABLED', updated_at=?
                        WHERE guild_id=? AND member_id=? AND status='PENDING'
                        """,
                        (now, guild_id, member_id),
                    )
                    continue
                days = max(0, (now - cycle_started_at) // DAY_MS)
                for threshold in (3, 7, 10):
                    if days < threshold:
                        continue
                    await connection.execute(
                        """
                        INSERT OR IGNORE INTO activity_absence_alerts(
                            guild_id, member_id, discord_id, unit_code,
                            cycle_started_at, threshold_days, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            guild_id,
                            member_id,
                            int(member["discord_id"]),
                            member["unit_code"],
                            cycle_started_at,
                            threshold,
                            now,
                            now,
                        ),
                    )
            cursor = await connection.execute(
                """
                SELECT aa.*, m.mta_nick, m.last_activity_at, r.name AS rank_name,
                       (
                           SELECT MAX(COALESCE(s.ended_at, s.started_at))
                           FROM shifts s
                           WHERE s.guild_id=m.guild_id AND s.member_id=m.id
                             AND {countable}
                       ) AS last_point_at
                FROM activity_absence_alerts aa
                JOIN members m ON m.id=aa.member_id
                LEFT JOIN ranks r ON r.id=m.rank_id
                WHERE aa.guild_id=? AND aa.status='PENDING'
                ORDER BY aa.created_at, aa.threshold_days, aa.id
                """.format(countable=countable_shift_clause("s", "validation_segment")),
                (now, guild_id),
            )
            rows = [dict(row) for row in await cursor.fetchall()]
            return rows

    async def enforce_dismissal_rules(self, guild_id: int) -> list[dict[str, object]]:
        """Apply the two-day automatic rules exactly once per member/cycle.

        The database transition and punishment ledger are committed before the
        Discord role/nickname operation. ``personnel_automatic_dismissals`` is
        the durable retry queue consumed by the Discord cog.
        """
        now = self.clock()
        identity_source_guild_id = await self.settings.get(guild_id, "identity_source_guild_id")
        if identity_source_guild_id and int(identity_source_guild_id) != guild_id:
            return []
        # This policy is intentionally narrower than the general absence
        # alerts below: only Recrutas/Soldados with zero valid point hours
        # after the two-day grace period may be dismissed automatically.
        countable = countable_shift_clause("s2", "validation_segment2")
        created: list[dict[str, object]] = []
        async with self.database.transaction() as connection:
            cursor = await connection.execute(
                f"""
                SELECT m.id AS member_id, m.discord_id, m.joined_at,
                       r.name AS rank_name,
                       COALESCE((
                           SELECT SUM(MAX(0, COALESCE(ss.ended_at, ?) - ss.started_at))
                           FROM shift_segments ss
                           JOIN shifts s2 ON s2.id=ss.shift_id
                           WHERE s2.guild_id=m.guild_id AND s2.member_id=m.id
                             AND {countable}
                       ), 0) AS total_point_ms,
                       EXISTS(
                           SELECT 1 FROM tag_requests tr
                           WHERE tr.guild_id=m.guild_id AND tr.member_id=m.id
                       ) AS has_tag_request,
                       EXISTS(
                           SELECT 1 FROM absence_requests ar
                           WHERE ar.guild_id=m.guild_id AND ar.member_id=m.id
                             AND ar.status='APPROVED' AND ar.starts_at<=? AND ar.ends_at>?
                       ) AS justified
                FROM members m
                LEFT JOIN ranks r ON r.id=m.rank_id AND r.guild_id=m.guild_id
                WHERE m.guild_id=? AND m.status='ACTIVE'
                ORDER BY m.id
                """,
                (now, now, now, now, guild_id),
            )
            members = await cursor.fetchall()
            eligible_count = 0
            for candidate in members:
                if bool(candidate["justified"]):
                    continue
                if now - int(candidate["joined_at"]) < 2 * DAY_MS:
                    continue
                candidate_rank = normalize_rank_name(str(candidate["rank_name"] or ""))
                if (
                    candidate_rank in {"recruta", "soldado"}
                    and not bool(candidate["has_tag_request"])
                    and int(candidate["total_point_ms"] or 0) == 0
                ):
                    eligible_count += 1
            if eligible_count > AUTOMATIC_DISMISSAL_MAX_BATCH:
                await self.audit.record(
                    guild_id,
                    "PERSONNEL_AUTOMATIC_DISMISSAL_GUARD_TRIGGERED",
                    actor_id=0,
                    before={"eligible_count": eligible_count},
                    after={"action": "NO_DISMISSALS_APPLIED", "max_batch": AUTOMATIC_DISMISSAL_MAX_BATCH},
                    reason="Lote automático acima do limite de segurança; revisão humana necessária.",
                    connection=connection,
                )
                return []
            for member in members:
                if bool(member["justified"]):
                    continue
                joined_at = int(member["joined_at"])
                if now - joined_at < 2 * DAY_MS:
                    continue
                rank = normalize_rank_name(str(member["rank_name"] or ""))
                if (
                    rank not in {"recruta", "soldado"}
                    or bool(member["has_tag_request"])
                    or int(member["total_point_ms"] or 0) > 0
                ):
                    continue
                rule_code = "RECRUIT_NO_POINT_2D" if rank == "recruta" else "SOLDIER_NO_POINT_2D"
                anchor = joined_at
                reason = (
                    "Desligamento automático: Recruta/Soldado há mais de 2 dias com zero horas válidas de ponto."
                )

                member_id = int(member["member_id"])
                discord_id = int(member["discord_id"])
                cursor = await connection.execute(
                    """
                    SELECT 1 FROM personnel_automatic_dismissals
                    WHERE guild_id=? AND member_id=? AND rule_code=? AND cycle_started_at=?
                    """,
                    (guild_id, member_id, rule_code, anchor),
                )
                if await cursor.fetchone() is not None:
                    continue
                cursor = await connection.execute(
                    """
                    SELECT 1 FROM punishments
                    WHERE guild_id=? AND member_id=? AND punishment_type='DISMISSAL'
                      AND status IN ('SCHEDULED','ACTIVE')
                    """,
                    (guild_id, member_id),
                )
                if await cursor.fetchone() is not None:
                    continue
                cursor = await connection.execute(
                    """
                    INSERT INTO punishments(
                        guild_id, member_id, discord_id, punishment_type, reason,
                        previous_member_status, starts_at, ends_at, created_by, created_at
                    ) VALUES (?, ?, ?, 'DISMISSAL', ?, 'ACTIVE', ?, NULL, 0, ?)
                    """,
                    (guild_id, member_id, discord_id, reason, now, now),
                )
                punishment_id = int(cursor.lastrowid)
                await connection.execute(
                    "UPDATE members SET status='DISMISSED', updated_at=? WHERE id=? AND status='ACTIVE'",
                    (now, member_id),
                )
                await connection.execute(
                    """
                    INSERT INTO personnel_automatic_dismissals(
                        guild_id, member_id, discord_id, rule_code, cycle_started_at,
                        punishment_id, reason, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (guild_id, member_id, discord_id, rule_code, anchor, punishment_id, reason, now, now),
                )
                await self.audit.record(
                    guild_id,
                    "PERSONNEL_AUTOMATIC_MEMBER_DISMISSED",
                    actor_id=0,
                    target_id=discord_id,
                    before={"status": MemberStatus.ACTIVE.value},
                    after={
                        "status": MemberStatus.DISMISSED.value,
                        "rule_code": rule_code,
                        "cycle_started_at": anchor,
                    },
                    reason=reason,
                    connection=connection,
                )
                await enqueue_dismissal_notification(
                    connection,
                    guild_id=guild_id,
                    subject_id=punishment_id,
                    discord_id=discord_id,
                    actor_id=0,
                    occurred_at=now,
                    source="DIRECT_STATUS_CHANGE",
                    correlation_id=f"dismissal-notification-automatic-{punishment_id}",
                )
                created.append({
                    "member_id": member_id,
                    "discord_id": discord_id,
                    "rule_code": rule_code,
                    "punishment_id": punishment_id,
                    "reason": reason,
                })
        for item in created:
            await self.shifts.finalize_role_loss(
                guild_id,
                int(item["discord_id"]),
                reason="PERSONNEL_AUTOMATIC_DISMISSAL",
            )
        return created

    async def pending_automatic_dismissal_syncs(self, guild_id: int) -> list[dict[str, object]]:
        rows = await self.database.fetchall(
            """
            SELECT * FROM personnel_automatic_dismissals
            WHERE guild_id=? AND discord_sync_status IN ('PENDING','FAILED')
            ORDER BY updated_at, id
            """,
            (guild_id,),
        )
        return [dict(row) for row in rows]

    async def mark_automatic_dismissal_synced(
        self, guild_id: int, dismissal_id: int, *, error: str | None = None
    ) -> None:
        now = self.clock()
        status = "FAILED" if error else "SYNCED"
        await self.database.execute(
            """
            UPDATE personnel_automatic_dismissals
            SET discord_sync_status=?, sync_attempts=sync_attempts+1,
                last_sync_error=?, updated_at=?
            WHERE guild_id=? AND id=?
            """,
            (status, error, now, guild_id, dismissal_id),
        )

    async def mark_absence_alert_delivered(
        self, guild_id: int, alert_id: int, channel_id: int, message_id: int
    ) -> None:
        now = self.clock()
        async with self.database.transaction() as connection:
            cursor = await connection.execute(
                """
                UPDATE activity_absence_alerts
                SET status='DELIVERED', channel_id=?, message_id=?,
                    delivered_at=?, updated_at=?
                WHERE guild_id=? AND id=? AND status='PENDING'
                """,
                (channel_id, message_id, now, now, guild_id, alert_id),
            )
            if cursor.rowcount != 1:
                raise ConflictError("Este alerta já foi entregue ou encerrado.")

    async def get_absence_alert(self, guild_id: int, alert_id: int):
        return await self.database.fetchone(
            "SELECT * FROM activity_absence_alerts WHERE guild_id=? AND id=?",
            (guild_id, alert_id),
        )

    async def disable_member_absence_alerts(
        self,
        guild_id: int,
        alert_id: int,
        actor_id: int,
        reason: str | None = None,
    ) -> dict[str, object]:
        now = self.clock()
        normalized_reason = (reason or "").strip() or None
        async with self.database.transaction() as connection:
            cursor = await connection.execute(
                "SELECT * FROM activity_absence_alerts WHERE guild_id=? AND id=?",
                (guild_id, alert_id),
            )
            alert = await cursor.fetchone()
            if alert is None:
                raise NotFoundError("Alerta de ausência não encontrado.")
            await connection.execute(
                """
                INSERT INTO activity_absence_controls(
                    guild_id, member_id, disabled, disabled_by,
                    disabled_at, reason, updated_at
                ) VALUES (?, ?, 1, ?, ?, ?, ?)
                ON CONFLICT(guild_id, member_id) DO UPDATE SET
                    disabled=1, disabled_by=excluded.disabled_by,
                    disabled_at=excluded.disabled_at, reason=excluded.reason,
                    updated_at=excluded.updated_at
                """,
                (
                    guild_id,
                    int(alert["member_id"]),
                    actor_id,
                    now,
                    normalized_reason,
                    now,
                ),
            )
            await connection.execute(
                """
                UPDATE activity_absence_alerts SET status='DISABLED', updated_at=?
                WHERE guild_id=? AND member_id=? AND status='PENDING'
                """,
                (now, guild_id, int(alert["member_id"])),
            )
            await self.audit.record(
                guild_id,
                "ACTIVITY_ABSENCE_ALERTS_DISABLED",
                actor_id=actor_id,
                target_id=int(alert["discord_id"]),
                after={
                    "alert_id": alert_id,
                    "member_id": int(alert["member_id"]),
                    "unit": alert["unit_code"],
                },
                reason=normalized_reason,
                connection=connection,
            )
        return {
            "alert_id": alert_id,
            "member_id": int(alert["member_id"]),
            "discord_id": int(alert["discord_id"]),
            "unit_code": alert["unit_code"],
            "disabled_by": actor_id,
            "disabled_at": now,
        }

    async def dismiss_member_for_absence_alert(
        self,
        source_guild_id: int,
        interaction_guild_id: int,
        alert_id: int,
        actor_id: int,
        reason: str,
    ) -> dict[str, object]:
        """Dismiss the canonical member and its REC mirror exactly once."""
        normalized_reason = reason.strip()
        if len(normalized_reason) < 3:
            raise ValidationError("Informe um motivo com pelo menos 3 caracteres.")
        if interaction_guild_id != source_guild_id:
            configured_source = await self.settings.get(
                interaction_guild_id, "identity_source_guild_id"
            )
            if not configured_source or int(configured_source) != source_guild_id:
                raise ValidationError(
                    "Este servidor não está vinculado à autoridade de pessoal informada."
                )

        # Recover a decision that committed before its shift cleanup without
        # holding the database transaction while ShiftService acquires its own
        # member lock.  Keeping the cleanup inside the transaction creates an
        # ABBA deadlock when two button clicks race: one task owns the shift
        # lock and waits for the database while the other owns the database and
        # waits for the shift lock.
        completed = await self.database.fetchone(
            """
            SELECT * FROM activity_absence_dismissals
            WHERE alert_id=? AND source_guild_id=?
            """,
            (alert_id, source_guild_id),
        )
        if completed is not None:
            await self.shifts.finalize_role_loss(
                source_guild_id,
                int(completed["discord_id"]),
                reason="INACTIVITY_DISMISSAL_RECOVERY",
            )
            if interaction_guild_id != source_guild_id:
                await self.shifts.finalize_role_loss(
                    interaction_guild_id,
                    int(completed["discord_id"]),
                    reason="INACTIVITY_DISMISSAL_MIRROR_RECOVERY",
                )
            return {
                "alert_id": alert_id,
                "member_id": int(completed["member_id"]),
                "discord_id": int(completed["discord_id"]),
                "punishment_id": int(completed["punishment_id"]),
                "source_guild_id": source_guild_id,
                "interaction_guild_id": int(completed["interaction_guild_id"]),
                "already_completed": True,
            }

        now = self.clock()
        async with self.database.transaction() as connection:
            cursor = await connection.execute(
                """
                SELECT * FROM activity_absence_dismissals
                WHERE alert_id=? AND source_guild_id=?
                """,
                (alert_id, source_guild_id),
            )
            completed = await cursor.fetchone()
            if completed is not None:
                # A competing click committed while this task waited for the
                # database.  The winning task owns post-commit cleanup, so this
                # path must return without acquiring ShiftService locks.
                return {
                    "alert_id": alert_id,
                    "member_id": int(completed["member_id"]),
                    "discord_id": int(completed["discord_id"]),
                    "punishment_id": int(completed["punishment_id"]),
                    "source_guild_id": source_guild_id,
                    "interaction_guild_id": int(completed["interaction_guild_id"]),
                    "already_completed": True,
                }

            cursor = await connection.execute(
                """
                SELECT aa.*, m.status AS member_status
                FROM activity_absence_alerts aa
                JOIN members m ON m.id=aa.member_id AND m.guild_id=aa.guild_id
                WHERE aa.guild_id=? AND aa.id=?
                """,
                (source_guild_id, alert_id),
            )
            alert = await cursor.fetchone()
            if alert is None:
                raise NotFoundError("Alerta de inatividade não encontrado.")
            if str(alert["member_status"]) == MemberStatus.DISMISSED.value:
                raise ConflictError("O membro já está desligado do efetivo.")

            cursor = await connection.execute(
                """
                SELECT id FROM punishments
                WHERE guild_id=? AND member_id=? AND punishment_type='DISMISSAL'
                  AND status IN ('SCHEDULED','ACTIVE')
                """,
                (source_guild_id, int(alert["member_id"])),
            )
            if await cursor.fetchone() is not None:
                raise ConflictError("O membro já possui um desligamento ativo.")

            cursor = await connection.execute(
                """
                INSERT INTO punishments(
                    guild_id, member_id, discord_id, punishment_type, reason,
                    previous_member_status, starts_at, ends_at, created_by, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)
                """,
                (
                    source_guild_id,
                    int(alert["member_id"]),
                    int(alert["discord_id"]),
                    PunishmentType.DISMISSAL.value,
                    normalized_reason,
                    str(alert["member_status"]),
                    now,
                    actor_id,
                    now,
                ),
            )
            punishment_id = int(cursor.lastrowid)
            await connection.execute(
                "UPDATE members SET status='DISMISSED', updated_at=? WHERE id=?",
                (now, int(alert["member_id"])),
            )

            mirrored = False
            if interaction_guild_id != source_guild_id:
                cursor = await connection.execute(
                    "SELECT id, status FROM members WHERE guild_id=? AND discord_id=?",
                    (interaction_guild_id, int(alert["discord_id"])),
                )
                mirror = await cursor.fetchone()
                if mirror is not None and str(mirror["status"]) != MemberStatus.DISMISSED.value:
                    await connection.execute(
                        "UPDATE members SET status='DISMISSED', updated_at=? WHERE id=?",
                        (now, int(mirror["id"])),
                    )
                    mirrored = True
                    await self.audit.record(
                        interaction_guild_id,
                        "MEMBER_STATUS_CHANGED",
                        actor_id=actor_id,
                        target_id=int(alert["discord_id"]),
                        before={"status": str(mirror["status"])},
                        after={
                            "status": MemberStatus.DISMISSED.value,
                            "source_guild_id": source_guild_id,
                            "source_alert_id": alert_id,
                        },
                        reason=normalized_reason,
                        connection=connection,
                    )

            await connection.execute(
                """
                UPDATE activity_absence_alerts
                SET status='DISABLED', updated_at=?
                WHERE guild_id=? AND member_id=? AND status='PENDING'
                """,
                (now, source_guild_id, int(alert["member_id"])),
            )
            await connection.execute(
                """
                INSERT INTO activity_absence_dismissals(
                    alert_id, source_guild_id, interaction_guild_id, member_id,
                    discord_id, punishment_id, actor_id, reason, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    alert_id,
                    source_guild_id,
                    interaction_guild_id,
                    int(alert["member_id"]),
                    int(alert["discord_id"]),
                    punishment_id,
                    actor_id,
                    normalized_reason,
                    now,
                ),
            )
            await self.audit.record(
                source_guild_id,
                "ACTIVITY_ABSENCE_MEMBER_DISMISSED",
                actor_id=actor_id,
                target_id=int(alert["discord_id"]),
                before={"status": str(alert["member_status"])},
                after={
                    "status": MemberStatus.DISMISSED.value,
                    "alert_id": alert_id,
                    "punishment_id": punishment_id,
                    "interaction_guild_id": interaction_guild_id,
                    "mirror_updated": mirrored,
                },
                reason=normalized_reason,
                connection=connection,
            )
            await enqueue_dismissal_notification(
                connection,
                guild_id=source_guild_id,
                subject_id=punishment_id,
                discord_id=int(alert["discord_id"]),
                actor_id=actor_id,
                occurred_at=now,
                source="INACTIVITY_ALERT",
                correlation_id=f"dismissal-notification-inactivity-{punishment_id}",
            )

        await self.shifts.finalize_role_loss(
            source_guild_id,
            int(alert["discord_id"]),
            reason="INACTIVITY_DISMISSAL",
        )
        if interaction_guild_id != source_guild_id:
            await self.shifts.finalize_role_loss(
                interaction_guild_id,
                int(alert["discord_id"]),
                reason="INACTIVITY_DISMISSAL_MIRROR",
            )
        return {
            "alert_id": alert_id,
            "member_id": int(alert["member_id"]),
            "discord_id": int(alert["discord_id"]),
            "punishment_id": punishment_id,
            "source_guild_id": source_guild_id,
            "interaction_guild_id": interaction_guild_id,
            "already_completed": False,
        }

    async def set_rules(
        self,
        guild_id: int,
        actor_id: int,
        *,
        goal_minutes: int,
        near_percent: int,
        low_days: int,
        no_days: int,
    ) -> dict[str, int]:
        if not 1 <= goal_minutes <= 10_080:
            raise ValidationError("A meta deve ficar entre 1 e 10.080 minutos.")
        if not 1 <= near_percent <= 99:
            raise ValidationError("O limite de proximidade deve ficar entre 1% e 99%.")
        if not 1 <= low_days < no_days <= 365:
            raise ValidationError(
                "Os dias de baixa atividade devem ser menores que os dias sem atividade."
            )
        before = await self._rules(guild_id)
        after = {
            "weekly_goal_minutes": goal_minutes,
            "weekly_near_threshold_percent": near_percent,
            "low_activity_days": low_days,
            "no_activity_days": no_days,
        }
        async with self.database.transaction() as connection:
            for key, value in after.items():
                await self.settings.set(guild_id, key, value, actor_id, connection)
            await self.audit.record(
                guild_id,
                "ACTIVITY_RULES_CHANGED",
                actor_id=actor_id,
                before=before,
                after=after,
                connection=connection,
            )
        return after

    async def _period_summary(self, guild_id: int, period: str) -> dict[str, object]:
        rules = await self._rules(guild_id)
        now = self.clock()
        start, end = period_bounds_at(period, str(rules["timezone"]), now)
        members = await self.database.fetchall(
            """
            SELECT discord_id FROM members
            WHERE guild_id=? AND status NOT IN ('PENDING','DISMISSED')
            """,
            (guild_id,),
        )
        totals = await asyncio.gather(
            *(
                self.shifts.total_for_member(guild_id, int(row["discord_id"]), start, end)
                for row in members
            )
        )
        open_points = await self.database.fetchone(
            "SELECT COUNT(*) AS total FROM shifts WHERE guild_id=? AND status IN ('ACTIVE','GRACE')",
            (guild_id,),
        )
        absences = await self.database.fetchone(
            """
            SELECT COUNT(*) AS total FROM absence_requests
            WHERE guild_id=? AND status='APPROVED' AND starts_at <= ? AND ends_at > ?
            """,
            (guild_id, now, now),
        )
        trainings = await self.database.fetchone(
            """
            SELECT COUNT(*) AS total FROM training_events
            WHERE guild_id=? AND scheduled_at >= ? AND scheduled_at < ?
            """,
            (guild_id, start, end),
        )
        return {
            "period": period,
            "start_at": start,
            "end_at": end,
            "members_worked": sum(total > 0 for total in totals),
            "total_ms": sum(totals),
            "open_points": int(open_points["total"]),
            "active_absences": int(absences["total"]),
            "trainings": int(trainings["total"]),
        }

    async def daily_report(self, guild_id: int) -> dict[str, object]:
        return await self._period_summary(guild_id, "today")

    async def monthly_report(self, guild_id: int) -> dict[str, object]:
        return await self._period_summary(guild_id, "month")

    async def weekly_report(
        self,
        guild_id: int,
        *,
        dashboard: list[dict[str, object]] | None = None,
    ) -> dict[str, object]:
        if dashboard is None:
            dashboard = await self.current_dashboard(guild_id)
        rules = await self._rules(guild_id)
        if dashboard:
            start = int(dashboard[0]["week_start_at"])
            end = int(dashboard[0]["week_end_at"])
        else:
            start, end = period_bounds_at("week", str(rules["timezone"]), self.clock())
        statuses = {"FULFILLED": 0, "NEAR": 0, "NOT_MET": 0, "EXEMPT": 0}
        for row in dashboard:
            statuses[str(row["activity_status"])] += 1
        total_ms = sum(int(row["total_ms"]) for row in dashboard)
        new_members = await self.database.fetchone(
            "SELECT COUNT(*) AS total FROM members WHERE guild_id=? AND joined_at>=? AND joined_at<?",
            (guild_id, start, end),
        )
        promotions = await self.database.fetchone(
            """
            SELECT COUNT(*) AS total FROM personnel_actions
            WHERE guild_id=? AND action_type='PROMOTION' AND created_at>=? AND created_at<?
            """,
            (guild_id, start, end),
        )
        warnings = await self.database.fetchone(
            """
            SELECT COUNT(*) AS total FROM punishments
            WHERE guild_id=? AND punishment_type='WARNING' AND created_at>=? AND created_at<?
            """,
            (guild_id, start, end),
        )
        trainings = await self.database.fetchone(
            """
            SELECT COUNT(*) AS total FROM training_events
            WHERE guild_id=? AND scheduled_at>=? AND scheduled_at<?
            """,
            (guild_id, start, end),
        )
        return {
            "start_at": start,
            "end_at": end,
            "total_ms": total_ms,
            "average_ms": total_ms // len(dashboard) if dashboard else 0,
            "goal_minutes": int(rules["goal_minutes"]),
            "statuses": statuses,
            "new_members": int(new_members["total"]),
            "promotions": int(promotions["total"]),
            "warnings": int(warnings["total"]),
            "trainings": int(trainings["total"]),
        }

    async def member_report(self, guild_id: int, discord_id: int) -> dict[str, object]:
        rules = await self._rules(guild_id)
        now = self.clock()
        week = period_bounds_at("week", str(rules["timezone"]), now)
        month = period_bounds_at("month", str(rules["timezone"]), now)
        member = await self.database.fetchone(
            """
            SELECT m.*, r.name AS rank_name FROM members m
            LEFT JOIN ranks r ON r.id=m.rank_id
            WHERE m.guild_id=? AND m.discord_id=?
            """,
            (guild_id, discord_id),
        )
        if not member:
            raise NotFoundError("Membro não cadastrado.")
        week_ms, month_ms, total_ms = await asyncio.gather(
            self.shifts.total_for_member(guild_id, discord_id, *week),
            self.shifts.total_for_member(guild_id, discord_id, *month),
            self.shifts.total_for_member(guild_id, discord_id),
        )
        shifts = await self.database.fetchone(
            """
            SELECT COUNT(*) AS total, MAX(started_at) AS last_service
            FROM shifts WHERE guild_id=? AND member_id=?
            """,
            (guild_id, member["id"]),
        )
        warnings = await self.database.fetchone(
            """
            SELECT COUNT(*) AS total FROM punishments
            WHERE guild_id=? AND member_id=? AND punishment_type='WARNING' AND status='ACTIVE'
            """,
            (guild_id, member["id"]),
        )
        trainings = await self.database.fetchone(
            "SELECT COUNT(*) AS total FROM member_qualifications WHERE guild_id=? AND member_id=?",
            (guild_id, member["id"]),
        )
        return {
            "member": member,
            "week_ms": week_ms,
            "month_ms": month_ms,
            "total_ms": total_ms,
            "shifts": int(shifts["total"]),
            "last_service": shifts["last_service"],
            "active_warnings": int(warnings["total"]),
            "trainings_completed": int(trainings["total"]),
        }

    async def points_report(self, guild_id: int) -> dict[str, int]:
        row = await self.database.fetchone(
            """
            SELECT
                COUNT(CASE WHEN status='ACTIVE' THEN 1 END) AS active,
                COUNT(CASE WHEN status='GRACE' THEN 1 END) AS grace,
                COUNT(CASE WHEN status='REVIEW_REQUIRED' THEN 1 END) AS review,
                COUNT(CASE WHEN status='CLOSED' THEN 1 END) AS closed,
                COUNT(CASE WHEN status='CLOSED' AND validation_status='VALID' THEN 1 END)
                    AS valid,
                COUNT(CASE WHEN status='CLOSED' AND validation_status='INVALIDATED' THEN 1 END)
                    AS invalidated
            FROM shifts WHERE guild_id=?
            """,
            (guild_id,),
        )
        return {
            key: int(row[key])
            for key in ("active", "grace", "review", "closed", "valid", "invalidated")
        }

    async def absences_report(self, guild_id: int):
        return await self.database.fetchall(
            """
            SELECT a.*, m.mta_nick FROM absence_requests a
            JOIN members m ON m.id=a.member_id
            WHERE a.guild_id=? AND a.status IN ('PENDING','APPROVED')
            ORDER BY CASE a.status WHEN 'PENDING' THEN 1 ELSE 2 END, a.starts_at
            LIMIT 25
            """,
            (guild_id,),
        )

    async def trainings_report(self, guild_id: int):
        return await self.database.fetchall(
            """
            SELECT t.*,
                COUNT(CASE WHEN e.enrollment_status='ENROLLED' THEN 1 END) AS participants
            FROM training_events t LEFT JOIN training_enrollments e ON e.training_id=t.id
            WHERE t.guild_id=?
            GROUP BY t.id ORDER BY t.scheduled_at DESC, t.id DESC LIMIT 25
            """,
            (guild_id,),
        )
