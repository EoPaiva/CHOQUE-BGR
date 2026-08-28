from __future__ import annotations

import logging

import discord
from discord.ext import commands

from cogs.config_ui import branded_embed

LOGGER = logging.getLogger(__name__)


class ActivityEvents(commands.Cog):
    """Capture lightweight activity signals and durable departure alerts."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def _record(self, guild_id: int, discord_id: int, event_type: str, source: str) -> None:
        try:
            await self.bot.services.activity.record_event(
                guild_id, discord_id, event_type, source=source
            )
        except Exception:
            LOGGER.exception("Falha ao registrar sinal %s/%s", guild_id, discord_id)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None:
            return
        await self._record(message.guild.id, message.author.id, "MESSAGE", "DISCORD_MESSAGE")
        await self._record(message.guild.id, message.author.id, "RELEVANT", "DISCORD_MESSAGE")

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction) -> None:
        if interaction.guild is None or interaction.user.bot:
            return
        await self._record(
            interaction.guild.id, interaction.user.id, "INTERACTION", "DISCORD_INTERACTION"
        )
        await self._record(
            interaction.guild.id, interaction.user.id, "RELEVANT", "DISCORD_INTERACTION"
        )

    @commands.Cog.listener()
    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        if member.bot or before.channel == after.channel:
            return
        await self._record(member.guild.id, member.id, "VOICE", "DISCORD_VOICE_STATE")
        await self._record(member.guild.id, member.id, "RELEVANT", "DISCORD_VOICE_STATE")

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        if member.bot or getattr(self.bot, "check_mode", False):
            return
        now = self.bot.services.activity.clock()
        row = await self.bot.services.database.fetchone(
            """
            SELECT m.id, m.discord_id, m.mta_nick, m.status, r.name AS rank_name
            FROM members m LEFT JOIN ranks r ON r.id=m.rank_id
            WHERE m.guild_id=? AND m.discord_id=?
            """,
            (member.guild.id, member.id),
        )
        if not row:
            return
        await self.bot.services.audit.record(
            member.guild.id,
            "REGISTERED_MEMBER_LEFT_SERVER",
            target_id=member.id,
            after={"member_id": int(row["id"]), "status": str(row["status"])},
            reason="Membro cadastrado saiu da guild; registro preservado.",
        )
        async with self.bot.services.database.transaction() as connection:
            cursor = await connection.execute(
                """
                INSERT OR IGNORE INTO member_departure_alerts(
                    guild_id, member_id, discord_id, mta_nick, rank_name,
                    status_snapshot, left_at, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    member.guild.id,
                    int(row["id"]),
                    member.id,
                    row["mta_nick"],
                    row["rank_name"],
                    str(row["status"]),
                    now,
                    now,
                    now,
                ),
            )
            if cursor.rowcount == 0:
                return
            alert_id = int(cursor.lastrowid)
        channel_id = await self.bot.services.settings.get(
            member.guild.id, "member_departure_alert_channel_id"
        )
        channel = member.guild.get_channel(int(channel_id)) if channel_id else None
        if not isinstance(channel, discord.TextChannel):
            return
        embed = branded_embed(
            self.bot.config.branding,
            title="🚪 Membro cadastrado saiu do servidor",
            description=(
                f"**MTA:** {row['mta_nick'] or '—'}\n"
                f"**Discord:** <@{member.id}> (`{member.id}`)\n"
                f"**Patente:** {row['rank_name'] or '—'}\n"
                f"**Status no cadastro:** {row['status']}\n\n"
                "O cadastro e o histórico permanecem preservados."
            ),
        )
        try:
            sent = await channel.send(embed=embed)
        except (discord.Forbidden, discord.HTTPException) as exc:
            await self.bot.services.database.execute(
                "UPDATE member_departure_alerts SET delivery_status='FAILED', delivery_error=?, updated_at=? WHERE id=?",
                (str(exc)[:500], self.bot.services.activity.clock(), alert_id),
            )
            await self.bot.services.audit.record(
                member.guild.id,
                "MEMBER_DEPARTURE_ALERT_FAILED",
                target_id=member.id,
                reason=str(exc),
            )
            return
        await self.bot.services.database.execute(
            """
            UPDATE member_departure_alerts
            SET channel_id=?, message_id=?, delivery_status='DELIVERED',
                delivery_error=NULL, updated_at=? WHERE id=?
            """,
            (channel.id, sent.id, self.bot.services.activity.clock(), alert_id),
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ActivityEvents(bot))
