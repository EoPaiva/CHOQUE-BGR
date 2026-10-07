from __future__ import annotations

import asyncio

import pytest

from choque.audit import AuditService
from choque.config import Branding
from choque.database import Database
from choque.errors import ConflictError, ValidationError
from choque.invasion_operations import InvasionOperations
from choque.invasion_scheduler import InvasionNotificationService
from choque.settings import SettingsService
from tests.test_invasion_auto_assignment import candidate, fill_squad
from tests.test_invasions import (
    ACTOR_ID,
    GUILD_ID,
    MEMBER_ID,
    NOW,
    SCHEDULED_AT,
    _add_member,
    _bundle,
)


@pytest.fixture
async def operation(tmp_path):
    database, base = await _bundle(tmp_path)
    service = InvasionOperations(database, base.audit, clock=lambda: NOW)
    try:
        await service.ensure_default_templates(GUILD_ID)
        invasion = await service.schedule_operation(
            GUILD_ID, "JACARE", SCHEDULED_AT, "America/Sao_Paulo", ACTOR_ID
        )
        yield database, service, invasion["id"]
    finally:
        await database.close()


async def counts(database):
    return {
        table: (await database.fetchone(f"SELECT COUNT(*) FROM {table}"))[0]
        for table in (
            "invasion_applications",
            "invasion_assignments",
            "invasion_events",
            "invasion_assignment_events",
            "audit_logs",
        )
    }


async def fill_all_but_one(database, service, invasion_id):
    await database.execute(
        "UPDATE invasion_squads SET capacity=1 WHERE invasion_id=?", (invasion_id,)
    )
    for index, code in enumerate(("P2", "PARKOUR", "TRONCO"), start=1):
        await fill_squad(
            database, service, invasion_id, code, MEMBER_ID + index, leadership=index == 1
        )


@pytest.mark.asyncio
async def test_schedule_opens_registration_with_default_snapshot_and_positions(operation):
    database, service, invasion_id = operation
    invasion = await service.get_invasion(GUILD_ID, invasion_id)
    assert invasion["status"] == "REGISTRATION_OPEN"
    assert invasion["version"] == 2
    assert invasion["setup_deadline_at"] is None
    assert invasion["registration_deadline_at"] is None
    squads = await service.invasion_squads(GUILD_ID, invasion_id)
    assert [(x["code"], x["capacity"], x["frequency"]) for x in squads] == [
        ("P1", 10, 60),
        ("P2", 10, 61),
        ("PARKOUR", 6, 62),
        ("TRONCO", 15, 63),
    ]
    positions = await service.list_positions(GUILD_ID, invasion_id)
    assert len(positions) == 19
    assert sum(x["kind"] == "LEADERSHIP" for x in positions) == 12
    assert sum(x["kind"] == "VEHICLE" for x in positions) == 7
    await service.configure_squad_capacity(
        GUILD_ID, "JACARE", "P1", 20, ACTOR_ID, expected_version=1
    )
    assert (await service.invasion_squads(GUILD_ID, invasion_id))[0]["capacity"] == 10
    assert await database.fetchall("PRAGMA foreign_key_check") == []


@pytest.mark.asyncio
async def test_schedule_rolls_back_created_snapshot_if_open_audit_fails(operation, monkeypatch):
    database, service, _ = operation
    before = await counts(database)
    original = service.audit.record

    async def fail_open(guild, action, **kwargs):
        await original(guild, action, **kwargs)
        if action == "invasion_registration_opened":
            raise RuntimeError("injected opening failure")

    monkeypatch.setattr(service.audit, "record", fail_open)
    with pytest.raises(RuntimeError, match="injected opening failure"):
        await service.schedule_operation(
            GUILD_ID, "JACARE", SCHEDULED_AT, "America/Sao_Paulo", ACTOR_ID
        )
    assert await counts(database) == before
    assert (await database.fetchone("SELECT COUNT(*) FROM invasions"))[0] == 1
    assert (await database.fetchone("SELECT COUNT(*) FROM invasion_squads"))[0] == 4
    assert (await database.fetchone("SELECT COUNT(*) FROM invasion_positions"))[0] == 19


@pytest.mark.asyncio
async def test_one_click_places_member_without_setup_or_human_decision_and_is_idempotent(operation):
    database, service, invasion_id = operation
    await service.set_preferences(GUILD_ID, MEMBER_ID, squads=["P2"])
    result = await service.join_operation(GUILD_ID, invasion_id, MEMBER_ID)
    assert result["placement"] == "ASSIGNED"
    assert result["squad_code"] == "P2"
    assert result["application"]["status"] == "CONFIRMED"
    for field in ("setup_confirmed_at", "setup_confirmed_by", "decided_at", "decided_by"):
        assert result["application"][field] is None
    assert result["assignment"]["assignment_type"] == "MEMBER"
    assert result["assignment"]["position_id"] is None
    events = await database.fetchall(
        "SELECT * FROM invasion_events WHERE application_id=?", (result["application"]["id"],)
    )
    assert [row["event_type"] for row in events] == ["PARTICIPATION_JOINED"]
    assert events[0]["actor_id"] == MEMBER_ID
    assert "automática" in events[0]["reason"]
    before = await counts(database)
    again = await service.join_operation(GUILD_ID, invasion_id, MEMBER_ID)
    assert again["placement"] == "ALREADY_ASSIGNED"
    assert again["assignment"]["id"] == result["assignment"]["id"]
    assert again["squad_code"] == "P2"
    assert await counts(database) == before


@pytest.mark.asyncio
async def test_full_operation_does_not_register_or_confirm_new_participant(operation):
    database, service, invasion_id = operation
    await fill_all_but_one(database, service, invasion_id)
    await fill_squad(database, service, invasion_id, "P1", MEMBER_ID + 4)
    before = await counts(database)
    result = await service.join_operation(GUILD_ID, invasion_id, MEMBER_ID)
    assert result == {
        "application": None,
        "assignment": None,
        "placement": "FULL",
        "squad_code": None,
    }
    assert await counts(database) == before
    app = await service.register_interest(GUILD_ID, invasion_id, MEMBER_ID)
    before = await counts(database)
    result = await service.join_operation(GUILD_ID, invasion_id, MEMBER_ID)
    assert result["placement"] == "FULL"
    assert dict(result["application"]) == dict(app)
    assert await counts(database) == before


@pytest.mark.asyncio
async def test_two_connections_cannot_claim_last_place_twice(operation, tmp_path):
    database, service, invasion_id = operation
    await fill_all_but_one(database, service, invasion_id)
    other_id = MEMBER_ID + 10
    await _add_member(database, other_id)
    other_database = Database(tmp_path / "invasions.db")
    await other_database.open()
    try:
        audit = AuditService(other_database, SettingsService(other_database), Branding())
        other = InvasionOperations(other_database, audit, clock=lambda: NOW)
        results = await asyncio.gather(
            service.join_operation(GUILD_ID, invasion_id, MEMBER_ID),
            other.join_operation(GUILD_ID, invasion_id, other_id),
        )
        assert sorted(row["placement"] for row in results) == ["ASSIGNED", "FULL"]
        assert next(row for row in results if row["placement"] == "FULL")["application"] is None
        assert len(await service.list_applications(GUILD_ID, invasion_id)) == 4
        assert len(await service.list_assignments(GUILD_ID, invasion_id)) == 4
        assert await database.fetchall("PRAGMA foreign_key_check") == []
    finally:
        await other_database.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["assignment", "audit"])
async def test_join_rolls_back_application_assignment_events_and_audit(
    operation, monkeypatch, failure
):
    database, service, invasion_id = operation
    before = await counts(database)
    original = service.assign_candidate if failure == "assignment" else service.audit.record

    async def injected(*args, **kwargs):
        result = await original(*args, **kwargs)
        if failure == "assignment" or args[1] == "invasion_participation_joined":
            raise RuntimeError("injected participation failure")
        return result

    monkeypatch.setattr(
        service if failure == "assignment" else service.audit,
        "assign_candidate" if failure == "assignment" else "record",
        injected,
    )
    with pytest.raises(RuntimeError, match="injected participation failure"):
        await service.join_operation(GUILD_ID, invasion_id, MEMBER_ID)
    assert await counts(database) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("legacy", ["AWAITING_SETUP", "READY", "CANDIDATE", "CONFIRMED"])
async def test_legacy_unassigned_application_can_join_without_forging_setup(operation, legacy):
    database, service, invasion_id = operation
    app = await service.register_interest(GUILD_ID, invasion_id, MEMBER_ID)
    if legacy in {"READY", "CANDIDATE", "CONFIRMED"}:
        app = await service.confirm_setup(
            GUILD_ID, app["id"], ACTOR_ID, expected_version=app["version"]
        )
    if legacy in {"CANDIDATE", "CONFIRMED"}:
        app = await service.submit_application(
            GUILD_ID, app["id"], MEMBER_ID, expected_version=app["version"]
        )
    if legacy == "CONFIRMED":
        app = await service.decide_application(
            GUILD_ID, app["id"], ACTOR_ID, approved=True, expected_version=app["version"]
        )
    result = await service.join_operation(GUILD_ID, invasion_id, MEMBER_ID)
    stored = result["application"]
    assert result["placement"] == "ASSIGNED"
    assert stored["id"] == app["id"]
    assert stored["status"] == "CONFIRMED"
    assert stored["version"] == app["version"] + int(legacy != "CONFIRMED")
    assert stored["setup_confirmed_by"] == app["setup_confirmed_by"]
    assert stored["decided_by"] == (ACTOR_ID if legacy == "CONFIRMED" else None)
    assert await database.fetchall("PRAGMA foreign_key_check") == []


@pytest.mark.asyncio
async def test_legacy_setup_request_is_archived_and_setup_notification_cancelled(operation):
    database, service, invasion_id = operation
    app = await service.register_interest(GUILD_ID, invasion_id, MEMBER_ID)
    notices = InvasionNotificationService(database, service.audit, service)
    await notices.declare_setup(
        GUILD_ID, app["id"], MEMBER_ID, False, expected_version=app["version"]
    )
    result = await service.join_operation(GUILD_ID, invasion_id, MEMBER_ID)
    assert result["placement"] == "ASSIGNED"
    request = await database.fetchone(
        "SELECT * FROM invasion_org_setup_requests WHERE application_id=?", (app["id"],)
    )
    assert request["status"] == "ARCHIVED"
    assert request["resolved_by"] is None
    assert result["application"]["setup_confirmed_by"] is None
    assert not await notices.list_pending(GUILD_ID)
    assert (
        await database.fetchone(
            "SELECT status FROM invasion_notification_jobs WHERE application_id=?", (app["id"],)
        )
    )[0] == "CANCELLED"
    with pytest.raises(ConflictError):
        await notices.resolve_setup(GUILD_ID, app["id"], ACTOR_ID)


@pytest.mark.asyncio
async def test_legacy_join_failure_restores_application_pending_request_and_job(
    operation, monkeypatch
):
    database, service, invasion_id = operation
    app = await service.register_interest(GUILD_ID, invasion_id, MEMBER_ID)
    notices = InvasionNotificationService(database, service.audit, service)
    await notices.declare_setup(
        GUILD_ID, app["id"], MEMBER_ID, False, expected_version=app["version"]
    )
    before = await counts(database)
    original = service.audit.record

    async def injected(guild, action, **kwargs):
        await original(guild, action, **kwargs)
        if action == "invasion_participation_joined":
            raise RuntimeError("injected legacy failure")

    monkeypatch.setattr(service.audit, "record", injected)
    with pytest.raises(RuntimeError, match="injected legacy failure"):
        await service.join_operation(GUILD_ID, invasion_id, MEMBER_ID)
    assert dict(await service.get_application(GUILD_ID, app["id"])) == dict(app)
    assert len(await notices.list_pending(GUILD_ID)) == 1
    assert (
        await database.fetchone(
            "SELECT status FROM invasion_notification_jobs WHERE application_id=?", (app["id"],)
        )
    )[0] == "PENDING"
    assert await counts(database) == before


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status", ["REGISTRATION_CLOSED", "ACTIVE", "CANCELLED", "COMPLETED", "DRAFT"]
)
async def test_closed_operation_rejects_join(operation, status):
    database, service, invasion_id = operation
    await database.execute("UPDATE invasions SET status=? WHERE id=?", (status, invasion_id))
    before = await counts(database)
    with pytest.raises(ConflictError):
        await service.join_operation(GUILD_ID, invasion_id, MEMBER_ID)
    assert await counts(database) == before


@pytest.mark.asyncio
async def test_inactive_member_cannot_join_even_with_prior_assignment(operation):
    database, service, invasion_id = operation
    await service.join_operation(GUILD_ID, invasion_id, MEMBER_ID)
    await database.execute("UPDATE members SET status='DISMISSED' WHERE discord_id=?", (MEMBER_ID,))
    before = await counts(database)
    with pytest.raises(ValidationError, match="membro ativo"):
        await service.join_operation(GUILD_ID, invasion_id, MEMBER_ID)
    assert await counts(database) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["REJECTED", "WITHDRAWN"])
async def test_rejected_or_withdrawn_member_cannot_automatically_rejoin(operation, status):
    database, service, invasion_id = operation
    app = await candidate(service, invasion_id)
    await database.execute(
        "UPDATE invasion_applications SET status=? WHERE id=?", (status, app["id"])
    )
    before = await counts(database)
    with pytest.raises(ConflictError):
        await service.join_operation(GUILD_ID, invasion_id, MEMBER_ID)
    assert await counts(database) == before


@pytest.mark.asyncio
async def test_changed_application_identity_fails_closed(operation):
    database, service, invasion_id = operation
    app = await service.register_interest(GUILD_ID, invasion_id, MEMBER_ID)
    await _add_member(database, MEMBER_ID + 1)
    # Simulate an invalid legacy identity; the production FK prevents this write.
    with pytest.raises(ValidationError, match="identidade"):
        async with database.transaction() as conn:
            await conn.execute("PRAGMA defer_foreign_keys=ON")
            await conn.execute(
                "UPDATE invasion_applications SET member_id=(SELECT id FROM members WHERE discord_id=?) WHERE id=?",
                (MEMBER_ID + 1, app["id"]),
            )
            await service.join_operation(GUILD_ID, invasion_id, MEMBER_ID)
    assert (await service.get_application(GUILD_ID, app["id"]))["member_id"] == app["member_id"]
    assert not await service.list_assignments(GUILD_ID, invasion_id)


@pytest.mark.asyncio
async def test_registration_close_and_reopen_preserve_assignment_and_allow_new_join(operation):
    database, service, invasion_id = operation
    joined = await service.join_operation(GUILD_ID, invasion_id, MEMBER_ID)
    invasion = await service.get_invasion(GUILD_ID, invasion_id)
    closed = await service.change_state(
        GUILD_ID,
        invasion_id,
        ACTOR_ID,
        status="REGISTRATION_CLOSED",
        expected_version=invasion["version"],
    )
    other_id = MEMBER_ID + 1
    await _add_member(database, other_id)
    with pytest.raises(ConflictError):
        await service.join_operation(GUILD_ID, invasion_id, other_id)
    reopened = await service.change_state(
        GUILD_ID,
        invasion_id,
        ACTOR_ID,
        status="REGISTRATION_OPEN",
        expected_version=closed["version"],
    )
    assert reopened["version"] == closed["version"] + 1
    assert reopened["status"] == "REGISTRATION_OPEN"
    assert dict(await service.get_assignment(GUILD_ID, joined["assignment"]["id"])) == dict(
        joined["assignment"]
    )
    assert (await service.join_operation(GUILD_ID, invasion_id, other_id))[
        "placement"
    ] == "ASSIGNED"
    event = await database.fetchone(
        "SELECT * FROM invasion_events WHERE invasion_id=? AND event_type='invasion_state' ORDER BY id DESC LIMIT 1",
        (invasion_id,),
    )
    assert event["actor_id"] == ACTOR_ID
    assert "REGISTRATION_OPEN" in event["after_json"]


@pytest.mark.asyncio
async def test_registration_reopen_rejects_stale_version_without_mutation(operation):
    database, service, invasion_id = operation
    invasion = await service.get_invasion(GUILD_ID, invasion_id)
    closed = await service.change_state(
        GUILD_ID,
        invasion_id,
        ACTOR_ID,
        status="REGISTRATION_CLOSED",
        expected_version=invasion["version"],
    )
    before = await counts(database)
    with pytest.raises(ConflictError):
        await service.change_state(
            GUILD_ID,
            invasion_id,
            ACTOR_ID,
            status="REGISTRATION_OPEN",
            expected_version=closed["version"] - 1,
        )
    assert dict(await service.get_invasion(GUILD_ID, invasion_id)) == dict(closed)
    assert await counts(database) == before


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status", ["DRAFT", "REGISTRATION_OPEN", "ACTIVE", "COMPLETED", "CANCELLED"]
)
async def test_registration_reopen_only_accepts_closed_operations(operation, status):
    database, service, invasion_id = operation
    await database.execute("UPDATE invasions SET status=? WHERE id=?", (status, invasion_id))
    invasion = await service.get_invasion(GUILD_ID, invasion_id)
    before = await counts(database)
    with pytest.raises(ConflictError):
        await service.change_state(
            GUILD_ID,
            invasion_id,
            ACTOR_ID,
            status="REGISTRATION_OPEN",
            expected_version=invasion["version"],
        )
    assert dict(await service.get_invasion(GUILD_ID, invasion_id)) == dict(invasion)
    assert await counts(database) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("closed_first", [False, True])
async def test_quick_start_requires_only_one_canonical_participant(operation, closed_first):
    database, service, invasion_id = operation
    marker = await database.fetchone(
        "SELECT * FROM invasion_events WHERE invasion_id=? AND event_type='INVASION_QUICK_SCHEDULED'",
        (invasion_id,),
    )
    assert marker["actor_id"] == ACTOR_ID
    assert (await database.fetchone("SELECT COUNT(*) FROM invasion_checklist"))[0] == 0
    await service.join_operation(GUILD_ID, invasion_id, MEMBER_ID)
    invasion = await service.get_invasion(GUILD_ID, invasion_id)
    if closed_first:
        invasion = await service.change_state(
            GUILD_ID,
            invasion_id,
            ACTOR_ID,
            status="REGISTRATION_CLOSED",
            expected_version=invasion["version"],
        )
    active = await service.start_scheduled_operation(
        GUILD_ID,
        invasion_id,
        ACTOR_ID,
        expected_version=invasion["version"],
    )
    assert active["status"] == "ACTIVE"
    assert active["version"] == invasion["version"] + (1 if closed_first else 2)
    assert active["started_at"] == NOW
    assert (await database.fetchone("SELECT COUNT(*) FROM invasion_checklist"))[0] == 0
    assert (await database.fetchone("SELECT COUNT(*) FROM invasion_attendance"))[0] == 0
    assignments = await service.list_assignments(GUILD_ID, invasion_id)
    assert len(assignments) == 1
    assert assignments[0]["assignment_type"] == "MEMBER"


@pytest.mark.asyncio
async def test_quick_start_empty_operation_rolls_back_registration_close(operation):
    database, service, invasion_id = operation
    invasion = await service.get_invasion(GUILD_ID, invasion_id)
    before = await counts(database)
    with pytest.raises(ConflictError, match="Ao menos um participante"):
        await service.start_scheduled_operation(
            GUILD_ID,
            invasion_id,
            ACTOR_ID,
            expected_version=invasion["version"],
        )
    assert dict(await service.get_invasion(GUILD_ID, invasion_id)) == dict(invasion)
    assert await counts(database) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid", ["member_inactive", "application_withdrawn"])
async def test_quick_start_invalid_scale_cannot_use_override_and_preserves_open_state(
    operation, invalid
):
    database, service, invasion_id = operation
    joined = await service.join_operation(GUILD_ID, invasion_id, MEMBER_ID)
    await _add_member(database, MEMBER_ID + 1)
    await service.join_operation(GUILD_ID, invasion_id, MEMBER_ID + 1)
    if invalid == "member_inactive":
        await database.execute(
            "UPDATE members SET status='DISMISSED' WHERE discord_id=?", (MEMBER_ID,)
        )
    else:
        await database.execute(
            "UPDATE invasion_applications SET status='WITHDRAWN' WHERE id=?",
            (joined["application"]["id"],),
        )
    invasion = await service.get_invasion(GUILD_ID, invasion_id)
    before = await counts(database)
    with pytest.raises(ValidationError, match="identidades inativas"):
        await service.start_scheduled_operation(
            GUILD_ID,
            invasion_id,
            ACTOR_ID,
            expected_version=invasion["version"],
        )
    assert dict(await service.get_invasion(GUILD_ID, invasion_id)) == dict(invasion)
    assert await counts(database) == before
    closed = await service.change_state(
        GUILD_ID,
        invasion_id,
        ACTOR_ID,
        status="REGISTRATION_CLOSED",
        expected_version=invasion["version"],
    )
    before = await counts(database)
    with pytest.raises(ValidationError, match="identidades inativas"):
        await service.change_state(
            GUILD_ID,
            invasion_id,
            ACTOR_ID,
            status="ACTIVE",
            expected_version=closed["version"],
            reason="Não deve liberar identidade inválida",
        )
    assert dict(await service.get_invasion(GUILD_ID, invasion_id)) == dict(closed)
    assert await counts(database) == before


@pytest.mark.asyncio
async def test_quick_start_final_audit_failure_rolls_back_close_start_and_events(
    operation, monkeypatch
):
    database, service, invasion_id = operation
    await service.join_operation(GUILD_ID, invasion_id, MEMBER_ID)
    invasion = await service.get_invasion(GUILD_ID, invasion_id)
    before = await counts(database)
    original = service.audit.record

    async def injected(guild, action, **kwargs):
        await original(guild, action, **kwargs)
        if action == "invasion_state" and kwargs["after"]["status"] == "ACTIVE":
            raise RuntimeError("injected start audit failure")

    monkeypatch.setattr(service.audit, "record", injected)
    with pytest.raises(RuntimeError, match="injected start audit failure"):
        await service.start_scheduled_operation(
            GUILD_ID,
            invasion_id,
            ACTOR_ID,
            expected_version=invasion["version"],
        )
    assert dict(await service.get_invasion(GUILD_ID, invasion_id)) == dict(invasion)
    assert await counts(database) == before


@pytest.mark.asyncio
async def test_quick_start_stale_version_does_not_close_registration(operation):
    database, service, invasion_id = operation
    await service.join_operation(GUILD_ID, invasion_id, MEMBER_ID)
    invasion = await service.get_invasion(GUILD_ID, invasion_id)
    before = await counts(database)
    with pytest.raises(ConflictError):
        await service.start_scheduled_operation(
            GUILD_ID,
            invasion_id,
            ACTOR_ID,
            expected_version=invasion["version"] - 1,
        )
    assert dict(await service.get_invasion(GUILD_ID, invasion_id)) == dict(invasion)
    assert await counts(database) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["DRAFT", "ACTIVE", "COMPLETED", "CANCELLED"])
async def test_quick_start_rejects_unsupported_states(operation, status):
    database, service, invasion_id = operation
    await database.execute("UPDATE invasions SET status=? WHERE id=?", (status, invasion_id))
    invasion = await service.get_invasion(GUILD_ID, invasion_id)
    before = await counts(database)
    with pytest.raises(ConflictError):
        await service.start_scheduled_operation(
            GUILD_ID,
            invasion_id,
            ACTOR_ID,
            expected_version=invasion["version"],
        )
    assert dict(await service.get_invasion(GUILD_ID, invasion_id)) == dict(invasion)
    assert await counts(database) == before


@pytest.mark.asyncio
async def test_quick_start_preserves_legacy_review_and_override(operation):
    database, service, _ = operation
    legacy = await service.create_invasion(
        GUILD_ID,
        "JACARE",
        SCHEDULED_AT,
        "America/Sao_Paulo",
        ACTOR_ID,
    )
    opened = await service.open_registration(
        GUILD_ID,
        legacy["id"],
        ACTOR_ID,
        expected_version=legacy["version"],
    )
    await service.join_operation(GUILD_ID, legacy["id"], MEMBER_ID)
    before = await counts(database)
    with pytest.raises(ConflictError, match="fluxo anterior"):
        await service.start_scheduled_operation(
            GUILD_ID,
            legacy["id"],
            ACTOR_ID,
            expected_version=opened["version"],
        )
    assert await counts(database) == before
    closed = await service.change_state(
        GUILD_ID,
        legacy["id"],
        ACTOR_ID,
        status="REGISTRATION_CLOSED",
        expected_version=opened["version"],
    )
    with pytest.raises(ConflictError, match="Revise as pendências"):
        await service.change_state(
            GUILD_ID,
            legacy["id"],
            ACTOR_ID,
            status="ACTIVE",
            expected_version=closed["version"],
        )
    active = await service.change_state(
        GUILD_ID,
        legacy["id"],
        ACTOR_ID,
        status="ACTIVE",
        expected_version=closed["version"],
        reason="Exercício reduzido autorizado",
    )
    assert active["status"] == "ACTIVE"
