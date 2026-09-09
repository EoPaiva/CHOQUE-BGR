from __future__ import annotations

import sys

import pytest

from choque.audit import AuditService
from choque.blacklist import BlacklistService
from choque.config import Branding
from choque.database import Database
from choque.members import MemberService
from choque.registration_gate import RegistrationGateService
from choque.settings import SettingsService
from scripts.restore_departed_registration import run


@pytest.mark.asyncio
async def test_restore_departed_registration_revokes_all_dependent_blocks(
    tmp_path, monkeypatch
) -> None:
    path = tmp_path / "restore-departed.db"
    database = Database(path)
    await database.open()
    settings = SettingsService(database)
    audit = AuditService(database, settings, Branding())
    members = MemberService(database, audit)
    blacklist = BlacklistService(database, audit)
    gate = RegistrationGateService(database, settings, audit)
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
    await gate.reconcile_identity(123, 456)
    await blacklist.apply_departure(123, 456, actor_id=999)
    await blacklist.revoke(123, 456, actor_id=777, reason="Retirada administrativa")
    await database.execute(
        "UPDATE registration_gate_records SET member_id=NULL WHERE guild_id=123 AND discord_id=456"
    )
    await database.close()

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "restore_departed_registration.py",
            "--database",
            str(path),
            "--discord-id",
            "456",
            "--actor-id",
            "777",
            "--reason",
            "Restauração administrativa completa",
            "--apply",
        ],
    )
    assert await run() == 0

    verified = Database(path)
    await verified.open()
    try:
        member = await verified.fetchone(
            "SELECT status FROM members WHERE guild_id=123 AND discord_id=456"
        )
        registration = await verified.fetchone(
            """
            SELECT status, conflict_code FROM registration_gate_records
            WHERE guild_id=123 AND discord_id=456
            """
        )
        punishment = await verified.fetchone(
            """
            SELECT status FROM punishments
            WHERE guild_id=123 AND discord_id=456 AND punishment_type='DISMISSAL'
            """
        )
        blacklist_row = await verified.fetchone(
            "SELECT status FROM member_blacklists WHERE guild_id=123 AND discord_id=456"
        )
        assert member["status"] == "ACTIVE"
        assert registration["status"] == "REGISTERED"
        assert registration["conflict_code"] is None
        assert punishment["status"] == "REVOKED"
        assert blacklist_row["status"] == "REVOKED"
    finally:
        await verified.close()
