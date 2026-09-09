from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from choque.audit import AuditService  # noqa: E402
from choque.blacklist import BlacklistService  # noqa: E402
from choque.config import Branding  # noqa: E402
from choque.database import Database  # noqa: E402
from choque.registration_gate import RegistrationGateService  # noqa: E402
from choque.settings import SettingsService  # noqa: E402
from choque.time_utils import utc_now_ms  # noqa: E402


async def _guild_ids(database: Database, discord_id: int) -> list[int]:
    rows = await database.fetchall(
        """
        SELECT guild_id FROM member_blacklists WHERE discord_id=?
        UNION SELECT guild_id FROM members WHERE discord_id=?
        UNION SELECT guild_id FROM registration_gate_records WHERE discord_id=?
        ORDER BY guild_id
        """,
        (discord_id, discord_id, discord_id),
    )
    return [int(row["guild_id"]) for row in rows]


async def _state(database: Database, guild_id: int, discord_id: int) -> dict[str, object]:
    blacklist = await database.fetchone(
        "SELECT status FROM member_blacklists WHERE guild_id=? AND discord_id=?",
        (guild_id, discord_id),
    )
    member = await database.fetchone(
        "SELECT id, status FROM members WHERE guild_id=? AND discord_id=?",
        (guild_id, discord_id),
    )
    registration = await database.fetchone(
        """
        SELECT id, member_id, status, conflict_code, sync_status
        FROM registration_gate_records
        WHERE guild_id=? AND discord_id=?
        """,
        (guild_id, discord_id),
    )
    dismissals = await database.fetchone(
        """
        SELECT COUNT(*) AS total FROM punishments
        WHERE guild_id=? AND discord_id=? AND punishment_type='DISMISSAL'
          AND status IN ('SCHEDULED','ACTIVE')
        """,
        (guild_id, discord_id),
    )
    return {
        "guild_id": guild_id,
        "blacklist": str(blacklist["status"]) if blacklist else None,
        "member_id": int(member["id"]) if member else None,
        "member": str(member["status"]) if member else None,
        "registration_member_id": (
            int(registration["member_id"])
            if registration and registration["member_id"] is not None
            else None
        ),
        "registration": str(registration["status"]) if registration else None,
        "conflict_code": str(registration["conflict_code"] or "") or None
        if registration
        else None,
        "sync_status": str(registration["sync_status"] or "") or None
        if registration
        else None,
        "active_dismissals": int(dismissals["total"] if dismissals else 0),
    }


async def _repair_member_link(
    database: Database,
    audit: AuditService,
    *,
    guild_id: int,
    discord_id: int,
    actor_id: int,
    reason: str,
) -> None:
    state = await _state(database, guild_id, discord_id)
    member_id = state["member_id"]
    registration_member_id = state["registration_member_id"]
    if member_id is None or registration_member_id == member_id:
        return
    async with database.transaction() as connection:
        cursor = await connection.execute(
            """
            UPDATE registration_gate_records
            SET member_id=?, version=version+1, updated_at=?
            WHERE guild_id=? AND discord_id=? AND member_id IS NULL
            """,
            (member_id, utc_now_ms(), guild_id, discord_id),
        )
        if cursor.rowcount != 1:
            raise RuntimeError(
                f"O vínculo interno do ID {discord_id} mudou durante a restauração."
            )
        await audit.record(
            guild_id,
            "REGISTRATION_MEMBER_LINK_REPAIRED",
            actor_id=actor_id,
            target_id=discord_id,
            before={"registration_member_id": None},
            after={"registration_member_id": member_id},
            reason=reason,
            connection=connection,
            deliver_immediately=False,
        )


async def run() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Restaura, de forma auditada e idempotente, cadastros desligados depois "
            "da revogação administrativa da blacklist."
        )
    )
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--discord-id", type=int, action="append", required=True)
    parser.add_argument("--actor-id", type=int, required=True)
    parser.add_argument("--reason", required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    discord_ids = list(dict.fromkeys(args.discord_id))
    if any(discord_id <= 0 for discord_id in discord_ids) or args.actor_id <= 0:
        raise ValueError("IDs devem ser inteiros positivos.")
    if len(args.reason.strip()) < 3:
        raise ValueError("Informe um motivo auditável.")

    database = Database(args.database)
    await database.open()
    try:
        settings = SettingsService(database)
        audit = AuditService(database, settings, Branding())
        blacklist = BlacklistService(database, audit)
        gate = RegistrationGateService(database, settings, audit)

        targets: list[tuple[int, int]] = []
        before: dict[str, list[dict[str, object]]] = {}
        for discord_id in discord_ids:
            guild_ids = await _guild_ids(database, discord_id)
            if not guild_ids:
                raise RuntimeError(f"Nenhum histórico encontrado para o ID {discord_id}.")
            states = [await _state(database, guild_id, discord_id) for guild_id in guild_ids]
            before[str(discord_id)] = states
            for state in states:
                if state["member"] is None or state["registration"] is None:
                    raise RuntimeError(
                        f"O ID {discord_id} não possui membro e cadastro completos na guild "
                        f"{state['guild_id']}."
                    )
                targets.append((int(state["guild_id"]), discord_id))

        if not args.apply:
            print(json.dumps({"mode": "preview", "states": before}, separators=(",", ":")))
            return 0

        for guild_id, discord_id in targets:
            current = await _state(database, guild_id, discord_id)
            if current["blacklist"] == "ACTIVE":
                await blacklist.revoke(
                    guild_id,
                    discord_id,
                    actor_id=args.actor_id,
                    reason=args.reason,
                )
            current = await _state(database, guild_id, discord_id)
            if current["registration_member_id"] != current["member_id"]:
                await _repair_member_link(
                    database,
                    audit,
                    guild_id=guild_id,
                    discord_id=discord_id,
                    actor_id=args.actor_id,
                    reason=args.reason,
                )
                current = await _state(database, guild_id, discord_id)
            if current["member"] != "ACTIVE" or current["registration"] != "REGISTERED":
                await gate.reactivate_by_discord_id(
                    guild_id,
                    discord_id,
                    actor_id=args.actor_id,
                    reason=args.reason,
                )

        after: dict[str, list[dict[str, object]]] = {}
        for discord_id in discord_ids:
            states = [
                await _state(database, guild_id, discord_id)
                for guild_id in await _guild_ids(database, discord_id)
            ]
            after[str(discord_id)] = states
            for state in states:
                if (
                    state["blacklist"] == "ACTIVE"
                    or state["member"] != "ACTIVE"
                    or state["registration"] != "REGISTERED"
                    or state["registration_member_id"] != state["member_id"]
                    or state["active_dismissals"] != 0
                ):
                    raise RuntimeError(
                        f"Validação pós-restauração falhou para o ID {discord_id} "
                        f"na guild {state['guild_id']}."
                    )
        print(json.dumps({"mode": "apply", "states": after}, separators=(",", ":")))
        return 0
    finally:
        await database.close()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run()))
