"""Read-only formation policy shared by promotions and the officer workflow."""

from __future__ import annotations

import json

from .channel_names import normalize_stylized_label
from .course_catalog_seed import CURRENT_COURSES
from .database import Database
from .errors import ConflictError
from .source_cutover import linked_recruitment_target


async def _setting(database: Database, guild_id: int, key: str, default=None):
    row = await database.fetchone(
        "SELECT value_json FROM guild_settings WHERE guild_id=? AND setting_key=?",
        (guild_id, key),
    )
    return json.loads(row["value_json"]) if row else default


def _guild_id(value, default=None):
    try:
        result = int(value)
    except (ValueError, TypeError):
        return default
    return result if result > 0 else default


async def course_completion_status(
    database: Database,
    guild_id: int,
    discord_id: int,
    required_course_role_id: int,
) -> dict[str, object]:
    """Resolve one course requirement from the canonical qualification ledgers.

    The configured identifier is the Discord completion-role snowflake already
    stored by ``course_catalog``.  The lookup follows the validated principal /
    recruitment-server bridge and lets the latest explicit revoke override an
    older completion.  A missing catalog row fails closed.
    """
    source = _guild_id(await _setting(database, guild_id, "identity_source_guild_id"), guild_id)
    target = _guild_id(
        await _setting(database, source, "course_qualification_bridge_target_guild_id")
    )
    bridge = bool(await _setting(database, source, "course_qualification_bridge_enabled", False))
    if (
        bridge
        and target
        and target != source
        and guild_id in {source, target}
        and await linked_recruitment_target(database, source, target)
    ):
        guilds = {source, target}
    else:
        bridge = False
        source = guild_id
        guilds = {guild_id}

    placeholders = ",".join("?" for _ in guilds)
    catalogs = await database.fetchall(
        f"""
        SELECT guild_id, internal_code, name, course_role_id, active
        FROM course_catalog
        WHERE guild_id IN ({placeholders}) AND course_role_id=?
        ORDER BY active DESC, CASE WHEN guild_id=? THEN 0 ELSE 1 END, id
        """,
        (*sorted(guilds), required_course_role_id, guild_id),
    )
    if not catalogs:
        return {
            "configured": False,
            "qualified": False,
            "course_role_id": required_course_role_id,
            "equivalent_role_ids": (required_course_role_id,),
            "course_name": None,
            "internal_code": None,
            "event_at": None,
        }

    catalog = catalogs[0]
    internal_code = str(catalog["internal_code"])
    course_name = str(catalog["name"])
    equivalent_roles = await database.fetchall(
        f"""SELECT course_role_id FROM course_catalog
            WHERE guild_id IN ({placeholders}) AND internal_code=? AND active=1""",
        (*sorted(guilds), internal_code),
    )
    equivalent_role_ids = tuple(
        sorted({required_course_role_id, *(int(row["course_role_id"]) for row in equivalent_roles)})
    )
    events: list[tuple[int, bool]] = []
    for course_guild in guilds:
        rows = await database.fetchall(
            """
            SELECT q.recorded_at AS event_at, q.action='GRANT' AS granted,
                   q.correlation_id
            FROM qualification_changes q
            JOIN course_catalog c ON c.id=q.course_id AND c.guild_id=q.guild_id
            WHERE q.guild_id=? AND q.discord_id=? AND c.internal_code=?
            UNION ALL
            SELECT q.completed_at, 1, NULL
            FROM course_qualifications q
            JOIN course_catalog c ON c.id=q.course_id AND c.guild_id=q.guild_id
            WHERE q.guild_id=? AND q.discord_id=? AND c.internal_code=?
              AND q.result='APPROVED'
            UNION ALL
            SELECT q.recorded_at, q.result='APPROVED', NULL
            FROM member_qualifications q
            JOIN course_catalog c ON c.guild_id=q.guild_id
              AND lower(c.name)=lower(q.course_name)
            WHERE q.guild_id=? AND q.discord_id=? AND c.internal_code=?
            """,
            (course_guild, discord_id, internal_code) * 3,
        )
        for row in rows:
            if str(row["correlation_id"] or "").startswith("course-bridge:"):
                continue
            events.append((int(row["event_at"]), bool(row["granted"])))
    if bridge:
        shared = await database.fetchone(
            """
            SELECT event_at, granted FROM course_shared_qualifications
            WHERE source_guild_id=? AND discord_id=? AND internal_code=?
            """,
            (source, discord_id, internal_code),
        )
        if shared:
            events.append((int(shared["event_at"]), bool(shared["granted"])))

    # At the same timestamp an explicit revoke is the safer, deterministic
    # winner.  Removing a course only blocks a future promotion; it never
    # changes a rank that has already been granted.
    event_at, qualified = (
        max(events, key=lambda item: (item[0], not item[1]))
        if events
        else (None, False)
    )
    return {
        "configured": True,
        "qualified": qualified,
        "course_role_id": required_course_role_id,
        "equivalent_role_ids": equivalent_role_ids,
        "course_name": course_name,
        "internal_code": internal_code,
        "event_at": event_at,
    }


async def promotion_requires_formation(
    database: Database,
    guild_id: int,
    current_level: int,
    target_level: int,
) -> bool:
    ranks = await database.fetchall(
        "SELECT name, prefix, level FROM ranks WHERE guild_id=?",
        (guild_id,),
    )
    cadets = [
        int(row["level"])
        for row in ranks
        if any(
            normalize_stylized_label(str(row[key] or "")).strip("[] ") == "cadete"
            for key in ("name", "prefix")
        )
    ]
    if cadets:
        return current_level >= min(cadets) or target_level > min(cadets)
    # Partial catalogs must not allow a known officer rank to bypass the gate.
    officer_names = {
        normalize_stylized_label(name)
        for name in (
            "aspirante",
            "aspirante a oficial",
            "2º tenente",
            "1º tenente",
            "capitao",
            "major",
            "tenente coronel",
            "coronel",
            "sub comandante",
            "comandante",
            "comandante geral",
        )
    }
    return any(
        int(row["level"]) in {current_level, target_level}
        and normalize_stylized_label(str(row["name"])).replace("-", " ") in officer_names
        for row in ranks
    )


async def officer_formation(database: Database, guild_id: int, discord_id: int) -> dict:
    """Combine genuine completion events; later revocations win over old diplomas."""
    async with database.transaction():
        source = _guild_id(await _setting(database, guild_id, "identity_source_guild_id"), guild_id)
        target = _guild_id(
            await _setting(database, source, "course_qualification_bridge_target_guild_id")
        )
        bridge = bool(
            await _setting(database, source, "course_qualification_bridge_enabled", False)
        )
        if (
            bridge
            and target
            and target != source
            and guild_id in {source, target}
            and await linked_recruitment_target(database, source, target)
        ):
            guilds = {source, target}
        else:
            bridge = False
            source = guild_id
            guilds = {guild_id}
        unit = await database.fetchone(
            """SELECT u.code, u.display_name FROM special_unit_memberships sm
            JOIN special_units u ON u.code=sm.unit_code AND u.enabled=1
            JOIN members m ON m.id=sm.member_id AND m.guild_id=sm.canonical_guild_id
              AND m.discord_id=sm.discord_id AND m.status='ACTIVE'
            WHERE sm.canonical_guild_id=? AND sm.discord_id=? AND sm.status='ACTIVE'
            LIMIT 1""",
            (source, discord_id),
        )
        events: dict[str, tuple[int, bool]] = {}

        def observe(code, timestamp, granted):
            candidate = (int(timestamp), bool(granted))
            old = events.get(code)
            if old is None or candidate[0] > old[0] or (candidate[0] == old[0] and not granted):
                events[code] = candidate

        for course_guild in guilds:
            rows = await database.fetchall(
                """SELECT c.internal_code, q.recorded_at AS event_at,
                          q.action='GRANT' AS granted, q.correlation_id
                FROM qualification_changes q
                JOIN course_catalog c ON c.id=q.course_id AND c.guild_id=q.guild_id
                JOIN members m ON m.id=q.member_id AND m.guild_id=q.guild_id
                  AND m.discord_id=q.discord_id
                WHERE q.guild_id=? AND q.discord_id=?
                UNION ALL
                SELECT c.internal_code, q.completed_at, 1, NULL
                FROM course_qualifications q
                JOIN course_catalog c ON c.id=q.course_id AND c.guild_id=q.guild_id
                JOIN members m ON m.id=q.member_id AND m.guild_id=q.guild_id
                  AND m.discord_id=q.discord_id
                WHERE q.guild_id=? AND q.discord_id=? AND q.result='APPROVED'
                UNION ALL
                SELECT c.internal_code, q.recorded_at, 1, NULL
                FROM member_qualifications q
                JOIN course_catalog c ON c.guild_id=q.guild_id
                  AND lower(c.name)=lower(q.course_name)
                JOIN members m ON m.id=q.member_id AND m.guild_id=q.guild_id
                  AND m.discord_id=q.discord_id
                WHERE q.guild_id=? AND q.discord_id=? AND q.result='APPROVED'""",
                (course_guild, discord_id) * 3,
            )
            for row in rows:
                # Delivery time is not the completion/revocation event time.
                if str(row["correlation_id"] or "").startswith("course-bridge:"):
                    continue
                observe(row["internal_code"], row["event_at"], row["granted"])
        if bridge:
            for row in await database.fetchall(
                "SELECT * FROM course_shared_qualifications WHERE source_guild_id=? AND discord_id=?",
                (source, discord_id),
            ):
                observe(row["internal_code"], row["event_at"], row["granted"])
        missing_courses = [
            c.name for c in CURRENT_COURSES if not events.get(c.internal_code, (0, False))[1]
        ]
        missing = []
        if unit is None:
            missing.append("UNIDADE_ATIVA")
        if missing_courses:
            missing.append("CURSOS_COMPLETOS")
        return {
            "eligible": not missing,
            "missing": missing,
            "unit": dict(unit) if unit else None,
            "missing_courses": missing_courses,
            "required_courses": [c.name for c in CURRENT_COURSES],
        }


async def require_officer_formation(database: Database, guild_id: int, discord_id: int) -> dict:
    result = await officer_formation(database, guild_id, discord_id)
    if not result["eligible"]:
        reasons = []
        if result["unit"] is None:
            reasons.append("ingresso ativo em uma unidade")
        if result["missing_courses"]:
            reasons.append("conclusão dos cursos: " + ", ".join(result["missing_courses"]))
        raise ConflictError("Requisitos do Oficialato não atendidos: " + "; ".join(reasons) + ".")
    return result
