from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from .audit import AuditService
from .database import Database
from .dismissals import enqueue_dismissal_notification
from .errors import ConflictError, NotFoundError, ValidationError
from .models import MemberStatus, PunishmentType
from .time_utils import utc_now_ms

BLACKLIST_ROLE_SETTING_KEY = "blacklist_role_id"
BLACKLIST_CHANNEL_SETTING_KEY = "blacklist_alert_channel_id"
BLACKLIST_REASON = "Membro cadastrado deixou o servidor principal; novo ingresso operacional bloqueado."


@dataclass(frozen=True, slots=True)
class DepartedScanSummary:
    checked: int
    departed: int
    exonerated: int
    already_blacklisted: int
    failed: int
    errors: tuple[str, ...] = ()


class BlacklistService:
    """Blacklist durável para desligamentos por saída do servidor principal.

    O serviço não chama Discord. Ele exige um snapshot completo da guild e grava
    punição, status, blacklist, auditoria e outbox na mesma transação.
    """

    def __init__(self, database: Database, audit: AuditService) -> None:
        self.database = database
        self.audit = audit

    async def is_blacklisted(self, guild_id: int, discord_id: int) -> bool:
        row = await self.database.fetchone(
            """
            SELECT 1 FROM member_blacklists
            WHERE guild_id=? AND discord_id=? AND status='ACTIVE'
            """,
            (guild_id, discord_id),
        )
        return row is not None

    async def active_entry(self, guild_id: int, discord_id: int):
        return await self.database.fetchone(
            """
            SELECT b.*, m.character_id, m.discord_nick, m.status AS member_status,
                   r.name AS rank_name
            FROM member_blacklists b
            LEFT JOIN members m ON m.id=b.member_id
            LEFT JOIN ranks r ON r.id=m.rank_id
            WHERE b.guild_id=? AND b.discord_id=? AND b.status='ACTIVE'
            """,
            (guild_id, discord_id),
        )

    async def active_entries(self, guild_id: int, *, limit: int = 25):
        if limit < 1:
            return []
        return await self.database.fetchall(
            """SELECT b.*, m.discord_nick, m.mta_nick, m.character_id,
                      m.status AS member_status, r.name AS rank_name
               FROM member_blacklists b
               LEFT JOIN members m ON m.id=b.member_id
               LEFT JOIN ranks r ON r.id=m.rank_id
               WHERE b.guild_id=? AND b.status='ACTIVE'
               ORDER BY b.created_at, b.id LIMIT ?""",
            (guild_id, limit),
        )

    async def search_active_entries(self, guild_id: int, query: str, *, limit: int = 25):
        """Find active entries using the same identity sources as the registration directory."""
        normalized_query = query.strip()[:100]
        if not normalized_query:
            raise ValidationError("Informe um nome ou ID para pesquisar na blacklist.")
        safe_limit = max(1, min(int(limit), 25))
        pattern = f"%{normalized_query}%"
        return await self.database.fetchall(
            """SELECT b.*, m.discord_nick,
                      COALESCE(NULLIF(TRIM(rg.mta_nick), ''), m.mta_nick) AS mta_nick,
                      COALESCE(NULLIF(TRIM(rg.bgr_id), ''), m.character_id) AS character_id,
                      m.status AS member_status, r.name AS rank_name
               FROM member_blacklists b
               LEFT JOIN members m ON m.id=b.member_id
               LEFT JOIN ranks r ON r.id=m.rank_id
               LEFT JOIN registration_gate_records rg
                 ON rg.guild_id=b.guild_id AND rg.discord_id=b.discord_id
               WHERE b.guild_id=? AND b.status='ACTIVE' AND (
                   CAST(b.discord_id AS TEXT) LIKE ?
                   OR COALESCE(m.discord_nick, '') LIKE ? COLLATE NOCASE
                   OR COALESCE(rg.mta_nick, '') LIKE ? COLLATE NOCASE
                   OR COALESCE(m.mta_nick, '') LIKE ? COLLATE NOCASE
                   OR COALESCE(rg.bgr_id, '') LIKE ? COLLATE NOCASE
                   OR COALESCE(m.character_id, '') LIKE ? COLLATE NOCASE
               )
               ORDER BY b.created_at, b.id LIMIT ?""",
            (
                guild_id,
                pattern,
                pattern,
                pattern,
                pattern,
                pattern,
                pattern,
                safe_limit,
            ),
        )

    async def revoke(
        self,
        guild_id: int,
        discord_id: int,
        *,
        actor_id: int,
        reason: str = "Remoção administrativa da blacklist",
    ) -> dict[str, object]:
        """Revoke an active blacklist entry without erasing its history."""
        if actor_id <= 0:
            raise ValueError("actor_id inválido")
        revoke_reason = reason.strip()
        if not revoke_reason:
            raise ValueError("Motivo da remoção é obrigatório.")
        now = utc_now_ms()
        async with self.database.transaction() as connection:
            entry = await (
                await connection.execute(
                    "SELECT * FROM member_blacklists WHERE guild_id=? AND discord_id=?",
                    (guild_id, discord_id),
                )
            ).fetchone()
            if not entry:
                raise NotFoundError("Registro de blacklist não encontrado.")
            if str(entry["status"]) == "REVOKED":
                return {
                    "blacklist_id": int(entry["id"]),
                    "discord_id": discord_id,
                    "status": "REVOKED",
                    "already_revoked": True,
                }
            await connection.execute(
                """UPDATE member_blacklists
                   SET status='REVOKED', revoked_by=?, revoked_at=?, revoke_reason=?
                   WHERE id=? AND status='ACTIVE'""",
                (actor_id, now, revoke_reason, int(entry["id"])),
            )
            await self.audit.record(
                guild_id,
                "MEMBER_BLACKLIST_REVOKED",
                actor_id=actor_id,
                target_id=discord_id,
                before={
                    "blacklist_id": int(entry["id"]),
                    "status": "ACTIVE",
                    "reason": str(entry["reason"]),
                    "source": str(entry["source"]),
                },
                after={"blacklist_id": int(entry["id"]), "status": "REVOKED"},
                reason=revoke_reason,
                correlation_id=f"member-blacklist-revoked-{entry['id']}-{now}",
                connection=connection,
            )
        return {
            "blacklist_id": int(entry["id"]),
            "discord_id": discord_id,
            "status": "REVOKED",
            "already_revoked": False,
        }

    async def departed_members(self, guild_id: int, observed_discord_ids: set[int]):
        """Return registered members absent from a complete Discord snapshot."""

        rows = await self.database.fetchall(
            """
            SELECT m.*, r.name AS rank_name
            FROM members m LEFT JOIN ranks r ON r.id=m.rank_id
            WHERE m.guild_id=? AND m.status<>'DISMISSED'
            ORDER BY m.id
            """,
            (guild_id,),
        )
        return [row for row in rows if int(row["discord_id"]) not in observed_discord_ids]

    async def apply_departure(
        self,
        guild_id: int,
        discord_id: int,
        *,
        actor_id: int,
        reason: str = BLACKLIST_REASON,
        source: str = "DISCORD_DEPARTURE_SCAN",
    ) -> dict[str, object]:
        if actor_id <= 0:
            raise ValueError("actor_id inválido")
        now = utc_now_ms()
        async with self.database.transaction() as connection:
            member = await (
                await connection.execute(
                    """
                    SELECT m.*, r.name AS rank_name
                    FROM members m LEFT JOIN ranks r ON r.id=m.rank_id
                    WHERE m.guild_id=? AND m.discord_id=?
                    """,
                    (guild_id, discord_id),
                )
            ).fetchone()
            if not member:
                raise NotFoundError("Membro não cadastrado.")
            existing = await (
                await connection.execute(
                    "SELECT * FROM member_blacklists WHERE guild_id=? AND discord_id=?",
                    (guild_id, discord_id),
                )
            ).fetchone()
            if existing and str(existing["status"]) == "ACTIVE":
                return {
                    "discord_id": discord_id,
                    "blacklist_id": int(existing["id"]),
                    "exonerated": False,
                    "already_blacklisted": True,
                }
            if existing:
                await connection.execute(
                    """
                    UPDATE member_blacklists
                    SET status='ACTIVE', revoked_by=NULL, revoked_at=NULL,
                        revoke_reason=NULL, reason=?, source=?, created_by=?, created_at=?
                    WHERE id=?
                    """,
                    (reason, source, actor_id, now, int(existing["id"])),
                )
                blacklist_id = int(existing["id"])
            else:
                cursor = await connection.execute(
                    """
                    INSERT INTO member_blacklists(
                        guild_id, discord_id, member_id, reason, source,
                        status, created_by, created_at
                    ) VALUES (?, ?, ?, ?, ?, 'ACTIVE', ?, ?)
                    """,
                    (guild_id, discord_id, int(member["id"]), reason, source, actor_id, now),
                )
                blacklist_id = int(cursor.lastrowid)
            correlation = f"member-departure-{guild_id}-{discord_id}-{blacklist_id}-{now}"

            previous_status = str(member["status"])
            punishment = await (
                await connection.execute(
                    """
                    SELECT id FROM punishments
                    WHERE guild_id=? AND member_id=? AND punishment_type='DISMISSAL'
                      AND status IN ('SCHEDULED','ACTIVE')
                    ORDER BY created_at DESC, id DESC LIMIT 1
                    """,
                    (guild_id, int(member["id"])),
                )
            ).fetchone()
            punishment_id: int | None = int(punishment["id"]) if punishment else None
            exonerated = previous_status != MemberStatus.DISMISSED.value
            if punishment_id is None:
                cursor = await connection.execute(
                    """
                    INSERT INTO punishments(
                        guild_id, member_id, discord_id, punishment_type, reason,
                        previous_member_status, starts_at, created_by, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        guild_id,
                        int(member["id"]),
                        discord_id,
                        PunishmentType.DISMISSAL.value,
                        reason,
                        previous_status,
                        now,
                        actor_id,
                        now,
                    ),
                )
                punishment_id = int(cursor.lastrowid)
            if exonerated:
                await connection.execute(
                    "UPDATE members SET status='DISMISSED', updated_at=? WHERE id=?",
                    (now, int(member["id"])),
                )
            await self.audit.record(
                guild_id,
                "MEMBER_DEPARTED_EXONERATED",
                actor_id=actor_id,
                target_id=discord_id,
                before={"status": previous_status, "discord_present": True},
                after={
                    "status": MemberStatus.DISMISSED.value,
                    "discord_present": False,
                    "blacklist_id": blacklist_id,
                    "punishment_id": punishment_id,
                    "source": source,
                },
                reason=reason,
                correlation_id=correlation,
                connection=connection,
            )
            if exonerated and punishment_id is not None:
                await enqueue_dismissal_notification(
                    connection,
                    guild_id=guild_id,
                    subject_id=punishment_id,
                    discord_id=discord_id,
                    actor_id=actor_id,
                    occurred_at=now,
                    source="PUNISHMENT",
                    correlation_id=(
                        f"dismissal-notification-departure-{guild_id}-{discord_id}-"
                        f"{punishment_id}"
                    ),
                )
            await self.audit.record(
                guild_id,
                "MEMBER_BLACKLISTED",
                actor_id=actor_id,
                target_id=discord_id,
                after={"blacklist_id": blacklist_id, "source": source},
                reason=reason,
                correlation_id=f"member-blacklist-{guild_id}-{discord_id}-{blacklist_id}-{now}",
                connection=connection,
            )
            payload = json.dumps(
                {
                    "discord_id": discord_id,
                    "character_id": str(member["character_id"] or "Não informado"),
                    "rank_name": str(member["rank_name"] or "Não informado")
                    if "rank_name" in member.keys()
                    else "Não informado",
                    "blacklist_id": blacklist_id,
                    "punishment_id": punishment_id,
                    "occurred_at": now,
                    "reason": reason,
                    "source": source,
                },
                ensure_ascii=False,
            )
            await connection.execute(
                """
                INSERT OR IGNORE INTO career_notifications(
                    guild_id, notification_type, subject_id, target_discord_id,
                    channel_setting_key, payload_json, status, attempts,
                    available_at, correlation_id, created_at, updated_at
                ) VALUES (?, 'BLACKLIST', ?, NULL, ?, ?, 'PENDING', 0, ?, ?, ?, ?)
                """,
                (
                    guild_id,
                    blacklist_id,
                    BLACKLIST_CHANNEL_SETTING_KEY,
                    payload,
                    now,
                    f"blacklist-notification-{guild_id}-{discord_id}-{blacklist_id}-{now}",
                    now,
                    now,
                ),
            )
        return {
            "discord_id": discord_id,
            "blacklist_id": blacklist_id,
            "punishment_id": punishment_id,
            "exonerated": exonerated,
            "already_blacklisted": False,
        }

    async def scan_departed(
        self,
        guild_id: int,
        observed_discord_ids: set[int],
        *,
        actor_id: int,
        expected_member_count: int | None = None,
        confirm_absent: Callable[[int], Awaitable[bool]] | None = None,
    ) -> DepartedScanSummary:
        if expected_member_count is not None and len(observed_discord_ids) < expected_member_count:
            raise ConflictError("Snapshot Discord incompleto; nenhuma exoneração aplicada.")
        candidates = await self.departed_members(guild_id, observed_discord_ids)
        exonerated = 0
        already = 0
        failures: list[str] = []
        for row in candidates:
            discord_id = int(row["discord_id"])
            try:
                if confirm_absent is not None and not await confirm_absent(discord_id):
                    continue
                result = await self.apply_departure(
                    guild_id,
                    discord_id,
                    actor_id=actor_id,
                )
            except Exception as exc:
                failures.append(f"{discord_id}: {exc}")
                continue
            if result["already_blacklisted"]:
                already += 1
            elif result["exonerated"]:
                exonerated += 1
        return DepartedScanSummary(
            checked=len(candidates),
            departed=len(candidates),
            exonerated=exonerated,
            already_blacklisted=already,
            failed=len(failures),
            errors=tuple(failures),
        )
