from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from zoneinfo import ZoneInfo

import discord
import pytest
import pytest_asyncio

from choque.config import Branding
from choque.course_reminders import (
    CHANNEL_SETTING,
    COURSE_DISCORD_INVITE_URL,
    MINUTE,
    CourseStartReminders,
)
from choque.course_system import CourseManagementService


@pytest_asyncio.fixture
async def reminder_setup(service_bundle):
    database = service_bundle["database"]
    clock = service_bundle["clock"]
    settings = service_bundle["settings"]
    courses = CourseManagementService(database, service_bundle["audit"], clock=clock)
    course = await courses.create_course(222, 456, internal_code="reminder", name="Curso de teste")
    cls = await courses.create_extra_class(
        222, 456, course_id=course["id"], scheduled_at=clock() + 60 * MINUTE, capacity=10
    )
    await settings.set(222, "identity_source_guild_id", 111, 456)
    await settings.set(222, "course_start_reminders_enabled", True, 456)
    await settings.set(111, "member_role_id", 777, 456)
    role = Mock(id=777)
    role.is_default.return_value = False
    main = SimpleNamespace(
        id=111,
        text_channels=[],
        get_role=lambda role_id: role if role_id == 777 else None,
        default_role=Mock(id=111),
        me=Mock(),
    )
    main.me.guild_permissions.manage_channels = True
    channel = Mock(spec=discord.TextChannel)
    channel.id = 888
    channel.name = "avisos-de-cursos"
    channel.guild = main
    sent = []
    bot_user = SimpleNamespace(id=999)

    async def send(**kwargs):
        embeds = kwargs.get("embeds") or [kwargs["embed"]]
        message = SimpleNamespace(id=1000 + len(sent), author=bot_user, embeds=embeds)
        sent.append((kwargs, message))
        return message

    async def history(**kwargs):
        for _, message in reversed(sent):
            yield message

    channel.send = AsyncMock(side_effect=send)
    channel.history = history
    main.text_channels = [channel]
    main.get_channel = lambda channel_id: channel if channel_id == 888 else None
    main.create_text_channel = AsyncMock(return_value=channel)
    source = SimpleNamespace(id=222, get_channel=lambda channel_id: None)
    bot = SimpleNamespace(
        user=bot_user, get_guild=lambda guild_id: main if guild_id == 111 else None
    )
    reminders = CourseStartReminders(database, settings, Branding(), clock=clock)
    return SimpleNamespace(
        db=database,
        settings=settings,
        clock=clock,
        courses=courses,
        course=course,
        cls=cls,
        role=role,
        channel=channel,
        main=main,
        source=source,
        bot=bot,
        reminders=reminders,
        sent=sent,
    )


async def test_reminders_route_to_main_and_mention_only_configured_member_role(reminder_setup):
    s = reminder_setup
    await s.reminders.dispatch(s.bot, s.source)
    assert len(s.sent) == 1
    payload = s.sent[0][0]
    assert payload["content"] == "<@&777>"
    mentions = payload["allowed_mentions"].to_dict()
    assert mentions["roles"] == [777]
    assert mentions["parse"] == []
    assert payload["allowed_mentions"].replied_user is False
    assert "Curso de teste" in payload["embed"].description
    assert f"<t:{int(s.cls['scheduled_at']) // 1000}:F>" in payload["embed"].description
    assert payload["embed"].fields[0].value == "Aguardando confirmação"
    assert any(field.value == COURSE_DISCORD_INVITE_URL for field in payload["embed"].fields)
    assert await s.settings.get(111, CHANNEL_SETTING) == 888
    assert await s.settings.get(222, CHANNEL_SETTING) is None
    row = await s.db.fetchone("SELECT * FROM course_start_reminders")
    assert (row["guild_id"], row["destination_guild_id"], row["status"]) == (222, 111, "SENT")


async def _assign_mention_staff(s):
    primary = await s.courses.upsert_instructor(
        222, 456, discord_id=501, display_name="Instrutor @everyone <@999999999999999999>"
    )
    auxiliary_ids = []
    for discord_id in (502, 503):
        profile = await s.courses.upsert_instructor(
            222, 456, discord_id=discord_id, display_name=f"Auxiliar {discord_id}"
        )
        auxiliary_ids.append(profile["id"])
        await s.db.execute(
            "INSERT INTO course_class_auxiliaries VALUES (?, ?, 456, ?)",
            (s.cls["id"], profile["id"], s.clock()),
        )
    await s.db.execute(
        "UPDATE course_classes SET primary_instructor_id=?, auxiliary_instructor_id=? WHERE id=?",
        (primary["id"], auxiliary_ids[0], s.cls["id"]),
    )


@pytest.mark.parametrize("daily", [False, True])
async def test_notifies_real_staff_ids_including_multiple_auxiliaries(reminder_setup, daily):
    s = reminder_setup
    await _assign_mention_staff(s)
    if daily:
        s.clock.value = _local_timestamp(2026, 9, 2, 0, 1)
        await _set_daily_class_count(s, 1)
        await s.settings.set(222, "course_daily_announcements_enabled", True, 456)
    await s.reminders.dispatch(s.bot, s.source)
    assert len(s.sent) == 1
    payload = s.sent[0][0]
    assert set(payload["allowed_mentions"].to_dict()["users"]) == {501, 502, 503}
    assert payload["allowed_mentions"].to_dict()["parse"] == []
    for discord_id in (501, 502, 503):
        assert payload["content"].count(f"<@{discord_id}>") == 1
        assert f"<@{discord_id}>" in str(payload["embed"].to_dict())
    assert "<@999999999999999999>" not in str(payload["embed"].to_dict())
    assert "@everyone" not in str(payload["embed"].to_dict())
    assert payload["allowed_mentions"].to_dict()["roles"] == [777]


async def test_daily_staff_mentions_survive_retry_snapshot_and_are_not_duplicated(reminder_setup):
    s = reminder_setup
    await _assign_mention_staff(s)
    s.clock.value = _local_timestamp(2026, 9, 2, 0, 1)
    await _set_daily_class_count(s, 1)
    await s.settings.set(222, "course_daily_announcements_enabled", True, 456)
    normal_send = s.channel.send.side_effect
    s.channel.send.side_effect = OSError("offline")
    await s.reminders.dispatch(s.bot, s.source)
    row = await s.db.fetchone("SELECT payload_json FROM course_daily_announcements")
    assert set(json.loads(row["payload_json"])["staff_pages"][0]) == {501, 502, 503}
    s.channel.send.side_effect = normal_send
    s.clock.advance(MINUTE)
    restarted = CourseStartReminders(s.db, s.settings, Branding(), clock=s.clock)
    await restarted.dispatch(s.bot, s.source)
    await restarted.dispatch(s.bot, s.source)
    assert len(s.sent) == 1
    assert set(s.sent[0][0]["allowed_mentions"].to_dict()["users"]) == {501, 502, 503}


async def test_legacy_daily_snapshot_without_staff_ids_can_still_be_delivered(reminder_setup):
    s = reminder_setup
    s.clock.value = _local_timestamp(2026, 9, 2, 0, 1)
    await _set_daily_class_count(s, 1)
    await s.settings.set(222, "course_daily_announcements_enabled", True, 456)
    normal_send = s.channel.send.side_effect
    s.channel.send.side_effect = OSError("offline")
    await s.reminders.dispatch(s.bot, s.source)
    row = await s.db.fetchone("SELECT payload_json FROM course_daily_announcements")
    snapshot = json.loads(row["payload_json"])
    snapshot.pop("staff_pages")
    await s.db.execute("UPDATE course_daily_announcements SET payload_json=?", (json.dumps(snapshot),))
    s.channel.send.side_effect = normal_send
    s.clock.advance(MINUTE)
    await s.reminders.dispatch(s.bot, s.source)
    assert len(s.sent) == 1
    assert s.sent[0][0]["allowed_mentions"].to_dict()["users"] == []


async def test_profile_from_another_guild_is_never_mentioned(reminder_setup):
    s = reminder_setup
    other = await s.courses.upsert_instructor(
        333, 456, discord_id=999999999999999999, display_name="Outra guild"
    )
    await s.db.execute(
        "UPDATE course_classes SET primary_instructor_id=?,auxiliary_instructor_id=? WHERE id=?",
        (other["id"], other["id"], s.cls["id"]),
    )
    await s.db.execute(
        "INSERT INTO course_class_auxiliaries VALUES (?, ?, 456, ?)",
        (s.cls["id"], other["id"], s.clock()),
    )
    await s.reminders.dispatch(s.bot, s.source)
    payload = s.sent[0][0]
    assert payload["allowed_mentions"].to_dict()["users"] == []
    assert payload["embed"].fields[0].value == "Aguardando confirmação"
    assert payload["embed"].fields[1].value == "Aguardando confirmação"


async def test_changed_team_is_retried_before_notifying_old_instructor(reminder_setup):
    s = reminder_setup
    await _assign_mention_staff(s)
    normal_class = s.reminders._class
    calls = 0

    async def changed(*args):
        nonlocal calls
        calls += 1
        if calls == 2:
            await s.db.execute("UPDATE course_classes SET primary_instructor_id=NULL WHERE id=?", (s.cls["id"],))
        return await normal_class(*args)

    s.reminders._class = changed
    await s.reminders.dispatch(s.bot, s.source)
    assert s.sent == []
    assert (await s.db.fetchone("SELECT last_error FROM course_start_reminders"))[0] == "staff_changed"
    s.clock.advance(MINUTE)
    await s.reminders.dispatch(s.bot, s.source)
    assert len(s.sent) == 1
    assert "<@501>" not in s.sent[0][0]["content"]
    assert set(s.sent[0][0]["allowed_mentions"].to_dict()["users"]) == {502, 503}


async def test_three_windows_once_each_across_restart_and_class_version_change(reminder_setup):
    s = reminder_setup
    await s.reminders.dispatch(s.bot, s.source)
    await s.db.execute("UPDATE course_classes SET version=version+1 WHERE id=?", (s.cls["id"],))
    restarted = CourseStartReminders(s.db, s.settings, Branding(), clock=s.clock)
    await restarted.dispatch(s.bot, s.source)
    assert len(s.sent) == 1
    s.clock.advance(30 * MINUTE)
    await restarted.dispatch(s.bot, s.source)
    await restarted.dispatch(s.bot, s.source)
    assert len(s.sent) == 2
    s.clock.advance(25 * MINUTE)
    await restarted.dispatch(s.bot, s.source)
    assert len(s.sent) == 3
    s.clock.advance(5 * MINUTE)
    await restarted.dispatch(s.bot, s.source)
    assert len(s.sent) == 3
    rows = await s.db.fetchall(
        "SELECT offset_minutes,status FROM course_start_reminders ORDER BY id"
    )
    assert [(r["offset_minutes"], r["status"]) for r in rows] == [
        (60, "SENT"),
        (30, "SENT"),
        (5, "SENT"),
    ]


async def test_restart_with_five_minutes_left_never_sends_three_catchup_pings(reminder_setup):
    s = reminder_setup
    s.clock.advance(55 * MINUTE)
    await s.reminders.dispatch(s.bot, s.source)
    assert len(s.sent) == 1
    row = await s.db.fetchone("SELECT offset_minutes FROM course_start_reminders")
    assert row["offset_minutes"] == 5


@pytest.mark.parametrize("status", ["CANCELLED", "COMPLETED", "IN_PROGRESS"])
async def test_cancelled_completed_or_started_class_never_announced(reminder_setup, status):
    s = reminder_setup
    await s.db.execute("UPDATE course_classes SET status=? WHERE id=?", (status, s.cls["id"]))
    await s.reminders.dispatch(s.bot, s.source)
    assert s.sent == []


async def test_past_class_and_inactive_course_never_announced(reminder_setup):
    s = reminder_setup
    s.clock.advance(60 * MINUTE)
    await s.reminders.dispatch(s.bot, s.source)
    assert s.sent == []
    s.clock.advance(-60 * MINUTE)
    await s.db.execute("UPDATE course_catalog SET active=0 WHERE id=?", (s.course["id"],))
    await s.reminders.dispatch(s.bot, s.source)
    assert s.sent == []


async def test_reschedule_drops_old_queued_notice_and_creates_new_date_identity(reminder_setup):
    s = reminder_setup
    row = await s.reminders._claim(222, 111, s.cls, 60)
    new_start = int(s.cls["scheduled_at"]) + 60 * MINUTE
    await s.db.execute(
        "UPDATE course_classes SET scheduled_at=? WHERE id=?", (new_start, s.cls["id"])
    )
    await s.reminders.dispatch(s.bot, s.source)
    old = await s.db.fetchone("SELECT status FROM course_start_reminders WHERE id=?", (row["id"],))
    assert old["status"] == "SKIPPED"
    assert s.sent == []
    s.clock.advance(60 * MINUTE)
    await s.reminders.dispatch(s.bot, s.source)
    assert len(s.sent) == 1
    assert f"<t:{new_start // 1000}:F>" in s.sent[0][0]["embed"].description


async def test_failure_retries_with_delay_and_no_duplicate(reminder_setup):
    s = reminder_setup
    normal_send = s.channel.send.side_effect
    s.channel.send.side_effect = OSError("offline")
    await s.reminders.dispatch(s.bot, s.source)
    row = await s.db.fetchone("SELECT status,attempts FROM course_start_reminders")
    assert (row["status"], row["attempts"]) == ("PENDING", 1)
    await s.reminders.dispatch(s.bot, s.source)
    assert s.channel.send.await_count == 1
    s.channel.send.side_effect = normal_send
    s.clock.advance(MINUTE)
    await s.reminders.dispatch(s.bot, s.source)
    await s.reminders.dispatch(s.bot, s.source)
    assert len(s.sent) == 1
    row = await s.db.fetchone("SELECT status,attempts FROM course_start_reminders")
    assert (row["status"], row["attempts"]) == ("SENT", 2)


async def test_failed_obsolete_window_is_skipped_instead_of_late_send(reminder_setup):
    s = reminder_setup
    normal_send = s.channel.send.side_effect
    s.channel.send.side_effect = OSError("offline")
    await s.reminders.dispatch(s.bot, s.source)
    s.clock.advance(55 * MINUTE)
    s.channel.send.side_effect = normal_send
    await s.reminders.dispatch(s.bot, s.source)
    assert len(s.sent) == 1
    rows = await s.db.fetchall(
        "SELECT offset_minutes,status FROM course_start_reminders ORDER BY id"
    )
    assert [(r["offset_minutes"], r["status"]) for r in rows] == [(60, "SKIPPED"), (5, "SENT")]


async def test_concurrent_instances_claim_once(reminder_setup):
    s = reminder_setup
    other = CourseStartReminders(s.db, s.settings, Branding(), clock=s.clock)
    await asyncio.gather(s.reminders.dispatch(s.bot, s.source), other.dispatch(s.bot, s.source))
    assert len(s.sent) == 1


async def test_lease_expiry_recovers_message_after_send_before_commit(reminder_setup):
    s = reminder_setup
    await s.reminders.dispatch(s.bot, s.source)
    await s.db.execute(
        "UPDATE course_start_reminders SET status='PROCESSING',message_id=NULL,lease_until=?,lease_token='old'",
        (s.clock() + 2 * MINUTE,),
    )
    other = CourseStartReminders(s.db, s.settings, Branding(), clock=s.clock)
    await other.dispatch(s.bot, s.source)
    assert len(s.sent) == 1
    s.clock.advance(2 * MINUTE)
    await other.dispatch(s.bot, s.source)
    assert len(s.sent) == 1
    row = await s.db.fetchone("SELECT status,message_id FROM course_start_reminders")
    assert row["status"] == "SENT"
    assert row["message_id"] == s.sent[0][1].id


async def test_cancellation_between_claim_and_send_is_rechecked(reminder_setup):
    s = reminder_setup
    original = s.reminders._claim

    async def cancel_after_claim(*args):
        row = await original(*args)
        await s.db.execute(
            "UPDATE course_classes SET status='CANCELLED' WHERE id=?", (s.cls["id"],)
        )
        return row

    s.reminders._claim = cancel_after_claim
    await s.reminders.dispatch(s.bot, s.source)
    assert s.sent == []
    row = await s.db.fetchone("SELECT status FROM course_start_reminders")
    assert row["status"] == "SKIPPED"


async def test_channel_creation_is_reused_and_private_to_member_role(reminder_setup):
    s = reminder_setup
    s.main.text_channels = []
    s.main.get_channel = lambda channel_id: None
    await s.reminders.dispatch(s.bot, s.source)
    await s.reminders.dispatch(s.bot, s.source)
    s.main.create_text_channel.assert_awaited_once()
    args = s.main.create_text_channel.call_args
    assert args.args == ("avisos-de-cursos",)
    permissions = args.kwargs["overwrites"]
    assert permissions[s.main.default_role].view_channel is False
    assert permissions[s.role].view_channel is True
    assert permissions[s.role].send_messages is False
    assert permissions[s.main.me].send_messages is True
    assert await s.settings.get(111, CHANNEL_SETTING) == 888


async def test_channel_failure_and_missing_role_do_not_consume_reminder(reminder_setup):
    s = reminder_setup
    s.main.text_channels = []
    s.main.get_channel = lambda channel_id: None
    s.main.create_text_channel.side_effect = OSError("offline")
    await s.reminders.dispatch(s.bot, s.source)
    assert s.sent == []
    assert await s.db.fetchone("SELECT * FROM course_start_reminders") is None
    s.main.get_role = lambda role_id: None
    await s.reminders.dispatch(s.bot, s.source)
    assert s.main.create_text_channel.await_count == 1


async def test_disabled_feature_has_no_channel_or_delivery_side_effect(reminder_setup):
    s = reminder_setup
    await s.settings.set(222, "course_start_reminders_enabled", False, 456)
    await s.reminders.dispatch(s.bot, s.source)
    assert s.sent == []
    assert await s.settings.get(111, CHANNEL_SETTING) is None


async def test_schedule_link_uses_configured_source_channel_only(reminder_setup):
    s = reminder_setup
    s.source.get_channel = lambda channel_id: SimpleNamespace(id=444) if channel_id == 444 else None
    await s.settings.set(222, "course_schedule_channel_id", 444, 456)
    await s.reminders.dispatch(s.bot, s.source)
    assert s.sent[0][0]["embed"].fields[-1].value == "https://discord.com/channels/222/444"


async def test_delivery_retry_stops_after_five_attempts(reminder_setup):
    s = reminder_setup
    s.channel.send.side_effect = OSError("offline")
    for _ in range(7):
        await s.reminders.dispatch(s.bot, s.source)
        s.clock.advance(MINUTE)
    assert s.channel.send.await_count == 5
    row = await s.db.fetchone("SELECT status,attempts FROM course_start_reminders")
    assert (row["status"], row["attempts"]) == ("FAILED", 5)


async def test_deleted_channel_can_be_replaced_without_losing_current_notice(reminder_setup):
    s = reminder_setup
    normal_send = s.channel.send.side_effect
    s.channel.send.side_effect = discord.NotFound(
        SimpleNamespace(status=404, reason="Not Found"), "Unknown Channel"
    )
    await s.reminders.dispatch(s.bot, s.source)
    replacement = Mock(spec=discord.TextChannel)
    replacement.id = 889
    replacement.guild = s.main
    replacement.send = AsyncMock(side_effect=normal_send)
    s.main.create_text_channel.return_value = replacement
    s.clock.advance(MINUTE)
    await s.reminders.dispatch(s.bot, s.source)
    assert len(s.sent) == 1
    s.main.create_text_channel.assert_awaited_once()
    assert await s.settings.get(111, CHANNEL_SETTING) == 889
    row = await s.db.fetchone("SELECT status,channel_id FROM course_start_reminders")
    assert (row["status"], row["channel_id"]) == ("SENT", 889)


async def test_ambiguous_interrupted_delivery_does_not_duplicate_pings(reminder_setup):
    s = reminder_setup
    row = await s.reminders._claim(222, 111, s.cls, 60)
    await s.db.execute("UPDATE course_start_reminders SET channel_id=888 WHERE id=?", (row["id"],))

    async def long_history(**kwargs):
        for message_id in range(100):
            yield SimpleNamespace(
                id=message_id,
                author=s.bot.user,
                embeds=[],
                created_at=datetime.fromtimestamp(s.clock() / 1000, UTC),
            )

    s.channel.history = long_history
    s.clock.advance(2 * MINUTE)
    await s.reminders.dispatch(s.bot, s.source)
    assert s.sent == []
    row = await s.db.fetchone("SELECT status,last_error FROM course_start_reminders")
    assert (row["status"], row["last_error"]) == ("FAILED", "delivery_recovery_history_bound")


async def test_missing_schedule_is_not_eligible(reminder_setup):
    s = reminder_setup
    assert not s.reminders._eligible(
        {"scheduled_at": None, "course_active": 1, "status": "SCHEDULED"}, s.clock(), 60
    )


def _local_timestamp(year: int, month: int, day: int, hour: int, minute: int) -> int:
    value = datetime(year, month, day, hour, minute, tzinfo=ZoneInfo("America/Sao_Paulo"))
    return int(value.timestamp() * 1000)


async def _set_daily_class_count(s, count: int) -> None:
    first_start = _local_timestamp(2026, 9, 2, 6, 0)
    await s.db.execute(
        "UPDATE course_classes SET scheduled_at=?,status='SCHEDULED' WHERE id=?",
        (first_start, s.cls["id"]),
    )
    now = s.clock()
    rows = [
        (
            222,
            s.course["id"],
            first_start + index * 5 * MINUTE,
            60,
            10,
            "SCHEDULED",
            1,
            456,
            now,
            now,
        )
        for index in range(1, count)
    ]
    if rows:
        async with s.db.transaction() as db:
            await db.executemany(
                """INSERT INTO course_classes
                   (guild_id,course_id,scheduled_at,duration_minute,capacity,status,extra,
                    created_by,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                rows,
            )


async def test_daily_order_waits_until_0001_and_lists_full_operational_team(reminder_setup):
    s = reminder_setup
    s.clock.value = _local_timestamp(2026, 9, 2, 0, 0)
    scheduled_at = _local_timestamp(2026, 9, 2, 19, 0)
    primary = await s.courses.upsert_instructor(
        222, 456, discord_id=501, display_name="Capitão Dantas"
    )
    auxiliary = await s.courses.upsert_instructor(
        222, 456, discord_id=502, display_name="Sargento Garcia"
    )
    await s.db.execute(
        """UPDATE course_classes
           SET scheduled_at=?,primary_instructor_id=?,auxiliary_instructor_id=?,voice_channel_id=555,
               status='SCHEDULED' WHERE id=?""",
        (scheduled_at, primary["id"], auxiliary["id"], s.cls["id"]),
    )
    second_course = await s.courses.create_course(
        222, 456, internal_code="segunda_missao", name="Operações Urbanas"
    )
    second_class = await s.courses.create_extra_class(
        222,
        456,
        course_id=second_course["id"],
        scheduled_at=_local_timestamp(2026, 9, 2, 20, 0),
        capacity=10,
    )
    await s.db.execute(
        """UPDATE course_classes SET primary_instructor_id=?,auxiliary_instructor_id=?,
                  status='SCHEDULED' WHERE id=?""",
        (primary["id"], auxiliary["id"], second_class["id"]),
    )
    s.source.get_channel = lambda channel_id: SimpleNamespace(id=555) if channel_id == 555 else None
    await s.settings.set(222, "course_daily_announcements_enabled", True, 456)

    await s.reminders.dispatch(s.bot, s.source)
    assert s.sent == []
    s.clock.advance(MINUTE)
    await s.reminders.dispatch(s.bot, s.source)

    assert len(s.sent) == 1
    payload = s.sent[0][0]
    assert payload["content"].endswith("<@&777>")
    assert payload["allowed_mentions"].to_dict()["roles"] == [777]
    assert payload["allowed_mentions"].to_dict()["users"] == [501, 502]
    assert payload["content"].count("<@501>") == 1
    assert payload["content"].count("<@502>") == 1
    embed = payload["embed"]
    assert embed.title == "🪖 CHOQUE • ORDEM DE INSTRUÇÃO DO DIA"
    fields = "\n".join(f"{field.name}\n{field.value}" for field in embed.fields)
    assert "Curso de teste" in fields
    assert "Operações Urbanas" in fields
    assert "Capitão Dantas" in fields
    assert "Sargento Garcia" in fields
    assert "<@501>" in fields
    assert "<@502>" in fields
    assert f"<t:{scheduled_at // 1000}:F>" in fields
    assert "https://discord.com/channels/222/555" in fields
    assert COURSE_DISCORD_INVITE_URL in fields
    row = await s.db.fetchone("SELECT * FROM course_daily_announcements")
    assert (row["local_date"], row["timezone"], row["status"]) == (
        "2026-09-02",
        "America/Sao_Paulo",
        "SENT",
    )


async def test_daily_order_is_once_per_local_day_across_restart_and_catches_up(reminder_setup):
    s = reminder_setup
    s.clock.value = _local_timestamp(2026, 9, 2, 8, 45)
    await s.db.execute(
        "UPDATE course_classes SET scheduled_at=? WHERE id=?",
        (_local_timestamp(2026, 9, 2, 19, 0), s.cls["id"]),
    )
    await s.settings.set(222, "course_daily_announcements_enabled", True, 456)

    await s.reminders.dispatch(s.bot, s.source)
    restarted = CourseStartReminders(s.db, s.settings, Branding(), clock=s.clock)
    await restarted.dispatch(s.bot, s.source)
    assert len(s.sent) == 1

    s.clock.advance(24 * 60 * MINUTE)
    await restarted.dispatch(s.bot, s.source)
    assert len(s.sent) == 2
    rows = await s.db.fetchall(
        "SELECT local_date,status FROM course_daily_announcements ORDER BY local_date"
    )
    assert [(row["local_date"], row["status"]) for row in rows] == [
        ("2026-09-02", "SENT"),
        ("2026-09-03", "SENT"),
    ]


async def test_daily_order_excludes_cancelled_and_other_days_but_still_sends(reminder_setup):
    s = reminder_setup
    s.clock.value = _local_timestamp(2026, 9, 2, 0, 1)
    await s.db.execute(
        "UPDATE course_classes SET scheduled_at=?,status='CANCELLED' WHERE id=?",
        (_local_timestamp(2026, 9, 2, 19, 0), s.cls["id"]),
    )
    tomorrow = await s.courses.create_extra_class(
        222,
        456,
        course_id=s.course["id"],
        scheduled_at=_local_timestamp(2026, 9, 3, 19, 0),
        capacity=10,
    )
    assert tomorrow["id"] != s.cls["id"]
    await s.settings.set(222, "course_daily_announcements_enabled", True, 456)

    await s.reminders.dispatch(s.bot, s.source)
    assert len(s.sent) == 1
    payload = s.sent[0][0]
    assert "ORDEM DO DIA • 1/1" in payload["content"]
    assert payload["allowed_mentions"].to_dict()["roles"] == []
    assert "Nenhum curso está programado para hoje" in payload["embed"].description
    assert payload["embed"].fields[-1].value == COURSE_DISCORD_INVITE_URL


async def test_daily_order_retries_without_duplicate_after_restart(reminder_setup):
    s = reminder_setup
    s.clock.value = _local_timestamp(2026, 9, 2, 0, 1)
    await s.db.execute(
        "UPDATE course_classes SET scheduled_at=? WHERE id=?",
        (_local_timestamp(2026, 9, 2, 19, 0), s.cls["id"]),
    )
    await s.settings.set(222, "course_daily_announcements_enabled", True, 456)
    normal_send = s.channel.send.side_effect
    s.channel.send.side_effect = OSError("offline")

    await s.reminders.dispatch(s.bot, s.source)
    row = await s.db.fetchone("SELECT status,attempts FROM course_daily_announcements")
    assert (row["status"], row["attempts"]) == ("PENDING", 1)
    s.channel.send.side_effect = normal_send
    s.clock.advance(MINUTE)
    restarted = CourseStartReminders(s.db, s.settings, Branding(), clock=s.clock)
    await restarted.dispatch(s.bot, s.source)
    await restarted.dispatch(s.bot, s.source)

    assert len(s.sent) == 1
    row = await s.db.fetchone("SELECT status,attempts FROM course_daily_announcements")
    assert (row["status"], row["attempts"]) == ("SENT", 2)


async def test_daily_order_can_run_without_prestart_reminders_enabled(reminder_setup):
    s = reminder_setup
    s.clock.value = _local_timestamp(2026, 9, 2, 0, 1)
    await s.db.execute(
        "UPDATE course_classes SET scheduled_at=? WHERE id=?",
        (_local_timestamp(2026, 9, 2, 19, 0), s.cls["id"]),
    )
    await s.settings.set(222, "course_start_reminders_enabled", False, 456)
    await s.settings.set(222, "course_daily_announcements_enabled", True, 456)

    await s.reminders.dispatch(s.bot, s.source)

    assert len(s.sent) == 1
    assert "embed" in s.sent[0][0]
    assert await s.db.fetchone("SELECT * FROM course_start_reminders") is None


async def test_daily_fault_does_not_block_current_prestart_reminder(reminder_setup):
    s = reminder_setup
    await s.settings.set(222, "course_daily_announcements_enabled", True, 456)
    s.reminders._claim_daily = AsyncMock(side_effect=RuntimeError("daily unavailable"))

    await s.reminders.dispatch(s.bot, s.source)

    assert len(s.sent) == 1
    assert "embed" in s.sent[0][0]
    row = await s.db.fetchone("SELECT status FROM course_start_reminders")
    assert row["status"] == "SENT"


async def test_daily_order_pages_all_courses_within_discord_limits(reminder_setup):
    s = reminder_setup
    s.clock.value = _local_timestamp(2026, 9, 2, 0, 1)
    await _set_daily_class_count(s, 51)
    await s.db.execute(
        "UPDATE course_catalog SET name=? WHERE id=?",
        ("Curso operacional " + "X" * 400, s.course["id"]),
    )
    await s.settings.set(222, "course_daily_announcements_enabled", True, 456)

    await s.reminders.dispatch(s.bot, s.source)

    assert len(s.sent) == 11
    assert sum("<@&777>" in payload["content"] for payload, _ in s.sent) == 1
    assert all(len(payload["embed"]) <= 6000 for payload, _ in s.sent)
    assert all(
        payload["embed"].fields[-1].value == COURSE_DISCORD_INVITE_URL for payload, _ in s.sent
    )
    mission_fields = sum(
        sum(field.name.startswith("🎯 MISSÃO") for field in payload["embed"].fields)
        for payload, _ in s.sent
    )
    assert mission_fields == 51
    row = await s.db.fetchone(
        "SELECT status,payload_json,message_ids_json FROM course_daily_announcements"
    )
    assert row["status"] == "SENT"
    assert len(json.loads(row["payload_json"])["embeds"]) == 11
    assert len(json.loads(row["message_ids_json"])) == 11


async def test_daily_partial_page_failure_recovers_only_missing_page(reminder_setup):
    s = reminder_setup
    s.clock.value = _local_timestamp(2026, 9, 2, 0, 1)
    await _set_daily_class_count(s, 6)
    await s.settings.set(222, "course_daily_announcements_enabled", True, 456)
    normal_send = s.channel.send.side_effect
    calls = 0

    async def first_page_then_offline(**kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            return await normal_send(**kwargs)
        raise OSError("offline")

    s.channel.send.side_effect = first_page_then_offline
    await s.reminders.dispatch(s.bot, s.source)
    row = await s.db.fetchone("SELECT status,attempts FROM course_daily_announcements")
    assert (row["status"], row["attempts"]) == ("PENDING", 1)
    assert len(s.sent) == 1

    s.channel.send.side_effect = normal_send
    s.clock.advance(MINUTE)
    restarted = CourseStartReminders(s.db, s.settings, Branding(), clock=s.clock)
    await restarted.dispatch(s.bot, s.source)

    assert len(s.sent) == 2
    assert len({message.embeds[0].footer.text for _, message in s.sent}) == 2
    row = await s.db.fetchone("SELECT status,attempts FROM course_daily_announcements")
    assert (row["status"], row["attempts"]) == ("SENT", 2)


async def test_daily_delivery_recovers_send_before_commit_without_duplicate(reminder_setup):
    s = reminder_setup
    s.clock.value = _local_timestamp(2026, 9, 2, 0, 1)
    await _set_daily_class_count(s, 1)
    await s.settings.set(222, "course_daily_announcements_enabled", True, 456)
    await s.reminders.dispatch(s.bot, s.source)
    sent_id = s.sent[0][1].id
    await s.db.execute(
        """UPDATE course_daily_announcements SET status='PROCESSING',message_id=NULL,
                  message_ids_json=NULL,lease_until=?,lease_token='interrupted'""",
        (s.clock() + 2 * MINUTE,),
    )

    restarted = CourseStartReminders(s.db, s.settings, Branding(), clock=s.clock)
    s.clock.advance(2 * MINUTE)
    await restarted.dispatch(s.bot, s.source)

    assert len(s.sent) == 1
    row = await s.db.fetchone("SELECT status,message_id FROM course_daily_announcements")
    assert (row["status"], row["message_id"]) == ("SENT", sent_id)


async def test_daily_concurrent_instances_claim_once(reminder_setup):
    s = reminder_setup
    s.clock.value = _local_timestamp(2026, 9, 2, 0, 1)
    await _set_daily_class_count(s, 1)
    await s.settings.set(222, "course_daily_announcements_enabled", True, 456)
    other = CourseStartReminders(s.db, s.settings, Branding(), clock=s.clock)

    await asyncio.gather(s.reminders.dispatch(s.bot, s.source), other.dispatch(s.bot, s.source))

    assert len(s.sent) == 1
    row = await s.db.fetchone("SELECT status,attempts FROM course_daily_announcements")
    assert (row["status"], row["attempts"]) == ("SENT", 1)


async def test_daily_replacement_channel_is_persisted_before_partial_retry(reminder_setup):
    s = reminder_setup
    s.clock.value = _local_timestamp(2026, 9, 2, 0, 1)
    await _set_daily_class_count(s, 6)
    await s.settings.set(222, "course_daily_announcements_enabled", True, 456)
    normal_send = s.channel.send.side_effect
    s.channel.send.side_effect = discord.NotFound(
        SimpleNamespace(status=404, reason="Not Found"), "Unknown Channel"
    )
    await s.reminders.dispatch(s.bot, s.source)
    row = await s.db.fetchone(
        "SELECT status,channel_id,payload_json FROM course_daily_announcements"
    )
    assert (row["status"], row["channel_id"]) == ("PENDING", None)
    assert row["payload_json"]

    replacement = Mock(spec=discord.TextChannel)
    replacement.id = 889
    replacement.name = "avisos-de-cursos"
    replacement.guild = s.main
    replacement_calls = 0

    async def replacement_send(**kwargs):
        nonlocal replacement_calls
        replacement_calls += 1
        if replacement_calls == 1:
            return await normal_send(**kwargs)
        raise OSError("offline")

    async def replacement_history(**kwargs):
        for _, message in reversed(s.sent):
            yield message

    replacement.send = AsyncMock(side_effect=replacement_send)
    replacement.history = replacement_history
    s.main.text_channels.append(replacement)
    s.main.get_channel = lambda channel_id: replacement if channel_id == 889 else None
    s.main.create_text_channel.return_value = replacement

    s.clock.advance(MINUTE)
    await s.reminders.dispatch(s.bot, s.source)
    row = await s.db.fetchone("SELECT status,channel_id FROM course_daily_announcements")
    assert (row["status"], row["channel_id"]) == ("PENDING", 889)
    assert len(s.sent) == 1

    replacement.send.side_effect = normal_send
    s.clock.advance(MINUTE)
    restarted = CourseStartReminders(s.db, s.settings, Branding(), clock=s.clock)
    await restarted.dispatch(s.bot, s.source)

    assert len(s.sent) == 2
    row = await s.db.fetchone("SELECT status,channel_id FROM course_daily_announcements")
    assert (row["status"], row["channel_id"]) == ("SENT", 889)


async def test_daily_offline_channel_deletion_migrates_pending_delivery(reminder_setup):
    s = reminder_setup
    s.clock.value = _local_timestamp(2026, 9, 2, 0, 1)
    await _set_daily_class_count(s, 1)
    await s.settings.set(222, "course_daily_announcements_enabled", True, 456)
    normal_send = s.channel.send.side_effect
    s.channel.send.side_effect = OSError("offline")
    await s.reminders.dispatch(s.bot, s.source)
    row = await s.db.fetchone("SELECT status,channel_id FROM course_daily_announcements")
    assert (row["status"], row["channel_id"]) == ("PENDING", 888)

    replacement = Mock(spec=discord.TextChannel)
    replacement.id = 889
    replacement.name = "avisos-de-cursos"
    replacement.guild = s.main
    replacement.send = AsyncMock(side_effect=normal_send)

    async def empty_history(**kwargs):
        if False:
            yield None

    replacement.history = empty_history
    s.main.text_channels = [replacement]
    s.main.get_channel = lambda channel_id: replacement if channel_id == 889 else None
    s.clock.advance(MINUTE)
    restarted = CourseStartReminders(s.db, s.settings, Branding(), clock=s.clock)
    await restarted.dispatch(s.bot, s.source)

    assert len(s.sent) == 1
    row = await s.db.fetchone("SELECT status,channel_id FROM course_daily_announcements")
    assert (row["status"], row["channel_id"]) == ("SENT", 889)
