from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

import discord
from discord.ext import commands, tasks

from choque.errors import PermissionDenied, ValidationError
from choque.invasion_operations import template_name_key
from choque.invasion_renderer import InvasionRenderer

from .config_ui import respond_error

LOGGER = logging.getLogger(__name__)


def cog(interaction):
    controller = interaction.client.get_cog("InvasionCommands")
    if controller is None:
        raise ValidationError("Central temporariamente indisponível.")
    return controller


async def member_denials(controller, guild_id, member):
    access = await controller.services.permissions.resolve_member_access(guild_id, member.id)
    denies = set(access.denied_permissions) if access else set()
    live = await controller.services.permissions.permissions_for(
        guild_id, [r.id for r in member.roles]
    )
    denies.update(getattr(live, "denied", ()))
    return denies


async def authorize_member(controller, guild_id, member, permission):
    """Explicit role/person DENY precedes platform administrator/owner grants."""
    await controller.services.modules.require_enabled(guild_id, "INVASIONS")
    denies = await member_denials(controller, guild_id, member)
    if permission in denies or "*" in denies:
        raise PermissionDenied("Esta ação está bloqueada para seu cadastro ou cargo.")
    if await controller.services.permissions.has(member, permission):
        return member
    if permission in {"invasion.setup", "invasion.manage"}:
        roles = await controller.services.settings.get(
            guild_id,
            "invasion_setup_role_ids"
            if permission == "invasion.setup"
            else "invasion_responsible_role_ids",
            [],
        )
        if any(r.id in roles for r in member.roles):
            return member
    raise PermissionDenied("Esta ação exige um responsável autorizado.")


async def live_member(interaction, guild_id, permission):
    controller = cog(interaction)
    guild = interaction.client.get_guild(guild_id)
    if guild is None or (interaction.guild and interaction.guild.id != guild_id):
        raise PermissionDenied("Servidor não corresponde à operação.")
    try:
        member = await guild.fetch_member(interaction.user.id)
    except discord.HTTPException as exc:
        raise PermissionDenied("Presença no servidor não confirmada.") from exc
    return await authorize_member(controller, guild_id, member, permission)


async def require_private_admin_channel(controller, guild, channel):
    """Validate effective Discord visibility without changing unknown channel ACLs."""
    if channel.guild.id != guild.id or channel.permissions_for(guild.default_role).view_channel:
        raise ValidationError(
            "O painel administrativo precisa de um canal privado para administradores autorizados."
        )
    role_ids = {role.id for role in guild.roles}
    for role in guild.roles:
        if role.is_default() or not channel.permissions_for(role).view_channel:
            continue
        # Discord administrators inherently see every channel; application DENY still
        # blocks their callbacks through authorize_member, but cannot change visibility.
        if role.permissions.administrator:
            continue
        grants = await controller.services.permissions.permissions_for(
            guild.id, [guild.default_role.id, role.id]
        )
        denies = set(getattr(grants, "denied", ()))
        if "*" in denies or "invasion.settings" in denies:
            raise ValidationError(
                "Há um cargo com acesso ao canal administrativo e autorização bloqueada."
            )
        if not ("*" in grants or "invasion.settings" in grants):
            raise ValidationError(
                "O canal administrativo permite acesso a um cargo sem autorização de administração."
            )
    for target, overwrite in channel.overwrites.items():
        if target.id in role_ids or overwrite.view_channel is not True or target.id == guild.me.id:
            continue
        try:
            member = await guild.fetch_member(target.id)
            await authorize_member(controller, guild.id, member, "invasion.settings")
        except (PermissionDenied, discord.HTTPException) as exc:
            raise ValidationError(
                "O canal administrativo permite acesso individual sem autorização confirmada."
            ) from exc


class ErrorView(discord.ui.View):
    async def on_error(self, interaction, error, item):
        await respond_error(interaction, error)


class ErrorModal(discord.ui.Modal):
    async def on_error(self, interaction, error):
        await respond_error(interaction, error)


async def send_text(interaction, text, *, view=None):
    kwargs = {"ephemeral": True, "allowed_mentions": discord.AllowedMentions.none()}
    if view is not None:
        kwargs["view"] = view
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
    """Administration panel; legacy custom IDs remain registered and authorized."""

    def __init__(self, *, legacy=False):
        super().__init__(timeout=None)
        if not legacy:
            visible = {"invasion:schedule:v3", "invasion:manage:v1", "invasion:more:v3"}
            for item in list(self.children):
                if item.custom_id not in visible:
                    self.remove_item(item)

    @discord.ui.button(
        label="Agendar operação",
        emoji="📅",
        custom_id="invasion:schedule:v3",
        style=discord.ButtonStyle.success,
    )
    async def schedule(self, interaction, button):
        async def prepare():
            await live_member(interaction, interaction.guild_id, "invasion.manage")
            rows = await cog(interaction).services.invasions.list_templates(interaction.guild_id)
            return [r for r in rows if r["status"] == "ACTIVE"]

        try:
            templates = await asyncio.wait_for(prepare(), timeout=1.8)
        except TimeoutError:
            await interaction.response.defer(ephemeral=True)
            await send_text(
                interaction, "A validação demorou. Clique em Agendar operação novamente."
            )
            return
        if not templates:
            raise ValidationError(
                "Nenhuma favela disponível. Peça ao administrador para cadastrar as fotos e equipes."
            )
        # Discord modals accept up to 25 choices. Custom templates remain reachable.
        if len(templates) > 25:
            from .invasion_ui import choose_template

            await interaction.response.defer(ephemeral=True)
            await choose_template(interaction, interaction.guild_id, creating=True)
            return
        await interaction.response.send_modal(ScheduleModal(interaction.guild_id, templates))

    @discord.ui.button(label="Mais opções", custom_id="invasion:more:v3")
    async def more(self, interaction, button):
        from .invasion_ui import ResponsibleArea

        await interaction.response.defer(ephemeral=True)
        await live_member(interaction, interaction.guild_id, "invasion.manage")
        await send_text(
            interaction,
            "Ajustes opcionais. Agendar e Participar já montam a escala.",
            view=ResponsibleArea(),
        )

    @discord.ui.button(label="Visão de participante", emoji="🎯", custom_id="invasion:member:v1")
    async def member(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        await live_member(interaction, interaction.guild_id, "invasion.manage")
        await live_member(interaction, interaction.guild_id, "invasion.participate")
        await cog(interaction).choose(interaction, interaction.guild_id, admin=False)

    @discord.ui.button(label="Ver operações", emoji="🎖️", custom_id="invasion:manage:v1")
    async def manage(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        await live_member(interaction, interaction.guild_id, "invasion.manage")
        await cog(interaction).choose(interaction, interaction.guild_id, admin=True)

    @discord.ui.button(label="Criar operação", emoji="➕", custom_id="invasion:create:v1")
    async def create(self, interaction, button):
        from .invasion_ui import choose_template

        await interaction.response.defer(ephemeral=True)
        await live_member(interaction, interaction.guild_id, "invasion.manage")
        await choose_template(interaction, interaction.guild_id, creating=True)

    @discord.ui.button(label="Pendências de setagem", emoji="🏷️", custom_id="invasion:setup:v1")
    async def setup_pending(self, interaction, button):
        from .invasion_ui import choose_pending

        await interaction.response.defer(ephemeral=True)
        await live_member(interaction, interaction.guild_id, "invasion.setup")
        await choose_pending(interaction, interaction.guild_id)

    @discord.ui.button(label="Templates / fotos", emoji="🗺️", custom_id="invasion:templates:v1")
    async def templates(self, interaction, button):
        from .invasion_ui import choose_template

        await interaction.response.defer(ephemeral=True)
        await live_member(interaction, interaction.guild_id, "invasion.settings")
        await choose_template(interaction, interaction.guild_id)


class InvasionMemberPanel(ErrorView):
    def __init__(self, *, legacy=False):
        super().__init__(timeout=None)
        if not legacy:
            hidden = {"invasion:leader:v2", "invasion:responsible:v2"}
            for item in list(self.children):
                if item.custom_id in hidden:
                    self.remove_item(item)

    @discord.ui.button(
        label="Participar",
        emoji="🎯",
        custom_id="invasion:participate:v2",
        style=discord.ButtonStyle.success,
    )
    async def member(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        await live_member(interaction, interaction.guild_id, "invasion.participate")
        await cog(interaction).choose(interaction, interaction.guild_id, admin=False, join=True)

    @discord.ui.button(label="Minha posição", emoji="📍", custom_id="invasion:position:v3")
    async def position(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        await live_member(interaction, interaction.guild_id, "invasion.participate")
        await cog(interaction).choose(interaction, interaction.guild_id, admin=False)

    @discord.ui.button(label="Outras ações", custom_id="invasion:membermore:v3")
    async def more(self, interaction, button):
        from .invasion_ui import MemberArea

        await interaction.response.defer(ephemeral=True)
        await live_member(interaction, interaction.guild_id, "invasion.participate")
        await send_text(interaction, "Acesso de líderes e responsáveis.", view=MemberArea())

    @discord.ui.button(label="Meu esquadrão (líder)", emoji="🎖️", custom_id="invasion:leader:v2")
    async def leader(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        await cog(interaction).scope(interaction, interaction.guild_id, None)
        await cog(interaction).choose(interaction, interaction.guild_id, admin=True)

    @discord.ui.button(label="Área do responsável", emoji="🛠️", custom_id="invasion:responsible:v2")
    async def responsible(self, interaction, button):
        from .invasion_ui import ResponsibleArea, choose_pending

        await interaction.response.defer(ephemeral=True)
        controller = cog(interaction)
        try:
            await live_member(interaction, interaction.guild_id, "invasion.manage")
        except PermissionDenied:
            await live_member(interaction, interaction.guild_id, "invasion.setup")
            await choose_pending(interaction, interaction.guild_id)
        else:
            await controller.choose(interaction, interaction.guild_id, admin=True)
            await send_text(
                interaction,
                "Outras ações do responsável; cada opção exige sua autorização específica.",
                view=ResponsibleArea(),
            )


async def join_and_publish(interaction, guild_id, invasion_id):
    from .invasion_publication import BRIEFING_CHANNEL_ID, CHOQUE_GUILD_ID, text
    from .invasion_ui import OperationView, status_label

    actor = await live_member(interaction, guild_id, "invasion.participate")
    controller = cog(interaction)
    result = await controller.services.invasions.join_operation(guild_id, invasion_id, actor.id)
    if result["placement"] == "FULL":
        await send_text(
            interaction,
            "Operação lotada. Nenhuma inscrição foi criada nem posição alterada. Tente novamente quando houver vaga.",
        )
        return
    squads = await controller.services.invasions.invasion_squads(guild_id, invasion_id)
    squad = next((s for s in squads if s["code"] == result["squad_code"]), None)
    feedback = (
        "Você já participa desta operação."
        if result["placement"] == "ALREADY_ASSIGNED"
        else "Participação confirmada! Você já está na escala."
    )
    feedback += f"\nEquipe: {text(squad['name']) if squad else 'Apoio'}"
    feedback += f"\nFunção: {status_label(result['assignment']['assignment_type'])}"
    if squad:
        feedback += f"\nFrequência: {text(squad['frequency'])}"
    briefing_id = (
        BRIEFING_CHANNEL_ID
        if guild_id == CHOQUE_GUILD_ID
        else await controller.services.settings.get(guild_id, "invasion_briefing_channel_id")
    )
    if briefing_id:
        feedback += f"\nFotos e posições: <#{briefing_id}>."
    await send_text(interaction, feedback, view=OperationView(guild_id, invasion_id))
    await controller.refresh_publications(interaction.guild)


class ScheduleModal(ErrorModal, title="Agendar operação"):
    def __init__(self, guild_id, templates):
        super().__init__()
        self.guild_id = guild_id
        self.favela = discord.ui.Select(
            placeholder="Escolha a favela",
            options=[
                discord.SelectOption(label=str(r["name"])[:100], value=r["code"]) for r in templates
            ],
        )
        self.day = discord.ui.TextInput(placeholder="Ex.: 10/10/2026", max_length=10)
        self.hour = discord.ui.TextInput(placeholder="Ex.: 20:30", max_length=5)
        self.name = discord.ui.TextInput(required=False, max_length=120)
        for label, component in (
            ("Favela", self.favela),
            ("Dia", self.day),
            ("Horário", self.hour),
            ("Nome da operação (opcional)", self.name),
        ):
            self.add_item(discord.ui.Label(text=label, component=component))

    async def on_submit(self, interaction):
        await interaction.response.defer(ephemeral=True)
        actor = await live_member(interaction, self.guild_id, "invasion.manage")
        if len(self.favela.values) != 1:
            raise ValidationError("Escolha a favela da operação.")
        await schedule_and_publish(
            interaction,
            self.guild_id,
            self.favela.values[0],
            f"{self.day} {self.hour}",
            str(self.name),
            actor.id,
        )


async def schedule_and_publish(interaction, guild_id, template_code, date, title, actor_id):
    from choque.invasion_assets import prepare_default_assets

    from .invasion_ui import OperationView

    controller = cog(interaction)
    timezone = await controller.services.settings.get(guild_id, "timezone", "America/Sao_Paulo")
    try:
        scheduled = int(
            datetime.strptime(date.strip(), "%d/%m/%Y %H:%M")
            .replace(tzinfo=ZoneInfo(timezone))
            .timestamp()
            * 1000
        )
    except ValueError as exc:
        raise ValidationError("Confira dia e horário. Exemplo: 10/10/2026 às 20:30.") from exc
    await prepare_default_assets(controller.services.invasions, controller.renderer, guild_id)
    inv = await controller.services.invasions.schedule_operation(
        guild_id, template_code, scheduled, timezone, actor_id, title=title.strip() or None
    )
    await send_text(
        interaction,
        f"Operação agendada para <t:{scheduled // 1000}:F>. Inscrições abertas: Participar já coloca cada membro em uma vaga livre. Fotos e posições são publicadas automaticamente no canal de posições.",
        view=OperationView(guild_id, inv["id"], True),
    )
    await controller.refresh_publications(interaction.guild)


class CreateModal(ErrorModal, title="Agendar operação"):
    date = discord.ui.TextInput(label="Quando? Ex.: 02/10/2026 20:30", max_length=16)
    title_input = discord.ui.TextInput(
        label="Nome da operação (opcional)", required=False, max_length=120
    )

    def __init__(self, guild_id, template_code):
        super().__init__()
        self.guild_id, self.template_code = guild_id, template_code

    async def on_submit(self, interaction):
        await interaction.response.defer(ephemeral=True)
        actor = await live_member(interaction, self.guild_id, "invasion.manage")
        await schedule_and_publish(
            interaction,
            self.guild_id,
            self.template_code,
            str(self.date),
            str(self.title_input),
            actor.id,
        )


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
            else "Pendência registrada. Os responsáveis serão avisados e liberarão sua candidatura após regularização.",
        )
        await cog(interaction).refresh_publications(interaction.guild)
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
            await cog(interaction).refresh_publications(interaction.guild)

        button.callback = callback
        self.add_item(button)


class ResultModal(ErrorModal, title="Mídia / resultado da operação"):
    url = discord.ui.TextInput(label="Link HTTPS da evidência / mídia", max_length=2048)
    note = discord.ui.TextInput(
        label="O que aconteceu?", max_length=1000, style=discord.TextStyle.paragraph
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
        try:
            quantity = int(str(self.kills)) if str(self.kills).strip() else None
        except ValueError as exc:
            raise ValidationError("Informe a quantidade usando apenas números.") from exc
        async with service.database.transaction():
            media = await service.record_media(
                self.guild, self.inv, actor.id, str(self.url), note=str(self.note)
            )
            await service.record_result(
                self.guild,
                self.inv,
                actor.id,
                description=str(self.note),
                media_id=media,
                quantity=quantity,
            )
        await send_text(interaction, "Registro recebido. Um responsável fará a validação.")


class InvasionCommands(commands.Cog):
    def __init__(self, bot):
        from .invasion_publication import InvasionPublication, JoinButton, ReviewButton

        self.bot, self.services = bot, bot.services
        self.renderer = InvasionRenderer()
        self.publications = InvasionPublication(self)
        self.bot.add_dynamic_items(ReviewButton)
        self.bot.add_dynamic_items(JoinButton)
        # Keep old messages usable, without exposing their setup workflow on new panels.
        self.bot.add_view(InvasionPanel(legacy=True))
        self.bot.add_view(InvasionMemberPanel(legacy=True))
        self.bot.add_view(InvasionPanel())
        self.bot.add_view(InvasionMemberPanel())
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
            actor = await live_member(interaction, guild, "invasion.participate")
            denies = await member_denials(self, guild, actor)
            if "invasion.manage" in denies or "*" in denies:
                raise PermissionDenied("Gestão de invasões bloqueada para seu cadastro.") from None
            rows = await self.services.database.fetchall(
                "SELECT a.squad_id,a.invasion_id FROM invasion_assignments a JOIN invasion_positions p ON p.id=a.position_id "
                "JOIN invasions i ON i.id=a.invasion_id JOIN members m ON m.id=a.member_id WHERE a.guild_id=? AND a.discord_id=? "
                "AND a.status='ACTIVE' AND p.code='LEADER' AND m.status='ACTIVE' AND i.status NOT IN ('COMPLETED','CANCELLED')",
                (guild, actor.id),
            )
            matched = [x for x in rows if inv is None or x["invasion_id"] == inv]
            if not matched:
                raise PermissionDenied(
                    "Nenhum esquadrão sob sua liderança nesta operação."
                ) from None
            return matched[0]["squad_id"]

    async def choose(self, interaction, guild_id, admin, *, join=False):
        from .invasion_ui import PagedChoice, status_label

        rows = await self.services.invasions.list_invasions(guild_id)
        if not admin:
            rows = [
                r
                for r in rows
                if r["status"]
                in (
                    {"REGISTRATION_OPEN"}
                    if join
                    else {"REGISTRATION_OPEN", "REGISTRATION_CLOSED", "ACTIVE"}
                )
            ]
        else:
            scope = await self.scope(interaction, guild_id, None)
            if scope is not None:
                owned = await self.services.database.fetchall(
                    "SELECT invasion_id FROM invasion_assignments WHERE guild_id=? AND discord_id=? AND status='ACTIVE'",
                    (guild_id, interaction.user.id),
                )
                rows = [r for r in rows if r["id"] in {x[0] for x in owned}]

        async def selected(click, row):
            if admin:
                await self.scope(click, guild_id, row["id"])
            else:
                await live_member(click, guild_id, "invasion.participate")
            if join:
                await join_and_publish(click, guild_id, row["id"])
            else:
                await self.show(click, guild_id, row["id"], admin)

        if len(rows) == 1:
            await selected(interaction, rows[0])
            return

        view = (
            PagedChoice(
                rows,
                selected,
                label=lambda r: r["title"],
                description=lambda r: status_label(r["status"]),
                placeholder="Escolha a operação",
            )
            if rows
            else None
        )
        await send_text(
            interaction,
            "Escolha a operação." if rows else "Nenhuma operação disponível.",
            view=view,
        )

    async def show(self, interaction, guild, inv, admin):
        from .invasion_ui import OperationView, status_label

        operation = await self.services.invasions.get_invasion(guild, inv)
        text = f"🎯 {operation['title']}\nSituação: {status_label(operation['status'])}\nInício: <t:{operation['scheduled_at'] // 1000}:F>\n"
        scope = await self.scope(interaction, guild, inv) if admin else None
        if admin and scope is None:
            apps = await self.services.invasions.list_applications(guild, inv)
            text += "\nCandidatos:\n" + "\n".join(
                f"{a['mta_nick']} — {status_label(a['status'])}" for a in apps
            )
        await send_text(
            interaction,
            text,
            view=OperationView(guild, inv, admin, leader=admin and scope is not None),
        )

    async def visual(self, interaction, guild, inv, **scope):
        projection = await self.services.invasions.projection(guild, inv, **scope)
        entries = projection["entries"]
        pages = max(1, (len(entries) + 99) // 100)
        for page in range(pages):
            visible = dict(projection, entries=entries[page * 100 : (page + 1) * 100])
            suffix = f" • página {page + 1} de {pages}" if pages > 1 else ""
            visible["title"] = projection["title"] + suffix
            artifact = await asyncio.to_thread(self.renderer.render_inv, visible)
            await interaction.followup.send(
                (
                    "Escala em texto; fotos ou posições ainda pendentes."
                    if artifact.fallback
                    else "Fotos de referência e escala."
                )
                + suffix,
                file=discord.File(artifact.path),
                ephemeral=True,
                allowed_mentions=discord.AllowedMentions.none(),
            )

    async def publish_or_refresh(self, guild, channel, *, audience="admin"):
        from choque.invasion_assets import prepare_default_assets

        if audience not in {"admin", "member"}:
            raise ValidationError("Tipo de painel inválido.")
        async with self._panel_lock:
            if audience == "admin":
                await require_private_admin_channel(self, guild, channel)
            await prepare_default_assets(self.services.invasions, self.renderer, guild.id)
            member = audience == "member"
            key = "INVASIONS_MEMBERS" if member else "INVASIONS"
            view = InvasionMemberPanel() if member else InvasionPanel()
            embed = discord.Embed(
                title="🎯 PARTICIPAÇÃO EM INVASÕES" if member else "🎖️ ADMINISTRAÇÃO DE INVASÕES",
                color=0x3B803C,
                description="Clique em Participar. Sua equipe e posição são escolhidas automaticamente entre as vagas livres. Consulte Minha posição para ver fotos e frequência."
                if member
                else "Agendar operação: escolha favela, dia e horário. As inscrições abrem e todas as fotos/posições são publicadas automaticamente. Ver operações mostra a escala; ajustes opcionais ficam em Mais opções.",
            )
            panel = await self.services.settings.get_panel(guild.id, key)
            if panel and panel["channel_id"] == channel.id:
                try:
                    message = await channel.fetch_message(panel["message_id"])
                    await message.edit(embed=embed, view=view)
                    return message
                except discord.NotFound:
                    pass
            message = await channel.send(embed=embed, view=view)
            await self.services.settings.upsert_panel(guild.id, key, channel.id, message.id)
            return message

    @commands.Cog.listener()
    async def on_ready(self):
        if self.bot.check_mode:
            return
        for guild in self.bot.guilds:
            if not await self.services.modules.is_enabled(guild.id, "INVASIONS"):
                continue
            for audience, setting in (
                ("admin", "invasion_panel_channel_id"),
                ("member", "invasion_member_channel_id"),
            ):
                channel_id = await self.services.settings.get(guild.id, setting)
                channel = guild.get_channel(channel_id) if channel_id else None
                if isinstance(channel, discord.TextChannel):
                    try:
                        await self.publish_or_refresh(guild, channel, audience=audience)
                    except (PermissionDenied, ValidationError, discord.HTTPException):
                        LOGGER.warning(
                            "Invasion panel unavailable guild=%s audience=%s", guild.id, audience
                        )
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
                LOGGER.warning("Invasion notification tick failed guild=%s", guild.id)
            await self.refresh_publications(guild)

    async def refresh_publications(self, guild):
        if guild is None or not await self.services.modules.is_enabled(guild.id, "INVASIONS"):
            return
        try:
            await self.publications.reconcile(guild)
        except Exception:
            LOGGER.warning("Invasion publication tick failed guild=%s", guild.id)

    def cog_unload(self):
        from .invasion_publication import JoinButton, ReviewButton

        self.notifications.cancel()
        self.bot.remove_dynamic_items(ReviewButton)
        self.bot.remove_dynamic_items(JoinButton)

    @commands.Cog.listener()
    async def on_member_remove(self, member):
        await self.services.invasions.member_departed(member.guild.id, member.id)

    @commands.Cog.listener()
    async def on_message(self, message):
        # Compatibility for the previously documented import command; menus use the catalog.
        if not message.guild or message.author.bot or not message.attachments or not self.bot.user:
            return
        if self.bot.user not in message.mentions or "foto " not in message.content:
            return
        channel_id = await self.services.settings.get(message.guild.id, "invasion_panel_channel_id")
        if message.channel.id != channel_id:
            return
        try:
            member = await message.guild.fetch_member(message.author.id)
            await authorize_member(self, message.guild.id, member, "invasion.settings")
            if "invasao-foto " in message.content:
                code = message.content.split("invasao-foto ", 1)[1].split()[0].upper()
                template = await self.services.database.fetchone(
                    "SELECT id FROM invasion_templates WHERE guild_id=? AND code=?",
                    (message.guild.id, code),
                )
            else:
                name = message.content.split("foto ", 1)[1].strip()
                matching = [
                    r
                    for r in await self.services.invasions.list_templates(message.guild.id)
                    if template_name_key(r["name"]) == template_name_key(name)
                ]
                template = matching[0] if len(matching) == 1 else None
            if (
                template is None
                or len(message.attachments) != 1
                or message.attachments[0].size > 10 * 1024 * 1024
            ):
                raise ValidationError("Favela não encontrada ou imagem acima de 10 MB.")
            data = await message.attachments[0].read()
            asset = await asyncio.to_thread(self.renderer.ingest_image, data)
            await asyncio.to_thread(
                self.renderer.configure_template, message.guild.id, str(template["id"]), asset, {}
            )
            await self.services.audit.record(
                message.guild.id,
                "invasion_image_imported",
                actor_id=member.id,
                after={"template": template["id"], "asset": asset},
            )
            await message.reply(
                "Foto real salva. As posições dependem de aprovação humana; confira Templates / fotos.",
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except (PermissionDenied, ValidationError, ValueError, discord.HTTPException):
            await message.reply(
                "Não foi possível importar. Confira a favela, a imagem e suas permissões.",
                allowed_mentions=discord.AllowedMentions.none(),
            )


async def setup(bot):
    await bot.add_cog(InvasionCommands(bot))
