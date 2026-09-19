from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, cast

import discord
from discord import app_commands
from discord.ext import commands

from choque.embeds import branded_embed
from choque.errors import PermissionDenied, ValidationError
from choque.promotion_policy import DEFAULT_PROGRESSION
from choque.time_utils import format_duration

LOGGER = logging.getLogger(__name__)
COURSE_REQUIREMENTS_NOTICE_PANEL = "HIERARCHY_COURSE_REQUIREMENTS_NOTICE_V1"
COURSE_REQUIREMENTS_NOTICE_DELAY_SECONDS = 90


def promotion_requirement_text(row: object) -> str:
    target_total_ms = row["target_total_ms"]
    if target_total_ms is not None:
        tenure_ms = int(row["minimum_tenure_ms"] or 0)
        tenure = (
            "sem permanência adicional"
            if tenure_ms == 0
            else f"{format_duration(tenure_ms)} na patente atual"
        )
        course_role_id = row["required_course_role_id"]
        course_name = row["required_course_name"] or "Configuração pendente"
        course_line = f"**Curso obrigatório:** {course_name}"
        if course_role_id is None:
            course_line += " ⚠️"
        else:
            course_line = f"**Curso obrigatório:** <@&{int(course_role_id)}> • {course_name}"
        return (
            f"**Próxima:** {row['next_rank_name']}\n"
            f"**Requisito:** {format_duration(int(target_total_ms))} totais • {tenure}\n"
            f"{course_line}\n"
            "**Tipo:** horas mínimas + curso obrigatório; progressão automática após "
            "validações de cadastro, vínculo, punições e sincronização"
        )
    if int(row["level"]) == 8:
        return (
            "**Próxima:** Aspirante\n"
            "**Requisito:** mérito, candidatura ao Oficialato, avaliação e entrevista\n"
            "**Tipo:** decisão humana do Comando; horas isoladamente não promovem"
        )
    if int(row["level"]) == 18:
        return (
            "**Requisito:** não se aplica\n"
            "**Tipo:** cargo exclusivo do proprietário do servidor; não é promoção nem upamento"
        )
    if int(row["level"]) >= 16:
        return (
            "**Requisito:** não há requisito público de horas ou mérito\n"
            "**Tipo:** cargo estratégico por nomeação interna e critérios específicos do Comando"
        )
    if int(row["level"]) > 8:
        return (
            "**Requisito:** mérito, desempenho, necessidade institucional e histórico\n"
            "**Tipo:** promoção manual e auditada pelo Comando"
        )
    return "**Tipo:** promoção manual; nenhuma regra automática ativa"


def build_course_requirements_announcement(branding: object) -> discord.Embed:
    course_lines = [
        (
            f"**{definition.from_rank.title()} → {definition.to_rank.title()}**\n"
            f"<@&{definition.required_course_role_id}>"
        )
        for definition in DEFAULT_PROGRESSION
    ]
    return branded_embed(
        branding,
        title="📢 Atualização da progressão de carreira",
        description=(
            "A progressão automática das Praças até **Cadete** agora considera, em conjunto, "
            "as horas válidas, o tempo mínimo na patente e o curso obrigatório de cada etapa.\n\n"
            "**Cursos vinculados à progressão**\n"
            + "\n".join(course_lines)
            + "\n\n**Atenção**\n"
            "Cumprir apenas as horas não garante promoção. O cadastro deve estar regular, sem "
            "bloqueios disciplinares ou de vínculo, e o curso correspondente precisa constar "
            "como concluído no sistema. Assim que todas as validações forem confirmadas, a "
            "progressão elegível será processada automaticamente.\n\n"
            "O painel de hierarquia foi atualizado e agora menciona diretamente o cargo de "
            "cada curso obrigatório."
        ),
    )


class HierarchyCommands(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = cast("ChoqueBot", bot)
        self.services = self.bot.services
        self._panel_lock = asyncio.Lock()
        self._course_notice_tasks: dict[int, asyncio.Task[None]] = {}

    def cog_unload(self) -> None:
        for task in self._course_notice_tasks.values():
            task.cancel()
        self._course_notice_tasks.clear()

    async def build_embed(self, guild_id: int) -> discord.Embed:
        rows = await self.services.database.fetchall(
            """
            SELECT r.level, r.name, r.prefix, r.discord_role_id, r.rbac_profile,
                   COUNT(m.id) AS member_count,
                   cpr.target_total_ms, cpr.minimum_tenure_ms,
                   cpr.required_course_role_id, cpr.automatic_enabled,
                   (
                       SELECT cc.name FROM course_catalog cc
                       WHERE cc.course_role_id=cpr.required_course_role_id
                       ORDER BY cc.active DESC, cc.id
                       LIMIT 1
                   ) AS required_course_name,
                   nr.name AS next_rank_name
            FROM ranks r LEFT JOIN members m ON m.rank_id=r.id AND m.status='ACTIVE'
            LEFT JOIN career_progression_rules cpr
              ON cpr.guild_id=r.guild_id AND cpr.from_rank_id=r.id AND cpr.enabled=1
            LEFT JOIN ranks nr ON nr.id=cpr.to_rank_id
            WHERE r.guild_id=? AND r.active=1
            GROUP BY r.id ORDER BY r.level DESC
            """,
            (guild_id,),
        )
        embed = branded_embed(
            self.bot.config.branding,
            title="CHOQUE - BGR • Hierarquia",
            description=(
                "Patentes e requisitos oficiais da carreira. As horas são cumulativas e contam "
                "somente pontos encerrados e validados. Até Cadete, o sistema pode promover "
                "automaticamente quando horas e curso obrigatório forem confirmados; acima "
                "disso, toda decisão é humana. Promoções sem todos os requisitos só podem ser "
                "autorizadas manualmente pelo Alto Comando."
            ),
        )
        if not rows:
            embed.description = "Nenhuma patente ativa configurada."
            return embed
        guild = self.bot.get_guild(guild_id)
        strategic_role_ids = await self.services.settings.get(
            guild_id, "hierarchy_strategic_role_ids", []
        )
        if guild and isinstance(strategic_role_ids, list):
            strategic_lines = []
            for raw_role_id in strategic_role_ids:
                try:
                    role_id = int(raw_role_id)
                except (TypeError, ValueError):
                    continue
                discord_role = guild.get_role(role_id)
                if discord_role is None:
                    continue
                member_count = sum(not member.bot for member in discord_role.members)
                strategic_lines.append(
                    f"{discord_role.mention} • **{member_count}** membro(s) no cargo"
                )
            if strategic_lines:
                embed.add_field(
                    name="🛡️ Estrutura estratégica",
                    value="\n".join(strategic_lines),
                    inline=False,
                )
        for row in rows:
            role = f"<@&{row['discord_role_id']}>" if row["discord_role_id"] else "Sem cargo"
            member_count = int(row["member_count"])
            if guild and row["discord_role_id"]:
                discord_role = guild.get_role(int(row["discord_role_id"]))
                if discord_role:
                    # O cargo Discord é a verdade operacional; o banco permanece
                    # como fallback no modo de verificação sem conexão.
                    member_count = sum(not member.bot for member in discord_role.members)
            embed.add_field(
                name=f"{row['prefix']} {row['name']}".strip(),
                value=(
                    f"Nível `{row['level']}` • {role}\n"
                    f"{promotion_requirement_text(row)}\n"
                    f"Efetivo atual: **{member_count}** membro(s)"
                ),
                inline=False,
            )
        return embed

    async def publish_or_refresh(
        self, guild: discord.Guild, channel: discord.TextChannel
    ) -> discord.Message:
        """Atualiza a mensagem registrada e evita painéis duplicados."""
        async with self._panel_lock:
            embed = await self.build_embed(guild.id)
            panel = await self.services.settings.get_panel(guild.id, "HIERARCHY")
            if panel and int(panel["channel_id"]) == channel.id:
                try:
                    message = await channel.fetch_message(int(panel["message_id"]))
                    await message.edit(embed=embed)
                    return message
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    pass
            message = await channel.send(embed=embed)
            await self.services.settings.upsert_panel(guild.id, "HIERARCHY", channel.id, message.id)
            return message

    async def refresh_configured_panel(self, guild: discord.Guild) -> None:
        channel_id = await self.services.settings.get(guild.id, "hierarchy_channel_id")
        channel = guild.get_channel(int(channel_id)) if channel_id else None
        if isinstance(channel, discord.TextChannel):
            await self.publish_or_refresh(guild, channel)

    async def publish_course_requirements_announcement(
        self, guild: discord.Guild
    ) -> discord.Message | None:
        channel_id = await self.services.settings.get(guild.id, "hierarchy_channel_id")
        channel = guild.get_channel(int(channel_id)) if channel_id else None
        if not isinstance(channel, discord.TextChannel):
            return None

        embed = build_course_requirements_announcement(self.bot.config.branding)
        panel = await self.services.settings.get_panel(
            guild.id, COURSE_REQUIREMENTS_NOTICE_PANEL
        )
        if panel and int(panel["channel_id"]) == channel.id:
            try:
                message = await channel.fetch_message(int(panel["message_id"]))
                await message.edit(
                    content="@everyone",
                    embed=embed,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
                return message
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                pass

        message = await channel.send(
            content="@everyone",
            embed=embed,
            allowed_mentions=discord.AllowedMentions(
                everyone=True,
                users=False,
                roles=False,
                replied_user=False,
            ),
        )
        await self.services.settings.upsert_panel(
            guild.id,
            COURSE_REQUIREMENTS_NOTICE_PANEL,
            channel.id,
            message.id,
        )
        return message

    async def _publish_course_requirements_after_startup(
        self, guild: discord.Guild
    ) -> None:
        try:
            await asyncio.sleep(COURSE_REQUIREMENTS_NOTICE_DELAY_SECONDS)
            message = await self.publish_course_requirements_announcement(guild)
            if message is not None:
                LOGGER.info(
                    "Aviso de requisitos de progressão confirmado na guild %s, mensagem %s",
                    guild.id,
                    message.id,
                )
        except asyncio.CancelledError:
            raise
        except Exception:
            LOGGER.exception(
                "Falha ao publicar aviso de requisitos de progressão na guild %s",
                guild.id,
            )

    def schedule_course_requirements_announcement(self, guild: discord.Guild) -> None:
        current = self._course_notice_tasks.get(guild.id)
        if current is not None and not current.done():
            return
        task = asyncio.create_task(
            self._publish_course_requirements_after_startup(guild),
            name=f"hierarchy-course-notice-{guild.id}",
        )
        self._course_notice_tasks[guild.id] = task
        task.add_done_callback(
            lambda completed, guild_id=guild.id: self._course_notice_tasks.pop(
                guild_id, None
            )
            if self._course_notice_tasks.get(guild_id) is completed
            else None
        )

    @app_commands.command(name="hierarquia", description="Mostra a hierarquia CHOQUE - BGR.")
    @app_commands.describe(publicar="Publica e armazena o painel neste canal")
    async def hierarchy(self, interaction: discord.Interaction, publicar: bool = False) -> None:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            raise ValidationError("Este comando só pode ser usado no servidor.")
        if not publicar:
            await interaction.response.send_message(
                embed=await self.build_embed(interaction.guild.id), ephemeral=True
            )
            return
        if not await self.services.permissions.has(interaction.user, "panel.manage"):
            raise PermissionDenied("Você não possui permissão para publicar painéis.")
        if not isinstance(interaction.channel, discord.TextChannel):
            raise ValidationError("Use o comando em um canal de texto.")
        message = await self.publish_or_refresh(interaction.guild, interaction.channel)
        await self.services.settings.set(
            interaction.guild.id,
            "hierarchy_channel_id",
            interaction.channel.id,
            interaction.user.id,
        )
        await interaction.response.send_message(
            f"Painel de hierarquia atualizado em {message.channel.mention}.", ephemeral=True
        )

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        if self.bot.check_mode:
            return
        for guild in self.bot.guilds:
            try:
                # The hierarchy message must only be rendered after the
                # canonical progression/course mapping has been restored.
                await self.services.career.ensure_default_progression(
                    guild.id, actor_id=None
                )
                await self.refresh_configured_panel(guild)
                default_guild_id = getattr(self.bot.config, "default_guild_id", None)
                if default_guild_id is None or guild.id == int(default_guild_id):
                    self.schedule_course_requirements_announcement(guild)
            except Exception:
                LOGGER.exception("Falha ao restaurar painel de hierarquia da guild %s", guild.id)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(HierarchyCommands(bot))


if TYPE_CHECKING:
    from choque.bot import ChoqueBot
