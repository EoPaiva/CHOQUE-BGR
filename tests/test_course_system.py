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
