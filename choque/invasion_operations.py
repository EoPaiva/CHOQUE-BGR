"""Operational invasion domain. Discord permissions are enforced by the adapter."""

from __future__ import annotations

import hashlib
import ipaddress
import json
import unicodedata
import uuid
from urllib.parse import urlsplit

from .errors import ConflictError, NotFoundError, ValidationError
from .invasions import InvasionService


def template_name_key(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def evidence_url(value: str) -> str:
    value = value.strip()
    try:
        parsed = urlsplit(value)
        host = parsed.hostname or ""
        if parsed.scheme != "https" or not host or parsed.username or parsed.password:
            raise ValueError
        if len(value) > 2048 or parsed.port not in {None, 443}:
            raise ValueError
        if "." not in host or host.endswith((".local", ".internal", ".localhost")):
            raise ValueError
        try:
            if not ipaddress.ip_address(host).is_global:
                raise ValueError
        except ValueError:
            # Numeric IPs must pass is_global; hostnames are metadata, never fetched.
            if host.replace(".", "").isdigit() or ":" in host:
                raise ValueError from None
        if any(ord(c) < 32 for c in value):
            raise ValueError
    except ValueError as exc:
        raise ValidationError("Informe um link HTTPS público, sem credenciais.") from exc
    return value


class InvasionOperations(InvasionService):
    async def schedule_operation(
        self, guild_id, template_code, scheduled_at, timezone, actor_id, *, title=None
    ):
        """Snapshot the template and open its registrations atomically."""
        async with self.database.transaction() as conn:
            invasion = await self.create_invasion(
                guild_id, template_code, scheduled_at, timezone, actor_id, title=title
            )
            opened = await self.open_registration(
                guild_id, invasion["id"], actor_id, expected_version=invasion["version"]
            )
            await self._event(
                conn,
                guild_id,
                invasion["id"],
                actor_id,
                "INVASION_QUICK_SCHEDULED",
                after={"status": opened["status"]},
                reason="Operação agendada com participação automática em vagas titulares.",
            )
            return opened

    @staticmethod
    async def _is_quick_operation(conn, guild_id, invasion_id):
        return (
            await (
                await conn.execute(
                    "SELECT 1 FROM invasion_events WHERE guild_id=? AND invasion_id=? "
                    "AND event_type='INVASION_QUICK_SCHEDULED' LIMIT 1",
                    (guild_id, invasion_id),
                )
            ).fetchone()
            is not None
        )

    @staticmethod
    async def _assert_quick_scale_ready(conn, guild_id, invasion_id):
        scale = await (
            await conn.execute(
                "SELECT COUNT(*) AS total,COALESCE(SUM(CASE WHEN m.id IS NULL OR p.id IS NULL "
                "THEN 1 ELSE 0 END),0) AS invalid FROM invasion_assignments a "
                "LEFT JOIN members m ON m.guild_id=a.guild_id AND m.id=a.member_id "
                "AND m.discord_id=a.discord_id AND m.status='ACTIVE' "
                "LEFT JOIN invasion_applications p ON p.guild_id=a.guild_id AND p.invasion_id=a.invasion_id "
                "AND p.id=a.application_id AND p.member_id=a.member_id AND p.discord_id=a.discord_id "
                "AND p.status='CONFIRMED' "
                "WHERE a.guild_id=? AND a.invasion_id=? AND a.status='ACTIVE'",
                (guild_id, invasion_id),
            )
        ).fetchone()
        if not scale["total"]:
            raise ConflictError("Ao menos um participante deve entrar antes de iniciar a operação.")
        if scale["invalid"]:
            raise ValidationError(
                "A escala contém identidades inativas ou inscrições desvinculadas."
            )

    async def start_scheduled_operation(
        self, guild_id: int, invasion_id: int, actor_id: int, *, expected_version: int
    ):
        """Close registration and start a quick operation in one transaction."""
        async with self.database.transaction() as conn:
            invasion = await self._get_invasion_for_update(conn, guild_id, invasion_id)
            if not await self._is_quick_operation(conn, guild_id, invasion_id):
                raise ConflictError("Esta operação utiliza o fluxo anterior de preparação.")
            if invasion["version"] != expected_version or invasion["status"] not in {
                "REGISTRATION_OPEN",
                "REGISTRATION_CLOSED",
            }:
                raise ConflictError("A operação foi alterada ou não aceita esta ação.")
            if invasion["status"] == "REGISTRATION_OPEN":
                invasion = await self.change_state(
                    guild_id,
                    invasion_id,
                    actor_id,
                    status="REGISTRATION_CLOSED",
                    expected_version=expected_version,
                )
            return await self.change_state(
                guild_id,
                invasion_id,
                actor_id,
                status="ACTIVE",
                expected_version=invasion["version"],
            )

    async def _available_member_squad(self, conn, guild_id, invasion_id, member_id):
        squads = await self.invasion_squads(guild_id, invasion_id)
        rows = await (
            await conn.execute(
                "SELECT squad_id,COUNT(*) AS total FROM invasion_assignments "
                "WHERE guild_id=? AND invasion_id=? AND status='ACTIVE' "
                "AND assignment_type IN ('MEMBER','LEADERSHIP') GROUP BY squad_id",
                (guild_id, invasion_id),
            )
        ).fetchall()
        counts = {row["squad_id"]: row["total"] for row in rows}
        preferences = await (
            await conn.execute(
                "SELECT preferences_json FROM invasion_preferences "
                "WHERE guild_id=? AND member_id=?",
                (guild_id, member_id),
            )
        ).fetchone()
        preferred = json.loads(preferences["preferences_json"]) if preferences else []
        choices = sorted(
            squads,
            key=lambda squad: (
                squad["code"] not in preferred,
                counts.get(squad["id"], 0),
                squad["sort_order"],
                squad["code"],
            ),
        )
        return next(
            (squad for squad in choices if counts.get(squad["id"], 0) < int(squad["capacity"])),
            None,
        )

    async def _archive_join_setup(self, conn, guild_id, invasion_id, application_id, now):
        # Participation does not claim that a legacy setup request was regularized.
        await conn.execute(
            "UPDATE invasion_org_setup_requests SET status='ARCHIVED' "
            "WHERE guild_id=? AND invasion_id=? AND application_id=? AND status='PENDING'",
            (guild_id, invasion_id, application_id),
        )
        await conn.execute(
            "UPDATE invasion_notification_jobs SET status='CANCELLED',updated_at=? "
            "WHERE guild_id=? AND invasion_id=? AND application_id=? AND status='PENDING' "
            "AND dedupe_key LIKE 'setup:%'",
            (now, guild_id, invasion_id, application_id),
        )

    async def join_operation(self, guild_id: int, invasion_id: int, discord_id: int):
        """Join a free regular place, with no setup declaration or human approval."""
        async with self.database.transaction() as conn:
            now = self.clock()
            await self._get_open_invasion(conn, guild_id, invasion_id, now)
            member = await (
                await conn.execute(
                    "SELECT id FROM members WHERE guild_id=? AND discord_id=? AND status='ACTIVE'",
                    (guild_id, discord_id),
                )
            ).fetchone()
            if member is None:
                raise ValidationError("Somente membro ativo pode participar da invasão.")
            applications = await (
                await conn.execute(
                    "SELECT * FROM invasion_applications WHERE guild_id=? AND invasion_id=? "
                    "AND (member_id=? OR discord_id=?)",
                    (guild_id, invasion_id, member["id"], discord_id),
                )
            ).fetchall()
            if len(applications) > 1:
                raise ValidationError("A identidade da inscrição precisa ser validada novamente.")
            application = applications[0] if applications else None
            if application is not None:
                if (
                    application["member_id"] != member["id"]
                    or application["discord_id"] != discord_id
                ):
                    raise ValidationError(
                        "A identidade da inscrição precisa ser validada novamente."
                    )
                await self._assert_active_member(conn, application)
                if application["status"] in {"REJECTED", "WITHDRAWN"}:
                    raise ConflictError(
                        "A inscrição foi rejeitada ou retirada; procure a administração."
                    )
            assignments = await (
                await conn.execute(
                    "SELECT a.*,s.code AS squad_code FROM invasion_assignments a "
                    "LEFT JOIN invasion_squads s ON s.id=a.squad_id "
                    "WHERE a.guild_id=? AND a.invasion_id=? AND a.status='ACTIVE' "
                    "AND (a.member_id=? OR a.discord_id=?)",
                    (guild_id, invasion_id, member["id"], discord_id),
                )
            ).fetchall()
            if assignments:
                assignment = assignments[0]
                if (
                    len(assignments) != 1
                    or application is None
                    or application["status"] != "CONFIRMED"
                    or assignment["application_id"] != application["id"]
                    or assignment["member_id"] != member["id"]
                    or assignment["discord_id"] != discord_id
                ):
                    raise ValidationError("A identidade da escala precisa ser validada novamente.")
                await self._archive_join_setup(conn, guild_id, invasion_id, application["id"], now)
                return {
                    "application": application,
                    "assignment": assignment,
                    "placement": "ALREADY_ASSIGNED",
                    "squad_code": assignment["squad_code"],
                }
            squad = await self._available_member_squad(conn, guild_id, invasion_id, member["id"])
            if squad is None:
                return {
                    "application": application,
                    "assignment": None,
                    "placement": "FULL",
                    "squad_code": None,
                }
            before = dict(application) if application is not None else None
            rule = "Participação automática do membro ativo em vaga titular disponível."
            if application is None:
                cursor = await conn.execute(
                    "INSERT INTO invasion_applications(guild_id,invasion_id,member_id,discord_id,"
                    "status,submitted_at,decision_reason,created_at,updated_at) "
                    "VALUES (?,?,?,?,'CONFIRMED',?,?,?,?)",
                    (guild_id, invasion_id, member["id"], discord_id, now, rule, now, now),
                )
                application_id = int(cursor.lastrowid)
            else:
                application_id = application["id"]
                if application["status"] != "CONFIRMED":
                    updated = await conn.execute(
                        "UPDATE invasion_applications SET status='CONFIRMED',submitted_at=COALESCE(submitted_at,?),"
                        "decided_at=NULL,decided_by=NULL,decision_reason=?,version=version+1,updated_at=? "
                        "WHERE guild_id=? AND id=? AND member_id=? AND discord_id=? AND status=? AND version=?",
                        (
                            now,
                            rule,
                            now,
                            guild_id,
                            application_id,
                            member["id"],
                            discord_id,
                            application["status"],
                            application["version"],
                        ),
                    )
                    if updated.rowcount != 1:
                        raise ConflictError("A inscrição foi alterada por outra pessoa.")
            assignment = await self.assign_candidate(
                guild_id,
                invasion_id,
                application_id,
                discord_id,
                assignment_type="MEMBER",
                squad_code=squad["code"],
            )
            await self._archive_join_setup(conn, guild_id, invasion_id, application_id, now)
            application = await self.get_application(guild_id, application_id)
            correlation = f"invasion-join:{guild_id}:{application_id}:{uuid.uuid4()}"
            after = {
                "application_id": application_id,
                "assignment_id": assignment["id"],
                "status": "CONFIRMED",
                "squad_code": squad["code"],
                "rule": "ACTIVE_MEMBER_FREE_PLACE",
            }
            await self._record_event(
                conn,
                guild_id,
                "PARTICIPATION_JOINED",
                invasion_id=invasion_id,
                application_id=application_id,
                actor_id=discord_id,
                before=before,
                after=after,
                reason=rule,
                correlation_id=correlation,
            )
            await self.audit.record(
                guild_id,
                "invasion_participation_joined",
                actor_id=discord_id,
                target_id=discord_id,
                before=before,
                after=after,
                reason=rule,
                connection=conn,
                correlation_id=correlation,
            )
            return {
                "application": application,
                "assignment": assignment,
                "placement": "ASSIGNED",
                "squad_code": squad["code"],
            }

    async def list_invasions(self, guild_id: int):
        return await self.database.fetchall(
            "SELECT * FROM invasions WHERE guild_id=? ORDER BY scheduled_at DESC,id DESC",
            (guild_id,),
        )

    async def list_applications(self, guild_id: int, invasion_id: int):
        await self.get_invasion(guild_id, invasion_id)
        return await self.database.fetchall(
            "SELECT a.*,m.mta_nick FROM invasion_applications a JOIN members m ON m.id=a.member_id "
            "WHERE a.guild_id=? AND a.invasion_id=? ORDER BY a.id",
            (guild_id, invasion_id),
        )

    async def decide_and_assign_application(
        self,
        guild_id: int,
        application_id: int,
        actor_id: int,
        *,
        approved: bool,
        expected_version: int,
        reason: str | None = None,
    ):
        """Review and place a candidate using one serialized write transaction."""
        async with self.database.transaction() as conn:
            application = await self.decide_application(
                guild_id,
                application_id,
                actor_id,
                approved=approved,
                expected_version=expected_version,
                reason=reason or "",
            )
            result = {
                "application": application,
                "assignment": None,
                "placement": "REJECTED" if not approved else "FULL",
                "squad_code": None,
            }
            if not approved:
                return result

            invasion_id = int(application["invasion_id"])
            squad = await self._available_member_squad(
                conn, guild_id, invasion_id, application["member_id"]
            )
            if squad is not None:
                result["assignment"] = await self.assign_candidate(
                    guild_id,
                    invasion_id,
                    application_id,
                    actor_id,
                    assignment_type="MEMBER",
                    squad_code=squad["code"],
                )
                result["placement"] = "ASSIGNED"
                result["squad_code"] = squad["code"]
            return result

    async def list_assignments(self, guild_id: int, invasion_id: int):
        await self.get_invasion(guild_id, invasion_id)
        return await self.database.fetchall(
            """SELECT a.*,m.mta_nick,s.code AS squad_code,s.name AS squad_name,s.frequency,p.code AS position_code,
                      p.name AS position_name,t.status AS attendance
               FROM invasion_assignments a JOIN members m ON m.id=a.member_id
               LEFT JOIN invasion_squads s ON s.id=a.squad_id
               LEFT JOIN invasion_positions p ON p.id=a.position_id
               LEFT JOIN invasion_attendance t ON t.guild_id=a.guild_id
                   AND t.invasion_id=a.invasion_id AND t.member_id=a.member_id
               WHERE a.guild_id=? AND a.invasion_id=? AND a.status='ACTIVE' ORDER BY a.id""",
            (guild_id, invasion_id),
        )

    async def _event(self, conn, guild, inv, actor, event, before=None, after=None, reason=None):
        correlation = f"invasion:{inv}:{event}:{uuid.uuid4()}"
        await self._record_event(
            conn,
            guild,
            event,
            invasion_id=inv,
            actor_id=actor,
            before=before,
            after=after,
            reason=reason,
            correlation_id=correlation,
        )
        await self.audit.record(
            guild,
            event,
            actor_id=actor,
            before=before,
            after=after,
            reason=reason,
            connection=conn,
            correlation_id=correlation,
        )

    async def _own_assignment(self, conn, guild, inv, discord_id):
        operation = await self._get_invasion_for_update(conn, guild, inv)
        if operation["status"] not in {"REGISTRATION_OPEN", "REGISTRATION_CLOSED", "ACTIVE"}:
            raise ConflictError("A operação não aceita novos registros.")
        row = await (
            await conn.execute(
                "SELECT * FROM invasion_assignments WHERE guild_id=? AND invasion_id=? "
                "AND discord_id=? AND status='ACTIVE'",
                (guild, inv, discord_id),
            )
        ).fetchone()
        if row is None:
            raise NotFoundError("Você não possui posição ativa nesta operação.")
        await self._assert_active_member(conn, row)
        return operation, row

    async def set_preferences(self, guild_id, discord_id, *, squads, experience=""):
        codes = [self.normalize_code(x) for x in squads]
        if len(codes) > 10 or len(experience) > 1000:
            raise ValidationError("Preferências excedem o limite.")
        async with self.database.transaction() as conn:
            row = await (
                await conn.execute(
                    "SELECT * FROM members WHERE guild_id=? AND discord_id=? AND status='ACTIVE'",
                    (guild_id, discord_id),
                )
            ).fetchone()
            if row is None:
                raise ValidationError("Cadastro ativo obrigatório.")
            await conn.execute(
                """INSERT INTO invasion_preferences VALUES (?,?,?,?,?,?)
                   ON CONFLICT(guild_id,member_id) DO UPDATE SET preferences_json=excluded.preferences_json,
                       experience=excluded.experience,updated_at=excluded.updated_at""",
                (
                    guild_id,
                    row["id"],
                    discord_id,
                    json.dumps(codes),
                    experience.strip(),
                    self.clock(),
                ),
            )
            await self.audit.record(
                guild_id,
                "invasion_preferences",
                actor_id=discord_id,
                after={"squads": codes, "experience": experience},
                connection=conn,
            )

    async def check_in(self, guild_id, invasion_id, discord_id, *, actor_id=None, reason=None):
        async with self.database.transaction() as conn:
            inv, row = await self._own_assignment(conn, guild_id, invasion_id, discord_id)
            now = self.clock()
            if actor_id is None and not (inv["checkin_open_at"] <= now < inv["checkin_close_at"]):
                raise ConflictError("O check-in abre 30 minutos antes e fecha 10 minutos antes.")
            if actor_id is not None and not (reason or "").strip():
                raise ValidationError("Confirmação manual exige motivo.")
            await conn.execute(
                """INSERT INTO invasion_attendance VALUES (?,?,?,?,'PRESENT',?,?,?,?)
                   ON CONFLICT(guild_id,invasion_id,member_id) DO UPDATE SET status='PRESENT',
                       checked_at=excluded.checked_at,updated_at=excluded.updated_at,
                       actor_id=excluded.actor_id,reason=excluded.reason""",
                (
                    guild_id,
                    invasion_id,
                    row["member_id"],
                    discord_id,
                    now,
                    now,
                    actor_id or discord_id,
                    reason,
                ),
            )
            await self._event(
                conn,
                guild_id,
                invasion_id,
                actor_id or discord_id,
                "invasion_checkin",
                after={"member_id": row["member_id"]},
                reason=reason,
            )

    async def close_checkin(self, guild_id, invasion_id, actor_id=0):
        async with self.database.transaction() as conn:
            inv = await self._get_invasion_for_update(conn, guild_id, invasion_id)
            if inv["status"] in {"COMPLETED", "CANCELLED", "DRAFT"} or inv["checkin_closed_at"]:
                return
            if self.clock() < inv["checkin_close_at"]:
                raise ConflictError("A janela de presença ainda está aberta.")
            await conn.execute(
                """INSERT OR IGNORE INTO invasion_attendance
                   SELECT guild_id,invasion_id,member_id,discord_id,'ABSENT',NULL,?,?,NULL
                   FROM invasion_assignments WHERE guild_id=? AND invasion_id=? AND status='ACTIVE'""",
                (self.clock(), actor_id, guild_id, invasion_id),
            )
            await conn.execute(
                "UPDATE invasions SET checkin_closed_at=? WHERE guild_id=? AND id=?",
                (self.clock(), guild_id, invasion_id),
            )
            await self._event(conn, guild_id, invasion_id, actor_id, "invasion_checkin_closed")

    async def absence_summary(self, guild_id, invasion_id):
        rows = await self.list_assignments(guild_id, invasion_id)
        return {
            "absent": [
                dict(x)
                for x in rows
                if x["attendance"] != "PRESENT" and x["assignment_type"] != "RESERVE"
            ],
            "reserves": [
                dict(x)
                for x in rows
                if x["attendance"] == "PRESENT" and x["assignment_type"] == "RESERVE"
            ],
        }

    async def substitute(
        self,
        guild_id,
        assignment_id,
        replacement_application_id,
        actor_id,
        *,
        expected_version,
        reason,
        actor_squad_id=None,
    ):
        # Promote existing reserve/vice and replace in one cross-process write transaction.
        async with self.database.transaction() as conn:
            current = await self._get_assignment_for_update(conn, guild_id, assignment_id)
            if actor_squad_id is not None and current["squad_id"] != actor_squad_id:
                raise ValidationError("A substituição está fora do seu esquadrão.")
            replacement = await self._get_application_for_update(
                conn, guild_id, replacement_application_id
            )
            occupied = await (
                await conn.execute(
                    "SELECT * FROM invasion_assignments WHERE guild_id=? AND invasion_id=? "
                    "AND application_id=? AND status='ACTIVE'",
                    (guild_id, current["invasion_id"], replacement_application_id),
                )
            ).fetchone()
            if occupied:
                if occupied["id"] == assignment_id or occupied["squad_id"] != current["squad_id"]:
                    raise ConflictError("O substituto não é uma reserva/liderança compatível.")
                if occupied["assignment_type"] not in {"RESERVE", "LEADERSHIP"}:
                    raise ConflictError("A posição do substituto é incompatível.")
                await self._assert_active_member(conn, replacement)
                await conn.execute(
                    "UPDATE invasion_assignments SET status='REMOVED',version=version+1,"
                    "ended_at=?,ended_by=?,end_reason=? WHERE id=? AND status='ACTIVE'",
                    (self.clock(), actor_id, reason, occupied["id"]),
                )
                await self._record_assignment_event(
                    conn,
                    guild_id,
                    current["invasion_id"],
                    occupied["id"],
                    "REMOVED",
                    actor_id,
                    before=dict(occupied),
                    reason=reason,
                    correlation_id=f"invasion-promotion:{occupied['id']}:{self.clock()}",
                )
            elif actor_squad_id is not None:
                raise ValidationError("O líder só pode promover reserva de seu esquadrão.")
            return await self.replace_assignment(
                guild_id,
                assignment_id,
                replacement_application_id,
                actor_id,
                expected_version=expected_version,
                reason=reason,
            )

    async def member_departed(self, guild_id, discord_id):
        async with self.database.transaction() as conn:
            rows = await (
                await conn.execute(
                    "SELECT a.* FROM invasion_applications a JOIN invasions i ON i.id=a.invasion_id "
                    "WHERE a.guild_id=? AND a.discord_id=? AND i.status NOT IN ('COMPLETED','CANCELLED') "
                    "AND a.status NOT IN ('WITHDRAWN','REJECTED')",
                    (guild_id, discord_id),
                )
            ).fetchall()
            for app in rows:
                assignments = await (
                    await conn.execute(
                        "SELECT * FROM invasion_assignments WHERE "
                        "guild_id=? AND application_id=? AND status='ACTIVE'",
                        (guild_id, app["id"]),
                    )
                ).fetchall()
                for row in assignments:
                    await conn.execute(
                        "UPDATE invasion_assignments SET status='REMOVED',version=version+1,"
                        "ended_at=?,ended_by=0,end_reason='Saída do Discord' WHERE id=?",
                        (self.clock(), row["id"]),
                    )
                    await self._record_assignment_event(
                        conn,
                        guild_id,
                        app["invasion_id"],
                        row["id"],
                        "REMOVED",
                        0,
                        before=dict(row),
                        reason="Saída do Discord",
                        correlation_id=f"invasion-departure:{row['id']}",
                    )
                await conn.execute(
                    "UPDATE invasion_applications SET status='WITHDRAWN',version=version+1,"
                    "updated_at=? WHERE id=?",
                    (self.clock(), app["id"]),
                )
                await self._event(
                    conn,
                    guild_id,
                    app["invasion_id"],
                    0,
                    "invasion_member_departed",
                    after={"discord_id": discord_id, "application_id": app["id"]},
                )

    async def record_media(self, guild_id, invasion_id, discord_id, url, *, kind="LINK", note=""):
        url = evidence_url(url)
        if kind not in {"IMAGE", "VIDEO", "CLIP", "EVIDENCE", "LINK"} or len(note) > 1000:
            raise ValidationError("Tipo ou descrição de mídia inválidos.")
        async with self.database.transaction() as conn:
            _, row = await self._own_assignment(conn, guild_id, invasion_id, discord_id)
            cursor = await conn.execute(
                "INSERT INTO invasion_media(guild_id,invasion_id,assignment_id,url,"
                "kind,note,created_by,created_at) VALUES (?,?,?,?,?,?,?,?)",
                (guild_id, invasion_id, row["id"], url, kind, note, discord_id, self.clock()),
            )
            await self._event(
                conn,
                guild_id,
                invasion_id,
                discord_id,
                "invasion_media",
                after={"media_id": cursor.lastrowid},
            )
            return int(cursor.lastrowid)

    async def record_result(
        self, guild_id, invasion_id, discord_id, *, description, media_id=None, quantity=None
    ):
        if not description.strip() or len(description) > 2000:
            raise ValidationError("Descreva a ocorrência em até 2000 caracteres.")
        if quantity is not None and (not media_id or not 1 <= quantity <= 1000):
            raise ValidationError("Kills exigem evidência e quantidade entre 1 e 1000.")
        async with self.database.transaction() as conn:
            inv, row = await self._own_assignment(conn, guild_id, invasion_id, discord_id)
            if inv["status"] != "ACTIVE":
                raise ConflictError("Registros de resultado exigem operação em andamento.")
            if media_id:
                media = await (
                    await conn.execute(
                        "SELECT * FROM invasion_media WHERE guild_id=? AND invasion_id=? "
                        "AND id=? AND created_by=?",
                        (guild_id, invasion_id, media_id, discord_id),
                    )
                ).fetchone()
                if media is None:
                    raise NotFoundError("Evidência não pertence a você nesta operação.")
            table = "invasion_kills" if quantity is not None else "invasion_occurrences"
            columns = "quantity,note" if quantity is not None else "description"
            values = (quantity, description) if quantity is not None else (description,)
            cursor = await conn.execute(
                f"INSERT INTO {table}(guild_id,invasion_id,assignment_id,media_id,"
                f"{columns},created_by,created_at) VALUES ({','.join('?' for _ in range(6 + len(values)))})",
                (guild_id, invasion_id, row["id"], media_id, *values, discord_id, self.clock()),
            )
            await self._event(
                conn,
                guild_id,
                invasion_id,
                discord_id,
                "invasion_result_submitted",
                after={"kind": table, "id": cursor.lastrowid},
            )
            return int(cursor.lastrowid)

    async def decide_result(
        self,
        guild_id,
        result_id,
        actor_id,
        *,
        kind,
        approved,
        expected_version,
        reason,
        actor_squad_id=None,
    ):
        if kind not in {"kills", "occurrences"} or not reason.strip():
            raise ValidationError("Tipo e motivo obrigatórios.")
        table = "invasion_" + kind
        async with self.database.transaction() as conn:
            row = await (
                await conn.execute(
                    f"SELECT r.*,a.squad_id FROM {table} r JOIN invasion_assignments a "
                    "ON a.id=r.assignment_id WHERE r.guild_id=? AND r.id=?",
                    (guild_id, result_id),
                )
            ).fetchone()
            if row is None:
                raise NotFoundError("Registro não encontrado.")
            inv = await self._get_invasion_for_update(conn, guild_id, row["invasion_id"])
            if inv["status"] != "ACTIVE" or row["created_by"] == actor_id:
                raise ConflictError("Não valide seu próprio registro ou operação encerrada.")
            if actor_squad_id is not None and row["squad_id"] != actor_squad_id:
                raise ValidationError("Registro está fora do seu esquadrão.")
            cursor = await conn.execute(
                f"UPDATE {table} SET status=?,version=version+1,decided_by=?,decided_at=?,"
                "decision_reason=? WHERE guild_id=? AND id=? AND version=? AND status='PENDING'",
                (
                    "APPROVED" if approved else "REJECTED",
                    actor_id,
                    self.clock(),
                    reason,
                    guild_id,
                    result_id,
                    expected_version,
                ),
            )
            if cursor.rowcount != 1:
                raise ConflictError("O registro já foi analisado.")
            await self._event(
                conn,
                guild_id,
                row["invasion_id"],
                actor_id,
                "invasion_result_decided",
                before=dict(row),
                after={"approved": approved},
                reason=reason,
            )

    async def review_invasion(self, guild_id, invasion_id):
        rows = await self.list_assignments(guild_id, invasion_id)
        squads = await self.invasion_squads(guild_id, invasion_id)
        gaps = []
        for squad in squads:
            group = [x for x in rows if x["squad_id"] == squad["id"]]
            leaders = {x["position_code"] for x in group}
            for code in ("LEADER", "VICE_LEADER", "SECOND_VICE"):
                if code not in leaders:
                    gaps.append(f"{squad['code']}: falta {code}")
            if sum(x["assignment_type"] == "RESERVE" for x in group) < squad["reserve_slots"]:
                gaps.append(f"{squad['code']}: reservas incompletas")
            if sum(x["assignment_type"] != "RESERVE" for x in group) != squad["capacity"]:
                gaps.append(f"{squad['code']}: capacidade incompleta")
        if any(x["attendance"] != "PRESENT" for x in rows):
            gaps.append("Presenças não confirmadas")
        positions = await self.list_positions(guild_id, invasion_id)
        occupied = {x["position_id"] for x in rows}
        for position in positions:
            if position["kind"] == "VEHICLE" and position["id"] not in occupied:
                gaps.append(f"Veículo: falta {position['name']}")
        fingerprint = self.fingerprint(await self.projection(guild_id, invasion_id))
        checklist = await self.database.fetchall(
            "SELECT item FROM invasion_checklist WHERE guild_id=? AND invasion_id=? AND fingerprint=?",
            (guild_id, invasion_id, fingerprint),
        )
        confirmed = {x["item"] for x in checklist}
        for item in ("VISUAL", "BRIEFING", "REVIEW"):
            if item not in confirmed:
                gaps.append(f"Revisão pendente: {item}")
        async with self.database.transaction() as conn:
            for row in rows:
                try:
                    await self._assert_active_member(conn, row)
                except ValidationError:
                    gaps.append(f"Identidade inativa: posição {row['id']}")
        return {"ready": not gaps, "gaps": gaps, "total": len(rows)}

    async def confirm_checklist(self, guild_id, invasion_id, actor_id, item):
        if item not in {"VISUAL", "BRIEFING", "REVIEW"}:
            raise ValidationError("Item de revisão inválido.")
        async with self.database.transaction() as conn:
            inv = await self._get_invasion_for_update(conn, guild_id, invasion_id)
            if inv["status"] not in {"REGISTRATION_OPEN", "REGISTRATION_CLOSED"}:
                raise ConflictError("A operação não está em preparação.")
            fingerprint = self.fingerprint(await self.projection(guild_id, invasion_id))
            await conn.execute(
                "INSERT INTO invasion_checklist VALUES (?,?,?,?,?,?) ON CONFLICT(guild_id,invasion_id,item) "
                "DO UPDATE SET fingerprint=excluded.fingerprint,confirmed_by=excluded.confirmed_by,confirmed_at=excluded.confirmed_at",
                (guild_id, invasion_id, item, fingerprint, actor_id, self.clock()),
            )
            await self._event(
                conn,
                guild_id,
                invasion_id,
                actor_id,
                "invasion_checklist",
                after={"item": item, "fingerprint": fingerprint},
            )

    async def configure_template(
        self, guild_id, actor_id, *, code, name, squads, expected_version=None
    ):
        code = self.normalize_code(code)
        if (
            not isinstance(name, str)
            or not name.strip()
            or len(name) > 120
            or not 1 <= len(squads) <= 20
        ):
            raise ValidationError("Template exige nome e 1 a 20 esquadrões.")
        clean = []
        names = {}
        for item in squads:
            squad = self.normalize_code(item["code"])
            display_name = item.get("name", squad)
            if (
                not isinstance(display_name, str)
                or not display_name.strip()
                or len(display_name) > 120
            ):
                raise ValidationError("Informe um nome de esquadrão de até 120 caracteres.")
            names[squad] = display_name.strip()
            capacity = int(item["capacity"])
            frequency = int(item["frequency"])
            reserves = int(item.get("reserves", 2))
            if not 3 <= capacity <= 100 or frequency <= 0 or not 0 <= reserves <= 10:
                raise ValidationError("Cada esquadrão exige 3 a 100 vagas e 0 a 10 reservas.")
            clean.append((squad, capacity, frequency, reserves))
        if len({x[0] for x in clean}) != len(clean) or len({x[2] for x in clean}) != len(clean):
            raise ValidationError("Código/frequência duplicados no template.")
        async with self.database.transaction() as conn:
            existing = await (
                await conn.execute(
                    "SELECT * FROM invasion_templates WHERE guild_id=? AND code=?", (guild_id, code)
                )
            ).fetchone()
            if existing and (expected_version is None or expected_version != existing["version"]):
                raise ConflictError("Template existente exige sua versão atual.")
            if existing is None or template_name_key(name) != template_name_key(existing["name"]):
                rows = await (
                    await conn.execute(
                        "SELECT id,name FROM invasion_templates WHERE guild_id=?", (guild_id,)
                    )
                ).fetchall()
                if any(template_name_key(row["name"]) == template_name_key(name) for row in rows):
                    raise ConflictError("Já existe uma favela com esse nome. Escolha outro nome.")
            if existing:
                template = existing["id"]
                # Existing snapshots reference source squads; preserve all historical rows.
                if {x["code"] for x in await self.template_squads(guild_id, code)} != {
                    x[0] for x in clean
                }:
                    raise ValidationError(
                        "Crie outro template para mudar o conjunto de esquadrões."
                    )
                await conn.execute(
                    "UPDATE invasion_templates SET name=?,status='ACTIVE',version=version+1,updated_at=? WHERE id=?",
                    (name, self.clock(), template),
                )
            else:
                cursor = await conn.execute(
                    "INSERT INTO invasion_templates(guild_id,code,name,status,created_by,created_at,updated_at) "
                    "VALUES (?,?,?,'ACTIVE',?,?,?)",
                    (guild_id, code, name, actor_id, self.clock(), self.clock()),
                )
                template = cursor.lastrowid
            for order, (squad, capacity, frequency, reserves) in enumerate(clean):
                await conn.execute(
                    "INSERT INTO invasion_template_squads(template_id,code,name,capacity,frequency,reserve_slots,sort_order,created_at,updated_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(template_id,code) DO UPDATE SET capacity=excluded.capacity,frequency=excluded.frequency,"
                    "reserve_slots=excluded.reserve_slots,updated_at=excluded.updated_at",
                    (
                        template,
                        squad,
                        names[squad],
                        capacity,
                        frequency,
                        reserves,
                        order,
                        self.clock(),
                        self.clock(),
                    ),
                )
            await self.audit.record(
                guild_id,
                "invasion_template_configured",
                actor_id=actor_id,
                after={"code": code, "squads": clean},
                connection=conn,
            )
        return template

    async def change_state(
        self, guild_id, invasion_id, actor_id, *, status, expected_version, reason=""
    ):
        transitions = {
            "REGISTRATION_OPEN": {"REGISTRATION_CLOSED"},
            "REGISTRATION_CLOSED": {"REGISTRATION_OPEN"},
            "ACTIVE": {"REGISTRATION_CLOSED"},
            "COMPLETED": {"ACTIVE"},
            "CANCELLED": {"DRAFT", "REGISTRATION_OPEN", "REGISTRATION_CLOSED"},
        }
        if status not in transitions:
            raise ValidationError("Transição inválida.")
        async with self.database.transaction() as conn:
            inv = await self._get_invasion_for_update(conn, guild_id, invasion_id)
            if inv["status"] not in transitions[status] or inv["version"] != expected_version:
                raise ConflictError("A operação foi alterada ou não aceita esta ação.")
            if status == "ACTIVE":
                if await self._is_quick_operation(conn, guild_id, invasion_id):
                    await self._assert_quick_scale_ready(conn, guild_id, invasion_id)
                else:
                    review = await self.review_invasion(guild_id, invasion_id)
                    if not review["ready"] and not reason.strip():
                        raise ConflictError("Revise as pendências: " + "; ".join(review["gaps"]))
            if status == "CANCELLED" and not reason.strip():
                raise ValidationError("Cancelamento exige motivo.")
            if status == "COMPLETED":
                pending = await (
                    await conn.execute(
                        "SELECT (SELECT COUNT(*) FROM invasion_kills WHERE guild_id=? "
                        "AND invasion_id=? AND status='PENDING')+(SELECT COUNT(*) FROM invasion_occurrences "
                        "WHERE guild_id=? AND invasion_id=? AND status='PENDING')",
                        (guild_id, invasion_id, guild_id, invasion_id),
                    )
                ).fetchone()
                if pending[0] and not reason.strip():
                    raise ConflictError(
                        "Há resultados pendentes; analise ou justifique o encerramento."
                    )
                assignments = await self.list_assignments(guild_id, invasion_id)
                media = await self.database.fetchall(
                    "SELECT * FROM invasion_media WHERE guild_id=? AND invasion_id=?",
                    (guild_id, invasion_id),
                )
                kills = await self.database.fetchall(
                    "SELECT * FROM invasion_kills WHERE guild_id=? AND invasion_id=?",
                    (guild_id, invasion_id),
                )
                occurrences = await self.database.fetchall(
                    "SELECT * FROM invasion_occurrences WHERE guild_id=? AND invasion_id=?",
                    (guild_id, invasion_id),
                )
                total = sum(x["quantity"] for x in kills if x["status"] == "APPROVED")
                report = (
                    f"{inv['title']} — operação encerrada.\n{len(assignments)} militares na escala final.\n"
                    f"{sum(x['attendance'] == 'PRESENT' for x in assignments)} presenças confirmadas.\n"
                    f"{total} kills validadas; {len(occurrences)} ocorrências registradas."
                )
                snapshot = {
                    "operation": dict(inv),
                    "assignments": [dict(x) for x in assignments],
                    "media": [dict(x) for x in media],
                    "kills": [dict(x) for x in kills],
                    "occurrences": [dict(x) for x in occurrences],
                    "assignment_history": [
                        dict(x)
                        for x in await self.database.fetchall(
                            "SELECT * FROM invasion_assignments WHERE guild_id=? AND invasion_id=? ORDER BY id",
                            (guild_id, invasion_id),
                        )
                    ],
                }
                await conn.execute(
                    "INSERT INTO invasion_final_snapshots VALUES (?,?,?,?,?,?)",
                    (
                        guild_id,
                        invasion_id,
                        json.dumps(snapshot, ensure_ascii=False),
                        report,
                        actor_id,
                        self.clock(),
                    ),
                )
            await conn.execute(
                "UPDATE invasions SET status=?,version=version+1,updated_at=?,"
                "started_at=CASE WHEN ?='ACTIVE' THEN ? ELSE started_at END,"
                "completed_at=CASE WHEN ?='COMPLETED' THEN ? ELSE completed_at END,"
                "cancelled_at=CASE WHEN ?='CANCELLED' THEN ? ELSE cancelled_at END,"
                "cancellation_reason=CASE WHEN ?='CANCELLED' THEN ? ELSE cancellation_reason END WHERE guild_id=? AND id=?",
                (
                    status,
                    self.clock(),
                    status,
                    self.clock(),
                    status,
                    self.clock(),
                    status,
                    self.clock(),
                    status,
                    reason,
                    guild_id,
                    invasion_id,
                ),
            )
            await self._event(
                conn,
                guild_id,
                invasion_id,
                actor_id,
                "invasion_state",
                before=dict(inv),
                after={"status": status},
                reason=reason,
            )
        return await self.get_invasion(guild_id, invasion_id)

    async def briefing(self, guild_id, invasion_id, *, discord_id=None, squad_id=None):
        inv = await self.get_invasion(guild_id, invasion_id)
        rows = await self.list_assignments(guild_id, invasion_id)
        if discord_id is not None:
            rows = [x for x in rows if x["discord_id"] == discord_id]
        if squad_id is not None:
            rows = [x for x in rows if x["squad_id"] == squad_id]
        lines = [
            str(inv["title"]),
            "Rádio: utilize a frequência do seu esquadrão; Discord em silêncio.",
        ]
        lines += [
            f"#{x['id']} {x['mta_nick']} — {x['squad_code'] or 'Veículo'} / "
            f"{x['position_name'] or x['assignment_type']} — frequência {x['frequency'] or 'conforme briefing'} — "
            f"{x['attendance'] or 'check-in pendente'}"
            for x in rows
        ]
        return "\n".join(lines)

    async def suggest_scale(self, guild_id, invasion_id):
        # Recommendations only; caller must confirm each assignment.
        apps = await self.list_applications(guild_id, invasion_id)
        assigned = {x["application_id"] for x in await self.list_assignments(guild_id, invasion_id)}
        squads = await self.invasion_squads(guild_id, invasion_id)
        counts = {x["code"]: 0 for x in squads}
        for row in await self.list_assignments(guild_id, invasion_id):
            if row["squad_code"] and row["assignment_type"] != "RESERVE":
                counts[row["squad_code"]] += 1
        suggestions = []
        for app in apps:
            if app["status"] != "CONFIRMED" or app["id"] in assigned:
                continue
            prefs = await self.database.fetchone(
                "SELECT preferences_json FROM invasion_preferences WHERE guild_id=? AND member_id=?",
                (guild_id, app["member_id"]),
            )
            preferred = json.loads(prefs[0]) if prefs else []
            choices = sorted(
                squads,
                key=lambda x: (x["code"] not in preferred, counts[x["code"]], x["sort_order"]),
            )
            for squad in choices:
                if counts[squad["code"]] < squad["capacity"]:
                    suggestions.append(
                        {"application_id": app["id"], "squad": squad["code"], "type": "MEMBER"}
                    )
                    counts[squad["code"]] += 1
                    break
        return suggestions

    async def history(self, guild_id, invasion_id):
        await self.get_invasion(guild_id, invasion_id)
        return await self.database.fetchone(
            "SELECT * FROM invasion_final_snapshots WHERE guild_id=? AND invasion_id=?",
            (guild_id, invasion_id),
        )

    async def member_statistics(self, guild_id, discord_id):
        rows = await self.database.fetchall(
            "SELECT snapshot_json FROM invasion_final_snapshots WHERE guild_id=? ORDER BY closed_at",
            (guild_id,),
        )
        count, present, kills, sectors = 0, 0, 0, {}
        for row in rows:
            snapshot = json.loads(row["snapshot_json"])
            mine = [x for x in snapshot["assignments"] if x["discord_id"] == discord_id]
            if not mine:
                continue
            count += 1
            present += int(any(x["attendance"] == "PRESENT" for x in mine))
            assignments = {
                x["id"]
                for x in snapshot.get("assignment_history", snapshot["assignments"])
                if x["discord_id"] == discord_id
            }
            kills += sum(
                x["quantity"]
                for x in snapshot["kills"]
                if x["assignment_id"] in assignments and x["status"] == "APPROVED"
            )
            for x in mine:
                sector = x["squad_code"] or "Veículo"
                sectors[sector] = sectors.get(sector, 0) + 1
        return {
            "operations": count,
            "present": present,
            "validated_kills": kills,
            "sectors": sectors,
        }

    async def projection(self, guild_id, invasion_id, *, discord_id=None, squad_id=None):
        inv = await self.get_invasion(guild_id, invasion_id)
        rows = await self.list_assignments(guild_id, invasion_id)
        rows = [
            x
            for x in rows
            if (discord_id is None or x["discord_id"] == discord_id)
            and (squad_id is None or x["squad_id"] == squad_id)
        ]
        return {
            "guild_id": guild_id,
            "id": invasion_id,
            "title": inv["title"],
            "template_id": inv["template_id"],
            "entries": [
                {
                    "position_key": f"{x['squad_code'] or 'GLOBAL'}:{x['position_code'] or x['id']}",
                    "name": x["mta_nick"],
                    "squad": x["squad_code"],
                    "squad_name": x["squad_name"],
                    "role": x["position_name"]
                    or {
                        "MEMBER": "Titular",
                        "RESERVE": "Reserva",
                        "LEADERSHIP": "Liderança",
                        "VEHICLE": "Veículo",
                    }.get(x["assignment_type"], x["assignment_type"]),
                    "frequency": x["frequency"],
                    "status": x["attendance"],
                }
                for x in rows
            ],
        }

    @staticmethod
    def fingerprint(projection):
        return hashlib.sha256(json.dumps(projection, sort_keys=True).encode()).hexdigest()
