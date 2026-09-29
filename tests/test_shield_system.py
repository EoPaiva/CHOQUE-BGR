from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from choque.time_utils import utc_now_ms
from cogs.shield_system import ShieldPolicyModal, ShieldSystem, ShieldTuneModal


class FakeMessage:
    def __init__(self, guild, author, channel_id: int, message_id: int, content: str) -> None:
        self.guild = guild
        self.author = author
        self.channel = SimpleNamespace(id=channel_id)
        self.id = message_id
        self.content = content
        self.mentions = []
        self.role_mentions = []
        self.mention_everyone = False
        self.attachments = []
        self.deleted = 0

    async def delete(self, *, reason: str) -> None:
        self.deleted += 1


@pytest.mark.asyncio
async def test_account_shield_contains_only_after_multichannel_repeated_payload(
    service_bundle, monkeypatch
) -> None:
    services = SimpleNamespace(**service_bundle)
    services.security = None
    bot = SimpleNamespace(
        services=services,
        check_mode=True,
        intents=SimpleNamespace(message_content=True),
        add_view=lambda view, **kwargs: None,
    )
    cog = ShieldSystem(bot)
    bot.check_mode = False
    await services.settings.set(123, "shield_account_enabled", True, None)
    guild = SimpleNamespace(id=123)
    author = SimpleNamespace(id=456, bot=False)
    content = "Confira https://scam.example/oferta agora"
    messages = [
        FakeMessage(guild, author, channel, index, content)
        for index, channel in ((11, 1), (12, 2), (13, 1))
    ]
    by_id = {message.id: message for message in messages}

    async def fetch(_guild, _channel_id, message_id):
        return by_id.get(message_id)

    monkeypatch.setattr(cog, "_fetch_message", fetch)
    monkeypatch.setattr(cog, "_retroactive_cleanup", AsyncMock())
    monkeypatch.setattr(cog, "_notify_user", AsyncMock())
    monkeypatch.setattr(cog, "_post_incident", AsyncMock(return_value=True))
    monkeypatch.setattr(cog, "_refresh_panel", AsyncMock())

    await cog.on_message(messages[0])
    await cog.on_message(messages[1])
    assert [message.deleted for message in messages] == [0, 0, 0]
    await cog.on_message(messages[2])
    assert [message.deleted for message in messages] == [1, 1, 1]

    incident = await services.database.fetchone(
        "SELECT * FROM shield_incidents WHERE guild_id=123 AND user_id=456"
    )
    assert incident is not None
    assert incident["status"] == "OPEN"
    assert incident["containment_status"] == "FAILED"  # fake user cannot be timed out
    assert incident["removed_count"] == 3
    assert incident["message_count"] == 3
    quarantine = await cog.store.get_quarantine(123, 456)
    assert quarantine is not None and quarantine["released_at"] is None

    fourth = FakeMessage(guild, author, 2, 14, "uma mensagem normal")
    await cog.on_message(fourth)
    assert fourth.deleted == 1
    incidents = await cog.store.list_open_incidents(123)
    assert len(incidents) == 1


@pytest.mark.asyncio
async def test_account_shield_deletes_attack_but_does_not_quarantine_without_private_card(
    service_bundle, monkeypatch
) -> None:
    services = SimpleNamespace(**service_bundle)
    bot = SimpleNamespace(
        services=services,
        check_mode=True,
        intents=SimpleNamespace(message_content=True),
        add_view=lambda view, **kwargs: None,
    )
    cog = ShieldSystem(bot)
    bot.check_mode = False
    await services.settings.set(123, "shield_account_enabled", True, None)
    guild = SimpleNamespace(id=123)
    author = SimpleNamespace(id=456, bot=False)
    messages = [
        FakeMessage(guild, author, channel, index, "Confira https://scam.example/oferta")
        for index, channel in ((11, 1), (12, 2), (13, 1))
    ]
    by_id = {message.id: message for message in messages}

    async def fetch(_guild, _channel_id, message_id):
        return by_id.get(message_id)

    monkeypatch.setattr(cog, "_fetch_message", fetch)
    monkeypatch.setattr(cog, "_retroactive_cleanup", AsyncMock())
    monkeypatch.setattr(cog, "_notify_user", AsyncMock())
    monkeypatch.setattr(cog, "_post_incident", AsyncMock(return_value=False))
    monkeypatch.setattr(cog, "_refresh_panel", AsyncMock())

    for message in messages:
        await cog.on_message(message)

    assert [message.deleted for message in messages] == [1, 1, 1]
    assert await cog.store.get_quarantine(123, 456) is None
    incident = (await cog.store.list_open_incidents(123))[0]
    assert incident["containment_status"] == "FAILED"
    cog._notify_user.assert_not_awaited()


@pytest.mark.asyncio
async def test_account_shield_requires_content_intent_and_admin_activation(service_bundle) -> None:
    services = SimpleNamespace(**service_bundle)
    bot = SimpleNamespace(
        services=services,
        check_mode=True,
        intents=SimpleNamespace(message_content=False),
        add_view=lambda view, **kwargs: None,
    )
    cog = ShieldSystem(bot)
    bot.check_mode = False
    guild = SimpleNamespace(id=123)
    author = SimpleNamespace(id=456, bot=False)
    messages = [
        FakeMessage(guild, author, index, index, "https://scam.example/oferta")
        for index in range(1, 5)
    ]
    for message in messages:
        await cog.on_message(message)
    assert not await cog.store.list_open_incidents(123)
    assert all(message.deleted == 0 for message in messages)


@pytest.mark.asyncio
async def test_coordinated_raid_cleans_cross_user_copies_without_account_shield(
    service_bundle, monkeypatch
) -> None:
    services = SimpleNamespace(**service_bundle)
    bot = SimpleNamespace(
        services=services,
        check_mode=True,
        intents=SimpleNamespace(message_content=True),
        add_view=lambda view, **kwargs: None,
    )
    cog = ShieldSystem(bot)
    bot.check_mode = False
    guild = SimpleNamespace(id=123)
    content = "Veja https://scam.example/promocao agora"
    messages = [
        FakeMessage(
            guild, SimpleNamespace(id=100 + index, bot=False), index % 2 + 1, index, content
        )
        for index in range(1, 4)
    ]
    by_id = {message.id: message for message in messages}

    async def fetch(_guild, _channel_id, message_id):
        return by_id.get(message_id)

    monkeypatch.setattr(cog, "_fetch_message", fetch)
    monkeypatch.setattr(cog, "_post_incident", AsyncMock())
    monkeypatch.setattr(cog, "_refresh_panel", AsyncMock())
    monkeypatch.setattr(cog, "_central", AsyncMock(return_value=None))

    for message in messages:
        await cog.on_message(message)
    assert [message.deleted for message in messages] == [1, 1, 1]
    incidents = await cog.store.list_open_incidents(123)
    assert len(incidents) == 1
    assert incidents[0]["kind"] == "RAID"
    assert incidents[0]["containment_status"] == "APPLIED"
    assert incidents[0]["removed_count"] == 3
    evidence = await cog.store.list_evidence(int(incidents[0]["id"]))
    assert {row["user_id"] for row in evidence} == {101, 102, 103}
    raid = await cog.store.get_raid_state(123)
    assert raid is not None and raid["active"] == 1

    await cog._activate_raid(guild, reason="coordinated_spam", actor_id=None)
    assert len(await cog.store.list_open_incidents(123)) == 1


@pytest.mark.asyncio
async def test_security_central_rejects_member_with_individual_rbac_deny(
    service_bundle,
) -> None:
    services = SimpleNamespace(**service_bundle)
    services.permissions.has = AsyncMock(return_value=False)
    bot = SimpleNamespace(
        services=services,
        check_mode=True,
        intents=SimpleNamespace(message_content=False),
        add_view=lambda view, **kwargs: None,
    )
    cog = ShieldSystem(bot)
    everyone = SimpleNamespace(id=123, managed=False)
    command = SimpleNamespace(id=456, managed=False)
    reader = SimpleNamespace(id=789)
    bot_member = SimpleNamespace(id=999, roles=[])
    guild = SimpleNamespace(
        id=123,
        default_role=everyone,
        roles=[everyone, command],
        members=[reader],
        me=bot_member,
        chunked=True,
    )
    channel = SimpleNamespace(
        guild=guild,
        permissions_for=lambda target: SimpleNamespace(view_channel=target is not everyone),
        overwrites={},
    )

    assert not await cog._central_is_private(guild, channel, [command])
    services.permissions.has.assert_awaited_once_with(reader, "security.manage")

    services.permissions.has.return_value = True
    assert await cog._central_is_private(guild, channel, [command])
    guild.chunked = False
    assert not await cog._central_is_private(guild, channel, [command])


def test_tuning_modal_keeps_current_values_when_opened() -> None:
    config = {
        "shield_account_window_seconds": 35,
        "shield_account_message_threshold": 4,
        "shield_account_cross_channel_threshold": 3,
        "shield_account_risk_threshold": 87,
        "shield_raid_join_threshold": 14,
    }
    modal = ShieldTuneModal(SimpleNamespace(), config)
    assert [field.default for field in modal.children] == ["35", "4", "3", "87", "14"]


@pytest.mark.asyncio
async def test_modal_failure_acknowledges_interaction() -> None:
    config = {
        "shield_account_window_seconds": 20,
        "shield_account_message_threshold": 3,
        "shield_account_cross_channel_threshold": 2,
        "shield_account_risk_threshold": 75,
        "shield_raid_join_threshold": 10,
    }
    controller = SimpleNamespace(handle_tuning_modal=AsyncMock(side_effect=RuntimeError("db")))
    modal = ShieldTuneModal(controller, config)
    interaction = SimpleNamespace(
        response=SimpleNamespace(is_done=lambda: True),
        followup=SimpleNamespace(send=AsyncMock()),
    )
    await modal.on_submit(interaction)
    interaction.followup.send.assert_awaited_once()


@pytest.mark.asyncio
async def test_policy_modal_persists_bounded_actions_with_authorization(
    service_bundle, monkeypatch
) -> None:
    services = SimpleNamespace(**service_bundle)
    services.permissions.has = AsyncMock(return_value=True)
    bot = SimpleNamespace(
        services=services,
        check_mode=True,
        intents=SimpleNamespace(message_content=False),
        add_view=lambda view, **kwargs: None,
    )
    cog = ShieldSystem(bot)
    monkeypatch.setattr(cog, "_refresh_panel", AsyncMock())
    user = MagicMock(spec=discord.Member)
    user.id = 456
    interaction = SimpleNamespace(
        guild=SimpleNamespace(id=123),
        user=user,
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )
    modal = SimpleNamespace(
        observation=SimpleNamespace(value="48"),
        new_account=SimpleNamespace(value="24"),
        duration=SimpleNamespace(value="30"),
        links=SimpleNamespace(value="1"),
        attachments=SimpleNamespace(value="0"),
    )
    await cog.handle_policy_modal(interaction, modal)
    assert await services.settings.get(123, "shield_account_observation_hours") == 48
    assert await services.settings.get(123, "shield_raid_mode_minutes") == 30
    assert await services.settings.get(123, "shield_raid_block_new_account_links") is True
    assert await services.settings.get(123, "shield_raid_block_new_account_attachments") is False
    services.permissions.has.assert_awaited_once_with(user, "security.manage")

    config = await cog._config(123)
    view = ShieldPolicyModal(cog, config)
    assert [field.default for field in view.children] == ["48", "24", "30", "1", "0"]


@pytest.mark.asyncio
async def test_quarantined_admin_cannot_operate_security_panel(service_bundle, monkeypatch) -> None:
    services = SimpleNamespace(**service_bundle)
    services.permissions.has = AsyncMock(return_value=True)
    bot = SimpleNamespace(
        services=services,
        check_mode=True,
        intents=SimpleNamespace(message_content=False),
        add_view=lambda view, **kwargs: None,
    )
    cog = ShieldSystem(bot)
    monkeypatch.setattr(cog, "_quarantine", AsyncMock(return_value={"released_at": None}))
    user = MagicMock(spec=discord.Member)
    user.id = 456
    interaction = SimpleNamespace(
        guild=SimpleNamespace(id=123),
        user=user,
        response=SimpleNamespace(send_message=AsyncMock(), is_done=lambda: False),
    )
    await cog.handle_action(interaction, "raid_toggle")
    interaction.response.send_message.assert_awaited_once()
    services.permissions.has.assert_not_awaited()


@pytest.mark.asyncio
async def test_release_keeps_incident_open_if_discord_timeout_cannot_be_removed(
    service_bundle,
) -> None:
    services = SimpleNamespace(**service_bundle)
    bot = SimpleNamespace(
        services=services,
        check_mode=True,
        intents=SimpleNamespace(message_content=False),
        add_view=lambda view, **kwargs: None,
    )
    cog = ShieldSystem(bot)
    incident = await cog.store.open_incident(
        123, 789, severity="HIGH", score=80, signals=("cross_channel",), fingerprint={}
    )
    await cog.store.activate_quarantine(123, 789, incident_id=int(incident["id"]))
    member = SimpleNamespace(timeout=AsyncMock(side_effect=discord.DiscordException("denied")))
    guild = SimpleNamespace(id=123, get_member=lambda user_id: member)

    result = await cog._release(guild, 456, incident, "release")

    assert "não concluída" in result
    assert (await cog.store.get_incident(int(incident["id"])))["status"] == "OPEN"
    quarantine = await cog.store.get_quarantine(123, 789)
    assert quarantine is not None and quarantine["released_at"] is None


@pytest.mark.asyncio
async def test_release_resolves_case_and_starts_observation_after_discord_success(
    service_bundle, monkeypatch
) -> None:
    services = SimpleNamespace(**service_bundle)
    bot = SimpleNamespace(
        services=services,
        check_mode=True,
        intents=SimpleNamespace(message_content=False),
        add_view=lambda view, **kwargs: None,
    )
    cog = ShieldSystem(bot)
    incident = await cog.store.open_incident(
        123, 789, severity="HIGH", score=80, signals=("cross_channel",), fingerprint={}
    )
    await cog.store.activate_quarantine(123, 789, incident_id=int(incident["id"]))
    member = SimpleNamespace(timeout=AsyncMock())
    guild = SimpleNamespace(id=123, get_member=lambda user_id: member)
    monkeypatch.setattr(cog, "_finish_incident", AsyncMock())
    monkeypatch.setattr(cog, "_refresh_panel", AsyncMock())

    result = await cog._release(guild, 456, incident, "false_positive")

    assert "Conta liberada" in result
    member.timeout.assert_awaited_once()
    resolved = await cog.store.get_incident(int(incident["id"]))
    assert resolved["status"] == "RESOLVED"
    assert resolved["resolution"] == "FALSE_POSITIVE"
    quarantine = await cog.store.get_quarantine(123, 789)
    assert quarantine is not None and quarantine["released_at"] is not None
    assert quarantine["observation_until"] > quarantine["released_at"]


@pytest.mark.asyncio
async def test_repeated_raid_card_updates_are_bounded_before_privacy_scan(
    service_bundle, monkeypatch
) -> None:
    services = SimpleNamespace(**service_bundle)
    bot = SimpleNamespace(
        services=services,
        check_mode=True,
        intents=SimpleNamespace(message_content=False),
        add_view=lambda view, **kwargs: None,
    )
    cog = ShieldSystem(bot)
    guild = SimpleNamespace(id=123)
    monkeypatch.setattr(cog.store, "get_incident", AsyncMock(return_value={"card_message_id": 456}))
    central = AsyncMock()
    monkeypatch.setattr(cog, "_central", central)
    cog._card_refresh_at[789] = utc_now_ms()

    await cog._post_incident(guild, 789)

    central.assert_not_awaited()


@pytest.mark.asyncio
async def test_card_publication_serializes_same_incident(service_bundle, monkeypatch) -> None:
    services = SimpleNamespace(**service_bundle)
    bot = SimpleNamespace(
        services=services,
        check_mode=True,
        intents=SimpleNamespace(message_content=False),
        add_view=lambda view, **kwargs: None,
    )
    cog = ShieldSystem(bot)
    active = 0
    highest = 0

    async def post(_guild, _incident_id, *, force=False):
        nonlocal active, highest
        active += 1
        highest = max(highest, active)
        await asyncio.sleep(0)
        active -= 1

    monkeypatch.setattr(cog, "_post_incident_locked", post)
    await asyncio.gather(
        cog._post_incident(SimpleNamespace(id=123), 789),
        cog._post_incident(SimpleNamespace(id=123), 789),
    )
    assert highest == 1
