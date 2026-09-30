"""Observational history for Discord guild joins and departures.

Requires ``guild_member_visits`` with a primary key on (guild_id, discord_id).
Timestamps are UTC milliseconds. A missing join timestamp is stored as NULL.
"""

from __future__ import annotations

from dataclasses import dataclass

from .database import Database
from .time_utils import utc_now_ms


@dataclass(frozen=True, slots=True)
class MemberVisit:
    guild_id: int
    discord_id: int
    visit_count: int
    first_joined_at: int | None
    last_joined_at: int | None
    last_left_at: int | None
    username: str
    previous_left_at: int | None = None

    @property
    def is_reentry(self) -> bool:
        return self.visit_count > 1

    @property
    def stay_ms(self) -> int | None:
        if self.last_joined_at is None or self.last_left_at is None:
            return None
        return max(0, self.last_left_at - self.last_joined_at)


class MemberAccessService:
    """Persist access observations without changing a member's registration."""

    def __init__(self, database: Database, *, clock=utc_now_ms) -> None:
        self.database = database
        self.clock = clock

    async def joined(
        self, guild_id: int, discord_id: int, username: str, joined_at: int | None
    ) -> MemberVisit | None:
        observed_at = self.clock()
        has_discord_join_time = joined_at is not None
        joined_at = joined_at if joined_at is not None else observed_at
        async with self.database.transaction() as connection:
            async with connection.execute(
                "SELECT * FROM guild_member_visits WHERE guild_id=? AND discord_id=?",
                (guild_id, discord_id),
            ) as cursor:
                row = await cursor.fetchone()
            if row is None:
                await connection.execute(
                    """INSERT INTO guild_member_visits
                    (guild_id, discord_id, visit_count, first_joined_at, last_joined_at,
                     last_left_at, last_username, updated_at)
                    VALUES (?, ?, 1, ?, ?, NULL, ?, ?)""",
                    (guild_id, discord_id, joined_at, joined_at, username, observed_at),
                )
                return MemberVisit(guild_id, discord_id, 1, joined_at, joined_at, None, username)
            if (
                row["last_left_at"] is None
                and row["last_joined_at"] is not None
                and (not has_discord_join_time or joined_at <= row["last_joined_at"])
            ):
                return None
            visit_count = int(row["visit_count"]) + 1
            first_joined_at = row["first_joined_at"] or joined_at
            await connection.execute(
                """UPDATE guild_member_visits SET visit_count=?, first_joined_at=?,
                   last_joined_at=?, last_left_at=NULL, last_username=?, updated_at=?
                   WHERE guild_id=? AND discord_id=?""",
                (
                    visit_count,
                    first_joined_at,
                    joined_at,
                    username,
                    observed_at,
                    guild_id,
                    discord_id,
                ),
            )
        return MemberVisit(
            guild_id,
            discord_id,
            visit_count,
            first_joined_at,
            joined_at,
            None,
            username,
            previous_left_at=row["last_left_at"],
        )

    async def left(
        self, guild_id: int, discord_id: int, username: str, joined_at: int | None
    ) -> MemberVisit | None:
        observed_at = self.clock()
        async with self.database.transaction() as connection:
            async with connection.execute(
                "SELECT * FROM guild_member_visits WHERE guild_id=? AND discord_id=?",
                (guild_id, discord_id),
            ) as cursor:
                row = await cursor.fetchone()
            if row is None:
                # The bot may have been installed after the member joined.
                # Preserve a known Discord join time without inventing history.
                visit_count = 1
                await connection.execute(
                    """INSERT INTO guild_member_visits
                    (guild_id, discord_id, visit_count, first_joined_at, last_joined_at,
                     last_left_at, last_username, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        guild_id,
                        discord_id,
                        visit_count,
                        joined_at,
                        joined_at,
                        observed_at,
                        username,
                        observed_at,
                    ),
                )
                return MemberVisit(
                    guild_id, discord_id, visit_count, joined_at, joined_at, observed_at, username
                )
            if row["last_left_at"] is not None:
                return None
            last_joined_at = row["last_joined_at"] or joined_at
            first_joined_at = row["first_joined_at"] or joined_at
            visit_count = max(int(row["visit_count"]), 1 if last_joined_at else 0)
            await connection.execute(
                """UPDATE guild_member_visits SET visit_count=?, first_joined_at=?,
                   last_joined_at=?, last_left_at=?, last_username=?, updated_at=?
                   WHERE guild_id=? AND discord_id=?""",
                (
                    visit_count,
                    first_joined_at,
                    last_joined_at,
                    observed_at,
                    username,
                    observed_at,
                    guild_id,
                    discord_id,
                ),
            )
        return MemberVisit(
            guild_id,
            discord_id,
            visit_count,
            first_joined_at,
            last_joined_at,
            observed_at,
            username,
        )


def describe_duration(duration_ms: int | None) -> str:
    if duration_ms is None:
        return "Indisponível"
    minutes = max(0, duration_ms // 60_000)
    days, remainder = divmod(minutes, 1440)
    hours, minutes = divmod(remainder, 60)
    parts = []
    if days:
        parts.append(f"{days} d")
    if hours:
        parts.append(f"{hours} h")
    if minutes or not parts:
        parts.append(f"{minutes} min")
    return " ".join(parts)
