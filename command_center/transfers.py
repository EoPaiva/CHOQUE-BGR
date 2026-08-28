"""Minimal, versioned command contract for the two transfer decisions."""

from __future__ import annotations

import json
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from choque.errors import ConflictError, NotFoundError

from .security import WebActor, authenticate_request, require_permission

router = APIRouter(prefix="/v1/transfers")
Actor = Annotated[WebActor, Depends(authenticate_request)]
TransferFilter = Literal[
    "ACTIVE", "ALL", "PENDING", "APPROVED", "REJECTED", "APPLIED", "CANCELLED", "LEGACY_APPROVED"
]


class RegistrationDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    expected_version: int = Field(ge=1, strict=True)
    approved: bool = Field(strict=True)
    reason: str = Field(min_length=3, max_length=500)


class TransferDecision(RegistrationDecision):
    approved_rank_id: int | None = Field(default=None, ge=1, strict=True)


def require_read(actor: WebActor) -> None:
    if not (actor.can("ticket.review") or actor.can("recruitment.review")):
        raise HTTPException(403, "Permissão insuficiente para consultar transferências.")


# Keep canonical application linkage on transfer_cases: ticket linkage may refer
# to a previous round after a reopen. All joins are constrained to the same guild.
CASE_QUERY = """
    SELECT transfer.*, ticket.status AS ticket_status, ticket.claimed_by,
           rank.name AS approved_rank_name, rank.level AS approved_rank_level,
           application.status AS registration_status,
           application.review_reason AS registration_reason,
           application.reviewed_by AS registration_reviewed_by,
           application.reviewed_at AS registration_reviewed_at
    FROM transfer_cases AS transfer
    JOIN service_tickets AS ticket
      ON ticket.id=transfer.ticket_id AND ticket.guild_id=transfer.guild_id
    LEFT JOIN ranks AS rank
      ON rank.id=transfer.approved_rank_id AND rank.guild_id=transfer.guild_id
    LEFT JOIN member_applications AS application
      ON application.id=transfer.member_application_id AND application.guild_id=transfer.guild_id
    WHERE transfer.guild_id=?
"""


def snowflake(value):
    return str(int(value)) if value is not None else None


def snapshot_fields(row):
    try:
        snapshot = json.loads(row["request_snapshot_json"])
    except (ValueError, TypeError):
        snapshot = {}
    if not isinstance(snapshot, dict):
        snapshot = {}
    return {
        key: snapshot[key] if isinstance(snapshot.get(key), str) else None
        for key in ("mta_nick", "character_id", "origin_organization", "origin_rank", "motivation")
    }


def summary(row):
    fields = snapshot_fields(row)
    return {
        "ticket_id": row["ticket_id"],
        "protocol": row["protocol"],
        "requester_id": snowflake(row["requester_id"]),
        "mta_nick": fields["mta_nick"],
        "origin_organization": fields["origin_organization"],
        "origin_rank": fields["origin_rank"],
        "status": row["status"],
        "assigned_to": snowflake(row["claimed_by"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


@router.get("")
async def queue(
    request: Request,
    actor: Actor,
    status: TransferFilter = "ACTIVE",
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
):
    require_read(actor)
    params: list[object] = [actor.guild_id]
    where = ""
    if status == "ACTIVE":
        where = " AND transfer.status IN ('PENDING','APPROVED')"
    elif status != "ALL":
        where = " AND transfer.status=?"
        params.append(status)
    rows = await request.app.state.services.database.fetchall(
        CASE_QUERY + where + " ORDER BY transfer.created_at DESC, transfer.id DESC LIMIT ?",
        (*params, limit + 1),
    )
    return {
        "items": [summary(row) for row in rows[:limit]],
        "limit": limit,
        "has_more": len(rows) > limit,
        "filter": status,
    }


@router.get("/{ticket_id}")
async def dossier(request: Request, ticket_id: int, actor: Actor):
    require_read(actor)
    services = request.app.state.services
    row = await services.database.fetchone(
        CASE_QUERY + " AND transfer.ticket_id=?", (actor.guild_id, ticket_id)
    )
    if not row:
        raise NotFoundError("Protocolo de transferência não encontrado.")
    events = await services.database.fetchall(
        """SELECT id, event_type, actor_id, metadata_json, created_at FROM transfer_case_events
           WHERE guild_id=? AND transfer_case_id=? ORDER BY created_at DESC, id DESC LIMIT 101""",
        (actor.guild_id, row["id"]),
    )
    history = []
    for event in reversed(events[:100]):
        try:
            metadata = json.loads(event["metadata_json"])
        except (ValueError, TypeError):
            metadata = {}
        reason = metadata.get("reason") if isinstance(metadata, dict) else None
        history.append(
            {
                "id": event["id"],
                "event_type": event["event_type"],
                "actor_id": snowflake(event["actor_id"]),
                "created_at": event["created_at"],
                "reason": reason if isinstance(reason, str) else None,
            }
        )
    ranks = (
        await services.tickets.transfer_rank_options(actor.guild_id)
        if row["status"] == "PENDING" and actor.can("ticket.review")
        else []
    )
    return {
        **summary(row),
        **snapshot_fields(row),
        "version": row["version"],
        "ticket_status": row["ticket_status"],
        "approved_rank": {
            "id": row["approved_rank_id"],
            "name": row["approved_rank_name"],
            "level": row["approved_rank_level"],
        }
        if row["approved_rank_id"]
        else None,
        "max_rank_level_snapshot": row["max_rank_level_snapshot"],
        "decided_by": snowflake(row["decided_by"]),
        "decided_at": row["decided_at"],
        "decision_reason": row["decision_reason"],
        "applied_by": snowflake(row["applied_by"]),
        "applied_at": row["applied_at"],
        "registration": {
            "status": row["registration_status"],
            "reason": row["registration_reason"],
            "reviewed_by": snowflake(row["registration_reviewed_by"]),
            "reviewed_at": row["registration_reviewed_at"],
        }
        if row["registration_status"]
        else None,
        "rank_options": [{key: rank[key] for key in ("id", "name", "level")} for rank in ranks],
        "history": history,
        "history_has_more": len(events) > 100,
    }


@router.post("/{ticket_id}/decision")
async def decide(request: Request, ticket_id: int, body: TransferDecision, actor: Actor):
    require_permission(actor, "ticket.review")
    await request.app.state.services.tickets.decide_transfer(
        actor.guild_id,
        ticket_id,
        actor.discord_id,
        approved=body.approved,
        reason=body.reason,
        approved_rank_id=body.approved_rank_id,
        expected_version=body.expected_version,
    )
    return {"status": "APPROVED" if body.approved else "REJECTED"}


@router.post("/{ticket_id}/registration-decision")
async def decide_registration(
    request: Request, ticket_id: int, body: RegistrationDecision, actor: Actor
):
    require_permission(actor, "recruitment.review")
    services = request.app.state.services
    case = await services.tickets.transfer_case_for_ticket(actor.guild_id, ticket_id)
    if case["status"] != "APPROVED" or case["member_application_id"] is None:
        raise ConflictError("O protocolo não aguarda a aprovação do cadastro.")
    application = await services.members.get_application(int(case["member_application_id"]))
    if not application or application["guild_id"] != actor.guild_id:
        raise NotFoundError("Cadastro do protocolo não encontrado.")
    await services.members.review_application(
        int(application["id"]),
        actor.discord_id,
        body.approved,
        body.reason,
        str(application["mta_nick"]),
        enqueue_discord_sync=body.approved,
        transfer_ticket_id=ticket_id,
        expected_transfer_version=body.expected_version,
        expected_guild_id=actor.guild_id,
    )
    return {"status": "APPLIED" if body.approved else "CANCELLED"}
