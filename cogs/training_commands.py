from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, cast
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import discord
from discord.ext import commands, tasks

from choque.channel_names import format_channel_name, format_role_name, normalize_stylized_label
from choque.course_catalog_seed import COURSE_DISPLAY_NAMES, HISTORICAL_COURSES
from choque.course_reminders import CourseStartReminders
from choque.embeds import branded_embed
from choque.errors import NotFoundError, PermissionDenied, ValidationError
from choque.source_cutover import source_cutover_is_read_only
from choque.time_utils import discord_timestamp
from cogs.config_ui import respond_error

COURSE_FALLBACK_CHANNEL_NAME = format_channel_name("Convocações de cursos", "📣")
COURSE_FALLBACK_SETTING = "course_instructor_fallback_channel_id"
COURSE_MEMBER_CHUNK_TIMEOUT_SECONDS = 15
LOGGER = logging.getLogger(__name__)


def get_bot(interaction: discord.Interaction) -> ChoqueBot:
    return cast("ChoqueBot", interaction.client)


async def require_member(interaction: discord.Interaction) -> discord.Member:
    if not interaction.guild or not isinstance(interaction.user, discord.Member):
        raise ValidationError("Use este painel dentro do servidor.")
    bot = get_bot(interaction)
    await bot.services.modules.require_enabled(interaction.guild.id, "TRAINING")
    if not await bot.services.permissions.has(interaction.user, "training.view.self"):
        raise PermissionDenied("Você não possui permissão para acessar treinamentos.")
    return interaction.user


async def require_training_admin(interaction: discord.Interaction) -> discord.Member:
    if not interaction.guild or not isinstance(interaction.user, discord.Member):
        raise ValidationError("Use este painel dentro do servidor.")
    bot = get_bot(interaction)
    await bot.services.modules.require_enabled(interaction.guild.id, "TRAINING")
    if not await bot.services.permissions.has(interaction.user, "training.manage"):
        raise PermissionDenied("Você não possui permissão para gerenciar treinamentos.")
    return interaction.user


async def require_course_staff(interaction: discord.Interaction) -> discord.Member:
    """Allow self-service course selection only to the two staff bases."""
    member = await require_member(interaction)
    bot = get_bot(interaction)
    profile = await bot.services.database.fetchone(
        "SELECT id FROM course_instructor_profiles WHERE guild_id=? AND discord_id=? AND active=1",
        (interaction.guild.id, member.id),
    )
    normalized = {normalize_stylized_label(role.name) for role in member.roles}
    if not profile and not ({"instrutor de cursos", "auxiliar de cursos"} & normalized):
        raise PermissionDenied(
            "Somente Instrutores ou Auxiliares de Cursos podem selecionar cursos."
        )
    return member


def course_staff_role_name(staff_type: str, course_name: str) -> str:
    emoji = "👨‍🏫" if staff_type == "INSTRUCTOR" else "🧑‍💼"
    label = "Instrutor" if staff_type == "INSTRUCTOR" else "Auxiliar"
    return format_role_name(f"{label} | {course_name}", emoji)


def find_course_base_role(guild: discord.Guild, label: str) -> discord.Role | None:
    key = normalize_stylized_label(label)
    return next((role for role in guild.roles if normalize_stylized_label(role.name) == key), None)


async def require_course_operator(
    interaction: discord.Interaction, class_id: int
) -> discord.Member:
    member = await require_member(interaction)
    bot = get_bot(interaction)
    if await bot.services.permissions.has(member, "training.manage"):
        return member
    row = await bot.services.database.fetchone(
        """SELECT pi.discord_id AS primary_discord_id,
                  ai.discord_id AS auxiliary_discord_id
           FROM course_classes c
           LEFT JOIN course_instructor_profiles pi ON pi.id=c.primary_instructor_id
           LEFT JOIN course_instructor_profiles ai ON ai.id=c.auxiliary_instructor_id
           WHERE c.guild_id=? AND c.id=?""",
        (interaction.guild.id, class_id),
    )
    extra = await bot.services.database.fetchone(
        "SELECT 1 FROM course_class_auxiliaries ca JOIN course_instructor_profiles p ON p.id=ca.instructor_id WHERE ca.class_id=? AND p.discord_id=?",
        (class_id, member.id),
    )
    if not row or (
        member.id
        not in {
            int(value)
            for value in (row["primary_discord_id"], row["auxiliary_discord_id"])
            if value
        }
        and not extra
    ):
        raise PermissionDenied(
            "Somente a equipe da turma ou a coordenação pode executar esta ação."
        )
    return member


async def parse_course_datetime(interaction: discord.Interaction, value: str) -> int:
    timezone_name = await get_bot(interaction).services.settings.get(
        interaction.guild.id, "timezone"
    )
    try:
        parsed = datetime.fromisoformat(value.strip().replace(" ", "T"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=ZoneInfo(str(timezone_name or "America/Sao_Paulo")))
    except (ValueError, ZoneInfoNotFoundError) as exc:
        raise ValidationError("Informe data e hora no formato AAAA-MM-DD HH:MM.") from exc
    return int(parsed.timestamp() * 1000)


class ErrorView(discord.ui.View):
    async def on_error(
        self,
        interaction: discord.Interaction,
        error: Exception,
        item: discord.ui.Item[discord.ui.View],
    ) -> None:
        await respond_error(interaction, error)


class MemberView(ErrorView):
    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        try:
            await require_member(interaction)
        except Exception as exc:
            await respond_error(interaction, exc)
            return False
        return True


class AdminView(ErrorView):
    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        try:
            await require_training_admin(interaction)
        except Exception as exc:
            await respond_error(interaction, exc)
            return False
        return True


class ErrorModal(discord.ui.Modal):
    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        await respond_error(interaction, error)


def build_training_landing_embed(bot: ChoqueBot) -> discord.Embed:
    return branded_embed(
        bot.config.branding,
        title="🎓 Treinamentos • CHOQUE - BGR",
        description=(
            "Consulte treinamentos abertos, acompanhe suas inscrições e veja seus cursos. "
            "Use os botões abaixo; todas as respostas pessoais são privadas."
        ),
    )


async def build_course_catalog_embed(bot: ChoqueBot, guild_id: int) -> discord.Embed:
    rows = await bot.services.training.catalog(guild_id)
    return branded_embed(
        bot.config.branding,
        title="🎖️ Central de Cursos • CHOQUE - BGR",
        description=(
            f"Existem **{len(rows)} curso(s) ativo(s)**. Cada curso possui uma mensagem própria "
            "no canal correspondente, com requisitos, situação e ação de candidatura.\n\n"
            "**Fluxo:** requisitos → solicitação → análise humana → convocação → "
            "treinamento → qualificação e cargo."
        ),
    )


async def build_course_panel_embed(bot: ChoqueBot, guild_id: int, course_id: int) -> discord.Embed:
    row = await bot.services.training.course_by_id(guild_id, course_id)
    if not row:
        raise NotFoundError("Curso ativo não encontrado.")
    requirements = await bot.services.training.course_requirements(guild_id, course_id)
    requirement_lines = [
        f"• Cargo/curso: <@&{requirement['required_role_id']}>" for requirement in requirements
    ]
    if row["minimum_rank_level"] is not None:
        rank = await bot.services.database.fetchone(
            """
            SELECT name FROM ranks WHERE guild_id=? AND level>=?
            ORDER BY level, id LIMIT 1
            """,
            (guild_id, row["minimum_rank_level"]),
        )
        rank_label = str(rank["name"]) if rank else f"nível {row['minimum_rank_level']}"
        requirement_lines.append(f"• Patente mínima: **{rank_label}**")
    minimum_hours = int(row["minimum_valid_hours_ms"]) / 3_600_000
    if minimum_hours:
        requirement_lines.append(f"• Bate-ponto válido: **{minimum_hours:g}h**")
    if int(row["minimum_tenure_days"]):
        requirement_lines.append(f"• Tempo de corporação: **{row['minimum_tenure_days']} dia(s)**")
    if row["prerequisite_course_name"]:
        requirement_lines.append(f"• Curso anterior: **{row['prerequisite_course_name']}**")
    if bool(row["require_no_active_suspension"]):
        requirement_lines.append("• Não possuir suspensão ativa")
    if bool(row["require_no_active_adv"]):
        requirement_lines.append("• Não possuir ADV ativa")
    if not requirement_lines:
        requirement_lines.append("• Cadastro ativo na CHOQUE")
    status = "🟢 Solicitações abertas" if row["enrollment_status"] == "OPEN" else "🔒 Fechado"
    source_url = (
        f"https://discord.com/channels/{guild_id}/{row['source_channel_id']}/"
        f"{row['source_message_id']}"
    )
    embed = branded_embed(
        bot.config.branding,
        title=f"🎓 {row['name']}",
        description=str(row["description"]),
    )
    embed.add_field(name="Requisitos", value="\n".join(requirement_lines), inline=False)
    embed.add_field(name="Situação", value=status)
    embed.add_field(name="Nota mínima", value=f"**{row['passing_score']}**")
    embed.add_field(name="Nova tentativa", value=f"**{row['cooldown_days']} dia(s)**")
    embed.add_field(
        name="Processo",
        value=(
            "A elegibilidade é validada no servidor. A decisão e o resultado do treinamento "
            "permanecem humanos. A conclusão registra o histórico e sincroniza o cargo."
        ),
        inline=False,
    )
    embed.add_field(name="Edital de origem", value=f"[Consultar mensagem]({source_url})")
    embed.set_footer(text=f"CHOQUE - BGR • Curso {row['internal_code']}")
    return embed


class CourseApplicationButton(discord.ui.Button[discord.ui.View]):
    def __init__(
        self, internal_code: str, label: str, row: int = 0, *, disabled: bool = False
    ) -> None:
        super().__init__(
            label=label,
            emoji="📝",
            style=discord.ButtonStyle.primary,
            custom_id=f"choque:course:apply:{internal_code}:v1",
            row=row,
            disabled=disabled,
        )
        self.internal_code = internal_code

    async def callback(self, interaction: discord.Interaction) -> None:
        member = await require_member(interaction)
        bot = get_bot(interaction)
        result = await bot.services.training.apply_to_course(
            member.guild.id,
            member.id,
            self.internal_code,
            (role.id for role in member.roles),
        )
        await interaction.response.send_message(
            embed=branded_embed(
                bot.config.branding,
                title="✅ Solicitação de curso registrada",
                description=(
                    f"**Curso:** {result['course_name']}\n"
                    f"**Protocolo:** `#{result['application_id']}`\n"
                    "**Situação:** aguardando análise humana do Instrutor/Comando.\n\n"
                    "A aprovação autoriza sua convocação; o cargo do curso somente é concedido "
                    "após conclusão e resultado do treinamento."
                ),
            ),
            ephemeral=True,
        )


class CourseCatalogView(MemberView):
    def __init__(self) -> None:
        super().__init__(timeout=None)
        for index, seed in enumerate(HISTORICAL_COURSES):
            self.add_item(
                CourseApplicationButton(
                    seed.internal_code,
                    COURSE_DISPLAY_NAMES[seed.internal_code],
                    index // 5,
                )
            )


class CoursePanelView(MemberView):
    def __init__(self, internal_code: str, label: str, *, enrollment_open: bool) -> None:
        super().__init__(timeout=None)
        self.add_item(
            CourseApplicationButton(
                internal_code,
                label="Candidatar-me" if enrollment_open else "Inscrições fechadas",
                disabled=not enrollment_open,
            )
        )


def course_class_status_label(status: str) -> str:
    return {
        "SCHEDULED": "🟢 Agendado",
        "CHANGED": "🟡 Horário alterado",
        "POSTPONED": "🟡 Adiado",
        "WAITING_INSTRUCTOR": "🟠 Aguardando instrutor",
        "IN_PROGRESS": "🔵 Em andamento",
        "COMPLETED": "✅ Concluído",
        "CANCELLED": "🔴 Cancelado",
    }.get(status, status)


async def build_course_class_embed(bot: ChoqueBot, guild_id: int, class_id: int) -> discord.Embed:
    rows = await bot.services.course_system.classes(guild_id, class_id=class_id, limit=1)
    row = rows[0] if rows else None
    if row is None:
        raise NotFoundError("Turma não encontrada no cronograma.")
    roster = await bot.services.course_system.class_roster(guild_id, class_id)
    enrolled_count = sum(
        str(item["enrollment_status"]) in {"ENROLLED", "CONFIRMED"} for item in roster
    )
    primary = (
        f"<@{int(row['primary_instructor_discord_id'])}>"
        if row["primary_instructor_discord_id"]
        else "`Não definido`"
    )
    auxiliary_ids = [
        item.strip()
        for item in str(row["auxiliary_instructor_discord_ids"] or "").split(",")
        if item.strip().isdigit()
    ]
    if not auxiliary_ids and row["auxiliary_instructor_discord_id"]:
        auxiliary_ids = [str(row["auxiliary_instructor_discord_id"])]
    auxiliary = ", ".join(f"<@{int(item)}>" for item in auxiliary_ids) or "`Não definido`"
    embed = branded_embed(
        bot.config.branding,
        title=f"🎓 {row['course_name']}",
        description=(
            "Inscrição vinculada ao cronograma semanal de cursos. "
            "Confira data, horário e equipe antes de confirmar."
        ),
    )
    embed.add_field(name="Responsável", value=primary)
    embed.add_field(name="Auxiliar(es)", value=auxiliary)
    embed.add_field(
        name="Data e horário", value=discord_timestamp(int(row["scheduled_at"]), "F"), inline=False
    )
    embed.add_field(name="Vagas", value=f"**{enrolled_count} / {int(row['capacity'])}**")
    embed.add_field(name="Situação", value=course_class_status_label(str(row["status"])))
    embed.set_footer(text=f"CHOQUE BGR  •  Turma #{class_id}")
    return embed


class CourseClassEnrollmentButton(discord.ui.Button[discord.ui.View]):
    def __init__(self, class_id: int, *, disabled: bool = False) -> None:
        super().__init__(
            label="Inscrever-me" if not disabled else "Inscrições encerradas",
            emoji="✅",
            style=discord.ButtonStyle.success,
            custom_id=f"course.class.enroll.{int(class_id)}",
            disabled=disabled,
        )
        self.class_id = int(class_id)

    async def callback(self, interaction: discord.Interaction) -> None:
        member = await require_member(interaction)
        bot = get_bot(interaction)
        result = await bot.services.course_system.enroll_in_class(
            member.guild.id,
            self.class_id,
            member.id,
            role_ids=(role.id for role in member.roles),
        )
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await cog.refresh_course_surfaces(member.guild)
        status = (
            "inscrição confirmada"
            if result["status"] == "ENROLLED"
            else "você entrou na lista de espera"
        )
        await interaction.response.send_message(
            f"✅ **{status.capitalize()}** na turma `#{self.class_id}`.", ephemeral=True
        )


class CourseClassManageButton(discord.ui.Button[discord.ui.View]):
    def __init__(self, class_id: int) -> None:
        super().__init__(
            label="Gerenciar",
            emoji="⚙️",
            style=discord.ButtonStyle.secondary,
            custom_id=f"course.class.manage.{int(class_id)}",
        )
        self.class_id = int(class_id)

    async def callback(self, interaction: discord.Interaction) -> None:
        member = await require_member(interaction)
        bot = get_bot(interaction)
        rows = await bot.services.course_system.classes(
            interaction.guild.id,
            class_id=self.class_id,
            exclude_terminal=True,
            limit=1,
        )
        row = rows[0] if rows else None
        if row is None:
            raise NotFoundError("Turma operacional não encontrada.")
        is_admin = await bot.services.permissions.has(member, "training.manage")
        view = CourseClassActionsView(
            self.class_id,
            class_row=row,
            actor_discord_id=member.id,
            is_admin=is_admin,
        )
        if not view.children:
            raise PermissionDenied(
                "Somente a equipe atribuída ou a coordenação pode gerenciar esta turma."
            )
        await interaction.response.send_message(
            "Selecione uma ação disponível para a turma:", view=view, ephemeral=True
        )


class CourseClassEnrollmentView(MemberView):
    def __init__(self, class_id: int, *, enrollment_open: bool = True) -> None:
        super().__init__(timeout=None)
        self.class_id = int(class_id)
        self.add_item(CourseClassEnrollmentButton(class_id, disabled=not enrollment_open))
        self.add_item(CourseClassManageButton(class_id))


class OpenCourseClassSelect(discord.ui.Select):
    def __init__(self, rows: list) -> None:
        super().__init__(
            placeholder="Escolha uma turma do cronograma",
            min_values=1,
            max_values=1,
            options=[
                discord.SelectOption(
                    label=str(row["course_name"])[:100],
                    value=str(row["id"]),
                    description=(
                        f"{discord_timestamp(int(row['scheduled_at']), 'f')} • "
                        f"{course_class_status_label(str(row['status']))}"
                    )[:100],
                )
                for row in rows[:25]
            ],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        await require_member(interaction)
        class_id = int(self.values[0])
        bot = get_bot(interaction)
        await interaction.response.edit_message(
            content=None,
            embed=await build_course_class_embed(bot, interaction.guild.id, class_id),
            view=CourseClassEnrollmentView(class_id),
        )


class OpenCourseClassSelectView(MemberView):
    def __init__(self, rows: list) -> None:
        super().__init__(timeout=300)
        self.add_item(OpenCourseClassSelect(rows))


async def build_event_embed(bot: ChoqueBot, guild_id: int, training_id: int) -> discord.Embed:
    event = await bot.services.training.get_training(guild_id, training_id)
    if not event:
        raise NotFoundError("Treinamento não encontrado.")
    status_labels = {
        "OPEN": "🟢 Inscrições abertas",
        "CLOSED": "🟡 Inscrições encerradas",
        "COMPLETED": "✅ Finalizado",
        "CANCELLED": "❌ Cancelado",
    }
    embed = branded_embed(
        bot.config.branding,
        title=f"🎓 {event['name']}",
        description=str(event["description"]),
    )
    embed.add_field(name="Responsável", value=f"<@{event['responsible_id']}>")
    embed.add_field(name="Data e horário", value=discord_timestamp(event["scheduled_at"], "F"))
    embed.add_field(name="Vagas", value=f"**{event['enrolled_count']} / {event['capacity']}**")
    embed.add_field(name="Situação", value=status_labels[str(event["status"])])
    embed.add_field(name="Curso/qualificação", value=event["course_name"] or event["name"])
    embed.add_field(name="Identificador", value=f"`#{event['id']}`")
    if event["status"] == "CANCELLED":
        embed.add_field(
            name="Cancelamento",
            value=event["cancel_reason"] or "Sem motivo informado",
            inline=False,
        )
    return embed


def event_link(guild_id: int, row: dict | object) -> str | None:
    channel_id = row["channel_id"]
    message_id = row["message_id"]
    if not channel_id or not message_id:
        return None
    return f"https://discord.com/channels/{guild_id}/{channel_id}/{message_id}"


class TrainingPanelView(MemberView):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Treinamentos abertos",
        emoji="🎓",
        style=discord.ButtonStyle.primary,
        custom_id="choque:training:open:v1",
    )
    async def open_trainings(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        member = await require_member(interaction)
        bot = get_bot(interaction)
        # The weekly schedule is materialized in course_classes. Prefer that
        # canonical projection so the DC2 panel cannot show an empty legacy
        # training_events list while the schedule has open classes.
        course_rows = await bot.services.course_system.open_classes(member.guild.id)
        if course_rows:
            await interaction.response.send_message(
                "Selecione uma turma do cronograma para consultar ou participar:",
                view=OpenCourseClassSelectView(course_rows),
                ephemeral=True,
            )
            return
        rows = await bot.services.training.open_trainings(member.guild.id)
        if not rows:
            await interaction.response.send_message(
                "Nenhum treinamento possui inscrições abertas no momento.", ephemeral=True
            )
            return
        await interaction.response.send_message(
            "Selecione um treinamento para consultar ou participar:",
            view=OpenTrainingSelectView(rows),
            ephemeral=True,
        )

    @discord.ui.button(
        label="Meus treinamentos",
        emoji="📋",
        style=discord.ButtonStyle.secondary,
        custom_id="choque:training:mine:v1",
    )
    async def my_trainings(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        member = await require_member(interaction)
        rows = await get_bot(interaction).services.training.member_trainings(
            member.guild.id, member.id
        )
        lines: list[str] = []
        for row in rows:
            icon = "✅" if row["enrollment_status"] == "ENROLLED" else "❌"
            result = ""
            if row["training_status"] == "COMPLETED":
                result = (
                    f" • presença `{row['attendance_status']}` • resultado `{row['result_status']}`"
                )
            link = event_link(member.guild.id, row)
            title = f"[{row['name']}]({link})" if link else f"**{row['name']}**"
            lines.append(
                f"{icon} {title} • {discord_timestamp(row['scheduled_at'], 'f')}\n"
                f"└ `{row['training_status']}`{result}"
            )
        embed = branded_embed(
            get_bot(interaction).config.branding,
            title="📋 Meus treinamentos",
            description="\n\n".join(lines) or "Você ainda não possui inscrições.",
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(
        label="Meus cursos",
        emoji="🏅",
        style=discord.ButtonStyle.success,
        custom_id="choque:training:courses:v1",
    )
    async def my_courses(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        member = await require_member(interaction)
        rows = await get_bot(interaction).services.training.member_courses(
            member.guild.id, member.id
        )
        lines = [
            f"{'✅' if row['result'] == 'APPROVED' else '❌'} **{row['course_name']}** • "
            f"{discord_timestamp(row['recorded_at'], 'd')}\n└ Responsável: "
            + (
                f"<@{row['responsible_id']}>"
                if row["responsible_id"]
                else "Sistema • sincronização"
            )
            for row in rows
        ]
        embed = branded_embed(
            get_bot(interaction).config.branding,
            title="🏅 Meus cursos e qualificações",
            description="\n\n".join(lines) or "Nenhum curso concluído foi registrado.",
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(
        label="Matriz de qualificação",
        emoji="🧭",
        style=discord.ButtonStyle.secondary,
        custom_id="choque:training:matrix:v1",
    )
    async def qualification_matrix(
        self, interaction: discord.Interaction, _: discord.ui.Button
    ) -> None:
        cog = get_bot(interaction).get_cog("OperationsCommands")
        if cog is None:
            raise NotFoundError("A matriz de qualificação não está disponível.")
        await cog.open_qualification_matrix(interaction)


class OpenTrainingSelect(discord.ui.Select):
    def __init__(self, rows: list) -> None:
        super().__init__(
            placeholder="Escolha um treinamento",
            options=[
                discord.SelectOption(
                    label=f"#{row['id']} • {row['name']}"[:100],
                    value=str(row["id"]),
                    description=(
                        f"Vagas {row['enrolled_count']}/{row['capacity']} • "
                        f"responsável {row['responsible_id']}"
                    )[:100],
                )
                for row in rows[:25]
            ],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        event_id = int(self.values[0])
        await interaction.response.edit_message(
            content=None,
            embed=await build_event_embed(get_bot(interaction), interaction.guild.id, event_id),
            view=TrainingEventView(event_id, persistent=False),
        )


class OpenTrainingSelectView(MemberView):
    def __init__(self, rows: list) -> None:
        super().__init__(timeout=300)
        self.add_item(OpenTrainingSelect(rows))


class TrainingEventView(MemberView):
    def __init__(self, training_id: int, *, persistent: bool = True) -> None:
        super().__init__(timeout=None if persistent else 300)
        self.training_id = training_id
        suffix = f":{training_id}:v1"
        self.join.custom_id = "choque:training:join" + suffix
        self.cancel.custom_id = "choque:training:cancel" + suffix
        self.details.custom_id = "choque:training:details" + suffix

    @discord.ui.button(label="Participar", emoji="✅", style=discord.ButtonStyle.success)
    async def join(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        member = await require_member(interaction)
        bot = get_bot(interaction)
        result = await bot.services.training.enroll(member.guild.id, self.training_id, member.id)
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await cog.refresh_event_message(member.guild, self.training_id)
        await interaction.response.send_message(
            f"✅ Inscrição confirmada. Vagas: **{result['enrolled_count']}/{result['capacity']}**.",
            ephemeral=True,
        )

    @discord.ui.button(label="Cancelar participação", emoji="❌", style=discord.ButtonStyle.danger)
    async def cancel(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        member = await require_member(interaction)
        bot = get_bot(interaction)
        result = await bot.services.training.cancel_enrollment(
            member.guild.id, self.training_id, member.id
        )
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await cog.refresh_event_message(member.guild, self.training_id)
        await interaction.response.send_message(
            f"✅ Participação cancelada. Vagas: **{result['enrolled_count']}/{result['capacity']}**.",
            ephemeral=True,
        )

    @discord.ui.button(label="Detalhes", emoji="ℹ️", style=discord.ButtonStyle.secondary)
    async def details(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await require_member(interaction)
        await interaction.response.send_message(
            embed=await build_event_embed(
                get_bot(interaction), interaction.guild.id, self.training_id
            ),
            ephemeral=True,
        )


def build_course_application_embed(bot: ChoqueBot, row: object) -> discord.Embed:
    embed = branded_embed(
        bot.config.branding,
        title=f"📨 Solicitação de curso #{row['id']}",
        description=(
            f"**Membro:** <@{row['discord_id']}>\n"
            f"**Nick MTA:** `{row['mta_nick']}`\n"
            f"**Curso:** {row['course_name']}\n"
            f"**Nota mínima:** {row['passing_score']}\n"
            f"**Recebida:** {discord_timestamp(row['submitted_at'], 'F')}\n\n"
            "A elegibilidade foi validada no envio. A decisão final permanece humana."
        ),
    )
    return embed


class CourseApplicationDecisionModal(ErrorModal):
    reason = discord.ui.TextInput(
        label="Motivo da decisão",
        style=discord.TextStyle.paragraph,
        min_length=3,
        max_length=500,
    )

    def __init__(self, application_id: int, *, approved: bool) -> None:
        super().__init__(title="Aprovar solicitação" if approved else "Rejeitar solicitação")
        self.application_id = application_id
        self.approved = approved

    async def on_submit(self, interaction: discord.Interaction) -> None:
        actor = await require_training_admin(interaction)
        bot = get_bot(interaction)
        result = await bot.services.training.decide_course_application(
            actor.guild.id,
            self.application_id,
            actor.id,
            approved=self.approved,
            reason=str(self.reason),
        )
        target = actor.guild.get_member(int(result["discord_id"]))
        if target is not None:
            try:
                await target.send(
                    f"Sua solicitação do curso **{result['course_name']}** foi "
                    f"**{result['status']}**. Motivo: {result['reason']}"
                )
            except discord.Forbidden:
                pass
        await interaction.response.edit_message(
            embed=branded_embed(
                bot.config.branding,
                title="✅ Solicitação analisada",
                description=(
                    f"**Protocolo:** `#{self.application_id}`\n"
                    f"**Curso:** {result['course_name']}\n"
                    f"**Resultado:** `{result['status']}`\n"
                    f"**Motivo:** {result['reason']}"
                ),
            ),
            view=None,
        )


class CourseApplicationDecisionView(AdminView):
    def __init__(self, application_id: int) -> None:
        super().__init__(timeout=300)
        self.application_id = application_id

    @discord.ui.button(label="Aprovar", emoji="✅", style=discord.ButtonStyle.success)
    async def approve(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.send_modal(
            CourseApplicationDecisionModal(self.application_id, approved=True)
        )

    @discord.ui.button(label="Rejeitar", emoji="❌", style=discord.ButtonStyle.danger)
    async def reject(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.send_modal(
            CourseApplicationDecisionModal(self.application_id, approved=False)
        )


class CourseApplicationSelect(discord.ui.Select):
    def __init__(self, rows: list) -> None:
        super().__init__(
            placeholder="Selecione a solicitação",
            options=[
                discord.SelectOption(
                    label=f"#{row['id']} • {row['course_name']}"[:100],
                    value=str(row["id"]),
                    description=f"{row['mta_nick']} • membro {row['discord_id']}"[:100],
                )
                for row in rows[:25]
            ],
        )
        self.rows = {int(row["id"]): row for row in rows}

    async def callback(self, interaction: discord.Interaction) -> None:
        application_id = int(self.values[0])
        row = self.rows[application_id]
        await interaction.response.edit_message(
            content=None,
            embed=build_course_application_embed(get_bot(interaction), row),
            view=CourseApplicationDecisionView(application_id),
        )


class CourseApplicationQueueView(AdminView):
    def __init__(self, rows: list) -> None:
        super().__init__(timeout=300)
        self.add_item(CourseApplicationSelect(rows))


class CoursePanelChannelSelect(discord.ui.ChannelSelect):
    def __init__(self, course_id: int) -> None:
        self.course_id = course_id
        super().__init__(
            placeholder="Selecione o canal exclusivo deste curso",
            channel_types=[discord.ChannelType.text],
            min_values=1,
            max_values=1,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        actor = await require_training_admin(interaction)
        selected = actor.guild.get_channel(int(self.values[0].id))
        if not isinstance(selected, discord.TextChannel):
            raise ValidationError("Selecione um canal de texto do servidor.")
        bot = get_bot(interaction)
        result = await bot.services.training.configure_course_panel_channel(
            actor.guild.id, self.course_id, selected.id, actor.id
        )
        cog = bot.get_cog("TrainingCommands")
        if not isinstance(cog, TrainingCommands):
            raise NotFoundError("O módulo de cursos não está disponível.")
        message = await cog.publish_course_panel(actor.guild, self.course_id, selected)
        await interaction.response.edit_message(
            content=(
                f"✅ Painel de **{result['course_name']}** publicado em {selected.mention}: "
                f"{message.jump_url}"
            ),
            view=None,
        )


class CoursePanelChannelView(AdminView):
    def __init__(self, course_id: int) -> None:
        super().__init__(timeout=300)
        self.add_item(CoursePanelChannelSelect(course_id))


class CoursePanelCourseSelect(discord.ui.Select):
    def __init__(self, courses: list) -> None:
        super().__init__(
            placeholder="Selecione o curso que terá painel próprio",
            options=[
                discord.SelectOption(
                    label=str(row["name"])[:100],
                    value=str(row["id"]),
                    description=(
                        f"{row['enrollment_status']} • "
                        f"canal {row['panel_channel_id'] or 'a definir'}"
                    )[:100],
                )
                for row in courses[:25]
            ],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        await require_training_admin(interaction)
        await interaction.response.edit_message(
            content="Agora selecione o canal exclusivo do curso:",
            view=CoursePanelChannelView(int(self.values[0])),
        )


class CoursePanelCourseView(AdminView):
    def __init__(self, courses: list) -> None:
        super().__init__(timeout=300)
        self.add_item(CoursePanelCourseSelect(courses))


class TrainingAdminView(AdminView):
    def __init__(self) -> None:
        super().__init__(timeout=300)

    @discord.ui.button(label="Criar treinamento", emoji="➕", style=discord.ButtonStyle.success)
    async def create(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.send_message(
            "Selecione o responsável pelo treinamento:",
            view=TrainingResponsibleView(),
            ephemeral=True,
        )

    @discord.ui.button(label="Treinamentos ativos", emoji="🎓", style=discord.ButtonStyle.primary)
    async def active(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        rows = await get_bot(interaction).services.training.active_trainings(interaction.guild.id)
        if not rows:
            raise NotFoundError("Não há treinamentos ativos.")
        await interaction.response.send_message(
            "Selecione um treinamento para gerenciar:",
            view=ActiveTrainingSelectView(rows),
            ephemeral=True,
        )

    @discord.ui.button(label="Histórico", emoji="📚", style=discord.ButtonStyle.secondary)
    async def history(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        rows = await get_bot(interaction).services.training.history(interaction.guild.id)
        lines = [
            (
                f"{'✅' if row['status'] == 'COMPLETED' else '❌'} **#{row['id']} • "
                f"{row['name']}** `{row['status']}`\n"
                f"{discord_timestamp(row['scheduled_at'], 'f')} • participantes "
                f"**{row['participants']}** • aprovados **{row['approved']}** • "
                f"reprovados **{row['failed']}**"
            )
            for row in rows
        ]
        await interaction.response.send_message(
            embed=branded_embed(
                get_bot(interaction).config.branding,
                title="📚 Histórico de treinamentos",
                description="\n\n".join(lines) or "Nenhum treinamento foi encerrado.",
            ),
            ephemeral=True,
        )

    @discord.ui.button(label="Solicitações de curso", emoji="📨", style=discord.ButtonStyle.primary)
    async def course_applications(
        self, interaction: discord.Interaction, _: discord.ui.Button
    ) -> None:
        rows = await get_bot(interaction).services.training.pending_course_applications(
            interaction.guild.id
        )
        if not rows:
            raise NotFoundError("Não há solicitações de curso aguardando análise.")
        await interaction.response.send_message(
            "Selecione uma solicitação de curso:",
            view=CourseApplicationQueueView(rows),
            ephemeral=True,
        )

    @discord.ui.button(label="Painéis por curso", emoji="🧭", style=discord.ButtonStyle.secondary)
    async def course_panels(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        # Use the scheduling catalog as the single source of truth.  The
        # legacy training projection contains historical rows and made this
        # selector point at courses different from the instructor panel.
        courses = await get_bot(interaction).services.course_system.instruction_courses(
            interaction.guild.id
        )
        if not courses:
            raise NotFoundError("Não há cursos ativos para configurar.")
        await interaction.response.send_message(
            "Escolha um curso. Cada um manterá sua própria mensagem persistente:",
            view=CoursePanelCourseView(courses),
            ephemeral=True,
        )


class TrainingResponsibleSelect(discord.ui.UserSelect):
    def __init__(self) -> None:
        super().__init__(placeholder="Escolha o responsável", min_values=1, max_values=1)

    async def callback(self, interaction: discord.Interaction) -> None:
        actor = await require_training_admin(interaction)
        responsible = actor.guild.get_member(self.values[0].id)
        if not responsible:
            raise NotFoundError("O responsável não está mais no servidor.")
        if not await get_bot(interaction).services.members.get(actor.guild.id, responsible.id):
            raise NotFoundError("O responsável precisa possuir cadastro aprovado.")
        await interaction.response.send_modal(CreateTrainingModal(responsible.id))


class TrainingResponsibleView(AdminView):
    def __init__(self) -> None:
        super().__init__(timeout=300)
        self.add_item(TrainingResponsibleSelect())


class CreateTrainingModal(ErrorModal, title="Criar treinamento"):
    name = discord.ui.TextInput(label="Nome", min_length=3, max_length=100)
    date_time = discord.ui.TextInput(
        label="Data e horário (DD/MM/AAAA HH:MM)", placeholder="25/08/2026 21:00", max_length=16
    )
    capacity = discord.ui.TextInput(label="Número de vagas", placeholder="20", max_length=3)
    course_name = discord.ui.TextInput(
        label="Curso/qualificação concedida", required=False, max_length=100
    )
    description = discord.ui.TextInput(
        label="Descrição", style=discord.TextStyle.paragraph, min_length=3, max_length=1000
    )

    def __init__(self, responsible_id: int) -> None:
        super().__init__()
        self.responsible_id = responsible_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        actor = await require_training_admin(interaction)
        if not str(self.capacity).strip().isdigit():
            raise ValidationError("Informe um número de vagas válido.")
        bot = get_bot(interaction)
        timezone_name = await bot.services.settings.get(actor.guild.id, "timezone")
        try:
            scheduled = datetime.strptime(str(self.date_time).strip(), "%d/%m/%Y %H:%M").replace(
                tzinfo=ZoneInfo(timezone_name)
            )
        except ValueError as exc:
            raise ValidationError(
                "Use data e horário válidos no formato DD/MM/AAAA HH:MM."
            ) from exc
        await interaction.response.defer(ephemeral=True, thinking=True)
        result = await bot.services.training.create_training(
            actor.guild.id,
            actor.id,
            name=str(self.name),
            description=str(self.description),
            scheduled_at=int(scheduled.timestamp() * 1000),
            responsible_id=self.responsible_id,
            capacity=int(str(self.capacity)),
            course_name=str(self.course_name),
        )
        cog = bot.get_cog("TrainingCommands")
        if cog is None:
            raise NotFoundError("O módulo de treinamentos não está disponível.")
        message = await cog.publish_event(actor.guild, int(result["training_id"]))
        await interaction.followup.send(
            f"✅ Treinamento **#{result['training_id']}** criado e publicado: {message.jump_url}",
            ephemeral=True,
        )


class ActiveTrainingSelect(discord.ui.Select):
    def __init__(self, rows: list) -> None:
        super().__init__(
            placeholder="Escolha um treinamento ativo",
            options=[
                discord.SelectOption(
                    label=f"#{row['id']} • {row['name']}"[:100],
                    value=str(row["id"]),
                    description=(
                        f"{row['status']} • {row['enrolled_count']}/{row['capacity']} inscritos • "
                        f"{row['pending_count']} pendentes"
                    )[:100],
                )
                for row in rows[:25]
            ],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        event_id = int(self.values[0])
        await interaction.response.edit_message(
            content=None,
            embed=await build_event_embed(get_bot(interaction), interaction.guild.id, event_id),
            view=TrainingManagementView(event_id),
        )


class ActiveTrainingSelectView(AdminView):
    def __init__(self, rows: list) -> None:
        super().__init__(timeout=300)
        self.add_item(ActiveTrainingSelect(rows))


async def build_roster_embed(bot: ChoqueBot, guild_id: int, training_id: int) -> discord.Embed:
    rows = await bot.services.training.enrollments(guild_id, training_id)
    lines = [
        f"{index}. <@{row['discord_id']}> • `{row['attendance_status']}` • `{row['result_status']}`"
        for index, row in enumerate(rows, start=1)
    ]
    return branded_embed(
        bot.config.branding,
        title=f"👥 Participantes • Treinamento #{training_id}",
        description="\n".join(lines) or "Nenhum membro inscrito.",
    )


class TrainingManagementView(AdminView):
    def __init__(self, training_id: int) -> None:
        super().__init__(timeout=300)
        self.training_id = training_id

    @discord.ui.button(label="Participantes", emoji="👥", style=discord.ButtonStyle.secondary)
    async def participants(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.send_message(
            embed=await build_roster_embed(
                get_bot(interaction), interaction.guild.id, self.training_id
            ),
            ephemeral=True,
        )

    @discord.ui.button(label="Encerrar inscrições", emoji="🔒", style=discord.ButtonStyle.primary)
    async def close(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        actor = await require_training_admin(interaction)
        bot = get_bot(interaction)
        await bot.services.training.close_enrollment(actor.guild.id, self.training_id, actor.id)
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await cog.refresh_event_message(actor.guild, self.training_id)
        await interaction.response.send_message("✅ Inscrições encerradas.", ephemeral=True)

    @discord.ui.button(label="Finalizar", emoji="✅", style=discord.ButtonStyle.success)
    async def finalize(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        rows = await get_bot(interaction).services.training.enrollments(
            interaction.guild.id, self.training_id
        )
        await interaction.response.send_message(
            embed=await build_roster_embed(
                get_bot(interaction), interaction.guild.id, self.training_id
            ),
            view=FinalizeTrainingView(self.training_id, rows),
            ephemeral=True,
        )

    @discord.ui.button(label="Cancelar treinamento", emoji="❌", style=discord.ButtonStyle.danger)
    async def cancel(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.send_modal(CancelTrainingModal(self.training_id))


class ParticipantSelect(discord.ui.Select):
    def __init__(self, training_id: int, rows: list) -> None:
        self.training_id = training_id
        super().__init__(
            placeholder="Escolha um participante para avaliar",
            options=[
                discord.SelectOption(
                    label=f"{row['mta_nick']} • {row['discord_id']}"[:100],
                    value=str(row["discord_id"]),
                    description=(
                        f"Presença {row['attendance_status']} • Resultado {row['result_status']}"
                    )[:100],
                )
                for row in rows[:25]
            ],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.edit_message(
            content=f"Defina a situação de <@{self.values[0]}>:",
            embed=None,
            view=ParticipantDecisionView(self.training_id, int(self.values[0])),
        )


class FinalizeTrainingView(AdminView):
    def __init__(self, training_id: int, rows: list) -> None:
        super().__init__(timeout=600)
        self.training_id = training_id
        if rows:
            self.add_item(ParticipantSelect(training_id, rows))

    @discord.ui.button(label="Concluir treinamento", emoji="🏁", style=discord.ButtonStyle.success)
    async def complete(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        actor = await require_training_admin(interaction)
        bot = get_bot(interaction)
        result = await bot.services.training.complete_training(
            actor.guild.id, self.training_id, actor.id
        )
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await cog.refresh_event_message(actor.guild, self.training_id)
        await interaction.response.edit_message(
            content=(
                f"✅ Treinamento concluído: **{result['participants']}** participante(s), "
                f"**{result['approved']}** aprovado(s) e **{result['failed']}** reprovado(s)."
            ),
            embed=None,
            view=None,
        )


class ParticipantDecisionView(AdminView):
    def __init__(self, training_id: int, discord_id: int) -> None:
        super().__init__(timeout=600)
        self.training_id = training_id
        self.discord_id = discord_id

    @discord.ui.button(label="Presente e aprovado", emoji="✅", style=discord.ButtonStyle.success)
    async def approved(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await require_training_admin(interaction)
        await interaction.response.send_modal(
            TrainingEvaluationModal(self.training_id, self.discord_id, "PRESENT", "APPROVED")
        )

    @discord.ui.button(label="Presente e reprovado", emoji="⚠️", style=discord.ButtonStyle.primary)
    async def failed(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await require_training_admin(interaction)
        await interaction.response.send_modal(
            TrainingEvaluationModal(self.training_id, self.discord_id, "PRESENT", "FAILED")
        )

    @discord.ui.button(label="Ausente", emoji="❌", style=discord.ButtonStyle.danger)
    async def absent(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await require_training_admin(interaction)
        await interaction.response.send_modal(
            TrainingEvaluationModal(self.training_id, self.discord_id, "ABSENT", "FAILED")
        )


class TrainingEvaluationModal(ErrorModal, title="Avaliação pós-treinamento"):
    performance = discord.ui.TextInput(
        label="Desempenho",
        placeholder="EXCELENTE, BOM, REGULAR ou INSUFICIENTE",
        max_length=20,
    )
    observation = discord.ui.TextInput(
        label="Observação técnica",
        style=discord.TextStyle.paragraph,
        required=False,
        max_length=1000,
    )

    def __init__(self, training_id: int, discord_id: int, attendance: str, result: str) -> None:
        super().__init__()
        self.training_id = training_id
        self.discord_id = discord_id
        self.attendance = attendance
        self.result = result

    async def on_submit(self, interaction: discord.Interaction) -> None:
        actor = await require_training_admin(interaction)
        performance = str(self.performance).strip().upper()
        performance = {
            "EXCELENTE": "EXCELLENT",
            "BOM": "GOOD",
            "REGULAR": "REGULAR",
            "INSUFICIENTE": "INSUFFICIENT",
        }.get(performance, performance)
        bot = get_bot(interaction)
        await bot.services.training.decide_participant(
            actor.guild.id,
            self.training_id,
            self.discord_id,
            actor.id,
            attendance=self.attendance,
            result=self.result,
            performance=performance,
            notes=str(self.observation),
        )
        rows = await bot.services.training.enrollments(actor.guild.id, self.training_id)
        await interaction.response.send_message(
            content="✅ Avaliação pós-treinamento registrada.",
            embed=await build_roster_embed(bot, actor.guild.id, self.training_id),
            view=FinalizeTrainingView(self.training_id, rows),
            ephemeral=True,
        )


class CancelTrainingModal(ErrorModal, title="Cancelar treinamento"):
    reason = discord.ui.TextInput(
        label="Motivo do cancelamento",
        style=discord.TextStyle.paragraph,
        min_length=3,
        max_length=500,
    )

    def __init__(self, training_id: int) -> None:
        super().__init__()
        self.training_id = training_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        actor = await require_training_admin(interaction)
        bot = get_bot(interaction)
        await bot.services.training.cancel_training(
            actor.guild.id, self.training_id, actor.id, str(self.reason)
        )
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await cog.refresh_event_message(actor.guild, self.training_id)
        rows = await bot.services.training.enrollments(actor.guild.id, self.training_id)
        for row in rows:
            target = actor.guild.get_member(int(row["discord_id"]))
            if target:
                try:
                    await target.send(
                        f"O treinamento #{self.training_id} foi cancelado. Motivo: {self.reason}"
                    )
                except discord.Forbidden:
                    pass
        await interaction.response.send_message(
            f"✅ Treinamento **#{self.training_id}** cancelado.", ephemeral=True
        )


class ExtraCourseModal(ErrorModal, title="Abrir curso extra"):
    scheduled_at = discord.ui.TextInput(
        label="Data e hora", placeholder="2026-09-05 20:00", max_length=16
    )
    capacity = discord.ui.TextInput(label="Vagas", placeholder="15", max_length=3)

    def __init__(self, course_id: int, instructor_id: int) -> None:
        super().__init__()
        self.course_id = course_id
        self.instructor_id = instructor_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        actor = await require_member(interaction)
        at = await parse_course_datetime(interaction, str(self.scheduled_at))
        try:
            capacity = int(str(self.capacity))
        except ValueError as exc:
            raise ValidationError("Informe uma quantidade válida de vagas.") from exc
        await get_bot(interaction).services.course_system.create_extra_class(
            interaction.guild.id,
            actor.id,
            course_id=self.course_id,
            scheduled_at=at,
            capacity=capacity,
            primary_instructor_id=self.instructor_id,
        )
        cog = get_bot(interaction).get_cog("TrainingCommands")
        if cog:
            await cog.publish_configured_course_panels(interaction.guild)
        await interaction.response.send_message("Turma extra criada e publicada.", ephemeral=True)


class ExtraCourseSelect(discord.ui.Select):
    def __init__(self, rows, instructor_id: int):
        self.instructor_id = instructor_id
        super().__init__(
            placeholder="Selecione o curso",
            min_values=1,
            max_values=1,
            options=[
                discord.SelectOption(label=str(row["name"])[:100], value=str(row["id"]))
                for row in rows[:25]
            ],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(
            ExtraCourseModal(int(self.values[0]), self.instructor_id)
        )


class ExtraCourseView(discord.ui.View):
    def __init__(self, rows, instructor_id: int):
        super().__init__(timeout=300)
        self.add_item(ExtraCourseSelect(rows, instructor_id))


class AvailabilityModal(ErrorModal, title="Minha disponibilidade"):
    availability = discord.ui.TextInput(
        label="Disponibilidade em JSON",
        placeholder='{"days":[1,3,5],"periods":["NIGHT"]}',
        style=discord.TextStyle.paragraph,
        max_length=1000,
    )

    def __init__(self, profile) -> None:
        super().__init__()
        self.profile = profile
        self.availability.default = str(profile["availability_json"] or "{}")

    async def on_submit(self, interaction: discord.Interaction) -> None:
        actor = await require_member(interaction)
        try:
            value = json.loads(str(self.availability))
        except json.JSONDecodeError as exc:
            raise ValidationError("Disponibilidade deve ser um JSON válido.") from exc
        if not isinstance(value, dict):
            raise ValidationError("Disponibilidade deve ser um objeto JSON.")
        await get_bot(interaction).services.course_system.upsert_instructor(
            interaction.guild.id,
            actor.id,
            discord_id=actor.id,
            display_name=str(self.profile["display_name"]),
            availability=value,
            active=bool(self.profile["active"]),
            can_primary=bool(self.profile["can_primary"]),
            can_auxiliary=bool(self.profile["can_auxiliary"]),
            can_assume=bool(self.profile["can_assume"]),
            reserve_mode=bool(self.profile["reserve_mode"]),
            max_courses=self.profile["max_courses"],
            notes=self.profile["notes"],
        )
        await interaction.response.send_message("Disponibilidade atualizada.", ephemeral=True)


class RescheduleCourseModal(ErrorModal, title="Adiar ou alterar horário"):
    scheduled_at = discord.ui.TextInput(
        label="Nova data e hora", placeholder="2026-09-05 22:00", max_length=16
    )
    reason = discord.ui.TextInput(
        label="Motivo", style=discord.TextStyle.paragraph, min_length=3, max_length=500
    )

    def __init__(self, class_id: int) -> None:
        super().__init__()
        self.class_id = class_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        actor = await require_course_operator(interaction, self.class_id)
        bot = get_bot(interaction)
        row = await bot.services.database.fetchone(
            "SELECT version FROM course_classes WHERE guild_id=? AND id=?",
            (interaction.guild.id, self.class_id),
        )
        if not row:
            raise NotFoundError("Turma não encontrada.")
        await bot.services.course_system.reschedule_class(
            interaction.guild.id,
            self.class_id,
            actor.id,
            scheduled_at=await parse_course_datetime(interaction, str(self.scheduled_at)),
            expected_version=int(row["version"]),
            reason=str(self.reason),
        )
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await cog.refresh_course_surfaces(interaction.guild)
        await interaction.response.send_message(
            "Turma reagendada e candidatos avisados.", ephemeral=True
        )


class CancelCourseModal(ErrorModal, title="Cancelar curso"):
    reason = discord.ui.TextInput(
        label="Motivo", style=discord.TextStyle.paragraph, min_length=3, max_length=500
    )

    def __init__(self, class_id: int) -> None:
        super().__init__()
        self.class_id = class_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        actor = await require_course_operator(interaction, self.class_id)
        bot = get_bot(interaction)
        await bot.services.course_system.cancel_class(
            interaction.guild.id, self.class_id, actor.id, str(self.reason)
        )
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await cog.unlock_course_call(interaction.guild, self.class_id)
            await cog.refresh_course_surfaces(interaction.guild)
        await interaction.response.send_message(
            "Turma cancelada e candidatos avisados.", ephemeral=True
        )


class CallExceptionModal(ErrorModal, title="Liberar entrada excepcional"):
    discord_id = discord.ui.TextInput(label="Discord ID do membro", max_length=24)
    reason = discord.ui.TextInput(label="Motivo", min_length=3, max_length=500)

    def __init__(self, class_id: int) -> None:
        super().__init__()
        self.class_id = class_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        actor = await require_course_operator(interaction, self.class_id)
        try:
            discord_id = int(str(self.discord_id))
        except ValueError as exc:
            raise ValidationError("Discord ID inválido.") from exc
        bot = get_bot(interaction)
        await bot.services.course_system.release_call_exception(
            interaction.guild.id, self.class_id, discord_id, actor.id, str(self.reason)
        )
        member = interaction.guild.get_member(discord_id)
        row = await bot.services.database.fetchone(
            "SELECT voice_channel_id FROM course_classes WHERE guild_id=? AND id=?",
            (interaction.guild.id, self.class_id),
        )
        channel = (
            interaction.guild.get_channel(int(row["voice_channel_id"]))
            if row and row["voice_channel_id"]
            else None
        )
        if member and isinstance(channel, discord.VoiceChannel):
            await channel.set_permissions(member, connect=True, reason=str(self.reason))
        await interaction.response.send_message(
            "Entrada excepcional liberada e auditada.", ephemeral=True
        )


class SubstituteCourseSelect(discord.ui.Select):
    def __init__(self, class_id: int, rows, *, expected_version: int):
        self.class_id = class_id
        self.expected_version = expected_version
        super().__init__(
            placeholder="Selecione o substituto",
            min_values=1,
            max_values=1,
            options=[
                discord.SelectOption(
                    label=str(row["display_name"])[:100],
                    description=f"Prioridade {row['priority']}",
                    value=str(row["id"]),
                )
                for row in rows[:25]
            ],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        actor = await require_course_operator(interaction, self.class_id)
        bot = get_bot(interaction)
        await bot.services.course_system.assign_substitute(
            interaction.guild.id,
            self.class_id,
            int(self.values[0]),
            actor.id,
            expected_version=self.expected_version,
        )
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await cog.refresh_course_surfaces(interaction.guild)
        await interaction.followup.send("Instrutor substituto atribuído.", ephemeral=True)


class SubstituteCourseView(ErrorView):
    def __init__(self, class_id: int, rows, *, expected_version: int):
        super().__init__(timeout=300)
        self.add_item(SubstituteCourseSelect(class_id, rows, expected_version=expected_version))


class ReserveClassSelect(discord.ui.Select):
    def __init__(self, rows):
        super().__init__(
            placeholder="Selecione a vaga que deseja assumir",
            min_values=1,
            max_values=1,
            options=[
                discord.SelectOption(
                    label=str(row["course_name"])[:100],
                    description=(
                        "Instrutor principal" if row["claim_role"] == "PRIMARY" else "Auxiliar"
                    ),
                    value=f"{row['id']}:{row['claim_role']}",
                )
                for row in rows[:25]
            ],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        actor = await require_member(interaction)
        class_id, role = self.values[0].split(":", maxsplit=1)
        bot = get_bot(interaction)
        result = await bot.services.course_system.claim_class_staff_role(
            interaction.guild.id,
            int(class_id),
            actor.id,
            actor.id,
            role=role,
        )
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await cog.refresh_course_surfaces(interaction.guild)
        role_label = "instrutor principal" if role == "PRIMARY" else "auxiliar"
        message = (
            f"Você assumiu a turma como {role_label}. Confirme sua presença no gerenciamento."
            if result["status"] == "CLAIMED"
            else f"Você já está registrado como {role_label} desta turma."
        )
        await interaction.response.send_message(message, ephemeral=True)


class ReserveClassView(ErrorView):
    def __init__(self, rows):
        super().__init__(timeout=300)
        self.add_item(ReserveClassSelect(rows))


class AuxiliaryInstructorSelect(discord.ui.Select):
    def __init__(self, class_id: int, rows, *, expected_version: int):
        self.class_id = class_id
        self.expected_version = expected_version
        super().__init__(
            placeholder="Selecione o novo auxiliar",
            min_values=1,
            max_values=1,
            options=[
                discord.SelectOption(
                    label=str(row["display_name"])[:100],
                    description=f"Prioridade {row['priority']}",
                    value=str(row["id"]),
                )
                for row in rows[:25]
            ],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        actor = await require_course_operator(interaction, self.class_id)
        bot = get_bot(interaction)
        await bot.services.course_system.assign_auxiliary(
            interaction.guild.id,
            self.class_id,
            int(self.values[0]),
            actor.id,
            replace_existing=True,
            expected_version=self.expected_version,
        )
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await cog.refresh_course_surfaces(interaction.guild)
        await interaction.followup.send(
            "Auxiliar atualizado e aguardando confirmação.", ephemeral=True
        )


class AuxiliaryInstructorView(ErrorView):
    def __init__(self, class_id: int, rows, *, expected_version: int):
        super().__init__(timeout=300)
        self.add_item(AuxiliaryInstructorSelect(class_id, rows, expected_version=expected_version))


class CourseClassActionSelect(discord.ui.Select):
    def __init__(self, actions: CourseClassActionsView, options: list[discord.SelectOption]):
        self.actions = actions
        super().__init__(
            placeholder="Selecione uma ação disponível",
            min_values=1,
            max_values=1,
            custom_id=f"course.class.actions.{actions.class_id}",
            options=options,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        action = self.values[0]
        if action.startswith("release:"):
            _, role, target_discord_id = action.split(":", maxsplit=2)
            await self.actions.release_staff_role(
                interaction, role=role, target_discord_id=int(target_discord_id)
            )
            return
        item = self.actions._action_items.get(action)
        if item is None:
            raise NotFoundError("Ação da turma não encontrada.")
        await item.callback(interaction)


class CourseClassActionsView(ErrorView):
    def __init__(
        self,
        class_id: int,
        *,
        class_row,
        actor_discord_id: int,
        is_admin: bool,
    ):
        super().__init__(timeout=300)
        self.class_id = class_id
        self.expected_version = int(class_row["version"])
        self._action_items: dict[str, discord.ui.Item] = {}
        for item in tuple(self.children):
            custom_id = getattr(item, "custom_id", None)
            if custom_id:
                self._action_items[custom_id] = item
            self.remove_item(item)
        options = self._context_options(
            class_row, actor_discord_id=int(actor_discord_id), is_admin=bool(is_admin)
        )
        if options:
            self.add_item(CourseClassActionSelect(self, options))

    @staticmethod
    def _context_options(
        row, *, actor_discord_id: int, is_admin: bool
    ) -> list[discord.SelectOption]:
        status = str(row["status"])
        primary_id = int(row["primary_instructor_discord_id"] or 0)
        auxiliary_ids = {
            int(item)
            for item in str(row["auxiliary_instructor_discord_ids"] or "").split(",")
            if item.strip().isdigit()
        }
        if row["auxiliary_instructor_discord_id"]:
            auxiliary_ids.add(int(row["auxiliary_instructor_discord_id"]))
        assigned = actor_discord_id == primary_id or actor_discord_id in auxiliary_ids
        operator = is_admin or assigned
        specs: list[tuple[str, str, str, str | None]] = []
        if status in {"WAITING_INSTRUCTOR", "SCHEDULED", "CHANGED", "POSTPONED"}:
            if operator:
                specs.extend(
                    [
                        (
                            "Iniciar curso",
                            "course.class.start",
                            "Abrir a aula e trancar a call",
                            "▶️",
                        ),
                        (
                            "Adiar / alterar horário",
                            "course.class.reschedule",
                            "Reagendar e pedir reconfirmação",
                            "🗓️",
                        ),
                        (
                            "Cancelar turma",
                            "course.class.cancel",
                            "Encerrar a turma com motivo",
                            "🛑",
                        ),
                        (
                            "Solicitar substituto",
                            "course.class.substitute",
                            "Trocar o instrutor principal",
                            "🔁",
                        ),
                        (
                            "Alterar auxiliar",
                            "course.class.change_auxiliary",
                            "Selecionar outro auxiliar",
                            "👥",
                        ),
                        (
                            "Liberar entrada",
                            "course.class.release_entry",
                            "Autorizar exceção na call",
                            "🔓",
                        ),
                        (
                            "Ver candidatos",
                            "course.class.view_candidates",
                            "Consultar inscritos da turma",
                            "📋",
                        ),
                    ]
                )
            if assigned:
                specs.append(
                    (
                        "Confirmar presença",
                        "course.class.confirm_presence",
                        "Confirmar participação na equipe",
                        "✅",
                    )
                )
            if actor_discord_id == primary_id:
                specs.append(
                    (
                        "Liberar minha função",
                        f"release:PRIMARY:{actor_discord_id}",
                        "Sair como instrutor principal",
                        "🚪",
                    )
                )
            if actor_discord_id in auxiliary_ids:
                specs.append(
                    (
                        "Liberar minha função",
                        f"release:AUXILIARY:{actor_discord_id}",
                        "Sair como auxiliar",
                        "🚪",
                    )
                )
            if is_admin:
                if primary_id and primary_id != actor_discord_id:
                    specs.append(
                        (
                            "Liberar instrutor principal",
                            f"release:PRIMARY:{primary_id}",
                            f"Remover o membro {primary_id} desta turma",
                            "➖",
                        )
                    )
                for auxiliary_id in sorted(auxiliary_ids - {actor_discord_id}):
                    specs.append(
                        (
                            "Liberar auxiliar",
                            f"release:AUXILIARY:{auxiliary_id}",
                            f"Remover o membro {auxiliary_id} desta turma",
                            "➖",
                        )
                    )
        elif status == "IN_PROGRESS" and operator:
            specs.extend(
                [
                    (
                        "Finalizar curso",
                        "course.class.finish",
                        "Encerrar e calcular resultados",
                        "🏁",
                    ),
                    (
                        "Aprovar presentes",
                        "course.class.approve_present",
                        "Aprovar presentes e finalizar",
                        "✅",
                    ),
                    (
                        "Liberar entrada",
                        "course.class.release_entry",
                        "Autorizar exceção na call",
                        "🔓",
                    ),
                    (
                        "Ver candidatos",
                        "course.class.view_candidates",
                        "Consultar inscritos da turma",
                        "📋",
                    ),
                ]
            )
        return [
            discord.SelectOption(label=label, value=value, description=description, emoji=emoji)
            for label, value, description, emoji in specs[:25]
        ]

    @discord.ui.button(
        label="Iniciar Curso",
        style=discord.ButtonStyle.success,
        custom_id="course.class.start",
    )
    async def start(self, interaction: discord.Interaction, _: discord.ui.Button):
        member = await require_course_operator(interaction, self.class_id)
        bot = get_bot(interaction)
        row = await bot.services.database.fetchone(
            "SELECT voice_channel_id FROM course_classes WHERE guild_id=? AND id=?",
            (interaction.guild.id, self.class_id),
        )
        channel = (
            interaction.guild.get_channel(int(row["voice_channel_id"]))
            if row and row["voice_channel_id"]
            else None
        )
        present = (
            [voice_member.id for voice_member in channel.members]
            if isinstance(channel, discord.VoiceChannel)
            else []
        )
        await bot.services.course_system.start_class(
            interaction.guild.id, self.class_id, member.id, present
        )
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await cog.lock_course_call(interaction.guild, self.class_id)
            await cog.refresh_course_surfaces(interaction.guild)
        await interaction.response.send_message(
            "Curso iniciado. Call trancada para participantes autorizados.", ephemeral=True
        )

    @discord.ui.button(
        label="Finalizar Curso",
        style=discord.ButtonStyle.primary,
        custom_id="course.class.finish",
    )
    async def finish(self, interaction: discord.Interaction, _: discord.ui.Button):
        member = await require_course_operator(interaction, self.class_id)
        bot = get_bot(interaction)
        result = await bot.services.course_system.finalize_class(
            interaction.guild.id, self.class_id, member.id
        )
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await cog.unlock_course_call(interaction.guild, self.class_id)
            await cog.refresh_course_surfaces(interaction.guild)
        await interaction.response.send_message(
            f"Turma finalizada: {result['participants']} participante(s).", ephemeral=True
        )

    @discord.ui.button(
        label="Adiar / Horário",
        style=discord.ButtonStyle.secondary,
        custom_id="course.class.reschedule",
        row=1,
    )
    async def reschedule(self, interaction: discord.Interaction, _: discord.ui.Button):
        await require_course_operator(interaction, self.class_id)
        await interaction.response.send_modal(RescheduleCourseModal(self.class_id))

    @discord.ui.button(
        label="Cancelar",
        style=discord.ButtonStyle.danger,
        custom_id="course.class.cancel",
        row=1,
    )
    async def cancel(self, interaction: discord.Interaction, _: discord.ui.Button):
        await require_course_operator(interaction, self.class_id)
        await interaction.response.send_modal(CancelCourseModal(self.class_id))

    @discord.ui.button(
        label="Solicitar Substituto",
        style=discord.ButtonStyle.secondary,
        custom_id="course.class.substitute",
        row=1,
    )
    async def substitute(self, interaction: discord.Interaction, _: discord.ui.Button):
        await require_course_operator(interaction, self.class_id)
        rows = await get_bot(interaction).services.course_system.available_substitutes(
            interaction.guild.id, self.class_id
        )
        if not rows:
            raise ValidationError("Nenhum instrutor habilitado e sem conflito está disponível.")
        await interaction.response.send_message(
            "Selecione um instrutor habilitado:",
            view=SubstituteCourseView(
                self.class_id, rows, expected_version=self.expected_version
            ),
            ephemeral=True,
        )

    @discord.ui.button(
        label="Alterar Auxiliar",
        style=discord.ButtonStyle.secondary,
        custom_id="course.class.change_auxiliary",
        row=1,
    )
    async def change_auxiliary(self, interaction: discord.Interaction, _: discord.ui.Button):
        await require_course_operator(interaction, self.class_id)
        bot = get_bot(interaction)
        rows = await bot.services.course_system.available_auxiliaries(
            interaction.guild.id, self.class_id
        )
        if not rows:
            raise ValidationError("Nenhum auxiliar habilitado e sem conflito está disponível.")
        await interaction.response.send_message(
            "Selecione o novo auxiliar:",
            view=AuxiliaryInstructorView(
                self.class_id, rows, expected_version=self.expected_version
            ),
            ephemeral=True,
        )

    @discord.ui.button(
        label="Liberar Entrada",
        style=discord.ButtonStyle.secondary,
        custom_id="course.class.release_entry",
        row=2,
    )
    async def release_entry(self, interaction: discord.Interaction, _: discord.ui.Button):
        await require_course_operator(interaction, self.class_id)
        await interaction.response.send_modal(CallExceptionModal(self.class_id))

    async def release_staff_role(
        self, interaction: discord.Interaction, *, role: str, target_discord_id: int
    ) -> None:
        actor = await require_member(interaction)
        allow_third_party = int(actor.id) != int(target_discord_id)
        if allow_third_party:
            actor = await require_training_admin(interaction)
        else:
            await require_course_operator(interaction, self.class_id)
        bot = get_bot(interaction)
        result = await bot.services.course_system.release_class_staff_role(
            interaction.guild.id,
            self.class_id,
            actor.id,
            target_discord_id,
            role=role,
            expected_version=self.expected_version,
            allow_third_party=allow_third_party,
            reason=(
                "Liberação administrativa pela Central do Instrutor"
                if allow_third_party
                else "Liberação solicitada pelo próprio integrante"
            ),
        )
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await cog.dispatch_class_volunteers(interaction.guild, self.class_id)
            await cog.refresh_course_surfaces(interaction.guild)
        message = (
            "A função já estava liberada; nenhuma alteração foi repetida."
            if result["status"] == "ALREADY_RELEASED"
            else "Função liberada e registrada na auditoria."
        )
        await interaction.response.send_message(message, ephemeral=True)

    @discord.ui.button(
        label="Aprovar Presentes",
        style=discord.ButtonStyle.success,
        custom_id="course.class.approve_present",
        row=2,
    )
    async def approve_present(self, interaction: discord.Interaction, _: discord.ui.Button):
        actor = await require_course_operator(interaction, self.class_id)
        bot = get_bot(interaction)
        result = await bot.services.course_system.approve_all_present(
            interaction.guild.id, self.class_id, actor.id
        )
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await cog.unlock_course_call(interaction.guild, self.class_id)
            await cog.refresh_course_surfaces(interaction.guild)
        await interaction.response.send_message(
            f"Presentes aprovados e turma finalizada: {result['participants']} participante(s).",
            ephemeral=True,
        )

    @discord.ui.button(
        label="Ver Candidatos",
        style=discord.ButtonStyle.secondary,
        custom_id="course.class.view_candidates",
        row=2,
    )
    async def view_candidates(self, interaction: discord.Interaction, _: discord.ui.Button):
        await require_course_operator(interaction, self.class_id)
        rows = await get_bot(interaction).services.course_system.class_roster(
            interaction.guild.id, self.class_id
        )
        description = (
            "\n".join(
                f"• {row['mta_nick'] or row['discord_nick'] or row['discord_id']} — "
                f"{row['enrollment_status']}"
                for row in rows
            )
            or "Nenhum candidato inscrito."
        )
        await interaction.response.send_message(
            embed=branded_embed(
                get_bot(interaction).config.branding,
                title="Candidatos da turma",
                description=description,
            ),
            ephemeral=True,
        )

    @discord.ui.button(
        label="Confirmar presença",
        style=discord.ButtonStyle.success,
        custom_id="course.class.confirm_presence",
        row=3,
    )
    async def confirm_presence(self, interaction: discord.Interaction, _: discord.ui.Button):
        member = await require_course_operator(interaction, self.class_id)
        bot = get_bot(interaction)
        row = await bot.services.database.fetchone(
            """SELECT primary_instructor_id, auxiliary_instructor_id
               FROM course_classes WHERE guild_id=? AND id=?""",
            (interaction.guild.id, self.class_id),
        )
        profile = await bot.services.database.fetchone(
            "SELECT id FROM course_instructor_profiles WHERE guild_id=? AND discord_id=? AND active=1",
            (interaction.guild.id, member.id),
        )
        if not row or not profile:
            raise PermissionDenied("Perfil de instrutor não encontrado para esta turma.")
        role = "PRIMARY" if row["primary_instructor_id"] == profile["id"] else "AUXILIARY"
        await bot.services.course_system.confirm_instructor(
            interaction.guild.id, self.class_id, member.id, role=role, available=True
        )
        await bot.get_cog("TrainingCommands").refresh_course_surfaces(interaction.guild)
        await interaction.response.send_message("Presença confirmada.", ephemeral=True)

    @discord.ui.button(
        label="Não poderei comparecer",
        style=discord.ButtonStyle.danger,
        custom_id="course.class.decline_presence",
        row=3,
    )
    async def decline_presence(self, interaction: discord.Interaction, _: discord.ui.Button):
        member = await require_course_operator(interaction, self.class_id)
        bot = get_bot(interaction)
        row = await bot.services.database.fetchone(
            """SELECT primary_instructor_id, auxiliary_instructor_id
               FROM course_classes WHERE guild_id=? AND id=?""",
            (interaction.guild.id, self.class_id),
        )
        profile = await bot.services.database.fetchone(
            "SELECT id FROM course_instructor_profiles WHERE guild_id=? AND discord_id=? AND active=1",
            (interaction.guild.id, member.id),
        )
        if not row or not profile:
            raise PermissionDenied("Perfil de instrutor não encontrado para esta turma.")
        role = "PRIMARY" if row["primary_instructor_id"] == profile["id"] else "AUXILIARY"
        await self.release_staff_role(interaction, role=role, target_discord_id=member.id)


class CourseClassSelect(discord.ui.Select):
    def __init__(self, rows):
        active_rows = [row for row in rows if str(row["status"]) not in {"COMPLETED", "CANCELLED"}]
        self.rows = {int(row["id"]): row for row in active_rows}
        options = [
            discord.SelectOption(
                label=str(row["course_name"])[:100],
                description=str(row["status"])[:100],
                value=str(row["id"]),
            )
            for row in active_rows[:25]
        ]
        super().__init__(
            placeholder="Selecione uma turma", min_values=1, max_values=1, options=options
        )

    async def callback(self, interaction: discord.Interaction):
        member = await require_member(interaction)
        row = self.rows.get(int(self.values[0]))
        if row is None:
            raise NotFoundError("Turma operacional não encontrada.")
        bot = get_bot(interaction)
        is_admin = await bot.services.permissions.has(member, "training.manage")
        view = CourseClassActionsView(
            int(row["id"]),
            class_row=row,
            actor_discord_id=member.id,
            is_admin=is_admin,
        )
        if not view.children:
            raise PermissionDenied(
                "Somente a equipe atribuída ou a coordenação pode gerenciar esta turma."
            )
        await interaction.response.send_message(
            "Ações disponíveis para turma:",
            view=view,
            ephemeral=True,
        )


class CourseClassManagementView(ErrorView):
    def __init__(self, rows):
        super().__init__(timeout=300)
        self.add_item(CourseClassSelect(rows))


class InstructorRegistrationSelect(discord.ui.UserSelect):
    def __init__(self, *, auxiliary_only: bool):
        self.auxiliary_only = auxiliary_only
        super().__init__(
            placeholder="Selecione o membro que será cadastrado",
            min_values=1,
            max_values=1,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        await require_training_admin(interaction)
        selected = self.values[0]
        member = interaction.guild.get_member(selected.id)
        if member is None:
            member = await interaction.guild.fetch_member(selected.id)
        if member.bot:
            raise ValidationError("Bots não podem ser cadastrados como instrutores.")
        courses = await get_bot(interaction).services.training.catalog(interaction.guild.id)
        if not courses:
            raise ValidationError("Nenhum curso ativo está disponível para habilitação.")
        await interaction.response.send_message(
            "Agora selecione os cursos em que o membro poderá atuar:",
            view=InstructorCourseRegistrationView(
                member=member,
                courses=courses,
                auxiliary_only=self.auxiliary_only,
            ),
            ephemeral=True,
        )


class InstructorCourseSelect(discord.ui.Select):
    def __init__(
        self, *, member: discord.Member, courses, auxiliary_only: bool, self_service: bool = False
    ):
        self.member = member
        self.courses = {str(course["id"]): course for course in courses}
        self.auxiliary_only = auxiliary_only
        self.self_service = self_service
        options = [
            discord.SelectOption(
                label=str(course["name"])[:100],
                description="Habilitar atuação neste curso",
                value=str(course["id"]),
            )
            for course in courses[:25]
        ]
        super().__init__(
            placeholder="Selecione os cursos",
            min_values=0,
            max_values=len(options),
            options=options,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        actor = await (
            require_course_staff(interaction)
            if self.self_service
            else require_training_admin(interaction)
        )
        bot = get_bot(interaction)
        await interaction.response.defer(ephemeral=True)
        existing = await bot.services.database.fetchone(
            "SELECT * FROM course_instructor_profiles WHERE guild_id=? AND discord_id=?",
            (interaction.guild.id, self.member.id),
        )
        base_names = {normalize_stylized_label(role.name) for role in self.member.roles}
        member_can_primary = "instrutor de cursos" in base_names
        member_can_auxiliary = bool({"instrutor de cursos", "auxiliar de cursos"} & base_names)
        availability = None
        if existing and existing["availability_json"]:
            try:
                availability = json.loads(existing["availability_json"])
            except (TypeError, json.JSONDecodeError):
                availability = {}
        profile = await bot.services.course_system.upsert_instructor(
            interaction.guild.id,
            actor.id,
            discord_id=self.member.id,
            display_name=self.member.display_name,
            availability=availability,
            can_primary=(member_can_primary if self.self_service else not self.auxiliary_only),
            can_auxiliary=member_can_auxiliary if self.self_service else True,
            can_assume=bool(existing["can_assume"]) if existing else not self.auxiliary_only,
            reserve_mode=bool(existing["reserve_mode"]) if existing else False,
            max_courses=int(existing["max_courses"])
            if existing and existing["max_courses"]
            else None,
            notes=(existing["notes"] if existing else "Cadastrado pela Central do Instrutor."),
        )
        selected_courses = [self.courses[value] for value in self.values if value in self.courses]
        await bot.services.course_system.set_instructor_course_selections(
            interaction.guild.id,
            actor.id,
            int(profile["id"]),
            [int(course["id"]) for course in selected_courses],
        )
        cog = bot.get_cog("TrainingCommands")
        role_status = ""
        if cog:
            try:
                await cog.ensure_course_roles(interaction.guild)
                role_status = await cog.sync_course_staff_roles(interaction.guild, self.member)
            except discord.DiscordException:
                role_status = "Seleções salvas; não consegui sincronizar os cargos no Discord."
        base_role_label = "Auxiliar de Cursos" if self.auxiliary_only else "Instrutor de Cursos"
        role = find_course_base_role(interaction.guild, base_role_label)
        base_role_status = f"Cargo {base_role_label} não encontrado; perfil cadastrado."
        if role:
            try:
                await self.member.add_roles(role, reason=f"Cadastro de instrutor por {actor.id}")
                base_role_status = f"Cargo aplicado: {role.mention}."
            except (discord.Forbidden, discord.HTTPException):
                base_role_status = "Perfil cadastrado; não consegui aplicar o cargo. Confira a hierarquia/permissões do bot."
        if cog:
            await cog.refresh_course_surfaces(interaction.guild)
        kind = "Auxiliar" if self.auxiliary_only else "Instrutor"
        await interaction.followup.send(
            embed=branded_embed(
                bot.config.branding,
                title=f"✅ {kind} cadastrado",
                description=(
                    f"**Membro:** {self.member.mention}\n"
                    f"**Habilitações:** {', '.join(str(course['name']) for course in selected_courses) or 'nenhum curso'}\n"
                    f"**Atuação:** {'Auxiliar' if self.auxiliary_only else 'Instrutor e auxiliar'}\n\n"
                    f"{base_role_status}\n{role_status}"
                ),
            ),
            ephemeral=True,
        )


class InstructorCourseRegistrationView(ErrorView):
    def __init__(
        self, *, member: discord.Member, courses, auxiliary_only: bool, self_service: bool = False
    ):
        super().__init__(timeout=300)
        self.add_item(
            InstructorCourseSelect(
                member=member,
                courses=courses,
                auxiliary_only=auxiliary_only,
                self_service=self_service,
            )
        )

    @discord.ui.button(label="Limpar seleções", style=discord.ButtonStyle.danger, row=1)
    async def clear(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        actor = await (
            require_course_staff(interaction)
            if self.children[0].self_service
            else require_training_admin(interaction)
        )
        bot = get_bot(interaction)
        profile = await bot.services.database.fetchone(
            "SELECT id FROM course_instructor_profiles WHERE guild_id=? AND discord_id=? AND active=1",
            (interaction.guild.id, self.children[0].member.id),
        )
        if not profile:
            raise NotFoundError("Perfil de cursos não encontrado.")
        await bot.services.course_system.set_instructor_course_selections(
            interaction.guild.id, actor.id, int(profile["id"]), []
        )
        cog = bot.get_cog("TrainingCommands")
        role_status = ""
        if cog:
            try:
                await cog.ensure_course_roles(interaction.guild)
                role_status = await cog.sync_course_staff_roles(
                    interaction.guild, self.children[0].member
                )
            except discord.DiscordException:
                role_status = "Seleções removidas; não consegui sincronizar os cargos no Discord."
        if cog:
            await cog.refresh_course_surfaces(interaction.guild)
        await interaction.response.send_message(
            f"Seleções removidas. {role_status}", ephemeral=True
        )


class InstructorDeactivationSelect(discord.ui.UserSelect):
    def __init__(self):
        super().__init__(
            placeholder="Selecione o instrutor que será removido",
            min_values=1,
            max_values=1,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        actor = await require_training_admin(interaction)
        bot = get_bot(interaction)
        selected = self.values[0]
        profile = await bot.services.database.fetchone(
            "SELECT id FROM course_instructor_profiles WHERE guild_id=? AND discord_id=? AND active=1",
            (interaction.guild.id, selected.id),
        )
        if not profile:
            raise NotFoundError("Este membro não possui perfil ativo de instrutor.")
        await bot.services.course_system.deactivate_instructor(
            interaction.guild.id,
            int(profile["id"]),
            actor.id,
            reason="Removido pela Central do Instrutor.",
        )
        role_status = ""
        member = interaction.guild.get_member(selected.id)
        base_roles = [
            role
            for label in ("Instrutor de Cursos", "Auxiliar de Cursos")
            if (role := find_course_base_role(interaction.guild, label)) is not None
        ]
        if member:
            try:
                if base_roles:
                    await member.remove_roles(
                        *base_roles, reason=f"Remoção da equipe de cursos por {actor.id}"
                    )
                cog = bot.get_cog("TrainingCommands")
                if cog:
                    role_status = " " + await cog.sync_course_staff_roles(interaction.guild, member)
            except (discord.Forbidden, discord.HTTPException):
                role_status = " Não consegui remover o cargo; confira a hierarquia do bot."
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await cog.refresh_course_surfaces(interaction.guild)
        await interaction.response.send_message(
            f"✅ Perfil de {selected.mention} removido da equipe de cursos.{role_status}",
            ephemeral=True,
        )


class InstructorDeactivationView(ErrorView):
    def __init__(self):
        super().__init__(timeout=300)
        self.add_item(InstructorDeactivationSelect())


class InstructorVolunteerView(ErrorView):
    """Persistent controls bound to one durable staff invitation."""

    def __init__(
        self,
        invitation_id: int,
        class_id: int,
        *,
        role: str,
        guild_id: int | None = None,
        disabled: bool = False,
    ):
        super().__init__(timeout=None)
        self.invitation_id = int(invitation_id)
        self.class_id = int(class_id)
        self.guild_id = int(guild_id) if guild_id else None
        self.role = role.upper()
        accept = discord.ui.Button(
            label="Aceitar como instrutor" if self.role == "PRIMARY" else "Aceitar como auxiliar",
            style=(
                discord.ButtonStyle.success
                if self.role == "PRIMARY"
                else discord.ButtonStyle.primary
            ),
            custom_id=f"course.staff_invitation.accept.{self.invitation_id}",
            disabled=disabled,
        )
        accept.callback = self.accept
        self.add_item(accept)
        refuse = discord.ui.Button(
            label="Recusar missão",
            style=discord.ButtonStyle.danger,
            custom_id=f"course.staff_invitation.decline.{self.invitation_id}",
            disabled=disabled,
        )
        refuse.callback = self.refuse
        self.add_item(refuse)

    async def _guild_and_profile(self, interaction: discord.Interaction):
        bot = get_bot(interaction)
        # Convocation buttons are posted in the active course guild (DC2).
        # Never route an interaction through the configured source guild when
        # the interaction already identifies its guild; doing so makes a valid
        # class/profile look missing after the cutover.
        guild = interaction.guild
        if guild is None and self.guild_id:
            guild = bot.get_guild(self.guild_id)
        if guild is None:
            # Existing DM buttons created before guild_id was embedded have no
            # interaction.guild. Resolve the class/profile pair instead of
            # blindly routing to the legacy default guild.
            for candidate in bot.guilds:
                row = await bot.services.database.fetchone(
                    "SELECT id FROM course_classes WHERE guild_id=? AND id=?",
                    (candidate.id, self.class_id),
                )
                if row:
                    guild = candidate
                    break
        if guild is None:
            guild = next(
                (item for item in bot.guilds if item.id == bot.config.default_guild_id), None
            ) or next(iter(bot.guilds), None)
        if guild is None:
            raise NotFoundError("Servidor de cursos indisponível.")
        profile = await bot.services.database.fetchone(
            "SELECT * FROM course_instructor_profiles WHERE guild_id=? AND discord_id=? AND active=1",
            (guild.id, interaction.user.id),
        )
        if profile is None:
            raise PermissionDenied("Somente instrutores ativos podem responder à convocação.")
        return bot, guild, profile

    async def accept(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        bot, guild, profile = await self._guild_and_profile(interaction)
        cog = bot.get_cog("TrainingCommands")
        result = await bot.services.course_system.accept_staff_invitation(
            self.invitation_id, int(profile["discord_id"]), interaction.user.id
        )
        if result["status"] != "ACCEPTED":
            if result["status"] == "EXPIRED":
                message = (
                    "⌛ Convocação encerrada. A fila só continua se a turma ainda não começou."
                )
            else:
                message = "📋 Esta convocação já foi encerrada e não pode mais ser aceita."
            await interaction.followup.send(message, ephemeral=True)
            if cog:
                await cog._close_staff_invitation_message(guild, result)
                await cog.dispatch_class_volunteers(guild, self.class_id)
            return
        label = "instrutor principal" if self.role == "PRIMARY" else "auxiliar"
        await interaction.followup.send(
            f"✅ Missão aceita como **{label}** na turma `#{result['class_id']}`. "
            "A coordenação foi atualizada.",
            ephemeral=True,
        )
        try:
            await interaction.message.edit(
                view=InstructorVolunteerView(
                    self.invitation_id,
                    self.class_id,
                    role=self.role,
                    guild_id=guild.id,
                    disabled=True,
                )
            )
        except discord.DiscordException:
            pass
        if cog:
            await cog.refresh_course_surfaces(guild)

    async def refuse(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        bot, guild, profile = await self._guild_and_profile(interaction)
        result = await bot.services.course_system.decline_staff_invitation(
            self.invitation_id,
            int(profile["discord_id"]),
            reason="Indisponibilidade informada pelo convocado",
        )
        cog = bot.get_cog("TrainingCommands")
        if result["status"] == "EXPIRED":
            message = "⌛ Convocação encerrada. A fila só continua se a turma ainda não começou."
        elif result["status"] == "DECLINED":
            message = (
                "📋 Recusa registrada. O próximo instrutor da fila será convocado automaticamente."
            )
        elif result["status"] == "ACCEPTED":
            message = "✅ Esta convocação já havia sido aceita e não pode mais ser recusada."
        else:
            message = "📋 Esta convocação já foi encerrada."
        await interaction.followup.send(message, ephemeral=True)
        if cog:
            await cog._close_staff_invitation_message(guild, result)
            if result["status"] in {"DECLINED", "EXPIRED", "DELIVERY_FAILED"}:
                await cog.dispatch_class_volunteers(guild, self.class_id)

    async def on_error(
        self,
        interaction: discord.Interaction,
        error: Exception,
        item: discord.ui.Item[discord.ui.View],
    ) -> None:
        message = f"❌ Não foi possível processar a convocação: {error}"
        try:
            if interaction.response.is_done():
                await interaction.followup.send(message)
            else:
                await interaction.response.send_message(message)
        except discord.DiscordException:
            pass


class InstructorAgendaView(ErrorView):
    """Weekly DM actions for an instructor's assigned agenda."""

    def __init__(self, guild_id: int | None = None):
        super().__init__(timeout=None)
        self.guild_id = int(guild_id) if guild_id else None

    async def _respond(self, interaction: discord.Interaction, *, available: bool, reason: str):
        bot = get_bot(interaction)
        guild = interaction.guild
        if guild is None and self.guild_id:
            guild = bot.get_guild(self.guild_id)
        if guild is None:
            # Agenda controls are sent by DM, so there is no guild on the
            # interaction. Pick the guild where this member has an active
            # profile and an assigned class in the current week.
            start, end = TrainingCommands._week_window(bot.services.course_system.clock())
            for candidate in bot.guilds:
                profile = await bot.services.database.fetchone(
                    "SELECT id FROM course_instructor_profiles WHERE guild_id=? AND discord_id=? AND active=1",
                    (candidate.id, interaction.user.id),
                )
                if not profile:
                    continue
                assigned = await bot.services.database.fetchone(
                    """
                    SELECT id FROM course_classes
                    WHERE guild_id=? AND scheduled_at>=? AND scheduled_at<?
                      AND (primary_instructor_id=? OR auxiliary_instructor_id=?)
                    LIMIT 1
                    """,
                    (candidate.id, start, end, profile["id"], profile["id"]),
                )
                if assigned:
                    guild = candidate
                    break
        if guild is None:
            guild = next(
                (item for item in bot.guilds if item.id == bot.config.default_guild_id), None
            ) or next(iter(bot.guilds), None)
        if guild is None:
            raise NotFoundError("Servidor de cursos indisponível.")
        start, end = TrainingCommands._week_window(bot.services.course_system.clock())
        profile = await bot.services.database.fetchone(
            "SELECT id FROM course_instructor_profiles WHERE guild_id=? AND discord_id=? AND active=1",
            (guild.id, interaction.user.id),
        )
        if not profile:
            raise PermissionDenied("Seu perfil de instrutor não está ativo.")
        rows = await bot.services.course_system.classes(guild.id, starts_at=start, ends_at=end)
        affected = 0
        for row in rows:
            role = None
            if row["primary_instructor_id"] == profile["id"]:
                role = "PRIMARY"
            elif row["auxiliary_instructor_id"] == profile["id"]:
                role = "AUXILIARY"
            if role:
                await bot.services.course_system.confirm_instructor(
                    guild.id,
                    int(row["id"]),
                    interaction.user.id,
                    role=role,
                    available=available,
                    reason=reason,
                )
                affected += 1
                if not available:
                    cog = bot.get_cog("TrainingCommands")
                    if cog:
                        await cog.dispatch_class_volunteers(guild, int(row["id"]))
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await cog.refresh_course_surfaces(guild)
        if affected == 0:
            raise NotFoundError("Você não possui turmas atribuídas nesta semana.")
        label = "Agenda confirmada" if available else "Solicitação registrada"
        await interaction.response.send_message(
            f"✅ **{label}** para {affected} turma(s). "
            + ("A coordenação foi avisada para buscar reserva." if not available else ""),
        )

    async def on_error(
        self,
        interaction: discord.Interaction,
        error: Exception,
        item: discord.ui.Item[discord.ui.View],
    ) -> None:
        message = f"❌ Não foi possível atualizar sua agenda: {error}"
        try:
            if interaction.response.is_done():
                await interaction.followup.send(message)
            else:
                await interaction.response.send_message(message)
        except discord.DiscordException:
            pass

    @discord.ui.button(
        label="Confirmar agenda",
        style=discord.ButtonStyle.success,
        custom_id="course.agenda.confirm",
    )
    async def confirm(self, interaction: discord.Interaction, _: discord.ui.Button):
        await self._respond(interaction, available=True, reason="Agenda confirmada pelo instrutor")

    @discord.ui.button(
        label="Pedir reserva",
        style=discord.ButtonStyle.primary,
        custom_id="course.agenda.reserve",
    )
    async def reserve(self, interaction: discord.Interaction, _: discord.ui.Button):
        await self._respond(interaction, available=False, reason="Instrutor solicitou reserva")

    @discord.ui.button(
        label="Cancelar minha participação",
        style=discord.ButtonStyle.danger,
        custom_id="course.agenda.cancel",
    )
    async def cancel(self, interaction: discord.Interaction, _: discord.ui.Button):
        await self._respond(interaction, available=False, reason="Instrutor cancelou participação")


class InstructorRegistrationView(ErrorView):
    def __init__(self, *, auxiliary_only: bool):
        super().__init__(timeout=300)
        self.add_item(InstructorRegistrationSelect(auxiliary_only=auxiliary_only))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        await require_training_admin(interaction)
        return True


class CourseManagementCourseSelect(discord.ui.Select):
    """Open course management before requiring an operational class."""

    def __init__(self, courses) -> None:
        self.courses = {int(course["id"]): dict(course) for course in courses}
        super().__init__(
            placeholder="Selecione um curso",
            min_values=1,
            max_values=1,
            custom_id="course.central.manage.select",
            options=[
                discord.SelectOption(
                    label=str(course["name"])[:100],
                    value=str(course["id"]),
                    description="Abrir situação e ações disponíveis",
                )
                for course in courses[:25]
            ],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        await require_member(interaction)
        bot = get_bot(interaction)
        course_id = int(self.values[0])
        course = self.courses[course_id]
        operational = await bot.services.course_system.manageable_classes(
            interaction.guild.id, course_id=course_id
        )
        if not operational:
            await interaction.response.edit_message(
                content=None,
                embed=branded_embed(
                    bot.config.branding,
                    title=f"Gerenciar curso • {course['name']}",
                    description=(
                        "**Situação:** curso ativo, sem turma operacional vinculada.\n\n"
                        "Nenhuma ação de turma está disponível neste momento. "
                        "Quando uma turma for criada ou receber equipe, ela aparecerá aqui."
                    ),
                ),
                view=None,
            )
            return
        await interaction.response.edit_message(
            content="Selecione a turma para gerenciar:",
            embed=None,
            view=CourseClassManagementView(operational),
        )


class CourseManagementCourseView(ErrorView):
    def __init__(self, courses) -> None:
        super().__init__(timeout=300)
        self.add_item(CourseManagementCourseSelect(courses))


class CourseInstructorActionSelect(discord.ui.Select):
    def __init__(self, central: CourseInstructorCentralView) -> None:
        self.central = central
        super().__init__(
            placeholder="Outras ações da Central do Instrutor",
            min_values=1,
            max_values=1,
            custom_id="course.central.actions.v1",
            row=1,
            options=[
                discord.SelectOption(
                    label="Escolher meus cursos",
                    value="course.central.select_courses",
                    description="Definir em quais cursos você pode atuar",
                    emoji="📚",
                ),
                discord.SelectOption(
                    label="Abrir curso extra",
                    value="course.central.extra",
                    description="Criar uma turma fora da grade regular",
                    emoji="➕",
                ),
                discord.SelectOption(
                    label="Cursos para assumir",
                    value="course.central.assume",
                    description="Ver vagas compatíveis para instrutor reserva",
                    emoji="🎖️",
                ),
                discord.SelectOption(
                    label="Minha disponibilidade",
                    value="course.central.availability",
                    description="Atualizar horários e modo reserva",
                    emoji="🗓️",
                ),
                discord.SelectOption(
                    label="Meu histórico",
                    value="course.central.history",
                    description="Consultar aulas, funções e horas ministradas",
                    emoji="📜",
                ),
                discord.SelectOption(
                    label="Administração da equipe",
                    value="course.central.admin",
                    description="Cadastro, remoção, cargos e grade semanal",
                    emoji="⚙️",
                ),
            ],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        action = self.values[0]
        if action == "course.central.admin":
            await require_training_admin(interaction)
            await interaction.response.send_message(
                "Selecione uma ação administrativa da equipe de cursos:",
                view=CourseInstructorAdminView(self.central),
                ephemeral=True,
            )
            return
        await self.central.dispatch_action(action, interaction)


class CourseInstructorAdminActionSelect(discord.ui.Select):
    def __init__(self, central: CourseInstructorCentralView) -> None:
        self.central = central
        super().__init__(
            placeholder="Selecione uma ação administrativa",
            min_values=1,
            max_values=1,
            options=[
                discord.SelectOption(
                    label="Enviar grade semanal",
                    value="course.central.weekly_schedule",
                    emoji="📅",
                ),
                discord.SelectOption(
                    label="Sincronizar cargos",
                    value="course.central.sync_roles",
                    emoji="🔄",
                ),
                discord.SelectOption(
                    label="Adicionar instrutor",
                    value="course.central.add_instructor",
                    emoji="➕",
                ),
                discord.SelectOption(
                    label="Adicionar auxiliar",
                    value="course.central.add_auxiliary",
                    emoji="➕",
                ),
                discord.SelectOption(
                    label="Remover da equipe",
                    value="course.central.remove_instructor",
                    emoji="➖",
                ),
            ],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        await require_training_admin(interaction)
        await self.central.dispatch_action(self.values[0], interaction)


class CourseInstructorAdminView(ErrorView):
    def __init__(self, central: CourseInstructorCentralView) -> None:
        super().__init__(timeout=300)
        self.add_item(CourseInstructorAdminActionSelect(central))


class CourseInstructorCentralView(ErrorView):
    """Single persistent instructor control surface; operations stay private."""

    def __init__(self):
        super().__init__(timeout=None)
        self._action_items: dict[str, discord.ui.Item] = {}
        for item in tuple(self.children):
            custom_id = getattr(item, "custom_id", None)
            if custom_id and custom_id != "course.central.manage":
                self._action_items[custom_id] = item
                self.remove_item(item)
        self.add_item(CourseInstructorActionSelect(self))

    async def dispatch_action(self, custom_id: str, interaction: discord.Interaction) -> None:
        action = self._action_items.get(custom_id)
        if action is None:
            raise NotFoundError("Ação da Central do Instrutor não encontrada.")
        await action.callback(interaction)

    async def _reply(self, interaction: discord.Interaction, title: str, description: str):
        await interaction.response.send_message(
            embed=branded_embed(
                get_bot(interaction).config.branding, title=title, description=description
            ),
            ephemeral=True,
        )

    @discord.ui.button(
        label="Gerenciar Curso",
        style=discord.ButtonStyle.primary,
        custom_id="course.central.manage",
    )
    async def manage(self, interaction: discord.Interaction, _: discord.ui.Button):
        await require_member(interaction)
        courses = await get_bot(interaction).services.course_system.instruction_courses(
            interaction.guild.id
        )
        if not courses:
            await self._reply(interaction, "Gerenciar curso", "Nenhum curso ativo está disponível.")
            return
        await interaction.response.send_message(
            "Selecione o curso que deseja gerenciar:",
            view=CourseManagementCourseView(courses),
            ephemeral=True,
        )

    @discord.ui.button(
        label="Escolher cursos",
        style=discord.ButtonStyle.primary,
        custom_id="course.central.select_courses",
        row=1,
    )
    async def select_courses(self, interaction: discord.Interaction, _: discord.ui.Button):
        member = await require_course_staff(interaction)
        bot = get_bot(interaction)
        courses = await bot.services.course_system.instruction_courses(interaction.guild.id)
        if not courses:
            await self._reply(
                interaction, "Escolha de cursos", "Nenhum curso ativo está disponível."
            )
            return
        base_names = {normalize_stylized_label(role.name) for role in member.roles}
        auxiliary_only = "instrutor de cursos" not in base_names
        await interaction.response.send_message(
            "Selecione um ou mais cursos que você está autorizado a aplicar. A escolha fica salva e pode ser alterada a qualquer momento:",
            view=InstructorCourseRegistrationView(
                member=member,
                courses=courses,
                auxiliary_only=auxiliary_only,
                self_service=True,
            ),
            ephemeral=True,
        )

    @discord.ui.button(
        label="Abrir Curso Extra",
        style=discord.ButtonStyle.success,
        custom_id="course.central.extra",
    )
    async def extra(self, interaction: discord.Interaction, _: discord.ui.Button):
        member = await require_member(interaction)
        bot = get_bot(interaction)
        profiles = await bot.services.course_system.instructors(
            interaction.guild.id, active_only=True
        )
        profile = next((row for row in profiles if int(row["discord_id"]) == member.id), None)
        if profile is None:
            await self._reply(
                interaction, "Curso extra", "Seu perfil não está cadastrado como instrutor."
            )
            return
        habilitated = await bot.services.database.fetchall(
            """SELECT c.* FROM course_catalog c
               JOIN course_instructor_habilitations h ON h.course_id=c.id AND h.active=1
               WHERE h.instructor_id=? AND c.active=1 ORDER BY c.name""",
            (profile["id"],),
        )
        if not habilitated:
            await self._reply(
                interaction, "Curso extra", "Você ainda não possui cursos habilitados."
            )
            return
        await interaction.response.send_message(
            "Selecione o curso e informe data, horário e vagas:",
            view=ExtraCourseView(habilitated, int(profile["id"])),
            ephemeral=True,
        )

    @discord.ui.button(
        label="Cursos para Assumir",
        style=discord.ButtonStyle.secondary,
        custom_id="course.central.assume",
    )
    async def assume(self, interaction: discord.Interaction, _: discord.ui.Button):
        member = await require_member(interaction)
        bot = get_bot(interaction)
        rows = await bot.services.course_system.instructors(interaction.guild.id, active_only=True)
        profile = next(
            (row for row in rows if int(row["discord_id"]) == member.id and row["can_assume"]),
            None,
        )
        if not profile:
            await self._reply(
                interaction,
                "Cursos para assumir",
                "Seu perfil não está habilitado para assumir funções em cursos.",
            )
            return
        available = []
        classes = await bot.services.course_system.classes(
            interaction.guild.id, starts_at=bot.services.course_system.clock()
        )
        for row in classes:
            if row["status"] not in {
                "WAITING_INSTRUCTOR",
                "SCHEDULED",
                "CHANGED",
                "POSTPONED",
            }:
                continue
            for role, field, capability in (
                ("PRIMARY", "primary_instructor_id", "can_primary"),
                ("AUXILIARY", "auxiliary_instructor_id", "can_auxiliary"),
            ):
                if row[field] or not profile[capability]:
                    continue
                candidates = await bot.services.course_system.available_volunteers(
                    interaction.guild.id, int(row["id"]), role=role
                )
                if any(int(item["id"]) == int(profile["id"]) for item in candidates):
                    available.append({**dict(row), "claim_role": role})
        if not available:
            await self._reply(
                interaction,
                "Cursos para assumir",
                "Nenhuma vaga compatível está disponível para você.",
            )
            return
        await interaction.response.send_message(
            "Selecione a função que deseja assumir:",
            view=ReserveClassView(available),
            ephemeral=True,
        )

    @discord.ui.button(
        label="Minha Disponibilidade",
        style=discord.ButtonStyle.secondary,
        custom_id="course.central.availability",
    )
    async def availability(self, interaction: discord.Interaction, _: discord.ui.Button):
        member = await require_member(interaction)
        rows = await get_bot(interaction).services.course_system.instructors(
            interaction.guild.id, active_only=True
        )
        profile = next((row for row in rows if int(row["discord_id"]) == member.id), None)
        if not profile:
            await self._reply(
                interaction, "Minha disponibilidade", "Perfil de instrutor não encontrado."
            )
            return
        await interaction.response.send_modal(AvailabilityModal(profile))

    @discord.ui.button(
        label="Histórico", style=discord.ButtonStyle.secondary, custom_id="course.central.history"
    )
    async def history(self, interaction: discord.Interaction, _: discord.ui.Button):
        member = await require_member(interaction)
        result = await get_bot(interaction).services.course_system.instructor_history(
            interaction.guild.id, member.id
        )
        stats = result["stats"]
        hours = int(stats.get("hours_ms") or 0) / 3_600_000
        await self._reply(
            interaction,
            "Histórico de cursos",
            f"Aulas: {stats.get('classes', 0)}\nPrincipais: {stats.get('primary_classes', 0)}\nAuxiliares: {stats.get('auxiliary_classes', 0)}\nCancelamentos: {stats.get('cancellations', 0)}\nHoras ministradas: {hours:.1f}",
        )

    @discord.ui.button(
        label="Enviar grade semanal",
        style=discord.ButtonStyle.primary,
        custom_id="course.central.weekly_schedule",
        row=2,
    )
    async def weekly_schedule(self, interaction: discord.Interaction, _: discord.ui.Button):
        await require_training_admin(interaction)
        cog = get_bot(interaction).get_cog("TrainingCommands")
        if cog is None:
            await self._reply(
                interaction, "Grade semanal", "Módulo de cursos indisponível no momento."
            )
            return
        channel = await cog._configured_surface(
            interaction.guild, "course_schedule_channel_id", ("📅・", "cronograma-cursos")
        )
        if channel is None:
            await self._reply(
                interaction,
                "Grade semanal",
                "Nenhum canal de cronograma configurado. Crie ou configure o canal antes de enviar.",
            )
            return
        try:
            message = await cog.publish_weekly_course_schedule(interaction.guild, channel)
        except discord.DiscordException:
            await self._reply(
                interaction,
                "Grade semanal",
                "Não consegui publicar agora. Confira permissão de enviar mensagens e embeds no canal.",
            )
            return
        await self._reply(
            interaction,
            "Grade semanal enviada",
            f"Grade atualizada em {channel.mention}. [Abrir mensagem]({message.jump_url})",
        )

    @discord.ui.button(
        label="Sincronizar cargos",
        style=discord.ButtonStyle.secondary,
        custom_id="course.central.sync_roles",
        row=2,
    )
    async def sync_roles(self, interaction: discord.Interaction, _: discord.ui.Button):
        await require_training_admin(interaction)
        cog = get_bot(interaction).get_cog("TrainingCommands")
        if cog is None:
            await self._reply(
                interaction, "Cargos de cursos", "Módulo de cursos indisponível no momento."
            )
            return
        try:
            await get_bot(interaction).services.course_system.ensure_defaults(
                interaction.guild.id,
                interaction.user.id,
            )
            summary = await cog.ensure_course_roles(interaction.guild)
        except discord.DiscordException:
            await self._reply(
                interaction,
                "Cargos de cursos",
                "Não consegui sincronizar os cargos. Confira a permissão Gerenciar Cargos e a hierarquia do bot.",
            )
            return
        await self._reply(
            interaction,
            "Cargos de cursos sincronizados",
            (
                f"Cursos ativos: {summary['courses']}\n"
                f"Cargos de conclusão criados: {summary['completion_created']}\n"
                f"Cargos de equipe criados: {summary['staff_created']}\n"
                f"Cargos padronizados: {summary['staff_renamed']}"
            ),
        )

    @discord.ui.button(
        label="Adicionar Instrutor",
        style=discord.ButtonStyle.success,
        custom_id="course.central.add_instructor",
        row=1,
    )
    async def add_instructor(self, interaction: discord.Interaction, _: discord.ui.Button):
        await require_training_admin(interaction)
        await interaction.response.send_message(
            "Selecione o membro para cadastrar como instrutor e auxiliar dos cursos ativos:",
            view=InstructorRegistrationView(auxiliary_only=False),
            ephemeral=True,
        )

    @discord.ui.button(
        label="Adicionar Auxiliar",
        style=discord.ButtonStyle.secondary,
        custom_id="course.central.add_auxiliary",
        row=1,
    )
    async def add_auxiliary(self, interaction: discord.Interaction, _: discord.ui.Button):
        await require_training_admin(interaction)
        await interaction.response.send_message(
            "Selecione o membro para cadastrar somente como auxiliar dos cursos ativos:",
            view=InstructorRegistrationView(auxiliary_only=True),
            ephemeral=True,
        )

    @discord.ui.button(
        label="Remover da equipe",
        style=discord.ButtonStyle.danger,
        custom_id="course.central.remove_instructor",
        row=2,
    )
    async def remove_instructor(self, interaction: discord.Interaction, _: discord.ui.Button):
        await require_training_admin(interaction)
        await interaction.response.send_message(
            "Selecione o membro que será removido da equipe de cursos:",
            view=InstructorDeactivationView(),
            ephemeral=True,
        )


class TrainingCommands(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = cast("ChoqueBot", bot)
        self.services = self.bot.services
        self._panel_lock = asyncio.Lock()
        self._catalog_lock = asyncio.Lock()
        self._start_reminders = CourseStartReminders(
            self.services.database,
            self.services.settings,
            self.bot.config.branding,
            clock=self.services.course_system.clock,
        )
        self.bot.add_view(TrainingPanelView())
        self.bot.add_view(CourseCatalogView())
        self.bot.add_view(CourseInstructorCentralView())
        self.bot.add_view(InstructorAgendaView())

    async def sync_role_based_staff(
        self, guild: discord.Guild, *, member: discord.Member | None = None
    ) -> None:
        """Register base-role holders without requiring the central form."""
        instructor_role = find_course_base_role(guild, "Instrutor de Cursos")
        auxiliary_role = find_course_base_role(guild, "Auxiliar de Cursos")
        if instructor_role is None and auxiliary_role is None:
            return
        members = [member] if member is not None else list(guild.members)
        payload = []
        observed: list[int] = []
        for item in members:
            if item.bot or item.id == 395061579101503491:
                continue
            observed.append(item.id)
            is_instructor = instructor_role is not None and instructor_role in item.roles
            is_auxiliary = auxiliary_role is not None and auxiliary_role in item.roles
            if not is_instructor and not is_auxiliary:
                continue
            payload.append(
                {
                    "discord_id": item.id,
                    "display_name": item.display_name,
                    "role_scope": "BOTH"
                    if is_instructor and is_auxiliary
                    else "INSTRUCTOR"
                    if is_instructor
                    else "AUXILIARY",
                }
            )
        await self.services.course_system.sync_role_based_instructors(
            guild.id,
            self.bot.user.id if self.bot.user else 0,
            payload,
            observed_discord_ids=observed,
        )

    async def cog_load(self) -> None:
        if not self.bot.check_mode and not self._refresh_course_schedule_loop.is_running():
            self._refresh_course_schedule_loop.start()
        for row in await self.services.training.persistent_events():
            self.bot.add_view(TrainingEventView(int(row["id"])), message_id=int(row["message_id"]))
        pending = await self.services.course_system.pending_staff_invitations()
        for row in pending:
            message_id = row["message_id"] or row["dm_message_id"]
            if not message_id:
                continue
            self.bot.add_view(
                InstructorVolunteerView(
                    int(row["id"]),
                    int(row["class_id"]),
                    role=str(row["role"]),
                    guild_id=int(row["guild_id"]),
                ),
                message_id=int(message_id),
            )
        for guild in self.bot.guilds:
            if not await source_cutover_is_read_only(self.services.database, guild.id):
                await self.sync_role_based_staff(guild)
        rows = await self.services.database.fetchall(
            """
            SELECT c.internal_code, c.name, c.enrollment_status, p.message_id
            FROM course_panel_messages p
            JOIN course_catalog c ON c.id=p.course_id AND c.guild_id=p.guild_id
            WHERE c.active=1
            """
        )
        for row in rows:
            self.bot.add_view(
                CoursePanelView(
                    str(row["internal_code"]),
                    str(row["name"]),
                    enrollment_open=str(row["enrollment_status"]) == "OPEN",
                ),
                message_id=int(row["message_id"]),
            )
        operational_rows = await self.services.database.fetchall(
            """SELECT id,message_id,status FROM course_classes
               WHERE message_id IS NOT NULL
                 AND status NOT IN ('COMPLETED','CANCELLED')"""
        )
        for row in operational_rows:
            self.bot.add_view(
                CourseClassEnrollmentView(
                    int(row["id"]),
                    enrollment_open=str(row["status"])
                    in {"WAITING_INSTRUCTOR", "SCHEDULED", "CHANGED", "POSTPONED"},
                ),
                message_id=int(row["message_id"]),
            )

    async def cog_unload(self) -> None:
        self._refresh_course_schedule_loop.cancel()

    @tasks.loop(minutes=1)
    async def _refresh_course_schedule_loop(self) -> None:
        if self.bot.check_mode:
            return
        for guild in self.bot.guilds:
            try:
                await self._refresh_course_schedule_for_guild(guild)
            except asyncio.CancelledError:
                raise
            except Exception:
                # One unavailable guild must not stop the recurring worker for
                # every other guild or for the next minute.
                LOGGER.exception(
                    "Falha ao atualizar a agenda automática da guild %s", guild.id
                )

    async def _refresh_course_schedule_for_guild(self, guild: discord.Guild) -> None:
        if await source_cutover_is_read_only(self.services.database, guild.id):
            return
        await self.sync_role_based_staff(guild)
        await self.reconcile_departed_instructors(guild)
        now = self.services.course_system.clock()
        start, _ = self._week_window(now)
        await self.services.course_system.generate_classes(
            guild.id, 0, starts_at=start, ends_at=start + 14 * 86_400_000
        )
        await self.process_expired_staff_invitations(guild)
        try:
            await self._start_reminders.dispatch(self.bot, guild)
        except Exception:
            # A reminder permission/network failure must not stop staff queues.
            LOGGER.exception("Falha nos avisos de inicio de curso da guild %s", guild.id)
        sync = await self.services.database.fetchone(
            "SELECT schedule_status,instructor_status FROM course_panel_sync WHERE guild_id=?",
            (guild.id,),
        )
        await self.dispatch_weekly_instructor_agenda(
            guild, start=start, end=start + 7 * 86_400_000
        )
        await self.dispatch_unfilled_course_volunteers(
            guild, start=start, end=start + 7 * 86_400_000
        )
        await self.reconcile_course_class_messages(guild)
        # Reconcile on every pass. The stored message id survives restarts;
        # a transient API failure or deleted message is retried/recreated
        # without depending on the shared instructor panel dirty flag.
        await self.reconcile_instructor_roster(guild)
        if (
            sync
            and sync["schedule_status"] == "SYNCED"
            and sync["instructor_status"] == "SYNCED"
        ):
            return
        channel = await self._configured_surface(
            guild, "course_schedule_channel_id", ("📅・", "cronograma-cursos")
        )
        if channel:
            await self.publish_weekly_course_schedule(guild, channel)
        instructor = await self._configured_surface(
            guild, "course_instructor_channel_id", ("🧑‍🏫・ᴘᴀɪɴᴇʟ", "painel-instrutores")
        )
        if instructor:
            await self.publish_instructor_course_panel(guild, instructor)
        await self.dispatch_course_notifications(guild)

    async def dispatch_weekly_instructor_agenda(
        self, guild: discord.Guild, *, start: int, end: int
    ) -> None:
        """Confirm the first materialized agenda; later weeks use normal calls."""
        rollout_key = "course_initial_agenda_confirmation_week_v1"
        rollout_week = await self.services.settings.get(guild.id, rollout_key)
        if rollout_week is None:
            await self.services.settings.set(
                guild.id, rollout_key, start, self.bot.user.id if self.bot.user else None
            )
        elif int(rollout_week) != int(start):
            return
        rows = await self.services.course_system.classes(guild.id, starts_at=start, ends_at=end)
        rows = [row for row in rows if str(row["status"]) not in {"COMPLETED", "CANCELLED"}]
        rows = [
            row
            for row in rows
            if row["scheduled_at"]
            and int(row["scheduled_at"]) > self.services.course_system.clock()
            and row["status"] in {"WAITING_INSTRUCTOR", "SCHEDULED", "CHANGED", "POSTPONED"}
        ]
        profiles = await self.services.course_system.instructors(guild.id, active_only=True)
        for profile in profiles:
            profile_id = int(profile["id"])
            assigned = [
                row
                for row in rows
                if int(row["primary_instructor_id"] or 0) == profile_id
                or int(row["auxiliary_instructor_id"] or 0) == profile_id
                or str(profile["discord_id"])
                in {
                    item.strip()
                    for item in str(row["auxiliary_instructor_discord_ids"] or "").split(",")
                    if item.strip()
                }
            ]
            # A weekly confirmation only makes sense for an instructor with
            # at least one allocated class; do not send empty DMs as noise.
            if not assigned:
                continue
            sent_key = f"course_initial_agenda_confirmation_sent_v1:{int(profile['discord_id'])}"
            if await self.services.settings.get(guild.id, sent_key) == start:
                continue
            member = guild.get_member(int(profile["discord_id"]))
            if member is None:
                continue
            embed = branded_embed(
                self.bot.config.branding,
                title="📻  BRIEFING SEMANAL  •  AGENDA DE INSTRUÇÃO",
                description=(
                    f"**<t:{start // 1000}:d> → <t:{(end - 1) // 1000}:d>**\n\n"
                    f"Olá, {member.mention}. Você está alocado(a) nas turmas abaixo.\n"
                    "Esta é a confirmação da primeira agenda materializada. "
                    "Confirme a agenda ou recuse para que a coordenação convoque o próximo membro."
                ),
                color=0x1F3A5F,
            )
            for row in assigned[:25]:
                role = (
                    "INSTRUTOR"
                    if int(row["primary_instructor_id"] or 0) == profile_id
                    else "AUXILIAR"
                )
                course_role_id = int(row["course_role_id"] or 0)
                course_role = (
                    f"<@&{course_role_id}>"
                    if course_role_id > 0
                    else str(row["course_role_name"] or "Cargo do curso")
                )
                embed.add_field(
                    name=f"🎓 {row['course_name']}  ·  {role}",
                    value=(
                        f"**Quando:** <t:{int(row['scheduled_at']) // 1000}:f>\n"
                        f"**Cargo:** {course_role}\n"
                        "🟡 Aguardando confirmação"
                    ),
                    inline=False,
                )
            embed.set_footer(text="CHOQUE BGR  •  Responda até o início da turma")
            try:
                await member.send(
                    embed=embed,
                    view=InstructorAgendaView(guild.id),
                    allowed_mentions=discord.AllowedMentions(users=True, roles=True),
                )
            except (discord.Forbidden, discord.HTTPException):
                channel = await self._course_fallback_channel(guild)
                if channel is None:
                    continue
                try:
                    await channel.send(
                        content=member.mention,
                        embed=embed,
                        view=InstructorAgendaView(guild.id),
                        allowed_mentions=discord.AllowedMentions(users=True, roles=True),
                    )
                except discord.DiscordException:
                    continue
            await self.services.settings.set(
                guild.id, sent_key, start, self.bot.user.id if self.bot.user else None
            )

    async def _course_fallback_channel(self, guild: discord.Guild) -> discord.TextChannel | None:
        configured = await self.services.settings.get(guild.id, COURSE_FALLBACK_SETTING)
        if configured:
            channel = guild.get_channel(int(configured))
            if isinstance(channel, discord.TextChannel):
                return channel
        channel = discord.utils.get(guild.text_channels, name=COURSE_FALLBACK_CHANNEL_NAME)
        if isinstance(channel, discord.TextChannel):
            await self.services.settings.set(
                guild.id,
                COURSE_FALLBACK_SETTING,
                channel.id,
                self.bot.user.id if self.bot.user else None,
            )
            return channel
        bot_member = guild.me or (guild.get_member(self.bot.user.id) if self.bot.user else None)
        if bot_member is None or not bot_member.guild_permissions.manage_channels:
            return None
        category = None
        configured_panel = await self.services.settings.get(
            guild.id, "course_instructor_channel_id"
        )
        if configured_panel:
            panel = guild.get_channel(int(configured_panel))
            category = panel.category if isinstance(panel, discord.TextChannel) else None
        staff_roles = [
            role
            for name in ("Instrutor de Cursos", "Auxiliar de Cursos")
            if (role := discord.utils.get(guild.roles, name=name)) is not None
        ]
        overwrites: dict[discord.Role | discord.Member, discord.PermissionOverwrite] = {
            guild.default_role: discord.PermissionOverwrite(
                view_channel=False, send_messages=False
            ),
            bot_member: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, embed_links=True, read_message_history=True
            ),
        }
        for role in staff_roles:
            overwrites[role] = discord.PermissionOverwrite(
                view_channel=True, send_messages=False, read_message_history=True
            )
        try:
            channel = await guild.create_text_channel(
                COURSE_FALLBACK_CHANNEL_NAME,
                category=category,
                overwrites=overwrites,
                reason="Canal de contingência para convocações de cursos",
            )
        except discord.DiscordException:
            return None
        await self.services.settings.set(
            guild.id,
            COURSE_FALLBACK_SETTING,
            channel.id,
            self.bot.user.id if self.bot.user else None,
        )
        return channel

    async def dispatch_course_selection_notice(self, guild: discord.Guild) -> None:
        """Notify the current instructor/auxiliary staff about the new menu."""
        if await self.services.settings.get(guild.id, "course_staff_selection_notice_v3", False):
            return
        courses = await self.services.course_system.instruction_courses(guild.id)
        if not courses:
            return
        instructor_role = find_course_base_role(guild, "Instrutor de Cursos")
        auxiliary_role = find_course_base_role(guild, "Auxiliar de Cursos")
        staff = [
            member
            for member in guild.members
            if member.id != 395061579101503491
            and any(role in member.roles for role in (instructor_role, auxiliary_role) if role)
        ]
        profiles = await self.services.course_system.instructors(guild.id, active_only=True)
        for profile in profiles:
            if int(profile["discord_id"]) == 395061579101503491:
                continue
            member = guild.get_member(int(profile["discord_id"]))
            if member and member not in staff:
                staff.append(member)
        if not staff:
            return
        embed = branded_embed(
            self.bot.config.branding,
            title="📋  ORDEM DE SELEÇÃO  •  EQUIPE DE CURSOS",
            description=(
                "Atenção, efetivo de instrução. O catálogo foi atualizado. "
                "Selecione um ou mais cursos no botão **Escolher cursos** da Central do Instrutor.\n\n"
                "A seleção é permanente, pode ser alterada e gera automaticamente os cargos específicos de atuação."
            ),
            color=0x1F3A5F,
        )
        embed.add_field(
            name="━━ CURSOS DISPONÍVEIS ━━",
            value="\n".join(f"☐ {course['name']}" for course in courses),
            inline=False,
        )
        embed.set_footer(text="CHOQUE BGR  •  Central de Formação  •  Seleção obrigatória")
        channel = await self._configured_surface(
            guild, "course_instructor_channel_id", ("🧑‍🏫・ᴘᴀɪɴᴇʟ", "painel-instrutores")
        )
        if channel is None:
            channel = await self._course_fallback_channel(guild)
        if channel is None:
            return
        base_mentions = " ".join(role.mention for role in (instructor_role, auxiliary_role) if role)
        await channel.send(
            content=base_mentions or None,
            embed=embed,
            view=CourseInstructorCentralView(),
            allowed_mentions=discord.AllowedMentions(roles=True),
        )
        link_view = discord.ui.View(timeout=None)
        link_view.add_item(
            discord.ui.Button(
                label="Abrir Central do Instrutor",
                style=discord.ButtonStyle.link,
                url=f"https://discord.com/channels/{guild.id}/{channel.id}",
            )
        )
        for member in staff:
            try:
                await member.send(embed=embed, view=link_view)
            except (discord.Forbidden, discord.HTTPException):
                try:
                    await channel.send(
                        content=member.mention,
                        embed=embed,
                        allowed_mentions=discord.AllowedMentions(users=True),
                    )
                except discord.DiscordException:
                    continue
        await self.services.settings.set(
            guild.id,
            "course_staff_selection_notice_v3",
            True,
            self.bot.user.id if self.bot.user else None,
        )

    async def _send_volunteer_invite(
        self,
        guild: discord.Guild,
        row,
        *,
        role: str,
    ) -> None:
        class_id = int(row["id"])
        role_label = "INSTRUTOR PRINCIPAL" if role == "PRIMARY" else "AUXILIAR"
        configured_timeout = await self.services.settings.get(
            guild.id, "course_staff_invitation_timeout_minutes", 30
        )
        try:
            timeout_minutes = max(1, min(int(configured_timeout), 30))
        except (TypeError, ValueError):
            timeout_minutes = 30
        channel = await self._course_fallback_channel(guild)
        while True:
            invitation = await self.services.course_system.create_next_staff_invitation(
                guild.id,
                class_id,
                role=role,
                timeout_minutes=timeout_minutes,
            )
            if invitation is None:
                return
            if not invitation["created"] and (
                invitation["message_id"] or invitation["dm_message_id"]
            ):
                return

            invitation_id = int(invitation["id"])
            discord_id = int(invitation["discord_id"])
            deadline = int(invitation["expires_at"]) // 1000
            embed = branded_embed(
                self.bot.config.branding,
                title="⚠️  CONVOCAÇÃO OPERACIONAL  •  CURSO SEM EFETIVO",
                description=(
                    "ATENÇÃO, EFETIVO DE INSTRUÇÃO.\n\n"
                    f"Você foi escalado para atuar como **{role_label}** na turma "
                    f"**{row['course_name']}**.\n"
                    f"**Data:** <t:{int(row['scheduled_at']) // 1000}:f>\n"
                    f"**Prazo para responder:** <t:{deadline}:R>  •  <t:{deadline}:F>\n\n"
                    "Clique em **Aceitar** para confirmar ou em **Recusar missão**. "
                    "Sem resposta dentro do prazo, a convocação expira e o próximo nome da fila "
                    "é chamado automaticamente, somente antes do início da turma. "
                    "O prazo é de até 30 minutos, limitado ao horário do curso."
                ),
                color=0x8B1E1E,
            )
            embed.set_footer(
                text="CHOQUE BGR  •  Prazo durável  •  Fila automática de substituição"
            )
            member = guild.get_member(discord_id)
            view = InstructorVolunteerView(
                invitation_id,
                class_id,
                role=role,
                guild_id=guild.id,
            )
            channel_message: discord.Message | None = None
            if not await self.services.course_system.staff_invitation_is_live(invitation_id):
                return
            if channel is not None:
                try:
                    channel_message = await channel.send(
                        content=(
                            f"━━━━━━━━━━━━━━  NOVA CONVOCAÇÃO  ━━━━━━━━━━━━━━\n📣 <@{discord_id}>"
                        ),
                        embed=embed,
                        view=view,
                        allowed_mentions=discord.AllowedMentions(users=True),
                    )
                except discord.DiscordException:
                    pass
            dm_message: discord.Message | None = None
            if member is not None and await self.services.course_system.staff_invitation_is_live(
                invitation_id
            ):
                try:
                    # Channel message owns the controls; DM is a duplicate-free alert.
                    sent = await member.send(
                        content=(
                            f"Sua convocação foi publicada em {channel.mention}. "
                            "Responda pelos botões da mensagem no canal."
                            if channel_message is not None and channel is not None
                            else None
                        ),
                        embed=embed,
                        view=None if channel_message is not None else view,
                    )
                    if channel_message is None:
                        dm_message = sent
                except (discord.Forbidden, discord.HTTPException):
                    pass

            if channel_message is None and dm_message is None:
                await self.services.course_system.fail_staff_invitation_delivery(
                    invitation_id,
                    reason="Não foi possível entregar a convocação no canal nem no privado",
                )
                continue

            recorded = await self.services.course_system.record_staff_invitation_delivery(
                invitation_id,
                channel_id=channel_message.channel.id if channel_message is not None else None,
                message_id=channel_message.id if channel_message is not None else None,
                dm_channel_id=dm_message.channel.id if dm_message is not None else None,
                dm_message_id=dm_message.id if dm_message is not None else None,
            )
            if recorded:
                if not await self.services.course_system.staff_invitation_is_live(invitation_id):
                    await self._close_staff_invitation_message(
                        guild,
                        {
                            **invitation,
                            "channel_id": channel_message.channel.id if channel_message else None,
                            "message_id": channel_message.id if channel_message else None,
                            "dm_channel_id": dm_message.channel.id if dm_message else None,
                            "dm_message_id": dm_message.id if dm_message else None,
                        },
                    )
                return
            await self._close_staff_invitation_message(
                guild,
                {
                    **invitation,
                    "channel_id": channel_message.channel.id
                    if channel_message is not None
                    else None,
                    "message_id": channel_message.id if channel_message is not None else None,
                    "dm_channel_id": dm_message.channel.id if dm_message is not None else None,
                    "dm_message_id": dm_message.id if dm_message is not None else None,
                },
            )

    async def _close_staff_invitation_message(self, guild: discord.Guild, invitation) -> None:
        """Disable controls on the durable invitation projection, without changing domain state."""
        view = InstructorVolunteerView(
            int(invitation["id"]),
            int(invitation["class_id"]),
            role=str(invitation["role"]),
            guild_id=guild.id,
            disabled=True,
        )
        message_targets = []
        if invitation.get("channel_id") and invitation.get("message_id"):
            message_targets.append(
                (int(invitation["channel_id"]), int(invitation["message_id"]), False)
            )
        if invitation.get("dm_channel_id") and invitation.get("dm_message_id"):
            message_targets.append(
                (int(invitation["dm_channel_id"]), int(invitation["dm_message_id"]), True)
            )
        for channel_id, message_id, is_dm in message_targets:
            try:
                if is_dm:
                    user = self.bot.get_user(int(invitation["discord_id"]))
                    if user is None:
                        user = await self.bot.fetch_user(int(invitation["discord_id"]))
                    target = user.dm_channel or await user.create_dm()
                else:
                    target = self.bot.get_channel(channel_id)
                    if target is None:
                        target = await self.bot.fetch_channel(channel_id)
                message = await target.fetch_message(message_id)
                await message.edit(view=view)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException, AttributeError):
                continue

    async def process_expired_staff_invitations(self, guild: discord.Guild) -> None:
        """Advance every due staff queue; message failures never roll back expiry."""
        expired = await self.services.course_system.expire_due_staff_invitations(guild.id)
        for invitation in expired:
            await self._close_staff_invitation_message(guild, invitation)
            await self.dispatch_class_volunteers(guild, int(invitation["class_id"]))

    async def dispatch_class_volunteers(self, guild: discord.Guild, class_id: int) -> None:
        row = await self.services.database.fetchone(
            """SELECT c.*, cc.name AS course_name, cc.course_role_id, cc.course_role_name
               FROM course_classes c JOIN course_catalog cc ON cc.id=c.course_id
               WHERE c.guild_id=? AND c.id=?""",
            (guild.id, class_id),
        )
        if not row or row["status"] not in {
            "WAITING_INSTRUCTOR",
            "SCHEDULED",
            "CHANGED",
            "POSTPONED",
        }:
            return
        if (
            not row["scheduled_at"]
            or int(row["scheduled_at"]) <= self.services.course_system.clock()
        ):
            return
        for role, field in (
            ("PRIMARY", "primary_instructor_id"),
            ("AUXILIARY", "auxiliary_instructor_id"),
        ):
            if row[field]:
                continue
            await self._send_volunteer_invite(guild, row, role=role)

    async def dispatch_unfilled_course_volunteers(
        self, guild: discord.Guild, *, start: int, end: int
    ) -> None:
        rows = await self.services.course_system.classes(guild.id, starts_at=start, ends_at=end)
        rows = [row for row in rows if str(row["status"]) not in {"COMPLETED", "CANCELLED"}]
        for row in rows:
            if (
                row["status"] == "WAITING_INSTRUCTOR"
                or not row["primary_instructor_id"]
                or not row["auxiliary_instructor_id"]
            ):
                await self.dispatch_class_volunteers(guild, int(row["id"]))

    @_refresh_course_schedule_loop.before_loop
    async def _wait_for_ready(self) -> None:
        await self.bot.wait_until_ready()

    async def open_admin(self, interaction: discord.Interaction) -> None:
        await require_training_admin(interaction)
        await interaction.response.send_message(
            embed=branded_embed(
                self.bot.config.branding,
                title="🎓 Gestão de Treinamentos",
                description=(
                    "Crie treinamentos, acompanhe inscrições, registre presença e resultado e "
                    "consulte o histórico. Decisões continuam humanas e auditadas."
                ),
            ),
            view=TrainingAdminView(),
            ephemeral=True,
        )

    async def publish_or_refresh(
        self, guild: discord.Guild, channel: discord.TextChannel
    ) -> discord.Message:
        async with self._panel_lock:
            panel = await self.services.settings.get_panel(guild.id, "TRAINING")
            if panel and int(panel["channel_id"]) == channel.id:
                try:
                    message = await channel.fetch_message(int(panel["message_id"]))
                    await message.edit(
                        embed=build_training_landing_embed(self.bot), view=TrainingPanelView()
                    )
                    return message
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    pass
            message = await channel.send(
                embed=build_training_landing_embed(self.bot), view=TrainingPanelView()
            )
            await self.services.settings.upsert_panel(guild.id, "TRAINING", channel.id, message.id)
            return message

    async def publish_course_catalog(
        self, guild: discord.Guild, channel: discord.TextChannel
    ) -> discord.Message:
        async with self._catalog_lock:
            panel = await self.services.settings.get_panel(guild.id, "COURSE_CATALOG")
            message = None
            if panel and int(panel["channel_id"]) == channel.id:
                try:
                    message = await channel.fetch_message(int(panel["message_id"]))
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    message = None
            embed = await build_course_catalog_embed(self.bot, guild.id)
            if message is not None:
                await message.edit(embed=embed, view=None)
            else:
                if panel:
                    old_channel = guild.get_channel(int(panel["channel_id"]))
                    if isinstance(old_channel, discord.TextChannel):
                        try:
                            old_message = await old_channel.fetch_message(int(panel["message_id"]))
                            await old_message.edit(
                                embed=branded_embed(
                                    self.bot.config.branding,
                                    title="🎖️ Central de Cursos transferida",
                                    description=f"Consulte o índice atual em {channel.mention}.",
                                ),
                                view=None,
                            )
                        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                            pass
                message = await channel.send(embed=embed)
                await self.services.settings.upsert_panel(
                    guild.id,
                    "COURSE_CATALOG",
                    channel.id,
                    message.id,
                )
            return message

    async def publish_course_panel(
        self, guild: discord.Guild, course_id: int, channel: discord.TextChannel
    ) -> discord.Message:
        course = await self.services.training.course_by_id(guild.id, course_id)
        if not course:
            raise NotFoundError("Curso ativo não encontrado.")
        async with self._catalog_lock:
            stored = await self.services.database.fetchone(
                """
                SELECT channel_id, message_id FROM course_panel_messages
                WHERE guild_id=? AND course_id=?
                """,
                (guild.id, course_id),
            )
            message = None
            if stored and int(stored["channel_id"]) == channel.id:
                try:
                    message = await channel.fetch_message(int(stored["message_id"]))
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    message = None
            elif stored:
                old_channel = guild.get_channel(int(stored["channel_id"]))
                if isinstance(old_channel, discord.TextChannel):
                    try:
                        old_message = await old_channel.fetch_message(int(stored["message_id"]))
                        await old_message.edit(
                            embed=branded_embed(
                                self.bot.config.branding,
                                title=f"🎓 Painel de {course['name']} transferido",
                                description=f"Consulte o painel atual em {channel.mention}.",
                            ),
                            view=None,
                        )
                    except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                        pass
            embed = await build_course_panel_embed(self.bot, guild.id, course_id)
            view = CoursePanelView(
                str(course["internal_code"]),
                str(course["name"]),
                enrollment_open=str(course["enrollment_status"]) == "OPEN",
            )
            if message is not None:
                await message.edit(embed=embed, view=view)
            else:
                message = await channel.send(embed=embed, view=view)
            await self.services.database.execute(
                """
                INSERT INTO course_panel_messages(
                    guild_id, course_id, channel_id, message_id, updated_at
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(guild_id, course_id) DO UPDATE SET
                    channel_id=excluded.channel_id,
                    message_id=excluded.message_id,
                    updated_at=excluded.updated_at
                """,
                (
                    guild.id,
                    course_id,
                    channel.id,
                    message.id,
                    self.services.training.clock(),
                ),
            )
            return message

    async def publish_configured_course_panels(self, guild: discord.Guild) -> list[int]:
        published: list[int] = []
        for course in await self.services.training.catalog(guild.id):
            channel_id = course["panel_channel_id"] or course["source_channel_id"]
            channel = guild.get_channel(int(channel_id)) if channel_id else None
            if not isinstance(channel, discord.TextChannel):
                continue
            await self.publish_course_panel(guild, int(course["id"]), channel)
            published.append(int(course["id"]))
        return published

    async def publish_course_class_message(
        self,
        guild: discord.Guild,
        class_id: int,
        channel: discord.TextChannel | None = None,
    ) -> discord.Message | None:
        """Maintain the persistent operational message for one materialized class."""
        rows = await self.services.course_system.classes(guild.id, class_id=class_id, limit=1)
        row = rows[0] if rows else None
        if row is None:
            return None
        if channel is None and row["channel_id"]:
            candidate = guild.get_channel(int(row["channel_id"]))
            channel = candidate if isinstance(candidate, discord.TextChannel) else None
        if channel is None:
            configured = await self.services.database.fetchone(
                "SELECT panel_channel_id,source_channel_id FROM course_catalog WHERE guild_id=? AND id=?",
                (guild.id, row["course_id"]),
            )
            channel_id = (
                configured["panel_channel_id"] or configured["source_channel_id"]
                if configured
                else None
            )
            candidate = guild.get_channel(int(channel_id)) if channel_id else None
            channel = candidate if isinstance(candidate, discord.TextChannel) else None
        if channel is None:
            return None

        embed = await build_course_class_embed(self.bot, guild.id, int(class_id))
        status = str(row["status"])
        active = status not in {"COMPLETED", "CANCELLED"}
        enrollment_open = status in {
            "WAITING_INSTRUCTOR",
            "SCHEDULED",
            "CHANGED",
            "POSTPONED",
        }
        view = (
            CourseClassEnrollmentView(int(class_id), enrollment_open=enrollment_open)
            if active
            else None
        )
        message = None
        if row["message_id"]:
            try:
                message = await channel.fetch_message(int(row["message_id"]))
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                message = None
        if message is None:
            expected_footer = f"CHOQUE BGR  •  Turma #{int(class_id)}"
            async for candidate in channel.history(limit=50):
                if self.bot.user is None or candidate.author.id != self.bot.user.id:
                    continue
                if candidate.embeds and candidate.embeds[0].footer.text == expected_footer:
                    message = candidate
                    break
        allowed_mentions = discord.AllowedMentions(users=True, roles=False)
        if message:
            await message.edit(embed=embed, view=view, allowed_mentions=allowed_mentions)
        else:
            message = await channel.send(embed=embed, view=view, allowed_mentions=allowed_mentions)
        if int(row["channel_id"] or 0) != channel.id or int(row["message_id"] or 0) != message.id:
            await self.services.database.execute(
                "UPDATE course_classes SET channel_id=?,message_id=?,updated_at=? WHERE guild_id=? AND id=?",
                (
                    channel.id,
                    message.id,
                    self.services.course_system.clock(),
                    guild.id,
                    class_id,
                ),
            )
        return message

    async def reconcile_course_class_messages(self, guild: discord.Guild) -> list[int]:
        """Retry/recreate every active or previously published operational message."""
        try:
            rows = await self.services.course_system.classes(guild.id)
        except Exception:
            LOGGER.exception(
                "Falha ao buscar turmas para reconciliar mensagens operacionais na guild %s",
                guild.id,
            )
            return []
        targets = [
            row
            for row in rows
            if str(row["status"]) not in {"COMPLETED", "CANCELLED"} or row["message_id"]
        ]
        reconciled: list[int] = []
        for row in targets:
            try:
                message = await self.publish_course_class_message(guild, int(row["id"]))
            except Exception:
                LOGGER.exception(
                    "Falha ao reconciliar a mensagem operacional da turma %s na guild %s",
                    row["id"],
                    guild.id,
                )
                continue
            if message is not None:
                reconciled.append(int(row["id"]))
        return reconciled

    @staticmethod
    def _week_window(now_ms: int) -> tuple[int, int]:
        current = datetime.fromtimestamp(now_ms / 1000, tz=ZoneInfo("UTC"))
        start = current.replace(hour=0, minute=0, second=0, microsecond=0)
        start = start - timedelta(days=start.weekday())
        return int(start.timestamp() * 1000), int((start.timestamp() + 7 * 86400) * 1000)

    async def _configured_surface(
        self, guild: discord.Guild, setting_key: str, name_prefixes: tuple[str, ...]
    ) -> discord.TextChannel | None:
        configured = await self.services.settings.get(guild.id, setting_key)
        channel = guild.get_channel(int(configured)) if configured else None
        if isinstance(channel, discord.TextChannel):
            return channel
        channel = next(
            (
                item
                for item in guild.text_channels
                if any(item.name.startswith(prefix) for prefix in name_prefixes)
            ),
            None,
        )
        if channel:
            actor_id = self.bot.user.id if self.bot.user else None
            await self.services.settings.set(guild.id, setting_key, channel.id, actor_id)
        return channel

    @staticmethod
    def _row_value(row: object, key: str, default: object = None) -> object:
        """Read sqlite rows and test doubles without coupling the panel to one type."""
        try:
            return row[key]  # type: ignore[index]
        except (KeyError, IndexError, TypeError):
            return default

    @classmethod
    def _course_surface_field(cls, row: object, *, label: str) -> dict[str, object]:
        role_id = cls._row_value(row, "course_role_id")
        role_name = cls._row_value(row, "course_role_name") or "Cargo do curso não configurado"
        primary_id = cls._row_value(row, "primary_instructor_discord_id")
        primary_name = cls._row_value(row, "primary_instructor_name") or "Não definido"
        auxiliary_id = cls._row_value(row, "auxiliary_instructor_discord_id")
        auxiliary_name = cls._row_value(row, "auxiliary_instructor_name") or "Não definido"
        status = {
            "SCHEDULED": "🟢 AGENDADO",
            "CHANGED": "🟡 HORÁRIO ALTERADO",
            "POSTPONED": "🟡 ADIADO",
            "WAITING_INSTRUCTOR": "🟠 AGUARDANDO INSTRUTOR",
            "IN_PROGRESS": "🔵 EM ANDAMENTO",
            "COMPLETED": "✅ CONCLUÍDO",
            "CANCELLED": "🔴 CANCELADO",
        }.get(str(cls._row_value(row, "status", "SCHEDULED")), "⚪ STATUS INDEFINIDO")
        role = f"<@&{int(role_id)}>" if role_id and int(role_id) > 0 else f"`{role_name}`"
        primary = f"<@{int(primary_id)}>" if primary_id else f"`{primary_name}`"
        auxiliary_ids = str(cls._row_value(row, "auxiliary_instructor_discord_ids", "") or "")
        auxiliary_mentions = [
            f"<@{int(item)}>" for item in auxiliary_ids.split(",") if item.strip().isdigit()
        ]
        if not auxiliary_mentions and auxiliary_id:
            auxiliary_mentions = [f"<@{int(auxiliary_id)}>"]
        auxiliary = ", ".join(auxiliary_mentions) if auxiliary_mentions else f"`{auxiliary_name}`"
        return {
            "name": f"🎓 {cls._row_value(row, 'course_name', 'Curso')}  ·  {label}",
            "value": (
                f"**Cargo:** {role}\n"
                f"**Instrutor:** {primary}\n"
                f"**Auxiliar(es):** {auxiliary}\n"
                f"{status}"
            ),
            "inline": False,
        }

    async def publish_weekly_course_schedule(
        self, guild: discord.Guild, channel: discord.TextChannel
    ) -> discord.Message:
        """Maintain one public weekly schedule message, recovering deleted messages."""
        start, end = self._week_window(self.services.course_system.clock())
        await self.services.course_system.generate_classes(
            guild.id, 0, starts_at=start, ends_at=end
        )
        rows = await self.services.course_system.classes(guild.id, starts_at=start, ends_at=end)
        rows = [row for row in rows if str(row["status"]) not in {"COMPLETED", "CANCELLED"}]
        fields: list[dict[str, object]] = []
        last_day = None
        for row in rows:
            scheduled_at = int(row["scheduled_at"])
            day = (
                datetime.fromtimestamp(scheduled_at / 1000, tz=ZoneInfo("UTC"))
                .strftime("%A")
                .upper()
            )
            if day != last_day:
                fields.append({"name": f"━━ {day} ━━", "value": "‎", "inline": False})
                last_day = day
            fields.append(
                self._course_surface_field(
                    row,
                    label=f"<t:{scheduled_at // 1000}:f>",
                )
            )
        if not fields:
            # Keep the weekly post useful even when no class instance was
            # generated for the current window: list every active course
            # instead of publishing an apparently empty schedule.
            courses = await self.services.course_system.courses(guild.id, active_only=True)
            if courses:
                for course in courses[:25]:
                    course_name = self._row_value(course, "name", "Curso")
                    role_id = self._row_value(course, "course_role_id")
                    role_name = (
                        self._row_value(course, "course_role_name")
                        or "Cargo do curso não configurado"
                    )
                    role = (
                        f"<@&{int(role_id)}>" if role_id and int(role_id) > 0 else f"`{role_name}`"
                    )
                    instructors = await self.services.course_system.habilitated_instructors(
                        guild.id, int(self._row_value(course, "id", 0) or 0)
                    )
                    responsible = instructors[0] if instructors else None
                    auxiliary = instructors[1] if len(instructors) > 1 else None
                    responsible_value = (
                        f"<@{int(responsible['discord_id'])}>"
                        if responsible and responsible["discord_id"]
                        else "`Não definido`"
                    )
                    auxiliary_value = (
                        f"<@{int(auxiliary['discord_id'])}>"
                        if auxiliary and auxiliary["discord_id"]
                        else "`Não definido`"
                    )
                    fields.append(
                        {
                            "name": f"🎓 {course_name}",
                            "value": (
                                f"**Cargo:** {role}\n"
                                f"**Responsável:** {responsible_value}\n"
                                f"**Auxiliar:** {auxiliary_value}\n"
                                "**Data:** `Não agendada`\n"
                                "**Hora:** `Não definida`\n"
                                "🟡 Nenhuma turma agendada nesta semana."
                            ),
                            "inline": False,
                        }
                    )
            else:
                fields.append(
                    {
                        "name": "📭 Nenhuma turma",
                        "value": "A grade desta semana ainda não foi gerada.",
                        "inline": False,
                    }
                )
        stored = await self.services.database.fetchone(
            "SELECT schedule_channel_id,schedule_message_id FROM course_panel_sync WHERE guild_id=?",
            (guild.id,),
        )
        message = None
        if stored and stored["schedule_channel_id"] == channel.id and stored["schedule_message_id"]:
            try:
                message = await channel.fetch_message(int(stored["schedule_message_id"]))
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                message = None
        embed = branded_embed(
            self.bot.config.branding,
            title="📅  CRONOGRAMA SEMANAL  •  CHOQUE BGR",
            description=(
                f"**<t:{start // 1000}:d> → <t:{(end - 1) // 1000}:d>**\n\n"
                "Acompanhe a grade da semana. As menções apontam para o cargo, instrutor e auxiliar responsáveis."
            ),
            color=0xC0392B,
        )
        for field in fields[:25]:
            embed.add_field(**field)
        embed.set_footer(text="CHOQUE BGR  •  Cursos  •  Confirmações pendentes")
        if message:
            await message.edit(
                embed=embed,
                view=None,
                allowed_mentions=discord.AllowedMentions(users=True, roles=True),
            )
        else:
            message = await channel.send(
                embed=embed,
                allowed_mentions=discord.AllowedMentions(users=True, roles=True),
            )
        await self.services.database.execute(
            "INSERT INTO course_panel_sync(guild_id,schedule_channel_id,schedule_message_id,last_schedule_sync_at,schedule_status) VALUES(?,?,?,?,?) ON CONFLICT(guild_id) DO UPDATE SET schedule_channel_id=excluded.schedule_channel_id,schedule_message_id=excluded.schedule_message_id,last_schedule_sync_at=excluded.last_schedule_sync_at,schedule_status='SYNCED'",
            (guild.id, channel.id, message.id, self.services.course_system.clock(), "SYNCED"),
        )
        return message

    async def publish_instructor_course_panel(
        self, guild: discord.Guild, channel: discord.TextChannel
    ) -> discord.Message:
        start, end = self._week_window(self.services.course_system.clock())
        rows = await self.services.course_system.classes(guild.id, starts_at=start, ends_at=end)
        rows = [row for row in rows if str(row["status"]) not in {"COMPLETED", "CANCELLED"}]
        fields: list[dict[str, object]] = [
            {
                "name": "📌 Grade operacional",
                "value": "As menções abaixo direcionam diretamente aos responsáveis e cargos de cada curso.",
                "inline": False,
            }
        ]
        for row in rows:
            roster = await self.services.course_system.class_roster(guild.id, int(row["id"]))
            field = self._course_surface_field(
                row,
                label=f"<t:{int(row['scheduled_at']) // 1000}:f>",
            )
            candidates = [
                f"• {candidate['mta_nick'] or candidate['discord_nick'] or candidate['discord_id']} — {candidate['enrollment_status']}"
                for candidate in roster[:20]
            ]
            field["value"] = f"{field['value']}\n**Candidatos:** {len(roster)}/{row['capacity']}"
            if candidates:
                field["value"] += "\n" + "\n".join(candidates)
            if len(fields) > 1:
                fields.append(
                    {
                        "name": "━━━━━━━━━━━━━━━━━━━━━━━━",
                        "value": "‎",
                        "inline": False,
                    }
                )
            fields.append(field)
        stored = await self.services.database.fetchone(
            "SELECT instructor_channel_id,instructor_message_id FROM course_panel_sync WHERE guild_id=?",
            (guild.id,),
        )
        message = None
        if (
            stored
            and stored["instructor_channel_id"] == channel.id
            and stored["instructor_message_id"]
        ):
            try:
                message = await channel.fetch_message(int(stored["instructor_message_id"]))
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                message = None
        embed = branded_embed(
            self.bot.config.branding,
            title="🧑‍🏫  CENTRAL DO INSTRUTOR",
            description=(
                f"**GESTÃO DE CURSOS**\n"
                f"Semana <t:{start // 1000}:d> → <t:{(end - 1) // 1000}:d>\n\n"
                "Use os controles abaixo para gerenciar turmas. As ações são privadas."
            ),
            color=0x2471A3,
        )
        for field in fields[:25]:
            embed.add_field(**field)
        embed.set_footer(text="CHOQUE BGR  •  Painel operacional de instrutores")
        if message:
            await message.edit(
                embed=embed,
                view=CourseInstructorCentralView(),
                allowed_mentions=discord.AllowedMentions(users=True, roles=True),
            )
        else:
            message = await channel.send(
                embed=embed,
                view=CourseInstructorCentralView(),
                allowed_mentions=discord.AllowedMentions(users=True, roles=True),
            )
        await self.services.database.execute(
            "INSERT INTO course_panel_sync(guild_id,instructor_channel_id,instructor_message_id,last_instructor_sync_at,instructor_status) VALUES(?,?,?,?,?) ON CONFLICT(guild_id) DO UPDATE SET instructor_channel_id=excluded.instructor_channel_id,instructor_message_id=excluded.instructor_message_id,last_instructor_sync_at=excluded.last_instructor_sync_at,instructor_status='SYNCED'",
            (guild.id, channel.id, message.id, self.services.course_system.clock(), "SYNCED"),
        )
        return message

    async def publish_instructor_roster_panel(
        self, guild: discord.Guild, channel: discord.TextChannel | None = None
    ) -> discord.Message | None:
        """Maintain the single military-style active instructor roster message."""
        configured = await self.services.settings.get(
            guild.id, "course_instructor_roster_channel_id", 1541938769660350484
        )
        if channel is None:
            channel = guild.get_channel(int(configured)) if configured else None
        if not isinstance(channel, discord.TextChannel):
            return None
        rows = await self.services.database.fetchall(
            """SELECT i.*, GROUP_CONCAT(c.name, ' • ') AS course_names
               FROM course_instructor_profiles i
               LEFT JOIN course_instructor_habilitations h ON h.instructor_id=i.id AND h.active=1
               LEFT JOIN course_catalog c ON c.id=h.course_id AND c.active=1
               WHERE i.guild_id=? AND i.active=1 AND i.discord_id<>395061579101503491
               GROUP BY i.id ORDER BY i.display_name""",
            (guild.id,),
        )

        def render(row: object) -> str:
            discord_id = int(row["discord_id"])
            reserve = "  •  RESERVA 12/36" if row["reserve_mode"] else ""
            courses = str(row["course_names"] or "Cursos ainda não definidos")
            return f"<@{discord_id}>{reserve}\n└ {courses}"

        primary = [render(row) for row in rows if row["can_primary"]]
        auxiliary = [render(row) for row in rows if row["can_auxiliary"]]
        embed = branded_embed(
            self.bot.config.branding,
            title="🛡️  QUADRO DE INSTRUTORES  •  CHOQUE BGR",
            description=(
                "**CENTRAL DE FORMAÇÃO // EFETIVO ATIVO**\n"
                "Equipe habilitada para conduzir cursos e apoiar as instruções.\n\n"
                "Cargo operacional: <@&1541938739146920028>\n"
                "GRAER permanece como subunidade e não aparece como curso."
            ),
            color=0x1F3A5F,
        )
        embed.add_field(
            name="━━ INSTRUTORES PRINCIPAIS ━━",
            value="\n\n".join(primary) or "Nenhum instrutor principal ativo.",
            inline=False,
        )
        embed.add_field(
            name="━━ AUXILIARES DE CURSOS ━━",
            value="\n\n".join(auxiliary) or "Nenhum auxiliar ativo.",
            inline=False,
        )
        embed.add_field(
            name="📋 OPERAÇÃO",
            value="Novos cadastros e desligamentos são refletidos automaticamente nesta mensagem.",
            inline=False,
        )
        embed.set_footer(text="CHOQUE BGR  •  Quadro de efetivo  •  Atualização automática")
        message = None
        stored_id = await self.services.settings.get(
            guild.id, "course_instructor_roster_message_id"
        )
        if stored_id:
            try:
                message = await channel.fetch_message(int(stored_id))
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                message = None
        if message is None:
            async for candidate in channel.history(limit=30):
                if self.bot.user is None or candidate.author.id != self.bot.user.id:
                    continue
                if candidate.embeds and candidate.embeds[0].title == embed.title:
                    message = candidate
                    break
        allowed_mentions = discord.AllowedMentions(users=True, roles=True)
        if message:
            await message.edit(embed=embed, view=None, allowed_mentions=allowed_mentions)
        else:
            message = await channel.send(embed=embed, allowed_mentions=allowed_mentions)
        await self.services.settings.set(
            guild.id,
            "course_instructor_roster_channel_id",
            channel.id,
            self.bot.user.id if self.bot.user else None,
        )
        await self.services.settings.set(
            guild.id,
            "course_instructor_roster_message_id",
            message.id,
            self.bot.user.id if self.bot.user else None,
        )
        return message

    async def reconcile_instructor_roster(self, guild: discord.Guild) -> bool:
        """Retry the durable roster projection without stopping the scheduler."""
        try:
            return await self.publish_instructor_roster_panel(guild) is not None
        except Exception:
            LOGGER.exception(
                "Falha ao reconciliar o quadro de instrutores da guild %s; nova tentativa no próximo ciclo",
                guild.id,
            )
            return False

    async def publish_event(self, guild: discord.Guild, training_id: int) -> discord.Message:
        channel_id = await self.services.settings.get(guild.id, "training_panel_channel_id")
        channel = guild.get_channel(int(channel_id)) if channel_id else None
        if not isinstance(channel, discord.TextChannel):
            raise ValidationError("Configure o canal de treinamentos antes de publicar.")
        event = await self.services.training.get_training(guild.id, training_id)
        if not event:
            raise NotFoundError("Treinamento não encontrado.")
        view = TrainingEventView(training_id)
        message = None
        if event["channel_id"] and event["message_id"]:
            old_channel = guild.get_channel(int(event["channel_id"]))
            if isinstance(old_channel, discord.TextChannel):
                try:
                    message = await old_channel.fetch_message(int(event["message_id"]))
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    message = None
        if message:
            await message.edit(
                embed=await build_event_embed(self.bot, guild.id, training_id), view=view
            )
        else:
            message = await channel.send(
                embed=await build_event_embed(self.bot, guild.id, training_id), view=view
            )
            await self.services.training.attach_message(
                guild.id, training_id, channel.id, message.id
            )
        return message

    async def refresh_event_message(self, guild: discord.Guild, training_id: int) -> None:
        event = await self.services.training.get_training(guild.id, training_id)
        if not event or not event["channel_id"] or not event["message_id"]:
            return
        channel = guild.get_channel(int(event["channel_id"]))
        if not isinstance(channel, discord.TextChannel):
            return
        try:
            message = await channel.fetch_message(int(event["message_id"]))
            active = event["status"] in {"OPEN", "CLOSED"}
            await message.edit(
                embed=await build_event_embed(self.bot, guild.id, training_id),
                view=TrainingEventView(training_id) if active else None,
            )
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            return

    async def lock_course_call(self, guild: discord.Guild, class_id: int) -> None:
        """Apply persisted course whitelist to Discord voice permissions."""
        row = await self.services.database.fetchone(
            "SELECT voice_channel_id FROM course_classes WHERE guild_id=? AND id=?",
            (guild.id, class_id),
        )
        if not row or not row["voice_channel_id"]:
            raise ValidationError("Configure uma call para esta turma antes de iniciar.")
        channel = guild.get_channel(int(row["voice_channel_id"]))
        if not isinstance(channel, discord.VoiceChannel):
            raise ValidationError("Call da turma não encontrada.")
        allowed = await self.services.course_system.authorized_call_members(guild.id, class_id)
        await channel.set_permissions(
            guild.default_role, connect=False, reason=f"Turma #{class_id} iniciada"
        )
        for item in allowed:
            member = guild.get_member(int(item["discord_id"]))
            if member is not None:
                await channel.set_permissions(
                    member, connect=True, reason=f"Turma #{class_id}: {item['access_type']}"
                )

    async def unlock_course_call(self, guild: discord.Guild, class_id: int) -> None:
        row = await self.services.database.fetchone(
            "SELECT voice_channel_id FROM course_classes WHERE guild_id=? AND id=?",
            (guild.id, class_id),
        )
        if not row or not row["voice_channel_id"]:
            return
        channel = guild.get_channel(int(row["voice_channel_id"]))
        if isinstance(channel, discord.VoiceChannel):
            await channel.set_permissions(
                guild.default_role, connect=None, reason=f"Turma #{class_id} encerrada"
            )

    async def dispatch_course_notifications(self, guild: discord.Guild) -> None:
        for row in await self.services.course_system.pending_notifications(guild.id):
            member = guild.get_member(int(row["discord_id"]))
            delivered = False
            if member is not None:
                try:
                    payload = json.loads(str(row["payload_json"]))
                    if row["notification_type"] == "RECONFIRMATION_REQUIRED":
                        text = f"Sua turma foi reagendada. Confirme participação novamente. Nova data: <t:{int(payload.get('scheduled_at', 0)) // 1000}:f>."
                    elif row["notification_type"] == "WAITLIST_PROMOTED":
                        text = "Uma vaga foi liberada e você saiu da fila de espera. Sua inscrição está confirmada na turma."
                    else:
                        text = f"Sua turma foi cancelada. Motivo: {payload.get('reason', 'não informado')}."
                    await member.send(text)
                    delivered = True
                except (discord.Forbidden, discord.HTTPException):
                    delivered = False
            await self.services.course_system.mark_notification(int(row["id"]), sent=delivered)

    async def ensure_course_roles(self, guild: discord.Guild) -> dict[str, int]:
        """Create/reconcile completion and staff roles for active courses."""
        courses = await self.services.course_system.instruction_courses(guild.id)
        summary = {
            "courses": len(courses),
            "completion_created": 0,
            "staff_created": 0,
            "staff_renamed": 0,
        }
        for course in courses:
            completion_name = str(course["course_role_name"] or f"🎓 Curso • {course['name']}")
            completion = discord.utils.get(guild.roles, name=completion_name)
            if completion is None:
                completion = await guild.create_role(
                    name=completion_name,
                    permissions=discord.Permissions.none(),
                    mentionable=True,
                    reason="Provisionamento dos cargos de conclusão de cursos",
                )
                summary["completion_created"] += 1
            if int(course["course_role_id"] or 0) != completion.id:
                await self.services.database.execute(
                    "UPDATE course_catalog SET course_role_id=?,course_role_name=?,updated_at=? WHERE guild_id=? AND id=?",
                    (
                        completion.id,
                        completion.name,
                        self.services.course_system.clock(),
                        guild.id,
                        course["id"],
                    ),
                )
            for staff_type in ("INSTRUCTOR", "AUXILIARY"):
                role_name = course_staff_role_name(staff_type, str(course["name"]))
                stored = await self.services.database.fetchone(
                    "SELECT role_id FROM course_staff_roles WHERE guild_id=? AND course_id=? AND staff_type=? AND active=1",
                    (guild.id, course["id"], staff_type),
                )
                role = guild.get_role(int(stored["role_id"])) if stored else None
                if role is None:
                    role = discord.utils.get(guild.roles, name=role_name)
                if role is None:
                    role = await guild.create_role(
                        name=role_name,
                        permissions=discord.Permissions.none(),
                        mentionable=True,
                        reason="Provisionamento dos cargos de equipe por curso",
                    )
                    summary["staff_created"] += 1
                elif role.name != role_name:
                    await role.edit(
                        name=role_name, reason="Padronização dos cargos de equipe por curso"
                    )
                    summary["staff_renamed"] += 1
                await self.services.course_system.upsert_course_staff_role(
                    guild.id, int(course["id"]), staff_type, role.id, role.name
                )
        return summary

    async def sync_course_staff_roles(self, guild: discord.Guild, member: discord.Member) -> str:
        """Apply exactly the selected per-course roles and remove stale ones."""
        if member.id == 395061579101503491:
            managed = await self.services.database.fetchall(
                "SELECT role_id FROM course_staff_roles WHERE guild_id=? AND active=1", (guild.id,)
            )
            stale = [
                role
                for role in member.roles
                if any(int(row["role_id"]) == role.id for row in managed)
            ]
            if stale:
                await member.remove_roles(*stale, reason="Membro bloqueado para equipe de cursos")
            return "Nenhum cargo de equipe foi aplicado a este membro bloqueado."
        profile = await self.services.database.fetchone(
            "SELECT id,can_primary,can_auxiliary FROM course_instructor_profiles WHERE guild_id=? AND discord_id=? AND active=1",
            (guild.id, member.id),
        )
        selected = (
            await self.services.database.fetchall(
                "SELECT h.course_id FROM course_instructor_habilitations h WHERE h.instructor_id=? AND h.active=1",
                (profile["id"],),
            )
            if profile
            else []
        )
        selected_ids = {int(row["course_id"]) for row in selected}
        managed = await self.services.database.fetchall(
            "SELECT * FROM course_staff_roles WHERE guild_id=? AND active=1", (guild.id,)
        )
        desired: set[int] = set()
        for row in managed:
            if int(row["course_id"]) not in selected_ids:
                continue
            if row["staff_type"] == "INSTRUCTOR" and profile and profile["can_primary"]:
                desired.add(int(row["role_id"]))
            if row["staff_type"] == "AUXILIARY" and profile and profile["can_auxiliary"]:
                desired.add(int(row["role_id"]))
        managed_ids = {int(row["role_id"]) for row in managed}
        remove = [
            role for role in member.roles if role.id in managed_ids and role.id not in desired
        ]
        add = [role for role in guild.roles if role.id in desired and role not in member.roles]
        if remove:
            await member.remove_roles(*remove, reason="Sincronização de seleção de cursos")
        if add:
            await member.add_roles(*add, reason="Sincronização de seleção de cursos")
        return f"Cargos específicos sincronizados: {len(add)} adicionados, {len(remove)} removidos."

    async def refresh_course_surfaces(self, guild: discord.Guild) -> None:
        """Refresh both fixed course messages after any operational change."""
        schedule = await self._configured_surface(
            guild, "course_schedule_channel_id", ("📅・", "cronograma-cursos")
        )
        if schedule:
            await self.publish_weekly_course_schedule(guild, schedule)
        instructor = await self._configured_surface(
            guild, "course_instructor_channel_id", ("🧑‍🏫・ᴘᴀɪɴᴇʟ", "painel-instrutores")
        )
        if instructor:
            await self.publish_instructor_course_panel(guild, instructor)
        await self.reconcile_course_class_messages(guild)
        await self.publish_instructor_roster_panel(guild)
        await self.dispatch_course_notifications(guild)

    async def restore_active_course_calls(self, guild: discord.Guild) -> None:
        """Re-apply persisted voice whitelists after a bot restart."""
        rows = await self.services.database.fetchall(
            "SELECT id FROM course_classes WHERE guild_id=? AND status='IN_PROGRESS'",
            (guild.id,),
        )
        for row in rows:
            try:
                await self.lock_course_call(guild, int(row["id"]))
            except (discord.DiscordException, ValidationError):
                continue

    @commands.Cog.listener()
    async def on_voice_state_update(
        self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState
    ) -> None:
        if self.bot.check_mode or member.bot:
            return
        if before.channel and before.channel.id != (after.channel.id if after.channel else None):
            active = await self.services.course_system.active_class_for_voice(
                member.guild.id, before.channel.id
            )
            if active:
                try:
                    await self.services.course_system.record_attendance_event(
                        member.guild.id, int(active["id"]), member.id, "LEAVE"
                    )
                except Exception:
                    pass
        if after.channel and after.channel.id != (before.channel.id if before.channel else None):
            active = await self.services.course_system.active_class_for_voice(
                member.guild.id, after.channel.id
            )
            if not active:
                return
            allowed = await self.services.course_system.authorized_call_members(
                member.guild.id, int(active["id"])
            )
            if member.id not in {int(item["discord_id"]) for item in allowed}:
                try:
                    await member.move_to(
                        None, reason=f"Entrada não autorizada na turma #{active['id']}"
                    )
                except discord.DiscordException:
                    pass
                return
            try:
                await self.services.course_system.record_attendance_event(
                    member.guild.id, int(active["id"]), member.id, "RECONNECT"
                )
            except Exception:
                pass

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        if self.bot.check_mode:
            return
        if {role.id for role in before.roles} != {role.id for role in after.roles}:
            try:
                if not await source_cutover_is_read_only(self.services.database, after.guild.id):
                    await self.sync_role_based_staff(after.guild, member=after)
                    await self.sync_course_staff_roles(after.guild, after)
            except discord.DiscordException:
                pass
        if before.premium_since == after.premium_since:
            return
        decision = await self.services.course_system.booster_decision(
            after.guild.id, after.id, 1 if after.premium_since else 0
        )
        role_id = decision.get("booster_role_id")
        role = after.guild.get_role(int(role_id)) if role_id else None
        if role is None:
            return
        try:
            if decision["grant_role"] and role not in after.roles:
                await after.add_roles(role, reason="Booster CHOQUE ativo")
            elif not decision["grant_role"] and role in after.roles:
                await after.remove_roles(role, reason="Booster CHOQUE removido")
        except discord.DiscordException:
            return

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        if self.bot.check_mode:
            return
        try:
            if await source_cutover_is_read_only(self.services.database, member.guild.id):
                return
            profile = await self.services.database.fetchone(
                "SELECT id FROM course_instructor_profiles WHERE guild_id=? AND discord_id=? AND active=1",
                (member.guild.id, member.id),
            )
            if not profile:
                return
            await self.services.course_system.deactivate_instructor(
                member.guild.id,
                int(profile["id"]),
                self.bot.user.id if self.bot.user else 0,
                reason="Saída automática do servidor Discord",
            )
        except Exception:
            LOGGER.exception("Falha ao remover instrutor ausente da guild %s", member.guild.id)
            return
        try:
            await self.refresh_course_surfaces(member.guild)
        except Exception:
            # The transactional change already marked the persistent surfaces
            # dirty; the refresh loop can retry after a transient Discord/API
            # failure without reactivating the instructor.
            LOGGER.exception(
                "Instrutor %s removido, mas as superfícies da guild %s aguardam atualização",
                member.id,
                member.guild.id,
            )

    async def reconcile_departed_instructors(
        self, guild: discord.Guild
    ) -> list[dict[str, object]]:
        """Remove stale staff only after Discord supplied a complete member cache."""
        member_count = guild.member_count
        complete = bool(guild.chunked) and (
            member_count is None or len(guild.members) >= int(member_count)
        )
        if not complete:
            try:
                await asyncio.wait_for(
                    guild.chunk(cache=True), timeout=COURSE_MEMBER_CHUNK_TIMEOUT_SECONDS
                )
            except (TimeoutError, discord.DiscordException):
                LOGGER.exception(
                    "Não foi possível completar a lista de membros da guild %s",
                    guild.id,
                )
                return []
            member_count = guild.member_count
            complete = bool(guild.chunked) and (
                member_count is None or len(guild.members) >= int(member_count)
            )
        if not complete:
            LOGGER.warning(
                "Reconciliação de instrutores ignorada por cache incompleto na guild %s",
                guild.id,
            )
            return []
        return await self.services.course_system.deactivate_departed_instructors(
            guild.id,
            {int(member.id) for member in guild.members},
            self.bot.user.id if self.bot.user else 0,
            reason="Membro ausente da lista completa do servidor Discord",
        )

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        if self.bot.check_mode:
            return
        for guild in self.bot.guilds:
            if await source_cutover_is_read_only(self.services.database, guild.id):
                # O arquivamento preserva todos os registros e mensagens da
                # origem. Evite apenas restaurar/republicar os painéis legados.
                continue
            try:
                await self.sync_role_based_staff(guild)
                await self.reconcile_departed_instructors(guild)
                # The bot can be connected to more than the configured source
                # guild (the active course server is the DC2 target). Reconcile
                # the canonical catalog for each writable guild before role
                # provisioning; otherwise a fresh target would keep the
                # historical catalog and never receive the new role mapping.
                await self.services.course_system.ensure_defaults(
                    guild.id, self.bot.user.id if self.bot.user else None
                )
                await self.ensure_course_roles(guild)
                profiles = await self.services.course_system.instructors(guild.id, active_only=True)
                for profile in profiles:
                    member = guild.get_member(int(profile["discord_id"]))
                    if member is not None:
                        await self.sync_course_staff_roles(guild, member)
                await self.dispatch_course_selection_notice(guild)
            except discord.DiscordException:
                pass
            if await self.services.database.fetchone(
                "SELECT 1 FROM course_catalog WHERE guild_id=? AND active=1 LIMIT 1",
                (guild.id,),
            ):
                try:
                    await self._course_fallback_channel(guild)
                except discord.DiscordException:
                    pass
            channel_id = await self.services.settings.get(guild.id, "training_panel_channel_id")
            layout = await self.services.settings.get(guild.id, "discord_layout_registry_v2", {})
            central_id = (
                layout.get("channels", {}).get("member.central")
                if isinstance(layout, dict)
                else None
            )
            if channel_id and central_id and int(channel_id) == int(central_id):
                continue
            channel = guild.get_channel(int(channel_id)) if channel_id else None
            if isinstance(channel, discord.TextChannel):
                try:
                    await self.publish_or_refresh(guild, channel)
                except discord.DiscordException:
                    pass
            catalog_channel_id = await self.services.settings.get(
                guild.id, "course_catalog_channel_id"
            )
            catalog_channel = (
                guild.get_channel(int(catalog_channel_id)) if catalog_channel_id else None
            )
            if isinstance(catalog_channel, discord.TextChannel):
                try:
                    await self.publish_course_catalog(guild, catalog_channel)
                except discord.DiscordException:
                    pass
            schedule_channel = await self._configured_surface(
                guild, "course_schedule_channel_id", ("📅・", "cronograma-cursos")
            )
            if schedule_channel:
                try:
                    await self.publish_weekly_course_schedule(guild, schedule_channel)
                except discord.DiscordException:
                    pass
            instructor_channel = await self._configured_surface(
                guild, "course_instructor_channel_id", ("🧑‍🏫・ᴘᴀɪɴᴇʟ", "painel-instrutores")
            )
            if instructor_channel:
                try:
                    await self.publish_instructor_course_panel(guild, instructor_channel)
                except discord.DiscordException:
                    pass
            try:
                await self.publish_configured_course_panels(guild)
            except discord.DiscordException:
                pass
            await self.reconcile_course_class_messages(guild)
            await self.reconcile_instructor_roster(guild)
            try:
                await self.restore_active_course_calls(guild)
            except discord.DiscordException:
                pass
            try:
                await self.dispatch_course_notifications(guild)
            except discord.DiscordException:
                pass
            for event in await self.services.training.active_trainings(guild.id):
                if event["message_id"]:
                    await self.refresh_event_message(guild, int(event["id"]))
                elif isinstance(channel, discord.TextChannel):
                    await self.publish_event(guild, int(event["id"]))


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(TrainingCommands(bot))


if TYPE_CHECKING:
    from choque.bot import ChoqueBot
