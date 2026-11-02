from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from choque.career import DEFAULT_PROGRESSION, HOUR_MS, CareerService
from choque.config import Branding
from choque.errors import ConflictError, NotFoundError, ValidationError
from choque.models import ShiftStatus
from choque.settings import SettingsService
from cogs.career_commands import CAREER_PROGRESSION_BATCH_SIZE, CareerCommands

from .conftest import DISCORD_ID, GUILD_ID


async def seed_rank(bundle, name: str, level: int, role_id: int) -> int:
    return await bundle["database"].execute(
        """
        INSERT INTO ranks(
            guild_id, name, prefix, level, discord_role_id, rbac_profile, created_at
        ) VALUES (?, ?, ?, ?, ?, 'MEMBRO', ?)
        """,
        (GUILD_ID, name, name[:3], level, role_id, bundle["clock"]()),
    )


def test_rank_movement_announcement_identifies_responsible_and_reason() -> None:
    cog = object.__new__(CareerCommands)
    cog.bot = SimpleNamespace(config=SimpleNamespace(branding=Branding()))

    embed = cog._notification_embed(
        "PROMOTION",
        {
            "discord_id": 456,
            "from_rank_name": "Tenente-Coronel",
            "to_rank_name": "Coronel",
            "actor_id": 999,
            "reason": (
                "Promoção determinada pelo Comando, em conformidade com a "
                "organização do efetivo."
            ),
        },
    )

    assert embed.title == "🎖️ PROMOÇÃO DE EFETIVO • CHOQUE BGR"
    fields = {field.name: field.value for field in embed.fields}
    assert fields["Militar promovido"] == "<@456>"
    assert fields["Responsável"] == "<@999>"
    assert fields["Motivo"].startswith("Promoção determinada pelo Comando")
    assert fields["Movimentação"] == "**Tenente-Coronel** → **Coronel**"


def test_promotion_notifications_have_canonical_channel_default() -> None:
    assert SettingsService.GUILD_DEFAULTS[
        (1146622062895579186, "career_promotion_channel_id")
    ] == 1541331442934751402
    assert SettingsService.DEFAULTS["career_promotion_channel_id"] is None


@pytest.mark.asyncio
async def test_progression_worker_rotates_bounded_batches_without_fetching_members() -> None:
    rows = [{"id": index, "discord_id": 10_000 + index} for index in range(1, 8)]

    async def fetchall(_query, params):
        _guild_id, cursor, limit = params
        return [row for row in rows if row["id"] > cursor][:limit]

    members = {
        row["discord_id"]: SimpleNamespace(
            id=row["discord_id"],
            bot=False,
            roles=[SimpleNamespace(id=20_000 + row["id"])],
        )
        for row in rows
    }
    process_member = AsyncMock(return_value={"status": "WAITING_HOURS"})
    cog = object.__new__(CareerCommands)
    cog._progression_cursor_by_guild = {}
    cog.bot = SimpleNamespace(
        services=SimpleNamespace(
            database=SimpleNamespace(fetchall=fetchall),
            career=SimpleNamespace(process_member=process_member),
        )
    )
    guild = SimpleNamespace(id=123, get_member=members.get)

    first = await cog._process_progression_batch(guild, source="RECOVERY")
    second = await cog._process_progression_batch(guild, source="AUTOMATIC_HOURS")
    third = await cog._process_progression_batch(guild, source="AUTOMATIC_HOURS")

    assert len(first) == CAREER_PROGRESSION_BATCH_SIZE
    assert len(second) == 2
    assert len(third) == CAREER_PROGRESSION_BATCH_SIZE
    assert process_member.await_count == 12
    assert process_member.await_args_list[0].kwargs["member_role_ids"] == {20_001}
    assert process_member.await_args_list[5].args[1] == 10_006


@pytest.mark.asyncio
async def test_course_role_added_in_linked_server_rechecks_promotion_immediately() -> None:
    source_member = SimpleNamespace(id=456, bot=False, roles=[SimpleNamespace(id=111)])
    source_guild = SimpleNamespace(id=123, get_member=lambda _id: source_member)
    course_guild = SimpleNamespace(id=222, get_member=lambda _id: None)
    before = SimpleNamespace(id=456, bot=False, guild=course_guild, roles=[])
    after = SimpleNamespace(
        id=456, bot=False, guild=course_guild, roles=[SimpleNamespace(id=555)]
    )
    process_member = AsyncMock(return_value={"status": "PROMOTED"})
    cog = object.__new__(CareerCommands)
    cog.bot = SimpleNamespace(
        check_mode=False,
        course_bridge=SimpleNamespace(pair=AsyncMock(return_value=(123, 222))),
        get_guild=lambda guild_id: {123: source_guild, 222: course_guild}.get(guild_id),
        services=SimpleNamespace(
            settings=SimpleNamespace(get=AsyncMock(return_value=True)),
            database=SimpleNamespace(
                fetchall=AsyncMock(return_value=[{"course_role_id": 555}])
            ),
            career=SimpleNamespace(process_member=process_member),
        ),
    )

    await cog.on_member_update(before, after)

    process_member.assert_awaited_once_with(
        123,
        456,
        source="AUTOMATIC_HOURS",
        member_role_ids={111, 555},
    )


@pytest.mark.asyncio
async def test_closed_shift_rechecks_member_with_linked_course_roles() -> None:
    source_member = SimpleNamespace(id=456, bot=False, roles=[SimpleNamespace(id=111)])
    course_member = SimpleNamespace(id=456, roles=[SimpleNamespace(id=555)])
    source_guild = SimpleNamespace(id=123, get_member=lambda _id: source_member)
    course_guild = SimpleNamespace(id=222, get_member=lambda _id: course_member)
    process_member = AsyncMock(return_value={"status": "PROMOTED"})
    cog = object.__new__(CareerCommands)
    cog.bot = SimpleNamespace(
        check_mode=False,
        course_bridge=SimpleNamespace(pair=AsyncMock(return_value=(123, 222))),
        get_guild=lambda guild_id: {123: source_guild, 222: course_guild}.get(guild_id),
        services=SimpleNamespace(
            settings=SimpleNamespace(get=AsyncMock(return_value=True)),
            career=SimpleNamespace(process_member=process_member),
        ),
    )

    await cog.on_shift_state_change(123, 456, ShiftStatus.ACTIVE)
    process_member.assert_not_awaited()
    await cog.on_shift_state_change(123, 456, ShiftStatus.CLOSED)

    process_member.assert_awaited_once_with(
        123,
        456,
        source="AUTOMATIC_HOURS",
        member_role_ids={111, 555},
    )


@pytest.mark.asyncio
async def test_startup_rechecks_existing_members_in_bounded_groups(monkeypatch) -> None:
    members = {index: SimpleNamespace(id=index) for index in range(1, 8)}
    cog = object.__new__(CareerCommands)
    cog.bot = SimpleNamespace(
        services=SimpleNamespace(
            settings=SimpleNamespace(get=AsyncMock(return_value=True)),
            database=SimpleNamespace(
                fetchall=AsyncMock(
                    return_value=[{"discord_id": index} for index in members]
                )
            ),
        )
    )
    cog._process_member_now = AsyncMock()
    sleep = AsyncMock()
    monkeypatch.setattr(asyncio, "sleep", sleep)

    await cog._catch_up_progression(
        SimpleNamespace(id=123, get_member=members.get)
    )

    assert cog._process_member_now.await_count == 7
    assert all(
        call.kwargs["source"] == "RECOVERY"
        for call in cog._process_member_now.await_args_list
    )
    sleep.assert_awaited_once_with(1)


async def seed_valid_hours(bundle, hours: int) -> None:
    database = bundle["database"]
    clock = bundle["clock"]
    member = await database.fetchone(
        "SELECT id FROM members WHERE guild_id=? AND discord_id=?",
        (GUILD_ID, DISCORD_ID),
    )
    started_at = clock() - hours * HOUR_MS
    await database.execute(
        """
        INSERT INTO shifts(
            guild_id, member_id, status, started_at, ended_at, closed_at,
            end_reason, created_by, created_at, gross_duration_ms,
            patrol_duration_ms, validation_status, automatic_validation_status,
            validation_source, validated_at
        ) VALUES (?, ?, 'CLOSED', ?, ?, ?, 'TEST', ?, ?, ?, ?, 'VALID',
                  'VALID', 'AUTO', ?)
        """,
        (
            GUILD_ID,
            member["id"],
            started_at,
            clock(),
            clock(),
            DISCORD_ID,
            started_at,
            hours * HOUR_MS,
            hours * HOUR_MS,
            clock(),
        ),
    )


async def seed_progression_course(
    bundle,
    role_id: int,
    *,
    qualified: bool = True,
    action: str = "GRANT",
    recorded_at: int | None = None,
) -> int:
    database = bundle["database"]
    now = bundle["clock"]() if recorded_at is None else recorded_at
    code = f"PROMOTION_{role_id}"
    await database.execute(
        """
        INSERT OR IGNORE INTO course_catalog(
            guild_id, internal_code, name, description, course_role_id,
            course_role_name, passing_score, cooldown_days, enrollment_status,
            source_channel_id, source_message_id, source_content_sha256,
            active, created_at, updated_at
        ) VALUES (?, ?, ?, 'Curso obrigatório de progressão', ?, ?, 70, 0,
                  'CLOSED', ?, ?, ?, 1, ?, ?)
        """,
        (
            GUILD_ID,
            code,
            f"Formação {role_id}",
            role_id,
            f"CURSO {role_id}",
            role_id,
            role_id,
            code,
            now,
            now,
        ),
    )
    course = await database.fetchone(
        "SELECT id FROM course_catalog WHERE guild_id=? AND course_role_id=?",
        (GUILD_ID, role_id),
    )
    if qualified:
        member = await database.fetchone(
            "SELECT id FROM members WHERE guild_id=? AND discord_id=?",
            (GUILD_ID, DISCORD_ID),
        )
        await database.execute(
            """
            INSERT INTO qualification_changes(
                guild_id, member_id, discord_id, course_id, action, source,
                actor_id, reason, correlation_id, recorded_at
            ) VALUES (?, ?, ?, ?, ?, 'SYSTEM', ?, 'Teste de progressão', ?, ?)
            """,
            (
                GUILD_ID,
                member["id"],
                DISCORD_ID,
                course["id"],
                action,
                999,
                f"test:{role_id}:{action}:{now}",
                now,
            ),
        )
    return int(course["id"])


async def seed_all_progression_courses(bundle) -> None:
    for definition in DEFAULT_PROGRESSION:
        await seed_progression_course(bundle, definition.required_course_role_id)


async def prepare_progression(bundle) -> CareerService:
    recruit = await seed_rank(bundle, "RECRUTA", 10, 91_001)
    await seed_rank(bundle, "SOLDADO", 20, 91_002)
    await seed_rank(bundle, "CABO", 30, 91_003)
    await seed_rank(bundle, "3º SARGENTO", 40, 91_004)
    await seed_rank(bundle, "2º SARGENTO", 50, 91_005)
    await seed_rank(bundle, "1º SARGENTO", 60, 91_006)
    await seed_rank(bundle, "SUBTENENTE", 70, 91_007)
    await seed_rank(bundle, "CADETE", 80, 91_008)
    await bundle["database"].execute(
        "UPDATE members SET rank_id=?, status='ACTIVE', updated_at=? WHERE guild_id=? AND discord_id=?",
        (recruit, bundle["clock"](), GUILD_ID, DISCORD_ID),
    )
    career = CareerService(
        bundle["database"],
        bundle["settings"],
        bundle["audit"],
        bundle["personnel"],
        bundle["shifts"],
        clock=bundle["clock"],
    )
    await career.ensure_default_progression(GUILD_ID, actor_id=DISCORD_ID)
    return career


@pytest.mark.asyncio
async def test_default_progression_doubles_every_hour_requirement(service_bundle) -> None:
    career = await prepare_progression(service_bundle)

    assert [
        (
            item.from_rank,
            item.to_rank,
            item.total_hours,
            item.tenure_hours,
            item.required_course_role_id,
        )
        for item in DEFAULT_PROGRESSION
    ] == [
        ("RECRUTA", "SOLDADO", 8, 0, 1543832446938652714),
        ("SOLDADO", "CABO", 16, 4, 1543832429473833011),
        ("CABO", "3º SARGENTO", 26, 6, 1543832442081640448),
        ("3º SARGENTO", "2º SARGENTO", 38, 8, 1543832439384834048),
        ("2º SARGENTO", "1º SARGENTO", 52, 10, 1543832436121804831),
        ("1º SARGENTO", "SUBTENENTE", 66, 10, 1543832432770420807),
        ("SUBTENENTE", "CADETE", 80, 12, 1543832444371869837),
    ]
    await service_bundle["database"].execute(
        """
        UPDATE career_progression_rules
        SET target_total_ms=CAST(target_total_ms / 2 AS INTEGER),
            minimum_tenure_ms=CAST(minimum_tenure_ms / 2 AS INTEGER)
        WHERE guild_id=?
        """,
        (GUILD_ID,),
    )
    await career.ensure_default_progression(GUILD_ID, actor_id=DISCORD_ID)
    rules = await career.progression_rules(GUILD_ID)
    assert [(row["target_total_ms"], row["minimum_tenure_ms"]) for row in rules] == [
        (item.total_hours * HOUR_MS, item.tenure_hours * HOUR_MS)
        for item in DEFAULT_PROGRESSION
    ]
    assert [row["required_course_role_id"] for row in rules] == [
        item.required_course_role_id for item in DEFAULT_PROGRESSION
    ]


async def test_progression_matches_stylized_sub_tenente_with_space(service_bundle) -> None:
    database = service_bundle["database"]
    career = service_bundle["career"]
    now = service_bundle["clock"]()
    ranks = (
        ("1º sᴀʀɢᴇɴᴛᴏ", "[1SGT]", 6),
        ("sᴜʙ ᴛᴇɴᴇɴᴛᴇ", "[ST]", 7),
        ("ᴄᴀᴅᴇᴛᴇ", "[CAD]", 8),
    )
    for name, prefix, level in ranks:
        await database.execute(
            """
            INSERT INTO ranks(guild_id, name, prefix, level, rbac_profile, active, created_at)
            VALUES (?, ?, ?, ?, 'MEMBRO', 1, ?)
            """,
            (GUILD_ID, name, prefix, level, now),
        )

    configured = await career.ensure_default_progression(GUILD_ID, actor_id=DISCORD_ID)
    rules = await career.progression_rules(GUILD_ID)

    assert configured == 2
    assert [(row["from_rank_name"], row["to_rank_name"]) for row in rules] == [
        ("1º sᴀʀɢᴇɴᴛᴏ", "sᴜʙ ᴛᴇɴᴇɴᴛᴇ"),
        ("sᴜʙ ᴛᴇɴᴇɴᴛᴇ", "ᴄᴀᴅᴇᴛᴇ"),
    ]


@pytest.mark.asyncio
async def test_automatic_progression_uses_existing_valid_hours_and_is_idempotent(
    service_bundle,
) -> None:
    career = await prepare_progression(service_bundle)
    await seed_progression_course(
        service_bundle, DEFAULT_PROGRESSION[0].required_course_role_id
    )
    await seed_valid_hours(service_bundle, 4)

    course_roles = {DEFAULT_PROGRESSION[0].required_course_role_id}
    waiting = await career.process_member(
        GUILD_ID, DISCORD_ID, member_role_ids=course_roles
    )
    await seed_valid_hours(service_bundle, 4)
    first = await career.process_member(
        GUILD_ID, DISCORD_ID, member_role_ids=course_roles
    )
    second = await career.process_member(GUILD_ID, DISCORD_ID)

    assert waiting["status"] == "WAITING_HOURS"
    assert waiting["valid_hours_ms"] == 4 * HOUR_MS
    assert waiting["target_total_ms"] == 8 * HOUR_MS
    assert first["status"] == "PROMOTED"
    assert first["from_rank_name"] == "RECRUTA"
    assert first["to_rank_name"] == "SOLDADO"
    assert second["status"] == "WAITING_HOURS"
    member = await service_bundle["database"].fetchone(
        """
        SELECT r.name AS rank_name FROM members m JOIN ranks r ON r.id=m.rank_id
        WHERE m.guild_id=? AND m.discord_id=?
        """,
        (GUILD_ID, DISCORD_ID),
    )
    assert member["rank_name"] == "SOLDADO"
    assert (
        await service_bundle["database"].fetchone(
            "SELECT COUNT(*) AS total FROM career_progression_events WHERE guild_id=?",
            (GUILD_ID,),
        )
    )["total"] == 1
    assert (
        await service_bundle["database"].fetchone(
            "SELECT COUNT(*) AS total FROM web_action_outbox WHERE action_type='RANK_SYNC'",
        )
    )["total"] == 1
    notification = await service_bundle["database"].fetchone(
        """
        SELECT notification_type, status, channel_setting_key
        FROM career_notifications WHERE subject_id=?
        """,
        (first["action_id"],),
    )
    assert tuple(notification) == (
        "PROMOTION",
        "PENDING",
        "career_promotion_channel_id",
    )


@pytest.mark.asyncio
async def test_recovery_skips_member_removed_between_snapshot_and_processing(
    service_bundle, monkeypatch
) -> None:
    career = await prepare_progression(service_bundle)

    async def missing_member(*args, **kwargs):
        raise NotFoundError("Membro ou patente atual não encontrados.")

    monkeypatch.setattr(career, "process_member", missing_member)

    assert await career.process_all(GUILD_ID, source="RECOVERY") == []


@pytest.mark.asyncio
async def test_manual_higher_rank_is_never_reduced_by_automatic_hours(
    service_bundle,
) -> None:
    career = await prepare_progression(service_bundle)
    await seed_valid_hours(service_bundle, 4)
    cabo = await service_bundle["database"].fetchone(
        "SELECT id FROM ranks WHERE guild_id=? AND name='CABO'",
        (GUILD_ID,),
    )
    await service_bundle["database"].execute(
        """
        UPDATE members SET rank_id=?, rank_sync_status='SYNCED', updated_at=?
        WHERE guild_id=? AND discord_id=?
        """,
        (cabo["id"], service_bundle["clock"](), GUILD_ID, DISCORD_ID),
    )

    result = await career.process_member(GUILD_ID, DISCORD_ID)

    assert result["status"] == "WAITING_HOURS"
    assert result["valid_hours_ms"] == 4 * HOUR_MS
    assert result["target_total_ms"] == 26 * HOUR_MS
    member = await service_bundle["database"].fetchone(
        """
        SELECT r.name AS rank_name FROM members m JOIN ranks r ON r.id=m.rank_id
        WHERE m.guild_id=? AND m.discord_id=?
        """,
        (GUILD_ID, DISCORD_ID),
    )
    assert member["rank_name"] == "CABO"
    assert (
        await service_bundle["database"].fetchone(
            "SELECT COUNT(*) AS total FROM personnel_actions"
        )
    )["total"] == 0


@pytest.mark.asyncio
async def test_progression_requires_tenure_and_stops_at_cadet(service_bundle) -> None:
    career = await prepare_progression(service_bundle)
    await seed_all_progression_courses(service_bundle)
    await seed_valid_hours(service_bundle, 80)

    assert (
        await career.process_member(
            GUILD_ID,
            DISCORD_ID,
            member_role_ids={DEFAULT_PROGRESSION[0].required_course_role_id},
        )
    )["to_rank_name"] == "SOLDADO"
    waiting = await career.process_member(GUILD_ID, DISCORD_ID)
    assert waiting["status"] == "WAITING_TENURE"
    service_bundle["clock"].advance(4 * HOUR_MS)
    assert (
        await career.process_member(
            GUILD_ID,
            DISCORD_ID,
            member_role_ids={DEFAULT_PROGRESSION[1].required_course_role_id},
        )
    )["to_rank_name"] == "CABO"

    for definition, minimum_hours, expected in (
        (DEFAULT_PROGRESSION[2], 6, "3º SARGENTO"),
        (DEFAULT_PROGRESSION[3], 8, "2º SARGENTO"),
        (DEFAULT_PROGRESSION[4], 10, "1º SARGENTO"),
        (DEFAULT_PROGRESSION[5], 10, "SUBTENENTE"),
        (DEFAULT_PROGRESSION[6], 12, "CADETE"),
    ):
        service_bundle["clock"].advance(minimum_hours * HOUR_MS)
        assert (
            await career.process_member(
                GUILD_ID,
                DISCORD_ID,
                member_role_ids={definition.required_course_role_id},
            )
        )["to_rank_name"] == expected

    stopped = await career.process_member(GUILD_ID, DISCORD_ID)
    assert stopped["status"] == "COMPLETE"
    assert stopped["rank_name"] == "CADETE"


@pytest.mark.asyncio
async def test_course_role_promotes_without_course_system_registration(service_bundle) -> None:
    career = await prepare_progression(service_bundle)
    await seed_valid_hours(service_bundle, 8)

    result = await career.process_member(
        GUILD_ID,
        DISCORD_ID,
        member_role_ids={DEFAULT_PROGRESSION[0].required_course_role_id},
    )

    assert result["status"] == "PROMOTED"
    assert result["required_course_role_id"] == DEFAULT_PROGRESSION[0].required_course_role_id
    assert result["course_verification_source"] == "DISCORD_ROLE"


@pytest.mark.asyncio
@pytest.mark.parametrize("linked", [True, False])
async def test_linked_server_course_role_is_accepted_only_for_validated_pair(
    service_bundle, linked: bool
) -> None:
    career = await prepare_progression(service_bundle)
    definition = DEFAULT_PROGRESSION[0]
    await seed_valid_hours(service_bundle, definition.total_hours)
    await seed_progression_course(
        service_bundle, definition.required_course_role_id, qualified=False
    )
    database = service_bundle["database"]
    mirror_role_id = 987_654
    await database.execute(
        "UPDATE course_catalog SET course_role_id=? WHERE guild_id=? AND course_role_id=?",
        (mirror_role_id, GUILD_ID, definition.required_course_role_id),
    )
    await database.execute(
        """INSERT INTO course_catalog(
            guild_id,internal_code,name,description,course_role_id,course_role_name,
            passing_score,cooldown_days,enrollment_status,source_channel_id,
            source_message_id,source_content_sha256,active,created_at,updated_at
        ) VALUES (?,?,?,'Curso obrigatório',?,'Cargo do curso',70,0,'CLOSED',?,?,?,1,?,?)""",
        (
            222,
            f"PROMOTION_{definition.required_course_role_id}",
            "Formação",
            definition.required_course_role_id,
            222,
            333,
            "test-course",
            service_bundle["clock"](),
            service_bundle["clock"](),
        ),
    )
    settings = service_bundle["settings"]
    await settings.set(GUILD_ID, "course_qualification_bridge_enabled", True, 999)
    await settings.set(GUILD_ID, "course_qualification_bridge_target_guild_id", 222, 999)
    await settings.set(222, "identity_source_guild_id", GUILD_ID if linked else 333, 999)

    result = await career.process_member(
        GUILD_ID, DISCORD_ID, member_role_ids={mirror_role_id}
    )

    assert result["status"] == ("PROMOTED" if linked else "WAITING_COURSE")


@pytest.mark.asyncio
async def test_course_ledger_without_discord_role_does_not_promote(service_bundle) -> None:
    career = await prepare_progression(service_bundle)
    definition = DEFAULT_PROGRESSION[0]
    await seed_progression_course(
        service_bundle, definition.required_course_role_id, qualified=True
    )
    await seed_valid_hours(service_bundle, definition.total_hours)

    result = await career.process_member(GUILD_ID, DISCORD_ID)

    assert result["status"] == "WAITING_COURSE"
    assert result["required_course_name"].startswith("Formação")


@pytest.mark.asyncio
async def test_course_without_hours_waits_for_hours(service_bundle) -> None:
    career = await prepare_progression(service_bundle)
    definition = DEFAULT_PROGRESSION[0]
    await seed_progression_course(service_bundle, definition.required_course_role_id)

    result = await career.process_member(
        GUILD_ID, DISCORD_ID, member_role_ids={definition.required_course_role_id}
    )

    assert result["status"] == "WAITING_HOURS"
    assert result["valid_hours_ms"] == 0


@pytest.mark.asyncio
async def test_neither_hours_nor_course_never_promotes(service_bundle) -> None:
    career = await prepare_progression(service_bundle)

    result = await career.process_member(GUILD_ID, DISCORD_ID)

    assert result["status"] == "WAITING_HOURS"
    assert not await service_bundle["database"].fetchone(
        "SELECT 1 FROM career_progression_events WHERE guild_id=?", (GUILD_ID,)
    )


@pytest.mark.asyncio
async def test_course_completed_after_hours_is_revalidated(service_bundle) -> None:
    career = await prepare_progression(service_bundle)
    definition = DEFAULT_PROGRESSION[0]
    await seed_progression_course(service_bundle, definition.required_course_role_id)
    await seed_valid_hours(service_bundle, definition.total_hours)
    assert (await career.process_member(GUILD_ID, DISCORD_ID))["status"] == "WAITING_COURSE"

    result = await career.process_member(
        GUILD_ID, DISCORD_ID, member_role_ids={definition.required_course_role_id}
    )

    assert result["status"] == "PROMOTED"
    assert result["to_rank_name"] == "SOLDADO"


@pytest.mark.asyncio
async def test_unrelated_course_never_satisfies_exact_transition(service_bundle) -> None:
    career = await prepare_progression(service_bundle)
    required = DEFAULT_PROGRESSION[0]
    await seed_progression_course(
        service_bundle, required.required_course_role_id, qualified=False
    )
    await seed_progression_course(
        service_bundle, DEFAULT_PROGRESSION[1].required_course_role_id
    )
    await seed_valid_hours(service_bundle, required.total_hours)

    result = await career.process_member(
        GUILD_ID,
        DISCORD_ID,
        member_role_ids={DEFAULT_PROGRESSION[1].required_course_role_id},
    )

    assert result["status"] == "WAITING_COURSE"
    assert result["required_course_role_id"] == required.required_course_role_id


@pytest.mark.asyncio
async def test_discord_course_role_is_authoritative_after_ledger_revocation(
    service_bundle,
) -> None:
    career = await prepare_progression(service_bundle)
    definition = DEFAULT_PROGRESSION[0]
    await seed_progression_course(service_bundle, definition.required_course_role_id)
    await seed_progression_course(
        service_bundle,
        definition.required_course_role_id,
        action="REVOKE",
        recorded_at=service_bundle["clock"]() + 1,
    )
    await seed_valid_hours(service_bundle, definition.total_hours)

    result = await career.process_member(
        GUILD_ID, DISCORD_ID, member_role_ids={definition.required_course_role_id}
    )

    assert result["status"] == "PROMOTED"


@pytest.mark.asyncio
async def test_course_revocation_after_promotion_never_demotes(service_bundle) -> None:
    career = await prepare_progression(service_bundle)
    definition = DEFAULT_PROGRESSION[0]
    await seed_progression_course(service_bundle, definition.required_course_role_id)
    await seed_valid_hours(service_bundle, definition.total_hours)
    assert (
        await career.process_member(
            GUILD_ID,
            DISCORD_ID,
            member_role_ids={definition.required_course_role_id},
        )
    )["status"] == "PROMOTED"

    await seed_progression_course(
        service_bundle,
        definition.required_course_role_id,
        action="REVOKE",
        recorded_at=service_bundle["clock"]() + 1,
    )
    await career.process_member(GUILD_ID, DISCORD_ID)
    profile = await service_bundle["personnel"].career_profile(GUILD_ID, DISCORD_ID)

    assert profile["rank_name"] == "SOLDADO"


@pytest.mark.asyncio
async def test_recovery_promotes_eligible_member_only_once(service_bundle) -> None:
    career = await prepare_progression(service_bundle)
    definition = DEFAULT_PROGRESSION[0]
    await seed_progression_course(service_bundle, definition.required_course_role_id)
    await seed_valid_hours(service_bundle, definition.total_hours)

    role_map = {DISCORD_ID: {definition.required_course_role_id}}
    first = await career.process_all(
        GUILD_ID,
        source="RECOVERY",
        member_role_ids_by_discord_id=role_map,
    )
    second = await career.process_all(
        GUILD_ID,
        source="RECOVERY",
        member_role_ids_by_discord_id=role_map,
    )

    assert len(first) == 1
    assert second == []
    total = await service_bundle["database"].fetchone(
        "SELECT COUNT(*) AS total FROM career_progression_events WHERE guild_id=?",
        (GUILD_ID,),
    )
    assert total["total"] == 1


@pytest.mark.asyncio
async def test_automatic_progression_never_has_manual_bypass(service_bundle) -> None:
    career = await prepare_progression(service_bundle)
    await seed_valid_hours(service_bundle, DEFAULT_PROGRESSION[0].total_hours)

    result = await career.process_member(GUILD_ID, DISCORD_ID)

    assert result["status"] == "WAITING_COURSE"
    assert not await service_bundle["database"].fetchone(
        "SELECT 1 FROM audit_logs WHERE action='PROMOTION_HIGH_COMMAND_BYPASS'"
    )


@pytest.mark.asyncio
async def test_promotion_event_persists_validated_course_and_cumulative_hours(
    service_bundle,
) -> None:
    career = await prepare_progression(service_bundle)
    definition = DEFAULT_PROGRESSION[0]
    await seed_progression_course(service_bundle, definition.required_course_role_id)
    await seed_valid_hours(service_bundle, 10)

    await career.process_member(
        GUILD_ID, DISCORD_ID, member_role_ids={definition.required_course_role_id}
    )
    event = await service_bundle["database"].fetchone(
        """
        SELECT valid_hours_ms, required_course_role_id, required_course_name
        FROM career_progression_events WHERE guild_id=? ORDER BY id DESC LIMIT 1
        """,
        (GUILD_ID,),
    )
    total_after = await service_bundle["database"].fetchone(
        """
        SELECT SUM(patrol_duration_ms) AS total_ms FROM shifts
        WHERE guild_id=? AND status='CLOSED' AND validation_status='VALID'
        """,
        (GUILD_ID,),
    )

    assert event["valid_hours_ms"] == 10 * HOUR_MS
    assert event["required_course_role_id"] == definition.required_course_role_id
    assert total_after["total_ms"] == 10 * HOUR_MS


@pytest.mark.asyncio
async def test_merit_is_audited_configured_and_only_available_from_cadet(
    service_bundle,
) -> None:
    career = await prepare_progression(service_bundle)

    with pytest.raises(ConflictError, match="Cadete"):
        await career.create_merit(
            GUILD_ID,
            DISCORD_ID,
            900,
            merit_type="POSITIVE",
            category="LIDERANÇA",
            weight=4,
            reason="Conduziu a equipe com clareza.",
        )

    cadet = await service_bundle["database"].fetchone(
        "SELECT id FROM ranks WHERE guild_id=? AND name='CADETE'", (GUILD_ID,)
    )
    await service_bundle["database"].execute(
        "UPDATE members SET rank_id=? WHERE guild_id=? AND discord_id=?",
        (cadet["id"], GUILD_ID, DISCORD_ID),
    )
    merit_id = await career.create_merit(
        GUILD_ID,
        DISCORD_ID,
        900,
        merit_type="POSITIVE",
        category="LIDERANÇA",
        weight=4,
        reason="Conduziu a equipe com clareza.",
        evidence_locator="https://example.test/evidencia",
    )
    assert merit_id > 0
    history = await career.merit_history(GUILD_ID, DISCORD_ID)
    assert history[0]["category"] == "LIDERANÇA"
    assert history[0]["weight"] == 4
    audit = await service_bundle["database"].fetchone(
        "SELECT action FROM audit_logs WHERE target_id=? ORDER BY id DESC LIMIT 1",
        (DISCORD_ID,),
    )
    assert audit["action"] == "MERIT_CREATED"
    notification = await service_bundle["database"].fetchone(
        """
        SELECT notification_type, status, target_discord_id
        FROM career_notifications WHERE subject_id=?
        """,
        (merit_id,),
    )
    assert tuple(notification) == ("MERIT", "PENDING", DISCORD_ID)

    with pytest.raises(ValidationError, match="categoria"):
        await career.create_merit(
            GUILD_ID,
            DISCORD_ID,
            900,
            merit_type="NEGATIVE",
            category="INVENTADA",
            weight=2,
            reason="Categoria fora da configuração.",
        )
