from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import cogs.personnel_commands as personnel_commands
from choque.errors import NotFoundError


@pytest.mark.asyncio
async def test_registration_decision_acknowledges_discord_before_database_work(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []

    class Response:
        def __init__(self) -> None:
            self.done = False

        async def defer(self, **_: object) -> None:
            self.done = True
            events.append("defer")

        def is_done(self) -> bool:
            return self.done

    class RegistrationGate:
        async def get(self, _: int):
            events.append("database")
            return None

    response = Response()
    interaction = SimpleNamespace(
        response=response,
        client=SimpleNamespace(
            services=SimpleNamespace(registration_gate=RegistrationGate())
        ),
    )

    async def require_permission(_interaction, _permission):
        assert response.is_done() is True
        events.append("permission")
        return SimpleNamespace(guild=SimpleNamespace(id=1))

    monkeypatch.setattr(
        personnel_commands, "require_registration_permission", require_permission
    )
    modal = personnel_commands.GateApprovalModal(999, action="APPROVE")

    with pytest.raises(NotFoundError):
        await modal.on_submit(interaction)

    assert events == ["defer", "permission", "database"]


@pytest.mark.asyncio
async def test_former_member_reentry_requires_high_command_permission(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    permissions: list[str] = []
    guild = SimpleNamespace(id=123, get_member=lambda _: SimpleNamespace(display_name="Pessoa"))
    actor = SimpleNamespace(id=777, guild=guild)

    async def require_permission(_interaction, permission):
        permissions.append(permission)
        return actor

    gate = SimpleNamespace(
        get=AsyncMock(
            return_value={
                "id": 91,
                "guild_id": 123,
                "discord_id": 456,
                "status": "REQUIRES_REVIEW",
                "member_id": 10,
                "conflict_member_id": 10,
                "conflict_code": "FORMER_OR_INACTIVE_MEMBER",
            }
        ),
        reactivate_by_discord_id=AsyncMock(
            return_value={"id": 91, "discord_id": 456, "status": "REGISTERED"}
        ),
    )
    bot = SimpleNamespace(
        services=SimpleNamespace(registration_gate=gate),
        get_cog=lambda _: None,
    )
    interaction = SimpleNamespace(
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
        client=bot,
    )
    monkeypatch.setattr(
        personnel_commands, "require_registration_permission", require_permission
    )
    monkeypatch.setattr(personnel_commands, "get_bot", lambda _: bot)

    modal = personnel_commands.GateApprovalModal(
        91, action="APPROVE", expected_version=4
    )
    await modal.on_submit(interaction)

    assert permissions == ["registration.review", "registration.directory.manage"]
    gate.reactivate_by_discord_id.assert_awaited_once_with(
        123,
        456,
        actor_id=777,
        reason=str(modal.reason),
        expected_version=4,
    )
