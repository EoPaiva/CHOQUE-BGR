"""Restyle the live starter course panels with real member and course-role mentions."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from choque.config import AppConfig  # noqa: E402
from scripts.migrate_rec_choque import DEFAULT_TARGET_GUILD_ID, DiscordRest  # noqa: E402

SCHEDULE_CHANNEL = 1543694594443714610
SCHEDULE_MESSAGE = 1543694598386483434
INSTRUCTOR_CHANNEL = 1543694595819311234
INSTRUCTOR_MESSAGE = 1543694605139050498

INSTRUCTORS = {
    "Miguel": 1059112888259838013,
    "Arthur": 1206429979307417691,
    "Garcia": 729139426193703013,
    "Dantas": 591812537805438976,
    "Samuel": 326006642799804417,
    "Diego": 451520029079371778,
    "Aizen": 1093118238910591058,
}
ROLE_NAMES = {
    "Regras Gerais": "🎓 ʀᴇɢʀᴀs ɢᴇʀᴀɪs",
    "Corporativo": "🎓 ᴄᴏʀᴘᴏʀᴀᴛɪᴠᴏ",
    "Abordagem": "🎓 ᴀʙᴏʀᴅᴀɢᴇᴍ",
    "Drop": "🎓 ᴅʀᴏᴘ",
    "Modulação": "🎓 ᴍᴏᴅᴜʟᴀᴄ̧ᴀ̃ᴏㅤㅤㅤ",
    "Posicionamento": "🎓 ᴘᴏsɪᴄɪᴏɴᴀᴍᴇɴᴛᴏ",
}
# Prefer the existing catalog role for Modulação; the live guild name contains
# legacy spacing, so exact-name lookup alone would create a duplicate on rerun.
ROLE_IDS = {
    "Modulação": 1541938738219720786,
}
COURSES = (
    ("SEGUNDA-FEIRA", "Regras Gerais", "20:00", None, "Miguel"),
    ("SEGUNDA-FEIRA", "Abordagem", "22:00", "Arthur", "Miguel"),
    ("TERÇA-FEIRA", "Drop", "16:00", "Aizen", "Samuel"),
    ("TERÇA-FEIRA", "Modulação", "21:00", "Samuel", "Arthur"),
    ("QUARTA-FEIRA", "Posicionamento", "20:00", "Aizen", "Samuel"),
    ("QUINTA-FEIRA", "Corporativo", "20:00", None, "Samuel"),
    ("SÁBADO", "Abordagem", "20:00", "Garcia", "Miguel"),
)


async def ensure_roles(api: DiscordRest) -> dict[str, int]:
    roles = await api.request("GET", f"/guilds/{DEFAULT_TARGET_GUILD_ID}/roles")
    result: dict[str, int] = {}
    for course, role_name in ROLE_NAMES.items():
        preferred_id = ROLE_IDS.get(course)
        if preferred_id:
            found = next((role for role in roles if int(role.get("id", 0)) == preferred_id), None)
            if found is not None:
                result[course] = preferred_id
                continue
        found = next((role for role in roles if role.get("name") == role_name), None)
        if found is None:
            found = await api.request(
                "POST",
                f"/guilds/{DEFAULT_TARGET_GUILD_ID}/roles",
                payload={"name": role_name, "mentionable": True, "hoist": False, "permissions": "0"},
            )
        result[course] = int(found["id"])
    return result


def course_field(course: str, time: str, primary: str | None, auxiliary: str | None, role_id: int) -> dict:
    primary_mention = f"<@{INSTRUCTORS[primary]}>" if primary else "🟠 Aguardando definição"
    auxiliary_mention = f"<@{INSTRUCTORS[auxiliary]}>" if auxiliary else "🟠 Aguardando definição"
    status = "🟡 Aguardando confirmação" if primary else "🟠 Aguardando instrutor"
    return {
        "name": f"🎓 {course}  ·  {time}",
        "value": (
            f"**Cargo:** <@&{role_id}>\n"
            f"**Instrutor:** {primary_mention}\n"
            f"**Auxiliar:** {auxiliary_mention}\n"
            f"{status}"
        ),
        "inline": False,
    }


async def main() -> None:
    api = DiscordRest(AppConfig.load().token)
    try:
        role_ids = await ensure_roles(api)
        fields = []
        last_day = None
        for day, course, time, primary, auxiliary in COURSES:
            if day != last_day:
                fields.append({"name": f"━━ {day} ━━", "value": "‎", "inline": False})
                last_day = day
            fields.append(course_field(course, time, primary, auxiliary, role_ids[course]))
        schedule_embed = {
            "title": "📅  CRONOGRAMA SEMANAL  •  CHOQUE BGR",
            "description": "**31/08/2026 → 06/09/2026**\n\nAcompanhe a grade da semana. Alterações serão refletidas nesta mensagem.",
            "color": 0xC0392B,
            "fields": fields,
            "footer": {"text": "CHOQUE BGR  •  Cursos  •  Confirmações pendentes"},
        }
        panel_fields = [
            {"name": "📌 Grade operacional", "value": "As menções abaixo direcionam diretamente aos responsáveis e cargos de cada curso.", "inline": False}
        ]
        panel_fields.append({
            "name": "⚠️ Ajustes de equipe",
            "value": "Regras Gerais e Corporativo aguardam novo instrutor. GOA é uma subunidade e não integra esta grade de cursos.",
            "inline": False,
        })
        for day, course, time, primary, auxiliary in COURSES:
            if len(panel_fields) > 1:
                panel_fields.append({"name": "━━━━━━━━━━━━━━━━━━━━━━━━", "value": "‎", "inline": False})
            panel_fields.append(course_field(course, f"{day.title()} · {time}", primary, auxiliary, role_ids[course]))
        instructor_embed = {
            "title": "🧑‍🏫  CENTRAL DO INSTRUTOR",
            "description": "**GESTÃO DE CURSOS**\nSemana 31/08/2026 → 06/09/2026\n\nUse os controles abaixo para gerenciar turmas. As ações são privadas.",
            "color": 0x2471A3,
            "fields": panel_fields,
            "footer": {"text": "CHOQUE BGR  •  Painel operacional de instrutores"},
        }
        buttons = [{"type": 1, "components": [
            {"type": 2, "style": 1, "label": "Gerenciar Curso", "custom_id": "course.central.manage"},
            {"type": 2, "style": 3, "label": "Abrir Curso Extra", "custom_id": "course.central.extra"},
            {"type": 2, "style": 2, "label": "Cursos para Assumir", "custom_id": "course.central.assume"},
            {"type": 2, "style": 2, "label": "Minha Disponibilidade", "custom_id": "course.central.availability"},
            {"type": 2, "style": 2, "label": "Histórico", "custom_id": "course.central.history"},
        ]}]
        allowed = {"parse": ["users", "roles"]}
        await api.request("PATCH", f"/channels/{SCHEDULE_CHANNEL}/messages/{SCHEDULE_MESSAGE}", payload={"embeds": [schedule_embed], "components": [], "allowed_mentions": allowed})
        await api.request("PATCH", f"/channels/{INSTRUCTOR_CHANNEL}/messages/{INSTRUCTOR_MESSAGE}", payload={"embeds": [instructor_embed], "components": buttons, "allowed_mentions": allowed})
        print({"roles": role_ids, "schedule_message": SCHEDULE_MESSAGE, "instructor_message": INSTRUCTOR_MESSAGE})
    finally:
        await api.close()


if __name__ == "__main__":
    asyncio.run(main())
