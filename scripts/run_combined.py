from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import uvicorn
from dotenv import load_dotenv

GRACEFUL_SHUTDOWN_SECONDS = 20
POLL_INTERVAL_SECONDS = 0.5
DATABASE_RECOVERY_FILENAME = "recovery-once"
CHILD_RESTART_BACKOFF_SECONDS = (1, 2, 5, 10, 30)


def _terminate(processes: Sequence[subprocess.Popen[bytes]]) -> None:
    running = [process for process in processes if process.poll() is None]
    for process in running:
        process.terminate()

    deadline = time.monotonic() + GRACEFUL_SHUTDOWN_SECONDS
    while running and time.monotonic() < deadline:
        running = [process for process in running if process.poll() is None]
        if running:
            time.sleep(POLL_INTERVAL_SECONDS)

    for process in running:
        process.kill()
    for process in processes:
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()


def _restart_delay(attempt: int) -> float:
    """Return a bounded delay before restarting an exited child process."""
    index = max(0, min(attempt - 1, len(CHILD_RESTART_BACKOFF_SECONDS) - 1))
    return CHILD_RESTART_BACKOFF_SECONDS[index]


def _supervise_process(
    name: str,
    command: Sequence[str],
    process_ref: list[subprocess.Popen[bytes]],
    process_lock: threading.Lock,
    stop_event: threading.Event,
) -> None:
    """Keep a background child alive while the HTTP process is running."""
    restart_attempt = 0
    while not stop_event.is_set():
        with process_lock:
            process = process_ref[0]
        returncode = process.poll()
        if returncode is None:
            stop_event.wait(POLL_INTERVAL_SECONDS)
            continue

        restart_attempt += 1
        delay = _restart_delay(restart_attempt)
        print(
            f"CHILD_EXITED name={name} returncode={returncode}; restart_in={delay}s",
            flush=True,
        )
        if stop_event.wait(delay):
            break

        with process_lock:
            if stop_event.is_set():
                break
            process_ref[0] = subprocess.Popen(command)
        print(f"CHILD_RESTARTED name={name}", flush=True)


def _run_command_center() -> None:
    """Run Uvicorn in the hosting process so Discloud owns the HTTP listener."""
    project_root = Path(__file__).resolve().parents[1]
    uvicorn.run(
        "command_center.app:app",
        app_dir=str(project_root),
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "8080")),
        reload=False,
        server_header=False,
        timeout_keep_alive=5,
        limit_concurrency=100,
        backlog=128,
    )


def _validate_environment() -> None:
    required = (
        "DISCORD_TOKEN",
        "DATABASE_PATH",
        "DEFAULT_GUILD_ID",
        "COMMAND_CENTER_INTERNAL_SECRET",
        "WEB_AUDIT_HASH_SALT",
        "WEB_ALLOWED_ORIGINS",
        "WEB_ALLOWED_HOSTS",
        "RECRUITMENT_TOKEN_SECRET",
    )
    missing = [name for name in required if not os.getenv(name, "").strip()]
    if missing:
        raise RuntimeError(
            "Variaveis obrigatorias ausentes no runtime combinado: " + ", ".join(missing)
        )
    if os.getenv("APP_ENV") != "production":
        raise RuntimeError("APP_ENV deve ser production no runtime combinado.")


def _validate_sqlite(path: Path) -> None:
    connection = sqlite3.connect(path)
    try:
        quick_check = str(connection.execute("PRAGMA quick_check").fetchone()[0])
        foreign_keys = connection.execute("PRAGMA foreign_key_check").fetchall()
        migrations = connection.execute(
            "SELECT COALESCE(MAX(version), 0) FROM schema_migrations"
        ).fetchone()
    finally:
        connection.close()
    if quick_check != "ok":
        raise RuntimeError(f"Banco de recuperação inválido: {quick_check}")
    if foreign_keys:
        raise RuntimeError(
            f"Banco de recuperação possui {len(foreign_keys)} violações de foreign key"
        )
    if not migrations or int(migrations[0]) <= 0:
        raise RuntimeError("Banco de recuperação não possui migrations válidas")


def _restore_database_if_requested(database_path: Path) -> Path | None:
    recovery_path = database_path.parent / DATABASE_RECOVERY_FILENAME
    if not recovery_path.exists():
        return None
    _validate_sqlite(recovery_path)

    incident_dir = database_path.parent / "security_backups"
    incident_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    for source in (
        database_path,
        Path(f"{database_path}-wal"),
        Path(f"{database_path}-shm"),
    ):
        if source.exists():
            shutil.move(
                str(source),
                incident_dir / f"incident-{timestamp}-{source.name}",
            )

    os.replace(recovery_path, database_path)
    _validate_sqlite(database_path)
    print(
        f"DATABASE_RECOVERY_OK path={database_path} backup_dir={incident_dir}",
        flush=True,
    )
    return incident_dir


def main() -> int:
    load_dotenv(".env", override=False)
    load_dotenv(".env.combined", override=False)
    _validate_environment()
    _restore_database_if_requested(Path(os.environ["DATABASE_PATH"]))

    check = subprocess.run(
        [sys.executable, "main.py", "--check"],
        check=False,
    )
    if check.returncode != 0:
        return check.returncode

    bot_command = [sys.executable, "main.py"]
    bot_process = [subprocess.Popen(bot_command)]
    process_lock = threading.Lock()
    stop_event = threading.Event()
    supervisor = threading.Thread(
        target=_supervise_process,
        args=("discord-bot", bot_command, bot_process, process_lock, stop_event),
        name="discord-bot-supervisor",
        daemon=True,
    )
    supervisor.start()

    try:
        _run_command_center()
        return 0
    finally:
        stop_event.set()
        with process_lock:
            process = bot_process[0]
        _terminate((process,))
        supervisor.join(timeout=5)


if __name__ == "__main__":
    raise SystemExit(main())
