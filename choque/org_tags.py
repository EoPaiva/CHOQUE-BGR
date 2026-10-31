"""Durable intent/receipt state machine for Organizations Discord TAGs.

Discord permission checks, HTTP grants and message deletion belong to the caller.
No external I/O is performed while a database transaction is held.
"""

from __future__ import annotations

import secrets
import sqlite3
from collections.abc import Callable
from typing import Any

from .audit import AuditService
from .database import Database
from .errors import ConflictError, NotFoundError, ValidationError
from .identity import normalize_bgr_id
from .org_tag_config import APPROVER_ROLE_ID, REQUEST_CHANNEL_ID, TAG_ROLE_ID
from .settings import SettingsService
from .time_utils import utc_now_ms

DUPLICATE_MESSAGE = "Você já possui uma solicitação de TAG aguardando aprovação."
_MAX_SQLITE_ID = 2**63 - 1


class OrgTagService:
    def __init__(
        self,
        database: Database,
        settings: SettingsService,
        audit: AuditService,
        *,
        clock: Callable[[], int] = utc_now_ms,
    ) -> None:
        self.database = database
        self.settings = settings
        self.audit = audit
        self.clock = clock

    @staticmethod
    def _positive_id(value: int) -> None:
        if type(value) is not int or not 0 < value <= _MAX_SQLITE_ID:
            raise ValidationError("Identificador do Discord inválido.")

    @staticmethod
    def _bgr_id(value: str) -> str:
        if not isinstance(value, str) or value.strip().upper().startswith("CAD-"):
            raise ValidationError("Informe seu ID BGR que aparece no nome, não o protocolo CAD do cadastro.")
        return normalize_bgr_id(value)

    @staticmethod
    def _expected_bgr(row: dict[str, Any]) -> str | None:
        code = row["registration_code"]
        # Legacy requests keep their immutable CAD snapshot and original checks.
        return code[4:] if code.startswith("BGR:") else None

    async def _get(self, connection: Any, request_id: int) -> dict[str, Any]:
        cursor = await connection.execute(
            "SELECT * FROM org_tag_requests WHERE id=?", (request_id,)
        )
        row = await cursor.fetchone()
        if row is None:
            raise NotFoundError("Solicitação de TAG não encontrada.")
        return dict(row)

    async def get(self, request_id: int) -> dict[str, Any]:
        row = await self.database.fetchone(
            "SELECT * FROM org_tag_requests WHERE id=?", (request_id,)
        )
        if row is None:
            raise NotFoundError("Solicitação de TAG não encontrada.")
        return dict(row)

    async def active_for(self, source_guild_id: int, discord_id: int) -> dict[str, Any] | None:
        row = await self.database.fetchone(
            """SELECT * FROM org_tag_requests WHERE source_guild_id=? AND discord_id=?
               AND status NOT IN ('COMPLETED','SEND_FAILED','REJECTED')""",
            (source_guild_id, discord_id),
        )
        return dict(row) if row else None

    async def _audit(
        self,
        connection: Any,
        before: dict[str, Any] | None,
        after: dict[str, Any],
        *,
        reason: str | None = None,
    ) -> None:
        await self.audit.record(
            int(after["source_guild_id"]),
            f"ORG_TAG_{after['status']}",
            actor_id=(
                after.get("rejected_by")
                or after["approved_by"]
                or after["claimed_by"]
                or (before["claimed_by"] if before else None)
                or after["discord_id"]
            ),
            target_id=after["discord_id"],
            before={"request_id": before["id"], "status": before["status"]} if before else None,
            after={
                "request_id": after["id"],
                "status": after["status"],
                "version": after["version"],
            },
            reason=reason,
            connection=connection,
        )

    async def _require_registration(self, connection, registration_id, source_guild_id, discord_id, *, bgr_id=None):
        cursor = await connection.execute(
            "SELECT r.id,r.bgr_id,m.character_id FROM registration_gate_records r "
            "LEFT JOIN members m ON m.id=r.member_id AND m.guild_id=r.guild_id AND m.discord_id=r.discord_id "
            "WHERE (? IS NULL OR r.id=?) AND r.guild_id=? AND r.discord_id=? AND r.status='REGISTERED' "
            "AND (r.member_id IS NULL OR m.id IS NOT NULL)",
            (registration_id, registration_id, source_guild_id, discord_id),
        )
        record = await cursor.fetchone()
        if record is None:
            raise ValidationError(
                "O cadastro da CHOQUE não está aprovado ou não pertence ao solicitante."
            )
        if bgr_id is not None:
            registered = str(record["bgr_id"] or "").strip()
            member_bgr = str(record["character_id"] or "").strip()
            if registered and member_bgr and registered.casefold() != member_bgr.casefold():
                raise ValidationError("Seu ID BGR está divergente no cadastro. Peça a correção à administração.")
            canonical = normalize_bgr_id(registered or member_bgr)
            if canonical.casefold() != bgr_id.casefold():
                raise ValidationError("O ID BGR informado não corresponde ao seu cadastro aprovado na CHOQUE.")
        return record

    async def require_eligible(self, request_id):
        async with self.database.transaction() as connection:
            row = await self._get(connection, request_id)
            await self._require_registration(
                connection, row["registration_id"], row["source_guild_id"], row["discord_id"],
                bgr_id=self._expected_bgr(row),
            )

    async def create(
        self,
        source_guild_id: int,
        discord_id: int,
        username: str,
        bgr_id: str,
        *,
        request_guild_id: int,
        target_guild_id: int,
        channel_id: int,
        approver_role_id: int,
        role_id: int,
    ) -> dict[str, Any]:
        """Resolve this user's approved registration by owned canonical BGR ID."""
        bgr_id = self._bgr_id(bgr_id)
        for value in (
            source_guild_id,
            discord_id,
            request_guild_id,
            target_guild_id,
            channel_id,
            approver_role_id,
            role_id,
        ):
            self._positive_id(value)
        if (channel_id, approver_role_id, role_id) != (
            REQUEST_CHANNEL_ID,
            APPROVER_ROLE_ID,
            TAG_ROLE_ID,
        ):
            raise ValidationError("Canal ou cargos da solicitação de TAG não autorizados.")
        if not isinstance(username, str) or not username.strip() or len(username) > 100:
            raise ValidationError("Username do Discord inválido.")
        now = self.clock()
        async with self.database.transaction() as connection:
            registration = await self._require_registration(
                connection, None, source_guild_id, discord_id, bgr_id=bgr_id
            )
            registration_id = int(registration["id"])
            try:
                cursor = await connection.execute(
                    """INSERT INTO org_tag_requests (
                        registration_id, registration_code, source_guild_id, request_guild_id,
                        target_guild_id, discord_id, username, role_id, approver_role_id,
                        channel_id, status, nonce, created_at, updated_at
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,'PREPARING',?,?,?)""",
                    (
                        registration_id,
                        f"BGR:{bgr_id}",
                        source_guild_id,
                        request_guild_id,
                        target_guild_id,
                        discord_id,
                        username,
                        role_id,
                        approver_role_id,
                        channel_id,
                        secrets.token_hex(12),
                        now,
                        now,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                if "org_tag_requests.source_guild_id" in str(
                    exc
                ) or "org_tag_requests.target_guild_id" in str(exc):
                    raise ConflictError(DUPLICATE_MESSAGE) from exc
                raise
            result = await self._get(connection, int(cursor.lastrowid))
            await self._audit(connection, None, result)
            return result

    async def _transition(
        self,
        request_id: int,
        expected: tuple[str, ...],
        destination: str,
        *,
        token: str | None = None,
        fields: dict[str, Any] | None = None,
        reason: str | None = None,
    ) -> dict[str, Any]:
        async with self.database.transaction() as connection:
            before = await self._get(connection, request_id)
            if before["status"] not in expected:
                raise ConflictError("Esta solicitação já foi atualizada. Tente novamente.")
            if token is not None and (not token or token != before["claim_token"]):
                raise ConflictError("Esta aprovação não pertence a esta operação.")
            updates = dict(fields or {})
            updates.update(
                status=destination, updated_at=self.clock(), version=before["version"] + 1
            )
            assignments = ", ".join(f"{key}=?" for key in updates)
            cursor = await connection.execute(
                f"UPDATE org_tag_requests SET {assignments} WHERE id=? AND version=? AND status=?",
                (*updates.values(), request_id, before["version"], before["status"]),
            )
            if cursor.rowcount != 1:
                raise ConflictError("Esta solicitação já foi atualizada. Tente novamente.")
            after = await self._get(connection, request_id)
            await self._audit(connection, before, after, reason=reason)
            return after

    async def mark_sent(self, request_id: int, message_id: int) -> dict[str, Any]:
        self._positive_id(message_id)
        # The outer transaction also serializes idempotent receipt checks.
        async with self.database.transaction() as connection:
            row = await self._get(connection, request_id)
            if row["message_id"] is not None:
                if row["message_id"] == message_id:
                    return row
                raise ConflictError("A solicitação já possui outra mensagem vinculada.")
            return await self._transition(
                request_id,
                ("PREPARING", "SEND_UNCERTAIN"),
                "PENDING",
                fields={"message_id": message_id, "controls_version": 2},
            )

    async def mark_send_failed(self, request_id: int, *, uncertain: bool = False) -> dict[str, Any]:
        return await self._transition(
            request_id, ("PREPARING",), "SEND_UNCERTAIN" if uncertain else "SEND_FAILED"
        )

    async def mark_message_missing(self, request_id: int) -> dict[str, Any]:
        """Close a pending row only after the caller confirms Discord message 404."""
        return await self._transition(
            request_id, ("PENDING",), "SEND_FAILED", reason="MESSAGE_MISSING"
        )

    async def claim(self, request_id: int, actor_id: int) -> dict[str, Any]:
        self._positive_id(actor_id)
        async with self.database.transaction() as connection:
            row = await self._get(connection, request_id)
            await self._require_registration(
                connection, row["registration_id"], row["source_guild_id"], row["discord_id"],
                bgr_id=self._expected_bgr(row),
            )
            return await self._transition(
                request_id,
                ("PENDING",),
                "APPLYING",
                fields={"claimed_by": actor_id, "claim_token": secrets.token_hex(24)},
            )

    async def release_claim(self, request_id: int, token: str) -> dict[str, Any]:
        if not isinstance(token, str) or not token:
            raise ConflictError("Token de aprovação inválido.")
        return await self._transition(
            request_id,
            ("APPLYING",),
            "PENDING",
            token=token,
            fields={"claimed_by": None, "claim_token": None},
        )

    async def mark_applied(self, request_id: int, token: str) -> dict[str, Any]:
        """Caller must confirm the target role with Discord REST before invoking."""
        if not isinstance(token, str) or not token:
            raise ConflictError("Token de aprovação inválido.")
        async with self.database.transaction() as connection:
            row = await self._get(connection, request_id)
            return await self._transition(
                request_id,
                ("APPLYING",),
                "APPLIED",
                token=token,
                fields={"approved_by": row["claimed_by"], "approved_at": self.clock()},
            )

    async def complete(self, request_id: int) -> dict[str, Any]:
        """Caller must confirm message deletion (including REST 404) first."""
        async with self.database.transaction() as connection:
            row = await self._get(connection, request_id)
            if row["status"] == "COMPLETED":
                return row
            return await self._transition(request_id, ("APPLIED",), "COMPLETED")

    async def pending_recovery(self) -> list[dict[str, Any]]:
        rows = await self.database.fetchall(
            """SELECT * FROM org_tag_requests
               WHERE status IN ('PREPARING','SEND_UNCERTAIN','APPLYING','APPLIED')
                  OR (status='REJECTED' AND rejected_message_updated_at IS NULL)
               ORDER BY CASE status WHEN 'APPLIED' THEN 0 WHEN 'APPLYING' THEN 1
                   ELSE 2 END, updated_at, id LIMIT 100"""
        )
        return [dict(row) for row in rows]

    async def reject(self, request_id, *, actor_id, reason, expected_version):
        self._positive_id(actor_id)
        if not isinstance(reason, str) or not 3 <= len(reason.strip()) <= 500:
            raise ValidationError("Informe um motivo de recusa entre 3 e 500 caracteres.")
        async with self.database.transaction() as connection:
            row = await self._get(connection, request_id)
            if row["version"] != expected_version:
                raise ConflictError("A solicitação foi alterada. Abra a decisão novamente.")
            return await self._transition(
                request_id, ("PENDING",), "REJECTED",
                fields={"rejected_by": actor_id, "rejected_at": self.clock(), "rejection_reason": reason.strip()},
                reason=reason.strip(),
            )

    async def mark_rejection_rendered(self, request_id):
        await self.database.execute(
            "UPDATE org_tag_requests SET rejected_message_updated_at=? "
            "WHERE id=? AND status='REJECTED' AND rejected_message_updated_at IS NULL",
            (self.clock(), request_id),
        )

    async def pending_control_updates(self):
        rows = await self.database.fetchall(
            "SELECT * FROM org_tag_requests WHERE status='PENDING' AND controls_version<2 "
            "AND controls_retry_at<=? ORDER BY controls_retry_at,id LIMIT 10", (self.clock(),)
        )
        return [dict(row) for row in rows]

    async def mark_controls_rendered(self, request_id):
        await self.database.execute(
            "UPDATE org_tag_requests SET controls_version=2 WHERE id=? AND status='PENDING'", (request_id,)
        )

    async def mark_controls_failed(self, request_id):
        await self.database.execute(
            "UPDATE org_tag_requests SET controls_retry_at=? "
            "WHERE id=? AND status='PENDING' AND controls_version<2", (self.clock() + 120_000, request_id)
        )
