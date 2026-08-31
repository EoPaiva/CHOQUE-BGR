"""Replace the live course roles without touching rank or unit roles.

The command is dry-run by default.  ``--apply`` is required for Discord
mutations.  Historical catalog rows stay in SQLite; the bot reconciles their
replacement course ids and the staff-role mapping on the next restart.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from choque.channel_names import format_role_name, normalize_stylized_label  # noqa: E402
from choque.config import AppConfig  # noqa: E402
from choque.course_catalog_seed import CURRENT_COURSES  # noqa: E402
from scripts.migrate_rec_choque import DEFAULT_TARGET_GUILD_ID, DiscordRest  # noqa: E402

# IDs/names that belonged to the old catalog.  Restrict deletion to this
# explicit set so rank, command and unit roles can never be swept accidentally.
LEGACY_COURSE_ROLE_IDS = frozenset(
    {
        1161840644394860636,
        1147057930491920404,
        1162972445888745472,
        1161841078069121115,
        1146622062912344089,
        1147057821020590100,
        1165176915502571571,
        1165358478227939338,
        1165360167815229511,
        1541938738219720786,
    }
)
LEGACY_COURSE_ROLE_NAMES = frozenset(
    normalize_stylized_label(name)
    for name in (
        "🎓 ʀᴇɢʀᴀs ɢᴇʀᴀɪs",
        "🎓 ᴄᴏʀᴘᴏʀᴀᴛɪᴠᴏ",
        "🎓 ᴀʙᴏʀᴅᴀɢᴇᴍ",
        "🎓 ᴅʀᴏᴘ",
        "🎓 ᴘᴏsɪᴄɪᴏɴᴀᴍᴇɴᴛᴏ",
        "🎓 ᴍᴏᴅᴜʟᴀᴄ̧ᴀ̃ᴏ",
        "🎓 ᴀʙᴏʀᴅᴀɢᴇᴍ ʙᴀ́sɪᴄᴀ",
        "🎓 ᴀʙᴏʀᴅᴀɢᴇᴍ ᴀᴠᴀɴᴄ̧ᴀᴅᴀ",
    )
)


def staff_role_name(staff_type: str, course_name: str) -> str:
    label = "Instrutor" if staff_type == "INSTRUCTOR" else "Auxiliar"
    emoji = "👨‍🏫" if staff_type == "INSTRUCTOR" else "🧑‍💼"
    return format_role_name(f"{label} | {course_name}", emoji)


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="Aplica exclusões/criações no Discord")
    parser.add_argument("--guild", type=int, default=DEFAULT_TARGET_GUILD_ID)
    args = parser.parse_args()
    config = AppConfig.load()
    if not config.token:
        raise RuntimeError("DISCORD_TOKEN é obrigatório.")
    api = DiscordRest(config.token)
    try:
        roles = await api.request("GET", f"/guilds/{args.guild}/roles")
        legacy = [
            role
            for role in roles
            if not role.get("managed")
            and (
                int(role["id"]) in LEGACY_COURSE_ROLE_IDS
                or normalize_stylized_label(str(role["name"])) in LEGACY_COURSE_ROLE_NAMES
            )
        ]
        print({"mode": "APPLY" if args.apply else "DRY_RUN", "legacy_roles": [(r["id"], r["name"]) for r in legacy]})
        if args.apply:
            for role in legacy:
                await api.request("DELETE", f"/guilds/{args.guild}/roles/{role['id']}")
        roles = await api.request("GET", f"/guilds/{args.guild}/roles")
        desired: dict[str, int] = {}
        for course in CURRENT_COURSES:
            completion_name = course.completion_role_name
            staff_names = {
                "completion": completion_name,
                "instructor": staff_role_name("INSTRUCTOR", course.name),
                "auxiliary": staff_role_name("AUXILIARY", course.name),
            }
            for key, name in staff_names.items():
                role = next((item for item in roles if item.get("name") == name), None)
                if role is None and args.apply:
                    role = await api.request(
                        "POST",
                        f"/guilds/{args.guild}/roles",
                        payload={"name": name, "permissions": "0", "mentionable": True, "hoist": False},
                    )
                    roles.append(role)
                if role:
                    desired[f"{course.internal_code}:{key}"] = int(role["id"])
        print({"created_or_existing": desired})
    finally:
        await api.close()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main())
