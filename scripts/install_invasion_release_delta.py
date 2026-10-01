"""Guarded isolated release. Preserve runtime drift; never replace a whole checkout.

Payload and patch sources are staged under _invasion_release/source. The externally
reviewed manifest pins both preimages and payloads. Check mode writes only an
isolated rehearsal directory; apply requires the rehearsal DB evidence.
"""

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

INTEGRATIONS = frozenset(
    {
        "choque/bot.py",
        "choque/database.py",
        "choque/settings.py",
        "choque/services.py",
        "choque/rbac.py",
        "cogs/config_ui.py",
    }
)
NEW_FILES = frozenset(
    {
        "choque/invasions.py",
        "choque/invasion_operations.py",
        "choque/invasion_operations_schema.py",
        "choque/invasion_scheduler.py",
        "choque/invasion_notifications_schema.py",
        "choque/invasion_renderer.py",
        "cogs/invasion_commands.py",
    }
)
CERBERUS = frozenset({"cogs/shield_panel.py", "cogs/shield_system.py"})


def validate_manifest(root, manifest):
    if (
        set(manifest.get("preimages", {})) != INTEGRATIONS
        or set(manifest.get("payload", {})) != INTEGRATIONS | NEW_FILES | CERBERUS
        or set(manifest.get("updates", {})) != CERBERUS
    ):
        raise RuntimeError("Manifest scope is not the approved Invasions/CERBERUS release")
    for base in (root, root / "_invasion_release/source"):
        for path in manifest["payload"]:
            if not (base / path).resolve().is_relative_to(base.resolve()):
                raise RuntimeError("Release path escapes approved root")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def node(text, name, class_name=None):
    scope = ast.parse(text).body
    if class_name:
        scope = next(x for x in scope if isinstance(x, ast.ClassDef) and x.name == class_name).body
    matches = [
        x
        for x in scope
        if getattr(x, "name", None) == name
        or (
            isinstance(x, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == name for t in x.targets)
        )
    ]
    if len(matches) != 1:
        raise RuntimeError("Missing/ambiguous integration anchor: " + name)
    return matches[0]


def segment(text, name, class_name=None):
    found = node(text, name, class_name)
    start = min([found.lineno] + [x.lineno for x in getattr(found, "decorator_list", [])])
    return "".join(text.splitlines(keepends=True)[start - 1 : found.end_lineno])


def replace_method(text, source, class_name, name):
    found = node(text, name, class_name)
    start = min([found.lineno] + [x.lineno for x in getattr(found, "decorator_list", [])])
    lines = text.splitlines(keepends=True)
    lines[start - 1 : found.end_lineno] = [segment(source, name, class_name)]
    return "".join(lines)


def once(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError("Integration anchor changed: " + old[:60])
    return text.replace(old, new, 1)


def integrate(targets, sources):
    changed = dict(targets)
    bot = changed["choque/bot.py"]
    bot = once(
        bot,
        "from .members import MemberService",
        "from .invasion_operations import InvasionOperations\nfrom .invasion_scheduler import InvasionNotificationService\nfrom .members import MemberService",
    )
    bot = once(
        bot, '    "cogs.shield_system",', '    "cogs.shield_system",\n    "cogs.invasion_commands",'
    )
    bot = once(
        bot,
        "        recruitment.analysis_service = recruitment_analysis",
        "        invasions = InvasionOperations(database, audit)\n        invasion_notifications = InvasionNotificationService(database, audit, invasions)\n        recruitment.analysis_service = recruitment_analysis",
    )
    bot = once(
        bot,
        "            security=security,",
        "            security=security,\n            invasions=invasions,\n            invasion_notifications=invasion_notifications,",
    )
    changed["choque/bot.py"] = bot
    services = changed["choque/services.py"]
    services = once(
        services,
        "from .members import MemberService",
        "from .invasion_operations import InvasionOperations\nfrom .invasion_scheduler import InvasionNotificationService\nfrom .members import MemberService",
    )
    services = once(
        services,
        "    security: SecurityService",
        "    security: SecurityService\n    invasions: InvasionOperations | None = None\n    invasion_notifications: InvasionNotificationService | None = None",
    )
    changed["choque/services.py"] = services
    settings = changed["choque/settings.py"]
    definitions = next(
        x
        for x in ast.parse(settings).body
        if isinstance(x, ast.AnnAssign) and x.target.id == "MODULE_DEFINITIONS"
    )
    lines = settings.splitlines(keepends=True)
    lines.insert(definitions.end_lineno - 1, '    ("INVASIONS", "Invasões", "🎯"),\n')
    settings = "".join(lines)
    settings = once(
        settings,
        '        "audit_channel_id": None,',
        '        "audit_channel_id": None,\n        "invasion_panel_channel_id": None,\n        "invasion_setup_role_ids": [1544463608535056485, 1146622063004635306],\n        "invasion_responsible_role_ids": [],',
    )
    changed["choque/settings.py"] = settings
    rbac = changed["choque/rbac.py"]
    for anchor, permissions in [
        ("_MEMBER_PERMISSIONS", ("invasion.participate",)),
        ("_COMMAND_PERMISSIONS", ("invasion.manage", "invasion.setup", "invasion.review")),
        ("_HIGH_COMMAND_PERMISSIONS", ("invasion.settings", "invasion.override")),
    ]:
        rbac = once(
            rbac,
            "\n" + anchor + " = {",
            "\n" + anchor + " = {\n" + "".join(f'    "{p}",\n' for p in permissions).rstrip(),
        )
    changed["choque/rbac.py"] = rbac
    ui = changed["cogs/config_ui.py"]
    # Only the publisher method/INVASIONS branch and an additive button are integrated.
    ui = once(
        ui,
        '            "TICKET": "Publicar painel de atendimento",',
        '            "TICKET": "Publicar painel de atendimento",\n            "INVASIONS": "Publicar Central de Invasões",',
    )
    boundary = node(ui, "publish_panel_to_channel").lineno - 1
    lines = ui.splitlines(keepends=True)
    lines.insert(
        boundary,
        segment(sources["cogs/config_ui.py"], "invasions", "PanelsConfigurationView") + "\n\n",
    )
    ui = "".join(lines)
    ui = once(
        ui,
        '    elif panel_type in {"RECRUITMENT", "TICKET"}:',
        '    elif panel_type == "INVASIONS":\n        cog = bot.get_cog("InvasionCommands")\n        if not cog:\n            raise ValidationError("Módulo de invasões não carregado.")\n        message = await cog.publish_or_refresh(actor.guild, channel)\n        setting_key = "invasion_panel_channel_id"\n    elif panel_type in {"RECRUITMENT", "TICKET"}:',
    )
    changed["cogs/config_ui.py"] = ui
    database = changed["choque/database.py"]
    catalog = node(database, "MIGRATIONS")
    lines = database.splitlines(keepends=True)
    lines.insert(
        catalog.end_lineno - 1, "".join(f"    ({n}, MIGRATION_{n:03}),\n" for n in range(95, 99))
    )
    definitions = (
        segment(sources["choque/database.py"], "MIGRATION_095")
        + "\n"
        + segment(sources["choque/database.py"], "MIGRATION_096")
        + "\n"
    )
    lines.insert(catalog.lineno - 1, definitions)
    database = "".join(lines)
    database = once(
        database,
        "import aiosqlite",
        "import aiosqlite\nfrom .invasion_operations_schema import MIGRATION_097\nfrom .invasion_notifications_schema import MIGRATION_098",
    )
    database = replace_method(database, sources["choque/database.py"], "Database", "_migrate")
    migration = node(database, "_migrate", "Database")
    lines = database.splitlines(keepends=True)
    lines.insert(
        migration.lineno - 1,
        segment(sources["choque/database.py"], "_sql_statements", "Database") + "\n",
    )
    changed["choque/database.py"] = "".join(lines)
    for path, text in changed.items():
        compile(text, path, "exec")
    return changed


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".invasion-release-")
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def prepare(root, manifest):
    validate_manifest(root, manifest)
    source = root / "_invasion_release" / "source"
    blobs = {p: (source / p).read_bytes() for p in manifest["payload"]}
    for path, expected in manifest["payload"].items():
        if digest(blobs[path]) != expected:
            raise RuntimeError("Payload changed: " + path)
        if path.endswith(".py"):
            compile(blobs[path], path, "exec")
    targets = {p: (root / p).read_bytes() for p in manifest["preimages"]}
    for path, expected in manifest["preimages"].items():
        if digest(targets[path]) != expected:
            raise RuntimeError("Runtime changed since preflight: " + path)
    sources = {p: blobs[p].decode("utf-8") for p in manifest["preimages"]}
    replacements = integrate({p: v.decode("utf-8") for p, v in targets.items()}, sources)
    result = {p: text.encode("utf-8") for p, text in replacements.items()}
    for path, data in blobs.items():
        if path not in manifest["preimages"]:
            if (root / path).exists():
                # CERBERUS is an explicit reviewed update; new invasion files must be absent.
                expected = manifest.get("updates", {}).get(path)
                if expected is None or digest((root / path).read_bytes()) != expected:
                    raise RuntimeError("Existing payload not approved for replacement: " + path)
            result[path] = data
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    release = root / "_invasion_release"
    manifest = json.loads((release / "manifest.json").read_text("utf-8"))
    validate_manifest(root, manifest)
    for path, expected in manifest["payload"].items():
        if digest((release / "source" / path).read_bytes()) != expected:
            raise RuntimeError("Payload changed: " + path)
    marker = release / "applied.json"
    if marker.exists():
        hashes = json.loads(marker.read_text("utf-8"))
        if all(
            (root / p).is_file() and digest((root / p).read_bytes()) == value
            for p, value in hashes.items()
        ):
            print("INVASION_ALREADY_APPLIED")
            return
        raise RuntimeError("Partial installation or changed release after apply")
    replacements = prepare(root, manifest)
    expected = {p: digest(v) for p, v in replacements.items()}
    print(
        json.dumps(
            {
                "files": len(expected),
                "mode": "apply" if args.apply else "rehearse",
                "hashes": expected,
            }
        )
    )
    if not args.apply:
        stage = release / "rehearsal"
        stage.mkdir(parents=True, exist_ok=True)
        for directory in ("choque", "cogs", "command_center"):
            shutil.copytree(
                root / directory,
                stage / directory,
                dirs_exist_ok=True,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
        for path, data in replacements.items():
            atomic(stage / path, data)
        atomic(release / "planned.json", json.dumps(expected, sort_keys=True).encode())
        print("REHEARSAL_READY " + str(stage))
        return
    if json.loads((release / "planned.json").read_text()) != expected:
        raise RuntimeError("Rehearsal no longer matches payload")
    proof = json.loads((release / "verified.json").read_text())
    if (
        proof.get("hashes") != expected
        or proof.get("migration") != 98
        or proof.get("integrity") != "ok"
        or proof.get("fk") != 0
        or not proof.get("bootstrap")
        or not manifest.get("backup_sha256")
        or proof.get("backup_sha256") != manifest.get("backup_sha256")
    ):
        raise RuntimeError("Migration/boot rehearsal proof is missing")
    backup = (
        root / "data" / ("invasion-code-backup-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ"))
    )
    backup.mkdir(parents=True, exist_ok=False)
    for path in replacements:
        if not (backup / path).resolve().is_relative_to(backup.resolve()):
            raise RuntimeError("Backup path escapes approved root")
    previous = {p: (root / p).read_bytes() if (root / p).exists() else None for p in replacements}
    for path, data in previous.items():
        if data is not None:
            atomic(backup / path, data)
    changed = []
    try:
        for path, data in replacements.items():
            atomic(root / path, data)
            changed.append(path)
        atomic(marker, json.dumps(expected, sort_keys=True).encode())
    except BaseException:
        for path in reversed(changed):
            if previous[path] is None:
                (root / path).unlink()
            else:
                atomic(root / path, previous[path])
        raise
    print("INVASION_DELTA_APPLIED code_backup=" + str(backup))


if __name__ == "__main__":
    main()
