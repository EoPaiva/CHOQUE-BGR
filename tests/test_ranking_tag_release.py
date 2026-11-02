import ast
import json
import zipfile
from pathlib import Path

import pytest

from scripts import ranking_tag_release as release
from scripts.ranking_tag_release import fingerprint, patch_source


def change(before, after):
    return {"target": {"before_ast": fingerprint(ast.parse(before).body[0]), "source": after}}


def test_symbol_overlay_preserves_unrelated_production_drift_and_crlf():
    before = "def target():\n    return 20"
    original = b"# live-only change\r\ndef untouched():\r\n    return 'preserve'\r\n\r\ndef target():\r\n    return 20\r\n"
    result = patch_source(original, change(before, "def target():\n    return 50"))
    assert result == original.replace(b"return 20", b"return 50")


def test_symbol_overlay_refuses_changed_target_before_writing():
    with pytest.raises(RuntimeError, match="Changed production symbol"):
        patch_source(
            b"def target():\n    return 30\n",
            change("def target():\n    return 20", "def target():\n    return 50"),
        )


def test_symbol_overlay_refuses_colliding_new_names():
    with pytest.raises(RuntimeError, match="New name already exists"):
        patch_source(
            b"LIMIT=7\ndef target():\n    return 20\n",
            change("def target():\n    return 20", "LIMIT=50\ndef target():\n    return LIMIT"),
        )


def test_symbol_overlay_adds_only_reviewed_helpers():
    result = patch_source(
        b"def target():\n    return 20\n",
        change(
            "def target():\n    return 20",
            "LIMIT=50\ndef target():\n    return LIMIT\ndef helper():\n    return target()",
        ),
    )
    namespace = {}
    exec(result, namespace)
    assert namespace["target"]() == 50
    assert namespace["helper"]() == 50


def test_local_release_bundle_only_contains_the_two_authorized_modules(tmp_path):
    import json

    from scripts.ranking_tag_release import build

    repository = Path(__file__).resolve().parents[1]
    stage = tmp_path / "stage"
    build(repository, stage, "eef2782")
    bundle = json.loads((stage / "payload.json").read_text(encoding="utf-8"))
    assert set(bundle["targets"]) == {"cogs/personnel_commands.py", "cogs/tag_commands.py"}
    assert set(path.name for path in stage.iterdir()) == {"payload.json", "release.py"}


@pytest.fixture
def recovery(tmp_path):
    root, stage = tmp_path / "root", tmp_path / "stage"
    root.mkdir()
    stage.mkdir()
    before = {"one.py": b"original one", "two.py": b"original two"}
    after = {"one.py": b"candidate one", "two.py": b"candidate two"}
    with zipfile.ZipFile(stage / "code-before.zip", "w") as saved:
        for path, data in before.items():
            saved.writestr(path, data)
            (root / path).write_bytes(after[path])
    (root / "protected.py").write_bytes(b"untouched")
    state = dict(
        before={p: release.sha(d) for p, d in before.items()},
        after={p: release.sha(d) for p, d in after.items()},
        protected={"protected.py": release.sha(b"untouched")},
        archive_sha256=release.sha((stage / "code-before.zip").read_bytes()),
    )
    (stage / "state.json").write_text(json.dumps(state))
    return root, stage, before, after


def test_recovery_accepts_partial_install_and_is_idempotent(recovery):
    root, stage, before, after = recovery
    (root / "two.py").write_bytes(before["two.py"])
    release.install(root, stage, rollback=True)
    release.install(root, stage, rollback=True)
    assert all((root / p).read_bytes() == data for p, data in before.items())


def test_recovery_resumes_after_interrupted_rollback(recovery, monkeypatch):
    root, stage, before, after = recovery
    original = release.atomic_write

    def interrupted(path, data):
        if path.name == "two.py":
            raise OSError("simulated interrupted rollback")
        original(path, data)

    monkeypatch.setattr(release, "atomic_write", interrupted)
    with pytest.raises(OSError, match="simulated"):
        release.install(root, stage, rollback=True)
    monkeypatch.setattr(release, "atomic_write", original)
    release.install(root, stage, rollback=True)
    assert all((root / p).read_bytes() == data for p, data in before.items())


def test_recovery_refuses_unrecognized_remote_changes(recovery):
    root, stage, before, after = recovery
    (root / "one.py").write_bytes(b"unrelated new production work")
    with pytest.raises(RuntimeError):
        release.install(root, stage, rollback=True)
    assert (root / "one.py").read_bytes() == b"unrelated new production work"
    assert (root / "two.py").read_bytes() == after["two.py"]
