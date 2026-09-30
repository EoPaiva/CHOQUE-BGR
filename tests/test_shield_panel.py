from __future__ import annotations

from types import SimpleNamespace

import pytest

from cogs.shield_panel import ShieldConfirmationView, ShieldIncidentView, ShieldPanelView


class FakeResponse:
    def __init__(self) -> None:
        self.sent: list[tuple[str, dict]] = []
        self.edited: list[dict] = []

    async def send_message(self, content: str, **kwargs) -> None:
        self.sent.append((content, kwargs))

    async def edit_message(self, **kwargs) -> None:
        self.edited.append(kwargs)


class FakeController:
    def __init__(self) -> None:
        self.calls: list[tuple[object, str, int | None]] = []

    async def handle_action(self, interaction, action: str, incident_id: int | None = None):
        self.calls.append((interaction, action, incident_id))


def interaction(user_id: int = 42):
    return SimpleNamespace(user=SimpleNamespace(id=user_id), response=FakeResponse())


def button(view, custom_id: str):
    return next(item for item in view.children if item.custom_id == custom_id)


@pytest.mark.asyncio
async def test_panel_is_persistent_and_delegates_every_action():
    controller = FakeController()
    view = ShieldPanelView(controller)
    assert view.is_persistent()
    for action in ("raid_toggle", "quarantines", "history", "settings"):
        clicked = interaction()
        await button(view, f"shield:v1:panel:{action}").callback(clicked)
        assert controller.calls[-1] == (clicked, action, None)
    assert len(controller.calls) == 4


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ("release", "false_positive", "ban"))
async def test_incident_mutation_requires_actor_bound_ephemeral_confirmation(action: str):
    controller = FakeController()
    incident = ShieldIncidentView(controller, incident_id=17)
    assert incident.is_persistent()
    opened = interaction(user_id=42)
    await button(incident, f"shield:v1:incident:{action}").callback(opened)

    assert controller.calls == []
    assert len(opened.response.sent) == 1
    _, payload = opened.response.sent[0]
    assert payload["ephemeral"] is True
    confirmation = payload["view"]
    assert isinstance(confirmation, ShieldConfirmationView)
    assert confirmation.timeout == 120

    stranger = interaction(user_id=43)
    assert await confirmation.interaction_check(stranger) is False
    assert stranger.response.sent[0][1]["ephemeral"] is True
    assert controller.calls == []

    confirmed = interaction(user_id=42)
    assert await confirmation.interaction_check(confirmed) is True
    confirm_button = next(item for item in confirmation.children if item.label == "Confirmar")
    await confirm_button.callback(confirmed)
    assert controller.calls == [(confirmed, action, 17)]

    repeated = interaction(user_id=42)
    await confirm_button.callback(repeated)
    assert controller.calls == [(confirmed, action, 17)]
    assert repeated.response.sent[0][1]["ephemeral"] is True

    cancel_after_submission = interaction(user_id=42)
    cancel_button = next(item for item in confirmation.children if item.label == "Cancelar")
    await cancel_button.callback(cancel_after_submission)
    assert cancel_after_submission.response.edited == []
    assert cancel_after_submission.response.sent[0][1]["ephemeral"] is True


@pytest.mark.asyncio
async def test_evidence_delegates_incident_id_without_confirmation():
    controller = FakeController()
    view = ShieldIncidentView(controller, incident_id=9)
    clicked = interaction()
    await button(view, "shield:v1:incident:evidence").callback(clicked)
    assert controller.calls == [(clicked, "evidence", 9)]


@pytest.mark.asyncio
async def test_cancel_does_not_call_controller():
    controller = FakeController()
    view = ShieldConfirmationView(controller, "ban", 9, 42)
    clicked = interaction()
    cancel_button = next(item for item in view.children if item.label == "Cancelar")
    await cancel_button.callback(clicked)
    assert controller.calls == []
    assert clicked.response.edited[0]["view"] is None


def test_confirmation_rejects_unsupported_action_and_invalid_incident():
    controller = FakeController()
    with pytest.raises(ValueError):
        ShieldIncidentView(controller, incident_id=0)
    with pytest.raises(ValueError):
        ShieldConfirmationView(controller, "raid_toggle", 1, 42)
