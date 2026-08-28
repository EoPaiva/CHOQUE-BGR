from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import discord
import pytest

import choque.database as database_module
import cogs.career_publication_delivery as delivery_module
import cogs.career_publication_ui as ui
from choque.career_publications import include_public_reason
from choque.config import Branding
from choque.database import Database
from choque.errors import ConflictError, NotFoundError, PermissionDenied, ValidationError
from choque.models import PersonnelActionType
from cogs.career_commands import CareerCommands
from cogs.career_publication_delivery import CareerPublicationDelivery

from .conftest import DISCORD_ID, GUILD_ID
from .test_personnel import seed_ranks


async def promotion(bundle):
    ranks = await seed_ranks(bundle)
    result = await bundle["personnel"].change_rank_to(
        GUILD_ID,
        DISCORD_ID,
        ranks[1],
        PersonnelActionType.PROMOTION,
        999,
        "Motivo privado",
    )
    return ranks, result


@pytest.mark.asyncio
async def test_correction_reversal_preserve_history_and_enqueue_canonical_sync(service_bundle):
    ranks, first = await promotion(service_bundle)
    personnel = service_bundle["personnel"]
    corrected = await personnel.change_rank_to(
        GUILD_ID,
        DISCORD_ID,
        ranks[2],
        PersonnelActionType.PROMOTION,
        999,
        "Corrigir destino",
        movement_kind="CORRECTION",
        related_action_id=first["action_id"],
        enqueue_discord_sync=True,
    )
    reversed_result = await personnel.change_rank_to(
        GUILD_ID,
        DISCORD_ID,
        ranks[1],
        PersonnelActionType.DEMOTION,
        999,
        "Reverter correção",
        movement_kind="REVERSAL",
        related_action_id=corrected["action_id"],
        enqueue_discord_sync=True,
    )
    assert reversed_result["movement_kind"] == "REVERSAL"
    history = await personnel.career_history(GUILD_ID, DISCORD_ID)
    assert {row["action_type"] for row in history} == {"PROMOTION", "CORRECTION", "REVERSAL"}
    db = service_bundle["database"]
    assert len(await db.fetchall("SELECT * FROM personnel_actions")) == 3
    assert len(await db.fetchall("SELECT * FROM web_action_outbox")) == 2
    notices = await db.fetchall("SELECT payload_json FROM career_notifications ORDER BY id")
    assert [json.loads(row[0])["movement_kind"] for row in notices] == [
        "PROMOTION",
        "CORRECTION",
        "REVERSAL",
    ]
    service_bundle["clock"].advance(86_400_000)
    resumed = await service_bundle["career"].process_member(
        GUILD_ID, DISCORD_ID, source="AUTOMATIC_HOURS"
    )
    assert resumed["status"] == "BLOCKED_MANUAL_REVISION"


@pytest.mark.asyncio
async def test_revision_rejects_stale_cross_guild_self_and_wrong_reversal(service_bundle):
    ranks, first = await promotion(service_bundle)
    personnel = service_bundle["personnel"]

    async def reverse(*, guild=GUILD_ID, actor=999, target=None):
        return await personnel.change_rank_to(
            guild,
            DISCORD_ID,
            target or ranks[0],
            PersonnelActionType.DEMOTION,
            actor,
            "Revisão humana",
            movement_kind="REVERSAL",
            related_action_id=first["action_id"],
        )

    with pytest.raises(PermissionDenied):
        await reverse(actor=DISCORD_ID)
    with pytest.raises(NotFoundError):
        await reverse(guild=GUILD_ID + 1)
    with pytest.raises(ValidationError):
        await reverse(target=ranks[2])
    results = await asyncio.gather(reverse(), reverse(), return_exceptions=True)
    assert sum(isinstance(item, dict) for item in results) == 1
    assert sum(isinstance(item, ConflictError) for item in results) == 1
    assert len(await service_bundle["database"].fetchall("SELECT * FROM personnel_actions")) == 2


@pytest.mark.asyncio
async def test_technical_sync_does_not_publish(service_bundle):
    ranks = await seed_ranks(service_bundle)
    await service_bundle["personnel"].change_rank_to(
        GUILD_ID,
        DISCORD_ID,
        ranks[1],
        PersonnelActionType.PROMOTION,
        999,
        "Reconciliação técnica",
        source="DISCORD_SYNC",
    )
    assert not await service_bundle["database"].fetchall("SELECT * FROM career_notifications")


async def delivered_notice(bundle):
    await promotion(bundle)
    db = bundle["database"]
    await db.execute(
        "UPDATE career_notifications SET status='DELIVERED',channel_id=777,channel_message_id=1001"
    )
    return await db.fetchone("SELECT * FROM career_notifications")


@pytest.mark.asyncio
async def test_public_reason_is_versioned_audited_and_concurrent_edits_conflict(service_bundle):
    row = await delivered_notice(service_bundle)
    db, audit, clock = (service_bundle[key] for key in ("database", "audit", "clock"))

    async def update(guild=GUILD_ID, version=0, reason="Motivo aprovado para publicação"):
        return await include_public_reason(
            db,
            audit,
            guild_id=guild,
            notification_id=row["id"],
            actor_id=999,
            reason=reason,
            expected_version=version,
            now=clock(),
        )

    with pytest.raises(NotFoundError):
        await update(guild=GUILD_ID + 1)
    results = await asyncio.gather(update(), update(), return_exceptions=True)
    assert results.count(1) == 1
    assert sum(isinstance(result, ConflictError) for result in results) == 1
    assert await update(version=1, reason="Motivo público revisado") == 2
    saved = await db.fetchone("SELECT * FROM career_notifications")
    assert saved["reason_version"] == 2 and saved["rendered_reason_version"] == 0
    assert saved["channel_message_id"] == 1001
    assert saved["reason_editor_id"] == 999
    events = await db.fetchall("SELECT * FROM career_notification_reason_events ORDER BY version")
    assert len(events) == 2
    assert events[0]["public_reason"] == "Motivo aprovado para publicação"
    with pytest.raises(Exception, match="append-only"):
        await db.execute("DELETE FROM career_notification_reason_events")


@pytest.mark.asyncio
async def test_reason_and_revision_controls_require_separate_permissions(
    service_bundle, monkeypatch
):
    class Member:
        id = 999

    monkeypatch.setattr(ui.discord, "Member", Member)
    requested = []

    async def denied(member, permission):
        requested.append(permission)
        return False

    services = SimpleNamespace(
        modules=service_bundle["modules"], permissions=SimpleNamespace(has=denied)
    )
    interaction = SimpleNamespace(
        guild=SimpleNamespace(id=GUILD_ID), user=Member(), client=SimpleNamespace(services=services)
    )
    for permission in ("career.notification.reason", "career.movement.revise"):
        with pytest.raises(PermissionDenied):
            await ui.require_publication_permission(interaction, permission)
    assert requested == ["career.notification.reason", "career.movement.revise"]


class Message:
    def __init__(self, id, embed):
        self.id, self.embeds, self.author = id, [embed], SimpleNamespace(id=999)
        self.edits = 0

    async def edit(self, **kwargs):
        self.embeds = [kwargs["embed"]]
        self.edits += 1


class Channel:
    id = 777

    def __init__(self):
        self.messages = []
        self.sends = 0

    async def send(self, **kwargs):
        self.sends += 1
        assert kwargs["allowed_mentions"].everyone is False
        message = Message(1000 + self.sends, kwargs["embed"])
        self.messages.append(message)
        return message

    async def fetch_message(self, id):
        return next(item for item in self.messages if item.id == id)

    def history(self, *, limit):
        async def iterate():
            for item in self.messages[-limit:]:
                yield item

        return iterate()


def delivery(bundle, channel, monkeypatch):
    monkeypatch.setattr(delivery_module.discord, "TextChannel", Channel)
    guild = SimpleNamespace(id=GUILD_ID, get_channel=lambda id: channel if id == 777 else None)
    bot = SimpleNamespace(
        services=SimpleNamespace(**bundle),
        user=SimpleNamespace(id=999),
        get_guild=lambda id: guild if id == GUILD_ID else None,
        config=SimpleNamespace(branding=Branding()),
    )
    cog = object.__new__(CareerCommands)
    cog.bot = bot
    return CareerPublicationDelivery(bot, cog._notification_embed)


@pytest.mark.asyncio
async def test_crash_after_send_is_adopted_then_reason_edits_same_message(
    service_bundle, monkeypatch
):
    await promotion(service_bundle)
    db, clock = service_bundle["database"], service_bundle["clock"]
    await db.execute("UPDATE career_notifications SET target_discord_id=NULL,status='PROCESSING'")
    await service_bundle["settings"].set(GUILD_ID, "career_promotion_channel_id", 777, 999)
    channel = Channel()
    worker = delivery(service_bundle, channel, monkeypatch)
    original_execute = db.execute
    fail_once = True

    async def crash(sql, params=()):
        nonlocal fail_once
        if fail_once and "SET channel_message_id" in sql:
            fail_once = False
            raise RuntimeError("crash after send")
        return await original_execute(sql, params)

    monkeypatch.setattr(db, "execute", crash)
    row = await db.fetchone("SELECT * FROM career_notifications")
    await worker.deliver(dict(row))
    assert channel.sends == 1
    await db.execute("UPDATE career_notifications SET status='PROCESSING'")
    await worker.deliver(dict(await db.fetchone("SELECT * FROM career_notifications")))
    row = await db.fetchone("SELECT * FROM career_notifications")
    assert row["status"] == "DELIVERED" and channel.sends == 1
    assert "Motivo privado" not in channel.messages[0].embeds[0].description
    await include_public_reason(
        db,
        service_bundle["audit"],
        guild_id=GUILD_ID,
        notification_id=row["id"],
        actor_id=999,
        reason="Motivo público seguro",
        expected_version=0,
        now=clock(),
    )
    clock.advance(60_000)
    await worker.refresh_reasons()
    await worker.refresh_reasons()
    assert channel.sends == 1 and channel.messages[0].edits == 1
    assert "Motivo público seguro" in channel.messages[0].embeds[0].description
    assert "**Origem:** MANUAL" in channel.messages[0].embeds[0].description


@pytest.mark.asyncio
async def test_uncertain_send_without_marker_does_not_duplicate(service_bundle, monkeypatch):
    await promotion(service_bundle)
    db = service_bundle["database"]
    await db.execute(
        "UPDATE career_notifications SET target_discord_id=NULL,status='PROCESSING',delivery_started_at=1,channel_id=777"
    )
    channel = Channel()
    worker = delivery(service_bundle, channel, monkeypatch)
    await worker.deliver(dict(await db.fetchone("SELECT * FROM career_notifications")))
    assert channel.sends == 0
    row = await db.fetchone("SELECT * FROM career_notifications")
    assert row["status"] == "FAILED" and "incerta" in row["last_error"]


@pytest.mark.asyncio
async def test_legacy_delivered_message_gains_controls_without_resending(
    service_bundle, monkeypatch
):
    row = await delivered_notice(service_bundle)
    db = service_bundle["database"]
    await db.execute("UPDATE career_notifications SET channel_id=NULL")
    await service_bundle["settings"].set(GUILD_ID, "career_promotion_channel_id", 777, 999)
    channel = Channel()
    channel.messages.append(Message(1001, discord.Embed(title="Boletim antigo")))
    worker = delivery(service_bundle, channel, monkeypatch)
    await worker.refresh_reasons()
    await worker.refresh_reasons()
    saved = await db.fetchone("SELECT * FROM career_notifications WHERE id=?", (row["id"],))
    assert saved["channel_id"] == 777 and saved["publication_version"] == 1
    assert saved["channel_message_id"] == 1001 and channel.sends == 0
    assert channel.messages[0].edits == 1


@pytest.mark.asyncio
async def test_dm_crash_adopts_message_without_repeating_public_delivery(
    service_bundle, monkeypatch
):
    await promotion(service_bundle)
    db = service_bundle["database"]
    await db.execute("UPDATE career_notifications SET status='PROCESSING'")
    await service_bundle["settings"].set(GUILD_ID, "career_promotion_channel_id", 777, 999)
    channel, dm = Channel(), Channel()
    dm.id = 778

    async def create_dm():
        return dm

    worker = delivery(service_bundle, channel, monkeypatch)
    worker.bot.get_guild(GUILD_ID).get_member = lambda _: SimpleNamespace(create_dm=create_dm)
    original_execute, fail_once = db.execute, True

    async def crash(sql, params=()):
        nonlocal fail_once
        if fail_once and "SET dm_message_id" in sql:
            fail_once = False
            raise RuntimeError("crash after DM accepted")
        return await original_execute(sql, params)

    monkeypatch.setattr(db, "execute", crash)
    await worker.deliver(dict(await db.fetchone("SELECT * FROM career_notifications")))
    assert channel.sends == 1 and dm.sends == 1
    await db.execute("UPDATE career_notifications SET status='PROCESSING'")
    await worker.deliver(dict(await db.fetchone("SELECT * FROM career_notifications")))
    assert channel.sends == 1 and dm.sends == 1
    assert (await db.fetchone("SELECT status FROM career_notifications"))[0] == "DELIVERED"


@pytest.mark.asyncio
async def test_migration_57_preserves_delivered_message_ids_and_is_repeatable(
    tmp_path, monkeypatch
):
    all_migrations = database_module.MIGRATIONS
    monkeypatch.setattr(
        database_module, "MIGRATIONS", tuple(item for item in all_migrations if item[0] <= 56)
    )
    path = tmp_path / "migration-57-test.db"
    db = Database(path)
    await db.open()
    await db.execute(
        "INSERT INTO career_notifications(guild_id,notification_type,subject_id,payload_json,status,available_at,"
        "correlation_id,created_at,updated_at,channel_message_id,dm_message_id) "
        "VALUES (123,'PROMOTION',1,'{}','DELIVERED',1,'migration-test',1,1,777,888)"
    )
    await db.close()
    monkeypatch.setattr(database_module, "MIGRATIONS", all_migrations)
    for _ in range(2):
        db = Database(path)
        await db.open()
        try:
            row = await db.fetchone("SELECT * FROM career_notifications")
            assert row["channel_message_id"] == 777 and row["dm_message_id"] == 888
            assert row["status"] == "DELIVERED" and row["publication_version"] == 0
            assert not await db.fetchall("PRAGMA foreign_key_check")
            assert (await db.fetchone("PRAGMA quick_check"))[0] == "ok"
            assert (await db.fetchone("SELECT COUNT(*) FROM schema_migrations WHERE version=57"))[
                0
            ] == 1
        finally:
            await db.close()


@pytest.mark.asyncio
async def test_direct_role_notice_does_not_touch_progression_event_with_same_id(
    service_bundle, monkeypatch
):
    await promotion(service_bundle)
    db = service_bundle["database"]
    await db.execute(
        "UPDATE career_notifications SET target_discord_id=NULL,status='PROCESSING',correlation_id='rank-role-notification-test'"
    )
    await service_bundle["settings"].set(GUILD_ID, "career_promotion_channel_id", 777, 999)
    channel = Channel()
    worker = delivery(service_bundle, channel, monkeypatch)
    original_execute, progression_updates = db.execute, []

    async def observe(sql, params=()):
        if "UPDATE career_progression_events" in sql:
            progression_updates.append(params)
        return await original_execute(sql, params)

    monkeypatch.setattr(db, "execute", observe)
    await worker.deliver(dict(await db.fetchone("SELECT * FROM career_notifications")))
    assert channel.sends == 1 and not progression_updates


@pytest.mark.asyncio
async def test_legacy_pending_technical_notice_is_never_sent(service_bundle, monkeypatch):
    await promotion(service_bundle)
    db = service_bundle["database"]
    await db.execute(
        "UPDATE career_notifications SET payload_json=?,status='PROCESSING'",
        (json.dumps({"source": "DISCORD_SYNC"}),),
    )
    channel = Channel()
    worker = delivery(service_bundle, channel, monkeypatch)
    await worker.deliver(dict(await db.fetchone("SELECT * FROM career_notifications")))
    row = await db.fetchone("SELECT * FROM career_notifications")
    assert channel.sends == 0 and row["attempts"] == 6
    assert row["status"] == "FAILED" and "técnica bloqueada" in row["last_error"]
