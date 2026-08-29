from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from choque import activity_analytics as analytics_module
from choque.errors import ValidationError

from .conftest import DISCORD_ID, GUILD_ID
from .test_activity import seed_closed_shift

HOUR = 3_600_000


def test_hour_boundaries_advance_through_half_hour_dst_fold():
    zone = "Australia/Lord_Howe"
    start = instant("2026-04-05T00:00", zone)
    end = instant("2026-04-06T00:00", zone)
    edges = analytics_module.boundaries(start, end, ZoneInfo(zone), "hour")
    assert edges[0] == start and edges[-1] == end
    assert len(edges) == 26
    assert all(a < b for a, b in zip(edges, edges[1:], strict=False))
    assert end - start == 24 * HOUR + HOUR // 2


def test_session_statistics_uses_segment_duration_and_six_bands():
    rows = [
        {"kind": "segment", "shift_id": 1, "start_at": 0, "end_at": HOUR},
        {"kind": "segment", "shift_id": 1, "start_at": 2 * HOUR, "end_at": 3 * HOUR},
        {"kind": "segment", "shift_id": 2, "start_at": 0, "end_at": 2 * HOUR},
        {"kind": "segment", "shift_id": 3, "start_at": 0, "end_at": 9 * HOUR},
    ]
    result = analytics_module.session_statistics(rows, 0, 10 * HOUR)
    assert result["count"] == 3
    assert result["average_ms"] == round(13 * HOUR / 3)
    assert result["median_ms"] == 2 * HOUR
    assert result["max_ms"] == 9 * HOUR
    assert [band["count"] for band in result["distribution"]] == [0, 0, 2, 0, 0, 1]


def test_dimension_statistics_groups_valid_segments_without_exposing_ids():
    result = analytics_module.dimension_statistics(
        [
            {"kind": "segment", "member_id": 1, "shift_id": 10, "start_at": 0, "end_at": HOUR},
            {"kind": "segment", "member_id": 2, "shift_id": 11, "start_at": 0, "end_at": 2 * HOUR},
        ],
        {1: ("Soldado", "ROCAM"), 2: ("Soldado", "Tático")},
        0,
        3 * HOUR,
    )
    assert result["rank"] == [{"label": "Soldado", "segment_ms": 3 * HOUR, "member_count": 2, "session_count": 2}]
    assert [item["label"] for item in result["position"]] == ["Tático", "ROCAM"]
    assert all("member_ids" not in item and "session_ids" not in item for item in result["rank"])


def test_temporal_heatmap_splits_segments_by_local_day_and_hour():
    zone = ZoneInfo("America/Sao_Paulo")
    start = instant("2026-08-01T00:00", "America/Sao_Paulo")
    end = instant("2026-08-03T00:00", "America/Sao_Paulo")
    result = analytics_module.temporal_heatmap(
        [
            {
                "kind": "segment",
                "member_id": 7,
                "shift_id": 42,
                "start_at": instant("2026-08-01T23:30", "America/Sao_Paulo"),
                "end_at": instant("2026-08-02T01:30", "America/Sao_Paulo"),
            }
        ],
        start,
        end,
        zone,
    )
    cells = {(cell["date"], cell["hour"]): cell for cell in result["cells"]}
    assert cells[("2026-08-01", 23)]["value_ms"] == 30 * 60 * 1000
    assert cells[("2026-08-02", 0)]["value_ms"] == HOUR
    assert cells[("2026-08-02", 1)]["value_ms"] == 30 * 60 * 1000
    assert cells[("2026-08-02", 0)]["member_count"] == 1
    assert result["truncated"] is False


def test_new_member_funnel_counts_thresholds_and_thirty_day_continuation():
    day = 86_400_000
    now = 40 * day
    members = [
        {"member_id": 1, "joined_at": 0},
        {"member_id": 2, "joined_at": 2 * day},
        {"member_id": 3, "joined_at": 20 * day},
    ]
    segments = [
        {"member_id": 1, "start_at": 1 * day, "end_at": 12 * HOUR + day},
        {"member_id": 1, "start_at": 31 * day, "end_at": 32 * day},
        {"member_id": 2, "start_at": 3 * day, "end_at": 3 * day + 5 * HOUR},
        {"member_id": 3, "start_at": 21 * day, "end_at": 21 * day + HOUR},
    ]
    result = analytics_module.summarize_new_members(members, segments, now)
    assert result == {
        "registered": 3,
        "started_service": 3,
        "reached_5h": 2,
        "reached_10h": 1,
        "eligible_after_30d": 2,
        "active_after_30d": 1,
    }


def test_retention_periods_compares_distinct_active_members_with_next_period():
    result = analytics_module.retention_periods(
        [0, 1, 2], [{1, 2, 3}, {2, 3, 4}, {4}]
    )
    assert result == [
        {"start_at": 0, "end_at": 1, "active_count": 3, "next_active_count": 3, "retained_count": 2, "retention_percent": 66.67},
        {"start_at": 1, "end_at": 2, "active_count": 3, "next_active_count": 1, "retained_count": 1, "retention_percent": 33.33},
    ]


def test_record_statistics_reports_hours_peaks_and_active_streak():
    zone = ZoneInfo("America/Sao_Paulo")
    result = analytics_module.record_statistics(
        [
            {"kind": "segment", "member_id": 1, "shift_id": 10, "start_at": 0, "end_at": HOUR},
            {"kind": "segment", "member_id": 2, "shift_id": 11, "start_at": 0, "end_at": 2 * HOUR},
            {"kind": "segment", "member_id": 3, "shift_id": 12, "start_at": 0, "end_at": HOUR},
        ],
        0,
        3 * HOUR,
        zone,
    )
    assert result["max_hours_day_ms"] == 4 * HOUR
    assert result["max_simultaneous_members"] == 3
    assert result["max_active_members_day"] == 3
    assert result["max_sessions_day"] == 3


def test_anomaly_statistics_is_informational_and_requires_comparison_base():
    session = {"distribution": [{"count": 0}] * 5 + [{"count": 4}]}
    previous_session = {"distribution": [{"count": 0}] * 5 + [{"count": 1}]}
    result = analytics_module.anomaly_statistics(
        {"total_ms": 60}, {"total_ms": 100}, session, previous_session
    )
    assert {item["code"] for item in result} == {"activity_below_expected", "long_sessions_increased"}
    assert all(item["informational"] for item in result)
    assert analytics_module.anomaly_statistics(
        {"total_ms": 0}, {"total_ms": 0}, session, previous_session
    ) == [{"code": "long_sessions_increased", "message": "Sessões acima de 8h aumentaram significativamente na comparação.", "informational": True}]


def instant(value, zone="America/Sao_Paulo"):
    return int(datetime.fromisoformat(value).replace(tzinfo=ZoneInfo(zone)).timestamp() * 1000)


@pytest.mark.asyncio
async def test_analytics_splits_midnight_and_keeps_adjustments_out_of_series(service_bundle):
    bundle = service_bundle
    bundle["clock"].value = instant("2026-08-03T12:00")
    shift = await seed_closed_shift(
        bundle, started_at=instant("2026-08-01T23:30"), duration_minutes=120
    )
    await bundle["database"].execute(
        "INSERT INTO shift_adjustments(guild_id,shift_id,delta_ms,reason,actor_id,created_at) VALUES(?,?,?,?,?,?)",
        (GUILD_ID, shift, HOUR, "test", DISCORD_ID, bundle["clock"].value),
    )
    result = await bundle["activity"].analytics(
        GUILD_ID, period="custom", start="2026-08-01", end="2026-08-02", granularity="day"
    )
    assert [p["segment_ms"] for p in result["periods"]] == [HOUR // 2, HOUR * 3 // 2]
    assert result["summary"] == {
        "segment_ms": 2 * HOUR,
        "adjustment_ms": HOUR,
        "total_ms": 3 * HOUR,
        "member_count": 1,
        "session_count": 1,
    }
    assert result["comparison"]["change_percent"] is None
    assert "discord_id" not in str(result) and "reason" not in str(result)


@pytest.mark.asyncio
async def test_analytics_comparison_distinct_members_pauses_and_invalid_shifts(service_bundle):
    b = service_bundle
    b["clock"].value = instant("2026-08-04T00:00")
    await seed_closed_shift(b, started_at=instant("2026-08-02T10:00"), duration_minutes=60)
    await seed_closed_shift(b, started_at=instant("2026-08-03T10:00"), duration_minutes=60)
    shift = await seed_closed_shift(b, started_at=instant("2026-08-03T12:00"), duration_minutes=60)
    # Extending the session envelope does not count the gap as service.
    await b["database"].execute(
        "UPDATE shifts SET ended_at=ended_at+? WHERE id=?", (3 * HOUR, shift)
    )
    invalid = await seed_closed_shift(
        b, started_at=instant("2026-08-03T18:00"), duration_minutes=90
    )
    await b["database"].execute(
        "UPDATE shifts SET validation_status='INVALIDATED' WHERE id=?", (invalid,)
    )
    result = await b["activity"].analytics(GUILD_ID, period="24h", granularity="hour")
    assert result["summary"]["segment_ms"] == 2 * HOUR
    assert result["summary"]["member_count"] == 1
    assert result["summary"]["session_count"] == 2
    assert result["comparison"]["previous"]["total_ms"] == HOUR
    assert result["comparison"]["change_percent"] == 100
    assert sum(p["segment_ms"] for p in result["periods"]) == 2 * HOUR


@pytest.mark.asyncio
async def test_analytics_empty_scope_limits_and_invalid_dates(service_bundle):
    b = service_bundle
    b["clock"].value = instant("2026-08-03T12:00")
    await seed_closed_shift(b, started_at=instant("2026-08-02T10:00"), duration_minutes=60)
    result = await b["activity"].analytics(GUILD_ID + 1)
    assert not result["has_records"]
    assert result["summary"]["total_ms"] == 0
    for args in (
        {"period": "invalid"},
        {"granularity": "invalid"},
        {"period": "365d", "granularity": "hour"},
        {"period": "custom", "start": "2026-02-30", "end": "2026-03-01"},
        {"period": "custom", "start": "2026-08-04", "end": "2026-08-05"},
        {"period": "custom", "start": "2026-08-02", "end": "2026-08-01"},
    ):
        with pytest.raises(ValidationError):
            await b["activity"].analytics(GUILD_ID, **args)


@pytest.mark.asyncio
async def test_analytics_dst_and_all_history(service_bundle):
    b = service_bundle
    await b["settings"].set(GUILD_ID, "timezone", "America/New_York", DISCORD_ID)
    b["clock"].value = instant("2026-03-10T00:00", "America/New_York")
    await seed_closed_shift(
        b, started_at=instant("2026-03-08T00:00", "America/New_York"), duration_minutes=23 * 60
    )
    result = await b["activity"].analytics(
        GUILD_ID, period="custom", start="2026-03-08", end="2026-03-08", granularity="hour"
    )
    assert len(result["periods"]) == 23
    assert result["summary"]["total_ms"] == 23 * HOUR
    all_time = await b["activity"].analytics(GUILD_ID, period="all", granularity="month")
    assert all_time["summary"]["total_ms"] == 23 * HOUR
    assert all_time["comparison"] is None


@pytest.mark.asyncio
async def test_analytics_large_negative_adjustment_clamps_per_member_not_per_bucket(service_bundle):
    b = service_bundle
    b["clock"].value = instant("2026-08-04T00:00")
    shift = await seed_closed_shift(b, started_at=instant("2026-08-02T23:00"), duration_minutes=120)
    await b["database"].execute(
        "INSERT INTO shift_adjustments(guild_id,shift_id,delta_ms,reason,actor_id,created_at) VALUES(?,?,?,?,?,?)",
        (GUILD_ID, shift, -3 * HOUR, "test", DISCORD_ID, b["clock"].value),
    )
    result = await b["activity"].analytics(GUILD_ID, period="7d")
    assert result["summary"]["total_ms"] == 0
    assert sum(p["segment_ms"] for p in result["periods"]) == 2 * HOUR


@pytest.mark.asyncio
async def test_analytics_refuses_truncation_and_counts_live_only_after_minimum(
    service_bundle, monkeypatch
):
    b = service_bundle
    b["clock"].value = instant("2026-08-04T00:00")
    shift = await seed_closed_shift(b, started_at=b["clock"].value - HOUR, duration_minutes=60)
    await b["database"].execute(
        "UPDATE shifts SET status='ACTIVE', ended_at=NULL, validation_status='PENDING', minimum_patrol_ms=? WHERE id=?",
        (2 * HOUR, shift),
    )
    await b["database"].execute(
        "UPDATE shift_segments SET ended_at=NULL, counts_toward_patrol_minimum=1 WHERE shift_id=?",
        (shift,),
    )
    result = await b["activity"].analytics(GUILD_ID)
    assert result["summary"]["total_ms"] == 0
    b["clock"].value += HOUR
    result = await b["activity"].analytics(GUILD_ID)
    assert result["summary"]["total_ms"] == 2 * HOUR
    monkeypatch.setattr(analytics_module, "MAX_RECORDS", 0)
    with pytest.raises(ValidationError, match="não foram truncados"):
        await b["activity"].analytics(GUILD_ID)
