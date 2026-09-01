"""Materialize the agreed active-course week with a complete staff assignment.

The mapping is explicit, timezone-aware and idempotent. It refuses to create a
partial class: every row must resolve to an active course, active primary and
active auxiliary before any write is committed. Run in the bot runtime after a
verified backup; use ``--dry-run`` (default) to inspect the plan.
"""
from __future__ import annotations

import argparse
import asyncio
import json
from datetime import datetime
from zoneinfo import ZoneInfo

from choque.bot import ChoqueBot
from choque.config import AppConfig

GUILD_ID = 1541908574463070311
ACTOR_ID = 395061579101503491
SCHEDULE_CHANNEL_ID = 1543694594443714610
LOCAL_ZONE = ZoneInfo("America/Sao_Paulo")

# Dates and availability follow the initial operational proposal.  19:00 is
# the safe default for staff without a recorded preference; all listed staff
# are checked by CourseManagementService before insertion.
WEEK = (
    ("2026-08-31", "regras_gerais_corporativas", 9, 10, "19:00"),
    ("2026-09-01", "codigos_q", 16, 13, "19:00"),
    ("2026-09-02", "copom", 10, 9, "19:00"),
    ("2026-09-03", "abordagem", 13, 17, "19:00"),
    ("2026-09-04", "drop_posicionamento", 9, 10, "19:00"),
    ("2026-09-05", "dirigibilidade_p1", 11, 12, "19:00"),
    ("2026-09-06", "dosimetria", 12, 11, "20:00"),
)


def planned_timestamp(date_text: str, time_text: str) -> int:
    local = datetime.strptime(f"{date_text} {time_text}", "%Y-%m-%d %H:%M").replace(
        tzinfo=LOCAL_ZONE
    )
    return int(local.timestamp() * 1000)


async def build_plan(bot: ChoqueBot) -> list[dict[str, int | str]]:
    db = bot.services.database
    courses = await db.fetchall(
        "SELECT id,internal_code,name,duration_minute,capacity FROM course_catalog "
        "WHERE guild_id=? AND active=1",
        (GUILD_ID,),
    )
    by_code = {str(row["internal_code"]): row for row in courses}
    profiles = await db.fetchall(
        "SELECT id,display_name,active,can_primary,can_auxiliary FROM course_instructor_profiles "
        "WHERE guild_id=? AND active=1",
        (GUILD_ID,),
    )
    by_profile = {int(row["id"]): row for row in profiles}
    plan: list[dict[str, int | str]] = []
    for date_text, code, primary_id, auxiliary_id, time_text in WEEK:
        course = by_code.get(code)
        if course is None:
            raise RuntimeError(f"Curso ativo ausente: {code}")
        primary = by_profile.get(primary_id)
        auxiliary = by_profile.get(auxiliary_id)
        if primary is None or not bool(primary["can_primary"]):
            raise RuntimeError(f"Instrutor principal inválido/inativo: {primary_id}")
        if auxiliary is None or not bool(auxiliary["can_auxiliary"]):
            raise RuntimeError(f"Auxiliar inválido/inativo: {auxiliary_id}")
        if primary_id == auxiliary_id:
            raise RuntimeError(f"Equipe duplicada no curso {code}")
        plan.append(
            {
                "course_id": int(course["id"]),
                "course_name": str(course["name"]),
                "scheduled_at": planned_timestamp(date_text, time_text),
                "duration_minute": int(course["duration_minute"]),
                "capacity": int(course["capacity"]),
                "primary_instructor_id": primary_id,
                "auxiliary_instructor_id": auxiliary_id,
                "date": date_text,
                "time": time_text,
            }
        )
    return plan


async def apply_plan(bot: ChoqueBot, plan: list[dict[str, int | str]], *, dry_run: bool) -> list[int]:
    course_system = bot.services.course_system
    db = bot.services.database
    if dry_run:
        return []
    class_ids: list[int] = []
    for item in plan:
        course_id = int(item["course_id"])
        primary_id = int(item["primary_instructor_id"])
        auxiliary_id = int(item["auxiliary_instructor_id"])
        for instructor_id in (primary_id, auxiliary_id):
            await course_system.set_instructor_habilitation(
                GUILD_ID, ACTOR_ID, instructor_id, course_id, priority=1
            )
        existing = await db.fetchone(
            "SELECT id,primary_instructor_id,auxiliary_instructor_id,status FROM course_classes "
            "WHERE guild_id=? AND course_id=? AND scheduled_at=?",
            (GUILD_ID, course_id, int(item["scheduled_at"])),
        )
        if existing:
            if not existing["primary_instructor_id"] or not existing["auxiliary_instructor_id"]:
                raise RuntimeError(f"Turma existente incompleta: {existing['id']}")
            class_ids.append(int(existing["id"]))
            continue
        created = await course_system.create_extra_class(
            GUILD_ID,
            ACTOR_ID,
            course_id=course_id,
            scheduled_at=int(item["scheduled_at"]),
            duration_minute=int(item["duration_minute"]),
            capacity=int(item["capacity"]),
            primary_instructor_id=primary_id,
            auxiliary_instructor_id=auxiliary_id,
            channel_id=SCHEDULE_CHANNEL_ID,
        )
        class_ids.append(int(created["id"]))
    await db.execute(
        "UPDATE course_panel_sync SET schedule_status='DIRTY', instructor_status='DIRTY' WHERE guild_id=?",
        (GUILD_ID,),
    )
    return class_ids


async def main(*, dry_run: bool) -> None:
    bot = ChoqueBot(AppConfig.load(), check_mode=True)
    try:
        await bot.setup_hook()
        plan = await build_plan(bot)
        class_ids = await apply_plan(bot, plan, dry_run=dry_run)
        print(
            json.dumps(
                {"status": "DRY_RUN" if dry_run else "APPLIED", "plan": plan, "class_ids": class_ids},
                ensure_ascii=False,
            )
        )
    finally:
        await bot.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="Commit classes after all checks pass")
    args = parser.parse_args()
    asyncio.run(main(dry_run=not args.apply))
