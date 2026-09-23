from __future__ import annotations

import asyncio
import logging
import unicodedata
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, cast
from zoneinfo import ZoneInfo

import discord
from discord.ext import commands, tasks

from choque.effective_management import PERIOD_LABELS
from choque.embeds import branded_embed
from choque.errors import NotFoundError, PermissionDenied, ValidationError
from choque.time_utils import discord_timestamp, format_duration
from cogs.config_ui import respond_error

MANAGEMENT_CHANNEL_ID = 1548309456520085574
PANEL_TYPE = "EFFECTIVE_MANAGEMENT"
PAGE_SIZE = 10
REFRESH_DEBOUNCE_SECONDS = 5
LOGGER = logging.getLogger(__name__)

SORT_LABELS = {
    "hours_desc": "Mais horas",
    "hours_asc": "Menos horas",
    "name_asc": "Nome A-Z",
    "name_desc": "Nome Z-A",
    "recent_desc": "Mais ativos recentemente",
    "inactive_desc": "Mais tempo sem atividade",
}

ACTIVITY_FILTERS = {"alta": "high", "media": "medium", "baixa": "low", "sem": "none"}
PROGRESSION_FILTERS = {
    "atingido": "met",
    "proximo": "near",
    "abaixo": "below",
    "nao aplicavel": "not_applicable",
}
TREND_FILTERS = {"crescendo": "increasing", "estavel": "stable", "caindo": "decreasing"}


def _normalized_filter(value: str) -> str:
    plain = unicodedata.normalize("NFKD", value.strip()).encode("ascii", "ignore").decode()
    return " ".join(plain.casefold().split())


def _optional_filter(value: str, choices: dict[str, str], label: str) -> str | None:
    normalized = _normalized_filter(value)
    if not normalized:
        return None
    selected = choices.get(normalized)
    if selected is None:
        raise ValidationError(f"Filtro de {label} inválido. Use: {', '.join(choices)}.")
    return selected


def get_bot(interaction: discord.Interaction) -> ChoqueBot:
    return cast("ChoqueBot", interaction.client)


async def require_activity_view(interaction: discord.Interaction) -> discord.Member:
    if not interaction.guild or not isinstance(interaction.user, discord.Member):
        raise ValidationError("Use este painel dentro do servidor.")
    bot = get_bot(interaction)
    await bot.services.modules.require_enabled(interaction.guild.id, "ACTIVITY")
    if not await bot.services.permissions.has(interaction.user, "activity.view.all"):
        raise PermissionDenied("Você não possui permissão para consultar o quadro do efetivo.")
    return interaction.user


async def require_activity_admin(interaction: discord.Interaction) -> discord.Member:
    member = await require_activity_view(interaction)
    if not await get_bot(interaction).services.permissions.has(member, "activity.manage"):
        raise PermissionDenied("Esta informação é exclusiva do comando.")
    return member


class EffectiveErrorView(discord.ui.View):
    async def on_error(
        self,
        interaction: discord.Interaction,
        error: Exception,
        item: discord.ui.Item[discord.ui.View],
    ) -> None:
        await respond_error(interaction, error)


def _ranking_line(row: dict[str, object]) -> str:
    position = int(row["position"])
    prefix = {1: "🥇", 2: "🥈", 3: "🥉"}.get(position, f"`{position:02d}.`")
    open_marker = " • `EM ANDAMENTO`" if row["has_open_shift"] else ""
    return (
        f"{prefix} <@{int(row['discord_id'])}> — "
        f"**{format_duration(int(row['total_ms']))}**{open_marker}"
    )


async def build_ranking_embed(
    bot: ChoqueBot,
    guild: discord.Guild,
    *,
    period: str = "week",
    sort: str = "hours_desc",
    page: int = 0,
    start_date: str | None = None,
    end_date: str | None = None,
    public: bool = False,
) -> tuple[discord.Embed, int, int]:
    result = await bot.services.effective_management.ranking(
        guild.id,
        period=period,
        sort=sort,
        page=page,
        page_size=PAGE_SIZE,
        start_date=start_date,
        end_date=end_date,
    )
    window = result["window"]
    summary = result["summary"]
    entries = result["entries"]
    title = "🕐 Gestão do Efetivo • CHOQUE"
    description = "\n".join(_ranking_line(row) for row in entries)
    if not description:
        description = "Nenhum membro elegível encontrado."
    embed = branded_embed(
        bot.config.branding,
        title=title,
        description=(
            f"**Período:** {window.label}\n"
            f"**Ordenação:** {SORT_LABELS.get(sort, sort)}\n\n"
            f"{description}"
        ),
    )
    embed.add_field(name="Efetivo", value=f"**{summary['member_count']}**")
    embed.add_field(name="Com atividade", value=f"**{summary['active_member_count']}**")
    embed.add_field(name="Sem atividade", value=f"**{summary['inactive_member_count']}**")
    embed.add_field(name="Total", value=f"**{format_duration(int(summary['total_ms']))}**")
    embed.add_field(name="Média", value=f"**{format_duration(int(summary['average_ms']))}**")
    embed.add_field(name="Mediana", value=f"**{format_duration(int(summary['median_ms']))}**")
    warning = (
        "Painel informativo: promoção, rebaixamento, advertência ou desligamento "
        "sempre dependem de decisão humana."
    )
    embed.add_field(name="Decisão do comando", value=warning, inline=False)
    suffix = " • visão pública" if public else " • consulta privada"
    timezone_name = str(await bot.services.settings.get(guild.id, "timezone"))
    updated_at = datetime.fromtimestamp(
        int(summary["updated_at"]) / 1000, ZoneInfo(timezone_name)
    ).strftime("%H:%M")
    embed.set_footer(
        text=(
            f"Página {int(result['page']) + 1}/{result['page_count']} • "
            f"Atualizado {updated_at}"
            f"{suffix}"
        )
    )
    return embed, int(result["page_count"]), int(result["page"])


async def build_position_embed(
    bot: ChoqueBot,
    guild: discord.Guild,
    discord_id: int,
    *,
    period: str,
    start_date: str | None = None,
    end_date: str | None = None,
) -> discord.Embed:
    data = await bot.services.effective_management.position(
        guild.id,
        discord_id,
        period=period,
        start_date=start_date,
        end_date=end_date,
    )
    row = data["member"]
    embed = branded_embed(
        bot.config.branding,
        title="📍 Sua posição",
        description=(
            f"<@{discord_id}>\n\n"
            f"🏆 **#{row['position']} de {data['total_members']}**\n"
            f"⏱️ **{format_duration(int(row['total_ms']))}**\n"
            f"📅 {data['window'].label}"
        ),
    )
    if data["ahead"]:
        embed.add_field(
            name="Próxima posição",
            value=(
                f"Faltam **{format_duration(int(data['gap_ms']))}** para igualar "
                f"<@{int(data['ahead']['discord_id'])}>."
            ),
            inline=False,
        )
    else:
        embed.add_field(name="Destaque", value="Você ocupa a primeira posição.", inline=False)
    return embed


async def _period_total(
    bot: ChoqueBot, guild_id: int, discord_id: int, period: str
) -> dict[str, object]:
    return await bot.services.effective_management.position(
        guild_id, discord_id, period=period
    )


async def build_member_profile_embed(
    bot: ChoqueBot,
    guild: discord.Guild,
    discord_id: int,
    *,
    administrative: bool,
) -> discord.Embed:
    today, week, seven, thirty, month, overall = await asyncio.gather(
        *(
            _period_total(bot, guild.id, discord_id, period)
            for period in ("today", "week", "7d", "30d", "month", "all")
        )
    )
    career = await bot.services.career.career_summary(guild.id, discord_id)
    consistency = await bot.services.effective_management.member_consistency(
        guild.id, discord_id, days=30
    )
    timezone_name = str(await bot.services.settings.get(guild.id, "timezone"))
    current_date = datetime.fromtimestamp(
        bot.services.effective_management.clock() / 1000, ZoneInfo(timezone_name)
    ).date()
    previous_start = (current_date - timedelta(days=14)).strftime("%d/%m/%Y")
    previous_end = (current_date - timedelta(days=8)).strftime("%d/%m/%Y")
    previous_seven = await bot.services.effective_management.position(
        guild.id,
        discord_id,
        period="custom",
        start_date=previous_start,
        end_date=previous_end,
    )
    profile = career["profile"]
    progression = career["next_progression"]
    last_activity = int(
        overall["member"]["last_shift_at"]
        or profile["last_activity_at"]
        or profile["joined_at"]
    )
    inactivity_ms = max(0, bot.services.effective_management.clock() - last_activity)
    total_30 = int(thirty["member"]["total_ms"])
    average_30 = int(thirty["summary"]["average_ms"])
    current_seven_ms = int(seven["member"]["total_ms"])
    previous_seven_ms = int(previous_seven["member"]["total_ms"])
    if previous_seven_ms:
        trend_percent = round((current_seven_ms - previous_seven_ms) * 100 / previous_seven_ms)
        trend_icon = "📈" if trend_percent > 10 else "📉" if trend_percent < -10 else "➡️"
        trend_text = f"{trend_icon} {trend_percent:+d}% em relação aos 7 dias anteriores"
    elif current_seven_ms:
        trend_text = "📈 Retomada de atividade após período sem horas"
    else:
        trend_text = "➡️ Sem variação mensurável"

    if int(overall["member"]["total_ms"]) == 0:
        status = "⚪ Sem dados suficientes"
    elif inactivity_ms >= 14 * 86_400_000 or total_30 == 0:
        status = "🔴 Inatividade"
    elif progression and int(career["valid_hours_ms"]) >= int(progression["target_total_ms"]):
        status = "🟢 Horas atingidas — promoção automática depende dos demais requisitos"
    elif (
        progression
        and int(progression["target_total_ms"]) > 0
        and int(career["valid_hours_ms"]) * 100
        >= int(progression["target_total_ms"]) * 90
    ):
        status = "🟡 Próximo dos requisitos"
    elif average_30 and total_30 < average_30:
        status = "🟠 Atividade abaixo da média"
    else:
        status = "🟢 Atividade regular para análise"

    embed = branded_embed(
        bot.config.branding,
        title=f"👤 Ficha do membro • {profile['mta_nick']}",
        description=(
            f"<@{discord_id}> • **{profile['rank_name'] or 'Sem patente'}** • "
            f"ID `{profile['character_id'] or '—'}`\n\n"
            f"**Status informativo:** {status}"
        ),
    )
    embed.add_field(
        name="📊 Atividade",
        value=(
            f"Hoje: **{format_duration(int(today['member']['total_ms']))}**\n"
            f"Esta semana: **{format_duration(int(week['member']['total_ms']))}** "
            f"(#{week['member']['position']})\n"
            f"Últimos 7 dias: **{format_duration(int(seven['member']['total_ms']))}**\n"
            f"Últimos 30 dias: **{format_duration(total_30)}**\n"
            f"Este mês: **{format_duration(int(month['member']['total_ms']))}** "
            f"(#{month['member']['position']})\n"
            f"Média semanal (30d): **{format_duration(total_30 * 7 // 30)}**\n"
            f"Geral: **{format_duration(int(overall['member']['total_ms']))}**"
        ),
        inline=False,
    )
    if progression:
        target = int(progression["target_total_ms"])
        completed = int(career["valid_hours_ms"])
        remaining = max(0, target - completed)
        percent = min(100, completed * 100 // target) if target else 100
        blocks = min(10, percent // 10)
        progress = "█" * blocks + "░" * (10 - blocks)
        embed.add_field(
            name="🎖️ Progressão",
            value=(
                f"Atual: **{profile['rank_name']}** → Próxima: **{progression['next_rank_name']}**\n"
                f"Necessário: **{format_duration(target)}** • Cumprido: "
                f"**{format_duration(completed)}**\n"
                f"Restante: **{format_duration(remaining)}**\n"
                f"`{progress}` **{percent}%**\n"
                f"Na patente desde {discord_timestamp(int(profile['rank_since']), 'R')}"
            ),
            inline=False,
        )
    else:
        embed.add_field(
            name="🎖️ Progressão",
            value=(
                "Sem etapa automática aplicável. Movimentações permanecem sob análise humana "
                "do comando e não exigem cursos removidos das regras atuais."
            ),
            inline=False,
        )
    embed.add_field(
        name="📅 Consistência • 30 dias",
        value=(
            f"Dias ativos: **{consistency['active_days']}/30**\n"
            f"Sequência atual: **{consistency['current_streak']} dia(s)**\n"
            f"Maior sequência: **{consistency['longest_streak']} dia(s)**\n"
            f"Média por dia ativo: "
            f"**{format_duration(int(consistency['average_per_active_day_ms']))}**\n"
            f"Tendência: **{trend_text}**"
        ),
        inline=False,
    )
    embed.add_field(
        name="🕐 Última atividade",
        value=(
            f"{discord_timestamp(last_activity, 'F')}\n"
            f"Sem atividade há **{format_duration(inactivity_ms)}**"
        ),
        inline=False,
    )
    if administrative:
        history, records = await asyncio.gather(
            bot.services.personnel.career_history(guild.id, discord_id, limit=3),
            bot.services.effective_management.administrative_summary(guild.id, discord_id),
        )
        history_lines = [
            f"{discord_timestamp(int(row['created_at']), 'd')} • "
            f"{row['from_rank_name'] or '—'} → **{row['to_rank_name']}**"
            for row in history
        ]
        embed.add_field(
            name="🔒 Registros do comando",
            value=(
                f"Advertências ativas: **{records['active_warnings']}**\n"
                f"Punições nos últimos 30 dias: **{records['recent_punishments']}**\n"
                f"Afastamentos ativos: **{records['active_absences']}**\n"
                f"Ocorrências abertas: **{records['open_occurrences']}**\n"
                f"Blacklist ativa: **{records['active_blacklists']}**\n"
                f"Observações registradas: **{records['observations']}**\n\n"
                + ("\n".join(history_lines) if history_lines else "Sem movimentações registradas.")
            ),
            inline=False,
        )
    embed.set_footer(
        text="Ficha informativa • a progressão automática segue as regras da carreira"
    )
    return embed


async def build_command_overview_embed(bot: ChoqueBot, guild: discord.Guild) -> discord.Embed:
    overview = await bot.services.effective_management.command_overview(guild.id)
    summary = overview["summary"]
    embed = branded_embed(
        bot.config.branding,
        title="📊 Visão do Comando • Efetivo",
        description="Indicadores objetivos para triagem. Nenhum resultado executa punição ou movimentação.",
    )
    embed.add_field(name="Efetivo", value=f"**{summary['member_count']}**")
    embed.add_field(name="Atividade regular", value=f"**{overview['regular_activity']}**")
    embed.add_field(name="Baixa atividade", value=f"**{overview['low_activity']}**")
    embed.add_field(name="Sem horas na semana", value=f"**{overview['inactive']}**")
    embed.add_field(
        name="Horas atingidas p/ análise", value=f"**{overview['requirement_met']}**"
    )
    embed.add_field(name="Próximos do requisito", value=f"**{overview['near_requirement']}**")
    embed.add_field(name="Atividade aumentando", value=f"**{overview['increasing']}**")
    embed.add_field(name="Atividade diminuindo", value=f"**{overview['decreasing']}**")
    embed.add_field(name="Horas da semana", value=format_duration(int(summary["total_ms"])))
    embed.add_field(name="Média semanal", value=format_duration(int(summary["average_ms"])))
    embed.set_footer(
        text=(
            "Regular = na média semanal ou acima; baixa = abaixo da média e acima de zero; "
            "tendência = variação superior a 10%. Requisitos exigem decisão humana."
        )
    )
    return embed


async def build_activity_history_embed(
    bot: ChoqueBot, guild: discord.Guild, discord_id: int
) -> discord.Embed:
    timezone_name = str(await bot.services.settings.get(guild.id, "timezone"))
    zone = ZoneInfo(timezone_name)
    today = datetime.fromtimestamp(
        bot.services.effective_management.clock() / 1000, zone
    ).date()
    current_week_start = today - timedelta(days=today.weekday())
    periods: list[tuple[str, str, str]] = []
    for index in range(4):
        start = current_week_start - timedelta(days=7 * index)
        end = min(today, start + timedelta(days=6)) if index == 0 else start + timedelta(days=6)
        label = "Semana atual" if index == 0 else f"{index} semana(s) atrás"
        periods.append((label, start.strftime("%d/%m/%Y"), end.strftime("%d/%m/%Y")))
    values = await asyncio.gather(
        *(
            bot.services.effective_management.position(
                guild.id,
                discord_id,
                period="custom",
                start_date=start,
                end_date=end,
            )
            for _, start, end in periods
        )
    )
    lines = [
        f"**{label}:** {format_duration(int(value['member']['total_ms']))}"
        for (label, _, _), value in zip(periods, values, strict=True)
    ]
    current = int(values[0]["member"]["total_ms"])
    previous = int(values[1]["member"]["total_ms"])
    if previous:
        change = round((current - previous) * 100 / previous)
        trend = "aumentando" if change > 10 else "reduzindo" if change < -10 else "estável"
        comparison = f"{change:+d}% • atividade **{trend}**"
    elif current:
        comparison = "Retomada de atividade nesta semana"
    else:
        comparison = "Sem variação mensurável"
    embed = branded_embed(
        bot.config.branding,
        title="📊 Histórico recente de atividade",
        description="\n".join(lines),
    )
    embed.add_field(name="Tendência", value=comparison, inline=False)
    embed.set_footer(text="Comparação objetiva de horas válidas; não gera decisão automática")
    return embed


async def build_administrative_history_embed(
    bot: ChoqueBot, guild: discord.Guild, discord_id: int
) -> discord.Embed:
    rows = await bot.services.database.fetchall(
        """
        SELECT kind, occurred_at, reason FROM (
            SELECT 'PUNIÇÃO • ' || punishment_type AS kind,
                   created_at AS occurred_at, reason
            FROM punishments
            WHERE guild_id=? AND discord_id=?
            UNION ALL
            SELECT 'AFASTAMENTO • ' || status AS kind,
                   submitted_at AS occurred_at, reason
            FROM absence_requests
            WHERE guild_id=? AND discord_id=?
            UNION ALL
            SELECT 'OCORRÊNCIA • ' || status AS kind,
                   created_at AS occurred_at, description AS reason
            FROM disciplinary_occurrences
            WHERE guild_id=? AND discord_id=?
            UNION ALL
            SELECT 'BLACKLIST • ' || status AS kind,
                   created_at AS occurred_at, reason
            FROM member_blacklists
            WHERE guild_id=? AND discord_id=?
        ) records
        ORDER BY occurred_at DESC
        LIMIT 15
        """,
        (
            guild.id,
            discord_id,
            guild.id,
            discord_id,
            guild.id,
            discord_id,
            guild.id,
            discord_id,
        ),
    )
    lines = [
        f"{discord_timestamp(int(row['occurred_at']), 'd')} • **{row['kind']}**\n"
        f"{str(row['reason'])[:180]}"
        for row in rows
    ]
    return branded_embed(
        bot.config.branding,
        title="🔒 Histórico administrativo",
        description="\n\n".join(lines) or "Nenhum registro administrativo localizado.",
    )


async def build_attention_embed(
    bot: ChoqueBot,
    guild: discord.Guild,
    *,
    inactivity_days: int | None = None,
    zero_period: str | None = None,
) -> discord.Embed:
    rows = await bot.services.effective_management.attention(
        guild.id,
        inactivity_days=inactivity_days,
        zero_period=zero_period,
    )
    label = (
        f"{inactivity_days}+ dias sem atividade"
        if inactivity_days is not None
        else f"Zero horas em {PERIOD_LABELS[zero_period or '30d'].lower()}"
    )
    lines = [
        f"<@{int(row['discord_id'])}> • **{row['days_inactive']} dia(s)** • "
        f"{format_duration(int(row['total_ms']))}"
        for row in rows[:25]
    ]
    embed = branded_embed(
        bot.config.branding,
        title=f"⚠️ Atenção • {label}",
        description="\n".join(lines) or "Nenhum membro nessa faixa.",
    )
    embed.set_footer(
        text=f"{len(rows)} resultado(s) • fatos para análise humana, sem rebaixamento automático"
    )
    return embed


async def build_command_filter_embed(
    bot: ChoqueBot,
    guild: discord.Guild,
    *,
    rank: str | None,
    activity: str | None,
    progression: str | None,
    trend: str | None,
) -> discord.Embed:
    rows = await bot.services.effective_management.filter_command_members(
        guild.id,
        rank=rank,
        activity=activity,
        progression=progression,
        trend=trend,
    )
    activity_labels = {"high": "alta", "medium": "média", "low": "baixa", "none": "sem"}
    trend_labels = {"increasing": "📈", "stable": "➡️", "decreasing": "📉"}
    progression_labels = {
        "met": "requisito atingido",
        "near": "próximo",
        "below": "abaixo",
        "not_applicable": "sem regra",
    }
    lines = [
        f"<@{int(row['discord_id'])}> • **{row['rank_name']}** • "
        f"{format_duration(int(row['total_ms']))} • "
        f"{activity_labels[str(row['activity_level'])]} • "
        f"{trend_labels[str(row['trend'])]} • {progression_labels[str(row['progression'])]}"
        for row in rows[:25]
    ]
    embed = branded_embed(
        bot.config.branding,
        title="🧭 Filtros administrativos do efetivo",
        description="\n".join(lines) or "Nenhum membro corresponde aos filtros informados.",
    )
    embed.set_footer(text=f"{len(rows)} resultado(s) • máximo de 25 exibidos • decisão humana")
    return embed


class EffectiveMainView(EffectiveErrorView):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Ver ranking",
        emoji="🏆",
        style=discord.ButtonStyle.primary,
        custom_id="choque:effective:ranking:v1",
    )
    async def ranking(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        actor = await require_activity_view(interaction)
        embed, pages, page = await build_ranking_embed(
            get_bot(interaction), actor.guild, period="week", page=0
        )
        await interaction.edit_original_response(
            embed=embed,
            view=EffectiveSessionView(actor.id, "week", "hours_desc", page, pages),
        )

    @discord.ui.button(
        label="Período",
        emoji="📅",
        style=discord.ButtonStyle.secondary,
        custom_id="choque:effective:period:v1",
    )
    async def period(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            raise ValidationError("Use este painel dentro do servidor.")
        actor = interaction.user
        await interaction.response.send_message(
            content="Escolha o período da sua consulta privada.",
            view=EffectivePeriodView(actor.id, "hours_desc"),
            ephemeral=True,
        )

    @discord.ui.button(
        label="Buscar membro",
        emoji="🔎",
        style=discord.ButtonStyle.secondary,
        custom_id="choque:effective:search:v1",
    )
    async def search(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            raise ValidationError("Use este painel dentro do servidor.")
        actor = interaction.user
        await interaction.response.send_modal(MemberSearchModal(actor.id))

    @discord.ui.button(
        label="Minha posição",
        emoji="📍",
        style=discord.ButtonStyle.success,
        custom_id="choque:effective:position:v1",
    )
    async def position(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        actor = await require_activity_view(interaction)
        await interaction.edit_original_response(
            embed=await build_position_embed(
                get_bot(interaction), actor.guild, actor.id, period="week"
            ),
        )

    @discord.ui.button(
        label="Visão do Comando",
        emoji="🛡️",
        style=discord.ButtonStyle.danger,
        custom_id="choque:effective:command:v1",
    )
    async def command(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        actor = await require_activity_admin(interaction)
        await interaction.edit_original_response(
            embed=await build_command_overview_embed(get_bot(interaction), actor.guild),
            view=CommandOverviewView(actor.id),
        )


class CommandOverviewView(EffectiveErrorView):
    def __init__(self, owner_id: int) -> None:
        super().__init__(timeout=300)
        self.owner_id = owner_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Esta visão pertence a outro usuário.", ephemeral=True
            )
            return False
        return True

    async def show(
        self,
        interaction: discord.Interaction,
        *,
        inactivity_days: int | None = None,
        zero_period: str | None = None,
    ) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        await require_activity_admin(interaction)
        await interaction.edit_original_response(
            embed=await build_attention_embed(
                get_bot(interaction),
                interaction.guild,
                inactivity_days=inactivity_days,
                zero_period=zero_period,
            ),
        )

    @discord.ui.button(label="3+ dias", emoji="⚠️", style=discord.ButtonStyle.secondary)
    async def three_days(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self.show(interaction, inactivity_days=3)

    @discord.ui.button(label="7+ dias", emoji="🟠", style=discord.ButtonStyle.secondary)
    async def seven_days(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self.show(interaction, inactivity_days=7)

    @discord.ui.button(label="14+ dias", emoji="🔴", style=discord.ButtonStyle.secondary)
    async def fourteen_days(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self.show(interaction, inactivity_days=14)

    @discord.ui.button(label="30+ dias", emoji="⛔", style=discord.ButtonStyle.secondary)
    async def thirty_days(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self.show(interaction, inactivity_days=30)

    @discord.ui.button(label="Sem horas hoje", emoji="0️⃣", style=discord.ButtonStyle.primary)
    async def zero_today(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self.show(interaction, zero_period="today")

    @discord.ui.button(label="0h em 7 dias", emoji="7️⃣", style=discord.ButtonStyle.primary)
    async def zero_seven(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self.show(interaction, zero_period="7d")

    @discord.ui.button(label="0h em 30 dias", emoji="📅", style=discord.ButtonStyle.primary)
    async def zero_thirty(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self.show(interaction, zero_period="30d")

    @discord.ui.button(
        label="Filtros avançados", emoji="🧭", style=discord.ButtonStyle.success, row=2
    )
    async def advanced_filters(
        self, interaction: discord.Interaction, _: discord.ui.Button
    ) -> None:
        await interaction.response.send_modal(CommandFiltersModal(self.owner_id))


class CommandFiltersModal(discord.ui.Modal, title="Filtros do comando"):
    rank = discord.ui.TextInput(
        label="Patente (opcional)", placeholder="Ex.: Cabo", required=False, max_length=50
    )
    activity = discord.ui.TextInput(
        label="Atividade (opcional)",
        placeholder="alta, media, baixa ou sem",
        required=False,
        max_length=15,
    )
    progression = discord.ui.TextInput(
        label="Progressão (opcional)",
        placeholder="atingido, proximo, abaixo ou nao aplicavel",
        required=False,
        max_length=20,
    )
    trend = discord.ui.TextInput(
        label="Tendência (opcional)",
        placeholder="crescendo, estavel ou caindo",
        required=False,
        max_length=15,
    )

    def __init__(self, owner_id: int) -> None:
        super().__init__()
        self.owner_id = owner_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.owner_id:
            raise PermissionDenied("Estes filtros pertencem a outro usuário.")
        await interaction.response.defer(ephemeral=True, thinking=True)
        actor = await require_activity_admin(interaction)
        rank = str(self.rank.value).strip() or None
        activity = _optional_filter(str(self.activity.value), ACTIVITY_FILTERS, "atividade")
        progression = _optional_filter(
            str(self.progression.value), PROGRESSION_FILTERS, "progressão"
        )
        trend = _optional_filter(str(self.trend.value), TREND_FILTERS, "tendência")
        await interaction.edit_original_response(
            embed=await build_command_filter_embed(
                get_bot(interaction),
                actor.guild,
                rank=rank,
                activity=activity,
                progression=progression,
                trend=trend,
            )
        )

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        await respond_error(interaction, error)


class EffectiveSessionView(EffectiveErrorView):
    def __init__(
        self,
        owner_id: int,
        period: str,
        sort: str,
        page: int,
        page_count: int,
        *,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> None:
        super().__init__(timeout=600)
        self.owner_id = owner_id
        self.period = period
        self.sort = sort
        self.page = page
        self.page_count = page_count
        self.start_date = start_date
        self.end_date = end_date
        self.previous.disabled = page <= 0
        self.next.disabled = page >= page_count - 1

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Esta consulta pertence a outro usuário.", ephemeral=True
            )
            return False
        return True

    async def show(self, interaction: discord.Interaction, page: int) -> None:
        await interaction.response.defer()
        await require_activity_view(interaction)
        embed, pages, safe = await build_ranking_embed(
            get_bot(interaction),
            interaction.guild,
            period=self.period,
            sort=self.sort,
            page=page,
            start_date=self.start_date,
            end_date=self.end_date,
        )
        await interaction.edit_original_response(
            embed=embed,
            view=EffectiveSessionView(
                self.owner_id,
                self.period,
                self.sort,
                safe,
                pages,
                start_date=self.start_date,
                end_date=self.end_date,
            ),
        )

    @discord.ui.button(label="Anterior", emoji="◀️", style=discord.ButtonStyle.secondary, row=0)
    async def previous(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self.show(interaction, self.page - 1)

    @discord.ui.button(label="Próxima", emoji="▶️", style=discord.ButtonStyle.secondary, row=0)
    async def next(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self.show(interaction, self.page + 1)

    @discord.ui.button(label="Período", emoji="📅", style=discord.ButtonStyle.primary, row=1)
    async def choose_period(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.edit_message(
            content="Escolha o período da consulta.",
            embed=None,
            view=EffectivePeriodView(self.owner_id, self.sort),
        )

    @discord.ui.button(label="Ordenar", emoji="↕️", style=discord.ButtonStyle.primary, row=1)
    async def choose_sort(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.edit_message(
            content="Escolha a ordenação da consulta.",
            embed=None,
            view=EffectiveSortView(
                self.owner_id,
                self.period,
                start_date=self.start_date,
                end_date=self.end_date,
            ),
        )

    @discord.ui.button(label="Minha posição", emoji="📍", style=discord.ButtonStyle.success, row=1)
    async def my_position(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        await require_activity_view(interaction)
        await interaction.edit_original_response(
            embed=await build_position_embed(
                get_bot(interaction),
                interaction.guild,
                self.owner_id,
                period=self.period,
                start_date=self.start_date,
                end_date=self.end_date,
            ),
        )


class PeriodSelect(discord.ui.Select):
    def __init__(self, owner_id: int, sort: str) -> None:
        self.owner_id = owner_id
        self.sort = sort
        options = [
            discord.SelectOption(label=label, value=key)
            for key, label in PERIOD_LABELS.items()
        ]
        super().__init__(
            placeholder="Selecione o período",
            options=options,
            min_values=1,
            max_values=1,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        selected = self.values[0]
        if selected in {"specific", "custom"}:
            await interaction.response.send_modal(
                DateRangeModal(self.owner_id, selected, self.sort)
            )
            return
        await interaction.response.defer()
        await require_activity_view(interaction)
        embed, pages, page = await build_ranking_embed(
            get_bot(interaction), interaction.guild, period=selected, sort=self.sort
        )
        await interaction.edit_original_response(
            content=None,
            embed=embed,
            view=EffectiveSessionView(self.owner_id, selected, self.sort, page, pages),
        )


class EffectivePeriodView(EffectiveErrorView):
    def __init__(self, owner_id: int, sort: str) -> None:
        super().__init__(timeout=300)
        self.owner_id = owner_id
        self.add_item(PeriodSelect(owner_id, sort))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Esta consulta pertence a outro usuário.", ephemeral=True
            )
            return False
        return True


class SortSelect(discord.ui.Select):
    def __init__(
        self,
        owner_id: int,
        period: str,
        *,
        start_date: str | None,
        end_date: str | None,
    ) -> None:
        self.owner_id = owner_id
        self.period = period
        self.start_date = start_date
        self.end_date = end_date
        super().__init__(
            placeholder="Selecione a ordenação",
            options=[
                discord.SelectOption(label=label, value=key)
                for key, label in SORT_LABELS.items()
            ],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        selected = self.values[0]
        await interaction.response.defer()
        await require_activity_view(interaction)
        embed, pages, page = await build_ranking_embed(
            get_bot(interaction),
            interaction.guild,
            period=self.period,
            sort=selected,
            start_date=self.start_date,
            end_date=self.end_date,
        )
        await interaction.edit_original_response(
            content=None,
            embed=embed,
            view=EffectiveSessionView(
                self.owner_id,
                self.period,
                selected,
                page,
                pages,
                start_date=self.start_date,
                end_date=self.end_date,
            ),
        )


class EffectiveSortView(EffectiveErrorView):
    def __init__(
        self,
        owner_id: int,
        period: str,
        *,
        start_date: str | None,
        end_date: str | None,
    ) -> None:
        super().__init__(timeout=300)
        self.owner_id = owner_id
        self.add_item(
            SortSelect(
                owner_id,
                period,
                start_date=start_date,
                end_date=end_date,
            )
        )

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Esta consulta pertence a outro usuário.", ephemeral=True
            )
            return False
        return True


class DateRangeModal(discord.ui.Modal):
    def __init__(self, owner_id: int, period: str, sort: str) -> None:
        super().__init__(title="Período personalizado")
        self.owner_id = owner_id
        self.period = period
        self.sort = sort
        self.start_date = discord.ui.TextInput(
            label="Data" if period == "specific" else "Data inicial",
            placeholder="DD/MM/AAAA",
            max_length=10,
        )
        self.add_item(self.start_date)
        self.end_date = discord.ui.TextInput(
            label="Data final",
            placeholder="DD/MM/AAAA",
            max_length=10,
            required=period == "custom",
        )
        if period == "custom":
            self.add_item(self.end_date)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.owner_id:
            raise PermissionDenied("Esta consulta pertence a outro usuário.")
        await interaction.response.defer(ephemeral=True, thinking=True)
        await require_activity_view(interaction)
        start = str(self.start_date.value)
        end = str(self.end_date.value) if self.period == "custom" else start
        embed, pages, page = await build_ranking_embed(
            get_bot(interaction),
            interaction.guild,
            period=self.period,
            sort=self.sort,
            start_date=start,
            end_date=end,
        )
        await interaction.edit_original_response(
            content=None,
            embed=embed,
            view=EffectiveSessionView(
                self.owner_id,
                self.period,
                self.sort,
                page,
                pages,
                start_date=start,
                end_date=end,
            ),
        )

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        await respond_error(interaction, error)


class MemberSearchModal(discord.ui.Modal, title="Buscar membro"):
    query = discord.ui.TextInput(
        label="Nome, ID do jogo ou Discord",
        placeholder="Digite ao menos 2 caracteres",
        min_length=2,
        max_length=80,
    )

    def __init__(self, owner_id: int) -> None:
        super().__init__()
        self.owner_id = owner_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.owner_id:
            raise PermissionDenied("Esta pesquisa pertence a outro usuário.")
        await interaction.response.defer(ephemeral=True, thinking=True)
        actor = await require_activity_view(interaction)
        rows = await get_bot(interaction).services.effective_management.search_members(
            actor.guild.id, str(self.query.value)
        )
        if not rows:
            raise NotFoundError("Nenhum membro encontrado.")
        if len(rows) == 1:
            administrative = await get_bot(interaction).services.permissions.has(
                actor, "activity.manage"
            )
            await interaction.edit_original_response(
                embed=await build_member_profile_embed(
                    get_bot(interaction),
                    actor.guild,
                    int(rows[0]["discord_id"]),
                    administrative=administrative,
                ),
                view=MemberProfileView(
                    actor.id, int(rows[0]["discord_id"]), administrative=administrative
                ),
            )
            return
        await interaction.edit_original_response(
            content="Selecione o cadastro correto.",
            view=MemberSearchResultsView(self.owner_id, rows),
        )

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        await respond_error(interaction, error)


class MemberResultSelect(discord.ui.Select):
    def __init__(self, owner_id: int, rows: list[dict[str, object]]) -> None:
        self.owner_id = owner_id
        super().__init__(
            placeholder="Escolha um membro",
            options=[
                discord.SelectOption(
                    label=str(row["mta_nick"])[:100],
                    description=f"ID {row['character_id'] or '—'} • {row['rank_name']}"[:100],
                    value=str(row["discord_id"]),
                )
                for row in rows[:25]
            ],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        actor = await require_activity_view(interaction)
        target_id = int(self.values[0])
        administrative = await get_bot(interaction).services.permissions.has(
            actor, "activity.manage"
        )
        await interaction.edit_original_response(
            content=None,
            embed=await build_member_profile_embed(
                get_bot(interaction), actor.guild, target_id, administrative=administrative
            ),
            view=MemberProfileView(actor.id, target_id, administrative=administrative),
        )


class MemberSearchResultsView(EffectiveErrorView):
    def __init__(self, owner_id: int, rows: list[dict[str, object]]) -> None:
        super().__init__(timeout=300)
        self.owner_id = owner_id
        self.add_item(MemberResultSelect(owner_id, rows))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Esta pesquisa pertence a outro usuário.", ephemeral=True
            )
            return False
        return True


class MemberProfileView(EffectiveErrorView):
    def __init__(self, owner_id: int, target_id: int, *, administrative: bool) -> None:
        super().__init__(timeout=300)
        self.owner_id = owner_id
        self.target_id = target_id
        self.administrative = administrative
        self.analyze_promotion.disabled = not administrative
        self.administrative_history.disabled = not administrative

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Esta ficha pertence a outro usuário.", ephemeral=True
            )
            return False
        return True

    @discord.ui.button(label="Histórico de carreira", emoji="📋", style=discord.ButtonStyle.secondary)
    async def career_history(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        from cogs.career_commands import CareerHistoryView, build_history_embed

        await interaction.response.defer(ephemeral=True, thinking=True)
        await require_activity_view(interaction)
        embed, pages = await build_history_embed(
            get_bot(interaction), interaction.guild, self.target_id, 0
        )
        await interaction.edit_original_response(
            embed=embed,
            view=CareerHistoryView(
                self.owner_id,
                self.target_id,
                0,
                pages,
                admin=self.administrative,
            ),
        )

    @discord.ui.button(label="Histórico de atividade", emoji="📊", style=discord.ButtonStyle.secondary)
    async def activity_history(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        await require_activity_view(interaction)
        await interaction.edit_original_response(
            embed=await build_activity_history_embed(
                get_bot(interaction), interaction.guild, self.target_id
            ),
        )

    @discord.ui.button(label="Histórico administrativo", emoji="🔒", style=discord.ButtonStyle.danger)
    async def administrative_history(
        self, interaction: discord.Interaction, _: discord.ui.Button
    ) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        await require_activity_admin(interaction)
        await interaction.edit_original_response(
            embed=await build_administrative_history_embed(
                get_bot(interaction), interaction.guild, self.target_id
            ),
        )

    @discord.ui.button(label="Analisar promoção", emoji="🎖️", style=discord.ButtonStyle.primary)
    async def analyze_promotion(
        self, interaction: discord.Interaction, _: discord.ui.Button
    ) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        await require_activity_admin(interaction)
        from cogs.career_commands import CareerAdminView

        await interaction.edit_original_response(
            content=(
                f"Abra a movimentação existente e selecione <@{self.target_id}>. "
                "A decisão continuará no fluxo canônico de carreira."
            ),
            view=CareerAdminView(),
        )


class EffectiveManagementCommands(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = cast("ChoqueBot", bot)
        self.services = self.bot.services
        self._panel_lock = asyncio.Lock()
        self._refresh_tasks: dict[int, asyncio.Task[None]] = {}
        self.bot.add_view(EffectiveMainView())
        self.services.shifts.add_state_change_callback(self.on_shift_state_change)

    async def _target_channel(self, guild: discord.Guild) -> discord.TextChannel | None:
        channel_id = await self.services.settings.get(
            guild.id, "effective_management_panel_channel_id"
        )
        if not channel_id and guild.id == self.bot.guild_id:
            channel_id = MANAGEMENT_CHANNEL_ID
        channel = guild.get_channel(int(channel_id)) if channel_id else None
        if channel is None and channel_id:
            try:
                channel = await self.bot.fetch_channel(int(channel_id))
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                return None
        return channel if isinstance(channel, discord.TextChannel) else None

    async def publish_or_refresh(self, guild: discord.Guild) -> discord.Message | None:
        channel = await self._target_channel(guild)
        if channel is None:
            return None
        async with self._panel_lock:
            embed, _, _ = await build_ranking_embed(
                self.bot, guild, period="week", sort="hours_desc", page=0, public=True
            )
            panel = await self.services.settings.get_panel(guild.id, PANEL_TYPE)
            if panel is None:
                legacy = await self.services.settings.get_panel(guild.id, "ACTIVITY")
                if legacy and int(legacy["channel_id"]) == channel.id:
                    panel = legacy
            if panel and int(panel["channel_id"]) == channel.id:
                try:
                    message = await channel.fetch_message(int(panel["message_id"]))
                    await message.edit(embed=embed, view=EffectiveMainView())
                    await self.services.settings.upsert_panel(
                        guild.id, PANEL_TYPE, channel.id, message.id
                    )
                    return message
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    pass
            message = await channel.send(embed=embed, view=EffectiveMainView())
            await self.services.settings.upsert_panel(
                guild.id, PANEL_TYPE, channel.id, message.id
            )
            await self.services.settings.set(
                guild.id, "effective_management_panel_channel_id", channel.id, None
            )
            return message

    def request_refresh(self, guild_id: int) -> None:
        self.services.effective_management.invalidate(guild_id)
        current = self._refresh_tasks.get(guild_id)
        if current and not current.done():
            return

        async def delayed() -> None:
            try:
                await asyncio.sleep(REFRESH_DEBOUNCE_SECONDS)
                guild = self.bot.get_guild(guild_id)
                if guild:
                    await self.publish_or_refresh(guild)
            except asyncio.CancelledError:
                raise
            except Exception:
                LOGGER.exception("Falha ao atualizar painel do efetivo da guild %s", guild_id)
            finally:
                self._refresh_tasks.pop(guild_id, None)

        self._refresh_tasks[guild_id] = asyncio.create_task(
            delayed(), name=f"effective-panel-refresh-{guild_id}"
        )

    async def on_shift_state_change(self, guild_id: int, _discord_id: int, _status) -> None:
        self.request_refresh(guild_id)

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        if before.nick != after.nick or before.roles != after.roles:
            self.request_refresh(after.guild.id)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        self.request_refresh(member.guild.id)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        self.request_refresh(member.guild.id)

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        if self.bot.check_mode:
            return
        for guild in self.bot.guilds:
            try:
                await self.publish_or_refresh(guild)
            except Exception:
                LOGGER.exception("Falha ao restaurar painel do efetivo da guild %s", guild.id)
        if not self.safety_refresh_loop.is_running():
            self.safety_refresh_loop.start()

    @tasks.loop(minutes=10)
    async def safety_refresh_loop(self) -> None:
        for guild in self.bot.guilds:
            try:
                self.services.effective_management.invalidate(guild.id)
                await self.publish_or_refresh(guild)
            except Exception:
                LOGGER.exception("Falha na sincronização leve do painel da guild %s", guild.id)

    @safety_refresh_loop.before_loop
    async def before_safety_refresh_loop(self) -> None:
        await self.bot.wait_until_ready()

    async def cog_unload(self) -> None:
        self.safety_refresh_loop.cancel()
        self.services.shifts.remove_state_change_callback(self.on_shift_state_change)
        for task in self._refresh_tasks.values():
            task.cancel()
        self._refresh_tasks.clear()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(EffectiveManagementCommands(bot))


if TYPE_CHECKING:
    from choque.bot import ChoqueBot
