from __future__ import annotations

# ruff: noqa: E402, I001

import argparse
import json
import sys
from pathlib import Path
from urllib.request import Request, urlopen

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from choque.channel_names import format_role_name, normalize_stylized_label
from choque.config import AppConfig

API_BASE = "https://discord.com/api/v10"

AUXILIARY_ROLE_EMOJIS = {
    "cidadao": ("🧑‍🤝‍🧑", "CIDADÃO"),
    "aposentado": ("🕰️", "APOSENTADO"),
    "membro choque": ("👥", "MEMBRO CHOQUE"),
    "comp f": ("🤝", "COMP.F"),
    "ausente": ("🟠", "AUSENTE"),
    "sentinela choque bgr": ("🛡️", "SENTINELA • CHOQUE BGR"),
    "aguardando cadastro": ("📝", "AGUARDANDO CADASTRO"),
    "candidato": ("📨", "CANDIDATO"),
    "aguardando set": ("⏳", "AGUARDANDO SET"),
    "tag setada": ("✅", "TAG SETADA"),
    "aprovado edital": ("✅", "APROVADO EDITAL"),
    "responsavel transferencia": ("🔄", "RESPONSÁVEL TRANSFERÊNCIA"),
    "responsavel exoneracao": ("🚫", "RESPONSÁVEL EXONERAÇÃO"),
    "responsavel rebaixamento": ("📉", "RESPONSÁVEL REBAIXAMENTO"),
    "responsavel upamento": ("📈", "RESPONSÁVEL UPAMENTO"),
    "responsavel advertencia": ("⚠️", "RESPONSÁVEL ADVERTÊNCIA"),
    "responsavel tag in game": ("🏷️", "RESPONSÁVEL TAG IN GAME"),
    "responsavel recrutamento": ("🧑‍💼", "RESPONSÁVEL RECRUTAMENTO"),
    "responsavel edital": ("📜", "RESPONSÁVEL EDITAL"),
    "responsavel ausencias": ("📅", "RESPONSÁVEL AUSÊNCIAS"),
    "exonerado": ("🚫", "EXONERADO"),
    "adv 3": ("⚠️", "ADV ³"),
    "adv 2": ("⚠️", "ADV ²"),
    "adv 1": ("⚠️", "ADV ¹"),
    "adv verbal": ("🗣️", "ADV-VERBAL"),
    "curso regras gerais corporativas": ("🎓", "CURSO • REGRAS GERAIS / CORPORATIVAS"),
    "curso codigos q": ("🎓", "CURSO • CÓDIGOS Q"),
    "curso copom": ("🎓", "CURSO • COPOM"),
    "curso abordagem": ("🎓", "CURSO • ABORDAGEM"),
    "curso drop posicionamento": ("🎓", "CURSO • DROP / POSICIONAMENTO"),
    "curso dirigibilidade direcao p1": ("🎓", "CURSO • DIRIGIBILIDADE / DIREÇÃO • P1"),
    "curso dosimetria": ("🎓", "CURSO • DOSIMETRIA"),
    # Compatibilidade do utilitário de padronização: este alias histórico é
    # removido pelo migrate_active_course_roles.py e nunca é usado em menus.
    "p1 tatico": ("🎓", "P1 TÁTICO"),
    "instrutor de cursos": ("👨‍🏫", "INSTRUTOR DE CURSOS"),
    "medalha bravura": ("🏅", "MEDALHA BRAVURA"),
    "medalha do pacificador": ("🕊️", "MEDALHA DO PACIFICADOR"),
    "medalha de guerra": ("🎖️", "MEDALHA DE GUERRA"),
    "medalha praca mais distinta": ("🏆", "MEDALHA PRAÇA MAIS DISTINTA"),
    "medalha sargento": ("🎖️", "MEDALHA SARGENTO"),
    "medalha honra": ("🏵️", "MEDALHA HONRA"),
    "medalha sheriff": ("⭐", "MEDALHA SHERIFF"),
    "medalha distincao": ("🏆", "MEDALHA DISTINÇÃO"),
    "bizonho": ("🐣", "BIZONHO"),
    "dev discord": ("🛠️", "DEV DISCORD"),
    "disponivel patrulhamento": ("🚓", "DISPONÍVEL PATRULHAMENTO"),
}


def discord_request(path: str, token: str, *, method: str = "GET", body: dict | None = None):
    payload = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    request = Request(
        f"{API_BASE}{path}",
        data=payload,
        method=method,
        headers={
            "Authorization": f"Bot {token}",
            "User-Agent": "CHOQUE-BGR-AuxiliaryRoleStandardizer/1.0",
            "Content-Type": "application/json",
        },
    )
    with urlopen(request, timeout=20) as response:  # noqa: S310 - fixed Discord API base
        return json.load(response)


def desired_role_names() -> dict[str, str]:
    return {
        key: format_role_name(label, emoji) for key, (emoji, label) in AUXILIARY_ROLE_EMOJIS.items()
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Padroniza emojis dos cargos funcionais auxiliares.")
    parser.add_argument("--apply", action="store_true", help="Aplica os renomes no Discord.")
    args = parser.parse_args()
    config = AppConfig.load()
    if not config.token or not config.default_guild_id:
        raise RuntimeError("DISCORD_TOKEN e DEFAULT_GUILD_ID são obrigatórios.")
    roles = discord_request(f"/guilds/{config.default_guild_id}/roles", config.token)
    desired = desired_role_names()
    changes = []
    for role in roles:
        key = normalize_stylized_label(str(role["name"]))
        target = desired.get(key)
        if target and str(role["name"]) != target:
            if args.apply:
                discord_request(
                    f"/guilds/{config.default_guild_id}/roles/{role['id']}",
                    config.token,
                    method="PATCH",
                    body={"name": target},
                )
            changes.append((role["id"], role["name"], target))
    for role_id, before, after in changes:
        print(f"ROLE_RENAME_PENDING role_id={role_id} before={before!r} after={after!r}")
    print(f"AUXILIARY_ROLE_STANDARDIZATION_{'APPLIED' if args.apply else 'DRY_RUN'} changes={len(changes)}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
