"""Publish the one-message active course instructor roster to Discord."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from choque.config import AppConfig  # noqa: E402
from scripts.migrate_rec_choque import DiscordRest  # noqa: E402

CHANNEL_ID = 1541938769660350484
COURSE_ROLE_ID = 1541938739146920028
TITLE = "🛡️  QUADRO DE INSTRUTORES  •  CHOQUE BGR"

STAFF = (
    ("Miguel", 1059112888259838013, "Aguardando nova seleção", True, True, False),
    ("Arthur", 1206429979307417691, "Aguardando nova seleção", True, True, False),
    ("Garcia", 729139426193703013, "Aguardando nova seleção", True, True, False),
    ("Dantas", 591812537805438976, "Subunidade GRAER", True, True, False),
    ("Samuel", 326006642799804417, "Aguardando nova seleção", True, True, False),
    ("Diego", 451520029079371778, "Aguardando nova seleção", True, True, True),
    ("Aizen", 1093118238910591058, "Aguardando nova seleção", True, True, False),
)


def entry(name: str, user_id: int, courses: str, reserve: bool) -> str:
    suffix = "  •  RESERVA 12/36" if reserve else ""
    return f"<@{user_id}>{suffix}\n└ {courses}"


async def main() -> None:
    api = DiscordRest(AppConfig.load().token)
    try:
        primary = [entry(*row[:3], row[5]) for row in STAFF if row[3]]
        auxiliary = [entry(*row[:3], row[5]) for row in STAFF if row[4]]
        embed = {
            "title": TITLE,
            "description": (
                "**CENTRAL DE FORMAÇÃO // EFETIVO ATIVO**\n"
                "Equipe habilitada para conduzir cursos e apoiar as instruções.\n\n"
                f"Cargo operacional: <@&{COURSE_ROLE_ID}>\n"
                "GRAER permanece como subunidade e não aparece como curso."
            ),
            "color": 0x1F3A5F,
            "fields": [
                {"name": "━━ INSTRUTORES PRINCIPAIS ━━", "value": "\n\n".join(primary), "inline": False},
                {"name": "━━ AUXILIARES DE CURSOS ━━", "value": "\n\n".join(auxiliary), "inline": False},
                {"name": "📋 OPERAÇÃO", "value": "Novos cadastros e desligamentos são refletidos automaticamente nesta mensagem.", "inline": False},
            ],
            "footer": {"text": "CHOQUE BGR  •  Quadro de efetivo  •  Atualização automática"},
        }
        messages = await api.request("GET", f"/channels/{CHANNEL_ID}/messages?limit=50")
        existing = next(
            (message for message in messages if (message.get("embeds") or [{}])[0].get("title") == TITLE),
            None,
        )
        payload = {"embeds": [embed], "allowed_mentions": {"parse": ["users", "roles"]}}
        if existing:
            message = await api.request("PATCH", f"/channels/{CHANNEL_ID}/messages/{existing['id']}", payload=payload)
        else:
            message = await api.request("POST", f"/channels/{CHANNEL_ID}/messages", payload=payload)
        print({"channel_id": CHANNEL_ID, "message_id": message["id"], "members": len(STAFF), "role_id": COURSE_ROLE_ID})
    finally:
        await api.close()


if __name__ == "__main__":
    asyncio.run(main())
