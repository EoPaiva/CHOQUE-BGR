from __future__ import annotations

import json

import discord

from choque.career_publications import include_public_reason
from choque.errors import NotFoundError, PermissionDenied, ValidationError
from choque.models import PersonnelActionType
from cogs.config_ui import respond_error


async def require_publication_permission(interaction, permission: str):
    if not interaction.guild or not isinstance(interaction.user, discord.Member):
        raise PermissionDenied("Use este controle dentro do servidor.")
    services = interaction.client.services
    await services.modules.require_enabled(interaction.guild.id, "CAREER")
    if not await services.permissions.has(interaction.user, permission):
        raise PermissionDenied("Você não possui a permissão específica para este controle.")
    return services


async def publication_from_message(interaction):
    if not interaction.message or interaction.message.author.id != interaction.client.user.id:
        raise NotFoundError("Boletim canônico não encontrado.")
    row = await interaction.client.services.database.fetchone(
        "SELECT * FROM career_notifications WHERE guild_id=? AND channel_id=? AND channel_message_id=? "
        "AND notification_type IN ('PROMOTION','DEMOTION')",
        (interaction.guild.id, interaction.channel_id, interaction.message.id),
    )
    if not row:
        raise NotFoundError("Boletim canônico não encontrado nesta guild.")
    return row


class PublicationModal(discord.ui.Modal):
    async def on_error(self, interaction, error):
        await respond_error(interaction, error)


class PublicReasonModal(PublicationModal, title="Incluir motivo público"):
    reason = discord.ui.TextInput(
        label="Motivo que será publicado no canal",
        style=discord.TextStyle.paragraph,
        min_length=3,
        max_length=500,
    )

    def __init__(self, row, owner_id: int):
        super().__init__()
        self.notification_id = int(row["id"])
        self.version = int(row["reason_version"])
        self.owner_id = owner_id
        self.reason.default = row["public_reason"] or ""

    async def on_submit(self, interaction):
        services = await require_publication_permission(interaction, "career.notification.reason")
        if interaction.user.id != self.owner_id:
            raise PermissionDenied("Este formulário pertence a outro responsável.")
        version = await include_public_reason(
            services.database,
            services.audit,
            guild_id=interaction.guild.id,
            notification_id=self.notification_id,
            actor_id=interaction.user.id,
            reason=str(self.reason),
            expected_version=self.version,
            now=services.career.clock(),
        )
        await interaction.response.send_message(
            f"Motivo público v{version} registrado. A mesma mensagem será atualizada pela fila durável.",
            ephemeral=True,
        )


class MovementRevisionModal(PublicationModal):
    reason = discord.ui.TextInput(
        label="Justificativa interna (não publicada)",
        style=discord.TextStyle.paragraph,
        min_length=3,
        max_length=500,
    )

    def __init__(self, row, owner_id: int, kind: str):
        super().__init__(
            title="Reverter movimentação" if kind == "REVERSAL" else "Corrigir movimentação"
        )
        self.row = dict(row)
        self.owner_id = owner_id
        self.kind = kind
        self.target_rank = None
        if kind == "CORRECTION":
            self.target_rank = discord.ui.TextInput(
                label="ID interno da patente de destino", min_length=1, max_length=10
            )
            self.add_item(self.target_rank)

    async def on_submit(self, interaction):
        services = await require_publication_permission(interaction, "career.movement.revise")
        if interaction.user.id != self.owner_id:
            raise PermissionDenied("Este formulário pertence a outro responsável.")
        original = await services.database.fetchone(
            "SELECT pa.*, fr.name AS from_name, tr.name AS to_name FROM personnel_actions pa "
            "LEFT JOIN ranks fr ON fr.id=pa.from_rank_id LEFT JOIN ranks tr ON tr.id=pa.to_rank_id "
            "WHERE pa.guild_id=? AND pa.id=? AND pa.discord_id=?",
            (interaction.guild.id, self.row["subject_id"], self.row["target_discord_id"]),
        )
        if not original:
            raise NotFoundError("Somente decisões canônicas de carreira podem ser revisadas aqui.")
        if self.kind == "REVERSAL":
            target_id = original["from_rank_id"]
        else:
            text = str(self.target_rank).strip()
            if not text.isdecimal():
                raise ValidationError(
                    "Informe o ID interno da patente, disponível na Administração."
                )
            target_id = int(text)
        rank = await services.database.fetchone(
            "SELECT id,name,level FROM ranks WHERE guild_id=? AND id=? AND active=1",
            (interaction.guild.id, target_id),
        )
        if not rank:
            raise ValidationError("A patente de destino precisa existir e estar ativa.")
        await interaction.response.send_message(
            content=f"Confirmar {'reversão' if self.kind == 'REVERSAL' else 'correção'} da ação #{original['id']}? "
            f"Patente atual registrada: {original['to_name']}. Destino: {rank['name']}. "
            "A confirmação revalida o histórico; nenhum registro anterior será apagado. "
            "A progressão automática ficará suspensa até uma nova movimentação humana de patente.",
            view=RevisionConfirmation(
                self.owner_id, dict(original), dict(rank), self.kind, str(self.reason)
            ),
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )


class RevisionConfirmation(discord.ui.View):
    def __init__(self, owner_id, original, rank, kind, reason):
        super().__init__(timeout=180)
        self.owner_id, self.original, self.rank, self.kind, self.reason = (
            owner_id,
            original,
            rank,
            kind,
            reason,
        )

    async def on_error(self, interaction, error, item):
        await respond_error(interaction, error)

    @discord.ui.button(label="Confirmar revisão", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction, button):
        services = await require_publication_permission(interaction, "career.movement.revise")
        if interaction.user.id != self.owner_id:
            raise PermissionDenied("Esta confirmação pertence a outro responsável.")
        profile = await services.personnel.career_profile(
            interaction.guild.id, self.original["discord_id"]
        )
        action = (
            PersonnelActionType.PROMOTION
            if self.rank["level"] > int(profile["rank_level"] or 0)
            else PersonnelActionType.DEMOTION
        )
        result = await services.personnel.change_rank_to(
            interaction.guild.id,
            self.original["discord_id"],
            self.rank["id"],
            action,
            interaction.user.id,
            self.reason,
            movement_kind=self.kind,
            related_action_id=self.original["id"],
            enqueue_discord_sync=True,
        )
        await interaction.response.edit_message(
            content=f"Revisão #{result['action_id']} gravada. Sincronização e boletim enfileirados.",
            view=None,
        )

    @discord.ui.button(label="Cancelar", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction, button):
        if interaction.user.id != self.owner_id:
            raise PermissionDenied("Esta confirmação pertence a outro responsável.")
        await interaction.response.edit_message(
            content="Revisão cancelada; nada foi alterado.", view=None
        )


class CareerPublicationView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    async def on_error(self, interaction, error, item):
        await respond_error(interaction, error)

    @discord.ui.button(label="Incluir motivo", custom_id="career:public-reason:v1")
    async def reason(self, interaction, button):
        await require_publication_permission(interaction, "career.notification.reason")
        row = await publication_from_message(interaction)
        await interaction.response.send_modal(PublicReasonModal(row, interaction.user.id))

    async def revise(self, interaction, kind):
        await require_publication_permission(interaction, "career.movement.revise")
        row = await publication_from_message(interaction)
        payload = json.loads(row["payload_json"])
        if payload.get("source") == "DISCORD_ROLE_CHANGE":
            raise ValidationError(
                "Mudanças diretas de cargos devem ser conferidas na gestão de patentes."
            )
        await interaction.response.send_modal(MovementRevisionModal(row, interaction.user.id, kind))

    @discord.ui.button(
        label="Corrigir", custom_id="career:correct:v1", style=discord.ButtonStyle.secondary
    )
    async def correct(self, interaction, button):
        await self.revise(interaction, "CORRECTION")

    @discord.ui.button(
        label="Reverter", custom_id="career:reverse:v1", style=discord.ButtonStyle.secondary
    )
    async def reverse(self, interaction, button):
        await self.revise(interaction, "REVERSAL")
