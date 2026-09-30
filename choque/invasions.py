from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import aiosqlite

from .audit import AuditService
from .database import Database
from .errors import ConflictError, NotFoundError, ValidationError
from .time_utils import utc_now_ms

CHECKIN_OPEN_OFFSET_MS = 30 * 60 * 1000
CHECKIN_CLOSE_OFFSET_MS = 10 * 60 * 1000


@dataclass(frozen=True, slots=True)
class DefaultSquad:
    code: str
    name: str
    capacity: int | None
    frequency: int


@dataclass(frozen=True, slots=True)
class DefaultTemplate:
    code: str
    name: str
    squads: tuple[DefaultSquad, ...]


DEFAULT_TEMPLATES = (
    DefaultTemplate(
        code="JACARE",
        name="Jacaré",
        squads=(
            DefaultSquad("P1", "P1", 10, 60),
            DefaultSquad("P2", "P2", 10, 61),
            DefaultSquad("PARKOUR", "Parkour", 6, 62),
            DefaultSquad("TRONCO", "Tronco", 15, 63),
        ),
    ),
    DefaultTemplate(
        code="CDD",
        name="CDD",
        squads=(
            DefaultSquad("P1", "P1", 10, 60),
            DefaultSquad("P2", "P2", 12, 61),
            DefaultSquad("P3", "P3", 14, 62),
            # The product specification intentionally leaves this capacity configurable.
            DefaultSquad("CORINGAS", "Coringas", None, 63),
        ),
    ),
)


class InvasionService:
    """Transactional core for invasion templates, operations and candidacies."""

    def __init__(
        self,
        database: Database,
        audit: AuditService,
        *,
        clock: Callable[[], int] = utc_now_ms,
    ) -> None:
        self.database = database
        self.audit = audit
        self.clock = clock

    @staticmethod
    def normalize_code(value: str) -> str:
        code = value.strip().upper()
        if not code or len(code) > 40 or not code.replace("_", "").isalnum():
            raise ValidationError("Código de template inválido.")
        return code

    async def ensure_default_templates(self, guild_id: int, actor_id: int | None = None):
        now = self.clock()
        async with self.database.transaction() as connection:
            for template in DEFAULT_TEMPLATES:
                status = (
                    "ACTIVE"
                    if all(squad.capacity is not None for squad in template.squads)
                    else "DRAFT"
                )
                await connection.execute(
                    """
                    INSERT INTO invasion_templates(
                        guild_id, code, name, status, default_reserve_slots,
                        created_by, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, 2, ?, ?, ?)
                    ON CONFLICT(guild_id, code) DO NOTHING
                    """,
                    (guild_id, template.code, template.name, status, actor_id, now, now),
                )
                template_row = await (
                    await connection.execute(
                        "SELECT id FROM invasion_templates WHERE guild_id=? AND code=?",
                        (guild_id, template.code),
                    )
                ).fetchone()
                template_id = int(template_row["id"])
                for sort_order, squad in enumerate(template.squads):
                    await connection.execute(
                        """
                        INSERT INTO invasion_template_squads(
                            template_id, code, name, capacity, frequency,
                            reserve_slots, sort_order, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, 2, ?, ?, ?)
                        ON CONFLICT(template_id, code) DO NOTHING
                        """,
                        (
                            template_id,
                            squad.code,
                            squad.name,
                            squad.capacity,
                            squad.frequency,
                            sort_order,
                            now,
                            now,
                        ),
                    )
        return await self.list_templates(guild_id)

    async def list_templates(self, guild_id: int):
        return await self.database.fetchall(
            """
            SELECT t.*,
                   COUNT(s.id) AS squad_count,
                   SUM(CASE WHEN s.capacity IS NULL THEN 1 ELSE 0 END) AS pending_squads
            FROM invasion_templates t
            LEFT JOIN invasion_template_squads s ON s.template_id=t.id
            WHERE t.guild_id=?
            GROUP BY t.id
            ORDER BY t.name, t.id
            """,
            (guild_id,),
        )

    async def template_squads(self, guild_id: int, template_code: str):
        code = self.normalize_code(template_code)
        return await self.database.fetchall(
            """
            SELECT s.* FROM invasion_template_squads s
            JOIN invasion_templates t ON t.id=s.template_id
            WHERE t.guild_id=? AND t.code=?
            ORDER BY s.sort_order, s.id
            """,
            (guild_id, code),
        )

    async def configure_squad_capacity(
        self,
        guild_id: int,
        template_code: str,
        squad_code: str,
        capacity: int,
        actor_id: int,
        *,
        expected_version: int,
    ):
        if capacity <= 0:
            raise ValidationError("A capacidade deve ser maior que zero.")
        template_code = self.normalize_code(template_code)
        squad_code = self.normalize_code(squad_code)
        now = self.clock()
        correlation_id = f"invasion-template-capacity:{guild_id}:{uuid.uuid4()}"
        async with self.database.transaction() as connection:
            template = await (
                await connection.execute(
                    "SELECT * FROM invasion_templates WHERE guild_id=? AND code=?",
                    (guild_id, template_code),
                )
            ).fetchone()
            if template is None:
                raise NotFoundError("Template de invasão não encontrado.")
            if int(template["version"]) != expected_version:
                raise ConflictError("O template foi alterado por outra pessoa.")
            if str(template["status"]) == "ARCHIVED":
                raise ConflictError("Template arquivado não pode ser alterado.")
            squad = await (
                await connection.execute(
                    "SELECT * FROM invasion_template_squads WHERE template_id=? AND code=?",
                    (template["id"], squad_code),
                )
            ).fetchone()
            if squad is None:
                raise NotFoundError("Esquadrão do template não encontrado.")
            await connection.execute(
                """
                UPDATE invasion_template_squads
                SET capacity=?, updated_at=? WHERE id=?
                """,
                (capacity, now, squad["id"]),
            )
            pending = await (
                await connection.execute(
                    """
                    SELECT COUNT(*) AS total FROM invasion_template_squads
                    WHERE template_id=? AND capacity IS NULL
                    """,
                    (template["id"],),
                )
            ).fetchone()
            new_status = "ACTIVE" if int(pending["total"]) == 0 else "DRAFT"
            updated = await connection.execute(
                """
                UPDATE invasion_templates
                SET status=?, version=version+1, updated_at=?
                WHERE id=? AND version=?
                """,
                (new_status, now, template["id"], expected_version),
            )
            if updated.rowcount != 1:
                raise ConflictError("O template foi alterado por outra pessoa.")
            await self._record_event(
                connection,
                guild_id,
                "TEMPLATE_CAPACITY_CHANGED",
                actor_id=actor_id,
                before={
                    "template": template_code,
                    "squad": squad_code,
                    "capacity": squad["capacity"],
                },
                after={"capacity": capacity, "status": new_status},
                correlation_id=correlation_id,
            )
            await self.audit.record(
                guild_id,
                "invasion_template_capacity_changed",
                actor_id=actor_id,
                before={
                    "template": template_code,
                    "squad": squad_code,
                    "capacity": squad["capacity"],
                },
                after={"capacity": capacity, "status": new_status},
                connection=connection,
                correlation_id=correlation_id,
            )
        return await self.database.fetchone(
            "SELECT * FROM invasion_templates WHERE guild_id=? AND code=?",
            (guild_id, template_code),
        )

    async def create_invasion(
        self,
        guild_id: int,
        template_code: str,
        scheduled_at: int,
        timezone: str,
        actor_id: int,
        *,
        title: str | None = None,
        setup_deadline_at: int | None = None,
        registration_deadline_at: int | None = None,
    ):
        template_code = self.normalize_code(template_code)
        try:
            ZoneInfo(timezone)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValidationError("Fuso horário inválido.") from exc
        now = self.clock()
        if scheduled_at <= now:
            raise ValidationError("A invasão deve ser agendada no futuro.")
        for label, deadline in (
            ("setagem", setup_deadline_at),
            ("candidatura", registration_deadline_at),
        ):
            if deadline is not None and deadline >= scheduled_at:
                raise ValidationError(f"O prazo de {label} deve anteceder a invasão.")
        correlation_id = f"invasion-create:{guild_id}:{uuid.uuid4()}"
        async with self.database.transaction() as connection:
            template = await (
                await connection.execute(
                    "SELECT * FROM invasion_templates WHERE guild_id=? AND code=?",
                    (guild_id, template_code),
                )
            ).fetchone()
            if template is None:
                raise NotFoundError("Template de invasão não encontrado.")
            if str(template["status"]) != "ACTIVE":
                raise ValidationError("O template ainda possui configuração pendente.")
            squads = await (
                await connection.execute(
                    """
                    SELECT * FROM invasion_template_squads
                    WHERE template_id=? ORDER BY sort_order, id
                    """,
                    (template["id"],),
                )
            ).fetchall()
            if not squads or any(squad["capacity"] is None for squad in squads):
                raise ValidationError("O template ainda possui configuração pendente.")
            operation_title = (title or str(template["name"])).strip()
            if not operation_title or len(operation_title) > 120:
                raise ValidationError("Título da invasão inválido.")
            cursor = await connection.execute(
                """
                INSERT INTO invasions(
                    guild_id, template_id, template_version, title, scheduled_at,
                    timezone, setup_deadline_at, registration_deadline_at,
                    checkin_open_at, checkin_close_at, created_by, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    guild_id,
                    template["id"],
                    template["version"],
                    operation_title,
                    scheduled_at,
                    timezone,
                    setup_deadline_at,
                    registration_deadline_at,
                    scheduled_at - CHECKIN_OPEN_OFFSET_MS,
                    scheduled_at - CHECKIN_CLOSE_OFFSET_MS,
                    actor_id,
                    now,
                    now,
                ),
            )
            invasion_id = int(cursor.lastrowid)
            for squad in squads:
                await connection.execute(
                    """
                    INSERT INTO invasion_squads(
                        invasion_id, template_id, source_template_squad_id,
                        code, name, capacity,
                        frequency, reserve_slots, sort_order, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        invasion_id,
                        template["id"],
                        squad["id"],
                        squad["code"],
                        squad["name"],
                        squad["capacity"],
                        squad["frequency"],
                        squad["reserve_slots"],
                        squad["sort_order"],
                        now,
                    ),
                )
            after = {
                "id": invasion_id,
                "template": template_code,
                "template_version": template["version"],
                "scheduled_at": scheduled_at,
                "timezone": timezone,
            }
            await self._record_event(
                connection,
                guild_id,
                "INVASION_CREATED",
                invasion_id=invasion_id,
                actor_id=actor_id,
                after=after,
                correlation_id=correlation_id,
            )
            await self.audit.record(
                guild_id,
                "invasion_created",
                actor_id=actor_id,
                after=after,
                connection=connection,
                correlation_id=correlation_id,
            )
        return await self.get_invasion(guild_id, invasion_id)

    async def get_invasion(self, guild_id: int, invasion_id: int):
        row = await self.database.fetchone(
            "SELECT * FROM invasions WHERE guild_id=? AND id=?",
            (guild_id, invasion_id),
        )
        if row is None:
            raise NotFoundError("Invasão não encontrada.")
        return row

    async def invasion_squads(self, guild_id: int, invasion_id: int):
        return await self.database.fetchall(
            """
            SELECT s.* FROM invasion_squads s
            JOIN invasions i ON i.id=s.invasion_id AND i.guild_id=?
            WHERE s.invasion_id=? ORDER BY s.sort_order, s.id
            """,
            (guild_id, invasion_id),
        )

    async def open_registration(
        self,
        guild_id: int,
        invasion_id: int,
        actor_id: int,
        *,
        expected_version: int,
    ):
        now = self.clock()
        correlation_id = f"invasion-open:{guild_id}:{invasion_id}:{uuid.uuid4()}"
        async with self.database.transaction() as connection:
            invasion = await self._get_invasion_for_update(connection, guild_id, invasion_id)
            if str(invasion["status"]) != "DRAFT":
                raise ConflictError("A invasão não está em rascunho.")
            if int(invasion["version"]) != expected_version:
                raise ConflictError("A invasão foi alterada por outra pessoa.")
            updated = await connection.execute(
                """
                UPDATE invasions SET status='REGISTRATION_OPEN', version=version+1, updated_at=?
                WHERE guild_id=? AND id=? AND status='DRAFT' AND version=?
                """,
                (now, guild_id, invasion_id, expected_version),
            )
            if updated.rowcount != 1:
                raise ConflictError("A invasão foi alterada por outra pessoa.")
            await self._record_event(
                connection,
                guild_id,
                "REGISTRATION_OPENED",
                invasion_id=invasion_id,
                actor_id=actor_id,
                before={"status": "DRAFT", "version": expected_version},
                after={"status": "REGISTRATION_OPEN", "version": expected_version + 1},
                correlation_id=correlation_id,
            )
            await self.audit.record(
                guild_id,
                "invasion_registration_opened",
                actor_id=actor_id,
                before={"status": "DRAFT", "version": expected_version},
                after={"status": "REGISTRATION_OPEN", "version": expected_version + 1},
                connection=connection,
                correlation_id=correlation_id,
            )
        return await self.get_invasion(guild_id, invasion_id)

    async def register_interest(self, guild_id: int, invasion_id: int, discord_id: int):
        now = self.clock()
        correlation_id = f"invasion-interest:{guild_id}:{invasion_id}:{discord_id}:{uuid.uuid4()}"
        async with self.database.transaction() as connection:
            invasion = await self._get_open_invasion(connection, guild_id, invasion_id, now)
            self._assert_setup_open(invasion, now)
            member = await (
                await connection.execute(
                    """
                    SELECT id FROM members
                    WHERE guild_id=? AND discord_id=? AND status='ACTIVE'
                    """,
                    (guild_id, discord_id),
                )
            ).fetchone()
            if member is None:
                raise ValidationError("Somente membro ativo pode participar da invasão.")
            inserted = await connection.execute(
                """
                INSERT OR IGNORE INTO invasion_applications(
                    guild_id, invasion_id, member_id, discord_id, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (guild_id, invasion_id, member["id"], discord_id, now, now),
            )
            if inserted.rowcount != 1:
                raise ConflictError("Já existe uma solicitação para este membro nesta invasão.")
            application_id = int(inserted.lastrowid)
            after = {"status": "AWAITING_SETUP", "version": 1}
            await self._record_event(
                connection,
                guild_id,
                "INTEREST_REGISTERED",
                invasion_id=invasion_id,
                application_id=application_id,
                actor_id=discord_id,
                after=after,
                correlation_id=correlation_id,
            )
            await self.audit.record(
                guild_id,
                "invasion_interest_registered",
                actor_id=discord_id,
                target_id=discord_id,
                after=after,
                connection=connection,
                correlation_id=correlation_id,
            )
        return await self.get_application(guild_id, application_id)

    async def confirm_setup(
        self,
        guild_id: int,
        application_id: int,
        actor_id: int,
        *,
        expected_version: int,
    ):
        now = self.clock()
        correlation_id = f"invasion-setup:{guild_id}:{application_id}:{uuid.uuid4()}"
        async with self.database.transaction() as connection:
            application = await self._get_application_for_update(
                connection, guild_id, application_id
            )
            if str(application["status"]) != "AWAITING_SETUP":
                raise ConflictError("A solicitação não está aguardando setagem.")
            if int(application["version"]) != expected_version:
                raise ConflictError("A solicitação foi alterada por outra pessoa.")
            await self._assert_active_member(connection, application)
            invasion = await self._get_open_invasion(
                connection, guild_id, int(application["invasion_id"]), now
            )
            self._assert_setup_open(invasion, now)
            updated = await connection.execute(
                """
                UPDATE invasion_applications
                SET status='READY', setup_confirmed_at=?, setup_confirmed_by=?,
                    version=version+1, updated_at=?
                WHERE guild_id=? AND id=? AND status='AWAITING_SETUP' AND version=?
                """,
                (now, actor_id, now, guild_id, application_id, expected_version),
            )
            if updated.rowcount != 1:
                raise ConflictError("A solicitação foi alterada por outra pessoa.")
            before = {"status": "AWAITING_SETUP", "version": expected_version}
            after = {"status": "READY", "version": expected_version + 1}
            await self._record_event(
                connection,
                guild_id,
                "SETUP_CONFIRMED",
                invasion_id=int(application["invasion_id"]),
                application_id=application_id,
                actor_id=actor_id,
                before=before,
                after=after,
                correlation_id=correlation_id,
            )
            await self.audit.record(
                guild_id,
                "invasion_setup_confirmed",
                actor_id=actor_id,
                target_id=int(application["discord_id"]),
                before=before,
                after=after,
                connection=connection,
                correlation_id=correlation_id,
            )
        return await self.get_application(guild_id, application_id)

    async def submit_application(
        self,
        guild_id: int,
        application_id: int,
        discord_id: int,
        *,
        expected_version: int,
    ):
        now = self.clock()
        correlation_id = f"invasion-apply:{guild_id}:{application_id}:{uuid.uuid4()}"
        async with self.database.transaction() as connection:
            application = await self._get_application_for_update(
                connection, guild_id, application_id
            )
            if int(application["discord_id"]) != discord_id:
                raise NotFoundError("Solicitação de invasão não encontrada.")
            if str(application["status"]) != "READY":
                raise ConflictError("A setagem precisa ser confirmada antes da candidatura.")
            if int(application["version"]) != expected_version:
                raise ConflictError("A solicitação foi alterada por outra pessoa.")
            await self._assert_active_member(connection, application)
            await self._get_open_invasion(
                connection, guild_id, int(application["invasion_id"]), now
            )
            updated = await connection.execute(
                """
                UPDATE invasion_applications
                SET status='CANDIDATE', submitted_at=?, version=version+1, updated_at=?
                WHERE guild_id=? AND id=? AND discord_id=? AND status='READY' AND version=?
                """,
                (now, now, guild_id, application_id, discord_id, expected_version),
            )
            if updated.rowcount != 1:
                raise ConflictError("A solicitação foi alterada por outra pessoa.")
            before = {"status": "READY", "version": expected_version}
            after = {"status": "CANDIDATE", "version": expected_version + 1}
            await self._record_event(
                connection,
                guild_id,
                "APPLICATION_SUBMITTED",
                invasion_id=int(application["invasion_id"]),
                application_id=application_id,
                actor_id=discord_id,
                before=before,
                after=after,
                correlation_id=correlation_id,
            )
            await self.audit.record(
                guild_id,
                "invasion_application_submitted",
                actor_id=discord_id,
                target_id=discord_id,
                before=before,
                after=after,
                connection=connection,
                correlation_id=correlation_id,
            )
        return await self.get_application(guild_id, application_id)

    async def get_application(self, guild_id: int, application_id: int):
        row = await self.database.fetchone(
            "SELECT * FROM invasion_applications WHERE guild_id=? AND id=?",
            (guild_id, application_id),
        )
        if row is None:
            raise NotFoundError("Solicitação de invasão não encontrada.")
        return row

    @staticmethod
    async def _get_invasion_for_update(
        connection: aiosqlite.Connection, guild_id: int, invasion_id: int
    ):
        row = await (
            await connection.execute(
                "SELECT * FROM invasions WHERE guild_id=? AND id=?",
                (guild_id, invasion_id),
            )
        ).fetchone()
        if row is None:
            raise NotFoundError("Invasão não encontrada.")
        return row

    async def _get_open_invasion(
        self,
        connection: aiosqlite.Connection,
        guild_id: int,
        invasion_id: int,
        now: int,
    ):
        invasion = await self._get_invasion_for_update(connection, guild_id, invasion_id)
        if str(invasion["status"]) != "REGISTRATION_OPEN":
            raise ConflictError("As candidaturas desta invasão não estão abertas.")
        deadline = invasion["registration_deadline_at"]
        if deadline is not None and now >= int(deadline):
            raise ConflictError("O prazo de candidatura foi encerrado.")
        return invasion

    @staticmethod
    def _assert_setup_open(invasion: sqlite3.Row, now: int) -> None:
        deadline = invasion["setup_deadline_at"]
        if deadline is not None and now >= int(deadline):
            raise ConflictError("O prazo de setagem foi encerrado.")

    @staticmethod
    async def _get_application_for_update(
        connection: aiosqlite.Connection, guild_id: int, application_id: int
    ):
        row = await (
            await connection.execute(
                "SELECT * FROM invasion_applications WHERE guild_id=? AND id=?",
                (guild_id, application_id),
            )
        ).fetchone()
        if row is None:
            raise NotFoundError("Solicitação de invasão não encontrada.")
        return row

    @staticmethod
    async def _assert_active_member(
        connection: aiosqlite.Connection, application: sqlite3.Row
    ) -> None:
        member = await (
            await connection.execute(
                """
                SELECT 1 FROM members
                WHERE guild_id=? AND id=? AND discord_id=? AND status='ACTIVE'
                """,
                (
                    application["guild_id"],
                    application["member_id"],
                    application["discord_id"],
                ),
            )
        ).fetchone()
        if member is None:
            raise ValidationError("A identidade ativa do membro precisa ser validada novamente.")

    async def _record_event(
        self,
        connection: aiosqlite.Connection,
        guild_id: int,
        event_type: str,
        *,
        invasion_id: int | None = None,
        application_id: int | None = None,
        actor_id: int | None = None,
        before: object | None = None,
        after: object | None = None,
        reason: str | None = None,
        correlation_id: str,
    ) -> int:
        cursor = await connection.execute(
            """
            INSERT INTO invasion_events(
                guild_id, invasion_id, application_id, event_type, actor_id,
                before_json, after_json, reason, correlation_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                guild_id,
                invasion_id,
                application_id,
                event_type,
                actor_id,
                json.dumps(before, ensure_ascii=False) if before is not None else None,
                json.dumps(after, ensure_ascii=False) if after is not None else None,
                reason,
                correlation_id,
                self.clock(),
            ),
        )
        return int(cursor.lastrowid)
