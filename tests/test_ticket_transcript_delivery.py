from __future__ import annotations

import asyncio
import hashlib
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from choque.config import Branding
from choque.errors import ChoqueError, ConflictError
from cogs.ticket_commands import TicketCommands

from .conftest import GUILD_ID

ACTOR_ID = 9001
REQUESTER_ID = 7005
ROOM_ID = 8101
ARCHIVE_ID = 8102
BOT_ID = 999


async def _closed_ticket(bundle, *, close_room=False):
    service = bundle["tickets"]
    ticket_id = await service.create(
        GUILD_ID, REQUESTER_ID, "OTHER", {"subject": "Suporte", "details": "Histórico privado"}
    )
    await service.bind_room(GUILD_ID, ticket_id, ROOM_ID)
    ticket = await service.close_by_request(GUILD_ID, ticket_id, ACTOR_ID, "Atendimento finalizado")
    if close_room:
        await service.mark_room_closed(GUILD_ID, ticket_id, ACTOR_ID, "Finalizado")
    return ticket


async def _record_receipt(bundle, ticket, *, transcript_ticket=None):
    service = bundle["tickets"]
    room = await service.room_for_ticket(GUILD_ID, ticket["id"])
    metadata = await service.record_transcript(
        GUILD_ID, transcript_ticket or ticket["id"], ACTOR_ID, "Histórico completo", 1, "Final"
    )
    await service.record_final_transcript_delivery(
        GUILD_ID, ticket["id"], metadata["id"], room["version"], ARCHIVE_ID, 8801, ACTOR_ID
    )
    return room, metadata


async def test_delivery_receipt_persists_and_is_scoped_to_guild_and_closure_version(service_bundle):
    ticket = await _closed_ticket(service_bundle, close_room=True)
    room, transcript = await _record_receipt(service_bundle, ticket)
    service = service_bundle["tickets"]
    receipt = await service.final_transcript_delivery(GUILD_ID, ticket["id"], room["version"])
    assert receipt == {
        "ticket_id": ticket["id"],
        "room_version": room["version"],
        "transcript_id": transcript["id"],
        "channel_id": ARCHIVE_ID,
        "message_id": 8801,
        "sha256": hashlib.sha256("Histórico completo".encode()).hexdigest(),
        "source_last_message_id": None,
    }
    assert (
        await service.final_transcript_delivery(GUILD_ID + 1, ticket["id"], room["version"]) is None
    )
    assert (
        await service.final_transcript_delivery(GUILD_ID, ticket["id"], room["version"] + 1) is None
    )
    stored = await service_bundle["database"].fetchone(
        "SELECT COUNT(*) AS total FROM audit_logs WHERE action='TICKET_TRANSCRIPT_DELIVERED'"
    )
    assert stored["total"] == 1


async def test_delivery_receipt_rejects_transcript_of_another_ticket(service_bundle):
    ticket = await _closed_ticket(service_bundle, close_room=True)
    other_id = await service_bundle["tickets"].create(
        GUILD_ID, REQUESTER_ID + 1, "OTHER", {"subject": "Outro", "details": "Outro histórico"}
    )
    with pytest.raises(ConflictError):
        await _record_receipt(service_bundle, ticket, transcript_ticket=other_id)
    room = await service_bundle["tickets"].room_for_ticket(GUILD_ID, ticket["id"])
    assert (
        await service_bundle["tickets"].final_transcript_delivery(
            GUILD_ID, ticket["id"], room["version"]
        )
        is None
    )


async def test_delivery_receipt_rejects_open_or_reopened_room(service_bundle):
    ticket = await _closed_ticket(service_bundle)
    service = service_bundle["tickets"]
    await service.reopen(GUILD_ID, ticket["id"], ACTOR_ID, "Informações iniciais")
    with pytest.raises(ConflictError):
        await _record_receipt(service_bundle, ticket)
    await service.close_by_request(GUILD_ID, ticket["id"], ACTOR_ID, "Finalizado")
    room, transcript = await _record_receipt(service_bundle, ticket)
    await service.reopen(GUILD_ID, ticket["id"], ACTOR_ID, "Mais informações")
    with pytest.raises(ConflictError):
        await service.record_final_transcript_delivery(
            GUILD_ID, ticket["id"], transcript["id"], room["version"], ARCHIVE_ID, 8802, ACTOR_ID
        )


def _discord_error(kind):
    response = SimpleNamespace(status=403 if kind is discord.Forbidden else 404, reason="Simulated")
    return kind(response, "Discord indisponível")


@pytest.fixture
async def delivery_setup(service_bundle):
    ticket = await _closed_ticket(service_bundle)
    guild = MagicMock(spec=discord.Guild)
    guild.id = GUILD_ID
    default = MagicMock(spec=discord.Role)
    default.id = GUILD_ID
    default.permissions = discord.Permissions.none()
    default.is_default.return_value = True
    bot_member = MagicMock(spec=discord.Member)
    bot_member.id = BOT_ID
    bot_member.bot = True
    bot_member.guild_permissions = discord.Permissions.all()
    bot_member.roles = [default]
    guild.default_role, guild.me = default, bot_member
    guild.roles = [default]
    guild.members = [bot_member]
    guild.get_role.side_effect = lambda role_id: default if role_id == default.id else None

    source = MagicMock(spec=discord.TextChannel)
    source.id, source.guild = ROOM_ID, guild
    source.overwrites = {default: discord.PermissionOverwrite(send_messages=True)}
    source.delete = AsyncMock()
    source.edit = AsyncMock()
    destination = MagicMock(spec=discord.TextChannel)
    destination.id, destination.guild = ARCHIVE_ID, guild
    destination.overwrites = {
        default: discord.PermissionOverwrite(view_channel=False),
        bot_member: discord.PermissionOverwrite(
            view_channel=True, read_message_history=True, send_messages=True, attach_files=True
        ),
    }
    destination.overwrites_for.side_effect = lambda member: destination.overwrites.get(
        member, discord.PermissionOverwrite()
    )
    destination.permissions_for.side_effect = lambda member: (
        discord.Permissions.all() if member is bot_member else discord.Permissions.none()
    )
    channels = {ROOM_ID: source, ARCHIVE_ID: destination}
    guild.get_channel.side_effect = channels.get

    async def fetch_channel(channel_id):
        if channel_id not in channels:
            raise _discord_error(discord.NotFound)
        return channels[channel_id]

    guild.fetch_channel = AsyncMock(side_effect=fetch_channel)
    source.permissions_for.return_value = discord.Permissions.all()
    history_calls = []
    history_indices = list(range(1005))

    def history(**kwargs):
        history_calls.append(kwargs)

        async def messages():
            indices = history_indices[-1:] if kwargs.get("limit") == 1 else history_indices
            for index in indices:
                yield SimpleNamespace(
                    id=2000 + index,
                    created_at=datetime(2026, 1, 1, tzinfo=UTC),
                    author=SimpleNamespace(id=REQUESTER_ID),
                    content=f"Mensagem {index}",
                    attachments=[],
                )

        return messages()

    source.history.side_effect = history
    messages = {}
    uploaded = []
    events = []

    async def send(**kwargs):
        file = kwargs["file"]
        content = file.fp.getvalue()
        uploaded.append(content)
        attachment = SimpleNamespace(filename=file.filename, read=AsyncMock(return_value=content))
        message = SimpleNamespace(
            id=8800 + len(uploaded), author=bot_member, attachments=[attachment]
        )
        messages[message.id] = message
        events.append("upload")
        return message

    destination.send = AsyncMock(side_effect=send)

    async def fetch_message(message_id):
        events.append("verify")
        if message_id not in messages:
            raise _discord_error(discord.NotFound)
        return messages[message_id]

    destination.fetch_message = AsyncMock(side_effect=fetch_message)

    async def delete(**kwargs):
        room = await service_bundle["tickets"].room_for_ticket(GUILD_ID, ticket["id"])
        assert (
            await service_bundle["tickets"].final_transcript_delivery(
                GUILD_ID, ticket["id"], room["version"]
            )
            is not None
        )
        events.append("delete")
        channels.pop(ROOM_ID, None)

    source.delete.side_effect = delete
    cog = TicketCommands.__new__(TicketCommands)
    cog.bot = SimpleNamespace(user=bot_member, config=SimpleNamespace(branding=Branding()))
    cog.services = SimpleNamespace(**service_bundle)
    cog._finalize_locks = {}
    cog._room_locks = {}
    await service_bundle["settings"].set(
        GUILD_ID, "ticket_transcript_channel_id", ARCHIVE_ID, ACTOR_ID
    )
    await service_bundle["settings"].set(
        GUILD_ID, "ticket_archive_mode", "TRANSCRIPT_ONLY", ACTOR_ID
    )
    return SimpleNamespace(
        cog=cog,
        guild=guild,
        ticket=ticket,
        bundle=service_bundle,
        source=source,
        destination=destination,
        channels=channels,
        messages=messages,
        history_calls=history_calls,
        history_indices=history_indices,
        uploaded=uploaded,
        events=events,
        default=default,
    )


async def test_final_history_is_verified_and_receipted_before_room_deleted(delivery_setup):
    s = delivery_setup
    assert await s.cog.archive_ticket_room(s.guild, s.ticket, ACTOR_ID) is True
    assert len(s.uploaded) == 1
    assert b"Mensagem 1004" in s.uploaded[0]
    assert s.history_calls == [{"limit": None, "oldest_first": True}, {"limit": 1}]
    assert s.events.index("verify") < s.events.index("delete")
    assert (await s.bundle["tickets"].room_for_ticket(GUILD_ID, s.ticket["id"]))[
        "status"
    ] == "ARCHIVED"
    s.source.edit.assert_awaited_once()
    edit = s.source.edit.call_args.kwargs
    assert "category" not in edit and "name" not in edit
    assert edit["overwrites"][s.default].send_messages is False


async def test_retry_after_delete_forbidden_reuses_verified_receipt(delivery_setup):
    s = delivery_setup
    original_delete = s.source.delete.side_effect
    s.source.delete.side_effect = _discord_error(discord.Forbidden)
    assert await s.cog.archive_ticket_room(s.guild, s.ticket, ACTOR_ID) is False
    s.source.delete.side_effect = original_delete
    assert await s.cog.archive_ticket_room(s.guild, s.ticket, ACTOR_ID) is True
    assert len(s.uploaded) == 1
    assert sum(call.get("limit") is None for call in s.history_calls) == 1
    assert s.destination.fetch_message.await_count >= 2


@pytest.mark.parametrize("failure", ["upload", "hash", "public", "receipt"])
async def test_finalization_failure_keeps_original_room(delivery_setup, monkeypatch, failure):
    s = delivery_setup
    if failure == "upload":
        s.destination.send.side_effect = _discord_error(discord.Forbidden)
    elif failure == "hash":
        original_send = s.destination.send.side_effect

        async def corrupt_send(**kwargs):
            message = await original_send(**kwargs)
            message.attachments[0].read.return_value = "Conteúdo adulterado".encode()
            return message

        s.destination.send.side_effect = corrupt_send
    elif failure == "public":
        s.destination.overwrites[s.default] = discord.PermissionOverwrite(view_channel=True)
        s.destination.permissions_for.side_effect = lambda member: discord.Permissions.all()
    else:
        monkeypatch.setattr(
            s.bundle["tickets"],
            "record_final_transcript_delivery",
            AsyncMock(side_effect=ConflictError("Falha no recibo")),
        )
    assert await s.cog.archive_ticket_room(s.guild, s.ticket, ACTOR_ID) is False
    if failure == "public":
        s.destination.send.assert_not_awaited()
    else:
        s.destination.send.assert_awaited_once()
    if failure == "receipt":
        s.bundle["tickets"].record_final_transcript_delivery.assert_awaited_once()
    s.source.delete.assert_not_awaited()
    assert ROOM_ID in s.channels
    room = await s.bundle["tickets"].room_for_ticket(GUILD_ID, s.ticket["id"])
    assert room["status"] != "ARCHIVED"
    assert (
        await s.bundle["tickets"].final_transcript_delivery(
            GUILD_ID, s.ticket["id"], room["version"]
        )
        is None
    )


async def test_stale_closure_cannot_delete_reopened_room(delivery_setup):
    s = delivery_setup
    s.source.delete.side_effect = _discord_error(discord.Forbidden)
    assert await s.cog.archive_ticket_room(s.guild, s.ticket, ACTOR_ID) is False
    await s.bundle["tickets"].reopen(GUILD_ID, s.ticket["id"], ACTOR_ID, "Novas informações")
    s.source.delete.reset_mock()
    assert await s.cog.archive_ticket_room(s.guild, s.ticket, ACTOR_ID) is False
    s.source.delete.assert_not_awaited()
    assert len(s.uploaded) == 1
    assert (await s.bundle["tickets"].room_for_ticket(GUILD_ID, s.ticket["id"]))["status"] == "OPEN"


@pytest.mark.parametrize("has_receipt", [False, True])
async def test_missing_room_requires_verified_prior_delivery(delivery_setup, has_receipt):
    s = delivery_setup
    if has_receipt:
        s.source.delete.side_effect = _discord_error(discord.Forbidden)
        assert await s.cog.archive_ticket_room(s.guild, s.ticket, ACTOR_ID) is False
        s.source.delete.reset_mock()
    s.channels.pop(ROOM_ID)
    assert await s.cog.archive_ticket_room(s.guild, s.ticket, ACTOR_ID) is has_receipt
    s.source.delete.assert_not_awaited()
    room = await s.bundle["tickets"].room_for_ticket(GUILD_ID, s.ticket["id"])
    assert (room["status"] == "ARCHIVED") is has_receipt


async def test_concurrent_finalization_delivers_and_deletes_once(delivery_setup):
    s = delivery_setup
    results = await asyncio.gather(
        s.cog.archive_ticket_room(s.guild, s.ticket, ACTOR_ID),
        s.cog.archive_ticket_room(s.guild, s.ticket, ACTOR_ID),
    )
    assert all(results)
    assert len(s.uploaded) == 1
    s.source.delete.assert_awaited_once()


async def test_transcript_message_from_another_author_is_rejected(delivery_setup):
    s = delivery_setup
    s.messages[8801] = SimpleNamespace(
        id=8801,
        author=SimpleNamespace(id=BOT_ID + 1),
        attachments=[
            SimpleNamespace(
                filename=f"ticket-{s.ticket['id']:04d}.txt", read=AsyncMock(return_value=b"x")
            )
        ],
    )
    with pytest.raises(ChoqueError):
        await s.cog._verify_transcript_message(
            s.destination, 8801, hashlib.sha256(b"x").hexdigest(), s.ticket["id"]
        )


@pytest.mark.parametrize("new_message_during_upload", [False, True])
async def test_new_messages_require_updated_transcript_before_deletion(
    delivery_setup, new_message_during_upload
):
    s = delivery_setup
    original_send = s.destination.send.side_effect
    original_delete = s.source.delete.side_effect
    if new_message_during_upload:

        async def send_then_new_message(**kwargs):
            message = await original_send(**kwargs)
            s.history_indices.append(1005)
            return message

        s.destination.send.side_effect = send_then_new_message
    else:
        s.source.delete.side_effect = _discord_error(discord.Forbidden)
    assert await s.cog.archive_ticket_room(s.guild, s.ticket, ACTOR_ID) is False
    assert ROOM_ID in s.channels
    if new_message_during_upload:
        s.source.delete.assert_not_awaited()
    else:
        s.history_indices.append(1005)
    s.destination.send.side_effect = original_send
    s.source.delete.side_effect = original_delete
    assert await s.cog.archive_ticket_room(s.guild, s.ticket, ACTOR_ID) is True
    assert len(s.uploaded) == 2
    assert b"Mensagem 1005" not in s.uploaded[0]
    assert b"Mensagem 1005" in s.uploaded[1]


async def test_private_archive_rejects_common_role_even_if_bot_carries_it(delivery_setup):
    s = delivery_setup
    common_role = MagicMock(spec=discord.Role)
    common_role.id = 45678
    common_role.permissions = discord.Permissions.none()
    common_role.is_default.return_value = False
    common_role.tags = SimpleNamespace(bot_id=None)
    s.guild.roles.append(common_role)
    s.guild.me.roles.append(common_role)
    s.destination.permissions_for.side_effect = lambda member: (
        discord.Permissions.all()
        if member is s.guild.me or member is common_role
        else discord.Permissions.none()
    )
    assert await s.cog.archive_ticket_room(s.guild, s.ticket, ACTOR_ID) is False
    s.destination.send.assert_not_awaited()
    s.source.delete.assert_not_awaited()
