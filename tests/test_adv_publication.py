from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

import discord
import pytest

from choque.config import Branding
from choque.errors import ValidationError
from cogs.adv_publication import AdvPublisher, adv_marker, build_adv_message
from cogs.discipline_commands import DisciplineCommands
from tests.conftest import DISCORD_ID, GUILD_ID


def http_error(cls=discord.Forbidden):
    return cls(SimpleNamespace(status=403 if cls is discord.Forbidden else 404, reason="test"), "test")


class Message:
    def __init__(self, channel, message_id, **kwargs):
        self.channel = channel
        self.id = message_id
        self.author = SimpleNamespace(id=999)
        self.created_at = datetime.fromtimestamp(channel.clock() / 1000, UTC)
        self.pinned = False
        self.jump_url = f"https://discord.com/channels/{GUILD_ID}/{channel.id}/{self.id}"
        self.content = kwargs.get("content")
        self.embeds = [kwargs["embed"]] if kwargs.get("embed") else []
        self.edits = []

    async def edit(self, **kwargs):
        self.edits.append(kwargs)
        if "content" in kwargs:
            self.content = kwargs["content"]
        if "embed" in kwargs:
            self.embeds = [kwargs["embed"]]
        if "embeds" in kwargs:
            self.embeds = kwargs["embeds"]
        return self

    async def pin(self, **kwargs):
        self.pinned = True


class Channel:
    def __init__(self, clock, channel_id=1234):
        self.clock = clock
        self.id = channel_id
        self.mention = f"<#{self.id}>"
        self.messages = {}
        self.sent = []
        self.fetch_error = None
        self.lose_ack = False
        self.history_error = None
        self.counter = 100

    async def fetch_message(self, message_id):
        if self.fetch_error:
            raise self.fetch_error
        if message_id not in self.messages:
            raise http_error(discord.NotFound)
        return self.messages[message_id]

    async def send(self, **kwargs):
        self.counter += 1
        message = Message(self, self.counter, **kwargs)
        self.messages[message.id] = message
        self.sent.append(kwargs)
        if self.lose_ack:
            self.lose_ack = False
            raise OSError("Response lost after Discord accepted the message")
        return message

    async def history(self, *, limit, after=None, oldest_first=False):
        if self.history_error:
            raise self.history_error
        messages = sorted(self.messages.values(), key=lambda m: m.id, reverse=not oldest_first)
        if after:
            messages = [m for m in messages if m.created_at > after]
        for message in messages[:limit] if limit is not None else messages:
            yield message


def environment(bundle):
    channel = Channel(bundle["clock"])
    guild = SimpleNamespace(id=GUILD_ID, get_channel=lambda channel_id: channel if channel_id == channel.id else None)
    bot = SimpleNamespace(config=SimpleNamespace(branding=Branding()),
                          user=SimpleNamespace(id=999), services=SimpleNamespace(**bundle))
    cog = object.__new__(DisciplineCommands)
    cog.bot = bot
    cog.services = bot.services
    cog._adv_panel_lock = asyncio.Lock()
    return bot, cog, guild, channel


async def warning(bundle, **kwargs):
    result = await bundle["discipline"].apply_warning(
        GUILD_ID, DISCORD_ID, 900, "GRAVE", kwargs.pop("reason", "Conduta incompatível em serviço"),
        duration_days=kwargs.pop("duration_days", 7), **kwargs,
    )
    return int(result["punishment_id"])


async def row_for(bundle, punishment_id):
    return dict(await bundle["database"].fetchone(
        "SELECT p.*,m.mta_nick FROM punishments p JOIN members m ON m.id=p.member_id WHERE p.id=?",
        (punishment_id,),
    ))


@pytest.mark.asyncio
async def test_one_card_each_name_mention_and_no_private_fields(service_bundle):
    first = await warning(service_bundle, evidence_url="https://private.example/proof", observation="INTERNAL ONLY")
    second = await warning(service_bundle)
    bot, cog, guild, channel = environment(service_bundle)
    await cog.publish_adv_dashboard(guild, channel)
    states = await service_bundle["database"].fetchall("SELECT * FROM discipline_adv_messages ORDER BY punishment_id")
    assert [r["punishment_id"] for r in states] == [first, second]
    for state in states:
        card = channel.messages[state["message_id"]]
        assert f"<@{DISCORD_ID}>" in card.content
        assert "Choque\\_User" in card.content
        embed = card.embeds[0]
        assert str(state["punishment_id"]) in embed.title
        assert all("<@" not in f.name for f in embed.fields)
        assert "private.example" not in str(embed.to_dict())
        assert "INTERNAL ONLY" not in str(embed.to_dict())
        assert "EM VIGOR" in embed.description
        assert "Disciplina, hierarquia e responsabilidade" in embed.description
    assert all(s["allowed_mentions"].to_dict() == {"parse": []} for s in channel.sent)


@pytest.mark.asyncio
async def test_restart_concurrent_refresh_and_new_warning_keep_message_ids(service_bundle):
    first = await warning(service_bundle)
    bot, cog, guild, channel = environment(service_bundle)
    await asyncio.gather(*(cog.publish_adv_dashboard(guild, channel) for _ in range(3)))
    state = await service_bundle["database"].fetchone("SELECT * FROM discipline_adv_messages")
    original_id = state["message_id"]
    assert len(channel.sent) == 2  # one ADV and the index
    assert channel.messages[original_id].edits == []
    await warning(service_bundle)
    await AdvPublisher(bot).publish(guild, channel)  # new publisher after restart
    assert len(channel.sent) == 3
    state = await service_bundle["database"].fetchone(
        "SELECT message_id FROM discipline_adv_messages WHERE punishment_id=?", (first,),
    )
    assert state[0] == original_id


@pytest.mark.asyncio
@pytest.mark.parametrize("terminal", ["EXPIRED", "FULFILLED", "REVOKED"])
async def test_terminal_state_edits_same_card_and_preserves_punishment(service_bundle, terminal):
    pid = await warning(service_bundle, duration_days=1)
    bot, cog, guild, channel = environment(service_bundle)
    await cog.publish_adv_dashboard(guild, channel)
    state = await service_bundle["database"].fetchone("SELECT * FROM discipline_adv_messages")
    if terminal == "EXPIRED":
        service_bundle["clock"].advance(86_400_001)
        await service_bundle["discipline"].expire_due_warnings(GUILD_ID)
    elif terminal == "FULFILLED":
        await service_bundle["discipline"].fulfill_warning(GUILD_ID, pid, 900, "Cumprimento confirmado")
    else:
        await service_bundle["personnel"].revoke_punishment(GUILD_ID, pid, 900, "Revisão confirmada")
    await cog.publish_adv_dashboard(guild, channel)
    await cog.publish_adv_dashboard(guild, channel)
    updated = await service_bundle["database"].fetchone("SELECT * FROM discipline_adv_messages")
    assert updated["message_id"] == state["message_id"]
    assert updated["rendered_status"] == terminal
    assert len(channel.sent) == 2
    assert len(channel.messages[state["message_id"]].edits) == 1
    assert "EM VIGOR" not in channel.messages[state["message_id"]].embeds[0].description
    assert (await service_bundle["database"].fetchone("SELECT status FROM punishments WHERE id=?", (pid,)))[0] == terminal


@pytest.mark.asyncio
async def test_send_accepted_before_lost_ack_recovers_without_duplicate(service_bundle):
    pid = await warning(service_bundle)
    bot, cog, guild, channel = environment(service_bundle)
    publisher = AdvPublisher(bot)
    row = await row_for(service_bundle, pid)
    channel.lose_ack = True
    with pytest.raises(OSError):
        await publisher._publish_warning(guild, channel, row)
    assert len(channel.sent) == 1
    await AdvPublisher(bot)._publish_warning(guild, channel, row)
    assert len(channel.sent) == 1
    state = await service_bundle["database"].fetchone("SELECT * FROM discipline_adv_messages")
    assert state["message_id"] == next(iter(channel.messages))


@pytest.mark.asyncio
async def test_commit_failure_after_send_recovers_from_durable_attempt(service_bundle, monkeypatch):
    pid = await warning(service_bundle)
    bot, cog, guild, channel = environment(service_bundle)
    original = service_bundle["database"].execute
    async def fail_commit(sql, *args, **kwargs):
        if "SET message_id=?,rendered_status" in sql:
            raise RuntimeError("database temporarily unavailable")
        return await original(sql, *args, **kwargs)
    monkeypatch.setattr(service_bundle["database"], "execute", fail_commit)
    with pytest.raises(RuntimeError):
        await AdvPublisher(bot)._publish_warning(guild, channel, await row_for(service_bundle, pid))
    monkeypatch.setattr(service_bundle["database"], "execute", original)
    await cog.publish_adv_dashboard(guild, channel)
    assert len(channel.sent) == 2  # one ADV and one index


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", [http_error(), OSError("network")])
async def test_fetch_failure_never_creates_replacement(service_bundle, failure):
    pid = await warning(service_bundle)
    bot, cog, guild, channel = environment(service_bundle)
    await cog.publish_adv_dashboard(guild, channel)
    channel.fetch_error = failure
    with pytest.raises(type(failure)):
        await AdvPublisher(bot)._publish_warning(guild, channel, await row_for(service_bundle, pid))
    assert len(channel.sent) == 2


@pytest.mark.asyncio
async def test_deleted_card_is_replaced_once(service_bundle):
    await warning(service_bundle)
    bot, cog, guild, channel = environment(service_bundle)
    await cog.publish_adv_dashboard(guild, channel)
    state = await service_bundle["database"].fetchone("SELECT * FROM discipline_adv_messages")
    del channel.messages[state["message_id"]]
    await cog.publish_adv_dashboard(guild, channel)
    await cog.publish_adv_dashboard(guild, channel)
    assert len(channel.sent) == 3
    updated = await service_bundle["database"].fetchone("SELECT * FROM discipline_adv_messages")
    assert updated["message_id"] != state["message_id"]


@pytest.mark.asyncio
async def test_never_overwrites_foreign_author(service_bundle):
    pid = await warning(service_bundle)
    bot, cog, guild, channel = environment(service_bundle)
    await cog.publish_adv_dashboard(guild, channel)
    state = await service_bundle["database"].fetchone("SELECT * FROM discipline_adv_messages")
    channel.messages[state["message_id"]].author.id = 777
    with pytest.raises(ValidationError):
        await AdvPublisher(bot)._publish_warning(guild, channel, await row_for(service_bundle, pid))
    assert len(channel.sent) == 2


@pytest.mark.asyncio
async def test_legacy_grouped_pages_become_index_without_deleting_messages(service_bundle):
    await warning(service_bundle)
    bot, cog, guild, channel = environment(service_bundle)
    old = []
    for page in (1, 2):
        message = await channel.send(embed=discord.Embed(title="ADVs ativas", description="Grouped"))
        old.append(message)
        await service_bundle["database"].execute(
            "INSERT INTO discipline_adv_panel_pages VALUES(?,?,?,?,?)",
            (guild.id, page, channel.id, message.id, service_bundle["clock"]()),
        )
    index = await cog.publish_adv_dashboard(guild, channel)
    assert index.id == old[0].id
    assert "CONTROLE DISCIPLINAR" in old[0].embeds[0].title
    assert old[1].embeds == []
    assert "Formato atualizado" in old[1].content
    assert len(channel.messages) == 3
    assert len(await service_bundle["database"].fetchall("SELECT * FROM discipline_adv_panel_pages")) == 1


@pytest.mark.asyncio
async def test_empty_channel_gets_index_not_historical_replay(service_bundle):
    pid = await warning(service_bundle)
    await service_bundle["discipline"].fulfill_warning(GUILD_ID, pid, 900, "Cumprido antes do novo formato")
    bot, cog, guild, channel = environment(service_bundle)
    index = await cog.publish_adv_dashboard(guild, channel)
    assert len(channel.sent) == 1
    assert "0 advertência(s)" in index.embeds[0].description
    assert await service_bundle["database"].fetchone("SELECT 1 FROM discipline_adv_messages") is None


@pytest.mark.asyncio
async def test_missing_identity_long_text_and_mentions_stay_within_discord_limits(service_bundle):
    pid = await warning(service_bundle)
    row = await row_for(service_bundle, pid)
    row.update(mta_nick=None, discord_nick=None, reason="@everyone <@987654321012345678> **texto** " * 200,
               ends_at=None, duration_days=None)
    bot, *_ = environment(service_bundle)
    content, embed = build_adv_message(bot, row)
    assert "**Militar**" in content
    assert f"<@{DISCORD_ID}>" in content
    assert "@everyone" not in str(embed.to_dict())
    assert "<@987654321012345678>" not in str(embed.to_dict())
    assert len(content) <= 2000 and len(embed) <= 6000
    assert all(len(f.name) <= 256 and len(f.value) <= 1024 for f in embed.fields)
    assert embed.footer.text == adv_marker(GUILD_ID, pid)


@pytest.mark.asyncio
async def test_uncertain_send_without_history_permission_does_not_resend(service_bundle):
    pid = await warning(service_bundle)
    bot, cog, guild, channel = environment(service_bundle)
    row = await row_for(service_bundle, pid)
    channel.lose_ack = True
    with pytest.raises(OSError):
        await AdvPublisher(bot)._publish_warning(guild, channel, row)
    channel.history_error = http_error()
    with pytest.raises(discord.Forbidden):
        await AdvPublisher(bot)._publish_warning(guild, channel, row)
    assert len(channel.sent) == 1


@pytest.mark.asyncio
async def test_pending_send_recovery_is_not_limited_to_last_100_messages(service_bundle):
    pid = await warning(service_bundle)
    bot, cog, guild, channel = environment(service_bundle)
    row = await row_for(service_bundle, pid)
    channel.lose_ack = True
    with pytest.raises(OSError):
        await AdvPublisher(bot)._publish_warning(guild, channel, row)
    original = next(iter(channel.messages))
    for _ in range(105):
        await channel.send(content="Other messages")
    await AdvPublisher(bot)._publish_warning(guild, channel, row)
    assert len(channel.sent) == 106
    state = await service_bundle["database"].fetchone("SELECT message_id FROM discipline_adv_messages")
    assert state[0] == original


@pytest.mark.asyncio
async def test_failure_of_one_warning_does_not_block_other_warnings(service_bundle, monkeypatch):
    first, second = await warning(service_bundle), await warning(service_bundle)
    bot, cog, guild, channel = environment(service_bundle)
    original = channel.send
    async def send(**kwargs):
        if kwargs.get("embed") and kwargs["embed"].footer.text == adv_marker(GUILD_ID, first):
            raise http_error()
        return await original(**kwargs)
    monkeypatch.setattr(channel, "send", send)
    await cog.publish_adv_dashboard(guild, channel)
    states = await service_bundle["database"].fetchall("SELECT * FROM discipline_adv_messages ORDER BY punishment_id")
    assert states[0]["punishment_id"] == first and states[0]["message_id"] is None
    assert states[1]["punishment_id"] == second and states[1]["message_id"] is not None
    monkeypatch.setattr(channel, "send", original)
    await cog.publish_adv_dashboard(guild, channel)
    assert len(channel.sent) == 3


@pytest.mark.asyncio
async def test_wrong_guild_does_not_publish_other_guild_warning(service_bundle):
    await warning(service_bundle)
    bot, cog, guild, channel = environment(service_bundle)
    guild.id += 1
    await cog.publish_adv_dashboard(guild, channel)
    assert len(channel.sent) == 1
    assert await service_bundle["database"].fetchone("SELECT 1 FROM discipline_adv_messages") is None


@pytest.mark.asyncio
async def test_worker_reconciles_even_without_new_expiration(service_bundle, monkeypatch):
    from unittest.mock import AsyncMock
    await warning(service_bundle)
    bot, cog, guild, channel = environment(service_bundle)
    bot.guilds = [guild]
    refresh = AsyncMock()
    monkeypatch.setattr(cog, "refresh_adv_dashboard", refresh)
    await DisciplineCommands.expire_adv_warnings.coro(cog)
    refresh.assert_awaited_once_with(guild)


@pytest.mark.asyncio
async def test_active_publication_has_no_old_250_warning_cutoff(service_bundle, monkeypatch):
    from unittest.mock import AsyncMock
    pid = await warning(service_bundle)
    async with service_bundle["database"].transaction() as db:
        for _ in range(250):
            await db.execute(
                """INSERT INTO punishments(guild_id,member_id,discord_id,punishment_type,
                warning_type,reason,starts_at,status,created_by,created_at)
                SELECT guild_id,member_id,discord_id,punishment_type,warning_type,reason,
                starts_at,status,created_by,created_at FROM punishments WHERE id=?""", (pid,),
            )
    bot, cog, guild, channel = environment(service_bundle)
    publisher = AdvPublisher(bot)
    publish_warning = AsyncMock()
    monkeypatch.setattr(publisher, "_publish_warning", publish_warning)
    await publisher.publish(guild, channel)
    assert publish_warning.await_count == 251


@pytest.mark.asyncio
async def test_upgrade_from_83_preserves_existing_panel_and_punishment(tmp_path, monkeypatch):
    import choque.database as database_module
    path = tmp_path / "migration83.db"
    with monkeypatch.context() as patch:
        patch.setattr(database_module, "MIGRATIONS", tuple(
            migration for migration in database_module.MIGRATIONS if migration[0] <= 83
        ))
        old = database_module.Database(path)
        await old.open()
        try:
            await old.execute(
                """INSERT INTO members(guild_id,discord_id,mta_nick,joined_at,created_at,updated_at)
                VALUES(123,456,'Militar',1,1,1)"""
            )
            await old.execute(
                """INSERT INTO punishments(guild_id,member_id,discord_id,punishment_type,
                warning_type,reason,starts_at,status,created_by,created_at)
                VALUES(123,1,456,'WARNING','LEVE','Registro original',1,'ACTIVE',900,1)"""
            )
            await old.execute("INSERT INTO discipline_adv_panel_pages VALUES(123,1,777,888,1)")
        finally:
            await old.close()
    upgraded = database_module.Database(path)
    await upgraded.open()
    try:
        assert (await upgraded.fetchone("SELECT max(version) FROM schema_migrations"))[0] == database_module.MIGRATIONS[-1][0]
        assert (await upgraded.fetchone("SELECT reason FROM punishments"))[0] == "Registro original"
        assert (await upgraded.fetchone("SELECT message_id FROM discipline_adv_panel_pages"))[0] == 888
        assert await upgraded.fetchone("SELECT 1 FROM discipline_adv_messages") is None
        assert await upgraded.fetchall("PRAGMA foreign_key_check") == []
    finally:
        await upgraded.close()
