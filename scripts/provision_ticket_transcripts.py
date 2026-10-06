"""Create only the private central transcript destination; never connect a Gateway."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import discord  # noqa: E402

from choque.channel_names import format_channel_name  # noqa: E402
from choque.config import AppConfig  # noqa: E402
from choque.time_utils import utc_now_ms  # noqa: E402

GUILD_ID = 1146622062895579186
CHANNEL_NAME = format_channel_name("Transcrições Tickets", "📑")


def fingerprint(overwrites):
    return {target.id: tuple(p.value for p in value.pair()) for target, value in overwrites.items()}


async def provision(*, apply: bool) -> None:
    logging.disable(logging.CRITICAL)
    config = AppConfig.load()
    if config.default_guild_id != GUILD_ID or not config.token:
        raise RuntimeError("Production target not confirmed")
    database = sqlite3.connect(f"file:{config.database_path.resolve()}?mode={'rw' if apply else 'ro'}", uri=True)
    client = discord.Client(intents=discord.Intents.none())
    try:
        await client.login(config.token)
        guild = await client.fetch_guild(GUILD_ID)
        bot_member = await guild.fetch_member(client.user.id)
        if not bot_member.guild_permissions.manage_channels:
            raise RuntimeError("Bot cannot create the private destination")
        allowed = {
            int(row[0]) for row in database.execute(
                "SELECT role_id FROM rbac_bindings WHERE guild_id=? AND profile IN ('COMANDO','ADMINISTRADOR')",
                (GUILD_ID,),
            )
        }
        roles = [r for r in guild.roles if not r.is_default() and (r.id in allowed or r.permissions.administrator)]
        if not roles:
            raise RuntimeError("No administrative roles approved for the archive")
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False, send_messages=False),
            bot_member: discord.PermissionOverwrite(
                view_channel=True, read_message_history=True, send_messages=True,
                attach_files=True, embed_links=True,
            ),
            **{role: discord.PermissionOverwrite(view_channel=True, read_message_history=True, send_messages=False) for role in roles},
        }
        channels = await guild.fetch_channels()
        matches = [c for c in channels if c.name == CHANNEL_NAME]
        if len(matches) > 1:
            raise RuntimeError("Ambiguous transcript destination")
        channel = matches[0] if matches else None
        if channel is not None and (
            not isinstance(channel, discord.TextChannel)
            or fingerprint(channel.overwrites) != fingerprint(overwrites)
        ):
            raise RuntimeError("Existing destination differs from the approved private ACL")
        if not apply:
            print(json.dumps({"dry_run": True, "create_channel": channel is None, "name": CHANNEL_NAME, "approved_roles": len(roles)}))
            return
        if channel is None:
            # Standalone avoids the full former archive category and inherited access.
            channel = await guild.create_text_channel(
                CHANNEL_NAME, overwrites=overwrites,
                reason="Pedido do proprietário: arquivo privado único de transcrições de tickets",
            )
        channel = await guild.fetch_channel(channel.id)
        if fingerprint(channel.overwrites) != fingerprint(overwrites):
            raise RuntimeError("Discord destination ACL did not match the approved policy")
        now = utc_now_ms()
        with database:
            for key, value in (
                ("ticket_transcript_channel_id", channel.id),
                ("ticket_archive_mode", "TRANSCRIPT_ONLY"),
            ):
                database.execute(
                    "INSERT INTO guild_settings(guild_id,setting_key,value_json,updated_at,updated_by) "
                    "VALUES(?,?,?,?,?) ON CONFLICT(guild_id,setting_key) DO UPDATE SET "
                    "value_json=excluded.value_json,updated_at=excluded.updated_at,updated_by=excluded.updated_by",
                    (GUILD_ID, key, json.dumps(value), now, client.user.id),
                )
        print(json.dumps({"configured": True, "channel_id": channel.id, "name": channel.name, "private_acl_verified": True, "approved_roles": len(roles), "mode": "TRANSCRIPT_ONLY"}))
    finally:
        await client.close()
        database.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    asyncio.run(provision(apply=args.apply))
