from __future__ import annotations

import asyncio
import sqlite3

import pytest

import choque.database as database_module
from choque.audit import AuditService
from choque.config import Branding
from choque.database import Database
from choque.errors import ConflictError, NotFoundError, ValidationError
from choque.invasions import InvasionService
from choque.members import MemberService
from choque.settings import SettingsService

GUILD_ID = 1146622062895579186
MEMBER_ID = 681619566450704384
ACTOR_ID = 326006642799804417
NOW = 1_700_000_000_000
SCHEDULED_AT = NOW + 7 * 24 * 60 * 60 * 1000


async def _bundle(tmp_path):
    database = Database(tmp_path / "invasions.db")
    await database.open()
    settings = SettingsService(database)
    audit = AuditService(database, settings, Branding())
    members = MemberService(database, audit)
    await members.create_or_update(
        GUILD_ID,
        MEMBER_ID,
        discord_nick="Militar",
        mta_nick="Militar_Test",
        character_id="095",
        unit="BGR",
        rank_id=None,
        actor_id=ACTOR_ID,
    )
    service = InvasionService(database, audit, clock=lambda: NOW)
    return database, service


async def _add_member(database: Database, discord_id: int) -> None:
    await database.execute(
        """
        INSERT INTO members(
            guild_id, discord_id, mta_nick, status, joined_at, created_at, updated_at
        ) VALUES (?, ?, ?, 'ACTIVE', ?, ?, ?)
        """,
        (GUILD_ID, discord_id, f"Member_{discord_id}", NOW, NOW, NOW),
    )


async def _confirmed_application(service: InvasionService, invasion_id: int, discord_id: int):
    application = await service.register_interest(GUILD_ID, invasion_id, discord_id)
    application = await service.confirm_setup(
        GUILD_ID, int(application["id"]), ACTOR_ID, expected_version=1
    )
    application = await service.submit_application(
        GUILD_ID, int(application["id"]), discord_id, expected_version=2
    )
    return await service.decide_application(
        GUILD_ID,
        int(application["id"]),
        ACTOR_ID,
        approved=True,
        expected_version=3,
        reason="Confirmado para a escala.",
    )


@pytest.mark.asyncio
async def test_invasion_migrations_are_applied_and_database_is_consistent(tmp_path):
    database, _ = await _bundle(tmp_path)
    try:
        version = await database.fetchone("SELECT version FROM schema_migrations WHERE version=95")
        latest = await database.fetchone("SELECT MAX(version) AS version FROM schema_migrations")
        integrity = await database.fetchone("PRAGMA integrity_check")
        foreign_keys = await database.fetchall("PRAGMA foreign_key_check")

        assert version["version"] == 95
        assert latest["version"] == database_module.MIGRATIONS[-1][0]
        assert integrity[0] == "ok"
        assert foreign_keys == []
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_invasion_migrations_upgrade_existing_v94_database_without_losing_members(
    tmp_path, monkeypatch
):
    path = tmp_path / "invasions-v94.db"
    all_migrations = database_module.MIGRATIONS
    monkeypatch.setattr(
        database_module,
        "MIGRATIONS",
        tuple(migration for migration in all_migrations if migration[0] <= 94),
    )
    legacy = Database(path)
    await legacy.open()
    await legacy.execute(
        """
        INSERT INTO members(
            guild_id, discord_id, mta_nick, status, joined_at, created_at, updated_at
        ) VALUES (?, ?, 'Legacy_Member', 'ACTIVE', ?, ?, ?)
        """,
        (GUILD_ID, MEMBER_ID, NOW, NOW, NOW),
    )
    await legacy.close()

    monkeypatch.setattr(database_module, "MIGRATIONS", all_migrations)
    upgraded = Database(path)
    await upgraded.open()
    try:
        assert (await upgraded.fetchone("SELECT MAX(version) FROM schema_migrations"))[
            0
        ] == database_module.MIGRATIONS[-1][0]
        assert (
            await upgraded.fetchone(
                "SELECT mta_nick FROM members WHERE guild_id=? AND discord_id=?",
                (GUILD_ID, MEMBER_ID),
            )
        )["mta_nick"] == "Legacy_Member"
        assert await upgraded.fetchone(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='invasion_templates'"
        )
        assert not await upgraded.fetchall("PRAGMA foreign_key_check")
        assert (await upgraded.fetchone("PRAGMA quick_check"))[0] == "ok"
    finally:
        await upgraded.close()


@pytest.mark.asyncio
async def test_migration_096_is_safe_when_bot_and_api_start_concurrently(tmp_path, monkeypatch):
    all_migrations = database_module.MIGRATIONS
    for attempt in range(6):
        path = tmp_path / f"invasions-concurrent-v95-{attempt}.db"
        monkeypatch.setattr(
            database_module,
            "MIGRATIONS",
            tuple(migration for migration in all_migrations if migration[0] <= 95),
        )
        previous = Database(path)
        await previous.open()
        await previous.close()
        # A second serial open creates the normal pre-migration backup marker,
        # keeping this test focused on the migration lock rather than file copy.
        previous = Database(path)
        await previous.open()
        await previous.close()

        monkeypatch.setattr(database_module, "MIGRATIONS", all_migrations)
        bot_database = Database(path)
        api_database = Database(path)
        try:
            await asyncio.gather(bot_database.open(), api_database.open())
            rows = await bot_database.fetchall(
                "SELECT COUNT(*) AS total FROM schema_migrations WHERE version=96"
            )
            assert rows[0]["total"] == 1
            assert not await bot_database.fetchall("PRAGMA foreign_key_check")
        finally:
            await bot_database.close()
            await api_database.close()


@pytest.mark.asyncio
async def test_default_templates_are_idempotent_with_owner_confirmed_cdd_capacity(tmp_path):
    database, service = await _bundle(tmp_path)
    try:
        first = await service.ensure_default_templates(GUILD_ID, ACTOR_ID)
        second = await service.ensure_default_templates(GUILD_ID, ACTOR_ID)

        assert len(first) == len(second) == 2
        assert {row["code"]: row["status"] for row in second} == {
            "CDD": "ACTIVE",
            "JACARE": "ACTIVE",
        }
        jacare = await service.template_squads(GUILD_ID, "jacare")
        assert [
            (row["code"], row["capacity"], row["frequency"], row["reserve_slots"]) for row in jacare
        ] == [
            ("P1", 10, 60, 2),
            ("P2", 10, 61, 2),
            ("PARKOUR", 6, 62, 2),
            ("TRONCO", 15, 63, 2),
        ]
        cdd = await service.template_squads(GUILD_ID, "CDD")
        assert [(row["code"], row["capacity"], row["frequency"]) for row in cdd] == [
            ("P1", 10, 60),
            ("P2", 12, 61),
            ("P3", 14, 62),
            ("CORINGAS", 50, 63),
        ]
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_cdd_cannot_create_operation_until_coringas_capacity_is_configured(tmp_path):
    database, service = await _bundle(tmp_path)
    try:
        await service.ensure_default_templates(GUILD_ID, ACTOR_ID)
        # Legacy installations had an unresolved capacity. Keep their safety gate covered.
        await database.execute("UPDATE invasion_templates SET status='DRAFT' WHERE code='CDD'")
        await database.execute(
            "UPDATE invasion_template_squads SET capacity=NULL WHERE code='CORINGAS'"
        )
        with pytest.raises(ValidationError, match="configuração pendente"):
            await service.create_invasion(
                GUILD_ID, "CDD", SCHEDULED_AT, "America/Sao_Paulo", ACTOR_ID
            )

        template = await service.configure_squad_capacity(
            GUILD_ID,
            "CDD",
            "CORINGAS",
            8,
            ACTOR_ID,
            expected_version=1,
        )
        assert template["status"] == "ACTIVE"
        assert template["version"] == 2

        invasion = await service.create_invasion(
            GUILD_ID, "CDD", SCHEDULED_AT, "America/Sao_Paulo", ACTOR_ID
        )
        assert invasion["template_version"] == 2
        squads = await service.invasion_squads(GUILD_ID, int(invasion["id"]))
        assert {row["code"]: row["capacity"] for row in squads}["CORINGAS"] == 8
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_operation_snapshots_template_and_materializes_checkin_window(tmp_path):
    database, service = await _bundle(tmp_path)
    try:
        await service.ensure_default_templates(GUILD_ID, ACTOR_ID)
        invasion = await service.create_invasion(
            GUILD_ID,
            "JACARE",
            SCHEDULED_AT,
            "America/Sao_Paulo",
            ACTOR_ID,
            title="Operação Jacaré",
        )

        assert invasion["checkin_open_at"] == SCHEDULED_AT - 30 * 60 * 1000
        assert invasion["checkin_close_at"] == SCHEDULED_AT - 10 * 60 * 1000
        assert invasion["version"] == 1
        snapshot = await service.invasion_squads(GUILD_ID, int(invasion["id"]))
        assert snapshot[0]["capacity"] == 10

        await service.configure_squad_capacity(
            GUILD_ID, "JACARE", "P1", 11, ACTOR_ID, expected_version=1
        )
        unchanged = await service.invasion_squads(GUILD_ID, int(invasion["id"]))
        assert unchanged[0]["capacity"] == 10
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_registration_requires_setup_before_application_and_uses_cas(tmp_path):
    database, service = await _bundle(tmp_path)
    try:
        await service.ensure_default_templates(GUILD_ID, ACTOR_ID)
        invasion = await service.create_invasion(
            GUILD_ID, "JACARE", SCHEDULED_AT, "America/Sao_Paulo", ACTOR_ID
        )
        invasion = await service.open_registration(
            GUILD_ID, int(invasion["id"]), ACTOR_ID, expected_version=1
        )
        assert invasion["status"] == "REGISTRATION_OPEN"
        assert invasion["version"] == 2
        with pytest.raises(ConflictError, match="não está em rascunho"):
            await service.open_registration(
                GUILD_ID, int(invasion["id"]), ACTOR_ID, expected_version=1
            )

        application = await service.register_interest(GUILD_ID, int(invasion["id"]), MEMBER_ID)
        assert application["status"] == "AWAITING_SETUP"
        with pytest.raises(ConflictError, match="setagem"):
            await service.submit_application(
                GUILD_ID, int(application["id"]), MEMBER_ID, expected_version=1
            )

        application = await service.confirm_setup(
            GUILD_ID, int(application["id"]), ACTOR_ID, expected_version=1
        )
        assert application["status"] == "READY"
        application = await service.submit_application(
            GUILD_ID, int(application["id"]), MEMBER_ID, expected_version=2
        )
        assert application["status"] == "CANDIDATE"
        assert application["version"] == 3

        events = await database.fetchall("SELECT event_type FROM invasion_events ORDER BY id")
        assert [row["event_type"] for row in events] == [
            "INVASION_CREATED",
            "REGISTRATION_OPENED",
            "INTEREST_REGISTERED",
            "SETUP_CONFIRMED",
            "APPLICATION_SUBMITTED",
        ]
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_duplicate_interest_is_rejected_under_concurrency(tmp_path):
    database, service = await _bundle(tmp_path)
    try:
        await service.ensure_default_templates(GUILD_ID, ACTOR_ID)
        invasion = await service.create_invasion(
            GUILD_ID, "JACARE", SCHEDULED_AT, "America/Sao_Paulo", ACTOR_ID
        )
        invasion = await service.open_registration(
            GUILD_ID, int(invasion["id"]), ACTOR_ID, expected_version=1
        )

        results = await asyncio.gather(
            service.register_interest(GUILD_ID, int(invasion["id"]), MEMBER_ID),
            service.register_interest(GUILD_ID, int(invasion["id"]), MEMBER_ID),
            return_exceptions=True,
        )
        assert sum(not isinstance(result, Exception) for result in results) == 1
        assert sum(isinstance(result, ConflictError) for result in results) == 1
        total = await database.fetchone(
            "SELECT COUNT(*) AS total FROM invasion_applications WHERE invasion_id=?",
            (invasion["id"],),
        )
        assert total["total"] == 1
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_interest_is_rejected_when_setup_deadline_has_closed(tmp_path):
    database, service = await _bundle(tmp_path)
    try:
        await service.ensure_default_templates(GUILD_ID, ACTOR_ID)
        invasion = await service.create_invasion(
            GUILD_ID,
            "JACARE",
            SCHEDULED_AT,
            "America/Sao_Paulo",
            ACTOR_ID,
            setup_deadline_at=NOW,
        )
        invasion = await service.open_registration(
            GUILD_ID, int(invasion["id"]), ACTOR_ID, expected_version=1
        )

        with pytest.raises(ConflictError, match="prazo de setagem"):
            await service.register_interest(GUILD_ID, int(invasion["id"]), MEMBER_ID)
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_identity_is_revalidated_after_discord_rebind_and_dismissal(tmp_path):
    database, service = await _bundle(tmp_path)
    rebound_discord_id = MEMBER_ID + 1
    try:
        await service.ensure_default_templates(GUILD_ID, ACTOR_ID)
        invasion = await service.create_invasion(
            GUILD_ID, "JACARE", SCHEDULED_AT, "America/Sao_Paulo", ACTOR_ID
        )
        invasion = await service.open_registration(
            GUILD_ID, int(invasion["id"]), ACTOR_ID, expected_version=1
        )
        application = await service.register_interest(GUILD_ID, int(invasion["id"]), MEMBER_ID)
        application = await service.confirm_setup(
            GUILD_ID, int(application["id"]), ACTOR_ID, expected_version=1
        )

        await database.execute(
            """
            UPDATE members SET discord_id=?, status='DISMISSED', updated_at=?
            WHERE guild_id=? AND discord_id=?
            """,
            (rebound_discord_id, NOW, GUILD_ID, MEMBER_ID),
        )
        rebound = await service.get_application(GUILD_ID, int(application["id"]))
        assert rebound["discord_id"] == rebound_discord_id
        with pytest.raises(NotFoundError):
            await service.submit_application(
                GUILD_ID, int(application["id"]), MEMBER_ID, expected_version=2
            )
        with pytest.raises(ValidationError, match="identidade ativa"):
            await service.submit_application(
                GUILD_ID, int(application["id"]), rebound_discord_id, expected_version=2
            )
        unchanged = await service.get_application(GUILD_ID, int(application["id"]))
        assert unchanged["status"] == "READY"
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_schema_rejects_cross_guild_and_cross_operation_relations(tmp_path):
    database, service = await _bundle(tmp_path)
    other_guild_id = GUILD_ID + 1
    try:
        await service.ensure_default_templates(GUILD_ID, ACTOR_ID)
        await service.ensure_default_templates(other_guild_id, ACTOR_ID)
        first = await service.create_invasion(
            GUILD_ID, "JACARE", SCHEDULED_AT, "America/Sao_Paulo", ACTOR_ID
        )
        second = await service.create_invasion(
            GUILD_ID, "JACARE", SCHEDULED_AT + 1, "America/Sao_Paulo", ACTOR_ID
        )
        template = await database.fetchone(
            "SELECT id FROM invasion_templates WHERE guild_id=? AND code='JACARE'",
            (GUILD_ID,),
        )

        with pytest.raises(sqlite3.IntegrityError):
            await database.execute(
                """
                INSERT INTO invasions(
                    guild_id, template_id, template_version, title, scheduled_at,
                    timezone, checkin_open_at, checkin_close_at,
                    created_by, created_at, updated_at
                ) VALUES (?, ?, 1, 'Cross guild', ?, 'UTC', ?, ?, ?, ?, ?)
                """,
                (
                    other_guild_id,
                    template["id"],
                    SCHEDULED_AT,
                    SCHEDULED_AT - 30 * 60 * 1000,
                    SCHEDULED_AT - 10 * 60 * 1000,
                    ACTOR_ID,
                    NOW,
                    NOW,
                ),
            )

        first = await service.open_registration(
            GUILD_ID, int(first["id"]), ACTOR_ID, expected_version=1
        )
        application = await service.register_interest(GUILD_ID, int(first["id"]), MEMBER_ID)
        with pytest.raises(sqlite3.IntegrityError):
            await database.execute(
                """
                INSERT INTO invasion_events(
                    guild_id, invasion_id, application_id, event_type,
                    correlation_id, created_at
                ) VALUES (?, ?, ?, 'INVALID_CROSS_OPERATION', 'invalid-cross-operation', ?)
                """,
                (GUILD_ID, second["id"], application["id"], NOW),
            )

        with pytest.raises(sqlite3.IntegrityError):
            await database.execute(
                """
                INSERT INTO invasion_applications(
                    guild_id, invasion_id, member_id, discord_id, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    other_guild_id,
                    first["id"],
                    application["member_id"],
                    MEMBER_ID,
                    NOW,
                    NOW,
                ),
            )
        assert not await database.fetchall("PRAGMA foreign_key_check")
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_positions_and_squad_capacity_are_enforced(tmp_path):
    database, service = await _bundle(tmp_path)
    second_member = MEMBER_ID + 10
    third_member = MEMBER_ID + 11
    fourth_member = MEMBER_ID + 12
    try:
        await _add_member(database, second_member)
        await _add_member(database, third_member)
        await _add_member(database, fourth_member)
        await service.ensure_default_templates(GUILD_ID, ACTOR_ID)
        await service.configure_squad_capacity(
            GUILD_ID, "JACARE", "P1", 1, ACTOR_ID, expected_version=1
        )
        invasion = await service.create_invasion(
            GUILD_ID, "JACARE", SCHEDULED_AT, "America/Sao_Paulo", ACTOR_ID
        )
        positions = await service.list_positions(GUILD_ID, int(invasion["id"]))
        assert len(positions) == 19
        assert sum(row["kind"] == "LEADERSHIP" for row in positions) == 12
        assert sum(row["kind"] == "VEHICLE" for row in positions) == 7
        invasion = await service.open_registration(
            GUILD_ID, int(invasion["id"]), ACTOR_ID, expected_version=1
        )
        first = await _confirmed_application(service, int(invasion["id"]), MEMBER_ID)
        second = await _confirmed_application(service, int(invasion["id"]), second_member)
        third = await _confirmed_application(service, int(invasion["id"]), third_member)
        fourth = await _confirmed_application(service, int(invasion["id"]), fourth_member)

        assignment = await service.assign_candidate(
            GUILD_ID,
            int(invasion["id"]),
            int(first["id"]),
            ACTOR_ID,
            assignment_type="MEMBER",
            squad_code="P1",
        )
        assert assignment["status"] == "ACTIVE"
        with pytest.raises(ConflictError, match="vagas titulares"):
            await service.assign_candidate(
                GUILD_ID,
                int(invasion["id"]),
                int(second["id"]),
                ACTOR_ID,
                assignment_type="MEMBER",
                squad_code="P1",
            )
        reserve = await service.assign_candidate(
            GUILD_ID,
            int(invasion["id"]),
            int(second["id"]),
            ACTOR_ID,
            assignment_type="RESERVE",
            squad_code="P1",
        )
        assert reserve["assignment_type"] == "RESERVE"
        await service.assign_candidate(
            GUILD_ID,
            int(invasion["id"]),
            int(third["id"]),
            ACTOR_ID,
            assignment_type="RESERVE",
            squad_code="P1",
        )
        with pytest.raises(ConflictError, match="vagas de reserva"):
            await service.assign_candidate(
                GUILD_ID,
                int(invasion["id"]),
                int(fourth["id"]),
                ACTOR_ID,
                assignment_type="RESERVE",
                squad_code="P1",
            )
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_leadership_and_vehicle_positions_are_exclusive(tmp_path):
    database, service = await _bundle(tmp_path)
    second_member = MEMBER_ID + 20
    try:
        await _add_member(database, second_member)
        await service.ensure_default_templates(GUILD_ID, ACTOR_ID)
        invasion = await service.create_invasion(
            GUILD_ID, "JACARE", SCHEDULED_AT, "America/Sao_Paulo", ACTOR_ID
        )
        invasion = await service.open_registration(
            GUILD_ID, int(invasion["id"]), ACTOR_ID, expected_version=1
        )
        first = await _confirmed_application(service, int(invasion["id"]), MEMBER_ID)
        second = await _confirmed_application(service, int(invasion["id"]), second_member)

        leader = await service.assign_candidate(
            GUILD_ID,
            int(invasion["id"]),
            int(first["id"]),
            ACTOR_ID,
            assignment_type="LEADERSHIP",
            squad_code="P2",
            position_code="LEADER",
        )
        assert leader["position_id"] is not None
        with pytest.raises(ConflictError, match="posição escolhida"):
            await service.assign_candidate(
                GUILD_ID,
                int(invasion["id"]),
                int(second["id"]),
                ACTOR_ID,
                assignment_type="LEADERSHIP",
                squad_code="P2",
                position_code="LEADER",
            )
        pilot = await service.assign_candidate(
            GUILD_ID,
            int(invasion["id"]),
            int(second["id"]),
            ACTOR_ID,
            assignment_type="VEHICLE",
            position_code="HELI_PILOT",
        )
        assert pilot["squad_id"] is None
        assert pilot["position_id"] is not None
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_assignment_replacement_is_atomic_and_preserves_position(tmp_path):
    database, service = await _bundle(tmp_path)
    second_member = MEMBER_ID + 30
    try:
        await _add_member(database, second_member)
        await service.ensure_default_templates(GUILD_ID, ACTOR_ID)
        invasion = await service.create_invasion(
            GUILD_ID, "JACARE", SCHEDULED_AT, "America/Sao_Paulo", ACTOR_ID
        )
        invasion = await service.open_registration(
            GUILD_ID, int(invasion["id"]), ACTOR_ID, expected_version=1
        )
        first = await _confirmed_application(service, int(invasion["id"]), MEMBER_ID)
        replacement = await _confirmed_application(service, int(invasion["id"]), second_member)
        current = await service.assign_candidate(
            GUILD_ID,
            int(invasion["id"]),
            int(first["id"]),
            ACTOR_ID,
            assignment_type="LEADERSHIP",
            squad_code="P1",
            position_code="VICE_LEADER",
        )

        changed = await service.replace_assignment(
            GUILD_ID,
            int(current["id"]),
            int(replacement["id"]),
            ACTOR_ID,
            expected_version=1,
            reason="Substituição operacional confirmada.",
        )
        previous = await service.get_assignment(GUILD_ID, int(current["id"]))
        assert previous["status"] == "REPLACED"
        assert previous["version"] == 2
        assert changed["status"] == "ACTIVE"
        assert changed["position_id"] == current["position_id"]
        assert changed["member_id"] == replacement["member_id"]
        with pytest.raises(ConflictError, match="não está ativa"):
            await service.replace_assignment(
                GUILD_ID,
                int(current["id"]),
                int(replacement["id"]),
                ACTOR_ID,
                expected_version=1,
                reason="Repetição inválida.",
            )
        events = await database.fetchall(
            """
            SELECT event_type FROM invasion_assignment_events
            WHERE invasion_id=? ORDER BY id
            """,
            (invasion["id"],),
        )
        assert [row["event_type"] for row in events] == [
            "ASSIGNED",
            "REPLACED",
            "ASSIGNED",
        ]
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_concurrent_last_squad_slot_has_one_winner(tmp_path):
    database, service = await _bundle(tmp_path)
    second_member = MEMBER_ID + 40
    try:
        await _add_member(database, second_member)
        await service.ensure_default_templates(GUILD_ID, ACTOR_ID)
        await service.configure_squad_capacity(
            GUILD_ID, "JACARE", "P1", 1, ACTOR_ID, expected_version=1
        )
        invasion = await service.create_invasion(
            GUILD_ID, "JACARE", SCHEDULED_AT, "America/Sao_Paulo", ACTOR_ID
        )
        invasion = await service.open_registration(
            GUILD_ID, int(invasion["id"]), ACTOR_ID, expected_version=1
        )
        first = await _confirmed_application(service, int(invasion["id"]), MEMBER_ID)
        second = await _confirmed_application(service, int(invasion["id"]), second_member)

        results = await asyncio.gather(
            service.assign_candidate(
                GUILD_ID,
                int(invasion["id"]),
                int(first["id"]),
                ACTOR_ID,
                assignment_type="MEMBER",
                squad_code="P1",
            ),
            service.assign_candidate(
                GUILD_ID,
                int(invasion["id"]),
                int(second["id"]),
                ACTOR_ID,
                assignment_type="MEMBER",
                squad_code="P1",
            ),
            return_exceptions=True,
        )
        assert sum(not isinstance(result, Exception) for result in results) == 1
        assert sum(isinstance(result, ConflictError) for result in results) == 1
        active = await database.fetchone(
            """
            SELECT COUNT(*) AS total FROM invasion_assignments
            WHERE invasion_id=? AND assignment_type='MEMBER' AND status='ACTIVE'
            """,
            (invasion["id"],),
        )
        assert active["total"] == 1
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_assignment_schema_binds_application_member_squad_and_position(tmp_path):
    database, service = await _bundle(tmp_path)
    second_member = MEMBER_ID + 50
    try:
        await _add_member(database, second_member)
        await service.ensure_default_templates(GUILD_ID, ACTOR_ID)
        invasion = await service.create_invasion(
            GUILD_ID, "JACARE", SCHEDULED_AT, "America/Sao_Paulo", ACTOR_ID
        )
        invasion = await service.open_registration(
            GUILD_ID, int(invasion["id"]), ACTOR_ID, expected_version=1
        )
        first = await _confirmed_application(service, int(invasion["id"]), MEMBER_ID)
        second = await _confirmed_application(service, int(invasion["id"]), second_member)
        member = await database.fetchone(
            "SELECT id FROM members WHERE guild_id=? AND discord_id=?",
            (GUILD_ID, second_member),
        )
        squads = await service.invasion_squads(GUILD_ID, int(invasion["id"]))
        p1 = next(row for row in squads if row["code"] == "P1")
        p2 = next(row for row in squads if row["code"] == "P2")
        positions = await service.list_positions(GUILD_ID, int(invasion["id"]))
        p1_leader = next(
            row for row in positions if row["squad_id"] == p1["id"] and row["code"] == "LEADER"
        )

        with pytest.raises(sqlite3.IntegrityError):
            await database.execute(
                """
                INSERT INTO invasion_assignments(
                    guild_id, invasion_id, application_id, member_id, discord_id,
                    squad_id, assignment_type, assigned_by, assigned_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'MEMBER', ?, ?)
                """,
                (
                    GUILD_ID,
                    invasion["id"],
                    first["id"],
                    member["id"],
                    second_member,
                    p1["id"],
                    ACTOR_ID,
                    NOW,
                ),
            )
        with pytest.raises(sqlite3.IntegrityError):
            await database.execute(
                """
                INSERT INTO invasion_assignments(
                    guild_id, invasion_id, application_id, member_id, discord_id,
                    squad_id, position_id, position_kind, assignment_type,
                    assigned_by, assigned_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'LEADERSHIP', 'LEADERSHIP', ?, ?)
                """,
                (
                    GUILD_ID,
                    invasion["id"],
                    second["id"],
                    member["id"],
                    second_member,
                    p2["id"],
                    p1_leader["id"],
                    ACTOR_ID,
                    NOW,
                ),
            )
        assert not await database.fetchall("PRAGMA foreign_key_check")
    finally:
        await database.close()
