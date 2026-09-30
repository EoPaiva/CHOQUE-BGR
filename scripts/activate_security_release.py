"""Short diagnostic Gateway session; no application jobs or moderation handlers."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import discord

from choque.config import AppConfig


async def main(apply: bool) -> None:
    config = AppConfig.load()
    if not config.token or not config.default_guild_id:
        raise RuntimeError("production token/guild configuration unavailable")
    client = discord.Client(intents=discord.Intents(guilds=True, members=True, message_content=True))
    try:
        await client.login(config.token)
        application = await client.application_info()
        content_allowed = bool(application.flags.gateway_message_content
                               or application.flags.gateway_message_content_limited)
        guild = await client.fetch_guild(config.default_guild_id)
        me = await guild.fetch_member(client.user.id)
        required = ("manage_channels", "manage_messages", "moderate_members",
                    "create_private_threads", "manage_threads", "send_messages_in_threads")
        missing = [p for p in required if not getattr(me.guild_permissions, p)]
        print(json.dumps({"application_id": application.id, "application_name": application.name,
                          "message_content_allowed": content_allowed,
                          "guild_id": guild.id, "missing_permissions": missing}))
        if not content_allowed or missing:
            raise RuntimeError("Shield operational preflight failed")
        if not apply:
            return
        if os.getenv("CHOQUE_SHIELD_MESSAGE_CONTENT", "false").lower() not in {"1", "true", "yes", "on"}:
            raise RuntimeError("Message Content runtime flag is not enabled")
        completion = asyncio.get_running_loop().create_future()

        @client.event
        async def on_ready():
            if completion.done():
                return
            try:
                await activate(client, config)
                completion.set_result(None)
            except Exception as error:
                completion.set_exception(error)
            finally:
                await client.close()

        await asyncio.wait_for(client.connect(reconnect=False), timeout=90)
        if not completion.done():
            raise RuntimeError("Gateway closed before activation")
        await completion
    finally:
        await client.close()


async def activate(client, config) -> None:
    from choque.audit import AuditService
    from choque.database import Database
    from choque.rbac import PermissionService
    from choque.settings import SettingsService
    from cogs.shield_system import ShieldSystem
    guild = client.get_guild(config.default_guild_id)
    if guild is None:
        raise RuntimeError("production guild unavailable on diagnostic Gateway")
    if not guild.chunked:
        await asyncio.wait_for(guild.chunk(cache=True), timeout=40)
    if not guild.chunked:
        raise RuntimeError("membership preflight incomplete; cannot prove central privacy")
    me = guild.me
    database = Database(config.database_path, None)
    await database.open()
    try:
        settings = SettingsService(database)
        client.services = SimpleNamespace(database=database, settings=settings,
                                         permissions=PermissionService(settings),
                                         audit=AuditService(database, settings, config.branding, client))
        client.check_mode = True
        for key in ("member_entry_channel_id", "member_exit_channel_id"):
            channel_id = await settings.get(guild.id, key)
            channel = guild.get_channel(int(channel_id)) if channel_id else None
            if not isinstance(channel, discord.TextChannel):
                raise RuntimeError("entry/exit channel unavailable: " + key)
            access = channel.permissions_for(me)
            if not (access.view_channel and access.send_messages and access.embed_links):
                raise RuntimeError("entry/exit channel permissions insufficient: " + key)
        controller = ShieldSystem(client)
        central = await controller._central(guild)
        if central is None:
            raise RuntimeError("private security central preflight failed")
        await controller._refresh_panel(guild, force=True)
        previous_account = await settings.get(guild.id, "shield_account_enabled")
        previous_raid = await settings.get(guild.id, "shield_raid_enabled")
        try:
            async with database.transaction() as connection:
                await settings.set(guild.id, "shield_account_enabled", True,
                                   client.user.id, connection=connection)
                await settings.set(guild.id, "shield_raid_enabled", True,
                                   client.user.id, connection=connection)
            controller._settings.pop(guild.id, None)
            await controller._refresh_panel(guild, force=True)
            await client.services.audit.record(guild.id, "SHIELD_RELEASE_ACTIVATED",
                                              actor_id=client.user.id,
                                              after={"account_enabled": True, "raid_enabled": True,
                                                     "central_channel_id": central.id})
        except BaseException:
            async with database.transaction() as connection:
                await settings.set(guild.id, "shield_account_enabled", previous_account,
                                   client.user.id, connection=connection)
                await settings.set(guild.id, "shield_raid_enabled", previous_raid,
                                   client.user.id, connection=connection)
                await client.services.audit.record(guild.id, "SHIELD_RELEASE_ACTIVATION_FAILED",
                                                  actor_id=client.user.id,
                                                  after={"flags_restored": True},
                                                  connection=connection)
            controller._settings.pop(guild.id, None)
            await controller._refresh_panel(guild, force=True)
            raise
        print(json.dumps({"activation": "ok", "central_channel_id": central.id,
                          "central_private": True, "account_enabled": True,
                          "raid_enabled": True, "entry_exit_permissions": True,
                          "gateway_authenticated": True, "migration": 94}))
    finally:
        await database.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    asyncio.run(main(args.apply))
