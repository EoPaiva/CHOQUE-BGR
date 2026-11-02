"""Guarded source overlay for the administrative centers and ticket-role boundary.

Preparation and rehearsal run on the provider; no production data leaves it.
"""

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

NEW_FILES = (
    "choque/admin_center_schema.py",
    "choque/pending_center.py",
    "choque/delivery_center.py",
    "choque/ticket_access.py",
    "cogs/pending_center.py",
    "cogs/delivery_center.py",
    "cogs/pending_shift_review.py",
)
PATCH_FILES = (
    "choque/database.py",
    "choque/rbac.py",
    "cogs/personnel_commands.py",
    "cogs/operations_commands.py",
    "cogs/ticket_commands.py",
    "command_center/security.py",
    "command_center/app.py",
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(node):
    return sha(ast.dump(node, include_attributes=False).encode())


def nodes(tree):
    result = {}
    for node in tree.body:
        name = getattr(node, "name", None)
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            name = getattr(node.targets[0], "id", None)
        if name:
            if name in result:
                raise RuntimeError("Duplicate symbol: " + name)
            result[name] = node
    return result


def source_segment(text, node):
    first = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
    return "".join(text.splitlines(keepends=True)[first - 1 : node.end_lineno]).rstrip()


def changes(old, new, prefix=""):
    before, after = nodes(ast.parse(old)), nodes(ast.parse(new))
    result = []
    for name, node in after.items():
        previous = before.get(name)
        if previous is not None and fingerprint(previous) == fingerprint(node):
            continue
        if isinstance(node, ast.ClassDef) and name not in {"WebActor", "PersonnelProcessesView"}:
            if previous is None:
                raise RuntimeError("Unexpected new class: " + name)
            # Only changed methods are replaced, leaving unrelated runtime methods intact.
            b, a = nodes(previous), nodes(node)
            for method, current in a.items():
                prior = b.get(method)
                if prior is None or fingerprint(prior) != fingerprint(current):
                    result.append(
                        dict(
                            path=f"{name}.{method}",
                            before=fingerprint(prior) if prior else None,
                            source=source_segment(new, current),
                        )
                    )
        else:
            result.append(
                dict(
                    path=prefix + name,
                    before=fingerprint(previous) if previous else None,
                    source=source_segment(new, node),
                )
            )
    return result


def patch_source(raw, patch):
    text = raw.decode("utf-8-sig")
    tree = ast.parse(text)
    top = nodes(tree)
    edits, additions = [], []
    for change in patch["changes"]:
        parts = change["path"].split(".")
        parent = top
        if len(parts) == 2:
            if parts[0] not in top:
                raise RuntimeError("Missing class: " + parts[0])
            parent = nodes(top[parts[0]])
        current = parent.get(parts[-1])
        if change.get("operation") == "append_migration_103":
            if (
                change["path"] != "MIGRATIONS"
                or current is None
                or not isinstance(current.value, ast.Tuple)
            ):
                raise RuntimeError("Unexpected migration catalog shape")
            catalog = [(e.elts[0].value, ast.unparse(e.elts[1])) for e in current.value.elts]
            reference = [tuple(row) for row in change["catalog_before"]]
            # Production deliberately omits the unrelated intensive-course93
            # migration. Preserve that omission rather than running it on deploy.
            allowed = (reference, [row for row in reference if row[0] != 93])
            if catalog not in allowed:
                raise RuntimeError("Unrecognized migration catalog drift")
            replacement = (
                "MIGRATIONS = (\n"
                + "".join(f"    ({version}, {name}),\n" for version, name in catalog)
                + "    (103, MIGRATION_103),\n)\n"
            )
            edits.append((current.lineno - 1, current.end_lineno, replacement))
            continue
        wanted_source = change["source"]
        if len(parts) == 2:
            wanted_source = "class _Candidate:\n" + "\n".join(
                "    " + line if line else line for line in wanted_source.splitlines()
            )
            wanted = next(iter(nodes(ast.parse(wanted_source).body[0]).values()))
        else:
            wanted = next(iter(nodes(ast.parse(wanted_source)).values()))
        if current is not None and fingerprint(current) == fingerprint(wanted):
            continue
        alternatives = set(change.get("before_alternatives", []))
        if change["before"] is None and current is None:
            if len(parts) != 1:
                raise RuntimeError("Unexpected nested addition: " + change["path"])
            additions.append(change["source"])
            continue
        if change["before"] is None and not alternatives:
            if current is not None or len(parts) != 1:
                raise RuntimeError("Unexpected existing symbol: " + change["path"])
        if current is None or fingerprint(current) not in alternatives | {change["before"]}:
            raise RuntimeError("Runtime symbol drift: " + change["path"])
        start = min([current.lineno] + [d.lineno for d in getattr(current, "decorator_list", [])])
        replacement = change["source"]
        if len(parts) == 2:
            replacement = "\n".join(
                "    " + line if line else line for line in replacement.splitlines()
            )
        edits.append((start - 1, current.end_lineno, replacement + "\n"))
    lines = text.splitlines(keepends=True)
    for start, end, value in sorted(edits, reverse=True):
        lines[start:end] = [value]
    text = "".join(lines)
    imports = {
        fingerprint(n) for n in ast.parse(text).body if isinstance(n, ast.Import | ast.ImportFrom)
    }
    added_imports = [
        s for s in patch["imports"] if fingerprint(ast.parse(s).body[0]) not in imports
    ]
    if added_imports:
        parsed = ast.parse(text)
        position = max(
            n.end_lineno for n in parsed.body if isinstance(n, ast.Import | ast.ImportFrom)
        )
        lines = text.splitlines(keepends=True)
        lines[position:position] = ["\n".join(added_imports) + "\n"]
        text = "".join(lines)
    if additions:
        text += "\n\n" + "\n\n".join(additions) + "\n"
    compile(text, "guarded candidate", "exec")
    return text.encode("utf-8")


def build(root, prepared, stage, base):
    stage.mkdir(parents=True, exist_ok=False)
    payload = {"base": base, "new": {}, "patches": {}}
    preimages_path = root / "scripts/release_fixtures/ticket_runtime_preimages_20261102.json"
    preimages = json.loads(preimages_path.read_text(encoding="utf-8"))
    for path in NEW_FILES:
        payload["new"][path] = (prepared / path).read_text(encoding="utf-8")
    for path in PATCH_FILES:
        old = subprocess.check_output(["git", "show", f"{base}:{path}"], cwd=root).decode("utf-8")
        new = (prepared / path).read_text(encoding="utf-8")
        previous_imports = {
            fingerprint(n)
            for n in ast.parse(old).body
            if isinstance(n, ast.Import | ast.ImportFrom)
        }
        imports = [
            source_segment(new, n)
            for n in ast.parse(new).body
            if isinstance(n, ast.Import | ast.ImportFrom) and fingerprint(n) not in previous_imports
        ]
        entries = changes(old, new)
        # Method snippets must be standalone before nesting in the runtime class.
        import textwrap

        for entry in entries:
            entry["source"] = textwrap.dedent(entry["source"])
            key = path + "::" + entry["path"]
            if key in preimages:
                entry["before_alternatives"] = [preimages[key]]
            if path == "choque/database.py" and entry["path"] == "MIGRATIONS":
                entry["operation"] = "append_migration_103"
                catalog = nodes(ast.parse(old))["MIGRATIONS"].value.elts
                entry["catalog_before"] = [
                    (e.elts[0].value, ast.unparse(e.elts[1])) for e in catalog
                ]
        payload["patches"][path] = {"changes": entries, "imports": imports}
    (stage / "payload.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    shutil.copyfile(Path(__file__), stage / "release.py")
    print("BUNDLE_BUILT", len(NEW_FILES), "new", len(PATCH_FILES), "guarded patches")


def protected_files(root):
    files = [
        p
        for name in ("choque", "cogs", "command_center", "scripts", "assets")
        for p in (root / name).rglob("*")
        if p.is_file() and (p.suffix == ".py" or name == "assets")
    ]
    files += [root / p for p in ("main.py", "requirements.txt", "discloud.config")]
    return {p.relative_to(root).as_posix(): sha(p.read_bytes()) for p in files if p.is_file()}


def check_files(root, expected):
    for path, digest in expected.items():
        if not (root / path).is_file() or sha((root / path).read_bytes()) != digest:
            raise RuntimeError("Protected file drift: " + path)


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".release-")
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, path.stat().st_mode & 0o777 if path.exists() else 0o644)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def rehearse(root, stage, candidate, backup):
    sandbox = Path(tempfile.mkdtemp(prefix="rehearsal-", dir=stage))
    for folder in ("choque", "cogs", "command_center"):
        for source in (root / folder).rglob("*.py"):
            target = sandbox / source.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source.read_bytes())
    for path, data in candidate.items():
        target = sandbox / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    shutil.copyfile(backup, sandbox / "rehearsal.db")
    probe = """
import asyncio,sqlite3,hashlib
from pathlib import Path
from choque.config import AppConfig,Branding
from choque.database import Database,MIGRATIONS
from choque.bot import ChoqueBot
from cogs.personnel_commands import PersonnelProcessesView
from cogs.pending_center import PendingView
from cogs.delivery_center import DeliveryView
def signatures():
    with sqlite3.connect('rehearsal.db') as db:
        tables=[r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name NOT IN ('schema_migrations','pending_center_followup')")]
        return {t:hashlib.sha256(repr(db.execute('SELECT * FROM "'+t+'" ORDER BY rowid').fetchall()).encode()).hexdigest() for t in tables}
async def check():
    before=signatures(); db=Database(Path('rehearsal.db')); await db.open(); await db.close()
    assert signatures()==before, 'Migration changed existing rows'
    assert MIGRATIONS[-1][0]==103 and all(v!=102 for v,_ in MIGRATIONS)
    bot=ChoqueBot(AppConfig(None,Path('rehearsal.db'),Path('absent.db'),123,'ERROR',Branding()),check_mode=True)
    try:
        await bot.setup_hook()
        assert bot.get_cog('TicketCommands') and bot.get_cog('PersonnelCommands')
        assert {'Pendências','Entregas'} <= {c.label for c in PersonnelProcessesView().children}
    finally: await bot.close()
asyncio.run(check())
print('RUNTIME_REHEARSAL_OK schema=103 original_rows=preserved Gateway=none')
"""
    subprocess.run(
        [sys.executable, "-I", "-c", f"import sys;sys.path.insert(0,{str(sandbox)!r});" + probe],
        cwd=sandbox,
        check=True,
    )


def prepare(root, stage):
    if (stage / "state.json").exists():
        raise RuntimeError("Stage already prepared")
    payload = json.loads((stage / "payload.json").read_text(encoding="utf-8"))
    if set(payload["new"]) != set(NEW_FILES) or set(payload["patches"]) != set(PATCH_FILES):
        raise RuntimeError("Unexpected payload targets")
    candidates = {}
    for path, source in payload["new"].items():
        if (root / path).exists():
            raise RuntimeError("New path already exists: " + path)
        compile(source, path, "exec")
        candidates[path] = source.encode("utf-8")
    for path, patch in payload["patches"].items():
        candidates[path] = patch_source((root / path).read_bytes(), patch)
    protected = protected_files(root)
    sys.path.insert(0, str(root))
    from choque.backups import create_consistent_backup
    from choque.config import AppConfig

    config = AppConfig.load()
    backup = create_consistent_backup(config.database_path, root / "data/security_backups")
    os.chmod(backup.path, 0o600)
    rehearse(root, stage, candidates, backup.path)
    with zipfile.ZipFile(stage / "before.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for path in PATCH_FILES:
            archive.writestr(path, (root / path).read_bytes())
    for path, data in candidates.items():
        target = stage / "candidate" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    check_files(root, protected)
    state = dict(
        before={p: protected[p] for p in PATCH_FILES},
        after={p: sha(b) for p, b in candidates.items()},
        protected={p: h for p, h in protected.items() if p not in candidates},
        archive_sha256=sha((stage / "before.zip").read_bytes()),
        backup=str(backup.path),
        schema_before=backup.migration,
    )
    atomic_write(stage / "state.json", json.dumps(state, indent=2).encode())
    print(
        "PREPARED_OK",
        "sources",
        len(candidates),
        "protected",
        len(state["protected"]),
        "schema_before",
        backup.migration,
    )


def install(root, stage, rollback=False):
    state = json.loads((stage / "state.json").read_text(encoding="utf-8"))
    check_files(root, state["protected"])
    if sha((stage / "before.zip").read_bytes()) != state["archive_sha256"]:
        raise RuntimeError("Code backup corrupted")
    with zipfile.ZipFile(stage / "before.zip") as archive:
        before = {p: archive.read(p) for p in PATCH_FILES}
    if any(sha(data) != state["before"][p] for p, data in before.items()):
        raise RuntimeError("Code backup entry corrupted")
    if rollback:
        check_files(root, state["after"])
        for path, data in before.items():
            atomic_write(root / path, data)
        # Additive files can stay unreferenced; no database restoration/deletion.
        check_files(root, state["before"])
        print("CODE_ROLLBACK_OK database=preserved")
        return
    check_files(root, state["before"])
    for path in NEW_FILES:
        if (root / path).exists() and sha((root / path).read_bytes()) != state["after"][path]:
            raise RuntimeError("Unexpected new-file preimage: " + path)
    candidates = {p: (stage / "candidate" / p).read_bytes() for p in state["after"]}
    if any(sha(data) != state["after"][p] for p, data in candidates.items()):
        raise RuntimeError("Candidate corrupted")
    try:
        for path, data in candidates.items():
            atomic_write(root / path, data)
        check_files(root, state["after"])
        check_files(root, state["protected"])
    except BaseException:
        for path, data in before.items():
            atomic_write(root / path, data)
        raise
    state["installed_at"] = int(time.time() * 1000)
    atomic_write(stage / "state.json", json.dumps(state, indent=2).encode())
    print("INSTALLED_OK", len(candidates))


def verify(root, stage):
    state = json.loads((stage / "state.json").read_text(encoding="utf-8"))
    check_files(root, state["after"])
    check_files(root, state["protected"])
    with urllib.request.urlopen("http://127.0.0.1:8080/health", timeout=10) as response:
        assert response.status == 200
    sys.path.insert(0, str(root))
    from choque.config import AppConfig

    db_path = AppConfig.load().database_path.resolve()
    with sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True) as db:
        assert db.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0] == 103
        assert not db.execute("SELECT 1 FROM schema_migrations WHERE version=102").fetchone()
        assert db.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        rows = db.execute(
            "SELECT last_heartbeat_at,started_at,clean_shutdown FROM bot_runtime"
        ).fetchall()
        ages = [int(time.time() * 1000) - r[0] for r in rows]
        assert rows and all(0 <= age < 150000 for age in ages)
        assert all(not r[2] and r[1] >= state["installed_at"] for r in rows)
    print(
        "VERIFIED_OK schema=103 api=200 protected=",
        len(state["protected"]),
        "heartbeat_ages_ms=",
        ages,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("build", "prepare", "apply", "verify", "rollback"))
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--prepared", type=Path)
    parser.add_argument("--base", default="7de89872cc5a73b0cf9f0b603158f9137fc19454")
    args = parser.parse_args()
    args.root = args.root.resolve()
    args.stage = args.stage.resolve()
    if args.phase == "build":
        build(args.root, args.prepared, args.stage, args.base)
    elif args.phase == "prepare":
        prepare(args.root, args.stage)
    elif args.phase in {"apply", "rollback"}:
        install(args.root, args.stage, args.phase == "rollback")
    else:
        verify(args.root, args.stage)


if __name__ == "__main__":
    main()
