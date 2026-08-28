from __future__ import annotations

from .audit import AuditService
from .database import Database
from .errors import ConflictError, NotFoundError, ValidationError


async def include_public_reason(
    database: Database,
    audit: AuditService,
    *,
    guild_id: int,
    notification_id: int,
    actor_id: int,
    reason: str,
    expected_version: int,
    now: int,
) -> int:
    """Authorized callers append a public revision; the worker edits the original message."""
    reason = reason.strip()
    if not 3 <= len(reason) <= 500:
        raise ValidationError("O motivo público deve ter entre 3 e 500 caracteres.")
    async with database.transaction() as connection:
        row = await (
            await connection.execute(
                "SELECT * FROM career_notifications WHERE guild_id=? AND id=? "
                "AND notification_type IN ('PROMOTION','DEMOTION')",
                (guild_id, notification_id),
            )
        ).fetchone()
        if not row:
            raise NotFoundError("Movimentação não encontrada nesta guild.")
        if row["status"] != "DELIVERED" or not row["channel_message_id"]:
            raise ConflictError("Aguarde a entrega confirmada antes de incluir o motivo público.")
        if row["reason_version"] != expected_version:
            raise ConflictError("O motivo foi alterado por outro responsável; reabra a mensagem.")
        version = expected_version + 1
        update = await connection.execute(
            "UPDATE career_notifications SET public_reason=?, reason_version=?, reason_editor_id=?, "
            "reason_edited_at=?, available_at=?, updated_at=? WHERE id=? AND guild_id=? AND reason_version=?",
            (reason, version, actor_id, now, now, now, notification_id, guild_id, expected_version),
        )
        if update.rowcount != 1:
            raise ConflictError("O motivo mudou simultaneamente.")
        await connection.execute(
            "INSERT INTO career_notification_reason_events "
            "(guild_id,notification_id,version,public_reason,actor_id,created_at) VALUES (?,?,?,?,?,?)",
            (guild_id, notification_id, version, reason, actor_id, now),
        )
        await audit.record(
            guild_id,
            "CAREER_PUBLIC_REASON_UPDATED",
            actor_id=actor_id,
            target_id=row["target_discord_id"],
            before={"version": expected_version},
            after={"notification_id": notification_id, "version": version, "public_reason": reason},
            reason="Inclusão explícita de motivo publicável",
            connection=connection,
        )
    return version
