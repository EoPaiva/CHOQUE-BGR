from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import aiosqlite

from .audit import AuditService
from .course_catalog_seed import CURRENT_COURSE_CODES, CURRENT_COURSES
from .database import Database
from .errors import ConflictError, NotFoundError, PermissionDenied, ValidationError
from .source_cutover import block_source_cutover_writes
from .time_utils import utc_now_ms

DAY_MS = 86_400_000
STAFF_INVITATION_MAX_MINUTES = 30


class CourseManagementService:
    """Configurable course operations. Database remains source of truth."""

    def __init__(
        self, database: Database, audit: AuditService, *, clock: Callable[[], int] = utc_now_ms
    ):
        self.database, self.audit, self.clock = database, audit, clock

    @staticmethod
    def _role_scope_allows(profile: aiosqlite.Row, role: str) -> bool:
        scope = str(profile["role_scope"] or "NONE")
        return (
            scope == "BOTH"
            or (role == "PRIMARY" and scope == "INSTRUCTOR")
            or (role == "AUXILIARY" and scope == "AUXILIARY")
        )

    async def _profile_course_allowed(
        self,
        db: aiosqlite.Connection,
        profile: aiosqlite.Row,
        course_id: int,
        role: str,
    ) -> bool:
        if self._role_scope_allows(profile, role):
            return True
        row = await (
            await db.execute(
                "SELECT 1 FROM course_instructor_habilitations WHERE instructor_id=? AND course_id=? AND active=1",
                (profile["id"], course_id),
            )
        ).fetchone()
        return row is not None

    async def ensure_defaults(self, guild_id: int, actor_id: int | None = None) -> None:
        """Keep the active catalog on the current seven-course contract.

        Previous definitions remain in the database for qualification/history
        joins, but are deactivated so no current menu, panel or scheduler can
        surface them again.
        """
        actor_id = actor_id or 0
        category = await self.database.fetchone(
            "SELECT id FROM course_categories WHERE guild_id=? AND code='obrigatorio'", (guild_id,)
        )
        if category is None:
            category = await self.create_category(
                guild_id, actor_id, "obrigatorio", "Obrigatório", sort_order=0
            )
        current_codes = tuple(CURRENT_COURSE_CODES)
        placeholders = ",".join("?" for _ in current_codes)
        await self.database.execute(
            f"UPDATE course_catalog SET active=0,enrollment_status='CLOSED',updated_at=? "
            f"WHERE guild_id=? AND active=1 AND internal_code NOT IN ({placeholders})",
            (self.clock(), guild_id, *current_codes),
        )
        for spec in CURRENT_COURSES:
            code, name = spec.internal_code, spec.name
            existing = await self.database.fetchone(
                "SELECT id FROM course_catalog WHERE guild_id=? AND internal_code=?",
                (guild_id, code),
            )
            if existing:
                await self.database.execute(
                    "UPDATE course_catalog SET name=?,description=?,course_role_name=?,active=1,enrollment_status='OPEN',updated_at=? WHERE guild_id=? AND internal_code=?",
                    (
                        name,
                        spec.description,
                        spec.completion_role_name,
                        self.clock(),
                        guild_id,
                        code,
                    ),
                )
                continue
            if await self.database.fetchone(
                "SELECT id FROM course_catalog WHERE guild_id=? AND internal_code=?",
                (guild_id, code),
            ):
                continue
            digest = hashlib.sha256(f"{guild_id}:{code}".encode()).hexdigest()
            await self.create_course(
                guild_id,
                actor_id,
                internal_code=code,
                name=name,
                description=spec.description,
                category_id=int(category["id"]),
                course_role_id=-int(digest[:12], 16),
                course_role_name=spec.completion_role_name,
                enrollment_status="OPEN",
            )
        # Old course choices are retained as history but cannot authorize a
        # new class in the replacement catalog. Perform this reset only once;
        # subsequent restarts must preserve the staff's saved selections.
        marker = await self.database.fetchone(
            "SELECT 1 FROM guild_settings WHERE guild_id=? AND setting_key='course_catalog_replaced_v2'",
            (guild_id,),
        )
        if marker is None:
            now = self.clock()
            async with self.database.transaction() as db:
                await db.execute(
                    "UPDATE course_instructor_habilitations SET active=0,updated_at=? WHERE instructor_id IN (SELECT id FROM course_instructor_profiles WHERE guild_id=?)",
                    (now, guild_id),
                )
                await db.execute(
                    "INSERT INTO guild_settings(guild_id,setting_key,value_json,updated_at,updated_by) VALUES(?,?,?,?,?)",
                    (guild_id, "course_catalog_replaced_v2", json.dumps(True), now, actor_id),
                )
        await self.database.execute(
            "UPDATE course_instructor_profiles SET active=0, updated_at=? WHERE guild_id=? AND discord_id=?",
            (self.clock(), guild_id, 777223419577630765),
        )
        general = await self.database.fetchone(
            "SELECT id FROM course_catalog WHERE guild_id=? AND internal_code='regras_gerais_corporativas'",
            (guild_id,),
        )
        if general and not await self.database.fetchone(
            "SELECT id FROM course_promotion_rules WHERE guild_id=? AND required_course_id=? AND active=1",
            (guild_id, general["id"]),
        ):
            now = self.clock()
            async with self.database.transaction() as db:
                await db.execute(
                    "INSERT INTO course_promotion_rules(guild_id,name,required_course_id,applies_to,block_automatic,block_manual,effective_from,created_by,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (
                        guild_id,
                        "Regras Gerais / Corporativas para promoção",
                        general["id"],
                        "ALL",
                        1,
                        1,
                        now,
                        actor_id,
                        now,
                        now,
                    ),
                )

    async def categories(self, guild_id: int, *, active_only: bool = True):
        where = "AND active=1" if active_only else ""
        return await self.database.fetchall(
            f"SELECT * FROM course_categories WHERE guild_id=? {where} ORDER BY sort_order, id",
            (guild_id,),
        )

    @block_source_cutover_writes("Categorias de cursos")
    async def create_category(
        self, guild_id: int, actor_id: int, code: str, name: str, *, sort_order: int = 0
    ):
        code, name = code.strip().lower(), name.strip()
        if not code or not name:
            raise ValidationError("Código e nome da categoria são obrigatórios.")
        now = self.clock()
        async with self.database.transaction() as db:
            try:
                cur = await db.execute(
                    "INSERT INTO course_categories(guild_id,code,name,sort_order,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                    (guild_id, code, name, sort_order, now, now),
                )
            except aiosqlite.IntegrityError as exc:
                raise ConflictError("Categoria já cadastrada.") from exc
            await self.audit.record(
                guild_id,
                "COURSE_CATEGORY_CREATED",
                actor_id=actor_id,
                target_id=int(cur.lastrowid),
                after={"code": code, "name": name},
                connection=db,
            )
        return await self.database.fetchone(
            "SELECT * FROM course_categories WHERE id=?", (int(cur.lastrowid),)
        )

    @block_source_cutover_writes("Cursos")
    async def create_course(
        self,
        guild_id: int,
        actor_id: int,
        *,
        internal_code: str,
        name: str,
        description: str = "",
        category_id: int | None = None,
        duration_minute: int = 60,
        capacity: int = 20,
        passing_score: int = 70,
        course_role_id: int = 0,
        course_role_name: str = "",
        enrollment_status: str = "OPEN",
        presence_min_percent: float = 80.0,
        prerequisite_course_id: int | None = None,
        minimum_rank_level: int | None = None,
        minimum_valid_hours_ms: int = 0,
        minimum_tenure_days: int = 0,
        require_no_active_suspension: bool = True,
        require_no_active_adv: bool = False,
    ) -> dict[str, Any]:
        code, name = internal_code.strip().lower(), name.strip()
        if not code or not name:
            raise ValidationError("Código e nome do curso são obrigatórios.")
        if (
            not 1 <= duration_minute <= 1440
            or not 1 <= capacity <= 500
            or not 0 <= passing_score <= 100
            or not 0 <= presence_min_percent <= 100
        ):
            raise ValidationError("Duração, vagas, nota ou presença inválidas.")
        now = self.clock()
        digest = hashlib.sha256(f"{guild_id}:{code}".encode()).hexdigest()
        if course_role_id <= 0:
            course_role_id = -int(digest[:12], 16)
            course_role_name = course_role_name or f"Conclusão — {name}"
        source_channel, source_message = -int(digest[:15], 16), -int(digest[15:30], 16)
        async with self.database.transaction() as db:
            cur = await db.execute(
                "SELECT id FROM course_catalog WHERE guild_id=? AND internal_code=?",
                (guild_id, code),
            )
            if await cur.fetchone():
                raise ConflictError("Curso já cadastrado.")
            try:
                cur = await db.execute(
                    """INSERT INTO course_catalog(guild_id,internal_code,name,description,course_role_id,course_role_name,passing_score,cooldown_days,enrollment_status,notes,source_channel_id,source_message_id,source_content_sha256,active,created_at,updated_at,duration_minute,capacity,presence_min_percent,category_id,prerequisite_course_id,minimum_rank_level,minimum_valid_hours_ms,minimum_tenure_days,require_no_active_suspension,require_no_active_adv)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        guild_id,
                        code,
                        name,
                        description,
                        course_role_id,
                        course_role_name,
                        passing_score,
                        0,
                        enrollment_status,
                        None,
                        source_channel,
                        source_message,
                        digest,
                        1,
                        now,
                        now,
                        duration_minute,
                        capacity,
                        presence_min_percent,
                        category_id,
                        prerequisite_course_id,
                        minimum_rank_level,
                        minimum_valid_hours_ms,
                        minimum_tenure_days,
                        int(require_no_active_suspension),
                        int(require_no_active_adv),
                    ),
                )
            except aiosqlite.IntegrityError as exc:
                raise ConflictError("Não foi possível criar o curso.") from exc
            course_id = int(cur.lastrowid)
            await self.audit.record(
                guild_id,
                "COURSE_CREATED",
                actor_id=actor_id,
                target_id=course_id,
                after={"name": name, "internal_code": code},
                connection=db,
            )
        return dict(
            await self.database.fetchone("SELECT * FROM course_catalog WHERE id=?", (course_id,))
        )

    async def courses(self, guild_id: int, *, active_only: bool = False):
        where = "AND c.active=1" if active_only else ""
        return await self.database.fetchall(
            "SELECT c.*, cc.name AS category_name FROM course_catalog c LEFT JOIN course_categories cc ON cc.id=c.category_id WHERE c.guild_id=? "
            + where
            + " ORDER BY c.name",
            (guild_id,),
        )

    async def instruction_courses(self, guild_id: int):
        """Canonical course list used by instructor/auxiliary selectors.

        Keeping this lookup in the course system prevents the management UI
        from mixing the legacy training catalog projection with the current
        scheduling catalog.
        """
        return await self.courses(guild_id, active_only=True)

    @block_source_cutover_writes("Cursos")
    async def duplicate_course(
        self,
        guild_id: int,
        course_id: int,
        actor_id: int,
        *,
        internal_code: str,
        name: str | None = None,
    ) -> dict[str, Any]:
        """Copy a course definition without copying its history or enrollments."""
        source = await self.database.fetchone(
            "SELECT * FROM course_catalog WHERE guild_id=? AND id=?", (guild_id, course_id)
        )
        if not source:
            raise NotFoundError("Curso não encontrado.")
        return await self.create_course(
            guild_id,
            actor_id,
            internal_code=internal_code,
            name=name or f"{source['name']} (cópia)",
            description=str(source["description"] or ""),
            category_id=source["category_id"],
            duration_minute=int(source["duration_minute"] or 60),
            capacity=int(source["capacity"] or 20),
            passing_score=int(source["passing_score"]),
            course_role_name=str(source["course_role_name"] or ""),
            enrollment_status=str(source["enrollment_status"]),
            presence_min_percent=float(source["presence_min_percent"] or 80),
            prerequisite_course_id=source["prerequisite_course_id"],
            minimum_rank_level=source["minimum_rank_level"],
            minimum_valid_hours_ms=int(source["minimum_valid_hours_ms"] or 0),
            minimum_tenure_days=int(source["minimum_tenure_days"] or 0),
            require_no_active_suspension=bool(source["require_no_active_suspension"]),
            require_no_active_adv=bool(source["require_no_active_adv"]),
        )

    async def promotion_rules(self, guild_id: int, *, active_only: bool = False):
        return await self.database.fetchall(
            """SELECT r.*, c.name AS required_course_name
               FROM course_promotion_rules r
               LEFT JOIN course_catalog c ON c.id=r.required_course_id
               WHERE r.guild_id=?"""
            + (" AND r.active=1" if active_only else "")
            + " ORDER BY r.effective_from DESC, r.id DESC",
            (guild_id,),
        )

    @block_source_cutover_writes("Regras de promoção")
    async def create_promotion_rule(
        self,
        guild_id: int,
        actor_id: int,
        *,
        name: str,
        required_course_id: int,
        applies_to: str = "ALL",
        block_automatic: bool = True,
        block_manual: bool = True,
        effective_from: int | None = None,
        effective_to: int | None = None,
    ) -> dict[str, Any]:
        if (
            not name.strip()
            or effective_to is not None
            and effective_from
            and effective_to <= effective_from
        ):
            raise ValidationError("Nome ou vigência da regra inválidos.")
        course = await self.database.fetchone(
            "SELECT id FROM course_catalog WHERE guild_id=? AND id=?",
            (guild_id, required_course_id),
        )
        if not course:
            raise NotFoundError("Curso obrigatório não encontrado.")
        now = self.clock()
        start = effective_from or now
        async with self.database.transaction() as db:
            cur = await db.execute(
                """INSERT INTO course_promotion_rules
                   (guild_id,name,required_course_id,applies_to,block_automatic,block_manual,
                    effective_from,effective_to,created_by,created_at,updated_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    guild_id,
                    name.strip(),
                    required_course_id,
                    applies_to.strip() or "ALL",
                    int(block_automatic),
                    int(block_manual),
                    start,
                    effective_to,
                    actor_id,
                    now,
                    now,
                ),
            )
            rule_id = int(cur.lastrowid)
            await self.audit.record(
                guild_id,
                "COURSE_PROMOTION_RULE_CREATED",
                actor_id=actor_id,
                target_id=rule_id,
                after={"required_course_id": required_course_id, "applies_to": applies_to},
                connection=db,
            )
        return dict(
            await self.database.fetchone(
                "SELECT * FROM course_promotion_rules WHERE id=?", (rule_id,)
            )
        )

    @block_source_cutover_writes("Cursos")
    async def update_course(
        self,
        guild_id: int,
        course_id: int,
        actor_id: int,
        *,
        expected_version: int | None = None,
        **changes: Any,
    ):
        allowed = {
            "name",
            "description",
            "category_id",
            "duration_minute",
            "capacity",
            "passing_score",
            "course_role_id",
            "course_role_name",
            "enrollment_status",
            "presence_min_percent",
            "prerequisite_course_id",
            "minimum_rank_level",
            "minimum_valid_hours_ms",
            "minimum_tenure_days",
            "require_no_active_suspension",
            "require_no_active_adv",
            "active",
        }
        values = {k: v for k, v in changes.items() if k in allowed}
        if not values:
            raise ValidationError("Nenhuma alteração válida.")
        now = self.clock()
        async with self.database.transaction() as db:
            row = await (
                await db.execute(
                    "SELECT * FROM course_catalog WHERE guild_id=? AND id=? AND active=1",
                    (guild_id, course_id),
                )
            ).fetchone()
            if not row:
                raise NotFoundError("Curso não encontrado.")
            if expected_version is not None and int(row["updated_at"]) != expected_version:
                raise ConflictError(
                    "Curso foi alterado por outra pessoa; recarregue e tente novamente."
                )
            assignments = ",".join(f"{key}=?" for key in values)
            cur = await db.execute(
                f"UPDATE course_catalog SET {assignments}, updated_at=? WHERE guild_id=? AND id=?",
                (*values.values(), now, guild_id, course_id),
            )
            if cur.rowcount != 1:
                raise ConflictError("Curso não foi atualizado.")
            await self.audit.record(
                guild_id,
                "COURSE_UPDATED",
                actor_id=actor_id,
                target_id=course_id,
                before={k: row[k] for k in values},
                after=values,
                connection=db,
            )
        return dict(
            await self.database.fetchone("SELECT * FROM course_catalog WHERE id=?", (course_id,))
        )

    @block_source_cutover_writes("Cursos")
    async def deactivate_course(
        self, guild_id: int, course_id: int, actor_id: int, reason: str = ""
    ):
        result = await self.update_course(guild_id, course_id, actor_id, active=0)
        return {"course_id": course_id, "status": "DEACTIVATED", "reason": reason, **result}

    async def instructors(self, guild_id: int, *, active_only: bool = False):
        where = "AND active=1" if active_only else ""
        return await self.database.fetchall(
            f"SELECT * FROM course_instructor_profiles WHERE guild_id=? {where} ORDER BY display_name",
            (guild_id,),
        )

    async def instructor_history(self, guild_id: int, discord_id: int) -> dict[str, Any]:
        profile = await self.database.fetchone(
            "SELECT id,display_name FROM course_instructor_profiles WHERE guild_id=? AND discord_id=?",
            (guild_id, discord_id),
        )
        if not profile:
            raise NotFoundError("Instrutor não cadastrado.")
        stats = await self.database.fetchone(
            """SELECT COUNT(*) AS classes,
                      COALESCE(SUM(CASE WHEN primary_instructor_id=? THEN 1 ELSE 0 END),0) AS primary_classes,
                      COALESCE(SUM(CASE WHEN auxiliary_instructor_id=? THEN 1 ELSE 0 END),0) AS auxiliary_classes,
                      COALESCE(SUM(CASE WHEN status='CANCELLED' THEN 1 ELSE 0 END),0) AS cancellations,
                      COALESCE(SUM(CASE WHEN finished_at IS NOT NULL AND started_at IS NOT NULL THEN finished_at-started_at ELSE 0 END),0) AS hours_ms
               FROM course_classes
               WHERE guild_id=? AND (primary_instructor_id=? OR auxiliary_instructor_id=?)""",
            (profile["id"], profile["id"], guild_id, profile["id"], profile["id"]),
        )
        return {"instructor": dict(profile), "stats": dict(stats or {})}

    @block_source_cutover_writes("Instrutores")
    async def upsert_instructor(
        self,
        guild_id: int,
        actor_id: int,
        *,
        discord_id: int,
        display_name: str,
        availability: dict[str, Any] | None = None,
        active: bool = True,
        can_primary: bool = True,
        can_auxiliary: bool = True,
        can_assume: bool = True,
        reserve_mode: bool = False,
        max_courses: int | None = None,
        notes: str | None = None,
    ):
        now = self.clock()
        async with self.database.transaction() as db:
            await db.execute(
                """INSERT INTO course_instructor_profiles(guild_id,discord_id,display_name,active,can_primary,can_auxiliary,can_assume,reserve_mode,max_courses,availability_json,notes,registration_source,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(guild_id,discord_id) DO UPDATE SET display_name=excluded.display_name,active=excluded.active,can_primary=excluded.can_primary,can_auxiliary=excluded.can_auxiliary,can_assume=excluded.can_assume,reserve_mode=excluded.reserve_mode,max_courses=excluded.max_courses,availability_json=excluded.availability_json,notes=excluded.notes,registration_source='MANUAL',updated_at=excluded.updated_at""",
                (
                    guild_id,
                    discord_id,
                    display_name.strip(),
                    int(active),
                    int(can_primary),
                    int(can_auxiliary),
                    int(can_assume),
                    int(reserve_mode),
                    max_courses,
                    json.dumps(availability or {}, ensure_ascii=False),
                    notes,
                    "MANUAL",
                    now,
                    now,
                ),
            )
            await self.audit.record(
                guild_id,
                "COURSE_INSTRUCTOR_UPDATED",
                actor_id=actor_id,
                target_id=discord_id,
                after={"display_name": display_name, "reserve_mode": reserve_mode},
                connection=db,
            )
        return dict(
            await self.database.fetchone(
                "SELECT * FROM course_instructor_profiles WHERE guild_id=? AND discord_id=?",
                (guild_id, discord_id),
            )
        )

    @block_source_cutover_writes("Instrutores por cargo")
    async def sync_role_based_instructors(
        self,
        guild_id: int,
        actor_id: int,
        staff: Iterable[dict[str, Any]],
        *,
        observed_discord_ids: Iterable[int] | None = None,
    ) -> dict[str, int]:
        """Mirror the two base Discord roles into course staff profiles.

        Existing manual profiles keep their preferences. Profiles created only
        by this synchronizer are deactivated if the member loses both roles.
        """
        normalized: dict[int, dict[str, Any]] = {}
        for item in staff:
            discord_id = int(item["discord_id"])
            scope = str(item["role_scope"]).upper()
            if scope not in {"INSTRUCTOR", "AUXILIARY", "BOTH"}:
                raise ValidationError("Escopo automático de cursos inválido.")
            normalized[discord_id] = {
                "discord_id": discord_id,
                "display_name": str(item["display_name"]).strip() or str(discord_id),
                "role_scope": scope,
            }
        observed = (
            {int(item) for item in observed_discord_ids}
            if observed_discord_ids is not None
            else None
        )
        now = self.clock()
        created = updated = deactivated = 0
        async with self.database.transaction() as db:
            existing_rows = await (
                await db.execute(
                    "SELECT * FROM course_instructor_profiles WHERE guild_id=?",
                    (guild_id,),
                )
            ).fetchall()
            existing = {int(row["discord_id"]): row for row in existing_rows}
            for discord_id, item in normalized.items():
                scope = str(item["role_scope"])
                primary = scope in {"INSTRUCTOR", "BOTH"}
                auxiliary = scope in {"AUXILIARY", "BOTH"}
                row = existing.get(discord_id)
                if row is None:
                    await db.execute(
                        """INSERT INTO course_instructor_profiles(
                               guild_id,discord_id,display_name,active,can_primary,can_auxiliary,
                               can_assume,reserve_mode,availability_json,role_scope,
                               registration_source,created_at,updated_at
                           ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (
                            guild_id,
                            discord_id,
                            item["display_name"],
                            1,
                            int(primary),
                            int(auxiliary),
                            int(primary or auxiliary),
                            0,
                            "{}",
                            scope,
                            "AUTO_ROLE",
                            now,
                            now,
                        ),
                    )
                    created += 1
                else:
                    # The minute reconciliation runs for every guild. A no-op
                    # UPDATE still fires roster-dirty triggers and appends an
                    # audit event, so write only when Discord role state or
                    # the visible name actually changed.
                    if (
                        str(row["display_name"]) == item["display_name"]
                        and int(row["active"]) == 1
                        and str(row["role_scope"]) == scope
                        and (not primary or int(row["can_primary"]) == 1)
                        and (not auxiliary or int(row["can_auxiliary"]) == 1)
                        and int(row["can_assume"]) == 1
                    ):
                        continue
                    await db.execute(
                        """UPDATE course_instructor_profiles
                           SET display_name=?,active=1,role_scope=?,
                               can_primary=CASE WHEN ?=1 THEN 1 ELSE can_primary END,
                               can_auxiliary=CASE WHEN ?=1 THEN 1 ELSE can_auxiliary END,
                               can_assume=CASE WHEN ?=1 THEN 1 ELSE can_assume END,
                               updated_at=?
                           WHERE guild_id=? AND discord_id=?""",
                        (
                            item["display_name"],
                            scope,
                            int(primary),
                            int(auxiliary),
                            int(primary or auxiliary),
                            now,
                            guild_id,
                            discord_id,
                        ),
                    )
                    updated += 1
            for discord_id, row in existing.items():
                if str(row["role_scope"] or "NONE") == "NONE" or discord_id in normalized:
                    continue
                if observed is not None and discord_id not in observed:
                    continue
                active = 0 if str(row["registration_source"]) == "AUTO_ROLE" else int(row["active"])
                await db.execute(
                    "UPDATE course_instructor_profiles SET role_scope='NONE',active=?,updated_at=? WHERE guild_id=? AND discord_id=?",
                    (active, now, guild_id, discord_id),
                )
                deactivated += int(active == 0)
            if created or updated or deactivated:
                await self.audit.record(
                    guild_id,
                    "COURSE_ROLE_STAFF_SYNCED",
                    actor_id=actor_id,
                    after={"created": created, "updated": updated, "deactivated": deactivated},
                    connection=db,
                )
        return {"created": created, "updated": updated, "deactivated": deactivated}

    @block_source_cutover_writes("Instrutores")
    async def deactivate_instructor(
        self, guild_id: int, instructor_id: int, actor_id: int, *, reason: str = ""
    ) -> dict[str, object]:
        """Soft-remove an instructor while retaining history and qualifications."""
        now = self.clock()
        async with self.database.transaction() as db:
            profile = await (
                await db.execute(
                    "SELECT * FROM course_instructor_profiles WHERE guild_id=? AND id=?",
                    (guild_id, instructor_id),
                )
            ).fetchone()
            if not profile:
                raise NotFoundError("Instrutor não encontrado.")
            await db.execute(
                "UPDATE course_instructor_profiles SET active=0,updated_at=? WHERE guild_id=? AND id=?",
                (now, guild_id, instructor_id),
            )
            await db.execute(
                "UPDATE course_instructor_habilitations SET active=0,updated_at=? WHERE instructor_id=?",
                (now, instructor_id),
            )
            await db.execute(
                "DELETE FROM course_schedule_rule_auxiliaries WHERE instructor_id=?",
                (instructor_id,),
            )
            await db.execute(
                "DELETE FROM course_class_auxiliaries WHERE instructor_id=?",
                (instructor_id,),
            )
            await db.execute(
                """UPDATE course_schedule_rules
                   SET primary_instructor_id=CASE WHEN primary_instructor_id=? THEN NULL ELSE primary_instructor_id END,
                       auxiliary_instructor_id=CASE WHEN auxiliary_instructor_id=? THEN NULL ELSE auxiliary_instructor_id END,
                       updated_at=?
                   WHERE guild_id=?""",
                (instructor_id, instructor_id, now, guild_id),
            )
            await db.execute(
                """UPDATE course_classes
                   SET primary_instructor_id=CASE WHEN primary_instructor_id=? THEN NULL ELSE primary_instructor_id END,
                       auxiliary_instructor_id=CASE WHEN auxiliary_instructor_id=? THEN NULL ELSE auxiliary_instructor_id END,
                       status=CASE WHEN status IN ('SCHEDULED','CHANGED','POSTPONED') AND (primary_instructor_id=? OR auxiliary_instructor_id=?) THEN 'WAITING_INSTRUCTOR' ELSE status END,
                       updated_at=?
                   WHERE guild_id=? AND scheduled_at>=?""",
                (instructor_id, instructor_id, instructor_id, instructor_id, now, guild_id, now),
            )
            await self.audit.record(
                guild_id,
                "COURSE_INSTRUCTOR_DEACTIVATED",
                actor_id=actor_id,
                target_id=int(profile["discord_id"]),
                before={"active": int(profile["active"])},
                after={"active": 0},
                reason=reason,
                connection=db,
            )
        return {
            "instructor_id": instructor_id,
            "discord_id": int(profile["discord_id"]),
            "active": False,
        }

    async def deactivate_departed_instructors(
        self,
        guild_id: int,
        present_discord_ids: set[int],
        actor_id: int,
        *,
        reason: str = "",
    ) -> list[dict[str, object]]:
        """Deactivate active profiles absent from a complete Discord snapshot."""
        rows = await self.database.fetchall(
            "SELECT id,discord_id FROM course_instructor_profiles "
            "WHERE guild_id=? AND active=1 ORDER BY id",
            (guild_id,),
        )
        removed: list[dict[str, object]] = []
        for row in rows:
            if int(row["discord_id"]) in present_discord_ids:
                continue
            removed.append(
                await self.deactivate_instructor(
                    guild_id, int(row["id"]), actor_id, reason=reason
                )
            )
        return removed

    @block_source_cutover_writes("Habilitações")
    async def set_instructor_habilitation(
        self,
        guild_id: int,
        actor_id: int,
        instructor_id: int,
        course_id: int,
        *,
        priority: int = 0,
        active: bool = True,
    ):
        now = self.clock()
        async with self.database.transaction() as db:
            profile = await (
                await db.execute(
                    "SELECT discord_id FROM course_instructor_profiles WHERE guild_id=? AND id=?",
                    (guild_id, instructor_id),
                )
            ).fetchone()
            if not profile:
                raise NotFoundError("Instrutor não encontrado.")
            course = await (
                await db.execute(
                    "SELECT id FROM course_catalog WHERE guild_id=? AND id=? AND active=1",
                    (guild_id, course_id),
                )
            ).fetchone()
            if not course:
                raise NotFoundError("Curso ativo não encontrado.")
            await db.execute(
                "INSERT INTO course_instructor_habilitations(instructor_id,course_id,priority,active,created_at,updated_at) VALUES(?,?,?,?,?,?) ON CONFLICT(instructor_id,course_id) DO UPDATE SET priority=excluded.priority,active=excluded.active,updated_at=excluded.updated_at",
                (instructor_id, course_id, priority, int(active), now, now),
            )
            await self.audit.record(
                guild_id,
                "COURSE_INSTRUCTOR_HABILITATION_UPDATED",
                actor_id=actor_id,
                target_id=instructor_id,
                after={"course_id": course_id, "priority": priority, "active": active},
                connection=db,
            )
        return {
            "instructor_id": instructor_id,
            "course_id": course_id,
            "priority": priority,
            "active": active,
        }

    @block_source_cutover_writes("Habilitações")
    async def set_instructor_course_selections(
        self,
        guild_id: int,
        actor_id: int,
        instructor_id: int,
        course_ids: Iterable[int],
    ) -> list[int]:
        """Replace, atomically, the courses selected by one staff profile."""
        selected = list(dict.fromkeys(int(item) for item in course_ids))
        async with self.database.transaction() as db:
            profile = await (
                await db.execute(
                    "SELECT discord_id FROM course_instructor_profiles WHERE guild_id=? AND id=? AND active=1",
                    (guild_id, instructor_id),
                )
            ).fetchone()
            if not profile:
                raise NotFoundError("Instrutor não encontrado.")
            valid = await (
                await db.execute(
                    "SELECT id FROM course_catalog WHERE guild_id=? AND active=1",
                    (guild_id,),
                )
            ).fetchall()
            valid_ids = {int(row["id"]) for row in valid}
            if any(item not in valid_ids for item in selected):
                raise ValidationError("A seleção contém curso inativo ou inexistente.")
            now = self.clock()
            await db.execute(
                "UPDATE course_instructor_habilitations SET active=0,updated_at=? WHERE instructor_id=?",
                (now, instructor_id),
            )
            for priority, course_id in enumerate(selected, start=1):
                await db.execute(
                    "INSERT INTO course_instructor_habilitations(instructor_id,course_id,priority,active,created_at,updated_at) VALUES(?,?,?,?,?,?) ON CONFLICT(instructor_id,course_id) DO UPDATE SET priority=excluded.priority,active=1,updated_at=excluded.updated_at",
                    (instructor_id, course_id, len(selected) - priority, 1, now, now),
                )
            await self.audit.record(
                guild_id,
                "COURSE_INSTRUCTOR_SELECTIONS_REPLACED",
                actor_id=actor_id,
                target_id=instructor_id,
                after={"course_ids": selected},
                connection=db,
            )
        return selected

    async def course_staff_roles(self, guild_id: int, course_id: int, *, active_only: bool = True):
        where = "AND active=1" if active_only else ""
        return await self.database.fetchall(
            f"SELECT * FROM course_staff_roles WHERE guild_id=? AND course_id=? {where} ORDER BY staff_type",
            (guild_id, course_id),
        )

    async def upsert_course_staff_role(
        self,
        guild_id: int,
        course_id: int,
        staff_type: str,
        role_id: int,
        role_name: str,
    ) -> None:
        staff_type = staff_type.upper()
        if staff_type not in {"INSTRUCTOR", "AUXILIARY"} or role_id <= 0:
            raise ValidationError("Cargo de equipe de curso inválido.")
        now = self.clock()
        await self.database.execute(
            "INSERT INTO course_staff_roles(guild_id,course_id,staff_type,role_id,role_name,active,created_at,updated_at) VALUES(?,?,?,?,?,1,?,?) ON CONFLICT(guild_id,course_id,staff_type) DO UPDATE SET role_id=excluded.role_id,role_name=excluded.role_name,active=1,updated_at=excluded.updated_at",
            (guild_id, course_id, staff_type, role_id, role_name, now, now),
        )

    async def habilitated_instructors(self, guild_id: int, course_id: int):
        return await self.database.fetchall(
            """SELECT i.*, h.priority FROM course_instructor_profiles i
               LEFT JOIN course_instructor_habilitations h
                 ON h.instructor_id=i.id AND h.course_id=? AND h.active=1
               WHERE i.guild_id=? AND i.active=1
                 AND (h.course_id IS NOT NULL OR i.role_scope<>'NONE')
               ORDER BY COALESCE(h.priority,0) DESC, i.display_name""",
            (course_id, guild_id),
        )

    @block_source_cutover_writes("Agenda de cursos")
    async def create_schedule_rule(
        self,
        guild_id: int,
        actor_id: int,
        *,
        course_id: int,
        weekday: int,
        start_minute: int,
        duration_minute: int,
        capacity: int,
        primary_instructor_id: int | None = None,
        auxiliary_instructor_id: int | None = None,
        auxiliary_instructor_ids: Iterable[int] | None = None,
        recurrence: str = "WEEKLY",
        effective_from: int | None = None,
        effective_to: int | None = None,
        channel_id: int | None = None,
        voice_channel_id: int | None = None,
    ):
        if (
            not 0 <= weekday <= 6
            or not 0 <= start_minute < 1440
            or duration_minute < 1
            or capacity < 1
        ):
            raise ValidationError("Regra de agenda inválida.")
        now = self.clock()
        auxiliary_ids = list(
            dict.fromkeys(
                int(item) for item in (auxiliary_instructor_ids or []) if item is not None
            )
        )
        if (
            auxiliary_instructor_id is not None
            and int(auxiliary_instructor_id) not in auxiliary_ids
        ):
            auxiliary_ids.insert(0, int(auxiliary_instructor_id))
        if primary_instructor_id is not None and int(primary_instructor_id) in auxiliary_ids:
            raise ValidationError("O instrutor principal não pode ser auxiliar da mesma turma.")
        async with self.database.transaction() as db:
            course = await (
                await db.execute(
                    "SELECT id FROM course_catalog WHERE guild_id=? AND id=? AND active=1",
                    (guild_id, course_id),
                )
            ).fetchone()
            if not course:
                raise NotFoundError("Curso ativo não encontrado.")
            checks = [(primary_instructor_id, "can_primary")] if primary_instructor_id else []
            checks.extend((item, "can_auxiliary") for item in auxiliary_ids)
            for instructor_id, capability in checks:
                if instructor_id is None:
                    continue
                profile = await (
                    await db.execute(
                        "SELECT * FROM course_instructor_profiles WHERE guild_id=? AND id=? AND active=1",
                        (guild_id, instructor_id),
                    )
                ).fetchone()
                if not profile or not bool(profile[capability]):
                    raise ValidationError(
                        "Instrutor selecionado não possui habilitação operacional."
                    )
                role = "PRIMARY" if capability == "can_primary" else "AUXILIARY"
                if not await self._profile_course_allowed(db, profile, course_id, role):
                    raise ValidationError("Instrutor não está habilitado neste curso.")
            staff_ids = [int(primary_instructor_id)] if primary_instructor_id else []
            staff_ids.extend(auxiliary_ids)
            conflict = None
            if staff_ids:
                placeholders = ",".join("?" for _ in staff_ids)
                conflict = await (
                    await db.execute(
                        f"""SELECT 1 FROM course_schedule_rules r
                            WHERE r.guild_id=? AND r.active=1 AND r.weekday=?
                              AND (r.primary_instructor_id IN ({placeholders})
                                   OR r.auxiliary_instructor_id IN ({placeholders})
                                   OR EXISTS (SELECT 1 FROM course_schedule_rule_auxiliaries ra
                                              WHERE ra.rule_id=r.id AND ra.instructor_id IN ({placeholders})))
                              AND r.start_minute < ? + ?
                              AND r.start_minute + r.duration_minute > ? LIMIT 1""",
                        (
                            guild_id,
                            weekday,
                            *staff_ids,
                            *staff_ids,
                            *staff_ids,
                            start_minute,
                            duration_minute,
                            start_minute,
                        ),
                    )
                ).fetchone()
            if conflict:
                raise ConflictError("Instrutor ou auxiliar possui conflito de horário.")
            cur = await db.execute(
                "INSERT INTO course_schedule_rules(guild_id,course_id,weekday,start_minute,duration_minute,capacity,primary_instructor_id,auxiliary_instructor_id,recurrence,effective_from,effective_to,channel_id,voice_channel_id,created_by,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    guild_id,
                    course_id,
                    weekday,
                    start_minute,
                    duration_minute,
                    capacity,
                    primary_instructor_id,
                    auxiliary_ids[0] if auxiliary_ids else None,
                    recurrence,
                    effective_from,
                    effective_to,
                    channel_id,
                    voice_channel_id,
                    actor_id,
                    now,
                    now,
                ),
            )
            rule_id = int(cur.lastrowid)
            for auxiliary_id in auxiliary_ids:
                await db.execute(
                    "INSERT OR IGNORE INTO course_schedule_rule_auxiliaries(rule_id,instructor_id,assigned_by,assigned_at) VALUES(?,?,?,?)",
                    (rule_id, auxiliary_id, actor_id, now),
                )
            await self.audit.record(
                guild_id,
                "COURSE_SCHEDULE_RULE_CREATED",
                actor_id=actor_id,
                target_id=rule_id,
                after={"course_id": course_id, "weekday": weekday, "start_minute": start_minute},
                connection=db,
            )
        return dict(
            await self.database.fetchone(
                "SELECT * FROM course_schedule_rules WHERE id=?", (rule_id,)
            )
        )

    async def schedule_rules(self, guild_id: int, *, active_only: bool = True):
        return await self.database.fetchall(
            "SELECT r.*, c.name AS course_name FROM course_schedule_rules r JOIN course_catalog c ON c.id=r.course_id WHERE r.guild_id=?"
            + (" AND r.active=1 AND c.active=1" if active_only else "")
            + " ORDER BY r.weekday,r.start_minute,r.id",
            (guild_id,),
        )

    async def _is_blocked(self, db: aiosqlite.Connection, guild_id: int, at: int) -> bool:
        row = await (
            await db.execute(
                "SELECT 1 FROM course_blackout_dates WHERE guild_id=? AND active=1 AND starts_at<=? AND ends_at>? UNION ALL SELECT 1 FROM course_schedule_suspensions WHERE guild_id=? AND starts_at<=? AND ends_at>? LIMIT 1",
                (guild_id, at, at, guild_id, at, at),
            )
        ).fetchone()
        return row is not None

    @block_source_cutover_writes("Turmas")
    async def generate_classes(
        self, guild_id: int, actor_id: int, *, starts_at: int, ends_at: int
    ) -> list[dict[str, Any]]:
        if ends_at <= starts_at:
            raise ValidationError("Intervalo da agenda inválido.")
        created: list[dict[str, Any]] = []
        async with self.database.transaction() as db:
            rules = await (
                await db.execute(
                    "SELECT r.* FROM course_schedule_rules r JOIN course_catalog c ON c.id=r.course_id AND c.active=1 WHERE r.guild_id=? AND r.active=1",
                    (guild_id,),
                )
            ).fetchall()
            cursor_day = datetime.fromtimestamp(starts_at / 1000, tz=UTC).date()
            last_day = datetime.fromtimestamp((ends_at - 1) / 1000, tz=UTC).date()
            while cursor_day <= last_day:
                for rule in rules:
                    if cursor_day.weekday() != int(rule["weekday"]):
                        continue
                    at = (
                        int(
                            datetime(
                                cursor_day.year,
                                cursor_day.month,
                                cursor_day.day,
                                tzinfo=UTC,
                            ).timestamp()
                            * 1000
                        )
                        + int(rule["start_minute"]) * 60_000
                    )
                    if rule["effective_from"] is not None and at < int(rule["effective_from"]):
                        continue
                    if rule["effective_to"] is not None and at >= int(rule["effective_to"]):
                        continue
                    if at < starts_at or at >= ends_at or await self._is_blocked(db, guild_id, at):
                        continue
                    # A remarcação altera ``scheduled_at``, mas a turma continua
                    # representando a mesma ocorrência semanal. Consultar apenas o
                    # horário atual fazia uma nova execução do materializador criar
                    # outra turma para a data original.
                    exists = await (
                        await db.execute(
                            """SELECT id FROM course_classes
                               WHERE guild_id=? AND schedule_rule_id=?
                                 AND (scheduled_at=? OR original_scheduled_at=?)""",
                            (guild_id, rule["id"], at, at),
                        )
                    ).fetchone()
                    if exists:
                        continue
                    cur = await db.execute(
                        "INSERT INTO course_classes(guild_id,course_id,schedule_rule_id,scheduled_at,duration_minute,capacity,primary_instructor_id,auxiliary_instructor_id,status,original_scheduled_at,original_primary_instructor_id,original_auxiliary_instructor_id,next_action,channel_id,voice_channel_id,created_by,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            guild_id,
                            rule["course_id"],
                            rule["id"],
                            at,
                            rule["duration_minute"],
                            rule["capacity"],
                            None,
                            None,
                            "WAITING_INSTRUCTOR",
                            at,
                            None,
                            None,
                            "Equipe deve assumir manualmente",
                            rule["channel_id"],
                            rule["voice_channel_id"],
                            actor_id,
                            self.clock(),
                            self.clock(),
                        ),
                    )
                    class_id = int(cur.lastrowid)
                    await db.execute(
                        "INSERT INTO course_class_history(guild_id,class_id,action,actor_id,after_json,origin,created_at) VALUES(?,?,?,?,?,?,?)",
                        (
                            guild_id,
                            class_id,
                            "CREATED",
                            actor_id,
                            json.dumps({"scheduled_at": at, "course_id": rule["course_id"]}),
                            "SYSTEM",
                            self.clock(),
                        ),
                    )
                    created.append(
                        dict(
                            await (
                                await db.execute(
                                    "SELECT * FROM course_classes WHERE id=?", (class_id,)
                                )
                            ).fetchone()
                        )
                    )
                cursor_day += timedelta(days=1)
        return created

    @block_source_cutover_writes("Lacunas da agenda de cursos")
    async def fill_daily_schedule_gaps(
        self,
        guild_id: int,
        actor_id: int,
        *,
        starts_at: int,
        ends_at: int,
        timezone_name: str = "America/Sao_Paulo",
    ) -> dict[str, list[int] | list[str]]:
        """Reuse the last same-weekday class for future days with no class or rule."""
        if ends_at <= starts_at:
            raise ValidationError("Intervalo da agenda inválido.")
        try:
            timezone = ZoneInfo(timezone_name)
        except ZoneInfoNotFoundError as exc:
            raise ValidationError("Fuso horário da agenda inválido.") from exc
        start_day = datetime.fromtimestamp(starts_at / 1000, timezone).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        end = datetime.fromtimestamp(ends_at / 1000, timezone)
        created: list[int] = []
        missing: list[str] = []
        async with self.database.transaction() as db:
            target = start_day + timedelta(days=1)
            while target < end:
                day_start = int(target.timestamp() * 1000)
                day_end = int((target + timedelta(days=1)).timestamp() * 1000)
                existing = await (
                    await db.execute(
                        """SELECT c.status FROM course_classes c
                           JOIN course_catalog cc ON cc.id=c.course_id AND cc.active=1
                           WHERE c.guild_id=? AND c.intensive_session_id IS NULL
                             AND c.scheduled_at>=? AND c.scheduled_at<?""",
                        (guild_id, day_start, day_end),
                    )
                ).fetchall()
                if any(row["status"] not in {"CANCELLED", "COMPLETED"} for row in existing):
                    target += timedelta(days=1)
                    continue
                if existing:
                    missing.append(target.date().isoformat())
                    target += timedelta(days=1)
                    continue
                rule = await (
                    await db.execute(
                        """SELECT 1 FROM course_schedule_rules r
                           JOIN course_catalog cc ON cc.id=r.course_id AND cc.active=1
                           WHERE r.guild_id=? AND r.active=1 AND r.weekday=?
                             AND (r.effective_from IS NULL OR r.effective_from<?)
                             AND (r.effective_to IS NULL OR r.effective_to>?)
                           LIMIT 1""",
                        (guild_id, target.weekday(), day_end, day_start),
                    )
                ).fetchone()
                if rule:
                    missing.append(target.date().isoformat())
                    target += timedelta(days=1)
                    continue
                history = await (
                    await db.execute(
                        """SELECT c.course_id,c.scheduled_at,c.duration_minute,c.capacity
                           FROM course_classes c
                           JOIN course_catalog cc ON cc.id=c.course_id AND cc.active=1
                           WHERE c.guild_id=? AND c.intensive_session_id IS NULL
                             AND c.scheduled_at<? AND c.status<>'CANCELLED'
                           ORDER BY c.scheduled_at DESC LIMIT 500""",
                        (guild_id, day_start),
                    )
                ).fetchall()
                source = next(
                    (
                        row for row in history
                        if datetime.fromtimestamp(
                            int(row["scheduled_at"]) / 1000, timezone
                        ).weekday() == target.weekday()
                    ),
                    None,
                )
                if source is None:
                    missing.append(target.date().isoformat())
                    target += timedelta(days=1)
                    continue
                source_time = datetime.fromtimestamp(int(source["scheduled_at"]) / 1000, timezone)
                at = int(
                    target.replace(
                        hour=source_time.hour,
                        minute=source_time.minute,
                        second=source_time.second,
                    ).timestamp() * 1000
                )
                if await self._is_blocked(db, guild_id, at):
                    missing.append(target.date().isoformat())
                    target += timedelta(days=1)
                    continue
                now = self.clock()
                cursor = await db.execute(
                    """INSERT INTO course_classes(
                           guild_id,course_id,scheduled_at,duration_minute,capacity,status,
                           extra,original_scheduled_at,next_action,created_by,created_at,updated_at
                       ) VALUES(?,?,?,?,?,'WAITING_INSTRUCTOR',1,?, 'Equipe deve assumir manualmente',?,?,?)""",
                    (
                        guild_id, source["course_id"], at, source["duration_minute"],
                        source["capacity"], at, actor_id, now, now,
                    ),
                )
                class_id = int(cursor.lastrowid)
                await db.execute(
                    """INSERT INTO course_class_history(
                           guild_id,class_id,action,actor_id,after_json,origin,created_at
                       ) VALUES(?,?, 'DAILY_GAP_FILLED',?,?, 'SYSTEM',?)""",
                    (
                        guild_id, class_id, actor_id,
                        json.dumps({"source_scheduled_at": int(source["scheduled_at"])}), now,
                    ),
                )
                await self.audit.record(
                    guild_id,
                    "COURSE_DAILY_GAP_FILLED",
                    actor_id=actor_id,
                    target_id=class_id,
                    after={"course_id": int(source["course_id"]), "scheduled_at": at},
                    connection=db,
                )
                created.append(class_id)
                target += timedelta(days=1)
        return {"created": created, "missing": missing}

    @block_source_cutover_writes("Intensivão de cursos")
    async def ensure_weekend_intensives(
        self,
        guild_id: int,
        actor_id: int,
        *,
        starts_at: int,
        ends_at: int,
        timezone_name: str = "America/Sao_Paulo",
    ) -> list[dict[str, Any]]:
        """Materialize one 17:00 session per weekend day in the rolling window.

        Its course snapshot only defines which individual evaluations are due;
        it does not create qualifications, staff assignments, or enrolments.
        """
        if ends_at <= starts_at:
            raise ValidationError("Intervalo da agenda inválido.")
        try:
            timezone = ZoneInfo(timezone_name)
        except ZoneInfoNotFoundError as exc:
            raise ValidationError("Fuso da agenda inválido.") from exc
        first_day = datetime.fromtimestamp(starts_at / 1000, timezone).date()
        last_day = datetime.fromtimestamp((ends_at - 1) / 1000, timezone).date()
        now = self.clock()
        async with self.database.transaction() as db:
            await db.execute(
                """UPDATE course_intensive_sessions SET status='AWAITING_RESULTS',updated_at=?
                   WHERE guild_id=? AND status='SCHEDULED' AND scheduled_at<?""",
                (now, guild_id, starts_at),
            )
            courses = await (
                await db.execute(
                    "SELECT id FROM course_catalog WHERE guild_id=? AND active=1 ORDER BY id",
                    (guild_id,),
                )
            ).fetchall()
            day = first_day
            while day <= last_day:
                if day.weekday() in {5, 6} and courses:
                    at = int(
                        datetime(day.year, day.month, day.day, 17, tzinfo=timezone).timestamp()
                        * 1000
                    )
                    if starts_at <= at < ends_at and not await self._is_blocked(db, guild_id, at):
                        await db.execute(
                            """INSERT OR IGNORE INTO course_intensive_sessions(
                                   guild_id,scheduled_at,created_by,created_at,updated_at
                               ) VALUES(?,?,?,?,?)""",
                            (guild_id, at, actor_id, now, now),
                        )
                        session = await (
                            await db.execute(
                                "SELECT id,status FROM course_intensive_sessions WHERE guild_id=? AND scheduled_at=?",
                                (guild_id, at),
                            )
                        ).fetchone()
                        if session["status"] == "SCHEDULED":
                            for course in courses:
                                await db.execute(
                                    "INSERT OR IGNORE INTO course_intensive_courses(session_id,course_id) VALUES(?,?)",
                                    (session["id"], course["id"]),
                                )
                day += timedelta(days=1)
            rows = await (
                await db.execute(
                    """SELECT s.*, COUNT(sc.course_id) AS course_count
                       FROM course_intensive_sessions s
                       JOIN course_intensive_courses sc ON sc.session_id=s.id
                       WHERE s.guild_id=? AND s.scheduled_at>=? AND s.scheduled_at<?
                       GROUP BY s.id ORDER BY s.scheduled_at,s.id""",
                    (guild_id, starts_at, ends_at),
                )
            ).fetchall()
        return [dict(row) for row in rows]

    async def intensive_sessions(
        self, guild_id: int, *, starts_at: int, ends_at: int
    ) -> list[dict[str, Any]]:
        rows = await self.database.fetchall(
            """SELECT s.*, COUNT(sc.course_id) AS course_count,
                      (SELECT COUNT(*) FROM course_intensive_enrollments e
                       WHERE e.session_id=s.id AND e.status='ENROLLED') AS enrolled_count
               FROM course_intensive_sessions s
               JOIN course_intensive_courses sc ON sc.session_id=s.id
               WHERE s.guild_id=? AND s.scheduled_at>=? AND s.scheduled_at<?
               GROUP BY s.id ORDER BY s.scheduled_at,s.id""",
            (guild_id, starts_at, ends_at),
        )
        return [dict(row) for row in rows]

    @block_source_cutover_writes("Cancelamento do intensivão")
    async def cancel_intensive(
        self, guild_id: int, session_id: int, actor_id: int, *, reason: str
    ) -> dict[str, Any]:
        if not reason.strip():
            raise ValidationError("Informe o motivo do cancelamento.")
        now = self.clock()
        async with self.database.transaction() as db:
            session = await (
                await db.execute(
                    "SELECT * FROM course_intensive_sessions WHERE guild_id=? AND id=?",
                    (guild_id, session_id),
                )
            ).fetchone()
            if not session:
                raise NotFoundError("Intensivão não encontrado.")
            if session["status"] != "SCHEDULED" or int(session["scheduled_at"]) <= now:
                raise ConflictError("Somente intensivões futuros podem ser cancelados.")
            await db.execute(
                """UPDATE course_intensive_sessions
                   SET status='CANCELLED',cancellation_reason=?,updated_at=?
                   WHERE guild_id=? AND id=?""",
                (reason.strip(), now, guild_id, session_id),
            )
            await db.execute(
                """UPDATE course_intensive_enrollments SET status='CANCELLED',updated_at=?
                   WHERE session_id=? AND status='ENROLLED'""",
                (now, session_id),
            )
            await self.audit.record(
                guild_id, "COURSE_INTENSIVE_CANCELLED", actor_id=actor_id,
                target_id=session_id, after={"reason": reason.strip()}, connection=db,
            )
        return {"session_id": session_id, "status": "CANCELLED"}

    @block_source_cutover_writes("Equipe do intensivão")
    async def claim_intensive_staff_role(
        self, guild_id: int, session_id: int, discord_id: int, *, role: str,
        timezone_name: str = "America/Sao_Paulo",
    ) -> dict[str, Any]:
        normalized_role = role.upper()
        if normalized_role not in {"PRIMARY", "AUXILIARY"}:
            raise ValidationError("Função de curso inválida.")
        now = self.clock()
        async with self.database.transaction() as db:
            session = await (
                await db.execute(
                    "SELECT * FROM course_intensive_sessions WHERE guild_id=? AND id=?",
                    (guild_id, session_id),
                )
            ).fetchone()
            if not session:
                raise NotFoundError("Intensivão não encontrado.")
            if session["status"] != "SCHEDULED" or int(session["scheduled_at"]) <= now:
                raise ConflictError("Este intensivão não aceita mais equipe.")
            profile = await self._instructor_profile_for_discord(db, guild_id, discord_id)
            capability = "can_primary" if normalized_role == "PRIMARY" else "can_auxiliary"
            if not profile or not profile["can_assume"] or not profile[capability]:
                raise PermissionDenied("Seu perfil não está habilitado para esta função.")
            if not self._availability_allows(
                profile, int(session["scheduled_at"]), 60, timezone_name=timezone_name
            ):
                raise ConflictError("O intensivão está fora da sua disponibilidade.")
            course_rows = await (
                await db.execute(
                    "SELECT course_id FROM course_intensive_courses WHERE session_id=?",
                    (session_id,),
                )
            ).fetchall()
            if not any(
                [
                    await self._profile_course_allowed(
                        db, profile, int(course["course_id"]), normalized_role
                    )
                    for course in course_rows
                ]
            ):
                raise PermissionDenied("Seu perfil não está habilitado para os cursos deste intensivão.")
            existing = await (
                await db.execute(
                    "SELECT role FROM course_intensive_staff WHERE session_id=? AND instructor_id=?",
                    (session_id, profile["id"]),
                )
            ).fetchone()
            if existing:
                if existing["role"] == normalized_role:
                    return {"session_id": session_id, "role": normalized_role, "status": "ALREADY_ASSIGNED"}
                raise ConflictError("Você já assumiu outra função neste intensivão.")
            await db.execute(
                "INSERT INTO course_intensive_staff(session_id,instructor_id,role,joined_at) VALUES(?,?,?,?)",
                (session_id, profile["id"], normalized_role, now),
            )
            await self.audit.record(
                guild_id, "COURSE_INTENSIVE_STAFF_JOINED", actor_id=discord_id,
                target_id=discord_id,
                after={"session_id": session_id, "role": normalized_role}, connection=db,
            )
        return {"session_id": session_id, "role": normalized_role, "status": "ASSIGNED"}

    @block_source_cutover_writes("Inscrição no intensivão")
    async def enroll_in_intensive(
        self, guild_id: int, session_id: int, discord_id: int
    ) -> dict[str, Any]:
        now = self.clock()
        async with self.database.transaction() as db:
            session = await (
                await db.execute(
                    "SELECT * FROM course_intensive_sessions WHERE guild_id=? AND id=?",
                    (guild_id, session_id),
                )
            ).fetchone()
            if not session:
                raise NotFoundError("Intensivão não encontrado.")
            if session["status"] != "SCHEDULED" or int(session["scheduled_at"]) <= now:
                raise ConflictError("Inscrições encerradas para este intensivão.")
            member = await (
                await db.execute(
                    "SELECT id FROM members WHERE guild_id=? AND discord_id=? AND status='ACTIVE'",
                    (guild_id, discord_id),
                )
            ).fetchone()
            if not member:
                raise ValidationError("Somente membros ativos podem se inscrever.")
            existing = await (
                await db.execute(
                    "SELECT status FROM course_intensive_enrollments WHERE session_id=? AND member_id=?",
                    (session_id, member["id"]),
                )
            ).fetchone()
            if existing and existing["status"] == "ENROLLED":
                return {"session_id": session_id, "status": "ENROLLED", "already_enrolled": True}
            await db.execute(
                """INSERT INTO course_intensive_enrollments(
                       session_id,member_id,discord_id,status,enrolled_at,updated_at
                   ) VALUES(?,?,?,'ENROLLED',?,?)
                   ON CONFLICT(session_id,member_id) DO UPDATE SET
                       status='ENROLLED',enrolled_at=excluded.enrolled_at,
                       updated_at=excluded.updated_at""",
                (session_id, member["id"], discord_id, now, now),
            )
            await self.audit.record(
                guild_id, "COURSE_INTENSIVE_ENROLLED", actor_id=discord_id,
                target_id=discord_id, after={"session_id": session_id}, connection=db,
            )
        return {"session_id": session_id, "status": "ENROLLED", "already_enrolled": False}

    @block_source_cutover_writes("Avaliação do intensivão")
    async def assess_intensive_course(
        self,
        guild_id: int,
        session_id: int,
        course_id: int,
        discord_id: int,
        assessor_id: int,
        *,
        result: str,
    ) -> dict[str, Any]:
        normalized_result = result.upper()
        if normalized_result not in {"APPROVED", "FAILED", "ABSENT"}:
            raise ValidationError("Resultado do curso inválido.")
        now = self.clock()
        async with self.database.transaction() as db:
            session = await (
                await db.execute(
                    "SELECT * FROM course_intensive_sessions WHERE guild_id=? AND id=?",
                    (guild_id, session_id),
                )
            ).fetchone()
            if not session:
                raise NotFoundError("Intensivão não encontrado.")
            if session["status"] == "CANCELLED" or now < int(session["scheduled_at"]):
                raise ConflictError("A avaliação só pode ocorrer após o início do intensivão.")
            course = await (
                await db.execute(
                    """SELECT c.* FROM course_intensive_courses sc
                       JOIN course_catalog c ON c.id=sc.course_id AND c.guild_id=?
                       WHERE sc.session_id=? AND sc.course_id=?""",
                    (guild_id, session_id, course_id),
                )
            ).fetchone()
            if not course:
                raise NotFoundError("Curso não pertence a este intensivão.")
            assessor = await self._instructor_profile_for_discord(db, guild_id, assessor_id)
            if not assessor or not await self._profile_course_allowed(
                db, assessor, course_id, "PRIMARY"
            ):
                raise PermissionDenied("Você não está habilitado para avaliar este curso.")
            assignment = await (
                await db.execute(
                    """SELECT 1 FROM course_intensive_staff
                       WHERE session_id=? AND instructor_id=? AND role='PRIMARY'""",
                    (session_id, assessor["id"]),
                )
            ).fetchone()
            if not assignment:
                raise PermissionDenied("Somente instrutores responsáveis por este intensivão podem avaliar.")
            enrollment = await (
                await db.execute(
                    """SELECT e.member_id,m.rank_id FROM course_intensive_enrollments e
                       JOIN members m ON m.id=e.member_id AND m.guild_id=? AND m.status='ACTIVE'
                       WHERE e.session_id=? AND e.discord_id=? AND e.status='ENROLLED'""",
                    (guild_id, session_id, discord_id),
                )
            ).fetchone()
            if not enrollment:
                raise ValidationError("Membro não possui inscrição ativa neste intensivão.")
            existing = await (
                await db.execute(
                    """SELECT result FROM course_intensive_results
                       WHERE session_id=? AND course_id=? AND member_id=?""",
                    (session_id, course_id, enrollment["member_id"]),
                )
            ).fetchone()
            if existing:
                if existing["result"] == normalized_result:
                    return {"session_id": session_id, "course_id": course_id,
                            "discord_id": discord_id, "result": normalized_result,
                            "already_assessed": True}
                raise ConflictError("Este curso já foi avaliado; uma correção exige revisão administrativa.")
            class_id = None
            if normalized_result == "APPROVED":
                if not course["active"]:
                    raise ConflictError("Este curso foi desativado; a aprovação está suspensa.")
                already_qualified = await (
                    await db.execute(
                        """SELECT 1 FROM course_qualifications
                           WHERE guild_id=? AND member_id=? AND course_id=?
                             AND result='APPROVED' LIMIT 1""",
                        (guild_id, enrollment["member_id"], course_id),
                    )
                ).fetchone()
                if already_qualified:
                    raise ConflictError("Membro já possui certificação deste curso.")
                if course["prerequisite_course_id"]:
                    prerequisite = await (
                        await db.execute(
                            """SELECT 1 FROM course_qualifications
                               WHERE guild_id=? AND member_id=? AND course_id=?
                                 AND result='APPROVED' LIMIT 1""",
                            (guild_id, enrollment["member_id"], course["prerequisite_course_id"]),
                        )
                    ).fetchone()
                    if not prerequisite:
                        raise ValidationError("Pré-requisito do curso ainda não foi concluído.")
                if course["minimum_rank_level"] is not None:
                    rank = await (
                        await db.execute(
                            "SELECT level FROM ranks WHERE guild_id=? AND id=?",
                            (guild_id, enrollment["rank_id"]),
                        )
                    ).fetchone()
                    if not rank or int(rank["level"]) < int(course["minimum_rank_level"]):
                        raise ValidationError("Patente mínima para este curso não atendida.")
                cls = await (
                    await db.execute(
                        """SELECT id FROM course_classes
                           WHERE intensive_session_id=? AND course_id=?""",
                        (session_id, course_id),
                    )
                ).fetchone()
                if cls:
                    class_id = int(cls["id"])
                else:
                    cursor = await db.execute(
                        """INSERT INTO course_classes(
                               guild_id,course_id,scheduled_at,duration_minute,capacity,
                               status,extra,intensive_session_id,created_by,created_at,updated_at
                           ) VALUES(?,?,?,?,?,'COMPLETED',1,?,?,?,?)""",
                        (guild_id, course_id, session["scheduled_at"],
                         int(course["duration_minute"] or 60), 1,
                         session_id, assessor_id, now, now),
                    )
                    class_id = int(cursor.lastrowid)
                await db.execute(
                    """INSERT INTO course_qualifications(
                           guild_id,class_id,member_id,discord_id,course_id,course_name,
                           result,instructor_id,completed_at,notes
                       ) VALUES(?,?,?,?,?,?,'APPROVED',?,?,?)""",
                    (guild_id, class_id, enrollment["member_id"], discord_id,
                     course_id, course["name"], assessor["id"], now,
                     f"Intensivão #{session_id}; avaliação individual"),
                )
                correlation_id = f"intensive:{guild_id}:{session_id}:{enrollment['member_id']}:{course_id}"
                change = await db.execute(
                    """INSERT OR IGNORE INTO qualification_changes(
                           guild_id,member_id,discord_id,course_id,action,source,
                           actor_id,reason,correlation_id,recorded_at
                       ) VALUES(?,?,?,?,'GRANT','TRAINING',?,?,?,?)""",
                    (guild_id, enrollment["member_id"], discord_id, course_id,
                     assessor_id, f"Aprovação individual no intensivão #{session_id}.",
                     correlation_id, now),
                )
                if change.rowcount == 1:
                    await db.execute(
                        """INSERT OR IGNORE INTO web_action_outbox(
                               guild_id,action_type,target_discord_id,payload_json,
                               requested_by,correlation_id,status,available_at,created_at
                           ) VALUES(?,'QUALIFICATION_SYNC',?,?,?,?,'PENDING',?,?)""",
                        (guild_id, discord_id,
                         json.dumps({"course_id": course_id, "granted": True,
                                     "source": "COURSE_SYSTEM"}, sort_keys=True),
                         assessor_id, f"{correlation_id}:discord", now, now),
                    )
            await db.execute(
                """INSERT INTO course_intensive_results(
                       session_id,course_id,member_id,result,assessor_id,assessed_at,class_id
                   ) VALUES(?,?,?,?,?,?,?)""",
                (session_id, course_id, enrollment["member_id"], normalized_result,
                 assessor_id, now, class_id),
            )
            await self.audit.record(
                guild_id, "COURSE_INTENSIVE_ASSESSED", actor_id=assessor_id,
                target_id=discord_id,
                after={"session_id": session_id, "course_id": course_id,
                       "result": normalized_result}, connection=db,
            )
            pending = await (
                await db.execute(
                    """SELECT 1 FROM course_intensive_enrollments e
                       CROSS JOIN course_intensive_courses c
                       WHERE e.session_id=? AND e.status='ENROLLED' AND c.session_id=e.session_id
                         AND NOT EXISTS (SELECT 1 FROM course_intensive_results r
                                         WHERE r.session_id=e.session_id
                                           AND r.course_id=c.course_id
                                           AND r.member_id=e.member_id)
                       LIMIT 1""",
                    (session_id,),
                )
            ).fetchone()
            if pending is None:
                await db.execute(
                    """UPDATE course_intensive_sessions SET status='COMPLETED',updated_at=?
                       WHERE id=? AND status<>'CANCELLED'""",
                    (now, session_id),
                )
        return {"session_id": session_id, "course_id": course_id,
                "discord_id": discord_id, "result": normalized_result,
                "already_assessed": False}

    @staticmethod
    def _availability_allows(
        profile: aiosqlite.Row, scheduled_at: int, duration: int,
        *, timezone_name: str | None = None,
    ) -> bool:
        try:
            availability = json.loads(str(profile["availability_json"] or "{}"))
        except json.JSONDecodeError:
            return False
        if not availability:
            return True
        try:
            timezone = ZoneInfo(timezone_name) if timezone_name else UTC
        except ZoneInfoNotFoundError:
            timezone = ZoneInfo("America/Sao_Paulo")
        point = datetime.fromtimestamp(scheduled_at / 1000, tz=timezone)
        days = availability.get("days", "ALL")
        if days != "ALL" and point.weekday() not in {int(day) for day in days}:
            return False
        periods = {str(period).upper() for period in availability.get("periods", ["ALL"])}
        if "ALL" not in periods:
            hour = point.hour
            period = "MORNING" if hour < 12 else "AFTERNOON" if hour < 18 else "NIGHT"
            if period not in periods:
                return False
        return True

    @block_source_cutover_writes("Curso extra")
    async def create_extra_class(
        self,
        guild_id: int,
        actor_id: int,
        *,
        course_id: int,
        scheduled_at: int,
        capacity: int,
        duration_minute: int | None = None,
        primary_instructor_id: int | None = None,
        auxiliary_instructor_id: int | None = None,
        channel_id: int | None = None,
        voice_channel_id: int | None = None,
    ):
        now = self.clock()
        async with self.database.transaction() as db:
            course = await (
                await db.execute(
                    "SELECT * FROM course_catalog WHERE guild_id=? AND id=? AND active=1",
                    (guild_id, course_id),
                )
            ).fetchone()
            if not course:
                raise NotFoundError("Curso ativo não encontrado.")
            duration = int(duration_minute or course["duration_minute"] or 60)
            if capacity < 1 or duration < 1:
                raise ValidationError("Vagas e duração devem ser positivas.")
            for instructor_id, capability in (
                (primary_instructor_id, "can_primary"),
                (auxiliary_instructor_id, "can_auxiliary"),
            ):
                if instructor_id is None:
                    continue
                profile = await (
                    await db.execute(
                        f"SELECT * FROM course_instructor_profiles WHERE guild_id=? AND id=? AND active=1 AND {capability}=1",
                        (guild_id, instructor_id),
                    )
                ).fetchone()
                if not profile:
                    raise ValidationError(
                        "Instrutor não está ativo ou não possui a função escolhida."
                    )
                role = "PRIMARY" if capability == "can_primary" else "AUXILIARY"
                if not await self._profile_course_allowed(db, profile, course_id, role):
                    raise ValidationError("Instrutor não habilitado neste curso.")
                if not self._availability_allows(profile, scheduled_at, duration):
                    raise ValidationError("Instrutor está fora da disponibilidade cadastrada.")
                conflict = await (
                    await db.execute(
                        """SELECT 1 FROM course_classes
                           WHERE guild_id=? AND id<>COALESCE(?,0)
                             AND (primary_instructor_id=? OR auxiliary_instructor_id=?)
                             AND status IN ('SCHEDULED','CHANGED','POSTPONED','WAITING_INSTRUCTOR','IN_PROGRESS')
                             AND scheduled_at < ? + ?*60000
                             AND scheduled_at + duration_minute*60000 > ? LIMIT 1""",
                        (
                            guild_id,
                            None,
                            instructor_id,
                            instructor_id,
                            scheduled_at,
                            duration,
                            scheduled_at,
                        ),
                    )
                ).fetchone()
                if conflict:
                    raise ConflictError("Instrutor possui conflito de horário.")
            status = "SCHEDULED" if primary_instructor_id else "WAITING_INSTRUCTOR"
            cur = await db.execute(
                "INSERT INTO course_classes(guild_id,course_id,scheduled_at,duration_minute,capacity,primary_instructor_id,auxiliary_instructor_id,status,extra,next_action,channel_id,voice_channel_id,created_by,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    guild_id,
                    course_id,
                    scheduled_at,
                    duration,
                    capacity,
                    primary_instructor_id,
                    auxiliary_instructor_id,
                    status,
                    1,
                    "Aguardar confirmação do instrutor"
                    if primary_instructor_id
                    else "Encontrar instrutor",
                    channel_id,
                    voice_channel_id,
                    actor_id,
                    now,
                    now,
                ),
            )
            class_id = int(cur.lastrowid)
            await db.execute(
                "INSERT INTO course_class_history(guild_id,class_id,action,actor_id,after_json,origin,created_at) VALUES(?,?,?,?,?,?,?)",
                (
                    guild_id,
                    class_id,
                    "EXTRA_CREATED",
                    actor_id,
                    json.dumps({"course_id": course_id, "scheduled_at": scheduled_at}),
                    "DISCORD",
                    now,
                ),
            )
        return dict(
            await self.database.fetchone("SELECT * FROM course_classes WHERE id=?", (class_id,))
        )

    @block_source_cutover_writes("Turmas")
    async def duplicate_class(
        self, guild_id: int, class_id: int, actor_id: int, *, scheduled_at: int | None = None
    ) -> dict[str, Any]:
        """Create an independent copy of a class; recurring rule and history stay untouched."""
        source = await self.database.fetchone(
            "SELECT * FROM course_classes WHERE guild_id=? AND id=?", (guild_id, class_id)
        )
        if not source:
            raise NotFoundError("Turma não encontrada.")
        at = int(scheduled_at or source["scheduled_at"])
        now = self.clock()
        async with self.database.transaction() as db:
            cur = await db.execute(
                """INSERT INTO course_classes
                   (guild_id,course_id,schedule_rule_id,scheduled_at,duration_minute,capacity,
                    primary_instructor_id,auxiliary_instructor_id,status,extra,original_scheduled_at,
                    original_primary_instructor_id,original_auxiliary_instructor_id,next_action,
                    channel_id,voice_channel_id,created_by,created_at,updated_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    guild_id,
                    source["course_id"],
                    None,
                    at,
                    source["duration_minute"],
                    source["capacity"],
                    None,
                    None,
                    "WAITING_INSTRUCTOR",
                    1,
                    at,
                    None,
                    None,
                    "Equipe deve assumir manualmente",
                    source["channel_id"],
                    source["voice_channel_id"],
                    actor_id,
                    now,
                    now,
                ),
            )
            new_id = int(cur.lastrowid)
            await db.execute(
                "INSERT INTO course_class_history(guild_id,class_id,action,actor_id,after_json,origin,created_at) VALUES(?,?,?,?,?,?,?)",
                (
                    guild_id,
                    new_id,
                    "DUPLICATED",
                    actor_id,
                    json.dumps({"source_class_id": class_id}),
                    "ADMIN",
                    now,
                ),
            )
        return dict(
            await self.database.fetchone("SELECT * FROM course_classes WHERE id=?", (new_id,))
        )

    @block_source_cutover_writes("Turmas")
    async def duplicate_week(
        self,
        guild_id: int,
        actor_id: int,
        *,
        starts_at: int,
        ends_at: int,
        target_starts_at: int,
    ) -> list[dict[str, Any]]:
        """Copy all classes in a week to another week as independent classes."""
        source_rows = await self.classes(guild_id, starts_at=starts_at, ends_at=ends_at)
        delta = target_starts_at - starts_at
        copied = []
        for row in source_rows:
            if str(row["status"]) == "CANCELLED":
                continue
            copied.append(
                await self.duplicate_class(
                    guild_id,
                    int(row["id"]),
                    actor_id,
                    scheduled_at=int(row["scheduled_at"]) + delta,
                )
            )
        return copied

    async def classes(
        self,
        guild_id: int,
        *,
        starts_at: int | None = None,
        ends_at: int | None = None,
        status: str | None = None,
        course_id: int | None = None,
        class_id: int | None = None,
        exclude_terminal: bool = False,
        limit: int | None = None,
    ):
        clauses, params = ["c.guild_id=?", "cc.active=1", "c.intensive_session_id IS NULL"], [guild_id]
        if starts_at is not None:
            clauses.append("c.scheduled_at>=?")
            params.append(starts_at)
        if ends_at is not None:
            clauses.append("c.scheduled_at<?")
            params.append(ends_at)
        if status:
            clauses.append("c.status=?")
            params.append(status)
        if course_id is not None:
            clauses.append("c.course_id=?")
            params.append(course_id)
        if class_id is not None:
            clauses.append("c.id=?")
            params.append(class_id)
        if exclude_terminal:
            clauses.append("c.status NOT IN ('COMPLETED','CANCELLED')")
        suffix = " ORDER BY c.scheduled_at,c.id"
        if limit is not None:
            suffix += " LIMIT ?"
            params.append(max(0, int(limit)))
        return await self.database.fetchall(
            "SELECT c.*, cc.name AS course_name, cc.course_role_id, cc.course_role_name, pi.display_name AS primary_instructor_name, pi.discord_id AS primary_instructor_discord_id, ai.display_name AS auxiliary_instructor_name, ai.discord_id AS auxiliary_instructor_discord_id, (SELECT GROUP_CONCAT(p.display_name, ', ') FROM course_class_auxiliaries ca JOIN course_instructor_profiles p ON p.id=ca.instructor_id WHERE ca.class_id=c.id) AS auxiliary_instructor_names, (SELECT GROUP_CONCAT(CAST(p.discord_id AS TEXT), ',') FROM course_class_auxiliaries ca JOIN course_instructor_profiles p ON p.id=ca.instructor_id WHERE ca.class_id=c.id) AS auxiliary_instructor_discord_ids FROM course_classes c JOIN course_catalog cc ON cc.id=c.course_id LEFT JOIN course_instructor_profiles pi ON pi.id=c.primary_instructor_id LEFT JOIN course_instructor_profiles ai ON ai.id=c.auxiliary_instructor_id WHERE "
            + " AND ".join(clauses)
            + suffix,
            params,
        )

    async def open_classes(self, guild_id: int, *, limit: int = 25):
        """Return future scheduled classes that accept member enrollment.

        The Discord training panel is backed by ``course_classes`` (the same
        projection used by the weekly schedule), not the legacy
        ``training_events`` table.  Keeping this filter here makes both
        surfaces use the same statuses and prevents a stale/empty legacy
        projection from hiding the current agenda.
        """
        if limit < 1:
            return []
        rows = await self.classes(guild_id, starts_at=self.clock())
        open_statuses = {"SCHEDULED", "CHANGED", "POSTPONED", "WAITING_INSTRUCTOR"}
        return [row for row in rows if str(row["status"]) in open_statuses][:limit]

    async def manageable_classes(
        self, guild_id: int, *, course_id: int | None = None, limit: int = 25
    ):
        """Return operational classes without leaking terminal entries into controls."""
        if limit < 1:
            return []
        return await self.classes(
            guild_id,
            course_id=course_id,
            exclude_terminal=True,
            limit=limit,
        )

    async def class_auxiliaries(self, guild_id: int, class_id: int):
        return await self.database.fetchall(
            """SELECT p.*, ca.assigned_at, ca.assigned_by
               FROM course_class_auxiliaries ca
               JOIN course_classes c ON c.id=ca.class_id AND c.guild_id=?
               JOIN course_instructor_profiles p ON p.id=ca.instructor_id
               WHERE ca.class_id=?
               ORDER BY ca.assigned_at, p.display_name""",
            (guild_id, class_id),
        )

    @block_source_cutover_writes("Turmas")
    async def reschedule_class(
        self,
        guild_id: int,
        class_id: int,
        actor_id: int,
        *,
        scheduled_at: int,
        expected_version: int | None = None,
        affect_future: bool = False,
        reason: str = "",
    ):
        now = self.clock()
        async with self.database.transaction() as db:
            row = await (
                await db.execute(
                    "SELECT * FROM course_classes WHERE guild_id=? AND id=?", (guild_id, class_id)
                )
            ).fetchone()
            if not row:
                raise NotFoundError("Turma não encontrada.")
            if expected_version is not None and int(row["version"]) != expected_version:
                raise ConflictError("Turma foi alterada por outra pessoa.")
            cur = await db.execute(
                "UPDATE course_classes SET scheduled_at=?, original_scheduled_at=COALESCE(original_scheduled_at,scheduled_at), status='CHANGED', version=version+1, next_action='Candidatos devem reconfirmar', updated_at=? WHERE guild_id=? AND id=? AND version=?",
                (scheduled_at, now, guild_id, class_id, row["version"]),
            )
            if cur.rowcount != 1:
                raise ConflictError("Turma foi alterada por outra pessoa.")
            await db.execute(
                "UPDATE course_class_enrollments SET enrollment_status='RECONFIRMATION_REQUIRED', updated_at=? WHERE class_id=? AND enrollment_status IN ('ENROLLED','CONFIRMED','WAITLIST')",
                (now, class_id),
            )
            await self._queue_class_notifications(
                db,
                guild_id,
                class_id,
                "RECONFIRMATION_REQUIRED",
                {"scheduled_at": scheduled_at, "reason": reason},
            )
            if affect_future and row["schedule_rule_id"]:
                await db.execute(
                    "UPDATE course_schedule_rules SET start_minute=?, version=version+1, updated_at=? WHERE id=?",
                    (
                        datetime.fromtimestamp(scheduled_at / 1000, tz=UTC).hour * 60
                        + datetime.fromtimestamp(scheduled_at / 1000, tz=UTC).minute,
                        now,
                        row["schedule_rule_id"],
                    ),
                )
            await db.execute(
                "INSERT INTO course_class_history(guild_id,class_id,action,actor_id,before_json,after_json,reason,origin,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    guild_id,
                    class_id,
                    "RESCHEDULED",
                    actor_id,
                    json.dumps({"scheduled_at": row["scheduled_at"]}),
                    json.dumps({"scheduled_at": scheduled_at, "affect_future": affect_future}),
                    reason,
                    "ADMIN",
                    now,
                ),
            )
        return dict(
            await self.database.fetchone("SELECT * FROM course_classes WHERE id=?", (class_id,))
        )

    @block_source_cutover_writes("Turmas")
    async def cancel_class(self, guild_id: int, class_id: int, actor_id: int, reason: str):
        if not reason.strip():
            raise ValidationError("Motivo do cancelamento é obrigatório.")
        now = self.clock()
        async with self.database.transaction() as db:
            cur = await db.execute(
                "UPDATE course_classes SET status='CANCELLED', cancellation_reason=?, next_action=NULL, version=version+1, updated_at=? WHERE guild_id=? AND id=? AND status NOT IN ('COMPLETED','CANCELLED')",
                (reason.strip(), now, guild_id, class_id),
            )
            if cur.rowcount != 1:
                raise ConflictError("Turma já encerrada ou não encontrada.")
            await db.execute(
                "UPDATE course_class_enrollments SET result_status='CLASS_CANCELLED', updated_at=? WHERE class_id=? AND result_status='PENDING'",
                (now, class_id),
            )
            await self._queue_class_notifications(
                db, guild_id, class_id, "CLASS_CANCELLED", {"reason": reason.strip()}
            )
            await db.execute(
                "INSERT INTO course_class_history(guild_id,class_id,action,actor_id,reason,origin,created_at) VALUES(?,?,?,?,?,?,?)",
                (guild_id, class_id, "CANCELLED", actor_id, reason.strip(), "ADMIN", now),
            )
        return {"class_id": class_id, "status": "CANCELLED"}

    async def dashboard(
        self, guild_id: int, *, starts_at: int | None = None, ends_at: int | None = None
    ):
        rows = await self.classes(guild_id, starts_at=starts_at, ends_at=ends_at)
        pending = []
        normalized_rows = []
        for row in rows:
            if row["primary_instructor_id"] is None:
                pending.append({"type": "NO_INSTRUCTOR", "class_id": int(row["id"])})
            count = await self.database.fetchone(
                "SELECT COUNT(*) AS n FROM course_class_enrollments WHERE class_id=? AND enrollment_status IN ('ENROLLED','CONFIRMED')",
                (row["id"],),
            )
            row = dict(row)
            row["enrolled_count"] = int(count["n"])
            confirmation = await self.database.fetchone(
                """SELECT 1 FROM course_class_confirmations
                   WHERE class_id=? AND role='PRIMARY' AND status='PENDING'""",
                (row["id"],),
            )
            if confirmation:
                pending.append({"type": "INSTRUCTOR_CONFIRMATION", "class_id": int(row["id"])})
            normalized_rows.append(row)
        return {
            "classes": normalized_rows,
            "pending": pending,
            "pending_count": len(pending),
        }

    async def class_roster(self, guild_id: int, class_id: int):
        return await self.database.fetchall(
            "SELECT e.*, m.mta_nick, m.discord_nick FROM course_class_enrollments e JOIN members m ON m.id=e.member_id WHERE e.guild_id=? AND e.class_id=? ORDER BY CASE e.enrollment_status WHEN 'CONFIRMED' THEN 0 WHEN 'ENROLLED' THEN 1 WHEN 'RECONFIRMATION_REQUIRED' THEN 2 ELSE 3 END,e.enrolled_at",
            (guild_id, class_id),
        )

    async def member_course_history(self, guild_id: int, discord_id: int):
        return await self.database.fetchall(
            """SELECT q.*, c.name AS course_name, cl.scheduled_at,
                      pi.display_name AS instructor_name, ai.display_name AS auxiliary_name
               FROM course_qualifications q JOIN course_catalog c ON c.id=q.course_id
               JOIN course_classes cl ON cl.id=q.class_id
               LEFT JOIN course_instructor_profiles pi ON pi.id=q.instructor_id
               LEFT JOIN course_instructor_profiles ai ON ai.id=q.auxiliary_id
               WHERE q.guild_id=? AND q.discord_id=? ORDER BY q.completed_at DESC""",
            (guild_id, discord_id),
        )

    async def pending_notifications(self, guild_id: int, *, limit: int = 100):
        return await self.database.fetchall(
            "SELECT * FROM course_class_notifications WHERE guild_id=? AND status='PENDING' AND available_at<=? ORDER BY id LIMIT ?",
            (guild_id, self.clock(), limit),
        )

    async def mark_notification(self, notification_id: int, *, sent: bool):
        await self.database.execute(
            "UPDATE course_class_notifications SET status=?,sent_at=CASE WHEN ?=1 THEN ? ELSE sent_at END,attempts=attempts+1 WHERE id=?",
            ("SENT" if sent else "FAILED", int(sent), self.clock(), notification_id),
        )

    async def _class_with_course(self, db: aiosqlite.Connection, guild_id: int, class_id: int):
        return await (
            await db.execute(
                """SELECT c.*, cc.name AS course_name, cc.presence_min_percent,
                          cc.passing_score, cc.active AS course_active, cc.course_role_id,
                          cc.prerequisite_course_id, cc.minimum_rank_level,
                          cc.minimum_valid_hours_ms, cc.minimum_tenure_days,
                          cc.require_no_active_suspension, cc.require_no_active_adv
                   FROM course_classes c JOIN course_catalog cc ON cc.id=c.course_id
                   WHERE c.guild_id=? AND c.id=?""",
                (guild_id, class_id),
            )
        ).fetchone()

    async def _queue_class_notifications(
        self,
        db: aiosqlite.Connection,
        guild_id: int,
        class_id: int,
        notification_type: str,
        payload: dict[str, Any],
    ) -> None:
        rows = await (
            await db.execute(
                "SELECT discord_id FROM course_class_enrollments WHERE guild_id=? AND class_id=? AND enrollment_status<>'CANCELLED'",
                (guild_id, class_id),
            )
        ).fetchall()
        now = self.clock()
        for row in rows:
            await db.execute(
                "INSERT INTO course_class_notifications(guild_id,class_id,discord_id,notification_type,payload_json,available_at,created_at) VALUES(?,?,?,?,?,?,?)",
                (
                    guild_id,
                    class_id,
                    row["discord_id"],
                    notification_type,
                    json.dumps(payload, ensure_ascii=False),
                    now,
                    now,
                ),
            )

    @block_source_cutover_writes("Inscrições de turma")
    async def enroll_in_class(
        self, guild_id: int, class_id: int, discord_id: int, *, role_ids: Iterable[int] = ()
    ):
        now = self.clock()
        async with self.database.transaction() as db:
            cls = await self._class_with_course(db, guild_id, class_id)
            if not cls:
                raise NotFoundError("Turma não encontrada.")
            if cls["status"] not in ("SCHEDULED", "CHANGED", "POSTPONED", "WAITING_INSTRUCTOR"):
                raise ConflictError("Inscrições encerradas para esta turma.")
            member = await (
                await db.execute(
                    "SELECT * FROM members WHERE guild_id=? AND discord_id=? AND status='ACTIVE'",
                    (guild_id, discord_id),
                )
            ).fetchone()
            if not member:
                raise ValidationError("Somente membros ativos podem se inscrever.")
            current_roles = {int(role_id) for role_id in role_ids}
            if int(cls["course_role_id"] or 0) in current_roles:
                raise ConflictError("Membro já possui a certificação deste curso.")
            prerequisite_id = cls["prerequisite_course_id"]
            if prerequisite_id:
                completed = await (
                    await db.execute(
                        "SELECT 1 FROM course_qualifications WHERE guild_id=? AND member_id=? AND course_id=? AND result='APPROVED' LIMIT 1",
                        (guild_id, member["id"], prerequisite_id),
                    )
                ).fetchone()
                if not completed:
                    raise ValidationError("Pré-requisito do curso ainda não foi concluído.")
            if cls["minimum_rank_level"] is not None:
                rank = await (
                    await db.execute(
                        "SELECT COALESCE(level,-1) AS level FROM ranks WHERE id=? AND guild_id=?",
                        (member["rank_id"], guild_id),
                    )
                ).fetchone()
                if not rank or int(rank["level"]) < int(cls["minimum_rank_level"]):
                    raise ValidationError("Patente mínima para este curso não atendida.")
            existing = await (
                await db.execute(
                    "SELECT * FROM course_class_enrollments WHERE class_id=? AND member_id=?",
                    (class_id, member["id"]),
                )
            ).fetchone()
            if existing and existing["enrollment_status"] != "CANCELLED":
                raise ConflictError("Membro já está inscrito nesta turma.")
            conflict = await (
                await db.execute(
                    """SELECT 1 FROM course_class_enrollments e JOIN course_classes other ON other.id=e.class_id WHERE e.guild_id=? AND e.member_id=? AND e.enrollment_status IN ('ENROLLED','CONFIRMED','RECONFIRMATION_REQUIRED') AND other.status IN ('SCHEDULED','CHANGED','POSTPONED','IN_PROGRESS') AND other.id<>? AND other.scheduled_at < ? + ?*60000 AND other.scheduled_at + other.duration_minute*60000 > ? LIMIT 1""",
                    (
                        guild_id,
                        member["id"],
                        class_id,
                        cls["scheduled_at"],
                        cls["duration_minute"],
                        cls["scheduled_at"],
                    ),
                )
            ).fetchone()
            if conflict:
                raise ConflictError("Conflito de horário com outra turma.")
            count = await (
                await db.execute(
                    "SELECT COUNT(*) AS n FROM course_class_enrollments WHERE class_id=? AND enrollment_status IN ('ENROLLED','CONFIRMED')",
                    (class_id,),
                )
            ).fetchone()
            status = "ENROLLED" if int(count["n"]) < int(cls["capacity"]) else "WAITLIST"
            if existing:
                await db.execute(
                    "UPDATE course_class_enrollments SET enrollment_status=?, result_status='PENDING', enrolled_at=?, updated_at=? WHERE id=?",
                    (status, now, now, existing["id"]),
                )
            else:
                await db.execute(
                    "INSERT INTO course_class_enrollments(guild_id,class_id,member_id,discord_id,enrollment_status,enrolled_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                    (guild_id, class_id, member["id"], discord_id, status, now, now),
                )
            await self.audit.record(
                guild_id,
                "COURSE_CLASS_ENROLLED",
                actor_id=discord_id,
                target_id=discord_id,
                after={"class_id": class_id, "status": status},
                connection=db,
            )
        return {"class_id": class_id, "discord_id": discord_id, "status": status}

    @block_source_cutover_writes("Inscrições de turma")
    async def cancel_class_enrollment(
        self, guild_id: int, class_id: int, discord_id: int, *, actor_id: int | None = None
    ):
        now = self.clock()
        actor_id = actor_id or discord_id
        async with self.database.transaction() as db:
            row = await (
                await db.execute(
                    "SELECT * FROM course_class_enrollments WHERE guild_id=? AND class_id=? AND discord_id=? AND enrollment_status<>'CANCELLED'",
                    (guild_id, class_id, discord_id),
                )
            ).fetchone()
            if not row:
                raise NotFoundError("Inscrição não encontrada.")
            await db.execute(
                "UPDATE course_class_enrollments SET enrollment_status='CANCELLED', result_status='CANCELLED', updated_at=? WHERE id=?",
                (now, row["id"]),
            )
            next_row = await (
                await db.execute(
                    "SELECT * FROM course_class_enrollments WHERE class_id=? AND enrollment_status='WAITLIST' ORDER BY enrolled_at,id LIMIT 1",
                    (class_id,),
                )
            ).fetchone()
            promoted = None
            if next_row:
                await db.execute(
                    "UPDATE course_class_enrollments SET enrollment_status='ENROLLED', updated_at=? WHERE id=?",
                    (now, next_row["id"]),
                )
                promoted = int(next_row["discord_id"])
                await db.execute(
                    "INSERT INTO course_class_notifications(guild_id,class_id,discord_id,notification_type,payload_json,available_at,created_at) VALUES(?,?,?,?,?,?,?)",
                    (
                        guild_id,
                        class_id,
                        promoted,
                        "WAITLIST_PROMOTED",
                        json.dumps({"class_id": class_id}),
                        now,
                        now,
                    ),
                )
            await self.audit.record(
                guild_id,
                "COURSE_CLASS_ENROLLMENT_CANCELLED",
                actor_id=actor_id,
                target_id=discord_id,
                after={"class_id": class_id, "promoted_waitlist": promoted},
                connection=db,
            )
        return {"class_id": class_id, "discord_id": discord_id, "promoted_waitlist": promoted}

    @block_source_cutover_writes("Confirmações de turma")
    async def confirm_class_enrollment(self, guild_id: int, class_id: int, discord_id: int):
        async with self.database.transaction() as db:
            cur = await db.execute(
                "UPDATE course_class_enrollments SET enrollment_status='CONFIRMED', updated_at=? WHERE guild_id=? AND class_id=? AND discord_id=? AND enrollment_status IN ('ENROLLED','RECONFIRMATION_REQUIRED')",
                (self.clock(), guild_id, class_id, discord_id),
            )
            if cur.rowcount != 1:
                raise ConflictError("Inscrição não está aguardando confirmação.")
        return {"class_id": class_id, "discord_id": discord_id, "status": "CONFIRMED"}

    @block_source_cutover_writes("Presença de cursos")
    async def snapshot_presence(
        self, guild_id: int, class_id: int, present_discord_ids: Iterable[int], *, actor_id: int
    ):
        now = self.clock()
        ids = {int(value) for value in present_discord_ids}
        async with self.database.transaction() as db:
            cls = await self._class_with_course(db, guild_id, class_id)
            if not cls:
                raise NotFoundError("Turma não encontrada.")
            if cls["status"] not in ("SCHEDULED", "CHANGED", "POSTPONED", "WAITING_INSTRUCTOR"):
                raise ConflictError("Esta turma não pode ser iniciada neste estado.")
            rows = await (
                await db.execute(
                    "SELECT * FROM course_class_enrollments WHERE guild_id=? AND class_id=? AND enrollment_status IN ('ENROLLED','CONFIRMED')",
                    (guild_id, class_id),
                )
            ).fetchall()
            for row in rows:
                present = int(row["discord_id"]) in ids
                await db.execute(
                    "UPDATE course_class_enrollments SET attendance_status=?, joined_at=?, updated_at=? WHERE id=?",
                    ("PRESENT" if present else "ABSENT", now if present else None, now, row["id"]),
                )
                await db.execute(
                    "INSERT INTO course_attendance_events(guild_id,class_id,member_id,discord_id,event_type,occurred_at) VALUES(?,?,?,?,?,?)",
                    (
                        guild_id,
                        class_id,
                        row["member_id"],
                        row["discord_id"],
                        "SNAPSHOT_PRESENT" if present else "LEAVE",
                        now,
                    ),
                )
                if present:
                    await db.execute(
                        "INSERT OR REPLACE INTO course_class_call_access(class_id,guild_id,discord_id,access_type,granted_at,reason) VALUES(?,?,?,?,?,?)",
                        (
                            class_id,
                            guild_id,
                            row["discord_id"],
                            "SNAPSHOT",
                            now,
                            "Presente no início da turma",
                        ),
                    )
            for instructor_key, access_type in (
                ("primary_instructor_id", "INSTRUCTOR"),
                ("auxiliary_instructor_id", "AUXILIARY"),
            ):
                if cls[instructor_key]:
                    profile = await (
                        await db.execute(
                            "SELECT discord_id FROM course_instructor_profiles WHERE id=?",
                            (cls[instructor_key],),
                        )
                    ).fetchone()
                    if profile:
                        await db.execute(
                            "INSERT OR REPLACE INTO course_class_call_access(class_id,guild_id,discord_id,access_type,granted_at,reason) VALUES(?,?,?,?,?,?)",
                            (
                                class_id,
                                guild_id,
                                profile["discord_id"],
                                access_type,
                                now,
                                "Equipe da turma",
                            ),
                        )
            auxiliaries = await (
                await db.execute(
                    "SELECT p.discord_id FROM course_class_auxiliaries ca JOIN course_instructor_profiles p ON p.id=ca.instructor_id WHERE ca.class_id=?",
                    (class_id,),
                )
            ).fetchall()
            for auxiliary in auxiliaries:
                await db.execute(
                    "INSERT OR REPLACE INTO course_class_call_access(class_id,guild_id,discord_id,access_type,granted_at,reason) VALUES(?,?,?,?,?,?)",
                    (
                        class_id,
                        guild_id,
                        auxiliary["discord_id"],
                        "AUXILIARY",
                        now,
                        "Equipe da turma",
                    ),
                )
            await db.execute(
                "UPDATE course_classes SET status='IN_PROGRESS',started_at=?,next_action='Registrar resultados',version=version+1,updated_at=? WHERE id=? AND status IN ('SCHEDULED','CHANGED','POSTPONED','WAITING_INSTRUCTOR')",
                (now, now, class_id),
            )
        return {"class_id": class_id, "present": sorted(ids), "total": len(rows)}

    async def start_class(
        self, guild_id: int, class_id: int, actor_id: int, present_discord_ids: Iterable[int]
    ):
        return await self.snapshot_presence(
            guild_id, class_id, present_discord_ids, actor_id=actor_id
        )

    async def _instructor_profile_for_discord(
        self, db: aiosqlite.Connection, guild_id: int, discord_id: int
    ):
        return await (
            await db.execute(
                "SELECT * FROM course_instructor_profiles WHERE guild_id=? AND discord_id=? AND active=1",
                (guild_id, discord_id),
            )
        ).fetchone()

    @block_source_cutover_writes("Confirmação de instrutor")
    async def confirm_instructor(
        self,
        guild_id: int,
        class_id: int,
        discord_id: int,
        *,
        role: str = "PRIMARY",
        available: bool = True,
        reason: str = "",
    ):
        role = role.upper()
        if role not in {"PRIMARY", "AUXILIARY"}:
            raise ValidationError("Papel de instrutor inválido.")
        if not available:
            cls = await self.database.fetchone(
                "SELECT version FROM course_classes WHERE guild_id=? AND id=?",
                (guild_id, class_id),
            )
            if not cls:
                raise NotFoundError("Turma não encontrada.")
            released = await self.release_class_staff_role(
                guild_id,
                class_id,
                discord_id,
                discord_id,
                role=role,
                expected_version=int(cls["version"]),
                reason=reason,
            )
            return {
                **released,
                "status": (
                    "ALREADY_RELEASED"
                    if released["status"] == "ALREADY_RELEASED"
                    else "UNAVAILABLE"
                ),
            }
        async with self.database.transaction() as db:
            profile = await self._instructor_profile_for_discord(db, guild_id, discord_id)
            if not profile:
                raise PermissionDenied("Instrutor não cadastrado ou inativo.")
            cls = await self._class_with_course(db, guild_id, class_id)
            if not cls:
                raise NotFoundError("Turma não encontrada.")
            expected = (
                cls["primary_instructor_id"]
                if role == "PRIMARY"
                else cls["auxiliary_instructor_id"]
            )
            auxiliary_assignment = None
            if role == "AUXILIARY":
                auxiliary_assignment = await (
                    await db.execute(
                        "SELECT 1 FROM course_class_auxiliaries WHERE class_id=? AND instructor_id=?",
                        (class_id, profile["id"]),
                    )
                ).fetchone()
            if expected != profile["id"] and not auxiliary_assignment:
                raise PermissionDenied("Instrutor não está atribuído a esta turma.")
            status = "CONFIRMED"
            await db.execute(
                "INSERT INTO course_class_confirmations(class_id,instructor_id,role,status,responded_at,reason) VALUES(?,?,?,?,?,?) ON CONFLICT(class_id,instructor_id,role) DO UPDATE SET status=excluded.status,responded_at=excluded.responded_at,reason=excluded.reason",
                (class_id, profile["id"], role, status, self.clock(), reason or None),
            )
        return {"class_id": class_id, "discord_id": discord_id, "role": role, "status": status}

    async def available_substitutes(self, guild_id: int, class_id: int):
        cls = await self.database.fetchone(
            "SELECT * FROM course_classes WHERE guild_id=? AND id=?", (guild_id, class_id)
        )
        if not cls:
            raise NotFoundError("Turma não encontrada.")
        return await self.database.fetchall(
            """SELECT i.*, h.priority FROM course_instructor_profiles i
               LEFT JOIN course_instructor_habilitations h
                 ON h.instructor_id=i.id AND h.active=1 AND h.course_id=?
               WHERE i.guild_id=? AND i.active=1 AND i.can_assume=1 AND i.can_primary=1
                 AND (h.course_id IS NOT NULL OR i.role_scope IN ('INSTRUCTOR','BOTH'))
                 AND i.id<>COALESCE(?,0)
                 AND NOT EXISTS (SELECT 1 FROM course_class_confirmations refused
                                 WHERE refused.class_id=? AND refused.instructor_id=i.id
                                   AND refused.role='PRIMARY' AND refused.status='UNAVAILABLE')
                 AND NOT EXISTS (SELECT 1 FROM course_classes x WHERE x.guild_id=i.guild_id AND x.id<>? AND (x.primary_instructor_id=i.id OR x.auxiliary_instructor_id=i.id OR EXISTS (SELECT 1 FROM course_class_auxiliaries xa WHERE xa.class_id=x.id AND xa.instructor_id=i.id)) AND x.status IN ('SCHEDULED','CHANGED','POSTPONED','IN_PROGRESS') AND x.scheduled_at < ? + ?*60000 AND x.scheduled_at + x.duration_minute*60000 > ?)
               ORDER BY COALESCE(h.priority,0) DESC,i.display_name""",
            (
                cls["course_id"],
                guild_id,
                cls["primary_instructor_id"],
                class_id,
                class_id,
                cls["scheduled_at"],
                cls["duration_minute"],
                cls["scheduled_at"],
            ),
        )

    @block_source_cutover_writes("Assumir função em curso")
    async def claim_class_staff_role(
        self,
        guild_id: int,
        class_id: int,
        discord_id: int,
        actor_id: int,
        *,
        role: str,
    ) -> dict[str, Any]:
        """Atomically claim one vacant staff role through the self-service panel."""
        normalized_role = role.upper()
        if normalized_role not in {"PRIMARY", "AUXILIARY"}:
            raise ValidationError("Função de curso inválida.")
        if int(actor_id) != int(discord_id):
            raise PermissionDenied("Você só pode assumir sua própria função por este painel.")
        now = self.clock()
        async with self.database.transaction() as db:
            profile = await self._instructor_profile_for_discord(db, guild_id, discord_id)
            if not profile or not bool(profile["can_assume"]):
                raise PermissionDenied("Seu perfil não está habilitado para assumir cursos.")
            cls = await self._class_with_course(db, guild_id, class_id)
            if not cls:
                raise NotFoundError("Turma não encontrada.")
            if (
                cls["status"] not in {"WAITING_INSTRUCTOR", "SCHEDULED", "CHANGED", "POSTPONED"}
                or not cls["scheduled_at"]
                or int(cls["scheduled_at"]) <= now
            ):
                raise ConflictError("Esta turma não está mais disponível para ser assumida.")

            capability = "can_primary" if normalized_role == "PRIMARY" else "can_auxiliary"
            if not bool(profile[capability]) or not await self._profile_course_allowed(
                db, profile, int(cls["course_id"]), normalized_role
            ):
                raise PermissionDenied("Seu perfil não está habilitado para esta função e curso.")
            if not self._availability_allows(
                profile, int(cls["scheduled_at"]), int(cls["duration_minute"])
            ):
                raise ConflictError("A turma está fora da sua disponibilidade cadastrada.")

            instructor_id = int(profile["id"])
            auxiliary_assignment = await (
                await db.execute(
                    "SELECT 1 FROM course_class_auxiliaries WHERE class_id=? AND instructor_id=?",
                    (class_id, instructor_id),
                )
            ).fetchone()
            if normalized_role == "PRIMARY":
                if int(cls["primary_instructor_id"] or 0) == instructor_id:
                    return {
                        "class_id": class_id,
                        "instructor_id": instructor_id,
                        "role": normalized_role,
                        "status": "ALREADY_ASSIGNED",
                    }
                if cls["primary_instructor_id"]:
                    raise ConflictError("A vaga de instrutor já foi preenchida.")
                if (
                    int(cls["auxiliary_instructor_id"] or 0) == instructor_id
                    or auxiliary_assignment
                ):
                    raise ConflictError(
                        "O auxiliar da turma não pode assumir também como instrutor principal."
                    )
            else:
                if (
                    int(cls["auxiliary_instructor_id"] or 0) == instructor_id
                    or auxiliary_assignment
                ):
                    return {
                        "class_id": class_id,
                        "instructor_id": instructor_id,
                        "role": normalized_role,
                        "status": "ALREADY_ASSIGNED",
                    }
                if cls["auxiliary_instructor_id"]:
                    raise ConflictError("A vaga de auxiliar já foi preenchida.")
                if int(cls["primary_instructor_id"] or 0) == instructor_id:
                    raise ConflictError(
                        "O instrutor principal não pode assumir também como auxiliar."
                    )

            conflict = await (
                await db.execute(
                    """SELECT 1 FROM course_classes other
                       WHERE other.guild_id=? AND other.id<>?
                         AND other.status IN ('SCHEDULED','CHANGED','POSTPONED',
                                              'WAITING_INSTRUCTOR','IN_PROGRESS')
                         AND (other.primary_instructor_id=? OR other.auxiliary_instructor_id=?
                              OR EXISTS (
                                  SELECT 1 FROM course_class_auxiliaries auxiliary
                                  WHERE auxiliary.class_id=other.id
                                    AND auxiliary.instructor_id=?
                              ))
                         AND other.scheduled_at < ? + ?*60000
                         AND other.scheduled_at + other.duration_minute*60000 > ?
                       LIMIT 1""",
                    (
                        guild_id,
                        class_id,
                        instructor_id,
                        instructor_id,
                        instructor_id,
                        cls["scheduled_at"],
                        cls["duration_minute"],
                        cls["scheduled_at"],
                    ),
                )
            ).fetchone()
            if conflict:
                raise ConflictError("Você já está escalado em outro curso nesse horário.")

            expected_version = int(cls["version"])
            if normalized_role == "PRIMARY":
                cursor = await db.execute(
                    """UPDATE course_classes
                       SET primary_instructor_id=?,status='CHANGED',
                           next_action='Instrutor deve confirmar',version=version+1,updated_at=?
                       WHERE guild_id=? AND id=? AND version=?
                         AND primary_instructor_id IS NULL
                         AND status IN ('WAITING_INSTRUCTOR','SCHEDULED','CHANGED','POSTPONED')""",
                    (instructor_id, now, guild_id, class_id, expected_version),
                )
            else:
                cursor = await db.execute(
                    """UPDATE course_classes
                       SET auxiliary_instructor_id=?,
                           next_action='Auxiliar deve confirmar',version=version+1,updated_at=?
                       WHERE guild_id=? AND id=? AND version=?
                         AND auxiliary_instructor_id IS NULL
                         AND status IN ('WAITING_INSTRUCTOR','SCHEDULED','CHANGED','POSTPONED')""",
                    (instructor_id, now, guild_id, class_id, expected_version),
                )
            if cursor.rowcount != 1:
                raise ConflictError("A vaga foi preenchida por outra pessoa.")
            if normalized_role == "AUXILIARY":
                await db.execute(
                    """INSERT INTO course_class_auxiliaries(
                           class_id,instructor_id,assigned_by,assigned_at
                       ) VALUES(?,?,?,?)""",
                    (class_id, instructor_id, actor_id, now),
                )
            await db.execute(
                """INSERT INTO course_class_confirmations(
                       class_id,instructor_id,role,status
                   ) VALUES(?,?,?,'PENDING')
                   ON CONFLICT(class_id,instructor_id,role) DO UPDATE SET
                       status='PENDING',responded_at=NULL,reason=NULL""",
                (class_id, instructor_id, normalized_role),
            )
            await db.execute(
                """INSERT INTO course_class_history(
                       guild_id,class_id,action,actor_id,before_json,after_json,
                       reason,origin,created_at
                   ) VALUES(?,?,?,?,?,?,?,?,?)""",
                (
                    guild_id,
                    class_id,
                    "STAFF_ROLE_CLAIMED",
                    actor_id,
                    json.dumps({"role": normalized_role, "instructor_id": None}),
                    json.dumps({"role": normalized_role, "instructor_id": instructor_id}),
                    "Função assumida pelo próprio integrante",
                    "DISCORD",
                    now,
                ),
            )
            await self.audit.record(
                guild_id,
                "COURSE_STAFF_ROLE_CLAIMED",
                actor_id=actor_id,
                target_id=discord_id,
                after={
                    "class_id": class_id,
                    "instructor_id": instructor_id,
                    "role": normalized_role,
                },
                connection=db,
            )
        return {
            "class_id": class_id,
            "instructor_id": instructor_id,
            "role": normalized_role,
            "status": "CLAIMED",
        }

    @block_source_cutover_writes("Liberar função em curso")
    async def release_class_staff_role(
        self,
        guild_id: int,
        class_id: int,
        actor_id: int,
        target_discord_id: int,
        *,
        role: str,
        expected_version: int,
        allow_third_party: bool = False,
        reason: str = "",
    ) -> dict[str, Any]:
        """Release one assigned class role with a versioned, audited CAS.

        ``actor_id`` and ``target_discord_id`` are Discord IDs.  RBAC remains at
        the Discord boundary; this service still rejects a third-party release
        unless that boundary explicitly grants it.
        """
        normalized_role = role.upper()
        if normalized_role not in {"PRIMARY", "AUXILIARY"}:
            raise ValidationError("Função de curso inválida.")
        if int(actor_id) != int(target_discord_id) and not allow_third_party:
            raise PermissionDenied("Somente a coordenação pode liberar outra pessoa da turma.")
        release_reason = reason.strip() or (
            "Liberação administrativa da equipe da turma"
            if int(actor_id) != int(target_discord_id)
            else "Liberação solicitada pelo próprio integrante"
        )
        now = self.clock()
        async with self.database.transaction() as db:
            cls = await self._class_with_course(db, guild_id, class_id)
            if not cls:
                raise NotFoundError("Turma não encontrada.")
            if str(cls["status"]) not in {
                "WAITING_INSTRUCTOR",
                "SCHEDULED",
                "CHANGED",
                "POSTPONED",
            }:
                raise ConflictError("A equipe não pode ser liberada após o início ou encerramento.")
            profile = await (
                await db.execute(
                    "SELECT * FROM course_instructor_profiles WHERE guild_id=? AND discord_id=?",
                    (guild_id, target_discord_id),
                )
            ).fetchone()
            if not profile:
                raise NotFoundError("Perfil da equipe não encontrado.")
            instructor_id = int(profile["id"])
            auxiliary_assignment = None
            if normalized_role == "AUXILIARY":
                auxiliary_assignment = await (
                    await db.execute(
                        "SELECT 1 FROM course_class_auxiliaries WHERE class_id=? AND instructor_id=?",
                        (class_id, instructor_id),
                    )
                ).fetchone()
            assigned = (
                int(cls["primary_instructor_id"] or 0) == instructor_id
                if normalized_role == "PRIMARY"
                else bool(auxiliary_assignment)
                or int(cls["auxiliary_instructor_id"] or 0) == instructor_id
            )
            if not assigned:
                histories = await (
                    await db.execute(
                        """SELECT after_json FROM course_class_history
                           WHERE guild_id=? AND class_id=? AND action='STAFF_ROLE_RELEASED'
                           ORDER BY id DESC""",
                        (guild_id, class_id),
                    )
                ).fetchall()
                for history in histories:
                    try:
                        released = json.loads(str(history["after_json"] or "{}"))
                    except (TypeError, json.JSONDecodeError):
                        continue
                    if str(released.get("role", "")).upper() == normalized_role and int(
                        released.get("discord_id", 0) or 0
                    ) == int(target_discord_id):
                        return {
                            "class_id": class_id,
                            "discord_id": int(target_discord_id),
                            "role": normalized_role,
                            "status": "ALREADY_RELEASED",
                            "version": int(cls["version"]),
                        }
                raise ConflictError("Esta pessoa não ocupa a função informada nesta turma.")
            if int(cls["version"]) != int(expected_version):
                raise ConflictError("Turma foi alterada por outra pessoa.")

            if normalized_role == "PRIMARY":
                cursor = await db.execute(
                    """UPDATE course_classes
                       SET primary_instructor_id=NULL,status='WAITING_INSTRUCTOR',
                           next_action='Buscar substituto',version=version+1,updated_at=?
                       WHERE guild_id=? AND id=? AND version=? AND primary_instructor_id=?
                         AND status IN ('WAITING_INSTRUCTOR','SCHEDULED','CHANGED','POSTPONED')""",
                    (now, guild_id, class_id, expected_version, instructor_id),
                )
            else:
                remaining = await (
                    await db.execute(
                        """SELECT instructor_id FROM course_class_auxiliaries
                           WHERE class_id=? AND instructor_id<>?
                           ORDER BY assigned_at,instructor_id LIMIT 1""",
                        (class_id, instructor_id),
                    )
                ).fetchone()
                replacement_id = int(remaining["instructor_id"]) if remaining else None
                next_action = (
                    "Auxiliar(es) deve(m) confirmar" if replacement_id else "Buscar auxiliar"
                )
                cursor = await db.execute(
                    """UPDATE course_classes
                       SET auxiliary_instructor_id=?,
                           status=CASE WHEN primary_instructor_id IS NULL
                                       THEN 'WAITING_INSTRUCTOR' ELSE status END,
                           next_action=?,version=version+1,updated_at=?
                       WHERE guild_id=? AND id=? AND version=?
                         AND status IN ('WAITING_INSTRUCTOR','SCHEDULED','CHANGED','POSTPONED')
                         AND (auxiliary_instructor_id=? OR EXISTS (
                             SELECT 1 FROM course_class_auxiliaries
                             WHERE class_id=? AND instructor_id=?
                         ))""",
                    (
                        replacement_id,
                        next_action,
                        now,
                        guild_id,
                        class_id,
                        expected_version,
                        instructor_id,
                        class_id,
                        instructor_id,
                    ),
                )
            if cursor.rowcount != 1:
                raise ConflictError("Turma foi alterada por outra pessoa.")
            if normalized_role == "AUXILIARY":
                await db.execute(
                    "DELETE FROM course_class_auxiliaries WHERE class_id=? AND instructor_id=?",
                    (class_id, instructor_id),
                )
            await db.execute(
                """INSERT INTO course_class_confirmations(
                       class_id,instructor_id,role,status,responded_at,reason
                   ) VALUES(?,?,?,'UNAVAILABLE',?,?)
                   ON CONFLICT(class_id,instructor_id,role) DO UPDATE SET
                       status='UNAVAILABLE',responded_at=excluded.responded_at,
                       reason=excluded.reason""",
                (class_id, instructor_id, normalized_role, now, release_reason),
            )
            await db.execute(
                """UPDATE course_class_call_access SET revoked_at=?,reason=?
                   WHERE class_id=? AND discord_id=? AND revoked_at IS NULL""",
                (now, release_reason, class_id, target_discord_id),
            )
            before = {
                "role": normalized_role,
                "instructor_id": instructor_id,
                "discord_id": int(target_discord_id),
            }
            after = {
                "role": normalized_role,
                "instructor_id": None,
                "discord_id": int(target_discord_id),
            }
            await db.execute(
                """INSERT INTO course_class_history(
                       guild_id,class_id,action,actor_id,before_json,after_json,
                       reason,origin,created_at
                   ) VALUES(?,?,?,?,?,?,?,?,?)""",
                (
                    guild_id,
                    class_id,
                    "STAFF_ROLE_RELEASED",
                    actor_id,
                    json.dumps(before),
                    json.dumps(after),
                    release_reason,
                    "DISCORD",
                    now,
                ),
            )
            await self.audit.record(
                guild_id,
                "COURSE_STAFF_ROLE_RELEASED",
                actor_id=actor_id,
                target_id=int(target_discord_id),
                before={"class_id": class_id, **before},
                after={"class_id": class_id, **after},
                reason=release_reason,
                connection=db,
            )
        return {
            "class_id": class_id,
            "discord_id": int(target_discord_id),
            "role": normalized_role,
            "status": "RELEASED",
            "version": int(expected_version) + 1,
        }

    @block_source_cutover_writes("Substituição de instrutor")
    async def assign_substitute(
        self,
        guild_id: int,
        class_id: int,
        instructor_id: int,
        actor_id: int,
        *,
        force: bool = False,
        volunteer: bool = False,
        reason: str = "",
        _invitation_claimed: bool = False,
        expected_version: int | None = None,
    ):
        if volunteer and not _invitation_claimed:
            raise ValidationError("O aceite voluntário exige uma convocação pendente válida.")
        now = self.clock()
        async with self.database.transaction() as db:
            cls = await self._class_with_course(db, guild_id, class_id)
            if not cls:
                raise NotFoundError("Turma não encontrada.")
            if cls["status"] not in {
                "WAITING_INSTRUCTOR",
                "SCHEDULED",
                "CHANGED",
                "POSTPONED",
            }:
                raise ConflictError("Esta turma não aceita mais alteração de instrutor.")
            current_version = int(cls["version"])
            if expected_version is not None and current_version != int(expected_version):
                raise ConflictError("Turma foi alterada por outra pessoa.")
            profile = await (
                await db.execute(
                    "SELECT * FROM course_instructor_profiles WHERE guild_id=? AND id=? AND active=1",
                    (guild_id, instructor_id),
                )
            ).fetchone()
            if not profile:
                raise NotFoundError("Instrutor substituto não encontrado.")
            if not bool(profile["can_primary"]) or (
                not force and not bool(profile["can_assume"])
            ):
                raise PermissionDenied("Instrutor não habilitado para assumir esta turma.")
            if int(cls["primary_instructor_id"] or 0) == int(instructor_id):
                return {
                    "class_id": class_id,
                    "primary_instructor_id": instructor_id,
                    "status": "ALREADY_ASSIGNED",
                    "version": current_version,
                }
            is_auxiliary = await (
                await db.execute(
                    "SELECT 1 FROM course_class_auxiliaries WHERE class_id=? AND instructor_id=?",
                    (class_id, instructor_id),
                )
            ).fetchone()
            if int(cls["auxiliary_instructor_id"] or 0) == int(instructor_id) or is_auxiliary:
                raise ConflictError(
                    "O auxiliar da turma não pode assumir também como instrutor principal."
                )
            if volunteer and cls["primary_instructor_id"]:
                unavailable = await (
                    await db.execute(
                        "SELECT 1 FROM course_class_confirmations WHERE class_id=? AND instructor_id=? AND role='PRIMARY' AND status='UNAVAILABLE'",
                        (class_id, cls["primary_instructor_id"]),
                    )
                ).fetchone()
                if not unavailable:
                    raise ConflictError(
                        "A vaga de instrutor já foi preenchida por outro voluntário."
                    )
            if not force and not volunteer:
                if not await self._profile_course_allowed(
                    db, profile, int(cls["course_id"]), "PRIMARY"
                ):
                    raise PermissionDenied("Instrutor não habilitado neste curso.")
            if not self._availability_allows(
                profile, int(cls["scheduled_at"]), int(cls["duration_minute"])
            ):
                raise ConflictError("Instrutor está fora da disponibilidade cadastrada.")
            conflict = await (
                await db.execute(
                    """SELECT 1 FROM course_classes other
                       WHERE other.guild_id=? AND other.id<>?
                         AND other.status IN ('SCHEDULED','CHANGED','POSTPONED','WAITING_INSTRUCTOR','IN_PROGRESS')
                         AND (other.primary_instructor_id=? OR other.auxiliary_instructor_id=?
                              OR EXISTS (SELECT 1 FROM course_class_auxiliaries auxiliary
                                         WHERE auxiliary.class_id=other.id
                                           AND auxiliary.instructor_id=?))
                         AND other.scheduled_at < ? + ?*60000
                         AND other.scheduled_at + other.duration_minute*60000 > ?
                       LIMIT 1""",
                    (
                        guild_id,
                        class_id,
                        instructor_id,
                        instructor_id,
                        instructor_id,
                        cls["scheduled_at"],
                        cls["duration_minute"],
                        cls["scheduled_at"],
                    ),
                )
            ).fetchone()
            if conflict:
                raise ConflictError("Instrutor possui conflito de horário.")
            cursor = await db.execute(
                """UPDATE course_classes
                   SET primary_instructor_id=?,status='CHANGED',
                       next_action='Instrutor substituto deve confirmar',
                       version=version+1,updated_at=?
                   WHERE guild_id=? AND id=? AND version=?
                     AND status IN ('WAITING_INSTRUCTOR','SCHEDULED','CHANGED','POSTPONED')""",
                (instructor_id, now, guild_id, class_id, current_version),
            )
            if cursor.rowcount != 1:
                raise ConflictError("Turma foi alterada por outra pessoa.")
            await db.execute(
                """UPDATE course_class_confirmations
                   SET status='SUBSTITUTED',responded_at=?,reason='Instrutor substituído pela coordenação'
                   WHERE class_id=? AND role='PRIMARY' AND instructor_id<>?""",
                (now, class_id, instructor_id),
            )
            await db.execute(
                "INSERT INTO course_class_confirmations(class_id,instructor_id,role,status) VALUES(?,?, 'PRIMARY','PENDING') ON CONFLICT(class_id,instructor_id,role) DO UPDATE SET status='PENDING',responded_at=NULL,reason=NULL",
                (class_id, instructor_id),
            )
            await db.execute(
                "INSERT INTO course_class_history(guild_id,class_id,action,actor_id,before_json,after_json,reason,origin,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    guild_id,
                    class_id,
                    "SUBSTITUTE_ASSIGNED",
                    actor_id,
                    json.dumps({"primary_instructor_id": cls["primary_instructor_id"]}),
                    json.dumps({"primary_instructor_id": instructor_id}),
                    reason,
                    "DISCORD",
                    now,
                ),
            )
        return {
            "class_id": class_id,
            "primary_instructor_id": instructor_id,
            "status": "CHANGED",
            "version": current_version + 1,
        }

    async def available_auxiliaries(self, guild_id: int, class_id: int):
        """Return habilitated auxiliary instructors without schedule conflicts."""
        cls = await self.database.fetchone(
            "SELECT * FROM course_classes WHERE guild_id=? AND id=?", (guild_id, class_id)
        )
        if not cls:
            raise NotFoundError("Turma não encontrada.")
        return await self.database.fetchall(
            """SELECT i.*, h.priority FROM course_instructor_profiles i
               LEFT JOIN course_instructor_habilitations h
                 ON h.instructor_id=i.id AND h.course_id=? AND h.active=1
               WHERE i.guild_id=? AND i.active=1 AND i.can_auxiliary=1
                 AND i.id<>COALESCE(?,0)
                 AND (i.role_scope IN ('AUXILIARY','BOTH') OR h.course_id IS NOT NULL OR NOT EXISTS (
                   SELECT 1 FROM course_instructor_habilitations any_h
                   WHERE any_h.instructor_id=i.id AND any_h.active=1
                 ))
                 AND NOT EXISTS (SELECT 1 FROM course_class_confirmations refused
                                 WHERE refused.class_id=? AND refused.instructor_id=i.id
                                   AND refused.role='AUXILIARY' AND refused.status='UNAVAILABLE')
                 AND NOT EXISTS (SELECT 1 FROM course_class_auxiliaries own WHERE own.class_id=? AND own.instructor_id=i.id)
                 AND NOT EXISTS (
                   SELECT 1 FROM course_classes x
                   WHERE x.guild_id=i.guild_id AND x.id<>?
                     AND (x.primary_instructor_id=i.id OR x.auxiliary_instructor_id=i.id OR EXISTS (SELECT 1 FROM course_class_auxiliaries xa WHERE xa.class_id=x.id AND xa.instructor_id=i.id))
                     AND x.status IN ('SCHEDULED','CHANGED','POSTPONED','WAITING_INSTRUCTOR','IN_PROGRESS')
                     AND x.scheduled_at < ? + ?*60000
                     AND x.scheduled_at + x.duration_minute*60000 > ?
                 )
               ORDER BY CASE WHEN i.reserve_mode=1 THEN 2
                             WHEN h.course_id IS NULL THEN 0
                             ELSE 1 END,
                        COALESCE(h.priority,0) DESC,i.display_name""",
            (
                cls["course_id"],
                guild_id,
                cls["primary_instructor_id"],
                class_id,
                class_id,
                class_id,
                cls["scheduled_at"],
                cls["duration_minute"],
                cls["scheduled_at"],
            ),
        )

    async def available_volunteers(self, guild_id: int, class_id: int, *, role: str):
        """Return active, habilitated instructors who can volunteer for a vacant slot."""
        role = role.upper()
        if role not in {"PRIMARY", "AUXILIARY"}:
            raise ValidationError("Papel de voluntário inválido.")
        cls = await self.database.fetchone(
            "SELECT * FROM course_classes WHERE guild_id=? AND id=?", (guild_id, class_id)
        )
        if not cls:
            raise NotFoundError("Turma não encontrada.")
        current_id = (
            cls["primary_instructor_id"] if role == "PRIMARY" else cls["auxiliary_instructor_id"]
        )
        other_id = (
            cls["auxiliary_instructor_id"] if role == "PRIMARY" else cls["primary_instructor_id"]
        )
        capability = "can_primary" if role == "PRIMARY" else "can_auxiliary"
        return await self.database.fetchall(
            f"""SELECT i.*, h.priority FROM course_instructor_profiles i
                LEFT JOIN course_instructor_habilitations h
                  ON h.instructor_id=i.id AND h.course_id=? AND h.active=1
                WHERE i.guild_id=? AND i.active=1 AND i.{capability}=1
                  AND i.id<>COALESCE(?,0) AND i.id<>COALESCE(?,0)
                  AND (i.role_scope IN ({"'INSTRUCTOR','BOTH'" if role == "PRIMARY" else "'AUXILIARY','BOTH'"}) OR h.course_id IS NOT NULL OR NOT EXISTS (
                    SELECT 1 FROM course_instructor_habilitations any_h
                    WHERE any_h.instructor_id=i.id AND any_h.active=1
                  ))
                  AND NOT EXISTS (SELECT 1 FROM course_class_confirmations refused
                                  WHERE refused.class_id=? AND refused.instructor_id=i.id
                                    AND refused.role=? AND refused.status='UNAVAILABLE')
                  AND NOT ( ? = 'AUXILIARY' AND EXISTS (SELECT 1 FROM course_class_auxiliaries own WHERE own.class_id=? AND own.instructor_id=i.id) )
                  AND NOT EXISTS (
                    SELECT 1 FROM course_classes x
                    WHERE x.guild_id=i.guild_id AND x.id<>?
                      AND (x.primary_instructor_id=i.id OR x.auxiliary_instructor_id=i.id OR EXISTS (SELECT 1 FROM course_class_auxiliaries xa WHERE xa.class_id=x.id AND xa.instructor_id=i.id))
                      AND x.status IN ('SCHEDULED','CHANGED','POSTPONED','WAITING_INSTRUCTOR','IN_PROGRESS')
                      AND x.scheduled_at < ? + ?*60000
                      AND x.scheduled_at + x.duration_minute*60000 > ?
                  )
                ORDER BY CASE WHEN i.reserve_mode=1 THEN 2
                              WHEN h.course_id IS NULL THEN 0
                              ELSE 1 END,
                         COALESCE(h.priority,0) DESC,i.display_name""",
            (
                cls["course_id"],
                guild_id,
                current_id,
                other_id,
                class_id,
                role,
                role,
                class_id,
                class_id,
                cls["scheduled_at"],
                cls["duration_minute"],
                cls["scheduled_at"],
            ),
        )

    async def create_next_staff_invitation(
        self,
        guild_id: int,
        class_id: int,
        *,
        role: str,
        timeout_minutes: int = STAFF_INVITATION_MAX_MINUTES,
    ) -> dict[str, Any] | None:
        """Create, or return, the only pending invitation for a vacant role.

        The class version identifies one vacancy round. Candidates already
        attempted in that round are never invited twice, even after restart.
        """
        role = role.upper()
        if role not in {"PRIMARY", "AUXILIARY"}:
            raise ValidationError("Papel de convocação inválido.")
        if not 1 <= int(timeout_minutes) <= 7 * 24 * 60:
            raise ValidationError("Prazo da convocação deve ficar entre 1 minuto e 7 dias.")
        async with self.database.transaction() as db:
            cls = await self._class_with_course(db, guild_id, class_id)
            now = self.clock()
            if (
                not cls
                or cls["status"] not in {"WAITING_INSTRUCTOR", "SCHEDULED", "CHANGED", "POSTPONED"}
                or not cls["scheduled_at"]
                or int(cls["scheduled_at"]) <= now
            ):
                return None
            existing = await (
                await db.execute(
                    """SELECT * FROM course_staff_invitations
                       WHERE guild_id=? AND class_id=? AND role=? AND status='PENDING'
                       ORDER BY id DESC LIMIT 1""",
                    (guild_id, class_id, role),
                )
            ).fetchone()
            if existing:
                if self._staff_invitation_deadline(existing, cls) <= self.clock():
                    # The expiry worker closes the old projection before advancing.
                    return None
                result = dict(existing)
                result["expires_at"] = self._staff_invitation_deadline(existing, cls)
                result["created"] = False
                return result

            occupied = (
                cls["primary_instructor_id"]
                if role == "PRIMARY"
                else cls["auxiliary_instructor_id"]
            )
            if occupied:
                return None

            candidates = await self.available_volunteers(guild_id, class_id, role=role)
            attempted_rows = await (
                await db.execute(
                    """SELECT instructor_id FROM course_staff_invitations
                       WHERE class_id=? AND role=?""",
                    (class_id, role),
                )
            ).fetchall()
            attempted = {int(item["instructor_id"]) for item in attempted_rows}
            reserved_rows = await (
                await db.execute(
                    """SELECT instructor_id FROM course_staff_invitations
                       WHERE class_id=? AND status='PENDING'""",
                    (class_id,),
                )
            ).fetchall()
            reserved = {int(item["instructor_id"]) for item in reserved_rows}
            candidate = next(
                (
                    item
                    for item in candidates
                    if int(item["id"]) not in attempted and int(item["id"]) not in reserved
                ),
                None,
            )
            if candidate is None:
                return None

            now = self.clock()
            if int(cls["scheduled_at"]) <= now:
                return None
            expires_at = min(
                now + min(int(timeout_minutes), STAFF_INVITATION_MAX_MINUTES) * 60_000,
                int(cls["scheduled_at"]),
            )
            cursor = await db.execute(
                """INSERT INTO course_staff_invitations(
                       guild_id,class_id,instructor_id,discord_id,role,vacancy_version,
                       status,created_at,expires_at,updated_at
                   ) VALUES(?,?,?,?,?,?,'PENDING',?,?,?)""",
                (
                    guild_id,
                    class_id,
                    int(candidate["id"]),
                    int(candidate["discord_id"]),
                    role,
                    int(cls["version"]),
                    now,
                    expires_at,
                    now,
                ),
            )
            invitation = await (
                await db.execute(
                    "SELECT * FROM course_staff_invitations WHERE id=?",
                    (int(cursor.lastrowid),),
                )
            ).fetchone()
            assert invitation is not None
            result = dict(invitation)
            result["created"] = True
            return result

    @staticmethod
    def _staff_invitation_deadline(invitation, cls) -> int:
        return min(
            int(invitation["expires_at"]),
            int(invitation["created_at"]) + STAFF_INVITATION_MAX_MINUTES * 60_000,
            int(cls["scheduled_at"] or 0) if cls else 0,
        )

    async def staff_invitation_is_live(self, invitation_id: int) -> bool:
        row = await self.database.fetchone(
            """SELECT i.*, c.scheduled_at, c.status AS class_status,
                      c.primary_instructor_id,c.auxiliary_instructor_id
               FROM course_staff_invitations i JOIN course_classes c ON c.id=i.class_id
               WHERE i.id=?""",
            (invitation_id,),
        )
        return bool(
            row
            and row["status"] == "PENDING"
            and row["class_status"] in {"WAITING_INSTRUCTOR", "SCHEDULED", "CHANGED", "POSTPONED"}
            and not row[
                "primary_instructor_id" if row["role"] == "PRIMARY" else "auxiliary_instructor_id"
            ]
            and self._staff_invitation_deadline(row, row) > self.clock()
        )

    async def record_staff_invitation_delivery(
        self,
        invitation_id: int,
        *,
        channel_id: int | None = None,
        message_id: int | None = None,
        dm_channel_id: int | None = None,
        dm_message_id: int | None = None,
    ) -> bool:
        async with self.database.transaction() as db:
            cursor = await db.execute(
                """UPDATE course_staff_invitations
                   SET channel_id=COALESCE(?,channel_id),
                       message_id=COALESCE(?,message_id),
                       dm_channel_id=COALESCE(?,dm_channel_id),
                       dm_message_id=COALESCE(?,dm_message_id),
                       last_error=NULL,updated_at=?
                   WHERE id=? AND status='PENDING'""",
                (
                    channel_id,
                    message_id,
                    dm_channel_id,
                    dm_message_id,
                    self.clock(),
                    invitation_id,
                ),
            )
            return cursor.rowcount == 1

    async def fail_staff_invitation_delivery(self, invitation_id: int, *, reason: str) -> bool:
        now = self.clock()
        async with self.database.transaction() as db:
            cursor = await db.execute(
                """UPDATE course_staff_invitations
                   SET status='DELIVERY_FAILED',reason=?,last_error=?,resolved_at=?,updated_at=?
                   WHERE id=? AND status='PENDING'""",
                (reason, reason, now, now, invitation_id),
            )
            return cursor.rowcount == 1

    async def pending_staff_invitations(self, guild_id: int | None = None) -> list[aiosqlite.Row]:
        where = "WHERE i.status='PENDING'"
        params: tuple[Any, ...] = ()
        if guild_id is not None:
            where += " AND i.guild_id=?"
            params = (guild_id,)
        return await self.database.fetchall(
            f"""SELECT i.*, c.version AS current_vacancy_version,
                       cc.name AS course_name, c.scheduled_at
                FROM course_staff_invitations i
                JOIN course_classes c ON c.id=i.class_id AND c.guild_id=i.guild_id
                JOIN course_catalog cc ON cc.id=c.course_id
                {where}
                ORDER BY i.expires_at,i.id""",
            params,
        )

    async def retire_pending_staff_invitations(
        self,
        guild_id: int,
        *,
        reason: str = "Convocação automática aposentada; equipe deve assumir manualmente",
    ) -> list[dict[str, Any]]:
        """Close legacy automatic invitations without changing class staffing.

        The returned projections let Discord controls be disabled after the
        durable state has already won. Repeated calls are intentionally empty.
        """
        now = self.clock()
        retired: list[dict[str, Any]] = []
        async with self.database.transaction() as db:
            rows = await (
                await db.execute(
                    """SELECT * FROM course_staff_invitations
                       WHERE guild_id=? AND status='PENDING'
                       ORDER BY id""",
                    (guild_id,),
                )
            ).fetchall()
            for row in rows:
                cursor = await db.execute(
                    """UPDATE course_staff_invitations
                       SET status='EXPIRED',reason=?,resolved_at=?,updated_at=?
                       WHERE id=? AND status='PENDING'""",
                    (reason, now, now, int(row["id"])),
                )
                if cursor.rowcount == 1:
                    item = dict(row)
                    item.update(status="EXPIRED", reason=reason, resolved_at=now, updated_at=now)
                    retired.append(item)
        return retired

    async def decline_staff_invitation(
        self,
        invitation_id: int,
        discord_id: int,
        *,
        reason: str = "Indisponibilidade informada pelo convocado",
    ) -> dict[str, Any]:
        async with self.database.transaction() as db:
            invitation = await (
                await db.execute(
                    "SELECT * FROM course_staff_invitations WHERE id=? AND discord_id=?",
                    (invitation_id, discord_id),
                )
            ).fetchone()
            if not invitation:
                raise PermissionDenied("Esta convocação não pertence ao usuário.")
            if invitation["status"] != "PENDING":
                return dict(invitation)
            cls = await self._class_with_course(
                db, int(invitation["guild_id"]), int(invitation["class_id"])
            )
            now = self.clock()
            active = bool(
                cls and cls["status"] in {"WAITING_INSTRUCTOR", "SCHEDULED", "CHANGED", "POSTPONED"}
            )
            status = (
                "EXPIRED"
                if not active or self._staff_invitation_deadline(invitation, cls) <= now
                else "DECLINED"
            )
            resolution_reason = (
                "Tempo de resposta da convocação esgotado" if status == "EXPIRED" else reason
            )
            cursor = await db.execute(
                """UPDATE course_staff_invitations
                   SET status=?,reason=?,resolved_at=?,updated_at=?
                   WHERE id=? AND status='PENDING'""",
                (status, resolution_reason, now, now, invitation_id),
            )
            if cursor.rowcount != 1:
                current = await (
                    await db.execute(
                        "SELECT * FROM course_staff_invitations WHERE id=?", (invitation_id,)
                    )
                ).fetchone()
                assert current is not None
                return dict(current)
            result = dict(invitation)
            result.update(
                status=status,
                reason=resolution_reason,
                resolved_at=now,
                updated_at=now,
            )
            return result

    async def accept_staff_invitation(
        self, invitation_id: int, discord_id: int, actor_id: int
    ) -> dict[str, Any]:
        """Atomically accept a live invitation and fill its class vacancy."""
        expired: dict[str, Any] | None = None
        assigned: dict[str, Any] | None = None
        async with self.database.transaction() as db:
            invitation = await (
                await db.execute(
                    "SELECT * FROM course_staff_invitations WHERE id=? AND discord_id=?",
                    (invitation_id, discord_id),
                )
            ).fetchone()
            if not invitation:
                raise PermissionDenied("Esta convocação não pertence ao usuário.")
            if invitation["status"] != "PENDING":
                return dict(invitation)
            cls = await self._class_with_course(
                db, int(invitation["guild_id"]), int(invitation["class_id"])
            )
            occupied = bool(
                cls
                and (
                    cls["primary_instructor_id"]
                    if invitation["role"] == "PRIMARY"
                    else cls["auxiliary_instructor_id"]
                )
            )
            active_vacancy = bool(
                cls
                and cls["status"] in {"WAITING_INSTRUCTOR", "SCHEDULED", "CHANGED", "POSTPONED"}
                and not occupied
            )
            deadline = self._staff_invitation_deadline(invitation, cls)
            now = self.clock()
            if deadline <= now or not active_vacancy:
                if deadline <= now:
                    reason = "Tempo de resposta da convocação esgotado"
                elif occupied:
                    reason = "Convocação encerrada porque a vaga já foi preenchida"
                else:
                    reason = "Convocação encerrada porque a turma não está mais disponível"
                cursor = await db.execute(
                    """UPDATE course_staff_invitations
                       SET status='EXPIRED',reason=?,resolved_at=?,updated_at=?
                       WHERE id=? AND status='PENDING'""",
                    (reason, now, now, invitation_id),
                )
                if cursor.rowcount == 1:
                    expired = dict(invitation)
                    expired.update(status="EXPIRED", reason=reason, resolved_at=now, updated_at=now)
            else:
                cursor = await db.execute(
                    """UPDATE course_staff_invitations
                       SET status='ACCEPTED',reason='Convocação aceita',resolved_at=?,updated_at=?
                       WHERE id=? AND status='PENDING' AND expires_at>?""",
                    (now, now, invitation_id, now),
                )
                if cursor.rowcount != 1:
                    current = await (
                        await db.execute(
                            "SELECT * FROM course_staff_invitations WHERE id=?",
                            (invitation_id,),
                        )
                    ).fetchone()
                    assert current is not None
                    return dict(current)
                if invitation["role"] == "PRIMARY":
                    assigned = await self.assign_substitute(
                        int(invitation["guild_id"]),
                        int(invitation["class_id"]),
                        int(invitation["instructor_id"]),
                        actor_id,
                        volunteer=True,
                        reason="Convocação aceita pelo instrutor",
                        _invitation_claimed=True,
                    )
                else:
                    assigned = await self.assign_auxiliary(
                        int(invitation["guild_id"]),
                        int(invitation["class_id"]),
                        int(invitation["instructor_id"]),
                        actor_id,
                        volunteer=True,
                        reason="Convocação aceita pelo auxiliar",
                        _invitation_claimed=True,
                    )
        if expired is not None:
            return expired
        assert assigned is not None
        return {
            **dict(invitation),
            **assigned,
            "invitation_id": invitation_id,
            "role": str(invitation["role"]),
            "status": "ACCEPTED",
        }

    async def expire_due_staff_invitations(
        self, guild_id: int | None = None, *, limit: int = 100
    ) -> list[dict[str, Any]]:
        """Resolve due invitations with CAS and return only rows won by this worker."""
        now = self.clock()
        where = """i.status='PENDING' AND (
            MIN(i.expires_at, i.created_at+1800000, COALESCE(c.scheduled_at,0))<=?
            OR c.status NOT IN ('WAITING_INSTRUCTOR','SCHEDULED','CHANGED','POSTPONED'))"""
        params: list[Any] = [now]
        if guild_id is not None:
            where += " AND i.guild_id=?"
            params.append(guild_id)
        params.append(max(1, min(int(limit), 500)))
        expired: list[dict[str, Any]] = []
        async with self.database.transaction() as db:
            rows = await (
                await db.execute(
                    f"""SELECT i.*, cc.name AS course_name, c.scheduled_at
                        FROM course_staff_invitations i
                        JOIN course_classes c ON c.id=i.class_id
                        JOIN course_catalog cc ON cc.id=c.course_id
                        WHERE {where}
                        ORDER BY i.expires_at,i.id LIMIT ?""",
                    tuple(params),
                )
            ).fetchall()
            for row in rows:
                cursor = await db.execute(
                    """UPDATE course_staff_invitations
                       SET status='EXPIRED',reason='Tempo de resposta da convocação esgotado',
                           resolved_at=?,updated_at=?
                       WHERE id=? AND status='PENDING'""",
                    (now, now, int(row["id"])),
                )
                if cursor.rowcount == 1:
                    item = dict(row)
                    item.update(
                        status="EXPIRED",
                        reason="Tempo de resposta da convocação esgotado",
                        resolved_at=now,
                        updated_at=now,
                    )
                    expired.append(item)
        return expired

    @block_source_cutover_writes("Alteração de auxiliar")
    async def assign_auxiliary(
        self,
        guild_id: int,
        class_id: int,
        instructor_id: int,
        actor_id: int,
        *,
        volunteer: bool = False,
        reason: str = "",
        _invitation_claimed: bool = False,
        replace_existing: bool = False,
        expected_version: int | None = None,
    ):
        if volunteer and not _invitation_claimed:
            raise ValidationError("O aceite voluntário exige uma convocação pendente válida.")
        now = self.clock()
        async with self.database.transaction() as db:
            cls = await self._class_with_course(db, guild_id, class_id)
            if not cls:
                raise NotFoundError("Turma não encontrada.")
            if cls["status"] not in {
                "WAITING_INSTRUCTOR",
                "SCHEDULED",
                "CHANGED",
                "POSTPONED",
            }:
                raise ConflictError("Esta turma não aceita mais alteração de auxiliar.")
            current_version = int(cls["version"])
            if expected_version is not None and current_version != int(expected_version):
                raise ConflictError("Turma foi alterada por outra pessoa.")
            if volunteer and cls["auxiliary_instructor_id"]:
                unavailable = await (
                    await db.execute(
                        "SELECT 1 FROM course_class_confirmations WHERE class_id=? AND instructor_id=? AND role='AUXILIARY' AND status='UNAVAILABLE'",
                        (class_id, cls["auxiliary_instructor_id"]),
                    )
                ).fetchone()
                if not unavailable:
                    raise ConflictError(
                        "A vaga de auxiliar já foi preenchida por outro voluntário."
                    )
            profile = await (
                await db.execute(
                    "SELECT * FROM course_instructor_profiles WHERE guild_id=? AND id=? AND active=1",
                    (guild_id, instructor_id),
                )
            ).fetchone()
            if not profile or not profile["can_auxiliary"]:
                raise PermissionDenied("Instrutor não habilitado como auxiliar.")
            if int(cls["primary_instructor_id"] or 0) == int(instructor_id):
                raise ConflictError("O instrutor principal não pode assumir também como auxiliar.")
            if not volunteer and not await self._profile_course_allowed(
                db, profile, int(cls["course_id"]), "AUXILIARY"
            ):
                raise PermissionDenied("Instrutor não habilitado neste curso.")
            if not self._availability_allows(
                profile, int(cls["scheduled_at"]), int(cls["duration_minute"])
            ):
                raise ConflictError("Auxiliar está fora da disponibilidade cadastrada.")
            conflict = await (
                await db.execute(
                    """SELECT 1 FROM course_classes other
                       WHERE other.guild_id=? AND other.id<>?
                         AND other.status IN ('SCHEDULED','CHANGED','POSTPONED','WAITING_INSTRUCTOR','IN_PROGRESS')
                         AND (other.primary_instructor_id=? OR other.auxiliary_instructor_id=?
                              OR EXISTS (SELECT 1 FROM course_class_auxiliaries auxiliary
                                         WHERE auxiliary.class_id=other.id
                                           AND auxiliary.instructor_id=?))
                         AND other.scheduled_at < ? + ?*60000
                         AND other.scheduled_at + other.duration_minute*60000 > ?
                       LIMIT 1""",
                    (
                        guild_id,
                        class_id,
                        instructor_id,
                        instructor_id,
                        instructor_id,
                        cls["scheduled_at"],
                        cls["duration_minute"],
                        cls["scheduled_at"],
                    ),
                )
            ).fetchone()
            if conflict:
                raise ConflictError("Auxiliar possui conflito de horário.")
            already = await (
                await db.execute(
                    "SELECT 1 FROM course_class_auxiliaries WHERE class_id=? AND instructor_id=?",
                    (class_id, instructor_id),
                )
            ).fetchone()
            if already and not replace_existing:
                return {
                    "class_id": class_id,
                    "auxiliary_instructor_id": instructor_id,
                    "status": "ALREADY_ASSIGNED",
                }
            if replace_existing:
                await db.execute(
                    """UPDATE course_class_confirmations
                       SET status='SUBSTITUTED',responded_at=?,reason='Auxiliar substituído pela coordenação'
                       WHERE class_id=? AND role='AUXILIARY' AND instructor_id<>?""",
                    (now, class_id, instructor_id),
                )
                await db.execute(
                    "DELETE FROM course_class_auxiliaries WHERE class_id=? AND instructor_id<>?",
                    (class_id, instructor_id),
                )
                cursor = await db.execute(
                    """UPDATE course_classes
                       SET auxiliary_instructor_id=?,
                           status=CASE WHEN status IN ('SCHEDULED','WAITING_INSTRUCTOR','POSTPONED') THEN 'CHANGED' ELSE status END,
                           next_action='Auxiliar deve confirmar',version=version+1,updated_at=?
                       WHERE guild_id=? AND id=? AND version=?
                         AND status IN ('WAITING_INSTRUCTOR','SCHEDULED','CHANGED','POSTPONED')""",
                    (instructor_id, now, guild_id, class_id, current_version),
                )
            else:
                cursor = await db.execute(
                    "UPDATE course_classes SET auxiliary_instructor_id=COALESCE(auxiliary_instructor_id,?),status=CASE WHEN status='WAITING_INSTRUCTOR' THEN 'CHANGED' ELSE status END,next_action='Auxiliar(es) deve(m) confirmar',version=version+1,updated_at=? WHERE guild_id=? AND id=? AND version=? AND status IN ('WAITING_INSTRUCTOR','SCHEDULED','CHANGED','POSTPONED')",
                    (instructor_id, now, guild_id, class_id, current_version),
                )
            if cursor.rowcount != 1:
                raise ConflictError("Turma foi alterada por outra pessoa.")
            await db.execute(
                "INSERT OR IGNORE INTO course_class_auxiliaries(class_id,instructor_id,assigned_by,assigned_at) VALUES(?,?,?,?)",
                (class_id, instructor_id, actor_id, now),
            )
            await db.execute(
                "INSERT INTO course_class_confirmations(class_id,instructor_id,role,status) VALUES(?,?, 'AUXILIARY','PENDING') ON CONFLICT(class_id,instructor_id,role) DO UPDATE SET status='PENDING',responded_at=NULL,reason=NULL",
                (class_id, instructor_id),
            )
            await db.execute(
                "INSERT INTO course_class_history(guild_id,class_id,action,actor_id,before_json,after_json,reason,origin,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    guild_id,
                    class_id,
                    "AUXILIARY_ASSIGNED",
                    actor_id,
                    json.dumps({"auxiliary_instructor_id": cls["auxiliary_instructor_id"]}),
                    json.dumps({"auxiliary_instructor_id": instructor_id}),
                    reason,
                    "DISCORD",
                    now,
                ),
            )
        return {
            "class_id": class_id,
            "auxiliary_instructor_id": instructor_id,
            "version": current_version + 1,
        }

    async def authorized_call_members(self, guild_id: int, class_id: int):
        return await self.database.fetchall(
            "SELECT discord_id,access_type FROM course_class_call_access WHERE guild_id=? AND class_id=? AND revoked_at IS NULL",
            (guild_id, class_id),
        )

    async def active_class_for_voice(self, guild_id: int, voice_channel_id: int):
        return await self.database.fetchone(
            "SELECT c.*, cc.name AS course_name FROM course_classes c JOIN course_catalog cc ON cc.id=c.course_id WHERE c.guild_id=? AND c.voice_channel_id=? AND c.status='IN_PROGRESS' ORDER BY c.started_at DESC LIMIT 1",
            (guild_id, voice_channel_id),
        )

    @block_source_cutover_writes("Exceção de call")
    async def release_call_exception(
        self, guild_id: int, class_id: int, discord_id: int, actor_id: int, reason: str
    ):
        if not reason.strip():
            raise ValidationError("Motivo da liberação é obrigatório.")
        async with self.database.transaction() as db:
            await db.execute(
                "INSERT OR REPLACE INTO course_class_call_access(class_id,guild_id,discord_id,access_type,granted_at,reason) VALUES(?,?,?,?,?,?)",
                (class_id, guild_id, discord_id, "EXCEPTION", self.clock(), reason.strip()),
            )
            await db.execute(
                "INSERT INTO course_class_history(guild_id,class_id,action,actor_id,after_json,reason,origin,created_at) VALUES(?,?,?,?,?,?,?,?)",
                (
                    guild_id,
                    class_id,
                    "CALL_EXCEPTION_RELEASED",
                    actor_id,
                    json.dumps({"discord_id": discord_id}),
                    reason.strip(),
                    "DISCORD",
                    self.clock(),
                ),
            )
        return {"class_id": class_id, "discord_id": discord_id, "access_type": "EXCEPTION"}

    @block_source_cutover_writes("Presença de cursos")
    async def record_attendance_event(
        self, guild_id: int, class_id: int, discord_id: int, event_type: str
    ):
        if event_type not in {"JOIN", "LEAVE", "RECONNECT"}:
            raise ValidationError("Evento de presença inválido.")
        now = self.clock()
        async with self.database.transaction() as db:
            row = await (
                await db.execute(
                    "SELECT * FROM course_class_enrollments WHERE guild_id=? AND class_id=? AND discord_id=?",
                    (guild_id, class_id, discord_id),
                )
            ).fetchone()
            if not row:
                raise NotFoundError("Membro não está inscrito na turma.")
            cls = await (
                await db.execute(
                    "SELECT status FROM course_classes WHERE guild_id=? AND id=?",
                    (guild_id, class_id),
                )
            ).fetchone()
            if not cls or cls["status"] != "IN_PROGRESS":
                raise ConflictError("A chamada só pode ser registrada durante a turma.")
            await db.execute(
                "INSERT INTO course_attendance_events(guild_id,class_id,member_id,discord_id,event_type,occurred_at) VALUES(?,?,?,?,?,?)",
                (guild_id, class_id, row["member_id"], discord_id, event_type, now),
            )
            if event_type in {"JOIN", "RECONNECT"}:
                await db.execute(
                    "UPDATE course_class_enrollments SET joined_at=COALESCE(joined_at,?), attendance_status='PRESENT', updated_at=? WHERE id=?",
                    (now, now, row["id"]),
                )
            else:
                await db.execute(
                    "UPDATE course_class_enrollments SET left_at=?, updated_at=? WHERE id=?",
                    (now, now, row["id"]),
                )
        return {
            "class_id": class_id,
            "discord_id": discord_id,
            "event_type": event_type,
            "occurred_at": now,
        }

    @block_source_cutover_writes("Resultados de cursos")
    async def finish_class(
        self, guild_id: int, class_id: int, actor_id: int, *, results: dict[int, str] | None = None
    ):
        now = self.clock()
        results = results or {}
        async with self.database.transaction() as db:
            cls = await self._class_with_course(db, guild_id, class_id)
            if not cls:
                raise NotFoundError("Turma não encontrada.")
            if cls["status"] != "IN_PROGRESS":
                raise ConflictError("Somente turmas em andamento podem ser finalizadas.")
            started = int(cls["started_at"] or now)
            duration_ms = max(1, now - started)
            rows = await (
                await db.execute(
                    "SELECT * FROM course_class_enrollments WHERE class_id=? AND enrollment_status<>'CANCELLED'",
                    (class_id,),
                )
            ).fetchall()
            for row in rows:
                events = await (
                    await db.execute(
                        "SELECT event_type, occurred_at FROM course_attendance_events WHERE class_id=? AND discord_id=? AND occurred_at>=? AND occurred_at<=? ORDER BY occurred_at,id",
                        (class_id, row["discord_id"], started, now),
                    )
                ).fetchall()
                total_presence = 0
                open_at = None
                for event in events:
                    event_type = str(event["event_type"])
                    timestamp = max(started, min(now, int(event["occurred_at"])))
                    if event_type in {"SNAPSHOT_PRESENT", "JOIN", "RECONNECT"}:
                        if open_at is None:
                            open_at = timestamp
                    elif event_type == "LEAVE" and open_at is not None:
                        total_presence += max(0, timestamp - open_at)
                        open_at = None
                if open_at is not None:
                    total_presence += max(0, now - open_at)
                presence_percent = min(100.0, (total_presence * 100.0) / duration_ms)
                result = results.get(int(row["discord_id"]))
                if result not in {"APPROVED", "FAILED", "ABSENT", "CANCELLED"}:
                    result = (
                        "APPROVED"
                        if presence_percent >= float(cls["presence_min_percent"] or 80)
                        else "ABSENT"
                    )
                if result == "APPROVED" and presence_percent < float(
                    cls["presence_min_percent"] or 80
                ):
                    result = "FAILED"
                status = "PRESENT" if total_presence > 0 else "ABSENT"
                await db.execute(
                    "UPDATE course_class_enrollments SET result_status=?,attendance_status=?,presence_percent=?,total_presence_ms=?,updated_at=? WHERE id=?",
                    (result, status, presence_percent, total_presence, now, row["id"]),
                )
                if result == "APPROVED":
                    await db.execute(
                        "INSERT OR REPLACE INTO course_qualifications(guild_id,class_id,member_id,discord_id,course_id,course_name,result,instructor_id,auxiliary_id,completed_at,notes) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            guild_id,
                            class_id,
                            row["member_id"],
                            row["discord_id"],
                            cls["course_id"],
                            cls["course_name"],
                            "APPROVED",
                            cls["primary_instructor_id"],
                            cls["auxiliary_instructor_id"],
                            now,
                            f"Turma #{class_id}",
                        ),
                    )
                    correlation_id = (
                        f"course:{guild_id}:{class_id}:{row['member_id']}:{cls['course_id']}"
                    )
                    change = await db.execute(
                        "INSERT OR IGNORE INTO qualification_changes(guild_id,member_id,discord_id,course_id,action,source,actor_id,reason,correlation_id,recorded_at) VALUES(?,?,?,?,'GRANT','TRAINING',?,?,?,?)",
                        (
                            guild_id,
                            row["member_id"],
                            row["discord_id"],
                            cls["course_id"],
                            actor_id,
                            f"Aprovação na turma #{class_id}.",
                            correlation_id,
                            now,
                        ),
                    )
                    if change.rowcount == 1:
                        await db.execute(
                            "INSERT OR IGNORE INTO web_action_outbox(guild_id,action_type,target_discord_id,payload_json,requested_by,correlation_id,status,available_at,created_at) VALUES(?, 'QUALIFICATION_SYNC', ?, ?, ?, ?, 'PENDING', ?, ?)",
                            (
                                guild_id,
                                row["discord_id"],
                                json.dumps(
                                    {
                                        "course_id": int(cls["course_id"]),
                                        "granted": True,
                                        "source": "COURSE_SYSTEM",
                                    },
                                    ensure_ascii=False,
                                    sort_keys=True,
                                ),
                                actor_id,
                                f"{correlation_id}:discord",
                                now,
                                now,
                            ),
                        )
            await db.execute(
                "UPDATE course_classes SET status='COMPLETED',finished_at=?,next_action=NULL,version=version+1,updated_at=? WHERE id=?",
                (now, now, class_id),
            )
            await db.execute(
                "INSERT INTO course_class_history(guild_id,class_id,action,actor_id,after_json,origin,created_at) VALUES(?,?,?,?,?,?,?)",
                (
                    guild_id,
                    class_id,
                    "COMPLETED",
                    actor_id,
                    json.dumps({"results": results}),
                    "DISCORD",
                    now,
                ),
            )
        return {"class_id": class_id, "status": "COMPLETED", "participants": len(rows)}

    @block_source_cutover_writes("Correção de presença")
    async def override_attendance(
        self,
        guild_id: int,
        class_id: int,
        discord_id: int,
        actor_id: int,
        *,
        attendance_status: str,
        result_status: str | None = None,
        reason: str,
    ) -> dict[str, Any]:
        attendance_status = attendance_status.upper()
        if attendance_status not in {"NOT_VERIFIED", "PRESENT", "ABSENT", "LEFT_EARLY"}:
            raise ValidationError("Status de presença inválido.")
        if not reason.strip():
            raise ValidationError("Motivo da correção é obrigatório.")
        if result_status is not None:
            result_status = result_status.upper()
            if result_status not in {"PENDING", "APPROVED", "FAILED", "ABSENT", "CANCELLED"}:
                raise ValidationError("Resultado inválido.")
        now = self.clock()
        async with self.database.transaction() as db:
            row = await (
                await db.execute(
                    "SELECT * FROM course_class_enrollments WHERE guild_id=? AND class_id=? AND discord_id=?",
                    (guild_id, class_id, discord_id),
                )
            ).fetchone()
            if not row:
                raise NotFoundError("Membro não está inscrito nesta turma.")
            await db.execute(
                "UPDATE course_class_enrollments SET attendance_status=?, result_status=COALESCE(?,result_status), updated_at=? WHERE id=?",
                (attendance_status, result_status, now, row["id"]),
            )
            await db.execute(
                "INSERT INTO course_attendance_events(guild_id,class_id,member_id,discord_id,event_type,occurred_at,metadata_json) VALUES(?,?,?,?,?,?,?)",
                (
                    guild_id,
                    class_id,
                    row["member_id"],
                    discord_id,
                    "EXCEPTION_RELEASE",
                    now,
                    json.dumps({"reason": reason.strip()}),
                ),
            )
            await self.audit.record(
                guild_id,
                "COURSE_ATTENDANCE_OVERRIDDEN",
                actor_id=actor_id,
                target_id=discord_id,
                after={
                    "class_id": class_id,
                    "attendance_status": attendance_status,
                    "result_status": result_status,
                },
                reason=reason.strip(),
                connection=db,
            )
        return {
            "class_id": class_id,
            "discord_id": discord_id,
            "attendance_status": attendance_status,
            "result_status": result_status,
        }

    async def finalize_class(
        self,
        guild_id: int,
        class_id: int,
        actor_id: int,
        *,
        results: dict[int, str] | None = None,
    ):
        return await self.finish_class(guild_id, class_id, actor_id, results=results)

    async def approve_all_present(self, guild_id: int, class_id: int, actor_id: int):
        rows = await self.class_roster(guild_id, class_id)
        return await self.finish_class(
            guild_id,
            class_id,
            actor_id,
            results={
                int(row["discord_id"]): "APPROVED"
                for row in rows
                if row["attendance_status"] == "PRESENT"
            },
        )

    @block_source_cutover_writes("Agenda de cursos")
    async def add_blackout(
        self, guild_id: int, actor_id: int, *, starts_at: int, ends_at: int, reason: str
    ):
        if ends_at <= starts_at or not reason.strip():
            raise ValidationError("Data e motivo da suspensão são obrigatórios.")
        async with self.database.transaction() as db:
            cur = await db.execute(
                "INSERT INTO course_blackout_dates(guild_id,starts_at,ends_at,reason,created_by,created_at) VALUES(?,?,?,?,?,?)",
                (guild_id, starts_at, ends_at, reason.strip(), actor_id, self.clock()),
            )
        return {
            "id": int(cur.lastrowid),
            "starts_at": starts_at,
            "ends_at": ends_at,
            "reason": reason.strip(),
        }

    @block_source_cutover_writes("Agenda de cursos")
    async def suspend_schedule(
        self, guild_id: int, actor_id: int, *, starts_at: int, ends_at: int, reason: str
    ):
        if ends_at <= starts_at or not reason.strip():
            raise ValidationError("Data e motivo da suspensão são obrigatórios.")
        async with self.database.transaction() as db:
            cur = await db.execute(
                "INSERT INTO course_schedule_suspensions(guild_id,starts_at,ends_at,reason,created_by,created_at) VALUES(?,?,?,?,?,?)",
                (guild_id, starts_at, ends_at, reason.strip(), actor_id, self.clock()),
            )
        return {
            "id": int(cur.lastrowid),
            "starts_at": starts_at,
            "ends_at": ends_at,
            "reason": reason.strip(),
        }

    # Stable short aliases used by Discord handlers and integrations.
    enroll = enroll_in_class
    cancel_enrollment = cancel_class_enrollment
    confirm_enrollment = confirm_class_enrollment
    create_class = create_extra_class
    open_extra_class = create_extra_class
    reschedule = reschedule_class
    cancel = cancel_class

    async def booster_config(self, guild_id: int):
        return await self.database.fetchone(
            "SELECT * FROM course_booster_config WHERE guild_id=?", (guild_id,)
        )

    @block_source_cutover_writes("Booster")
    async def save_booster_config(self, guild_id: int, actor_id: int, **values: Any):
        allowed = {
            "enabled",
            "booster_role_id",
            "boosts_for_role",
            "promotion_enabled",
            "boosts_for_promotion",
            "rank_increment",
            "max_rank_level",
        }
        values = {k: values[k] for k in values if k in allowed}
        now = self.clock()
        current = await self.booster_config(guild_id)
        merged = {
            key: (values[key] if key in values else (current[key] if current else default))
            for key, default in (
                ("enabled", 0),
                ("booster_role_id", None),
                ("boosts_for_role", 1),
                ("promotion_enabled", 1),
                ("boosts_for_promotion", 2),
                ("rank_increment", 1),
                ("max_rank_level", None),
            )
        }
        async with self.database.transaction() as db:
            await db.execute(
                "INSERT INTO course_booster_config(guild_id,enabled,booster_role_id,boosts_for_role,promotion_enabled,boosts_for_promotion,rank_increment,max_rank_level,updated_by,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(guild_id) DO UPDATE SET enabled=excluded.enabled,booster_role_id=excluded.booster_role_id,boosts_for_role=excluded.boosts_for_role,promotion_enabled=excluded.promotion_enabled,boosts_for_promotion=excluded.boosts_for_promotion,rank_increment=excluded.rank_increment,max_rank_level=excluded.max_rank_level,updated_by=excluded.updated_by,updated_at=excluded.updated_at",
                (
                    guild_id,
                    merged["enabled"],
                    merged["booster_role_id"],
                    merged["boosts_for_role"],
                    merged["promotion_enabled"],
                    merged["boosts_for_promotion"],
                    merged["rank_increment"],
                    merged["max_rank_level"],
                    actor_id,
                    now,
                ),
            )
            await self.audit.record(
                guild_id,
                "COURSE_BOOSTER_CONFIG_UPDATED",
                actor_id=actor_id,
                after=merged,
                connection=db,
            )
        return dict(
            await self.database.fetchone(
                "SELECT * FROM course_booster_config WHERE guild_id=?", (guild_id,)
            )
        )

    @block_source_cutover_writes("Booster")
    async def record_booster_reward(
        self,
        guild_id: int,
        discord_id: int,
        *,
        reward_type: str,
        boost_count: int,
        rank_from_id: int | None = None,
        rank_to_id: int | None = None,
    ):
        key = f"{discord_id}:{reward_type}:{boost_count}"
        try:
            async with self.database.transaction() as db:
                await db.execute(
                    "INSERT INTO course_booster_rewards(guild_id,discord_id,reward_type,boost_count,rank_from_id,rank_to_id,idempotency_key,created_at) VALUES(?,?,?,?,?,?,?,?)",
                    (
                        guild_id,
                        discord_id,
                        reward_type,
                        boost_count,
                        rank_from_id,
                        rank_to_id,
                        key,
                        self.clock(),
                    ),
                )
        except aiosqlite.IntegrityError as exc:
            raise ConflictError("Benefício Booster já concedido para este ciclo.") from exc
        return {
            "discord_id": discord_id,
            "reward_type": reward_type,
            "boost_count": boost_count,
            "idempotency_key": key,
        }

    async def booster_decision(
        self, guild_id: int, discord_id: int, boost_count: int
    ) -> dict[str, Any]:
        """Return deterministic Booster actions; caller applies Discord roles/rank sync."""
        config = await self.booster_config(guild_id)
        if not config or not bool(config["enabled"]):
            return {
                "enabled": False,
                "boost_count": boost_count,
                "grant_role": False,
                "promote": False,
            }
        grant_role = boost_count >= int(config["boosts_for_role"])
        promote = bool(config["promotion_enabled"]) and boost_count >= int(
            config["boosts_for_promotion"]
        )
        prior = await self.database.fetchone(
            "SELECT 1 FROM course_booster_rewards WHERE guild_id=? AND discord_id=? AND reward_type='PROMOTION'",
            (guild_id, discord_id),
        )
        if prior:
            promote = False
        return {
            "enabled": True,
            "boost_count": boost_count,
            "booster_role_id": config["booster_role_id"],
            "grant_role": grant_role,
            "promote": promote,
            "rank_increment": int(config["rank_increment"]),
            "max_rank_level": config["max_rank_level"],
        }

    configure_booster = save_booster_config
