from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

import discord
from discord.ext import commands, tasks

from choque.errors import PermissionDenied, ValidationError
from choque.invasion_renderer import InvasionRenderer

from .config_ui import respond_error

LOGGER = logging.getLogger(__name__)


def cog(interaction):
    controller = interaction.client.get_cog("InvasionCommands")
    if controller is None:
        raise ValidationError("Central temporariamente indisponível.")
    return controller


async def live_member(interaction, guild_id, permission):
    controller = cog(interaction)
    guild = interaction.client.get_guild(guild_id)
    if guild is None or (interaction.guild and interaction.guild.id != guild_id):
        raise PermissionDenied("Servidor não corresponde à operação.")
    try:
        member = await guild.fetch_member(interaction.user.id)
    except discord.HTTPException as exc:
        raise PermissionDenied("Presença no servidor não confirmada.") from exc
    await controller.services.modules.require_enabled(guild_id, "INVASIONS")
    if await controller.services.permissions.has(member, permission):
        return member
    if permission in {"invasion.setup", "invasion.manage"}:
        access = await controller.services.permissions.resolve_member_access(guild_id, member.id)
        denies = set(access.denied_permissions) if access else set()
        live = await controller.services.permissions.permissions_for(
            guild_id, [r.id for r in member.roles]
        )
        denies.update(getattr(live, "denied", ()))
        roles = await controller.services.settings.get(
            guild_id,
            "invasion_setup_role_ids"
            if permission == "invasion.setup"
            else "invasion_responsible_role_ids",
            [],
        )
        if (
            permission not in denies
            and "*" not in denies
            and any(r.id in roles for r in member.roles)
        ):
            return member
    raise PermissionDenied("Esta ação exige um responsável autorizado.")


class ErrorView(discord.ui.View):
    async def on_error(self, interaction, error, item):
        await respond_error(interaction, error)


class ErrorModal(discord.ui.Modal):
    async def on_error(self, interaction, error):
        await respond_error(interaction, error)


async def send_text(interaction, text, *, view=None):
    # No mentions from names, notes, or submitted URLs; long briefings remain private files.
    kwargs = {"ephemeral": True, "allowed_mentions": discord.AllowedMentions.none(), "view": view}
    if len(text) <= 1900:
        await interaction.followup.send(text, **kwargs)
    else:
        import io

        await interaction.followup.send(
            "Relatório privado em anexo.",
            file=discord.File(io.BytesIO(text.encode()), filename="operacao.txt"),
            **kwargs,
        )


class InvasionPanel(ErrorView):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Participar / minha escala",
        emoji="🎯",
        custom_id="invasion:member:v1",
        style=discord.ButtonStyle.success,
    )
    async def member(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        actor = await live_member(interaction, interaction.guild_id, "invasion.participate")
        await cog(interaction).choose(interaction, actor.guild.id, admin=False)

    @discord.ui.button(label="Gerenciar operação", emoji="🎖️", custom_id="invasion:manage:v1")
    async def manage(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        await cog(interaction).scope(interaction, interaction.guild_id, None)
        await cog(interaction).choose(interaction, interaction.guild_id, admin=True)

    @discord.ui.button(label="Criar operação", emoji="➕", custom_id="invasion:create:v1")
    async def create(self, interaction, button):
        # A modal is the acknowledgement; permission revalidated after submit before IO/mutation.
        if not interaction.guild_id:
            raise ValidationError("Use o painel no servidor.")
        await interaction.response.send_modal(CreateModal(interaction.guild_id))

    @discord.ui.button(label="Pendências de setagem", emoji="🏷️", custom_id="invasion:setup:v1")
    async def setup_pending(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        member = await live_member(interaction, interaction.guild_id, "invasion.setup")
        controller = cog(interaction)
        pending = await controller.services.invasion_notifications.list_pending(member.guild.id)
        failed = await controller.services.database.fetchall(
            "SELECT application_id,last_error FROM invasion_notification_jobs "
            "WHERE guild_id=? AND status='MANUAL' ORDER BY id DESC LIMIT 25",
            (member.guild.id,),
        )
        text = "SETAGEM DA ORGANIZAÇÃO — não altera os cargos de tag BGR\n"
        text += "\n".join(
            f"#{x['application_id']} • ID {x['discord_id']} • operação #{x['invasion_id']}"
            for x in pending
        )
        text += "\nContato manual: " + ", ".join(
            f"#{x['application_id'] or '-'} ({x['last_error']})" for x in failed
        )
        await send_text(
            interaction, text or "Sem pendências.", view=ResolveFormView(member.guild.id)
        )

    @discord.ui.button(label="Templates / fotos", emoji="🗺️", custom_id="invasion:templates:v1")
    async def templates(self, interaction, button):
        await interaction.response.send_modal(TemplateModal(interaction.guild_id))


class TemplateModal(ErrorModal, title="Configurar template"):
    code = discord.ui.TextInput(label="Código do template: JACARE, CDD ou novo", max_length=40)
    name = discord.ui.TextInput(label="Nome da favela", max_length=120)
    squads = discord.ui.TextInput(
        label="Linhas: CODIGO,VAGAS,FREQUENCIA,RESERVAS",
        max_length=1500,
        style=discord.TextStyle.paragraph,
    )
    markers = discord.ui.TextInput(
        label="Posições aprovadas (JSON, opcional)",
        required=False,
        max_length=2000,
        style=discord.TextStyle.paragraph,
    )
    version = discord.ui.TextInput(
        label="Versão atual (vazio para template novo)", required=False, max_length=8
    )

    def __init__(self, guild):
        super().__init__()
        self.guild = guild

    async def on_submit(self, interaction):
        await interaction.response.defer(ephemeral=True)
        actor = await live_member(interaction, self.guild, "invasion.settings")
        controller = cog(interaction)
        try:
            rows = [
                line.strip().split(",") for line in str(self.squads).splitlines() if line.strip()
            ]
            squads = [
                {
                    "code": r[0].strip(),
                    "capacity": int(r[1]),
                    "frequency": int(r[2]),
                    "reserves": int(r[3]) if len(r) > 3 else 2,
                }
                for r in rows
            ]
            markers = json.loads(str(self.markers)) if str(self.markers) else None
        except (ValueError, IndexError) as exc:
            raise ValidationError("Formato de template ou posições inválido.") from exc
        template = await controller.services.invasions.configure_template(
            self.guild,
            actor.id,
            code=str(self.code),
            name=str(self.name),
            squads=squads,
            expected_version=int(str(self.version)) if str(self.version) else None,
        )
        if markers is not None:
            config = controller.renderer._path(f"templates/{self.guild}/{template}.json")
            if not config.is_file():
                raise ValidationError(
                    "Template salvo. Envie primeiro uma foto real aprovada para configurar as posições."
                )
            old = json.loads(config.read_text("utf-8"))
            await asyncio.to_thread(
                controller.renderer.configure_template,
                self.guild,
                str(template),
                old["asset"],
                markers,
            )
        await send_text(
            interaction,
            f"Template #{template} salvo. Para foto real: mencione o bot com uma imagem e "
            f"`invasao-foto {str(self.code).upper()}` no canal da Central. Sem foto/posições aprovadas não inventamos mapa.",
        )


class CreateModal(ErrorModal, title="Criar operação"):
    template = discord.ui.TextInput(label="Favela: JACARE ou CDD", max_length=40, default="JACARE")
    date = discord.ui.TextInput(label="Data local: DD/MM/AAAA HH:MM", max_length=16)
    title_input = discord.ui.TextInput(label="Nome da operação", max_length=160)
    deadline = discord.ui.TextInput(
        label="Prazo de setagem (mesmo formato, opcional)", required=False, max_length=16
    )

    def __init__(self, guild_id):
        super().__init__()
        self.guild_id = guild_id

    async def on_submit(self, interaction):
        await interaction.response.defer(ephemeral=True)
        actor = await live_member(interaction, self.guild_id, "invasion.manage")
        controller = cog(interaction)
        timezone = await controller.services.settings.get(
            self.guild_id, "timezone", "America/Sao_Paulo"
        )
        try:
            scheduled = int(
                datetime.strptime(str(self.date), "%d/%m/%Y %H:%M")
                .replace(tzinfo=ZoneInfo(timezone))
                .timestamp()
                * 1000
            )
            deadline = (
                int(
                    datetime.strptime(str(self.deadline), "%d/%m/%Y %H:%M")
                    .replace(tzinfo=ZoneInfo(timezone))
                    .timestamp()
                    * 1000
                )
                if str(self.deadline)
                else None
            )
        except ValueError as exc:
            raise ValidationError("Data inválida; use DD/MM/AAAA HH:MM.") from exc
        await controller.services.invasions.ensure_default_templates(self.guild_id, actor.id)
        inv = await controller.services.invasions.create_invasion(
            self.guild_id,
            str(self.template),
            scheduled_at=scheduled,
            timezone=timezone,
            actor_id=actor.id,
            title=str(self.title_input),
            setup_deadline_at=deadline,
        )
        await send_text(
            interaction,
            f"Operação #{inv['id']} criada em rascunho. Revise e abra as candidaturas.",
            view=OperationView(self.guild_id, inv["id"], True),
        )


class OperationPicker(discord.ui.Select):
    def __init__(self, guild_id, rows, admin):
        self.guild_id, self.admin = guild_id, admin
        super().__init__(
            placeholder="Selecione a operação",
            options=[
                discord.SelectOption(
                    label=f"#{r['id']} {r['title']}"[:100],
                    value=str(r["id"]),
                    description=r["status"],
                )
                for r in rows
            ],
        )

    async def callback(self, interaction):
        await interaction.response.defer(ephemeral=True)
        inv = int(self.values[0])
        if self.admin:
            await cog(interaction).scope(interaction, self.guild_id, inv)
        else:
            await live_member(interaction, self.guild_id, "invasion.participate")
        await cog(interaction).show(interaction, self.guild_id, inv, self.admin)


class PickerView(ErrorView):
    def __init__(self, guild, rows, admin):
        super().__init__(timeout=300)
        self.add_item(OperationPicker(guild, rows[:25], admin))


class SetupChoice(ErrorView):
    def __init__(self, guild, app, version):
        super().__init__(timeout=300)
        self.guild, self.app, self.version = guild, app, version

    async def declare(self, interaction, value):
        await interaction.response.defer(ephemeral=True)
        actor = await live_member(interaction, self.guild, "invasion.participate")
        result = await cog(interaction).services.invasion_notifications.declare_setup(
            self.guild, self.app, actor.id, value, expected_version=self.version
        )
        await send_text(
            interaction,
            "Candidatura enviada para análise."
            if value
            else "Pendência registrada. Os responsáveis serão avisados; sua candidatura será liberada após regularização.",
        )
        return result

    @discord.ui.button(label="Já estou setado", emoji="✅", style=discord.ButtonStyle.success)
    async def yes(self, interaction, button):
        await self.declare(interaction, True)

    @discord.ui.button(label="Ainda não estou setado", emoji="❌", style=discord.ButtonStyle.danger)
    async def no(self, interaction, button):
        await self.declare(interaction, False)


class ResolveView(ErrorView):
    def __init__(self, guild, app):
        super().__init__(timeout=None)
        button = discord.ui.Button(
            label="Confirmar setagem regularizada",
            emoji="✅",
            custom_id=f"invasion:resolve:{guild}:{app}",
        )

        async def callback(interaction):
            await interaction.response.defer(ephemeral=True)
            actor = await live_member(interaction, guild, "invasion.setup")
            await cog(interaction).services.invasion_notifications.resolve_setup(
                guild, app, actor.id
            )
            await send_text(
                interaction, "Setagem confirmada. Candidatura liberada e membro avisado."
            )

        button.callback = callback
        self.add_item(button)


class ResolveFormView(ErrorView):
    def __init__(self, guild):
        super().__init__(timeout=300)
        self.guild = guild

    @discord.ui.button(label="Regularizar solicitação")
    async def resolve(self, interaction, button):
        await interaction.response.send_modal(ResolveModal(self.guild))


class ResolveModal(ErrorModal, title="Confirmar setagem regularizada"):
    application = discord.ui.TextInput(label="Número da solicitação", max_length=10)

    def __init__(self, guild):
        super().__init__()
        self.guild = guild

    async def on_submit(self, interaction):
        await interaction.response.defer(ephemeral=True)
        actor = await live_member(interaction, self.guild, "invasion.setup")
        await cog(interaction).services.invasion_notifications.resolve_setup(
            self.guild, int(str(self.application)), actor.id
        )
        await send_text(interaction, "Regularização confirmada e membro avisado.")


class OperationView(ErrorView):
    def __init__(self, guild, inv, admin=False):
        super().__init__(timeout=300)
        self.guild, self.inv, self.admin = guild, inv, admin
        if admin:
            self.add_item(AdminActions(guild, inv))

    @discord.ui.button(label="Candidatar-me", emoji="📝", style=discord.ButtonStyle.success)
    async def apply(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        actor = await live_member(interaction, self.guild, "invasion.participate")
        controller = cog(interaction)
        app = await controller.services.database.fetchone(
            "SELECT * FROM invasion_applications WHERE guild_id=? AND "
            "invasion_id=? AND discord_id=?",
            (self.guild, self.inv, actor.id),
        )
        if app is None:
            app = await controller.services.invasions.register_interest(
                self.guild, self.inv, actor.id
            )
        if app["status"] != "AWAITING_SETUP":
            await send_text(interaction, f"Sua candidatura está em {app['status']}.")
            return
        await send_text(
            interaction,
            "Você já está setado na organização do Discord?",
            view=SetupChoice(self.guild, app["id"], app["version"]),
        )

    @discord.ui.button(label="Confirmar presença", emoji="✅")
    async def checkin(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        actor = await live_member(interaction, self.guild, "invasion.participate")
        await cog(interaction).services.invasions.check_in(self.guild, self.inv, actor.id)
        await send_text(interaction, "Presença confirmada.")

    @discord.ui.button(label="Minha posição / briefing", emoji="📍")
    async def briefing(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        actor = await live_member(interaction, self.guild, "invasion.participate")
        controller = cog(interaction)
        await send_text(
            interaction,
            await controller.services.invasions.briefing(self.guild, self.inv, discord_id=actor.id),
        )
        await controller.visual(interaction, self.guild, self.inv, discord_id=actor.id)

    @discord.ui.button(label="Preferências", emoji="📋")
    async def preferences(self, interaction, button):
        await interaction.response.send_modal(PreferencesModal(self.guild))

    @discord.ui.button(label="Enviar mídia / resultado", emoji="🎬")
    async def results(self, interaction, button):
        await interaction.response.send_modal(ResultModal(self.guild, self.inv))


class PreferencesModal(ErrorModal, title="Preferências de escala"):
    squads = discord.ui.TextInput(
        label="Esquadrões preferidos (separados por vírgula)", max_length=100
    )
    experience = discord.ui.TextInput(
        label="Experiência / veículos",
        required=False,
        max_length=1000,
        style=discord.TextStyle.paragraph,
    )

    def __init__(self, guild):
        super().__init__()
        self.guild = guild

    async def on_submit(self, interaction):
        await interaction.response.defer(ephemeral=True)
        actor = await live_member(interaction, self.guild, "invasion.participate")
        await cog(interaction).services.invasions.set_preferences(
            self.guild,
            actor.id,
            squads=[x.strip() for x in str(self.squads).split(",")],
            experience=str(self.experience),
        )
        await send_text(
            interaction, "Preferências salvas. A escala depende da confirmação do responsável."
        )


class ResultModal(ErrorModal, title="Mídia / resultado da operação"):
    url = discord.ui.TextInput(label="Link HTTPS da evidência / mídia", max_length=2048)
    note = discord.ui.TextInput(
        label="Descrição / ocorrência", max_length=1000, style=discord.TextStyle.paragraph
    )
    kills = discord.ui.TextInput(
        label="Quantidade de kills (opcional)", required=False, max_length=4
    )

    def __init__(self, guild, inv):
        super().__init__()
        self.guild, self.inv = guild, inv

    async def on_submit(self, interaction):
        await interaction.response.defer(ephemeral=True)
        actor = await live_member(interaction, self.guild, "invasion.participate")
        service = cog(interaction).services.invasions
        # A rejected result must not leave a ghost media record.
        async with service.database.transaction():
            media = await service.record_media(
                self.guild, self.inv, actor.id, str(self.url), note=str(self.note)
            )
            result = await service.record_result(
                self.guild,
                self.inv,
                actor.id,
                description=str(self.note),
                media_id=media,
                quantity=int(str(self.kills)) if str(self.kills) else None,
            )
        await send_text(interaction, f"Registro #{result} recebido. A validação é humana.")


class AdminActions(discord.ui.Select):
    def __init__(self, guild, inv):
        self.guild, self.inv = guild, inv
        super().__init__(
            placeholder="Ação administrativa",
            options=[
                discord.SelectOption(label=label, value=key)
                for key, label in (
                    ("open", "Abrir candidaturas"),
                    ("close", "Fechar candidaturas"),
                    ("review", "Revisar checklist / ausências"),
                    ("approve", "Aprovar candidato"),
                    ("reject", "Recusar candidato"),
                    ("assign", "Escalar candidato"),
                    ("replace", "Substituir / promover reserva / sucessão"),
                    ("presence", "Confirmar presença manual"),
                    ("start", "Iniciar operação"),
                    ("finish", "Encerrar e gerar relatório"),
                    ("cancel", "Cancelar operação"),
                    ("kills", "Validar kills"),
                    ("occurrences", "Validar ocorrência"),
                    ("suggest", "Sugerir escala"),
                    ("briefing", "Briefing / visual do esquadrão"),
                    ("history", "Histórico e relatório final"),
                    ("capacity", "Configurar capacidade do template"),
                    ("confirm", "Confirmar revisão / briefing / visual"),
                )
            ],
        )

    async def callback(self, interaction):
        action = self.values[0]
        if action in {
            "approve",
            "reject",
            "assign",
            "replace",
            "presence",
            "start",
            "finish",
            "cancel",
            "kills",
            "occurrences",
            "capacity",
            "confirm",
        }:
            await interaction.response.send_modal(AdminModal(self.guild, self.inv, action))
            return
        await interaction.response.defer(ephemeral=True)
        controller = cog(interaction)
        scope = await controller.scope(interaction, self.guild, self.inv)
        service = controller.services.invasions
        inv = await service.get_invasion(self.guild, self.inv)
        if action in {"open", "close", "review", "suggest", "history"} and scope is not None:
            raise PermissionDenied("Esta ação exige responsável geral da operação.")
        if action == "open":
            await service.open_registration(
                self.guild, self.inv, interaction.user.id, expected_version=inv["version"]
            )
            text = "Candidaturas abertas."
        elif action == "close":
            await service.change_state(
                self.guild,
                self.inv,
                interaction.user.id,
                status="REGISTRATION_CLOSED",
                expected_version=inv["version"],
            )
            text = "Candidaturas encerradas."
        elif action == "review":
            text = json.dumps(
                await service.review_invasion(self.guild, self.inv), ensure_ascii=False, indent=2
            )
            text += "\n" + json.dumps(
                await service.absence_summary(self.guild, self.inv), ensure_ascii=False, indent=2
            )
        elif action == "suggest":
            text = "SUGESTÃO — confirme cada alocação; nenhuma mudança automática.\n" + json.dumps(
                await service.suggest_scale(self.guild, self.inv), ensure_ascii=False, indent=2
            )
        elif action == "history":
            history = await service.history(self.guild, self.inv)
            text = history["report"] if history else "Operação ainda não encerrada."
        else:
            text = await service.briefing(self.guild, self.inv, squad_id=scope)
            await controller.visual(interaction, self.guild, self.inv, squad_id=scope)
        await send_text(interaction, text)


class AdminModal(ErrorModal):
    target = discord.ui.TextInput(
        label="Nº candidato / posição / registro ou ID membro", required=False, max_length=20
    )
    replacement = discord.ui.TextInput(
        label="Substituto (nº candidato) / quantidade vagas", required=False, max_length=10
    )
    squad = discord.ui.TextInput(
        label="Esquadrão: P1, P2, PARKOUR, TRONCO...", required=False, max_length=40
    )
    position = discord.ui.TextInput(
        label="MEMBER / RESERVE / LEADER / HELI_PILOT...", required=False, max_length=40
    )
    reason = discord.ui.TextInput(
        label="Motivo / observação (obrigatório em exceções)",
        required=False,
        max_length=1000,
        style=discord.TextStyle.paragraph,
    )

    def __init__(self, guild, inv, action):
        super().__init__(title="Gestão da operação")
        self.guild, self.inv, self.action = guild, inv, action

    async def on_submit(self, interaction):
        await interaction.response.defer(ephemeral=True)
        controller = cog(interaction)
        scope = await controller.scope(interaction, self.guild, self.inv)
        service = controller.services.invasions
        action = self.action
        if scope is not None and action not in {"replace", "kills", "occurrences"}:
            raise PermissionDenied("Esta ação exige responsável geral.")
        inv = await service.get_invasion(self.guild, self.inv)
        target = int(str(self.target)) if str(self.target) else 0
        reason = str(self.reason).strip()
        if action in {"approve", "reject"}:
            app = await service.get_application(self.guild, target)
            if app["invasion_id"] != self.inv:
                raise ValidationError("Candidato pertence a outra operação.")
            await service.decide_application(
                self.guild,
                target,
                interaction.user.id,
                approved=action == "approve",
                expected_version=app["version"],
                reason=reason,
            )
        elif action == "assign":
            pos = str(self.position).strip().upper() or "MEMBER"
            kind = (
                "LEADERSHIP"
                if pos in {"LEADER", "VICE_LEADER", "SECOND_VICE"}
                else "VEHICLE"
                if pos.startswith(("HELI_", "ARMORED_"))
                else pos
            )
            await service.assign_candidate(
                self.guild,
                self.inv,
                target,
                interaction.user.id,
                assignment_type=kind,
                squad_code=str(self.squad).strip() or None,
                position_code=pos if kind in {"LEADERSHIP", "VEHICLE"} else None,
            )
        elif action == "replace":
            assignment = await service.get_assignment(self.guild, target)
            if assignment["invasion_id"] != self.inv:
                raise ValidationError("Posição pertence a outra operação.")
            await service.substitute(
                self.guild,
                target,
                int(str(self.replacement)),
                interaction.user.id,
                expected_version=assignment["version"],
                reason=reason,
                actor_squad_id=scope,
            )
        elif action == "presence":
            await service.check_in(
                self.guild, self.inv, target, actor_id=interaction.user.id, reason=reason
            )
        elif action in {"start", "finish", "cancel"}:
            if reason and action in {"start", "finish"}:
                await live_member(interaction, self.guild, "invasion.override")
            await service.change_state(
                self.guild,
                self.inv,
                interaction.user.id,
                status={"start": "ACTIVE", "finish": "COMPLETED", "cancel": "CANCELLED"}[action],
                expected_version=inv["version"],
                reason=reason,
            )
        elif action in {"kills", "occurrences"}:
            row = await service.database.fetchone(
                f"SELECT * FROM invasion_{action} WHERE guild_id=? AND id=? AND invasion_id=?",
                (self.guild, target, self.inv),
            )
            if row is None:
                raise ValidationError("Registro não encontrado nesta operação.")
            await service.decide_result(
                self.guild,
                target,
                interaction.user.id,
                kind=action,
                approved=str(self.position).upper() != "REJECT",
                expected_version=row["version"],
                reason=reason,
                actor_squad_id=scope,
            )
        elif action == "capacity":
            await live_member(interaction, self.guild, "invasion.settings")
            template = await service.database.fetchone(
                "SELECT * FROM invasion_templates WHERE guild_id=? AND id=?",
                (self.guild, inv["template_id"]),
            )
            await service.configure_squad_capacity(
                self.guild,
                template["code"],
                str(self.squad),
                int(str(self.replacement)),
                interaction.user.id,
                expected_version=template["version"],
            )
        elif action == "confirm":
            await service.confirm_checklist(
                self.guild, self.inv, interaction.user.id, str(self.position).upper()
            )
        await send_text(
            interaction,
            "Alteração concluída e auditada. Atualize a operação para ver o estado atual.",
        )


class InvasionCommands(commands.Cog):
    def __init__(self, bot):
        self.bot, self.services = bot, bot.services
        self.renderer = InvasionRenderer()
        self.bot.add_view(InvasionPanel())
        self._panel_lock = asyncio.Lock()

    async def cog_load(self):
        pending = await self.services.database.fetchall(
            "SELECT guild_id,application_id FROM invasion_org_setup_requests WHERE status='PENDING'"
        )
        for row in pending:
            self.bot.add_view(ResolveView(row["guild_id"], row["application_id"]))

    async def scope(self, interaction, guild, inv):
        try:
            await live_member(interaction, guild, "invasion.manage")
            return None
        except PermissionDenied:
            await live_member(interaction, guild, "invasion.participate")
            rows = await self.services.database.fetchall(
                "SELECT a.squad_id,a.invasion_id FROM invasion_assignments a "
                "JOIN invasion_positions p ON p.id=a.position_id JOIN invasions i ON i.id=a.invasion_id "
                "JOIN members m ON m.id=a.member_id WHERE a.guild_id=? AND a.discord_id=? AND a.status='ACTIVE' "
                "AND p.code='LEADER' AND m.status='ACTIVE' AND i.status NOT IN ('COMPLETED','CANCELLED')",
                (guild, interaction.user.id),
            )
            matched = [x for x in rows if inv is None or x["invasion_id"] == inv]
            if not matched:
                raise PermissionDenied(
                    "Nenhum esquadrão sob sua liderança nesta operação."
                ) from None
            return matched[0]["squad_id"]

    async def choose(self, interaction, guild_id, admin):
        rows = await self.services.invasions.list_invasions(guild_id)
        if not admin:
            rows = [
                r
                for r in rows
                if r["status"] in {"REGISTRATION_OPEN", "REGISTRATION_CLOSED", "ACTIVE"}
            ]
        else:
            scope = await self.scope(interaction, guild_id, None)
            if scope is not None:
                owned = await self.services.database.fetchall(
                    "SELECT invasion_id FROM invasion_assignments WHERE guild_id=? "
                    "AND discord_id=? AND squad_id=? AND status='ACTIVE'",
                    (guild_id, interaction.user.id, scope),
                )
                rows = [r for r in rows if r["id"] in {x[0] for x in owned}]
        await send_text(
            interaction,
            "Selecione a operação." if rows else "Nenhuma operação disponível.",
            view=PickerView(guild_id, rows, admin) if rows else None,
        )

    async def show(self, interaction, guild, inv, admin):
        operation = await self.services.invasions.get_invasion(guild, inv)
        text = f"🎯 {operation['title']} • #{inv}\nSituação: {operation['status']}\n"
        text += f"Início: <t:{operation['scheduled_at'] // 1000}:F>\n"
        if admin:
            scope = await self.scope(interaction, guild, inv)
            if scope is None:
                apps = await self.services.invasions.list_applications(guild, inv)
                text += "\nCandidatos:\n" + "\n".join(
                    f"#{a['id']} {a['mta_nick']} — {a['status']}" for a in apps
                )
                for kind in ("kills", "occurrences"):
                    results = await self.services.database.fetchall(
                        f"SELECT id,created_by,status FROM invasion_{kind} WHERE guild_id=? AND invasion_id=? AND status=?",
                        (guild, inv, "PENDING"),
                    )
                    text += (
                        "\n"
                        + kind
                        + ": "
                        + ", ".join(f"#{r['id']} (ID {r['created_by']})" for r in results)
                    )
        await send_text(interaction, text, view=OperationView(guild, inv, admin))

    async def visual(self, interaction, guild, inv, **scope):
        projection = await self.services.invasions.projection(guild, inv, **scope)
        artifact = await asyncio.to_thread(self.renderer.render_inv, projection)
        await interaction.followup.send(
            "Visual local; foto/posições ainda não configuradas."
            if artifact.fallback
            else "Posições aprovadas.",
            file=discord.File(artifact.path),
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    async def publish_or_refresh(self, guild, channel):
        async with self._panel_lock:
            embed = discord.Embed(
                title="🎯 CENTRAL DE INVASÕES",
                color=0x3B803C,
                description="Operações CHOQUE • planejamento, escala e presença\n"
                "Candidate-se, confirme seu check-in e consulte sua posição.\n"
                "A escala e as substituições são confirmadas pelos responsáveis.",
            )
            panel = await self.services.settings.get_panel(guild.id, "INVASIONS")
            if panel and panel["channel_id"] == channel.id:
                try:
                    message = await channel.fetch_message(panel["message_id"])
                    await message.edit(embed=embed, view=InvasionPanel())
                    return message
                except discord.NotFound:
                    pass
            message = await channel.send(embed=embed, view=InvasionPanel())
            await self.services.settings.upsert_panel(guild.id, "INVASIONS", channel.id, message.id)
            return message

    @commands.Cog.listener()
    async def on_ready(self):
        if self.bot.check_mode:
            return
        for guild in self.bot.guilds:
            if not await self.services.modules.is_enabled(guild.id, "INVASIONS"):
                continue
            await self.services.invasions.ensure_default_templates(guild.id)
            channel_id = await self.services.settings.get(guild.id, "invasion_panel_channel_id")
            channel = guild.get_channel(channel_id) if channel_id else None
            if isinstance(channel, discord.TextChannel):
                try:
                    await self.publish_or_refresh(guild, channel)
                except discord.HTTPException:
                    LOGGER.warning("Invasion panel unavailable guild=%s", guild.id)
        if not self.notifications.is_running():
            self.notifications.start()

    @tasks.loop(seconds=30)
    async def notifications(self):
        for guild in self.bot.guilds:
            try:
                await self.services.modules.require_enabled(guild.id, "INVASIONS")
                await self.services.invasion_notifications.enqueue_due_reminders(guild.id)
                await self.services.invasion_notifications.dispatch(
                    self.bot, guild.id, view_factory=ResolveView
                )
            except Exception:
                # Recover next tick without terminating the Gateway task or emitting real logs/PII.
                LOGGER.warning("Invasion notification tick failed guild=%s", guild.id)

    def cog_unload(self):
        self.notifications.cancel()

    @commands.Cog.listener()
    async def on_member_remove(self, member):
        await self.services.invasions.member_departed(member.guild.id, member.id)

    @commands.Cog.listener()
    async def on_message(self, message):
        if not message.guild or message.author.bot or not message.attachments or not self.bot.user:
            return
        if self.bot.user not in message.mentions or "invasao-foto " not in message.content:
            return
        channel_id = await self.services.settings.get(message.guild.id, "invasion_panel_channel_id")
        if message.channel.id != channel_id:
            return
        try:
            member = await message.guild.fetch_member(message.author.id)
            if not await self.services.permissions.has(member, "invasion.settings"):
                return
            await self.services.modules.require_enabled(message.guild.id, "INVASIONS")
            code = message.content.split("invasao-foto ", 1)[1].split()[0].upper()
            template = await self.services.database.fetchone(
                "SELECT id FROM invasion_templates WHERE guild_id=? AND code=?",
                (message.guild.id, code),
            )
            if (
                template is None
                or len(message.attachments) != 1
                or message.attachments[0].size > 10 * 1024 * 1024
            ):
                raise ValidationError("Template inválido ou imagem acima de 10 MB.")
            data = await message.attachments[0].read()
            asset = await asyncio.to_thread(self.renderer.ingest_image, data)
            await asyncio.to_thread(
                self.renderer.configure_template, message.guild.id, str(template[0]), asset, {}
            )
            await self.services.audit.record(
                message.guild.id,
                "invasion_image_imported",
                actor_id=member.id,
                after={"template": template[0], "asset": asset},
            )
            await message.reply(
                "Foto real aprovada salva. Configure os marcadores no botão Templates / fotos.",
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except (ValidationError, ValueError, discord.HTTPException):
            await message.reply(
                "Não foi possível importar. Confira template, imagem e permissões.",
                allowed_mentions=discord.AllowedMentions.none(),
            )


async def setup(bot):
    await bot.add_cog(InvasionCommands(bot))
