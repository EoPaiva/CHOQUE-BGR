from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import httpx
from fastapi import HTTPException

from choque.activity import ActivityService
from choque.audit import AuditService
from choque.career import CareerService
from choque.config import Branding
from choque.course_bridge import CourseQualificationBridge
from choque.course_system import CourseManagementService
from choque.database import Database
from choque.discipline import DisciplineService
from choque.members import MemberService
from choque.module_flags import ModuleFlagService
from choque.operations import OperationsService
from choque.personnel import PersonnelService
from choque.rank_sync import RankSyncService
from choque.rbac import PermissionService
from choque.recruitment import RecruitmentService
from choque.recruitment_analysis import RecruitmentAnalysisService
from choque.registration_gate import RegistrationGateService
from choque.requests import RequestService
from choque.security import SecurityService
from choque.settings import SettingsService
from choque.shifts import ShiftService
from choque.tags import TagService
from choque.tickets import TicketService
from choque.training import TrainingService


@dataclass(slots=True)
class CommandCenterServices:
    database: Database
    settings: SettingsService
    audit: AuditService
    permissions: PermissionService
    members: MemberService
    modules: ModuleFlagService
    shifts: ShiftService
    personnel: PersonnelService
    career: CareerService
    discipline: DisciplineService
    training: TrainingService
    course_system: CourseManagementService
    activity: ActivityService
    requests: RequestService
    tickets: TicketService
    rank_sync: RankSyncService
    operations: OperationsService
    recruitment: RecruitmentService
    recruitment_analysis: RecruitmentAnalysisService
    registration_gate: RegistrationGateService
    tags: TagService
    security: SecurityService

    async def current_discord_role_ids(
        self, guild_id: int, discord_id: int, *, allow_missing: bool = False
    ) -> frozenset[int]:
        """Read a fresh member snapshot from Discord, never from browser claims."""
        unavailable = "Não foi possível verificar os cargos atuais no Discord. Tente novamente."
        token = os.getenv("DISCORD_TOKEN") or os.getenv("TOKEN")
        if not token:
            raise HTTPException(503, unavailable)
        try:
            async with httpx.AsyncClient(timeout=8.0, trust_env=False) as client:
                response = await client.get(
                    f"https://discord.com/api/v10/guilds/{guild_id}/members/{discord_id}",
                    headers={"Authorization": f"Bot {token}"},
                )
                if response.status_code == 404:
                    if allow_missing:
                        return frozenset()
                    raise HTTPException(403, "Membro não encontrado no servidor do Discord.")
                if response.status_code != 200:
                    raise HTTPException(503, unavailable)
                snapshot = response.json()
            if (
                not isinstance(snapshot, dict)
                or not isinstance(snapshot.get("user"), dict)
                or snapshot["user"].get("id") != str(discord_id)
                or not isinstance(snapshot.get("roles"), list)
            ):
                raise ValueError("Invalid Discord member snapshot")
            roles = snapshot["roles"]
            if any(
                not isinstance(role, str)
                or not role.isascii()
                or not role.isdecimal()
                or not 0 < int(role) < 2**64
                for role in roles
            ):
                raise ValueError("Invalid Discord roles")
            return frozenset(int(role) for role in roles)
        except (httpx.HTTPError, ValueError, TypeError):
            raise HTTPException(503, unavailable) from None

    async def current_promotion_member_role_ids(
        self, guild_id: int, discord_id: int
    ) -> frozenset[int]:
        roles = await self.current_discord_role_ids(guild_id, discord_id)
        bridge = CourseQualificationBridge(self.database, self.settings, self.audit, None, guild_id)
        pair = await bridge.pair()
        if pair:
            # The bridge shares completion roles, never the actor's authority.
            roles |= await self.current_discord_role_ids(pair[1], discord_id, allow_missing=True)
        return roles

    @classmethod
    async def open(cls, database_path: Path) -> CommandCenterServices:
        database = Database(database_path)
        await database.open()
        settings = SettingsService(database)
        audit = AuditService(database, settings, Branding())
        members = MemberService(database, audit)
        modules = ModuleFlagService(database, settings, audit)
        permissions = PermissionService(settings)
        shifts = ShiftService(database, settings, audit)
        personnel = PersonnelService(database, audit)
        career = CareerService(database, settings, audit, personnel, shifts)
        discipline = DisciplineService(database, audit)
        training = TrainingService(database, audit, settings=settings)
        course_system = CourseManagementService(database, audit)
        activity = ActivityService(database, settings, audit, shifts)
        requests = RequestService(database, audit)
        tickets = TicketService(database, settings, audit, members)
        rank_sync = RankSyncService(database, settings, audit)
        operations = OperationsService(database, settings, audit, shifts)
        operations.personnel = personnel
        recruitment_secret = (
            os.getenv("RECRUITMENT_TOKEN_SECRET")
            or os.getenv("COMMAND_CENTER_INTERNAL_SECRET")
            or "local-recruitment-token-secret"
        )
        if os.getenv("APP_ENV") == "production" and len(recruitment_secret) < 32:
            raise RuntimeError("RECRUITMENT_TOKEN_SECRET deve possuir ao menos 32 caracteres.")
        recruitment = RecruitmentService(
            database,
            audit,
            token_secret=recruitment_secret,
        )
        recruitment_analysis = RecruitmentAnalysisService(database, settings, audit)
        registration_gate = RegistrationGateService(database, settings, audit)
        tags = TagService(database, audit)
        security = SecurityService(database, settings, audit, permissions)
        recruitment.analysis_service = recruitment_analysis
        return cls(
            database,
            settings,
            audit,
            permissions,
            members,
            modules,
            shifts,
            personnel,
            career,
            discipline,
            training,
            course_system,
            activity,
            requests,
            tickets,
            rank_sync,
            operations,
            recruitment,
            recruitment_analysis,
            registration_gate,
            tags,
            security,
        )

    async def close(self) -> None:
        await self.shifts.close()
        await self.database.close()
