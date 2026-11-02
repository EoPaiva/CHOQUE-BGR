from __future__ import annotations

import asyncio
import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from choque.backups import (
    BACKUP_INTERVAL_MS,
    create_consistent_backup,
    recent_backup_exists,
    restore_drill,
)
from choque.database import MIGRATIONS, Database
from choque.time_utils import utc_now_ms
from cogs.security_system import SecuritySystem


def test_consistent_backup_and_restore_drill(tmp_path: Path) -> None:
    source = tmp_path / "source.db"

    async def seed() -> None:
        database = Database(source)
        await database.open()
        try:
            await database.execute(
                """
                INSERT INTO ranks(guild_id, name, prefix, level, rbac_profile, created_at)
                VALUES (1, 'Recruta', 'REC', 1, 'MEMBRO', 1)
                """
            )
        finally:
            await database.close()

    asyncio.run(seed())
    evidence = create_consistent_backup(source, tmp_path / "backups")
    assert evidence.path.exists()
    assert evidence.manifest_path.exists()
    assert evidence.migration == MIGRATIONS[-1][0]
    assert evidence.integrity == "ok"
    assert evidence.foreign_key_violations == 0
    manifest = json.loads(evidence.manifest_path.read_text(encoding="utf-8"))
    assert manifest["sha256"] == evidence.sha256

    restored = restore_drill(evidence.path)
    assert restored.sha256 == evidence.sha256
    assert restored.migration == MIGRATIONS[-1][0]
    assert restored.integrity == "ok"


@pytest.mark.parametrize(
    ("age_ms", "expected_copies"),
    [(0, 1), (BACKUP_INTERVAL_MS + 1, 2)],
)
def test_daily_backup_respects_cadence(
    tmp_path: Path, monkeypatch, age_ms: int, expected_copies: int
) -> None:
    source = tmp_path / "source.db"
    with sqlite3.connect(source) as connection:
        connection.execute("CREATE TABLE schema_migrations(version INTEGER)")
        connection.execute("INSERT INTO schema_migrations VALUES (1)")
    monkeypatch.chdir(tmp_path)
    destination = tmp_path / "data" / "security_backups"
    evidence = create_consistent_backup(source, destination)
    state = {
        "created_at": utc_now_ms() - age_ms,
        "filename": evidence.path.name,
        "sha256": evidence.sha256,
        "size": evidence.size,
    }

    class Settings:
        async def get(self, _guild_id, _key, default=None):
            return state

        async def set(self, _guild_id, _key, value, _actor):
            state.update(value)

    class Security:
        async def apply_retention(self, _guild_id):
            pass

        async def record(self, *_args, **_kwargs):
            pass

    bot = SimpleNamespace(
        check_mode=True,
        guild_id=1,
        config=SimpleNamespace(database_path=source),
        services=SimpleNamespace(settings=Settings(), security=Security()),
    )
    cog = SecuritySystem(bot)
    asyncio.run(SecuritySystem.daily_backup.coro(cog))
    assert len(list(destination.glob("*.db"))) == expected_copies
    assert (state["filename"] == evidence.path.name) == (expected_copies == 1)


def test_recent_backup_requires_existing_complete_copy(tmp_path: Path) -> None:
    source = tmp_path / "source.db"
    with sqlite3.connect(source) as connection:
        connection.execute("CREATE TABLE schema_migrations(version INTEGER)")
        connection.execute("INSERT INTO schema_migrations VALUES (1)")
    destination = tmp_path / "backups"
    evidence = create_consistent_backup(source, destination)
    now = utc_now_ms()
    record = {
        "created_at": now,
        "filename": evidence.path.name,
        "sha256": evidence.sha256,
        "size": evidence.size,
    }
    assert recent_backup_exists(destination, record, now)
    assert not recent_backup_exists(destination, record, now + BACKUP_INTERVAL_MS)
    assert not recent_backup_exists(destination, {**record, "filename": "../secret.db"}, now)
    evidence.manifest_path.unlink()
    assert not recent_backup_exists(destination, record, now)


def test_recent_backup_rejects_malformed_manifest(tmp_path: Path) -> None:
    source = tmp_path / "source.db"
    with sqlite3.connect(source) as connection:
        connection.execute("CREATE TABLE schema_migrations(version INTEGER)")
        connection.execute("INSERT INTO schema_migrations VALUES (1)")
    destination = tmp_path / "backups"
    evidence = create_consistent_backup(source, destination)
    evidence.manifest_path.write_text("[]", encoding="utf-8")
    now = utc_now_ms()
    record = {
        "created_at": now,
        "filename": evidence.path.name,
        "sha256": evidence.sha256,
        "size": evidence.size,
    }
    assert not recent_backup_exists(destination, record, now)


def test_recent_backup_rejects_same_size_corruption(tmp_path: Path) -> None:
    source = tmp_path / "source.db"
    with sqlite3.connect(source) as connection:
        connection.execute("CREATE TABLE schema_migrations(version INTEGER)")
        connection.execute("INSERT INTO schema_migrations VALUES (1)")
    destination = tmp_path / "backups"
    evidence = create_consistent_backup(source, destination)
    now = utc_now_ms()
    record = {
        "created_at": now,
        "filename": evidence.path.name,
        "sha256": evidence.sha256,
        "size": evidence.size,
    }
    with evidence.path.open("r+b") as handle:
        handle.write(b"X")
    assert not recent_backup_exists(destination, record, now)
