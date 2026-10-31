from __future__ import annotations

from dataclasses import dataclass

from .activity import ActivityService
from .audit import AuditService
from .blacklist import BlacklistService
from .career import CareerService
from .course_system import CourseManagementService
from .database import Database
from .discipline import DisciplineService
from .duty_patrols import DutyPatrolService
from .effective_management import EffectiveManagementService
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
from .recruitment_analysis import RecruitmentAnalysisService
from .registration_gate import RegistrationGateService
from .requests import RequestService
from .security import SecurityService
from .settings import SettingsService
from .shifts import ShiftService
from .special_units import SpecialUnitService
from .status import StatusService
from .tags import TagService
from .tickets import TicketService
from .training import TrainingService


@dataclass(slots=True, kw_only=True)
class Services:
    database: Database
    settings: SettingsService
    audit: AuditService
    blacklist: BlacklistService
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
    effective_management: EffectiveManagementService
    requests: RequestService
    tickets: TicketService
    rank_sync: RankSyncService
    operations: OperationsService
    duty_patrols: DutyPatrolService
    financial_aid: FinancialAidService
    recruitment: RecruitmentService
    recruitment_analysis: RecruitmentAnalysisService
    registration_gate: RegistrationGateService
    tags: TagService
    status: StatusService
    special_units: SpecialUnitService
    security: SecurityService
    invasions: InvasionOperations | None = None
    invasion_notifications: InvasionNotificationService | None = None
    org_tags: OrgTagService | None = None
