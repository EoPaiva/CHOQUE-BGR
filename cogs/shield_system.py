"""Discord effects for the metadata-only CHOQUE Account/Raid Shield.

No moderation is performed in check mode. Message analysis is opt-in because
Discord's privileged Message Content intent must also be enabled in the portal.
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, cast

import discord
from discord.ext import commands, tasks

from choque.shield_engine import (
    JoinObservation,
    MessageObservation,
    ShieldConfig,
    ShieldEngine,
    signature_for,
)
from choque.shield_store import ShieldStore
from choque.time_utils import discord_timestamp, utc_now_ms
from cogs.shield_panel import ShieldIncidentView, ShieldPanelView

LOGGER = logging.getLogger(__name__)
PANEL_TYPE = "CHOQUE_SECURITY"
SYSTEM_NAME = "ᴄᴇʀʙᴇʀᴜꜱ"
COLOR_OPERATIONAL = 0x1F8B4C
COLOR_ATTENTION = 0xD99A2B
COLOR_ALERT = 0xB4232C
MAX_CLEANUP_COPIES = 8
MAX_HISTORY_CHANNELS = 3
MAX_HISTORY_PER_CHANNEL = 15
QUARANTINE_DAYS = 27


def build_cerberus_panel_embed(
    *,
    account_operational: bool,
    raid_enabled: bool,
    raid_active: bool,
    quarantine_count: int,
    open_incident_count: int,
    recent_incident_count: int,
    recent_removed_count: int,
) -> discord.Embed:
    """Build the military security status board without changing control semantics."""
    if raid_active:
        color = COLOR_ALERT
    elif open_incident_count or quarantine_count:
        color = COLOR_ATTENTION
    else:
        color = COLOR_OPERATIONAL

    account_status = (
        "🟢 **OPERACIONAL**\nAnálise comportamental em prontidão."
        if account_operational
        else "⚪ **AGUARDANDO ATIVAÇÃO**\nMessage Content ou configuração pendente."
    )
    if raid_active:
        raid_status = "🔴 **NÍVEL DE ALERTA**\nProtocolo de contenção em execução."
    elif raid_enabled:
        raid_status = "🟢 **VIGILÂNCIA ATIVA**\nMonitoramento de entradas em prontidão."
    else:
        raid_status = "⚪ **FORA DE SERVIÇO**\nMonitoramento antirraid desativado."

    embed = discord.Embed(
        title=f"🛡️ {SYSTEM_NAME}",
        description=(
            "**CENTRAL DE DEFESA E INTELIGÊNCIA**\n"
            "`ESTADO-MAIOR • SEGURANÇA DIGITAL`\n\n"
            "Vigilância contínua, contenção preventiva e resposta coordenada a ameaças."
        ),
        color=color,
    )
    embed.add_field(name="◈ DEFESA DE CONTAS", value=account_status, inline=True)
    embed.add_field(name="◈ PROTOCOLO ANTIRRAID", value=raid_status, inline=True)
    embed.add_field(
        name="🔒 CUSTÓDIA DE SEGURANÇA",
        value=f"**{quarantine_count:02d}** sob quarentena",
        inline=True,
    )
    embed.add_field(
        name="🚨 OCORRÊNCIAS ATIVAS",
        value=f"**{open_incident_count:02d}** aguardando revisão",
        inline=True,
    )
    embed.add_field(
        name="📡 BOLETIM OPERACIONAL • 24H",
        value=(
            f"Ameaças registradas: **{recent_incident_count}**\n"
            f"Conteúdos neutralizados: **{recent_removed_count}**"
        ),
        inline=False,
    )
    embed.set_footer(
        text=f"{SYSTEM_NAME} • VIGILÂNCIA PERMANENTE • ACESSO RESTRITO"
    )
    return embed


async def _report_modal_failure(interaction: discord.Interaction) -> None:
    message = "A configuração não foi concluída. Verifique a Central antes de tentar novamente."
    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)


class ShieldSettingsView(discord.ui.View):
    def __init__(self, controller: ShieldSystem) -> None:
        super().__init__(timeout=180)
        self.controller = controller

    @discord.ui.button(label="Alternar Defesa de Contas", style=discord.ButtonStyle.primary)
    async def account_toggle(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self.controller.handle_action(interaction, "account_toggle")

    @discord.ui.button(label="Alternar Protocolo Antirraid", style=discord.ButtonStyle.secondary)
    async def raid_monitor_toggle(
        self, interaction: discord.Interaction, _: discord.ui.Button
    ) -> None:
        await self.controller.handle_action(interaction, "raid_monitor_toggle")

    @discord.ui.button(label="Ajustar limiares", style=discord.ButtonStyle.secondary)
    async def tune(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        if interaction.guild is None:
            await interaction.response.send_message(
                "Ação disponível apenas no servidor.", ephemeral=True
            )
            return
        config = await self.controller._config(interaction.guild.id)
        await interaction.response.send_modal(ShieldTuneModal(self.controller, config))

    @discord.ui.button(label="Política de proteção", style=discord.ButtonStyle.secondary)
    async def policy(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        if interaction.guild is None:
            await interaction.response.send_message(
                "Ação disponível apenas no servidor.", ephemeral=True
            )
            return
        config = await self.controller._config(interaction.guild.id)
        await interaction.response.send_modal(ShieldPolicyModal(self.controller, config))


class ShieldTuneModal(discord.ui.Modal, title=f"{SYSTEM_NAME} • Parâmetros de Defesa"):
    def __init__(self, controller: ShieldSystem, config: dict[str, object]) -> None:
        super().__init__(timeout=180)
        self.controller = controller
        self.window = discord.ui.TextInput(
            label="Janela de mensagens (5-180 s)",
            default=str(config["shield_account_window_seconds"]),
        )
        self.messages = discord.ui.TextInput(
            label="Mensagens semelhantes (2-8)",
            default=str(config["shield_account_message_threshold"]),
        )
        self.channels = discord.ui.TextInput(
            label="Canais distintos (2-8)",
            default=str(config["shield_account_cross_channel_threshold"]),
        )
        self.risk = discord.ui.TextInput(
            label="Pontuação mínima (50-100)",
            default=str(config["shield_account_risk_threshold"]),
        )
        self.joins = discord.ui.TextInput(
            label="Entradas para raid (5-64)",
            default=str(config["shield_raid_join_threshold"]),
        )
        for field in (self.window, self.messages, self.channels, self.risk, self.joins):
            self.add_item(field)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        try:
            await self.controller.handle_tuning_modal(interaction, self)
        except Exception:
            LOGGER.exception("Falha ao salvar limiares do CHOQUE Security")
            await _report_modal_failure(interaction)


class ShieldPolicyModal(discord.ui.Modal, title=f"{SYSTEM_NAME} • Protocolo Operacional"):
    def __init__(self, controller: ShieldSystem, config: dict[str, object]) -> None:
        super().__init__(timeout=180)
        self.controller = controller
        fields = (
            (
                "observation",
                "Observação pós-liberação (1-168 h)",
                "shield_account_observation_hours",
            ),
            ("new_account", "Conta recente no raid (1-168 h)", "shield_raid_new_account_hours"),
            ("duration", "Duração do Raid Mode (1-1440 min)", "shield_raid_mode_minutes"),
            (
                "links",
                "Bloquear links de novos membros (0/1)",
                "shield_raid_block_new_account_links",
            ),
            (
                "attachments",
                "Bloquear anexos de novos membros (0/1)",
                "shield_raid_block_new_account_attachments",
            ),
        )
        for name, label, key in fields:
            value = int(config[key]) if isinstance(config[key], bool) else config[key]
            field = discord.ui.TextInput(label=label, default=str(value))
            setattr(self, name, field)
            self.add_item(field)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        try:
            await self.controller.handle_policy_modal(interaction, self)
        except Exception:
            LOGGER.exception("Falha ao salvar política do CHOQUE Security")
            await _report_modal_failure(interaction)


class ShieldSystem(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = cast("ChoqueBot", bot)
        self.services = self.bot.services
        self.store = ShieldStore(self.services.database)
        self._engines: dict[int, ShieldEngine] = {}
        self._engine_config: dict[int, ShieldConfig] = {}
        self._settings: dict[int, tuple[int, dict[str, object]]] = {}
        self._quarantines: dict[tuple[int, int], tuple[int, object]] = {}
        self._raids: dict[int, tuple[int, object]] = {}
        self._initialized_guilds: set[int] = set()
        # Fixed lock stripes avoid unbounded per-user/per-incident lock maps.
        self._incident_locks = [asyncio.Lock() for _ in range(128)]
        self._card_locks = [asyncio.Lock() for _ in range(64)]
        self._action_locks = [asyncio.Lock() for _ in range(64)]
        self._panel_lock = asyncio.Lock()
        self._central_lock = asyncio.Lock()
        self._panel_refresh_at: dict[int, int] = {}
        self._card_refresh_at: dict[int, int] = {}
        self.bot.add_view(ShieldPanelView(self))
        if not self.bot.check_mode:
            self.maintenance.start()

    def cog_unload(self) -> None:
        self.maintenance.cancel()

    async def _config(self, guild_id: int) -> dict[str, object]:
        now = utc_now_ms()
        cached = self._settings.get(guild_id)
        if cached and now - cached[0] < 30_000:
            return cached[1]
        keys = (
            "shield_central_channel_id",
            "shield_account_enabled",
            "shield_raid_enabled",
            "shield_account_window_seconds",
            "shield_account_message_threshold",
            "shield_account_cross_channel_threshold",
            "shield_account_risk_threshold",
            "shield_account_observation_hours",
            "shield_raid_join_window_seconds",
            "shield_raid_join_threshold",
            "shield_raid_new_account_hours",
            "shield_raid_mode_minutes",
            "shield_raid_block_new_account_links",
            "shield_raid_block_new_account_attachments",
        )
        values = {key: await self.services.settings.get(guild_id, key) for key in keys}
        self._settings[guild_id] = (now, values)
        engine_config = ShieldConfig(
            message_window_seconds=float(values["shield_account_window_seconds"]),
            join_window_seconds=float(values["shield_raid_join_window_seconds"]),
            young_account_seconds=float(values["shield_raid_new_account_hours"]) * 3600,
            message_min_similar=int(values["shield_account_message_threshold"]),
            message_min_channels=int(values["shield_account_cross_channel_threshold"]),
            raid_min_joins=int(values["shield_raid_join_threshold"]),
            score_threshold=int(values["shield_account_risk_threshold"]),
        )
        if self._engine_config.get(guild_id) != engine_config:
            self._engines[guild_id] = ShieldEngine(engine_config)
            self._engine_config[guild_id] = engine_config
        return values

    async def _raid(self, guild_id: int):
        now = utc_now_ms()
        cached = self._raids.get(guild_id)
        if cached and now - cached[0] < 5_000:
            return cached[1]
        row = await self.store.get_raid_state(guild_id)
        self._raids[guild_id] = (now, row)
        return row

    async def _quarantine(self, guild_id: int, user_id: int):
        key = (guild_id, user_id)
        now = utc_now_ms()
        cached = self._quarantines.get(key)
        if cached and now - cached[0] < 5_000:
            return cached[1]
        row = await self.store.get_quarantine(guild_id, user_id)
        self._quarantines[key] = (now, row)
        return row

    def _invalidate_quarantine(self, guild_id: int, user_id: int) -> None:
        self._quarantines.pop((guild_id, user_id), None)

    async def _security_roles(self, guild: discord.Guild) -> list[discord.Role]:
        roles: list[discord.Role] = []
        for role in guild.roles:
            if role.id == guild.default_role.id:
                continue
            grants = await self.services.permissions.permissions_for(
                guild.id, (role.id,), is_discord_admin=role.permissions.administrator
            )
            if "security.manage" in grants or "*" in grants:
                roles.append(role)
        return roles

    async def _central_is_private(
        self,
        guild: discord.Guild,
        channel: discord.TextChannel,
        authorized_roles: list[discord.Role],
    ) -> bool:
        if channel.guild.id != guild.id:
            return False
        authorized = {role.id for role in authorized_roles}
        bot_role_ids = {role.id for role in guild.me.roles if role.managed} if guild.me else set()
        for role in guild.roles:
            if not channel.permissions_for(role).view_channel:
                continue
            if role.id == guild.default_role.id:
                return False
            if role.id not in authorized and role.id not in bot_role_ids:
                return False
        # A role-level grant can be overridden by an individual RBAC deny.
        # Never publish incident details when the member cache cannot prove
        # who can effectively read the channel.
        if not guild.chunked:
            return False
        checked_members: set[int] = set()
        for member in guild.members:
            if guild.me and member.id == guild.me.id:
                continue
            checked_members.add(member.id)
            if channel.permissions_for(
                member
            ).view_channel and not await self.services.permissions.has(member, "security.manage"):
                return False
        for target, overwrite in channel.overwrites.items():
            if not isinstance(target, discord.Member) or overwrite.view_channel is not True:
                continue
            if guild.me and target.id == guild.me.id:
                continue
            if target.id not in checked_members and not await self.services.permissions.has(
                target, "security.manage"
            ):
                return False
        return True

    async def _central(self, guild: discord.Guild) -> discord.TextChannel | None:
        async with self._central_lock:
            return await self._central_unlocked(guild)

    async def _central_unlocked(self, guild: discord.Guild) -> discord.TextChannel | None:
        roles = await self._security_roles(guild)
        configured = await self.services.settings.get(guild.id, "shield_central_channel_id")
        if configured:
            channel = guild.get_channel(int(configured))
            if isinstance(channel, discord.TextChannel):
                if await self._central_is_private(guild, channel, roles):
                    return channel
                LOGGER.error("Central de Segurança configurada não é privada na guild %s", guild.id)
                return None
            LOGGER.error("Central de Segurança configurada não encontrada na guild %s", guild.id)
            return None
        existing = discord.utils.get(guild.text_channels, name="central-de-seguranca")
        if existing is not None:
            if not await self._central_is_private(guild, existing, roles):
                LOGGER.error("Central de Segurança existente não é privada na guild %s", guild.id)
                return None
            await self.services.settings.set(
                guild.id, "shield_central_channel_id", existing.id, None
            )
            return existing
        # Fail closed if no authorized role can be made a reader.
        me = guild.me
        if not roles or me is None or not me.guild_permissions.manage_channels:
            LOGGER.warning("Central não provisionada: sem perfil administrativo ou manage_channels")
            return None
        overwrites: dict[discord.Role | discord.Member, discord.PermissionOverwrite] = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            me: discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                read_message_history=True,
                create_private_threads=True,
                send_messages_in_threads=True,
                manage_threads=True,
            ),
        }
        for role in roles:
            overwrites[role] = discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                read_message_history=True,
                send_messages_in_threads=True,
                manage_threads=True,
            )
        try:
            channel = await guild.create_text_channel(
                "central-de-seguranca",
                overwrites=overwrites,
                topic=f"{SYSTEM_NAME} • inteligência, incidentes e custódia; acesso restrito",
                reason=f"Central privada do {SYSTEM_NAME}",
            )
        except discord.DiscordException:
            LOGGER.exception("Falha ao provisionar Central de Segurança na guild %s", guild.id)
            return None
        if not await self._central_is_private(guild, channel, roles):
            LOGGER.error(
                "Central recém-provisionada não passou na verificação de privacidade na guild %s",
                guild.id,
            )
            return None
        await self.services.settings.set(guild.id, "shield_central_channel_id", channel.id, None)
        self._settings.pop(guild.id, None)
        return channel

    async def _panel_embed(self, guild: discord.Guild) -> discord.Embed:
        config = await self._config(guild.id)
        active = await self.store.list_active_quarantines(guild.id)
        incidents = await self.store.list_open_incidents(guild.id)
        raid = await self._raid(guild.id)
        recent = await self.services.database.fetchone(
            """SELECT COUNT(*) AS incident_count, COALESCE(SUM(removed_count),0) AS removed
               FROM shield_incidents WHERE guild_id=? AND created_at>=?""",
            (guild.id, utc_now_ms() - 86_400_000),
        )
        message_ready = bool(self.bot.intents.message_content)
        account_on = bool(config["shield_account_enabled"]) and message_ready
        return build_cerberus_panel_embed(
            account_operational=account_on,
            raid_enabled=bool(config["shield_raid_enabled"]),
            raid_active=bool(raid and raid["active"]),
            quarantine_count=len(active),
            open_incident_count=len(incidents),
            recent_incident_count=int(recent["incident_count"]),
            recent_removed_count=int(recent["removed"]),
        )

    async def _refresh_panel(self, guild: discord.Guild, *, force: bool = False) -> None:
        async with self._panel_lock:
            now = utc_now_ms()
            if not force and now - self._panel_refresh_at.get(guild.id, 0) < 30_000:
                return
            channel = await self._central(guild)
            if channel is None:
                return
            embed = await self._panel_embed(guild)
            panel = await self.services.settings.get_panel(guild.id, PANEL_TYPE)
            if panel and int(panel["channel_id"]) == channel.id:
                try:
                    message = await channel.fetch_message(int(panel["message_id"]))
                    await message.edit(embed=embed, view=ShieldPanelView(self))
                    self._panel_refresh_at[guild.id] = now
                    return
                except discord.DiscordException:
                    LOGGER.warning("Painel de segurança anterior inacessível; recriando")
            message = await channel.send(embed=embed, view=ShieldPanelView(self))
            await self.services.settings.upsert_panel(guild.id, PANEL_TYPE, channel.id, message.id)
            self._panel_refresh_at[guild.id] = now

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        if self.bot.check_mode:
            return
        for guild in self.bot.guilds:
            if guild.id in self._initialized_guilds:
                continue
            self._initialized_guilds.add(guild.id)
            try:
                open_incidents = await self.store.list_open_incidents(guild.id)
                for row in open_incidents:
                    if row["card_message_id"]:
                        self.bot.add_view(
                            ShieldIncidentView(self, int(row["id"])),
                            message_id=int(row["card_message_id"]),
                        )
                await self._refresh_panel(guild)
            except Exception:
                self._initialized_guilds.discard(guild.id)
                LOGGER.exception("Falha ao restaurar Central de Segurança da guild %s", guild.id)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if self.bot.check_mode:
            return
        guild = member.guild
        quarantine = await self._quarantine(guild.id, member.id)
        if quarantine and quarantine["released_at"] is None:
            await self._apply_timeout(member, int(quarantine["incident_id"]))
        config = await self._config(guild.id)
        if not config["shield_raid_enabled"]:
            return
        observation = JoinObservation(
            guild_id=guild.id,
            user_id=member.id,
            timestamp=utc_now_ms() / 1000,
            account_created_at=member.created_at.timestamp() if member.created_at else None,
        )
        assessment = self._engines[guild.id].evaluate_join(observation)
        if assessment.raid_detected:
            await self._activate_raid(guild, reason="join_burst", actor_id=None)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if self.bot.check_mode or message.guild is None or message.author.bot:
            return
        guild = message.guild
        author = message.author
        quarantine = await self._quarantine(guild.id, author.id)
        if quarantine and quarantine["released_at"] is None:
            await self._delete_message(
                message, int(quarantine["incident_id"]), "quarantine_attempt"
            )
            return
        config = await self._config(guild.id)
        if not self.bot.intents.message_content:
            return
        raid = await self._raid(guild.id) if config["shield_raid_enabled"] else None
        if (
            raid
            and raid["active"]
            and raid["expires_at"]
            and int(raid["expires_at"]) > utc_now_ms()
        ):
            if isinstance(author, discord.Member) and author.joined_at:
                new_member = utc_now_ms() / 1000 - author.joined_at.timestamp() < 3600
                has_link = (
                    "http://" in message.content.lower() or "https://" in message.content.lower()
                )
                if new_member and (
                    (has_link and config["shield_raid_block_new_account_links"])
                    or (message.attachments and config["shield_raid_block_new_account_attachments"])
                ):
                    await self._delete_message(message, None, "raid_mode")
                    return
        previous = await self._quarantine(guild.id, author.id)
        recurrence = bool(
            previous
            and previous["released_at"] is not None
            and previous["observation_until"] is not None
            and int(previous["observation_until"]) > utc_now_ms()
        )
        observation = MessageObservation(
            guild_id=guild.id,
            user_id=author.id,
            channel_id=message.channel.id,
            message_id=message.id,
            timestamp=utc_now_ms() / 1000,
            content=message.content,
            mention_count=len(message.mentions)
            + len(message.role_mentions)
            + int(message.mention_everyone),
            attachment_count=len(message.attachments),
            recurrence_grace=recurrence,
        )
        if config["shield_raid_enabled"]:
            coordinated = self._engines[guild.id].evaluate_raid_message(observation)
            if coordinated.raid_detected:
                await self._respond_to_raid_message(message, coordinated)
                return
        if not config["shield_account_enabled"]:
            return
        assessment = self._engines[guild.id].evaluate_message(observation)
        if not assessment.high_confidence or assessment.score < int(
            config["shield_account_risk_threshold"]
        ):
            return
        lock = self._incident_locks[hash((guild.id, author.id)) % len(self._incident_locks)]
        async with lock:
            # Recheck after acquiring the lock; one burst must create only one case.
            active = await self._quarantine(guild.id, author.id)
            if active and active["released_at"] is None:
                await self._delete_message(
                    message, int(active["incident_id"]), "quarantine_attempt"
                )
                return
            await self._respond_to_account(message, assessment, recurrence)

    async def _respond_to_raid_message(self, message, assessment) -> None:
        guild = message.guild
        if guild is None:
            return
        incident = await self.store.open_incident(
            guild.id,
            0,
            kind="RAID",
            severity="CRITICAL" if assessment.score >= 90 else "HIGH",
            score=assessment.score,
            signals=assessment.signals,
            fingerprint={
                "signature": assessment.normalized_sha256,
                "users": assessment.distinct_user_count,
                "channels": assessment.distinct_channel_count,
            },
        )
        incident_id = int(incident["id"])
        await self.store.strengthen_incident(
            incident_id,
            severity="CRITICAL" if assessment.score >= 90 else "HIGH",
            score=assessment.score,
            signals=assessment.signals,
            fingerprint={
                "signature": assessment.normalized_sha256,
                "users": assessment.distinct_user_count,
                "channels": assessment.distinct_channel_count,
            },
        )
        await self._delete_message(
            message,
            incident_id,
            "coordinated_trigger",
            domains=assessment.neutralized_domains,
        )
        for user_id, channel_id, message_id in assessment.recent_copies[:16]:
            if message_id == message.id:
                continue
            target = await self._fetch_message(guild, channel_id, message_id)
            if target is not None and target.author.id == user_id:
                await self._delete_message(
                    target,
                    incident_id,
                    "coordinated_copy",
                    domains=assessment.neutralized_domains,
                )
        await self._activate_raid(guild, reason="coordinated_spam", actor_id=None)
        await self._post_incident(guild, incident_id)
        await self._refresh_panel(guild)

    async def _respond_to_account(self, message, assessment, recurrence: bool) -> None:
        guild = message.guild
        if guild is None:
            return
        fingerprint = {
            "signature": assessment.normalized_sha256,
            "cross_channels": assessment.distinct_channel_count,
            "copies": assessment.similar_message_count,
            "recurrence": recurrence,
        }
        incident = await self.store.open_incident(
            guild.id,
            message.author.id,
            severity="CRITICAL" if assessment.score >= 90 else "HIGH",
            score=assessment.score,
            signals=assessment.signals,
            fingerprint=fingerprint,
        )
        incident_id = int(incident["id"])
        # Remove the triggering message before potentially slower Discord I/O.
        await self._delete_message(
            message, incident_id, "trigger", domains=assessment.neutralized_domains
        )
        # Never leave a member in durable quarantine without a verified private
        # review card from which another administrator can release the account.
        review_ready = await self._post_incident(guild, incident_id, force=True)
        references = assessment.recent_copies[:MAX_CLEANUP_COPIES]
        for channel_id, message_id in references:
            if message_id == message.id:
                continue
            target = (
                message
                if message_id == message.id
                else await self._fetch_message(guild, channel_id, message_id)
            )
            if target is not None and target.author.id == message.author.id:
                await self._delete_message(
                    target, incident_id, "matching_copy", domains=assessment.neutralized_domains
                )
        await self._retroactive_cleanup(
            message, incident_id, references, assessment.normalized_sha256
        )
        if not review_ready:
            await self.store.set_containment_status(incident_id, "FAILED")
            await self.services.audit.record(
                guild.id,
                "SHIELD_REVIEW_ROUTE_UNAVAILABLE",
                target_id=message.author.id,
                after={"incident_id": incident_id, "containment": "deferred"},
            )
            LOGGER.error(
                "Quarentena adiada para incidente %s: Central privada indisponível",
                incident_id,
            )
            return
        await self.store.activate_quarantine(guild.id, message.author.id, incident_id=incident_id)
        self._invalidate_quarantine(guild.id, message.author.id)
        contained = False
        if isinstance(message.author, discord.Member):
            contained = await self._apply_timeout(message.author, incident_id)
        await self.store.set_containment_status(incident_id, "APPLIED" if contained else "FAILED")
        if recurrence:
            await self.services.audit.record(
                guild.id,
                "SHIELD_ACCOUNT_RECURRENCE",
                target_id=message.author.id,
                after={"incident_id": incident_id},
            )
        await self._notify_user(message.author)
        await self._post_incident(guild, incident_id, force=True)
        await self._refresh_panel(guild, force=True)

    async def _fetch_message(self, guild: discord.Guild, channel_id: int, message_id: int):
        channel = guild.get_channel(channel_id)
        if not isinstance(channel, discord.TextChannel | discord.Thread):
            return None
        try:
            return await channel.fetch_message(message_id)
        except discord.DiscordException:
            return None

    async def _delete_message(
        self,
        message,
        incident_id: int | None,
        reason: str,
        *,
        domains: tuple[str, ...] = (),
    ) -> None:
        evidence_id = None
        if incident_id is not None:
            signature = signature_for(message.content)
            if not signature:
                signature = "0" * 64
            try:
                await self.store.add_evidence(
                    incident_id,
                    user_id=message.author.id,
                    message_id=message.id,
                    channel_id=message.channel.id,
                    signature=signature,
                    domains=domains,
                    mention_count=len(message.mentions)
                    + len(message.role_mentions)
                    + int(message.mention_everyone),
                    attachment_count=len(message.attachments),
                    reason=reason,
                    observed_at=utc_now_ms(),
                )
                row = await self.services.database.fetchone(
                    "SELECT id FROM shield_evidence WHERE incident_id=? AND message_id=?",
                    (incident_id, message.id),
                )
                evidence_id = int(row["id"]) if row else None
            except Exception:
                LOGGER.exception("Falha ao registrar evidência do incidente %s", incident_id)
        try:
            await message.delete(reason=f"{SYSTEM_NAME} • {reason}")
        except discord.NotFound:
            status = "SKIPPED"
        except discord.DiscordException:
            status = "FAILED"
            LOGGER.exception("Falha ao remover mensagem suspeita %s", message.id)
        else:
            status = "DELETED"
        if evidence_id is not None:
            await self.store.set_evidence_delete_status(evidence_id, status)

    async def _retroactive_cleanup(
        self, trigger, incident_id: int, references, signature: str
    ) -> None:
        guild = trigger.guild
        if guild is None or not signature:
            return
        channels = list(dict.fromkeys(channel_id for channel_id, _ in references))[
            :MAX_HISTORY_CHANNELS
        ]
        seen = {message_id for _, message_id in references}
        cutoff = datetime.now(UTC) - timedelta(seconds=90)
        for channel_id in channels:
            channel = guild.get_channel(channel_id)
            if not isinstance(channel, discord.TextChannel | discord.Thread):
                continue
            try:
                async for candidate in channel.history(
                    limit=MAX_HISTORY_PER_CHANNEL, after=cutoff, oldest_first=False
                ):
                    if candidate.id in seen or candidate.author.id != trigger.author.id:
                        continue
                    if signature_for(candidate.content) != signature:
                        continue
                    seen.add(candidate.id)
                    await self._delete_message(candidate, incident_id, "retroactive_copy")
            except discord.DiscordException:
                LOGGER.warning("Varredura retroativa falhou em canal %s", channel_id)

    async def _apply_timeout(self, member: discord.Member, incident_id: int) -> bool:
        guild = member.guild
        me = guild.me
        if member.id == guild.owner_id or me is None or not me.guild_permissions.moderate_members:
            LOGGER.warning(
                "Quarentena Discord impossível para incidente %s: owner/permissão", incident_id
            )
            return False
        if member.top_role >= me.top_role or member.guild_permissions.administrator:
            LOGGER.warning(
                "Quarentena Discord impossível para incidente %s: hierarquia/admin", incident_id
            )
            return False
        until = datetime.now(UTC) + timedelta(days=QUARANTINE_DAYS)
        try:
            await member.timeout(until, reason=f"{SYSTEM_NAME} • incidente {incident_id}")
        except discord.DiscordException:
            LOGGER.exception("Falha ao aplicar timeout de segurança no incidente %s", incident_id)
            return False
        await self.services.database.execute(
            "UPDATE shield_quarantines SET timeout_until=? WHERE guild_id=? AND user_id=? AND released_at IS NULL",
            (int(until.timestamp() * 1000), guild.id, member.id),
        )
        return True

    async def _notify_user(self, user: discord.abc.User) -> None:
        embed = discord.Embed(
            title=f"🛡️ {SYSTEM_NAME} • ALERTA DE SEGURANÇA",
            description=(
                "Detectamos atividade incomum em sua conta. Sua participação no servidor foi "
                "colocada em proteção até revisão administrativa. Se não foi você, altere a senha "
                "do Discord, encerre sessões desconhecidas, ative autenticação em dois fatores "
                "e contate a administração após recuperar o acesso."
            ),
            color=COLOR_ATTENTION,
        )
        try:
            await user.send(embed=embed)
        except discord.DiscordException:
            LOGGER.info("DM de segurança não entregue ao usuário %s", user.id)

    def _incident_embed(self, row) -> discord.Embed:
        signals = ", ".join(json.loads(row["signals_json"])) or "Sinais comportamentais"
        is_raid = row["kind"] == "RAID"
        embed = discord.Embed(
            title=f"{SYSTEM_NAME} • INCIDENTE {row['id']:04d}",
            description=(
                "Possível ataque coordenado — revisão humana necessária."
                if is_raid
                else "Possível conta comprometida — revisão humana necessária."
            ),
            color=COLOR_ALERT if is_raid else COLOR_ATTENTION,
        )
        embed.add_field(
            name="Usuário(s)",
            value="Múltiplas contas" if is_raid else f"<@{row['user_id']}> (`{row['user_id']}`)",
            inline=False,
        )
        embed.add_field(name="Risco", value=f"{row['severity']} • {row['score']}/100")
        embed.add_field(name="Contenção", value=str(row["containment_status"]))
        embed.add_field(name="Mensagens removidas", value=str(row["removed_count"]))
        embed.add_field(name="Sinais", value=signals[:1000], inline=False)
        embed.set_footer(text=f"{SYSTEM_NAME} • EVIDÊNCIA RESTRITA • LINKS SUPRIMIDOS")
        return embed

    async def _post_incident(
        self, guild: discord.Guild, incident_id: int, *, force: bool = False
    ) -> bool:
        lock = self._card_locks[incident_id % len(self._card_locks)]
        async with lock:
            return await self._post_incident_locked(guild, incident_id, force=force)

    async def _post_incident_locked(
        self, guild: discord.Guild, incident_id: int, *, force: bool = False
    ) -> bool:
        row = await self.store.get_incident(incident_id)
        if row is None:
            return False
        now = utc_now_ms()
        if (
            not force
            and row["card_message_id"]
            and now - self._card_refresh_at.get(incident_id, 0) < 30_000
        ):
            return True
        channel = await self._central(guild)
        if channel is None:
            LOGGER.error(
                "Incidente %s sem Central privada; evidência permanece no banco", incident_id
            )
            return False
        try:
            if row["card_message_id"]:
                card = await channel.fetch_message(int(row["card_message_id"]))
                await card.edit(
                    embed=self._incident_embed(row), view=ShieldIncidentView(self, incident_id)
                )
                self._card_refresh_at[incident_id] = now
                return True
            card = await channel.send(
                embed=self._incident_embed(row), view=ShieldIncidentView(self, incident_id)
            )
            await self.store.set_incident_card(
                incident_id, channel_id=channel.id, message_id=card.id
            )
            self._card_refresh_at[incident_id] = now
            try:
                thread = await channel.create_thread(
                    name=f"incidente-{incident_id:04d}-{row['user_id']}",
                    type=discord.ChannelType.private_thread,
                    invitable=False,
                    reason=f"Linha do tempo do incidente {incident_id}",
                )
                await thread.send(
                    f"Incidente {incident_id:04d} aberto {discord_timestamp(int(row['created_at']))}. "
                    f"Contenção: {row['containment_status']}; {row['removed_count']} mensagem(ns) removida(s)."
                )
                evidence = await self.store.list_evidence(incident_id, limit=12)
                if evidence:
                    timeline = [
                        f"{discord_timestamp(int(item['observed_at']), 'T')} • "
                        f"<#{item['channel_id']}> • {item['reason']} • {item['delete_status']}"
                        for item in reversed(evidence)
                    ]
                    await thread.send("Linha do tempo das evidências:\n" + "\n".join(timeline))
                await self.store.set_thread_id(incident_id, thread.id)
            except discord.DiscordException:
                LOGGER.warning("Tópico privado não criado para incidente %s", incident_id)
            return True
        except discord.DiscordException:
            LOGGER.exception("Falha ao publicar incidente %s", incident_id)
            return False

    async def _activate_raid(
        self, guild: discord.Guild, *, reason: str, actor_id: int | None
    ) -> None:
        config = await self._config(guild.id)
        minutes = max(1, min(int(config["shield_raid_mode_minutes"]), 1440))
        current = await self._raid(guild.id)
        now = utc_now_ms()
        if current and current["active"] and current["expires_at"]:
            if int(current["expires_at"]) > now + 60_000:
                return
        changed = await self.store.activate_raid(
            guild.id,
            expires_at=now + minutes * 60_000,
            actor_id=actor_id,
            reason=reason,
        )
        if not changed:
            return
        self._raids.pop(guild.id, None)
        await self.services.audit.record(
            guild.id,
            "SHIELD_RAID_ACTIVATED",
            actor_id=actor_id,
            after={"reason": reason, "duration_minutes": minutes},
        )
        if reason != "manual":
            incident = await self.store.open_incident(
                guild.id,
                0,
                kind="RAID",
                severity="HIGH",
                score=75,
                signals=(reason,),
                fingerprint={"reason": reason},
            )
            await self.store.set_containment_status(int(incident["id"]), "APPLIED")
            await self._post_incident(guild, int(incident["id"]))
        channel = await self._central(guild)
        if channel:
            await channel.send(
                embed=discord.Embed(
                    title=f"{SYSTEM_NAME} • PROTOCOLO ANTIRRAID ATIVO",
                    description=f"Motivo: {reason}. Expiração automática em {minutes} minutos.",
                    color=COLOR_ALERT,
                )
            )
        await self._refresh_panel(guild, force=True)

    async def handle_action(
        self, interaction: discord.Interaction, action: str, incident_id: int | None = None
    ) -> None:
        try:
            await self._handle_action(interaction, action, incident_id)
        except Exception:
            LOGGER.exception("Falha na ação administrativa do CHOQUE Security: %s", action)
            if interaction.response.is_done():
                await interaction.followup.send(
                    "A operação não foi concluída. Verifique o estado do incidente antes de tentar novamente.",
                    ephemeral=True,
                )
            else:
                await interaction.response.send_message(
                    "A operação não foi concluída. Verifique o estado do incidente antes de tentar novamente.",
                    ephemeral=True,
                )

    async def _handle_action(
        self, interaction: discord.Interaction, action: str, incident_id: int | None = None
    ) -> None:
        if interaction.guild is None or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message(
                "Ação disponível apenas no servidor.", ephemeral=True
            )
            return
        quarantine = await self._quarantine(interaction.guild.id, interaction.user.id)
        if quarantine and quarantine["released_at"] is None:
            await interaction.response.send_message(
                f"Sua conta está em proteção e não pode operar a Central {SYSTEM_NAME}.",
                ephemeral=True,
            )
            return
        if not await self.services.permissions.has(interaction.user, "security.manage"):
            await interaction.response.send_message("Sem permissão de segurança.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        guild = interaction.guild
        view = None
        if action == "raid_toggle":
            state = await self._raid(guild.id)
            if state and state["active"]:
                await self.store.deactivate_raid(guild.id)
                self._raids.pop(guild.id, None)
                engine = self._engines.get(guild.id)
                if engine is not None:
                    engine.clear_raid_observations(guild.id)
                await self.services.audit.record(
                    guild.id, "SHIELD_RAID_DEACTIVATED", actor_id=interaction.user.id
                )
                for incident in await self.store.list_open_incidents(guild.id):
                    if incident["kind"] != "RAID":
                        continue
                    await self.store.resolve_incident(
                        int(incident["id"]),
                        actor_id=interaction.user.id,
                        resolution="MANUAL_STOP",
                    )
                    await self.store.set_containment_status(int(incident["id"]), "RELEASED")
                    await self._finish_incident(guild, int(incident["id"]))
                result = "Protocolo Antirraid desativado."
            else:
                await self._activate_raid(guild, reason="manual", actor_id=interaction.user.id)
                result = "Protocolo Antirraid ativado."
            await self._refresh_panel(guild, force=True)
        elif action == "quarantines":
            rows = await self.store.list_active_quarantines(guild.id)
            result = (
                "\n".join(
                    f"<@{row['user_id']}> • incidente {row['incident_id']}" for row in rows[:20]
                )
                or "Nenhuma quarentena ativa."
            )
        elif action == "history":
            rows = await self.services.database.fetchall(
                "SELECT id,user_id,status,resolution FROM shield_incidents WHERE guild_id=? ORDER BY id DESC LIMIT 20",
                (guild.id,),
            )
            result = (
                "\n".join(
                    f"#{row['id']} • <@{row['user_id']}> • {row['status']} • {row['resolution'] or 'em revisão'}"
                    for row in rows
                )
                or "Nenhum incidente registrado."
            )
        elif action == "settings":
            config = await self._config(guild.id)
            result = (
                f"Defesa de Contas: {'ativa' if config['shield_account_enabled'] else 'desativada'}; "
                f"Message Content: {'ativo' if self.bot.intents.message_content else 'indisponível'}\n"
                f"Janela: {config['shield_account_window_seconds']}s; "
                f"limiar de risco: {config['shield_account_risk_threshold']}; "
                f"Protocolo Antirraid: {config['shield_raid_mode_minutes']}min."
            )
            view = ShieldSettingsView(self)
        elif action == "account_toggle":
            config = await self._config(guild.id)
            enabled = not bool(config["shield_account_enabled"])
            if enabled and not self.bot.intents.message_content:
                result = "Ativação bloqueada: habilite Message Content no Portal e CHOQUE_SHIELD_MESSAGE_CONTENT no runtime."
            else:
                await self.services.settings.set(
                    guild.id, "shield_account_enabled", enabled, interaction.user.id
                )
                self._settings.pop(guild.id, None)
                await self.services.audit.record(
                    guild.id,
                    "SHIELD_ACCOUNT_CONFIG_CHANGED",
                    actor_id=interaction.user.id,
                    after={"enabled": enabled},
                )
                await self._refresh_panel(guild, force=True)
                result = "Defesa de Contas ativada." if enabled else "Defesa de Contas desativada."
        elif action == "raid_monitor_toggle":
            config = await self._config(guild.id)
            enabled = not bool(config["shield_raid_enabled"])
            await self.services.settings.set(
                guild.id, "shield_raid_enabled", enabled, interaction.user.id
            )
            self._settings.pop(guild.id, None)
            await self.services.audit.record(
                guild.id,
                "SHIELD_RAID_CONFIG_CHANGED",
                actor_id=interaction.user.id,
                after={"enabled": enabled},
            )
            await self._refresh_panel(guild, force=True)
            result = (
                "Vigilância antirraid ativada."
                if enabled
                else "Vigilância antirraid desativada."
            )
        elif incident_id is not None:
            incident = await self.store.get_incident(incident_id)
            if incident is None or int(incident["guild_id"]) != guild.id:
                result = "Incidente não encontrado nesta guild."
            elif action == "evidence":
                evidence = await self.store.list_evidence(incident_id, limit=20)
                result = (
                    "\n".join(
                        f"#{row['message_id']} de <@{row['user_id']}> em <#{row['channel_id']}> • {row['reason']} • "
                        f"{row['delete_status']} • domínio(s): {', '.join(json.loads(row['domains_json'])) or 'nenhum'}"
                        for row in evidence
                    )
                    or "Nenhuma evidência registrada."
                )
            elif action in {"release", "false_positive"}:
                lock = self._action_locks[incident_id % len(self._action_locks)]
                async with lock:
                    current = await self.store.get_incident(incident_id)
                    result = await self._release(guild, interaction.user.id, current, action)
            elif action == "ban":
                lock = self._action_locks[incident_id % len(self._action_locks)]
                async with lock:
                    current = await self.store.get_incident(incident_id)
                    result = await self._ban(guild, interaction.user, current)
            else:
                result = "Ação desconhecida."
        else:
            result = "Ação desconhecida."
        await interaction.followup.send(result[:1900], view=view, ephemeral=True)

    async def handle_tuning_modal(
        self, interaction: discord.Interaction, modal: ShieldTuneModal
    ) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        if interaction.guild is None or not isinstance(interaction.user, discord.Member):
            await interaction.followup.send("Ação disponível apenas no servidor.", ephemeral=True)
            return
        quarantine = await self._quarantine(interaction.guild.id, interaction.user.id)
        if quarantine and quarantine["released_at"] is None:
            await interaction.followup.send("Conta em proteção; ação negada.", ephemeral=True)
            return
        if not await self.services.permissions.has(interaction.user, "security.manage"):
            await interaction.followup.send("Sem permissão de segurança.", ephemeral=True)
            return
        try:
            values = {
                "shield_account_window_seconds": int(modal.window.value),
                "shield_account_message_threshold": int(modal.messages.value),
                "shield_account_cross_channel_threshold": int(modal.channels.value),
                "shield_account_risk_threshold": int(modal.risk.value),
                "shield_raid_join_threshold": int(modal.joins.value),
            }
        except ValueError:
            await interaction.followup.send("Use apenas números inteiros.", ephemeral=True)
            return
        ranges = {
            "shield_account_window_seconds": (5, 180),
            "shield_account_message_threshold": (2, 8),
            "shield_account_cross_channel_threshold": (2, 8),
            "shield_account_risk_threshold": (50, 100),
            "shield_raid_join_threshold": (5, 64),
        }
        if any(not low <= values[key] <= high for key, (low, high) in ranges.items()):
            await interaction.followup.send(
                "Um ou mais valores estão fora do intervalo permitido.", ephemeral=True
            )
            return
        async with self.services.database.transaction() as connection:
            for key, value in values.items():
                await self.services.settings.set(
                    interaction.guild.id, key, value, interaction.user.id, connection=connection
                )
        self._settings.pop(interaction.guild.id, None)
        await self.services.audit.record(
            interaction.guild.id,
            "SHIELD_THRESHOLDS_CHANGED",
            actor_id=interaction.user.id,
            after=values,
        )
        await self._refresh_panel(interaction.guild, force=True)
        await interaction.followup.send("Limiares atualizados e auditados.", ephemeral=True)

    async def handle_policy_modal(
        self, interaction: discord.Interaction, modal: ShieldPolicyModal
    ) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        if interaction.guild is None or not isinstance(interaction.user, discord.Member):
            await interaction.followup.send("Ação disponível apenas no servidor.", ephemeral=True)
            return
        quarantine = await self._quarantine(interaction.guild.id, interaction.user.id)
        if quarantine and quarantine["released_at"] is None:
            await interaction.followup.send("Conta em proteção; ação negada.", ephemeral=True)
            return
        if not await self.services.permissions.has(interaction.user, "security.manage"):
            await interaction.followup.send("Sem permissão de segurança.", ephemeral=True)
            return
        try:
            values = {
                "shield_account_observation_hours": int(modal.observation.value),
                "shield_raid_new_account_hours": int(modal.new_account.value),
                "shield_raid_mode_minutes": int(modal.duration.value),
                "shield_raid_block_new_account_links": int(modal.links.value),
                "shield_raid_block_new_account_attachments": int(modal.attachments.value),
            }
        except ValueError:
            await interaction.followup.send("Use apenas números inteiros.", ephemeral=True)
            return
        ranges = {
            "shield_account_observation_hours": (1, 168),
            "shield_raid_new_account_hours": (1, 168),
            "shield_raid_mode_minutes": (1, 1440),
            "shield_raid_block_new_account_links": (0, 1),
            "shield_raid_block_new_account_attachments": (0, 1),
        }
        if any(not low <= values[key] <= high for key, (low, high) in ranges.items()):
            await interaction.followup.send(
                "Um ou mais valores estão fora do intervalo permitido.", ephemeral=True
            )
            return
        values["shield_raid_block_new_account_links"] = bool(
            values["shield_raid_block_new_account_links"]
        )
        values["shield_raid_block_new_account_attachments"] = bool(
            values["shield_raid_block_new_account_attachments"]
        )
        async with self.services.database.transaction() as connection:
            for key, value in values.items():
                await self.services.settings.set(
                    interaction.guild.id, key, value, interaction.user.id, connection=connection
                )
        self._settings.pop(interaction.guild.id, None)
        await self.services.audit.record(
            interaction.guild.id,
            "SHIELD_POLICY_CHANGED",
            actor_id=interaction.user.id,
            after=values,
        )
        await self._refresh_panel(interaction.guild, force=True)
        await interaction.followup.send("Política atualizada e auditada.", ephemeral=True)

    async def _release(self, guild: discord.Guild, actor_id: int, incident, action: str) -> str:
        if incident["status"] != "OPEN":
            return "Incidente já encerrado."
        if incident["kind"] == "RAID":
            await self.store.deactivate_raid(guild.id)
            self._raids.pop(guild.id, None)
            await self.store.resolve_incident(
                int(incident["id"]),
                actor_id=actor_id,
                resolution="FALSE_POSITIVE" if action == "false_positive" else "REVIEWED",
            )
            await self.store.set_containment_status(int(incident["id"]), "RELEASED")
            await self.services.audit.record(
                guild.id,
                "SHIELD_RAID_REVIEWED",
                actor_id=actor_id,
                after={"incident_id": int(incident["id"]), "resolution": action},
            )
            await self._finish_incident(guild, int(incident["id"]))
            await self._refresh_panel(guild, force=True)
            return "Incidente de raid encerrado e modo de proteção desativado."
        user_id = int(incident["user_id"])
        member = guild.get_member(user_id)
        if member is not None:
            try:
                await member.timeout(None, reason=f"{SYSTEM_NAME} • liberação #{incident['id']}")
            except discord.DiscordException:
                LOGGER.exception("Não foi possível remover timeout do incidente %s", incident["id"])
                return "Liberação não concluída: falha ao remover a restrição no Discord."
        config = await self._config(guild.id)
        observation_until = (
            utc_now_ms() + int(config["shield_account_observation_hours"]) * 3_600_000
        )
        async with self.services.database.transaction() as connection:
            changed = await self.store.release_quarantine(
                guild.id, user_id, incident_id=int(incident["id"]), actor_id=actor_id
            )
            if not changed:
                raise RuntimeError("Quarentena não estava ativa; liberação interrompida")
            await connection.execute(
                "UPDATE shield_quarantines SET observation_until=? WHERE guild_id=? AND user_id=?",
                (observation_until, guild.id, user_id),
            )
            await self.store.resolve_incident(
                int(incident["id"]),
                actor_id=actor_id,
                resolution="FALSE_POSITIVE" if action == "false_positive" else "RECOVERED",
            )
            await self.store.set_containment_status(int(incident["id"]), "RELEASED")
        self._invalidate_quarantine(guild.id, user_id)
        await self.services.audit.record(
            guild.id,
            "SHIELD_ACCOUNT_RELEASED",
            actor_id=actor_id,
            target_id=user_id,
            after={"incident_id": int(incident["id"]), "resolution": action},
        )
        await self._finish_incident(guild, int(incident["id"]))
        await self._refresh_panel(guild, force=True)
        return "Conta liberada e incidente encerrado. Observação pós-recuperação ativa."

    async def _ban(self, guild: discord.Guild, actor: discord.Member, incident) -> str:
        if incident["kind"] != "ACCOUNT":
            return "Banimento indisponível para incidente de raid; revise cada conta separadamente."
        if incident["status"] != "OPEN" or not actor.guild_permissions.ban_members:
            return "Banimento indisponível: incidente encerrado ou sem permissão Discord."
        if not guild.me or not guild.me.guild_permissions.ban_members:
            return "O bot não tem permissão para banir."
        user_id = int(incident["user_id"])
        member = guild.get_member(user_id)
        if member is None:
            return "Membro não está no servidor; nenhum banimento foi executado."
        if user_id == guild.owner_id or member.top_role >= guild.me.top_role:
            return "Hierarquia impede o banimento."
        try:
            await member.ban(
                reason=f"{SYSTEM_NAME} • decisão manual #{incident['id']}",
                delete_message_seconds=0,
            )
        except discord.DiscordException:
            LOGGER.exception("Falha no banimento manual do incidente %s", incident["id"])
            return "Falha ao banir; incidente mantido aberto."
        async with self.services.database.transaction():
            await self.store.release_quarantine(
                guild.id, user_id, incident_id=int(incident["id"]), actor_id=actor.id
            )
            await self.store.resolve_incident(
                int(incident["id"]), actor_id=actor.id, resolution="MANUAL_BAN"
            )
            await self.store.set_containment_status(int(incident["id"]), "RELEASED")
        self._invalidate_quarantine(guild.id, user_id)
        await self.services.audit.record(
            guild.id,
            "SHIELD_ACCOUNT_BANNED",
            actor_id=actor.id,
            target_id=user_id,
            after={"incident_id": int(incident["id"])},
        )
        await self._finish_incident(guild, int(incident["id"]))
        await self._refresh_panel(guild, force=True)
        return "Banimento manual concluído e auditado."

    async def _finish_incident(self, guild: discord.Guild, incident_id: int) -> None:
        row = await self.store.get_incident(incident_id)
        if row is None:
            return
        channel = await self._central(guild)
        if channel is None or int(row["card_channel_id"] or 0) != channel.id:
            LOGGER.error("Encerramento do incidente %s sem Central privada válida", incident_id)
            return
        if row["card_channel_id"] and row["card_message_id"]:
            try:
                card = await channel.fetch_message(int(row["card_message_id"]))
                await card.edit(embed=self._incident_embed(row), view=None)
            except discord.DiscordException:
                LOGGER.warning("Card de incidente %s não atualizado", incident_id)
        if row["thread_id"]:
            thread = guild.get_thread(int(row["thread_id"]))
            if thread:
                try:
                    await thread.send(
                        f"Encerrado por <@{row['resolved_by']}>: {row['resolution']}."
                    )
                    await thread.edit(archived=True, locked=True)
                except discord.DiscordException:
                    LOGGER.warning("Tópico de incidente %s não arquivado", incident_id)

    @tasks.loop(minutes=5)
    async def maintenance(self) -> None:
        now = utc_now_ms()
        for guild in self.bot.guilds:
            try:
                raid = await self.store.get_raid_state(guild.id)
                if (
                    raid
                    and raid["active"]
                    and raid["expires_at"]
                    and int(raid["expires_at"]) <= now
                ):
                    await self.store.deactivate_raid(guild.id)
                    self._raids.pop(guild.id, None)
                    await self.services.audit.record(guild.id, "SHIELD_RAID_EXPIRED")
                    for incident in await self.store.list_open_incidents(guild.id):
                        if incident["kind"] != "RAID":
                            continue
                        await self.store.resolve_incident(
                            int(incident["id"]),
                            actor_id=int(self.bot.user.id),
                            resolution="AUTO_EXPIRED",
                        )
                        await self.store.set_containment_status(int(incident["id"]), "RELEASED")
                        await self._finish_incident(guild, int(incident["id"]))
                    await self._refresh_panel(guild, force=True)
                for row in await self.store.list_active_quarantines(guild.id):
                    member = guild.get_member(int(row["user_id"]))
                    if member is None:
                        continue
                    expires = int(row["timeout_until"] or 0)
                    if expires < now + 7 * 86_400_000:
                        applied = await self._apply_timeout(member, int(row["incident_id"]))
                        if not applied:
                            await self.store.set_containment_status(
                                int(row["incident_id"]), "FAILED"
                            )
            except Exception:
                LOGGER.exception("Falha na manutenção do CHOQUE Security da guild %s", guild.id)

    @maintenance.before_loop
    async def before_maintenance(self) -> None:
        await self.bot.wait_until_ready()
        await asyncio.sleep(45)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ShieldSystem(bot))


if TYPE_CHECKING:
    from choque.bot import ChoqueBot
