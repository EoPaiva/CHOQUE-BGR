from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
import pytest

from choque.config import Branding
from choque.errors import ValidationError
from cogs.activity_commands import ActivityCommands


@pytest.fixture
def announcement():
    cog = ActivityCommands.__new__(ActivityCommands)
    cog.bot = SimpleNamespace(
        user=SimpleNamespace(id=999), config=SimpleNamespace(branding=Branding())
    )
    cog.services = SimpleNamespace(settings=SimpleNamespace(get=AsyncMock(return_value=77)))
    member = SimpleNamespace(id=12, mention="<@12>", display_name="[CMD-G] Paiva [95]")
    role = SimpleNamespace(id=77, mention="<@&77>", mentionable=False, is_default=lambda: False)
    bot_member = object()
    guild = SimpleNamespace(
        id=22,
        emojis=[],
        fetch_roles=AsyncMock(return_value=[role]),
        fetch_member=AsyncMock(return_value=bot_member),
    )
    message = SimpleNamespace(id=555, add_reaction=AsyncMock(), edit=AsyncMock())
    channel = SimpleNamespace(
        send=AsyncMock(return_value=message),
        permissions_for=lambda _: SimpleNamespace(mention_everyone=True),
    )
    return cog, guild, member, channel, message


def test_honoree_is_rendered_once_without_duplicate_nickname(announcement):
    cog, _, member, _, _ = announcement
    embed = cog._milestone_embed(member, total_ms=207 * 3600000, hours=200)
    assert embed.description.count(member.mention) == 1
    assert member.display_name not in embed.description


async def test_announcement_mentions_only_configured_member_role_and_reacts(announcement):
    cog, guild, member, channel, message = announcement
    result = await cog._publish_milestone_announcement(
        guild, member, channel, total_ms=207 * 3600000, hours=200
    )
    assert result is message
    kwargs = channel.send.call_args.kwargs
    assert "<@&77>" in kwargs["content"]
    assert kwargs["allowed_mentions"].to_dict() == {
        "roles": [77],
        "parse": [],
    }
    assert kwargs["allowed_mentions"].replied_user is False
    message.add_reaction.assert_awaited_once_with("👏")


async def test_announcement_fails_closed_without_audience_or_ping_permission(announcement):
    cog, guild, member, channel, _ = announcement
    guild.fetch_roles = AsyncMock(return_value=[])
    with pytest.raises(ValidationError):
        await cog._publish_milestone_announcement(
            guild, member, channel, total_ms=720000000, hours=200
        )
    channel.send.assert_not_awaited()
    guild.fetch_roles = AsyncMock(
        return_value=[SimpleNamespace(id=77, mentionable=False, is_default=lambda: False)]
    )
    channel.permissions_for = lambda _: SimpleNamespace(mention_everyone=False)
    with pytest.raises(ValidationError):
        await cog._publish_milestone_announcement(
            guild, member, channel, total_ms=720000000, hours=200
        )
    channel.send.assert_not_awaited()


async def test_retry_reuses_message_and_propagates_reaction_failure(announcement):
    cog, guild, member, channel, message = announcement
    message.add_reaction.side_effect = discord.Forbidden(
        SimpleNamespace(status=403, reason="Forbidden"), "reaction denied"
    )
    with pytest.raises(discord.Forbidden):
        await cog._publish_milestone_announcement(
            guild, member, channel, total_ms=720000000, hours=200, existing=message
        )
    channel.send.assert_not_awaited()
    message.edit.assert_awaited_once()
