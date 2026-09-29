from __future__ import annotations

import json

import pytest

from choque.database import Database
from choque.errors import ValidationError
from choque.shield_store import ShieldStore


@pytest.fixture
def now():
    class Clock:
        value = 1_700_000_000_000

        def __call__(self) -> int:
            return self.value

    return Clock()


@pytest.mark.asyncio
async def test_incident_is_durable_and_idempotent(tmp_path, now):
    database = Database(tmp_path / "shield.db")
    await database.open()
    store = ShieldStore(database, clock=now)
    first = await store.open_incident(
        1,
        2,
        severity="HIGH",
        score=8,
        signals=["bulk_mentions"],
        fingerprint={"hash": "a" * 32},
    )
    assert first["status"] == "OPEN"
    now.value += 1000
    duplicate = await store.open_incident(
        1,
        2,
        severity="HIGH",
        score=8,
        signals=["bulk_mentions"],
        fingerprint={"hash": "a" * 32},
    )
    assert duplicate["id"] == first["id"]
    assert duplicate["updated_at"] == first["updated_at"]
    assert await store.strengthen_incident(
        first["id"],
        severity="CRITICAL",
        score=12,
        signals=["bulk_mentions", "new_domain"],
        fingerprint={"hash": "b" * 32},
    )
    assert not await store.strengthen_incident(
        first["id"],
        severity="CRITICAL",
        score=12,
        signals=["bulk_mentions", "new_domain"],
        fingerprint={"hash": "b" * 32},
    )
    await database.close()

    database = Database(tmp_path / "shield.db")
    await database.open()
    store = ShieldStore(database, clock=now)
    durable = await store.get_incident(first["id"])
    assert durable["severity"] == "CRITICAL"
    assert durable["score"] == 12
    assert json.loads(durable["signals_json"]) == ["bulk_mentions", "new_domain"]
    assert await store.set_incident_card(first["id"], channel_id=10, message_id=11)
    assert not await store.set_incident_card(first["id"], channel_id=10, message_id=11)
    assert await store.set_thread_id(first["id"], 12)
    assert not await store.set_thread_id(first["id"], 12)
    assert (await store.get_incident(first["id"]))["thread_id"] == 12
    assert await store.set_containment_status(first["id"], "PARTIAL")
    assert not await store.set_containment_status(first["id"], "PARTIAL")
    assert await store.set_containment_status(first["id"], "RELEASED")
    assert not await store.set_containment_status(first["id"], "APPLIED")
    assert await store.resolve_incident(first["id"], actor_id=99, resolution="FALSE_POSITIVE")
    assert not await store.resolve_incident(first["id"], actor_id=99, resolution="FALSE_POSITIVE")
    reopened = await store.open_incident(
        1,
        2,
        severity="HIGH",
        score=8,
        signals=["bulk_mentions"],
        fingerprint={"hash": "a" * 32},
    )
    assert reopened["id"] != first["id"]
    await database.close()


@pytest.mark.asyncio
async def test_evidence_counts_and_privacy_validation(tmp_path, now):
    database = Database(tmp_path / "shield.db")
    await database.open()
    store = ShieldStore(database, clock=now)
    incident = await store.open_incident(
        1,
        2,
        severity="HIGH",
        score=8,
        signals=["duplicate_message"],
        fingerprint={"hash": "a" * 32},
    )
    evidence = dict(
        signature="f" * 64,
        domains=["example.com"],
        mention_count=3,
        attachment_count=0,
        reason="DUPLICATE",
    )
    assert await store.add_evidence(incident["id"], message_id=10, channel_id=20, **evidence)
    assert not await store.add_evidence(incident["id"], message_id=10, channel_id=20, **evidence)
    assert await store.add_evidence(incident["id"], message_id=11, channel_id=21, **evidence)
    assert await store.add_evidence(incident["id"], message_id=12, channel_id=20, **evidence)
    with pytest.raises(ValidationError):
        await store.add_evidence(
            incident["id"],
            message_id=13,
            channel_id=20,
            **{**evidence, "domains": ["https://example.com/path"]},
        )
    with pytest.raises(ValidationError):
        await store.strengthen_incident(
            incident["id"],
            severity="HIGH",
            score=9,
            signals=["duplicate_message"],
            fingerprint={"url": "https://example.com/path"},
        )
    rows = await store.list_evidence(incident["id"])
    assert len(rows) == 3
    assert json.loads(rows[0]["domains_json"]) == ["example[.]com"]
    assert await store.set_evidence_delete_status(rows[0]["id"], "FAILED")
    assert await store.set_evidence_delete_status(rows[0]["id"], "DELETED")
    assert not await store.set_evidence_delete_status(rows[0]["id"], "DELETED")
    assert not await store.set_evidence_delete_status(rows[0]["id"], "FAILED")
    updated = await store.get_incident(incident["id"])
    assert (updated["message_count"], updated["channel_count"], updated["removed_count"]) == (
        3,
        2,
        1,
    )
    await database.close()


@pytest.mark.asyncio
async def test_quarantine_is_scoped_and_releasable_once(tmp_path, now):
    database = Database(tmp_path / "shield.db")
    await database.open()
    store = ShieldStore(database, clock=now)
    incident = await store.open_incident(
        1,
        2,
        severity="HIGH",
        score=8,
        signals=[],
        fingerprint={},
    )
    assert await store.activate_quarantine(
        1,
        2,
        incident_id=incident["id"],
        observation_until=now.value + 60_000,
    )
    assert not await store.activate_quarantine(1, 2, incident_id=incident["id"])
    assert len(await store.list_active_quarantines(1)) == 1
    assert not await store.release_quarantine(1, 2, incident_id=incident["id"] + 1, actor_id=99)
    assert await store.release_quarantine(1, 2, incident_id=incident["id"], actor_id=99)
    assert not await store.release_quarantine(1, 2, incident_id=incident["id"], actor_id=99)
    assert await store.list_active_quarantines(1) == []
    assert (await store.get_quarantine(1, 2))["released_by"] == 99
    other = await store.open_incident(1, 3, severity="HIGH", score=8, signals=[], fingerprint={})
    with pytest.raises(ValidationError):
        await store.activate_quarantine(1, 2, incident_id=other["id"])
    await database.close()


@pytest.mark.asyncio
async def test_raid_activation_extension_and_release(tmp_path, now):
    database = Database(tmp_path / "shield.db")
    await database.open()
    store = ShieldStore(database, clock=now)
    expiry = now.value + 60_000
    assert await store.activate_raid(1, expires_at=expiry, actor_id=None, reason="JOIN_BURST")
    assert not await store.activate_raid(1, expires_at=expiry, actor_id=None, reason="JOIN_BURST")
    assert await store.activate_raid(
        1, expires_at=expiry + 60_000, actor_id=99, reason="JOIN_BURST"
    )
    state = await store.get_raid_state(1)
    assert state["active"] == 1
    assert state["expires_at"] == expiry + 60_000
    assert state["activated_by"] is None
    assert await store.deactivate_raid(1)
    assert not await store.deactivate_raid(1)
    assert await store.activate_raid(1, expires_at=expiry, actor_id=99, reason="MANUAL")
    assert (await store.get_raid_state(1))["activated_by"] == 99
    await database.close()
