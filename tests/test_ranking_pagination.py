import re
from types import SimpleNamespace

import pytest

from choque.config import Branding
from choque.errors import PermissionDenied, ValidationError
from cogs.personnel_commands import RankingPeriodView

from .conftest import DISCORD_ID, GUILD_ID
from .test_effective_management import add_member


def interaction(bot, *, user_id=900, guild_id=GUILD_ID):
    payloads = []
    events = []

    async def capture(**payload):
        payloads.append(payload)

    async def defer(**kwargs):
        events.append("defer")

    return SimpleNamespace(
        client=bot,
        guild=SimpleNamespace(id=guild_id),
        user=SimpleNamespace(id=user_id),
        response=SimpleNamespace(send_message=capture, defer=defer),
        followup=SimpleNamespace(send=capture),
        edit_original_response=capture,
        payloads=payloads,
        events=events,
    )


@pytest.mark.asyncio
async def test_ranking_reaches_fiftieth_member_without_duplicates_or_oversized_embeds(
    service_bundle,
):
    database = service_bundle["database"]
    await database.execute("UPDATE members SET mta_nick='Zulu' WHERE discord_id=?", (DISCORD_ID,))
    for index in range(1, 56):
        await add_member(database, 800_000 + index, f"Membro_{index:03d}", str(1000 + index))
    bot = SimpleNamespace(
        services=SimpleNamespace(**service_bundle),
        config=SimpleNamespace(branding=Branding()),
    )
    current = interaction(bot)
    await RankingPeriodView().show(current, "total")
    mentions = []
    for page in range(5):
        payload = current.payloads[-1]
        embed = payload["embed"]
        assert len(embed.description) <= 4096
        assert len(embed) <= 6000
        mentions.extend(re.findall(r"<@(\d+)>", embed.description))
        view = payload["view"]
        assert view.previous.disabled is (page == 0)
        assert view.next.disabled is (page == 4)
        assert f"Página {page + 1}/5" in embed.footer.text
        if page < 4:
            current = interaction(bot)
            await view.next.callback(current)
    assert mentions == [str(800_000 + index) for index in range(1, 51)]
    assert "`41`" in embed.description
    assert current.events == ["defer"]
    previous = interaction(bot)
    await view.previous.callback(previous)
    assert "`31`" in previous.payloads[-1]["embed"].description


@pytest.mark.asyncio
async def test_ranking_navigation_rechecks_owner_guild_and_module(service_bundle):
    bot = SimpleNamespace(
        services=SimpleNamespace(**service_bundle), config=SimpleNamespace(branding=Branding())
    )
    current = interaction(bot)
    await RankingPeriodView().show(current, "week")
    view = current.payloads[-1]["view"]
    with pytest.raises(PermissionDenied):
        await view.next.callback(interaction(bot, user_id=901))
    with pytest.raises(PermissionDenied):
        await view.next.callback(interaction(bot, guild_id=999))
    await service_bundle["settings"].set(GUILD_ID, "module_flags", {"RANKING": False}, 900)
    with pytest.raises(ValidationError):
        await view.next.callback(interaction(bot))


@pytest.mark.asyncio
async def test_empty_ranking_has_one_page_and_disabled_navigation(service_bundle):
    await service_bundle["database"].execute("UPDATE members SET status='DISMISSED'")
    bot = SimpleNamespace(
        services=SimpleNamespace(**service_bundle), config=SimpleNamespace(branding=Branding())
    )
    current = interaction(bot)
    await RankingPeriodView().show(current, "today")
    payload = current.payloads[-1]
    assert "Nenhum membro" in payload["embed"].description
    assert payload["view"].next.disabled
    assert payload["view"].previous.disabled
