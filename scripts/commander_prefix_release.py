"""Guarded nickname-only release preserving temporary-status and runtime rules."""

from __future__ import annotations

import argparse
import ast
import asyncio
import importlib.util
import json
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

support = Path(__file__).with_name("_support.py")
if not support.exists():
    support = Path(__file__).with_name("ranking_tag_release.py")
spec = importlib.util.spec_from_file_location("_commander_prefix_support", support)
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)
methods_path = Path(__file__).with_name("_methods.py")
if not methods_path.exists():
    methods_path = Path(__file__).with_name("admin_centers_release.py")
methods_spec = importlib.util.spec_from_file_location("_prefix_method_support", methods_path)
methods = importlib.util.module_from_spec(methods_spec)
methods_spec.loader.exec_module(methods)

TARGET = "cogs/config_ui.py"
SYMBOL = "MILITARY_RANK_PREFIXES"
SYMBOLS = {
    TARGET: [SYMBOL],
    "choque/rank_sync.py": [
        "DEVELOPER_NICKNAME_ROLE_ID",
        "TEMPORARY_STATUS_PREFIXES",
        "format_member_nickname",
        "RankSyncService.relevant_role_ids",
        "RankSyncService._nickname_prefix_for_roles",
    ],
}
release.TARGETS = dict.fromkeys(SYMBOLS)


def patch_source(raw, changes):
    remaining = []
    for change in changes:
        if change["path"] != SYMBOL:
            remaining.append(change)
            continue
        source = raw.decode("utf-8-sig")
        node = methods.nodes(ast.parse(source))[SYMBOL]
        if methods.fingerprint(node) not in {
            change["before"],
            *change.get("before_alternatives", []),
        }:
            raise RuntimeError("Unexpected military prefix catalog")
        values = [
            value
            for key, value in zip(node.value.keys, node.value.values, strict=True)
            if ast.literal_eval(key) == "comandante geral"
        ]
        if len(values) != 1 or ast.literal_eval(values[0]) != "[CMDG]":
            raise RuntimeError("Unexpected commander prefix value")
        value = values[0]
        if value.lineno != value.end_lineno:
            raise RuntimeError("Unexpected multiline prefix literal")
        lines = source.splitlines(keepends=True)
        line = lines[value.lineno - 1].encode("utf-8")
        lines[value.lineno - 1] = (
            line[: value.col_offset] + b'"[CMD-G]"' + line[value.end_col_offset :]
        ).decode("utf-8")
        raw = "".join(lines).encode("utf-8")
    return methods.patch_source(raw, {"changes": remaining, "imports": []})


release.patch_source = patch_source


def rehearse(root, stage, candidates):
    before = ast.literal_eval(release.named_nodes((root / TARGET).read_text())[SYMBOL].value)
    after = ast.literal_eval(release.named_nodes(candidates[TARGET].decode())[SYMBOL].value)
    expected = dict(before)
    if expected["comandante geral"] != "[CMDG]":
        raise RuntimeError("Unexpected previous commander prefix")
    expected["comandante geral"] = "[CMD-G]"
    if after != expected:
        raise RuntimeError("Unrelated rank prefix changed")
    sandbox = stage / "rehearsal"
    sandbox.mkdir(mode=0o700)
    for folder in ("choque", "cogs"):
        for source in (root / folder).rglob("*.py"):
            target = sandbox / source.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source.read_bytes())
    for path, candidate in candidates.items():
        compile(candidate, path, "exec")
        (sandbox / path).write_bytes(candidate)
    probe = """
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from choque.rank_sync import RankSyncService,format_member_nickname,DEVELOPER_NICKNAME_ROLE_ID
from cogs.config_ui import MILITARY_RANK_PREFIXES
async def check():
    assert MILITARY_RANK_PREFIXES['comandante geral']=='[CMD-G]'
    service=RankSyncService.__new__(RankSyncService)
    service.settings=SimpleNamespace(get=AsyncMock(return_value=77))
    assert await service._nickname_prefix_for_roles(1,'[CMD-G]',{DEVELOPER_NICKNAME_ROLE_ID,77})=='DEV'
    assert await service._nickname_prefix_for_roles(1,'[CMD-G]',set())=='[CMD-G]'
    assert await service._nickname_prefix_for_roles(1,'[CMD-G]',{DEVELOPER_NICKNAME_ROLE_ID},status='AWAY')=='AUSENTE'
    assert await service._nickname_prefix_for_roles(1,'[CMD-G]',{DEVELOPER_NICKNAME_ROLE_ID},status='RESERVE')=='RESERVA'
    assert format_member_nickname('DEV','Paiva','95')=='[DEV] Paiva'
    assert format_member_nickname('[CMD-G]','Paiva','95')=='[CMD-G] Paiva [95]'
asyncio.run(check())
print('PREFIX_SDK_REHEARSAL_OK no_Gateway')
"""
    subprocess.run(
        [sys.executable, "-I", "-c", f"import sys;sys.path.insert(0,{str(sandbox)!r});" + probe],
        cwd=sandbox,
        check=True,
    )


release.rehearse = rehearse


def build(root, stage):
    targets = {}
    for path, allowed in SYMBOLS.items():
        old = subprocess.check_output(["git", "show", f"HEAD:{path}"], cwd=root).decode()
        new = (root / path).read_text(encoding="utf-8-sig")
        entries = methods.changes(old, new)
        if {entry["path"] for entry in entries} != set(allowed):
            raise RuntimeError("Unexpected local symbols: " + path)
        for entry in entries:
            entry["source"] = textwrap.dedent(entry["source"])
            if path == TARGET and entry["path"] == SYMBOL:
                # Reviewed runtime differs only in the unrelated Sub-Comandante prefix.
                alternate = old.replace('"sub comandante": "[SCMD]"', '"sub comandante": "[S-CMD]"')
                entry["before_alternatives"] = [
                    methods.fingerprint(methods.nodes(ast.parse(alternate))[SYMBOL])
                ]
            if path == "choque/rank_sync.py":
                preimages = json.loads(
                    (
                        root / "scripts/release_fixtures/nickname_runtime_preimages_20261102.json"
                    ).read_text()
                )
                if entry["path"] in preimages:
                    entry["before_alternatives"] = [preimages[entry["path"]]]
        patch_source(old.encode(), entries)
        targets[path] = entries
    stage.mkdir(parents=True, exist_ok=False)
    (stage / "payload.json").write_text(json.dumps({"targets": targets}))
    shutil.copyfile(__file__, stage / "release.py")
    shutil.copyfile(support, stage / "_support.py")
    helper_source = methods_path.read_text(encoding="utf-8-sig")
    helper_nodes = methods.nodes(ast.parse(helper_source))
    (stage / "_methods.py").write_text(
        "import ast\nimport hashlib\n\n"
        + "\n\n".join(
            methods.source_segment(helper_source, helper_nodes[name])
            for name in ("sha", "fingerprint", "nodes", "source_segment", "changes", "patch_source")
        ),
        encoding="utf-8",
    )
    print("PREFIX_BUNDLE_READY")


async def repair(root, rank_id, role_id):
    # Attach directly: never run the checkout's migration catalog for a data repair.
    import aiosqlite

    sys.path.insert(0, str(root))
    from choque.audit import AuditService
    from choque.config import AppConfig
    from choque.database import Database
    from choque.settings import SettingsService
    from cogs.config_ui import normalize_rank_name

    config = AppConfig.load()
    if config.database_path.resolve() != (root / "data/choque_bgr.db").resolve():
        raise RuntimeError("Repair database must match the backed-up release database")
    database = Database(config.database_path)
    database.connection = await aiosqlite.connect(config.database_path, timeout=30)
    database.connection.row_factory = aiosqlite.Row
    audit = AuditService(database, SettingsService(database), config.branding)
    try:
        async with database.transaction() as connection:
            row = await (
                await connection.execute(
                    "SELECT * FROM ranks WHERE guild_id=? AND id=? AND discord_role_id=? AND active=1",
                    (config.default_guild_id, rank_id, role_id),
                )
            ).fetchone()
            if row is None or normalize_rank_name(row["name"]) != "comandante geral":
                raise RuntimeError("Canonical commander role does not match")
            if row["prefix"] == "[CMD-G]":
                print("PREFIX_DATA_ALREADY_CORRECT")
                return
            if row["prefix"] != "[CMDG]":
                raise RuntimeError("Unrecognized stored prefix; no change")
            await connection.execute(
                "UPDATE ranks SET prefix=? WHERE guild_id=? AND id=? AND prefix=?",
                ("[CMD-G]", config.default_guild_id, rank_id, row["prefix"]),
            )
            await audit.record(
                config.default_guild_id,
                "RANK_PREFIX_CORRECTED",
                actor_id=395061579101503491,
                before={"rank_id": rank_id, "prefix": row["prefix"]},
                after={"rank_id": rank_id, "prefix": "[CMD-G]"},
                reason="Owner requested the canonical [CMD-G] nickname prefix",
                connection=connection,
                deliver_immediately=False,
            )
        print("PREFIX_DATA_CORRECTED one_rank roles_and_permissions_unchanged")
    finally:
        await database.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "phase", choices=["build", "prepare", "apply", "repair", "verify", "rollback"]
    )
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--rank-id", type=int)
    parser.add_argument("--role-id", type=int)
    args = parser.parse_args()
    root, stage = args.root.resolve(), args.stage.resolve()
    if stage == root or stage.name in {"choque", "cogs", "scripts", "data"}:
        raise RuntimeError("Unsafe stage")
    if args.phase == "build":
        build(root, stage)
    elif args.phase == "prepare":
        release.prepare(root, stage)
    elif args.phase == "repair":
        if not args.rank_id or not args.role_id:
            parser.error("repair requires --rank-id and --role-id")
        release.check_files(root, json.loads((stage / "state.json").read_text())["after"])
        asyncio.run(repair(root, args.rank_id, args.role_id))
    elif args.phase == "verify":
        release.verify(root, stage)
    else:
        release.install(root, stage, rollback=args.phase == "rollback")


if __name__ == "__main__":
    main()
