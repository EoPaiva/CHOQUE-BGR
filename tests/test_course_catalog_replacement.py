from __future__ import annotations

import pytest

from choque.course_catalog_seed import CURRENT_COURSE_CODES, CURRENT_COURSES
from choque.course_system import CourseManagementService


@pytest.mark.asyncio
async def test_ensure_defaults_replaces_active_catalog_and_preserves_legacy_rows(service_bundle):
    db = service_bundle["database"]
    courses = CourseManagementService(db, service_bundle["audit"], clock=service_bundle["clock"])
    category = await courses.create_category(123, 456, "obrigatorio", "Obrigatório")
    legacy = await courses.create_course(
        123, 456, internal_code="modulacao", name="Modulação", category_id=category["id"]
    )
    await courses.ensure_defaults(123, 456)
    active = await courses.courses(123, active_only=True)
    assert {str(row["internal_code"]) for row in active} == set(CURRENT_COURSE_CODES)
    historical = await db.fetchone("SELECT active FROM course_catalog WHERE id=?", (legacy["id"],))
    assert historical["active"] == 0
    assert {str(row["name"]) for row in active} == {item.name for item in CURRENT_COURSES}


@pytest.mark.asyncio
async def test_staff_course_selection_is_replaced_and_can_be_cleared(service_bundle):
    db = service_bundle["database"]
    courses = CourseManagementService(db, service_bundle["audit"], clock=service_bundle["clock"])
    await courses.ensure_defaults(123, 456)
    active = await courses.courses(123, active_only=True)
    profile = await courses.upsert_instructor(123, 456, discord_id=789, display_name="Equipe")
    selected = [int(active[0]["id"]), int(active[1]["id"])]
    assert await courses.set_instructor_course_selections(123, 456, profile["id"], selected) == selected
    for course_id in selected:
        rows = await courses.habilitated_instructors(123, course_id)
        assert [int(row["discord_id"]) for row in rows] == [789]
    saved = await db.fetchall(
        "SELECT course_id FROM course_instructor_habilitations WHERE instructor_id=? AND active=1 ORDER BY course_id",
        (profile["id"],),
    )
    assert [int(row["course_id"]) for row in saved] == sorted(selected)
    await courses.set_instructor_course_selections(123, 456, profile["id"], [])
    assert not await courses.habilitated_instructors(123, selected[0])


@pytest.mark.asyncio
async def test_previously_blocked_member_can_register_and_select_courses(service_bundle):
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    await courses.ensure_defaults(123, 456)
    profile = await courses.upsert_instructor(
        123, 456, discord_id=395061579101503491, display_name="Instrutor"
    )
    course_id = int((await courses.courses(123, active_only=True))[0]["id"])
    assert await courses.set_instructor_course_selections(
        123, 456, profile["id"], [course_id]
    ) == [course_id]
    listed = await courses.instructors(123, active_only=True)
    assert 395061579101503491 in {int(row["discord_id"]) for row in listed}
    eligible = await courses.habilitated_instructors(123, course_id)
    assert 395061579101503491 in {int(row["discord_id"]) for row in eligible}
