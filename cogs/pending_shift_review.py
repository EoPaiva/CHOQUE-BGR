"""Button access to the existing recovered-shift review, without text commands."""

from __future__ import annotations

import asyncio

import discord

from choque.embeds import branded_embed
from choque.errors import PermissionDenied, ValidationError
from cogs.config_ui import respond_error


async def authorize(interaction, owner_id: int, guild_id: int, *, review: bool = True):
    if (
        not interaction.guild
        or interaction.guild.id != guild_id
        or interaction.user.id != owner_id
        or not isinstance(interaction.user, discord.Member)
    ):
        raise PermissionDenied("Esta revisão pertence a outro operador ou servidor.")
    permissions = interaction.client.services.permissions
    if not await permissions.has(interaction.user, "admin.inbox.view"):
        raise PermissionDenied("Você não tem acesso à Central de Pendências.")
    if review and not await permissions.has(interaction.user, "shift.review"):
        raise PermissionDenied("Você não tem permissão para revisar esta sessão.")


async def current_session(interaction, shift_id: int):
    if not isinstance(shift_id, int) or shift_id <= 0:
        raise ValidationError("Sessão inválida.")
    row = await interaction.client.services.database.fetchone(
        "SELECT s.id,s.status,s.started_at,s.ended_at,m.discord_id FROM shifts s "
        "JOIN members m ON m.id=s.member_id AND m.guild_id=s.guild_id "
        "WHERE s.id=? AND s.guild_id=?",
        (shift_id, interaction.guild.id),
    )
    if not row or row["status"] != "REVIEW_REQUIRED":
        raise ValidationError(
            "Esta sessão não aguarda revisão de retomada ou encerramento. Atualize a central."
        )
    return row


class ErrorView(discord.ui.View):
    async def on_error(self, interaction, error, item):
        await respond_error(interaction, error)


class ShiftReviewView(ErrorView):
    def __init__(self, owner_id: int, guild_id: int, shift_id: int):
        super().__init__(timeout=300)
        self.owner_id, self.guild_id, self.shift_id = owner_id, guild_id, shift_id

    async def interaction_check(self, interaction):
        try:
            back = (interaction.data or {}).get("custom_id") == "pending:shift:back"
            await authorize(interaction, self.owner_id, self.guild_id, review=not back)
            return True
        except Exception as exc:
            await respond_error(interaction, exc)
            return False

    @discord.ui.button(
        label="Confirmar encerramento", emoji="✅", style=discord.ButtonStyle.success
    )
    async def close(self, interaction, button):
        await authorize(interaction, self.owner_id, self.guild_id)
        await interaction.response.send_modal(
            ReviewReasonModal(self.owner_id, self.guild_id, self.shift_id, "CONFIRMAR")
        )

    @discord.ui.button(label="Continuar em call", emoji="🎙️", style=discord.ButtonStyle.primary)
    async def resume(self, interaction, button):
        await authorize(interaction, self.owner_id, self.guild_id)
        await interaction.response.send_modal(
            ReviewReasonModal(self.owner_id, self.guild_id, self.shift_id, "CONTINUAR")
        )

    @discord.ui.button(label="Voltar à central", emoji="↩️", custom_id="pending:shift:back")
    async def back(self, interaction, button):
        await authorize(interaction, self.owner_id, self.guild_id, review=False)
        from cogs.pending_center import open_pending_center

        await open_pending_center(interaction)


class ReviewReasonModal(discord.ui.Modal, title="Revisar sessão de ponto"):
    reason = discord.ui.TextInput(
        label="Motivo da revisão", style=discord.TextStyle.paragraph, min_length=3, max_length=500
    )

    def __init__(self, owner_id: int, guild_id: int, shift_id: int, action: str):
        super().__init__()
        self.owner_id, self.guild_id, self.shift_id, self.action = (
            owner_id,
            guild_id,
            shift_id,
            action,
        )

    async def on_submit(self, interaction):
        await interaction.response.defer(ephemeral=True)
        await authorize(interaction, self.owner_id, self.guild_id)
        await current_session(interaction, self.shift_id)
        reason = str(self.reason).strip()
        if not 3 <= len(reason) <= 500 or self.action not in {"CONFIRMAR", "CONTINUAR"}:
            raise ValidationError("Informe um motivo entre 3 e 500 caracteres e uma ação válida.")
        action_text = (
            "encerrar a sessão conforme as regras atuais de validação"
            if self.action == "CONFIRMAR"
            else "retomar a sessão na call autorizada atual do integrante"
        )
        embed = branded_embed(
            interaction.client.config.branding,
            title="Confirmar revisão de ponto",
            description=f"Você vai **{action_text}**.\n\n**Motivo:** {discord.utils.escape_markdown(reason)}\n\nA sessão será conferida novamente ao confirmar.",
        )
        await interaction.followup.send(
            embed=embed,
            view=ReviewConfirmView(
                self.owner_id, self.guild_id, self.shift_id, self.action, reason
            ),
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    async def on_error(self, interaction, error):
        await respond_error(interaction, error)


class ReviewConfirmView(ErrorView):
    def __init__(self, owner_id: int, guild_id: int, shift_id: int, action: str, reason: str):
        super().__init__(timeout=180)
        self.owner_id, self.guild_id, self.shift_id, self.action, self.reason = (
            owner_id,
            guild_id,
            shift_id,
            action,
            reason,
        )

    @discord.ui.button(label="Confirmar revisão", style=discord.ButtonStyle.success)
    async def confirm(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        await authorize(interaction, self.owner_id, self.guild_id)
        row = await current_session(interaction, self.shift_id)
        if (
            self.action not in {"CONFIRMAR", "CONTINUAR"}
            or not 3 <= len(self.reason.strip()) <= 500
        ):
            raise ValidationError("Confirmação inválida. Abra a revisão novamente.")
        voice_channel_id = None
        if self.action == "CONTINUAR":
            member = await asyncio.wait_for(
                interaction.guild.fetch_member(int(row["discord_id"])), timeout=10
            )
            voice_channel_id = (
                member.voice.channel.id if member.voice and member.voice.channel else None
            )
        result = await interaction.client.services.shifts.review_shift(
            interaction.guild.id,
            self.shift_id,
            self.action,
            interaction.user.id,
            self.reason,
            voice_channel_id,
        )
        self.stop()
        message = (
            "Sessão encerrada; a regra de mínimo e o histórico foram preservados."
            if result.value == "CLOSED"
            else "Sessão retomada na call autorizada."
        )
        await interaction.edit_original_response(
            content=message, embed=None, view=None, allowed_mentions=discord.AllowedMentions.none()
        )

    @discord.ui.button(label="Cancelar", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        await authorize(interaction, self.owner_id, self.guild_id, review=False)
        self.stop()
        await interaction.edit_original_response(
            content="Revisão cancelada; a sessão foi preservada.", embed=None, view=None
        )


async def open_pending_shift_review(interaction, shift_id: int):
    if not interaction.guild:
        raise PermissionDenied("Use a revisão dentro do servidor.")
    await interaction.response.defer(ephemeral=True)
    await authorize(interaction, interaction.user.id, interaction.guild.id)
    row = await current_session(interaction, shift_id)
    embed = branded_embed(
        interaction.client.config.branding,
        title="⏱️ Revisão de sessão • CHOQUE",
        description=f"**Integrante:** <@{row['discord_id']}>\n**Situação:** aguardando conferência após recuperação.\n\nEscolha encerrar o período registrado ou continuar na call atual do integrante. O motivo e a confirmação serão solicitados antes da decisão.",
    )
    await interaction.edit_original_response(
        content=None,
        embed=embed,
        view=ShiftReviewView(interaction.user.id, interaction.guild.id, shift_id),
        allowed_mentions=discord.AllowedMentions.none(),
    )
