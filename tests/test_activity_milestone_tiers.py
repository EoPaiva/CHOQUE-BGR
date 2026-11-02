from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from cogs import activity_commands as ui

from .conftest import DISCORD_ID, GUILD_ID


@pytest.mark.parametrize("hours", range(200, 1001, 100))
async def test_tier_threshold_and_persistence_are_cumulative(service_bundle, hours):
    activity = service_bundle["activity"]
    threshold = hours * 3_600_000
    args = dict(milestone_key=f"HOURS_{hours}", milestone_hours=hours, threshold_ms=threshold)
    assert (
        await activity.register_milestone_award(
            GUILD_ID, DISCORD_ID, total_ms=threshold - 1, **args
        )
        is None
    )
    award = await activity.register_milestone_award(
        GUILD_ID, DISCORD_ID, total_ms=threshold, **args
    )
    retry = await activity.register_milestone_award(
        GUILD_ID, DISCORD_ID, total_ms=threshold, **args
    )
    assert award["id"] == retry["id"]
    assert award["milestone_hours"] == hours
    assert award["milestone_key"] == f"HOURS_{hours}"


async def test_backfill_visits_every_earned_tier_once_and_creates_all_roles(monkeypatch):
    cog = ui.ActivityCommands.__new__(ui.ActivityCommands)
    cog._milestone_locks = {}
    cog._milestone_channel = AsyncMock(return_value=object())
    cog.services = SimpleNamespace(
        activity=SimpleNamespace(
            milestone_candidates=AsyncMock(
                return_value=[dict(discord_id=12, total_ms=350 * 3_600_000)]
            )
        )
    )
    cog._ensure_milestone_role = AsyncMock(return_value=object())
    cog._recognize_milestone_member = AsyncMock(return_value=True)
    delay = AsyncMock()
    monkeypatch.setattr(ui.asyncio, "sleep", delay)
    assert await cog.reconcile_milestone_awards(SimpleNamespace(id=GUILD_ID)) == 3
    assert [c.kwargs["hours"] for c in cog._ensure_milestone_role.call_args_list] == list(
        range(100, 1001, 100)
    )
    assert [c.kwargs["hours"] for c in cog._recognize_milestone_member.call_args_list] == [
        100,
        200,
        300,
    ]
    assert delay.await_count == 3


@pytest.mark.parametrize("hours", [100, 200, 1000])
def test_tier_card_has_distinct_identity_and_correct_threshold(hours):
    from choque.config import Branding

    cog = ui.ActivityCommands.__new__(ui.ActivityCommands)
    cog.bot = SimpleNamespace(config=SimpleNamespace(branding=Branding()))
    embed = cog._milestone_embed(
        SimpleNamespace(display_name="Membro", mention="<@12>"),
        total_ms=hours * 3_600_000,
        hours=hours,
    )
    assert embed.footer.text.endswith(f"H{hours}")
    assert any(f"{hours} horas" in f.value for f in embed.fields)
    if hours == 100:
        assert "Constância Operacional" in embed.description


async def test_managed_medal_role_is_never_reused_or_edited():
    cog = ui.ActivityCommands.__new__(ui.ActivityCommands)
    cog.services = SimpleNamespace(
        settings=SimpleNamespace(get=AsyncMock(return_value=77), set=AsyncMock())
    )
    role = SimpleNamespace(
        id=77, managed=True, permissions=SimpleNamespace(value=0), edit=AsyncMock()
    )
    guild = SimpleNamespace(
        id=GUILD_ID,
        me=SimpleNamespace(guild_permissions=SimpleNamespace(manage_roles=True)),
        get_role=lambda _: role,
        roles=[role],
        create_role=AsyncMock(),
    )
    assert await cog._ensure_milestone_role(guild, hours=200) is None
    role.edit.assert_not_awaited()
    guild.create_role.assert_not_awaited()


async def test_backfill_refuses_role_changed_after_preflight():
    cog = ui.ActivityCommands.__new__(ui.ActivityCommands)
    service = SimpleNamespace(
        register_milestone_award=AsyncMock(
            return_value=dict(id=1, status="PENDING", total_ms=720000000)
        ),
        mark_milestone_failure=AsyncMock(),
    )
    cog.services = SimpleNamespace(activity=service)
    cog.bot = SimpleNamespace(user=SimpleNamespace(id=999))
    original = SimpleNamespace(id=77)
    changed = SimpleNamespace(id=77, managed=True)
    member = SimpleNamespace(roles=[], add_roles=AsyncMock())
    guild = SimpleNamespace(
        id=GUILD_ID, get_member=lambda _: member, fetch_roles=AsyncMock(return_value=[changed])
    )
    assert not await cog._recognize_milestone_member(
        guild, DISCORD_ID, hours=200, role=original, total_ms=720000000
    )
    member.add_roles.assert_not_awaited()
    service.mark_milestone_failure.assert_awaited_once()


async def test_history_dedup_distinguishes_tiers_and_scans_beyond_old_limit():
    import discord

    cog = ui.ActivityCommands.__new__(ui.ActivityCommands)
    cog.bot = SimpleNamespace(user=SimpleNamespace(id=999))
    messages = []
    for hours in [100] * 205 + [200]:
        embed = discord.Embed(description=f"<@{DISCORD_ID}>")
        embed.set_footer(text=ui.MILESTONE_FOOTER.replace("H100", f"H{hours}"))
        messages.append(SimpleNamespace(author=SimpleNamespace(id=999), embeds=[embed]))

    async def history(**kwargs):
        assert kwargs["limit"] is None
        for message in messages:
            yield message

    assert (
        await cog._find_existing_milestone_message(
            SimpleNamespace(history=history), DISCORD_ID, hours=200
        )
        is messages[-1]
    )


async def test_failed_history_read_is_not_proof_of_absence():
    import discord

    cog = ui.ActivityCommands.__new__(ui.ActivityCommands)
    cog.bot = SimpleNamespace(user=SimpleNamespace(id=999))

    async def history(**kwargs):
        raise discord.Forbidden(SimpleNamespace(status=403, reason="Forbidden"), "no history")
        yield

    with pytest.raises(discord.Forbidden):
        await cog._find_existing_milestone_message(
            SimpleNamespace(history=history), DISCORD_ID, hours=200
        )


async def test_shift_closed_in_discord2_does_not_create_or_grant_medals():
    from choque.models import ShiftStatus

    cog = ui.ActivityCommands.__new__(ui.ActivityCommands)
    cog.bot = SimpleNamespace(get_guild=lambda _: SimpleNamespace(id=2))
    cog._milestone_channel = AsyncMock(return_value=None)
    cog._recognize_milestone_member = AsyncMock()
    await cog.on_shift_state_change(2, DISCORD_ID, ShiftStatus.CLOSED)
    cog._recognize_milestone_member.assert_not_awaited()
