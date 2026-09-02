from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import Callable
from datetime import datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import discord

from .config import Branding
from .database import Database
from .embeds import branded_embed
from .settings import SettingsService
from .time_utils import DEFAULT_TIMEZONE, utc_now_ms

LOGGER = logging.getLogger(__name__)
CHANNEL_SETTING = "course_start_reminder_channel_id"
CHANNEL_NAME = "avisos-de-cursos"
MINUTE = 60_000
MAX_ATTEMPTS = 5
ACTIVE_STATUSES = frozenset({"SCHEDULED", "CHANGED", "POSTPONED", "WAITING_INSTRUCTOR"})
COURSE_DISCORD_INVITE_URL = "https://discord.gg/KxjZ5agWak"
DAILY_ANNOUNCEMENT_MINUTE = 1
DAILY_COURSES_PER_EMBED = 5


def _staff_ids(cls, role: str) -> list[int]:
    value = cls[f"{role}_discord_id"]
    return list(dict.fromkeys(
        int(item) for item in str(value or "").split(",")
        if item.strip().isdigit() and int(item) > 0
    ))


def _staff_label(cls, role: str) -> str:
    ids = _staff_ids(cls, role)
    name = discord.utils.escape_markdown(
        discord.utils.escape_mentions(str(cls[f"{role}_name"] or ""))
    )
    mentions = " ".join(f"<@{item}>" for item in ids)
    if mentions:
        return mentions + (f" · {name[:100]}" if name else "")
    return name[:220] or "Aguardando confirmação"


def _class_staff_ids(classes) -> list[int]:
    return list(dict.fromkeys(
        item for cls in classes for role in ("instructor", "auxiliary")
        for item in _staff_ids(cls, role)
    ))


def _staff_content(ids: list[int]) -> str:
    return "\n🎖️ **Equipe de instrução:** " + " ".join(f"<@{item}>" for item in ids) if ids else ""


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
                      p.display_name AS instructor_name, p.discord_id AS instructor_discord_id,
                      COALESCE((SELECT GROUP_CONCAT(a.discord_id, ',')
                          FROM course_class_auxiliaries ca
                          JOIN course_instructor_profiles a ON a.id=ca.instructor_id AND a.guild_id=c.guild_id
                          WHERE ca.class_id=c.id), a.discord_id) AS auxiliary_discord_id,
                      COALESCE((SELECT GROUP_CONCAT(a.display_name, ', ')
                          FROM course_class_auxiliaries ca
                          JOIN course_instructor_profiles a ON a.id=ca.instructor_id AND a.guild_id=c.guild_id
                          WHERE ca.class_id=c.id), a.display_name) AS auxiliary_name
               FROM course_classes c JOIN course_catalog cc ON cc.id=c.course_id
               LEFT JOIN course_instructor_profiles p ON p.id=c.primary_instructor_id AND p.guild_id=c.guild_id
               LEFT JOIN course_instructor_profiles a ON a.id=c.auxiliary_instructor_id AND a.guild_id=c.guild_id
               WHERE c.guild_id=? AND c.id=?""",
            (source_id, class_id),
        )

    def _daily_context(self, timezone_name: str) -> tuple[str, int, int, str] | None:
        try:
            zone = ZoneInfo(timezone_name)
        except (ZoneInfoNotFoundError, ValueError):
            LOGGER.warning(
                "Invalid course announcement timezone=%s; using %s",
                timezone_name,
                DEFAULT_TIMEZONE,
            )
            zone = ZoneInfo(DEFAULT_TIMEZONE)
            timezone_name = DEFAULT_TIMEZONE
        local_now = datetime.fromtimestamp(self.clock() / 1000, zone)
        if local_now.hour == 0 and local_now.minute < DAILY_ANNOUNCEMENT_MINUTE:
            return None
        start = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=1)
        return (
            start.date().isoformat(),
            int(start.timestamp() * 1000),
            int(end.timestamp() * 1000),
            timezone_name,
        )

    async def _classes_for_day(self, source_id: int, start: int, end: int):
        return await self.database.fetchall(
            """SELECT c.*, cc.name AS course_name,
                      p.display_name AS instructor_name, p.discord_id AS instructor_discord_id,
                      COALESCE((SELECT GROUP_CONCAT(a.discord_id, ',')
                          FROM course_class_auxiliaries ca
                          JOIN course_instructor_profiles a ON a.id=ca.instructor_id AND a.guild_id=c.guild_id
                          WHERE ca.class_id=c.id), a.discord_id) AS auxiliary_discord_id,
                      COALESCE((SELECT GROUP_CONCAT(a.display_name, ', ')
                          FROM course_class_auxiliaries ca
                          JOIN course_instructor_profiles a ON a.id=ca.instructor_id AND a.guild_id=c.guild_id
                          WHERE ca.class_id=c.id), a.display_name) AS auxiliary_name
               FROM course_classes c JOIN course_catalog cc ON cc.id=c.course_id
               LEFT JOIN course_instructor_profiles p ON p.id=c.primary_instructor_id AND p.guild_id=c.guild_id
               LEFT JOIN course_instructor_profiles a ON a.id=c.auxiliary_instructor_id AND a.guild_id=c.guild_id
               WHERE c.guild_id=? AND cc.active=1 AND c.scheduled_at>=? AND c.scheduled_at<?
                 AND c.status IN ('SCHEDULED','CHANGED','POSTPONED','WAITING_INSTRUCTOR')
               ORDER BY c.scheduled_at,c.id""",
            (source_id, start, end),
        )

    async def _claim_daily(
        self,
        source_id: int,
        destination_id: int,
        local_date: str,
        timezone_name: str,
    ):
        now = self.clock()
        token = uuid4().hex
        async with self.database.transaction() as db:
            await db.execute(
                """INSERT OR IGNORE INTO course_daily_announcements
                   (guild_id,destination_guild_id,local_date,timezone,available_at,created_at,updated_at)
                   VALUES(?,?,?,?,?,?,?)""",
                (source_id, destination_id, local_date, timezone_name, now, now, now),
            )
            cursor = await db.execute(
                """UPDATE course_daily_announcements
                   SET status='PROCESSING',lease_until=?,lease_token=?,attempts=attempts+1,updated_at=?
                   WHERE guild_id=? AND destination_guild_id=? AND local_date=?
                     AND available_at<=? AND attempts<?
                     AND (status='PENDING' OR (status='PROCESSING' AND lease_until<=?))""",
                (
                    now + 2 * MINUTE,
                    token,
                    now,
                    source_id,
                    destination_id,
                    local_date,
                    now,
                    MAX_ATTEMPTS,
                    now,
                ),
            )
            if not cursor.rowcount:
                return None
            return await (
                await db.execute(
                    "SELECT * FROM course_daily_announcements WHERE lease_token=?", (token,)
                )
            ).fetchone()

    async def _finish_daily(self, row, status: str, *, message_id=None, error=None) -> None:
        if status == "PENDING" and int(row["attempts"]) >= MAX_ATTEMPTS:
            status = "FAILED"
        await self.database.execute(
            """UPDATE course_daily_announcements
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

    async def _renew_daily_lease(self, row, channel_id: int) -> bool:
        now = self.clock()
        async with self.database.transaction() as db:
            cursor = await db.execute(
                """UPDATE course_daily_announcements
                   SET channel_id=?,lease_until=?,updated_at=?
                   WHERE id=? AND status='PROCESSING' AND lease_token=?""",
                (channel_id, now + 2 * MINUTE, now, row["id"], row["lease_token"]),
            )
            return bool(cursor.rowcount)

    def _daily_embeds(self, source, classes, local_date: str, marker: str) -> list[discord.Embed]:
        date_label = datetime.strptime(local_date, "%Y-%m-%d").strftime("%d/%m/%Y")
        if not classes:
            embed = branded_embed(
                self.branding,
                title="🪖 CHOQUE • ORDEM DE INSTRUÇÃO DO DIA",
                description=f"**DATA OPERACIONAL:** {date_label}\n\n"
                "Nenhum curso está programado para hoje. Permaneça atento às novas ordens.",
            )
            embed.add_field(
                name="🔗 Discord de cursos", value=COURSE_DISCORD_INVITE_URL, inline=False
            )
            embed.set_footer(text=f"{marker} • parte 1")
            return [embed]

        embeds: list[discord.Embed] = []
        for index in range(0, len(classes), DAILY_COURSES_PER_EMBED):
            chunk = classes[index : index + DAILY_COURSES_PER_EMBED]
            page = index // DAILY_COURSES_PER_EMBED + 1
            total_pages = (len(classes) + DAILY_COURSES_PER_EMBED - 1) // DAILY_COURSES_PER_EMBED
            embed = branded_embed(
                self.branding,
                title="🪖 CHOQUE • ORDEM DE INSTRUÇÃO DO DIA",
                description=f"**DATA OPERACIONAL:** {date_label}\n"
                f"**MISSÕES DE INSTRUÇÃO:** {len(classes)}"
                + (f" • **PARTE {page}/{total_pages}**" if total_pages > 1 else "")
                + "\n\nApresente-se com antecedência e acompanhe possíveis alterações no cronograma.",
            )
            for position, cls in enumerate(chunk, start=index + 1):
                at = int(cls["scheduled_at"]) // 1000
                details = [
                    f"🕒 **Horário:** <t:{at}:F> • <t:{at}:R>",
                    "🎖️ **Aplicador:** "
                    + _staff_label(cls, "instructor"),
                    "🛡️ **Auxiliar:** "
                    + _staff_label(cls, "auxiliary"),
                ]
                voice_id = cls["voice_channel_id"]
                if voice_id and source.get_channel(int(voice_id)) is not None:
                    details.append(
                        f"📍 **Sala de instrução:** https://discord.com/channels/{source.id}/{int(voice_id)}"
                    )
                embed.add_field(
                    name=f"🎯 MISSÃO {position:02d} • {str(cls['course_name'])[:120]}",
                    value="\n".join(details)[:700],
                    inline=False,
                )
            embed.add_field(
                name="🔗 Discord de cursos", value=COURSE_DISCORD_INVITE_URL, inline=False
            )
            embed.set_footer(text=f"{marker} • parte {page}")
            embeds.append(embed)
        return embeds

    async def _deliver_daily(
        self,
        bot,
        source,
        channel,
        role,
        row,
        start: int,
        end: int,
    ) -> None:
        marker = f"Ordem diária {row['local_date']} • aviso #{row['id']}"
        try:
            if row["channel_id"] and int(row["channel_id"]) != channel.id:
                previous = channel.guild.get_channel(int(row["channel_id"]))
                if previous is not None:
                    await self._finish_daily(row, "FAILED", error="destination_changed")
                    return
            if not await self._renew_daily_lease(row, channel.id):
                return

            if row["payload_json"]:
                snapshot = json.loads(str(row["payload_json"]))
                embeds = [discord.Embed.from_dict(item) for item in snapshot["embeds"]]
                has_courses = bool(snapshot["has_courses"])
                staff_pages = snapshot.get("staff_pages", [[] for _ in embeds])
            else:
                classes = await self._classes_for_day(source.id, start, end)
                embeds = self._daily_embeds(source, classes, str(row["local_date"]), marker)
                has_courses = bool(classes)
                staff_pages = [
                    _class_staff_ids(classes[index:index + DAILY_COURSES_PER_EMBED])
                    for index in range(0, len(classes), DAILY_COURSES_PER_EMBED)
                ] or [[]]
                snapshot_json = json.dumps(
                    {
                        "has_courses": has_courses,
                        "embeds": [embed.to_dict() for embed in embeds],
                        "staff_pages": staff_pages,
                    },
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                await self.database.execute(
                    """UPDATE course_daily_announcements SET channel_id=?,payload_json=?
                       WHERE id=? AND lease_token=?""",
                    (channel.id, snapshot_json, row["id"], row["lease_token"]),
                )

            markers = {embed.footer.text for embed in embeds}
            recovered: dict[str, int] = {}
            if int(row["attempts"]) > 1 and row["channel_id"]:
                history_count = 0
                oldest = None
                async for message in channel.history(limit=100):
                    history_count += 1
                    oldest = message
                    if message.author.id != bot.user.id:
                        continue
                    for embed in message.embeds:
                        footer = embed.footer.text
                        if footer in markers:
                            recovered[str(footer)] = int(message.id)
                if (
                    history_count == 100
                    and (
                        oldest is None
                        or int(oldest.created_at.timestamp() * 1000) >= int(row["created_at"])
                    )
                    and len(recovered) < len(embeds)
                ):
                    await self._finish_daily(row, "FAILED", error="delivery_recovery_history_bound")
                    LOGGER.warning("Daily course announcement recovery ambiguous id=%s", row["id"])
                    return

            message_ids = dict(recovered)
            for page, embed in enumerate(embeds, start=1):
                footer = str(embed.footer.text)
                if footer in recovered:
                    continue
                if not await self._renew_daily_lease(row, channel.id):
                    return
                mention_role = has_courses and page == 1
                staff_ids = staff_pages[page - 1]
                message = await asyncio.wait_for(
                    channel.send(
                        content=f"━━━━━━━━━━━━  **ORDEM DO DIA • {page}/{len(embeds)}**  ━━━━━━━━━━━━"
                        + _staff_content(staff_ids)
                        + (f"\n<@&{role.id}>" if mention_role else ""),
                        embed=embed,
                        allowed_mentions=discord.AllowedMentions(
                            everyone=False,
                            users=[discord.Object(id=item) for item in staff_ids],
                            roles=[role] if mention_role else [],
                            replied_user=False,
                        ),
                    ),
                    timeout=20,
                )
                message_ids[footer] = int(message.id)
                await self.database.execute(
                    """UPDATE course_daily_announcements
                       SET message_ids_json=?,lease_until=?,updated_at=?
                       WHERE id=? AND lease_token=?""",
                    (
                        json.dumps(message_ids, ensure_ascii=False, separators=(",", ":")),
                        self.clock() + 2 * MINUTE,
                        self.clock(),
                        row["id"],
                        row["lease_token"],
                    ),
                )
            final_message_id = message_ids.get(str(embeds[-1].footer.text))
            await self._finish_daily(row, "SENT", message_id=final_message_id)
        except (discord.DiscordException, TimeoutError, OSError) as exc:
            if isinstance(exc, discord.NotFound):
                self._deleted_channels.add(channel.id)
                self._channels.pop(channel.guild.id, None)
                await self.database.execute(
                    """UPDATE course_daily_announcements SET channel_id=NULL
                       WHERE id=? AND lease_token=?""",
                    (row["id"], row["lease_token"]),
                )
            await self._finish_daily(row, "PENDING", error=type(exc).__name__)
            LOGGER.warning(
                "Daily course announcement deferred id=%s error=%s",
                row["id"],
                type(exc).__name__,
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
                value=_staff_label(cls, "instructor"),
            )
            embed.add_field(
                name="Auxiliar", value=_staff_label(cls, "auxiliary")
            )
            embed.add_field(name="Discord de cursos", value=COURSE_DISCORD_INVITE_URL, inline=False)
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
            latest = await self._class(source.id, int(row["class_id"]))
            if not self._eligible(latest, int(row["scheduled_at"]), int(row["offset_minutes"])):
                await self._finish(row, "SKIPPED", error="class_or_window_changed")
                return
            if _class_staff_ids([latest]) != _class_staff_ids([cls]):
                await self._finish(row, "PENDING", error="staff_changed")
                return
            staff_ids = _class_staff_ids([cls])
            message = await asyncio.wait_for(
                channel.send(
                    content=f"<@&{role.id}>" + _staff_content(staff_ids),
                    embed=embed,
                    allowed_mentions=discord.AllowedMentions(
                        everyone=False, users=[discord.Object(id=item) for item in staff_ids],
                        roles=[role], replied_user=False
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
        start_enabled = bool(
            await self.settings.get(source_guild.id, "course_start_reminders_enabled", False)
        )
        daily_enabled = bool(
            await self.settings.get(source_guild.id, "course_daily_announcements_enabled", False)
        )
        if not (start_enabled or daily_enabled):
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
            if daily_enabled:
                try:
                    timezone_name = str(
                        await self.settings.get(source_id, "timezone", DEFAULT_TIMEZONE)
                        or DEFAULT_TIMEZONE
                    )
                    daily = self._daily_context(timezone_name)
                    if daily is not None:
                        local_date, day_start, day_end, resolved_timezone = daily
                        await self.database.execute(
                            """UPDATE course_daily_announcements
                               SET status='FAILED',updated_at=?,lease_until=NULL,lease_token=NULL,
                                   last_error='attempt_limit'
                               WHERE guild_id=? AND status='PROCESSING' AND attempts>=?
                                 AND lease_until<=?""",
                            (now, source_id, MAX_ATTEMPTS, now),
                        )
                        daily_row = await self._claim_daily(
                            source_id, main_id, local_date, resolved_timezone
                        )
                        if daily_row is not None:
                            await self._deliver_daily(
                                bot,
                                source_guild,
                                channel,
                                role,
                                daily_row,
                                day_start,
                                day_end,
                            )
                except Exception:
                    # A daily bulletin fault must not interrupt the private
                    # staffing queue or the 60/30/5 minute reminders.
                    LOGGER.exception(
                        "Daily course announcement dispatch failed guild=%s", source_id
                    )
            if not start_enabled:
                return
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
