from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import aiosqlite
import pytest

from choque.member_access import MemberAccessService, describe_duration
from cogs.member_access_system import MemberAccessSystem, build_access_embed

NOW = 1_700_000_000_000
GUILD_ID = 123
MEMBER_ID = 456


class FakeDatabase:
    def __init__(self, connection: aiosqlite.Connection) -> None:
        self.connection = connection

    @asynccontextmanager
    async def transaction(self):
        await self.connection.execute("BEGIN IMMEDIATE")
        try:
            yield self.connection
        except Exception:
            await self.connection.rollback()
            raise
        else:
            await self.connection.commit()


@pytest.fixture
async def database():
    connection = await aiosqlite.connect(":memory:")
    connection.row_factory = aiosqlite.Row
    await connection.execute(
        """CREATE TABLE guild_member_visits (
            guild_id INTEGER NOT NULL,
            discord_id INTEGER NOT NULL,
            visit_count INTEGER NOT NULL DEFAULT 0,
            first_joined_at INTEGER,
            last_joined_at INTEGER,
            last_left_at INTEGER,
            last_username TEXT NOT NULL,
            updated_at INTEGER NOT NULL,
            PRIMARY KEY (guild_id, discord_id)
        )"""
    )
    await connection.commit()
    yield FakeDatabase(connection)
    await connection.close()


@pytest.mark.asyncio
async def test_visit_history_counts_reentry_and_ignores_duplicate_gateway_events(database):
    clock = SimpleNamespace(value=NOW)
    service = MemberAccessService(database, clock=lambda: clock.value)
    first = await service.joined(GUILD_ID, MEMBER_ID, "Original", NOW - 60_000)
    assert first is not None and first.visit_count == 1 and not first.is_reentry
    assert await service.joined(GUILD_ID, MEMBER_ID, "Original", NOW - 60_000) is None

    clock.value += 60_000
    left = await service.left(GUILD_ID, MEMBER_ID, "Original", NOW - 60_000)
    assert left is not None and left.stay_ms == 120_000
    assert await service.left(GUILD_ID, MEMBER_ID, "Original", NOW - 60_000) is None

    clock.value += 60_000
    second = await service.joined(GUILD_ID, MEMBER_ID, "Renamed", clock.value)
    assert second is not None and second.visit_count == 2 and second.is_reentry
    assert second.first_joined_at == NOW - 60_000
    assert second.previous_left_at == NOW + 60_000
    row = await database.connection.execute_fetchall(
        "SELECT * FROM guild_member_visits WHERE guild_id=? AND discord_id=?",
        (GUILD_ID, MEMBER_ID),
    )
    assert len(row) == 1
    assert row[0]["last_username"] == "Renamed"
    assert row[0]["last_left_at"] is None


@pytest.mark.asyncio
async def test_new_discord_join_time_recovers_reentry_when_leave_event_was_missed(database):
    service = MemberAccessService(database, clock=lambda: NOW)
    first = await service.joined(GUILD_ID, MEMBER_ID, "First", NOW - 60_000)
    second = await service.joined(GUILD_ID, MEMBER_ID, "Second", NOW)
    assert first is not None
    assert second is not None and second.visit_count == 2 and second.is_reentry


@pytest.mark.asyncio
async def test_departure_without_known_join_does_not_invent_history(database):
    service = MemberAccessService(database, clock=lambda: NOW)
    left = await service.left(GUILD_ID, MEMBER_ID, "Unknown", None)
    assert left is not None
    assert left.visit_count == 1
    assert left.last_joined_at is None
    assert left.stay_ms is None
    assert await service.left(GUILD_ID, MEMBER_ID, "Unknown", None) is None


class FakeChannel:
    def __init__(self) -> None:
        self.sent = []

    async def send(self, **kwargs):
        self.sent.append(kwargs)


class FakeSettings:
    def __init__(self, values):
        self.values = values

    async def get(self, guild_id, key):
        assert guild_id == GUILD_ID
        return self.values.get(key)


def fake_member(guild, *, member_id=MEMBER_ID, created_days_ago=3):
    joined_at = datetime.fromtimestamp((NOW - 60_000) / 1000, UTC)
    return SimpleNamespace(
        id=member_id,
        bot=True,
        name="Member_*",
        guild=guild,
        joined_at=joined_at,
        created_at=datetime.fromtimestamp(NOW / 1000, UTC) - timedelta(days=created_days_ago),
        display_avatar=SimpleNamespace(url="https://cdn.discordapp.com/avatar.png"),
    )


def test_compact_embeds_show_identity_timing_counts_and_informative_recency():
    guild = SimpleNamespace(member_count=42)
    member = fake_member(guild)
    from choque.member_access import MemberVisit

    visit = MemberVisit(
        GUILD_ID,
        MEMBER_ID,
        2,
        NOW - 500_000,
        NOW - 60_000,
        NOW,
        member.name,
        previous_left_at=NOW - 120_000,
    )
    entry = build_access_embed(member, visit, joined=True, observed_at=NOW)
    departure = build_access_embed(member, visit, joined=False, observed_at=NOW)
    assert entry.color.value == 0x444B54
    assert entry.thumbnail.url == "https://cdn.discordapp.com/avatar.png"
    assert f"<@{MEMBER_ID}>" in entry.description
    assert str(MEMBER_ID) in entry.description
    fields = {field.name: field.value for field in entry.fields}
    assert "Conta recente (informativo)" in fields["Conta criada"]
    assert fields["Total de membros"] == "42"
    assert fields["Passagens"] == "2" and fields["Reentrada"] == "Sim"
    assert fields["Última saída"].startswith("<t:")
    exit_fields = {field.name: field.value for field in departure.fields}
    assert exit_fields["Permanência"] == "1 min"
    assert exit_fields["Saída"].startswith("<t:")
    assert describe_duration(None) == "Indisponível"


@pytest.mark.asyncio
async def test_cog_sends_public_notices_for_all_members_without_dm(database):
    entry_channel = FakeChannel()
    exit_channel = FakeChannel()
    channels = {10: entry_channel, 20: exit_channel}
    guild = SimpleNamespace(id=GUILD_ID, member_count=10, get_channel=channels.get)
    member = fake_member(guild)
    settings = FakeSettings({"member_entry_channel_id": 10, "member_exit_channel_id": 20})
    bot = SimpleNamespace(
        check_mode=False,
        services=SimpleNamespace(database=database, settings=settings),
    )
    cog = MemberAccessSystem(bot)
    cog.history = MemberAccessService(database, clock=lambda: NOW)
    await cog.on_member_join(member)
    await cog.on_member_join(member)
    guild.member_count = 9
    await cog.on_member_remove(member)
    await cog.on_member_remove(member)
    assert len(entry_channel.sent) == len(exit_channel.sent) == 1
    assert entry_channel.sent[0]["allowed_mentions"].everyone is False
    assert exit_channel.sent[0]["embed"].title == "Saída do servidor"
    assert not hasattr(member, "send")


@pytest.mark.asyncio
async def test_cog_persists_history_when_destination_is_unavailable(database):
    guild = SimpleNamespace(id=GUILD_ID, member_count=None, get_channel=lambda _id: None)
    member = fake_member(guild)
    settings = FakeSettings({"member_entry_channel_id": 10})
    bot = SimpleNamespace(
        check_mode=False,
        services=SimpleNamespace(database=database, settings=settings),
    )
    cog = MemberAccessSystem(bot)
    cog.history = MemberAccessService(database, clock=lambda: NOW)
    await cog.on_member_join(member)
    row = await database.connection.execute_fetchall("SELECT visit_count FROM guild_member_visits")
    assert row[0]["visit_count"] == 1
