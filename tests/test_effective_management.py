from __future__ import annotations

import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from choque.effective_management import (
    EffectiveManagementService,
    resolve_activity_period,
)
from choque.errors import ValidationError

from .conftest import CALL_A, DISCORD_ID, GUILD_ID

HOUR_MS = 3_600_000
DAY_MS = 86_400_000


def local_ms(value: str) -> int:
    return int(
        datetime.strptime(value, "%Y-%m-%d %H:%M")
        .replace(tzinfo=ZoneInfo("America/Sao_Paulo"))
        .timestamp()
        * 1000
    )


async def add_member(database, discord_id: int, name: str, character_id: str) -> int:
    now = local_ms("2026-09-12 12:00")
    member_id = await database.execute(
        """
        INSERT INTO members(
            guild_id, discord_id, discord_nick, mta_nick, character_id,
            status, joined_at, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, 'ACTIVE', ?, ?, ?)
        """,
        (GUILD_ID, discord_id, name, name, character_id, now, now, now),
    )
    return int(member_id)


async def add_valid_segment(
    database,
    member_id: int,
    started_at: int,
    ended_at: int | None,
) -> None:
    shift_id = await database.execute(
        """
        INSERT INTO shifts(
            guild_id, member_id, status, started_at, ended_at, closed_at,
            end_reason, created_by, created_at, validation_status
        ) VALUES (?, ?, ?, ?, ?, ?, 'TEST', ?, ?, 'VALID')
        """,
        (
            GUILD_ID,
            member_id,
            "ACTIVE" if ended_at is None else "CLOSED",
            started_at,
            ended_at,
            ended_at,
            DISCORD_ID,
            started_at,
        ),
    )
    await database.execute(
        """
        INSERT INTO shift_segments(
            guild_id, shift_id, voice_channel_id, started_at, ended_at,
            end_reason, counts_toward_patrol_minimum
        ) VALUES (?, ?, ?, ?, ?, 'TEST', 1)
        """,
        (GUILD_ID, int(shift_id), CALL_A, started_at, ended_at),
    )


@pytest.mark.parametrize(
    ("period", "expected_start", "expected_end"),
    [
        ("today", "2026-09-12 00:00", "2026-09-12 12:00"),
        ("yesterday", "2026-09-11 00:00", "2026-09-12 00:00"),
        ("week", "2026-09-07 00:00", "2026-09-12 12:00"),
        ("previous_week", "2026-08-31 00:00", "2026-09-07 00:00"),
        ("month", "2026-09-01 00:00", "2026-09-12 12:00"),
        ("previous_month", "2026-08-01 00:00", "2026-09-01 00:00"),
        ("year", "2026-01-01 00:00", "2026-09-12 12:00"),
        ("previous_year", "2025-01-01 00:00", "2026-01-01 00:00"),
    ],
)
def test_resolve_calendar_periods(period, expected_start, expected_end):
    now = local_ms("2026-09-12 12:00")
    window = resolve_activity_period(period, "America/Sao_Paulo", now)
    assert window.start_ms == local_ms(expected_start)
    assert window.end_ms == local_ms(expected_end)


def test_resolve_rolling_and_custom_periods_are_end_exclusive():
    now = local_ms("2026-09-12 12:00")
    rolling = resolve_activity_period("14d", "America/Sao_Paulo", now)
    assert rolling.start_ms == now - 14 * DAY_MS
    assert rolling.end_ms == now

    custom = resolve_activity_period(
        "custom",
        "America/Sao_Paulo",
        now,
        start_date="01/09/2026",
        end_date="12/09/2026",
    )
    assert custom.start_ms == local_ms("2026-09-01 00:00")
    assert custom.end_ms == local_ms("2026-09-13 00:00")

    three_months = resolve_activity_period("3m", "America/Sao_Paulo", now)
    assert three_months.start_ms == local_ms("2026-06-12 12:00")
    assert three_months.end_ms == now


@pytest.mark.parametrize(
    ("additional_members", "expected_members", "expected_pages"),
    [(0, 1, 1), (9, 10, 1), (10, 11, 2)],
)
@pytest.mark.asyncio
async def test_small_rosters_paginate_at_ten(
    service_bundle, additional_members, expected_members, expected_pages
):
    for index in range(additional_members):
        await add_member(
            service_bundle["database"],
            700_000 + index,
            f"Zero_{index:02d}",
            str(700 + index),
        )
    service = EffectiveManagementService(
        service_bundle["database"], service_bundle["settings"], clock=service_bundle["clock"]
    )

    result = await service.ranking(GUILD_ID, period="week", page_size=10)

    assert result["summary"]["member_count"] == expected_members
    assert result["page_count"] == expected_pages


@pytest.mark.asyncio
async def test_ranking_clips_cross_midnight_and_includes_zero_hour_member(service_bundle):
    database = service_bundle["database"]
    clock = service_bundle["clock"]
    clock.value = local_ms("2026-09-01 03:00")
    primary = await database.fetchone(
        "SELECT id FROM members WHERE guild_id=? AND discord_id=?",
        (GUILD_ID, DISCORD_ID),
    )
    await database.execute(
        "UPDATE members SET mta_nick='Wallace', character_id='191' WHERE id=?",
        (primary["id"],),
    )
    await add_valid_segment(
        database,
        int(primary["id"]),
        local_ms("2026-08-31 23:00"),
        local_ms("2026-09-01 02:00"),
    )
    await add_member(database, 999_001, "Sem_Horas", "192")
    service = EffectiveManagementService(
        database, service_bundle["settings"], clock=clock
    )

    result = await service.ranking(GUILD_ID, period="today")

    assert [row["mta_nick"] for row in result["entries"]] == ["Wallace", "Sem_Horas"]
    assert result["entries"][0]["total_ms"] == 2 * HOUR_MS
    assert result["entries"][1]["total_ms"] == 0
    assert result["summary"]["member_count"] == 2
    assert result["summary"]["active_member_count"] == 1


@pytest.mark.asyncio
async def test_custom_range_clips_session_across_year_boundary(service_bundle):
    database = service_bundle["database"]
    clock = service_bundle["clock"]
    clock.value = local_ms("2027-01-02 12:00")
    member = await database.fetchone(
        "SELECT id FROM members WHERE guild_id=? AND discord_id=?", (GUILD_ID, DISCORD_ID)
    )
    await add_valid_segment(
        database,
        int(member["id"]),
        local_ms("2026-12-31 23:00"),
        local_ms("2027-01-01 02:00"),
    )
    service = EffectiveManagementService(database, service_bundle["settings"], clock=clock)

    result = await service.ranking(
        GUILD_ID,
        period="custom",
        start_date="01/01/2027",
        end_date="01/01/2027",
    )

    assert result["entries"][0]["total_ms"] == 2 * HOUR_MS


@pytest.mark.asyncio
async def test_open_shift_uses_current_time_and_cache_invalidation(service_bundle):
    database = service_bundle["database"]
    clock = service_bundle["clock"]
    clock.value = local_ms("2026-09-12 12:00")
    member = await database.fetchone(
        "SELECT id FROM members WHERE guild_id=? AND discord_id=?",
        (GUILD_ID, DISCORD_ID),
    )
    await add_valid_segment(database, int(member["id"]), clock.value - HOUR_MS, None)
    service = EffectiveManagementService(
        database, service_bundle["settings"], clock=clock, cache_ttl_ms=HOUR_MS
    )

    first = await service.ranking(GUILD_ID, period="today")
    assert first["entries"][0]["total_ms"] == HOUR_MS
    clock.advance(30 * 60_000)
    cached = await service.ranking(GUILD_ID, period="today")
    assert cached["entries"][0]["total_ms"] == HOUR_MS
    service.invalidate(GUILD_ID)
    refreshed = await service.ranking(GUILD_ID, period="today")
    assert refreshed["entries"][0]["total_ms"] == HOUR_MS + 30 * 60_000


@pytest.mark.asyncio
async def test_position_exposes_the_same_summary_used_by_member_profile(service_bundle):
    service = EffectiveManagementService(
        service_bundle["database"], service_bundle["settings"], clock=service_bundle["clock"]
    )

    result = await service.position(GUILD_ID, DISCORD_ID, period="30d")

    assert result["summary"]["member_count"] == result["total_members"]
    assert "average_ms" in result["summary"]


@pytest.mark.asyncio
async def test_ranking_is_stable_paginated_and_scales_beyond_150(
    service_bundle, monkeypatch
):
    database = service_bundle["database"]
    clock = service_bundle["clock"]
    clock.value = local_ms("2026-09-12 12:00")
    for index in range(1, 151):
        await add_member(database, 800_000 + index, f"Membro_{index:03d}", str(1_000 + index))
    query_count = 0
    original_fetchall = database.fetchall

    async def tracked_fetchall(*args, **kwargs):
        nonlocal query_count
        query_count += 1
        return await original_fetchall(*args, **kwargs)

    monkeypatch.setattr(database, "fetchall", tracked_fetchall)
    service = EffectiveManagementService(database, service_bundle["settings"], clock=clock)

    result = await service.ranking(GUILD_ID, period="week", page=15, page_size=10)

    assert result["summary"]["member_count"] == 151
    assert result["page_count"] == 16
    assert result["page"] == 15
    assert [row["position"] for row in result["entries"]] == [151]
    assert result["entries"][0]["mta_nick"] == "Membro_150"
    assert query_count == 1


@pytest.mark.asyncio
async def test_all_zero_hour_ties_are_stable_by_name(service_bundle):
    database = service_bundle["database"]
    await database.execute(
        "UPDATE members SET mta_nick='Zulu' WHERE guild_id=? AND discord_id=?",
        (GUILD_ID, DISCORD_ID),
    )
    await add_member(database, 999_010, "Alpha", "310")
    await add_member(database, 999_011, "Bravo", "311")
    service = EffectiveManagementService(database, service_bundle["settings"], clock=service_bundle["clock"])

    first, second = await asyncio.gather(
        service.ranking(GUILD_ID, period="week"),
        service.ranking(GUILD_ID, period="week"),
    )

    assert [row["mta_nick"] for row in first["entries"]] == ["Alpha", "Bravo", "Zulu"]
    assert [row["discord_id"] for row in first["entries"]] == [
        row["discord_id"] for row in second["entries"]
    ]


@pytest.mark.asyncio
async def test_sort_and_search_use_deterministic_identity_fields(service_bundle):
    database = service_bundle["database"]
    clock = service_bundle["clock"]
    clock.value = local_ms("2026-09-12 12:00")
    await database.execute(
        "UPDATE members SET mta_nick='Alpha', character_id='100' WHERE discord_id=?",
        (DISCORD_ID,),
    )
    await add_member(database, 999_002, "Alphonso", "200")
    service = EffectiveManagementService(database, service_bundle["settings"], clock=clock)

    names = await service.ranking(GUILD_ID, period="week", sort="name_desc")
    assert [row["mta_nick"] for row in names["entries"]] == ["Alphonso", "Alpha"]
    assert [row["mta_nick"] for row in await service.search_members(GUILD_ID, "alph")] == [
        "Alpha",
        "Alphonso",
    ]
    assert [row["discord_id"] for row in await service.search_members(GUILD_ID, "999002")] == [
        999_002
    ]
    assert [row["character_id"] for row in await service.search_members(GUILD_ID, "200")] == [
        "200"
    ]


@pytest.mark.asyncio
async def test_adjustments_are_aggregated_once_without_segment_multiplication(service_bundle):
    database = service_bundle["database"]
    clock = service_bundle["clock"]
    clock.value = local_ms("2026-09-12 12:00")
    member = await database.fetchone(
        "SELECT id FROM members WHERE guild_id=? AND discord_id=?",
        (GUILD_ID, DISCORD_ID),
    )
    await add_valid_segment(
        database, int(member["id"]), clock.value - 2 * HOUR_MS, clock.value - HOUR_MS
    )
    shift = await database.fetchone("SELECT id FROM shifts WHERE member_id=?", (member["id"],))
    await database.execute(
        """
        INSERT INTO shift_adjustments(
            guild_id, shift_id, delta_ms, reason, actor_id, created_at
        ) VALUES (?, ?, ?, 'Correção autorizada', ?, ?)
        """,
        (GUILD_ID, shift["id"], 30 * 60_000, DISCORD_ID, clock.value),
    )
    service = EffectiveManagementService(database, service_bundle["settings"], clock=clock)

    result = await service.ranking(GUILD_ID, period="today")

    assert result["entries"][0]["total_ms"] == HOUR_MS + 30 * 60_000


@pytest.mark.asyncio
async def test_consistency_splits_sessions_by_local_day(service_bundle):
    database = service_bundle["database"]
    clock = service_bundle["clock"]
    clock.value = local_ms("2026-09-12 12:00")
    member = await database.fetchone(
        "SELECT id FROM members WHERE guild_id=? AND discord_id=?",
        (GUILD_ID, DISCORD_ID),
    )
    await add_valid_segment(
        database,
        int(member["id"]),
        local_ms("2026-09-10 23:00"),
        local_ms("2026-09-11 01:00"),
    )
    await add_valid_segment(
        database,
        int(member["id"]),
        local_ms("2026-09-12 10:00"),
        local_ms("2026-09-12 11:00"),
    )
    service = EffectiveManagementService(database, service_bundle["settings"], clock=clock)

    consistency = await service.member_consistency(GUILD_ID, DISCORD_ID)

    assert consistency["active_days"] == 3
    assert consistency["longest_streak"] == 3
    assert consistency["current_streak"] == 3
    assert consistency["segment_ms"] == 3 * HOUR_MS
    assert consistency["average_per_active_day_ms"] == HOUR_MS


@pytest.mark.asyncio
async def test_consistency_includes_audited_hour_adjustments_once(service_bundle):
    database = service_bundle["database"]
    clock = service_bundle["clock"]
    clock.value = local_ms("2026-09-12 12:00")
    member = await database.fetchone(
        "SELECT id FROM members WHERE guild_id=? AND discord_id=?", (GUILD_ID, DISCORD_ID)
    )
    await add_valid_segment(database, int(member["id"]), clock.value - HOUR_MS, clock.value)
    shift = await database.fetchone("SELECT id FROM shifts WHERE member_id=?", (member["id"],))
    await database.execute(
        """
        INSERT INTO shift_adjustments(guild_id, shift_id, delta_ms, reason, actor_id, created_at)
        VALUES (?, ?, ?, 'Teste', ?, ?)
        """,
        (GUILD_ID, shift["id"], 30 * 60_000, DISCORD_ID, clock.value),
    )
    service = EffectiveManagementService(database, service_bundle["settings"], clock=clock)

    result = await service.member_consistency(GUILD_ID, DISCORD_ID)

    assert result["segment_ms"] == HOUR_MS
    assert result["adjustment_ms"] == 30 * 60_000
    assert result["total_ms"] == HOUR_MS + 30 * 60_000


@pytest.mark.asyncio
async def test_attention_filters_zero_hours_and_inactivity(service_bundle):
    database = service_bundle["database"]
    clock = service_bundle["clock"]
    clock.value = local_ms("2026-09-12 12:00")
    await database.execute(
        "UPDATE members SET joined_at=?, last_activity_at=? WHERE discord_id=?",
        (clock.value - 20 * DAY_MS, clock.value - 10 * DAY_MS, DISCORD_ID),
    )
    active_member = await add_member(database, 999_003, "Ativo", "300")
    await add_valid_segment(database, active_member, clock.value - HOUR_MS, clock.value)
    service = EffectiveManagementService(database, service_bundle["settings"], clock=clock)

    inactive = await service.attention(GUILD_ID, inactivity_days=7)
    zero = await service.attention(GUILD_ID, zero_period="7d")

    assert [row["discord_id"] for row in inactive] == [DISCORD_ID]
    assert [row["discord_id"] for row in zero] == [DISCORD_ID]


@pytest.mark.asyncio
async def test_last_point_comes_from_shift_ledger_not_generic_member_update(service_bundle):
    database = service_bundle["database"]
    clock = service_bundle["clock"]
    clock.value = local_ms("2026-09-12 12:00")
    member = await database.fetchone(
        "SELECT id FROM members WHERE guild_id=? AND discord_id=?", (GUILD_ID, DISCORD_ID)
    )
    point_ended = clock.value - 2 * HOUR_MS
    await add_valid_segment(database, int(member["id"]), point_ended - HOUR_MS, point_ended)
    await database.execute(
        "UPDATE members SET last_activity_at=? WHERE id=?", (clock.value, member["id"])
    )
    service = EffectiveManagementService(database, service_bundle["settings"], clock=clock)

    result = await service.position(GUILD_ID, DISCORD_ID, period="all")

    assert result["member"]["last_shift_at"] == point_ended


@pytest.mark.asyncio
async def test_position_covers_first_last_and_unknown_member(service_bundle):
    await add_member(service_bundle["database"], 999_012, "Segundo", "312")
    service = EffectiveManagementService(
        service_bundle["database"], service_bundle["settings"], clock=service_bundle["clock"]
    )

    first = await service.position(GUILD_ID, DISCORD_ID)
    last = await service.position(GUILD_ID, 999_012)

    assert first["member"]["position"] == 1
    assert last["member"]["position"] == 2
    with pytest.raises(ValidationError, match="não participa"):
        await service.position(GUILD_ID, 123_456_789)


@pytest.mark.asyncio
async def test_command_overview_batches_progression_and_trend(service_bundle):
    database = service_bundle["database"]
    clock = service_bundle["clock"]
    clock.value = local_ms("2026-09-12 12:00")
    recruit = await database.execute(
        "INSERT INTO ranks(guild_id, name, level, created_at) VALUES (?, 'Recruta', 1, ?)",
        (GUILD_ID, clock.value),
    )
    soldier = await database.execute(
        "INSERT INTO ranks(guild_id, name, level, created_at) VALUES (?, 'Soldado', 2, ?)",
        (GUILD_ID, clock.value),
    )
    member = await database.fetchone(
        "SELECT id FROM members WHERE guild_id=? AND discord_id=?", (GUILD_ID, DISCORD_ID)
    )
    await database.execute("UPDATE members SET rank_id=? WHERE id=?", (recruit, member["id"]))
    await database.execute(
        """
        INSERT INTO career_progression_rules(
            guild_id, sequence_number, from_rank_id, to_rank_id, target_total_ms,
            minimum_tenure_ms, enabled, created_at, updated_at
        ) VALUES (?, 1, ?, ?, ?, 0, 1, ?, ?)
        """,
        (GUILD_ID, recruit, soldier, HOUR_MS, clock.value, clock.value),
    )
    await add_valid_segment(database, int(member["id"]), clock.value - HOUR_MS, clock.value)
    service = EffectiveManagementService(database, service_bundle["settings"], clock=clock)

    overview = await service.command_overview(GUILD_ID)

    assert overview["requirement_met"] == 1
    assert overview["increasing"] == 1
    assert overview["summary"]["member_count"] == 1
    filtered = await service.filter_command_members(
        GUILD_ID, rank="recr", progression="met", trend="increasing"
    )
    assert [row["discord_id"] for row in filtered] == [DISCORD_ID]


@pytest.mark.asyncio
async def test_administrative_summary_returns_all_supported_counters(service_bundle):
    service = EffectiveManagementService(
        service_bundle["database"], service_bundle["settings"], clock=service_bundle["clock"]
    )

    result = await service.administrative_summary(GUILD_ID, DISCORD_ID)

    assert result == {
        "active_warnings": 0,
        "recent_punishments": 0,
        "active_absences": 0,
        "active_blacklists": 0,
        "open_occurrences": 0,
        "observations": 0,
    }


@pytest.mark.asyncio
async def test_effective_management_indexes_are_present(service_bundle):
    database = service_bundle["database"]
    expected = {
        "ix_effective_members_status_rank_name",
        "ix_effective_shifts_guild_member_started",
        "ix_effective_segments_guild_started_shift",
    }
    found: set[str] = set()
    for table in ("members", "shifts", "shift_segments", "shift_adjustments"):
        found.update(
            str(row["name"])
            for row in await database.fetchall(f"PRAGMA index_list({table})")
        )
    assert expected <= found
