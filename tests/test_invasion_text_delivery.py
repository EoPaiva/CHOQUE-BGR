"""Exercise SDK payload validation, not an AsyncMock of Webhook.send."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import aiohttp
import discord
import pytest
from discord.webhook.async_ import async_context

from cogs import invasion_commands as adapter
from cogs import invasion_ui as ui


class OfflineTransportReached(Exception):
    """Stop only after actual SDK serialization; never perform a network request."""


@pytest.fixture
async def webhook_transport():
    transport = SimpleNamespace(execute_webhook=AsyncMock(side_effect=OfflineTransportReached))
    token = async_context.set(transport)
    async with aiohttp.ClientSession() as session:
        webhook = discord.Webhook(
            {
                "id": "123456789012345678",
                "type": 3,
                "token": "offline-fixture",
                "application_id": "123456789012345678",
            },
            session=session,
            state=SimpleNamespace(),
        )
        try:
            yield webhook, transport.execute_webhook
        finally:
            async_context.reset(token)


def sent_payload(send):
    kwargs = send.call_args.kwargs
    if kwargs["payload"] is not None:
        return kwargs["payload"]
    return json.loads(next(part["value"] for part in kwargs["multipart"] if part["name"] == "payload_json"))


async def test_real_sdk_rejects_explicit_none_before_transport(webhook_transport):
    webhook, send = webhook_transport
    with pytest.raises(TypeError, match="not NoneType"):
        await webhook.send("Instruções", ephemeral=True, view=None)
    send.assert_not_awaited()


@pytest.mark.parametrize("length", [20, 1900, 1901])
@pytest.mark.parametrize("with_view", [False, True])
async def test_text_delivery_uses_valid_sdk_payload(webhook_transport, length, with_view):
    webhook, send = webhook_transport
    view = discord.ui.View(timeout=300) if with_view else None
    if view is not None:
        view.add_item(discord.ui.Button(label="Continuar"))
    text = "a" * length
    with pytest.raises(OfflineTransportReached):
        await adapter.send_text(SimpleNamespace(followup=webhook), text, view=view)
    send.assert_awaited_once()
    payload = sent_payload(send)
    assert payload["flags"] & 64  # Ephemeral remains private.
    assert payload["allowed_mentions"]["parse"] == []
    assert send.call_args.kwargs["with_components"] is with_view
    assert bool(payload.get("components")) is with_view
    if length <= 1900:
        assert payload["content"] == text
        assert not send.call_args.kwargs["files"]
    else:
        assert payload["content"] == "Relatório privado em anexo."
        file = send.call_args.kwargs["files"][0]
        assert file.filename == "operacao.txt"
        assert file.fp.getvalue() == text.encode()


async def test_send_real_photo_button_reaches_sdk_transport(webhook_transport, monkeypatch):
    webhook, send = webhook_transport
    click = SimpleNamespace(response=SimpleNamespace(defer=AsyncMock()), followup=webhook)
    monkeypatch.setattr(ui, "live_member", AsyncMock())
    view = ui.TemplateActions(1, {"id": 1, "name": "CDD"}, [], {"code": "P2"})
    button = next(item for item in view.children if item.label == "Enviar foto real")
    with pytest.raises(OfflineTransportReached):
        await button.callback(click)
    click.response.defer.assert_awaited_once_with(ephemeral=True)
    payload = sent_payload(send)
    assert "foto CDD" in payload["content"]
    assert "PNG/JPEG/WEBP" in payload["content"]
    assert payload["flags"] & 64
    assert not payload.get("components")
