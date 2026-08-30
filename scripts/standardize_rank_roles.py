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

# Emoji de apresentação; a patente e as regras de acesso continuam no banco.
RANK_ROLE_EMOJIS = {
    "coronel": ("🎖️", "CORONEL"),
    "tenente coronel": ("🎖️", "TENENTE-CORONEL"),
    "major": ("⭐", "MAJOR"),
    "capitao": ("⭐", "CAPITÃO"),
    "1 tenente": ("🔰", "1º TENENTE"),
    "2 tenente": ("🔰", "2º TENENTE"),
    "aspirante": ("🛡️", "ASPIRANTE"),
    "cadete": ("🎓", "CADETE"),
    "oficiais": ("👮", "OFICIAIS"),
    "sub tenente": ("🏅", "SUB TENENTE"),
    "1 sargento": ("🪖", "1º SARGENTO"),
    "2 sargento": ("🪖", "2º SARGENTO"),
    "3 sargento": ("🪖", "3º SARGENTO"),
    "pracas graduados": ("🎗️", "PRAÇAS GRADUADOS"),
    "pracas": ("👥", "PRAÇAS"),
    "cabo": ("🔹", "CABO"),
    "soldado": ("🪖", "SOLDADO"),
    "recruta": ("🆕", "RECRUTA"),
}


def discord_request(path: str, token: str, *, method: str = "GET", body: dict | None = None):
    payload = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    request = Request(
        f"{API_BASE}{path}",
        data=payload,
        method=method,
        headers={
            "Authorization": f"Bot {token}",
            "User-Agent": "CHOQUE-BGR-RankRoleStandardizer/1.0",
            "Content-Type": "application/json",
        },
    )
    with urlopen(request, timeout=20) as response:  # noqa: S310 - fixed Discord API base
        return json.load(response)


def desired_role_names() -> dict[str, str]:
    return {key: format_role_name(label, emoji) for key, (emoji, label) in RANK_ROLE_EMOJIS.items()}


def main() -> int:
    parser = argparse.ArgumentParser(description="Padroniza a apresentação visual das patentes.")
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
    print(f"RANK_ROLE_STANDARDIZATION_{'APPLIED' if args.apply else 'DRY_RUN'} changes={len(changes)}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
