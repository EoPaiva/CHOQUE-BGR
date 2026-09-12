"""Idempotently provision the course channel and fixed instructor surface."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from choque.config import AppConfig  # noqa: E402
from scripts.migrate_rec_choque import DEFAULT_TARGET_GUILD_ID, DiscordRest  # noqa: E402

COURSES_CATEGORY = "𝟶𝟹・𝙲𝚄𝚁𝚂𝙾𝚂"
SCHEDULE_NAME = "📅・ᴄʀᴏɴᴏɢʀᴀᴍᴀ-ᴄᴜʀꜱᴏꜱ"
INSTRUCTOR_NAME = "🧑‍🏫・ᴘᴀɪɴᴇʟ-ɪɴꜱᴛʀᴜᴛᴏʀᴇꜱ"
INSTRUCTOR_ROLE_ID = 1541938739146920028
COMMAND_ROLE_ID = 1541938746411454474


async def _channel(api: DiscordRest, channels: list[dict], name: str, category_id: int, *, private: bool) -> dict:
    found = next((c for c in channels if c.get("name") == name and c.get("parent_id") == str(category_id)), None)
    if found:
        return found
    payload = {"name": name, "type": 0, "parent_id": str(category_id), "topic": "CHOQUE - BGR • superfície fixa de Cursos"}
    if private:
        payload["permission_overwrites"] = [
            {"id": str(DEFAULT_TARGET_GUILD_ID), "type": 0, "deny": str(1 << 10), "allow": "0"},
            {"id": str(INSTRUCTOR_ROLE_ID), "type": 0, "allow": str((1 << 10) | (1 << 11)), "deny": "0"},
            {"id": str(COMMAND_ROLE_ID), "type": 0, "allow": str((1 << 10) | (1 << 11)), "deny": "0"},
        ]
    return await api.request("POST", f"/guilds/{DEFAULT_TARGET_GUILD_ID}/channels", payload=payload)


async def _instructor_message(api: DiscordRest, channel: dict) -> str:
    messages = await api.request("GET", f"/channels/{channel['id']}/messages?limit=100")
    marker = "Central do Instrutor"
    message = next((m for m in messages if any(e.get("title") == marker for e in m.get("embeds", []))), None)
    embed = {
        "title": "Central do Instrutor",
        "description": (
            "Cada turma possui sua própria mensagem operacional. Ninguém é escalado "
            "automaticamente; use Cursos para assumir e escolha a vaga manualmente."
        ),
    }
    components = [
        {
            "type": 1,
            "components": [
                {
                    "type": 2,
                    "style": 1,
                    "label": "Gerenciar Curso",
                    "custom_id": "course.central.manage",
                }
            ],
        },
        {
            "type": 1,
            "components": [
                {
                    "type": 3,
                    "custom_id": "course.central.actions.v1",
                    "placeholder": "Outras ações da Central do Instrutor",
                    "min_values": 1,
                    "max_values": 1,
                    "options": [
                        {"label": "Escolher meus cursos", "value": "course.central.select_courses", "emoji": {"name": "📚"}},
                        {"label": "Abrir curso extra", "value": "course.central.extra", "emoji": {"name": "➕"}},
                        {"label": "Cursos para assumir", "value": "course.central.assume", "emoji": {"name": "🎖️"}},
                        {"label": "Minha disponibilidade", "value": "course.central.availability", "emoji": {"name": "🗓️"}},
                        {"label": "Meu histórico", "value": "course.central.history", "emoji": {"name": "📜"}},
                        {"label": "Administração da equipe", "value": "course.central.admin", "emoji": {"name": "⚙️"}},
                    ],
                }
            ],
        },
    ]
    payload = {"embeds": [embed], "components": components, "allowed_mentions": {"parse": []}}
    if message:
        await api.request("PATCH", f"/channels/{channel['id']}/messages/{message['id']}", payload=payload)
        return str(message["id"])
    created = await api.request("POST", f"/channels/{channel['id']}/messages", payload=payload)
    await api.request("PUT", f"/channels/{channel['id']}/pins/{created['id']}")
    return str(created["id"])


async def main() -> None:
    api = DiscordRest(AppConfig.load().token)
    try:
        channels = await api.request("GET", f"/guilds/{DEFAULT_TARGET_GUILD_ID}/channels")
        category = next((c for c in channels if c.get("type") == 4 and c.get("name") == COURSES_CATEGORY), None)
        if not category:
            raise RuntimeError(f"Categoria {COURSES_CATEGORY!r} não encontrada")
        schedule = await _channel(api, channels, SCHEDULE_NAME, int(category["id"]), private=False)
        instructor = await _channel(api, channels, INSTRUCTOR_NAME, int(category["id"]), private=True)
        instructor_message = await _instructor_message(api, instructor)
        print({"schedule_channel_id": schedule["id"], "instructor_channel_id": instructor["id"], "instructor_message_id": instructor_message})
    finally:
        await api.close()


if __name__ == "__main__":
    asyncio.run(main())
