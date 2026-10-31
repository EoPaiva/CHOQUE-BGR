"""Non-secret, opt-in routing for the independent Discord Organizations TAG."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass

from .errors import ValidationError

REQUEST_CHANNEL_ID = 1559545625605840968
APPROVER_ROLE_ID = 1544463608535056485
TAG_ROLE_ID = 1560849148624904295
REGISTRATION_CHANNEL_ID = 1540546963454304326


def snowflake(value, label, *, optional=False):
    if value in (None, "") and optional:
        return None
    if (
        isinstance(value, bool)
        or not str(value).isascii()
        or not str(value).isdigit()
        or int(value) <= 0
    ):
        raise ValidationError(f"Configure um ID válido para {label}.")
    return int(value)


@dataclass(frozen=True)
class OrgTagConfig:
    source_guild_id: int
    request_guild_id: int
    target_guild_id: int
    panel_channel_id: int
    emoji_name: str = "308215loading"
    emoji_id: int | None = None

    @classmethod
    async def load(cls, bot):
        source = os.getenv("CHOQUE_ORG_TAG_SOURCE_GUILD_ID") or bot.guild_id
        if not source:
            return None
        source = snowflake(source, "servidor CHOQUE")

        async def value(key, env, default=None):
            stored = await bot.services.database.fetchone(
                "SELECT value_json FROM guild_settings WHERE guild_id=? AND setting_key=?",
                (source, key),
            )
            if stored is not None:
                return json.loads(stored["value_json"])
            configured = os.getenv(env)
            if configured is not None:
                return configured
            return await bot.services.settings.get(source, key, default)

        enabled = await value("org_tag_enabled", "CHOQUE_ORG_TAG_ENABLED", "false")
        if enabled not in (True, "true", "1", "yes", "on"):
            return None
        return cls(
            source,
            snowflake(
                await value("org_tag_request_guild_id", "CHOQUE_ORG_TAG_REQUEST_GUILD_ID"),
                "servidor das solicitações",
            ),
            snowflake(
                await value("org_tag_role_guild_id", "CHOQUE_ORG_TAG_ROLE_GUILD_ID"),
                "servidor do cargo TAG",
            ),
            snowflake(
                await value("org_tag_panel_channel_id", "CHOQUE_ORG_TAG_PANEL_CHANNEL_ID"),
                "canal do painel",
            ),
            str(
                await value(
                    "org_tag_loading_emoji_name",
                    "CHOQUE_ORG_TAG_LOADING_EMOJI_NAME",
                    "308215loading",
                )
            ),
            snowflake(
                await value("org_tag_loading_emoji_id", "CHOQUE_ORG_TAG_LOADING_EMOJI_ID"),
                "emoji",
                optional=True,
            ),
        )
