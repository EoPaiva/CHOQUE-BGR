from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, cast

import discord
from discord.ext import commands

from choque.blacklist import BLACKLIST_CHANNEL_SETTING_KEY, BLACKLIST_ROLE_SETTING_KEY

LOGGER = logging.getLogger(__name__)
BLACKLIST_ROLE_NAME = "Blacklist"
BLACKLIST_CHANNEL_NAME = "blacklist-avisos"


class BlacklistSystem(commands.Cog):
    """Provisiona proteção de blacklist e reconcilia saídas do servidor principal."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = cast("ChoqueBot", bot)
        self.services = self.bot.services
        self._startup_done: set[int] = set()

    async def _is_principal(self, guild: discord.Guild) -> bool:
        configured_source = await self.services.settings.get(
            guild.id, "identity_source_guild_id"
        )
        if configured_source and int(configured_source) != guild.id:
            return False
        if self.bot.guild_id and guild.id != int(self.bot.guild_id):
            return False
        return True

    async def _ensure_role(self, guild: discord.Guild) -> discord.Role:
        configured = await self.services.settings.get(guild.id, BLACKLIST_ROLE_SETTING_KEY)
        role = guild.get_role(int(configured)) if configured else None
        if role is None:
            role = discord.utils.find(
                lambda item: item.name.casefold() == BLACKLIST_ROLE_NAME.casefold(),
                guild.roles,
            )
        if role is None:
            role = await guild.create_role(
                name=BLACKLIST_ROLE_NAME,
                permissions=discord.Permissions.none(),
                mentionable=False,
                hoist=False,
                reason="Provisionamento idempotente da proteção de blacklist",
            )
        if configured != role.id:
            await self.services.settings.set(
                guild.id, BLACKLIST_ROLE_SETTING_KEY, role.id, self.bot.user.id if self.bot.user else None
            )
            await self.services.audit.record(
                guild.id,
                "BLACKLIST_ROLE_CONFIGURED",
                actor_id=self.bot.user.id if self.bot.user else None,
                after={"role_id": role.id, "name": role.name},
            )
        return role

    async def _ensure_channel(self, guild: discord.Guild) -> discord.TextChannel:
        configured = await self.services.settings.get(guild.id, BLACKLIST_CHANNEL_SETTING_KEY)
        channel = guild.get_channel(int(configured)) if configured else None
        if not isinstance(channel, discord.TextChannel):
            channel = discord.utils.find(
                lambda item: item.name == BLACKLIST_CHANNEL_NAME,
                guild.text_channels,
            )
        if channel is None:
            channel = await guild.create_text_channel(
                BLACKLIST_CHANNEL_NAME,
                topic="Avisos automáticos de membros cadastrados que deixaram o servidor principal.",
                reason="Provisionamento idempotente do canal de blacklist",
            )
        if configured != channel.id:
            await self.services.settings.set(
                guild.id, BLACKLIST_CHANNEL_SETTING_KEY, channel.id, self.bot.user.id if self.bot.user else None
            )
            await self.services.audit.record(
                guild.id,
                "BLACKLIST_CHANNEL_CONFIGURED",
                actor_id=self.bot.user.id if self.bot.user else None,
                after={"channel_id": channel.id, "name": channel.name},
            )
        return channel

    async def _snapshot_member_ids(self, guild: discord.Guild) -> set[int]:
        if guild.member_count is None:
            raise RuntimeError("Discord não informou a contagem total da guild.")
        ids: set[int] = set()
        async for member in guild.fetch_members(limit=None):
            ids.add(int(member.id))
        if not ids:
            raise RuntimeError("Discord retornou snapshot vazio para guild não vazia.")
        if len(ids) < int(guild.member_count):
            raise RuntimeError(
                f"Snapshot Discord incompleto: {len(ids)} de {guild.member_count} membros."
            )
        return ids

    @staticmethod
    async def _confirm_absent(guild: discord.Guild, discord_id: int) -> bool:
        try:
            await guild.fetch_member(discord_id)
        except discord.NotFound:
            return True
        return False

    async def _apply_blacklist_role(self, member: discord.Member) -> None:
        if not await self.services.blacklist.is_blacklisted(member.guild.id, member.id):
            return
        role_id = await self.services.settings.get(member.guild.id, BLACKLIST_ROLE_SETTING_KEY)
        role = member.guild.get_role(int(role_id)) if role_id else None
        if role is None or role in member.roles:
            return
        try:
            await member.add_roles(role, reason="Membro em blacklist: ingresso operacional bloqueado")
        except (discord.Forbidden, discord.HTTPException):
            LOGGER.exception("Falha ao aplicar cargo Blacklist ao membro %s", member.id)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if self.bot.check_mode or member.bot or not await self._is_principal(member.guild):
            return
        await self._apply_blacklist_role(member)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        if self.bot.check_mode or member.bot or not await self._is_principal(member.guild):
            return
        registered = await self.services.database.fetchone(
            "SELECT status FROM members WHERE guild_id=? AND discord_id=?",
            (member.guild.id, member.id),
        )
        if registered is None or str(registered["status"]) == "DISMISSED":
            return
        actor_id = self.bot.user.id if self.bot.user else member.guild.owner_id
        try:
            await self.services.blacklist.apply_departure(
                member.guild.id,
                member.id,
                actor_id=int(actor_id),
                source="DISCORD_MEMBER_REMOVE",
            )
        except Exception:
            LOGGER.exception(
                "Falha ao exonerar e incluir em blacklist o membro removido %s",
                member.id,
            )

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        if self.bot.check_mode:
            return
        # The complete member snapshot is intentionally deferred.  It is the
        # heaviest startup Discord operation and must not race panel recovery
        # and career/ticket reconciliation after a reconnect.
        await asyncio.sleep(15)
        for guild in self.bot.guilds:
            if guild.id in self._startup_done or not await self._is_principal(guild):
                continue
            self._startup_done.add(guild.id)
            if not await self.services.settings.get(guild.id, "blacklist_auto_scan_enabled", True):
                continue
            try:
                await self._ensure_role(guild)
                await self._ensure_channel(guild)
                observed = await self._snapshot_member_ids(guild)
                actor_id = self.bot.user.id if self.bot.user else guild.owner_id

                async def confirm_absent(
                    discord_id: int, target_guild: discord.Guild = guild
                ) -> bool:
                    return await self._confirm_absent(target_guild, discord_id)

                summary = await self.services.blacklist.scan_departed(
                    guild.id,
                    observed,
                    actor_id=int(actor_id),
                    expected_member_count=guild.member_count,
                    confirm_absent=confirm_absent,
                )
                LOGGER.info(
                    "Reconciliação de saídas guild=%s verificados=%s exonerados=%s já_blacklist=%s falhas=%s",
                    guild.id,
                    summary.checked,
                    summary.exonerated,
                    summary.already_blacklisted,
                    summary.failed,
                )
            except (discord.Forbidden, discord.HTTPException, RuntimeError):
                LOGGER.exception("Reconciliação de blacklist abortada para guild %s", guild.id)
            except Exception:
                LOGGER.exception("Falha na reconciliação de blacklist para guild %s", guild.id)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(BlacklistSystem(bot))


if TYPE_CHECKING:
    from choque.bot import ChoqueBot
