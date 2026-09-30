from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from scripts import activate_invasion_panel as activation


class Role:
    def __init__(self, identifier):
        self.id = identifier

    def is_default(self):
        return self.id == 0


class Channel:
    id = 123
    name = "🎯・central-invasões"

    def __init__(self):
        ids = ["member", "manage", "create", "setup", "templates"]
        self.fetch_message = AsyncMock(
            return_value=SimpleNamespace(
                components=[
                    SimpleNamespace(
                        children=[SimpleNamespace(custom_id=f"invasion:{i}:v1") for i in ids]
                    )
                ]
            )
        )


@pytest.mark.asyncio
async def test_restricted_panel_is_idempotent_and_does_not_start_gateway(monkeypatch):
    channel = Channel()
    default, operator, ordinary = Role(0), Role(1), Role(2)
    bot_member = Role(99)
    bot_member.guild_permissions = SimpleNamespace(manage_channels=True)
    values = {"member_role_id": 2}

    async def get(guild, key, default=None):
        return values.get(key, default)

    async def set_value(guild, key, value, actor):
        values[key] = value

    guild = SimpleNamespace(
        id=1146622062895579186,
        roles=[default, operator, ordinary],
        default_role=default,
        fetch_member=AsyncMock(return_value=bot_member),
        fetch_channels=AsyncMock(side_effect=[[], [channel]]),
        create_text_channel=AsyncMock(return_value=channel),
        fetch_channel=AsyncMock(return_value=channel),
    )
    services = SimpleNamespace(
        settings=SimpleNamespace(get=get, set=set_value),
        database=SimpleNamespace(fetchall=AsyncMock(return_value=[(1,), (2,)])),
        permissions=SimpleNamespace(
            permissions_for=AsyncMock(
                side_effect=lambda g, roles: {"invasion.settings"} if roles == [1] else set()
            )
        ),
        invasions=SimpleNamespace(ensure_default_templates=AsyncMock()),
        modules=SimpleNamespace(set_enabled=AsyncMock()),
        audit=SimpleNamespace(record=AsyncMock()),
    )
    controller = SimpleNamespace(publish_or_refresh=AsyncMock(return_value=SimpleNamespace(id=456)))
    bot = SimpleNamespace(
        user=SimpleNamespace(id=99),
        services=services,
        login=AsyncMock(),
        close=AsyncMock(),
        fetch_guild=AsyncMock(return_value=guild),
        get_cog=lambda _: controller,
    )
    monkeypatch.setattr(activation, "ChoqueBot", lambda config, check_mode: bot)
    monkeypatch.setattr(
        activation.AppConfig,
        "load",
        lambda: SimpleNamespace(default_guild_id=guild.id, token="mock-credential"),
    )
    monkeypatch.setattr(activation.discord, "TextChannel", Channel)
    monkeypatch.setattr(activation.logging, "disable", lambda _: None)

    async def create_channel(*args, **kwargs):
        channel.overwrites = kwargs["overwrites"]
        return channel

    guild.create_text_channel.side_effect = create_channel
    await activation.activate()
    await activation.activate()
    assert guild.create_text_channel.await_count == 1
    overwrites = guild.create_text_channel.await_args.kwargs["overwrites"]
    assert overwrites[default].view_channel is False
    assert overwrites[ordinary].send_messages is False
    assert overwrites[operator].attach_files is True
    assert overwrites[bot_member].send_messages is True
    assert values["invasion_panel_channel_id"] == channel.id
    assert bot.close.await_count == 2
    guild.fetch_channels.side_effect = None
    guild.fetch_channels.return_value = [channel]
    for kind in ("public", "rogue_role", "stale_upload"):
        safe = dict(channel.overwrites)
        if kind == "public":
            channel.overwrites[default] = activation.discord.PermissionOverwrite(view_channel=True)
        elif kind == "rogue_role":
            channel.overwrites[Role(77)] = activation.discord.PermissionOverwrite(view_channel=True)
        else:
            channel.overwrites[ordinary] = activation.discord.PermissionOverwrite(
                view_channel=True, send_messages=True
            )
        before = controller.publish_or_refresh.await_count
        with pytest.raises(RuntimeError, match="ACL differs"):
            await activation.activate()
        assert controller.publish_or_refresh.await_count == before
        channel.overwrites = safe


@pytest.mark.asyncio
async def test_activation_rejects_other_server_before_login(monkeypatch):
    monkeypatch.setattr(
        activation.AppConfig, "load", lambda: SimpleNamespace(default_guild_id=999, token="mock")
    )
    monkeypatch.setattr(activation.logging, "disable", lambda _: None)
    with pytest.raises(RuntimeError, match="target not confirmed"):
        await activation.activate()
