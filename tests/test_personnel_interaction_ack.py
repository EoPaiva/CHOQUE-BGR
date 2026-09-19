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


@pytest.mark.asyncio
async def test_direct_registration_reactivation_requires_literal_and_syncs_member(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = SimpleNamespace(id=456)
    guild = SimpleNamespace(id=123, get_member=lambda discord_id: target if discord_id == 456 else None)
    actor = SimpleNamespace(id=777, guild=guild)
    permissions: list[str] = []

    async def require_permission(_interaction, permission):
        permissions.append(permission)
        return actor

    detail = {
        "id": 91,
        "guild_id": 123,
        "discord_id": 456,
        "status": "REGISTERED",
        "mta_nick": "Membro",
        "bgr_id": "456",
        "rank_name": "Soldado",
        "unit": None,
        "member_status": "ACTIVE",
        "access_tier": "MEMBER",
        "sync_status": "SYNCED",
        "member_id": 10,
        "conflict_code": None,
        "version": 5,
    }
    gate = SimpleNamespace(
        reactivate_by_discord_id=AsyncMock(
            return_value={"id": 91, "discord_id": 456, "status": "REGISTERED"}
        ),
        directory_record=AsyncMock(return_value=detail),
    )
    gate_cog = SimpleNamespace(sync_member_access=AsyncMock(return_value=True))
    bot = SimpleNamespace(
        config=SimpleNamespace(branding=SimpleNamespace()),
        services=SimpleNamespace(registration_gate=gate),
        get_cog=lambda name: gate_cog if name == "RegistrationGateSystem" else None,
    )
    interaction = SimpleNamespace(
        response=SimpleNamespace(defer=AsyncMock()),
        edit_original_response=AsyncMock(),
        client=bot,
    )
    monkeypatch.setattr(personnel_commands, "require_registration_permission", require_permission)
    monkeypatch.setattr(personnel_commands, "get_bot", lambda _: bot)
    monkeypatch.setattr(
        personnel_commands,
        "build_registration_directory_record_embed",
        lambda _bot, _detail: "record-embed",
    )

    modal = personnel_commands.RegistrationReactivationModal()
    modal.discord_id._value = "456"
    modal.reason._value = "Retorno autorizado pelo Alto Comando"
    modal.confirmation._value = "REATIVAR"
    await modal.on_submit(interaction)

    assert permissions == ["registration.directory.manage"]
    gate.reactivate_by_discord_id.assert_awaited_once_with(
        123,
        456,
        actor_id=777,
        reason="Retorno autorizado pelo Alto Comando",
    )
    gate_cog.sync_member_access.assert_awaited_once_with(target, gate.reactivate_by_discord_id.return_value, actor_id=777)
    interaction.edit_original_response.assert_awaited_once()
