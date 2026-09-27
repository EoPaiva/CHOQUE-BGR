from __future__ import annotations

import asyncio
import json
import logging
import os
from collections.abc import Awaitable, Callable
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
# The first weekly-layout cut can encounter many historical cards. One remote
# deletion per cycle keeps startup below Discord/provider burst thresholds;
# the durable message ids make the cleanup converge across later cycles.
COURSE_WEEKLY_CLEANUP_BATCH_SIZE = 1
COURSE_WEEKLY_PUBLISH_BATCH_SIZE = 1
COURSE_ORPHAN_CLEANUP_CHANNEL_ID = 1543694594443714610
COURSE_SCHEDULED_STATUSES = frozenset(
    {"SCHEDULED", "CHANGED", "POSTPONED", "WAITING_INSTRUCTOR"}
)
LOGGER = logging.getLogger(__name__)


def _course_diagnostic_checkpoint(stage: str, guild_id: int) -> None:
    """Optional, non-sensitive markers for isolating provider-side termination."""
    if os.getenv("CHOQUE_COURSE_DIAGNOSTICS") != "1":
        return
    try:
        import resource  # Linux runtime; unavailable on Windows test hosts.

        peak_rss_kib = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    except (ImportError, OSError):
        peak_rss_kib = -1
    LOGGER.warning(
        "course_diagnostic stage=%s guild_id=%s peak_rss_kib=%s",
        stage, guild_id, peak_rss_kib,
    )


def get_bot(interaction: discord.Interaction) -> ChoqueBot:
    return cast("ChoqueBot", interaction.client)


async def defer_component(interaction: discord.Interaction) -> None:
    """Acknowledge a component while remaining compatible with test doubles."""
    response = getattr(interaction, "response", None)
    is_done = getattr(response, "is_done", None)
    if callable(is_done) and is_done():
        return
    defer = getattr(response, "defer", None)
    if defer is not None:
        await defer(ephemeral=True, thinking=True)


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


async def affected_course_class_ids(
    database, guild_id: int, instructor_id: int, now_ms: int
) -> tuple[int, ...]:
    """Snapshot future classes before deactivation clears staff assignments."""
    rows = await database.fetchall(
        """SELECT c.id FROM course_classes c
           WHERE c.guild_id=? AND (c.scheduled_at>=? OR c.status='IN_PROGRESS')
             AND c.status NOT IN ('COMPLETED','CANCELLED')
             AND (c.primary_instructor_id=? OR c.auxiliary_instructor_id=?
                  OR EXISTS (SELECT 1 FROM course_class_auxiliaries a
                             WHERE a.class_id=c.id AND a.instructor_id=?))
           ORDER BY c.id""",
        (guild_id, now_ms, instructor_id, instructor_id, instructor_id),
    )
    return tuple(int(row["id"]) for row in rows)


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


class CourseSurfaceRefreshQueue:
    """Coalesce Discord projections without keeping an interaction pending."""

    def __init__(
        self,
        refresh: Callable[..., Awaitable[None]],
        *,
        retry_delay_seconds: float = 2.0,
    ) -> None:
        self._refresh = refresh
        self._retry_delay_seconds = retry_delay_seconds
        self._pending: dict[int, tuple[discord.Guild, set[int]]] = {}
        self._tasks: dict[int, asyncio.Task[None]] = {}
        self._closed = False

    def schedule(self, guild: discord.Guild, *, class_id: int | None = None) -> None:
        if self._closed:
            return
        previous = self._pending.get(guild.id)
        if previous is None:
            classes = set() if class_id is None else {int(class_id)}
        elif class_id is None:
            classes = previous[1]
        else:
            classes = previous[1] | {int(class_id)}
        self._pending[guild.id] = (guild, classes)
        if guild.id not in self._tasks:
            self._tasks[guild.id] = asyncio.create_task(self._run(guild.id))

    async def _run(self, guild_id: int) -> None:
        attempts = 0
        try:
            await asyncio.sleep(0)
            while guild_id in self._pending:
                guild, classes = self._pending.pop(guild_id)
                try:
                    await self._refresh(
                        guild,
                        class_ids=tuple(sorted(classes)),
                    )
                except asyncio.CancelledError:
                    raise
                except discord.HTTPException as exc:
                    if (exc.status == 429 or exc.status >= 500) and attempts < 2:
                        attempts += 1
                        newer = self._pending.pop(guild_id, None)
                        if newer is not None:
                            classes |= newer[1]
                        self._pending[guild_id] = (guild, classes)
                        await asyncio.sleep(self._retry_delay_seconds * (2 ** (attempts - 1)))
                        continue
                    LOGGER.exception(
                        "Falha permanente ao atualizar cursos na guild %s (HTTP %s)",
                        guild_id,
                        exc.status,
                    )
                except Exception:
                    LOGGER.exception(
                        "Falha ao atualizar superfícies de cursos na guild %s", guild_id
                    )
                else:
                    attempts = 0
                await asyncio.sleep(0)
        finally:
            self._tasks.pop(guild_id, None)
            if not self._closed and guild_id in self._pending:
                self._tasks[guild_id] = asyncio.create_task(self._run(guild_id))

    async def close(self) -> None:
        self._closed = True
        self._pending.clear()
        tasks = tuple(self._tasks.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)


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
        await defer_component(interaction)
        member = await require_member(interaction)
        bot = get_bot(interaction)
        result = await bot.services.training.apply_to_course(
            member.guild.id,
            member.id,
            self.internal_code,
            (role.id for role in member.roles),
        )
        await interaction.followup.send(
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


def course_timezone(timezone_name: str) -> ZoneInfo:
    try:
        return ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError:
        return ZoneInfo("America/Sao_Paulo")


async def configured_course_timezone(services: object, guild_id: int) -> str:
    settings = getattr(services, "settings", None)
    if settings is None:
        return "America/Sao_Paulo"
    configured = await settings.get(guild_id, "timezone", "America/Sao_Paulo")
    return str(configured or "America/Sao_Paulo")


def course_class_day_has_elapsed(
    scheduled_at: int, now_ms: int, timezone_name: str = "America/Sao_Paulo"
) -> bool:
    timezone = course_timezone(timezone_name)
    scheduled_day = datetime.fromtimestamp(scheduled_at / 1000, timezone).date()
    current_day = datetime.fromtimestamp(now_ms / 1000, timezone).date()
    return scheduled_day < current_day


async def build_course_class_embed(
    bot: ChoqueBot,
    guild_id: int,
    class_id: int,
    *,
    elapsed_day: bool | None = None,
) -> discord.Embed:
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
    if elapsed_day is None:
        timezone_name = await configured_course_timezone(bot.services, guild_id)
        elapsed_day = course_class_day_has_elapsed(
            int(row["scheduled_at"]),
            int(bot.services.course_system.clock()),
            str(timezone_name or "America/Sao_Paulo"),
        )
    terminal = str(row["status"]) in {"COMPLETED", "CANCELLED"}
    visually_closed = bool(elapsed_day and not terminal)
    embed = branded_embed(
        bot.config.branding,
        title=(
            f"⬛ {row['course_name']} • DIA ENCERRADO"
            if visually_closed
            else f"🎓 {row['course_name']}"
        ),
        description=(
            "O dia desta turma já foi encerrado. As inscrições e ações públicas foram "
            "fechadas; o histórico permanece disponível para o registro administrativo "
            "do resultado."
            if visually_closed
            else "Inscrição vinculada ao cronograma semanal de cursos. "
            "Confira data, horário e equipe antes de confirmar."
        ),
        color=0x4B5563 if visually_closed else None,
    )
    embed.add_field(name="Responsável", value=primary)
    embed.add_field(name="Auxiliar(es)", value=auxiliary)
    embed.add_field(
        name="Data e horário", value=discord_timestamp(int(row["scheduled_at"]), "F"), inline=False
    )
    embed.add_field(name="Vagas", value=f"**{enrolled_count} / {int(row['capacity'])}**")
    embed.add_field(
        name="Situação",
        value=(
            "⚫ Dia encerrado • resultado administrativo pendente"
            if visually_closed
            else course_class_status_label(str(row["status"]))
        ),
    )
    embed.set_footer(text=f"CHOQUE BGR  •  Turma #{class_id}")
    return embed


def _component_signature(component: object) -> tuple[object, ...]:
    """Return the stable bits of a Discord component used by course cards."""
    return (
        getattr(component, "custom_id", None),
        getattr(component, "label", None),
        getattr(component, "disabled", None),
        str(getattr(component, "style", "")),
        str(getattr(component, "emoji", "")),
    )


def course_message_needs_update(
    message: discord.Message, embed: discord.Embed, view: discord.ui.View | None
) -> bool:
    """Avoid needless edits that trigger Discord's old-message edit limit."""
    embeds = getattr(message, "embeds", ())
    current_embed = embeds[0].to_dict() if embeds else None
    if current_embed != embed.to_dict():
        return True
    current_components = [
        _component_signature(component)
        for row in getattr(message, "components", ())
        for component in getattr(row, "children", ())
    ]
    desired_components = [
        _component_signature(component) for component in (view.children if view else ())
    ]
    return current_components != desired_components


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
        await interaction.response.defer(ephemeral=True, thinking=True)
        member = await require_member(interaction)
        bot = get_bot(interaction)
        result = await bot.services.course_system.enroll_in_class(
            member.guild.id,
            self.class_id,
            member.id,
            role_ids=(role.id for role in member.roles),
        )
        cog = bot.get_cog("TrainingCommands")
        status = (
            "inscrição confirmada"
            if result["status"] == "ENROLLED"
            else "você entrou na lista de espera"
        )
        await interaction.followup.send(
            f"✅ **{status.capitalize()}** na turma `#{self.class_id}`.", ephemeral=True
        )
        if cog:
            cog.schedule_course_surface_refresh(member.guild, class_id=self.class_id)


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
        await interaction.response.defer(ephemeral=True, thinking=True)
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
        await interaction.followup.send(
            "Selecione uma ação disponível para a turma:", view=view, ephemeral=True
        )


class CourseClassClaimButton(discord.ui.Button[discord.ui.View]):
    def __init__(self, class_id: int, *, disabled: bool = False) -> None:
        super().__init__(
            label="Assumir função" if not disabled else "Equipe encerrada",
            emoji="🎖️",
            style=discord.ButtonStyle.primary,
            custom_id=f"course.class.claim.{int(class_id)}",
            disabled=disabled,
        )
        self.class_id = int(class_id)

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        member = await require_course_staff(interaction)
        bot = get_bot(interaction)
        profiles = await bot.services.course_system.instructors(
            interaction.guild.id, active_only=True
        )
        profile = next(
            (
                row
                for row in profiles
                if int(row["discord_id"]) == member.id and bool(row["can_assume"])
            ),
            None,
        )
        if profile is None:
            raise PermissionDenied("Seu perfil não está habilitado para assumir cursos.")
        rows = await bot.services.course_system.classes(
            interaction.guild.id,
            class_id=self.class_id,
            exclude_terminal=True,
            limit=1,
        )
        row = rows[0] if rows else None
        if row is None:
            raise NotFoundError("Turma operacional não encontrada.")
        available: list[dict[str, object]] = []
        for role, field, capability in (
            ("PRIMARY", "primary_instructor_id", "can_primary"),
            ("AUXILIARY", "auxiliary_instructor_id", "can_auxiliary"),
        ):
            if row[field] or not bool(profile[capability]):
                continue
            candidates = await bot.services.course_system.available_volunteers(
                interaction.guild.id, self.class_id, role=role
            )
            if any(int(item["id"]) == int(profile["id"]) for item in candidates):
                available.append({**dict(row), "claim_role": role})
        if not available:
            await interaction.followup.send(
                "Nenhuma função compatível está disponível para você nesta turma.",
                ephemeral=True,
            )
            return
        await interaction.followup.send(
            "Escolha a função que deseja assumir manualmente:",
            view=ReserveClassView(available),
            ephemeral=True,
        )


class CourseClassEnrollmentView(ErrorView):
    def __init__(self, class_id: int, *, enrollment_open: bool = True) -> None:
        super().__init__(timeout=None)
        self.class_id = int(class_id)
        self.add_item(CourseClassEnrollmentButton(class_id, disabled=not enrollment_open))
        self.add_item(CourseClassClaimButton(class_id, disabled=not enrollment_open))
        self.add_item(CourseClassManageButton(class_id))


async def build_intensive_embed(bot: ChoqueBot, guild_id: int, session_id: int) -> discord.Embed:
    session = await bot.services.database.fetchone(
        "SELECT * FROM course_intensive_sessions WHERE guild_id=? AND id=?",
        (guild_id, session_id),
    )
    if not session:
        raise NotFoundError("Intensivão não encontrado.")
    courses = await bot.services.database.fetchall(
        """SELECT c.name FROM course_intensive_courses sc
           JOIN course_catalog c ON c.id=sc.course_id
           WHERE sc.session_id=? ORDER BY c.id""",
        (session_id,),
    )
    staff = await bot.services.database.fetchall(
        """SELECT p.discord_id,s.role FROM course_intensive_staff s
           JOIN course_instructor_profiles p ON p.id=s.instructor_id
           WHERE s.session_id=? ORDER BY s.joined_at,p.id""",
        (session_id,),
    )
    enrolled = await bot.services.database.fetchone(
        "SELECT COUNT(*) AS n FROM course_intensive_enrollments WHERE session_id=? AND status='ENROLLED'",
        (session_id,),
    )
    embed = branded_embed(
        bot.config.branding,
        title="🎓 Intensivão de cursos",
        description=(
            "Uma sessão para os cursos abaixo. **Cada curso exige avaliação própria; "
            "a inscrição não concede certificações automaticamente.**"
        ),
    )
    embed.add_field(name="Data e horário", value=discord_timestamp(int(session["scheduled_at"]), "F"))
    embed.add_field(name="Inscritos", value=str(enrolled["n"]))
    status_label = {
        "SCHEDULED": "🟢 Agendado",
        "AWAITING_RESULTS": "🟡 Aguardando avaliações",
        "COMPLETED": "✅ Concluído",
        "CANCELLED": "🔴 Cancelado",
    }
    embed.add_field(name="Situação", value=status_label.get(str(session["status"]), "Em revisão"))
    embed.add_field(name="Cursos", value="\n".join(f"• {row['name']}" for row in courses), inline=False)
    for role, label in (("PRIMARY", "Instrutores responsáveis"), ("AUXILIARY", "Auxiliares")):
        members = [f"<@{row['discord_id']}>" for row in staff if row["role"] == role]
        visible = []
        for mention in members:
            if len(", ".join((*visible, mention))) > 900:
                break
            visible.append(mention)
        value = ", ".join(visible) or "Aguardando voluntários"
        if len(visible) < len(members):
            value += f" • +{len(members) - len(visible)} outros"
        embed.add_field(name=f"{label} ({len(members)})", value=value, inline=False)
    embed.set_footer(text=f"CHOQUE BGR  •  Intensivão #{session_id}")
    return embed


class IntensiveEnrollmentButton(discord.ui.Button[discord.ui.View]):
    def __init__(self, session_id: int, *, disabled: bool = False) -> None:
        super().__init__(
            label="Inscrever-me", emoji="✅", style=discord.ButtonStyle.success,
            custom_id=f"course.intensive.enroll.{session_id}", disabled=disabled,
        )
        self.session_id = session_id

    async def callback(self, interaction: discord.Interaction) -> None:
        await defer_component(interaction)
        member = await require_member(interaction)
        bot = get_bot(interaction)
        result = await bot.services.course_system.enroll_in_intensive(
            member.guild.id, self.session_id, member.id
        )
        await interaction.followup.send(
            "✅ Inscrição no intensivão confirmada." if not result["already_enrolled"]
            else "Você já está inscrito neste intensivão.", ephemeral=True,
        )
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await cog.refresh_intensive_message(member.guild, self.session_id)


class IntensiveRoleButton(discord.ui.Button[discord.ui.View]):
    def __init__(self, session_id: int, role: str) -> None:
        super().__init__(
            label="Instrutor responsável" if role == "PRIMARY" else "Auxiliar",
            style=discord.ButtonStyle.primary if role == "PRIMARY" else discord.ButtonStyle.secondary,
        )
        self.session_id, self.role = session_id, role

    async def callback(self, interaction: discord.Interaction) -> None:
        await defer_component(interaction)
        member = await require_course_staff(interaction)
        bot = get_bot(interaction)
        result = await bot.services.course_system.claim_intensive_staff_role(
            member.guild.id, self.session_id, member.id, role=self.role,
            timezone_name=await configured_course_timezone(bot.services, member.guild.id),
        )
        await interaction.edit_original_response(
            content="✅ Função assumida." if result["status"] == "ASSIGNED"
            else "Você já assumiu essa função.", view=None,
        )
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await cog.refresh_intensive_message(member.guild, self.session_id)


class IntensiveRoleView(MemberView):
    def __init__(self, session_id: int) -> None:
        super().__init__(timeout=300)
        self.add_item(IntensiveRoleButton(session_id, "PRIMARY"))
        self.add_item(IntensiveRoleButton(session_id, "AUXILIARY"))


class IntensiveClaimButton(discord.ui.Button[discord.ui.View]):
    def __init__(self, session_id: int, *, disabled: bool = False) -> None:
        super().__init__(
            label="Assumir função", emoji="🎖️", style=discord.ButtonStyle.primary,
            custom_id=f"course.intensive.claim.{session_id}", disabled=disabled,
        )
        self.session_id = session_id

    async def callback(self, interaction: discord.Interaction) -> None:
        await defer_component(interaction)
        await require_course_staff(interaction)
        await interaction.followup.send(
            "Escolha a função que deseja assumir neste intensivão:",
            view=IntensiveRoleView(self.session_id), ephemeral=True,
        )


class IntensiveResultButton(discord.ui.Button[discord.ui.View]):
    def __init__(self, session_id: int, course_id: int, discord_id: int, result: str) -> None:
        super().__init__(
            label={"APPROVED": "Aprovar", "FAILED": "Reprovar", "ABSENT": "Ausente"}[result],
            style=discord.ButtonStyle.success if result == "APPROVED" else discord.ButtonStyle.danger,
        )
        self.session_id, self.course_id, self.discord_id, self.result = (
            session_id, course_id, discord_id, result
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        await defer_component(interaction)
        member = await require_course_staff(interaction)
        await get_bot(interaction).services.course_system.assess_intensive_course(
            member.guild.id, self.session_id, self.course_id, self.discord_id,
            member.id, result=self.result,
        )
        await interaction.edit_original_response(
            content=f"✅ Resultado **{self.result}** registrado para <@{self.discord_id}> neste curso.",
            view=None,
        )
        cog = get_bot(interaction).get_cog("TrainingCommands")
        if cog:
            await cog.refresh_intensive_message(member.guild, self.session_id)


class IntensiveResultView(MemberView):
    def __init__(self, session_id: int, course_id: int, discord_id: int) -> None:
        super().__init__(timeout=300)
        for result in ("APPROVED", "FAILED", "ABSENT"):
            self.add_item(IntensiveResultButton(session_id, course_id, discord_id, result))


class IntensiveParticipantSelect(discord.ui.Select):
    def __init__(self, session_id: int, course_id: int, rows: list) -> None:
        super().__init__(
            placeholder="Selecione o participante para avaliar",
            options=[discord.SelectOption(label=str(row["discord_id"]), value=str(row["discord_id"]))
                     for row in rows[:25]],
        )
        self.session_id, self.course_id = session_id, course_id

    async def callback(self, interaction: discord.Interaction) -> None:
        await defer_component(interaction)
        await require_course_staff(interaction)
        await interaction.edit_original_response(
            content=f"Resultado de <@{self.values[0]}> neste curso:",
            view=IntensiveResultView(self.session_id, self.course_id, int(self.values[0])),
        )


class IntensiveParticipantView(MemberView):
    def __init__(self, session_id: int, course_id: int, rows: list) -> None:
        super().__init__(timeout=300)
        self.add_item(IntensiveParticipantSelect(session_id, course_id, rows))


class IntensiveCourseSelect(discord.ui.Select):
    def __init__(self, session_id: int, rows: list) -> None:
        super().__init__(
            placeholder="Escolha o curso para avaliação individual",
            options=[discord.SelectOption(label=str(row["name"])[:100], value=str(row["id"]))
                     for row in rows[:25]],
        )
        self.session_id = session_id

    async def callback(self, interaction: discord.Interaction) -> None:
        await defer_component(interaction)
        await require_course_staff(interaction)
        bot = get_bot(interaction)
        course_id = int(self.values[0])
        rows = await bot.services.database.fetchall(
            """SELECT e.discord_id FROM course_intensive_enrollments e
               WHERE e.session_id=? AND e.status='ENROLLED'
                 AND NOT EXISTS (SELECT 1 FROM course_intensive_results r
                                 WHERE r.session_id=e.session_id AND r.course_id=?
                                   AND r.member_id=e.member_id)
               ORDER BY e.enrolled_at,e.member_id LIMIT 25""",
            (self.session_id, course_id),
        )
        if not rows:
            await interaction.edit_original_response(
                content="Nenhum participante pendente neste curso.", view=None,
            )
            return
        await interaction.edit_original_response(
            content="Escolha o participante:",
            view=IntensiveParticipantView(self.session_id, course_id, rows),
        )


class IntensiveCourseView(MemberView):
    def __init__(self, session_id: int, rows: list) -> None:
        super().__init__(timeout=300)
        self.add_item(IntensiveCourseSelect(session_id, rows))


class IntensiveManageButton(discord.ui.Button[discord.ui.View]):
    def __init__(self, session_id: int) -> None:
        super().__init__(
            label="Avaliar cursos", emoji="📋", style=discord.ButtonStyle.secondary,
            custom_id=f"course.intensive.manage.{session_id}",
        )
        self.session_id = session_id

    async def callback(self, interaction: discord.Interaction) -> None:
        await defer_component(interaction)
        member = await require_course_staff(interaction)
        bot = get_bot(interaction)
        rows = await bot.services.database.fetchall(
            """SELECT c.id,c.name FROM course_intensive_courses sc
               JOIN course_catalog c ON c.id=sc.course_id
               JOIN course_intensive_staff s ON s.session_id=sc.session_id
                   AND s.role='PRIMARY'
               JOIN course_instructor_profiles p ON p.id=s.instructor_id
                   AND p.guild_id=? AND p.discord_id=? AND p.active=1
               WHERE sc.session_id=? AND (
                   p.role_scope IN ('INSTRUCTOR','BOTH') OR EXISTS (
                       SELECT 1 FROM course_instructor_habilitations h
                       WHERE h.instructor_id=p.id AND h.course_id=c.id AND h.active=1
                   )) ORDER BY c.id""",
            (member.guild.id, member.id, self.session_id),
        )
        if not rows:
            raise PermissionDenied("Você não é instrutor responsável habilitado neste intensivão.")
        await interaction.followup.send(
            "Selecione o curso; cada resultado será registrado separadamente:",
            view=IntensiveCourseView(self.session_id, rows), ephemeral=True,
        )


class IntensiveCancelModal(ErrorModal, title="Cancelar intensivão"):
    reason = discord.ui.TextInput(
        label="Motivo do cancelamento", style=discord.TextStyle.paragraph,
        min_length=3, max_length=500,
    )

    def __init__(self, session_id: int) -> None:
        super().__init__()
        self.session_id = session_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await defer_component(interaction)
        actor = await require_training_admin(interaction)
        await get_bot(interaction).services.course_system.cancel_intensive(
            actor.guild.id, self.session_id, actor.id, reason=str(self.reason)
        )
        await interaction.followup.send("✅ Intensivão cancelado.", ephemeral=True)
        cog = get_bot(interaction).get_cog("TrainingCommands")
        if cog:
            await cog.reconcile_intensive_messages(actor.guild, publish=False)


class IntensiveCancelButton(discord.ui.Button[discord.ui.View]):
    def __init__(self, session_id: int, *, disabled: bool = False) -> None:
        super().__init__(
            label="Cancelar", emoji="❌", style=discord.ButtonStyle.danger,
            custom_id=f"course.intensive.cancel.{session_id}", disabled=disabled,
        )
        self.session_id = session_id

    async def callback(self, interaction: discord.Interaction) -> None:
        await require_training_admin(interaction)
        await interaction.response.send_modal(IntensiveCancelModal(self.session_id))


class IntensiveSessionView(ErrorView):
    def __init__(self, session_id: int, *, open_for_enrollment: bool = True) -> None:
        super().__init__(timeout=None)
        self.add_item(IntensiveEnrollmentButton(session_id, disabled=not open_for_enrollment))
        self.add_item(IntensiveClaimButton(session_id, disabled=not open_for_enrollment))
        self.add_item(IntensiveManageButton(session_id))
        self.add_item(IntensiveCancelButton(session_id, disabled=not open_for_enrollment))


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
        await interaction.response.defer(ephemeral=True, thinking=True)
        await require_member(interaction)
        class_id = int(self.values[0])
        bot = get_bot(interaction)
        await interaction.edit_original_response(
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
        await interaction.response.defer(ephemeral=True, thinking=True)
        member = await require_member(interaction)
        bot = get_bot(interaction)
        # The weekly schedule is materialized in course_classes. Prefer that
        # canonical projection so the DC2 panel cannot show an empty legacy
        # training_events list while the schedule has open classes.
        course_rows = await bot.services.course_system.open_classes(member.guild.id)
        if course_rows:
            await interaction.followup.send(
                "Selecione uma turma do cronograma para consultar ou participar:",
                view=OpenCourseClassSelectView(course_rows),
                ephemeral=True,
            )
            return
        rows = await bot.services.training.open_trainings(member.guild.id)
        if not rows:
            await interaction.followup.send(
                "Nenhum treinamento possui inscrições abertas no momento.", ephemeral=True
            )
            return
        await interaction.followup.send(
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
        await interaction.response.defer(ephemeral=True, thinking=True)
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
        await interaction.followup.send(embed=embed, ephemeral=True)

    @discord.ui.button(
        label="Meus cursos",
        emoji="🏅",
        style=discord.ButtonStyle.success,
        custom_id="choque:training:courses:v1",
    )
    async def my_courses(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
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
        await interaction.followup.send(embed=embed, ephemeral=True)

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
        await interaction.response.defer(ephemeral=True, thinking=True)
        event_id = int(self.values[0])
        await interaction.edit_original_response(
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
        await interaction.response.defer(ephemeral=True, thinking=True)
        member = await require_member(interaction)
        bot = get_bot(interaction)
        result = await bot.services.training.enroll(member.guild.id, self.training_id, member.id)
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await cog.refresh_event_message(member.guild, self.training_id)
        await interaction.followup.send(
            f"✅ Inscrição confirmada. Vagas: **{result['enrolled_count']}/{result['capacity']}**.",
            ephemeral=True,
        )

    @discord.ui.button(label="Cancelar participação", emoji="❌", style=discord.ButtonStyle.danger)
    async def cancel(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        member = await require_member(interaction)
        bot = get_bot(interaction)
        result = await bot.services.training.cancel_enrollment(
            member.guild.id, self.training_id, member.id
        )
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await cog.refresh_event_message(member.guild, self.training_id)
        await interaction.followup.send(
            f"✅ Participação cancelada. Vagas: **{result['enrolled_count']}/{result['capacity']}**.",
            ephemeral=True,
        )

    @discord.ui.button(label="Detalhes", emoji="ℹ️", style=discord.ButtonStyle.secondary)
    async def details(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        await require_member(interaction)
        await interaction.followup.send(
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
        await interaction.response.defer(ephemeral=True, thinking=True)
        application_id = int(self.values[0])
        row = self.rows[application_id]
        await interaction.edit_original_response(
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
        await interaction.response.defer(ephemeral=True, thinking=True)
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
        await interaction.edit_original_response(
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
        await interaction.response.defer(ephemeral=True, thinking=True)
        await require_training_admin(interaction)
        await interaction.edit_original_response(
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
        await interaction.response.defer(ephemeral=True, thinking=True)
        rows = await get_bot(interaction).services.training.active_trainings(interaction.guild.id)
        if not rows:
            raise NotFoundError("Não há treinamentos ativos.")
        await interaction.followup.send(
            "Selecione um treinamento para gerenciar:",
            view=ActiveTrainingSelectView(rows),
            ephemeral=True,
        )

    @discord.ui.button(label="Histórico", emoji="📚", style=discord.ButtonStyle.secondary)
    async def history(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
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
        await interaction.followup.send(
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
        await interaction.response.defer(ephemeral=True, thinking=True)
        rows = await get_bot(interaction).services.training.pending_course_applications(
            interaction.guild.id
        )
        if not rows:
            raise NotFoundError("Não há solicitações de curso aguardando análise.")
        await interaction.followup.send(
            "Selecione uma solicitação de curso:",
            view=CourseApplicationQueueView(rows),
            ephemeral=True,
        )

    @discord.ui.button(label="Painéis por curso", emoji="🧭", style=discord.ButtonStyle.secondary)
    async def course_panels(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        # Use the scheduling catalog as the single source of truth.  The
        # legacy training projection contains historical rows and made this
        # selector point at courses different from the instructor panel.
        courses = await get_bot(interaction).services.course_system.instruction_courses(
            interaction.guild.id
        )
        if not courses:
            raise NotFoundError("Não há cursos ativos para configurar.")
        await interaction.followup.send(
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
        await interaction.response.defer(ephemeral=True, thinking=True)
        event_id = int(self.values[0])
        await interaction.edit_original_response(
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
        await interaction.response.defer(ephemeral=True, thinking=True)
        await interaction.followup.send(
            embed=await build_roster_embed(
                get_bot(interaction), interaction.guild.id, self.training_id
            ),
            ephemeral=True,
        )

    @discord.ui.button(label="Encerrar inscrições", emoji="🔒", style=discord.ButtonStyle.primary)
    async def close(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        actor = await require_training_admin(interaction)
        bot = get_bot(interaction)
        await bot.services.training.close_enrollment(actor.guild.id, self.training_id, actor.id)
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await cog.refresh_event_message(actor.guild, self.training_id)
        await interaction.followup.send("✅ Inscrições encerradas.", ephemeral=True)

    @discord.ui.button(label="Finalizar", emoji="✅", style=discord.ButtonStyle.success)
    async def finalize(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        rows = await get_bot(interaction).services.training.enrollments(
            interaction.guild.id, self.training_id
        )
        await interaction.followup.send(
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
        await interaction.response.defer(ephemeral=True, thinking=True)
        await interaction.edit_original_response(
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
        await interaction.response.defer(ephemeral=True, thinking=True)
        actor = await require_training_admin(interaction)
        bot = get_bot(interaction)
        result = await bot.services.training.complete_training(
            actor.guild.id, self.training_id, actor.id
        )
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await cog.refresh_event_message(actor.guild, self.training_id)
        await interaction.edit_original_response(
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
        await interaction.response.defer(ephemeral=True, thinking=True)
        actor = await require_member(interaction)
        at = await parse_course_datetime(interaction, str(self.scheduled_at))
        try:
            capacity = int(str(self.capacity))
        except ValueError as exc:
            raise ValidationError("Informe uma quantidade válida de vagas.") from exc
        bot = get_bot(interaction)
        cog = bot.get_cog("TrainingCommands")
        if cog is None:
            raise ValidationError("Central de Cursos indisponível; a turma não foi criada.")
        channel = interaction.guild.get_channel(COURSE_ORPHAN_CLEANUP_CHANNEL_ID)
        if not isinstance(channel, discord.TextChannel):
            channel = await cog._configured_surface(
                interaction.guild,
                "course_schedule_channel_id",
                ("📅・ᴄʀᴏɴᴏɢʀᴀᴍᴀ-ᴄᴜʀꜱᴏꜱ", "cronograma-cursos"),
            )
        if channel is None:
            raise ValidationError("Canal do cronograma não encontrado; a turma não foi criada.")
        created = await bot.services.course_system.create_extra_class(
            interaction.guild.id,
            actor.id,
            course_id=self.course_id,
            scheduled_at=at,
            capacity=capacity,
            primary_instructor_id=self.instructor_id,
            channel_id=channel.id,
        )
        class_id = int(created["id"])
        try:
            message = await cog.publish_course_class_message(interaction.guild, class_id)
        except Exception:
            LOGGER.exception("Falha ao publicar turma extra %s na guild %s", class_id, interaction.guild.id)
            cog.schedule_course_surface_refresh(interaction.guild, class_id=class_id)
            await interaction.followup.send(
                f"Turma extra #{class_id} criada, mas a publicação falhou. "
                "Não crie outra; o cronograma tentará sincronizá-la novamente.",
                ephemeral=True,
            )
            return
        if message is None:
            await interaction.followup.send(
                f"Turma extra #{class_id} criada. O cronograma mostra hoje e os próximos "
                "três dias; a mensagem aparecerá quando a turma entrar nessa janela.",
                ephemeral=True,
            )
        else:
            await interaction.followup.send(
                f"Turma extra #{class_id} criada e publicada: "
                f"https://discord.com/channels/{interaction.guild.id}/{channel.id}/{message.id}",
                ephemeral=True,
            )
        cog.schedule_course_surface_refresh(interaction.guild, class_id=class_id)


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

    def __init__(self, profile=None) -> None:
        super().__init__()
        self.profile = profile
        self.availability.default = str(profile["availability_json"] or "{}") if profile else "{}"

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await defer_component(interaction)
        actor = await require_member(interaction)
        profile = self.profile
        if profile is None:
            rows = await get_bot(interaction).services.course_system.instructors(
                interaction.guild.id, active_only=True
            )
            profile = next((row for row in rows if int(row["discord_id"]) == actor.id), None)
        if not profile:
            raise NotFoundError("Perfil de instrutor não encontrado.")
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
            display_name=str(profile["display_name"]),
            availability=value,
            active=bool(profile["active"]),
            can_primary=bool(profile["can_primary"]),
            can_auxiliary=bool(profile["can_auxiliary"]),
            can_assume=bool(profile["can_assume"]),
            reserve_mode=bool(profile["reserve_mode"]),
            max_courses=profile["max_courses"],
            notes=profile["notes"],
        )
        await interaction.followup.send("Disponibilidade atualizada.", ephemeral=True)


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
        await interaction.response.defer(ephemeral=True, thinking=True)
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
        await interaction.followup.send(
            "Turma reagendada; avisos em processamento para os candidatos.", ephemeral=True
        )
        if cog:
            cog.schedule_course_surface_refresh(interaction.guild, class_id=self.class_id)


class CancelCourseModal(ErrorModal, title="Cancelar curso"):
    reason = discord.ui.TextInput(
        label="Motivo", style=discord.TextStyle.paragraph, min_length=3, max_length=500
    )

    def __init__(self, class_id: int) -> None:
        super().__init__()
        self.class_id = class_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        actor = await require_course_operator(interaction, self.class_id)
        bot = get_bot(interaction)
        await bot.services.course_system.cancel_class(
            interaction.guild.id, self.class_id, actor.id, str(self.reason)
        )
        cog = bot.get_cog("TrainingCommands")
        if cog:
            try:
                await cog.publish_course_class_message(interaction.guild, self.class_id)
            except Exception:
                LOGGER.exception(
                    "Falha ao retirar cartão da turma cancelada %s", self.class_id
                )
            await interaction.followup.send("Turma cancelada. Liberando a call…", ephemeral=True)
            try:
                await cog.unlock_course_call(interaction.guild, self.class_id)
            except discord.DiscordException:
                cog.schedule_course_surface_refresh(interaction.guild, class_id=self.class_id)
                await interaction.followup.send(
                    "Turma cancelada, mas a call não foi liberada. Verifique as permissões "
                    "do canal de voz; avisos aos candidatos seguem em processamento.",
                    ephemeral=True,
                )
                return
        await interaction.followup.send(
            "Turma cancelada; avisos em processamento para os candidatos.", ephemeral=True
        )
        if cog:
            cog.schedule_course_surface_refresh(interaction.guild, class_id=self.class_id)


class CallExceptionModal(ErrorModal, title="Liberar entrada excepcional"):
    discord_id = discord.ui.TextInput(label="Discord ID do membro", max_length=24)
    reason = discord.ui.TextInput(label="Motivo", min_length=3, max_length=500)

    def __init__(self, class_id: int) -> None:
        super().__init__()
        self.class_id = class_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        actor = await require_course_operator(interaction, self.class_id)
        try:
            discord_id = int(str(self.discord_id))
        except ValueError as exc:
            raise ValidationError("Discord ID inválido.") from exc
        bot = get_bot(interaction)
        await bot.services.course_system.release_call_exception(
            interaction.guild.id, self.class_id, discord_id, actor.id, str(self.reason)
        )
        await interaction.followup.send(
            "Autorização registrada. Aplicando acesso na call…", ephemeral=True
        )
        member = interaction.guild.get_member(discord_id)
        if member is None:
            fetch_member = getattr(interaction.guild, "fetch_member", None)
            if fetch_member is not None:
                try:
                    member = await fetch_member(discord_id)
                except discord.DiscordException:
                    member = None
        row = await bot.services.database.fetchone(
            "SELECT voice_channel_id FROM course_classes WHERE guild_id=? AND id=?",
            (interaction.guild.id, self.class_id),
        )
        channel = (
            interaction.guild.get_channel(int(row["voice_channel_id"]))
            if row and row["voice_channel_id"]
            else None
        )
        if not member or not isinstance(channel, discord.VoiceChannel):
            await interaction.followup.send(
                "A exceção foi registrada, mas a permissão da call não foi aplicada: "
                "membro ou canal de voz indisponível. Confira a turma antes de liberar entrada.",
                ephemeral=True,
            )
            return
        try:
            await channel.set_permissions(member, connect=True, reason=str(self.reason))
        except discord.DiscordException:
            await interaction.followup.send(
                "A exceção foi registrada, mas a permissão da call não foi aplicada. "
                "Verifique as permissões do bot no canal de voz antes de liberar entrada.",
                ephemeral=True,
            )
            return
        await interaction.followup.send("Entrada excepcional liberada e auditada.", ephemeral=True)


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
        await interaction.followup.send("Instrutor substituto atribuído.", ephemeral=True)
        if cog:
            cog.schedule_course_surface_refresh(interaction.guild, class_id=self.class_id)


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
        await interaction.response.defer(ephemeral=True, thinking=True)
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
        role_label = "instrutor principal" if role == "PRIMARY" else "auxiliar"
        message = (
            f"Você assumiu a turma como {role_label}. Confirme sua presença no gerenciamento."
            if result["status"] == "CLAIMED"
            else f"Você já está registrado como {role_label} desta turma."
        )
        await interaction.followup.send(message, ephemeral=True)
        if cog:
            cog.schedule_course_surface_refresh(interaction.guild, class_id=int(class_id))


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
        await interaction.followup.send(
            "Auxiliar atualizado e aguardando confirmação.", ephemeral=True
        )
        if cog:
            cog.schedule_course_surface_refresh(interaction.guild, class_id=self.class_id)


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
        await interaction.response.defer(ephemeral=True, thinking=True)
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
        if not isinstance(channel, discord.VoiceChannel):
            raise ValidationError("Configure uma call válida para esta turma antes de iniciar.")
        present = [voice_member.id for voice_member in channel.members]
        await bot.services.course_system.start_class(
            interaction.guild.id, self.class_id, member.id, present
        )
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await interaction.followup.send(
                "Curso iniciado. Aplicando acesso da call…", ephemeral=True
            )
            try:
                await cog.lock_course_call(interaction.guild, self.class_id)
            except (discord.DiscordException, ValidationError):
                await interaction.followup.send(
                    "Curso iniciado, mas a call não foi trancada. "
                    "Verifique o acesso da turma antes de prosseguir.",
                    ephemeral=True,
                )
            else:
                await interaction.followup.send(
                    "Curso iniciado. Call trancada para participantes autorizados.", ephemeral=True
                )
        else:
            await interaction.followup.send("Curso iniciado.", ephemeral=True)
        if cog:
            cog.schedule_course_surface_refresh(interaction.guild, class_id=self.class_id)

    @discord.ui.button(
        label="Finalizar Curso",
        style=discord.ButtonStyle.primary,
        custom_id="course.class.finish",
    )
    async def finish(self, interaction: discord.Interaction, _: discord.ui.Button):
        await interaction.response.defer(ephemeral=True, thinking=True)
        member = await require_course_operator(interaction, self.class_id)
        bot = get_bot(interaction)
        result = await bot.services.course_system.finalize_class(
            interaction.guild.id, self.class_id, member.id
        )
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await interaction.followup.send("Turma finalizada. Liberando a call…", ephemeral=True)
            try:
                await cog.unlock_course_call(interaction.guild, self.class_id)
            except discord.DiscordException:
                await interaction.followup.send(
                    "Turma finalizada, mas a call não foi liberada. "
                    "Verifique as permissões do canal de voz.",
                    ephemeral=True,
                )
            else:
                await interaction.followup.send(
                    f"Turma finalizada: {result['participants']} participante(s).", ephemeral=True
                )
        else:
            await interaction.followup.send(
                f"Turma finalizada: {result['participants']} participante(s).", ephemeral=True
            )
        if cog:
            cog.schedule_course_surface_refresh(interaction.guild, class_id=self.class_id)

    @discord.ui.button(
        label="Adiar / Horário",
        style=discord.ButtonStyle.secondary,
        custom_id="course.class.reschedule",
        row=1,
    )
    async def reschedule(self, interaction: discord.Interaction, _: discord.ui.Button):
        await interaction.response.send_modal(RescheduleCourseModal(self.class_id))

    @discord.ui.button(
        label="Cancelar",
        style=discord.ButtonStyle.danger,
        custom_id="course.class.cancel",
        row=1,
    )
    async def cancel(self, interaction: discord.Interaction, _: discord.ui.Button):
        await interaction.response.send_modal(CancelCourseModal(self.class_id))

    @discord.ui.button(
        label="Solicitar Substituto",
        style=discord.ButtonStyle.secondary,
        custom_id="course.class.substitute",
        row=1,
    )
    async def substitute(self, interaction: discord.Interaction, _: discord.ui.Button):
        await interaction.response.defer(ephemeral=True, thinking=True)
        await require_course_operator(interaction, self.class_id)
        rows = await get_bot(interaction).services.course_system.available_substitutes(
            interaction.guild.id, self.class_id
        )
        if not rows:
            raise ValidationError("Nenhum instrutor habilitado e sem conflito está disponível.")
        await interaction.followup.send(
            "Selecione um instrutor habilitado:",
            view=SubstituteCourseView(self.class_id, rows, expected_version=self.expected_version),
            ephemeral=True,
        )

    @discord.ui.button(
        label="Alterar Auxiliar",
        style=discord.ButtonStyle.secondary,
        custom_id="course.class.change_auxiliary",
        row=1,
    )
    async def change_auxiliary(self, interaction: discord.Interaction, _: discord.ui.Button):
        await interaction.response.defer(ephemeral=True, thinking=True)
        await require_course_operator(interaction, self.class_id)
        bot = get_bot(interaction)
        rows = await bot.services.course_system.available_auxiliaries(
            interaction.guild.id, self.class_id
        )
        if not rows:
            raise ValidationError("Nenhum auxiliar habilitado e sem conflito está disponível.")
        await interaction.followup.send(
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
        await interaction.response.send_modal(CallExceptionModal(self.class_id))

    async def release_staff_role(
        self, interaction: discord.Interaction, *, role: str, target_discord_id: int
    ) -> None:
        if not interaction.response.is_done():
            await interaction.response.defer(ephemeral=True, thinking=True)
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
        message = (
            "A função já estava liberada; nenhuma alteração foi repetida."
            if result["status"] == "ALREADY_RELEASED"
            else "Função liberada e registrada na auditoria."
        )
        await interaction.followup.send(message, ephemeral=True)
        if cog:
            cog.schedule_course_surface_refresh(interaction.guild, class_id=self.class_id)

    @discord.ui.button(
        label="Aprovar Presentes",
        style=discord.ButtonStyle.success,
        custom_id="course.class.approve_present",
        row=2,
    )
    async def approve_present(self, interaction: discord.Interaction, _: discord.ui.Button):
        await interaction.response.defer(ephemeral=True, thinking=True)
        actor = await require_course_operator(interaction, self.class_id)
        bot = get_bot(interaction)
        result = await bot.services.course_system.approve_all_present(
            interaction.guild.id, self.class_id, actor.id
        )
        cog = bot.get_cog("TrainingCommands")
        if cog:
            await interaction.followup.send(
                "Presentes aprovados. Liberando a call…", ephemeral=True
            )
            try:
                await cog.unlock_course_call(interaction.guild, self.class_id)
            except discord.DiscordException:
                await interaction.followup.send(
                    "Presentes aprovados e turma finalizada, mas a call não foi liberada. "
                    "Verifique as permissões do canal de voz.",
                    ephemeral=True,
                )
            else:
                await interaction.followup.send(
                    f"Presentes aprovados e turma finalizada: {result['participants']} participante(s).",
                    ephemeral=True,
                )
        else:
            await interaction.followup.send(
                f"Presentes aprovados e turma finalizada: {result['participants']} participante(s).",
                ephemeral=True,
            )
        if cog:
            cog.schedule_course_surface_refresh(interaction.guild, class_id=self.class_id)

    @discord.ui.button(
        label="Ver Candidatos",
        style=discord.ButtonStyle.secondary,
        custom_id="course.class.view_candidates",
        row=2,
    )
    async def view_candidates(self, interaction: discord.Interaction, _: discord.ui.Button):
        await interaction.response.defer(ephemeral=True, thinking=True)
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
        await interaction.followup.send(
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
        await interaction.response.defer(ephemeral=True, thinking=True)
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
        await interaction.followup.send("Presença confirmada.", ephemeral=True)
        cog = bot.get_cog("TrainingCommands")
        if cog:
            cog.schedule_course_surface_refresh(interaction.guild, class_id=self.class_id)

    @discord.ui.button(
        label="Não poderei comparecer",
        style=discord.ButtonStyle.danger,
        custom_id="course.class.decline_presence",
        row=3,
    )
    async def decline_presence(self, interaction: discord.Interaction, _: discord.ui.Button):
        await interaction.response.defer(ephemeral=True, thinking=True)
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
        await interaction.response.defer(ephemeral=True, thinking=True)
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
        await interaction.followup.send(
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
        await interaction.response.defer(ephemeral=True, thinking=True)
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
        await interaction.followup.send(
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
        await interaction.response.defer(ephemeral=True, thinking=True)
        actor = await (
            require_course_staff(interaction)
            if self.self_service
            else require_training_admin(interaction)
        )
        bot = get_bot(interaction)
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
        await interaction.followup.send(
            "Habilitações registradas. Sincronizando cargos de cursos…", ephemeral=True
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
        if cog:
            cog.schedule_course_surface_refresh(interaction.guild)


class InstructorCourseRegistrationView(ErrorView):
    def __init__(
        self, *, member: discord.Member, courses, auxiliary_only: bool, self_service: bool = False
    ):
        super().__init__(timeout=300)
        self.course_select = InstructorCourseSelect(
            member=member,
            courses=courses,
            auxiliary_only=auxiliary_only,
            self_service=self_service,
        )
        self.add_item(self.course_select)

    @discord.ui.button(label="Limpar seleções", style=discord.ButtonStyle.danger, row=1)
    async def clear(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        actor = await (
            require_course_staff(interaction)
            if self.course_select.self_service
            else require_training_admin(interaction)
        )
        bot = get_bot(interaction)
        profile = await bot.services.database.fetchone(
            "SELECT id FROM course_instructor_profiles WHERE guild_id=? AND discord_id=? AND active=1",
            (interaction.guild.id, self.course_select.member.id),
        )
        if not profile:
            raise NotFoundError("Perfil de cursos não encontrado.")
        await bot.services.course_system.set_instructor_course_selections(
            interaction.guild.id, actor.id, int(profile["id"]), []
        )
        await interaction.followup.send(
            "Seleções removidas. Sincronizando cargos de cursos…", ephemeral=True
        )
        cog = bot.get_cog("TrainingCommands")
        role_status = ""
        if cog:
            try:
                await cog.ensure_course_roles(interaction.guild)
                role_status = await cog.sync_course_staff_roles(
                    interaction.guild, self.course_select.member
                )
            except discord.DiscordException:
                role_status = "Seleções removidas; não consegui sincronizar os cargos no Discord."
        await interaction.followup.send(f"Seleções removidas. {role_status}", ephemeral=True)
        if cog:
            cog.schedule_course_surface_refresh(interaction.guild)


class InstructorDeactivationSelect(discord.ui.UserSelect):
    def __init__(self):
        super().__init__(
            placeholder="Selecione o instrutor que será removido",
            min_values=1,
            max_values=1,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        actor = await require_training_admin(interaction)
        bot = get_bot(interaction)
        selected = self.values[0]
        profile = await bot.services.database.fetchone(
            "SELECT id FROM course_instructor_profiles WHERE guild_id=? AND discord_id=? AND active=1",
            (interaction.guild.id, selected.id),
        )
        if not profile:
            raise NotFoundError("Este membro não possui perfil ativo de instrutor.")
        affected_class_ids = await affected_course_class_ids(
            bot.services.database,
            interaction.guild.id,
            int(profile["id"]),
            bot.services.course_system.clock(),
        )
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
        await interaction.followup.send(
            f"✅ Perfil de {selected.mention} removido da equipe de cursos.{role_status}",
            ephemeral=True,
        )
        if cog:
            if affected_class_ids:
                for class_id in affected_class_ids:
                    cog.schedule_course_surface_refresh(interaction.guild, class_id=class_id)
            else:
                cog.schedule_course_surface_refresh(interaction.guild)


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
        bot, guild, _profile = await self._guild_and_profile(interaction)
        cog = bot.get_cog("TrainingCommands")
        retired = await bot.services.course_system.retire_pending_staff_invitations(guild.id)
        if cog:
            for invitation in retired:
                await cog._close_staff_invitation_message(guild, invitation)
        await interaction.followup.send(
            "📋 As convocações automáticas foram encerradas. Abra a mensagem individual "
            "da turma e use **Assumir função** para escolher manualmente.",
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

    async def refuse(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        bot, guild, _profile = await self._guild_and_profile(interaction)
        cog = bot.get_cog("TrainingCommands")
        retired = await bot.services.course_system.retire_pending_staff_invitations(guild.id)
        if cog:
            for invitation in retired:
                await cog._close_staff_invitation_message(guild, invitation)
        await interaction.followup.send(
            "📋 Esta convocação automática foi encerrada. Nenhuma outra pessoa será chamada. "
            "As vagas agora são assumidas manualmente na mensagem da turma.",
            ephemeral=True,
        )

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
        await interaction.response.defer(ephemeral=True, thinking=True)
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
        affected_class_ids: list[int] = []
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
                affected_class_ids.append(int(row["id"]))
        if not affected_class_ids:
            raise NotFoundError("Você não possui turmas atribuídas nesta semana.")
        label = "Agenda confirmada" if available else "Solicitação registrada"
        await interaction.followup.send(
            f"✅ **{label}** para {len(affected_class_ids)} turma(s). "
            + ("A coordenação foi avisada para buscar reserva." if not available else ""),
        )
        cog = bot.get_cog("TrainingCommands")
        if cog:
            for class_id in affected_class_ids:
                cog.schedule_course_surface_refresh(guild, class_id=class_id)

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
        await defer_component(interaction)
        await require_member(interaction)
        bot = get_bot(interaction)
        course_id = int(self.values[0])
        course = self.courses[course_id]
        operational = await bot.services.course_system.manageable_classes(
            interaction.guild.id, course_id=course_id
        )
        if not operational:
            editor = getattr(interaction, "edit_original_response", None)
            if editor is None:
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
            await editor(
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
        editor = getattr(interaction, "edit_original_response", None)
        if editor is None:
            await interaction.response.edit_message(
                content="Selecione a turma para gerenciar:",
                embed=None,
                view=CourseClassManagementView(operational),
            )
            return
        await editor(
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
                    description="Cadastro, remoção e cargos da equipe",
                    emoji="⚙️",
                ),
            ],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        action = self.values[0]
        if action == "course.central.admin":
            await defer_component(interaction)
            await require_training_admin(interaction)
            await interaction.followup.send(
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
        await defer_component(interaction)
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
        embed = branded_embed(
            get_bot(interaction).config.branding, title=title, description=description
        )
        if interaction.response.is_done():
            await interaction.followup.send(embed=embed, ephemeral=True)
        else:
            await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(
        label="Gerenciar Curso",
        style=discord.ButtonStyle.primary,
        custom_id="course.central.manage",
    )
    async def manage(self, interaction: discord.Interaction, _: discord.ui.Button):
        await defer_component(interaction)
        await require_member(interaction)
        courses = await get_bot(interaction).services.course_system.instruction_courses(
            interaction.guild.id
        )
        if not courses:
            await self._reply(interaction, "Gerenciar curso", "Nenhum curso ativo está disponível.")
            return
        followup = getattr(interaction, "followup", None)
        sender = getattr(followup, "send", None)
        if sender is None:
            sender = interaction.response.send_message
        await sender(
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
        await interaction.response.defer(ephemeral=True, thinking=True)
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
        await interaction.followup.send(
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
        await interaction.response.defer(ephemeral=True, thinking=True)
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
        await interaction.followup.send(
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
        # Building the compatible vacancy list performs several database
        # queries.  A component interaction must be acknowledged before that
        # work or Discord marks the button as timed out.
        await interaction.response.defer(ephemeral=True, thinking=True)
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
        await interaction.followup.send(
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
        # Open the modal before any database/permission calls. The submission
        # acknowledges first and performs the same checks without risking the
        # three-second component response deadline.
        await interaction.response.send_modal(AvailabilityModal())

    @discord.ui.button(
        label="Histórico", style=discord.ButtonStyle.secondary, custom_id="course.central.history"
    )
    async def history(self, interaction: discord.Interaction, _: discord.ui.Button):
        await interaction.response.defer(ephemeral=True, thinking=True)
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
        label="Sincronizar cargos",
        style=discord.ButtonStyle.secondary,
        custom_id="course.central.sync_roles",
        row=2,
    )
    async def sync_roles(self, interaction: discord.Interaction, _: discord.ui.Button):
        await defer_component(interaction)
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
        await defer_component(interaction)
        await require_training_admin(interaction)
        await interaction.followup.send(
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
        await defer_component(interaction)
        await require_training_admin(interaction)
        await interaction.followup.send(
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
        await defer_component(interaction)
        await require_training_admin(interaction)
        await interaction.followup.send(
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
        self._course_surface_queue = CourseSurfaceRefreshQueue(self.refresh_course_surfaces)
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
            if item.bot:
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
        _course_diagnostic_checkpoint("cog_load.start", 0)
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
                    disabled=True,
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
        intensive_rows = await self.services.database.fetchall(
            """SELECT id,message_id,scheduled_at,status FROM course_intensive_sessions
               WHERE message_id IS NOT NULL AND status<>'CANCELLED'"""
        )
        for row in intensive_rows:
            self.bot.add_view(
                IntensiveSessionView(
                    int(row["id"]),
                    open_for_enrollment=(
                        row["status"] == "SCHEDULED"
                        and int(row["scheduled_at"]) > self.services.course_system.clock()
                    ),
                ),
                message_id=int(row["message_id"]),
            )
        _course_diagnostic_checkpoint("cog_load.end", 0)

    async def cog_unload(self) -> None:
        self._refresh_course_schedule_loop.cancel()
        await self._course_surface_queue.close()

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
                LOGGER.exception("Falha ao atualizar a agenda automática da guild %s", guild.id)

    async def _refresh_course_schedule_for_guild(self, guild: discord.Guild) -> None:
        if await source_cutover_is_read_only(self.services.database, guild.id):
            return
        _course_diagnostic_checkpoint("refresh.start", guild.id)
        await self.sync_role_based_staff(guild)
        await self.reconcile_departed_instructors(guild)
        _course_diagnostic_checkpoint("refresh.staff", guild.id)
        now = self.services.course_system.clock()
        timezone_name = await configured_course_timezone(self.services, guild.id)
        start, end = self._schedule_window(now, timezone_name)
        week_start, week_end = self._week_window(now, timezone_name)
        await self.services.course_system.generate_classes(
            guild.id, 0, starts_at=start, ends_at=end
        )
        _course_diagnostic_checkpoint("refresh.generated", guild.id)
        try:
            gap_result = await self.services.course_system.fill_daily_schedule_gaps(
                guild.id,
                0,
                starts_at=start,
                ends_at=end,
                timezone_name=timezone_name,
            )
            missing = list(gap_result["missing"])
            gap_key = "course_daily_schedule_gaps_v1"
            previous = await self.services.settings.get(guild.id, gap_key, [])
            if previous != missing:
                if missing:
                    LOGGER.warning(
                        "Agenda de cursos sem turma/histórico em %s na guild %s",
                        ", ".join(missing), guild.id,
                    )
                await self.services.settings.set(
                    guild.id, gap_key, missing, self.bot.user.id if self.bot.user else None
                )
        except Exception:
            LOGGER.exception("Falha ao preencher lacunas da agenda de cursos da guild %s", guild.id)
        _course_diagnostic_checkpoint("refresh.gaps", guild.id)
        try:
            await self.services.course_system.ensure_weekend_intensives(
                guild.id, 0, starts_at=start, ends_at=end, timezone_name=timezone_name
            )
        except Exception:
            LOGGER.exception("Falha ao materializar intensivões da guild %s", guild.id)
        _course_diagnostic_checkpoint("refresh.intensives", guild.id)
        retired_invitations = await self.services.course_system.retire_pending_staff_invitations(
            guild.id
        )
        for invitation in retired_invitations:
            await self._close_staff_invitation_message(guild, invitation)
        try:
            await self._start_reminders.dispatch(self.bot, guild)
        except Exception:
            # A reminder permission/network failure must not stop staff queues.
            LOGGER.exception("Falha nos avisos de inicio de curso da guild %s", guild.id)
        sync = await self.services.database.fetchone(
            "SELECT instructor_status FROM course_panel_sync WHERE guild_id=?",
            (guild.id,),
        )
        await self.dispatch_weekly_instructor_agenda(
            guild, start=week_start, end=week_end
        )
        _course_diagnostic_checkpoint("refresh.agenda", guild.id)
        schedule_actions = await self.reconcile_course_schedule_messages(guild)
        _course_diagnostic_checkpoint("refresh.schedule", guild.id)
        if not schedule_actions:
            try:
                await self.reconcile_intensive_messages(guild, publish=False)
            except Exception:
                LOGGER.exception("Falha ao reconciliar intensivões da guild %s", guild.id)
        _course_diagnostic_checkpoint("refresh.intensive_cards", guild.id)
        # Existing projections are refreshed by transactional course actions;
        # do not edit every old Discord message once per minute.
        if not sync or sync["instructor_status"] != "SYNCED":
            await self.reconcile_instructor_roster(guild, update_existing=False)
        if sync and sync["instructor_status"] == "SYNCED":
            return
        instructor = await self._configured_surface(
            guild, "course_instructor_channel_id", ("🧑‍🏫・ᴘᴀɪɴᴇʟ", "painel-instrutores")
        )
        if instructor:
            await self.publish_instructor_course_panel(guild, instructor, update_existing=False)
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
                    "Confirme a agenda ou recuse; nesse caso, a vaga volta a ficar disponível "
                    "para assunção manual na mensagem da turma."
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
            if any(role in member.roles for role in (instructor_role, auxiliary_role) if role)
        ]
        profiles = await self.services.course_system.instructors(guild.id, active_only=True)
        for profile in profiles:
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
        """Retired compatibility entrypoint; automatic staffing is forbidden."""
        LOGGER.info(
            "Convocação automática ignorada para a turma %s da guild %s (%s)",
            row["id"],
            guild.id,
            role,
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
        """Retire legacy queues; never advance to another instructor."""
        retired = await self.services.course_system.retire_pending_staff_invitations(guild.id)
        for invitation in retired:
            await self._close_staff_invitation_message(guild, invitation)

    async def dispatch_class_volunteers(self, guild: discord.Guild, class_id: int) -> None:
        """Compatibility no-op: vacancies are claimed manually from class cards."""
        LOGGER.info("Fila automática ignorada para a turma %s da guild %s", class_id, guild.id)

    async def dispatch_unfilled_course_volunteers(
        self, guild: discord.Guild, *, start: int, end: int
    ) -> None:
        """Compatibility no-op for the retired automatic vacancy worker."""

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
        self,
        guild: discord.Guild,
        channel: discord.TextChannel,
        *,
        update_existing: bool = True,
    ) -> discord.Message:
        async with self._panel_lock:
            panel = await self.services.settings.get_panel(guild.id, "TRAINING")
            if panel and int(panel["channel_id"]) == channel.id:
                try:
                    message = await channel.fetch_message(int(panel["message_id"]))
                    embed = build_training_landing_embed(self.bot)
                    view = TrainingPanelView()
                    if update_existing and course_message_needs_update(message, embed, view):
                        await message.edit(embed=embed, view=view)
                    return message
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    pass
            message = await channel.send(
                embed=build_training_landing_embed(self.bot), view=TrainingPanelView()
            )
            await self.services.settings.upsert_panel(guild.id, "TRAINING", channel.id, message.id)
            return message

    async def publish_course_catalog(
        self,
        guild: discord.Guild,
        channel: discord.TextChannel,
        *,
        update_existing: bool = True,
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
                if update_existing and course_message_needs_update(message, embed, None):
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
        self,
        guild: discord.Guild,
        course_id: int,
        channel: discord.TextChannel,
        *,
        update_existing: bool = True,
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
                if update_existing and course_message_needs_update(message, embed, view):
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

    async def publish_configured_course_panels(
        self, guild: discord.Guild, *, update_existing: bool = True
    ) -> list[int]:
        published: list[int] = []
        for course in await self.services.training.catalog(guild.id):
            channel_id = course["panel_channel_id"] or course["source_channel_id"]
            channel = guild.get_channel(int(channel_id)) if channel_id else None
            if not isinstance(channel, discord.TextChannel):
                continue
            await self.publish_course_panel(
                guild, int(course["id"]), channel, update_existing=update_existing
            )
            published.append(int(course["id"]))
        return published

    async def refresh_intensive_message(self, guild: discord.Guild, session_id: int) -> None:
        row = await self.services.database.fetchone(
            "SELECT * FROM course_intensive_sessions WHERE guild_id=? AND id=?",
            (guild.id, session_id),
        )
        if not row or not row["channel_id"] or not row["message_id"]:
            return
        channel = guild.get_channel(int(row["channel_id"]))
        if not isinstance(channel, discord.TextChannel):
            return
        try:
            message = await channel.fetch_message(int(row["message_id"]))
            now = self.services.course_system.clock()
            await message.edit(
                embed=await build_intensive_embed(self.bot, guild.id, session_id),
                view=IntensiveSessionView(
                    session_id,
                    open_for_enrollment=row["status"] == "SCHEDULED"
                    and int(row["scheduled_at"]) > now,
                ),
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            LOGGER.exception("Falha ao atualizar o cartão do intensivão %s", session_id)

    async def publish_intensive_message(
        self, guild: discord.Guild, session_id: int
    ) -> discord.Message | None:
        row = await self.services.database.fetchone(
            "SELECT * FROM course_intensive_sessions WHERE guild_id=? AND id=?",
            (guild.id, session_id),
        )
        if row is None or row["message_id"] or row["status"] not in {"SCHEDULED", "COMPLETED"}:
            return None
        now = int(self.services.course_system.clock())
        timezone_name = await configured_course_timezone(self.services, guild.id)
        start, end = self._schedule_window(now, timezone_name)
        if not start <= int(row["scheduled_at"]) < end or course_class_day_has_elapsed(
            int(row["scheduled_at"]), now, timezone_name
        ):
            return None
        channel = await self._configured_surface(
            guild, "course_schedule_channel_id",
            ("📅・ᴄʀᴏɴᴏɢʀᴀᴍᴀ-ᴄᴜʀꜱᴏꜱ", "cronograma-cursos"),
        )
        if channel is None:
            channel = guild.get_channel(COURSE_ORPHAN_CLEANUP_CHANNEL_ID)
        if not isinstance(channel, discord.TextChannel):
            return None
        embed = await build_intensive_embed(self.bot, guild.id, session_id)
        message = None
        expected_footer = f"CHOQUE BGR  •  Intensivão #{session_id}"
        async for candidate in channel.history(limit=50):
            if self.bot.user and candidate.author.id == self.bot.user.id:
                if candidate.embeds and candidate.embeds[0].footer.text == expected_footer:
                    message = candidate
                    break
        if message is None:
            message = await channel.send(
                embed=embed,
                view=IntensiveSessionView(
                    session_id,
                    open_for_enrollment=row["status"] == "SCHEDULED"
                    and int(row["scheduled_at"]) > now,
                ),
                allowed_mentions=discord.AllowedMentions.none(),
            )
        await self.services.database.execute(
            """UPDATE course_intensive_sessions
               SET channel_id=?,message_id=?,updated_at=? WHERE guild_id=? AND id=?
                 AND message_id IS NULL""",
            (channel.id, message.id, now, guild.id, session_id),
        )
        return message

    async def reconcile_intensive_messages(
        self, guild: discord.Guild, *, publish: bool = True
    ) -> list[int]:
        """Keep one public card per active weekend session, with bounded writes."""
        now = int(self.services.course_system.clock())
        timezone_name = await configured_course_timezone(self.services, guild.id)
        start, end = self._schedule_window(now, timezone_name)
        rows = await self.services.course_system.intensive_sessions(
            guild.id, starts_at=start, ends_at=end
        )
        all_messages = await self.services.database.fetchall(
            """SELECT id,scheduled_at,status,channel_id,message_id
               FROM course_intensive_sessions WHERE guild_id=? AND message_id IS NOT NULL
               ORDER BY scheduled_at,id""",
            (guild.id,),
        )
        for row in all_messages:
            if (
                row["status"] in {"SCHEDULED", "COMPLETED"}
                and start <= int(row["scheduled_at"]) < end
                and not course_class_day_has_elapsed(int(row["scheduled_at"]), now, timezone_name)
            ):
                continue
            channel = guild.get_channel(int(row["channel_id"])) if row["channel_id"] else None
            if not isinstance(channel, discord.TextChannel):
                continue
            try:
                message = await channel.fetch_message(int(row["message_id"]))
                await message.delete()
            except discord.NotFound:
                pass
            except (discord.Forbidden, discord.HTTPException):
                LOGGER.exception("Falha ao retirar cartão antigo do intensivão %s", row["id"])
                break
            await self.services.database.execute(
                "UPDATE course_intensive_sessions SET message_id=NULL,updated_at=? WHERE id=?",
                (now, row["id"]),
            )
            return []  # never delete and publish in the same cycle
        if not publish:
            return []
        published: list[int] = []
        for row in rows:
            if row["status"] not in {"SCHEDULED", "COMPLETED"} or course_class_day_has_elapsed(
                int(row["scheduled_at"]), now, timezone_name
            ):
                continue
            if row["message_id"]:
                published.append(int(row["id"]))
                continue
            message = await TrainingCommands.publish_intensive_message(
                self, guild, int(row["id"])
            )
            if message is not None:
                published.append(int(row["id"]))
                break  # one new card per minute to avoid Discord rate limits
        return published

    async def publish_course_class_message(
        self,
        guild: discord.Guild,
        class_id: int,
        channel: discord.TextChannel | None = None,
        *,
        update_existing: bool = True,
    ) -> discord.Message | None:
        """Maintain the persistent operational message for one materialized class."""
        rows = await self.services.course_system.classes(guild.id, class_id=class_id, limit=1)
        row = rows[0] if rows else None
        if row is None:
            return None
        timezone_name = await configured_course_timezone(self.services, guild.id)
        now = int(self.services.course_system.clock())
        window_start, window_end = TrainingCommands._schedule_window(now, timezone_name)
        if (
            str(row["status"]) not in COURSE_SCHEDULED_STATUSES
            or not window_start <= int(row["scheduled_at"]) < window_end
            or course_class_day_has_elapsed(int(row["scheduled_at"]), now, timezone_name)
        ):
            await self._delete_course_class_message(guild, row)
            return None
        if row["extra"]:
            candidate = guild.get_channel(COURSE_ORPHAN_CLEANUP_CHANNEL_ID)
            channel = candidate if isinstance(candidate, discord.TextChannel) else None
            if channel is None:
                channel = await self._configured_surface(
                    guild,
                    "course_schedule_channel_id",
                    ("📅・ᴄʀᴏɴᴏɢʀᴀᴍᴀ-ᴄᴜʀꜱᴏꜱ", "cronograma-cursos"),
                )
            if channel is None:
                return None
            if row["message_id"] and int(row["channel_id"] or 0) != channel.id:
                await self._delete_course_class_message(guild, row)
                return None
        elif channel is None and row["channel_id"]:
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

        elapsed_day = course_class_day_has_elapsed(
            int(row["scheduled_at"]),
            now,
            timezone_name,
        )
        embed = await build_course_class_embed(
            self.bot, guild.id, int(class_id), elapsed_day=elapsed_day
        )
        status = str(row["status"])
        active = status not in {"COMPLETED", "CANCELLED"} and not elapsed_day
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
            # Startup/minute reconciliation must never edit an old card merely
            # because its persisted message id was missing.  Discord limits
            # edits to messages older than one hour; reusing the discovered
            # card and persisting its id is enough for the next pass.
            if update_existing and course_message_needs_update(message, embed, view):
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

    async def _schedule_target_channel_id(
        self, guild: discord.Guild, kind: str, row: object
    ) -> int | None:
        if kind == "regular" and TrainingCommands._row_value(row, "extra"):
            candidate = guild.get_channel(COURSE_ORPHAN_CLEANUP_CHANNEL_ID)
            if isinstance(candidate, discord.TextChannel):
                return candidate.id
            channel = await self._configured_surface(
                guild, "course_schedule_channel_id",
                ("📅・ᴄʀᴏɴᴏɢʀᴀᴍᴀ-ᴄᴜʀꜱᴏꜱ", "cronograma-cursos"),
            )
            return channel.id if isinstance(channel, discord.TextChannel) else None
        channel_id = TrainingCommands._row_value(row, "channel_id")
        if channel_id:
            candidate = guild.get_channel(int(channel_id))
            if isinstance(candidate, discord.TextChannel):
                return candidate.id
            if TrainingCommands._row_value(row, "message_id"):
                return None
        if kind == "regular" and not TrainingCommands._row_value(row, "extra"):
            course = await self.services.database.fetchone(
                """SELECT panel_channel_id,source_channel_id FROM course_catalog
                   WHERE guild_id=? AND id=?""",
                (guild.id, int(row["course_id"])),
            )
            configured = (course["panel_channel_id"] or course["source_channel_id"]) if course else None
            candidate = guild.get_channel(int(configured)) if configured else None
            return candidate.id if isinstance(candidate, discord.TextChannel) else None
        if kind == "regular":
            fallback = guild.get_channel(COURSE_ORPHAN_CLEANUP_CHANNEL_ID)
            if isinstance(fallback, discord.TextChannel):
                return fallback.id
        channel = await self._configured_surface(
            guild, "course_schedule_channel_id",
            ("📅・ᴄʀᴏɴᴏɢʀᴀᴍᴀ-ᴄᴜʀꜱᴏꜱ", "cronograma-cursos"),
        )
        if channel is None:
            channel = guild.get_channel(COURSE_ORPHAN_CLEANUP_CHANNEL_ID)
        return channel.id if isinstance(channel, discord.TextChannel) else None

    async def _delete_intensive_message(self, guild: discord.Guild, row: object) -> bool:
        channel_id = TrainingCommands._row_value(row, "channel_id")
        message_id = TrainingCommands._row_value(row, "message_id")
        if not channel_id or not message_id:
            return True
        channel = guild.get_channel(int(channel_id))
        if not isinstance(channel, discord.TextChannel):
            return False
        try:
            message = await channel.fetch_message(int(message_id))
            await message.delete()
        except discord.NotFound:
            pass
        except (discord.Forbidden, discord.HTTPException):
            LOGGER.exception("Falha ao remover cartão do intensivão %s", row["id"])
            return False
        await self.services.database.execute(
            """UPDATE course_intensive_sessions SET message_id=NULL,updated_at=?
               WHERE guild_id=? AND id=? AND message_id=?""",
            (self.services.course_system.clock(), guild.id, row["id"], message_id),
        )
        return True

    async def reconcile_course_schedule_messages(self, guild: discord.Guild) -> list[tuple[str, int]]:
        """Publish one missing card per cycle in one chronological queue."""
        now = int(self.services.course_system.clock())
        timezone_name = await configured_course_timezone(self.services, guild.id)
        start, end = self._schedule_window(now, timezone_name)
        cleanup_ok = await self._remove_course_messages_outside_week(
            guild, start=start, end=end, now_ms=now, timezone_name=timezone_name,
            stop_after_mutation=True,
        )
        if not cleanup_ok:
            return [("regular_cleanup", 0)]
        try:
            orphan_removed = await self._clean_orphan_course_cards(
                guild, start=start, end=end, now_ms=now, timezone_name=timezone_name
            )
            if orphan_removed:
                return [("orphan_removed", 0)]
        except Exception:
            LOGGER.exception("Falha na varredura limitada de cartões da guild %s", guild.id)
        regular = await self.services.course_system.classes(
            guild.id, starts_at=start, ends_at=end
        )
        intensive = await self.services.course_system.intensive_sessions(
            guild.id, starts_at=start, ends_at=end
        )
        targets = sorted(
            [
                ("regular", row) for row in regular
                if str(row["status"]) in COURSE_SCHEDULED_STATUSES
                and not course_class_day_has_elapsed(
                    int(row["scheduled_at"]), now, timezone_name
                )
            ] + [
                ("intensive", row) for row in intensive
                if str(row["status"]) in {"SCHEDULED", "COMPLETED"}
                and not course_class_day_has_elapsed(
                    int(row["scheduled_at"]), now, timezone_name
                )
            ],
            key=lambda target: (int(target[1]["scheduled_at"]), target[0], int(target[1]["id"])),
        )
        publishable = []
        for kind, row in targets:
            channel_id = await TrainingCommands._schedule_target_channel_id(
                self, guild, kind, row
            )
            if channel_id is not None:
                publishable.append((kind, row, channel_id))
        for kind, row, channel_id in publishable:
            if (
                kind == "regular"
                and row["extra"]
                and row["message_id"]
                and int(row["channel_id"] or 0) != channel_id
            ):
                removed = await TrainingCommands._delete_course_class_message(
                    self, guild, row
                )
                return [("removed" if removed else "blocked", int(row["id"]))]
        has_missing = False
        for index, (_kind, row, channel_id) in enumerate(publishable):
            if row["message_id"]:
                continue
            has_missing = True
            for later_kind, later_row, later_channel_id in publishable[index + 1:]:
                if not later_row["message_id"] or later_channel_id != channel_id:
                    continue
                if later_kind == "regular":
                    removed = await TrainingCommands._delete_course_class_message(
                        self, guild, later_row
                    )
                else:
                    removed = await TrainingCommands._delete_intensive_message(
                        self, guild, later_row
                    )
                if not removed:
                    LOGGER.warning(
                        "Reordenação adiada: cartão posterior %s #%s não removido",
                        later_kind, later_row["id"],
                    )
                return [("removed" if removed else "blocked", int(later_row["id"]))]
            break
        if not has_missing:
            last_message_by_channel: dict[int, int] = {}
            for kind, row, channel_id in publishable:
                message_id = int(row["message_id"])
                previous = last_message_by_channel.get(channel_id)
                if previous is not None and message_id <= previous:
                    if kind == "regular":
                        removed = await TrainingCommands._delete_course_class_message(self, guild, row)
                    else:
                        removed = await TrainingCommands._delete_intensive_message(self, guild, row)
                    return [("removed" if removed else "blocked", int(row["id"]))]
                last_message_by_channel[channel_id] = message_id
        for kind, row, _channel_id in publishable:
            if row["message_id"]:
                continue
            try:
                if kind == "regular":
                    message = await self.publish_course_class_message(
                        guild, int(row["id"]), update_existing=False
                    )
                else:
                    message = await TrainingCommands.publish_intensive_message(
                        self, guild, int(row["id"])
                    )
            except Exception:
                LOGGER.exception(
                    "Falha ao publicar cartão %s #%s na guild %s",
                    kind, row["id"], guild.id,
                )
                return [("publish_failed", int(row["id"]))]
            return [(kind if message is not None else "publish_skipped", int(row["id"]))]
        return []

    async def reconcile_course_class_messages(
        self, guild: discord.Guild, *, update_existing: bool = True
    ) -> list[int]:
        """Keep today and three future days in order, without edit floods."""
        now = int(self.services.course_system.clock())
        timezone_name = await configured_course_timezone(self.services, guild.id)
        start, end = self._schedule_window(now, timezone_name)
        try:
            rows = await self.services.course_system.classes(
                guild.id, starts_at=start, ends_at=end
            )
        except Exception:
            LOGGER.exception(
                "Falha ao buscar turmas para reconciliar mensagens operacionais na guild %s",
                guild.id,
            )
            return []
        targets = sorted(
            (
                row
                for row in rows
                if str(TrainingCommands._row_value(row, "status", "SCHEDULED"))
                in COURSE_SCHEDULED_STATUSES
                and not course_class_day_has_elapsed(
                    int(row["scheduled_at"]), now, timezone_name
                )
            ),
            key=lambda row: (int(row["scheduled_at"]), int(row["id"])),
        )
        signature = [
            {
                "id": int(row["id"]),
                "scheduled_at": int(row["scheduled_at"]),
            }
            for row in targets
        ]
        layout_key = "course_weekly_message_layout_v2"
        layout = await self.services.settings.get(guild.id, layout_key, {})
        local_day = datetime.fromtimestamp(
            now / 1000, course_timezone(timezone_name)
        ).date().isoformat()
        layout_changed = not isinstance(layout, dict) or (
            int(layout.get("week_start", 0)) != start
            or layout.get("signature") != signature
        )
        cleanup_ok = await self._remove_course_messages_outside_week(
            guild, start=start, end=end, now_ms=now, timezone_name=timezone_name
        )
        if not cleanup_ok:
            return []
        if not update_existing:
            try:
                await self._clean_orphan_course_cards(
                    guild, start=start, end=end, now_ms=now,
                    timezone_name=timezone_name,
                )
            except Exception:
                LOGGER.exception(
                    "Falha na varredura limitada de cartões de cursos da guild %s", guild.id
                )
        if not layout_changed and layout.get("local_day") == local_day and not update_existing:
            return [int(row["id"]) for row in targets]

        reconciled: list[int] = []
        published = 0
        for row in targets:
            elapsed_day = course_class_day_has_elapsed(
                int(row["scheduled_at"]), now, timezone_name
            )
            refresh_for_day_rollover = layout.get("local_day") != local_day and elapsed_day
            if (
                not update_existing
                and row["message_id"]
                and not refresh_for_day_rollover
            ):
                reconciled.append(int(row["id"]))
                continue
            if not update_existing and published >= COURSE_WEEKLY_PUBLISH_BATCH_SIZE:
                continue
            try:
                message = await self.publish_course_class_message(
                    guild,
                    int(row["id"]),
                    update_existing=update_existing or refresh_for_day_rollover,
                )
            except Exception:
                LOGGER.exception(
                    "Falha ao reconciliar a mensagem operacional da turma %s na guild %s",
                    row["id"],
                    guild.id,
                )
                continue
            if message is not None:
                published += 1
                reconciled.append(int(row["id"]))
        if len(reconciled) == len(targets):
            await self.services.settings.set(
                guild.id,
                layout_key,
                {
                    "week_start": start,
                    "week_end": end,
                    "local_day": local_day,
                    "signature": signature,
                },
                self.bot.user.id if self.bot.user else None,
            )
        return reconciled

    async def _delete_course_class_message(self, guild: discord.Guild, row: object) -> bool:
        message_id = self._row_value(row, "message_id")
        channel_id = self._row_value(row, "channel_id")
        if not message_id or not channel_id:
            return True
        channel = guild.get_channel(int(channel_id))
        if not isinstance(channel, discord.TextChannel):
            return False
        try:
            message = await channel.fetch_message(int(message_id))
            await message.delete()
        except discord.NotFound:
            pass
        except (discord.Forbidden, discord.HTTPException):
            LOGGER.exception(
                "Falha ao remover cartão antigo da turma %s na guild %s",
                self._row_value(row, "id"),
                guild.id,
            )
            return False
        await self.services.database.execute(
            "UPDATE course_classes SET message_id=NULL,updated_at=? WHERE guild_id=? AND id=?",
            (
                self.services.course_system.clock(),
                guild.id,
                int(self._row_value(row, "id")),
            ),
        )
        return True

    async def _remove_course_messages_outside_week(
        self,
        guild: discord.Guild,
        *,
        start: int,
        end: int,
        now_ms: int | None = None,
        timezone_name: str = "America/Sao_Paulo",
        stop_after_mutation: bool = False,
    ) -> bool:
        succeeded = True
        processed = 0
        # Do not use course_system.classes here: it filters out inactive
        # catalog entries, leaving their old Discord cards behind forever.
        rows = await self.services.database.fetchall(
            """SELECT c.id,c.status,c.scheduled_at,c.message_id,c.channel_id,
                      COALESCE(cc.active,0) AS course_active
               FROM course_classes c
               LEFT JOIN course_catalog cc ON cc.id=c.course_id
               WHERE c.guild_id=? AND c.message_id IS NOT NULL
               ORDER BY c.scheduled_at,c.id""",
            (guild.id,),
        )
        if now_ms is None:
            now_ms = int(self.services.course_system.clock())
        for row in rows:
            scheduled_at = int(row["scheduled_at"])
            available = (
                bool(row["course_active"])
                and str(TrainingCommands._row_value(row, "status", "SCHEDULED"))
                in COURSE_SCHEDULED_STATUSES
                and start <= scheduled_at < end
                and not course_class_day_has_elapsed(scheduled_at, now_ms, timezone_name)
            )
            if row["message_id"] and not available:
                if processed >= COURSE_WEEKLY_CLEANUP_BATCH_SIZE:
                    return False
                succeeded = await self._delete_course_class_message(guild, row) and succeeded
                processed += 1
                if stop_after_mutation:
                    return False
        return succeeded

    async def _clean_orphan_course_cards(
        self,
        guild: discord.Guild,
        *,
        start: int,
        end: int,
        now_ms: int,
        timezone_name: str = "America/Sao_Paulo",
        channel_id: int = COURSE_ORPHAN_CLEANUP_CHANNEL_ID,
    ) -> int:
        """Scan one page of the requested channel, removing at most one orphan."""
        if self.bot.user is None:
            return 0
        key = "course_orphan_card_scan_v1"
        saved = await self.services.settings.get(guild.id, key, {})
        cursor = saved if isinstance(saved, dict) else {}
        before_id = int(cursor.get("before_id") or 0) if cursor.get("channel_id") == channel_id else 0
        channel = guild.get_channel(channel_id)

        async def save_position(next_before_id: int | None) -> None:
            await self.services.settings.set(
                guild.id,
                key,
                {"channel_id": channel_id, "before_id": next_before_id},
                self.bot.user.id,
            )

        if not isinstance(channel, discord.TextChannel):
            return 0
        try:
            page = [
                message
                async for message in channel.history(
                    limit=25,
                    before=discord.Object(id=before_id) if before_id else None,
                )
            ]
        except discord.DiscordException:
            LOGGER.exception("Falha ao examinar cartões de cursos na guild %s", guild.id)
            return 0

        prefix = "CHOQUE BGR  •  Turma #"
        def class_id_from_bot_card(message: discord.Message) -> int | None:
            if message.author.id != self.bot.user.id or not message.embeds:
                return None
            footer = str(message.embeds[0].footer.text or "")
            class_suffix = footer.removeprefix(prefix)
            if footer.startswith(prefix) and class_suffix.isdecimal():
                return int(class_suffix)
            return None

        candidates: list[tuple[discord.Message, int]] = []
        for message in page:
            class_id = class_id_from_bot_card(message)
            if class_id is not None:
                candidates.append((message, class_id))
        rows = []
        if candidates:
            class_ids = sorted({class_id for _, class_id in candidates})
            placeholders = ",".join("?" for _ in class_ids)
            rows = await self.services.database.fetchall(
                """SELECT c.id,c.status,c.scheduled_at,c.message_id,c.channel_id,
                          COALESCE(cc.active,0) AS course_active
                   FROM course_classes c
                   LEFT JOIN course_catalog cc ON cc.id=c.course_id
                   WHERE c.guild_id=? AND c.id IN ("""
                + placeholders
                + ")",
                (guild.id, *class_ids),
            )
        by_id = {int(row["id"]): row for row in rows}
        page_message_ids = {int(message.id) for message in page}
        page_cards = {int(message.id): class_id for message, class_id in candidates}
        for message, class_id in candidates:
            row = by_id.get(class_id)
            available = bool(row) and (
                bool(row["course_active"])
                and str(row["status"]) in COURSE_SCHEDULED_STATUSES
                and start <= int(row["scheduled_at"]) < end
                and not course_class_day_has_elapsed(
                    int(row["scheduled_at"]), now_ms, timezone_name
                )
            )
            canonical_id = int(row["message_id"] or 0) if row else 0
            if available and canonical_id == message.id:
                continue
            if available and canonical_id and canonical_id != message.id:
                if canonical_id in page_message_ids:
                    if page_cards.get(canonical_id) != class_id:
                        canonical_id = 0
                else:
                    canonical_channel = guild.get_channel(int(row["channel_id"] or 0))
                    if not isinstance(canonical_channel, discord.TextChannel):
                        continue
                    try:
                        canonical_message = await canonical_channel.fetch_message(canonical_id)
                        if class_id_from_bot_card(canonical_message) != class_id:
                            canonical_id = 0
                    except discord.NotFound:
                        canonical_id = 0
                    except discord.DiscordException:
                        continue
            if available and not canonical_id:
                await self.services.database.execute(
                    """UPDATE course_classes
                       SET channel_id=?,message_id=?,updated_at=?
                       WHERE guild_id=? AND id=? AND message_id IS ?""",
                    (
                        channel_id, message.id, now_ms,
                        guild.id, class_id, row["message_id"],
                    ),
                )
                await save_position(message.id)
                return 0
            try:
                await message.delete()
            except discord.NotFound:
                pass
            except discord.DiscordException:
                LOGGER.exception(
                    "Falha ao remover cartão órfão da turma %s na guild %s",
                    class_id, guild.id,
                )
                continue
            if row and canonical_id == message.id:
                await self.services.database.execute(
                    """UPDATE course_classes SET message_id=NULL,updated_at=?
                       WHERE guild_id=? AND id=? AND message_id=?""",
                    (now_ms, guild.id, class_id, message.id),
                )
            await save_position(message.id)
            LOGGER.info("Cartão órfão removido da turma %s na guild %s", class_id, guild.id)
            return 1
        if page and len(page) == 25:
            await save_position(page[-1].id)
        else:
            await save_position(None)
        return 0

    @staticmethod
    def _week_window(
        now_ms: int, timezone_name: str = "America/Sao_Paulo"
    ) -> tuple[int, int]:
        timezone = course_timezone(timezone_name)
        current = datetime.fromtimestamp(now_ms / 1000, tz=timezone)
        start = current.replace(hour=0, minute=0, second=0, microsecond=0)
        start = start - timedelta(days=start.weekday())
        end = start + timedelta(days=7)
        return int(start.timestamp() * 1000), int(end.timestamp() * 1000)

    @staticmethod
    def _schedule_window(
        now_ms: int, timezone_name: str = "America/Sao_Paulo"
    ) -> tuple[int, int]:
        timezone = course_timezone(timezone_name)
        current = datetime.fromtimestamp(now_ms / 1000, tz=timezone)
        start = current.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=4)
        return int(start.timestamp() * 1000), int(end.timestamp() * 1000)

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

    async def publish_instructor_course_panel(
        self,
        guild: discord.Guild,
        channel: discord.TextChannel,
        *,
        update_existing: bool = True,
    ) -> discord.Message:
        start, end = self._week_window(self.services.course_system.clock())
        rows = await self.services.course_system.classes(guild.id, starts_at=start, ends_at=end)
        rows = [row for row in rows if str(row["status"]) not in {"COMPLETED", "CANCELLED"}]
        awaiting_primary = sum(not row["primary_instructor_id"] for row in rows)
        awaiting_auxiliary = sum(not row["auxiliary_instructor_id"] for row in rows)
        complete_staff = sum(
            bool(row["primary_instructor_id"] and row["auxiliary_instructor_id"]) for row in rows
        )
        links: list[str] = []
        for row in rows[:20]:
            label = f"{row['course_name']} · turma #{int(row['id'])}"
            details = (
                f"<t:{int(row['scheduled_at']) // 1000}:f> · "
                f"{course_class_status_label(str(row['status']))}"
            )
            if row["channel_id"] and row["message_id"]:
                links.append(
                    f"• [{label}](https://discord.com/channels/{guild.id}/"
                    f"{int(row['channel_id'])}/{int(row['message_id'])}) · {details}"
                )
            else:
                links.append(f"• {label} · {details} · `mensagem em sincronização`")
        link_chunks: list[str] = []
        current_links: list[str] = []
        for link in links:
            candidate = "\n".join([*current_links, link])
            if current_links and len(candidate) > 1000:
                link_chunks.append("\n".join(current_links))
                current_links = [link]
            else:
                current_links.append(link)
        if current_links:
            link_chunks.append("\n".join(current_links))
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
                f"**GESTÃO DE CURSOS · <t:{start // 1000}:d> → "
                f"<t:{(end - 1) // 1000}:d>**\n\n"
                "Esta central é apenas o ponto de controle. Cada turma possui sua própria "
                "mensagem operacional, sem repetir a grade completa aqui.\n\n"
                "**Equipe manual:** ninguém é escalado automaticamente. Instrutores e "
                "auxiliares escolhem uma vaga e usam **Assumir função** na mensagem da turma "
                "ou **Cursos para assumir** neste painel."
            ),
            color=0x2471A3,
        )
        embed.add_field(name="Turmas ativas", value=f"**{len(rows)}**", inline=True)
        embed.add_field(name="Equipe completa", value=f"**{complete_staff}**", inline=True)
        embed.add_field(
            name="Vagas abertas",
            value=(f"Instrutor: **{awaiting_primary}**\nAuxiliar: **{awaiting_auxiliary}**"),
            inline=True,
        )
        if link_chunks:
            for index, chunk in enumerate(link_chunks, start=1):
                embed.add_field(
                    name=(
                        "Mensagens individuais"
                        if index == 1
                        else f"Mensagens individuais · continuação {index}"
                    ),
                    value=chunk,
                    inline=False,
                )
        else:
            embed.add_field(
                name="Mensagens individuais",
                value="Nenhuma turma ativa nesta semana.",
                inline=False,
            )
        embed.set_footer(text="CHOQUE BGR  •  Seleção manual  •  Uma mensagem por turma")
        view = CourseInstructorCentralView()
        allowed_mentions = discord.AllowedMentions(users=True, roles=True)
        if message:
            if update_existing and course_message_needs_update(message, embed, view):
                await message.edit(embed=embed, view=view, allowed_mentions=allowed_mentions)
        else:
            message = await channel.send(
                embed=embed,
                view=view,
                allowed_mentions=allowed_mentions,
            )
        await self.services.database.execute(
            "INSERT INTO course_panel_sync(guild_id,instructor_channel_id,instructor_message_id,last_instructor_sync_at,instructor_status) VALUES(?,?,?,?,?) ON CONFLICT(guild_id) DO UPDATE SET instructor_channel_id=excluded.instructor_channel_id,instructor_message_id=excluded.instructor_message_id,last_instructor_sync_at=excluded.last_instructor_sync_at,instructor_status='SYNCED'",
            (guild.id, channel.id, message.id, self.services.course_system.clock(), "SYNCED"),
        )
        return message

    async def publish_instructor_roster_panel(
        self,
        guild: discord.Guild,
        channel: discord.TextChannel | None = None,
        *,
        update_existing: bool = True,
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
               WHERE i.guild_id=? AND i.active=1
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
            if update_existing and course_message_needs_update(message, embed, None):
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

    async def reconcile_instructor_roster(
        self, guild: discord.Guild, *, update_existing: bool = True
    ) -> bool:
        """Retry the durable roster projection without stopping the scheduler."""
        try:
            return (
                await self.publish_instructor_roster_panel(guild, update_existing=update_existing)
                is not None
            )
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

    def schedule_course_surface_refresh(
        self, guild: discord.Guild, *, class_id: int | None = None
    ) -> None:
        self._course_surface_queue.schedule(guild, class_id=class_id)

    async def refresh_course_surfaces(
        self, guild: discord.Guild, *, class_ids: tuple[int, ...] | None = None
    ) -> None:
        """Refresh the individual course surfaces after an operational change."""
        # A class action must not re-edit every old Discord card. Only its
        # changed class needs an operational projection; full reconciliations
        # remain available for non-interactive administrative maintenance.
        if class_ids is None:
            await self.reconcile_course_schedule_messages(guild)
        else:
            class_error: Exception | None = None
            for class_id in class_ids:
                try:
                    await self.publish_course_class_message(guild, class_id)
                except Exception as exc:
                    LOGGER.exception(
                        "Falha ao atualizar cartão da turma %s na guild %s", class_id, guild.id
                    )
                    if class_error is None:
                        class_error = exc
        instructor = await self._configured_surface(
            guild, "course_instructor_channel_id", ("🧑‍🏫・ᴘᴀɪɴᴇʟ", "painel-instrutores")
        )
        if instructor:
            await self.publish_instructor_course_panel(guild, instructor)
        await self.publish_instructor_roster_panel(guild)
        await self.dispatch_course_notifications(guild)
        if class_ids is not None and class_error is not None:
            raise class_error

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
            affected_class_ids = await affected_course_class_ids(
                self.services.database,
                member.guild.id,
                int(profile["id"]),
                self.services.course_system.clock(),
            )
            await self.services.course_system.deactivate_instructor(
                member.guild.id,
                int(profile["id"]),
                self.bot.user.id if self.bot.user else 0,
                reason="Saída automática do servidor Discord",
            )
        except Exception:
            LOGGER.exception("Falha ao remover instrutor ausente da guild %s", member.guild.id)
            return
        if affected_class_ids:
            for class_id in affected_class_ids:
                self.schedule_course_surface_refresh(member.guild, class_id=class_id)
        else:
            self.schedule_course_surface_refresh(member.guild)

    async def reconcile_departed_instructors(self, guild: discord.Guild) -> list[dict[str, object]]:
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
            _course_diagnostic_checkpoint("on_ready.start", guild.id)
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
            _course_diagnostic_checkpoint("on_ready.staff", guild.id)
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
                    await self.publish_or_refresh(guild, channel, update_existing=False)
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
                    await self.publish_course_catalog(guild, catalog_channel, update_existing=False)
                except discord.DiscordException:
                    pass
            try:
                await self.publish_configured_course_panels(guild, update_existing=False)
            except discord.DiscordException:
                pass
            # The minute worker reconciles at a bounded rate. Startup already
            # performs several Discord operations; do not add a bulk card pass.
            instructor_channel = await self._configured_surface(
                guild, "course_instructor_channel_id", ("🧑‍🏫・ᴘᴀɪɴᴇʟ", "painel-instrutores")
            )
            if instructor_channel:
                try:
                    await self.publish_instructor_course_panel(
                        guild, instructor_channel, update_existing=False
                    )
                except discord.DiscordException:
                    pass
            await self.reconcile_instructor_roster(guild, update_existing=False)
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
            _course_diagnostic_checkpoint("on_ready.end", guild.id)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(TrainingCommands(bot))


if TYPE_CHECKING:
    from choque.bot import ChoqueBot
