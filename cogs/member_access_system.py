"""Public, observational entry and exit notices for every guild member."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

import discord
from discord.ext import commands

from choque.member_access import MemberAccessService, MemberVisit, describe_duration
from choque.time_utils import discord_timestamp, utc_now_ms

LOGGER = logging.getLogger(__name__)
GRAPHITE = discord.Color(0x444B54)
RECENT_ACCOUNT_MS = 7 * 24 * 60 * 60 * 1000


def _timestamp(value: datetime | None) -> int | None:
    return int(value.timestamp() * 1000) if value is not None else None


def _date(value: int | None) -> str:
    return discord_timestamp(value, "f") if value is not None else "Indisponível"


def build_access_embed(
    member: discord.Member, visit: MemberVisit, *, joined: bool, observed_at: int
) -> discord.Embed:
    """Build a compact notice; account recency is informational only."""
    username = discord.utils.escape_mentions(discord.utils.escape_markdown(member.name))
    title = "Entrada no servidor" if joined else "Saída do servidor"
    embed = discord.Embed(
        title=title,
        description=f"<@{member.id}> · **{username}** · ID `{member.id}`",
        color=GRAPHITE,
        timestamp=datetime.fromtimestamp(observed_at / 1000, UTC),
    )
    avatar = getattr(getattr(member, "display_avatar", None), "url", None)
    if avatar:
        embed.set_thumbnail(url=str(avatar))

    created_at = _timestamp(member.created_at)
    account_age = max(0, observed_at - created_at) if created_at is not None else None
    account_detail = f"{_date(created_at)} · {describe_duration(account_age)}"
    if account_age is not None and account_age < RECENT_ACCOUNT_MS:
        account_detail += "\nConta recente (informativo)"
    embed.add_field(name="Conta criada", value=account_detail, inline=False)
    embed.add_field(name="Entrada", value=_date(visit.last_joined_at), inline=True)
    if not joined:
        embed.add_field(name="Saída", value=_date(visit.last_left_at), inline=True)
        embed.add_field(name="Permanência", value=describe_duration(visit.stay_ms), inline=True)
    member_count = getattr(member.guild, "member_count", None)
    embed.add_field(
        name="Total de membros",
        value=str(member_count) if member_count is not None else "Indisponível",
        inline=True,
    )
    embed.add_field(name="Passagens", value=str(visit.visit_count), inline=True)
    embed.add_field(name="Reentrada", value="Sim" if visit.is_reentry else "Não", inline=True)
    if joined and visit.is_reentry:
        embed.add_field(
            name="Última saída",
            value=_date(visit.previous_left_at),
            inline=True,
        )
    return embed


class MemberAccessSystem(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.settings = bot.services.settings
        self.history = MemberAccessService(bot.services.database)

    async def _send(self, member: discord.Member, visit: MemberVisit, *, joined: bool) -> None:
        setting_key = "member_entry_channel_id" if joined else "member_exit_channel_id"
        channel_id = await self.settings.get(member.guild.id, setting_key)
        if not channel_id:
            return
        try:
            channel = member.guild.get_channel(int(channel_id))
        except (TypeError, ValueError):
            LOGGER.warning("Canal de acesso inválido guild=%s key=%s", member.guild.id, setting_key)
            return
        if channel is None or not callable(getattr(channel, "send", None)):
            LOGGER.warning(
                "Canal de acesso indisponível guild=%s id=%s", member.guild.id, channel_id
            )
            return
        await channel.send(
            embed=build_access_embed(member, visit, joined=joined, observed_at=utc_now_ms()),
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if self.bot.check_mode:
            return
        try:
            visit = await self.history.joined(
                member.guild.id, member.id, member.name, _timestamp(member.joined_at)
            )
            if visit is not None:
                await self._send(member, visit, joined=True)
        except Exception:
            LOGGER.exception(
                "Falha ao registrar entrada guild=%s membro=%s", member.guild.id, member.id
            )

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        if self.bot.check_mode:
            return
        try:
            visit = await self.history.left(
                member.guild.id, member.id, member.name, _timestamp(member.joined_at)
            )
            if visit is not None:
                await self._send(member, visit, joined=False)
        except Exception:
            LOGGER.exception(
                "Falha ao registrar saída guild=%s membro=%s", member.guild.id, member.id
            )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(MemberAccessSystem(bot))
