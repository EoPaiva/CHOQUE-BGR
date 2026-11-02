"""Interactive, permission-scoped administrative follow-up panel."""

from __future__ import annotations

import discord

from choque.embeds import branded_embed
from choque.errors import PermissionDenied, ValidationError
from choque.pending_center import LABELS, SOURCES, STATUS, PendingCenter
from choque.time_utils import utc_now_ms
from cogs.config_ui import respond_error


def date_label(value):
    try:
        n = int(value)
        return f"<t:{n // 1000}:R>" if n > 0 else "Horário não registrado"
    except (TypeError, ValueError, OverflowError):
        return "Horário não registrado"


def service(interaction):
    s = interaction.client.services
    return PendingCenter(s.database, s.audit)


async def allowed(interaction, owner, guild, source=None):
    if (
        not interaction.guild
        or interaction.guild.id != guild
        or interaction.user.id != owner
        or not isinstance(interaction.user, discord.Member)
    ):
        raise PermissionDenied("Este painel pertence a outro usuário ou servidor.")
    p = interaction.client.services.permissions
    if not await p.has(interaction.user, "admin.inbox.view"):
        raise PermissionDenied("Permissão de acesso revogada.")
    if source:
        if source not in SOURCES or not await p.has(interaction.user, SOURCES[source][3]):
            raise PermissionDenied("Permissão da fonte revogada.")
        return {source}
    return {name for name, spec in SOURCES.items() if await p.has(interaction.user, spec[3])}


class PendingView(discord.ui.View):
    def __init__(self, owner_id, guild_id, bot=None):
        super().__init__(timeout=600)
        self.owner_id, self.guild_id, self.bot = owner_id, guild_id, bot
        self.source = None
        self.overdue = False
        self.owner_filter = None
        self.search = ""
        self.page = 0
        self.rows = []
        self.total = 0
        self.selected = None
        self.permitted = set()
        self.rebuild()

    async def interaction_check(self, interaction):
        try:
            # Modal and native-flow buttons must keep the initial response available.
            custom_id = (interaction.data or {}).get("custom_id", "")
            if custom_id not in {
                "pending:search",
                "pending:keep",
                "pending:remove",
                "pending:adjust",
                "pending:original",
                "pending:assignee",
            }:
                await interaction.response.defer(ephemeral=True)
            self.permitted = await allowed(
                interaction,
                self.owner_id,
                self.guild_id,
                self.selected["type"] if self.selected else self.source,
            )
            return True
        except Exception as exc:
            await respond_error(interaction, exc)
            return False

    async def on_error(self, interaction, error, item):
        await respond_error(interaction, error)

    def rebuild(self):
        self.clear_items()
        if self.selected:
            self.add_item(Action("Assumir acompanhamento", "take", discord.ButtonStyle.primary))
            self.add_item(Action("Manter prazo / nota", "keep"))
            self.add_item(Action("Remover prazo", "remove"))
            self.add_item(Action("Ajustar prazo", "adjust"))
            self.add_item(AssigneeSelect())
            self.add_item(
                OriginalButton(self.selected["type"], self.bot, self.selected.get("status"))
            )
            self.add_item(Action("Voltar", "back"))
        else:
            self.add_item(SourceSelect(self.permitted))
            if self.rows:
                self.add_item(ItemSelect(self.rows))
            self.add_item(Action("Buscar", "search"))
            self.add_item(
                Action(
                    "Em atraso",
                    "overdue",
                    discord.ButtonStyle.primary if self.overdue else discord.ButtonStyle.secondary,
                )
            )
            self.add_item(OwnerFilterSelect())
            self.add_item(OwnerUserSelect())
            self.add_item(Action("Anterior", "prev", disabled=self.page == 0))
            self.add_item(Action("Próxima", "next", disabled=(self.page + 1) * 10 >= self.total))
            self.add_item(Action("Atualizar", "refresh", discord.ButtonStyle.primary))

    async def show(self, interaction):
        self.permitted = await allowed(
            interaction,
            self.owner_id,
            self.guild_id,
            self.selected["type"] if self.selected else self.source,
        )
        if self.selected:
            found = await service(interaction).get_item(
                self.guild_id, self.selected["type"], self.selected["id"]
            )
            if not found:
                self.selected = None
                return await self.show(interaction)
            self.selected = found
            r = found
            deadline = date_label(r["deadline_at"]) if r["deadline_at"] else "Sem prazo"
            if r["deadline_reference"]:
                deadline += " · referência de 7 dias"
            name = discord.utils.escape_markdown(str(r["display_name"] or "Não informado"))[:100]
            reason = discord.utils.escape_markdown(str(r["wait_reason"] or "Não registrado"))[:500]
            wait_reason = reason if r["type"] == "REGISTRATION_GATE" else "Não registrado"
            context = (
                ""
                if r["type"] == "REGISTRATION_GATE" or not r["wait_reason"]
                else f"\nMotivo informado no processo: {reason}"
            )
            note = discord.utils.escape_markdown(str(r["note"] or "Não registrada"))[:500]
            next_step = (
                "Não há painel de análise para este achado de acesso."
                if r["type"] == "REGISTRATION_ACCESS"
                else "Não há painel de revisão para esta sinalização de patrulha."
                if r["type"] == "PATROL_COMMANDER_FLAG"
                else "Esta sessão não está no estado necessário para revisão de ponto."
                if r["type"] == "SHIFT_REVIEW" and r["status"] != "REVIEW_REQUIRED"
                else "Abra a área original para analisar este item."
            )
            body = (
                f"**{LABELS[r['type']]} #{r['id']}** · {STATUS.get(r['status'], 'Em análise')}\nPessoa: {name}\nCriado: {date_label(r['created'])}\nResponsável: "
                + (f"<@{r['owner_id']}>" if r["owner_id"] else "Não definido")
                + f"\nPrazo de acompanhamento: {deadline}\nMotivo da espera: {wait_reason}{context}\nNota: {note}\nPróximo passo: {next_step}"
            )
        else:
            self.rows, self.total = await service(interaction).list_items(
                self.guild_id,
                self.permitted,
                source=self.source,
                overdue=self.overdue,
                owner=self.owner_filter,
                search=self.search,
                page=self.page,
            )
            if self.page and not self.rows:
                self.page = max(0, (self.total - 1) // 10)
                self.rows, self.total = await service(interaction).list_items(
                    self.guild_id,
                    self.permitted,
                    source=self.source,
                    overdue=self.overdue,
                    owner=self.owner_filter,
                    search=self.search,
                    page=self.page,
                )
            body = (
                "\n".join(
                    f"• **{LABELS[r['type']]} #{r['id']}** · {STATUS.get(r['status'], 'Em análise')} · {date_label(r['created'])}"
                    for r in self.rows
                )
                or "Nenhuma pendência para os filtros selecionados."
            )
            body += f"\n\nTotal: {self.total} · Página {self.page + 1} · Busca: {discord.utils.escape_markdown(self.search)[:80] or 'nenhuma'}"
        self.rebuild()
        embed = branded_embed(
            interaction.client.config.branding,
            title="📥 Central de pendências",
            description=(
                "Organiza acompanhamento; decisão permanece no fluxo original.\n\n" + body
            )[:3900],
        )
        await interaction.edit_original_response(embed=embed, view=self)


class SourceSelect(discord.ui.Select):
    def __init__(self, permitted):
        options = [discord.SelectOption(label="Todas as origens", value="ALL")]
        options += [discord.SelectOption(label=LABELS[x][:100], value=x) for x in sorted(permitted)]
        super().__init__(placeholder="Filtrar origem", options=options)

    async def callback(self, interaction):
        self.view.source = None if self.values[0] == "ALL" else self.values[0]
        self.view.page = 0
        await self.view.show(interaction)


class ItemSelect(discord.ui.Select):
    def __init__(self, rows):
        super().__init__(
            placeholder="Escolha uma pendência",
            options=[
                discord.SelectOption(
                    label=f"{LABELS[r['type']]} #{r['id']} · {r['display_name'] or 'Pessoa não informada'}"[
                        :100
                    ],
                    value=f"{r['type']}:{r['id']}",
                )
                for r in rows
            ],
        )

    async def callback(self, interaction):
        kind, ident = self.values[0].split(":")
        self.view.selected = next(
            (r for r in self.view.rows if r["type"] == kind and r["id"] == int(ident)), None
        )
        if not self.view.selected:
            raise ValidationError("Seleção inválida.")
        await self.view.show(interaction)


async def eligible(interaction, member, source):
    p = interaction.client.services.permissions
    return bool(
        member
        and member.guild.id == interaction.guild.id
        and await p.has(member, "admin.inbox.view")
        and await p.has(member, SOURCES[source][3])
    )


class OwnerFilterSelect(discord.ui.Select):
    def __init__(self):
        super().__init__(
            placeholder="Filtrar responsável",
            options=[
                discord.SelectOption(label="Todos", value="all"),
                discord.SelectOption(label="Meus acompanhamentos", value="mine"),
                discord.SelectOption(label="Sem responsável", value="unassigned"),
            ],
        )

    async def callback(self, interaction):
        value = self.values[0]
        if value not in {"all", "mine", "unassigned"}:
            raise ValidationError("Filtro inválido.")
        self.view.owner_filter = (
            None if value == "all" else interaction.user.id if value == "mine" else "unassigned"
        )
        self.view.page = 0
        await self.view.show(interaction)


class OwnerUserSelect(discord.ui.UserSelect):
    def __init__(self):
        super().__init__(placeholder="Filtrar por uma pessoa", min_values=1, max_values=1)

    async def callback(self, interaction):
        member = interaction.guild.get_member(self.values[0].id)
        if not member:
            raise ValidationError("Membro não pertence a este servidor.")
        self.view.owner_filter, self.view.page = member.id, 0
        await self.view.show(interaction)


class AssigneeSelect(discord.ui.UserSelect):
    def __init__(self):
        super().__init__(
            placeholder="Atribuir acompanhamento a um membro",
            custom_id="pending:assignee",
            min_values=1,
            max_values=1,
        )

    async def callback(self, interaction):
        if not await interaction.client.services.permissions.has(
            interaction.user, "settings.manage"
        ):
            raise PermissionDenied("Atribuir responsável exige settings.manage.")
        member = interaction.guild.get_member(self.values[0].id)
        if not await eligible(interaction, member, self.view.selected["type"]):
            raise ValidationError("Responsável deve ser membro elegível deste servidor.")
        await interaction.response.send_modal(EditModal(self.view, "keep", member.id))


class Action(discord.ui.Button):
    def __init__(self, label, action, style=discord.ButtonStyle.secondary, disabled=False):
        super().__init__(label=label, style=style, custom_id="pending:" + action, disabled=disabled)
        self.action = action

    async def callback(self, interaction):
        v = self.view
        if self.action == "search":
            return await interaction.response.send_modal(SearchModal(v))
        if self.action in {"keep", "remove", "adjust"}:
            if not await interaction.client.services.permissions.has(
                interaction.user, "settings.manage"
            ):
                raise PermissionDenied("Atribuir ou alterar prazo exige settings.manage.")
            return await interaction.response.send_modal(EditModal(v, self.action))
        if self.action == "take":
            r = v.selected
            return await interaction.followup.send(
                "Confirmar que você acompanhará este item? Isso não assume o processo original.",
                view=ConfirmView(v, r, interaction.user.id, r["deadline_at"], r["note"]),
                ephemeral=True,
            )
        elif self.action == "back":
            v.selected = None
        elif self.action == "prev":
            v.page = max(0, v.page - 1)
        elif self.action == "next":
            v.page += 1
        elif self.action == "overdue":
            v.overdue, v.page = not v.overdue, 0
        elif self.action == "mine":
            v.owner_filter, v.page = (None if v.owner_filter else v.owner_id), 0
        await v.show(interaction)


class SearchModal(discord.ui.Modal, title="Buscar pendência"):
    query = discord.ui.TextInput(
        label="Nome, nick, origem ou situação", required=False, max_length=80
    )

    def __init__(self, view):
        super().__init__()
        self.panel = view

    async def on_submit(self, interaction):
        await interaction.response.defer(ephemeral=True)
        await allowed(interaction, self.panel.owner_id, self.panel.guild_id, self.panel.source)
        self.panel.search, self.panel.page = str(self.query).strip(), 0
        await self.panel.show(interaction)

    async def on_error(self, interaction, error):
        await respond_error(interaction, error)


class EditModal(discord.ui.Modal, title="Acompanhamento"):
    def __init__(self, view, mode, selected_owner=None):
        super().__init__()
        self.panel, self.mode, self.snapshot = view, mode, dict(view.selected)
        self.selected_owner = (
            selected_owner if selected_owner is not None else self.snapshot["owner_id"]
        )
        self.note = discord.ui.TextInput(
            label="Motivo ou nota",
            required=False,
            max_length=500,
            style=discord.TextStyle.paragraph,
            default=self.snapshot["note"] or "",
        )
        self.add_item(self.note)
        if mode == "adjust":
            self.hours = discord.ui.TextInput(
                label="Prazo em horas (1 a 720)", required=True, max_length=3
            )
            self.add_item(self.hours)

    async def on_submit(self, interaction):
        await interaction.response.defer(ephemeral=True)
        v, r = self.panel, self.snapshot
        await allowed(interaction, v.owner_id, v.guild_id, r["type"])
        if not await interaction.client.services.permissions.has(
            interaction.user, "settings.manage"
        ):
            raise PermissionDenied("Permissão de configuração revogada.")
        member = interaction.guild.get_member(self.selected_owner) if self.selected_owner else None
        if self.selected_owner and not await eligible(interaction, member, r["type"]):
            raise ValidationError("Responsável deve ser membro elegível deste servidor.")
        if self.mode == "keep":
            deadline = r["deadline_at"]
        elif self.mode == "remove":
            deadline = None
        elif self.mode == "adjust":
            hours = str(self.hours).strip()
            if not hours.isdigit() or not 1 <= int(hours) <= 720:
                raise ValidationError("Prazo deve estar entre 1 e 720 horas.")
            deadline = utc_now_ms() + int(hours) * 3600000
        else:
            raise ValidationError("Ação inválida.")
        note = str(self.note).strip() or None
        label = f"<t:{deadline // 1000}:R>" if deadline else "sem prazo"
        await interaction.followup.send(
            f"Confirme: responsável {member.mention if member else 'nenhum'}; prazo {label}; nota: {discord.utils.escape_markdown(note or 'nenhuma')}.",
            view=ConfirmView(v, r, member.id if member else None, deadline, note, privileged=True),
            ephemeral=True,
        )

    async def on_error(self, interaction, error):
        await respond_error(interaction, error)


class ConfirmView(discord.ui.View):
    def __init__(self, panel, snapshot, owner, deadline, note, privileged=False):
        super().__init__(timeout=180)
        self.panel, self.snapshot = panel, dict(snapshot)
        self.owner, self.deadline, self.note, self.privileged = owner, deadline, note, privileged

    @discord.ui.button(label="Confirmar", style=discord.ButtonStyle.success)
    async def confirm(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        try:
            v, r = self.panel, self.snapshot
            await allowed(interaction, v.owner_id, v.guild_id, r["type"])
            p = interaction.client.services.permissions
            if self.privileged and not await p.has(interaction.user, "settings.manage"):
                raise PermissionDenied("Permissão de configuração revogada.")
            if self.owner:
                member = interaction.guild.get_member(self.owner)
                if not await eligible(interaction, member, r["type"]):
                    raise ValidationError("Responsável não está mais elegível neste servidor.")
            await service(interaction).update(
                v.guild_id,
                r["type"],
                r["id"],
                r["version"],
                interaction.user.id,
                owner_id=self.owner,
                deadline_at=self.deadline,
                note=self.note,
            )
            self.stop()
            await interaction.edit_original_response(
                content="Acompanhamento atualizado. Atualize o painel para ver os dados.", view=None
            )
        except Exception as exc:
            await respond_error(interaction, exc)

    @discord.ui.button(label="Cancelar")
    async def cancel(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        await allowed(interaction, self.panel.owner_id, self.panel.guild_id, self.snapshot["type"])
        self.stop()
        await interaction.edit_original_response(content="Alteração cancelada.", view=None)


ORIGINAL_COGS = {
    "REGISTRATION_GATE": "PersonnelCommands",
    "REGISTRATION_ACCESS": "PersonnelCommands",
    "MEMBER_APPLICATION": "PersonnelCommands",
    "RECRUITMENT_APPLICATION": "TicketCommands",
    "ADMIN_REQUEST": "RequestCommands",
    "COURSE_APPLICATION": "TrainingCommands",
    "SERVICE_TICKET": "TicketCommands",
    "ABSENCE": "RequestCommands",
    "SHIFT_REVIEW": "ShiftCommands",
}


class OriginalButton(discord.ui.Button):
    def __init__(self, source, bot, status=None):
        name = ORIGINAL_COGS.get(source, "OperationsCommands")
        super().__init__(
            label="Abrir fluxo original",
            custom_id="pending:original",
            style=discord.ButtonStyle.primary,
            disabled=source in {"REGISTRATION_ACCESS", "PATROL_COMMANDER_FLAG"}
            or (source == "SHIFT_REVIEW" and status is not None and status != "REVIEW_REQUIRED")
            or bot is None
            or bot.get_cog(name) is None,
        )
        self.source = source

    async def callback(self, interaction):
        source = self.source
        if source in {"REGISTRATION_ACCESS", "PATROL_COMMANDER_FLAG"}:
            raise ValidationError("Não há painel nativo de revisão para esta sinalização.")
        if source == "SHIFT_REVIEW":
            from cogs.pending_shift_review import open_pending_shift_review

            await open_pending_shift_review(interaction, self.view.selected["id"])
            return
        if source == "REGISTRATION_GATE":
            await interaction.response.defer(ephemeral=True)
            from cogs.personnel_commands import (
                GateRegistrationDecisionView,
                require_registration_permission,
            )

            await require_registration_permission(interaction, "registration.review")
            record = await interaction.client.services.registration_gate.get(
                self.view.selected["id"]
            )
            if (
                not record
                or record["guild_id"] != interaction.guild.id
                or record["status"] not in ("PENDING", "REQUIRES_REVIEW")
            ):
                raise ValidationError("Cadastro não está mais pendente neste servidor.")
            await interaction.followup.send(
                f"Revisão de identidade: {discord.utils.escape_markdown(str(record['mta_nick'] or 'Sem nick'))[:100]}",
                view=GateRegistrationDecisionView(
                    int(record["id"]), expected_version=int(record["version"])
                ),
                ephemeral=True,
            )
            return
        if source == "RECRUITMENT_APPLICATION":
            await interaction.response.defer(ephemeral=True)
            from choque.web_outbox import (
                build_recruitment_review_embed,
                build_recruitment_review_view,
            )

            pending = await service(interaction).get_item(
                interaction.guild.id, source, self.view.selected["id"]
            )
            if not pending:
                raise ValidationError("Candidatura não está mais pendente neste servidor.")
            row = await interaction.client.services.database.fetchone(
                "SELECT id, status, protocol, candidate_nick, bgr_id, assigned_to, assigned_at, decided_by, decided_at, internal_reason, entry_method, indicated_by, requested_unit_code, indication_notes FROM recruitment_applications WHERE guild_id=? AND id=?",
                (interaction.guild.id, self.view.selected["id"]),
            )
            if not row:
                raise ValidationError("Candidatura não encontrada.")
            application = dict(row)
            url = await interaction.client.services.settings.get(
                interaction.guild.id, "recruitment_public_url"
            )
            await interaction.followup.send(
                embed=build_recruitment_review_embed(
                    interaction.client.config.branding, application
                ),
                view=build_recruitment_review_view(application, url),
                ephemeral=True,
            )
            return
        if source in ("ADMIN_REQUEST", "ABSENCE"):
            await interaction.response.defer(ephemeral=True)
            from cogs.request_commands import RequestDecisionView, require_request_admin

            await require_request_admin(interaction)
            table = "administrative_requests" if source == "ADMIN_REQUEST" else "absence_requests"
            row = await interaction.client.services.database.fetchone(
                f"SELECT id, discord_id FROM {table} WHERE guild_id=? AND id=? AND status='PENDING'",
                (interaction.guild.id, self.view.selected["id"]),
            )
            if not row:
                raise ValidationError("Solicitação não está mais pendente neste servidor.")
            view = RequestDecisionView(
                "ADMIN" if source == "ADMIN_REQUEST" else "ABSENCE",
                int(row["id"]),
                int(row["discord_id"]),
            )
            await interaction.followup.send(
                f"Análise de {LABELS[source].lower()} de <@{row['discord_id']}>.",
                view=view,
                ephemeral=True,
            )
            return
        if source == "SERVICE_TICKET":
            await interaction.response.defer(ephemeral=True)
            from cogs.ticket_commands import (
                TicketDecisionView,
                require_reviewer,
                ticket_detail_embed,
            )

            await require_reviewer(interaction, "ticket.review", "TICKETS")
            if not await service(interaction).get_item(
                interaction.guild.id, source, self.view.selected["id"]
            ):
                raise ValidationError("Atendimento não está mais pendente neste servidor.")
            ticket = await interaction.client.services.tickets.get(
                interaction.guild.id, self.view.selected["id"]
            )
            await interaction.followup.send(
                embed=ticket_detail_embed(interaction.client, ticket),
                view=TicketDecisionView(
                    int(ticket["id"]),
                    ticket_type=str(ticket["ticket_type"]),
                    permission="ticket.review",
                    module="TICKETS",
                ),
                ephemeral=True,
            )
            return
        if source in ("REGISTRATION_ACCESS", "MEMBER_APPLICATION"):
            from cogs.personnel_commands import PersonnelAdminView

            await interaction.response.send_message(
                "Central de pessoal:", view=PersonnelAdminView(), ephemeral=True
            )
            return
        if source == "COURSE_APPLICATION":
            await interaction.response.defer(ephemeral=True)
            from cogs.training_commands import (
                CourseApplicationDecisionView,
                build_course_application_embed,
                require_training_admin,
            )

            await require_training_admin(interaction)
            row = await interaction.client.services.database.fetchone(
                "SELECT a.id,a.discord_id,a.submitted_at,c.name AS course_name,c.passing_score,m.mta_nick "
                "FROM course_applications a JOIN course_catalog c ON c.id=a.course_id AND c.guild_id=a.guild_id "
                "JOIN members m ON m.id=a.member_id AND m.guild_id=a.guild_id "
                "WHERE a.guild_id=? AND a.id=? AND a.status='PENDING'",
                (interaction.guild.id, self.view.selected["id"]),
            )
            if not row:
                raise ValidationError("Inscrição não está mais pendente neste servidor.")
            await interaction.followup.send(
                embed=build_course_application_embed(interaction.client, row),
                view=CourseApplicationDecisionView(int(row["id"])),
                ephemeral=True,
            )
            return
        if source == "ACTIVITY_SWAP":
            await interaction.response.defer(ephemeral=True)
            from cogs.operations_commands import AdminSwapDecisionView, require_admin

            await require_admin(interaction, "swap.review")
            row = await interaction.client.services.database.fetchone(
                "SELECT id, activity_name, requester_discord_id, target_discord_id FROM activity_swap_requests "
                "WHERE guild_id=? AND id=? AND status='WAITING_COMMAND'",
                (interaction.guild.id, self.view.selected["id"]),
            )
            if not row:
                raise ValidationError("Troca não está mais pendente neste servidor.")
            name = discord.utils.escape_markdown(str(row["activity_name"]))[:100]
            await interaction.followup.send(
                f"Troca de **{name}** entre <@{row['requester_discord_id']}> e <@{row['target_discord_id']}>; aguarda decisão do comando.",
                view=AdminSwapDecisionView(int(row["id"])),
                ephemeral=True,
            )
            return
        mapping = {
            "ADMIN_REQUEST": ("RequestCommands", "open_admin"),
            "COURSE_APPLICATION": ("TrainingCommands", "open_admin"),
            "SERVICE_TICKET": ("TicketCommands", "open_admin"),
            "ABSENCE": ("RequestCommands", "open_admin"),
        }
        name, method = mapping.get(source, ("OperationsCommands", "open_admin"))
        cog = interaction.client.get_cog(name)
        if cog is None or not hasattr(cog, method):
            raise ValidationError("Fluxo original indisponível neste momento.")
        await getattr(cog, method)(interaction)


async def open_pending_center(interaction):
    if not interaction.guild:
        raise PermissionDenied("Use este painel em um servidor.")
    await interaction.response.defer(ephemeral=True)
    view = PendingView(interaction.user.id, interaction.guild.id, interaction.client)
    await view.show(interaction)
