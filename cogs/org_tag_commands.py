from __future__ import annotations

import asyncio
import logging
import re
import uuid
from datetime import UTC, datetime

import discord
from discord.ext import commands, tasks

from choque.embeds import branded_embed
from choque.errors import ValidationError
from choque.org_tag_config import OrgTagConfig
from choque.time_utils import utc_now_ms
from cogs.config_ui import respond_error
from cogs.org_tag_delivery import OrgTagDelivery, has_button, request_custom_id

LOGGER = logging.getLogger(__name__)
PANEL_BUTTON_ID = "choque:orgtag:request:v1"
PANEL_TYPE = "ORG_TAG_MEMBER"


async def error(interaction, exc):
    if isinstance(exc, discord.NotFound):
        exc = ValidationError(
            "Membro, canal ou cargo não encontrado. Confira sua entrada no servidor de Organizações e avise a administração."
        )
    elif isinstance(exc, discord.Forbidden):
        exc = ValidationError(
            "O bot não possui o acesso necessário. A solicitação foi preservada; avise a administração."
        )
    elif isinstance(exc, discord.HTTPException | OSError | TimeoutError):
        exc = ValidationError(
            "O Discord está indisponível ou não confirmou a operação. A solicitação foi preservada para nova verificação."
        )
    await respond_error(interaction, exc)


class OrgTagModal(discord.ui.Modal, title="Solicitar TAG DC Orgs"):
    registration = discord.ui.TextInput(
        label="ID BGR (o número que aparece no seu nome)",
        placeholder="Ex.: 12345 em [SD] Nome [12345] — informe apenas 12345",
        min_length=1,
        max_length=32,
        required=True,
    )

    async def on_submit(self, interaction):
        await interaction.response.defer(ephemeral=True, thinking=True)
        controller = interaction.client.get_cog("OrgTagCommands")
        if controller is None:
            raise ValidationError("O sistema de TAG DC Orgs está temporariamente indisponível.")
        config = await controller.config()
        if interaction.channel_id != config.panel_channel_id:
            raise ValidationError("Abra o formulário pelo painel atual de TAG DC Orgs.")
        result = await controller.submit(interaction, str(self.registration))
        await interaction.followup.send(result, ephemeral=True)

    async def on_error(self, interaction, exc):
        await error(interaction, exc)


class OrgTagPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Solicitar TAG DC Orgs", style=discord.ButtonStyle.primary, custom_id=PANEL_BUTTON_ID
    )
    async def request(self, interaction, _):
        controller = interaction.client.get_cog("OrgTagCommands")
        if controller is None:
            raise ValidationError("A solicitação de TAG está indisponível.")
        config = await controller.config()
        panel = await controller.bot.services.settings.get_panel(config.source_guild_id, PANEL_TYPE)
        if (
            not interaction.guild
            or interaction.guild.id != config.source_guild_id
            or interaction.channel_id != config.panel_channel_id
            or not interaction.message
            or interaction.message.author.id != controller.bot.user.id
            or not panel
            or interaction.message.id != int(panel["message_id"])
        ):
            raise ValidationError("Use o painel atual de solicitação de TAG da CHOQUE.")
        await interaction.response.send_modal(OrgTagModal())

    async def on_error(self, interaction, exc, item):
        await error(interaction, exc)


class OrgTagApplyButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"^choque:orgtag:applied:(?P<request_id>[0-9]+):v1$",
):
    def __init__(self, request_id):
        super().__init__(
            discord.ui.Button(
                label="TAG Aplicada",
                emoji="✅",
                style=discord.ButtonStyle.success,
                custom_id=request_custom_id(request_id),
            )
        )
        self.request_id = request_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match: re.Match[str]):
        return cls(int(match["request_id"]))

    async def callback(self, interaction):
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            controller = interaction.client.get_cog("OrgTagCommands")
            if controller is None:
                raise ValidationError("A aprovação de TAGs está indisponível.")
            result = await controller.approve(interaction, self.request_id)
            await interaction.followup.send(result, ephemeral=True)
        except Exception as exc:
            await error(interaction, exc)


class OrgTagRejectModal(discord.ui.Modal, title="Recusar solicitação de TAG DC Orgs"):
    reason = discord.ui.TextInput(label="Motivo da recusa", style=discord.TextStyle.paragraph,
                                 min_length=3, max_length=500, required=True)

    def __init__(self, request_id, version):
        super().__init__()
        self.request_id = request_id
        self.version = version

    async def on_submit(self, interaction):
        await interaction.response.defer(ephemeral=True, thinking=True)
        controller = interaction.client.get_cog("OrgTagCommands")
        if controller is None:
            raise ValidationError("O sistema de TAG DC Orgs está indisponível.")
        result = await controller.reject(interaction, self.request_id,
                                         reason=str(self.reason), expected_version=self.version)
        await interaction.followup.send(result, ephemeral=True)

    async def on_error(self, interaction, exc):
        await error(interaction, exc)


class OrgTagRejectButton(discord.ui.DynamicItem[discord.ui.Button],
                         template=r"^choque:orgtag:reject:(?P<request_id>[0-9]+):v1$"):
    def __init__(self, request_id):
        super().__init__(discord.ui.Button(label="Recusar solicitação", emoji="❌",
                         style=discord.ButtonStyle.danger,
                         custom_id=f"choque:orgtag:reject:{request_id}:v1"))
        self.request_id = request_id

    @classmethod
    async def from_custom_id(cls, interaction, item, match: re.Match[str]):
        return cls(int(match["request_id"]))

    async def callback(self, interaction):
        try:
            controller = interaction.client.get_cog("OrgTagCommands")
            if controller is None:
                raise ValidationError("O sistema de TAG DC Orgs está indisponível.")
            row = await controller.service.get(self.request_id)
            if (not interaction.guild or interaction.guild.id != row["request_guild_id"]
                or interaction.channel_id != row["channel_id"] or interaction.message is None
                or row["status"] != "PENDING"):
                raise ValidationError("Use a mensagem atual da solicitação pendente de TAG DC Orgs.")
            controller.validate_message(row, interaction.message)
            # Open the generic form without external I/O; fresh authorization is
            # enforced before the actual decision in the deferred submission.
            await interaction.response.send_modal(OrgTagRejectModal(self.request_id, row["version"]))
        except Exception as exc:
            await error(interaction, exc)


class OrgTagCommands(OrgTagDelivery, commands.Cog):
    def __init__(self, bot):
        super().__init__(bot)
        self._panel_lock = asyncio.Lock()
        self._recovery_lock = asyncio.Lock()
        bot.add_view(OrgTagPanelView())
        bot.add_dynamic_items(OrgTagApplyButton, OrgTagRejectButton)
        if not bot.check_mode:
            self.retry.start()

    def cog_unload(self):
        self.retry.cancel()
        self.bot.remove_dynamic_items(OrgTagApplyButton, OrgTagRejectButton)

    def request_view(self, row):
        view = discord.ui.View(timeout=None)
        if row["status"] in {"PREPARING", "SEND_UNCERTAIN", "PENDING"}:
            view.add_item(OrgTagApplyButton(row["id"]))
            view.add_item(OrgTagRejectButton(row["id"]))
        return view

    def request_embed(self, row):
        embed = branded_embed(self.bot.config.branding, title="🛡️ CHOQUE | NOVA SOLICITAÇÃO DE TAG")
        embed.add_field(
            name="Username", value=discord.utils.escape_markdown(str(row["username"])), inline=False
        )
        code = row["registration_code"]
        embed.add_field(
            name="ID BGR" if code.startswith("BGR:") else "Protocolo antigo do cadastro",
            value=code[4:] if code.startswith("BGR:") else code, inline=True,
        )
        embed.add_field(name="Status", value=("❌ Recusada pela administração" if row["status"] == "REJECTED" else "⏳ Aguardando aplicação da TAG"), inline=False)
        embed.set_footer(text=f"CHOQUE • Solicitação #{row['id']}")
        return embed

    async def publish_panel(self, config):
        async with self._panel_lock:
            channel = await self.channel(config.source_guild_id, config.panel_channel_id)
            settings = self.bot.services.settings
            embed = branded_embed(
                self.bot.config.branding,
                title="🛡️ CHOQUE | Solicitação de TAG",
                description=(
                    "Solicite sua TAG no Discord de Organizações do BGR através do sistema automático da CHOQUE.\n\n"
                    "Antes de solicitar, certifique-se de que seu cadastro foi realizado corretamente no Discord da CHOQUE.\n\n"
                    "Clique no botão abaixo e informe seu **ID BGR**, o número que aparece no seu nome."
                ),
            )
            panel = await settings.get_panel(config.source_guild_id, PANEL_TYPE)
            if panel:
                if int(panel["channel_id"]) != channel.id:
                    raise ValidationError(
                        "O painel já foi publicado em outro canal. Confirme sua realocação antes de criar outro."
                    )
                try:
                    message = await channel.fetch_message(int(panel["message_id"]))
                except discord.NotFound:
                    message = None
                if message:
                    if message.author.id != self.bot.user.id:
                        raise ValidationError("O registro do painel não pertence ao bot.")
                    await message.edit(embed=embed, view=OrgTagPanelView())
                    return message
            intent = await settings.get(config.source_guild_id, "org_tag_panel_intent", None)
            if intent:
                if intent["channel_id"] != channel.id:
                    raise ValidationError(
                        "Há uma publicação sem confirmação em outro canal; confira antes de repetir."
                    )
                matches = []
                after = datetime.fromtimestamp(intent["created_at"] / 1000, UTC)
                async for candidate in channel.history(limit=200, after=after, oldest_first=True):
                    if candidate.author.id == self.bot.user.id and has_button(
                        candidate, PANEL_BUTTON_ID
                    ):
                        matches.append(candidate)
                if len(matches) != 1:
                    raise ValidationError(
                        "Publicação anterior sem confirmação. Confira o canal; o bot não criará outro painel às cegas."
                    )
                message = matches[0]
            else:
                intent = {
                    "channel_id": channel.id,
                    "created_at": utc_now_ms(),
                    "nonce": uuid.uuid4().hex[:24],
                }
                await settings.set(
                    config.source_guild_id, "org_tag_panel_intent", intent, self.bot.user.id
                )
                try:
                    message = await channel.send(
                        embed=embed,
                        view=OrgTagPanelView(),
                        nonce=intent["nonce"],
                        allowed_mentions=discord.AllowedMentions.none(),
                    )
                except (discord.Forbidden, discord.NotFound):
                    await settings.set(
                        config.source_guild_id, "org_tag_panel_intent", None, self.bot.user.id
                    )
                    raise
            await settings.upsert_panel(config.source_guild_id, PANEL_TYPE, channel.id, message.id)
            await settings.set(
                config.source_guild_id, "org_tag_panel_intent", None, self.bot.user.id
            )
            return message

    async def restore(self, *, panel=False):
        if self._recovery_lock.locked():
            return
        async with self._recovery_lock:
            try:
                config = await OrgTagConfig.load(self.bot)
                if config is None:
                    return
                if panel:
                    await self.publish_panel(config)
                await self.reconcile_once()
            except Exception:
                # No request/user payload, tokens or credential-bearing exception text.
                LOGGER.warning(
                    "TAG DC Orgs: configuração ou recuperação indisponível; estado preservado."
                )

    @commands.Cog.listener()
    async def on_ready(self):
        await self.restore(panel=True)

    @tasks.loop(minutes=2)
    async def retry(self):
        await self.restore()

    @retry.before_loop
    async def before_retry(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(OrgTagCommands(bot))
