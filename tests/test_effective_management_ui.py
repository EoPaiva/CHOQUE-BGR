from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from choque.config import Branding
from choque.errors import PermissionDenied
from choque.models import ShiftStatus
from cogs import effective_management_commands
from cogs.effective_management_commands import (
    CommandOverviewView,
    EffectiveMainView,
    EffectiveManagementCommands,
    EffectiveSessionView,
    MemberProfileView,
    build_member_profile_embed,
)

from .conftest import DISCORD_ID, GUILD_ID


@pytest.mark.asyncio
async def test_main_management_view_is_persistent_and_has_stable_actions():
    view = EffectiveMainView()
    assert view.timeout is None
    assert [item.label for item in view.children] == [
        "Ver ranking",
        "Período",
        "Buscar membro",
        "Minha posição",
        "Visão do Comando",
    ]
    custom_ids = [item.custom_id for item in view.children]
    assert all(custom_ids)
    assert len(custom_ids) == len(set(custom_ids))


@pytest.mark.asyncio
async def test_private_sessions_keep_owner_filter_and_page_state_isolated():
    first = EffectiveSessionView(1, "today", "hours_desc", 0, 3)
    second = EffectiveSessionView(2, "30d", "name_asc", 2, 4)

    assert (first.owner_id, first.period, first.sort, first.page) == (
        1,
        "today",
        "hours_desc",
        0,
    )
    assert (second.owner_id, second.period, second.sort, second.page) == (
        2,
        "30d",
        "name_asc",
        2,
    )
    assert first.previous.disabled is True
    assert second.next.disabled is False


@pytest.mark.asyncio
async def test_promotion_action_is_visible_only_to_administrative_profile():
    common = MemberProfileView(1, 2, administrative=False)
    command = MemberProfileView(1, 2, administrative=True)
    common_button = next(item for item in common.children if item.label == "Analisar promoção")
    command_button = next(item for item in command.children if item.label == "Analisar promoção")
    assert common_button.disabled is True
    assert command_button.disabled is False


@pytest.mark.asyncio
async def test_command_attention_view_contains_every_requested_inactivity_filter():
    labels = {item.label for item in CommandOverviewView(DISCORD_ID).children}

    assert labels == {
        "Sem horas hoje",
        "3+ dias",
        "7+ dias",
        "14+ dias",
        "30+ dias",
        "0h em 7 dias",
        "0h em 30 dias",
        "Filtros avançados",
    }


@pytest.mark.asyncio
async def test_shift_service_notifies_original_and_management_listeners(service_bundle):
    shifts = service_bundle["shifts"]
    original = AsyncMock()
    management = AsyncMock()
    shifts.set_state_change_callback(original)
    shifts.add_state_change_callback(management)

    await shifts._notify(GUILD_ID, DISCORD_ID, ShiftStatus.ACTIVE)

    original.assert_awaited_once_with(GUILD_ID, DISCORD_ID, ShiftStatus.ACTIVE)
    management.assert_awaited_once_with(GUILD_ID, DISCORD_ID, ShiftStatus.ACTIVE)


@pytest.mark.asyncio
async def test_public_ranking_acknowledges_before_loading_data(monkeypatch):
    events = []
    actor = SimpleNamespace(id=DISCORD_ID, guild=SimpleNamespace(id=GUILD_ID))

    async def defer(**kwargs):
        events.append(("defer", kwargs))

    async def require(_interaction):
        events.append(("permission", None))
        return actor

    async def build(*_args, **_kwargs):
        events.append(("build", None))
        return discord.Embed(title="Ranking"), 1, 0

    interaction = SimpleNamespace(
        response=SimpleNamespace(defer=defer),
        edit_original_response=AsyncMock(),
    )
    monkeypatch.setattr(effective_management_commands, "require_activity_view", require)
    monkeypatch.setattr(effective_management_commands, "build_ranking_embed", build)
    monkeypatch.setattr(
        effective_management_commands, "get_bot", lambda _interaction: SimpleNamespace()
    )

    await EffectiveMainView().children[0].callback(interaction)

    assert [event[0] for event in events] == ["defer", "permission", "build"]
    interaction.edit_original_response.assert_awaited_once()


@pytest.mark.asyncio
async def test_removing_one_shift_listener_preserves_the_other(service_bundle):
    shifts = service_bundle["shifts"]
    first = AsyncMock()
    second = AsyncMock()
    shifts.add_state_change_callback(first)
    shifts.add_state_change_callback(second)

    shifts.remove_state_change_callback(first)
    await shifts._notify(GUILD_ID, DISCORD_ID, ShiftStatus.CLOSED)

    first.assert_not_awaited()
    second.assert_awaited_once_with(GUILD_ID, DISCORD_ID, ShiftStatus.CLOSED)


@pytest.mark.asyncio
async def test_member_profile_builds_with_public_data_and_ranking_summaries(service_bundle):
    clock = service_bundle["clock"]
    profile = {
        "mta_nick": "Choque_User",
        "rank_name": "Soldado",
        "character_id": "77",
        "last_activity_at": clock.value,
        "joined_at": clock.value,
        "rank_since": clock.value,
    }
    services = SimpleNamespace(
        effective_management=service_bundle["effective_management"],
        settings=service_bundle["settings"],
        career=SimpleNamespace(
            career_summary=AsyncMock(
                return_value={
                    "profile": profile,
                    "valid_hours_ms": 0,
                    "next_progression": None,
                }
            )
        ),
        personnel=SimpleNamespace(career_history=AsyncMock(return_value=[])),
    )
    bot = SimpleNamespace(
        services=services,
        config=SimpleNamespace(branding=Branding()),
    )

    embed = await build_member_profile_embed(
        bot, SimpleNamespace(id=GUILD_ID), DISCORD_ID, administrative=False
    )

    assert embed.title == "👤 Ficha do membro • Choque_User"
    assert any("Esta semana" in field.value for field in embed.fields)


@pytest.mark.asyncio
async def test_command_data_requires_existing_activity_manage_permission(monkeypatch):
    actor = SimpleNamespace(id=DISCORD_ID)
    interaction = SimpleNamespace()
    monkeypatch.setattr(
        effective_management_commands,
        "require_activity_view",
        AsyncMock(return_value=actor),
    )
    monkeypatch.setattr(
        effective_management_commands,
        "get_bot",
        lambda _interaction: SimpleNamespace(
            services=SimpleNamespace(
                permissions=SimpleNamespace(has=AsyncMock(return_value=False))
            )
        ),
    )

    with pytest.raises(PermissionDenied, match="exclusiva do comando"):
        await effective_management_commands.require_activity_admin(interaction)


@pytest.mark.asyncio
async def test_panel_edits_the_canonical_message_instead_of_creating_another(monkeypatch):
    message = SimpleNamespace(id=700, edit=AsyncMock())
    channel = SimpleNamespace(id=600, fetch_message=AsyncMock(return_value=message), send=AsyncMock())
    settings = SimpleNamespace(
        get_panel=AsyncMock(return_value={"channel_id": 600, "message_id": 700}),
        upsert_panel=AsyncMock(),
        set=AsyncMock(),
    )
    cog = object.__new__(EffectiveManagementCommands)
    cog.bot = SimpleNamespace(config=SimpleNamespace(branding=Branding()))
    cog.services = SimpleNamespace(settings=settings)
    cog._panel_lock = __import__("asyncio").Lock()
    monkeypatch.setattr(cog, "_target_channel", AsyncMock(return_value=channel))
    monkeypatch.setattr(
        "cogs.effective_management_commands.build_ranking_embed",
        AsyncMock(return_value=(discord.Embed(title="Painel"), 1, 0)),
    )
    guild = SimpleNamespace(id=GUILD_ID)

    result = await cog.publish_or_refresh(guild)

    assert result is message
    channel.fetch_message.assert_awaited_once_with(700)
    message.edit.assert_awaited_once()
    channel.send.assert_not_awaited()
    settings.upsert_panel.assert_awaited_once_with(GUILD_ID, "EFFECTIVE_MANAGEMENT", 600, 700)


@pytest.mark.asyncio
async def test_deleted_panel_is_recreated_and_new_id_is_saved(monkeypatch):
    response = MagicMock(status=404, reason="Not Found")
    replacement = SimpleNamespace(id=701)
    channel = SimpleNamespace(
        id=600,
        fetch_message=AsyncMock(side_effect=discord.NotFound(response, "missing")),
        send=AsyncMock(return_value=replacement),
    )
    settings = SimpleNamespace(
        get_panel=AsyncMock(return_value={"channel_id": 600, "message_id": 700}),
        upsert_panel=AsyncMock(),
        set=AsyncMock(),
    )
    cog = object.__new__(EffectiveManagementCommands)
    cog.bot = SimpleNamespace(config=SimpleNamespace(branding=Branding()))
    cog.services = SimpleNamespace(settings=settings)
    cog._panel_lock = __import__("asyncio").Lock()
    monkeypatch.setattr(cog, "_target_channel", AsyncMock(return_value=channel))
    monkeypatch.setattr(
        "cogs.effective_management_commands.build_ranking_embed",
        AsyncMock(return_value=(discord.Embed(title="Painel"), 1, 0)),
    )
    guild = SimpleNamespace(id=GUILD_ID)

    result = await cog.publish_or_refresh(guild)

    assert result is replacement
    channel.send.assert_awaited_once()
    settings.upsert_panel.assert_awaited_once_with(GUILD_ID, "EFFECTIVE_MANAGEMENT", 600, 701)
    settings.set.assert_awaited_once_with(
        GUILD_ID, "effective_management_panel_channel_id", 600, None
    )
