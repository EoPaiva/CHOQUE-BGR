"""Guarded, symbol-scoped ranking/tag overlay; never publishes an entire checkout."""

from __future__ import annotations

import argparse
import ast
import hashlib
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

TARGETS = {
    "cogs/personnel_commands.py": {
        "build_ranking_embed": [
            "RANKING_LIMIT",
            "RANKING_PAGE_SIZE",
            "build_ranking_embed",
            "build_ranking_page",
        ],
        "RankingPeriodView": ["RankingPageView", "RankingPeriodView"],
    },
    "cogs/tag_commands.py": {"TagRequestCardView": ["TagRequestCardView"]},
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def named_nodes(source: str) -> dict[str, ast.AST]:
    result = {}
    for node in ast.parse(source).body:
        name = getattr(node, "name", None)
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            name = getattr(node.targets[0], "id", None)
        if name:
            if name in result:
                raise RuntimeError(f"Duplicate top-level name: {name}")
            result[name] = node
    return result


def fingerprint(node: ast.AST) -> str:
    return sha(ast.dump(node, include_attributes=False).encode())


def patch_source(raw: bytes, changes: dict) -> bytes:
    source = raw.decode("utf-8-sig")
    nodes = named_nodes(source)
    lines = source.splitlines(keepends=True)
    edits = []
    added = set()
    for name, change in changes.items():
        node = nodes[name]
        if fingerprint(node) != change["before_ast"]:
            raise RuntimeError(f"Changed production symbol: {name}")
        new_names = set(named_nodes(change["source"]))
        if (new_names - {name}) & nodes.keys():
            raise RuntimeError(f"New name already exists: {name}")
        added.update(new_names)
        newline = "\r\n" if "\r\n" in source else "\n"
        replacement = change["source"].replace("\r\n", "\n").replace("\n", newline) + newline
        edits.append((node.lineno - 1, node.end_lineno, replacement))
    for start, end, replacement in sorted(edits, reverse=True):
        lines[start:end] = [replacement]
    output = "".join(lines)
    final_nodes = named_nodes(output)
    for name, node in nodes.items():
        if name not in changes and fingerprint(node) != fingerprint(final_nodes[name]):
            raise RuntimeError(f"Unrelated symbol changed: {name}")
    if final_nodes.keys() - nodes.keys() != added - nodes.keys():
        raise RuntimeError("Unexpected new symbols")
    compile(output, "release candidate", "exec")
    return (b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b"") + output.encode()


def build(repository: Path, stage: Path, base: str) -> None:
    bundle = {"base": base, "targets": {}}
    for path, mapping in TARGETS.items():
        old = subprocess.check_output(["git", "show", f"{base}:{path}"], cwd=repository).decode(
            "utf-8-sig"
        )
        new = (repository / path).read_text(encoding="utf-8-sig")
        old_nodes, new_nodes = named_nodes(old), named_nodes(new)
        changes = {}
        for name, replacements in mapping.items():
            changes[name] = {
                "before_ast": fingerprint(old_nodes[name]),
                "source": "\n\n".join(
                    ast.get_source_segment(new, new_nodes[item]) for item in replacements
                ),
            }
        patch_source(old.encode(), changes)
        bundle["targets"][path] = changes
    stage.mkdir(parents=True, exist_ok=False)
    (stage / "payload.json").write_text(json.dumps(bundle, ensure_ascii=False), encoding="utf-8")
    shutil.copyfile(__file__, stage / "release.py")
    print(
        json.dumps(
            {"stage": str(stage), "payload_sha256": sha((stage / "payload.json").read_bytes())}
        )
    )


def protected_files(root: Path) -> dict[str, str]:
    paths = [
        p
        for folder in ("choque", "cogs", "command_center", "scripts")
        for p in (root / folder).rglob("*.py")
    ]
    paths += [root / p for p in ("main.py", "requirements.txt", "discloud.config")]
    paths += [p for p in (root / "assets").rglob("*") if p.is_file()]
    return {p.relative_to(root).as_posix(): sha(p.read_bytes()) for p in paths if p.is_file()}


def check_files(root: Path, expected: dict[str, str]) -> None:
    for path, digest in expected.items():
        if sha((root / path).read_bytes()) != digest:
            raise RuntimeError(f"Preimage/protected hash mismatch: {path}")


def atomic_write(path: Path, data: bytes) -> None:
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".release-")
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        shutil.copymode(path, temporary)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def rehearse(root: Path, stage: Path, candidates: dict[str, bytes]) -> None:
    sandbox = stage / "rehearsal"
    sandbox.mkdir(mode=0o700)
    for folder in ("choque", "cogs", "command_center", "scripts"):
        for path in (root / folder).rglob("*.py"):
            target = sandbox / path.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(path.read_bytes())
    for path, data in candidates.items():
        (sandbox / path).write_bytes(data)
    probe = """
import asyncio, inspect
from types import SimpleNamespace
from cogs import personnel_commands as p, tag_commands as t
from choque.config import Branding
from choque.personnel import PersonnelService
async def check():
    assert 'limit' in inspect.signature(PersonnelService.ranking).parameters
    class Ranking:
        async def ranking(self, guild, start, end, limit):
            assert limit == 50
            return [dict(discord_id=i, total_ms=i*1000, rank_name='Soldado', status='ACTIVE') for i in range(50)]
    class Settings:
        async def get(self, *args): return 'UTC'
    bot = SimpleNamespace(config=SimpleNamespace(branding=Branding()), services=SimpleNamespace(settings=Settings(), personnel=Ranking()))
    embed, pages, page = await p.build_ranking_page(bot, SimpleNamespace(id=123), 'total', page=4)
    assert pages == 5 and page == 4 and '`41`' in embed.description and '`50`' in embed.description
    assert len(embed.description) <= 4096 and len(embed) <= 6000
    assert p.RankingPeriodView(persistent=True).is_persistent()
    assert p.RankingPageView(period='total', page=4, pages=5, owner_id=1, guild_id=123).next.disabled
    for status in ('AGUARDANDO_SET','ATENDIMENTO_ASSUMIDO','AGUARDANDO_CONFIRMACAO','PENDENCIA'):
        view = t.TagRequestCardView(dict(id=42, status=status))
        assert view.is_persistent() and any(b.custom_id == 'choque:tag:card:reject:42:v1' for b in view.children)
    assert not t.TagRequestCardView(dict(id=42, status='RECUSADO')).children
asyncio.run(check())
print('OFFLINE_REHEARSAL_OK')
"""
    subprocess.run(
        [sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {str(sandbox)!r});" + probe],
        cwd=sandbox,
        check=True,
    )


def prepare(root: Path, stage: Path) -> None:
    os.chmod(stage, 0o700)
    state_path = stage / "state.json"
    if state_path.exists():
        raise RuntimeError("Stage already prepared; use its existing verified state")
    payload = json.loads((stage / "payload.json").read_text(encoding="utf-8"))
    if set(payload["targets"]) != set(TARGETS):
        raise RuntimeError("Unexpected target paths")
    candidates = {
        path: patch_source((root / path).read_bytes(), changes)
        for path, changes in payload["targets"].items()
    }
    protected = protected_files(root)
    rehearse(root, stage, candidates)
    sys.path.insert(0, str(root))
    from choque.backups import create_consistent_backup

    source = root / "data/choque_bgr.db"
    if shutil.disk_usage(root).free < source.stat().st_size * 2:
        raise RuntimeError("Insufficient space for consistent backup")
    backup = create_consistent_backup(source, root / "data/security_backups")
    os.chmod(backup.path, 0o600)
    os.chmod(backup.manifest_path, 0o600)
    archive = stage / "code-before.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as output:
        for path in candidates:
            output.writestr(path, (root / path).read_bytes())
    os.chmod(archive, 0o600)
    for path, data in candidates.items():
        target = stage / "candidate" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    check_files(root, protected)
    state = dict(
        before={p: protected[p] for p in candidates},
        after={p: sha(d) for p, d in candidates.items()},
        protected={p: d for p, d in protected.items() if p not in candidates},
        archive_sha256=sha(archive.read_bytes()),
        backup=str(backup.path),
        backup_sha256=backup.sha256,
        schema=backup.migration,
        prepared_at=int(time.time() * 1000),
    )
    state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.chmod(state_path, 0o600)
    print(
        json.dumps(
            {
                "PREPARED": True,
                "before": state["before"],
                "after": state["after"],
                "protected_count": len(state["protected"]),
                "backup": state["backup"],
                "backup_sha256": backup.sha256,
                "schema": backup.migration,
                "code_backup_sha256": state["archive_sha256"],
            }
        )
    )


def install(root: Path, stage: Path, *, rollback: bool = False) -> None:
    state_path = stage / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    check_files(root, state["protected"])
    if rollback:
        for path in state["before"]:
            if sha((root / path).read_bytes()) not in {state["before"][path], state["after"][path]}:
                raise RuntimeError("Unrecognized production change: " + path)
    else:
        check_files(root, state["before"])
    archive = stage / "code-before.zip"
    if sha(archive.read_bytes()) != state["archive_sha256"]:
        raise RuntimeError("Code backup corrupted")
    with zipfile.ZipFile(archive) as saved:
        before = {path: saved.read(path) for path in state["before"]}
    for path, data in before.items():
        if sha(data) != state["before"][path]:
            raise RuntimeError("Backup entry corrupted: " + path)
    updates = (
        before
        if rollback
        else {path: (stage / "candidate" / path).read_bytes() for path in state["after"]}
    )
    if not rollback:
        for path, data in updates.items():
            if sha(data) != state["after"][path]:
                raise RuntimeError("Candidate corrupted: " + path)
    try:
        for path, data in updates.items():
            if not rollback or sha((root / path).read_bytes()) != state["before"][path]:
                atomic_write(root / path, data)
        check_files(root, state["before"] if rollback else state["after"])
        check_files(root, state["protected"])
    except BaseException:
        if not rollback:
            for path, data in before.items():
                atomic_write(root / path, data)
        raise
    state["rolled_back" if rollback else "installed_at"] = int(time.time() * 1000)
    atomic_write(state_path, json.dumps(state, indent=2).encode("utf-8"))
    print("ROLLBACK_OK" if rollback else "INSTALLED_OK sources=2")


def verify(root: Path, stage: Path) -> None:
    state = json.loads((stage / "state.json").read_text(encoding="utf-8"))
    check_files(root, state["after"])
    check_files(root, state["protected"])
    with urllib.request.urlopen("http://127.0.0.1:8080/health", timeout=10) as response:
        if response.status != 200:
            raise RuntimeError("API unhealthy")
    with sqlite3.connect(
        (root / "data/choque_bgr.db").as_uri() + "?mode=ro", uri=True
    ) as connection:
        rows = connection.execute(
            "SELECT last_heartbeat_at, started_at, clean_shutdown FROM bot_runtime"
        ).fetchall()
        ages = [int(time.time() * 1000) - int(row[0]) for row in rows]
        if (
            not rows
            or any(age < 0 or age > 150000 for age in ages)
            or any(row[2] or row[1] < state["installed_at"] for row in rows)
        ):
            raise RuntimeError("New-runtime heartbeat not yet confirmed")
        schema = connection.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0]
        if schema != state["schema"]:
            raise RuntimeError("Schema changed unexpectedly")
    print(
        json.dumps(
            {
                "VERIFIED": True,
                "api": 200,
                "heartbeat_ages_ms": ages,
                "schema": schema,
                "after": state["after"],
                "protected_count": len(state["protected"]),
            }
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["build", "prepare", "apply", "verify", "rollback"])
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--base", default="eef2782")
    args = parser.parse_args()
    root, stage = args.root.resolve(), args.stage.resolve()
    if (
        root == stage
        or root in stage.parents
        and stage.name in {"cogs", "choque", "scripts", "data"}
    ):
        raise RuntimeError("Unsafe stage directory")
    if args.phase == "build":
        build(root, stage, args.base)
    elif args.phase == "prepare":
        prepare(root, stage)
    elif args.phase == "verify":
        verify(root, stage)
    else:
        install(root, stage, rollback=args.phase == "rollback")


if __name__ == "__main__":
    main()
