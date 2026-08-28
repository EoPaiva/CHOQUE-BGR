"""Authenticated ticket queue and dossier contracts for the Command Center."""

from __future__ import annotations

import json
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from choque.tickets import sanitize_transcript_content

from .security import WebActor, authenticate_request, require_permission

router = APIRouter(prefix="/v1/tickets")
Actor = Annotated[WebActor, Depends(authenticate_request)]

TicketStatus = Literal[
    "ACTIVE", "ALL", "PENDING", "IN_REVIEW", "APPROVED", "REJECTED", "CANCELLED", "CLOSED"
]
TicketType = Literal["CANDIDACY", "TRANSFER", "REPORT", "OTHER"]
TicketPriority = Literal["LOW", "NORMAL", "HIGH", "URGENT"]


class TicketVersionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1, strict=True)


class TicketPriorityBody(TicketVersionBody):
    priority: TicketPriority


class TicketReasonBody(TicketVersionBody):
    reason: str = Field(min_length=3, max_length=500)


def snowflake(value: object) -> str | None:
    return str(int(value)) if value is not None else None


def _safe_payload(ticket_type: str, raw: object) -> dict[str, object]:
    try:
        payload = json.loads(str(raw or "{}"))
    except (TypeError, ValueError):
        payload = {}
    if not isinstance(payload, dict):
        return {}
    allowed = {
        "CANDIDACY": ("mta_nick", "character_id", "age", "availability", "motivation"),
        "TRANSFER": (
            "mta_nick",
            "character_id",
            "origin_organization",
            "origin_rank",
            "motivation",
        ),
        "REPORT": ("details", "evidence"),
        "OTHER": ("subject", "details", "evidence"),
    }[ticket_type]
    result: dict[str, object] = {}
    for key in allowed:
        value = payload.get(key)
        if isinstance(value, str):
            result[key] = sanitize_transcript_content(value).strip()
        elif isinstance(value, int | float) and not isinstance(value, bool):
            result[key] = value
    return result


def _queue_item(row) -> dict[str, object]:
    return {
        "id": int(row["id"]),
        "ticket_type": row["ticket_type"],
        "status": row["status"],
        "priority": row["priority"],
        "requester_id": snowflake(row["discord_id"]),
        "subject_id": snowflake(row["subject_discord_id"]),
        "claimed_by": snowflake(row["claimed_by"]),
        "submitted_at": row["submitted_at"],
        "updated_at": row["updated_at"],
        "room": {
            "status": row["room_status"],
            "channel_id": snowflake(row["channel_id"]),
        }
        if row["room_status"] is not None
        else None,
        "transfer_protocol": row["transfer_protocol"],
    }


def _history(rows) -> tuple[list[dict[str, object]], bool]:
    has_more = len(rows) > 100
    result: list[dict[str, object]] = []
    for event in reversed(rows[:100]):
        try:
            metadata = json.loads(event["metadata_json"] or "{}")
        except (TypeError, ValueError):
            metadata = {}
        reason = metadata.get("reason") if isinstance(metadata, dict) else None
        result.append(
            {
                "id": int(event["id"]),
                "event_type": event["event_type"],
                "actor_id": snowflake(event["actor_id"]),
                "created_at": event["created_at"],
                "reason": reason if isinstance(reason, str) else None,
            }
        )
    return result, has_more


@router.get("")
async def queue(
    request: Request,
    actor: Actor,
    status: TicketStatus = "ACTIVE",
    ticket_type: TicketType | None = None,
    priority: TicketPriority | None = None,
    claimed: bool | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
):
    require_permission(actor, "ticket.view")
    params: list[object] = [actor.guild_id]
    where: list[str] = []
    if status == "ACTIVE":
        where.append("ticket.status IN ('PENDING','IN_REVIEW')")
    elif status != "ALL":
        where.append("ticket.status=?")
        params.append(status)
    if ticket_type is not None:
        where.append("ticket.ticket_type=?")
        params.append(ticket_type)
    if priority is not None:
        where.append("ticket.priority=?")
        params.append(priority)
    if claimed is True:
        where.append("ticket.claimed_by IS NOT NULL")
    elif claimed is False:
        where.append("ticket.claimed_by IS NULL")
    clause = " AND " + " AND ".join(where) if where else ""
    rows = await request.app.state.services.database.fetchall(
        """
        SELECT ticket.id, ticket.ticket_type, ticket.status, ticket.priority,
               ticket.discord_id, ticket.subject_discord_id, ticket.claimed_by,
               ticket.submitted_at, ticket.updated_at,
               room.status AS room_status, room.channel_id,
               transfer.protocol AS transfer_protocol
        FROM service_tickets AS ticket
        LEFT JOIN ticket_rooms AS room
          ON room.guild_id=ticket.guild_id AND room.ticket_id=ticket.id
        LEFT JOIN transfer_cases AS transfer
          ON transfer.guild_id=ticket.guild_id AND transfer.ticket_id=ticket.id
        WHERE ticket.guild_id=?"""
        + clause
        + """
        ORDER BY CASE ticket.priority
                   WHEN 'URGENT' THEN 0 WHEN 'HIGH' THEN 1
                   WHEN 'NORMAL' THEN 2 ELSE 3 END,
                 ticket.submitted_at ASC, ticket.id ASC LIMIT ?
        """,
        (*params, limit + 1),
    )
    return {
        "items": [_queue_item(row) for row in rows[:limit]],
        "limit": limit,
        "has_more": len(rows) > limit,
        "filter": {
            "status": status,
            "ticket_type": ticket_type,
            "priority": priority,
            "claimed": claimed,
        },
    }


@router.get("/{ticket_id}")
async def dossier(request: Request, ticket_id: int, actor: Actor):
    require_permission(actor, "ticket.view")
    services = request.app.state.services
    ticket = await services.tickets.get(actor.guild_id, ticket_id)
    room = await services.tickets.room_for_ticket(actor.guild_id, ticket_id)
    participants = await services.tickets.participants(actor.guild_id, ticket_id)
    events = await services.tickets.operation_history(actor.guild_id, ticket_id, limit=101)
    history, history_has_more = _history(events)
    transcripts = await services.database.fetchall(
        """
        SELECT id, generated_by, reason, message_count, format_version, created_at
        FROM ticket_transcripts
        WHERE guild_id=? AND ticket_id=? ORDER BY created_at DESC, id DESC LIMIT 101
        """,
        (actor.guild_id, ticket_id),
    )
    transfer = None
    if ticket["ticket_type"] == "TRANSFER":
        transfer_row = await services.tickets.transfer_case_for_ticket(actor.guild_id, ticket_id)
        transfer = {
            "protocol": transfer_row["protocol"],
            "status": transfer_row["status"],
            "approved_rank": {
                "id": transfer_row["approved_rank_id"],
                "name": transfer_row["approved_rank_name"],
                "level": transfer_row["approved_rank_level"],
            }
            if transfer_row["approved_rank_id"] is not None
            else None,
        }
    return {
        "id": int(ticket["id"]),
        "ticket_type": ticket["ticket_type"],
        "status": ticket["status"],
        "priority": ticket["priority"],
        "version": int(ticket["version"]),
        "requester_id": snowflake(ticket["discord_id"]),
        "subject_id": snowflake(ticket["subject_discord_id"]),
        "claimed_by": snowflake(ticket["claimed_by"]),
        "claimed_at": ticket["claimed_at"],
        "reviewed_by": snowflake(ticket["reviewed_by"]),
        "reviewed_at": ticket["reviewed_at"],
        "review_reason": ticket["review_reason"],
        "submitted_at": ticket["submitted_at"],
        "updated_at": ticket["updated_at"],
        "payload": _safe_payload(str(ticket["ticket_type"]), ticket["payload_json"]),
        "room": {
            "status": room["status"],
            "channel_id": snowflake(room["channel_id"]),
            "control_message_id": snowflake(room["control_message_id"]),
            "active_category_id": snowflake(room["active_category_id"]),
            "archive_category_id": snowflake(room["archive_category_id"]),
            "responsible_role_id": snowflake(room["responsible_role_id"]),
            "closed_at": room["closed_at"],
            "close_reason": room["close_reason"],
            "reopened_at": room["reopened_at"],
        }
        if room
        else None,
        "participants": [
            {
                "discord_id": snowflake(row["discord_id"]),
                "added_by": snowflake(row["added_by"]),
                "added_at": row["added_at"],
            }
            for row in participants
        ],
        "history": history,
        "history_has_more": history_has_more,
        "transcripts": [
            {
                "id": int(row["id"]),
                "generated_by": snowflake(row["generated_by"]),
                "reason": row["reason"],
                "message_count": int(row["message_count"]),
                "format_version": row["format_version"],
                "created_at": row["created_at"],
            }
            for row in transcripts[:100]
        ],
        "transcripts_has_more": len(transcripts) > 100,
        "transfer": transfer,
    }


@router.post("/{ticket_id}/claim")
async def claim(request: Request, ticket_id: int, body: TicketVersionBody, actor: Actor):
    require_permission(actor, "ticket.review")
    ticket = await request.app.state.services.tickets.claim(
        actor.guild_id, ticket_id, actor.discord_id, expected_version=body.expected_version
    )
    return {"id": int(ticket["id"]), "status": ticket["status"], "version": int(ticket["version"])}


@router.post("/{ticket_id}/release")
async def release(request: Request, ticket_id: int, body: TicketVersionBody, actor: Actor):
    require_permission(actor, "ticket.review")
    ticket = await request.app.state.services.tickets.release(
        actor.guild_id, ticket_id, actor.discord_id, expected_version=body.expected_version
    )
    return {"id": int(ticket["id"]), "status": ticket["status"], "version": int(ticket["version"])}


@router.post("/{ticket_id}/priority")
async def priority(request: Request, ticket_id: int, body: TicketPriorityBody, actor: Actor):
    require_permission(actor, "ticket.review")
    ticket = await request.app.state.services.tickets.set_priority(
        actor.guild_id, ticket_id, actor.discord_id, body.priority,
        expected_version=body.expected_version,
    )
    return {"id": int(ticket["id"]), "priority": ticket["priority"], "version": int(ticket["version"])}


@router.post("/{ticket_id}/close")
async def close(request: Request, ticket_id: int, body: TicketReasonBody, actor: Actor):
    require_permission(actor, "ticket.review")
    ticket = await request.app.state.services.tickets.close_by_request(
        actor.guild_id, ticket_id, actor.discord_id, body.reason,
        expected_version=body.expected_version,
    )
    return {"id": int(ticket["id"]), "status": ticket["status"], "version": int(ticket["version"])}


@router.post("/{ticket_id}/reopen")
async def reopen(request: Request, ticket_id: int, body: TicketReasonBody, actor: Actor):
    require_permission(actor, "ticket.review")
    ticket = await request.app.state.services.tickets.reopen(
        actor.guild_id, ticket_id, actor.discord_id, body.reason,
        expected_version=body.expected_version,
    )
    return {"id": int(ticket["id"]), "status": ticket["status"], "version": int(ticket["version"])}
