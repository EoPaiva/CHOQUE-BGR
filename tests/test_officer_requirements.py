from __future__ import annotations

import pytest

from choque.course_catalog_seed import CURRENT_COURSES
from choque.errors import ConflictError
from choque.models import PersonnelActionType
from choque.officer_requirements import officer_formation, promotion_requires_formation

from .conftest import DISCORD_ID, GUILD_ID
from .officer_requirements_support import seed_formation
from .test_career_progression import (
    prepare_progression,
    seed_progression_course,
    seed_valid_hours,
)
from .test_officer_candidacy import _answer_all, _prepare_eligible_member, _rank


@pytest.mark.asyncio
async def test_no_catalog_or_unit_text_cannot_satisfy_formation(service_bundle):
    result = await officer_formation(service_bundle["database"], GUILD_ID, DISCORD_ID)
    assert result["missing"] == ["UNIDADE_ATIVA", "CURSOS_COMPLETOS"]
    assert len(result["missing_courses"]) == 7


@pytest.mark.asyncio
@pytest.mark.parametrize("state", ["LEFT", "TRANSFERRED", "DISABLED", "DISMISSED"])
async def test_inactive_unit_or_member_does_not_qualify(service_bundle, state):
    await seed_formation(service_bundle)
    db = service_bundle["database"]
    if state == "DISABLED":
        await db.execute("UPDATE special_units SET enabled=0 WHERE code='ROCAM'")
    elif state == "DISMISSED":
        await db.execute("UPDATE members SET status='DISMISSED'")
    else:
        await db.execute("UPDATE special_unit_memberships SET status=?", (state,))
    result = await officer_formation(db, GUILD_ID, DISCORD_ID)
    assert result["missing"] == ["UNIDADE_ATIVA"]


@pytest.mark.asyncio
@pytest.mark.parametrize("index", range(7))
async def test_every_current_course_is_required(service_bundle, index):
    ids = await seed_formation(service_bundle)
    await service_bundle["database"].execute(
        "UPDATE qualification_changes SET action='REVOKE' WHERE course_id=?", (ids[index],)
    )
    result = await officer_formation(service_bundle["database"], GUILD_ID, DISCORD_ID)
    assert result["missing_courses"] == [CURRENT_COURSES[index].name]


@pytest.mark.asyncio
async def test_legacy_completion_does_not_resurrect_revoked_course(service_bundle):
    ids = await seed_formation(service_bundle)
    db, now = service_bundle["database"], service_bundle["clock"]()
    await db.execute(
        """INSERT INTO member_qualifications(guild_id,member_id,discord_id,course_name,
        result,responsible_id,recorded_at)
        SELECT guild_id,id,discord_id,?,'APPROVED',999,? FROM members""",
        (CURRENT_COURSES[0].name, now - 1),
    )
    await db.execute(
        "UPDATE qualification_changes SET action='REVOKE' WHERE course_id=?", (ids[0],)
    )
    assert not (await officer_formation(db, GUILD_ID, DISCORD_ID))["eligible"]
    await db.execute("UPDATE member_qualifications SET recorded_at=?", (now + 1,))
    assert (await officer_formation(db, GUILD_ID, DISCORD_ID))["eligible"]


@pytest.mark.asyncio
@pytest.mark.parametrize("linked", [True, False])
async def test_only_explicit_course_pair_is_used(service_bundle, linked):
    bundle = service_bundle
    await seed_formation(bundle)
    await bundle["database"].execute("DELETE FROM qualification_changes")
    await bundle["members"].create_or_update(
        222,
        DISCORD_ID,
        discord_nick="Test",
        mta_nick="Test",
        character_id="78",
        unit="BGR",
        rank_id=None,
        actor_id=999,
    )
    await seed_formation(bundle, guild_id=222, unit=False)
    settings = bundle["settings"]
    await settings.set(GUILD_ID, "course_qualification_bridge_enabled", True, 999)
    await settings.set(GUILD_ID, "course_qualification_bridge_target_guild_id", 222, 999)
    await settings.set(222, "identity_source_guild_id", GUILD_ID if linked else 333, 999)
    result = await officer_formation(bundle["database"], GUILD_ID, DISCORD_ID)
    assert result["eligible"] is linked


@pytest.mark.asyncio
async def test_shared_revocation_wins_over_delivery_timestamp(service_bundle):
    bundle = service_bundle
    ids = await seed_formation(bundle)
    for guild, key, value in (
        (GUILD_ID, "course_qualification_bridge_enabled", True),
        (GUILD_ID, "course_qualification_bridge_target_guild_id", 222),
        (222, "identity_source_guild_id", GUILD_ID),
    ):
        await bundle["settings"].set(guild, key, value, 999)
    db, now = bundle["database"], bundle["clock"]()
    await db.execute(
        "INSERT INTO course_shared_qualifications VALUES (?, ?, ?, 0, 2, ?, 'TEST')",
        (GUILD_ID, DISCORD_ID, CURRENT_COURSES[0].internal_code, now + 1),
    )
    await db.execute(
        """UPDATE qualification_changes SET correlation_id='course-bridge:delayed',
        recorded_at=? WHERE course_id=?""",
        (now + 1000, ids[0]),
    )
    result = await officer_formation(db, GUILD_ID, DISCORD_ID)
    assert result["missing_courses"] == [CURRENT_COURSES[0].name]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "from_name,to_name,blocked",
    [
        ("SUBTENENTE", "CADETE", False),
        ("CADETE", "2º TENENTE", True),
        ("SOLDADO", "2º TENENTE", True),
        ("2º TENENTE", "1º TENENTE", True),
    ],
)
async def test_promotion_boundary_and_no_partial_writes(
    service_bundle, from_name, to_name, blocked
):
    db = service_bundle["database"]
    ranks = {}
    for level, name in enumerate(
        ("SOLDADO", "SUBTENENTE", "CADETE", "2º TENENTE", "1º TENENTE"), 1
    ):
        ranks[name] = await _rank(service_bundle, name, level)
    await db.execute("UPDATE members SET rank_id=?", (ranks[from_name],))

    async def promote():
        return await service_bundle["personnel"].change_rank_to(
            GUILD_ID,
            DISCORD_ID,
            ranks[to_name],
            PersonnelActionType.PROMOTION,
            actor_id=999,
            reason="Progressão humana",
            enqueue_discord_sync=True,
        )

    if blocked:
        with pytest.raises(ConflictError, match="unidade"):
            await promote()
        assert (await db.fetchone("SELECT rank_id FROM members"))[0] == ranks[from_name]
        for table in ("personnel_actions", "web_action_outbox", "career_notifications"):
            assert (await db.fetchone(f"SELECT COUNT(*) FROM {table}"))[0] == 0
        await seed_formation(service_bundle)
    await promote()
    assert (await db.fetchone("SELECT rank_id FROM members"))[0] == ranks[to_name]
    # Demotion must remain possible after formation is lost.
    await db.execute("UPDATE special_unit_memberships SET status='LEFT'")
    await service_bundle["personnel"].change_rank_to(
        GUILD_ID,
        DISCORD_ID,
        ranks[from_name],
        PersonnelActionType.DEMOTION,
        actor_id=999,
        reason="Revisão humana",
    )


@pytest.mark.asyncio
async def test_known_officer_rank_without_cadet_catalog_fails_closed(service_bundle):
    await _rank(service_bundle, "2º TENENTE", 10)
    assert await promotion_requires_formation(service_bundle["database"], GUILD_ID, 1, 10)


@pytest.mark.asyncio
async def test_old_draft_cannot_bypass_lost_unit(service_bundle):
    await _prepare_eligible_member(service_bundle)
    career, db = service_bundle["career"], service_bundle["database"]
    application = await career.start_officer_application(GUILD_ID, DISCORD_ID)
    await _answer_all(service_bundle, application["id"])
    await db.execute("UPDATE special_unit_memberships SET status='LEFT'")
    questions = await career.officer_questionnaire(GUILD_ID)
    for call in (
        lambda: career.start_officer_application(GUILD_ID, DISCORD_ID),
        lambda: career.save_officer_answer(
            GUILD_ID,
            application["id"],
            DISCORD_ID,
            questions["questions"][0]["id"],
            "Resposta suficientemente longa",
        ),
        lambda: career.submit_officer_application(GUILD_ID, application["id"], DISCORD_ID),
    ):
        with pytest.raises(ConflictError, match="unidade"):
            await call()
    assert (await db.fetchone("SELECT status FROM officer_applications"))[0] == "DRAFT"


@pytest.mark.asyncio
@pytest.mark.parametrize("decision", ["APPROVED", "APPROVED_CONDITIONAL", "REJECTED", "RETURNED"])
async def test_approval_rechecks_but_rejection_and_return_remain_possible(service_bundle, decision):
    await _prepare_eligible_member(service_bundle)
    career, db = service_bundle["career"], service_bundle["database"]
    app = await career.start_officer_application(GUILD_ID, DISCORD_ID)
    await db.execute("UPDATE officer_applications SET status='IN_REVIEW', assigned_to=999")
    await db.execute("UPDATE qualification_changes SET action='REVOKE'")

    async def decide():
        return await career.decide_officer_application(
            GUILD_ID,
            app["id"],
            999,
            decision=decision,
            reason="Decisão humana fundamentada",
            condition_text="Condição posterior",
        )

    if decision.startswith("APPROVED"):
        with pytest.raises(ConflictError, match="cursos"):
            await decide()
        assert (await db.fetchone("SELECT status FROM officer_applications"))[0] == "IN_REVIEW"
    else:
        await decide()
        assert (await db.fetchone("SELECT status FROM officer_applications"))[0] == decision


@pytest.mark.asyncio
async def test_pending_unit_application_does_not_count(service_bundle):
    await seed_formation(service_bundle, unit=False)
    db = service_bundle["database"]
    await db.execute(
        """INSERT INTO special_unit_applications(
            recruitment_guild_id,canonical_guild_id,member_id,discord_id,unit_code,
            submitted_at,updated_at
        ) SELECT 222,guild_id,id,discord_id,'ROCAM',1,1 FROM members"""
    )
    assert (await officer_formation(db, GUILD_ID, DISCORD_ID))["missing"] == ["UNIDADE_ATIVA"]


@pytest.mark.asyncio
async def test_creation_rechecks_formation_after_initial_preview(service_bundle, monkeypatch):
    await _prepare_eligible_member(service_bundle)
    career, db = service_bundle["career"], service_bundle["database"]
    original = career.ensure_officer_questionnaire

    async def changed(*args, **kwargs):
        questionnaire = await original(*args, **kwargs)
        await db.execute("UPDATE special_unit_memberships SET status='LEFT'")
        return questionnaire

    monkeypatch.setattr(career, "ensure_officer_questionnaire", changed)
    with pytest.raises(ConflictError, match="unidade"):
        await career.start_officer_application(GUILD_ID, DISCORD_ID)
    assert (await db.fetchone("SELECT COUNT(*) FROM officer_applications"))[0] == 0


@pytest.mark.asyncio
async def test_hours_until_cadet_unaffected_and_stale_above_cadet_rule_is_manual(service_bundle):
    career = await prepare_progression(service_bundle)
    db = service_bundle["database"]
    await seed_progression_course(service_bundle, 1543832444371869837)
    await seed_valid_hours(service_bundle, 80)
    await db.execute(
        """UPDATE members SET rank_id=(SELECT id FROM ranks WHERE name='SUBTENENTE'),
            joined_at=?, rank_sync_status='SYNCED'""",
        (service_bundle["clock"]() - 7 * 86400000,),
    )
    assert (
        await career.process_member(
            GUILD_ID,
            DISCORD_ID,
            member_role_ids={1543832444371869837},
        )
    )["status"] == "PROMOTED"
    cadet = await db.fetchone("SELECT id FROM ranks WHERE name='CADETE'")
    officer = await _rank(service_bundle, "2º TENENTE", 90)
    await db.execute(
        """INSERT INTO career_progression_rules(
            guild_id,from_rank_id,to_rank_id,target_total_ms,minimum_tenure_ms,
            enabled,created_at,updated_at,sequence_number
        ) VALUES (?,?,?,0,0,1,1,1,8)""",
        (GUILD_ID, cadet[0], officer),
    )
    assert (await career.process_member(GUILD_ID, DISCORD_ID))["status"] == "MANUAL_ONLY"
    assert (await db.fetchone("SELECT rank_id FROM members"))[0] == cadet[0]


@pytest.mark.asyncio
async def test_promotion_preview_lists_unit_and_current_courses(service_bundle):
    await _prepare_eligible_member(service_bundle)
    db = service_bundle["database"]
    await _rank(service_bundle, "2º TENENTE", 90)
    await db.execute("UPDATE members SET rank_id=(SELECT id FROM ranks WHERE name='CADETE')")
    await db.execute("UPDATE special_unit_memberships SET status='LEFT'")
    await db.execute("UPDATE qualification_changes SET action='REVOKE'")
    result = await service_bundle["operations"].promotion_eligibility(GUILD_ID, DISCORD_ID)
    assert result["checks"]["active_unit"] is False
    assert result["checks"]["officer_courses"] is False
    assert len(result["missing_courses"]) == 7
    assert result["eligible_for_human_review"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize("caller", [222, 333])
async def test_caller_must_belong_to_explicit_course_pair(service_bundle, caller):
    await seed_formation(service_bundle)
    settings = service_bundle["settings"]
    await settings.set(GUILD_ID, "course_qualification_bridge_enabled", True, 999)
    await settings.set(GUILD_ID, "course_qualification_bridge_target_guild_id", 222, 999)
    await settings.set(222, "identity_source_guild_id", GUILD_ID, 999)
    await settings.set(333, "identity_source_guild_id", GUILD_ID, 999)
    result = await officer_formation(service_bundle["database"], caller, DISCORD_ID)
    assert result["eligible"] is (caller == 222)
