from __future__ import annotations

import pytest

from choque.course_system import CourseManagementService
from choque.errors import ConflictError, PermissionDenied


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


async def test_inactive_course_never_materializes_new_schedule(service_bundle):
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    course = await courses.create_course(123, 456, internal_code="encerrado", name="Encerrado")
    await courses.create_schedule_rule(
        123, 456, course_id=course["id"], weekday=0, start_minute=1200,
        duration_minute=60, capacity=10,
    )
    await courses.update_course(123, course["id"], 456, active=False)
    assert await courses.schedule_rules(123) == []
    assert await courses.generate_classes(
        123, 456, starts_at=1699833600000, ends_at=1700438400000
    ) == []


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


async def test_deactivate_instructor_keeps_profile_history_but_removes_habilitation(
    service_bundle,
):
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    course = await courses.create_course(123, 456, internal_code="instrutor", name="Instrutor")
    profile = await courses.upsert_instructor(123, 456, discord_id=789, display_name="Equipe")
    await courses.set_instructor_habilitation(123, 456, profile["id"], course["id"])

    result = await courses.deactivate_instructor(
        123, profile["id"], 456, reason="Desligamento"
    )

    assert result["active"] is False
    stored = await service_bundle["database"].fetchone(
        "SELECT active FROM course_instructor_profiles WHERE id=?", (profile["id"],)
    )
    assert stored["active"] == 0
    assert not await courses.habilitated_instructors(123, course["id"])


async def test_course_volunteer_assignment_is_habilitated_and_single_winner(service_bundle):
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
    await courses.assign_substitute(
        123, class_id, first["id"], 789, volunteer=True, reason="Aceite"
    )
    try:
        await courses.assign_substitute(
            123, class_id, second["id"], 790, volunteer=True, reason="Corrida concorrente"
        )
    except ConflictError as exc:
        assert "preenchida" in str(exc)
    else:
        raise AssertionError("dois voluntários não podem assumir a mesma vaga")


async def test_unallocated_instructor_can_be_invited_and_accept_primary(service_bundle):
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    course = await courses.create_course(123, 456, internal_code="fila", name="Fila")
    assigned = await courses.upsert_instructor(123, 456, discord_id=789, display_name="Alocado")
    await courses.set_instructor_habilitation(123, 456, assigned["id"], course["id"])
    unallocated = await courses.upsert_instructor(123, 456, discord_id=790, display_name="Livre")
    await courses.create_schedule_rule(
        123, 456, course_id=course["id"], weekday=0, start_minute=1200,
        duration_minute=60, capacity=10, primary_instructor_id=None,
    )
    generated = await courses.generate_classes(
        123, 456, starts_at=1699833600000, ends_at=1700438400000
    )
    candidates = await courses.available_volunteers(123, generated[0]["id"], role="PRIMARY")
    assert int(unallocated["id"]) in {int(row["id"]) for row in candidates}
    result = await courses.assign_substitute(
        123, generated[0]["id"], unallocated["id"], 456, volunteer=True, reason="Escala aceita"
    )
    assert result["primary_instructor_id"] == unallocated["id"]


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
    await courses.create_schedule_rule(
        123, 456, course_id=course["id"], weekday=0, start_minute=1200,
        duration_minute=60, capacity=10, primary_instructor_id=instructor["id"],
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
        123, 456, course_id=course["id"], weekday=0, start_minute=1200,
        duration_minute=60, capacity=10, primary_instructor_id=first_profile["id"],
    )
    generated = await courses.generate_classes(123, 456, starts_at=1699833600000, ends_at=1700438400000)
    class_id = generated[0]["id"]
    await courses.confirm_instructor(123, class_id, 821, role="PRIMARY", available=False, reason="Sem disponibilidade")
    row = await service_bundle["database"].fetchone(
        "SELECT primary_instructor_id,status FROM course_classes WHERE id=?", (class_id,)
    )
    assert row["primary_instructor_id"] is None
    assert row["status"] == "WAITING_INSTRUCTOR"
    candidates = await courses.available_volunteers(123, class_id, role="PRIMARY")
    assert {int(item["discord_id"]) for item in candidates} == {822}


async def test_course_allows_multiple_auxiliaries_and_excludes_forbidden_staff(service_bundle):
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    course = await courses.create_course(123, 456, internal_code="multiaux", name="Multi Aux")
    primary = await courses.upsert_instructor(123, 456, discord_id=801, display_name="Principal")
    aux_one = await courses.upsert_instructor(123, 456, discord_id=802, display_name="Auxiliar 1")
    aux_two = await courses.upsert_instructor(123, 456, discord_id=803, display_name="Auxiliar 2")
    for profile in (primary, aux_one, aux_two):
        await courses.set_instructor_habilitation(123, 456, profile["id"], course["id"])
    await courses.create_schedule_rule(
        123, 456, course_id=course["id"], weekday=0, start_minute=1200,
        duration_minute=60, capacity=10, primary_instructor_id=primary["id"],
        auxiliary_instructor_ids=[aux_one["id"], aux_two["id"]],
    )
    generated = await courses.generate_classes(123, 456, starts_at=1699833600000, ends_at=1700438400000)
    auxiliaries = await courses.class_auxiliaries(123, generated[0]["id"])
    assert {int(row["discord_id"]) for row in auxiliaries} == {802, 803}
    listed = await courses.classes(123, starts_at=1699833600000, ends_at=1700438400000)
    assert listed[0]["auxiliary_instructor_discord_ids"] == "802,803"
    with pytest.raises(PermissionDenied):
        await courses.upsert_instructor(
            123, 456, discord_id=395061579101503491, display_name="Bloqueado"
        )
