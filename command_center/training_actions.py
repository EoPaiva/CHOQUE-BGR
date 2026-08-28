"""Versioned Command Center mutations for course applications."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field

from .security import WebActor, authenticate_request, require_permission

router = APIRouter(prefix="/v1/trainings")
Actor = Annotated[WebActor, Depends(authenticate_request)]


class CourseDecisionBody(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    approved: bool
    expected_version: int = Field(ge=1)
    reason: str = Field(min_length=3, max_length=500)


@router.post("/applications/{application_id}/decision")
async def decide_course_application(
    request: Request, application_id: int, body: CourseDecisionBody, actor: Actor
):
    require_permission(actor, "training.manage")
    result = await request.app.state.services.training.decide_course_application(
        actor.guild_id,
        application_id,
        actor.discord_id,
        approved=body.approved,
        reason=body.reason,
        expected_version=body.expected_version,
    )
    result["discord_id"] = str(result["discord_id"])
    result["sync_status"] = "NOT_REQUIRED"
    return result
