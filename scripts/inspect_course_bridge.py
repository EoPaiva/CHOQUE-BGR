"""Read-only, aggregate operational acceptance for completion-role replication."""
from __future__ import annotations

import argparse
import asyncio
import json
import sqlite3
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from choque.config import AppConfig  # noqa: E402
from choque.course_catalog_seed import CURRENT_COURSE_CODES  # noqa: E402
from scripts.migrate_rec_choque import DiscordRest  # noqa: E402

MAIN = 1146622062895579186
REC2 = 1541908574463070311


async def inspect(scan_members: bool):
    config = AppConfig.load()
    db = sqlite3.connect(f"file:{config.database_path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    api = DiscordRest(config.token)
    report = {"guilds": {}, "missing_from_main": {}, "missing_from_rec2": {}}
    def setting(guild_id, key):
        row = db.execute("SELECT value_json FROM guild_settings WHERE guild_id=? AND setting_key=?",
                         (guild_id, key)).fetchone()
        return json.loads(row[0]) if row else None
    report["bridge_configuration"] = {
        "enabled": setting(MAIN, "course_qualification_bridge_enabled"),
        "target_guild_id": setting(MAIN, "course_qualification_bridge_target_guild_id"),
        "reverse_identity_source": setting(REC2, "identity_source_guild_id"),
        "backfill_done": setting(MAIN, "course_bridge_backfill_done"),
    }
    holdings = {}
    try:
        for guild_id in (MAIN, REC2):
            courses = {r["internal_code"]: dict(r) for r in db.execute(
                "SELECT internal_code,course_role_id,name FROM course_catalog WHERE guild_id=? AND active=1",
                (guild_id,),
            ) if r["internal_code"] in CURRENT_COURSE_CODES}
            roles = {int(r["id"]): r for r in await api.request("GET", f"/guilds/{guild_id}/roles")}
            # Only count audit entries; never emit user or action payloads.
            audit = await api.request("GET", f"/guilds/{guild_id}/audit-logs?limit=1&action_type=25")
            invalid = [code for code, c in courses.items() if c["course_role_id"] not in roles
                       or roles[c["course_role_id"]]["permissions"] != "0"
                       or roles[c["course_role_id"]].get("managed")]
            holders = {code: set() for code in courses}
            if scan_members:
                after = 0
                while True:
                    members = await api.request("GET", f"/guilds/{guild_id}/members?limit=1000&after={after}")
                    for member in members:
                        if member["user"].get("bot"):
                            continue
                        member_roles = {int(r) for r in member["roles"]}
                        for code, course in courses.items():
                            if course["course_role_id"] in member_roles:
                                holders[code].add(int(member["user"]["id"]))
                    if len(members) < 1000:
                        break
                    after = max(int(m["user"]["id"]) for m in members)
            holdings[guild_id] = holders
            report["guilds"][str(guild_id)] = {
                "courses": len(courses), "missing_codes": sorted(CURRENT_COURSE_CODES - courses.keys()),
                "invalid_roles": invalid, "audit_readable": "audit_log_entries" in audit,
                "holders_per_course": {code: len(ids) for code, ids in holders.items()},
            }
        if scan_members:
            for code in sorted(CURRENT_COURSE_CODES):
                main = holdings[MAIN].get(code, set())
                rec = holdings[REC2].get(code, set())
                report["missing_from_main"][code] = len(rec - main)
                report["missing_from_rec2"][code] = len(main - rec)
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='course_qualification_deliveries'").fetchone():
            report["deliveries"] = [dict(r) for r in db.execute(
                "SELECT status,count(*) AS count FROM course_qualification_deliveries GROUP BY status"
            )]
            report["shared_states"] = db.execute("SELECT count(*) FROM course_shared_qualifications").fetchone()[0]
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    finally:
        db.close()
        await api.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--scan-members", action="store_true")
    asyncio.run(inspect(parser.parse_args().scan_members))
