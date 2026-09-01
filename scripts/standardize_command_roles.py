from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from urllib.request import Request, urlopen

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from choque.channel_names import format_role_name, normalize_stylized_label  # noqa: E402
from choque.config import AppConfig  # noqa: E402

API_BASE = "https://discord.com/api/v10"
COMMAND_ROLE_LABELS = {
    "comandante geral": ("👑", "COMANDANTE GERAL"),
    "comandante": ("🌟", "COMANDANTE"),
    "sub comandante": ("⭐", "SUB COMANDANTE"),
}
COMMAND_ROLE_ALIASES = {
    "comandantegeral": "comandante geral",
    "subcomandante": "sub comandante",
}


def discord_request(path: str, token: str, *, method: str = "GET", body: dict | None = None):
    payload = json.dumps(body).encode() if body is not None else None
    request = Request(
        f"{API_BASE}{path}",
        data=payload,
        method=method,
        headers={
            "Authorization": f"Bot {token}",
            "User-Agent": "CHOQUE-BGR-RoleStandardizer/1.0",
            "Content-Type": "application/json",
        },
    )
    with urlopen(request, timeout=20) as response:  # noqa: S310 - fixed Discord API base
        return json.load(response) if response.length else {}


def desired_role_names() -> dict[str, str]:
    return {
        key: format_role_name(label, emoji) for key, (emoji, label) in COMMAND_ROLE_LABELS.items()
    }


def target_role_name(name: str) -> str | None:
    key = normalize_stylized_label(name)
    key = COMMAND_ROLE_ALIASES.get(key, key)
    target = desired_role_names().get(key)
    return target


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Padroniza cargos de comando com emoji e Small Caps."
    )
    parser.add_argument("--apply", action="store_true", help="Aplica os renomes no Discord.")
    args = parser.parse_args()
    config = AppConfig.load()
    if not config.token or not config.default_guild_id:
        raise RuntimeError("DISCORD_TOKEN e DEFAULT_GUILD_ID são obrigatórios.")
    roles = discord_request(f"/guilds/{config.default_guild_id}/roles", config.token)
    changes = []
    for role in roles:
        target = target_role_name(str(role["name"]))
        if target is None:
            continue
        if str(role["name"]) == target:
            continue
        if args.apply:
            discord_request(
                f"/guilds/{config.default_guild_id}/roles/{role['id']}",
                config.token,
                method="PATCH",
                body={"name": target},
            )
        changes.append((role["id"], role["name"], target))
    for role_id, before, after in changes:
        print(f"ROLE_RENAMED role_id={role_id} before={before!r} after={after!r}")
    print(f"ROLE_STANDARDIZATION_{'APPLIED' if args.apply else 'DRY_RUN'} changes={len(changes)}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
