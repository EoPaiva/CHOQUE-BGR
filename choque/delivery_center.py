"""Guild-scoped, read-only delivery receipts and queue summaries."""

from __future__ import annotations

import math
import sqlite3
from typing import Any


def classify_queue(
    status: str, attempts: int, available_at: int | None, now: int, limit: int | None
) -> str:
    status = status.upper()
    if status in {"DELIVERED", "COMPLETED", "SENT"}:
        return "concluído"
    if status == "APPLIED":
        return "aplicado, aguardando conclusão"
    if status in {"PROCESSING", "APPLYING"}:
        return "processando"
    if status in {"FAILED", "PENDING"} and limit is not None and attempts >= limit:
        return "esgotado"
    if status in {"FAILED", "PENDING"}:
        if available_at is None:
            return "legado"
        return (
            "aguardando próxima tentativa"
            if available_at > now
            else ("falhou; nova tentativa pendente" if status == "FAILED" else "pendente")
        )
    return {
        "REJECTED": "rejeitado",
        "PREPARING": "em preparação",
        "SEND_FAILED": "envio falhou",
        "SEND_UNCERTAIN": "envio incerto",
        "ABSENT": "membro ausente",
    }.get(status, "situação a identificar")


def page_items(items: list, page: int, size: int) -> tuple[list, int, int]:
    pages = max(1, math.ceil(len(items) / size))
    page = max(0, min(page, pages - 1))
    return items[page * size : (page + 1) * size], page, pages


class DeliveryCenter:
    def __init__(self, database: Any, settings: Any, clock: Any):
        self.database = database
        self.settings = settings
        self.clock = clock

    async def health(
        self, guild_id: int, sources: set[str] | None = None
    ) -> dict[str, dict[str, int] | None]:
        # Aggregate in SQL, never fetch payload or error data. Each table is independently
        # optional during bootstrap and missing information is explicitly unavailable.
        now = self.clock()
        sources = sources or set()
        definitions = [
            ("Web", "web_action_outbox", "guild_id", "status", "attempts", "available_at", 10),
            (
                "Auditoria",
                "audit_logs",
                "guild_id",
                "delivery_status",
                "delivery_attempts",
                None,
                10,
            ),
            (
                "REC",
                "recruitment_notification_outbox",
                "guild_id",
                "status",
                "attempts",
                "available_at",
                10,
            ),
            (
                "Cursos",
                "course_class_notifications",
                "guild_id",
                "status",
                "attempts",
                "available_at",
                None,
            ),
            (
                "Qualificações",
                "course_qualification_deliveries",
                "guild_id",
                "status",
                "attempts",
                "available_at",
                None,
            ),
        ]
        if "carreira" in sources:
            definitions.append(
                (
                    "Carreira",
                    "career_notifications",
                    "guild_id",
                    "status",
                    "attempts",
                    "available_at",
                    6,
                )
            )
        if "medalhas" in sources:
            definitions.append(
                (
                    "Medalhas",
                    "activity_milestone_awards",
                    "guild_id",
                    "status",
                    "attempts",
                    None,
                    None,
                )
            )
        if "orgs" in sources:
            definitions.append(
                ("Orgs", "org_tag_requests", "request_guild_id", "status", None, None, None)
            )
        result = {}
        for name, table, scope, status, attempts, available, limit in definitions:
            # Aggregation by status/attempt/time avoids transferring large audit histories.
            a = attempts or "0"
            t = (
                f"CASE WHEN {available} IS NULL THEN NULL WHEN {available}>? THEN 1 ELSE 0 END"
                if available
                else "NULL"
            )
            age = (
                "CASE WHEN created_at IS NULL OR created_at<100000000000 THEN 2 "
                "WHEN created_at<? THEN 1 ELSE 0 END"
                if table in {"web_action_outbox", "recruitment_notification_outbox"}
                else "0"
            )
            if table == "recruitment_notification_outbox":
                age = (
                    "CASE WHEN created_at IS NULL OR created_at<100000000000 THEN 2 "
                    "WHEN created_at<? OR (event_type IN ('RECRUITMENT_REVIEW_CARD_REFRESH', 'RECRUITMENT_PUBLIC_STATUS') "
                    "AND NOT EXISTS (SELECT 1 FROM recruitment_applications a WHERE a.id=recruitment_notification_outbox.application_id AND a.guild_id=recruitment_notification_outbox.guild_id AND a.updated_at>=?)) THEN 1 ELSE 0 END"
                )
            suppression = (
                "CASE WHEN last_error LIKE 'Suprimida no canal:%' THEN 1 "
                "WHEN last_error LIKE 'Coalescida sem envio:%' THEN 2 "
                "WHEN last_error LIKE 'Ignorada recuperação automática%' THEN 1 ELSE 0 END"
                if table in {"audit_logs", "recruitment_notification_outbox"}
                else "0"
            )
            claim = (
                "CASE WHEN EXISTS (SELECT 1 FROM audit_delivery_claims c WHERE c.audit_id=audit_logs.id AND c.claimed_at>=?) THEN 1 ELSE 0 END"
                if table == "audit_logs"
                else "0"
            )
            stale = (
                "CASE WHEN updated_at<=? THEN 1 ELSE 0 END"
                if table == "career_notifications"
                else "0"
            )
            sql = (
                f"SELECT {status} AS status, {a} AS attempts, "
                f"{t} AS available_at, {age} AS age_bucket, {suppression} AS suppressed, "
                f"{claim} AS claimed, {stale} AS stale, COUNT(*) AS n FROM {table} WHERE {scope}=? GROUP BY 1,2,3,4,5,6,7"
            )
            params = (
                ((now,) if available else ())
                + (
                    (now - 86_400_000,)
                    if table in {"web_action_outbox", "recruitment_notification_outbox"}
                    else ()
                )
                + ((now - 86_400_000,) if table == "recruitment_notification_outbox" else ())
                + ((now - 300_000,) if table == "audit_logs" else ())
                + ((now - 120_000,) if table == "career_notifications" else ())
                + (guild_id,)
            )
            try:
                rows = await self.database.fetchall(sql, params)
            except sqlite3.OperationalError:
                result[name] = None
                continue
            counts: dict[str, int] = {}
            for row in rows:
                # No available_at column is different from a corrupt legacy date.
                due = (
                    (None if row["available_at"] is None else now + int(row["available_at"]))
                    if available
                    else 0
                )
                state = classify_queue(
                    str(row["status"]), int(row["attempts"] or 0), due, now, limit
                )
                if row["claimed"] and row["status"] in ("PENDING", "FAILED"):
                    state = "processando"
                elif (
                    table == "career_notifications"
                    and row["status"] == "PROCESSING"
                    and row["stale"]
                    and int(row["attempts"] or 0) >= 6
                ):
                    state = "esgotado"
                elif row["suppressed"]:
                    state = "suprimido" if row["suppressed"] == 1 else "coalescido"
                elif row["status"] in ("PENDING", "FAILED") and row["age_bucket"]:
                    state = "legado" if row["age_bucket"] == 2 else "fora da janela"
                elif table == "course_class_notifications" and row["status"] == "FAILED":
                    state = "falhou"
                counts[state] = counts.get(state, 0) + int(row["n"])
            result[name] = counts
        return result

    @staticmethod
    def _receipt_definition(source: str) -> tuple[str, str, str, str]:
        definitions = {
            "medalhas": (
                "activity_milestone_awards",
                "guild_id",
                "discord_id",
                "id, milestone_key, milestone_hours, role_id, role_granted_at, announcement_channel_id, announcement_message_id, announced_at, status, attempts, created_at, updated_at",
            ),
            "carreira": (
                "career_notifications",
                "guild_id",
                "target_discord_id",
                "id, notification_type, status, attempts, delivered_at, channel_message_id, dm_message_id, created_at, updated_at",
            ),
            "orgs": (
                "org_tag_requests",
                "request_guild_id",
                "discord_id",
                "id, request_guild_id, target_guild_id, discord_id, role_id, channel_id, message_id, status, created_at, updated_at, approved_at",
            ),
        }
        if source not in definitions:
            raise ValueError("Fonte inválida")
        return definitions[source]

    async def receipt(
        self, guild_id: int, member_id: int, source: str, receipt_id: int
    ) -> dict | None:
        table, scope, member, fields = self._receipt_definition(source)
        row = await self.database.fetchone(
            f"SELECT {fields} FROM {table} WHERE {scope}=? AND {member}=? AND id=?",
            (guild_id, member_id, receipt_id),
        )
        return dict(row) if row else None

    async def receipts(
        self, guild_id: int, member_id: int, source: str, page: int = 0, size: int = 10
    ) -> tuple[list[dict], bool]:
        size = max(1, min(20, size))
        page = max(0, page)
        table, scope, member, fields = self._receipt_definition(source)
        rows = await self.database.fetchall(
            f"SELECT {fields} FROM {table} WHERE {scope}=? AND {member}=? ORDER BY id DESC LIMIT ? OFFSET ?",
            (guild_id, member_id, size + 1, page * size),
        )
        return [dict(row) for row in rows[:size]], len(rows) > size
