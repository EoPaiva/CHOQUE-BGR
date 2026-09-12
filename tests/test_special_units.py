from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import choque.database as database_module
from choque.audit import AuditService
from choque.config import Branding
from choque.database import Database
from choque.errors import ConflictError, ValidationError
from choque.members import MemberService
from choque.settings import SettingsService
from choque.special_units import UNIT_CODES, UNIT_FIXED_ROLE_IDS, SpecialUnitService
from choque.web_outbox import WebActionWorker
from cogs.special_unit_commands import (
    SpecialUnitCommands,
    UnitApplicationSelect,
    UnitCentralView,
    special_unit_role_name,
)

PRIMARY = 1146622062895579186
REC = 1541908574463070311
MEMBER = 655211515766505502
ACTOR = 326006642799804417


async def _bundle(tmp_path, *, rank_level: int = 1):
    database = Database(tmp_path / "special-units.db")
    await database.open()
    settings = SettingsService(database)
    audit = AuditService(database, settings, Branding())
    members = MemberService(database, audit)
    now = 1_700_000_000_000
    for level, name in ((1, "Recruta"), (2, "Soldado"), (3, "Cabo"), (5, "2º Sargento")):
        await database.execute(
            """
            INSERT INTO ranks(guild_id, name, prefix, level, active, created_at)
            VALUES (?, ?, '', ?, 1, ?)
            """,
            (PRIMARY, name, level, now),
        )
    rank = await database.fetchone(
        "SELECT id FROM ranks WHERE guild_id=? AND level=?", (PRIMARY, rank_level)
    )
    await members.create_or_update(
        PRIMARY,
        MEMBER,
        discord_nick=".gaspar33",
        mta_nick="Mecklove",
        character_id="4742",
        unit=None,
        rank_id=int(rank["id"]),
        actor_id=ACTOR,
    )
    await settings.set(REC, "identity_source_guild_id", PRIMARY, ACTOR)
    service = SpecialUnitService(database, settings, audit, clock=lambda: now)
    return database, settings, service


@pytest.mark.asyncio
async def test_approval_creates_membership_promotes_floor_and_queues_both_guilds(tmp_path):
    database, _, service = await _bundle(tmp_path, rank_level=1)
    for guild_id, base in ((PRIMARY, 100), (REC, 200)):
        await database.execute(
            """
            INSERT INTO special_unit_guild_resources(
                unit_code, guild_id, member_role_id, assistant_role_id,
                command_role_id, updated_at
            ) VALUES ('ROCAM', ?, ?, ?, ?, ?)
            """,
            (guild_id, base + 1, base + 2, base + 3, 1_700_000_000_000),
        )
    application = await service.submit_application(REC, MEMBER, "rocam")
    await service.assign(int(application["id"]), ACTOR, expected_version=1)
    decided = await service.decide(
        int(application["id"]),
        ACTOR,
        approved=True,
        reason="Aprovado pelo comando da unidade.",
        expected_version=2,
    )
    assert decided["status"] == "APPROVED"
    member = await database.fetchone(
        """
        SELECT m.unit, r.level FROM members m JOIN ranks r ON r.id=m.rank_id
        WHERE m.guild_id=? AND m.discord_id=?
        """,
        (PRIMARY, MEMBER),
    )
    assert dict(member) == {"unit": "ROCAM", "level": 3}
    membership = await database.fetchone(
        "SELECT * FROM special_unit_memberships WHERE member_id=? AND status='ACTIVE'",
        (application["member_id"],),
    )
    assert membership["unit_code"] == "ROCAM"
    assert membership["role_level"] == "MEMBER"
    actions = await database.fetchall(
        "SELECT guild_id, action_type, status FROM web_action_outbox ORDER BY id"
    )
    assert [(row["guild_id"], row["action_type"]) for row in actions] == [
        (PRIMARY, "RANK_SYNC"),
        (PRIMARY, "SPECIAL_UNIT_ROLE_SYNC"),
        (REC, "SPECIAL_UNIT_ROLE_SYNC"),
    ]
    notification = await database.fetchone(
        "SELECT notification_type, status FROM career_notifications WHERE target_discord_id=?",
        (MEMBER,),
    )
    assert dict(notification) == {"notification_type": "PROMOTION", "status": "PENDING"}
    await database.close()


@pytest.mark.asyncio
async def test_approval_never_demotes_higher_rank(tmp_path):
    database, _, service = await _bundle(tmp_path, rank_level=5)
    application = await service.submit_application(REC, MEMBER, "ELITE")
    await service.decide(
        int(application["id"]),
        ACTOR,
        approved=True,
        reason="Aprovado pelo comando da unidade.",
        expected_version=1,
    )
    row = await database.fetchone(
        """
        SELECT r.level FROM members m JOIN ranks r ON r.id=m.rank_id
        WHERE m.guild_id=? AND m.discord_id=?
        """,
        (PRIMARY, MEMBER),
    )
    assert row["level"] == 5
    assert (
        await database.fetchone(
            "SELECT id FROM personnel_actions WHERE correlation_id LIKE 'special-unit-rank:%'"
        )
        is None
    )
    await database.close()


@pytest.mark.asyncio
async def test_only_active_canonical_member_can_apply_and_open_application_is_unique(tmp_path):
    database, _, service = await _bundle(tmp_path)
    assert await service.linked_recruitment_guild_ids(PRIMARY) == [REC]
    await service.submit_application(REC, MEMBER, "TATICO")
    with pytest.raises(ConflictError, match="pendente"):
        await service.submit_application(REC, MEMBER, "ROCAM")
    with pytest.raises(ValidationError, match="membro ativo"):
        await service.submit_application(REC, 999, "ROCAM")
    await database.close()


@pytest.mark.asyncio
async def test_concurrent_decision_is_compare_and_set_and_self_review_is_blocked(tmp_path):
    database, _, service = await _bundle(tmp_path)
    application = await service.submit_application(REC, MEMBER, "CORREGEDORIA")
    with pytest.raises(ConflictError, match="própria"):
        await service.decide(
            int(application["id"]),
            MEMBER,
            approved=True,
            reason="Não permitido.",
            expected_version=1,
        )
    await service.decide(
        int(application["id"]),
        ACTOR,
        approved=False,
        reason="Requisitos ainda não atendidos.",
        expected_version=1,
    )
    with pytest.raises(ConflictError, match="já decidida"):
        await service.decide(
            int(application["id"]),
            ACTOR,
            approved=True,
            reason="Tentativa repetida.",
            expected_version=1,
        )
    assert not await database.fetchall("SELECT * FROM special_unit_memberships")
    await database.close()


@pytest.mark.asyncio
async def test_desired_roles_are_scoped_to_current_unit_and_level(tmp_path):
    database, _, service = await _bundle(tmp_path, rank_level=5)
    await database.execute(
        """
        INSERT INTO special_unit_guild_resources(
            unit_code, guild_id, member_role_id, assistant_role_id,
            command_role_id, updated_at
        ) VALUES
            ('ROCAM', ?, 101, 102, 103, 1),
            ('ELITE', ?, 201, 202, 203, 1)
        """,
        (PRIMARY, PRIMARY),
    )
    application = await service.submit_application(REC, MEMBER, "ELITE")
    await service.decide(
        int(application["id"]),
        ACTOR,
        approved=True,
        reason="Aprovado.",
        expected_version=1,
    )
    managed, desired = await service.desired_role_ids(PRIMARY, PRIMARY, MEMBER)
    assert managed == {101, 102, 103, 201, 202, 203}
    assert desired == {201}
    await database.close()


@pytest.mark.asyncio
async def test_command_level_is_hierarchical_and_leave_revokes_every_managed_role(tmp_path):
    database, _, service = await _bundle(tmp_path, rank_level=5)
    await service.upsert_guild_resource(
        "ROCAM",
        PRIMARY,
        category_id=10,
        central_channel_id=11,
        member_role_id=101,
        assistant_role_id=102,
        command_role_id=103,
    )
    application = await service.submit_application(REC, MEMBER, "ROCAM")
    await service.decide(
        int(application["id"]),
        ACTOR,
        approved=True,
        reason="Aprovado.",
        expected_version=1,
    )
    membership = await service.set_role_level(
        PRIMARY,
        "ROCAM",
        MEMBER,
        "COMMAND",
        actor_id=ACTOR,
        reason="Designação do comando.",
    )
    assert membership["role_level"] == "COMMAND"
    managed, desired = await service.desired_role_ids(PRIMARY, PRIMARY, MEMBER)
    assert managed == {101, 102, 103}
    assert desired == {101, 102, 103}

    await service.leave(
        PRIMARY,
        "ROCAM",
        MEMBER,
        actor_id=ACTOR,
        reason="Desligamento formal.",
    )
    _, desired_after = await service.desired_role_ids(PRIMARY, PRIMARY, MEMBER)
    assert desired_after == set()
    row = await database.fetchone(
        "SELECT status FROM special_unit_memberships WHERE member_id=?", (application["member_id"],)
    )
    assert row["status"] == "LEFT"
    await database.close()


@pytest.mark.asyncio
async def test_speed_member_assistant_command_and_no_role_states(tmp_path):
    database, _, service = await _bundle(tmp_path, rank_level=5)
    await service.upsert_guild_resource(
        "SPEED",
        PRIMARY,
        category_id=10,
        central_channel_id=11,
        member_role_id=301,
        assistant_role_id=302,
        command_role_id=303,
    )
    application = await service.submit_application(REC, MEMBER, "SPEED")
    await service.decide(
        int(application["id"]),
        ACTOR,
        approved=True,
        reason="Aprovado.",
        expected_version=1,
    )

    _, desired_member = await service.desired_role_ids(PRIMARY, PRIMARY, MEMBER)
    assert desired_member == {301}
    await service.set_role_level(
        PRIMARY, "SPEED", MEMBER, "ASSISTANT", actor_id=ACTOR, reason="Designação."
    )
    _, desired_assistant = await service.desired_role_ids(PRIMARY, PRIMARY, MEMBER)
    assert desired_assistant == {301, 302}
    await service.set_role_level(
        PRIMARY, "SPEED", MEMBER, "COMMAND", actor_id=ACTOR, reason="Designação."
    )
    managed, desired_command = await service.desired_role_ids(PRIMARY, PRIMARY, MEMBER)
    assert managed == {301, 302, 303}
    assert desired_command == {301, 302, 303}

    await service.leave(PRIMARY, "SPEED", MEMBER, actor_id=ACTOR, reason="Saída formal.")
    _, desired_none = await service.desired_role_ids(PRIMARY, PRIMARY, MEMBER)
    assert desired_none == set()
    events = await database.fetchall(
        "SELECT event_type FROM special_unit_events WHERE unit_code='SPEED' ORDER BY id"
    )
    assert [row["event_type"] for row in events] == [
        "APPLICATION_SUBMITTED",
        "APPLICATION_APPROVED",
        "ROLE_LEVEL_CHANGED",
        "ROLE_LEVEL_CHANGED",
        "MEMBER_LEFT",
    ]
    await database.close()


@pytest.mark.asyncio
async def test_transfer_from_legacy_goa_to_speed_keeps_one_active_unit(tmp_path):
    database, _, service = await _bundle(tmp_path, rank_level=5)
    for unit_code, base in (("GRAER", 400), ("SPEED", 500)):
        await service.upsert_guild_resource(
            unit_code,
            PRIMARY,
            category_id=base,
            central_channel_id=base + 1,
            member_role_id=base + 2,
            assistant_role_id=base + 3,
            command_role_id=base + 4,
        )

    graer_application = await service.submit_application(REC, MEMBER, "GOA")
    await service.decide(
        int(graer_application["id"]),
        ACTOR,
        approved=True,
        reason="Aprovado.",
        expected_version=1,
    )
    speed_application = await service.submit_application(REC, MEMBER, "SPEED")
    await service.decide(
        int(speed_application["id"]),
        ACTOR,
        approved=True,
        reason="Transferência aprovada.",
        expected_version=1,
    )

    memberships = await database.fetchall(
        "SELECT unit_code, status FROM special_unit_memberships ORDER BY id"
    )
    assert [dict(row) for row in memberships] == [
        {"unit_code": "GRAER", "status": "TRANSFERRED"},
        {"unit_code": "SPEED", "status": "ACTIVE"},
    ]
    managed, desired = await service.desired_role_ids(PRIMARY, PRIMARY, MEMBER)
    assert managed == {402, 403, 404, 502, 503, 504}
    assert desired == {502}
    member = await database.fetchone("SELECT unit FROM members WHERE discord_id=?", (MEMBER,))
    assert member["unit"] == "SPEED"
    await database.close()


@pytest.mark.asyncio
async def test_worker_converges_roles_without_touching_unmanaged_roles(tmp_path):
    database, settings, service = await _bundle(tmp_path, rank_level=5)
    await service.upsert_guild_resource(
        "ELITE",
        PRIMARY,
        category_id=10,
        central_channel_id=11,
        member_role_id=201,
        assistant_role_id=202,
        command_role_id=203,
    )
    application = await service.submit_application(REC, MEMBER, "ELITE")
    await service.decide(
        int(application["id"]),
        ACTOR,
        approved=True,
        reason="Aprovado.",
        expected_version=1,
    )

    class Role:
        def __init__(self, role_id: int) -> None:
            self.id = role_id

    class Guild:
        id = PRIMARY

        def __init__(self) -> None:
            self.roles = {role_id: Role(role_id) for role_id in (201, 202, 203, 999)}

        def get_role(self, role_id: int):
            return self.roles.get(role_id)

    class Member:
        id = MEMBER

        def __init__(self, guild: Guild) -> None:
            self.roles = [guild.roles[202], guild.roles[999]]

        async def remove_roles(self, *roles, reason: str, atomic: bool) -> None:
            removed = {role.id for role in roles}
            self.roles = [role for role in self.roles if role.id not in removed]

        async def add_roles(self, *roles, reason: str, atomic: bool) -> None:
            self.roles.extend(role for role in roles if role not in self.roles)

    guild = Guild()
    member = Member(guild)
    audit = AuditService(database, settings, Branding())
    worker = WebActionWorker(
        database,
        SimpleNamespace(),
        audit,
        SimpleNamespace(),
        special_units=service,
    )
    await worker._sync_special_unit_roles(  # noqa: SLF001
        {
            "id": 700,
            "guild_id": PRIMARY,
            "requested_by": ACTOR,
            "correlation_id": "test-special-unit-sync",
        },
        {"canonical_guild_id": PRIMARY},
        guild,
        member,
    )
    assert {role.id for role in member.roles} == {201, 999}
    await database.close()


def test_special_unit_roles_use_function_emoji_and_project_small_caps_font():
    assert special_unit_role_name("ROCAM", "MEMBER") == "🏍️ ʀᴏᴄᴀᴍ"
    assert special_unit_role_name("TATICO", "COMMAND") == "🚓 ᴄᴏᴍᴀɴᴅᴏ • ᴛᴀᴛɪᴄᴏ"
    assert special_unit_role_name("ELITE", "ASSISTANT") == "💀 ᴀᴜxɪʟɪᴀʀ • ᴇʟɪᴛᴇ"
    assert special_unit_role_name("CORREGEDORIA", "COMMAND") == "⚖️ ᴄᴏᴍᴀɴᴅᴏ • ᴄᴏʀʀᴇɢᴇᴅᴏʀɪᴀ"
    assert special_unit_role_name("GRAER", "MEMBER") == "🚁 ɢʀᴀᴇʀ"
    assert special_unit_role_name("GRAER", "ASSISTANT") == "🚁 ᴀᴜxɪʟɪᴀʀ • ɢʀᴀᴇʀ"
    assert special_unit_role_name("GRAER", "COMMAND") == "🚁 ᴄᴏᴍᴀɴᴅᴏ • ɢʀᴀᴇʀ"
    assert special_unit_role_name("SPEED", "MEMBER") == "⚡ ꜱᴘᴇᴇᴅ"
    assert special_unit_role_name("SPEED", "ASSISTANT") == "⚡ ᴀᴜxɪʟɪᴀʀ • ꜱᴘᴇᴇᴅ"
    assert special_unit_role_name("SPEED", "COMMAND") == "⚡ ᴄᴏᴍᴀɴᴅᴏ • ꜱᴘᴇᴇᴅ"


def test_special_unit_catalog_accepts_legacy_goa_as_graer_and_includes_speed():
    assert SpecialUnitService.normalize_unit("GOA") == "GRAER"
    assert SpecialUnitService.normalize_unit("graer") == "GRAER"
    assert SpecialUnitService.normalize_unit("speed") == "SPEED"
    assert "GOA" not in UNIT_CODES
    assert {"GRAER", "SPEED"} <= UNIT_CODES
    assert UNIT_FIXED_ROLE_IDS["SPEED"] == {
        "COMMAND": 1547345142967566438,
        "ASSISTANT": 1547345391295533196,
        "MEMBER": 1547345684074598441,
    }


@pytest.mark.asyncio
async def test_unit_panels_list_speed_and_graer_and_keep_legacy_buttons_compatible():
    select = UnitApplicationSelect()
    values = {option.value for option in select.options}
    assert values == UNIT_CODES
    assert "SPEED" in values
    assert "GRAER" in values
    assert "GOA" not in values

    legacy_view = UnitCentralView("GOA", custom_id_code="GOA")
    assert legacy_view.unit_code == "GRAER"
    assert {item.custom_id for item in legacy_view.children} == {
        "choque:special-unit:goa:members:v1",
        "choque:special-unit:goa:tags:v1",
        "choque:special-unit:goa:records:v1",
        "choque:special-unit:goa:courses:v1",
        "choque:special-unit:goa:admin:v1",
    }


@pytest.mark.asyncio
async def test_role_provisioning_uses_fixed_ids_through_the_shared_path():
    fixed_role = AsyncMock(side_effect=lambda _guild, role_id, name, _color: (role_id, name))
    dynamic_role = AsyncMock(side_effect=lambda _guild, name, _color: (0, name))
    cog = object.__new__(SpecialUnitCommands)
    cog._ensure_fixed_role = fixed_role
    cog._ensure_role = dynamic_role
    cog.services = SimpleNamespace(
        database=SimpleNamespace(fetchall=AsyncMock(return_value=[]))
    )

    provisioned = await SpecialUnitCommands._provision_roles(cog, SimpleNamespace(id=PRIMARY))

    assert set(provisioned) == UNIT_CODES
    fixed_calls = {(call.args[1], call.args[2]) for call in fixed_role.await_args_list}
    for unit_code in ("GRAER", "SPEED"):
        for level, role_id in UNIT_FIXED_ROLE_IDS[unit_code].items():
            assert (role_id, special_unit_role_name(unit_code, level)) in fixed_calls
    assert fixed_role.await_count == 6
    assert dynamic_role.await_count == 12


@pytest.mark.asyncio
async def test_graer_provisioning_reuses_migrated_resource_role_ids():
    fixed_role = AsyncMock(side_effect=lambda _guild, role_id, name, _color: (role_id, name))
    dynamic_role = AsyncMock(side_effect=lambda _guild, name, _color: (0, name))
    cog = object.__new__(SpecialUnitCommands)
    cog._ensure_fixed_role = fixed_role
    cog._ensure_role = dynamic_role
    cog.services = SimpleNamespace(
        database=SimpleNamespace(
            fetchall=AsyncMock(
                return_value=[
                    {
                        "unit_code": "GRAER",
                        "member_role_id": 21,
                        "assistant_role_id": 22,
                        "command_role_id": 23,
                    }
                ]
            )
        )
    )

    await SpecialUnitCommands._provision_roles(cog, SimpleNamespace(id=REC))

    fixed_ids = {call.args[1] for call in fixed_role.await_args_list}
    assert {21, 22, 23} <= fixed_ids
    assert not set(UNIT_FIXED_ROLE_IDS["GRAER"].values()).intersection(fixed_ids)


@pytest.mark.asyncio
async def test_migration_86_preserves_goa_data_and_adds_speed(tmp_path, monkeypatch):
    original_migrations = database_module.MIGRATIONS
    monkeypatch.setattr(
        database_module,
        "MIGRATIONS",
        tuple(migration for migration in original_migrations if migration[0] <= 85),
    )
    path = tmp_path / "special-unit-migration-86.db"
    database = Database(path)
    await database.open()
    now = 1_700_000_000_000
    member_id = await database.execute(
        """
        INSERT INTO members(
            guild_id, discord_id, mta_nick, unit, joined_at, created_at, updated_at
        ) VALUES (?, ?, 'Legacy_GOA', 'GOA', ?, ?, ?)
        """,
        (PRIMARY, MEMBER, now, now, now),
    )
    await database.execute(
        """
        INSERT INTO special_unit_guild_resources(
            unit_code, guild_id, category_id, central_channel_id, panel_message_id,
            member_role_id, assistant_role_id, command_role_id, updated_at
        ) VALUES ('GOA', ?, 11, 12, 13, 14, 15, 16, ?)
        """,
        (PRIMARY, now),
    )
    application_id = await database.execute(
        """
        INSERT INTO special_unit_applications(
            recruitment_guild_id, canonical_guild_id, member_id, discord_id,
            unit_code, status, submitted_at, updated_at
        ) VALUES (?, ?, ?, ?, 'GOA', 'APPROVED', ?, ?)
        """,
        (REC, PRIMARY, member_id, MEMBER, now, now),
    )
    await database.execute(
        """
        INSERT INTO special_unit_memberships(
            canonical_guild_id, member_id, discord_id, unit_code, role_level,
            status, joined_at, updated_at
        ) VALUES (?, ?, ?, 'GOA', 'COMMAND', 'ACTIVE', ?, ?)
        """,
        (PRIMARY, member_id, MEMBER, now, now),
    )
    await database.execute(
        """
        INSERT INTO special_unit_events(
            canonical_guild_id, unit_code, member_id, application_id,
            event_type, correlation_id, created_at
        ) VALUES (?, 'GOA', ?, ?, 'APPLICATION_APPROVED', 'legacy-goa-event', ?)
        """,
        (PRIMARY, member_id, application_id, now),
    )
    await database.execute(
        """
        INSERT INTO panels(guild_id, panel_type, channel_id, message_id, updated_at)
        VALUES (?, 'special_unit_central:GOA', 12, 13, ?)
        """,
        (PRIMARY, now),
    )
    await database.execute(
        """
        INSERT INTO activity_absence_alerts(
            guild_id, member_id, discord_id, unit_code, cycle_started_at,
            threshold_days, status, created_at, updated_at
        ) VALUES (?, ?, ?, 'GOA', ?, 3, 'PENDING', ?, ?)
        """,
        (PRIMARY, member_id, MEMBER, now, now, now),
    )
    form_id = await database.execute(
        """
        INSERT INTO recruitment_form_versions(
            guild_id, version_number, status, created_at
        ) VALUES (?, 1, 'PUBLISHED', ?)
        """,
        (REC, now),
    )
    campaign_id = await database.execute(
        """
        INSERT INTO recruitment_campaigns(
            guild_id, public_id, name, status, form_version_id, created_at, updated_at
        ) VALUES (?, 'legacy-campaign', 'Legacy campaign', 'ARCHIVED', ?, ?, ?)
        """,
        (REC, form_id, now, now),
    )
    recruitment_application_id = await database.execute(
        """
        INSERT INTO recruitment_applications(
            guild_id, public_id, campaign_id, form_version_id, discord_id,
            bgr_id, candidate_nick, age, status, idempotency_key, started_at,
            created_at, updated_at, requested_unit_code
        ) VALUES (
            ?, 'legacy-unit-application', ?, ?, ?, 'legacy-bgr', 'Legacy_GOA',
            18, 'APPROVED', 'legacy-unit-idempotency', ?, ?, ?, 'GOA'
        )
        """,
        (REC, campaign_id, form_id, MEMBER + 1, now, now, now),
    )
    await database.close()

    monkeypatch.setattr(database_module, "MIGRATIONS", original_migrations)
    upgraded = Database(path)
    await upgraded.open()

    catalog = await upgraded.fetchall(
        "SELECT code, sort_order FROM special_units WHERE code IN ('GOA','GRAER','SPEED') ORDER BY code"
    )
    assert [dict(row) for row in catalog] == [
        {"code": "GRAER", "sort_order": 50},
        {"code": "SPEED", "sort_order": 60},
    ]
    for table in (
        "special_unit_guild_resources",
        "special_unit_applications",
        "special_unit_memberships",
        "special_unit_events",
    ):
        rows = await upgraded.fetchall(f"SELECT unit_code FROM {table}")
        assert [row["unit_code"] for row in rows] == ["GRAER"]
    resource = await upgraded.fetchone(
        "SELECT * FROM special_unit_guild_resources WHERE unit_code='GRAER'"
    )
    assert (resource["category_id"], resource["member_role_id"], resource["command_role_id"]) == (
        11,
        14,
        16,
    )
    member = await upgraded.fetchone("SELECT unit FROM members WHERE id=?", (member_id,))
    assert member["unit"] == "GRAER"
    absence = await upgraded.fetchone(
        "SELECT unit_code FROM activity_absence_alerts WHERE member_id=?", (member_id,)
    )
    assert absence["unit_code"] == "GRAER"
    panel = await upgraded.fetchone("SELECT panel_type FROM panels WHERE guild_id=?", (PRIMARY,))
    assert panel["panel_type"] == "special_unit_central:GRAER"
    recruitment_application = await upgraded.fetchone(
        "SELECT requested_unit_code FROM recruitment_applications WHERE id=?",
        (recruitment_application_id,),
    )
    assert recruitment_application["requested_unit_code"] == "GRAER"
    assert not await upgraded.fetchall("PRAGMA foreign_key_check")
    assert (await upgraded.fetchone("PRAGMA quick_check"))[0] == "ok"
    assert (await upgraded.fetchone("SELECT MAX(version) FROM schema_migrations"))[0] == database_module.MIGRATIONS[-1][0]
    await upgraded.close()

    await upgraded.open()
    assert (await upgraded.fetchone("SELECT COUNT(*) FROM special_units WHERE code='GRAER'"))[0] == 1
    assert (await upgraded.fetchone("SELECT COUNT(*) FROM special_units WHERE code='SPEED'"))[0] == 1
    assert not await upgraded.fetchall(
        "SELECT code FROM special_units WHERE code='GOA'"
    )
    assert (await upgraded.fetchone("SELECT COUNT(*) FROM special_unit_memberships"))[0] == 1
    assert not await upgraded.fetchall("PRAGMA foreign_key_check")
    await upgraded.close()
