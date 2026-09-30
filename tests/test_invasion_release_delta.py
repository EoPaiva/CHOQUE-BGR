from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from scripts import install_invasion_release_delta as delta

REPO = Path(__file__).resolve().parents[1]
INTEGRATIONS = [
    "choque/bot.py",
    "choque/database.py",
    "choque/settings.py",
    "choque/services.py",
    "choque/rbac.py",
    "cogs/config_ui.py",
]
PAYLOAD = [
    "choque/invasions.py",
    "choque/invasion_operations.py",
    "choque/invasion_operations_schema.py",
    "choque/invasion_scheduler.py",
    "choque/invasion_notifications_schema.py",
    "choque/invasion_renderer.py",
    "cogs/invasion_commands.py",
    "cogs/shield_panel.py",
    "cogs/shield_system.py",
]


def fixture(root):
    manifest = {"preimages": {}, "payload": {}, "updates": {}, "backup_sha256": "a" * 64}
    for path in INTEGRATIONS:
        previous = subprocess.check_output(["git", "show", f"75e57a3:{path}"], cwd=REPO)
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(previous)
        manifest["preimages"][path] = delta.digest(previous)
    for path in INTEGRATIONS + PAYLOAD:
        data = (REPO / path).read_bytes()
        target = root / "_invasion_release" / "source" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        manifest["payload"][path] = delta.digest(data)
        if path in delta.CERBERUS:
            original = root / path
            original.parent.mkdir(parents=True, exist_ok=True)
            original.write_bytes(data)
            manifest["updates"][path] = delta.digest(data)
    return manifest


@pytest.mark.parametrize("path", ["../outside.py", "C:/outside.py", "choque/recruitment.py"])
def test_manifest_rejects_out_of_scope_paths_before_reading(tmp_path, path):
    manifest = fixture(tmp_path)
    manifest["payload"][path] = "a" * 64
    with pytest.raises(RuntimeError, match="Manifest scope"):
        delta.prepare(tmp_path, manifest)


def test_manifest_rejects_symlink_escape(tmp_path):
    manifest = fixture(tmp_path)
    target = tmp_path / "_invasion_release/source/choque/invasions.py"
    target.unlink()
    outside = tmp_path.parent / (tmp_path.name + "-outside.py")
    outside.write_text("# outside")
    try:
        target.symlink_to(outside)
    except OSError:
        pytest.skip("Symlink creation unavailable on this Windows account")
    with pytest.raises(RuntimeError, match="escapes"):
        delta.prepare(tmp_path, manifest)


def test_delta_preserves_unrelated_runtime_and_inserts_only_reviewed_wiring(tmp_path):
    manifest = fixture(tmp_path)
    database = tmp_path / "choque/database.py"
    database.write_text(
        database.read_text(encoding="utf-8") + "\nRUNTIME_DRIFT_KEEP = True\n", encoding="utf-8"
    )
    manifest["preimages"]["choque/database.py"] = delta.digest(database.read_bytes())
    replacements = delta.prepare(tmp_path, manifest)
    assert b"RUNTIME_DRIFT_KEEP = True" in replacements["choque/database.py"]
    assert b"(98, MIGRATION_098)" in replacements["choque/database.py"]
    assert b"InvasionCommands" not in replacements["choque/bot.py"]  # registered through cog path
    assert b"cogs.invasion_commands" in replacements["choque/bot.py"]
    assert replacements["cogs/config_ui.py"].count(b"async def invasions(") == 1
    for name, data in replacements.items():
        compile(data, name, "exec")
    assert not (tmp_path / "choque/invasions.py").exists()  # prepare never applies


def test_changed_preimage_or_payload_refuses_any_mutation(tmp_path):
    manifest = fixture(tmp_path)
    before = {path: (tmp_path / path).read_bytes() for path in INTEGRATIONS}
    payload = tmp_path / "_invasion_release/source/choque/invasions.py"
    payload.write_bytes(payload.read_bytes() + b"\n# changed")
    with pytest.raises(RuntimeError, match="Payload changed"):
        delta.prepare(tmp_path, manifest)
    assert all((tmp_path / path).read_bytes() == value for path, value in before.items())
    manifest["payload"]["choque/invasions.py"] = delta.digest(payload.read_bytes())
    (tmp_path / "choque/bot.py").write_bytes(before["choque/bot.py"] + b"\n# new concurrent writer")
    with pytest.raises(RuntimeError, match="Runtime changed"):
        delta.prepare(tmp_path, manifest)


def test_apply_requires_rehearsal_and_compensates_failed_write(tmp_path, monkeypatch):
    manifest = fixture(tmp_path)
    # Only these directories are needed for this installer fixture.
    (tmp_path / "command_center").mkdir()
    release = tmp_path / "_invasion_release"
    (release / "manifest.json").write_text(json.dumps(manifest))
    monkeypatch.setattr("sys.argv", ["install", "--root", str(tmp_path)])
    delta.main()
    hashes = json.loads((release / "planned.json").read_text())
    monkeypatch.setattr("sys.argv", ["install", "--root", str(tmp_path), "--apply"])
    with pytest.raises(FileNotFoundError):
        delta.main()
    (release / "verified.json").write_text(
        json.dumps(
            {
                "hashes": hashes,
                "migration": 98,
                "integrity": "ok",
                "fk": 0,
                "bootstrap": True,
                "backup_sha256": "b" * 64,
            }
        )
    )
    with pytest.raises(RuntimeError, match="proof is missing"):
        delta.main()
    proof = json.loads((release / "verified.json").read_text())
    proof["backup_sha256"] = manifest["backup_sha256"]
    (release / "verified.json").write_text(json.dumps(proof))
    previous = {path: (tmp_path / path).read_bytes() for path in INTEGRATIONS}
    real = delta.atomic
    failed = [False]

    def atomic(path, data):
        if path == tmp_path / "choque/services.py" and not failed[0]:
            failed[0] = True
            raise OSError("failure")
        return real(path, data)

    monkeypatch.setattr(delta, "atomic", atomic)
    with pytest.raises(OSError, match="failure"):
        delta.main()
    assert all((tmp_path / path).read_bytes() == value for path, value in previous.items())
    assert not (release / "applied.json").exists()
    monkeypatch.setattr(delta, "atomic", real)
    delta.main()
    assert (release / "applied.json").exists()
    delta.main()  # exact installed hashes are idempotent
