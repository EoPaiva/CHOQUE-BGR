from __future__ import annotations

import pytest

from choque.audit import AuditService
from choque.blacklist import BlacklistService
from choque.config import Branding
from choque.database import Database
from choque.errors import ConflictError
from choque.members import MemberService
from choque.registration_gate import RegistrationGateService
from choque.settings import SettingsService


@pytest.mark.asyncio
async def test_departure_scan_exonerates_blacklists_and_is_idempotent(tmp_path):
    database = Database(tmp_path / "blacklist.db")
    await database.open()
    settings = SettingsService(database)
    audit = AuditService(database, settings, Branding())
    members = MemberService(database, audit)
    service = BlacklistService(database, audit)
    await members.create_or_update(
        123,
        456,
        discord_nick="Pessoa",
        mta_nick="Pessoa",
        character_id="77",
        unit="BGR",
        rank_id=None,
        actor_id=999,
    )

    summary = await service.scan_departed(
        123,
        set(),
        actor_id=999,
        expected_member_count=0,
    )
    assert summary.exonerated == 1
    assert await service.is_blacklisted(123, 456)
    member = await members.get(123, 456)
    assert member["status"] == "DISMISSED"
    punishment = await database.fetchone(
        "SELECT punishment_type FROM punishments WHERE guild_id=? AND discord_id=?",
        (123, 456),
    )
    assert punishment["punishment_type"] == "DISMISSAL"
    notifications = await database.fetchall(
        "SELECT notification_type FROM career_notifications WHERE guild_id=? ORDER BY id",
        (123,),
    )
    assert {str(row["notification_type"]) for row in notifications} == {
        "DISMISSAL",
        "BLACKLIST",
    }

    second = await service.scan_departed(123, set(), actor_id=999, expected_member_count=0)
    assert second.exonerated == 0
    assert second.already_blacklisted == 0
    assert await database.fetchone(
        "SELECT COUNT(*) AS total FROM member_blacklists WHERE guild_id=? AND discord_id=?",
        (123, 456),
    )
    await database.close()


@pytest.mark.asyncio
async def test_incomplete_snapshot_never_mutates(tmp_path):
    database = Database(tmp_path / "blacklist-incomplete.db")
    await database.open()
    settings = SettingsService(database)
    audit = AuditService(database, settings, Branding())
    members = MemberService(database, audit)
    service = BlacklistService(database, audit)
    await members.create_or_update(
        123,
        456,
        discord_nick="Pessoa",
        mta_nick="Pessoa",
        character_id="77",
        unit="BGR",
        rank_id=None,
        actor_id=999,
    )
    with pytest.raises(ConflictError):
        await service.scan_departed(123, set(), actor_id=999, expected_member_count=1)
    assert not await service.is_blacklisted(123, 456)
    await database.close()


@pytest.mark.asyncio
async def test_member_reappearing_after_snapshot_is_not_exonerated(tmp_path):
    database = Database(tmp_path / "blacklist-race.db")
    await database.open()
    settings = SettingsService(database)
    audit = AuditService(database, settings, Branding())
    members = MemberService(database, audit)
    service = BlacklistService(database, audit)
    await members.create_or_update(
        123,
        456,
        discord_nick="Pessoa",
        mta_nick="Pessoa",
        character_id="77",
        unit="BGR",
        rank_id=None,
        actor_id=999,
    )

    async def present_now(_: int) -> bool:
        return False

    summary = await service.scan_departed(
        123,
        set(),
        actor_id=999,
        expected_member_count=0,
        confirm_absent=present_now,
    )
    assert summary.exonerated == 0
    assert not await service.is_blacklisted(123, 456)
    assert (await members.get(123, 456))["status"] == "ACTIVE"
    await database.close()


@pytest.mark.asyncio
async def test_blacklist_blocks_registration_and_recruitment(tmp_path):
    database = Database(tmp_path / "blacklist-gate.db")
    await database.open()
    settings = SettingsService(database)
    audit = AuditService(database, settings, Branding())
    members = MemberService(database, audit)
    service = BlacklistService(database, audit)
    await members.create_or_update(
        123,
        456,
        discord_nick="Pessoa",
        mta_nick="Pessoa",
        character_id="77",
        unit="BGR",
        rank_id=None,
        actor_id=999,
    )
    await service.apply_departure(123, 456, actor_id=999)
    gate = RegistrationGateService(database, settings, audit)
    assert (await gate.registration_intent(123, 456))["kind"] == "BLACKLIST"
    await settings.set(123, "registration_gate_enabled", True, 999)
    with pytest.raises(ConflictError, match="blacklist"):
        await gate.submit(
            123,
            456,
            mta_nick="Pessoa",
            bgr_id="77",
            idempotency_key="blacklist-test-key",
        )
    await database.close()
