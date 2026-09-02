from choque.course_catalog_seed import CURRENT_COURSES
from choque.course_system import CourseManagementService

from .conftest import DISCORD_ID, GUILD_ID


async def seed_formation(bundle, *, guild_id=GUILD_ID, discord_id=DISCORD_ID, unit=True):
    db = bundle["database"]
    member = await db.fetchone(
        "SELECT id FROM members WHERE guild_id=? AND discord_id=?", (guild_id, discord_id)
    )
    courses = CourseManagementService(db, bundle["audit"], clock=bundle["clock"])
    if unit:
        await db.execute(
            """INSERT INTO special_unit_memberships(
                canonical_guild_id, member_id, discord_id, unit_code, joined_at, updated_at
            ) VALUES (?, ?, ?, 'ROCAM', ?, ?)""",
            (guild_id, member["id"], discord_id, bundle["clock"](), bundle["clock"]()),
        )
    ids = []
    for index, spec in enumerate(CURRENT_COURSES):
        course = await courses.create_course(
            guild_id,
            999,
            internal_code=spec.internal_code,
            name=spec.name,
            course_role_id=10000 + index,
            course_role_name=spec.completion_role_name,
        )
        ids.append(course["id"])
        await db.execute(
            """INSERT INTO qualification_changes(
                guild_id, member_id, discord_id, course_id, action, source,
                reason, correlation_id, recorded_at
            ) VALUES (?, ?, ?, ?, 'GRANT', 'TRAINING', 'Conclusão teste', ?, ?)""",
            (
                guild_id,
                member["id"],
                discord_id,
                course["id"],
                f"formation-test:{guild_id}:{index}",
                bundle["clock"](),
            ),
        )
    return ids
