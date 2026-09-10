"""Seed the Prompt Master starter instructors and the first weekly course grid.

This script is intentionally explicit and idempotent. It never changes Discord roles.
Run inside the bot runtime only after a verified backup.
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

GUILD_ID = int(os.getenv("DEFAULT_GUILD_ID", "1541908574463070311"))
ACTOR_ID = int(os.getenv("COURSE_SEED_ACTOR_ID", "0"))
SCHEDULE_CHANNEL_ID = 1543694594443714610
INSTRUCTOR_CHANNEL_ID = 1543694595819311234

INSTRUCTORS = (
    (1059112888259838013, "Miguel", {"days": "ALL", "periods": ["NIGHT"]}, False, "Pode atuar como auxiliar/P1 junto ao Arthur."),
    (1206429979307417691, "Arthur", {"days": "ALL", "periods": ["NIGHT"]}, False, "Disponibilidade noturna."),
    (729139426193703013, "Garcia", {"days": [5, 6], "periods": ["ALL"]}, False, "Cursos aguardando nova seleção."),
    (591812537805438976, "Dantas", {"days": [5, 6], "periods": ["ALL"]}, False, "Integrante da subunidade GRAER; cursos a definir."),
    (326006642799804417, "Samuel", {"days": "ALL", "periods": ["MORNING", "NIGHT"]}, False, "Cursos aguardando nova seleção."),
    (451520029079371778, "Diego", {"scale": "12/36"}, True, "Instrutor reserva; sem agenda fixa; cursos aguardando nova seleção."),
    (1093118238910591058, "Aizen", {"days": [1, 2], "periods": ["AFTERNOON", "NIGHT"]}, False, "Cursos aguardando nova seleção."),
)

def main() -> None:
    path = Path(os.getenv("DATABASE_PATH", "data/choque_bgr.db"))
    backup = path.with_name(f"course-seed-pre-{datetime.utcnow():%Y%m%dT%H%M%SZ}.db")
    shutil.copy2(path, backup)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    try:
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("BEGIN IMMEDIATE")
        for discord_id, name, availability, reserve, notes in INSTRUCTORS:
            now = int(datetime.utcnow().timestamp() * 1000)
            con.execute("""INSERT INTO course_instructor_profiles
                (guild_id,discord_id,display_name,active,can_primary,can_auxiliary,can_assume,reserve_mode,max_courses,availability_json,notes,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(guild_id,discord_id) DO UPDATE SET display_name=excluded.display_name,active=1,can_primary=1,can_auxiliary=1,can_assume=1,reserve_mode=excluded.reserve_mode,availability_json=excluded.availability_json,notes=excluded.notes,updated_at=excluded.updated_at""",
                (GUILD_ID, discord_id, name, 1, 1, 1, 1, int(reserve), None, json.dumps(availability, ensure_ascii=False), notes, now, now))
        con.execute(
            "UPDATE course_instructor_profiles SET active=0, updated_at=? WHERE guild_id=? AND discord_id=?",
            (now, GUILD_ID, 777223419577630765),
        )
        # Do not manufacture recurring classes when the source prompt supplied examples rather than confirmed times.
        con.execute("""INSERT INTO guild_settings(guild_id,setting_key,value_json,updated_at,updated_by)
          VALUES(?,?,?,?,?) ON CONFLICT(guild_id,setting_key) DO UPDATE SET value_json=excluded.value_json,updated_at=excluded.updated_at,updated_by=excluded.updated_by""",
          (GUILD_ID, "course_schedule_channel_id", json.dumps(SCHEDULE_CHANNEL_ID), now, ACTOR_ID or None))
        con.execute("""INSERT INTO guild_settings(guild_id,setting_key,value_json,updated_at,updated_by)
          VALUES(?,?,?,?,?) ON CONFLICT(guild_id,setting_key) DO UPDATE SET value_json=excluded.value_json,updated_at=excluded.updated_at,updated_by=excluded.updated_by""",
          (GUILD_ID, "course_instructor_channel_id", json.dumps(INSTRUCTOR_CHANNEL_ID), now, ACTOR_ID or None))
        con.commit()
        print(json.dumps({"status":"COURSE_INSTRUCTORS_SEEDED","guild_id":GUILD_ID,"instructors":len(INSTRUCTORS),"backup":str(backup),"schedule_channel_id":SCHEDULE_CHANNEL_ID,"instructor_channel_id":INSTRUCTOR_CHANNEL_ID}))
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()

if __name__ == "__main__":
    main()
