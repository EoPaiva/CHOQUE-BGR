from __future__ import annotations

import asyncio
import logging
import os
import uuid
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands, tasks

from .activity import ActivityService
from .audit import AuditService
from .blacklist import BlacklistService
from .career import CareerService
from .config import AppConfig
from .course_system import CourseManagementService
from .database import Database
from .discipline import DisciplineService
from .discord_rate_budget import DiscordRequestBudget, make_discord_http_trace
from .duty_patrols import DutyPatrolService
from .effective_management import EffectiveManagementService
from .errors import ChoqueError
from .financial_aid import FinancialAidService
from .invasion_operations import InvasionOperations
from .invasion_scheduler import InvasionNotificationService
from .members import MemberService
from .module_flags import ModuleFlagService
from .operations import OperationsService
from .org_tags import OrgTagService
from .personnel import PersonnelService
from .rank_sync import RankSyncService
from .rbac import PermissionService
from .recruitment import RecruitmentService
from .recruitment_analysis import RecruitmentAnalysisService, RecruitmentAnalysisWorker
from .registration_gate import RegistrationGateService
from .requests import RequestService
from .security import SecurityService
from .services import Services
from .settings import SettingsService
from .shifts import ShiftService
from .source_cutover import source_cutover_is_read_only, validated_source_cutover
from .special_units import SpecialUnitService
from .status import StatusService
from .tags import TagService
from .tickets import TicketService
from .time_utils import utc_now_ms
from .training import TrainingService
from .web_outbox import WebActionWorker

LOGGER = logging.getLogger(__name__)

COGS = (
    "cogs.shift_commands",
    "cogs.member_commands",
    "cogs.registration_gate_system",
    "cogs.config_commands",
    "cogs.personnel_commands",
    "cogs.request_commands",
    "cogs.career_commands",
    "cogs.discipline_commands",
    "cogs.training_commands",
    "cogs.course_bridge_system",
    "cogs.activity_commands",
    "cogs.effective_management_commands",
    "cogs.ticket_commands",
    "cogs.tag_commands",
    "cogs.org_tag_commands",
    "cogs.status_commands",
    "cogs.financial_aid_commands",
    "cogs.special_unit_commands",
    "cogs.operations_commands",
    "cogs.hierarchy_system",
    "cogs.rank_sync_system",
    "cogs.blacklist_system",
    "cogs.utility_commands",
    "cogs.security_system",
    "cogs.member_access_system",
    "cogs.shield_system",
    "cogs.invasion_commands",
)


class ChoqueBot(commands.Bot):
    def __init__(self, config: AppConfig, *, check_mode: bool = False) -> None:
        intents = discord.Intents.default()
        intents.members = True
        intents.voice_states = True
        # Message Content is privileged: the Discord Developer Portal must be
        # enabled before opting in. Default-off preserves the existing bot if
        # the portal permission has not been granted yet.
        intents.message_content = os.getenv("CHOQUE_SHIELD_MESSAGE_CONTENT", "false").lower() in {
            "1",
            "true",
            "yes",
            "on",
        }
        self.discord_request_budget = DiscordRequestBudget()
        super().__init__(
            command_prefix=commands.when_mentioned,
            intents=intents,
            http_trace=make_discord_http_trace(self.discord_request_budget),
        )
        self.config = config
        self.check_mode = check_mode
        self.started_at = utc_now_ms()
        self.guild_id = config.default_guild_id
        self.services: Services
        self._database: Database | None = None
        self._shutdown_task: asyncio.Task[None] | None = None
        self._initialized = False
        self._synced = False
        self.web_action_worker: WebActionWorker | None = None
        self.recruitment_analysis_worker: RecruitmentAnalysisWorker | None = None
        self.tree.on_error = self.on_tree_error

    async def setup_hook(self) -> None:
        if self._initialized:
            return
        database = Database(self.config.database_path, self.config.legacy_database_path)
        # Keep ownership before open: setup can fail before services or cogs exist.
        self._database = database
        await database.open()
        settings = SettingsService(database)
        imported_guild = await settings.import_legacy(Path("config.json"))
        self.guild_id = self.guild_id or imported_guild
        audit = AuditService(database, settings, self.config.branding, self)
        blacklist = BlacklistService(database, audit)
        permissions = PermissionService(settings)
        members = MemberService(database, audit)
        modules = ModuleFlagService(database, settings, audit)
        shifts = ShiftService(database, settings, audit)
        personnel = PersonnelService(database, audit)
        career = CareerService(database, settings, audit, personnel, shifts)
        discipline = DisciplineService(database, audit)
        training = TrainingService(database, audit, settings=settings)
        course_system = CourseManagementService(database, audit)
        activity = ActivityService(database, settings, audit, shifts)
        effective_management = EffectiveManagementService(database, settings)
        requests = RequestService(database, audit, clock=utc_now_ms)
        tickets = TicketService(database, settings, audit, members)
        rank_sync = RankSyncService(database, settings, audit)
        operations = OperationsService(database, settings, audit, shifts)
        operations.personnel = personnel
        duty_patrols = DutyPatrolService(database, settings, audit, shifts, operations)
        recruitment = RecruitmentService(
            database,
            audit,
            token_secret=os.getenv("RECRUITMENT_TOKEN_SECRET")
            or os.getenv("COMMAND_CENTER_INTERNAL_SECRET")
            or "local-recruitment-token-secret",
        )
        recruitment_analysis = RecruitmentAnalysisService(database, settings, audit)
        registration_gate = RegistrationGateService(database, settings, audit)
        tags = TagService(database, audit)
        org_tags = OrgTagService(database, settings, audit)
        status = StatusService(database, audit)
        financial_aid = FinancialAidService(database, settings, audit)
        special_units = SpecialUnitService(database, settings, audit)
        security = SecurityService(database, settings, audit, permissions)
        invasions = InvasionOperations(database, audit)
        invasion_notifications = InvasionNotificationService(database, audit, invasions)
        recruitment.analysis_service = recruitment_analysis
        self.services = Services(
            database=database,
            settings=settings,
            audit=audit,
            blacklist=blacklist,
            permissions=permissions,
            members=members,
            modules=modules,
            shifts=shifts,
            personnel=personnel,
            career=career,
            discipline=discipline,
            training=training,
            course_system=course_system,
            activity=activity,
            effective_management=effective_management,
            requests=requests,
            tickets=tickets,
            rank_sync=rank_sync,
            operations=operations,
            duty_patrols=duty_patrols,
            financial_aid=financial_aid,
            recruitment=recruitment,
            recruitment_analysis=recruitment_analysis,
            registration_gate=registration_gate,
            tags=tags,
            org_tags=org_tags,
            status=status,
            special_units=special_units,
            security=security,
            invasions=invasions,
            invasion_notifications=invasion_notifications,
        )
        if self.guild_id:
            await permissions.ensure_defaults(self.guild_id)
            cutover = await validated_source_cutover(database, self.guild_id)
            if cutover.active and cutover.target_guild_id:
                await course_system.ensure_defaults(cutover.target_guild_id)
                await recruitment.ensure_defaults(cutover.target_guild_id)
                await recruitment_analysis.ensure_defaults(cutover.target_guild_id)
            elif not await source_cutover_is_read_only(database, self.guild_id):
                await course_system.ensure_defaults(self.guild_id)
                await recruitment.ensure_defaults(self.guild_id)
                await recruitment_analysis.ensure_defaults(self.guild_id)
            await financial_aid.ensure_defaults(self.guild_id)
        self.web_action_worker = WebActionWorker(
            database,
            rank_sync,
            audit,
            self,
            tags=tags,
            special_units=special_units,
            permissions=permissions,
        )
        self.recruitment_analysis_worker = RecruitmentAnalysisWorker(recruitment_analysis)
        if imported_guild and not await settings.get(
            imported_guild, "legacy_import_audited", False
        ):
            await audit.record(
                imported_guild,
                "LEGACY_CONFIG_IMPORTED",
                after={"source": "config.json", "guild_id": imported_guild},
            )
            await settings.set(imported_guild, "legacy_import_audited", True, None)

        for extension in COGS:
            await self.load_extension(extension)
            LOGGER.info("Cog carregado: %s", extension)
        self._initialized = True

        if not self.check_mode and self.guild_id and not self._synced:
            guild = discord.Object(id=self.guild_id)
            # A operação do CHOQUE - BGR é integralmente orientada por painéis.
            # Mantemos os handlers legados carregados durante a migração, mas
            # removemos todos os application commands publicados na guild.
            self.tree.clear_commands(guild=guild)
            try:
                synced = await self.tree.sync(guild=guild)
            except discord.Forbidden:
                LOGGER.warning(
                    "Guild configurada %s não está acessível; sincronização será tentada após conexão",
                    self.guild_id,
                )
            else:
                self._synced = True
                LOGGER.info(
                    "Comandos removidos da guild %s; comandos publicados: %s",
                    self.guild_id,
                    len(synced),
                )

    async def on_ready(self) -> None:
        if self.web_action_worker:
            self.web_action_worker.start()
        if self.recruitment_analysis_worker:
            self.recruitment_analysis_worker.start()
        if not self._synced and self.guilds:
            guild = self.get_guild(self.guild_id) if self.guild_id else None
            if guild is None and len(self.guilds) == 1:
                guild = self.guilds[0]
                LOGGER.warning(
                    "Usando a única guild acessível como fallback: %s (%s)",
                    guild.name,
                    guild.id,
                )
            if guild:
                self.guild_id = guild.id
                target = discord.Object(id=guild.id)
                self.tree.clear_commands(guild=target)
                synced = await self.tree.sync(guild=target)
                self._synced = True
                LOGGER.info(
                    "Comandos removidos da guild %s; comandos publicados: %s",
                    guild.id,
                    len(synced),
                )
        LOGGER.info(
            "Bot conectado como %s em %s guild(s): %s",
            self.user,
            len(self.guilds),
            [(guild.name, guild.id) for guild in self.guilds],
        )

    async def on_tree_error(
        self, interaction: discord.Interaction, error: app_commands.AppCommandError
    ) -> None:
        correlation_id = str(uuid.uuid4())
        original = error.original if isinstance(error, app_commands.CommandInvokeError) else error
        if isinstance(original, ChoqueError):
            message = f"❌ {original}"
            LOGGER.info(
                "Erro de domínio em comando: %s",
                original,
                extra={"correlation_id": correlation_id},
            )
        elif isinstance(original, app_commands.CheckFailure):
            message = "❌ Você não possui permissão para executar este comando."
        else:
            message = f"❌ Ocorreu um erro interno. Código: `{correlation_id}`"
            LOGGER.exception(
                "Erro não tratado em comando",
                exc_info=original,
                extra={"correlation_id": correlation_id},
            )
        try:
            if interaction.response.is_done():
                await interaction.followup.send(message, ephemeral=True)
            else:
                await interaction.response.send_message(message, ephemeral=True)
        except discord.DiscordException:
            LOGGER.warning(
                "Não foi possível responder ao erro da interação",
                extra={"correlation_id": correlation_id},
            )

    async def close(self) -> None:
        if self._shutdown_task is None:
            self._shutdown_task = asyncio.create_task(self._close_resources())
        await asyncio.shield(self._shutdown_task)

    async def _close_resources(self) -> None:
        # discord.py unloads the cogs, but most cog_unload hooks only cancel
        # tasks. Capture their references before those hooks clear them.
        cog_tasks: set[asyncio.Task] = set()
        for cog in tuple(self.cogs.values()):
            for value in vars(cog).values():
                values = (
                    value.values()
                    if isinstance(value, dict)
                    else (value if isinstance(value, list | tuple | set) else (value,))
                )
                for owned in values:
                    if isinstance(owned, tasks.Loop):
                        owned = owned.get_task()
                    if isinstance(owned, asyncio.Task) and owned is not asyncio.current_task():
                        cog_tasks.add(owned)

        services = getattr(self, "services", None)
        try:
            try:
                worker_results = await asyncio.gather(
                    *(
                        worker.close()
                        for worker in (self.web_action_worker, self.recruitment_analysis_worker)
                        if worker is not None
                    ),
                    return_exceptions=True,
                )
            finally:
                try:
                    # Bot.close owns extension/cog unloading and Discord cleanup.
                    await super().close()
                finally:
                    for task in cog_tasks:
                        # A second cancel can interrupt the cog's async finalizer.
                        if not task.done() and not task.cancelling():
                            task.cancel()
                    if cog_tasks:
                        await asyncio.gather(*cog_tasks, return_exceptions=True)
                    if services is not None:
                        await services.shifts.close()
            for result in worker_results:
                if isinstance(result, BaseException):
                    raise result
            if self._initialized and not self.check_mode and self._database is not None:
                await self._database.execute("UPDATE bot_runtime SET clean_shutdown=1")
        finally:
            try:
                if self._database is not None:
                    await self._database.close()
            finally:
                self._initialized = False
