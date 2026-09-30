"""Rehearse on a frozen SQLite backup. Never opens the live database for mutation."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import shutil
import sqlite3
import sys
from pathlib import Path


async def verify(root, backup, expected_hash, guild_id):
    release = root / "_invasion_release"
    stage = release / "rehearsal"
    digest = hashlib.sha256()
    with backup.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != expected_hash:
        raise RuntimeError("Backup changed since verification")
    copied = stage / "rehearsal.db"
    if copied.exists():
        raise RuntimeError("Rehearsal database already exists; do not reuse modified copies")
    shutil.copyfile(backup, copied)
    os.chdir(stage)
    sys.path.insert(0, str(stage))
    from choque.bot import ChoqueBot
    from choque.config import AppConfig, Branding

    config = AppConfig(None, copied, stage / "absent-legacy.db", guild_id, "WARNING", Branding())
    bot = ChoqueBot(config, check_mode=True)
    try:
        await bot.setup_hook()
        version = (
            await bot.services.database.fetchone("SELECT MAX(version) FROM schema_migrations")
        )[0]
        integrity = (await bot.services.database.fetchone("PRAGMA integrity_check"))[0]
        fk = len(await bot.services.database.fetchall("PRAGMA foreign_key_check"))
        if version != 98 or integrity != "ok" or fk or "InvasionCommands" not in bot.cogs:
            raise RuntimeError("Rehearsal failed operational invariants")
        cog_count = len(bot.cogs)
    finally:
        await bot.close()
    # Independent second-process open after the full bot bootstrap.
    from choque.database import Database

    db = Database(copied, None)
    try:
        await db.open()
        assert not await db.fetchall("PRAGMA foreign_key_check")
    finally:
        await db.close()
    with sqlite3.connect(copied) as conn:
        assert (
            conn.execute(
                "SELECT COUNT(*) FROM schema_migrations WHERE version BETWEEN 95 AND 98"
            ).fetchone()[0]
            == 4
        )
    hashes = json.loads((release / "planned.json").read_text("utf-8"))
    proof = {
        "hashes": hashes,
        "migration": version,
        "integrity": integrity,
        "fk": fk,
        "bootstrap": True,
        "backup_sha256": expected_hash,
        "cogs": cog_count,
    }
    (release / "verified.json").write_text(json.dumps(proof, sort_keys=True), encoding="utf-8")
    print("INVASION_REHEARSAL_OK " + json.dumps({k: v for k, v in proof.items() if k != "hashes"}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--backup", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--guild", type=int, required=True)
    args = parser.parse_args()
    asyncio.run(verify(args.root.resolve(), args.backup.resolve(), args.sha256, args.guild))
