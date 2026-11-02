from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from choque.errors import PermissionDenied
from cogs import delivery_center as ui
from cogs.delivery_center import safe_label


def test_safe_label_limits_discord_text():
    assert len(safe_label("x" * 300)) <= 100
    assert safe_label("")


async def check_verify(monkeypatch, interaction, view):
    key = (interaction.guild.id, view.member_id, view.source, 1)
    view.guild_id, view.selected_key, view.sources = interaction.guild.id, key, {view.source}
    monkeypatch.setattr(
        ui, "service", lambda _: SimpleNamespace(receipt=AsyncMock(return_value=view.selected))
    )
    await ui.verify(interaction, view, key)


@pytest.mark.asyncio
async def test_authorize_rejects_owner_and_rechecks_permissions(monkeypatch):
    class Member:
        id = 9
        roles = []

    monkeypatch.setattr(ui.discord, "Member", Member)
    permissions = SimpleNamespace(has=AsyncMock(return_value=True))
    interaction = SimpleNamespace(
        guild=SimpleNamespace(id=123),
        user=Member(),
        client=SimpleNamespace(services=SimpleNamespace(permissions=permissions)),
    )
    with pytest.raises(PermissionDenied):
        await ui.authorize(interaction, 8, 123)
    assert not permissions.has.await_count
    await ui.authorize(interaction, 9, 123)
    assert permissions.has.await_count == 4
    permissions.has = AsyncMock(side_effect=[True, False])
    with pytest.raises(PermissionDenied):
        await ui.authorize(interaction, 9, 123)


@pytest.mark.asyncio
async def test_components_respect_limits_and_custom_id_lengths():
    view = ui.DeliveryView(1, 2)
    for screen in ("home", "health", "list", "detail"):
        view.screen = screen
        view.sources = {"medalhas", "carreira", "orgs"}
        view.rows = [{"id": n, "status": "FAILED"} for n in range(10)]
        view.rebuild()
        assert len(view.children) <= 25
        assert all(len(item.custom_id) <= 100 for item in view.children)


@pytest.mark.asyncio
async def test_discord_timeout_is_inconclusive_and_does_not_write(monkeypatch):
    guild = SimpleNamespace(id=123, fetch_roles=AsyncMock(side_effect=TimeoutError()))
    followup = SimpleNamespace(send=AsyncMock())
    interaction = SimpleNamespace(guild=guild, followup=followup)
    view = SimpleNamespace(selected={"role_id": 1}, source="medalhas", member_id=2)
    await check_verify(monkeypatch, interaction, view)
    assert "inconclusiva" in followup.send.await_args.args[0]


@pytest.mark.asyncio
async def test_org_completed_message_404_is_expected(monkeypatch):
    class Missing(Exception):
        pass

    monkeypatch.setattr(ui.discord, "NotFound", Missing)
    channel = SimpleNamespace(fetch_message=AsyncMock(side_effect=Missing()))
    guild = SimpleNamespace(id=1, fetch_channel=AsyncMock(return_value=channel))
    followup = SimpleNamespace(send=AsyncMock())
    interaction = SimpleNamespace(
        guild=guild, followup=followup, client=SimpleNamespace(get_guild=lambda _: None)
    )
    view = SimpleNamespace(
        selected={"status": "COMPLETED", "target_guild_id": 2, "channel_id": 3, "message_id": 4},
        source="orgs",
        member_id=5,
    )
    await check_verify(monkeypatch, interaction, view)
    text = followup.send.await_args.args[0]
    assert "removida conforme esperado" in text
    assert "removida conforme esperado" in text


@pytest.mark.asyncio
async def test_org_rejected_does_not_fetch_role(monkeypatch):
    guild = SimpleNamespace(id=1, fetch_roles=AsyncMock(), fetch_channel=AsyncMock())
    followup = SimpleNamespace(send=AsyncMock())
    interaction = SimpleNamespace(guild=guild, followup=followup)
    view = SimpleNamespace(
        selected={"status": "REJECTED", "role_id": 8}, source="orgs", member_id=5
    )
    await check_verify(monkeypatch, interaction, view)
    guild.fetch_roles.assert_not_awaited()
    assert "cargo não é esperado" in followup.send.await_args.args[0]


@pytest.mark.asyncio
async def test_forbidden_is_inconclusive(monkeypatch):
    class Forbidden(Exception):
        pass

    monkeypatch.setattr(ui.discord, "Forbidden", Forbidden)
    guild = SimpleNamespace(id=1, fetch_roles=AsyncMock(side_effect=Forbidden()))
    followup = SimpleNamespace(send=AsyncMock())
    await check_verify(
        monkeypatch,
        SimpleNamespace(guild=guild, followup=followup),
        SimpleNamespace(selected={"role_id": 3}, source="medalhas", member_id=5),
    )
    assert "inconclusiva" in followup.send.await_args.args[0]


@pytest.mark.asyncio
async def test_detail_embed_bounded_and_omits_unknown_data():
    from choque.config import Branding

    view = ui.DeliveryView(1, 2)
    view.screen = "detail"
    view.selected = {"id": 1, "status": "x" * 10000, "last_error": "segredo"}
    interaction = SimpleNamespace(
        client=SimpleNamespace(config=SimpleNamespace(branding=Branding())),
        edit_original_response=AsyncMock(),
    )
    await view.show(interaction)
    embed = interaction.edit_original_response.await_args.kwargs["embed"]
    assert len(embed) <= 6000
    assert "segredo" not in str(embed.to_dict())


@pytest.mark.asyncio
async def test_forged_receipt_index_cannot_open_item(monkeypatch):
    from choque.errors import ValidationError

    view = ui.DeliveryView(1, 2)
    view.rows = [{"id": 1, "status": "DELIVERED"}]
    view.member_id, view.sources = 3, {"medalhas"}
    selector = ui.ReceiptSelect(view.rows, 2, 3, "medalhas", 0)
    view.add_item(selector)
    monkeypatch.setattr(ui.discord.ui.Select, "values", property(lambda self: ["99"]))
    with pytest.raises(ValidationError):
        await selector.callback(SimpleNamespace())
    assert view.selected is None


@pytest.mark.asyncio
async def test_org_cross_guild_role_is_read_only_and_confirmed(monkeypatch):
    target = SimpleNamespace(
        fetch_roles=AsyncMock(return_value=[SimpleNamespace(id=8)]),
        fetch_member=AsyncMock(return_value=SimpleNamespace(roles=[SimpleNamespace(id=8)])),
    )
    message = SimpleNamespace(reactions=[])
    channel = SimpleNamespace(fetch_message=AsyncMock(return_value=message))
    guild = SimpleNamespace(id=1, fetch_channel=AsyncMock(return_value=channel))
    interaction = SimpleNamespace(
        guild=guild,
        client=SimpleNamespace(get_guild=lambda value: target if value == 2 else None),
        followup=SimpleNamespace(send=AsyncMock()),
    )
    view = SimpleNamespace(
        selected={
            "status": "COMPLETED",
            "target_guild_id": 2,
            "role_id": 8,
            "channel_id": 3,
            "message_id": 4,
        },
        source="orgs",
        member_id=5,
    )
    await check_verify(monkeypatch, interaction, view)
    assert "Cargo presente" in interaction.followup.send.await_args.args[0]
    target.fetch_member.assert_awaited_once_with(5)
    guild.fetch_channel.assert_awaited_once_with(3)
    channel.fetch_message.assert_awaited_once_with(4)


@pytest.mark.asyncio
async def test_source_revocation_blocks_existing_detail(monkeypatch):
    view = ui.DeliveryView(9, 123)
    view.screen, view.source = "detail", "medalhas"
    view.selected = {"id": 1}

    async def revoke(*args):
        return {"carreira"}

    monkeypatch.setattr(ui, "authorize", revoke)
    view.show = AsyncMock()
    interaction = SimpleNamespace(response=SimpleNamespace(defer=AsyncMock()))
    assert await view.interaction_check(interaction) is False
    assert view.selected is None and view.rows == [] and view.screen == "home"
    view.show.assert_awaited_once()


@pytest.mark.asyncio
async def test_source_selector_rejects_forged_source(monkeypatch):
    from choque.errors import PermissionDenied

    view = ui.DeliveryView(1, 2)
    view.sources = {"medalhas"}
    selector = ui.SourceSelect(view.sources)
    view.add_item(selector)
    monkeypatch.setattr(ui.discord.ui.Select, "values", property(lambda self: ["orgs"]))
    with pytest.raises(PermissionDenied):
        await selector.callback(SimpleNamespace())


@pytest.mark.asyncio
@pytest.mark.parametrize("changed", ["member", "source", "page"])
async def test_old_receipt_selector_rejects_changed_context(monkeypatch, changed):
    from choque.errors import ValidationError

    view = ui.DeliveryView(1, 2)
    view.member_id, view.source, view.sources = 3, "medalhas", {"medalhas", "carreira"}
    selector = ui.ReceiptSelect([{"id": 9, "status": "PENDING"}], 2, 3, "medalhas", 0)
    view.add_item(selector)
    monkeypatch.setattr(ui.discord.ui.Select, "values", property(lambda self: ["9"]))
    if changed == "member":
        view.member_id = 4
    if changed == "source":
        view.source = "carreira"
    if changed == "page":
        view.page = 1
    with pytest.raises(ValidationError):
        await selector.callback(SimpleNamespace())


@pytest.mark.asyncio
async def test_deleted_receipt_is_not_verified(monkeypatch):
    from choque.errors import ValidationError

    key = (1, 5, "orgs", 9)
    reader = SimpleNamespace(receipt=AsyncMock(return_value=None))
    monkeypatch.setattr(ui, "service", lambda _: reader)
    guild = SimpleNamespace(id=1, fetch_roles=AsyncMock())
    view = SimpleNamespace(
        guild_id=1, member_id=5, source="orgs", sources={"orgs"}, selected_key=key
    )
    with pytest.raises(ValidationError):
        await ui.verify(SimpleNamespace(guild=guild), view, key)
    guild.fetch_roles.assert_not_awaited()


@pytest.mark.asyncio
async def test_verify_uses_fresh_status_and_destination(monkeypatch):
    key = (1, 5, "orgs", 9)
    fresh = {"status": "REJECTED", "role_id": 8, "target_guild_id": 3}
    reader = SimpleNamespace(receipt=AsyncMock(return_value=fresh))
    monkeypatch.setattr(ui, "service", lambda _: reader)
    get_guild = AsyncMock()
    interaction = SimpleNamespace(
        guild=SimpleNamespace(id=1),
        client=SimpleNamespace(get_guild=get_guild),
        followup=SimpleNamespace(send=AsyncMock()),
    )
    view = SimpleNamespace(
        guild_id=1,
        member_id=5,
        source="orgs",
        sources={"orgs"},
        selected_key=key,
        selected={"status": "COMPLETED", "target_guild_id": 2},
    )
    await ui.verify(interaction, view, key)
    get_guild.assert_not_called()
    assert "cargo não é esperado" in interaction.followup.send.await_args.args[0]


@pytest.mark.asyncio
async def test_revoked_source_can_navigate_back(monkeypatch):
    view = ui.DeliveryView(9, 123)
    view.screen, view.source, view.selected = "detail", "medalhas", {"id": 1}

    async def revoke(*args):
        return {"carreira"}

    monkeypatch.setattr(ui, "authorize", revoke)
    interaction = SimpleNamespace(
        response=SimpleNamespace(defer=AsyncMock()), data={"custom_id": "delivery:list:v1"}
    )
    assert await view.interaction_check(interaction)
    assert view.selected is None and view.source == "carreira"


@pytest.mark.asyncio
async def test_grant_details_distinguish_target_and_proof():
    from choque.config import Branding

    view = ui.DeliveryView(1, 2)
    view.screen, view.source = "detail", "medalhas"
    view.selected = {
        "id": 1,
        "status": "PENDING",
        "role_id": 42,
        "role_granted_at": None,
        "announced_at": 1_700_000_000_000,
    }
    interaction = SimpleNamespace(
        client=SimpleNamespace(config=SimpleNamespace(branding=Branding())),
        edit_original_response=AsyncMock(),
    )
    await view.show(interaction)
    description = interaction.edit_original_response.await_args.kwargs["embed"].description
    assert "Cargo previsto" in description and "ainda não registrada" in description
    assert "<t:1700000000:F>" in description


@pytest.mark.asyncio
async def test_verify_uses_changed_target_guild_from_fresh_record(monkeypatch):
    key = (1, 5, "orgs", 9)
    fresh = {"status": "COMPLETED", "role_id": 8, "target_guild_id": 3}
    monkeypatch.setattr(
        ui, "service", lambda _: SimpleNamespace(receipt=AsyncMock(return_value=fresh))
    )
    target = SimpleNamespace(
        fetch_roles=AsyncMock(return_value=[SimpleNamespace(id=8)]),
        fetch_member=AsyncMock(return_value=SimpleNamespace(roles=[])),
    )
    requested = []

    def guild_lookup(guild_id):
        requested.append(guild_id)
        return target

    interaction = SimpleNamespace(
        guild=SimpleNamespace(id=1),
        client=SimpleNamespace(get_guild=guild_lookup),
        followup=SimpleNamespace(send=AsyncMock()),
    )
    view = SimpleNamespace(
        guild_id=1,
        member_id=5,
        source="orgs",
        sources={"orgs"},
        selected_key=key,
        selected={"status": "COMPLETED", "target_guild_id": 2},
    )
    await ui.verify(interaction, view, key)
    assert requested == [3]


@pytest.mark.asyncio
async def test_removed_receipt_cannot_open_details(monkeypatch):
    from choque.errors import ValidationError

    view = ui.DeliveryView(1, 2)
    view.member_id, view.source, view.sources = 3, "medalhas", {"medalhas"}
    selector = ui.ReceiptSelect([{"id": 9, "status": "PENDING"}], 2, 3, "medalhas", 0)
    view.add_item(selector)
    monkeypatch.setattr(ui.discord.ui.Select, "values", property(lambda self: ["9"]))
    reader = SimpleNamespace(receipt=AsyncMock(return_value=None))
    monkeypatch.setattr(ui, "service", lambda _: reader)
    with pytest.raises(ValidationError):
        await selector.callback(SimpleNamespace())
    assert view.selected is None
    reader.receipt.assert_awaited_once_with(2, 3, "medalhas", 9)


@pytest.mark.asyncio
async def test_no_sources_explained_in_home():
    from choque.config import Branding

    view = ui.DeliveryView(1, 2)
    interaction = SimpleNamespace(
        client=SimpleNamespace(config=SimpleNamespace(branding=Branding())),
        edit_original_response=AsyncMock(),
    )
    await view.show(interaction)
    embed = interaction.edit_original_response.await_args.kwargs["embed"]
    assert "não possui acesso" in embed.description
