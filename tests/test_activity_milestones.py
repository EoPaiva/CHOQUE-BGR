from __future__ import annotations

import pytest

from choque.activity import ACTIVITY_MILESTONE_MS, ActivityService

from .conftest import CALL_A, DISCORD_ID, GUILD_ID


@pytest.mark.asyncio
async def test_100_hour_milestone_is_persisted_once_and_is_idempotent(service_bundle) -> None:
    shifts = service_bundle["shifts"]
    clock = service_bundle["clock"]
    activity: ActivityService = service_bundle["activity"]

    await shifts.start_shift(
        GUILD_ID,
        DISCORD_ID,
        CALL_A,
        has_authorized_role=True,
        actor_id=DISCORD_ID,
    )
    clock.advance(ACTIVITY_MILESTONE_MS)
    await shifts.stop_shift(GUILD_ID, DISCORD_ID, actor_id=DISCORD_ID)

    first = await activity.register_milestone_award(GUILD_ID, DISCORD_ID)
    second = await activity.register_milestone_award(GUILD_ID, DISCORD_ID)

    assert first is not None
    assert first["milestone_key"] == "HOURS_100"
    assert int(first["total_ms"]) >= ACTIVITY_MILESTONE_MS
    assert second is not None
    assert int(second["id"]) == int(first["id"])
    count = await service_bundle["database"].fetchone(
        "SELECT COUNT(*) AS total FROM activity_milestone_awards WHERE guild_id=? AND discord_id=?",
        (GUILD_ID, DISCORD_ID),
    )
    assert int(count["total"]) == 1


@pytest.mark.asyncio
async def test_milestone_candidates_use_only_non_dismissed_members(service_bundle) -> None:
    activity: ActivityService = service_bundle["activity"]
    database = service_bundle["database"]
    candidates = await activity.milestone_candidates(GUILD_ID)
    assert candidates == []

    await database.execute(
        "UPDATE members SET status='DISMISSED' WHERE guild_id=? AND discord_id=?",
        (GUILD_ID, DISCORD_ID),
    )
    assert await activity.milestone_candidates(GUILD_ID) == []
