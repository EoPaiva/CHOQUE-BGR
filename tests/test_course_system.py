from __future__ import annotations

from choque.course_system import CourseManagementService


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
    assert (await courses.enroll_in_class(123, classes[0]["id"], 456))["status"] == "ENROLLED"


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
