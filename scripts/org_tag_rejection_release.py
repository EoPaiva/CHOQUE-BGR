"""Stage and apply only the Orgs refusal overlay, preserving runtime drift."""

from __future__ import annotations

import argparse
import ast
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

try:
    from _support import check_files, fingerprint, named_nodes, patch_source, protected_files, sha
except ModuleNotFoundError:
    from scripts.ranking_tag_release import (
        check_files,
        fingerprint,
        named_nodes,
        patch_source,
        protected_files,
        sha,
    )

CLASSES = {
    "cogs/org_tag_commands.py": "OrgTagCommands",
    "cogs/org_tag_delivery.py": "OrgTagDelivery",
    "choque/org_tags.py": "OrgTagService",
}
NEW = "choque/org_tag_rejections_schema.py"


def write(path, data):
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".org-release-")
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(
            temporary,
            path.stat().st_mode & 0o777
            if path.exists()
            else (0o644 if path.suffix == ".py" else 0o600),
        )
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def guard(root, hashes):
    for path, expected in hashes.items():
        target = root / path
        if (
            target.exists()
            if expected is None
            else not target.is_file() or sha(target.read_bytes()) != expected
        ):
            raise RuntimeError("Source preimage mismatch: " + path)


def history(connection, columns):
    rows = connection.execute(
        "SELECT " + ",".join(columns) + " FROM org_tag_requests ORDER BY id"
    ).fetchall()
    return {str(row[0]): sha(json.dumps(row).encode()) for row in rows}


def build(root, baseline, stage):
    changes = {}
    for path, name in CLASSES.items():
        old = (baseline / path).read_text(encoding="utf-8-sig")
        new = (root / path).read_text(encoding="utf-8-sig")
        names = (
            ["OrgTagRejectModal", "OrgTagRejectButton", name]
            if name == "OrgTagCommands"
            else [name]
        )
        changes[path] = {
            name: dict(
                before_ast=fingerprint(named_nodes(old)[name]),
                source="\n\n".join(ast.get_source_segment(new, named_nodes(new)[n]) for n in names),
            )
        }
        patch_source(old.encode(), changes[path])
    old = (baseline / "database_migrations.txt").read_text().strip()
    node = named_nodes(old)["MIGRATIONS"]
    if ast.literal_eval(node.value.elts[-1].elts[0]) != 100:
        raise RuntimeError("Expected schema100 catalog")
    new = (
        "from .org_tag_rejections_schema import MIGRATION_101\n\n"
        + old[: old.rfind(")")]
        + "    (101, MIGRATION_101),\n)"
    )
    changes["choque/database.py"] = {"MIGRATIONS": dict(before_ast=fingerprint(node), source=new)}
    from choque.org_tag_rejections_schema import _COLUMNS
    from choque.org_tags_schema import MIGRATION_100

    connection = sqlite3.connect(":memory:")
    connection.executescript(
        "CREATE TABLE registration_gate_records(id INTEGER PRIMARY KEY);" + MIGRATION_100
    )
    shape = connection.execute("PRAGMA table_info(org_tag_requests)").fetchall()
    schema_objects = connection.execute(
        "SELECT type,name,sql FROM sqlite_master WHERE tbl_name='org_tag_requests' ORDER BY type,name"
    ).fetchall()
    foreign_keys = connection.execute("PRAGMA foreign_key_list(org_tag_requests)").fetchall()
    connection.close()
    payload = dict(
        changes=changes,
        added={NEW: (root / NEW).read_text(encoding="utf-8")},
        columns=_COLUMNS.replace("\n", "").split(","),
        shape=shape,
        schema_objects=schema_objects,
        foreign_keys=foreign_keys,
    )
    stage.mkdir(parents=True, exist_ok=False)
    (stage / "payload.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    shutil.copyfile(__file__, stage / "release.py")
    shutil.copyfile(Path(__file__).with_name("ranking_tag_release.py"), stage / "_support.py")
    print(
        json.dumps(
            {"stage": str(stage), "hashes": {p.name: sha(p.read_bytes()) for p in stage.iterdir()}}
        )
    )


def metadata(root, payload):
    with sqlite3.connect(
        (root / "data/choque_bgr.db").as_uri() + "?mode=ro", uri=True
    ) as connection:
        if connection.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0] != 100:
            raise RuntimeError("Expected live schema100")
        if [list(r) for r in connection.execute("PRAGMA table_info(org_tag_requests)")] != payload[
            "shape"
        ]:
            raise RuntimeError("Unexpected Orgs schema shape")
        if [
            list(r)
            for r in connection.execute(
                "SELECT type,name,sql FROM sqlite_master WHERE tbl_name='org_tag_requests' ORDER BY type,name"
            )
        ] != payload["schema_objects"] or [
            list(r) for r in connection.execute("PRAGMA foreign_key_list(org_tag_requests)")
        ] != payload["foreign_keys"]:
            raise RuntimeError("Unexpected Orgs schema objects or foreign keys")
        for (name,) in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall():
            if any(
                row[2] == "org_tag_requests"
                for row in connection.execute(
                    'PRAGMA foreign_key_list("' + name.replace('"', '""') + '")'
                )
            ):
                raise RuntimeError("Unexpected inbound foreign key")
        views = connection.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='view' AND lower(sql) LIKE '%org_tag_requests%'"
        ).fetchone()[0]
        if views:
            raise RuntimeError("Unexpected dependent view")


def prepare(root, stage):
    os.chmod(stage, 0o700)
    if (stage / "state.json").exists():
        raise RuntimeError("Already prepared")
    payload = json.loads((stage / "payload.json").read_text(encoding="utf-8"))
    if set(payload["changes"]) != set(CLASSES) | {"choque/database.py"} or set(
        payload["added"]
    ) != {NEW}:
        raise RuntimeError("Unexpected release paths")
    metadata(root, payload)
    candidates = {
        p: patch_source((root / p).read_bytes(), changes)
        for p, changes in payload["changes"].items()
    }
    before = {p: sha((root / p).read_bytes()) for p in candidates}
    if (root / NEW).exists():
        raise RuntimeError("New migration file already exists")
    candidates[NEW] = payload["added"][NEW].encode()
    compile(candidates[NEW], NEW, "exec")
    before[NEW] = None
    protected = {p: d for p, d in protected_files(root).items() if p not in before}
    sys.path.insert(0, str(root))
    from choque.backups import create_consistent_backup

    source = root / "data/choque_bgr.db"
    if shutil.disk_usage(root).free < source.stat().st_size * 4:
        raise RuntimeError("Insufficient backup/rehearsal space")
    backup = create_consistent_backup(source, root / "data/security_backups")
    os.chmod(backup.path, 0o600)
    os.chmod(backup.manifest_path, 0o600)
    sandbox = stage / "rehearsal"
    sandbox.mkdir(mode=0o700)
    for folder in ("choque", "cogs", "command_center", "scripts"):
        for path in (root / folder).rglob("*.py"):
            target = sandbox / path.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(path.read_bytes())
    for path, data in candidates.items():
        (sandbox / path).write_bytes(data)
        target = stage / "candidate" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    clone = sandbox / "migration.db"
    shutil.copyfile(backup.path, clone)
    os.chmod(clone, 0o600)
    with sqlite3.connect(clone) as connection:
        proof = history(connection, payload["columns"])
    (stage / "history.json").write_text(json.dumps(proof), encoding="utf-8")
    probe = """
import asyncio,json,sqlite3
from pathlib import Path
from types import SimpleNamespace
import discord
from discord.ext import commands
from choque.database import Database
from choque.org_tags import OrgTagService
from choque.settings import SettingsService
from choque.audit import AuditService
from choque.config import Branding
from cogs.org_tag_commands import OrgTagCommands,OrgTagRejectButton
from release import history
async def check():
    stage=Path(sys.argv[1]); sandbox=Path(sys.argv[2])
    payload=json.loads((stage/'payload.json').read_text())
    expected=json.loads((stage/'history.json').read_text())
    db=Database(sandbox/'migration.db'); await db.open()
    try:
        assert (await db.fetchone('SELECT MAX(version) FROM schema_migrations'))[0]==101
        assert not await db.fetchall('PRAGMA foreign_key_check')
        assert (await db.fetchone('PRAGMA integrity_check'))[0]=='ok'
        with sqlite3.connect(sandbox/'migration.db') as c: assert history(c,payload['columns'])==expected
        settings=SettingsService(db); audit=AuditService(db,settings,Branding())
        bot=commands.Bot(command_prefix='!',intents=discord.Intents.none()); bot.check_mode=True
        bot.services=SimpleNamespace(org_tags=OrgTagService(db,settings,audit),settings=settings,database=db)
        bot.config=SimpleNamespace(branding=Branding())
        try:
            cog=OrgTagCommands(bot); await bot.add_cog(cog)
            view=cog.request_view(dict(id=42,status='PENDING'))
            assert view.is_persistent() and any(isinstance(c,OrgTagRejectButton) for c in view.children)
            assert not cog.request_view(dict(id=42,status='REJECTED')).children
        finally: await bot.close()
    finally: await db.close()
asyncio.run(check())
print('ORG_REHEARSAL_OK schema101 history-preserved sdk-persistent')
"""
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            f"import sys; sys.path[:0]=[{str(sandbox)!r},{str(stage)!r}];" + probe,
            str(stage),
            str(sandbox),
        ],
        cwd=sandbox,
        check=True,
    )
    archive = stage / "code-before.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as saved:
        for path in before:
            if before[path] is not None:
                saved.writestr(path, (root / path).read_bytes())
    os.chmod(archive, 0o600)
    guard(root, before)
    check_files(root, protected)
    state = dict(
        before=before,
        after={p: sha(data) for p, data in candidates.items()},
        protected=protected,
        backup=str(backup.path),
        backup_sha256=backup.sha256,
        archive_sha256=sha(archive.read_bytes()),
        columns=payload["columns"],
        history=proof,
    )
    write(stage / "state.json", json.dumps(state, indent=2).encode())
    print(
        json.dumps(
            {
                "PREPARED": True,
                "backup": state["backup"],
                "backup_sha256": backup.sha256,
                "history_count": len(proof),
                "protected": len(protected),
                "after": state["after"],
                "code_backup_sha256": state["archive_sha256"],
            }
        )
    )


def backup_sources(stage, state):
    archive = stage / "code-before.zip"
    if sha(archive.read_bytes()) != state["archive_sha256"]:
        raise RuntimeError("Corrupt backup")
    expected = {p for p, digest in state["before"].items() if digest is not None}
    with zipfile.ZipFile(archive) as saved:
        if set(saved.namelist()) != expected or len(saved.namelist()) != len(expected):
            raise RuntimeError("Corrupt backup entries")
        data = {p: saved.read(p) for p in expected}
    if any(sha(value) != state["before"][p] for p, value in data.items()):
        raise RuntimeError("Corrupt backup entry")
    return data


def restore(root, stage, state):
    check_files(root, state["protected"])
    for path, old in state["before"].items():
        p = root / path
        current = sha(p.read_bytes()) if p.is_file() else None
        if current not in {old, state["after"][path]}:
            raise RuntimeError("Unknown production edit: " + path)
    data = backup_sources(stage, state)
    for path, old in state["before"].items():
        if old is None:
            if (root / path).exists():
                (root / path).unlink()
        elif sha((root / path).read_bytes()) != old:
            write(root / path, data[path])
    guard(root, state["before"])
    print("CODE_RESTORED schema-not-reverted")


def apply(root, stage):
    state = json.loads((stage / "state.json").read_text())
    metadata(root, json.loads((stage / "payload.json").read_text(encoding="utf-8")))
    guard(root, state["before"])
    check_files(root, state["protected"])
    backup_sources(stage, state)
    updates = {p: (stage / "candidate" / p).read_bytes() for p in state["after"]}
    if any(sha(data) != state["after"][p] for p, data in updates.items()):
        raise RuntimeError("Corrupt candidate")
    try:
        # New import dependency precedes catalog and readers; DB migration only
        # runs at the subsequent combined-runtime restart.
        for path in [NEW, *[p for p in updates if p != NEW]]:
            write(root / path, updates[path])
        check_files(root, state["after"])
        check_files(root, state["protected"])
        state["installed_at"] = int(time.time() * 1000)
        write(stage / "state.json", json.dumps(state, indent=2).encode())
    except BaseException:
        restore(root, stage, state)
        raise
    print("ORG_INSTALLED sources=5 restart-required")


def verify(root, stage):
    state = json.loads((stage / "state.json").read_text())
    check_files(root, state["after"])
    check_files(root, state["protected"])
    with urllib.request.urlopen("http://127.0.0.1:8080/health", timeout=10) as response:
        if response.status != 200:
            raise RuntimeError("Unhealthy API")
    with sqlite3.connect((root / "data/choque_bgr.db").as_uri() + "?mode=ro", uri=True) as c:
        schema = c.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0]
        if schema != 101:
            raise RuntimeError("Schema101 not applied")
        actual = history(c, state["columns"])
        if any(actual.get(key) != value for key, value in state["history"].items()):
            raise RuntimeError("Prior request history changed; investigate before any rollback")
        rows = c.execute(
            "SELECT last_heartbeat_at,started_at,clean_shutdown FROM bot_runtime"
        ).fetchall()
        ages = [int(time.time() * 1000) - r[0] for r in rows]
        if (
            not rows
            or any(r[1] < state["installed_at"] or r[2] for r in rows)
            or any(a < 0 or a > 150000 for a in ages)
        ):
            raise RuntimeError("New heartbeat not ready")
        if (
            c.execute("PRAGMA quick_check").fetchone()[0] != "ok"
            or c.execute("PRAGMA foreign_key_check").fetchall()
        ):
            raise RuntimeError("Database consistency failure")
    print(
        json.dumps(
            dict(
                VERIFIED=True,
                schema=schema,
                api=200,
                heartbeat_ages_ms=ages,
                history_count=len(state["history"]),
                protected=len(state["protected"]),
            )
        )
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["build", "prepare", "apply", "verify", "rollback"])
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    stage = args.stage.resolve()
    if stage == root or stage.name in {"choque", "cogs", "scripts", "data"}:
        raise RuntimeError("Unsafe stage")
    if args.phase == "build":
        build(root, args.baseline.resolve(), stage)
    elif args.phase == "prepare":
        prepare(root, stage)
    elif args.phase == "apply":
        apply(root, stage)
    elif args.phase == "verify":
        verify(root, stage)
    else:
        restore(root, stage, json.loads((stage / "state.json").read_text()))


if __name__ == "__main__":
    main()
