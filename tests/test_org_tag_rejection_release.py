import json
import sqlite3
import zipfile

import pytest

from choque.org_tags_schema import MIGRATION_100
from scripts import org_tag_rejection_release as release


@pytest.fixture
def recovery(tmp_path):
    root, stage = tmp_path / "root", tmp_path / "stage"
    (root / "choque").mkdir(parents=True)
    stage.mkdir()
    old, new = b"before", b"after"
    (root / "old.py").write_bytes(new)
    (root / release.NEW).write_bytes(b"new migration")
    with zipfile.ZipFile(stage / "code-before.zip", "w") as archive:
        archive.writestr("old.py", old)
    state = dict(
        before={"old.py": release.sha(old), release.NEW: None},
        after={"old.py": release.sha(new), release.NEW: release.sha(b"new migration")},
        protected={},
        archive_sha256=release.sha((stage / "code-before.zip").read_bytes()),
    )
    return root, stage, state


def test_org_overlay_rollback_restores_old_source_and_only_removes_owned_new_file(recovery):
    root, stage, state = recovery
    (root / "unknown.txt").write_text("preserve")
    release.restore(root, stage, state)
    release.restore(root, stage, state)
    assert (root / "old.py").read_bytes() == b"before"
    assert not (root / release.NEW).exists()
    assert (root / "unknown.txt").read_text() == "preserve"


def test_org_overlay_rollback_refuses_unknown_new_file_edit(recovery):
    root, stage, state = recovery
    (root / release.NEW).write_bytes(b"another operator's work")
    with pytest.raises(RuntimeError, match="Unknown production edit"):
        release.restore(root, stage, state)
    assert (root / "old.py").read_bytes() == b"after"
    assert (root / release.NEW).read_bytes() == b"another operator's work"


def test_org_overlay_checks_absent_preimage_before_any_replacement(recovery):
    root, stage, state = recovery
    with pytest.raises(RuntimeError, match="preimage mismatch"):
        release.guard(root, {release.NEW: None})


def test_org_overlay_bundle_only_targets_the_five_authorized_sources(tmp_path):
    root, baseline, stage = tmp_path / "repo", tmp_path / "baseline", tmp_path / "stage"
    for path, cls in release.CLASSES.items():
        original = f"class {cls}:\n    pass\n"
        for base in (root, baseline):
            (base / path).parent.mkdir(parents=True, exist_ok=True)
            (base / path).write_text(original)
    with (root / "cogs/org_tag_commands.py").open("a") as stream:
        stream.write("\nclass OrgTagRejectModal:\n    pass\nclass OrgTagRejectButton:\n    pass\n")
    (root / release.NEW).write_text("MIGRATION_101='SELECT 1;'\n")
    (baseline / "database_migrations.txt").write_text("MIGRATIONS=((100,MIGRATION_100),)\n")
    release.build(root, baseline, stage)
    payload = json.loads((stage / "payload.json").read_text())
    assert set(payload["changes"]) == set(release.CLASSES) | {"choque/database.py"}
    assert set(payload["added"]) == {release.NEW}
    assert set(path.name for path in stage.iterdir()) == {
        "payload.json",
        "release.py",
        "_support.py",
    }


@pytest.mark.parametrize(
    "extra",
    [
        "CREATE INDEX extra_org_index ON org_tag_requests(username)",
        "CREATE TRIGGER extra_org_guard BEFORE DELETE ON org_tag_requests BEGIN SELECT RAISE(ABORT,'keep'); END",
    ],
)
def test_org_metadata_rejects_extra_production_schema_objects(tmp_path, extra):
    (tmp_path / "data").mkdir()
    with sqlite3.connect(tmp_path / "data/choque_bgr.db") as connection:
        connection.executescript(
            "CREATE TABLE schema_migrations(version INTEGER); INSERT INTO schema_migrations VALUES(100); CREATE TABLE registration_gate_records(id INTEGER PRIMARY KEY);"
            + MIGRATION_100
        )
        payload = dict(
            shape=[list(r) for r in connection.execute("PRAGMA table_info(org_tag_requests)")],
            schema_objects=[
                list(r)
                for r in connection.execute(
                    "SELECT type,name,sql FROM sqlite_master WHERE tbl_name='org_tag_requests' ORDER BY type,name"
                )
            ],
            foreign_keys=[
                list(r) for r in connection.execute("PRAGMA foreign_key_list(org_tag_requests)")
            ],
        )
        release.metadata(tmp_path, payload)
        connection.executescript(extra)
    with pytest.raises(RuntimeError, match="schema"):
        release.metadata(tmp_path, payload)


def test_org_corrupted_backup_prevents_all_installation_writes(recovery, monkeypatch):
    root, stage, state = recovery
    (root / "old.py").write_bytes(b"before")
    (root / release.NEW).unlink()
    for path, data in {"old.py": b"after", release.NEW: b"new migration"}.items():
        candidate = stage / "candidate" / path
        candidate.parent.mkdir(parents=True, exist_ok=True)
        candidate.write_bytes(data)
    (stage / "state.json").write_text(json.dumps(state))
    (stage / "payload.json").write_text("{}")
    (stage / "code-before.zip").write_bytes(b"corrupt")
    monkeypatch.setattr(release, "metadata", lambda *args: None)
    with pytest.raises(RuntimeError, match="backup"):
        release.apply(root, stage)
    assert (root / "old.py").read_bytes() == b"before"
    assert not (root / release.NEW).exists()
