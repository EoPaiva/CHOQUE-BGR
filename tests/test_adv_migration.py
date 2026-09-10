from __future__ import annotations

import sqlite3

import pytest

from choque.database import MIGRATIONS, Database

from .conftest import GUILD_ID
from .test_adv_publication import environment, warning

LEGACY_SCHEMA = """
CREATE TABLE discipline_adv_messages (
    guild_id INTEGER NOT NULL,
    punishment_id INTEGER NOT NULL REFERENCES punishments(id) ON DELETE RESTRICT,
    channel_id INTEGER NOT NULL,
    message_id INTEGER NOT NULL,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    PRIMARY KEY(guild_id,punishment_id),
    UNIQUE(guild_id,message_id)
)
"""


async def legacy_projection(db):
    await db.execute("DROP TABLE discipline_adv_messages")
    await db.execute(LEGACY_SCHEMA)
    await db.execute("DELETE FROM schema_migrations WHERE version IN (84,85)")
    await db.execute("ALTER TABLE registration_gate_records DROP COLUMN last_reset_at")


@pytest.mark.asyncio
async def test_upgrade_v83_preserves_messages_history_and_reuses_discord_card(service_bundle):
    db = service_bundle["database"]
    punishment_id = await warning(service_bundle)
    _, cog, guild, channel = environment(service_bundle)
    await cog.publish_adv_dashboard(guild, channel)
    state = dict(await db.fetchone("SELECT * FROM discipline_adv_messages"))
    sent_before = len(channel.sent)
    await legacy_projection(db)
    original = (GUILD_ID, punishment_id, channel.id, state["message_id"], 123, 456)
    await db.execute("INSERT INTO discipline_adv_messages VALUES(?,?,?,?,?,?)", original)
    await db.close()
    await db.open()
    upgraded = dict(await db.fetchone("SELECT * FROM discipline_adv_messages"))
    assert upgraded["message_id"] == state["message_id"]
    assert upgraded["attempted_at"] == 123
    assert upgraded["updated_at"] == 456
    assert upgraded["rendered_status"] is None
    assert tuple(await db.fetchone("SELECT * FROM discipline_adv_messages_legacy_v83")) == original
    assert (await db.fetchone("SELECT MAX(version) FROM schema_migrations"))[0] == MIGRATIONS[-1][0]
    assert not await db.fetchall("PRAGMA foreign_key_check")
    await cog.publish_adv_dashboard(guild, channel)
    assert len(channel.sent) == sent_before
    assert channel.messages[state["message_id"]].edits
    # New durable sends require a nullable message_id, unlike the legacy table.
    second = await warning(service_bundle)
    await db.execute(
        "INSERT INTO discipline_adv_messages(guild_id,punishment_id,channel_id,attempted_at,updated_at) "
        "VALUES(?,?,?,?,?)", (GUILD_ID, second, channel.id, 100, 100),
    )
    await db.close()
    await db.open()
    assert (await db.fetchone("SELECT COUNT(*) FROM discipline_adv_messages"))[0] == 2


@pytest.mark.asyncio
async def test_compatible_projection_without_migration_marker_is_not_rebuilt(service_bundle):
    db = service_bundle["database"]
    await db.execute("DELETE FROM schema_migrations WHERE version=84")
    await db.close()
    await db.open()
    assert await db.fetchone("SELECT 1 FROM schema_migrations WHERE version=84")
    assert not await db.fetchone(
        "SELECT 1 FROM sqlite_master WHERE name='discipline_adv_messages_legacy_v83'"
    )


@pytest.mark.asyncio
async def test_unknown_projection_stops_without_leaking_connection_or_changing_data(service_bundle):
    db = service_bundle["database"]
    await legacy_projection(db)
    await db.execute("ALTER TABLE discipline_adv_messages ADD COLUMN unexpected TEXT")
    await db.close()
    with pytest.raises(RuntimeError, match="Formato desconhecido"):
        await db.open()
    assert db.connection is None
    with sqlite3.connect(db.path) as check:
        assert not check.execute("SELECT 1 FROM schema_migrations WHERE version=84").fetchone()
        assert not check.execute(
            "SELECT 1 FROM sqlite_master WHERE name='discipline_adv_messages_legacy_v83'"
        ).fetchone()


@pytest.mark.asyncio
async def test_failed_legacy_copy_rolls_back_rename_and_marker(service_bundle):
    db = service_bundle["database"]
    await legacy_projection(db)
    await db.close()
    with sqlite3.connect(db.path) as setup:
        # Simulate a pre-existing invalid FK; never silently discard its history.
        setup.execute("INSERT INTO discipline_adv_messages VALUES(123,999999,1,2,3,4)")
    with pytest.raises(sqlite3.IntegrityError):
        await db.open()
    assert db.connection is None
    with sqlite3.connect(db.path) as check:
        assert check.execute("SELECT COUNT(*) FROM discipline_adv_messages").fetchone()[0] == 1
        assert not check.execute("SELECT 1 FROM schema_migrations WHERE version=84").fetchone()
        assert not check.execute(
            "SELECT 1 FROM sqlite_master WHERE name='discipline_adv_messages_legacy_v83'"
        ).fetchone()


@pytest.mark.asyncio
async def test_missing_projection_upgrades_empty_database(tmp_path):
    db = Database(tmp_path / "empty.db")
    await db.open()
    try:
        assert (await db.fetchone("SELECT MAX(version) FROM schema_migrations"))[0] == MIGRATIONS[-1][0]
        assert not await db.fetchall("SELECT * FROM discipline_adv_messages")
    finally:
        await db.close()
