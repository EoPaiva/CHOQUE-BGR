from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Callable
from uuid import uuid4

import discord

from .config import Branding
from .database import Database
from .embeds import branded_embed
from .settings import SettingsService
from .time_utils import utc_now_ms

LOGGER = logging.getLogger(__name__)
CHANNEL_SETTING = "course_start_reminder_channel_id"
CHANNEL_NAME = "avisos-de-cursos"
MINUTE = 60_000
MAX_ATTEMPTS = 5
ACTIVE_STATUSES = frozenset({"SCHEDULED", "CHANGED", "POSTPONED", "WAITING_INSTRUCTOR"})


def _window(scheduled_at: int, now: int) -> int | None:
    remaining = scheduled_at - now
    if 30 * MINUTE < remaining <= 60 * MINUTE:
        return 60
    if 5 * MINUTE < remaining <= 30 * MINUTE:
        return 30
    if 0 < remaining <= 5 * MINUTE:
        return 5
    return None


class CourseStartReminders:
    """Public course reminders, separate from private staff invitations.

    A single current reminder window is eligible: restart never catches up all
    three pings. The scheduled timestamp (not the mutable class version) is
    part of the durable delivery identity. Discord delivery is outside the DB
    transaction; leases and a recoverable footer handle interrupted attempts.
    Recovery searches at most 100 messages. If that history bound cannot prove
    an interrupted delivery absent, stop instead of risking a duplicate ping.
    """

    def __init__(
        self,
        database: Database,
        settings: SettingsService,
        branding: Branding,
        *,
        clock: Callable[[], int] = utc_now_ms,
    ) -> None:
        self.database = database
        self.settings = settings
        self.branding = branding
        self.clock = clock
        self._lock = asyncio.Lock()
        self._channels: dict[int, discord.TextChannel] = {}
        self._deleted_channels: set[int] = set()

    async def _channel(self, bot, guild, role) -> discord.TextChannel | None:
        configured = await self.settings.get(guild.id, CHANNEL_SETTING)
        channel = guild.get_channel(int(configured)) if configured else None
        channel = channel or self._channels.get(guild.id)
        if (
            isinstance(channel, discord.TextChannel)
            and channel.guild.id == guild.id
            and channel.id not in self._deleted_channels
        ):
            return channel
        for candidate in guild.text_channels:
            normalized = "-".join(re.findall(r"[a-z0-9]+", candidate.name.lower()))
            if normalized == CHANNEL_NAME and candidate.id not in self._deleted_channels:
                channel = candidate
                break
        else:
            me = guild.me
            if me is None or not me.guild_permissions.manage_channels:
                LOGGER.warning("Course reminder channel unavailable guild=%s", guild.id)
                return None
            channel = await guild.create_text_channel(
                CHANNEL_NAME,
                overwrites={
                    guild.default_role: discord.PermissionOverwrite(
                        view_channel=False, send_messages=False
                    ),
                    role: discord.PermissionOverwrite(
                        view_channel=True, read_message_history=True, send_messages=False
                    ),
                    me: discord.PermissionOverwrite(
                        view_channel=True,
                        send_messages=True,
                        embed_links=True,
                        read_message_history=True,
                        mention_everyone=True,
                    ),
                },
                reason="Avisos de início dos cursos para membros CHOQUE",
            )
        self._channels[guild.id] = channel
        await self.settings.set(guild.id, CHANNEL_SETTING, channel.id, bot.user.id)
        return channel

    async def _class(self, source_id: int, class_id: int):
        return await self.database.fetchone(
            """SELECT c.*, cc.name AS course_name, cc.active AS course_active,
                      p.display_name AS instructor_name,
                      COALESCE((SELECT GROUP_CONCAT(a.display_name, ', ')
                          FROM course_class_auxiliaries ca
                          JOIN course_instructor_profiles a ON a.id=ca.instructor_id
                          WHERE ca.class_id=c.id), a.display_name) AS auxiliary_name
               FROM course_classes c JOIN course_catalog cc ON cc.id=c.course_id
               LEFT JOIN course_instructor_profiles p ON p.id=c.primary_instructor_id
               LEFT JOIN course_instructor_profiles a ON a.id=c.auxiliary_instructor_id
               WHERE c.guild_id=? AND c.id=?""",
            (source_id, class_id),
        )

    def _eligible(self, cls, scheduled_at: int, offset: int) -> bool:
        if cls is None:
            return False
        try:
            current_start = int(cls["scheduled_at"])
        except (TypeError, ValueError):
            return False
        return bool(
            cls["course_active"]
            and cls["status"] in ACTIVE_STATUSES
            and current_start == scheduled_at
            and _window(scheduled_at, self.clock()) == offset
        )

    async def _claim(self, source_id: int, destination_id: int, cls, offset: int):
        now = self.clock()
        token = uuid4().hex
        async with self.database.transaction() as db:
            await db.execute(
                """INSERT OR IGNORE INTO course_start_reminders
                   (guild_id,destination_guild_id,class_id,scheduled_at,offset_minutes,
                    available_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)""",
                (source_id, destination_id, cls["id"], cls["scheduled_at"], offset, now, now, now),
            )
            cursor = await db.execute(
                """UPDATE course_start_reminders
                   SET status='PROCESSING',lease_until=?,lease_token=?,
                       attempts=attempts+1,updated_at=?
                   WHERE guild_id=? AND destination_guild_id=? AND class_id=?
                     AND scheduled_at=? AND offset_minutes=? AND available_at<=? AND attempts<5
                     AND (status='PENDING' OR (status='PROCESSING' AND lease_until<=?))""",
                (
                    now + 2 * MINUTE,
                    token,
                    now,
                    source_id,
                    destination_id,
                    cls["id"],
                    cls["scheduled_at"],
                    offset,
                    now,
                    now,
                ),
            )
            if not cursor.rowcount:
                return None
            return await (
                await db.execute(
                    "SELECT * FROM course_start_reminders WHERE lease_token=?", (token,)
                )
            ).fetchone()

    async def _finish(self, row, status: str, *, message_id=None, error=None) -> None:
        if status == "PENDING" and int(row["attempts"]) >= MAX_ATTEMPTS:
            status = "FAILED"
        await self.database.execute(
            """UPDATE course_start_reminders
               SET status=?,message_id=COALESCE(?,message_id),last_error=?,available_at=?,
                   lease_until=NULL,lease_token=NULL,updated_at=?
               WHERE id=? AND status='PROCESSING' AND lease_token=?""",
            (
                status,
                message_id,
                error,
                self.clock() + MINUTE,
                self.clock(),
                row["id"],
                row["lease_token"],
            ),
        )

    async def _deliver(self, bot, source, channel, role, row) -> None:
        marker = f"Curso #{row['class_id']} • aviso #{row['id']}"
        try:
            # Retry the original destination, not an unrelated reconfigured
            # channel, so delivery recovery can find the previous message.
            if row["channel_id"] and int(row["channel_id"]) != channel.id:
                await self._finish(row, "SKIPPED", error="destination_changed")
                return
            if int(row["attempts"]) > 1 and row["channel_id"]:
                history_count = 0
                oldest = None
                async for message in channel.history(limit=100):
                    history_count += 1
                    oldest = message
                    if message.author.id == bot.user.id and any(
                        embed.footer.text == marker for embed in message.embeds
                    ):
                        await self._finish(row, "SENT", message_id=message.id)
                        return
                if history_count == 100 and (
                    oldest is None
                    or int(oldest.created_at.timestamp() * 1000) >= int(row["created_at"])
                ):
                    await self._finish(row, "FAILED", error="delivery_recovery_history_bound")
                    LOGGER.warning("Course reminder recovery ambiguous id=%s", row["id"])
                    return
            cls = await self._class(source.id, int(row["class_id"]))
            if not self._eligible(cls, int(row["scheduled_at"]), int(row["offset_minutes"])):
                await self._finish(row, "SKIPPED", error="class_or_window_changed")
                return
            at = int(cls["scheduled_at"]) // 1000
            embed = branded_embed(
                self.branding,
                title="🎓 CURSO COMEÇANDO",
                description=f"**{discord.utils.escape_markdown(str(cls['course_name']))}**\n"
                f"Início: <t:{at}:F> • <t:{at}:R>",
            )
            embed.add_field(
                name="Instrutor",
                value=str(cls["instructor_name"] or "Aguardando confirmação")[:1024],
            )
            embed.add_field(
                name="Auxiliar", value=str(cls["auxiliary_name"] or "Aguardando confirmação")[:1024]
            )
            schedule_id = await self.settings.get(source.id, "course_schedule_channel_id")
            if schedule_id and source.get_channel(int(schedule_id)) is not None:
                embed.add_field(
                    name="Cronograma e informações",
                    value=f"https://discord.com/channels/{source.id}/{int(schedule_id)}",
                    inline=False,
                )
            embed.set_footer(text=marker)
            await self.database.execute(
                "UPDATE course_start_reminders SET channel_id=? WHERE id=? AND lease_token=?",
                (channel.id, row["id"], row["lease_token"]),
            )
            # Check again after any async resolution, immediately before send.
            cls = await self._class(source.id, int(row["class_id"]))
            if not self._eligible(cls, int(row["scheduled_at"]), int(row["offset_minutes"])):
                await self._finish(row, "SKIPPED", error="class_or_window_changed")
                return
            message = await asyncio.wait_for(
                channel.send(
                    content=f"<@&{role.id}>",
                    embed=embed,
                    allowed_mentions=discord.AllowedMentions(
                        everyone=False, users=False, roles=[role], replied_user=False
                    ),
                ),
                timeout=20,
            )
            await self._finish(row, "SENT", message_id=message.id)
        except (discord.DiscordException, TimeoutError, OSError) as exc:
            if isinstance(exc, discord.NotFound):
                self._deleted_channels.add(channel.id)
                self._channels.pop(channel.guild.id, None)
                await self.database.execute(
                    "UPDATE course_start_reminders SET channel_id=NULL WHERE id=? AND lease_token=?",
                    (row["id"], row["lease_token"]),
                )
            await self._finish(row, "PENDING", error=type(exc).__name__)
            LOGGER.warning(
                "Course reminder delivery deferred id=%s error=%s", row["id"], type(exc).__name__
            )

    async def dispatch(self, bot, source_guild) -> None:
        if not await self.settings.get(source_guild.id, "course_start_reminders_enabled", False):
            return
        async with self._lock:
            source_id = source_guild.id
            main_id = int(
                await self.settings.get(source_id, "identity_source_guild_id") or source_id
            )
            main = bot.get_guild(main_id)
            if main is None:
                return
            role_id = await self.settings.get(main_id, "member_role_id")
            role = main.get_role(int(role_id)) if role_id else None
            if role is None or role.is_default():
                LOGGER.warning("Course reminder member role unavailable guild=%s", main_id)
                return
            try:
                channel = await self._channel(bot, main, role)
            except (discord.DiscordException, TimeoutError, OSError) as exc:
                LOGGER.warning(
                    "Course reminder channel deferred guild=%s error=%s",
                    main_id,
                    type(exc).__name__,
                )
                return
            if channel is None:
                return
            now = self.clock()
            await self.database.execute(
                """UPDATE course_start_reminders SET status='FAILED',updated_at=?,
                          lease_until=NULL,lease_token=NULL,last_error='attempt_limit'
                   WHERE guild_id=? AND status='PROCESSING' AND attempts>=5 AND lease_until<=?""",
                (now, source_id, now),
            )
            await self.database.execute(
                """UPDATE course_start_reminders SET status='SKIPPED',updated_at=?,
                          lease_until=NULL,lease_token=NULL,last_error='class_or_window_changed'
                   WHERE guild_id=? AND status IN ('PENDING','PROCESSING')
                     AND (scheduled_at<=? OR NOT EXISTS (
                         SELECT 1 FROM course_classes c JOIN course_catalog cc ON cc.id=c.course_id
                         WHERE c.id=class_id AND c.guild_id=course_start_reminders.guild_id
                           AND c.scheduled_at=course_start_reminders.scheduled_at AND cc.active=1
                           AND c.status IN ('SCHEDULED','CHANGED','POSTPONED','WAITING_INSTRUCTOR'))
                         OR (offset_minutes=60 AND scheduled_at-?<=?)
                         OR (offset_minutes=30 AND scheduled_at-?<=?))""",
                (now, source_id, now, now, 30 * MINUTE, now, 5 * MINUTE),
            )
            rows = await self.database.fetchall(
                """SELECT c.* FROM course_classes c JOIN course_catalog cc ON cc.id=c.course_id
                   WHERE c.guild_id=? AND cc.active=1 AND c.scheduled_at>? AND c.scheduled_at<=?
                     AND c.status IN ('SCHEDULED','CHANGED','POSTPONED','WAITING_INSTRUCTOR')
                   ORDER BY c.scheduled_at,c.id""",
                (source_id, now, now + 60 * MINUTE),
            )
            for cls in rows:
                offset = _window(int(cls["scheduled_at"]), self.clock())
                if offset is None:
                    continue
                row = await self._claim(source_id, main_id, cls, offset)
                if row is not None:
                    await self._deliver(bot, source_guild, channel, role, row)
