"""Apply only reviewed Shield wiring while preserving existing runtime code."""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import shutil
import tempfile
from datetime import UTC, datetime
from pathlib import Path

EXPECTED = {
    "choque/bot.py": "de6b8b8b9c86013f3d799a20b8a4ea565ebde89b69f55365beebec083ff8964f",
    "choque/settings.py": "0838aeac80b9be542e50fecd05b675e7a89085a2b7973a9348b4a13f56b5b583",
    "choque/database.py": "dec20cc3a0c824b57cb179cf6cabbd48c02168a3655202a3ed48890f96e7211a",
}
SOURCE = {
    "choque/bot.py": "9d7448a1bb216fb2dbc147c336056bb798b0ffb1e1fae24482bda78e1db2961b",
    "choque/settings.py": "27ad369b3e96c408e949c770dd46c88efb73ca6e3c6c81fa6d10ae3ec2f27f13",
    "choque/database.py": "1e6e4a3548a8437cf8579cc3879680ab991129592ba40eb8d5d8e6c4f6627be8",
}
PAYLOAD = {
    "choque/member_access.py": "d9821acf67c8ef1628a52f3d4ce05711926bfe17aab2c7a5167fe34b37224178",
    "choque/shield_engine.py": "6aad5828a2d8de791e8e90900ad943577b5f6d37f1d8ec74ace9f4f486c7886a",
    "choque/shield_store.py": "4ce93bc99d2aa5d78f19aa6ac1118896e977ca789604b8242b65673e14057480",
    "cogs/member_access_system.py": "c5be5c45f5d2802f75bd0dbef8dc22bbc19627cf1485b30ed858975a6def2893",
    "cogs/shield_panel.py": "8017aa6fa8dbcb29c8dd152df60a5dc6ceccdc5fc49db1994990bb6fadcaa6cc",
    "cogs/shield_system.py": "9daa6cb1eb5b19b4523ba7edb1da3f04828a69ee145b13ec6d7c8207fbd62b43",
}


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def assignment(text: str, name: str) -> ast.Assign | None:
    found = [n for n in ast.parse(text).body if isinstance(n, ast.Assign)
             and any(isinstance(t, ast.Name) and t.id == name for t in n.targets)]
    if len(found) > 1:
        raise RuntimeError("duplicate assignment: " + name)
    return found[0] if found else None


def atomic_write(path: Path, text: str) -> None:
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".shield-")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        shutil.copymode(path, temporary)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    for path, expected in PAYLOAD.items():
        payload = (root / path).read_text(encoding="utf-8")
        if digest(payload) != expected:
            raise RuntimeError("release payload fingerprint mismatch: " + path)
        compile(payload, path, "exec")
    print("PAYLOAD_VERIFIED files=6")
    source_root = root / "_shield_release" / "source"
    sources = {p: (source_root / p).read_text(encoding="utf-8") for p in SOURCE}
    for path, expected in SOURCE.items():
        if digest(sources[path]) != expected:
            raise RuntimeError("release source fingerprint mismatch: " + path)
    targets = {p: (root / p).read_text(encoding="utf-8") for p in EXPECTED}
    migration = assignment(sources["choque/database.py"], "MIGRATION_094")
    assert migration is not None
    existing = assignment(targets["choque/database.py"], "MIGRATION_094")
    if existing is not None:
        catalog = assignment(targets["choque/database.py"], "MIGRATIONS")
        assert catalog is not None and isinstance(catalog.value, ast.Tuple)
        count = sum(isinstance(n, ast.Tuple) and isinstance(n.elts[0], ast.Constant)
                    and n.elts[0].value == 94 for n in catalog.value.elts)
        if (ast.literal_eval(existing.value) == ast.literal_eval(migration.value)
                and count == 1 and all(targets[p] == sources[p]
                for p in ("choque/bot.py", "choque/settings.py"))):
            print("DELTA_ALREADY_APPLIED")
            return
        raise RuntimeError("unexpected partial or different Shield installation")
    for path, expected in EXPECTED.items():
        if digest(targets[path]) != expected:
            raise RuntimeError("runtime changed since preflight: " + path)
    database = targets["choque/database.py"]
    catalog = assignment(database, "MIGRATIONS")
    assert catalog is not None and isinstance(catalog.value, ast.Tuple)
    lines = database.splitlines(keepends=True)
    closing = catalog.value.end_lineno - 1
    if lines[closing].strip() != ")":
        raise RuntimeError("unexpected migration catalog formatting")
    lines.insert(closing, "    (94, MIGRATION_094),\n")
    definition = ast.get_source_segment(sources["choque/database.py"], migration)
    assert definition is not None
    lines.insert(catalog.lineno - 1, definition + "\n\n")
    replacements = {"choque/bot.py": sources["choque/bot.py"],
                    "choque/settings.py": sources["choque/settings.py"],
                    "choque/database.py": "".join(lines)}
    for path, text in replacements.items():
        compile(text, path, "exec")
    print(json.dumps({"mode": "apply" if args.apply else "check",
                      "files": {p: {"before": digest(targets[p]), "after": digest(t)}
                                for p, t in replacements.items()}}))
    if not args.apply:
        return
    backup = root / "data" / ("shield-code-backup-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"))
    backup.mkdir(parents=True, exist_ok=False)
    for path in replacements:
        destination = backup / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / path, destination)
    changed = []
    try:
        for path, text in replacements.items():
            atomic_write(root / path, text)
            changed.append(path)
    except BaseException:
        for path in reversed(changed):
            shutil.copy2(backup / path, root / path)
        raise
    print("DELTA_APPLIED code_backup=" + str(backup))


if __name__ == "__main__":
    main()
