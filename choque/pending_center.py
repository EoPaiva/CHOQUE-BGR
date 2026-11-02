"""Scoped, minimal administrative follow-up records."""

from __future__ import annotations

from choque.errors import ValidationError
from choque.time_utils import utc_now_ms

SOURCES = {
    "REGISTRATION_GATE": (
        "registration_gate_records",
        "status IN ('PENDING','REQUIRES_REVIEW')",
        "updated_at",
        "registration.review",
    ),
    "REGISTRATION_ACCESS": (
        "registration_access_findings",
        "status='OPEN'",
        "created_at",
        "registration.manage",
    ),
    "MEMBER_APPLICATION": (
        "member_applications",
        "status='PENDING'",
        "submitted_at",
        "recruitment.review",
    ),
    "SERVICE_TICKET": (
        "service_tickets",
        "status IN ('PENDING','IN_REVIEW') AND (ticket_type!='CANDIDACY' OR id NOT IN (SELECT legacy_ticket_id FROM recruitment_applications WHERE guild_id=s.guild_id AND legacy_ticket_id IS NOT NULL))",
        "submitted_at",
        "ticket.review",
    ),
    "RECRUITMENT_APPLICATION": (
        "recruitment_applications",
        "status IN ('SUBMITTED','UNDER_REVIEW','INTERVIEW_PENDING','INTERVIEW_SCHEDULED','INTERVIEW_COMPLETED','FINAL_REVIEW')",
        "submitted_at",
        "recruitment.read",
    ),
    "ADMIN_REQUEST": (
        "administrative_requests",
        "status='PENDING'",
        "submitted_at",
        "request.review",
    ),
    "ABSENCE": ("absence_requests", "status='PENDING'", "submitted_at", "absence.review"),
    "COURSE_APPLICATION": (
        "course_applications",
        "status='PENDING'",
        "submitted_at",
        "training.manage",
    ),
    "ACTIVITY_SWAP": (
        "activity_swap_requests",
        "status='WAITING_COMMAND'",
        "submitted_at",
        "swap.review",
    ),
    "SHIFT_REVIEW": (
        "shifts",
        "status='REVIEW_REQUIRED' OR validation_status='REVIEW_REQUIRED'",
        "started_at",
        "shift.review",
    ),
    "INTEGRITY": ("integrity_findings", "status='OPEN'", "detected_at", "integrity.view"),
    "OPERATIONAL_FLAG": (
        "operational_flags",
        "status='OPEN'",
        "created_at",
        "operations.flags.review",
    ),
    "PATROL_COMMANDER_FLAG": (
        "patrol_operational_flags",
        "status='OPEN'",
        "created_at",
        "patrol.manage",
    ),
}

LABELS = {
    "REGISTRATION_GATE": "Cadastro",
    "REGISTRATION_ACCESS": "Acesso de cadastro",
    "MEMBER_APPLICATION": "Candidatura legada",
    "SERVICE_TICKET": "Atendimento",
    "RECRUITMENT_APPLICATION": "Recrutamento",
    "ADMIN_REQUEST": "Solicitação administrativa",
    "ABSENCE": "Afastamento",
    "COURSE_APPLICATION": "Inscrição em curso",
    "ACTIVITY_SWAP": "Troca de atividade",
    "SHIFT_REVIEW": "Revisão de ponto",
    "INTEGRITY": "Integridade",
    "OPERATIONAL_FLAG": "Sinalização de ponto",
    "PATROL_COMMANDER_FLAG": "Sinalização de patrulha",
}
STATUS = {
    "PENDING": "Pendente",
    "REQUIRES_REVIEW": "Requer revisão",
    "OPEN": "Aberto",
    "IN_REVIEW": "Em análise",
    "SUBMITTED": "Enviada",
    "UNDER_REVIEW": "Em análise",
    "INTERVIEW_PENDING": "Entrevista pendente",
    "INTERVIEW_SCHEDULED": "Entrevista agendada",
    "INTERVIEW_COMPLETED": "Entrevista concluída",
    "FINAL_REVIEW": "Revisão final",
    "WAITING_COMMAND": "Aguarda comando",
    "REVIEW_REQUIRED": "Requer revisão",
    "CLOSED": "Encerrado, com revisão",
}


NAMES = {
    "REGISTRATION_GATE": "(COALESCE(s.mta_nick,'') || ' ' || COALESCE((SELECT u.discord_nick FROM members u WHERE u.guild_id=s.guild_id AND u.discord_id=s.discord_id LIMIT 1),''))",
    "MEMBER_APPLICATION": "(COALESCE(s.mta_nick,'') || ' ' || COALESCE((SELECT u.discord_nick FROM members u WHERE u.guild_id=s.guild_id AND u.discord_id=s.discord_id LIMIT 1),''))",
    "RECRUITMENT_APPLICATION": "s.candidate_nick",
    **{
        kind: "(SELECT TRIM(COALESCE(u.mta_nick,'') || ' ' || COALESCE(u.discord_nick,'')) FROM members u WHERE u.guild_id=s.guild_id AND u.discord_id=s.discord_id LIMIT 1)"
        for kind in (
            "SERVICE_TICKET",
            "ADMIN_REQUEST",
            "ABSENCE",
            "COURSE_APPLICATION",
            "INTEGRITY",
            "OPERATIONAL_FLAG",
            "REGISTRATION_ACCESS",
        )
    },
    "ACTIVITY_SWAP": "(SELECT TRIM(COALESCE(u.mta_nick,'') || ' ' || COALESCE(u.discord_nick,'')) FROM members u WHERE u.guild_id=s.guild_id AND u.id=s.requester_member_id LIMIT 1)",
    "SHIFT_REVIEW": "(SELECT TRIM(COALESCE(u.mta_nick,'') || ' ' || COALESCE(u.discord_nick,'')) FROM members u WHERE u.guild_id=s.guild_id AND u.id=s.member_id LIMIT 1)",
}
REASONS = {
    "ABSENCE": "s.reason",
    "ACTIVITY_SWAP": "s.reason",
    "OPERATIONAL_FLAG": "s.reason",
    "REGISTRATION_GATE": "s.conflict_code",
}
REFERENCE_MS = 7 * 24 * 3600 * 1000


def safe_timestamp(value):
    try:
        return int(value) if value is not None and int(value) > 0 else None
    except (ValueError, TypeError, OverflowError):
        return None


def enrich(entry, source):
    entry["type"] = source
    created = safe_timestamp(entry["created"])
    if source == "RECRUITMENT_APPLICATION" and entry["version"] == 0 and created:
        entry["deadline_at"] = created + REFERENCE_MS
    entry["deadline_reference"] = bool(
        source == "RECRUITMENT_APPLICATION"
        and created
        and entry["deadline_at"] == created + REFERENCE_MS
    )
    return entry


class PendingCenter:
    def __init__(self, database, audit, clock=utc_now_ms):
        self.database, self.audit, self.clock = database, audit, clock

    async def list_items(
        self, guild_id, allowed, *, source=None, overdue=False, owner=None, search="", page=0
    ):
        allowed = set(allowed) & SOURCES.keys()
        if source and source not in allowed:
            raise ValidationError("Fonte não permitida.")
        rows = []
        for kind in sorted(allowed):
            if source and kind != source:
                continue
            table, where, timestamp, _ = SOURCES[kind]
            native = {
                "SERVICE_TICKET": "s.claimed_by",
                "RECRUITMENT_APPLICATION": "s.assigned_to",
            }.get(kind, "NULL")
            name, reason = NAMES.get(kind, "NULL"), REASONS.get(kind, "NULL")
            result = await self.database.fetchall(
                f"""SELECT s.id, s.status, s.{timestamp} AS created, {name} AS display_name, {reason} AS wait_reason,
                CASE WHEN m.version IS NULL THEN {native} ELSE m.owner_id END AS owner_id, m.deadline_at, m.note, COALESCE(m.version,0) AS version
                FROM {table} s LEFT JOIN pending_center_followup m
                ON m.guild_id=s.guild_id AND m.source_type=? AND m.source_id=s.id
                WHERE s.guild_id=? AND ({where})""",
                (kind, guild_id),
            )
            for item in result:
                entry = enrich(dict(item), kind)
                if owner == "unassigned" and entry["owner_id"] is not None:
                    continue
                if owner is not None and owner != "unassigned" and entry["owner_id"] != owner:
                    continue
                if overdue and (
                    entry["deadline_at"] is None or entry["deadline_at"] >= self.clock()
                ):
                    continue
                if (
                    search.casefold()
                    not in f"{kind} {LABELS[kind]} {entry['id']} {entry['status']} {STATUS.get(entry['status'], '')} {entry['display_name'] or ''}".casefold()
                ):
                    continue
                rows.append(entry)
        now = self.clock()
        rows.sort(
            key=lambda r: (
                not (r["deadline_at"] is not None and r["deadline_at"] < now),
                safe_timestamp(r["created"]) or 0,
                r["type"],
                r["id"],
            )
        )
        page = max(0, page)
        return rows[page * 10 : page * 10 + 10], len(rows)

    async def get_item(self, guild_id, source, source_id):
        if source not in SOURCES or not isinstance(source_id, int) or source_id <= 0:
            raise ValidationError("Item inválido.")
        table, where, timestamp, _ = SOURCES[source]
        native = {"SERVICE_TICKET": "s.claimed_by", "RECRUITMENT_APPLICATION": "s.assigned_to"}.get(
            source, "NULL"
        )
        name, reason = NAMES.get(source, "NULL"), REASONS.get(source, "NULL")
        row = await self.database.fetchone(
            f"""SELECT s.id, s.status, s.{timestamp} AS created, {name} AS display_name, {reason} AS wait_reason,
            CASE WHEN m.version IS NULL THEN {native} ELSE m.owner_id END AS owner_id, m.deadline_at, m.note, COALESCE(m.version,0) AS version
            FROM {table} s LEFT JOIN pending_center_followup m
            ON m.guild_id=s.guild_id AND m.source_type=? AND m.source_id=s.id
            WHERE s.guild_id=? AND s.id=? AND ({where})""",
            (source, guild_id, source_id),
        )
        if not row:
            return None
        return enrich(dict(row), source)

    async def update(
        self,
        guild_id,
        source,
        source_id,
        expected_version,
        actor_id,
        *,
        owner_id,
        deadline_at,
        note,
    ):
        if source not in SOURCES or not isinstance(source_id, int) or source_id <= 0:
            raise ValidationError("Item inválido.")
        if note is not None and len(note) > 500:
            raise ValidationError("Nota deve ter até 500 caracteres.")
        table, where, _, _ = SOURCES[source]
        now = self.clock()
        async with self.database.transaction() as conn:
            async with conn.execute(
                f"SELECT s.id FROM {table} s WHERE s.guild_id=? AND s.id=? AND ({where})",
                (guild_id, source_id),
            ) as cur:
                if not await cur.fetchone():
                    raise ValidationError("Item não está mais pendente.")
            async with conn.execute(
                "SELECT owner_id, deadline_at, note, version FROM pending_center_followup WHERE guild_id=? AND source_type=? AND source_id=?",
                (guild_id, source, source_id),
            ) as cur:
                previous = await cur.fetchone()
            version = int(previous["version"]) if previous else 0
            if version != expected_version:
                raise ValidationError("Acompanhamento foi alterado. Atualize e tente novamente.")
            if previous:
                result = await conn.execute(
                    "UPDATE pending_center_followup SET owner_id=?, deadline_at=?, note=?, version=version+1, updated_at=?, updated_by=? WHERE guild_id=? AND source_type=? AND source_id=? AND version=?",
                    (
                        owner_id,
                        deadline_at,
                        note,
                        now,
                        actor_id,
                        guild_id,
                        source,
                        source_id,
                        version,
                    ),
                )
                if result.rowcount != 1:
                    raise ValidationError("Acompanhamento foi alterado.")
            else:
                await conn.execute(
                    "INSERT INTO pending_center_followup VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (
                        guild_id,
                        source,
                        source_id,
                        owner_id,
                        deadline_at,
                        note,
                        1,
                        now,
                        now,
                        actor_id,
                    ),
                )
            await self.audit.record(
                guild_id,
                "PENDING_FOLLOWUP_UPDATED",
                actor_id=actor_id,
                target_id=source_id,
                before=dict(previous) if previous else None,
                after={
                    "source": source,
                    "owner_id": owner_id,
                    "deadline_at": deadline_at,
                    "note": note,
                    "version": version + 1,
                },
                connection=conn,
                deliver_immediately=False,
            )
