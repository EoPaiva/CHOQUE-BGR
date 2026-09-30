"""Scoped operator action: create a restricted neutral panel, never simulate operations."""

from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))

import discord  # noqa: E402

from choque.bot import ChoqueBot  # noqa: E402
from choque.config import AppConfig  # noqa: E402


async def canonical_overwrites(bot, guild, member, settings):
    role_ids = {
        int(r[0])
        for r in await bot.services.database.fetchall(
            "SELECT discord_role_id FROM ranks WHERE guild_id=? AND active=1 AND discord_role_id IS NOT NULL",
            (guild.id,),
        )
    }
    member_role = await settings.get(guild.id, "member_role_id")
    if member_role:
        role_ids.add(int(member_role))
    role_ids.update(await settings.get(guild.id, "invasion_setup_role_ids", []))
    role_ids.update(await settings.get(guild.id, "invasion_responsible_role_ids", []))
    overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        member: discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            read_message_history=True,
            attach_files=True,
            embed_links=True,
        ),
    }
    for role in guild.roles:
        if role.id in role_ids and not role.is_default():
            grants = await bot.services.permissions.permissions_for(guild.id, [role.id])
            can_upload = "invasion.settings" in grants
            overwrites[role] = discord.PermissionOverwrite(
                view_channel=True,
                send_messages=can_upload,
                attach_files=can_upload,
                read_message_history=True,
            )
    if len(overwrites) == 2:
        raise RuntimeError("No approved operational roles found")
    return overwrites


def acl_fingerprint(overwrites):
    return {
        target.id: tuple(p.value for p in overwrite.pair())
        for target, overwrite in overwrites.items()
    }


async def activate():
    logging.disable(logging.CRITICAL)
    config = AppConfig.load()
    if config.default_guild_id != 1146622062895579186 or not config.token:
        raise RuntimeError("Deployment target not confirmed")
    bot = ChoqueBot(config, check_mode=True)
    try:
        # HTTP login only; no second Gateway session, listeners or scheduler.
        await bot.login(config.token)
        guild = await bot.fetch_guild(config.default_guild_id)
        member = await guild.fetch_member(bot.user.id)
        channels = await guild.fetch_channels()
        settings = bot.services.settings
        overwrites = await canonical_overwrites(bot, guild, member, settings)
        configured = await settings.get(guild.id, "invasion_panel_channel_id")
        if configured:
            channel = next((c for c in channels if c.id == configured), None)
            if not isinstance(channel, discord.TextChannel):
                raise RuntimeError("Configured invasion channel unavailable")
        else:
            matches = [c for c in channels if c.name == "🎯・central-invasões"]
            if len(matches) > 1:
                raise RuntimeError("Ambiguous existing invasion channel")
            channel = matches[0] if matches else None
            if channel is not None and not isinstance(channel, discord.TextChannel):
                raise RuntimeError("Existing invasion channel is not text")
            if channel is None:
                if not member.guild_permissions.manage_channels:
                    raise RuntimeError("Bot cannot create the restricted invasion channel")
                channel = await guild.create_text_channel(
                    "🎯・central-invasões",
                    overwrites=overwrites,
                    reason="Publicação autorizada do módulo Invasões; respostas administrativas privadas",
                )
        # Re-fetch and reject stale/unapproved grants on every run, including configured channels.
        channel = await guild.fetch_channel(channel.id)
        if not isinstance(channel, discord.TextChannel) or acl_fingerprint(
            channel.overwrites
        ) != acl_fingerprint(overwrites):
            raise RuntimeError("Invasion channel ACL differs from approved operational roles")
        if not configured:
            await settings.set(guild.id, "invasion_panel_channel_id", channel.id, bot.user.id)
        await bot.services.modules.set_enabled(guild.id, "INVASIONS", True, bot.user.id)
        await bot.services.invasions.ensure_default_templates(guild.id)
        controller = bot.get_cog("InvasionCommands")
        message = await controller.publish_or_refresh(guild, channel)
        fetched = await channel.fetch_message(message.id)
        ids = {item.custom_id for row in fetched.components for item in row.children}
        expected = {
            "invasion:member:v1",
            "invasion:manage:v1",
            "invasion:create:v1",
            "invasion:setup:v1",
            "invasion:templates:v1",
        }
        if ids != expected:
            raise RuntimeError("Published panel component mismatch")
        await bot.services.audit.record(
            guild.id,
            "INVASION_PANEL_DEPLOYED",
            actor_id=bot.user.id,
            after={"channel_id": channel.id, "message_id": message.id},
        )
        print(
            f"INVASION_PANEL_READY channel={channel.id} message={message.id} persistent_buttons={len(ids)}"
        )
    finally:
        await bot.close()


if __name__ == "__main__":
    asyncio.run(activate())
