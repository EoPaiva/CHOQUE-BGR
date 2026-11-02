from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
import pytest

from choque.models import PersonnelActionType
from choque.rank_sync import (
    COMMAND_UNIT_FIXED_ROLE_IDS,
    DEVELOPER_NICKNAME_ROLE_ID,
    format_member_nickname,
)
from cogs.member_sync import sync_member_status_roles
from cogs.rank_sync_system import RankSyncSystem

from .conftest import DISCORD_ID, GUILD_ID


@dataclass
class FakeRole:
    id: int
    name: str
    position: int = 1
    managed: bool = False

    def __lt__(self, other) -> bool:
        return self.position < other.position


class FakeGuild:
    def __init__(self, roles: list[FakeRole], *, guild_id: int = GUILD_ID) -> None:
        self.id = guild_id
        self._roles = {role.id: role for role in roles}
        self._members: dict[int, FakeMember] = {}
        self.me = SimpleNamespace(top_role=FakeRole(999_999, "Bot", position=100))

    def get_role(self, role_id: int):
        return self._roles.get(role_id)

    def get_member(self, discord_id: int):
        return self._members.get(discord_id)

    async def fetch_member(self, discord_id: int):
        member = self.get_member(discord_id)
        if member is None:
            raise RuntimeError("membro não encontrado")
        return member


class FakeMember:
    def __init__(
        self,
        guild: FakeGuild,
        discord_id: int,
        roles: list[FakeRole],
        *,
        nick: str | None = None,
        forbid_nickname: bool = False,
        ignored_nickname_edits: int = 0,
    ) -> None:
        self.guild = guild
        self.id = discord_id
        self.roles = list(roles)
        self.nick = nick
        self.bot = False
        self.forbid_nickname = forbid_nickname
        self.ignored_nickname_edits = ignored_nickname_edits
        self.nickname_edits = 0
        guild._members[discord_id] = self

    @property
    def display_name(self) -> str:
        return self.nick or f"Membro {self.id}"

    async def add_roles(self, *roles: FakeRole, reason: str) -> None:
        existing = {role.id for role in self.roles}
        self.roles.extend(role for role in roles if role.id not in existing)

    async def remove_roles(self, *roles: FakeRole, reason: str) -> None:
        removed = {role.id for role in roles}
        self.roles = [role for role in self.roles if role.id not in removed]

    async def edit(self, *, nick: str | None, reason: str) -> None:
        self.nickname_edits += 1
        if self.forbid_nickname:
            response = SimpleNamespace(status=403, reason="Forbidden")
            raise discord.Forbidden(response, "Sem permissão para apelido")
        if self.nickname_edits <= self.ignored_nickname_edits:
            return
        self.nick = nick

    def get_role(self, role_id: int):
        return next((role for role in self.roles if role.id == role_id), None)


class FakeBot:
    def __init__(self, services) -> None:
        self.services = services
        self.check_mode = False
        self.guilds: list[FakeGuild] = []
        self.user = SimpleNamespace(id=999_999)

    def get_cog(self, name: str):
        return None

    def get_guild(self, guild_id: int):
        return next((guild for guild in self.guilds if guild.id == guild_id), None)


async def seed_ranks(service_bundle, *, current_level: int = 1):
    database = service_bundle["database"]
    ranks: dict[int, FakeRole] = {}
    rank_ids: dict[int, int] = {}
    for level, (name, prefix) in enumerate(
        (("Recruta", "[REC]"), ("Soldado", "[SD]"), ("Cabo", "[CB]")), start=1
    ):
        role = FakeRole(9_000 + level, name)
        ranks[level] = role
        await database.execute(
            """
            INSERT INTO ranks(guild_id, name, prefix, level, discord_role_id, created_at)
            VALUES (?, ?, ?, ?, ?, 1)
            """,
            (GUILD_ID, name, prefix, level, role.id),
        )
        row = await database.fetchone(
            "SELECT id FROM ranks WHERE guild_id=? AND level=?", (GUILD_ID, level)
        )
        rank_ids[level] = int(row["id"])
    await database.execute(
        """
        UPDATE members SET rank_id=?, rank_sync_status='SYNCED'
        WHERE guild_id=? AND discord_id=?
        """,
        (rank_ids[current_level], GUILD_ID, DISCORD_ID),
    )
    return ranks, rank_ids


async def rank_level(service_bundle) -> int | None:
    row = await service_bundle["database"].fetchone(
        """
        SELECT r.level FROM members m LEFT JOIN ranks r ON r.id=m.rank_id
        WHERE m.guild_id=? AND m.discord_id=?
        """,
        (GUILD_ID, DISCORD_ID),
    )
    return int(row["level"]) if row["level"] is not None else None


@pytest.mark.asyncio
async def test_dismissal_resets_nickname_captured_before_first_managed_sync(service_bundle):
    ranks, _ = await seed_ranks(service_bundle)
    dismissed_role = FakeRole(9_100, "Exonerado")
    guild = FakeGuild([*ranks.values(), dismissed_role])
    member = FakeMember(
        guild,
        DISCORD_ID,
        [ranks[1]],
        nick="Apelido anterior",
    )

    synced = await service_bundle["rank_sync"].sync_to_member(
        member,
        source="REGISTRATION_APPROVED",
        actor_id=999,
    )
    assert synced.warning is None
    assert member.nick == "[REC] Choque_User [77]"
    stored = await service_bundle["database"].fetchone(
        """
        SELECT original_discord_nickname, original_nickname_captured
        FROM members WHERE guild_id=? AND discord_id=?
        """,
        (GUILD_ID, DISCORD_ID),
    )
    assert bool(stored["original_nickname_captured"])
    assert stored["original_discord_nickname"] == "Apelido anterior"

    await service_bundle["database"].execute(
        "UPDATE members SET status='DISMISSED' WHERE guild_id=? AND discord_id=?",
        (GUILD_ID, DISCORD_ID),
    )
    await service_bundle["settings"].set(
        GUILD_ID,
        "dismissed_role_id",
        dismissed_role.id,
        999,
    )
    bot = SimpleNamespace(services=SimpleNamespace(**service_bundle))
    warning = await sync_member_status_roles(bot, guild, member, "DISMISSED")
    assert warning is None
    assert member.nick is None
    assert member.get_role(dismissed_role.id) is dismissed_role
    assert member.get_role(ranks[1].id) is None
    audit = await service_bundle["database"].fetchone(
        """
            SELECT id FROM audit_logs
            WHERE guild_id=? AND target_id=? AND action='MEMBER_NICKNAME_RESET'
        """,
        (GUILD_ID, DISCORD_ID),
    )
    assert audit is not None


@pytest.mark.asyncio
async def test_dismissal_resets_legacy_managed_nickname(service_bundle):
    ranks, _ = await seed_ranks(service_bundle)
    dismissed_role = FakeRole(9_100, "Exonerado")
    guild = FakeGuild([*ranks.values(), dismissed_role])
    member = FakeMember(
        guild,
        DISCORD_ID,
        [ranks[1]],
        nick="[REC] Choque_User [77]",
    )
    await service_bundle["database"].execute(
        """
        UPDATE members
        SET status='DISMISSED', original_discord_nickname=?, original_nickname_captured=1
        WHERE guild_id=? AND discord_id=?
        """,
        ("[REC] Choque_User [77]", GUILD_ID, DISCORD_ID),
    )
    await service_bundle["settings"].set(
        GUILD_ID,
        "dismissed_role_id",
        dismissed_role.id,
        999,
    )
    bot = SimpleNamespace(services=SimpleNamespace(**service_bundle))

    warning = await sync_member_status_roles(bot, guild, member, "DISMISSED")

    assert warning is None
    assert member.nick is None
    edits_after_reset = member.nickname_edits
    await service_bundle["rank_sync"].sync_from_member(
        member,
        source="DISCORD_ROLE_CHANGE",
    )
    assert member.nick is None
    assert member.nickname_edits == edits_after_reset
    stored = await service_bundle["database"].fetchone(
        """
        SELECT original_discord_nickname FROM members
        WHERE guild_id=? AND discord_id=?
        """,
        (GUILD_ID, DISCORD_ID),
    )
    assert stored["original_discord_nickname"] == "[REC] Choque_User [77]"
    audit = await service_bundle["database"].fetchone(
        """
        SELECT after_json FROM audit_logs
        WHERE guild_id=? AND target_id=? AND action='MEMBER_NICKNAME_RESET'
        ORDER BY id DESC LIMIT 1
        """,
        (GUILD_ID, DISCORD_ID),
    )
    assert '"nickname": null' in audit["after_json"]


@pytest.mark.asyncio
async def test_dismissal_retries_when_discord_does_not_persist_first_nickname_edit(service_bundle):
    ranks, _ = await seed_ranks(service_bundle)
    dismissed_role = FakeRole(9_100, "Exonerado")
    guild = FakeGuild([*ranks.values(), dismissed_role])
    member = FakeMember(
        guild,
        DISCORD_ID,
        [ranks[1]],
        nick="[REC] Choque_User [77]",
        ignored_nickname_edits=1,
    )
    await service_bundle["database"].execute(
        """
        UPDATE members
        SET status='DISMISSED', original_discord_nickname=?, original_nickname_captured=1
        WHERE guild_id=? AND discord_id=?
        """,
        ("[REC] Choque_User [77]", GUILD_ID, DISCORD_ID),
    )
    await service_bundle["settings"].set(
        GUILD_ID,
        "dismissed_role_id",
        dismissed_role.id,
        999,
    )
    bot = SimpleNamespace(services=SimpleNamespace(**service_bundle))

    warning = await sync_member_status_roles(bot, guild, member, "DISMISSED")

    assert warning is None
    assert member.nick is None
    assert member.nickname_edits == 2


def test_official_nickname_formatter_uses_brackets_and_preserves_id() -> None:
    assert format_member_nickname("[SD]", "Choque_User", "77") == "[SD] Choque_User [77]"
    long_nickname = format_member_nickname(
        "[ABREVIACAO-MUITO-LONGA]", "Nome Muito Longo Para Discord", "12345678901234567890"
    )
    assert len(long_nickname) <= 32
    assert long_nickname.startswith("[") and long_nickname.endswith("]")


@pytest.mark.asyncio
async def test_companion_role_uses_comp_f_nickname_without_becoming_rank(service_bundle):
    service = service_bundle["rank_sync"]
    settings = service_bundle["settings"]
    ranks, _ = await seed_ranks(service_bundle, current_level=2)
    companion = FakeRole(77_777, "Companheiro de Farda")
    guild = FakeGuild([*ranks.values(), companion])
    member = FakeMember(guild, DISCORD_ID, [ranks[2], companion], nick="manual")
    await settings.set(GUILD_ID, "companion_role_id", companion.id, DISCORD_ID)

    result = await service.sync_from_member(member, source="DISCORD_ROLE_CHANGE")

    assert result.rank_name == "Soldado"
    assert result.expected_nickname == "[COMP.F] Choque_User [77]"
    assert member.nick == "[COMP.F] Choque_User [77]"
    assert companion.id in await service.relevant_role_ids(GUILD_ID)


@pytest.mark.asyncio
async def test_01_recruit_to_soldier_updates_database_nickname_and_history(service_bundle):
    ranks, _ = await seed_ranks(service_bundle, current_level=1)
    service = service_bundle["rank_sync"]
    result = await service.sync_from_discord(
        GUILD_ID,
        DISCORD_ID,
        {ranks[2].id},
        "apelido antigo",
        source="DISCORD_MEMBER_UPDATE",
    )
    assert await rank_level(service_bundle) == 2
    assert result.expected_nickname == "[SD] Choque_User [77]"
    event = await service_bundle["database"].fetchone(
        "SELECT event_type, actor_id FROM rank_sync_events ORDER BY id DESC"
    )
    assert (event["event_type"], event["actor_id"]) == ("PROMOTION", None)
    history = await service_bundle["personnel"].career_history(GUILD_ID, DISCORD_ID)
    assert history[0]["source"] == "DISCORD_MEMBER_UPDATE"
    assert history[0]["to_rank_name"] == "Soldado"


@pytest.mark.asyncio
async def test_02_soldier_to_corporal_is_a_promotion(service_bundle):
    ranks, _ = await seed_ranks(service_bundle, current_level=2)
    await service_bundle["rank_sync"].sync_from_discord(
        GUILD_ID, DISCORD_ID, {ranks[3].id}, None, source="DISCORD_MEMBER_UPDATE"
    )
    assert await rank_level(service_bundle) == 3
    event = await service_bundle["database"].fetchone(
        "SELECT event_type FROM rank_sync_events ORDER BY id DESC"
    )
    assert event["event_type"] == "PROMOTION"


@pytest.mark.asyncio
async def test_03_corporal_to_soldier_is_a_demotion(service_bundle):
    ranks, _ = await seed_ranks(service_bundle, current_level=3)
    await service_bundle["rank_sync"].sync_from_discord(
        GUILD_ID, DISCORD_ID, {ranks[2].id}, None, source="DISCORD_MEMBER_UPDATE"
    )
    assert await rank_level(service_bundle) == 2
    event = await service_bundle["database"].fetchone(
        "SELECT event_type FROM rank_sync_events ORDER BY id DESC"
    )
    assert event["event_type"] == "DEMOTION"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("current_level", "target_level", "notification_type", "channel_key"),
    (
        (1, 2, "PROMOTION", "career_promotion_channel_id"),
        (3, 2, "DEMOTION", "career_demotion_channel_id"),
    ),
)
async def test_direct_rank_role_change_enqueues_one_attributed_announcement(
    service_bundle,
    current_level: int,
    target_level: int,
    notification_type: str,
    channel_key: str,
) -> None:
    ranks, _ = await seed_ranks(service_bundle, current_level=current_level)
    correlation_id = f"manual-role-change-{notification_type.lower()}"

    await service_bundle["rank_sync"].sync_from_discord(
        GUILD_ID,
        DISCORD_ID,
        {ranks[target_level].id},
        None,
        source="DISCORD_ROLE_CHANGE",
        actor_id=999,
        correlation_id=correlation_id,
    )
    await service_bundle["rank_sync"].sync_from_discord(
        GUILD_ID,
        DISCORD_ID,
        {ranks[target_level].id},
        None,
        source="DISCORD_ROLE_CHANGE",
        actor_id=999,
        correlation_id=correlation_id,
    )

    rows = await service_bundle["database"].fetchall(
        "SELECT * FROM career_notifications WHERE correlation_id=?",
        (f"rank-role-notification-{correlation_id}",),
    )
    assert len(rows) == 1
    notification = rows[0]
    assert notification["notification_type"] == notification_type
    assert notification["channel_setting_key"] == channel_key
    assert notification["status"] == "PENDING"
    payload = json.loads(notification["payload_json"])
    assert payload["actor_id"] == 999
    assert payload["from_rank_name"] == ranks[current_level].name
    assert payload["to_rank_name"] == ranks[target_level].name
    assert "determinad" in payload["reason"]
    assert "Comando" in payload["reason"]


@pytest.mark.asyncio
async def test_04_unrelated_role_change_is_ignored(service_bundle):
    ranks, _ = await seed_ranks(service_bundle)
    service = service_bundle["rank_sync"]
    assert not await service.role_change_is_relevant(GUILD_ID, {ranks[1].id, 51}, {ranks[1].id, 52})
    assert await service_bundle["database"].fetchone("SELECT 1 FROM rank_sync_events") is None


@pytest.mark.asyncio
async def test_05_multiple_rank_roles_choose_highest_audit_and_optional_cleanup(service_bundle):
    ranks, _ = await seed_ranks(service_bundle, current_level=1)
    await service_bundle["settings"].set(GUILD_ID, "auto_remove_old_rank_roles", True, DISCORD_ID)
    guild = FakeGuild(list(ranks.values()))
    member = FakeMember(guild, DISCORD_ID, [ranks[1], ranks[3]], nick="manual")
    result = await service_bundle["rank_sync"].sync_from_member(
        member, source="DISCORD_MEMBER_UPDATE"
    )
    assert await rank_level(service_bundle) == 3
    assert result.sync_status == "MULTIPLE_RANKS"
    assert {role.id for role in member.roles} == {ranks[3].id}
    audit = await service_bundle["database"].fetchone(
        "SELECT action FROM audit_logs WHERE action='RANK_ROLE_INCONSISTENCY'"
    )
    assert audit is not None


@pytest.mark.asyncio
async def test_06_missing_rank_role_keeps_last_rank_and_does_not_duplicate_history(service_bundle):
    _, _ = await seed_ranks(service_bundle, current_level=2)
    service = service_bundle["rank_sync"]
    await service.sync_from_discord(
        GUILD_ID, DISCORD_ID, set(), None, source="DISCORD_MEMBER_UPDATE"
    )
    await service.sync_from_discord(
        GUILD_ID, DISCORD_ID, set(), None, source="DISCORD_MEMBER_UPDATE"
    )
    assert await rank_level(service_bundle) == 2
    member = await service_bundle["database"].fetchone(
        "SELECT rank_sync_status FROM members WHERE guild_id=? AND discord_id=?",
        (GUILD_ID, DISCORD_ID),
    )
    count = await service_bundle["database"].fetchone(
        "SELECT COUNT(*) AS total FROM rank_sync_events"
    )
    assert member["rank_sync_status"] == "MISSING_ROLE"
    assert count["total"] == 1


@pytest.mark.asyncio
async def test_07_manual_nickname_is_restored_when_enforcement_is_enabled(service_bundle):
    ranks, _ = await seed_ranks(service_bundle, current_level=2)
    guild = FakeGuild(list(ranks.values()))
    member = FakeMember(guild, DISCORD_ID, [ranks[2]], nick="apelido manual")
    await service_bundle["rank_sync"].sync_from_member(member, source="DISCORD_MEMBER_UPDATE")
    assert member.nick == "[SD] Choque_User [77]"
    assert member.nickname_edits == 1


@pytest.mark.asyncio
async def test_08_startup_reconciliation_uses_discord_as_truth(service_bundle):
    ranks, _ = await seed_ranks(service_bundle, current_level=1)
    guild = FakeGuild(list(ranks.values()))
    FakeMember(guild, DISCORD_ID, [ranks[3]], nick="antigo")
    bot = FakeBot(SimpleNamespace(**service_bundle))
    cog = RankSyncSystem(bot)
    checked, changed = await cog.reconcile_guild(guild)
    assert (checked, changed) == (1, 1)
    assert await rank_level(service_bundle) == 3


@pytest.mark.asyncio
async def test_on_ready_paces_startup_reconciliation(service_bundle):
    guild = FakeGuild([])
    guild.members = []
    bot = FakeBot(SimpleNamespace(**service_bundle))
    bot.guilds = [guild]
    cog = RankSyncSystem(bot)
    cog._standardize_command_roles = AsyncMock()
    cog._recover_recent_member_audits = AsyncMock()
    bot.services.rank_sync.reconcile_guild = AsyncMock(
        return_value=SimpleNamespace(checked=0, changed=0, absent=0, failed=0)
    )

    await cog.on_ready()

    bot.services.rank_sync.reconcile_guild.assert_awaited_once_with(
        guild,
        source="STARTUP_RECONCILIATION",
        batch_delay_seconds=0.5,
    )


@pytest.mark.asyncio
async def test_unit_command_nickname_backfill_restores_rank_prefix(service_bundle):
    ranks, _ = await seed_ranks(service_bundle, current_level=2)
    unit_command_role = FakeRole(
        COMMAND_UNIT_FIXED_ROLE_IDS["GRAER"], "Comando GRAER"
    )
    guild = FakeGuild([*ranks.values(), unit_command_role])
    member = FakeMember(
        guild,
        DISCORD_ID,
        [ranks[2], unit_command_role],
        nick="[CMD-A] Choque_User [77]",
    )
    guild.members = [member]
    bot = FakeBot(SimpleNamespace(**service_bundle))
    bot.guilds = [guild]
    cog = RankSyncSystem(bot)

    assert await cog._reconcile_unit_command_nicknames(guild) == 1
    assert member.nick == "[SD] Choque_User [77]"


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["PENDING", "PROCESSING", "FAILED"])
@pytest.mark.parametrize("source", [
    "STARTUP_RECONCILIATION", "PERIODIC_RECONCILIATION", "DISCORD_BOT_ROLE_CHANGE",
])
@pytest.mark.parametrize("current_level,target_level", [(3, 1), (1, 3)])
async def test_reconciliation_waits_for_queued_rank_movement(
    service_bundle, status, source, current_level, target_level
):
    ranks, rank_ids = await seed_ranks(service_bundle, current_level=current_level)
    action = (
        PersonnelActionType.DEMOTION if target_level < current_level
        else PersonnelActionType.PROMOTION
    )
    movement = await service_bundle["personnel"].change_rank_to(
        GUILD_ID, DISCORD_ID, rank_ids[target_level], action, 999,
        "Decisão do comando", enqueue_discord_sync=True,
    )
    await service_bundle["database"].execute(
        "UPDATE web_action_outbox SET status=? WHERE correlation_id=?",
        (status, movement["sync_correlation_id"]),
    )
    guild = FakeGuild(list(ranks.values()))
    member = FakeMember(guild, DISCORD_ID, [ranks[current_level]], nick="antes")

    result = await service_bundle["rank_sync"].sync_from_member(member, source=source)

    assert await rank_level(service_bundle) == target_level
    assert result.warning == "PENDING_RANK_SYNC"
    assert member.nickname_edits == 0
    assert await service_bundle["database"].fetchone("SELECT 1 FROM rank_sync_events") is None

    await service_bundle["rank_sync"].sync_to_member(
        member, source="COMMAND_CENTER_WEB",
        explicit_remove_role_ids={role.id for role in ranks.values()},
    )
    await service_bundle["database"].execute(
        "UPDATE web_action_outbox SET status='COMPLETED' WHERE correlation_id=?",
        (movement["sync_correlation_id"],),
    )
    await service_bundle["rank_sync"].sync_from_member(member, source=source)
    assert await rank_level(service_bundle) == target_level


@pytest.mark.asyncio
@pytest.mark.parametrize("source,status,attempts,age_ms", [
    ("DISCORD_ROLE_CHANGE", "PENDING", 0, 0),
    ("STARTUP_RECONCILIATION", "COMPLETED", 1, 0),
    ("STARTUP_RECONCILIATION", "FAILED", 10, 0),
    ("STARTUP_RECONCILIATION", "PENDING", 0, 25 * 60 * 60 * 1000),
])
async def test_rank_sync_guard_does_not_block_human_or_terminal_operations(
    service_bundle, source, status, attempts, age_ms
):
    ranks, rank_ids = await seed_ranks(service_bundle, current_level=3)
    movement = await service_bundle["personnel"].change_rank_to(
        GUILD_ID, DISCORD_ID, rank_ids[1], PersonnelActionType.DEMOTION, 999,
        "Decisão do comando", enqueue_discord_sync=True,
    )
    await service_bundle["database"].execute(
        "UPDATE web_action_outbox SET status=?,attempts=?,created_at=? WHERE correlation_id=?",
        (status, attempts, service_bundle["clock"]() - age_ms, movement["sync_correlation_id"]),
    )
    await service_bundle["rank_sync"].sync_from_discord(
        GUILD_ID, DISCORD_ID, {ranks[2].id}, None, source=source, actor_id=999,
    )
    assert await rank_level(service_bundle) == 2


@pytest.mark.asyncio
async def test_pending_demotion_preserved_when_target_mapping_is_missing(service_bundle):
    ranks, rank_ids = await seed_ranks(service_bundle, current_level=3)
    await service_bundle["database"].execute(
        "UPDATE ranks SET discord_role_id=NULL WHERE id=?", (rank_ids[1],),
    )
    await service_bundle["personnel"].change_rank_to(
        GUILD_ID, DISCORD_ID, rank_ids[1], PersonnelActionType.DEMOTION, 999,
        "Rebaixamento autorizado", enqueue_discord_sync=True,
    )
    result = await service_bundle["rank_sync"].sync_from_discord(
        GUILD_ID, DISCORD_ID, {ranks[3].id}, None, source="STARTUP_RECONCILIATION",
    )
    assert await rank_level(service_bundle) == 1
    assert result.rank_role_id is None
    assert result.warning == "PENDING_RANK_SYNC"


@pytest.mark.asyncio
async def test_old_queued_target_does_not_block_new_human_rank(service_bundle):
    ranks, rank_ids = await seed_ranks(service_bundle, current_level=3)
    await service_bundle["personnel"].change_rank_to(
        GUILD_ID, DISCORD_ID, rank_ids[1], PersonnelActionType.DEMOTION, 999,
        "Rebaixamento autorizado", enqueue_discord_sync=True,
    )
    await service_bundle["rank_sync"].sync_from_discord(
        GUILD_ID, DISCORD_ID, {ranks[2].id}, None, source="DISCORD_ROLE_CHANGE", actor_id=999,
    )
    result = await service_bundle["rank_sync"].sync_from_discord(
        GUILD_ID, DISCORD_ID, {ranks[2].id}, None, source="STARTUP_RECONCILIATION",
    )
    assert await rank_level(service_bundle) == 2
    assert result.warning is None


@pytest.mark.asyncio
@pytest.mark.parametrize("actor_id,expected", [
    (999_999, "DISCORD_BOT_ROLE_CHANGE"), (999, "DISCORD_ROLE_CHANGE"),
])
async def test_gateway_attributes_bot_echo_separately_from_human(service_bundle, actor_id, expected):
    ranks, _ = await seed_ranks(service_bundle)
    member = FakeMember(FakeGuild(list(ranks.values())), DISCORD_ID, [ranks[1]])
    rank_sync = SimpleNamespace(sync_from_member=AsyncMock(return_value=SimpleNamespace(db_changed=False)))
    cog = RankSyncSystem(FakeBot(SimpleNamespace(**{**service_bundle, "rank_sync": rank_sync})))
    cog._role_change_actor = AsyncMock(return_value=actor_id)
    cog._mirror_identity_to_satellites = AsyncMock(return_value=0)
    await cog._run_debounced(member, 0, "DISCORD_ROLE_CHANGE")
    assert rank_sync.sync_from_member.await_args.kwargs["source"] == expected
    cog._mirror_identity_to_satellites.assert_awaited_once_with(member)


@pytest.mark.asyncio
async def test_09_bot_generated_role_update_is_idempotent_without_duplicate_history(service_bundle):
    ranks, _ = await seed_ranks(service_bundle, current_level=1)
    guild = FakeGuild(list(ranks.values()))
    member = FakeMember(guild, DISCORD_ID, [ranks[2]], nick="manual")
    service = service_bundle["rank_sync"]
    await service.sync_from_member(member, source="DISCORD_MEMBER_UPDATE")
    await service.sync_from_member(member, source="DISCORD_MEMBER_UPDATE")
    count = await service_bundle["database"].fetchone(
        "SELECT COUNT(*) AS total FROM rank_sync_events"
    )
    assert count["total"] == 1
    assert service.active_lock_count == 0


@pytest.mark.asyncio
async def test_10_rapid_role_updates_are_debounced_to_one_final_history(service_bundle):
    ranks, _ = await seed_ranks(service_bundle, current_level=1)
    await service_bundle["settings"].set(GUILD_ID, "rank_sync_debounce_seconds", 0.03, DISCORD_ID)
    guild = FakeGuild(list(ranks.values()))
    member = FakeMember(guild, DISCORD_ID, [ranks[2]], nick="manual")
    bot = FakeBot(SimpleNamespace(**service_bundle))
    cog = RankSyncSystem(bot)
    await cog._schedule(member)
    member.roles = [ranks[3]]
    await cog._schedule(member)
    await asyncio.sleep(0.1)
    count = await service_bundle["database"].fetchone(
        "SELECT COUNT(*) AS total FROM rank_sync_events"
    )
    assert count["total"] == 1
    assert await rank_level(service_bundle) == 3
    assert cog.pending_count == 0


@pytest.mark.asyncio
async def test_11_nickname_permission_failure_is_audited_without_rolling_back_database(
    service_bundle,
):
    ranks, _ = await seed_ranks(service_bundle, current_level=1)
    guild = FakeGuild(list(ranks.values()))
    member = FakeMember(
        guild,
        DISCORD_ID,
        [ranks[2]],
        nick="manual",
        forbid_nickname=True,
    )
    result = await service_bundle["rank_sync"].sync_from_member(
        member, source="DISCORD_MEMBER_UPDATE"
    )
    assert await rank_level(service_bundle) == 2
    assert result.warning and "apelido" in result.warning
    audit = await service_bundle["database"].fetchone(
        "SELECT action FROM audit_logs WHERE action='NICKNAME_PERMISSION_ERROR'"
    )
    assert audit is not None


@pytest.mark.asyncio
async def test_audit_recovery_fetches_uncached_offline_member_and_is_idempotent(
    service_bundle,
) -> None:
    ranks, _ = await seed_ranks(service_bundle, current_level=1)
    guild = FakeGuild(list(ranks.values()))
    member = FakeMember(guild, DISCORD_ID, [ranks[2]], nick="nome antigo")

    guild.get_member = lambda _discord_id: None

    async def fetch_member(_discord_id: int):
        return member

    entry = SimpleNamespace(
        id=987_654_321,
        created_at=datetime.now(UTC),
        target=SimpleNamespace(id=DISCORD_ID),
        user=SimpleNamespace(id=999),
    )

    async def audit_logs(*, limit: int, action):
        del limit
        if action == discord.AuditLogAction.member_role_update:
            yield entry

    guild.fetch_member = fetch_member
    guild.audit_logs = audit_logs
    cog = RankSyncSystem(FakeBot(SimpleNamespace(**service_bundle)))

    assert await cog._recover_recent_member_audits(guild) == 1
    assert await cog._recover_recent_member_audits(guild) == 0
    assert await rank_level(service_bundle) == 2
    assert member.nick == "[SD] Choque_User [77]"
    notifications = await service_bundle["database"].fetchall(
        "SELECT notification_type, status FROM career_notifications"
    )
    assert [tuple(row) for row in notifications] == [("PROMOTION", "PENDING")]


@pytest.mark.asyncio
async def test_12_unregistered_discord_member_is_ignored(service_bundle):
    ranks, _ = await seed_ranks(service_bundle)
    guild = FakeGuild(list(ranks.values()))
    member = FakeMember(guild, 999_999, [ranks[3]], nick="livre")
    result = await service_bundle["rank_sync"].sync_from_member(
        member, source="DISCORD_MEMBER_UPDATE"
    )
    assert not result.registered
    assert member.nick == "livre"
    assert member.nickname_edits == 0


@pytest.mark.asyncio
async def test_registration_initial_rank_prefers_existing_discord_rank(service_bundle):
    ranks, rank_ids = await seed_ranks(service_bundle)
    selected = await service_bundle["rank_sync"].initial_rank_id(
        GUILD_ID, {ranks[2].id, ranks[3].id}
    )
    assert selected == rank_ids[3]


@pytest.mark.asyncio
async def test_satellite_guild_mirrors_canonical_identity_and_allowlisted_roles(
    service_bundle,
):
    source_roles, _ = await seed_ranks(service_bundle, current_level=1)
    target_guild_id = GUILD_ID + 1
    target_role = FakeRole(19_001, "Recruta REC", position=2)
    await service_bundle["database"].execute(
        """
        INSERT INTO ranks(guild_id,name,prefix,level,discord_role_id,created_at)
        VALUES(?,?,?,?,?,1)
        """,
        (target_guild_id, "Recruta", "[REC]", 1, target_role.id),
    )
    await service_bundle["settings"].set(
        target_guild_id, "identity_source_guild_id", GUILD_ID, DISCORD_ID
    )
    await service_bundle["settings"].set(
        target_guild_id,
        "identity_source_role_map",
        {str(source_roles[1].id): target_role.id},
        DISCORD_ID,
    )

    source_guild = FakeGuild(list(source_roles.values()))
    FakeMember(source_guild, DISCORD_ID, [source_roles[1]], nick="Fonte")
    target_guild = FakeGuild([target_role], guild_id=target_guild_id)
    target_member = FakeMember(target_guild, DISCORD_ID, [], nick="Destino")
    bot = FakeBot(SimpleNamespace(**service_bundle))
    bot.guilds = [source_guild, target_guild]
    cog = RankSyncSystem(bot)

    assert await cog._mirror_source_identity(target_member)

    mirrored = await service_bundle["members"].get(target_guild_id, DISCORD_ID)
    assert mirrored["mta_nick"] == "Choque_User"
    assert mirrored["character_id"] == "77"
    assert mirrored["rank_level"] == 1
    assert [role.id for role in target_member.roles] == [target_role.id]


@pytest.mark.asyncio
async def test_source_change_replaces_mirrored_roles_and_nickname_in_satellite(
    service_bundle,
):
    source_roles, _ = await seed_ranks(service_bundle, current_level=2)
    target_guild_id = GUILD_ID + 1
    target_old_role = FakeRole(19_001, "Recruta REC", position=2)
    target_new_role = FakeRole(19_002, "Soldado REC", position=3)
    target_local_role = FakeRole(19_100, "Comando REC", position=10)
    source_candidate_role = FakeRole(19_200, "Candidato", position=1)
    target_candidate_role = FakeRole(19_201, "Candidato", position=1)
    await service_bundle["database"].execute(
        """
        INSERT INTO ranks(guild_id,name,prefix,level,discord_role_id,created_at)
        VALUES(?,?,?,?,?,1)
        """,
        (target_guild_id, "Soldado", "[SD]", 2, target_new_role.id),
    )
    await service_bundle["database"].execute(
        """
        INSERT INTO recruitment_campaigns(
            guild_id,public_id,name,status,cooldown_days,minimum_age,
            candidate_role_id,created_at,updated_at
        ) VALUES(?,?,?,?,?,?,?,?,?)
        """,
        (
            target_guild_id,
            "campaign-satellite-sync",
            "Campanha REC",
            "OPEN",
            30,
            15,
            target_candidate_role.id,
            1,
            1,
        ),
    )
    await service_bundle["settings"].set(
        target_guild_id, "identity_source_guild_id", GUILD_ID, DISCORD_ID
    )
    await service_bundle["settings"].set(
        target_guild_id,
        "identity_source_role_map",
        {
            str(source_roles[1].id): target_old_role.id,
            str(source_roles[2].id): target_new_role.id,
            str(source_candidate_role.id): target_candidate_role.id,
        },
        DISCORD_ID,
    )

    source_guild = FakeGuild([*source_roles.values(), source_candidate_role])
    source_member = FakeMember(
        source_guild,
        DISCORD_ID,
        [source_roles[2]],
        nick="[SD] Choque_User [77]",
    )
    target_guild = FakeGuild(
        [target_old_role, target_new_role, target_local_role, target_candidate_role],
        guild_id=target_guild_id,
    )
    target_member = FakeMember(
        target_guild,
        DISCORD_ID,
        [target_old_role, target_local_role, target_candidate_role],
        nick="Nome antigo",
    )
    target_guild.get_member = lambda _discord_id: None
    target_guild.fetch_member = AsyncMock(return_value=target_member)
    bot = FakeBot(SimpleNamespace(**service_bundle))
    bot.guilds = [source_guild, target_guild]
    cog = RankSyncSystem(bot)

    assert await cog._satellite_owned_role_ids(target_guild_id) == {
        target_candidate_role.id
    }
    assert await cog._mirror_identity_to_satellites(source_member) == 1

    assert {role.id for role in target_member.roles} == {
        target_new_role.id,
        target_local_role.id,
        target_candidate_role.id,
    }
    assert target_member.nick == source_member.nick
    target_guild.fetch_member.assert_awaited_once_with(DISCORD_ID)
    mirrored = await service_bundle["members"].get(target_guild_id, DISCORD_ID)
    assert mirrored["discord_nick"] == source_member.display_name
    assert mirrored["rank_level"] == 2
    audit_before = await service_bundle["database"].fetchone(
        """
        SELECT COUNT(*) AS total FROM audit_logs
        WHERE guild_id=? AND target_id=? AND action='MEMBER_UPSERT'
        """,
        (target_guild_id, DISCORD_ID),
    )

    assert await cog._mirror_identity_to_satellites(source_member) == 1

    audit_after = await service_bundle["database"].fetchone(
        """
        SELECT COUNT(*) AS total FROM audit_logs
        WHERE guild_id=? AND target_id=? AND action='MEMBER_UPSERT'
        """,
        (target_guild_id, DISCORD_ID),
    )
    assert int(audit_after["total"]) == int(audit_before["total"])


@pytest.mark.asyncio
async def test_satellite_role_sync_survives_nickname_permission_failure(service_bundle):
    source_roles, _ = await seed_ranks(service_bundle)
    target_guild_id = GUILD_ID + 1
    target_role = FakeRole(19_301, "Recruta REC", position=2)
    await service_bundle["database"].execute(
        """
        INSERT INTO ranks(guild_id,name,prefix,level,discord_role_id,created_at)
        VALUES(?,?,?,?,?,1)
        """,
        (target_guild_id, "Recruta", "[REC]", 1, target_role.id),
    )
    await service_bundle["settings"].set(
        target_guild_id, "identity_source_guild_id", GUILD_ID, DISCORD_ID
    )
    await service_bundle["settings"].set(
        target_guild_id,
        "identity_source_role_map",
        {str(source_roles[1].id): target_role.id},
        DISCORD_ID,
    )
    source_guild = FakeGuild(list(source_roles.values()))
    FakeMember(source_guild, DISCORD_ID, [source_roles[1]], nick="Nome canônico")
    target_guild = FakeGuild([target_role], guild_id=target_guild_id)
    target_member = FakeMember(
        target_guild,
        DISCORD_ID,
        [],
        nick="Nome protegido",
        forbid_nickname=True,
    )
    bot = FakeBot(SimpleNamespace(**service_bundle))
    bot.guilds = [source_guild, target_guild]

    assert await RankSyncSystem(bot)._mirror_source_identity(target_member)
    assert target_member.get_role(target_role.id) is target_role
    assert target_member.nick == "Nome protegido"


@pytest.mark.asyncio
async def test_source_mapped_role_change_schedules_satellite_sync(service_bundle):
    source_role = FakeRole(20_001, "Membro Choque", position=2)
    target_role = FakeRole(20_002, "Membro Choque", position=2)
    source_guild = FakeGuild([source_role])
    target_guild = FakeGuild([target_role], guild_id=GUILD_ID + 1)
    await service_bundle["settings"].set(
        target_guild.id, "identity_source_guild_id", source_guild.id, DISCORD_ID
    )
    await service_bundle["settings"].set(
        target_guild.id,
        "identity_source_role_map",
        {str(source_role.id): target_role.id},
        DISCORD_ID,
    )
    before = FakeMember(source_guild, DISCORD_ID, [], nick="Mesmo nome")
    after = FakeMember(source_guild, DISCORD_ID, [source_role], nick="Mesmo nome")
    bot = FakeBot(SimpleNamespace(**service_bundle))
    bot.guilds = [source_guild, target_guild]
    cog = RankSyncSystem(bot)
    cog._schedule = AsyncMock()

    assert await cog._linked_satellite_guilds(source_guild.id) == [target_guild]
    await cog.on_member_update(before, after)

    cog._schedule.assert_awaited_once_with(after, source="DISCORD_ROLE_CHANGE")


@pytest.mark.asyncio
async def test_canonical_join_imports_previously_approved_satellite_identity(
    service_bundle,
):
    guild = FakeGuild([], guild_id=GUILD_ID)
    member = FakeMember(guild, DISCORD_ID + 77, [], nick="Novo recruta")
    importer = AsyncMock(return_value={"id": 91, "guild_id": GUILD_ID})
    services = SimpleNamespace(
        **service_bundle,
        recruitment=SimpleNamespace(import_approved_identity_to_source=importer),
    )
    bot = FakeBot(services)
    bot.user = SimpleNamespace(id=123_456)
    cog = RankSyncSystem(bot)

    await cog.on_member_join(member)

    importer.assert_awaited_once_with(
        GUILD_ID,
        member.id,
        actor_id=123_456,
    )


@pytest.mark.asyncio
async def test_developer_role_changes_only_the_nickname_and_reverts_when_removed(service_bundle):
    service = service_bundle["rank_sync"]
    database = service_bundle["database"]
    ranks, rank_ids = await seed_ranks(service_bundle, current_level=2)
    await database.execute(
        "UPDATE members SET mta_nick='Paiva' WHERE guild_id=? AND discord_id=?",
        (GUILD_ID, DISCORD_ID),
    )
    await database.execute("UPDATE ranks SET prefix='[CMD-G]' WHERE id=?", (rank_ids[2],))
    companion = FakeRole(77_777, "Companheiro de Farda")
    developer = FakeRole(DEVELOPER_NICKNAME_ROLE_ID, "Desenvolvedor")
    guild = FakeGuild([*ranks.values(), developer, companion])
    member = FakeMember(guild, DISCORD_ID, [ranks[2]], nick="[CMD-G] Paiva [77]")
    before = await service.sync_from_member(member, source="TEST_BASELINE")
    await service_bundle["settings"].set(GUILD_ID, "companion_role_id", companion.id, DISCORD_ID)
    member.roles.extend([developer, companion])

    assert await service.role_change_is_relevant(
        GUILD_ID, {ranks[2].id}, {ranks[2].id, developer.id}
    )
    result = await service.sync_from_member(member, source="DISCORD_ROLE_CHANGE")
    assert member.nick == result.expected_nickname == "[DEV] Paiva"
    assert result.rank_id == before.rank_id == rank_ids[2]
    assert result.access_profile == before.access_profile
    assert {r.id for r in member.roles} == {ranks[2].id, developer.id, companion.id}
    row = await database.fetchone(
        "SELECT character_id FROM members WHERE guild_id=? AND discord_id=?",
        (GUILD_ID, DISCORD_ID),
    )
    assert row["character_id"] == "77"

    member.roles = [ranks[2]]
    result = await service.sync_from_member(member, source="DISCORD_ROLE_CHANGE")
    assert member.nick == result.expected_nickname == "[CMD-G] Paiva [77]"


@pytest.mark.asyncio
@pytest.mark.parametrize("status,prefix", [("AWAY", "AUSENTE"), ("RESERVE", "RESERVA")])
async def test_developer_prefix_preserves_existing_temporary_status_rule(
    service_bundle, status, prefix
):
    service = service_bundle["rank_sync"]
    assert (
        await service._nickname_prefix_for_roles(
            GUILD_ID, "[CMD-G]", {DEVELOPER_NICKNAME_ROLE_ID}, status=status
        )
        == prefix
    )
