"""Versioned Command Center mutations for disciplinary measures."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field

from .security import WebActor, authenticate_request, require_permission

router = APIRouter(prefix="/v1/discipline")
Actor = Annotated[WebActor, Depends(authenticate_request)]


class MeasureDecisionBody(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    expected_version: int = Field(ge=1)
    reason: str = Field(min_length=3, max_length=500)


@router.post("/measures/{punishment_id}/fulfill")
async def fulfill_measure(
    request: Request, punishment_id: int, body: MeasureDecisionBody, actor: Actor
):
    require_permission(actor, "discipline.manage")
    result = await request.app.state.services.discipline.fulfill_warning(
        actor.guild_id,
        punishment_id,
        actor.discord_id,
        body.reason,
        expected_version=body.expected_version,
        enqueue_discord_sync=True,
    )
    result["discord_id"] = str(result["discord_id"])
    result["sync_status"] = "PENDING" if result.get("sync_correlation_id") else "NOT_REQUIRED"
    return result


@router.post("/measures/{punishment_id}/revoke")
async def revoke_measure(
    request: Request, punishment_id: int, body: MeasureDecisionBody, actor: Actor
):
    require_permission(actor, "discipline.manage")
    result = await request.app.state.services.personnel.revoke_punishment(
        actor.guild_id,
        punishment_id,
        actor.discord_id,
        body.reason,
        expected_version=body.expected_version,
        enqueue_discord_sync=True,
    )
    result["discord_id"] = str(result["discord_id"])
    result["sync_status"] = "PENDING" if result.get("sync_correlation_id") else "NOT_REQUIRED"
    return result
