from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
import pytest

from choque.config import Branding
from choque.errors import ConflictError, PermissionDenied
from choque.tags import TagService
from cogs.tag_commands import TagRequestCardView

from .conftest import DISCORD_ID, GUILD_ID


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status", ["AGUARDANDO_SET", "ATENDIMENTO_ASSUMIDO", "AGUARDANDO_CONFIRMACAO", "PENDENCIA"]
)
async def test_active_tag_card_exposes_persistent_rejection(status):
    view = TagRequestCardView({"id": 42, "status": status})
    buttons = [button for button in view.children if button.label == "Recusar"]
    assert len(buttons) == 1
    assert buttons[0].custom_id == "choque:tag:card:reject:42:v1"
    assert view.is_persistent()


@pytest.fixture
async def tag_card(service_bundle):
    tags = TagService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    request = await tags.request_tag(GUILD_ID, DISCORD_ID)
    client = discord.Client(intents=discord.Intents.none())
    guild = discord.Guild(
        data={"id": str(GUILD_ID), "name": "Test", "roles": []}, state=client._connection
    )
    member = discord.Member(
        data={
            "user": {"id": "900", "username": "Comando", "discriminator": "0", "avatar": None},
            "roles": [],
            "flags": 0,
        },
        guild=guild,
        state=client._connection,
    )
    granted = {"tag.view.self", "tag.set", "tag.reject"}

    async def has(actor, permission):
        return permission in granted

    bot = SimpleNamespace(
        services=SimpleNamespace(
            tags=tags, permissions=SimpleNamespace(has=has), settings=service_bundle["settings"]
        ),
        config=SimpleNamespace(branding=Branding()),
        get_cog=lambda name: None,
    )
    click = SimpleNamespace(
        client=bot,
        guild=guild,
        user=member,
        response=SimpleNamespace(send_modal=AsyncMock(), send_message=AsyncMock()),
    )
    yield tags, request, click, granted
    await client.close()


@pytest.mark.asyncio
async def test_reject_button_opens_reason_and_persists_audited_decision(tag_card, service_bundle):
    tags, request, click, granted = tag_card
    view = TagRequestCardView(request)
    await tags.claim_request(
        int(request["id"]), responsible_id=900, expected_version=int(request["version"])
    )
    button = next(button for button in view.children if button.label == "Recusar")
    await button.callback(click)
    modal = click.response.send_modal.call_args.args[0]
    assert (await tags.get_request(int(request["id"])))["status"] == "ATENDIMENTO_ASSUMIDO"
    modal.reason._value = "Identidade da organização não conferida"
    await modal.on_submit(click)
    result = await tags.get_request(int(request["id"]))
    assert result["status"] == "RECUSADO"
    assert result["terminal_by"] == 900
    assert result["terminal_reason"] == "Identidade da organização não conferida"
    assert result["terminal_notification_status"] == "PENDING"
    event = await service_bundle["database"].fetchone(
        "SELECT actor_id, reason FROM audit_logs WHERE action='TAG_REQUEST_REJECTED' AND target_id=?",
        (DISCORD_ID,),
    )
    assert event["actor_id"] == 900
    assert event["reason"] == "Identidade da organização não conferida"
    assert TagRequestCardView(result).children == []


@pytest.mark.asyncio
async def test_reject_button_requires_reject_permission_and_modal_rechecks_it(tag_card):
    tags, request, click, granted = tag_card
    view = TagRequestCardView(request)
    granted.remove("tag.reject")
    with pytest.raises(PermissionDenied):
        await view.handle_action(click, "reject")
    click.response.send_modal.assert_not_awaited()
    granted.add("tag.reject")
    await view.handle_action(click, "reject")
    modal = click.response.send_modal.call_args.args[0]
    modal.reason._value = "Motivo informado"
    granted.remove("tag.reject")
    with pytest.raises(PermissionDenied):
        await modal.on_submit(click)
    assert (await tags.get_request(int(request["id"])))["status"] == "AGUARDANDO_SET"


@pytest.mark.asyncio
async def test_stale_card_cannot_reject_completed_request_or_cross_guild(tag_card):
    tags, request, click, granted = tag_card
    view = TagRequestCardView(request)
    click.guild = SimpleNamespace(id=999)
    with pytest.raises(PermissionDenied):
        await view.handle_action(click, "reject")
    click.guild = click.user.guild
    await tags.reject_request(
        int(request["id"]),
        actor_id=900,
        expected_version=int(request["version"]),
        reason="Encerrado",
    )
    with pytest.raises(ConflictError):
        await view.handle_action(click, "reject")
