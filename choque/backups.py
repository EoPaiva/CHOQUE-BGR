from __future__ import annotations

import hashlib
import json
import sqlite3
import tempfile
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

BACKUP_INTERVAL_MS = 24 * 60 * 60 * 1000


@dataclass(frozen=True, slots=True)
class BackupEvidence:
    path: Path
    manifest_path: Path
    sha256: str
    size: int
    migration: int
    integrity: str
    foreign_key_violations: int


def recent_backup_exists(destination_dir: Path, record: object, now_ms: int) -> bool:
    """Only a complete, recent local backup suppresses the next scheduled copy."""
    if not isinstance(record, dict):
        return False
    created_at = record.get("created_at")
    filename = record.get("filename")
    size = record.get("size")
    sha256 = record.get("sha256")
    if not isinstance(created_at, int) or not 0 <= now_ms - created_at < BACKUP_INTERVAL_MS:
        return False
    if not isinstance(filename, str) or not filename.startswith("choque_bgr-"):
        return False
    if Path(filename).name != filename or not filename.endswith(".db"):
        return False
    if not isinstance(size, int) or size <= 0 or not isinstance(sha256, str):
        return False
    backup = destination_dir / filename
    manifest_path = backup.with_suffix(".manifest.json")
    try:
        if not backup.is_file() or backup.stat().st_size != size:
            return False
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(manifest, dict):
        return False
    if not (
        manifest.get("database_file") == filename
        and manifest.get("size") == size
        and manifest.get("sha256") == sha256
        and manifest.get("integrity") == "ok"
        and manifest.get("foreign_key_violations") == 0
    ):
        return False
    try:
        return _sha256(backup) == sha256
    except OSError:
        return False


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def create_consistent_backup(source: Path, destination_dir: Path) -> BackupEvidence:
    source = source.resolve(strict=True)
    destination_dir = destination_dir.resolve()
    destination_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    destination = destination_dir / f"choque_bgr-{timestamp}.db"
    if destination.exists():
        destination = destination_dir / f"choque_bgr-{timestamp}-{source.stat().st_size}.db"
    with tempfile.NamedTemporaryFile(
        prefix="choque-backup-", suffix=".db", dir=destination_dir, delete=False
    ) as temporary:
        temporary_path = Path(temporary.name)
    try:
        with (
            closing(sqlite3.connect(source)) as source_connection,
            closing(sqlite3.connect(temporary_path)) as backup_connection,
        ):
            source_connection.backup(backup_connection)
            integrity = str(backup_connection.execute("PRAGMA integrity_check").fetchone()[0])
            violations = len(backup_connection.execute("PRAGMA foreign_key_check").fetchall())
            migration = int(
                backup_connection.execute(
                    "SELECT COALESCE(MAX(version), 0) FROM schema_migrations"
                ).fetchone()[0]
            )
        if integrity != "ok" or violations:
            raise RuntimeError(f"Backup inválido: integrity={integrity}, foreign_keys={violations}")
        temporary_path.replace(destination)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()
    evidence = BackupEvidence(
        path=destination,
        manifest_path=destination.with_suffix(".manifest.json"),
        sha256=_sha256(destination),
        size=destination.stat().st_size,
        migration=migration,
        integrity=integrity,
        foreign_key_violations=violations,
    )
    evidence.manifest_path.write_text(
        json.dumps(
            {
                "created_at": datetime.now(UTC).isoformat(),
                "database_file": evidence.path.name,
                "sha256": evidence.sha256,
                "size": evidence.size,
                "migration": evidence.migration,
                "integrity": evidence.integrity,
                "foreign_key_violations": evidence.foreign_key_violations,
            },
            indent=2,
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    return evidence


def restore_drill(backup_path: Path) -> BackupEvidence:
    backup_path = backup_path.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="choque-restore-drill-") as directory:
        restored = Path(directory) / "restored.db"
        with (
            closing(sqlite3.connect(backup_path)) as source,
            closing(sqlite3.connect(restored)) as target,
        ):
            source.backup(target)
            integrity = str(target.execute("PRAGMA integrity_check").fetchone()[0])
            violations = len(target.execute("PRAGMA foreign_key_check").fetchall())
            migration = int(
                target.execute(
                    "SELECT COALESCE(MAX(version), 0) FROM schema_migrations"
                ).fetchone()[0]
            )
        if integrity != "ok" or violations:
            raise RuntimeError(
                f"Restore inválido: integrity={integrity}, foreign_keys={violations}"
            )
        return BackupEvidence(
            path=backup_path,
            manifest_path=backup_path.with_suffix(".manifest.json"),
            sha256=_sha256(backup_path),
            size=backup_path.stat().st_size,
            migration=migration,
            integrity=integrity,
            foreign_key_violations=violations,
        )
