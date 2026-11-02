"""Repair only the recorded 200h card; one deduplicated role notification."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
from types import SimpleNamespace


async def repair(root: Path, *, apply: bool = False):
    import json
    import sys

    import aiosqlite
    import discord

    sys.path.insert(0, str(root))
    from choque.config import AppConfig
    from choque.settings import SettingsService
    from cogs.activity_commands import ActivityCommands

    guild_id = 1146622062895579186
    async with aiosqlite.connect(
        (root / "data/choque_bgr.db").as_uri() + "?mode=ro", uri=True
    ) as connection:
        connection.row_factory = aiosqlite.Row
        rows = await (
            await connection.execute(
                "SELECT * FROM activity_milestone_awards WHERE guild_id=? AND milestone_key='HOURS_200' AND status='DELIVERED'",
                (guild_id,),
            )
        ).fetchall()
        if len(rows) != 1:
            raise RuntimeError("Expected exactly the original delivered200h card; abort")
        award = rows[0]

        class ReadOnly:
            async def fetchone(self, sql, params=()):
                return await (await connection.execute(sql, params)).fetchone()

        settings = SettingsService(ReadOnly())
        config = AppConfig.load()
        async with discord.Client(intents=discord.Intents.none()) as client:
            await client.login(config.token)
            guild = await client.fetch_guild(guild_id)
            channel = await guild.fetch_channel(int(award["announcement_channel_id"]))
            if not isinstance(channel, discord.TextChannel) or channel.guild.id != guild_id:
                raise RuntimeError("Unexpected announcement channel")
            message = await channel.fetch_message(int(award["announcement_message_id"]))
            mention = f"<@{award['discord_id']}>"
            if message.author.id != client.user.id or not any(
                e.footer.text == "CHOQUE — Reconhecimento automático • Marco H200"
                and mention in (e.description or "")
                for e in message.embeds
            ):
                raise RuntimeError("Message ownership or award identity mismatch")
            role_id = int(await settings.get(guild_id, "member_role_id") or 0)
            role = next((r for r in await guild.fetch_roles() if r.id == role_id), None)
            if role is None or role.is_default():
                raise RuntimeError("Missing Membro CHOQUE role")
            notification = f"{role.mention} 👏 Nova condecoração da CHOQUE: {message.jump_url}"
            previous = None
            async for item in channel.history(limit=None, after=message.created_at):
                if item.author.id == client.user.id and item.content == notification:
                    previous = item
                    break
            print(
                json.dumps(
                    dict(
                        preflight=True,
                        message_id=message.id,
                        member_role_id=role.id,
                        notification_exists=previous is not None,
                    )
                )
            )
            if not apply:
                return
            member = await guild.fetch_member(int(award["discord_id"]))
            cog = ActivityCommands.__new__(ActivityCommands)
            cog.bot = SimpleNamespace(user=client.user, config=config)
            cog.services = SimpleNamespace(settings=settings)
            await cog._publish_milestone_announcement(
                guild, member, channel, total_ms=int(award["total_ms"]), hours=200, existing=message
            )
            # Editing cannot notify the role. This single link notice does;
            # the complete history scan above recovers an uncertain send.
            if previous is None:
                previous = await channel.send(
                    notification,
                    allowed_mentions=discord.AllowedMentions(
                        everyone=False, users=False, roles=[role], replied_user=False
                    ),
                )
            await previous.add_reaction("👏")
            updated = await channel.fetch_message(message.id)
            if (
                role.mention not in updated.content
                or not any(
                    (e.description or "").startswith(f"O integrante {mention} foi reconhecido")
                    for e in updated.embeds
                )
                or not any(
                    r.me and (str(r.emoji) == "👏" or getattr(r.emoji, "name", None) == "clapping")
                    for r in updated.reactions
                )
            ):
                raise RuntimeError("Discord post-write verification failed")
            print(
                json.dumps(
                    dict(
                        verified=True,
                        edited_message_id=updated.id,
                        notification_id=previous.id,
                        reaction=True,
                    )
                )
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("/home/user_discloud"))
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    asyncio.run(repair(args.root.resolve(), apply=args.apply))
