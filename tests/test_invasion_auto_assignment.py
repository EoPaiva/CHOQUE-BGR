from __future__ import annotations

import asyncio

import pytest

from choque.audit import AuditService
from choque.config import Branding
from choque.database import Database
from choque.errors import ConflictError, ValidationError
from choque.invasion_operations import InvasionOperations
from choque.settings import SettingsService
from tests.test_invasions import (
    ACTOR_ID,
    GUILD_ID,
    MEMBER_ID,
    NOW,
    SCHEDULED_AT,
    _add_member,
    _bundle,
    _confirmed_application,
)


@pytest.fixture
async def operation(tmp_path):
    database, base = await _bundle(tmp_path)
    service = InvasionOperations(database, base.audit, clock=lambda: NOW)
    try:
        await service.ensure_default_templates(GUILD_ID)
        # One place per squad makes fallback and last-place races observable.
        for version, code in enumerate(("P1", "P2", "PARKOUR", "TRONCO"), start=1):
            await service.configure_squad_capacity(
                GUILD_ID, "JACARE", code, 1, ACTOR_ID, expected_version=version
            )
        invasion = await service.create_invasion(
            GUILD_ID, "JACARE", SCHEDULED_AT, "America/Sao_Paulo", ACTOR_ID
        )
        await service.open_registration(GUILD_ID, invasion["id"], ACTOR_ID, expected_version=1)
        yield database, service, invasion["id"]
    finally:
        await database.close()


async def candidate(service, invasion_id, discord_id=MEMBER_ID):
    application = await service.register_interest(GUILD_ID, invasion_id, discord_id)
    ready = await service.confirm_setup(
        GUILD_ID, application["id"], ACTOR_ID, expected_version=application["version"]
    )
    return await service.submit_application(
        GUILD_ID, ready["id"], discord_id, expected_version=ready["version"]
    )


async def fill_squad(database, service, invasion_id, code, discord_id, *, leadership=False):
    await _add_member(database, discord_id)
    application = await _confirmed_application(service, invasion_id, discord_id)
    return await service.assign_candidate(
        GUILD_ID,
        invasion_id,
        application["id"],
        ACTOR_ID,
        assignment_type="LEADERSHIP" if leadership else "MEMBER",
        squad_code=code,
        position_code="LEADER" if leadership else None,
    )


async def approve(service, application):
    return await service.decide_and_assign_application(
        GUILD_ID,
        application["id"],
        ACTOR_ID,
        approved=True,
        expected_version=application["version"],
    )


@pytest.mark.asyncio
async def test_approval_places_regular_member_in_preferred_available_squad(operation):
    database, service, invasion_id = operation
    application = await candidate(service, invasion_id)
    await service.set_preferences(GUILD_ID, MEMBER_ID, squads=["P2"])
    result = await approve(service, application)
    assert result["placement"] == "ASSIGNED"
    assert result["squad_code"] == "P2"
    assert result["application"]["status"] == "CONFIRMED"
    assert result["application"]["version"] == application["version"] + 1
    assert result["assignment"]["assignment_type"] == "MEMBER"
    assert result["assignment"]["position_id"] is None
    assert result["assignment"]["member_id"] == application["member_id"]
    assert await database.fetchone(
        "SELECT 1 FROM invasion_assignment_events WHERE event_type='ASSIGNED'"
    )


@pytest.mark.asyncio
async def test_full_preferred_squad_falls_back_and_does_not_replace_leader(operation):
    database, service, invasion_id = operation
    leader = await fill_squad(database, service, invasion_id, "P2", MEMBER_ID + 1, leadership=True)
    application = await candidate(service, invasion_id)
    await service.set_preferences(GUILD_ID, MEMBER_ID, squads=["P2"])
    result = await approve(service, application)
    assert result["placement"] == "ASSIGNED"
    assert result["squad_code"] == "P1"
    assert (await service.get_assignment(GUILD_ID, leader["id"]))["status"] == "ACTIVE"


@pytest.mark.asyncio
async def test_full_operation_confirms_approval_without_reserve_or_leadership(operation):
    database, service, invasion_id = operation
    for index, code in enumerate(("P1", "P2", "PARKOUR", "TRONCO"), start=1):
        await fill_squad(database, service, invasion_id, code, MEMBER_ID + index)
    application = await candidate(service, invasion_id)
    result = await approve(service, application)
    assert result["placement"] == "FULL"
    assert result["assignment"] is None
    assert result["squad_code"] is None
    stored = await service.get_application(GUILD_ID, application["id"])
    assert stored["status"] == "CONFIRMED"
    assert stored["version"] == application["version"] + 1
    assignments = await service.list_assignments(GUILD_ID, invasion_id)
    assert len(assignments) == 4
    assert all(row["assignment_type"] == "MEMBER" for row in assignments)


@pytest.mark.asyncio
async def test_rejection_returns_explicit_outcome_without_assignment(operation):
    _, service, invasion_id = operation
    application = await candidate(service, invasion_id)
    result = await service.decide_and_assign_application(
        GUILD_ID,
        application["id"],
        ACTOR_ID,
        approved=False,
        expected_version=application["version"],
        reason="Não disponível.",
    )
    assert result["placement"] == "REJECTED"
    assert result["application"]["status"] == "REJECTED"
    assert result["assignment"] is None
    assert result["squad_code"] is None
    assert not await service.list_assignments(GUILD_ID, invasion_id)


@pytest.mark.asyncio
async def test_placement_prefers_lower_occupancy_before_squad_sort_order(operation):
    database, service, invasion_id = operation
    await database.execute(
        "UPDATE invasion_squads SET capacity=2 WHERE invasion_id=?", (invasion_id,)
    )
    await fill_squad(database, service, invasion_id, "P1", MEMBER_ID + 1)
    result = await approve(service, await candidate(service, invasion_id))
    assert result["squad_code"] == "P2"


@pytest.mark.asyncio
async def test_equal_occupancy_and_sort_order_use_squad_code_as_final_tiebreaker(operation):
    database, service, invasion_id = operation
    await database.execute(
        "UPDATE invasion_squads SET code=CASE code WHEN 'P1' THEN 'Z' "
        "WHEN 'P2' THEN 'A' ELSE code END,sort_order=0 WHERE invasion_id=?",
        (invasion_id,),
    )
    result = await approve(service, await candidate(service, invasion_id))
    assert result["squad_code"] == "A"


@pytest.mark.asyncio
async def test_concurrent_approvals_across_connections_share_last_place(operation, tmp_path):
    database, service, invasion_id = operation
    for index, code in enumerate(("P2", "PARKOUR", "TRONCO"), start=1):
        await fill_squad(database, service, invasion_id, code, MEMBER_ID + index)
    first = await candidate(service, invasion_id)
    await _add_member(database, MEMBER_ID + 10)
    second = await candidate(service, invasion_id, MEMBER_ID + 10)
    second_database = Database(tmp_path / "invasions.db")
    await second_database.open()
    try:
        second_audit = AuditService(second_database, SettingsService(second_database), Branding())
        second_service = InvasionOperations(second_database, second_audit, clock=lambda: NOW)
        results = await asyncio.gather(approve(service, first), approve(second_service, second))
        assert sorted(result["placement"] for result in results) == ["ASSIGNED", "FULL"]
        assert all(result["application"]["status"] == "CONFIRMED" for result in results)
        assert len(await service.list_assignments(GUILD_ID, invasion_id)) == 4
    finally:
        await second_database.close()


@pytest.mark.asyncio
async def test_stale_review_and_duplicate_review_do_not_assign_again(operation):
    _, service, invasion_id = operation
    application = await candidate(service, invasion_id)
    with pytest.raises(ConflictError):
        await service.decide_and_assign_application(
            GUILD_ID,
            application["id"],
            ACTOR_ID,
            approved=True,
            expected_version=application["version"] - 1,
        )
    assert (await service.get_application(GUILD_ID, application["id"]))["status"] == "CANDIDATE"
    assert not await service.list_assignments(GUILD_ID, invasion_id)
    await approve(service, application)
    with pytest.raises(ConflictError):
        await approve(service, application)
    assert len(await service.list_assignments(GUILD_ID, invasion_id)) == 1


@pytest.mark.asyncio
async def test_assignment_failure_rolls_back_decision_assignment_and_audit(operation, monkeypatch):
    database, service, invasion_id = operation
    application = await candidate(service, invasion_id)
    tables = ("invasion_events", "invasion_assignment_events", "audit_logs", "invasion_assignments")
    before = {
        table: (await database.fetchone(f"SELECT COUNT(*) AS total FROM {table}"))["total"]
        for table in tables
    }
    assign = service.assign_candidate

    async def fail_after_assignment(*args, **kwargs):
        await assign(*args, **kwargs)
        raise RuntimeError("injected assignment failure")

    monkeypatch.setattr(service, "assign_candidate", fail_after_assignment)
    with pytest.raises(RuntimeError, match="injected assignment failure"):
        await approve(service, application)
    stored = await service.get_application(GUILD_ID, application["id"])
    assert stored["status"] == "CANDIDATE"
    assert stored["version"] == application["version"]
    assert stored["decided_by"] is None
    for table in tables:
        assert (await database.fetchone(f"SELECT COUNT(*) AS total FROM {table}"))[
            "total"
        ] == before[table]


@pytest.mark.asyncio
async def test_dismissed_identity_cannot_be_approved_or_assigned(operation):
    database, service, invasion_id = operation
    application = await candidate(service, invasion_id)
    await database.execute(
        "UPDATE members SET status='DISMISSED' WHERE id=?", (application["member_id"],)
    )
    with pytest.raises(ValidationError, match="identidade ativa"):
        await approve(service, application)
    assert (await service.get_application(GUILD_ID, application["id"]))["status"] == "CANDIDATE"
    assert not await service.list_assignments(GUILD_ID, invasion_id)
