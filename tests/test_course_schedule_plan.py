from datetime import UTC, datetime

from scripts.schedule_active_course_week import WEEK, planned_timestamp


def test_agreed_week_has_one_complete_slot_per_active_course():
    assert len(WEEK) == 7
    assert len({item[1] for item in WEEK}) == 7
    assert all(item[2] != item[3] for item in WEEK)


def test_default_slots_use_local_sao_paulo_conversion():
    timestamp = planned_timestamp("2026-09-01", "19:00")
    assert datetime.fromtimestamp(timestamp / 1000, UTC).strftime("%Y-%m-%d %H:%M") == (
        "2026-09-01 22:00"
    )
