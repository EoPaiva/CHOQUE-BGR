from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import pytest

import choque.database as database_module
from choque.course_system import CourseManagementService
from choque.database import Database
from choque.errors import ConflictError, PermissionDenied


@pytest.mark.asyncio
async def test_weekend_intensives_are_one_session_per_day_without_auto_approval(service_bundle):
    timezone = ZoneInfo("America/Sao_Paulo")
    clock = service_bundle["clock"]
    clock.value = int(datetime(2026, 9, 25, 12, tzinfo=timezone).timestamp() * 1000)
    db = service_bundle["database"]
    courses = CourseManagementService(db, service_bundle["audit"], clock=clock)
    await courses.ensure_defaults(123, 456)
    start = int(datetime(2026, 9, 25, tzinfo=timezone).timestamp() * 1000)
    end = int(datetime(2026, 9, 29, tzinfo=timezone).timestamp() * 1000)

    first = await courses.ensure_weekend_intensives(
        123, 0, starts_at=start, ends_at=end, timezone_name="America/Sao_Paulo"
    )
    second = await courses.ensure_weekend_intensives(
        123, 0, starts_at=start, ends_at=end, timezone_name="America/Sao_Paulo"
    )

    expected = [
        int(datetime(2026, 9, day, 17, tzinfo=timezone).timestamp() * 1000)
        for day in (26, 27)
    ]
    assert [row["scheduled_at"] for row in first] == expected
    assert [row["scheduled_at"] for row in second] == expected
    assert [row["id"] for row in first] == [row["id"] for row in second]
    assert all(row["course_count"] == 7 for row in first)
    assert (await db.fetchone("SELECT COUNT(*) AS n FROM course_qualifications"))["n"] == 0


@pytest.mark.asyncio
async def test_rolling_course_refresh_is_bounded_across_repeated_cycles(service_bundle):
    """Replay the DB portion of the minute worker without Discord or live data."""
    timezone = ZoneInfo("America/Sao_Paulo")
    clock = service_bundle["clock"]
    clock.value = int(datetime(2026, 9, 25, 12, tzinfo=timezone).timestamp() * 1000)
    db = service_bundle["database"]
    courses = CourseManagementService(db, service_bundle["audit"], clock=clock)
    guild_ids = (123, 124)
    for guild_id in guild_ids:
        await courses.ensure_defaults(guild_id, 456)
        course = await db.fetchone(
            "SELECT id FROM course_catalog WHERE guild_id=? AND active=1 ORDER BY id LIMIT 1",
            (guild_id,),
        )
        await courses.create_schedule_rule(
            guild_id, 456, course_id=int(course["id"]), weekday=5,
            start_minute=900, duration_minute=60, capacity=20,
        )
    start = int(datetime(2026, 9, 25, tzinfo=timezone).timestamp() * 1000)
    end = int(datetime(2026, 9, 29, tzinfo=timezone).timestamp() * 1000)

    counts = []
    for _ in range(12):
        for guild_id in guild_ids:
            await courses.generate_classes(guild_id, 0, starts_at=start, ends_at=end)
            await courses.fill_daily_schedule_gaps(
                guild_id, 0, starts_at=start, ends_at=end,
                timezone_name="America/Sao_Paulo",
            )
            await courses.ensure_weekend_intensives(
                guild_id, 0, starts_at=start, ends_at=end,
                timezone_name="America/Sao_Paulo",
            )
            await courses.classes(guild_id, starts_at=start, ends_at=end)
            await courses.intensive_sessions(guild_id, starts_at=start, ends_at=end)
        cycle_counts = []
        for table in (
            "course_classes", "course_intensive_sessions", "course_intensive_courses",
            "course_class_history",
        ):
            cycle_counts.append((await db.fetchone(f"SELECT COUNT(*) AS n FROM {table}"))["n"])
        counts.append(tuple(cycle_counts))

    assert counts[0] == counts[-1]
    assert counts[0][0] > 0
    assert counts[0][1] == 4  # Saturday and Sunday for each synthetic guild.


@pytest.mark.asyncio
async def test_intensive_accepts_many_primary_and_auxiliary_staff_without_double_role(service_bundle):
    timezone = ZoneInfo("America/Sao_Paulo")
    clock = service_bundle["clock"]
    clock.value = int(datetime(2026, 9, 25, 12, tzinfo=timezone).timestamp() * 1000)
    db = service_bundle["database"]
    courses = CourseManagementService(db, service_bundle["audit"], clock=clock)
    await courses.ensure_defaults(123, 456)
    course = (await db.fetchone("SELECT id FROM course_catalog WHERE guild_id=? AND active=1 LIMIT 1", (123,)))["id"]
    start = int(datetime(2026, 9, 25, tzinfo=timezone).timestamp() * 1000)
    end = int(datetime(2026, 9, 27, tzinfo=timezone).timestamp() * 1000)
    session = (await courses.ensure_weekend_intensives(
        123, 0, starts_at=start, ends_at=end
    ))[0]
    for discord_id in range(1000, 1006):
        profile = await courses.upsert_instructor(
            123, 456, discord_id=discord_id, display_name=f"Instrutor {discord_id}",
            availability={"days": [5], "periods": ["AFTERNOON"]}
            if discord_id == 1000 else None,
        )
        await courses.set_instructor_habilitation(123, 456, profile["id"], course)
        role = "PRIMARY" if discord_id < 1003 else "AUXILIARY"
        assert (await courses.claim_intensive_staff_role(
            123, session["id"], discord_id, role=role
        ))["role"] == role
    assert len(await db.fetchall(
        "SELECT * FROM course_intensive_staff WHERE session_id=? AND role='PRIMARY'",
        (session["id"],),
    )) == 3
    assert len(await db.fetchall(
        "SELECT * FROM course_intensive_staff WHERE session_id=? AND role='AUXILIARY'",
        (session["id"],),
    )) == 3
    with pytest.raises(ConflictError):
        await courses.claim_intensive_staff_role(123, session["id"], 1000, role="AUXILIARY")


@pytest.mark.asyncio
async def test_intensive_evaluates_each_course_independently_and_syncs_once(service_bundle):
    timezone = ZoneInfo("America/Sao_Paulo")
    clock = service_bundle["clock"]
    clock.value = int(datetime(2026, 9, 25, 12, tzinfo=timezone).timestamp() * 1000)
    db = service_bundle["database"]
    courses = CourseManagementService(db, service_bundle["audit"], clock=clock)
    await courses.ensure_defaults(123, 456)
    start = int(datetime(2026, 9, 25, tzinfo=timezone).timestamp() * 1000)
    end = int(datetime(2026, 9, 27, tzinfo=timezone).timestamp() * 1000)
    session = (await courses.ensure_weekend_intensives(
        123, 0, starts_at=start, ends_at=end
    ))[0]
    course_ids = [row["course_id"] for row in await db.fetchall(
        "SELECT course_id FROM course_intensive_courses WHERE session_id=? ORDER BY course_id",
        (session["id"],),
    )]
    instructor = await courses.upsert_instructor(123, 789, discord_id=789, display_name="Instrutor")
    await courses.set_instructor_habilitation(123, 789, instructor["id"], course_ids[0])
    await courses.claim_intensive_staff_role(123, session["id"], 789, role="PRIMARY")
    assert (await courses.enroll_in_intensive(123, session["id"], 456))["status"] == "ENROLLED"
    clock.value = int(datetime(2026, 9, 26, 18, tzinfo=timezone).timestamp() * 1000)

    approved = await courses.assess_intensive_course(
        123, session["id"], course_ids[0], 456, 789, result="APPROVED"
    )
    repeated = await courses.assess_intensive_course(
        123, session["id"], course_ids[0], 456, 789, result="APPROVED"
    )
    assert approved["result"] == repeated["result"] == "APPROVED"
    assert (await db.fetchone("SELECT COUNT(*) AS n FROM course_qualifications"))["n"] == 1
    assert (await db.fetchone("SELECT COUNT(*) AS n FROM qualification_changes"))["n"] == 1
    assert (await db.fetchone(
        "SELECT COUNT(*) AS n FROM web_action_outbox WHERE action_type='QUALIFICATION_SYNC'"
    ))["n"] == 1
    with pytest.raises(PermissionDenied):
        await courses.assess_intensive_course(
            123, session["id"], course_ids[1], 456, 789, result="APPROVED"
        )
    assert (await db.fetchone("SELECT COUNT(*) AS n FROM course_intensive_results"))["n"] == 1


@pytest.mark.asyncio
async def test_cancelled_intensive_is_not_recreated(service_bundle):
    timezone = ZoneInfo("America/Sao_Paulo")
    clock = service_bundle["clock"]
    clock.value = int(datetime(2026, 9, 25, 12, tzinfo=timezone).timestamp() * 1000)
    db = service_bundle["database"]
    courses = CourseManagementService(db, service_bundle["audit"], clock=clock)
    await courses.ensure_defaults(123, 456)
    start = int(datetime(2026, 9, 25, tzinfo=timezone).timestamp() * 1000)
    end = int(datetime(2026, 9, 27, tzinfo=timezone).timestamp() * 1000)
    session = (await courses.ensure_weekend_intensives(
        123, 0, starts_at=start, ends_at=end
    ))[0]

    await courses.cancel_intensive(123, session["id"], 456, reason="Suspensão operacional")
    after = (await courses.ensure_weekend_intensives(
        123, 0, starts_at=start, ends_at=end
    ))[0]

    assert after["id"] == session["id"]
    assert after["status"] == "CANCELLED"
    assert (await db.fetchone("SELECT COUNT(*) AS n FROM course_intensive_sessions"))["n"] == 1


async def test_course_system_generates_recurring_class_and_waitlist(service_bundle):
    db = service_bundle["database"]
    courses = CourseManagementService(db, service_bundle["audit"], clock=service_bundle["clock"])
    category = await courses.create_category(123, 456, "obrigatorio", "Obrigatório")
    course = await courses.create_course(
        123,
        456,
        internal_code="regras_gerais",
        name="Regras Gerais",
        category_id=category["id"],
        capacity=1,
    )
    instructor = await courses.upsert_instructor(123, 456, discord_id=456, display_name="Instrutor")
    await courses.set_instructor_habilitation(123, 456, instructor["id"], course["id"])
    await courses.create_schedule_rule(
        123,
        456,
        course_id=course["id"],
        weekday=0,
        start_minute=1200,
        duration_minute=60,
        capacity=1,
        primary_instructor_id=instructor["id"],
    )
    classes = await courses.generate_classes(
        123, 456, starts_at=1699833600000, ends_at=1700438400000
    )
    assert len(classes) == 1
    assert classes[0]["status"] == "WAITING_INSTRUCTOR"
    assert classes[0]["primary_instructor_id"] is None
    assert classes[0]["auxiliary_instructor_id"] is None
    confirmations = await db.fetchall(
        "SELECT * FROM course_class_confirmations WHERE class_id=?", (classes[0]["id"],)
    )
    assert confirmations == []
    assert (await courses.enroll_in_class(123, classes[0]["id"], 456))["status"] == "ENROLLED"


async def test_rescheduled_recurring_class_is_not_materialized_twice(service_bundle):
    db = service_bundle["database"]
    courses = CourseManagementService(db, service_bundle["audit"], clock=service_bundle["clock"])
    course = await courses.create_course(123, 456, internal_code="remarcado", name="Remarcado")
    await courses.create_schedule_rule(
        123,
        456,
        course_id=course["id"],
        weekday=0,
        start_minute=1200,
        duration_minute=60,
        capacity=20,
    )
    starts_at = 1699833600000
    ends_at = 1700438400000
    generated = await courses.generate_classes(
        123, 456, starts_at=starts_at, ends_at=ends_at
    )
    original_at = int(generated[0]["scheduled_at"])

    await courses.reschedule_class(
        123,
        generated[0]["id"],
        456,
        scheduled_at=original_at + 30 * 60_000,
        reason="Ajuste de horário",
        affect_future=False,
    )

    assert (
        await courses.generate_classes(123, 456, starts_at=starts_at, ends_at=ends_at)
        == []
    )
    rows = await db.fetchall(
        "SELECT id,scheduled_at,original_scheduled_at FROM course_classes WHERE guild_id=?",
        (123,),
    )
    assert len(rows) == 1
    assert int(rows[0]["scheduled_at"]) == original_at + 30 * 60_000
    assert int(rows[0]["original_scheduled_at"]) == original_at


@pytest.mark.asyncio
async def test_daily_gap_reuses_last_same_weekday_course_without_duplicate(service_bundle):
    timezone = ZoneInfo("America/Sao_Paulo")
    clock = service_bundle["clock"]
    clock.value = int(datetime(2026, 9, 25, 12, tzinfo=timezone).timestamp() * 1000)
    courses = CourseManagementService(service_bundle["database"], service_bundle["audit"], clock=clock)
    course = await courses.create_course(123, 456, internal_code="sabado", name="P1")
    previous_saturday = int(datetime(2026, 9, 19, 19, tzinfo=timezone).timestamp() * 1000)
    await courses.create_extra_class(
        123, 456, course_id=course["id"], scheduled_at=previous_saturday, capacity=20
    )
    start = int(datetime(2026, 9, 25, tzinfo=timezone).timestamp() * 1000)
    end = int(datetime(2026, 9, 29, tzinfo=timezone).timestamp() * 1000)

    first = await courses.fill_daily_schedule_gaps(
        123, 0, starts_at=start, ends_at=end, timezone_name="America/Sao_Paulo"
    )
    second = await courses.fill_daily_schedule_gaps(
        123, 0, starts_at=start, ends_at=end, timezone_name="America/Sao_Paulo"
    )

    saturday = int(datetime(2026, 9, 26, 19, tzinfo=timezone).timestamp() * 1000)
    rows = await courses.classes(123, starts_at=start, ends_at=end)
    assert [(row["course_id"], row["scheduled_at"], row["status"]) for row in rows] == [
        (course["id"], saturday, "WAITING_INSTRUCTOR")
    ]
    assert first["created"] == [rows[0]["id"]]
    assert second["created"] == []
    assert "2026-09-27" in first["missing"]
    assert "2026-09-28" in first["missing"]


@pytest.mark.asyncio
async def test_daily_gap_does_not_recreate_cancelled_course(service_bundle):
    timezone = ZoneInfo("America/Sao_Paulo")
    clock = service_bundle["clock"]
    clock.value = int(datetime(2026, 9, 25, 12, tzinfo=timezone).timestamp() * 1000)
    courses = CourseManagementService(service_bundle["database"], service_bundle["audit"], clock=clock)
    course = await courses.create_course(123, 456, internal_code="sabado_cancelado", name="P1")
    await courses.create_extra_class(
        123, 456, course_id=course["id"],
        scheduled_at=int(datetime(2026, 9, 19, 19, tzinfo=timezone).timestamp() * 1000),
        capacity=20,
    )
    cancelled = await courses.create_extra_class(
        123, 456, course_id=course["id"],
        scheduled_at=int(datetime(2026, 9, 26, 19, tzinfo=timezone).timestamp() * 1000),
        capacity=20,
    )
    await courses.cancel_class(123, cancelled["id"], 456, "Decisão administrativa")
    start = int(datetime(2026, 9, 25, tzinfo=timezone).timestamp() * 1000)
    end = int(datetime(2026, 9, 29, tzinfo=timezone).timestamp() * 1000)

    result = await courses.fill_daily_schedule_gaps(
        123, 0, starts_at=start, ends_at=end, timezone_name="America/Sao_Paulo"
    )

    assert result["created"] == []
    assert "2026-09-26" in result["missing"]
    rows = await courses.classes(123, starts_at=start, ends_at=end)
    assert len(rows) == 1
    assert rows[0]["status"] == "CANCELLED"


async def test_duplicate_class_never_copies_existing_staff(service_bundle):
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    course = await courses.create_course(123, 456, internal_code="duplicar", name="Duplicar")
    instructor = await courses.upsert_instructor(
        123, 456, discord_id=789, display_name="Instrutor"
    )
    await courses.set_instructor_habilitation(123, 456, instructor["id"], course["id"])
    source = await courses.create_extra_class(
        123,
        456,
        course_id=course["id"],
        scheduled_at=service_bundle["clock"]() + 86_400_000,
        capacity=10,
        primary_instructor_id=instructor["id"],
    )

    duplicated = await courses.duplicate_class(
        123,
        source["id"],
        456,
        scheduled_at=service_bundle["clock"]() + 2 * 86_400_000,
    )

    assert duplicated["status"] == "WAITING_INSTRUCTOR"
    assert duplicated["primary_instructor_id"] is None
    assert duplicated["auxiliary_instructor_id"] is None
    assert duplicated["original_primary_instructor_id"] is None
    assert duplicated["next_action"] == "Equipe deve assumir manualmente"


async def test_pending_automatic_invitations_are_retired_idempotently(service_bundle):
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    course = await courses.create_course(123, 456, internal_code="aposentar", name="Aposentar")
    await courses.upsert_instructor(123, 456, discord_id=789, display_name="Instrutor")
    cls = await courses.create_extra_class(
        123,
        456,
        course_id=course["id"],
        scheduled_at=service_bundle["clock"]() + 86_400_000,
        capacity=10,
    )
    invitation = await courses.create_next_staff_invitation(123, cls["id"], role="PRIMARY")

    retired = await courses.retire_pending_staff_invitations(123)
    repeated = await courses.retire_pending_staff_invitations(123)

    assert [item["id"] for item in retired] == [invitation["id"]]
    assert retired[0]["status"] == "EXPIRED"
    assert repeated == []
    stored = await service_bundle["database"].fetchone(
        "SELECT status,reason FROM course_staff_invitations WHERE id=?", (invitation["id"],)
    )
    assert stored["status"] == "EXPIRED"
    assert "assumir manualmente" in stored["reason"]


async def test_inactive_course_never_materializes_new_schedule(service_bundle):
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    course = await courses.create_course(123, 456, internal_code="encerrado", name="Encerrado")
    await courses.create_schedule_rule(
        123,
        456,
        course_id=course["id"],
        weekday=0,
        start_minute=1200,
        duration_minute=60,
        capacity=10,
    )
    await courses.update_course(123, course["id"], 456, active=False)
    assert await courses.schedule_rules(123) == []
    assert (
        await courses.generate_classes(123, 456, starts_at=1699833600000, ends_at=1700438400000)
        == []
    )


async def test_open_classes_uses_future_weekly_schedule_projection(service_bundle):
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    now = service_bundle["clock"]()
    course = await courses.create_course(123, 456, internal_code="agenda", name="Agenda")
    scheduled = await courses.create_extra_class(
        123,
        456,
        course_id=course["id"],
        scheduled_at=now + 3_600_000,
        capacity=10,
    )
    rows = await courses.open_classes(123)
    assert [int(row["id"]) for row in rows] == [int(scheduled["id"])]

    await courses.cancel_class(123, int(scheduled["id"]), 456, "Teste")
    assert await courses.open_classes(123) == []


async def test_manageable_classes_excludes_completed_and_cancelled(service_bundle):
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    clock = service_bundle["clock"]
    course = await courses.create_course(123, 456, internal_code="gestao", name="Gestão")
    active = await courses.create_extra_class(
        123, 456, course_id=course["id"], scheduled_at=clock() + 3_600_000, capacity=10
    )
    cancelled = await courses.create_extra_class(
        123, 456, course_id=course["id"], scheduled_at=clock() + 7_200_000, capacity=10
    )
    completed = await courses.create_extra_class(
        123, 456, course_id=course["id"], scheduled_at=clock() + 10_800_000, capacity=10
    )
    await courses.cancel_class(123, cancelled["id"], 456, "Cancelamento de teste")
    await courses.start_class(123, completed["id"], 456, [])
    await courses.finish_class(123, completed["id"], 456)

    rows = await courses.manageable_classes(123, course_id=course["id"])

    assert [int(row["id"]) for row in rows] == [int(active["id"])]


async def test_course_class_integrated_open_claim_confirm_start_finish_flow(service_bundle):
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    clock = service_bundle["clock"]
    course = await courses.create_course(
        123, 456, internal_code="ciclo-completo", name="Ciclo Completo"
    )
    instructor = await courses.upsert_instructor(
        123, 456, discord_id=789, display_name="Instrutor do Ciclo"
    )
    await courses.set_instructor_habilitation(123, 456, instructor["id"], course["id"])
    opened = await courses.create_extra_class(
        123,
        456,
        course_id=course["id"],
        scheduled_at=clock() + 86_400_000,
        capacity=10,
    )
    assert opened["status"] == "WAITING_INSTRUCTOR"

    claimed = await courses.claim_class_staff_role(123, opened["id"], 789, 789, role="PRIMARY")
    confirmed = await courses.confirm_instructor(
        123, opened["id"], 789, role="PRIMARY", available=True
    )
    started = await courses.start_class(123, opened["id"], 789, [])
    finished = await courses.finish_class(123, opened["id"], 789)

    assert claimed["status"] == "CLAIMED"
    assert confirmed["status"] == "CONFIRMED"
    assert started["total"] == 0
    assert finished["status"] == "COMPLETED"
    stored = await service_bundle["database"].fetchone(
        "SELECT status,primary_instructor_id FROM course_classes WHERE id=?", (opened["id"],)
    )
    assert dict(stored) == {
        "status": "COMPLETED",
        "primary_instructor_id": instructor["id"],
    }


async def test_course_system_reschedule_requires_reconfirmation_and_booster_is_idempotent(
    service_bundle,
):
    db = service_bundle["database"]
    courses = CourseManagementService(db, service_bundle["audit"], clock=service_bundle["clock"])
    course = await courses.create_course(123, 456, internal_code="abordagem", name="Abordagem")
    await courses.create_schedule_rule(
        123,
        456,
        course_id=course["id"],
        weekday=0,
        start_minute=1200,
        duration_minute=60,
        capacity=2,
    )
    generated = await courses.generate_classes(
        123, 456, starts_at=1699833600000, ends_at=1700438400000
    )
    assert generated
    await courses.enroll_in_class(123, generated[0]["id"], 456)
    await courses.reschedule_class(
        123,
        generated[0]["id"],
        456,
        scheduled_at=generated[0]["scheduled_at"] + 3600000,
        expected_version=1,
    )
    roster = await courses.class_roster(123, generated[0]["id"])
    assert roster[0]["enrollment_status"] == "RECONFIRMATION_REQUIRED"
    await courses.save_booster_config(123, 456, enabled=True, booster_role_id=999)
    reward = await courses.record_booster_reward(123, 456, reward_type="ROLE", boost_count=1)
    assert reward["boost_count"] == 1


async def test_course_presence_uses_join_leave_intervals(service_bundle):
    db = service_bundle["database"]
    clock = service_bundle["clock"]
    courses = CourseManagementService(db, service_bundle["audit"], clock=clock)
    course = await courses.create_course(
        123, 456, internal_code="presenca", name="Presença", presence_min_percent=80
    )
    await courses.create_schedule_rule(
        123,
        456,
        course_id=course["id"],
        weekday=0,
        start_minute=1200,
        duration_minute=60,
        capacity=2,
    )
    generated = await courses.generate_classes(
        123, 456, starts_at=1699833600000, ends_at=1700438400000
    )
    class_id = generated[0]["id"]
    await courses.enroll_in_class(123, class_id, 456)
    await courses.snapshot_presence(123, class_id, [456], actor_id=456)
    clock.advance(30 * 60 * 1000)
    await courses.record_attendance_event(123, class_id, 456, "LEAVE")
    clock.advance(30 * 60 * 1000)
    await courses.finish_class(123, class_id, 456)
    row = (await courses.class_roster(123, class_id))[0]
    assert row["total_presence_ms"] == 30 * 60 * 1000
    assert row["presence_percent"] == 50
    assert row["result_status"] == "ABSENT"


async def test_completed_class_grants_qualification_and_queues_role_sync(service_bundle):
    db = service_bundle["database"]
    clock = service_bundle["clock"]
    courses = CourseManagementService(db, service_bundle["audit"], clock=clock)
    course = await courses.create_course(
        123, 456, internal_code="conclusao", name="Conclusão", presence_min_percent=80
    )
    scheduled = await courses.create_extra_class(
        123, 456, course_id=course["id"], scheduled_at=clock() + 60_000, capacity=10
    )
    class_id = int(scheduled["id"])
    await courses.enroll_in_class(123, class_id, 456)
    clock.advance(60_000)
    await courses.snapshot_presence(123, class_id, [456], actor_id=456)
    clock.advance(60 * 60 * 1000)

    completed = await courses.finish_class(123, class_id, 456)

    assert completed["status"] == "COMPLETED"
    roster = (await courses.class_roster(123, class_id))[0]
    assert roster["presence_percent"] == 100
    assert roster["result_status"] == "APPROVED"
    history = await db.fetchall(
        "SELECT course_id, result FROM course_qualifications WHERE class_id=?", (class_id,)
    )
    assert [dict(row) for row in history] == [{"course_id": course["id"], "result": "APPROVED"}]
    changes = await db.fetchall(
        "SELECT action, source, course_id, discord_id FROM qualification_changes WHERE guild_id=123"
    )
    assert [dict(row) for row in changes] == [
        {"action": "GRANT", "source": "TRAINING", "course_id": course["id"], "discord_id": 456}
    ]
    outbox = await db.fetchall(
        "SELECT * FROM web_action_outbox WHERE action_type='QUALIFICATION_SYNC'"
    )
    assert len(outbox) == 1
    assert outbox[0]["guild_id"] == 123
    assert outbox[0]["target_discord_id"] == 456
    assert outbox[0]["status"] == "PENDING"
    assert json.loads(outbox[0]["payload_json"]) == {
        "course_id": course["id"],
        "granted": True,
        "source": "COURSE_SYSTEM",
    }
    qualifications = await service_bundle["operations"].current_member_qualifications(123, 456)
    assert [row["internal_code"] for row in qualifications] == ["conclusao"]


async def test_course_configuration_and_copy_are_independent(service_bundle):
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    source = await courses.create_course(
        123,
        456,
        internal_code="base",
        name="Base",
        minimum_rank_level=2,
        minimum_tenure_days=10,
        require_no_active_adv=True,
    )
    copied = await courses.duplicate_course(
        123, source["id"], 456, internal_code="base-copy", name="Base Copy"
    )
    assert copied["name"] == "Base Copy"
    assert copied["minimum_rank_level"] == 2
    assert copied["require_no_active_adv"] == 1
    await courses.update_course(123, copied["id"], 456, name="Changed")
    assert (await courses.courses(123, active_only=True))[0] is not None


async def test_deactivate_instructor_keeps_profile_history_but_removes_habilitation(
    service_bundle,
):
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    course = await courses.create_course(123, 456, internal_code="instrutor", name="Instrutor")
    profile = await courses.upsert_instructor(123, 456, discord_id=789, display_name="Equipe")
    await courses.set_instructor_habilitation(123, 456, profile["id"], course["id"])

    result = await courses.deactivate_instructor(123, profile["id"], 456, reason="Desligamento")

    assert result["active"] is False
    stored = await service_bundle["database"].fetchone(
        "SELECT active FROM course_instructor_profiles WHERE id=?", (profile["id"],)
    )
    assert stored["active"] == 0
    assert not await courses.habilitated_instructors(123, course["id"])


@pytest.mark.asyncio
async def test_departed_instructor_reconciliation_removes_future_allocations(service_bundle):
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    course = await courses.create_course(123, 456, internal_code="saida", name="Saída")
    present = await courses.upsert_instructor(
        123, 456, discord_id=789, display_name="Presente"
    )
    departed = await courses.upsert_instructor(
        123, 456, discord_id=790, display_name="Ausente"
    )
    await courses.set_instructor_habilitation(123, 456, departed["id"], course["id"])
    rule = await courses.create_schedule_rule(
        123,
        456,
        course_id=course["id"],
        weekday=0,
        start_minute=1200,
        duration_minute=60,
        capacity=10,
        primary_instructor_id=departed["id"],
    )
    cls = await courses.create_extra_class(
        123,
        456,
        course_id=course["id"],
        scheduled_at=service_bundle["clock"]() + 86_400_000,
        capacity=10,
        primary_instructor_id=departed["id"],
    )

    removed = await courses.deactivate_departed_instructors(
        123,
        {int(present["discord_id"])},
        900,
        reason="Saiu do Discord",
    )

    assert [int(item["discord_id"]) for item in removed] == [790]
    assert (await service_bundle["database"].fetchone(
        "SELECT active FROM course_instructor_profiles WHERE id=?", (departed["id"],)
    ))["active"] == 0
    assert (await service_bundle["database"].fetchone(
        "SELECT primary_instructor_id FROM course_schedule_rules WHERE id=?", (rule["id"],)
    ))["primary_instructor_id"] is None
    stored_class = await service_bundle["database"].fetchone(
        "SELECT primary_instructor_id,status FROM course_classes WHERE id=?", (cls["id"],)
    )
    assert dict(stored_class) == {
        "primary_instructor_id": None,
        "status": "WAITING_INSTRUCTOR",
    }
    assert await courses.deactivate_departed_instructors(
        123, {789}, 900, reason="Saiu do Discord"
    ) == []


@pytest.mark.asyncio
async def test_migration_87_converts_initial_week_to_recurring_schedule(tmp_path, monkeypatch):
    original_migrations = database_module.MIGRATIONS
    monkeypatch.setattr(
        database_module,
        "MIGRATIONS",
        tuple(migration for migration in original_migrations if migration[0] <= 86),
    )
    path = tmp_path / "weekly-course-migration-87.db"
    database = Database(path)
    await database.open()
    guild_id = 1541908574463070311
    initial_at = int(datetime(2026, 9, 5, 22, tzinfo=UTC).timestamp() * 1000)
    service = CourseManagementService(
        database,
        SimpleNamespace(record=AsyncMock()),
        clock=lambda: initial_at - 86_400_000,
    )
    course = await service.create_course(
        guild_id,
        456,
        internal_code="dirigibilidade_p1",
        name="Dirigibilidade P1",
    )
    extra_course = await service.create_course(
        guild_id,
        456,
        internal_code="curso_extra_legitimo",
        name="Curso extra legítimo",
    )
    primary = await service.upsert_instructor(
        guild_id, 456, discord_id=789, display_name="Instrutor"
    )
    auxiliary = await service.upsert_instructor(
        guild_id, 456, discord_id=790, display_name="Auxiliar"
    )
    await service.set_instructor_habilitation(guild_id, 456, primary["id"], course["id"])
    await service.set_instructor_habilitation(guild_id, 456, auxiliary["id"], course["id"])
    initial_class = await service.create_extra_class(
        guild_id,
        456,
        course_id=course["id"],
        scheduled_at=initial_at,
        capacity=20,
        primary_instructor_id=primary["id"],
        auxiliary_instructor_id=auxiliary["id"],
        channel_id=999,
    )
    unrelated_class = await service.create_extra_class(
        guild_id,
        456,
        course_id=extra_course["id"],
        scheduled_at=initial_at,
        capacity=20,
    )
    duplicate_target = await service.create_extra_class(
        guild_id,
        456,
        course_id=course["id"],
        scheduled_at=initial_at,
        capacity=20,
    )
    different_time_target = await service.create_extra_class(
        guild_id,
        456,
        course_id=course["id"],
        scheduled_at=initial_at - 60_000,
        capacity=20,
    )
    unrelated_auxiliary = await service.upsert_instructor(
        guild_id, 456, discord_id=791, display_name="Auxiliar fora da grade"
    )
    class_only_auxiliary = await service.upsert_instructor(
        guild_id, 456, discord_id=792, display_name="Auxiliar só desta turma"
    )
    for profile in (unrelated_auxiliary, class_only_auxiliary):
        await service.set_instructor_habilitation(
            guild_id, 456, profile["id"], extra_course["id"]
        )
    unrelated_rule = await service.create_schedule_rule(
        guild_id,
        456,
        course_id=extra_course["id"],
        weekday=5,
        start_minute=21 * 60,
        duration_minute=60,
        capacity=20,
        auxiliary_instructor_id=unrelated_auxiliary["id"],
    )
    unrelated_generated = await service.generate_classes(
        guild_id,
        456,
        starts_at=int(datetime(2026, 8, 31, tzinfo=UTC).timestamp() * 1000),
        ends_at=int(datetime(2026, 9, 7, tzinfo=UTC).timestamp() * 1000),
    )
    await service.assign_auxiliary(
        guild_id,
        unrelated_generated[0]["id"],
        class_only_auxiliary["id"],
        456,
    )
    await database.close()

    monkeypatch.setattr(database_module, "MIGRATIONS", original_migrations)
    upgraded = Database(path)
    await upgraded.open()
    linked = await upgraded.fetchone(
        "SELECT schedule_rule_id FROM course_classes WHERE id=?", (initial_class["id"],)
    )
    assert linked["schedule_rule_id"] is not None
    unrelated = await upgraded.fetchone(
        "SELECT schedule_rule_id FROM course_classes WHERE id=?", (unrelated_class["id"],)
    )
    assert unrelated["schedule_rule_id"] is None
    duplicate = await upgraded.fetchone(
        "SELECT schedule_rule_id FROM course_classes WHERE id=?", (duplicate_target["id"],)
    )
    assert duplicate["schedule_rule_id"] is None
    different_time = await upgraded.fetchone(
        "SELECT schedule_rule_id FROM course_classes WHERE id=?",
        (different_time_target["id"],),
    )
    assert different_time["schedule_rule_id"] is None
    unrelated_rule_auxiliaries = await upgraded.fetchall(
        "SELECT instructor_id FROM course_schedule_rule_auxiliaries "
        "WHERE rule_id=? ORDER BY instructor_id",
        (unrelated_rule["id"],),
    )
    assert unrelated_rule_auxiliaries == []
    rule = await upgraded.fetchone(
        "SELECT weekday,start_minute,primary_instructor_id,auxiliary_instructor_id "
        "FROM course_schedule_rules WHERE id=?",
        (linked["schedule_rule_id"],),
    )
    assert dict(rule) == {
        "weekday": 5,
        "start_minute": 22 * 60,
        "primary_instructor_id": None,
        "auxiliary_instructor_id": None,
    }
    copied_auxiliary = await upgraded.fetchone(
        "SELECT instructor_id FROM course_schedule_rule_auxiliaries WHERE rule_id=?",
        (linked["schedule_rule_id"],),
    )
    assert copied_auxiliary is None

    future_start = int(datetime(2026, 9, 7, tzinfo=UTC).timestamp() * 1000)
    future_service = CourseManagementService(
        upgraded,
        SimpleNamespace(record=AsyncMock()),
        clock=lambda: future_start,
    )
    generated = await future_service.generate_classes(
        guild_id,
        0,
        starts_at=future_start,
        ends_at=future_start + 7 * 86_400_000,
    )
    target_generated = [row for row in generated if row["course_id"] == course["id"]]
    assert len(target_generated) == 1
    assert target_generated[0]["scheduled_at"] == initial_at + 7 * 86_400_000
    assert target_generated[0]["channel_id"] == 999
    assert target_generated[0]["primary_instructor_id"] is None
    assert target_generated[0]["auxiliary_instructor_id"] is None
    assert target_generated[0]["status"] == "WAITING_INSTRUCTOR"
    assert (await upgraded.fetchone("SELECT MAX(version) FROM schema_migrations"))[0] == database_module.MIGRATIONS[-1][0]
    assert not await upgraded.fetchall("PRAGMA foreign_key_check")
    await upgraded.close()

    reopened = Database(path)
    await reopened.open()
    assert (
        await reopened.fetchone(
            "SELECT COUNT(*) FROM course_schedule_rules r "
            "JOIN course_catalog c ON c.id=r.course_id "
            "WHERE c.internal_code='dirigibilidade_p1'"
        )
    )[0] == 1
    assert not await reopened.fetchall("PRAGMA foreign_key_check")
    await reopened.close()


async def test_assign_auxiliary_can_replace_existing_staff_without_leaving_old_allocation(
    service_bundle,
):
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    course = await courses.create_course(
        123, 456, internal_code="troca-auxiliar", name="Troca de auxiliar"
    )
    old = await courses.upsert_instructor(
        123, 456, discord_id=789, display_name="Auxiliar antigo"
    )
    new = await courses.upsert_instructor(
        123, 456, discord_id=790, display_name="Auxiliar novo"
    )
    for profile in (old, new):
        await courses.set_instructor_habilitation(123, 456, profile["id"], course["id"])
    cls = await courses.create_extra_class(
        123,
        456,
        course_id=course["id"],
        scheduled_at=service_bundle["clock"]() + 86_400_000,
        capacity=20,
    )
    await courses.assign_auxiliary(123, cls["id"], old["id"], 456)

    await courses.assign_auxiliary(
        123, cls["id"], new["id"], 456, replace_existing=True
    )

    stored = await service_bundle["database"].fetchone(
        "SELECT auxiliary_instructor_id FROM course_classes WHERE id=?", (cls["id"],)
    )
    assert stored["auxiliary_instructor_id"] == new["id"]
    auxiliaries = await service_bundle["database"].fetchall(
        "SELECT instructor_id FROM course_class_auxiliaries WHERE class_id=?", (cls["id"],)
    )
    assert [row["instructor_id"] for row in auxiliaries] == [new["id"]]
    replaced = await service_bundle["database"].fetchone(
        "SELECT status FROM course_class_confirmations "
        "WHERE class_id=? AND instructor_id=? AND role='AUXILIARY'",
        (cls["id"], old["id"]),
    )
    assert replaced["status"] == "SUBSTITUTED"

    without_confirmation = await courses.create_extra_class(
        123,
        456,
        course_id=course["id"],
        scheduled_at=service_bundle["clock"]() + 2 * 86_400_000,
        capacity=20,
        auxiliary_instructor_id=old["id"],
    )
    result = await courses.assign_auxiliary(
        123,
        without_confirmation["id"],
        new["id"],
        456,
        replace_existing=True,
        expected_version=without_confirmation["version"],
    )
    assert result["auxiliary_instructor_id"] == new["id"]


async def test_staff_replacement_is_versioned_and_closes_previous_primary_confirmation(
    service_bundle,
):
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    course = await courses.create_course(
        123, 456, internal_code="troca-versionada", name="Troca versionada"
    )
    old = await courses.upsert_instructor(
        123, 456, discord_id=789, display_name="Instrutor antigo"
    )
    new = await courses.upsert_instructor(
        123, 456, discord_id=790, display_name="Instrutor novo"
    )
    another = await courses.upsert_instructor(
        123, 456, discord_id=791, display_name="Terceiro instrutor"
    )
    disabled = await courses.upsert_instructor(
        123,
        456,
        discord_id=792,
        display_name="Instrutor desabilitado",
        can_assume=False,
    )
    for profile in (old, new, another, disabled):
        await courses.set_instructor_habilitation(123, 456, profile["id"], course["id"])
    cls = await courses.create_extra_class(
        123,
        456,
        course_id=course["id"],
        scheduled_at=service_bundle["clock"]() + 86_400_000,
        capacity=20,
        primary_instructor_id=old["id"],
    )
    await service_bundle["database"].execute(
        "INSERT INTO course_class_confirmations(class_id,instructor_id,role,status) "
        "VALUES(?,?,'PRIMARY','PENDING')",
        (cls["id"], old["id"]),
    )

    with pytest.raises(PermissionDenied, match="não habilitado"):
        await courses.assign_substitute(
            123, cls["id"], disabled["id"], 456, expected_version=cls["version"]
        )

    result = await courses.assign_substitute(
        123, cls["id"], new["id"], 456, expected_version=cls["version"]
    )

    assert result["version"] == cls["version"] + 1
    confirmations = await service_bundle["database"].fetchall(
        "SELECT instructor_id,status FROM course_class_confirmations "
        "WHERE class_id=? AND role='PRIMARY' ORDER BY instructor_id",
        (cls["id"],),
    )
    assert [dict(row) for row in confirmations] == [
        {"instructor_id": old["id"], "status": "SUBSTITUTED"},
        {"instructor_id": new["id"], "status": "PENDING"},
    ]
    with pytest.raises(ConflictError, match="alterada por outra pessoa"):
        await courses.assign_substitute(
            123, cls["id"], another["id"], 456, expected_version=cls["version"]
        )


async def test_staff_replacement_rejects_terminal_class(service_bundle):
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    course = await courses.create_course(
        123, 456, internal_code="troca-terminal", name="Troca terminal"
    )
    profile = await courses.upsert_instructor(
        123, 456, discord_id=789, display_name="Equipe"
    )
    await courses.set_instructor_habilitation(123, 456, profile["id"], course["id"])
    cls = await courses.create_extra_class(
        123,
        456,
        course_id=course["id"],
        scheduled_at=service_bundle["clock"]() + 86_400_000,
        capacity=20,
    )
    await service_bundle["database"].execute(
        "UPDATE course_classes SET status='CANCELLED' WHERE id=?", (cls["id"],)
    )

    with pytest.raises(ConflictError, match="não aceita mais"):
        await courses.assign_auxiliary(
            123,
            cls["id"],
            profile["id"],
            456,
            replace_existing=True,
            expected_version=cls["version"],
        )


async def test_course_invitation_assignment_is_habilitated_and_single_winner(service_bundle):
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    course = await courses.create_course(123, 456, internal_code="voluntario", name="Voluntário")
    first = await courses.upsert_instructor(123, 456, discord_id=789, display_name="Primeiro")
    second = await courses.upsert_instructor(123, 456, discord_id=790, display_name="Segundo")
    await courses.set_instructor_habilitation(123, 456, first["id"], course["id"])
    await courses.set_instructor_habilitation(123, 456, second["id"], course["id"])
    await courses.create_schedule_rule(
        123,
        456,
        course_id=course["id"],
        weekday=0,
        start_minute=1200,
        duration_minute=60,
        capacity=10,
    )
    generated = await courses.generate_classes(
        123, 456, starts_at=1699833600000, ends_at=1700438400000
    )
    class_id = generated[0]["id"]
    assert len(await courses.available_volunteers(123, class_id, role="PRIMARY")) == 2
    service_bundle["clock"].value = int(generated[0]["scheduled_at"]) - 60_000
    invitation = await courses.create_next_staff_invitation(123, class_id, role="PRIMARY")
    assert invitation is not None
    accepted = await courses.accept_staff_invitation(
        invitation["id"], invitation["discord_id"], invitation["discord_id"]
    )
    assert accepted["status"] == "ACCEPTED"
    assert accepted["primary_instructor_id"] == first["id"]
    repeated = await courses.accept_staff_invitation(
        invitation["id"], invitation["discord_id"], invitation["discord_id"]
    )
    assert repeated["status"] == "ACCEPTED"
    assert await courses.create_next_staff_invitation(123, class_id, role="PRIMARY") is None


async def test_concurrent_self_service_primary_claim_has_one_winner(service_bundle):
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    course = await courses.create_course(
        123, 456, internal_code="assumir-principal", name="Assumir Principal"
    )
    first = await courses.upsert_instructor(123, 456, discord_id=791, display_name="Primeiro")
    second = await courses.upsert_instructor(123, 456, discord_id=792, display_name="Segundo")
    for profile in (first, second):
        await courses.set_instructor_habilitation(123, 456, profile["id"], course["id"])
    cls = await courses.create_extra_class(
        123,
        456,
        course_id=course["id"],
        scheduled_at=service_bundle["clock"]() + 86_400_000,
        capacity=10,
    )

    results = await asyncio.gather(
        courses.claim_class_staff_role(123, cls["id"], 791, 791, role="PRIMARY"),
        courses.claim_class_staff_role(123, cls["id"], 792, 792, role="PRIMARY"),
        return_exceptions=True,
    )
    stored = await service_bundle["database"].fetchone(
        "SELECT primary_instructor_id FROM course_classes WHERE id=?", (cls["id"],)
    )
    histories = await service_bundle["database"].fetchone(
        "SELECT COUNT(*) AS total FROM course_class_history WHERE class_id=? AND action='STAFF_ROLE_CLAIMED'",
        (cls["id"],),
    )

    assert sum(isinstance(result, dict) for result in results) == 1
    assert sum(isinstance(result, ConflictError) for result in results) == 1
    assert int(stored["primary_instructor_id"]) in {int(first["id"]), int(second["id"])}
    assert int(histories["total"]) == 1


async def test_concurrent_auxiliary_claim_can_be_released_by_the_owner(service_bundle):
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    course = await courses.create_course(
        123, 456, internal_code="assumir-auxiliar", name="Assumir Auxiliar"
    )
    primary = await courses.upsert_instructor(123, 456, discord_id=793, display_name="Principal")
    first = await courses.upsert_instructor(123, 456, discord_id=794, display_name="Auxiliar Um")
    second = await courses.upsert_instructor(123, 456, discord_id=795, display_name="Auxiliar Dois")
    for profile in (primary, first, second):
        await courses.set_instructor_habilitation(123, 456, profile["id"], course["id"])
    cls = await courses.create_extra_class(
        123,
        456,
        course_id=course["id"],
        scheduled_at=service_bundle["clock"]() + 86_400_000,
        capacity=10,
        primary_instructor_id=primary["id"],
    )

    results = await asyncio.gather(
        courses.claim_class_staff_role(123, cls["id"], 794, 794, role="AUXILIARY"),
        courses.claim_class_staff_role(123, cls["id"], 795, 795, role="AUXILIARY"),
        return_exceptions=True,
    )
    winner = next(result for result in results if isinstance(result, dict))
    winner_discord_id = 794 if winner["instructor_id"] == first["id"] else 795
    await courses.confirm_instructor(
        123,
        cls["id"],
        winner_discord_id,
        role="AUXILIARY",
        available=False,
        reason="Auxiliar liberou a própria função",
    )
    stored = await service_bundle["database"].fetchone(
        "SELECT auxiliary_instructor_id FROM course_classes WHERE id=?", (cls["id"],)
    )
    auxiliaries = await courses.class_auxiliaries(123, cls["id"])

    assert sum(isinstance(result, dict) for result in results) == 1
    assert sum(isinstance(result, ConflictError) for result in results) == 1
    assert stored["auxiliary_instructor_id"] is None
    assert auxiliaries == []


async def test_staff_release_is_permissioned_versioned_audited_and_idempotent(service_bundle):
    db = service_bundle["database"]
    courses = CourseManagementService(db, service_bundle["audit"], clock=service_bundle["clock"])
    course = await courses.create_course(123, 456, internal_code="liberar", name="Liberar")
    primary = await courses.upsert_instructor(123, 456, discord_id=796, display_name="Instrutor")
    await courses.set_instructor_habilitation(123, 456, primary["id"], course["id"])
    own = await courses.create_extra_class(
        123,
        456,
        course_id=course["id"],
        scheduled_at=service_bundle["clock"]() + 86_400_000,
        capacity=10,
        primary_instructor_id=primary["id"],
    )

    with pytest.raises(PermissionDenied, match="coordenação"):
        await courses.release_class_staff_role(
            123,
            own["id"],
            999,
            796,
            role="PRIMARY",
            expected_version=int(own["version"]),
        )
    with pytest.raises(ConflictError, match="alterada"):
        await courses.release_class_staff_role(
            123,
            own["id"],
            796,
            796,
            role="PRIMARY",
            expected_version=int(own["version"]) + 1,
        )

    released = await courses.release_class_staff_role(
        123,
        own["id"],
        796,
        796,
        role="PRIMARY",
        expected_version=int(own["version"]),
    )
    repeated = await courses.release_class_staff_role(
        123,
        own["id"],
        796,
        796,
        role="PRIMARY",
        expected_version=int(own["version"]),
    )

    assert released["status"] == "RELEASED"
    assert repeated["status"] == "ALREADY_RELEASED"
    stored = await db.fetchone(
        "SELECT primary_instructor_id,status,version FROM course_classes WHERE id=?",
        (own["id"],),
    )
    assert stored["primary_instructor_id"] is None
    assert stored["status"] == "WAITING_INSTRUCTOR"
    assert int(stored["version"]) == int(own["version"]) + 1
    history = await db.fetchall(
        "SELECT action,actor_id FROM course_class_history WHERE class_id=? AND action='STAFF_ROLE_RELEASED'",
        (own["id"],),
    )
    audits = await db.fetchall(
        "SELECT action,actor_id,target_id FROM audit_logs WHERE action='COURSE_STAFF_ROLE_RELEASED'"
    )
    assert [dict(row) for row in history] == [{"action": "STAFF_ROLE_RELEASED", "actor_id": 796}]
    assert [dict(row) for row in audits] == [
        {"action": "COURSE_STAFF_ROLE_RELEASED", "actor_id": 796, "target_id": 796}
    ]


async def test_admin_can_release_third_party_staff(service_bundle):
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    course = await courses.create_course(123, 456, internal_code="liberar-admin", name="Admin")
    primary = await courses.upsert_instructor(
        123, 456, discord_id=797, display_name="Instrutor administrado"
    )
    await courses.set_instructor_habilitation(123, 456, primary["id"], course["id"])
    cls = await courses.create_extra_class(
        123,
        456,
        course_id=course["id"],
        scheduled_at=service_bundle["clock"]() + 86_400_000,
        capacity=10,
        primary_instructor_id=primary["id"],
    )

    result = await courses.release_class_staff_role(
        123,
        cls["id"],
        900,
        797,
        role="PRIMARY",
        expected_version=int(cls["version"]),
        allow_third_party=True,
        reason="Liberação administrativa",
    )

    assert result["status"] == "RELEASED"
    audit = await service_bundle["database"].fetchone(
        "SELECT actor_id,target_id,reason FROM audit_logs WHERE action='COURSE_STAFF_ROLE_RELEASED'"
    )
    assert dict(audit) == {
        "actor_id": 900,
        "target_id": 797,
        "reason": "Liberação administrativa",
    }


async def test_unallocated_instructor_can_be_invited_and_accept_primary(service_bundle):
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    course = await courses.create_course(123, 456, internal_code="fila", name="Fila")
    assigned = await courses.upsert_instructor(123, 456, discord_id=789, display_name="Alocado")
    await courses.set_instructor_habilitation(123, 456, assigned["id"], course["id"])
    unallocated = await courses.upsert_instructor(123, 456, discord_id=790, display_name="Livre")
    await courses.create_schedule_rule(
        123,
        456,
        course_id=course["id"],
        weekday=0,
        start_minute=1200,
        duration_minute=60,
        capacity=10,
        primary_instructor_id=None,
    )
    generated = await courses.generate_classes(
        123, 456, starts_at=1699833600000, ends_at=1700438400000
    )
    service_bundle["clock"].value = int(generated[0]["scheduled_at"]) - 60_000
    candidates = await courses.available_volunteers(123, generated[0]["id"], role="PRIMARY")
    assert int(unallocated["id"]) in {int(row["id"]) for row in candidates}
    invitation = await courses.create_next_staff_invitation(123, generated[0]["id"], role="PRIMARY")
    assert invitation is not None
    assert invitation["instructor_id"] == unallocated["id"]
    result = await courses.accept_staff_invitation(invitation["id"], invitation["discord_id"], 456)
    assert result["primary_instructor_id"] == unallocated["id"]


async def test_staff_invitation_deadline_survives_restart_and_advances_queue(service_bundle):
    clock = service_bundle["clock"]
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=clock
    )
    course = await courses.create_course(123, 456, internal_code="prazo", name="Prazo")
    first = await courses.upsert_instructor(123, 456, discord_id=901, display_name="Alpha")
    second = await courses.upsert_instructor(123, 456, discord_id=902, display_name="Bravo")
    cls = await courses.create_extra_class(
        123,
        456,
        course_id=course["id"],
        scheduled_at=clock() + 86_400_000,
        capacity=10,
    )

    invitation = await courses.create_next_staff_invitation(
        123, cls["id"], role="PRIMARY", timeout_minutes=120
    )
    assert invitation is not None
    assert invitation["instructor_id"] == first["id"]
    assert invitation["expires_at"] == clock() + 30 * 60_000

    clock.advance(30 * 60_000 - 1)
    restarted = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=clock
    )
    assert await restarted.expire_due_staff_invitations(123) == []

    clock.advance(1)
    expired = await restarted.expire_due_staff_invitations(123)
    assert [row["id"] for row in expired] == [invitation["id"]]
    assert expired[0]["status"] == "EXPIRED"
    next_invitation = await restarted.create_next_staff_invitation(
        123, cls["id"], role="PRIMARY", timeout_minutes=120
    )
    assert next_invitation is not None
    assert next_invitation["instructor_id"] == second["id"]


async def test_primary_and_auxiliary_invitation_queues_are_independent(service_bundle):
    clock = service_bundle["clock"]
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=clock
    )
    course = await courses.create_course(123, 456, internal_code="dupla", name="Dupla")
    for discord_id, name in ((911, "Alpha"), (912, "Bravo"), (913, "Charlie")):
        await courses.upsert_instructor(123, 456, discord_id=discord_id, display_name=name)
    cls = await courses.create_extra_class(
        123,
        456,
        course_id=course["id"],
        scheduled_at=clock() + 86_400_000,
        capacity=10,
    )

    primary = await courses.create_next_staff_invitation(123, cls["id"], role="PRIMARY")
    auxiliary = await courses.create_next_staff_invitation(123, cls["id"], role="AUXILIARY")
    assert primary is not None and auxiliary is not None
    assert primary["instructor_id"] != auxiliary["instructor_id"]

    primary_result = await courses.accept_staff_invitation(
        primary["id"], primary["discord_id"], primary["discord_id"]
    )
    auxiliary_result = await courses.accept_staff_invitation(
        auxiliary["id"], auxiliary["discord_id"], auxiliary["discord_id"]
    )
    assert primary_result["status"] == "ACCEPTED"
    assert auxiliary_result["status"] == "ACCEPTED"
    stored = await service_bundle["database"].fetchone(
        "SELECT primary_instructor_id,auxiliary_instructor_id FROM course_classes WHERE id=?",
        (cls["id"],),
    )
    assert stored["primary_instructor_id"] == primary["instructor_id"]
    assert stored["auxiliary_instructor_id"] == auxiliary["instructor_id"]


async def test_accepted_staff_invitation_cannot_expire_later(service_bundle):
    clock = service_bundle["clock"]
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=clock
    )
    course = await courses.create_course(123, 456, internal_code="aceite", name="Aceite")
    await courses.upsert_instructor(123, 456, discord_id=921, display_name="Disponível")
    cls = await courses.create_extra_class(
        123,
        456,
        course_id=course["id"],
        scheduled_at=clock() + 86_400_000,
        capacity=10,
    )
    invitation = await courses.create_next_staff_invitation(
        123, cls["id"], role="PRIMARY", timeout_minutes=1
    )
    assert invitation is not None
    accepted = await courses.accept_staff_invitation(
        invitation["id"], invitation["discord_id"], invitation["discord_id"]
    )
    assert accepted["status"] == "ACCEPTED"
    clock.advance(60_000)
    assert await courses.expire_due_staff_invitations(123) == []


async def test_staff_invitation_timeout_and_click_race_has_one_terminal_result(service_bundle):
    clock = service_bundle["clock"]
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=clock
    )
    course = await courses.create_course(123, 456, internal_code="corrida", name="Corrida")
    await courses.upsert_instructor(123, 456, discord_id=925, display_name="Concorrente")
    cls = await courses.create_extra_class(
        123,
        456,
        course_id=course["id"],
        scheduled_at=clock() + 86_400_000,
        capacity=10,
    )
    invitation = await courses.create_next_staff_invitation(
        123, cls["id"], role="PRIMARY", timeout_minutes=1
    )
    assert invitation is not None
    clock.advance(60_000)

    accepted, expired = await asyncio.gather(
        courses.accept_staff_invitation(
            invitation["id"], invitation["discord_id"], invitation["discord_id"]
        ),
        courses.expire_due_staff_invitations(123),
    )

    stored = await service_bundle["database"].fetchone(
        "SELECT status FROM course_staff_invitations WHERE id=?", (invitation["id"],)
    )
    cls_stored = await service_bundle["database"].fetchone(
        "SELECT primary_instructor_id FROM course_classes WHERE id=?", (cls["id"],)
    )
    assert accepted["status"] == "EXPIRED"
    assert stored["status"] == "EXPIRED"
    assert cls_stored["primary_instructor_id"] is None
    assert len(expired) <= 1


async def test_cancelled_class_rejects_late_staff_invitation_acceptance(service_bundle):
    clock = service_bundle["clock"]
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=clock
    )
    course = await courses.create_course(123, 456, internal_code="cancelada", name="Cancelada")
    await courses.upsert_instructor(123, 456, discord_id=927, display_name="Instrutor")
    cls = await courses.create_extra_class(
        123,
        456,
        course_id=course["id"],
        scheduled_at=clock() + 86_400_000,
        capacity=10,
    )
    invitation = await courses.create_next_staff_invitation(123, cls["id"], role="PRIMARY")
    assert invitation is not None
    await courses.cancel_class(123, cls["id"], 456, "Operação cancelada")

    result = await courses.accept_staff_invitation(
        invitation["id"], invitation["discord_id"], invitation["discord_id"]
    )

    assert result["status"] == "EXPIRED"
    assert "turma não está mais disponível" in result["reason"]
    stored = await service_bundle["database"].fetchone(
        "SELECT primary_instructor_id FROM course_classes WHERE id=?", (cls["id"],)
    )
    assert stored["primary_instructor_id"] is None


async def test_failed_staff_invitation_delivery_advances_to_next_candidate(service_bundle):
    clock = service_bundle["clock"]
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=clock
    )
    course = await courses.create_course(123, 456, internal_code="entrega", name="Entrega")
    first = await courses.upsert_instructor(123, 456, discord_id=931, display_name="Alpha")
    second = await courses.upsert_instructor(123, 456, discord_id=932, display_name="Bravo")
    cls = await courses.create_extra_class(
        123,
        456,
        course_id=course["id"],
        scheduled_at=clock() + 86_400_000,
        capacity=10,
    )
    invitation = await courses.create_next_staff_invitation(123, cls["id"], role="PRIMARY")
    assert invitation is not None and invitation["instructor_id"] == first["id"]
    assert await courses.fail_staff_invitation_delivery(
        invitation["id"], reason="Discord indisponível"
    )
    next_invitation = await courses.create_next_staff_invitation(123, cls["id"], role="PRIMARY")
    assert next_invitation is not None
    assert next_invitation["instructor_id"] == second["id"]


async def test_base_roles_register_staff_for_every_course_without_habilitation(service_bundle):
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    course = await courses.create_course(123, 456, internal_code="cargo", name="Cargo")
    synced = await courses.sync_role_based_instructors(
        123,
        456,
        [
            {"discord_id": 811, "display_name": "Instrutor por cargo", "role_scope": "INSTRUCTOR"},
            {"discord_id": 812, "display_name": "Auxiliar por cargo", "role_scope": "AUXILIARY"},
        ],
    )
    assert synced["created"] == 2
    instructor = await service_bundle["database"].fetchone(
        "SELECT * FROM course_instructor_profiles WHERE discord_id=811"
    )
    auxiliary = await service_bundle["database"].fetchone(
        "SELECT * FROM course_instructor_profiles WHERE discord_id=812"
    )
    assert instructor["role_scope"] == "INSTRUCTOR"
    assert auxiliary["role_scope"] == "AUXILIARY"
    assert instructor["can_assume"] == 1
    assert auxiliary["can_assume"] == 1
    unchanged = await courses.sync_role_based_instructors(
        123,
        456,
        [
            {"discord_id": 811, "display_name": "Instrutor por cargo", "role_scope": "INSTRUCTOR"},
            {"discord_id": 812, "display_name": "Auxiliar por cargo", "role_scope": "AUXILIARY"},
        ],
    )
    assert unchanged == {"created": 0, "updated": 0, "deactivated": 0}
    assert (
        await service_bundle["database"].fetchone(
            "SELECT updated_at FROM course_instructor_profiles WHERE discord_id=811"
        )
    )["updated_at"] == instructor["updated_at"]
    assert (
        await service_bundle["database"].fetchone(
            "SELECT COUNT(*) AS count FROM audit_logs WHERE guild_id=123 AND action='COURSE_ROLE_STAFF_SYNCED'"
        )
    )["count"] == 1
    await courses.create_schedule_rule(
        123,
        456,
        course_id=course["id"],
        weekday=0,
        start_minute=1200,
        duration_minute=60,
        capacity=10,
        primary_instructor_id=instructor["id"],
        auxiliary_instructor_id=auxiliary["id"],
    )

    await courses.sync_role_based_instructors(123, 456, [], observed_discord_ids=[811, 812])
    inactive = await service_bundle["database"].fetchall(
        "SELECT active FROM course_instructor_profiles WHERE discord_id IN (811,812) ORDER BY discord_id"
    )
    assert [row["active"] for row in inactive] == [0, 0]


async def test_declining_allocated_staff_releases_slot_for_next_volunteer(service_bundle):
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    course = await courses.create_course(123, 456, internal_code="recusa", name="Recusa")
    await courses.sync_role_based_instructors(
        123,
        456,
        [
            {"discord_id": 821, "display_name": "Primeiro", "role_scope": "INSTRUCTOR"},
            {"discord_id": 822, "display_name": "Segundo", "role_scope": "INSTRUCTOR"},
        ],
    )
    first_profile = await service_bundle["database"].fetchone(
        "SELECT id FROM course_instructor_profiles WHERE discord_id=821"
    )
    await courses.create_schedule_rule(
        123,
        456,
        course_id=course["id"],
        weekday=0,
        start_minute=1200,
        duration_minute=60,
        capacity=10,
        primary_instructor_id=first_profile["id"],
    )
    generated = await courses.generate_classes(
        123, 456, starts_at=1699833600000, ends_at=1700438400000
    )
    class_id = generated[0]["id"]
    service_bundle["clock"].value = int(generated[0]["scheduled_at"]) - 60_000
    await courses.claim_class_staff_role(123, class_id, 821, 821, role="PRIMARY")
    await courses.confirm_instructor(
        123, class_id, 821, role="PRIMARY", available=False, reason="Sem disponibilidade"
    )
    row = await service_bundle["database"].fetchone(
        "SELECT primary_instructor_id,status FROM course_classes WHERE id=?", (class_id,)
    )
    assert row["primary_instructor_id"] is None
    assert row["status"] == "WAITING_INSTRUCTOR"
    candidates = await courses.available_volunteers(123, class_id, role="PRIMARY")
    assert {int(item["discord_id"]) for item in candidates} == {822}


async def test_course_allows_previously_blocked_member_as_auxiliary(service_bundle):
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    course = await courses.create_course(123, 456, internal_code="multiaux", name="Multi Aux")
    primary = await courses.upsert_instructor(123, 456, discord_id=801, display_name="Principal")
    aux_one = await courses.upsert_instructor(123, 456, discord_id=802, display_name="Auxiliar 1")
    aux_two = await courses.upsert_instructor(
        123, 456, discord_id=395061579101503491, display_name="Auxiliar 2"
    )
    for profile in (primary, aux_one, aux_two):
        await courses.set_instructor_habilitation(123, 456, profile["id"], course["id"])
    created = await courses.create_extra_class(
        123,
        456,
        course_id=course["id"],
        scheduled_at=service_bundle["clock"]() + 86_400_000,
        capacity=10,
    )
    await courses.claim_class_staff_role(123, created["id"], 801, 801, role="PRIMARY")
    await courses.assign_auxiliary(123, created["id"], aux_one["id"], 802)
    await courses.assign_auxiliary(123, created["id"], aux_two["id"], 803)
    auxiliaries = await courses.class_auxiliaries(123, created["id"])
    assert {int(row["discord_id"]) for row in auxiliaries} == {802, 395061579101503491}
    listed = await courses.classes(123, class_id=created["id"])
    assert listed[0]["auxiliary_instructor_discord_ids"] == "802,395061579101503491"
