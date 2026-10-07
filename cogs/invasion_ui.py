"""Private, named choices for the invasion adapter. Domain IDs and CAS stay internal."""

from __future__ import annotations

import asyncio
import re
import uuid

import discord

from choque.errors import PermissionDenied, ValidationError
from choque.invasion_operations import template_name_key
from choque.invasions import LEADERSHIP_POSITIONS, VEHICLE_POSITIONS

from .invasion_commands import (
    CreateModal,
    ErrorModal,
    ErrorView,
    ResultModal,
    cog,
    live_member,
    send_text,
)


class ResponsibleArea(ErrorView):
    def __init__(self):
        from .invasion_commands import InvasionPanel

        super().__init__(timeout=300)
        panel = InvasionPanel(legacy=True)
        for source in panel.children:
            if source.custom_id in {
                "invasion:schedule:v3",
                "invasion:setup:v1",
                "invasion:templates:v1",
            }:
                button = discord.ui.Button(label=source.label, emoji=source.emoji)
                button.callback = source.callback
                self.add_item(button)


class MemberArea(ErrorView):
    def __init__(self):
        from .invasion_commands import InvasionMemberPanel

        super().__init__(timeout=300)
        for source in InvasionMemberPanel(legacy=True).children:
            if source.custom_id in {"invasion:leader:v2", "invasion:responsible:v2"}:
                button = discord.ui.Button(label=source.label, emoji=source.emoji)
                button.callback = source.callback
                self.add_item(button)


STATUSES = {
    "DRAFT": "Em preparação",
    "REGISTRATION_OPEN": "Inscrições abertas",
    "REGISTRATION_CLOSED": "Inscrições encerradas",
    "ACTIVE": "Em andamento",
    "COMPLETED": "Encerrada",
    "CANCELLED": "Cancelada",
    "AWAITING_SETUP": "Aguardando setagem",
    "CANDIDATE": "Aguardando análise",
    "CONFIRMED": "Confirmado",
    "REJECTED": "Recusado",
    "ARCHIVED": "Arquivado",
    "PENDING": "Aguardando validação",
    "APPROVED": "Validado",
    "PRESENT": "Presença confirmada",
    "ABSENT": "Presença não confirmada",
    "MEMBER": "Titular",
    "RESERVE": "Reserva",
    "LEADERSHIP": "Liderança",
    "VISUAL": "posições e fotos",
    "BRIEFING": "orientações",
    "REVIEW": "revisão da escala",
    **{code: name for code, name, _ in LEADERSHIP_POSITIONS + VEHICLE_POSITIONS},
}


def status_label(value):
    return STATUSES.get(value, "Aguardando atualização")


def plain_text(value):
    """Hide technical tokens emitted by the legacy domain's human reports."""
    value = re.sub(r"#\d+\s*", "", str(value))
    value = re.sub(r"Identidade inativa: posição \d+", "Cadastro inativo na escala", value)
    for token in sorted(STATUSES, key=len, reverse=True):
        value = re.sub(rf"\b{token}\b", STATUSES[token], value)
    return value


async def operation_text(service, guild, inv, text):
    for squad in await service.invasion_squads(guild, inv):
        text = str(text).replace(squad["code"], squad["name"])
    return plain_text(text)


class PagedChoice(ErrorView):
    """All rows remain reachable; page values are opaque offsets into a private snapshot."""

    def __init__(
        self,
        rows,
        callback,
        *,
        label,
        description=None,
        placeholder="Escolha uma opção",
        page=0,
        multi=False,
    ):
        super().__init__(timeout=300)
        self.rows, self.callback = list(rows), callback
        self.label, self.description, self.placeholder = label, description, placeholder
        self.page, self.multi = page, multi
        self._build()

    def _build(self):
        self.clear_items()
        start = self.page * 25
        page_rows = self.rows[start : start + 25]
        options = [
            discord.SelectOption(
                label=str(self.label(row))[:100] or "Sem nome",
                value=str(start + i),
                description=str(self.description(row))[:100] if self.description else None,
            )
            for i, row in enumerate(page_rows)
        ]
        selector = discord.ui.Select(
            placeholder=self.placeholder[:150],
            options=options,
            max_values=len(options) if self.multi else 1,
        )

        async def selected(interaction):
            await interaction.response.defer(ephemeral=True)
            picked = [self.rows[int(value)] for value in selector.values]
            await self.callback(interaction, picked if self.multi else picked[0])

        selector.callback = selected
        self.add_item(selector)
        if len(self.rows) > 25:
            for label, delta in (("Anterior", -1), ("Próxima", 1)):
                button = discord.ui.Button(
                    label=label, disabled=not 0 <= self.page + delta < (len(self.rows) + 24) // 25
                )

                async def move(interaction, step=delta):
                    self.page += step
                    self._build()
                    await interaction.response.edit_message(view=self)

                button.callback = move
                self.add_item(button)


async def choices(interaction, rows, callback, *, label, text, description=None, multi=False):
    await send_text(
        interaction,
        text if rows else text + "\nNenhuma opção disponível para esta ação.",
        view=PagedChoice(rows, callback, label=label, description=description, multi=multi)
        if rows
        else None,
    )


class FormButton(ErrorView):
    """Acknowledge the menu before IO, then offer a bounded live check to open a modal."""

    def __init__(
        self, guild, permission, factory, *, inv=None, general=False, label="Preencher formulário"
    ):
        super().__init__(timeout=300)
        button = discord.ui.Button(label=label)

        async def open_form(interaction):
            async def authorize():
                if inv is None:
                    await live_member(interaction, guild, permission)
                else:
                    scope = await cog(interaction).scope(interaction, guild, inv)
                    if general and scope is not None:
                        raise PermissionDenied("Esta ação exige responsável geral da operação.")
                    if permission != "invasion.manage":
                        await live_member(interaction, guild, permission)

            try:
                await asyncio.wait_for(authorize(), timeout=1.8)
            except TimeoutError:
                await interaction.response.send_message(
                    "O Discord demorou a confirmar seu acesso. Tente abrir o formulário novamente.",
                    ephemeral=True,
                )
                return
            await interaction.response.send_modal(factory())

        button.callback = open_form
        self.add_item(button)


async def choose_template(interaction, guild, *, creating=False):
    from choque.invasion_assets import prepare_default_assets

    service = cog(interaction).services.invasions
    await prepare_default_assets(service, cog(interaction).renderer, guild, interaction.user.id)
    rows = [dict(r) for r in await service.list_templates(guild) if r["status"] != "ARCHIVED"]
    if not creating:
        rows.append({"name": "Adicionar favela", "new": True})

    async def selected(click, template):
        await live_member(click, guild, "invasion.manage" if creating else "invasion.settings")
        if template.get("new"):
            await send_text(
                click,
                "Informe o nome da favela. Depois adicione seus esquadrões.",
                view=FormButton(guild, "invasion.settings", lambda: NewTemplateModal(guild)),
            )
            return
        if creating:
            if template["pending_squads"]:
                raise ValidationError(
                    "Esta favela precisa de vagas configuradas. Abra Templates / fotos e escolha o esquadrão pendente."
                )
            await send_text(
                click,
                f"Favela: {template['name']}. Informe o nome e o horário.",
                view=FormButton(
                    guild, "invasion.manage", lambda: CreateModal(guild, template["code"])
                ),
            )
        else:
            squads = [dict(r) for r in await service.template_squads(guild, template["code"])]

            async def squad_selected(next_click, squad):
                await live_member(next_click, guild, "invasion.settings")
                await send_text(
                    next_click,
                    f"{template['name']} • {squad['name']}. As alterações valerão para novas operações.",
                    view=TemplateActions(guild, template, squads, squad),
                )

            await choices(
                click,
                squads,
                squad_selected,
                label=lambda r: r["name"],
                description=lambda r: "Vagas pendentes"
                if r["capacity"] is None
                else f"{r['capacity']} vagas • rádio {r['frequency']} • {r['reserve_slots']} reservas",
                text="Escolha o esquadrão para configurar vagas, rádio, reservas ou fotos.",
            )

    await choices(interaction, rows, selected, label=lambda r: r["name"], text="Escolha a favela.")


class NewTemplateModal(ErrorModal, title="Adicionar favela"):
    name = discord.ui.TextInput(label="Nome da favela", max_length=120)

    def __init__(self, guild):
        super().__init__()
        self.guild = guild

    async def on_submit(self, interaction):
        await interaction.response.defer(ephemeral=True)
        await live_member(interaction, self.guild, "invasion.settings")
        name = str(self.name).strip()
        if not name:
            raise ValidationError("Informe o nome da favela.")
        templates = await cog(interaction).services.invasions.list_templates(self.guild)
        if any(template_name_key(r["name"]) == template_name_key(name) for r in templates):
            raise ValidationError(
                "Já existe uma favela com esse nome. Escolha-a em Templates / fotos."
            )
        await send_text(
            interaction,
            f"{name}: adicione os esquadrões antes de salvar.",
            view=NewTemplateView(self.guild, "F_" + uuid.uuid4().hex, name, []),
        )


class NewTemplateView(ErrorView):
    def __init__(self, guild, code, name, squads):
        super().__init__(timeout=300)
        self.guild, self.code, self.name, self.squads = guild, code, name, list(squads)
        self.save.disabled = not squads
        self.add.disabled = len(squads) >= 20

    @discord.ui.button(label="Adicionar esquadrão")
    async def add(self, interaction, button):
        # Modal interaction must be acknowledged by the modal; bound the fresh check.
        try:
            await asyncio.wait_for(live_member(interaction, self.guild, "invasion.settings"), 1.8)
        except TimeoutError:
            await interaction.response.send_message(
                "O Discord demorou a confirmar seu acesso. Tente novamente.", ephemeral=True
            )
            return
        if len(self.squads) >= 20:
            raise ValidationError("A favela já possui o limite de 20 esquadrões.")
        await interaction.response.send_modal(
            NewSquadModal(self.guild, self.code, self.name, self.squads)
        )

    @discord.ui.button(label="Salvar favela", style=discord.ButtonStyle.success)
    async def save(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        actor = await live_member(interaction, self.guild, "invasion.settings")
        await cog(interaction).services.invasions.configure_template(
            self.guild, actor.id, code=self.code, name=self.name, squads=self.squads
        )
        await send_text(
            interaction,
            f"{self.name} salva com {len(self.squads)} esquadrões. Já pode criar operações para esta favela. Fotos reais podem ser importadas pelo responsável.",
        )


class NewSquadModal(ErrorModal, title="Adicionar esquadrão"):
    name = discord.ui.TextInput(label="Nome do esquadrão", max_length=80)
    capacity = discord.ui.TextInput(label="Quantidade de vagas (titulares)", max_length=3)
    frequency = discord.ui.TextInput(label="Frequência do rádio", max_length=5)
    reserves = discord.ui.TextInput(label="Quantidade de reservas", max_length=2, default="2")

    def __init__(self, guild, code, template_name, squads):
        super().__init__()
        self.guild, self.code, self.template_name, self.squads = (
            guild,
            code,
            template_name,
            list(squads),
        )

    async def on_submit(self, interaction):
        await interaction.response.defer(ephemeral=True)
        await live_member(interaction, self.guild, "invasion.settings")
        try:
            capacity, frequency, reserves = (
                int(str(self.capacity)),
                int(str(self.frequency)),
                int(str(self.reserves)),
            )
        except ValueError as exc:
            raise ValidationError("Vagas, rádio e reservas devem conter apenas números.") from exc
        name = str(self.name).strip()
        if not name or not 3 <= capacity <= 100 or frequency <= 0 or not 0 <= reserves <= 10:
            raise ValidationError(
                "Informe o nome, 3 a 100 vagas, rádio maior que zero e 0 a 10 reservas."
            )
        if any(
            r["name"].casefold() == name.casefold() or r["frequency"] == frequency
            for r in self.squads
        ):
            raise ValidationError("Este nome ou rádio já está em uso nesta favela.")
        squads = self.squads + [
            {
                "code": "S_" + uuid.uuid4().hex,
                "name": name,
                "capacity": capacity,
                "frequency": frequency,
                "reserves": reserves,
            }
        ]
        await send_text(
            interaction,
            f"{self.template_name}\n"
            + "\n".join(
                f"{r['name']} • {r['capacity']} vagas • rádio {r['frequency']} • {r['reserves']} reservas"
                for r in squads
            )
            + "\nAdicione outro esquadrão ou salve a favela.",
            view=NewTemplateView(self.guild, self.code, self.template_name, squads),
        )


class TemplateActions(ErrorView):
    def __init__(self, guild, template, squads, squad):
        super().__init__(timeout=300)
        self.guild, self.template, self.squads, self.squad = guild, template, squads, squad
        form = FormButton(
            guild,
            "invasion.settings",
            lambda: SquadModal(guild, template, squads, squad),
            label="Vagas, rádio e reservas",
        )
        self.add_item(form.children[0])

    @discord.ui.button(label="Enviar foto real", emoji="📷")
    async def upload(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        await live_member(interaction, self.guild, "invasion.settings")
        await send_text(
            interaction,
            f"No canal de administração, mencione o bot, anexe uma foto PNG/JPEG/WEBP de até 10 MB e escreva: foto {self.template['name']}\nA foto será uma referência geral; as áreas devem ter aprovação humana.",
        )

    @discord.ui.button(label="Escolher foto de referência", emoji="🗺️")
    async def photo(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        await live_member(interaction, self.guild, "invasion.settings")
        controller = cog(interaction)
        provider = getattr(controller.renderer, "list_template_images", None)
        if provider is None:
            raise ValidationError(
                "O catálogo de fotos reais ainda está sendo preparado. As vagas já podem ser configuradas."
            )
        catalog = await asyncio.to_thread(provider, self.guild, str(self.template["id"]))
        rows = [r for r in catalog if r.get("squad") in {None, self.squad["code"]}]

        async def picked(click, photo):
            actor = await live_member(click, self.guild, "invasion.settings")
            await asyncio.to_thread(
                controller.renderer.configure_template,
                self.guild,
                str(self.template["id"]),
                photo["asset"],
                photo["markers"],
            )
            await controller.services.audit.record(
                self.guild,
                "invasion_image_configured",
                actor_id=actor.id,
                after={"template": self.template["id"], "asset": photo["asset"]},
            )
            await click.followup.send(
                f"{photo['label']} — foto de referência selecionada. As áreas marcadas não são vagas individuais.",
                file=discord.File(controller.renderer._path(photo["asset"])),
                ephemeral=True,
                allowed_mentions=discord.AllowedMentions.none(),
            )

        await choices(
            interaction,
            rows,
            picked,
            label=lambda r: r["label"],
            text="Escolha uma foto do esquadrão ou uma referência geral da favela.",
        )


class SquadModal(ErrorModal, title="Configurar esquadrão"):
    capacity = discord.ui.TextInput(label="Quantidade de vagas (titulares)", max_length=3)
    frequency = discord.ui.TextInput(label="Frequência do rádio", max_length=5)
    reserves = discord.ui.TextInput(label="Quantidade de reservas", max_length=2)

    def __init__(self, guild, template, squads, squad):
        super().__init__()
        self.guild, self.template, self.squads, self.squad = guild, template, squads, squad
        self.capacity.default = str(squad["capacity"]) if squad["capacity"] is not None else ""
        self.frequency.default, self.reserves.default = (
            str(squad["frequency"]),
            str(squad["reserve_slots"]),
        )

    async def on_submit(self, interaction):
        await interaction.response.defer(ephemeral=True)
        actor = await live_member(interaction, self.guild, "invasion.settings")
        try:
            capacity, frequency, reserves = (
                int(str(self.capacity)),
                int(str(self.frequency)),
                int(str(self.reserves)),
            )
        except ValueError as exc:
            raise ValidationError("Vagas, rádio e reservas devem conter apenas números.") from exc
        rows = [
            {
                "code": r["code"],
                "name": r["name"],
                "capacity": capacity if r["id"] == self.squad["id"] else r["capacity"],
                "frequency": frequency if r["id"] == self.squad["id"] else r["frequency"],
                "reserves": reserves if r["id"] == self.squad["id"] else r["reserve_slots"],
            }
            for r in self.squads
        ]
        if any(r["capacity"] is None for r in rows):
            raise ValidationError("Configure primeiro as vagas do esquadrão pendente desta favela.")
        await cog(interaction).services.invasions.configure_template(
            self.guild,
            actor.id,
            code=self.template["code"],
            name=self.template["name"],
            squads=rows,
            expected_version=self.template["version"],
        )
        await send_text(
            interaction,
            "Vagas, rádio e reservas salvos. Operações já criadas mantêm sua escala original.",
        )


async def choose_pending(interaction, guild):
    db = cog(interaction).services.database
    rows = await db.fetchall(
        "SELECT r.application_id,a.version,m.mta_nick,i.title FROM invasion_org_setup_requests r JOIN invasion_applications a ON a.id=r.application_id JOIN members m ON m.id=a.member_id JOIN invasions i ON i.id=a.invasion_id WHERE r.guild_id=? AND r.status='PENDING' ORDER BY r.created_at",
        (guild,),
    )

    async def picked(click, row):
        await live_member(click, guild, "invasion.setup")

        async def confirm(submit, reason):
            await live_member(submit, guild, "invasion.setup")
            await cog(submit).services.invasion_notifications.resolve_setup(
                guild, row["application_id"], submit.user.id, expected_version=row["version"]
            )

        await send_text(
            click,
            f"Confirme a regularização de {row['mta_nick']} na operação {row['title']}.",
            view=FormButton(
                guild,
                "invasion.setup",
                lambda: ReasonModal("Confirmar setagem", confirm, required=False),
            ),
        )

    failed = await db.fetchone(
        "SELECT COUNT(*) AS total FROM invasion_notification_jobs WHERE guild_id=? AND status='MANUAL'",
        (guild,),
    )
    await choices(
        interaction,
        rows,
        picked,
        label=lambda r: r["mta_nick"],
        description=lambda r: r["title"],
        text=f"Escolha o membro que regularizou a setagem. Avisos que precisam de contato manual: {failed['total']}.",
    )
    if failed["total"]:
        manual = await db.fetchall(
            "SELECT j.*,i.title,COALESCE(m.mta_nick,'Responsável da operação') AS recipient_name "
            "FROM invasion_notification_jobs j JOIN invasions i ON i.id=j.invasion_id "
            "LEFT JOIN members m ON m.guild_id=j.guild_id AND m.discord_id=j.recipient_id "
            "WHERE j.guild_id=? AND j.status='MANUAL' ORDER BY j.id DESC",
            (guild,),
        )

        async def contact(click, row):
            await live_member(click, guild, "invasion.setup")
            name = row["recipient_name"]
            if row["recipient_id"]:
                current_guild = click.client.get_guild(guild)
                try:
                    recipient = await current_guild.fetch_member(row["recipient_id"])
                    name = recipient.display_name
                except discord.HTTPException:
                    name += " (presença no servidor não confirmada)"
            reason = {
                "dm_forbidden": "Mensagens privadas bloqueadas; entre em contato pessoalmente.",
                "delivery_uncertain": "A entrega não foi confirmada. Confira com o destinatário antes de avisar novamente.",
                "no_responsible": "Nenhum responsável disponível. Confira a configuração dos cargos autorizados.",
            }.get(row["last_error"], "Confira a entrega com o destinatário.")
            await send_text(
                click,
                f"Contato: {name}\nOperação: {row['title']}\n{reason}\nAviso: {plain_text(row['message'])}",
            )

        await choices(
            interaction,
            manual,
            contact,
            label=lambda r: r["recipient_name"],
            description=lambda r: r["title"],
            text="Avisos sem entrega: escolha o destinatário para contato manual.",
        )


class OperationView(ErrorView):
    def __init__(self, guild, inv, admin=False, *, leader=False, advanced=False):
        super().__init__(timeout=300)
        self.guild, self.inv, self.admin = guild, inv, admin
        if admin:
            self.clear_items()
            if leader or advanced:
                self.add_item(AdminActions(guild, inv, leader=leader))
            else:
                for action, label in (
                    ("briefing", "Ver escala e fotos"),
                    ("registration", "Abrir / fechar inscrições"),
                    ("start", "Iniciar"),
                    ("finish", "Encerrar"),
                    ("more", "Mais opções"),
                ):
                    button = discord.ui.Button(label=label)

                    async def execute(click, key=action):
                        await click.response.defer(ephemeral=True)
                        if await cog(click).scope(click, guild, inv) is not None:
                            raise PermissionDenied("Esta ação exige responsável geral da operação.")
                        if key == "more":
                            await send_text(
                                click,
                                "Ajustes opcionais da operação. Participar não depende deles.",
                                view=OperationView(guild, inv, True, advanced=True),
                            )
                        elif key == "registration":
                            controller = cog(click)
                            operation = await controller.services.invasions.get_invasion(guild, inv)
                            if operation["status"] == "REGISTRATION_OPEN":
                                await controller.services.invasions.change_state(
                                    guild,
                                    inv,
                                    click.user.id,
                                    status="REGISTRATION_CLOSED",
                                    expected_version=operation["version"],
                                )
                                await send_text(
                                    click, "Inscrições encerradas. A escala foi preservada."
                                )
                            else:
                                if operation["status"] == "DRAFT":
                                    await controller.services.invasions.open_registration(
                                        guild,
                                        inv,
                                        click.user.id,
                                        expected_version=operation["version"],
                                    )
                                else:
                                    await controller.services.invasions.change_state(
                                        guild,
                                        inv,
                                        click.user.id,
                                        status="REGISTRATION_OPEN",
                                        expected_version=operation["version"],
                                    )
                                await send_text(
                                    click, "Inscrições abertas. Participar já aloca uma vaga livre."
                                )
                            await controller.refresh_publications(click.guild)
                        elif key == "start":
                            controller = cog(click)
                            quick = await controller.services.database.fetchone(
                                "SELECT 1 FROM invasion_events WHERE guild_id=? AND invasion_id=? AND event_type='INVASION_QUICK_SCHEDULED' LIMIT 1",
                                (guild, inv),
                            )
                            if quick:
                                operation = await controller.services.invasions.get_invasion(
                                    guild, inv
                                )
                                await controller.services.invasions.start_scheduled_operation(
                                    guild, inv, click.user.id, expected_version=operation["version"]
                                )
                                await send_text(
                                    click,
                                    "Operação iniciada. Inscrições encerradas; fotos e escala continuam no canal de posições.",
                                )
                                await controller.refresh_publications(click.guild)
                            else:
                                await admin_action(click, guild, inv, key)
                        else:
                            await admin_action(click, guild, inv, key)

                    button.callback = execute
                    self.add_item(button)
        elif not advanced:
            for item in list(self.children):
                if item.label in {"Preferências", "Enviar mídia / resultado"}:
                    self.remove_item(item)

    @discord.ui.button(label="Participar", emoji="📝", style=discord.ButtonStyle.success)
    async def apply(self, interaction, button):
        from .invasion_commands import join_and_publish

        await interaction.response.defer(ephemeral=True)
        await join_and_publish(interaction, self.guild, self.inv)

    @discord.ui.button(label="Outras ações")
    async def more(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        await live_member(interaction, self.guild, "invasion.participate")
        await send_text(
            interaction,
            "Preferências e envio de resultados são opcionais.",
            view=OperationView(self.guild, self.inv, advanced=True),
        )

    @discord.ui.button(label="Confirmar presença", emoji="✅")
    async def checkin(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        actor = await live_member(interaction, self.guild, "invasion.participate")
        await cog(interaction).services.invasions.check_in(self.guild, self.inv, actor.id)
        await send_text(interaction, "Presença confirmada.")

    @discord.ui.button(label="Minha posição e fotos", emoji="📍")
    async def briefing(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        actor = await live_member(interaction, self.guild, "invasion.participate")
        controller = cog(interaction)
        await send_text(
            interaction,
            await operation_text(
                controller.services.invasions,
                self.guild,
                self.inv,
                await controller.services.invasions.briefing(
                    self.guild, self.inv, discord_id=actor.id
                ),
            ),
        )
        await controller.visual(interaction, self.guild, self.inv, discord_id=actor.id)

    @discord.ui.button(label="Preferências", emoji="📋")
    async def preferences(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        await live_member(interaction, self.guild, "invasion.participate")
        squads = await cog(interaction).services.invasions.invasion_squads(self.guild, self.inv)

        async def picked(click, selected):
            await live_member(click, self.guild, "invasion.participate")
            await send_text(
                click,
                "Conte sua experiência e os veículos que pode utilizar.",
                view=FormButton(
                    self.guild,
                    "invasion.participate",
                    lambda: PreferencesModal(self.guild, [r["code"] for r in selected]),
                ),
            )

        await choices(
            interaction,
            squads,
            picked,
            label=lambda r: r["name"],
            text="Escolha os esquadrões de sua preferência.",
            multi=True,
        )

    @discord.ui.button(label="Enviar mídia / resultado", emoji="🎬")
    async def results(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        await live_member(interaction, self.guild, "invasion.participate")
        await send_text(
            interaction,
            "Envie o link e descreva o que aconteceu.",
            view=FormButton(
                self.guild, "invasion.participate", lambda: ResultModal(self.guild, self.inv)
            ),
        )


class PreferencesModal(ErrorModal, title="Preferências de escala"):
    experience = discord.ui.TextInput(
        label="Experiência / veículos",
        required=False,
        max_length=1000,
        style=discord.TextStyle.paragraph,
    )

    def __init__(self, guild, squads):
        super().__init__()
        self.guild, self.squads = guild, squads

    async def on_submit(self, interaction):
        await interaction.response.defer(ephemeral=True)
        actor = await live_member(interaction, self.guild, "invasion.participate")
        await cog(interaction).services.invasions.set_preferences(
            self.guild, actor.id, squads=self.squads, experience=str(self.experience)
        )
        await send_text(
            interaction,
            "Preferências salvas para sua próxima participação. Sua posição atual não foi alterada.",
        )


class ReasonModal(ErrorModal):
    def __init__(self, title, callback, *, required=True):
        super().__init__(title=title)
        self.callback = callback
        self.reason = discord.ui.TextInput(
            label="Motivo / observação",
            required=required,
            max_length=1000,
            style=discord.TextStyle.paragraph,
        )
        self.add_item(self.reason)

    async def on_submit(self, interaction):
        await interaction.response.defer(ephemeral=True)
        await self.callback(interaction, str(self.reason).strip())
        await send_text(
            interaction, "Alteração concluída. Reabra a operação para consultar a atualização."
        )


class AdminActions(discord.ui.Select):
    ACTIONS = (
        ("open", "Abrir inscrições"),
        ("close", "Fechar inscrições"),
        ("review", "Revisar escala e ausências"),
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
        ("capacity", "Configurar favela / esquadrões"),
        ("confirm", "Confirmar revisão / briefing / visual"),
    )
    LEADER_ACTIONS = {"replace", "kills", "occurrences", "briefing"}

    def __init__(self, guild, inv, *, leader=False):
        self.guild, self.inv = guild, inv
        super().__init__(
            placeholder="O que deseja fazer?",
            options=[
                discord.SelectOption(label=label, value=key)
                for key, label in self.ACTIONS
                if not leader or key in self.LEADER_ACTIONS
            ],
        )

    async def callback(self, interaction):
        await interaction.response.defer(ephemeral=True)
        await admin_action(interaction, self.guild, self.inv, self.values[0])


async def admin_action(interaction, guild, inv_id, action):
    controller = cog(interaction)
    service = controller.services.invasions
    scope = await controller.scope(interaction, guild, inv_id)
    if scope is not None and action not in AdminActions.LEADER_ACTIONS:
        raise PermissionDenied("Esta ação exige responsável geral da operação.")
    inv = dict(await service.get_invasion(guild, inv_id))

    async def authorize(click):
        current = await cog(click).scope(click, guild, inv_id)
        if current is not None and action not in AdminActions.LEADER_ACTIONS:
            raise PermissionDenied("Esta ação exige responsável geral da operação.")
        return current

    if action in {"open", "close", "start", "finish", "cancel"}:

        async def execute(click, reason):
            await authorize(click)
            if reason and action in {"start", "finish"}:
                await live_member(click, guild, "invasion.override")
            if action == "open":
                await service.open_registration(
                    guild, inv_id, click.user.id, expected_version=inv["version"]
                )
            else:
                await service.change_state(
                    guild,
                    inv_id,
                    click.user.id,
                    status={
                        "close": "REGISTRATION_CLOSED",
                        "start": "ACTIVE",
                        "finish": "COMPLETED",
                        "cancel": "CANCELLED",
                    }[action],
                    expected_version=inv["version"],
                    reason=reason,
                )
            await controller.refresh_publications(click.guild)

        await send_text(
            interaction,
            "Confirme a ação. Iniciar ou encerrar com pendências exige justificativa e autorização do Alto Comando.",
            view=FormButton(
                guild,
                "invasion.manage",
                lambda: ReasonModal(
                    dict(AdminActions.ACTIONS)[action], execute, required=action == "cancel"
                ),
                inv=inv_id,
                general=True,
                label="Confirmar ação",
            ),
        )
    elif action in {"approve", "reject", "assign"}:
        rows = [
            dict(r)
            for r in await service.list_applications(guild, inv_id)
            if r["status"] == ("CONFIRMED" if action == "assign" else "CANDIDATE")
        ]

        async def selected(click, app):
            await authorize(click)
            if action == "assign":
                await assign_choices(click, guild, inv_id, app)
                return

            async def decide(submit, reason):
                from .invasion_publication import decide as review_decision

                await authorize(submit)
                await review_decision(
                    submit, guild, app["id"], app["version"], action == "approve", reason
                )

            await send_text(
                click,
                f"{dict(AdminActions.ACTIONS)[action]}: {app['mta_nick']}.",
                view=FormButton(
                    guild,
                    "invasion.manage",
                    lambda: ReasonModal("Decidir candidatura", decide, required=action == "reject"),
                    inv=inv_id,
                    general=True,
                ),
            )

        await choices(
            interaction,
            rows,
            selected,
            label=lambda r: r["mta_nick"],
            text="Escolha o candidato pelo nome.",
        )
    elif action in {"replace", "presence"}:
        rows = [
            dict(r)
            for r in await service.list_assignments(guild, inv_id)
            if scope is None or r["squad_id"] == scope
        ]

        async def selected(click, assignment):
            current_scope = await authorize(click)
            if current_scope is not None and assignment["squad_id"] != current_scope:
                raise PermissionDenied("Escolha uma posição do seu esquadrão.")
            if action == "presence":

                async def mark(submit, reason):
                    await authorize(submit)
                    await service.check_in(
                        guild,
                        inv_id,
                        assignment["discord_id"],
                        actor_id=submit.user.id,
                        reason=reason,
                    )

                await send_text(
                    click,
                    f"Confirmar presença de {assignment['mta_nick']}.",
                    view=FormButton(
                        guild,
                        "invasion.manage",
                        lambda: ReasonModal("Confirmar presença", mark),
                        inv=inv_id,
                        general=True,
                    ),
                )
            else:
                eligible = None
                if current_scope is not None:
                    eligible = {
                        r["application_id"]
                        for r in await service.list_assignments(guild, inv_id)
                        if r["squad_id"] == current_scope
                        and r["squad_id"] == assignment["squad_id"]
                        and r["assignment_type"] in {"RESERVE", "LEADERSHIP"}
                    }
                apps = [
                    dict(r)
                    for r in await service.list_applications(guild, inv_id)
                    if r["status"] == "CONFIRMED"
                    and r["id"] != assignment["application_id"]
                    and (eligible is None or r["id"] in eligible)
                ]

                async def substitute(next_click, app):
                    await authorize(next_click)

                    async def execute(submit, reason):
                        new_scope = await authorize(submit)
                        await service.substitute(
                            guild,
                            assignment["id"],
                            app["id"],
                            submit.user.id,
                            expected_version=assignment["version"],
                            reason=reason,
                            actor_squad_id=new_scope,
                        )

                    await send_text(
                        next_click,
                        f"{app['mta_nick']} assumirá a posição de {assignment['mta_nick']}. Informe o motivo.",
                        view=FormButton(
                            guild,
                            "invasion.manage",
                            lambda: ReasonModal("Substituir posição", execute),
                            inv=inv_id,
                        ),
                    )

                await choices(
                    click,
                    apps,
                    substitute,
                    label=lambda r: r["mta_nick"],
                    text="Escolha o substituto ou a reserva que deseja promover.",
                )

        await choices(
            interaction,
            rows,
            selected,
            label=lambda r: f"{r['mta_nick']} • {r.get('squad_name') or 'Veículo'}",
            description=lambda r: r["position_name"] or status_label(r["assignment_type"]),
            text="Escolha a posição pelo nome do membro.",
        )
    elif action in {"kills", "occurrences"}:
        description_column = "r.note" if action == "kills" else "r.description"
        rows = await service.database.fetchall(
            f"SELECT r.*,{description_column} AS description,m.mta_nick,a.squad_id,media.url AS evidence_url FROM invasion_{action} r JOIN invasion_assignments a ON a.id=r.assignment_id JOIN members m ON m.id=a.member_id LEFT JOIN invasion_media media ON media.id=r.media_id WHERE r.guild_id=? AND r.invasion_id=? AND r.status='PENDING'",
            (guild, inv_id),
        )
        rows = [dict(r) for r in rows if scope is None or r["squad_id"] == scope]

        async def selected(click, row):
            await authorize(click)

            async def decision(next_click, verdict):
                await authorize(next_click)

                async def execute(submit, reason):
                    new_scope = await authorize(submit)
                    await service.decide_result(
                        guild,
                        row["id"],
                        submit.user.id,
                        kind=action,
                        approved=verdict["approved"],
                        expected_version=row["version"],
                        reason=reason,
                        actor_squad_id=new_scope,
                    )

                await send_text(
                    next_click,
                    row["description"],
                    view=FormButton(
                        guild,
                        "invasion.manage",
                        lambda: ReasonModal("Validar registro", execute),
                        inv=inv_id,
                    ),
                )

            await choices(
                click,
                [{"name": "Aprovar", "approved": True}, {"name": "Recusar", "approved": False}],
                decision,
                label=lambda r: r["name"],
                text=f"{row['mta_nick']}: {row['description']}\nEvidência: {row['evidence_url'] or 'Sem mídia vinculada'}",
            )

        await choices(
            interaction,
            rows,
            selected,
            label=lambda r: r["mta_nick"],
            description=lambda r: r["description"],
            text="Escolha o registro para validação humana.",
        )
    elif action == "capacity":
        await live_member(interaction, guild, "invasion.settings")
        await choose_template(interaction, guild)
    elif action == "confirm":
        rows = [
            {"code": x, "name": f"Conferi {status_label(x)}"}
            for x in ("VISUAL", "BRIEFING", "REVIEW")
        ]

        async def selected(click, row):
            await authorize(click)
            await service.confirm_checklist(guild, inv_id, click.user.id, row["code"])
            await send_text(click, "Conferência registrada para a escala atual.")

        await choices(
            interaction,
            rows,
            selected,
            label=lambda r: r["name"],
            text="Qual conferência você concluiu?",
        )
    elif action == "review":
        review = await service.review_invasion(guild, inv_id)
        absences = await service.absence_summary(guild, inv_id)
        text = (
            "Escala pronta."
            if review["ready"]
            else "Pendências:\n"
            + "\n".join([await operation_text(service, guild, inv_id, x) for x in review["gaps"]])
        )
        text += "\nPresenças pendentes: " + (
            ", ".join(x["mta_nick"] for x in absences["absent"]) or "Nenhuma"
        )
        text += "\nReservas presentes: " + (
            ", ".join(x["mta_nick"] for x in absences["reserves"]) or "Nenhuma"
        )
        await send_text(interaction, text)
    elif action == "suggest":
        squad_names = {r["code"]: r["name"] for r in await service.invasion_squads(guild, inv_id)}
        names = {r["id"]: r["mta_nick"] for r in await service.list_applications(guild, inv_id)}
        suggestions = await service.suggest_scale(guild, inv_id)
        await send_text(
            interaction,
            "Sugestões; confirme cada alocação em Escalar candidato:\n"
            + (
                "\n".join(
                    f"{names[r['application_id']]} → {squad_names.get(r['squad'], 'Esquadrão')} (titular)"
                    for r in suggestions
                )
                or "Nenhuma sugestão disponível."
            ),
        )
    elif action == "history":
        history = await service.history(guild, inv_id)
        await send_text(
            interaction,
            plain_text(history["report"]) if history else "Operação ainda não encerrada.",
        )
    elif action == "briefing":
        await send_text(
            interaction,
            await operation_text(
                service, guild, inv_id, await service.briefing(guild, inv_id, squad_id=scope)
            ),
        )
        await controller.visual(interaction, guild, inv_id, squad_id=scope)


async def assign_choices(interaction, guild, inv, app):
    controller = cog(interaction)
    service = controller.services.invasions
    squads = [dict(r) for r in await service.invasion_squads(guild, inv)]
    rows = [{"name": r["name"], "code": r["code"]} for r in squads] + [
        {"name": "Veículos", "code": None}
    ]

    async def squad_selected(click, squad):
        if await controller.scope(click, guild, inv) is not None:
            raise PermissionDenied("Alocação exige responsável geral.")
        positions = (
            [{"code": code, "name": name} for code, name, _ in VEHICLE_POSITIONS]
            if squad["code"] is None
            else [{"code": "MEMBER", "name": "Titular"}, {"code": "RESERVE", "name": "Reserva"}]
            + [{"code": code, "name": name} for code, name, _ in LEADERSHIP_POSITIONS]
        )

        async def position_selected(next_click, position):
            if await controller.scope(next_click, guild, inv) is not None:
                raise PermissionDenied("Alocação exige responsável geral.")

            async def execute(submit, reason):
                if await controller.scope(submit, guild, inv) is not None:
                    raise PermissionDenied("Alocação exige responsável geral.")
                fresh = await service.get_application(guild, app["id"])
                if fresh["version"] != app["version"]:
                    raise ValidationError(
                        "A candidatura foi atualizada. Reabra a escala para conferir."
                    )
                pos = position["code"]
                kind = (
                    "VEHICLE"
                    if squad["code"] is None
                    else "LEADERSHIP"
                    if pos not in {"MEMBER", "RESERVE"}
                    else pos
                )
                await service.assign_candidate(
                    guild,
                    inv,
                    app["id"],
                    submit.user.id,
                    assignment_type=kind,
                    squad_code=squad["code"],
                    position_code=pos if kind in {"LEADERSHIP", "VEHICLE"} else None,
                )

            await send_text(
                next_click,
                f"Escalar {app['mta_nick']} como {position['name']} • {squad['name']}.",
                view=FormButton(
                    guild,
                    "invasion.manage",
                    lambda: ReasonModal("Confirmar alocação", execute, required=False),
                    inv=inv,
                    general=True,
                    label="Confirmar alocação",
                ),
            )

        await choices(
            click,
            positions,
            position_selected,
            label=lambda r: r["name"],
            text="Escolha a função ou assento.",
        )

    await choices(
        interaction,
        rows,
        squad_selected,
        label=lambda r: r["name"],
        text=f"Onde deseja escalar {app['mta_nick']}?",
    )
