from __future__ import annotations

import pytest

import choque.database as database_module
from choque.database import Database


@pytest.mark.asyncio
async def test_missing_intensive_migration_applies_below_max_version(tmp_path, monkeypatch):
    path = tmp_path / "old-runtime.db"
    migrations = database_module.MIGRATIONS
    monkeypatch.setattr(
        database_module, "MIGRATIONS", tuple(item for item in migrations if item[0] != 93)
    )
    old = Database(path)
    try:
        await old.open()
        assert (await old.fetchone("SELECT MAX(version) FROM schema_migrations"))[0] == migrations[
            -1
        ][0]
        assert not await old.fetchone("SELECT version FROM schema_migrations WHERE version=93")
    finally:
        await old.close()
    monkeypatch.setattr(database_module, "MIGRATIONS", migrations)
    current = Database(path)
    try:
        await current.open()
        assert await current.fetchone("SELECT version FROM schema_migrations WHERE version=93")
        columns = await current.fetchall("PRAGMA table_info(course_classes)")
        assert "intensive_session_id" in {row["name"] for row in columns}
        assert (await current.fetchone("PRAGMA integrity_check"))[0] == "ok"
        assert not await current.fetchall("PRAGMA foreign_key_check")
    finally:
        await current.close()
