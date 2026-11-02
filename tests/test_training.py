from __future__ import annotations

import asyncio
import json
import sqlite3
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from zoneinfo import ZoneInfo

import discord
import pytest

import cogs.training_commands as training_commands
from choque.config import Branding
from choque.course_system import CourseManagementService
from choque.errors import ConflictError, ValidationError
from cogs.training_commands import (
    CourseInstructorAdminView,
    CourseInstructorCentralView,
    CoursePanelView,
    TrainingCommands,
    build_course_catalog_embed,
    build_course_class_embed,
    build_course_panel_embed,
)

from .conftest import DISCORD_ID, GUILD_ID

DAY_MS = 86_400_000


def test_course_diagnostic_checkpoint_is_opt_in(monkeypatch, caplog):
    monkeypatch.delenv("CHOQUE_COURSE_DIAGNOSTICS", raising=False)
    training_commands._course_diagnostic_checkpoint("refresh.start", 123)
    assert "course_diagnostic" not in caplog.text

    monkeypatch.setenv("CHOQUE_COURSE_DIAGNOSTICS", "1")
    training_commands._course_diagnostic_checkpoint("refresh.start", 123)
    assert "course_diagnostic stage=refresh.start guild_id=123 peak_rss_kib=" in caplog.text


@pytest.mark.asyncio
async def test_intensive_public_card_is_idempotent_and_cancelled_card_is_removed(
    service_bundle, monkeypatch
):
    class FakeTextChannel:
        def __init__(self):
            self.id = 7100
            self.message = SimpleNamespace(id=7102, delete=AsyncMock(), edit=AsyncMock())
            self.send = AsyncMock(return_value=self.message)
            self.fetch_message = AsyncMock(return_value=self.message)

        def history(self, *, limit):
            async def empty():
                if False:
                    yield None
            return empty()

    monkeypatch.setattr(training_commands.discord, "TextChannel", FakeTextChannel)
    channel = FakeTextChannel()
    timezone = ZoneInfo("America/Sao_Paulo")
    clock = service_bundle["clock"]
    clock.value = int(datetime(2026, 9, 25, 12, tzinfo=timezone).timestamp() * 1000)
    courses = CourseManagementService(service_bundle["database"], service_bundle["audit"], clock=clock)
    await courses.ensure_defaults(123, 456)
    start, end = TrainingCommands._schedule_window(clock())
    session = (await courses.ensure_weekend_intensives(
        123, 0, starts_at=start, ends_at=end
    ))[0]
    bot = SimpleNamespace(
        user=SimpleNamespace(id=900),
        config=SimpleNamespace(branding=Branding()),
        services=SimpleNamespace(
            database=service_bundle["database"],
            course_system=courses,
            settings=service_bundle["settings"],
        ),
    )
    cog = SimpleNamespace(
        bot=bot, services=bot.services,
        _schedule_window=TrainingCommands._schedule_window,
        _configured_surface=AsyncMock(return_value=channel),
    )
    guild = SimpleNamespace(id=123, get_channel=lambda _id: channel)

    first = await TrainingCommands.reconcile_intensive_messages(cog, guild)
    await courses.cancel_intensive(123, session["id"], 456, reason="Teste de cancelamento")
    cleanup = await TrainingCommands.reconcile_intensive_messages(cog, guild)
    assert cleanup == []
    assert channel.send.await_count == 1
    channel.message.delete.assert_awaited_once()
    second = await TrainingCommands.reconcile_intensive_messages(cog, guild)
    third = await TrainingCommands.reconcile_intensive_messages(cog, guild)
    assert first == [session["id"]]
    assert second == third == [session["id"] + 1]
    assert channel.send.await_count == 2
    sent = channel.send.await_args_list[0].kwargs
    assert isinstance(sent["view"], training_commands.IntensiveSessionView)
    assert [item.custom_id for item in sent["view"].children] == [
        f"course.intensive.enroll.{session['id']}",
        f"course.intensive.claim.{session['id']}",
        f"course.intensive.manage.{session['id']}",
        f"course.intensive.cancel.{session['id']}",
    ]


@pytest.mark.asyncio
async def test_weekend_cards_publish_in_course_time_order_across_card_types(
    service_bundle, monkeypatch
):
    """A 17h intensive must precede the same day's 19h ordinary course."""
    published = []

    class FakeTextChannel:
        id = 7100

        def history(self, *, limit):
            async def empty():
                if False:
                    yield None
            return empty()

        async def send(self, *, embed, view, allowed_mentions):
            published.append("intensive")
            return SimpleNamespace(id=7102)

    monkeypatch.setattr(training_commands.discord, "TextChannel", FakeTextChannel)
    channel = FakeTextChannel()
    timezone = ZoneInfo("America/Sao_Paulo")
    clock = service_bundle["clock"]
    clock.value = int(datetime(2026, 9, 25, 12, tzinfo=timezone).timestamp() * 1000)
    courses = CourseManagementService(service_bundle["database"], service_bundle["audit"], clock=clock)
    await courses.ensure_defaults(123, 456)
    course = await service_bundle["database"].fetchone(
        "SELECT id FROM course_catalog WHERE guild_id=123 AND active=1 LIMIT 1"
    )
    await courses.create_extra_class(
        123, 456, course_id=course["id"],
        scheduled_at=int(datetime(2026, 9, 26, 19, tzinfo=timezone).timestamp() * 1000),
        capacity=20,
    )
    start, end = TrainingCommands._schedule_window(clock())
    await courses.ensure_weekend_intensives(123, 0, starts_at=start, ends_at=end)
    bot = SimpleNamespace(
        user=SimpleNamespace(id=900),
        config=SimpleNamespace(branding=Branding()),
        services=SimpleNamespace(
            database=service_bundle["database"],
            course_system=courses,
            settings=service_bundle["settings"],
        ),
    )

    async def publish_regular(_guild, _class_id, *, update_existing=False):
        published.append("regular")
        return SimpleNamespace(id=7101)

    cog = SimpleNamespace(
        bot=bot, services=bot.services,
        _schedule_window=TrainingCommands._schedule_window,
        _remove_course_messages_outside_week=AsyncMock(return_value=True),
        _clean_orphan_course_cards=AsyncMock(return_value=0),
        _configured_surface=AsyncMock(return_value=channel),
        publish_course_class_message=publish_regular,
    )
    guild = SimpleNamespace(id=123, get_channel=lambda _id: channel)

    await TrainingCommands.reconcile_course_schedule_messages(cog, guild)
    await TrainingCommands.reconcile_course_schedule_messages(cog, guild)

    assert published[:2] == ["intensive", "regular"]


@pytest.mark.asyncio
async def test_late_intensive_repairs_one_later_card_per_cycle_before_publishing(
    service_bundle, monkeypatch
):
    events = []

    class FakeTextChannel:
        id = 7100

        def history(self, *, limit):
            async def empty():
                if False:
                    yield None
            return empty()

        async def fetch_message(self, message_id):
            assert message_id == 7101
            async def delete():
                events.append("delete later regular")
            return SimpleNamespace(delete=delete)

        async def send(self, *, embed, view, allowed_mentions):
            events.append("publish intensive")
            return SimpleNamespace(id=7102)

    monkeypatch.setattr(training_commands.discord, "TextChannel", FakeTextChannel)
    channel = FakeTextChannel()
    timezone = ZoneInfo("America/Sao_Paulo")
    clock = service_bundle["clock"]
    clock.value = int(datetime(2026, 9, 25, 12, tzinfo=timezone).timestamp() * 1000)
    db = service_bundle["database"]
    courses = CourseManagementService(db, service_bundle["audit"], clock=clock)
    await courses.ensure_defaults(123, 456)
    course = await db.fetchone("SELECT id FROM course_catalog WHERE guild_id=123 AND active=1 LIMIT 1")
    regular = await courses.create_extra_class(
        123, 456, course_id=course["id"],
        scheduled_at=int(datetime(2026, 9, 26, 19, tzinfo=timezone).timestamp() * 1000),
        capacity=20,
    )
    await db.execute(
        "UPDATE course_classes SET channel_id=7100,message_id=7101 WHERE id=?",
        (regular["id"],),
    )
    start, end = TrainingCommands._schedule_window(clock())
    await courses.ensure_weekend_intensives(123, 0, starts_at=start, ends_at=end)
    bot = SimpleNamespace(
        user=SimpleNamespace(id=900),
        config=SimpleNamespace(branding=Branding()),
        services=SimpleNamespace(database=db, course_system=courses, settings=service_bundle["settings"]),
    )

    async def publish_regular(_guild, class_id, *, update_existing=False):
        events.append("republish regular")
        await db.execute(
            "UPDATE course_classes SET message_id=7103 WHERE id=?", (class_id,)
        )
        return SimpleNamespace(id=7103)

    cog = SimpleNamespace(
        bot=bot, services=bot.services,
        _schedule_window=TrainingCommands._schedule_window,
        _row_value=TrainingCommands._row_value,
        _remove_course_messages_outside_week=AsyncMock(return_value=True),
        _clean_orphan_course_cards=AsyncMock(return_value=0),
        _configured_surface=AsyncMock(return_value=channel),
        publish_course_class_message=publish_regular,
    )
    guild = SimpleNamespace(id=123, get_channel=lambda _id: channel)

    await TrainingCommands.reconcile_course_schedule_messages(cog, guild)
    assert events == ["delete later regular"]
    await TrainingCommands.reconcile_course_schedule_messages(cog, guild)
    assert events == ["delete later regular", "publish intensive"]
    await TrainingCommands.reconcile_course_schedule_messages(cog, guild)
    assert events == ["delete later regular", "publish intensive", "republish regular"]


@pytest.mark.asyncio
async def test_unconfigured_ordinary_destination_does_not_block_intensive_card(
    service_bundle, monkeypatch
):
    sent = []

    class FakeTextChannel:
        id = 7100

        def history(self, *, limit):
            async def empty():
                if False:
                    yield None
            return empty()

        async def send(self, *, embed, view, allowed_mentions):
            sent.append(embed.title)
            return SimpleNamespace(id=7102)

    monkeypatch.setattr(training_commands.discord, "TextChannel", FakeTextChannel)
    channel = FakeTextChannel()
    timezone = ZoneInfo("America/Sao_Paulo")
    clock = service_bundle["clock"]
    clock.value = int(datetime(2026, 9, 25, 12, tzinfo=timezone).timestamp() * 1000)
    db = service_bundle["database"]
    courses = CourseManagementService(db, service_bundle["audit"], clock=clock)
    await courses.ensure_defaults(123, 456)
    course = await db.fetchone("SELECT id FROM course_catalog WHERE guild_id=123 AND active=1 LIMIT 1")
    regular = await courses.create_extra_class(
        123, 456, course_id=course["id"],
        scheduled_at=int(datetime(2026, 9, 26, 16, tzinfo=timezone).timestamp() * 1000),
        capacity=20,
    )
    await db.execute("UPDATE course_classes SET extra=0 WHERE id=?", (regular["id"],))
    start, end = TrainingCommands._schedule_window(clock())
    await courses.ensure_weekend_intensives(123, 0, starts_at=start, ends_at=end)
    bot = SimpleNamespace(
        user=SimpleNamespace(id=900), config=SimpleNamespace(branding=Branding()),
        services=SimpleNamespace(database=db, course_system=courses, settings=service_bundle["settings"]),
    )
    cog = SimpleNamespace(
        bot=bot, services=bot.services,
        _schedule_window=TrainingCommands._schedule_window,
        _remove_course_messages_outside_week=AsyncMock(return_value=True),
        _clean_orphan_course_cards=AsyncMock(return_value=0),
        _configured_surface=AsyncMock(return_value=channel),
        publish_course_class_message=AsyncMock(),
    )

    await TrainingCommands.reconcile_course_schedule_messages(
        cog, SimpleNamespace(id=123, get_channel=lambda channel_id: channel if channel_id == 7100 else None)
    )

    assert len(sent) == 1
    cog.publish_course_class_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_existing_cards_out_of_order_are_repaired_one_at_a_time(service_bundle, monkeypatch):
    events = []

    class FakeTextChannel:
        id = 7100

        async def fetch_message(self, message_id):
            assert message_id == 7101
            async def delete():
                events.append("delete sunday")
            return SimpleNamespace(delete=delete)

    monkeypatch.setattr(training_commands.discord, "TextChannel", FakeTextChannel)
    channel = FakeTextChannel()
    timezone = ZoneInfo("America/Sao_Paulo")
    clock = service_bundle["clock"]
    clock.value = int(datetime(2026, 9, 25, 12, tzinfo=timezone).timestamp() * 1000)
    db = service_bundle["database"]
    courses = CourseManagementService(db, service_bundle["audit"], clock=clock)
    course = await courses.create_course(123, 456, internal_code="ordem", name="Ordem")
    for day, message_id in ((26, 7102), (27, 7101)):
        cls = await courses.create_extra_class(
            123, 456, course_id=course["id"],
            scheduled_at=int(datetime(2026, 9, day, 19, tzinfo=timezone).timestamp() * 1000),
            capacity=20,
        )
        await db.execute(
            "UPDATE course_classes SET channel_id=7100,message_id=? WHERE id=?",
            (message_id, cls["id"]),
        )
    bot = SimpleNamespace(
        user=SimpleNamespace(id=900),
        services=SimpleNamespace(database=db, course_system=courses, settings=service_bundle["settings"]),
    )

    async def publish_regular(_guild, class_id, *, update_existing=False):
        events.append("republish sunday")
        await db.execute("UPDATE course_classes SET message_id=7103 WHERE id=?", (class_id,))
        return SimpleNamespace(id=7103)

    cog = SimpleNamespace(
        bot=bot, services=bot.services,
        _schedule_window=TrainingCommands._schedule_window,
        _row_value=TrainingCommands._row_value,
        _remove_course_messages_outside_week=AsyncMock(return_value=True),
        _clean_orphan_course_cards=AsyncMock(return_value=0),
        publish_course_class_message=publish_regular,
    )
    guild = SimpleNamespace(id=123, get_channel=lambda _id: channel)

    await TrainingCommands.reconcile_course_schedule_messages(cog, guild)
    assert events == ["delete sunday"]
    await TrainingCommands.reconcile_course_schedule_messages(cog, guild)
    assert events == ["delete sunday", "republish sunday"]


@pytest.mark.asyncio
async def test_schedule_reconciliation_does_not_publish_after_orphan_cleanup():
    now = int(datetime(2026, 9, 25, 12, tzinfo=ZoneInfo("America/Sao_Paulo")).timestamp() * 1000)
    regular = {
        "id": 71, "scheduled_at": now + DAY_MS, "status": "SCHEDULED",
        "message_id": None, "channel_id": 7100, "extra": 1, "course_id": 1,
    }
    publisher = AsyncMock(return_value=SimpleNamespace(id=7102))
    cog = SimpleNamespace(
        bot=SimpleNamespace(user=SimpleNamespace(id=900)),
        services=SimpleNamespace(
            course_system=SimpleNamespace(
                clock=lambda: now,
                classes=AsyncMock(return_value=[regular]),
                intensive_sessions=AsyncMock(return_value=[]),
            ),
            settings=SimpleNamespace(get=AsyncMock(return_value="America/Sao_Paulo")),
        ),
        _schedule_window=TrainingCommands._schedule_window,
        _remove_course_messages_outside_week=AsyncMock(return_value=True),
        _clean_orphan_course_cards=AsyncMock(return_value=1),
        publish_course_class_message=publisher,
    )
    guild = SimpleNamespace(id=123)

    await TrainingCommands.reconcile_course_schedule_messages(cog, guild)

    publisher.assert_not_awaited()


@pytest.mark.asyncio
async def test_schedule_uses_current_destination_when_saved_channel_is_gone(monkeypatch):
    class FakeTextChannel:
        id = 7100

    monkeypatch.setattr(training_commands.discord, "TextChannel", FakeTextChannel)
    channel = FakeTextChannel()
    guild = SimpleNamespace(id=123, get_channel=lambda channel_id: channel if channel_id == 7100 else None)
    cog = SimpleNamespace(_configured_surface=AsyncMock(return_value=channel))

    target = await TrainingCommands._schedule_target_channel_id(
        cog, guild, "intensive", {"channel_id": 9999, "message_id": None}
    )

    assert target == 7100


@pytest.mark.asyncio
async def test_schedule_matches_extra_class_destination_priority(monkeypatch):
    class FakeTextChannel:
        def __init__(self, channel_id):
            self.id = channel_id

    monkeypatch.setattr(training_commands.discord, "TextChannel", FakeTextChannel)
    default_channel = FakeTextChannel(training_commands.COURSE_ORPHAN_CLEANUP_CHANNEL_ID)
    configured_channel = FakeTextChannel(7100)
    guild = SimpleNamespace(
        id=123,
        get_channel=lambda channel_id: (
            default_channel
            if channel_id == default_channel.id
            else configured_channel if channel_id == configured_channel.id else None
        ),
    )
    cog = SimpleNamespace(_configured_surface=AsyncMock(return_value=configured_channel))

    regular = await TrainingCommands._schedule_target_channel_id(
        cog, guild, "regular", {"channel_id": None, "message_id": None, "extra": 1}
    )
    intensive = await TrainingCommands._schedule_target_channel_id(
        cog, guild, "intensive", {"channel_id": None, "message_id": None}
    )

    assert regular == default_channel.id
    assert intensive == configured_channel.id


@pytest.mark.asyncio
async def test_intensive_enrollment_button_acknowledges_before_database_work(monkeypatch):
    events = []
    guild = SimpleNamespace(id=123)
    member = SimpleNamespace(id=456, guild=guild)
    async def defer(**_kwargs):
        events.append("deferred")
    async def enroll(*_args):
        events.append("enrolled")
        return {"already_enrolled": False}
    service = SimpleNamespace(enroll_in_intensive=enroll)
    cog = SimpleNamespace(refresh_intensive_message=AsyncMock())
    bot = SimpleNamespace(
        services=SimpleNamespace(course_system=service),
        get_cog=lambda _name: cog,
    )
    monkeypatch.setattr(training_commands, "require_member", AsyncMock(return_value=member))
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    interaction = SimpleNamespace(
        response=SimpleNamespace(defer=defer),
        followup=SimpleNamespace(send=AsyncMock()),
    )
    button = training_commands.IntensiveSessionView(71).children[0]

    await button.callback(interaction)

    assert events == ["deferred", "enrolled"]
    interaction.followup.send.assert_awaited_once()
    cog.refresh_intensive_message.assert_awaited_once_with(guild, 71)


@pytest.mark.asyncio
async def test_previously_blocked_member_receives_selected_course_staff_role():
    discord_id = 395061579101503491
    course_role = SimpleNamespace(id=77)
    guild = SimpleNamespace(id=123, roles=[course_role])
    member = SimpleNamespace(id=discord_id, roles=[])

    async def add_roles(*roles, reason):
        member.roles.extend(roles)

    member.add_roles = add_roles
    member.remove_roles = AsyncMock()
    database = SimpleNamespace(
        fetchone=AsyncMock(return_value={"id": 11, "can_primary": 1, "can_auxiliary": 0}),
        fetchall=AsyncMock(
            side_effect=[
                [{"course_id": 9}],
                [{"course_id": 9, "staff_type": "INSTRUCTOR", "role_id": 77}],
            ]
        ),
    )
    cog = SimpleNamespace(services=SimpleNamespace(database=database))

    result = await TrainingCommands.sync_course_staff_roles(cog, guild, member)

    assert member.roles == [course_role]
    assert result == "Cargos específicos sincronizados: 1 adicionados, 0 removidos."


@pytest.mark.asyncio
async def test_instructor_central_collapses_secondary_actions_into_one_context_menu():
    view = CourseInstructorCentralView()

    assert [item.custom_id for item in view.children] == [
        "course.central.manage",
        "course.central.actions.v1",
    ]
    action_values = {option.value for option in view.children[1].options}
    assert action_values == {
        "course.central.select_courses",
        "course.central.extra",
        "course.central.assume",
        "course.central.availability",
        "course.central.history",
        "course.central.admin",
    }


@pytest.mark.asyncio
async def test_instructor_central_reuses_existing_handler_from_context_menu():
    view = CourseInstructorCentralView()
    history_handler = AsyncMock()
    view._action_items["course.central.history"].callback = history_handler
    action_select = view.children[1]
    action_select._values = ["course.central.history"]
    interaction = SimpleNamespace()

    await action_select.callback(interaction)

    history_handler.assert_awaited_once_with(interaction)


@pytest.mark.asyncio
async def test_instructor_admin_actions_are_shown_only_after_permission_check(monkeypatch):
    view = CourseInstructorCentralView()
    require_admin = AsyncMock()
    monkeypatch.setattr(training_commands, "require_training_admin", require_admin)
    response = SimpleNamespace(defer=AsyncMock())
    followup = SimpleNamespace(send=AsyncMock())
    interaction = SimpleNamespace(response=response, followup=followup)
    action_select = view.children[1]
    action_select._values = ["course.central.admin"]

    await action_select.callback(interaction)

    response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
    require_admin.assert_awaited_once_with(interaction)
    call = followup.send.await_args
    assert call.kwargs["ephemeral"] is True
    assert isinstance(call.kwargs["view"], CourseInstructorAdminView)
    assert {option.value for option in call.kwargs["view"].children[0].options} == {
        "course.central.sync_roles",
        "course.central.add_instructor",
        "course.central.add_auxiliary",
        "course.central.remove_instructor",
    }


@pytest.mark.asyncio
async def test_instructor_admin_action_select_acknowledges_before_permission_check(monkeypatch):
    central = CourseInstructorCentralView()
    require_admin = AsyncMock()
    monkeypatch.setattr(training_commands, "require_training_admin", require_admin)
    central.dispatch_action = AsyncMock()
    response = SimpleNamespace(defer=AsyncMock())
    interaction = SimpleNamespace(response=response)
    action_select = CourseInstructorAdminView(central).children[0]
    action_select._values = ["course.central.add_instructor"]

    await action_select.callback(interaction)

    response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
    require_admin.assert_awaited_once_with(interaction)
    central.dispatch_action.assert_awaited_once_with("course.central.add_instructor", interaction)


@pytest.mark.asyncio
async def test_instructor_availability_opens_modal_before_database_checks():
    view = CourseInstructorCentralView()
    response = SimpleNamespace(send_modal=AsyncMock())
    interaction = SimpleNamespace(response=response)

    await view._action_items["course.central.availability"].callback(interaction)

    modal = response.send_modal.await_args.args[0]
    assert isinstance(modal, training_commands.AvailabilityModal)
    assert modal.profile is None


@pytest.mark.asyncio
async def test_course_refresh_keeps_individual_surfaces_without_weekly_schedule():
    guild = SimpleNamespace(id=123)
    instructor_channel = SimpleNamespace(id=456)
    events: list[str] = []

    async def publish_hub(*_args):
        events.append("hub")

    async def reconcile_schedule(*_args):
        events.append("schedule")

    cog = SimpleNamespace(
        _configured_surface=AsyncMock(return_value=instructor_channel),
        publish_weekly_course_schedule=AsyncMock(),
        publish_instructor_course_panel=AsyncMock(side_effect=publish_hub),
        reconcile_course_schedule_messages=AsyncMock(side_effect=reconcile_schedule),
        publish_instructor_roster_panel=AsyncMock(),
        dispatch_course_notifications=AsyncMock(),
    )

    await TrainingCommands.refresh_course_surfaces(cog, guild)

    cog._configured_surface.assert_awaited_once_with(
        guild,
        "course_instructor_channel_id",
        ("🧑‍🏫・ᴘᴀɪɴᴇʟ", "painel-instrutores"),
    )
    cog.publish_weekly_course_schedule.assert_not_awaited()
    cog.publish_instructor_course_panel.assert_awaited_once_with(guild, instructor_channel)
    cog.reconcile_course_schedule_messages.assert_awaited_once_with(guild)
    assert events == ["schedule", "hub"]


@pytest.mark.asyncio
async def test_course_worker_does_not_republish_retired_weekly_schedule(monkeypatch):
    guild = SimpleNamespace(id=123)
    instructor_channel = SimpleNamespace(id=456)
    database = SimpleNamespace(fetchone=AsyncMock(return_value={"instructor_status": "STALE"}))
    now = int(datetime(2026, 9, 25, 12, tzinfo=ZoneInfo("America/Sao_Paulo")).timestamp() * 1000)
    course_system = SimpleNamespace(
        clock=lambda: now,
        generate_classes=AsyncMock(),
        fill_daily_schedule_gaps=AsyncMock(return_value={"created": [], "missing": []}),
        ensure_weekend_intensives=AsyncMock(return_value=[]),
        retire_pending_staff_invitations=AsyncMock(return_value=[]),
    )
    cog = SimpleNamespace(
        bot=SimpleNamespace(user=SimpleNamespace(id=900)),
        services=SimpleNamespace(
            database=database,
            course_system=course_system,
            settings=SimpleNamespace(get=AsyncMock(return_value=[]), set=AsyncMock()),
        ),
        sync_role_based_staff=AsyncMock(),
        reconcile_departed_instructors=AsyncMock(),
        _close_staff_invitation_message=AsyncMock(),
        _start_reminders=SimpleNamespace(dispatch=AsyncMock()),
        dispatch_weekly_instructor_agenda=AsyncMock(),
        reconcile_course_schedule_messages=AsyncMock(return_value=[]),
        reconcile_course_class_messages=AsyncMock(),
        reconcile_intensive_messages=AsyncMock(),
        reconcile_instructor_roster=AsyncMock(),
        _configured_surface=AsyncMock(return_value=instructor_channel),
        publish_weekly_course_schedule=AsyncMock(),
        publish_instructor_course_panel=AsyncMock(),
        dispatch_course_notifications=AsyncMock(),
        _week_window=TrainingCommands._week_window,
        _schedule_window=TrainingCommands._schedule_window,
    )
    monkeypatch.setattr(
        training_commands, "source_cutover_is_read_only", AsyncMock(return_value=False)
    )

    await TrainingCommands._refresh_course_schedule_for_guild(cog, guild)

    cog.publish_weekly_course_schedule.assert_not_awaited()
    cog.publish_instructor_course_panel.assert_awaited_once_with(
        guild, instructor_channel, update_existing=False
    )
    cog.reconcile_course_schedule_messages.assert_awaited_once_with(guild)
    cog.reconcile_course_class_messages.assert_not_awaited()
    cog.reconcile_intensive_messages.assert_awaited_once_with(guild, publish=False)
    course_system.ensure_weekend_intensives.assert_awaited_once_with(
        123, 0,
        starts_at=int(datetime(2026, 9, 25, tzinfo=ZoneInfo("America/Sao_Paulo")).timestamp() * 1000),
        ends_at=int(datetime(2026, 9, 29, tzinfo=ZoneInfo("America/Sao_Paulo")).timestamp() * 1000),
        timezone_name="America/Sao_Paulo",
    )
    course_system.retire_pending_staff_invitations.assert_awaited_once_with(123)
    course_system.generate_classes.assert_awaited_once_with(
        123,
        0,
        starts_at=int(datetime(2026, 9, 25, tzinfo=ZoneInfo("America/Sao_Paulo")).timestamp() * 1000),
        ends_at=int(datetime(2026, 9, 29, tzinfo=ZoneInfo("America/Sao_Paulo")).timestamp() * 1000),
    )
    course_system.fill_daily_schedule_gaps.assert_awaited_once_with(
        123, 0,
        starts_at=int(datetime(2026, 9, 25, tzinfo=ZoneInfo("America/Sao_Paulo")).timestamp() * 1000),
        ends_at=int(datetime(2026, 9, 29, tzinfo=ZoneInfo("America/Sao_Paulo")).timestamp() * 1000),
        timezone_name="America/Sao_Paulo",
    )


@pytest.mark.asyncio
async def test_course_worker_never_dispatches_automatic_staffing(monkeypatch):
    guild = SimpleNamespace(id=123)
    course_system = SimpleNamespace(
        clock=lambda: 1_800_000_000_000,
        generate_classes=AsyncMock(),
        fill_daily_schedule_gaps=AsyncMock(return_value={"created": [], "missing": []}),
        ensure_weekend_intensives=AsyncMock(return_value=[]),
        retire_pending_staff_invitations=AsyncMock(return_value=[]),
    )
    cog = SimpleNamespace(
        bot=SimpleNamespace(user=SimpleNamespace(id=900)),
        services=SimpleNamespace(
            database=SimpleNamespace(
                fetchone=AsyncMock(return_value={"instructor_status": "SYNCED"})
            ),
            course_system=course_system,
            settings=SimpleNamespace(get=AsyncMock(return_value=[]), set=AsyncMock()),
        ),
        sync_role_based_staff=AsyncMock(),
        reconcile_departed_instructors=AsyncMock(),
        _close_staff_invitation_message=AsyncMock(),
        _start_reminders=SimpleNamespace(dispatch=AsyncMock()),
        dispatch_weekly_instructor_agenda=AsyncMock(),
        reconcile_course_schedule_messages=AsyncMock(return_value=[]),
        dispatch_class_volunteers=AsyncMock(),
        dispatch_unfilled_course_volunteers=AsyncMock(),
        reconcile_course_class_messages=AsyncMock(),
        reconcile_intensive_messages=AsyncMock(),
        reconcile_instructor_roster=AsyncMock(),
        _configured_surface=AsyncMock(),
        publish_instructor_course_panel=AsyncMock(),
        dispatch_course_notifications=AsyncMock(),
        _week_window=TrainingCommands._week_window,
        _schedule_window=TrainingCommands._schedule_window,
    )
    monkeypatch.setattr(
        training_commands, "source_cutover_is_read_only", AsyncMock(return_value=False)
    )

    await TrainingCommands._refresh_course_schedule_for_guild(cog, guild)

    cog.dispatch_class_volunteers.assert_not_awaited()
    cog.dispatch_unfilled_course_volunteers.assert_not_awaited()


@pytest.mark.asyncio
async def test_worker_limits_schedule_to_one_remote_mutation_per_cycle(monkeypatch):
    guild = SimpleNamespace(id=123)
    now = int(datetime(2026, 9, 25, 12, tzinfo=ZoneInfo("America/Sao_Paulo")).timestamp() * 1000)
    course_system = SimpleNamespace(
        clock=lambda: now,
        generate_classes=AsyncMock(),
        fill_daily_schedule_gaps=AsyncMock(return_value={"created": [], "missing": []}),
        ensure_weekend_intensives=AsyncMock(return_value=[]),
        retire_pending_staff_invitations=AsyncMock(return_value=[]),
    )
    cog = SimpleNamespace(
        bot=SimpleNamespace(user=SimpleNamespace(id=900)),
        services=SimpleNamespace(
            database=SimpleNamespace(fetchone=AsyncMock(return_value={"instructor_status": "SYNCED"})),
            course_system=course_system,
            settings=SimpleNamespace(get=AsyncMock(return_value=[]), set=AsyncMock()),
        ),
        sync_role_based_staff=AsyncMock(),
        reconcile_departed_instructors=AsyncMock(),
        _close_staff_invitation_message=AsyncMock(),
        _start_reminders=SimpleNamespace(dispatch=AsyncMock()),
        dispatch_weekly_instructor_agenda=AsyncMock(),
        reconcile_course_schedule_messages=AsyncMock(return_value=[("removed", 801)]),
        reconcile_intensive_messages=AsyncMock(),
        _week_window=TrainingCommands._week_window,
        _schedule_window=TrainingCommands._schedule_window,
    )
    monkeypatch.setattr(training_commands, "source_cutover_is_read_only", AsyncMock(return_value=False))

    await TrainingCommands._refresh_course_schedule_for_guild(cog, guild)

    cog.reconcile_intensive_messages.assert_not_awaited()


def _class_management_row(*, status: str = "SCHEDULED") -> dict[str, object]:
    return {
        "id": 801,
        "course_id": 71,
        "course_name": "Operador de Choque",
        "status": status,
        "version": 4,
        "primary_instructor_id": 31,
        "primary_instructor_discord_id": 321,
        "auxiliary_instructor_id": 32,
        "auxiliary_instructor_discord_id": 322,
        "auxiliary_instructor_discord_ids": "322",
    }


@pytest.mark.asyncio
async def test_class_actions_are_one_contextual_select_by_state_and_actor():
    scheduled = training_commands.CourseClassActionsView(
        801,
        class_row=_class_management_row(),
        actor_discord_id=321,
        is_admin=False,
    )
    assert isinstance(scheduled, training_commands.ErrorView)
    assert len(scheduled.children) == 1
    scheduled_values = {option.value for option in scheduled.children[0].options}
    assert "course.class.start" in scheduled_values
    assert "course.class.finish" not in scheduled_values
    assert "course.class.confirm_presence" in scheduled_values
    assert "release:PRIMARY:321" in scheduled_values

    active = training_commands.CourseClassActionsView(
        801,
        class_row=_class_management_row(status="IN_PROGRESS"),
        actor_discord_id=321,
        is_admin=False,
    )
    active_values = {option.value for option in active.children[0].options}
    assert active_values == {
        "course.class.finish",
        "course.class.approve_present",
        "course.class.release_entry",
        "course.class.view_candidates",
    }


@pytest.mark.asyncio
async def test_class_action_select_reuses_existing_handler():
    view = training_commands.CourseClassActionsView(
        801,
        class_row=_class_management_row(),
        actor_discord_id=321,
        is_admin=False,
    )
    handler = AsyncMock()
    view._action_items["course.class.start"].callback = handler
    select = view.children[0]
    select._values = ["course.class.start"]
    interaction = SimpleNamespace()

    await select.callback(interaction)

    handler.assert_awaited_once_with(interaction)


@pytest.mark.asyncio
async def test_course_view_reports_controlled_conflict_instead_of_timing_out():
    view = training_commands.CourseClassActionsView(
        801,
        class_row=_class_management_row(),
        actor_discord_id=321,
        is_admin=False,
    )
    response = SimpleNamespace(is_done=lambda: False, send_message=AsyncMock())
    interaction = SimpleNamespace(response=response, followup=SimpleNamespace(send=AsyncMock()))

    await view.on_error(
        interaction,
        ConflictError("A turma foi alterada por outra pessoa."),
        view.children[0],
    )

    response.send_message.assert_awaited_once_with(
        "❌ A turma foi alterada por outra pessoa.", ephemeral=True
    )
    interaction.followup.send.assert_not_awaited()


@pytest.mark.asyncio
async def test_class_management_select_never_lists_terminal_classes():
    rows = [
        _class_management_row(),
        {**_class_management_row(status="COMPLETED"), "id": 802},
        {**_class_management_row(status="CANCELLED"), "id": 803},
    ]
    view = training_commands.CourseClassManagementView(rows)

    assert isinstance(view, training_commands.ErrorView)
    assert [option.value for option in view.children[0].options] == ["801"]


@pytest.mark.asyncio
async def test_courses_to_claim_show_primary_and_auxiliary_vacancies(monkeypatch):
    profile = {
        "id": 44,
        "discord_id": 321,
        "can_assume": 1,
        "can_primary": 1,
        "can_auxiliary": 1,
    }
    course_system = SimpleNamespace(
        instructors=AsyncMock(return_value=[profile]),
        classes=AsyncMock(
            return_value=[
                {
                    "id": 71,
                    "course_name": "Operador de Choque",
                    "status": "WAITING_INSTRUCTOR",
                    "primary_instructor_id": None,
                    "auxiliary_instructor_id": None,
                }
            ]
        ),
        available_volunteers=AsyncMock(return_value=[profile]),
        clock=lambda: 1_700_000_000_000,
    )
    bot = SimpleNamespace(services=SimpleNamespace(course_system=course_system))
    member = SimpleNamespace(id=321)
    monkeypatch.setattr(training_commands, "require_member", AsyncMock(return_value=member))
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    response = SimpleNamespace(defer=AsyncMock())
    followup = SimpleNamespace(send=AsyncMock())
    interaction = SimpleNamespace(
        guild=SimpleNamespace(id=123), response=response, followup=followup
    )
    view = CourseInstructorCentralView()

    await view._action_items["course.central.assume"].callback(interaction)

    response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
    claim_select = followup.send.await_args.kwargs["view"].children[0]
    assert [option.value for option in claim_select.options] == ["71:PRIMARY", "71:AUXILIARY"]
    assert followup.send.await_args.kwargs["ephemeral"] is True


@pytest.mark.asyncio
async def test_individual_course_message_exposes_manual_claim(monkeypatch):
    profile = {
        "id": 44,
        "discord_id": 321,
        "can_assume": 1,
        "can_primary": 1,
        "can_auxiliary": 1,
    }
    row = {
        "id": 71,
        "course_name": "Operador de Choque",
        "status": "WAITING_INSTRUCTOR",
        "primary_instructor_id": None,
        "auxiliary_instructor_id": None,
    }
    course_system = SimpleNamespace(
        instructors=AsyncMock(return_value=[profile]),
        classes=AsyncMock(return_value=[row]),
        available_volunteers=AsyncMock(return_value=[profile]),
    )
    bot = SimpleNamespace(services=SimpleNamespace(course_system=course_system))
    member = SimpleNamespace(id=321)
    monkeypatch.setattr(training_commands, "require_course_staff", AsyncMock(return_value=member))
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    response = SimpleNamespace(defer=AsyncMock())
    followup = SimpleNamespace(send=AsyncMock())
    interaction = SimpleNamespace(
        guild=SimpleNamespace(id=123), response=response, followup=followup
    )
    view = training_commands.CourseClassEnrollmentView(71)
    claim = next(item for item in view.children if item.custom_id == "course.class.claim.71")

    await claim.callback(interaction)

    response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
    choices = followup.send.await_args.kwargs["view"].children[0].options
    assert {option.value for option in choices} == {"71:PRIMARY", "71:AUXILIARY"}
    assert followup.send.await_args.kwargs["ephemeral"] is True


@pytest.mark.asyncio
async def test_course_claim_uses_atomic_service_and_refreshes_surfaces(monkeypatch):
    course_system = SimpleNamespace(
        claim_class_staff_role=AsyncMock(return_value={"status": "CLAIMED"})
    )
    cog = SimpleNamespace(schedule_course_surface_refresh=Mock())
    bot = SimpleNamespace(
        services=SimpleNamespace(course_system=course_system),
        get_cog=lambda _name: cog,
    )
    member = SimpleNamespace(id=321)
    monkeypatch.setattr(training_commands, "require_member", AsyncMock(return_value=member))
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    guild = SimpleNamespace(id=123)
    response = SimpleNamespace(defer=AsyncMock())
    followup = SimpleNamespace(send=AsyncMock())
    interaction = SimpleNamespace(guild=guild, response=response, followup=followup)
    view = training_commands.ReserveClassView(
        [{"id": 71, "course_name": "Operador de Choque", "claim_role": "AUXILIARY"}]
    )
    claim_select = view.children[0]
    claim_select._values = ["71:AUXILIARY"]

    await claim_select.callback(interaction)

    course_system.claim_class_staff_role.assert_awaited_once_with(
        123, 71, 321, 321, role="AUXILIARY"
    )
    cog.schedule_course_surface_refresh.assert_called_once_with(guild, class_id=71)
    response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
    assert "auxiliar" in followup.send.await_args.args[0]
    assert followup.send.await_args.kwargs["ephemeral"] is True


@pytest.mark.asyncio
async def test_course_enrollment_confirms_before_scheduling_any_discord_refresh(monkeypatch):
    events: list[str] = []
    guild = SimpleNamespace(id=123)
    member = SimpleNamespace(id=321, guild=guild, roles=[])
    service = SimpleNamespace(enroll_in_class=AsyncMock(return_value={"status": "ENROLLED"}))
    cog = SimpleNamespace(
        schedule_course_surface_refresh=Mock(
            side_effect=lambda *_args, **_kwargs: events.append("refresh_scheduled")
        )
    )
    bot = SimpleNamespace(
        services=SimpleNamespace(course_system=service),
        get_cog=lambda _name: cog,
    )
    monkeypatch.setattr(training_commands, "require_member", AsyncMock(return_value=member))
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    interaction = SimpleNamespace(
        guild=guild,
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(
            send=AsyncMock(side_effect=lambda *_args, **_kwargs: events.append("confirmed"))
        ),
    )

    await training_commands.CourseClassEnrollmentView(801).children[0].callback(interaction)

    assert events == ["confirmed", "refresh_scheduled"]
    service.enroll_in_class.assert_awaited_once()
    cog.schedule_course_surface_refresh.assert_called_once_with(guild, class_id=801)


@pytest.mark.asyncio
async def test_individual_course_buttons_validate_only_after_acknowledgement(monkeypatch):
    view = training_commands.CourseClassEnrollmentView(71)

    assert isinstance(view, training_commands.ErrorView)
    assert not isinstance(view, training_commands.MemberView)


@pytest.mark.asyncio
async def test_start_course_does_not_commit_when_voice_channel_is_missing(monkeypatch):
    service = SimpleNamespace(start_class=AsyncMock())
    bot = SimpleNamespace(
        services=SimpleNamespace(
            database=SimpleNamespace(fetchone=AsyncMock(return_value={"voice_channel_id": None})),
            course_system=service,
        ),
        get_cog=lambda _name: None,
    )
    monkeypatch.setattr(
        training_commands,
        "require_course_operator",
        AsyncMock(return_value=SimpleNamespace(id=321)),
    )
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    interaction = SimpleNamespace(
        guild=SimpleNamespace(id=123),
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )
    view = training_commands.CourseClassActionsView(
        801,
        class_row=_class_management_row(status="SCHEDULED"),
        actor_discord_id=321,
        is_admin=False,
    )

    with pytest.raises(ValidationError, match="call"):
        await view._action_items["course.class.start"].callback(interaction)

    service.start_class.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "action_id",
    (
        "course.class.start",
        "course.class.finish",
        "course.class.substitute",
        "course.class.change_auxiliary",
        "course.class.approve_present",
        "course.class.view_candidates",
        "course.class.confirm_presence",
    ),
)
async def test_every_direct_course_action_acknowledges_before_permission_and_work(
    monkeypatch, action_id
):
    class FakeVoiceChannel:
        members = []

    channel = FakeVoiceChannel()
    monkeypatch.setattr(training_commands.discord, "VoiceChannel", FakeVoiceChannel)
    events: list[str] = []
    response_state = {"done": False}

    async def defer(**_kwargs):
        response_state["done"] = True
        events.append("defer")

    async def require_operator(_interaction, _class_id):
        assert response_state["done"] is True
        events.append("permission")
        return SimpleNamespace(id=321)

    async def followup_send(*_args, **_kwargs):
        events.append("followup")

    row = _class_management_row(
        status="IN_PROGRESS"
        if action_id in {"course.class.finish", "course.class.approve_present"}
        else "SCHEDULED"
    )
    course_system = SimpleNamespace(
        start_class=AsyncMock(),
        finalize_class=AsyncMock(return_value={"participants": 0}),
        available_substitutes=AsyncMock(
            return_value=[{"id": 44, "display_name": "Instrutor", "priority": 1}]
        ),
        available_auxiliaries=AsyncMock(
            return_value=[{"id": 45, "display_name": "Auxiliar", "priority": 1}]
        ),
        approve_all_present=AsyncMock(return_value={"participants": 0}),
        class_roster=AsyncMock(return_value=[]),
        confirm_instructor=AsyncMock(),
    )
    database_rows = (
        [
            {
                "primary_instructor_id": 31,
                "auxiliary_instructor_id": 32,
            },
            {"id": 31},
        ]
        if action_id == "course.class.confirm_presence"
        else [{"voice_channel_id": 55 if action_id == "course.class.start" else None}]
    )
    database = SimpleNamespace(fetchone=AsyncMock(side_effect=database_rows))
    cog = SimpleNamespace(
        lock_course_call=AsyncMock(),
        unlock_course_call=AsyncMock(),
        schedule_course_surface_refresh=Mock(
            side_effect=lambda *_args, **_kwargs: events.append("refresh_scheduled")
        ),
    )
    bot = SimpleNamespace(
        config=SimpleNamespace(branding=Branding()),
        services=SimpleNamespace(course_system=course_system, database=database),
        get_cog=lambda _name: cog,
    )
    monkeypatch.setattr(training_commands, "require_course_operator", require_operator)
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    interaction = SimpleNamespace(
        guild=SimpleNamespace(id=123, get_channel=lambda _channel_id: channel),
        response=SimpleNamespace(
            defer=AsyncMock(side_effect=defer),
            send_message=AsyncMock(),
        ),
        followup=SimpleNamespace(send=AsyncMock(side_effect=followup_send)),
    )
    view = training_commands.CourseClassActionsView(
        801,
        class_row=row,
        actor_discord_id=321,
        is_admin=False,
    )

    await view._action_items[action_id].callback(interaction)

    assert events[0:2] == ["defer", "permission"]
    if action_id in {
        "course.class.start",
        "course.class.finish",
        "course.class.approve_present",
        "course.class.confirm_presence",
    }:
        assert events[-2:] == ["followup", "refresh_scheduled"]
        cog.schedule_course_surface_refresh.assert_called_once_with(interaction.guild, class_id=801)
    else:
        assert events[-1] == "followup"
    interaction.response.send_message.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "action_id", ("course.class.start", "course.class.finish", "course.class.approve_present")
)
async def test_course_class_action_shows_progress_before_slow_voice_permissions(
    monkeypatch, action_id
):
    class FakeVoiceChannel:
        members = []

    channel = FakeVoiceChannel()
    monkeypatch.setattr(training_commands.discord, "VoiceChannel", FakeVoiceChannel)
    access_started = asyncio.Event()
    release_access = asyncio.Event()
    feedback_sent = asyncio.Event()

    async def slow_voice(*_args):
        access_started.set()
        await release_access.wait()

    course_system = SimpleNamespace(
        start_class=AsyncMock(),
        finalize_class=AsyncMock(return_value={"participants": 0}),
        approve_all_present=AsyncMock(return_value={"participants": 0}),
    )
    cog = SimpleNamespace(
        lock_course_call=AsyncMock(side_effect=slow_voice),
        unlock_course_call=AsyncMock(side_effect=slow_voice),
        schedule_course_surface_refresh=Mock(),
    )
    bot = SimpleNamespace(
        services=SimpleNamespace(
            database=SimpleNamespace(fetchone=AsyncMock(return_value={"voice_channel_id": 55})),
            course_system=course_system,
        ),
        get_cog=lambda _name: cog,
    )
    monkeypatch.setattr(
        training_commands,
        "require_course_operator",
        AsyncMock(return_value=SimpleNamespace(id=321)),
    )
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    interaction = SimpleNamespace(
        guild=SimpleNamespace(id=123, get_channel=lambda _channel_id: channel),
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(
            send=AsyncMock(side_effect=lambda *_args, **_kwargs: feedback_sent.set())
        ),
    )
    row = _class_management_row(
        status="IN_PROGRESS" if action_id != "course.class.start" else "SCHEDULED"
    )
    view = training_commands.CourseClassActionsView(
        801, class_row=row, actor_discord_id=321, is_admin=False
    )

    task = asyncio.create_task(view._action_items[action_id].callback(interaction))
    try:
        await asyncio.wait_for(access_started.wait(), timeout=0.2)
        await asyncio.wait_for(feedback_sent.wait(), timeout=0.1)
        assert not release_access.is_set()
    finally:
        release_access.set()
        await task


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "action_id", ("course.class.start", "course.class.finish", "course.class.approve_present")
)
async def test_course_state_is_projected_and_voice_failure_is_reported(monkeypatch, action_id):
    class FakeVoiceChannel:
        members = []

    channel = FakeVoiceChannel()
    monkeypatch.setattr(training_commands.discord, "VoiceChannel", FakeVoiceChannel)
    voice_error = discord.HTTPException(
        SimpleNamespace(status=403, reason="Forbidden", headers={}), "missing permission"
    )
    course_system = SimpleNamespace(
        start_class=AsyncMock(),
        finalize_class=AsyncMock(return_value={"participants": 0}),
        approve_all_present=AsyncMock(return_value={"participants": 0}),
    )
    cog = SimpleNamespace(
        lock_course_call=AsyncMock(side_effect=voice_error),
        unlock_course_call=AsyncMock(side_effect=voice_error),
        schedule_course_surface_refresh=Mock(),
    )
    bot = SimpleNamespace(
        services=SimpleNamespace(
            database=SimpleNamespace(fetchone=AsyncMock(return_value={"voice_channel_id": 55})),
            course_system=course_system,
        ),
        get_cog=lambda _name: cog,
    )
    monkeypatch.setattr(
        training_commands,
        "require_course_operator",
        AsyncMock(return_value=SimpleNamespace(id=321)),
    )
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    interaction = SimpleNamespace(
        guild=SimpleNamespace(id=123, get_channel=lambda _channel_id: channel),
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )
    view = training_commands.CourseClassActionsView(
        801,
        class_row=_class_management_row(
            status="SCHEDULED" if action_id == "course.class.start" else "IN_PROGRESS"
        ),
        actor_discord_id=321,
        is_admin=False,
    )

    await view._action_items[action_id].callback(interaction)

    assert "não foi" in interaction.followup.send.await_args.args[0].lower()
    cog.schedule_course_surface_refresh.assert_called_once_with(interaction.guild, class_id=801)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "action_id",
    (
        "course.class.reschedule",
        "course.class.cancel",
        "course.class.release_entry",
    ),
)
async def test_course_modal_actions_open_immediately_and_revalidate_on_submit(
    monkeypatch, action_id
):
    require_operator = AsyncMock(
        side_effect=AssertionError("modal launcher must not wait for database permission checks")
    )
    monkeypatch.setattr(training_commands, "require_course_operator", require_operator)
    interaction = SimpleNamespace(response=SimpleNamespace(send_modal=AsyncMock()))
    view = training_commands.CourseClassActionsView(
        801,
        class_row=_class_management_row(),
        actor_discord_id=321,
        is_admin=False,
    )

    await view._action_items[action_id].callback(interaction)

    interaction.response.send_modal.assert_awaited_once()
    require_operator.assert_not_awaited()


@pytest.mark.asyncio
async def test_manage_course_opens_active_catalog_without_operational_class(monkeypatch):
    courses = [
        {
            "id": 71,
            "name": "Operador de Choque",
            "enrollment_status": "OPEN",
        }
    ]
    course_system = SimpleNamespace(
        classes=AsyncMock(return_value=[]),
        clock=lambda: 1_700_000_000_000,
        instruction_courses=AsyncMock(return_value=courses),
    )
    bot = SimpleNamespace(services=SimpleNamespace(course_system=course_system))
    monkeypatch.setattr(training_commands, "require_member", AsyncMock())
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    interaction = SimpleNamespace(
        guild=SimpleNamespace(id=123),
        response=SimpleNamespace(send_message=AsyncMock()),
    )
    manage_button = next(
        item
        for item in CourseInstructorCentralView().children
        if item.custom_id == "course.central.manage"
    )

    await manage_button.callback(interaction)

    course_system.instruction_courses.assert_awaited_once_with(123)
    call = interaction.response.send_message.await_args
    assert call.args == ("Selecione o curso que deseja gerenciar:",)
    assert call.kwargs["ephemeral"] is True
    assert call.kwargs["view"].children[0].custom_id == "course.central.manage.select"


@pytest.mark.asyncio
async def test_manage_course_selection_explains_when_course_has_no_operational_class(monkeypatch):
    courses = [{"id": 71, "name": "Operador de Choque", "enrollment_status": "OPEN"}]
    course_system = SimpleNamespace(
        manageable_classes=AsyncMock(return_value=[]),
        instruction_courses=AsyncMock(return_value=courses),
    )
    bot = SimpleNamespace(
        config=SimpleNamespace(branding=Branding()),
        services=SimpleNamespace(course_system=course_system),
    )
    monkeypatch.setattr(training_commands, "require_member", AsyncMock())
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    response = SimpleNamespace(edit_message=AsyncMock())
    interaction = SimpleNamespace(guild=SimpleNamespace(id=123), response=response)
    view = training_commands.CourseManagementCourseView(courses)
    course_select = view.children[0]
    course_select._values = ["71"]

    await course_select.callback(interaction)

    course_system.manageable_classes.assert_awaited_once_with(123, course_id=71)
    call = response.edit_message.await_args
    assert call.kwargs["view"] is None
    assert "curso ativo, sem turma operacional vinculada" in call.kwargs["embed"].description
    assert "Nenhuma turma operacional encontrada" not in call.kwargs["embed"].description


@pytest.mark.asyncio
async def test_manage_course_selection_keeps_operational_class_actions(monkeypatch):
    courses = [{"id": 71, "name": "Operador de Choque", "enrollment_status": "OPEN"}]
    classes = [
        {
            "id": 801,
            "course_id": 71,
            "course_name": "Operador de Choque",
            "status": "SCHEDULED",
            "primary_instructor_id": 31,
            "auxiliary_instructor_id": None,
        },
        {
            "id": 802,
            "course_id": 72,
            "course_name": "Outro curso",
            "status": "SCHEDULED",
            "primary_instructor_id": 32,
            "auxiliary_instructor_id": None,
        },
    ]
    course_system = SimpleNamespace(
        manageable_classes=AsyncMock(return_value=classes[:1]),
    )
    bot = SimpleNamespace(services=SimpleNamespace(course_system=course_system))
    monkeypatch.setattr(training_commands, "require_member", AsyncMock())
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    response = SimpleNamespace(edit_message=AsyncMock())
    interaction = SimpleNamespace(guild=SimpleNamespace(id=123), response=response)
    course_select = training_commands.CourseManagementCourseView(courses).children[0]
    course_select._values = ["71"]

    await course_select.callback(interaction)

    call = response.edit_message.await_args
    class_select = call.kwargs["view"].children[0]
    assert call.kwargs["content"] == "Selecione a turma para gerenciar:"
    assert [option.value for option in class_select.options] == ["801"]


@pytest.mark.asyncio
async def test_member_leave_deactivates_manual_instructor_and_refreshes_surfaces(monkeypatch):
    monkeypatch.setattr(
        training_commands, "source_cutover_is_read_only", AsyncMock(return_value=False)
    )
    database = SimpleNamespace(
        fetchone=AsyncMock(return_value={"id": 44}),
        fetchall=AsyncMock(return_value=[{"id": 801}]),
    )
    course_system = SimpleNamespace(deactivate_instructor=AsyncMock(), clock=lambda: 2_000_000)
    services = SimpleNamespace(database=database, course_system=course_system)
    cog = SimpleNamespace(
        bot=SimpleNamespace(check_mode=False, user=SimpleNamespace(id=900)),
        services=services,
        schedule_course_surface_refresh=Mock(),
    )
    member = SimpleNamespace(id=321, guild=SimpleNamespace(id=123))

    await TrainingCommands.on_member_remove(cog, member)

    database.fetchone.assert_awaited_once_with(
        "SELECT id FROM course_instructor_profiles WHERE guild_id=? AND discord_id=? AND active=1",
        (123, 321),
    )
    course_system.deactivate_instructor.assert_awaited_once_with(
        123,
        44,
        900,
        reason="Saída automática do servidor Discord",
    )
    cog.schedule_course_surface_refresh.assert_called_once_with(member.guild, class_id=801)


@pytest.mark.asyncio
async def test_member_leave_ignores_non_instructor_and_is_idempotent(monkeypatch):
    monkeypatch.setattr(
        training_commands, "source_cutover_is_read_only", AsyncMock(return_value=False)
    )
    database = SimpleNamespace(fetchone=AsyncMock(return_value=None))
    course_system = SimpleNamespace(deactivate_instructor=AsyncMock())
    cog = SimpleNamespace(
        bot=SimpleNamespace(check_mode=False, user=SimpleNamespace(id=900)),
        services=SimpleNamespace(database=database, course_system=course_system),
        schedule_course_surface_refresh=Mock(),
    )
    member = SimpleNamespace(id=321, guild=SimpleNamespace(id=123))

    await TrainingCommands.on_member_remove(cog, member)
    await TrainingCommands.on_member_remove(cog, member)

    assert database.fetchone.await_count == 2
    course_system.deactivate_instructor.assert_not_awaited()
    cog.schedule_course_surface_refresh.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("view_factory", "service_method", "expected_message"),
    (
        (
            lambda: training_commands.SubstituteCourseView(
                801,
                [{"id": 44, "display_name": "Novo instrutor", "priority": 1}],
                expected_version=7,
            ),
            "assign_substitute",
            "Instrutor substituto atribuído.",
        ),
        (
            lambda: training_commands.AuxiliaryInstructorView(
                801,
                [{"id": 45, "display_name": "Novo auxiliar", "priority": 1}],
                expected_version=7,
            ),
            "assign_auxiliary",
            "Auxiliar atualizado e aguardando confirmação.",
        ),
    ),
)
async def test_staff_replacement_acknowledges_before_database_and_surface_refresh(
    monkeypatch, view_factory, service_method, expected_message
):
    events: list[str] = []

    async def defer(**_kwargs):
        events.append("defer")

    async def require_operator(_interaction, _class_id):
        events.append("permission")
        return SimpleNamespace(id=900)

    async def assign(*_args, **_kwargs):
        events.append("assign")

    def schedule(_guild, *, class_id):
        assert class_id == 801
        events.append("refresh_scheduled")

    async def send(message, **_kwargs):
        events.append("followup")
        assert message == expected_message

    course_system = SimpleNamespace(**{service_method: AsyncMock(side_effect=assign)})
    cog = SimpleNamespace(schedule_course_surface_refresh=Mock(side_effect=schedule))
    bot = SimpleNamespace(
        services=SimpleNamespace(course_system=course_system),
        get_cog=lambda _name: cog,
    )
    monkeypatch.setattr(training_commands, "require_course_operator", require_operator)
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    interaction = SimpleNamespace(
        guild=SimpleNamespace(id=123),
        response=SimpleNamespace(defer=AsyncMock(side_effect=defer)),
        followup=SimpleNamespace(send=AsyncMock(side_effect=send)),
    )
    select = view_factory().children[0]
    select._values = ["44" if service_method == "assign_substitute" else "45"]

    await select.callback(interaction)

    assert events == ["defer", "permission", "assign", "followup", "refresh_scheduled"]
    if service_method == "assign_auxiliary":
        course_system.assign_auxiliary.assert_awaited_once_with(
            123, 801, 45, 900, replace_existing=True, expected_version=7
        )
    else:
        course_system.assign_substitute.assert_awaited_once_with(
            123, 801, 44, 900, expected_version=7
        )


@pytest.mark.asyncio
async def test_course_staff_release_confirms_before_refresh(monkeypatch):
    events: list[str] = []
    guild = SimpleNamespace(id=123)
    service = SimpleNamespace(
        release_class_staff_role=AsyncMock(return_value={"status": "RELEASED"})
    )
    cog = SimpleNamespace(
        schedule_course_surface_refresh=Mock(
            side_effect=lambda *_args, **_kwargs: events.append("refresh_scheduled")
        )
    )
    bot = SimpleNamespace(
        services=SimpleNamespace(course_system=service), get_cog=lambda _name: cog
    )
    monkeypatch.setattr(
        training_commands, "require_member", AsyncMock(return_value=SimpleNamespace(id=321))
    )
    monkeypatch.setattr(
        training_commands,
        "require_course_operator",
        AsyncMock(return_value=SimpleNamespace(id=321)),
    )
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    interaction = SimpleNamespace(
        guild=guild,
        response=SimpleNamespace(is_done=lambda: False, defer=AsyncMock()),
        followup=SimpleNamespace(
            send=AsyncMock(side_effect=lambda *_args, **_kwargs: events.append("confirmed"))
        ),
    )
    view = training_commands.CourseClassActionsView(
        801, class_row=_class_management_row(), actor_discord_id=321, is_admin=False
    )

    await view.release_staff_role(interaction, role="PRIMARY", target_discord_id=321)

    assert events == ["confirmed", "refresh_scheduled"]
    cog.schedule_course_surface_refresh.assert_called_once_with(guild, class_id=801)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "modal_factory,service_method",
    [
        (lambda: training_commands.RescheduleCourseModal(801), "reschedule_class"),
        (lambda: training_commands.CancelCourseModal(801), "cancel_class"),
    ],
)
async def test_course_modal_confirms_before_refresh(monkeypatch, modal_factory, service_method):
    events: list[str] = []
    guild = SimpleNamespace(id=123)
    service = SimpleNamespace(**{service_method: AsyncMock()})
    database = SimpleNamespace(fetchone=AsyncMock(return_value={"version": 7}))
    cog = SimpleNamespace(
        unlock_course_call=AsyncMock(),
        schedule_course_surface_refresh=Mock(
            side_effect=lambda *_args, **_kwargs: events.append("refresh_scheduled")
        ),
    )
    bot = SimpleNamespace(
        services=SimpleNamespace(course_system=service, database=database),
        get_cog=lambda _name: cog,
    )
    monkeypatch.setattr(
        training_commands,
        "require_course_operator",
        AsyncMock(return_value=SimpleNamespace(id=321)),
    )
    monkeypatch.setattr(
        training_commands, "parse_course_datetime", AsyncMock(return_value=2_000_000)
    )
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    interaction = SimpleNamespace(
        guild=guild,
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(
            send=AsyncMock(side_effect=lambda *_args, **_kwargs: events.append("confirmed"))
        ),
    )

    await modal_factory().on_submit(interaction)

    assert events == (
        ["confirmed", "confirmed", "refresh_scheduled"]
        if service_method == "cancel_class"
        else ["confirmed", "refresh_scheduled"]
    )
    service.__dict__[service_method].assert_awaited_once()
    cog.schedule_course_surface_refresh.assert_called_once_with(guild, class_id=801)
    assert "avisos em processamento" in interaction.followup.send.await_args.args[0].lower()


@pytest.mark.asyncio
async def test_cancel_course_reports_state_before_slow_voice_unlock(monkeypatch):
    unlock_started = asyncio.Event()
    release_unlock = asyncio.Event()
    feedback_sent = asyncio.Event()

    async def slow_unlock(*_args):
        unlock_started.set()
        await release_unlock.wait()

    service = SimpleNamespace(cancel_class=AsyncMock())
    cog = SimpleNamespace(
        unlock_course_call=AsyncMock(side_effect=slow_unlock),
        schedule_course_surface_refresh=Mock(),
    )
    bot = SimpleNamespace(
        services=SimpleNamespace(course_system=service), get_cog=lambda _name: cog
    )
    monkeypatch.setattr(
        training_commands,
        "require_course_operator",
        AsyncMock(return_value=SimpleNamespace(id=321)),
    )
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    interaction = SimpleNamespace(
        guild=SimpleNamespace(id=123),
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(
            send=AsyncMock(side_effect=lambda *_args, **_kwargs: feedback_sent.set())
        ),
    )
    modal = training_commands.CancelCourseModal(801)

    task = asyncio.create_task(modal.on_submit(interaction))
    try:
        await asyncio.wait_for(unlock_started.wait(), timeout=0.2)
        await asyncio.wait_for(feedback_sent.wait(), timeout=0.1)
        assert not release_unlock.is_set()
    finally:
        release_unlock.set()
        await task


@pytest.mark.asyncio
async def test_cancel_course_reports_failed_voice_unlock_without_losing_class_projection(
    monkeypatch,
):
    voice_error = discord.HTTPException(
        SimpleNamespace(status=403, reason="Forbidden", headers={}), "missing permission"
    )
    service = SimpleNamespace(cancel_class=AsyncMock())
    cog = SimpleNamespace(
        unlock_course_call=AsyncMock(side_effect=voice_error),
        schedule_course_surface_refresh=Mock(),
    )
    bot = SimpleNamespace(
        services=SimpleNamespace(course_system=service), get_cog=lambda _name: cog
    )
    monkeypatch.setattr(
        training_commands,
        "require_course_operator",
        AsyncMock(return_value=SimpleNamespace(id=321)),
    )
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    interaction = SimpleNamespace(
        guild=SimpleNamespace(id=123),
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )

    await training_commands.CancelCourseModal(801).on_submit(interaction)

    assert "não foi liberada" in interaction.followup.send.await_args.args[0].lower()
    cog.schedule_course_surface_refresh.assert_called_once_with(interaction.guild, class_id=801)


@pytest.mark.asyncio
async def test_exceptional_course_entry_reports_saved_permission_before_discord_acl(monkeypatch):
    acl_started = asyncio.Event()
    release_acl = asyncio.Event()
    feedback_sent = asyncio.Event()

    async def slow_acl(*_args, **_kwargs):
        acl_started.set()
        await release_acl.wait()

    class FakeVoiceChannel:
        def __init__(self):
            self.set_permissions = AsyncMock(side_effect=slow_acl)

    channel = FakeVoiceChannel()
    monkeypatch.setattr(training_commands.discord, "VoiceChannel", FakeVoiceChannel)
    guild = SimpleNamespace(
        id=123,
        get_member=lambda _member_id: SimpleNamespace(id=321),
        get_channel=lambda _channel_id: channel,
    )
    course_system = SimpleNamespace(release_call_exception=AsyncMock())
    bot = SimpleNamespace(
        services=SimpleNamespace(
            database=SimpleNamespace(fetchone=AsyncMock(return_value={"voice_channel_id": 55})),
            course_system=course_system,
        )
    )
    monkeypatch.setattr(
        training_commands,
        "require_course_operator",
        AsyncMock(return_value=SimpleNamespace(id=900)),
    )
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    interaction = SimpleNamespace(
        guild=guild,
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(
            send=AsyncMock(side_effect=lambda *_args, **_kwargs: feedback_sent.set())
        ),
    )
    modal = training_commands.CallExceptionModal(801)
    modal.discord_id._value = "321"
    modal.reason._value = "Autorização operacional"

    task = asyncio.create_task(modal.on_submit(interaction))
    try:
        await asyncio.wait_for(acl_started.wait(), timeout=0.2)
        await asyncio.wait_for(feedback_sent.wait(), timeout=0.1)
        assert not release_acl.is_set()
    finally:
        release_acl.set()
        await task


@pytest.mark.asyncio
async def test_exceptional_entry_does_not_claim_voice_access_when_channel_is_missing(monkeypatch):
    service = SimpleNamespace(release_call_exception=AsyncMock())
    bot = SimpleNamespace(
        services=SimpleNamespace(
            database=SimpleNamespace(fetchone=AsyncMock(return_value={"voice_channel_id": 55})),
            course_system=service,
        )
    )
    monkeypatch.setattr(
        training_commands,
        "require_course_operator",
        AsyncMock(return_value=SimpleNamespace(id=900)),
    )
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    interaction = SimpleNamespace(
        guild=SimpleNamespace(
            id=123, get_member=lambda _member_id: None, get_channel=lambda _channel_id: None
        ),
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )
    modal = training_commands.CallExceptionModal(801)
    modal.discord_id._value = "321"
    modal.reason._value = "Autorização operacional"

    await modal.on_submit(interaction)

    assert "não foi aplicada" in interaction.followup.send.await_args.args[0].lower()
    service.release_call_exception.assert_awaited_once()


@pytest.mark.asyncio
async def test_exceptional_entry_reports_acl_failure_after_registration(monkeypatch):
    voice_error = discord.HTTPException(
        SimpleNamespace(status=403, reason="Forbidden", headers={}), "missing permission"
    )

    class FakeVoiceChannel:
        def __init__(self):
            self.set_permissions = AsyncMock(side_effect=voice_error)

    channel = FakeVoiceChannel()
    monkeypatch.setattr(training_commands.discord, "VoiceChannel", FakeVoiceChannel)
    service = SimpleNamespace(release_call_exception=AsyncMock())
    bot = SimpleNamespace(
        services=SimpleNamespace(
            database=SimpleNamespace(fetchone=AsyncMock(return_value={"voice_channel_id": 55})),
            course_system=service,
        )
    )
    monkeypatch.setattr(
        training_commands,
        "require_course_operator",
        AsyncMock(return_value=SimpleNamespace(id=900)),
    )
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    interaction = SimpleNamespace(
        guild=SimpleNamespace(
            id=123,
            get_member=lambda _member_id: SimpleNamespace(id=321),
            get_channel=lambda _channel_id: channel,
        ),
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )
    modal = training_commands.CallExceptionModal(801)
    modal.discord_id._value = "321"
    modal.reason._value = "Autorização operacional"

    await modal.on_submit(interaction)

    assert "não foi aplicada" in interaction.followup.send.await_args.args[0].lower()
    service.release_call_exception.assert_awaited_once()


@pytest.mark.asyncio
async def test_substitute_confirmation_does_not_wait_for_discord_panel_refresh(monkeypatch):
    refresh_started = asyncio.Event()
    release_refresh = asyncio.Event()
    confirmation_sent = asyncio.Event()

    async def slow_refresh(_guild, *, class_ids=None):
        refresh_started.set()
        await release_refresh.wait()

    async def send_confirmation(_message, **_kwargs):
        confirmation_sent.set()

    course_system = SimpleNamespace(assign_substitute=AsyncMock())
    queue = training_commands.CourseSurfaceRefreshQueue(slow_refresh)
    cog = SimpleNamespace(schedule_course_surface_refresh=queue.schedule)
    bot = SimpleNamespace(
        services=SimpleNamespace(course_system=course_system),
        get_cog=lambda _name: cog,
    )
    monkeypatch.setattr(
        training_commands,
        "require_course_operator",
        AsyncMock(return_value=SimpleNamespace(id=900)),
    )
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    interaction = SimpleNamespace(
        guild=SimpleNamespace(id=123),
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock(side_effect=send_confirmation)),
    )
    select = training_commands.SubstituteCourseView(
        801, [{"id": 44, "display_name": "Novo instrutor", "priority": 1}], expected_version=7
    ).children[0]
    select._values = ["44"]

    task = asyncio.create_task(select.callback(interaction))
    try:
        await asyncio.wait_for(confirmation_sent.wait(), timeout=0.1)
        assert course_system.assign_substitute.await_count == 1
        assert not release_refresh.is_set()
        await asyncio.wait_for(task, timeout=0.1)
    finally:
        release_refresh.set()
        if not task.done():
            await task
        await queue.close()


@pytest.mark.asyncio
async def test_course_surface_queue_batches_changed_classes_and_does_not_replay_all_cards():
    observed: list[tuple[int, ...] | None] = []
    complete = asyncio.Event()

    async def refresh(_guild, *, class_ids=None):
        observed.append(class_ids)
        complete.set()

    queue = training_commands.CourseSurfaceRefreshQueue(refresh)
    guild = SimpleNamespace(id=123)
    try:
        queue.schedule(guild, class_id=801)
        queue.schedule(guild, class_id=802)
        await asyncio.wait_for(complete.wait(), timeout=0.2)
        assert observed == [(801, 802)]
    finally:
        await queue.close()


@pytest.mark.asyncio
async def test_course_staff_change_refreshes_hub_without_fetching_every_old_class_card():
    observed: list[tuple[int, ...] | None] = []
    complete = asyncio.Event()

    async def refresh(_guild, *, class_ids=None):
        observed.append(class_ids)
        complete.set()

    queue = training_commands.CourseSurfaceRefreshQueue(refresh)
    try:
        queue.schedule(SimpleNamespace(id=123))
        await asyncio.wait_for(complete.wait(), timeout=0.2)
        assert observed == [()]
    finally:
        await queue.close()


@pytest.mark.asyncio
async def test_staff_removal_refreshes_only_future_classes_and_live_auxiliary_assignment():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute(
        "CREATE TABLE course_classes(id INTEGER, guild_id INTEGER, scheduled_at INTEGER, status TEXT, primary_instructor_id INTEGER, auxiliary_instructor_id INTEGER)"
    )
    connection.execute(
        "CREATE TABLE course_class_auxiliaries(class_id INTEGER, instructor_id INTEGER)"
    )
    connection.executemany(
        "INSERT INTO course_classes VALUES(?,?,?,?,?,?)",
        [
            (801, 123, 2_100_000, "SCHEDULED", 41, None),
            (802, 123, 1_900_000, "IN_PROGRESS", 42, None),
            (803, 123, 1_900_000, "COMPLETED", 41, None),
            (804, 123, 1_900_000, "SCHEDULED", 41, None),
            (805, 123, 2_100_000, "SCHEDULED", 42, None),
        ],
    )
    connection.execute("INSERT INTO course_class_auxiliaries VALUES(802,41)")

    class InMemoryDatabase:
        async def fetchall(self, sql, params):
            return connection.execute(sql, params).fetchall()

    try:
        ids = await training_commands.affected_course_class_ids(
            InMemoryDatabase(), 123, 41, 2_000_000
        )
        assert ids == (801, 802)
    finally:
        connection.close()


@pytest.mark.asyncio
async def test_course_surface_queue_retries_transient_discord_throttle_without_replaying_other_classes():
    attempts: list[tuple[int, ...]] = []
    complete = asyncio.Event()

    async def refresh(_guild, *, class_ids=None):
        attempts.append(class_ids)
        if len(attempts) == 1:
            raise discord.HTTPException(
                SimpleNamespace(status=429, reason="Too Many Requests", headers={}),
                "rate limited",
            )
        complete.set()

    queue = training_commands.CourseSurfaceRefreshQueue(refresh, retry_delay_seconds=0.01)
    try:
        queue.schedule(SimpleNamespace(id=123), class_id=801)
        await asyncio.wait_for(complete.wait(), timeout=0.3)
        assert attempts == [(801,), (801,)]
    finally:
        await queue.close()


@pytest.mark.asyncio
async def test_instructor_agenda_confirmation_updates_only_assigned_class_after_feedback(
    monkeypatch,
):
    events: list[str] = []
    guild = SimpleNamespace(id=123)
    service = SimpleNamespace(
        clock=lambda: 2_000_000,
        classes=AsyncMock(
            return_value=[{"id": 801, "primary_instructor_id": 41, "auxiliary_instructor_id": None}]
        ),
        confirm_instructor=AsyncMock(),
    )
    cog = SimpleNamespace(
        schedule_course_surface_refresh=Mock(
            side_effect=lambda *_args, **_kwargs: events.append("refresh_scheduled")
        )
    )
    bot = SimpleNamespace(
        services=SimpleNamespace(
            database=SimpleNamespace(fetchone=AsyncMock(return_value={"id": 41})),
            course_system=service,
        ),
        get_cog=lambda _name: cog,
    )
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    interaction = SimpleNamespace(
        guild=guild,
        user=SimpleNamespace(id=321),
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(
            send=AsyncMock(side_effect=lambda *_args, **_kwargs: events.append("confirmed"))
        ),
    )

    await training_commands.InstructorAgendaView(guild_id=123)._respond(
        interaction, available=True, reason=""
    )

    assert events == ["confirmed", "refresh_scheduled"]
    cog.schedule_course_surface_refresh.assert_called_once_with(guild, class_id=801)
    service.confirm_instructor.assert_awaited_once()


@pytest.mark.asyncio
async def test_targeted_course_refresh_updates_only_changed_class_before_hub():
    guild = SimpleNamespace(id=123)
    instructor_channel = SimpleNamespace(id=456)
    events: list[str] = []

    async def publish_class(_guild, class_id):
        events.append(f"class:{class_id}")

    async def publish_hub(*_args):
        events.append("hub")

    cog = SimpleNamespace(
        publish_course_class_message=AsyncMock(side_effect=publish_class),
        reconcile_course_class_messages=AsyncMock(),
        _configured_surface=AsyncMock(return_value=instructor_channel),
        publish_instructor_course_panel=AsyncMock(side_effect=publish_hub),
        publish_instructor_roster_panel=AsyncMock(),
        dispatch_course_notifications=AsyncMock(),
    )

    await TrainingCommands.refresh_course_surfaces(cog, guild, class_ids=(801, 802))

    assert events == ["class:801", "class:802", "hub"]
    cog.reconcile_course_class_messages.assert_not_awaited()


@pytest.mark.asyncio
async def test_one_rate_limited_class_card_does_not_block_other_cards_or_notifications():
    guild = SimpleNamespace(id=123)
    events: list[str] = []

    async def publish_class(_guild, class_id):
        events.append(f"class:{class_id}")
        if class_id == 801:
            raise discord.HTTPException(
                SimpleNamespace(status=429, reason="Too Many Requests", headers={}),
                "rate limited",
            )

    cog = SimpleNamespace(
        publish_course_class_message=AsyncMock(side_effect=publish_class),
        _configured_surface=AsyncMock(return_value=SimpleNamespace(id=456)),
        publish_instructor_course_panel=AsyncMock(side_effect=lambda *_args: events.append("hub")),
        publish_instructor_roster_panel=AsyncMock(
            side_effect=lambda *_args: events.append("roster")
        ),
        dispatch_course_notifications=AsyncMock(
            side_effect=lambda *_args: events.append("notifications")
        ),
    )

    with pytest.raises(discord.HTTPException):
        await TrainingCommands.refresh_course_surfaces(cog, guild, class_ids=(801, 802))

    assert events == ["class:801", "class:802", "hub", "roster", "notifications"]


@pytest.mark.asyncio
async def test_course_team_removal_acknowledges_before_mutation_and_refresh(monkeypatch):
    events: list[str] = []

    async def require_admin(_interaction):
        events.append("permission")
        return SimpleNamespace(id=900)

    async def deactivate(*_args, **_kwargs):
        events.append("deactivate")

    def schedule(_guild, *, class_id):
        assert class_id == 801
        events.append("refresh_scheduled")

    async def send(_message, **_kwargs):
        events.append("followup")

    selected = SimpleNamespace(id=321, mention="<@321>")
    guild = SimpleNamespace(id=123, get_member=lambda _member_id: None, roles=[])
    course_system = SimpleNamespace(
        deactivate_instructor=AsyncMock(side_effect=deactivate),
        clock=lambda: 2_000_000,
    )
    database = SimpleNamespace(
        fetchone=AsyncMock(return_value={"id": 44}),
        fetchall=AsyncMock(return_value=[{"id": 801}]),
    )
    cog = SimpleNamespace(schedule_course_surface_refresh=Mock(side_effect=schedule))
    bot = SimpleNamespace(
        services=SimpleNamespace(database=database, course_system=course_system),
        get_cog=lambda _name: cog,
    )
    monkeypatch.setattr(training_commands, "require_training_admin", require_admin)
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    interaction = SimpleNamespace(
        guild=guild,
        response=SimpleNamespace(
            defer=AsyncMock(side_effect=lambda **_kwargs: events.append("defer")),
            send_message=AsyncMock(side_effect=send),
        ),
        followup=SimpleNamespace(send=AsyncMock(side_effect=send)),
    )
    select = training_commands.InstructorDeactivationView().children[0]
    select._values = [selected]

    await select.callback(interaction)

    assert events == ["defer", "permission", "deactivate", "followup", "refresh_scheduled"]
    course_system.deactivate_instructor.assert_awaited_once_with(
        123, 44, 900, reason="Removido pela Central do Instrutor."
    )


@pytest.mark.asyncio
async def test_course_team_selection_reports_saved_profile_before_role_sync(monkeypatch):
    roles_started = asyncio.Event()
    release_roles = asyncio.Event()
    first_feedback = asyncio.Event()

    async def slow_roles(_guild):
        roles_started.set()
        await release_roles.wait()

    async def send_feedback(*_args, **_kwargs):
        first_feedback.set()

    guild = SimpleNamespace(id=123, roles=[])
    member = SimpleNamespace(id=321, display_name="Instrutor", mention="<@321>", roles=[])
    course_system = SimpleNamespace(
        upsert_instructor=AsyncMock(return_value={"id": 41}),
        set_instructor_course_selections=AsyncMock(),
    )
    cog = SimpleNamespace(
        ensure_course_roles=AsyncMock(side_effect=slow_roles),
        sync_course_staff_roles=AsyncMock(return_value="Cargos atualizados."),
        schedule_course_surface_refresh=Mock(),
    )
    bot = SimpleNamespace(
        config=SimpleNamespace(branding=Branding()),
        services=SimpleNamespace(
            database=SimpleNamespace(fetchone=AsyncMock(return_value=None)),
            course_system=course_system,
        ),
        get_cog=lambda _name: cog,
    )
    monkeypatch.setattr(
        training_commands, "require_training_admin", AsyncMock(return_value=SimpleNamespace(id=900))
    )
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    interaction = SimpleNamespace(
        guild=guild,
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock(side_effect=send_feedback)),
    )
    view = training_commands.InstructorCourseRegistrationView(
        member=member, courses=[{"id": 71, "name": "P1"}], auxiliary_only=False
    )
    select = next(
        item for item in view.children if isinstance(item, training_commands.InstructorCourseSelect)
    )
    select._values = ["71"]

    task = asyncio.create_task(select.callback(interaction))
    try:
        await asyncio.wait_for(roles_started.wait(), timeout=0.2)
        await asyncio.wait_for(first_feedback.wait(), timeout=0.1)
        assert course_system.set_instructor_course_selections.await_count == 1
        assert not release_roles.is_set()
    finally:
        release_roles.set()
        await task


@pytest.mark.asyncio
async def test_clear_course_selections_uses_instructor_select_not_clear_button(monkeypatch):
    guild = SimpleNamespace(id=123)
    member = SimpleNamespace(id=321, roles=[])
    service = SimpleNamespace(set_instructor_course_selections=AsyncMock())
    cog = SimpleNamespace(
        ensure_course_roles=AsyncMock(),
        sync_course_staff_roles=AsyncMock(return_value="Cargos sincronizados"),
        schedule_course_surface_refresh=Mock(),
    )
    bot = SimpleNamespace(
        services=SimpleNamespace(
            database=SimpleNamespace(fetchone=AsyncMock(return_value={"id": 41})),
            course_system=service,
        ),
        get_cog=lambda _name: cog,
    )
    monkeypatch.setattr(
        training_commands, "require_training_admin", AsyncMock(return_value=SimpleNamespace(id=900))
    )
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    interaction = SimpleNamespace(
        guild=guild,
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )
    view = training_commands.InstructorCourseRegistrationView(
        member=member, courses=[{"id": 71, "name": "P1"}], auxiliary_only=False
    )
    clear_button = next(item for item in view.children if item.label == "Limpar seleções")

    await clear_button.callback(interaction)

    service.set_instructor_course_selections.assert_awaited_once_with(123, 900, 41, [])
    assert interaction.followup.send.await_count == 2


@pytest.mark.asyncio
async def test_course_team_registration_acknowledges_before_catalog_lookup(monkeypatch):
    events: list[str] = []

    async def require_admin(_interaction):
        events.append("permission")
        return SimpleNamespace(id=900)

    async def catalog(_guild_id):
        events.append("catalog")
        return [{"id": 71, "name": "Operador de Choque"}]

    async def send(_message, **_kwargs):
        events.append("followup")

    selected = SimpleNamespace(id=321, bot=False)
    member = SimpleNamespace(id=321, bot=False)
    guild = SimpleNamespace(id=123, get_member=lambda _member_id: member)
    bot = SimpleNamespace(
        services=SimpleNamespace(training=SimpleNamespace(catalog=catalog)),
    )
    monkeypatch.setattr(training_commands, "require_training_admin", require_admin)
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    interaction = SimpleNamespace(
        guild=guild,
        response=SimpleNamespace(
            defer=AsyncMock(side_effect=lambda **_kwargs: events.append("defer")),
        ),
        followup=SimpleNamespace(send=AsyncMock(side_effect=send)),
    )
    select = training_commands.InstructorRegistrationSelect(auxiliary_only=False)
    select._values = [selected]

    await select.callback(interaction)

    assert events == ["defer", "permission", "catalog", "followup"]


@pytest.mark.asyncio
async def test_startup_reconciliation_deactivates_profiles_missing_from_complete_guild_cache(
    monkeypatch,
):
    course_system = SimpleNamespace(
        instructors=AsyncMock(
            return_value=[
                {"id": 41, "discord_id": 321},
                {"id": 42, "discord_id": 322},
            ]
        ),
        deactivate_departed_instructors=AsyncMock(return_value=[{"id": 42}]),
    )
    guild = SimpleNamespace(
        id=123,
        chunked=True,
        members=[SimpleNamespace(id=321)],
        member_count=1,
    )
    cog = SimpleNamespace(
        bot=SimpleNamespace(user=SimpleNamespace(id=900)),
        services=SimpleNamespace(course_system=course_system),
    )

    result = await TrainingCommands.reconcile_departed_instructors(cog, guild)

    assert result == [{"id": 42}]
    course_system.deactivate_departed_instructors.assert_awaited_once_with(
        123,
        {321},
        900,
        reason="Membro ausente da lista completa do servidor Discord",
    )


@pytest.mark.asyncio
async def test_departed_reconciliation_skips_destructive_change_when_cache_stays_incomplete():
    course_system = SimpleNamespace(deactivate_departed_instructors=AsyncMock())
    guild = SimpleNamespace(
        id=123,
        chunked=False,
        members=[SimpleNamespace(id=321)],
        member_count=2,
        chunk=AsyncMock(),
    )
    cog = SimpleNamespace(
        bot=SimpleNamespace(user=SimpleNamespace(id=900)),
        services=SimpleNamespace(course_system=course_system),
    )

    result = await TrainingCommands.reconcile_departed_instructors(cog, guild)

    assert result == []
    guild.chunk.assert_awaited_once_with(cache=True)
    course_system.deactivate_departed_instructors.assert_not_awaited()


@pytest.mark.asyncio
async def test_departed_reconciliation_times_out_incomplete_member_chunk(monkeypatch):
    async def never_finishes(*, cache):
        assert cache is True
        await asyncio.Event().wait()

    monkeypatch.setattr(training_commands, "COURSE_MEMBER_CHUNK_TIMEOUT_SECONDS", 0.01)
    course_system = SimpleNamespace(deactivate_departed_instructors=AsyncMock())
    guild = SimpleNamespace(
        id=123,
        chunked=False,
        members=[],
        member_count=1,
        chunk=never_finishes,
    )
    cog = SimpleNamespace(
        bot=SimpleNamespace(user=SimpleNamespace(id=900)),
        services=SimpleNamespace(course_system=course_system),
    )

    result = await TrainingCommands.reconcile_departed_instructors(cog, guild)

    assert result == []
    course_system.deactivate_departed_instructors.assert_not_awaited()


@pytest.mark.asyncio
async def test_instructor_roster_reconciliation_retries_after_transient_failure():
    message = SimpleNamespace(id=701)
    publish = AsyncMock(side_effect=[RuntimeError("Discord indisponível"), message])
    cog = SimpleNamespace(publish_instructor_roster_panel=publish)
    guild = SimpleNamespace(id=123)

    first = await TrainingCommands.reconcile_instructor_roster(cog, guild)
    second = await TrainingCommands.reconcile_instructor_roster(cog, guild)

    assert first is False
    assert second is True
    assert publish.await_count == 2


@pytest.mark.asyncio
async def test_instructor_roster_recreates_deleted_message_and_persists_new_id(monkeypatch):
    class MissingMessage(Exception):
        pass

    class FakeTextChannel:
        def __init__(self) -> None:
            self.id = 700
            self.fetch_message = AsyncMock(side_effect=MissingMessage())
            self.send = AsyncMock(return_value=SimpleNamespace(id=702))

        def history(self, *, limit: int):
            async def empty_history():
                if False:
                    yield None

            return empty_history()

    monkeypatch.setattr(training_commands.discord, "TextChannel", FakeTextChannel)
    monkeypatch.setattr(training_commands.discord, "NotFound", MissingMessage)
    channel = FakeTextChannel()

    async def get_setting(_guild_id, key, default=None):
        if key == "course_instructor_roster_channel_id":
            return channel.id
        if key == "course_instructor_roster_message_id":
            return 701
        return default

    settings = SimpleNamespace(get=AsyncMock(side_effect=get_setting), set=AsyncMock())
    services = SimpleNamespace(
        settings=settings,
        database=SimpleNamespace(fetchall=AsyncMock(return_value=[])),
    )
    bot = SimpleNamespace(
        user=SimpleNamespace(id=900),
        config=SimpleNamespace(branding=Branding()),
    )
    cog = SimpleNamespace(services=services, bot=bot)
    guild = SimpleNamespace(id=123, get_channel=lambda _channel_id: channel)

    recreated = await TrainingCommands.publish_instructor_roster_panel(cog, guild)

    assert recreated.id == 702
    channel.fetch_message.assert_awaited_once_with(701)
    channel.send.assert_awaited_once()
    assert any(
        call.args[:4] == (123, "course_instructor_roster_message_id", 702, 900)
        for call in settings.set.await_args_list
    )


@pytest.mark.asyncio
async def test_startup_reuses_existing_roster_without_sending_or_editing(monkeypatch):
    class FakeTextChannel:
        pass

    monkeypatch.setattr(training_commands.discord, "TextChannel", FakeTextChannel)
    channel = FakeTextChannel()
    channel.id = 700
    message = SimpleNamespace(id=701, edit=AsyncMock())
    channel.fetch_message = AsyncMock(return_value=message)
    channel.send = AsyncMock()

    async def get_setting(_guild_id, key, default=None):
        return {
            "course_instructor_roster_channel_id": channel.id,
            "course_instructor_roster_message_id": message.id,
        }.get(key, default)

    settings = SimpleNamespace(get=AsyncMock(side_effect=get_setting), set=AsyncMock())
    bot = SimpleNamespace(user=SimpleNamespace(id=900), config=SimpleNamespace(branding=Branding()))
    cog = SimpleNamespace(
        bot=bot,
        services=SimpleNamespace(
            settings=settings,
            database=SimpleNamespace(fetchall=AsyncMock(return_value=[])),
        ),
    )
    guild = SimpleNamespace(id=123, get_channel=lambda _channel_id: channel)

    reused = await TrainingCommands.publish_instructor_roster_panel(
        cog, guild, update_existing=False
    )

    assert reused is message
    channel.send.assert_not_awaited()
    message.edit.assert_not_awaited()


@pytest.mark.asyncio
async def test_startup_reuses_existing_catalog_and_course_panel(monkeypatch):
    message = SimpleNamespace(id=701, edit=AsyncMock())
    channel = SimpleNamespace(
        id=700,
        fetch_message=AsyncMock(return_value=message),
        send=AsyncMock(),
    )
    course = {"id": 42, "internal_code": "P1", "name": "P1", "enrollment_status": "OPEN"}
    training = SimpleNamespace(
        catalog=AsyncMock(return_value=[course]),
        course_by_id=AsyncMock(return_value=course),
        clock=lambda: 1_800_000_000_000,
    )
    settings = SimpleNamespace(
        get_panel=AsyncMock(return_value={"channel_id": 700, "message_id": 701}),
        upsert_panel=AsyncMock(),
    )
    database = SimpleNamespace(
        fetchone=AsyncMock(return_value={"channel_id": 700, "message_id": 701}),
        execute=AsyncMock(),
    )
    bot = SimpleNamespace(
        config=SimpleNamespace(branding=Branding()),
        services=SimpleNamespace(training=training),
    )
    cog = SimpleNamespace(
        bot=bot,
        services=SimpleNamespace(settings=settings, training=training, database=database),
        _catalog_lock=asyncio.Lock(),
    )
    guild = SimpleNamespace(id=123)
    monkeypatch.setattr(
        training_commands,
        "build_course_panel_embed",
        AsyncMock(return_value=training_commands.discord.Embed(title="P1")),
    )

    catalog = await TrainingCommands.publish_course_catalog(
        cog, guild, channel, update_existing=False
    )
    panel = await TrainingCommands.publish_course_panel(
        cog, guild, 42, channel, update_existing=False
    )

    assert catalog is message
    assert panel is message
    channel.send.assert_not_awaited()
    message.edit.assert_not_awaited()
    settings.upsert_panel.assert_not_awaited()


@pytest.mark.asyncio
async def test_operational_course_message_retries_after_failure():
    now = int(datetime(2026, 9, 21, 0, tzinfo=ZoneInfo("America/Sao_Paulo")).timestamp() * 1000)
    start, _ = TrainingCommands._week_window(now)
    row = {
        "id": 801,
        "status": "SCHEDULED",
        "scheduled_at": start + DAY_MS,
        "message_id": 701,
    }
    publisher = AsyncMock(side_effect=[RuntimeError("API indisponível"), SimpleNamespace(id=702)])
    settings = SimpleNamespace(
        get=AsyncMock(
            side_effect=lambda _guild_id, key, default=None: (
                "America/Sao_Paulo"
                if key == "timezone"
                else {
                    "week_start": start,
                    "local_day": datetime.fromtimestamp(
                        now / 1000, ZoneInfo("America/Sao_Paulo")
                    ).date().isoformat(),
                    "signature": [{"id": 801, "scheduled_at": start + DAY_MS}],
                }
            )
        ),
        set=AsyncMock(),
    )
    cog = SimpleNamespace(
        bot=SimpleNamespace(user=SimpleNamespace(id=900)),
        services=SimpleNamespace(
            course_system=SimpleNamespace(
                clock=lambda: now,
                classes=AsyncMock(return_value=[row]),
            ),
            settings=settings,
        ),
        publish_course_class_message=publisher,
        _remove_course_messages_outside_week=AsyncMock(return_value=True),
        _week_window=TrainingCommands._week_window,
        _schedule_window=TrainingCommands._schedule_window,
    )
    guild = SimpleNamespace(id=123)

    first = await TrainingCommands.reconcile_course_class_messages(cog, guild)
    second = await TrainingCommands.reconcile_course_class_messages(cog, guild)

    assert first == []
    assert second == [801]
    assert publisher.await_count == 2


@pytest.mark.asyncio
async def test_course_reconciliation_rebuilds_cards_in_chronological_order():
    now = int(datetime(2026, 9, 21, 0, tzinfo=ZoneInfo("America/Sao_Paulo")).timestamp() * 1000)
    start, _ = TrainingCommands._schedule_window(now)
    thursday = {"id": 807, "scheduled_at": start + 3 * DAY_MS, "message_id": None, "status": "SCHEDULED"}
    monday = {"id": 801, "scheduled_at": start + 60_000, "message_id": None, "status": "SCHEDULED"}
    cancelled = {"id": 804, "scheduled_at": start + 3 * DAY_MS, "message_id": 70_804, "status": "CANCELLED"}
    course_system = SimpleNamespace(
        clock=lambda: now,
        classes=AsyncMock(return_value=[thursday, cancelled, monday]),
    )
    settings = SimpleNamespace(
        get=AsyncMock(
            side_effect=lambda _guild_id, key, default=None: (
                "America/Sao_Paulo" if key == "timezone" else {}
            )
        ),
        set=AsyncMock(),
    )
    published: list[int] = []

    async def publish(_guild, class_id, *, update_existing=True):
        published.append(class_id)
        if class_id == 801:
            monday["message_id"] = class_id
        if class_id == 807:
            thursday["message_id"] = class_id
        return SimpleNamespace(id=class_id)

    cog = SimpleNamespace(
        bot=SimpleNamespace(user=SimpleNamespace(id=900)),
        services=SimpleNamespace(course_system=course_system, settings=settings),
        _week_window=TrainingCommands._week_window,
        _schedule_window=TrainingCommands._schedule_window,
        _remove_course_messages_outside_week=AsyncMock(return_value=True),
        _clean_orphan_course_cards=AsyncMock(return_value=0),
        _delete_course_class_message=AsyncMock(return_value=True),
        publish_course_class_message=publish,
    )
    guild = SimpleNamespace(id=123)

    first = await TrainingCommands.reconcile_course_class_messages(
        cog, guild, update_existing=False
    )
    second = await TrainingCommands.reconcile_course_class_messages(
        cog, guild, update_existing=False
    )

    assert first == [801]
    assert second == [801, 807]
    assert published == [801, 807]
    assert course_system.classes.await_count == 2
    assert cog._clean_orphan_course_cards.await_count == 2
    saved = settings.set.await_args.args[2]
    assert [item["id"] for item in saved["signature"]] == [801, 807]


@pytest.mark.asyncio
async def test_course_reconciliation_includes_next_week_within_three_future_days():
    timezone = ZoneInfo("America/Sao_Paulo")
    now = int(datetime(2026, 9, 27, 12, tzinfo=timezone).timestamp() * 1000)
    rows = [
        {"id": class_id, "scheduled_at": int(datetime(2026, 9, day, 19, tzinfo=timezone).timestamp() * 1000),
         "message_id": None, "status": "SCHEDULED"}
        for class_id, day in [(801, 27), (802, 28), (803, 29), (804, 30)]
    ]
    rows.append({
        "id": 805,
        "scheduled_at": int(datetime(2026, 10, 1, 19, tzinfo=timezone).timestamp() * 1000),
        "message_id": None,
        "status": "SCHEDULED",
    })

    async def classes(_guild_id, *, starts_at, ends_at):
        return [row for row in rows if starts_at <= row["scheduled_at"] < ends_at]

    settings = SimpleNamespace(
        get=AsyncMock(side_effect=lambda _guild_id, key, default=None: (
            "America/Sao_Paulo" if key == "timezone" else {}
        )),
        set=AsyncMock(),
    )
    published = []

    async def publish(_guild, class_id, *, update_existing=True):
        published.append(class_id)
        return SimpleNamespace(id=class_id)

    cog = SimpleNamespace(
        bot=SimpleNamespace(user=SimpleNamespace(id=900)),
        services=SimpleNamespace(
            course_system=SimpleNamespace(clock=lambda: now, classes=classes),
            settings=settings,
        ),
        _schedule_window=TrainingCommands._schedule_window,
        _remove_course_messages_outside_week=AsyncMock(return_value=True),
        publish_course_class_message=publish,
    )
    guild = SimpleNamespace(id=123)

    result = await TrainingCommands.reconcile_course_class_messages(cog, guild)

    assert result == [801, 802, 803, 804]
    assert published == [801, 802, 803, 804]
    assert settings.set.await_args.args[2]["signature"] == [
        {"id": row["id"], "scheduled_at": row["scheduled_at"]} for row in rows[:4]
    ]


@pytest.mark.asyncio
async def test_weekly_reconciliation_does_not_delete_current_cards_until_old_cleanup_finishes():
    now = 1_800_000_000_000
    start, _ = TrainingCommands._week_window(now)
    current = {"id": 801, "scheduled_at": start + DAY_MS, "message_id": 70_801}
    settings = SimpleNamespace(
        get=AsyncMock(
            side_effect=lambda _guild_id, key, default=None: (
                "America/Sao_Paulo" if key == "timezone" else {}
            )
        ),
        set=AsyncMock(),
    )
    cleanup = AsyncMock(return_value=False)
    delete = AsyncMock(return_value=True)
    publish = AsyncMock()
    cog = SimpleNamespace(
        bot=SimpleNamespace(user=SimpleNamespace(id=900)),
        services=SimpleNamespace(
            course_system=SimpleNamespace(clock=lambda: now, classes=AsyncMock(return_value=[current])),
            settings=settings,
        ),
        _week_window=TrainingCommands._week_window,
        _schedule_window=TrainingCommands._schedule_window,
        _remove_course_messages_outside_week=cleanup,
        _clean_orphan_course_cards=AsyncMock(return_value=0),
        _delete_course_class_message=delete,
        publish_course_class_message=publish,
    )

    result = await TrainingCommands.reconcile_course_class_messages(
        cog, SimpleNamespace(id=123), update_existing=False
    )

    assert result == []
    cleanup.assert_awaited_once()
    cog._clean_orphan_course_cards.assert_not_awaited()
    delete.assert_not_awaited()
    publish.assert_not_awaited()
    settings.set.assert_not_awaited()


@pytest.mark.asyncio
async def test_weekly_layout_change_preserves_existing_course_cards():
    now = int(datetime(2026, 9, 21, 0, tzinfo=ZoneInfo("America/Sao_Paulo")).timestamp() * 1000)
    start, _ = TrainingCommands._week_window(now)
    current = {"id": 801, "scheduled_at": start + DAY_MS, "message_id": 70_801, "status": "SCHEDULED"}
    cancelled = {"id": 804, "scheduled_at": start + 3 * DAY_MS, "message_id": 70_804, "status": "CANCELLED"}
    settings = SimpleNamespace(
        get=AsyncMock(
            side_effect=lambda _guild_id, key, default=None: (
                "America/Sao_Paulo" if key == "timezone" else {}
            )
        ),
        set=AsyncMock(),
    )
    delete = AsyncMock(return_value=True)
    publish = AsyncMock()
    cog = SimpleNamespace(
        bot=SimpleNamespace(user=SimpleNamespace(id=900)),
        services=SimpleNamespace(
            course_system=SimpleNamespace(clock=lambda: now, classes=AsyncMock(return_value=[current, cancelled])),
            settings=settings,
        ),
        _week_window=TrainingCommands._week_window,
        _schedule_window=TrainingCommands._schedule_window,
        _remove_course_messages_outside_week=AsyncMock(return_value=True),
        _clean_orphan_course_cards=AsyncMock(return_value=0),
        _delete_course_class_message=delete,
        publish_course_class_message=publish,
    )

    result = await TrainingCommands.reconcile_course_class_messages(
        cog, SimpleNamespace(id=123), update_existing=False
    )

    assert result == [801]
    cog._clean_orphan_course_cards.assert_awaited_once()
    delete.assert_not_awaited()
    publish.assert_not_awaited()
    assert settings.set.await_args.args[2]["signature"] == [
        {"id": 801, "scheduled_at": current["scheduled_at"]}
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["CANCELLED", "COMPLETED", "IN_PROGRESS"])
async def test_weekly_cleanup_removes_non_available_course_cards(status):
    start = 1_800_000_000_000
    row = {"id": 801, "scheduled_at": start + DAY_MS, "message_id": 8_001, "status": status, "course_active": 1}
    remove = AsyncMock(return_value=True)
    fetchall = AsyncMock(return_value=[row])
    cog = SimpleNamespace(
        services=SimpleNamespace(database=SimpleNamespace(fetchall=fetchall)),
        _delete_course_class_message=remove,
    )

    completed = await TrainingCommands._remove_course_messages_outside_week(
        cog, SimpleNamespace(id=123), start=start, end=start + 7 * DAY_MS,
        now_ms=start, timezone_name="America/Sao_Paulo",
    )

    assert completed is True
    remove.assert_awaited_once()
    assert "LEFT JOIN course_catalog" in fetchall.await_args.args[0]


@pytest.mark.asyncio
async def test_weekly_cleanup_removes_inactive_course_card():
    start = 1_800_000_000_000
    row = {"id": 801, "scheduled_at": start + DAY_MS, "message_id": 8_001, "status": "SCHEDULED", "course_active": 0}
    remove = AsyncMock(return_value=True)
    cog = SimpleNamespace(
        services=SimpleNamespace(database=SimpleNamespace(fetchall=AsyncMock(return_value=[row]))),
        _delete_course_class_message=remove,
    )

    completed = await TrainingCommands._remove_course_messages_outside_week(
        cog, SimpleNamespace(id=123), start=start, end=start + 7 * DAY_MS,
        now_ms=start, timezone_name="America/Sao_Paulo",
    )

    assert completed is True
    remove.assert_awaited_once()


@pytest.mark.asyncio
async def test_bounded_schedule_cleanup_defers_publication_after_one_deletion():
    start = 1_800_000_000_000
    row = {
        "id": 801, "scheduled_at": start + DAY_MS,
        "message_id": 8_001, "status": "CANCELLED", "course_active": 1,
    }
    deleted = []
    async def delete(_guild, _row):
        deleted.append(_row["id"])
        return True
    cog = SimpleNamespace(
        services=SimpleNamespace(database=SimpleNamespace(fetchall=AsyncMock(return_value=[row]))),
        _delete_course_class_message=delete,
    )

    can_publish = await TrainingCommands._remove_course_messages_outside_week(
        cog, SimpleNamespace(id=123), start=start, end=start + 7 * DAY_MS,
        now_ms=start, stop_after_mutation=True,
    )

    assert deleted == [801]
    assert can_publish is False


@pytest.mark.asyncio
async def test_weekly_cleanup_removes_previous_day_course_card():
    now = int(datetime(2026, 9, 23, 12, tzinfo=ZoneInfo("America/Sao_Paulo")).timestamp() * 1000)
    start, end = TrainingCommands._week_window(now)
    row = {"id": 801, "scheduled_at": start + DAY_MS, "message_id": 8_001, "status": "SCHEDULED", "course_active": 1}
    remove = AsyncMock(return_value=True)
    cog = SimpleNamespace(
        services=SimpleNamespace(database=SimpleNamespace(fetchall=AsyncMock(return_value=[row]))),
        _delete_course_class_message=remove,
    )

    completed = await TrainingCommands._remove_course_messages_outside_week(
        cog, SimpleNamespace(id=123), start=start, end=end,
        now_ms=now, timezone_name="America/Sao_Paulo",
    )

    assert completed is True
    remove.assert_awaited_once()


@pytest.mark.asyncio
async def test_cancel_course_removes_its_card_without_waiting_for_periodic_cleanup(monkeypatch):
    guild = SimpleNamespace(id=123)
    interaction = SimpleNamespace(
        guild=guild,
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )
    cog = SimpleNamespace(
        publish_course_class_message=AsyncMock(return_value=None),
        unlock_course_call=AsyncMock(),
        schedule_course_surface_refresh=Mock(),
    )
    cancel = AsyncMock()
    bot = SimpleNamespace(
        services=SimpleNamespace(course_system=SimpleNamespace(cancel_class=cancel)),
        get_cog=lambda _name: cog,
    )
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    monkeypatch.setattr(
        training_commands,
        "require_course_operator",
        AsyncMock(return_value=SimpleNamespace(id=900)),
    )
    modal = SimpleNamespace(class_id=801, reason="Turma cancelada pelo comando")

    await training_commands.CancelCourseModal.on_submit(modal, interaction)

    cancel.assert_awaited_once_with(123, 801, 900, modal.reason)
    cog.publish_course_class_message.assert_awaited_once_with(guild, 801)


def test_course_week_and_elapsed_day_follow_sao_paulo_midnight():
    timezone = ZoneInfo("America/Sao_Paulo")
    wednesday = datetime(2026, 9, 23, 0, 5, tzinfo=timezone)
    monday = datetime(2026, 9, 21, 0, 0, tzinfo=timezone)
    sunday_end = datetime(2026, 9, 28, 0, 0, tzinfo=timezone)
    now_ms = int(wednesday.timestamp() * 1000)

    assert TrainingCommands._week_window(now_ms) == (
        int(monday.timestamp() * 1000),
        int(sunday_end.timestamp() * 1000),
    )
    assert training_commands.course_class_day_has_elapsed(
        int(datetime(2026, 9, 22, 23, 59, tzinfo=timezone).timestamp() * 1000),
        now_ms,
    )
    assert not training_commands.course_class_day_has_elapsed(
        int(datetime(2026, 9, 23, 0, 0, tzinfo=timezone).timestamp() * 1000),
        now_ms,
    )


def test_course_schedule_window_keeps_today_and_three_future_days_across_weeks():
    timezone = ZoneInfo("America/Sao_Paulo")
    friday = int(datetime(2026, 9, 25, 23, 59, tzinfo=timezone).timestamp() * 1000)
    saturday = int(datetime(2026, 9, 26, 0, 0, tzinfo=timezone).timestamp() * 1000)

    assert TrainingCommands._schedule_window(friday) == (
        int(datetime(2026, 9, 25, 0, 0, tzinfo=timezone).timestamp() * 1000),
        int(datetime(2026, 9, 29, 0, 0, tzinfo=timezone).timestamp() * 1000),
    )
    assert TrainingCommands._schedule_window(saturday) == (
        int(datetime(2026, 9, 26, 0, 0, tzinfo=timezone).timestamp() * 1000),
        int(datetime(2026, 9, 30, 0, 0, tzinfo=timezone).timestamp() * 1000),
    )


@pytest.mark.asyncio
async def test_elapsed_course_card_is_dimmed_without_falsely_marking_completion():
    row = {
        "id": 801,
        "course_name": "Abordagem",
        "scheduled_at": 1_800_000_000_000,
        "status": "SCHEDULED",
        "capacity": 20,
        "primary_instructor_discord_id": None,
        "auxiliary_instructor_discord_id": None,
        "auxiliary_instructor_discord_ids": "",
    }
    course_system = SimpleNamespace(
        classes=AsyncMock(return_value=[row]),
        class_roster=AsyncMock(return_value=[]),
    )
    bot = SimpleNamespace(
        config=SimpleNamespace(branding=Branding()),
        services=SimpleNamespace(course_system=course_system),
    )

    embed = await build_course_class_embed(bot, 123, 801, elapsed_day=True)

    assert embed.title == "⬛ Abordagem • DIA ENCERRADO"
    assert embed.color.value == 0x4B5563
    status = next(field.value for field in embed.fields if field.name == "Situação")
    assert "resultado administrativo pendente" in status
    assert "Concluído" not in status


@pytest.mark.asyncio
async def test_old_course_message_cleanup_is_batched_to_avoid_discord_flood():
    rows = [
        {"id": index, "scheduled_at": 1_700_000_000_000 + index, "message_id": 8_000 + index, "course_active": 1}
        for index in range(12)
    ]
    remover = AsyncMock(return_value=True)
    cog = SimpleNamespace(
        services=SimpleNamespace(
            database=SimpleNamespace(fetchall=AsyncMock(return_value=rows))
        ),
        _delete_course_class_message=remover,
    )

    completed = await TrainingCommands._remove_course_messages_outside_week(
        cog,
        SimpleNamespace(id=123),
        start=1_800_000_000_000,
        end=1_800_604_800_000,
        now_ms=1_800_000_000_000,
    )

    assert completed is False
    assert remover.await_count == training_commands.COURSE_WEEKLY_CLEANUP_BATCH_SIZE


@pytest.mark.asyncio
async def test_orphan_course_scan_deletes_only_bot_cards_one_per_cycle(monkeypatch):
    class FakeTextChannel:
        id = 700

        def __init__(self, messages):
            self.messages = messages

        def history(self, *, limit, before=None):
            async def page():
                for message in self.messages:
                    if before is None or message.id < before.id:
                        yield message

            return page()

    monkeypatch.setattr(training_commands.discord, "TextChannel", FakeTextChannel)

    def card(message_id, author_id, footer):
        return SimpleNamespace(
            id=message_id,
            author=SimpleNamespace(id=author_id),
            embeds=[SimpleNamespace(footer=SimpleNamespace(text=footer))],
            delete=AsyncMock(),
        )

    old_a = card(703, 900, "CHOQUE BGR  •  Turma #801")
    other_bot = card(702, 901, "CHOQUE BGR  •  Turma #802")
    old_b = card(701, 900, "CHOQUE BGR  •  Turma #803")
    channel = FakeTextChannel([old_a, other_bot, old_b])
    state = {}

    async def get_setting(_guild_id, key, default=None):
        return state.get(key, default)

    async def save_setting(_guild_id, key, value, _actor):
        state[key] = value

    async def fetchall(sql, _params):
        return [{"channel_id": 700}] if "SELECT DISTINCT" in sql else []

    cog = SimpleNamespace(
        bot=SimpleNamespace(user=SimpleNamespace(id=900)),
        services=SimpleNamespace(
            database=SimpleNamespace(fetchall=AsyncMock(side_effect=fetchall)),
            settings=SimpleNamespace(get=get_setting, set=save_setting),
        ),
    )
    guild = SimpleNamespace(id=123, get_channel=lambda channel_id: channel if channel_id == 700 else None)
    start = 1_800_000_000_000

    first = await TrainingCommands._clean_orphan_course_cards(
        cog, guild, start=start, end=start + 7 * DAY_MS, now_ms=start, channel_id=700,
    )
    second = await TrainingCommands._clean_orphan_course_cards(
        cog, guild, start=start, end=start + 7 * DAY_MS, now_ms=start, channel_id=700,
    )

    assert (first, second) == (1, 1)
    old_a.delete.assert_awaited_once()
    old_b.delete.assert_awaited_once()
    other_bot.delete.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("canonical_is_card", [True, False])
async def test_orphan_course_scan_verifies_canonical_before_removing_duplicate(
    monkeypatch, canonical_is_card
):
    class FakeTextChannel:
        id = 700

        def __init__(self, messages):
            self.messages = messages

        def history(self, *, limit, before=None):
            async def page():
                for message in self.messages:
                    if before is None or message.id < before.id:
                        yield message

            return page()

        async def fetch_message(self, message_id):
            return next(message for message in self.messages if message.id == message_id)

    monkeypatch.setattr(training_commands.discord, "TextChannel", FakeTextChannel)
    footer = SimpleNamespace(text="CHOQUE BGR  •  Turma #801")
    canonical = SimpleNamespace(
        id=705, author=SimpleNamespace(id=900 if canonical_is_card else 901),
        embeds=[SimpleNamespace(footer=footer)],
        delete=AsyncMock(),
    )
    duplicate = SimpleNamespace(
        id=704, author=SimpleNamespace(id=900), embeds=[SimpleNamespace(footer=footer)],
        delete=AsyncMock(),
    )
    channel = FakeTextChannel([canonical, duplicate])
    start = 1_800_000_000_000
    row = {
        "id": 801, "status": "SCHEDULED", "scheduled_at": start + DAY_MS,
        "message_id": 705, "channel_id": 700, "course_active": 1,
    }

    async def fetchall(sql, _params):
        return [{"channel_id": 700}] if "SELECT DISTINCT" in sql else [row]

    execute = AsyncMock()
    cog = SimpleNamespace(
        bot=SimpleNamespace(user=SimpleNamespace(id=900)),
        services=SimpleNamespace(
            database=SimpleNamespace(fetchall=AsyncMock(side_effect=fetchall), execute=execute),
            settings=SimpleNamespace(get=AsyncMock(return_value={}), set=AsyncMock()),
        ),
    )

    result = await TrainingCommands._clean_orphan_course_cards(
        cog, SimpleNamespace(id=123, get_channel=lambda channel_id: channel if channel_id == 700 else None),
        start=start, end=start + 7 * DAY_MS, now_ms=start, channel_id=700,
    )

    assert result == (1 if canonical_is_card else 0)
    canonical.delete.assert_not_awaited()
    if canonical_is_card:
        duplicate.delete.assert_awaited_once()
        execute.assert_not_awaited()
    else:
        duplicate.delete.assert_not_awaited()
        assert execute.await_args.args[1][1] == 704


@pytest.mark.asyncio
async def test_individual_course_publish_removes_cards_outside_current_week():
    now = 1_800_000_000_000
    _, week_end = TrainingCommands._week_window(now)
    row = {
        "id": 901,
        "scheduled_at": week_end + DAY_MS,
        "message_id": 7_901,
        "channel_id": 7_000,
        "status": "SCHEDULED",
    }
    remover = AsyncMock(return_value=True)
    cog = SimpleNamespace(
        services=SimpleNamespace(
            course_system=SimpleNamespace(
                clock=lambda: now,
                classes=AsyncMock(return_value=[row]),
            )
        ),
        _delete_course_class_message=remover,
    )
    guild = SimpleNamespace(id=123)

    message = await TrainingCommands.publish_course_class_message(cog, guild, 901)

    assert message is None
    remover.assert_awaited_once_with(guild, row)


@pytest.mark.asyncio
async def test_instructor_panel_is_a_clean_hub_for_individual_messages():
    message = SimpleNamespace(id=702, edit=AsyncMock())
    channel = SimpleNamespace(
        id=700, fetch_message=AsyncMock(return_value=message), send=AsyncMock()
    )
    row = {
        "id": 801,
        "course_name": "Operador de Choque",
        "scheduled_at": 1_800_086_400_000,
        "status": "WAITING_INSTRUCTOR",
        "primary_instructor_id": None,
        "auxiliary_instructor_id": None,
        "channel_id": 701,
        "message_id": 703,
    }
    database = SimpleNamespace(
        fetchone=AsyncMock(
            return_value={"instructor_channel_id": channel.id, "instructor_message_id": message.id}
        ),
        execute=AsyncMock(),
    )
    course_system = SimpleNamespace(
        clock=lambda: 1_800_000_000_000,
        classes=AsyncMock(return_value=[row]),
    )
    bot = SimpleNamespace(config=SimpleNamespace(branding=Branding()))
    cog = SimpleNamespace(
        bot=bot,
        services=SimpleNamespace(database=database, course_system=course_system),
        _week_window=TrainingCommands._week_window,
    )
    guild = SimpleNamespace(id=123)

    published = await TrainingCommands.publish_instructor_course_panel(cog, guild, channel)

    assert published is message
    embed = message.edit.await_args.kwargs["embed"]
    assert "ninguém é escalado automaticamente" in embed.description
    assert {field.name for field in embed.fields} >= {
        "Turmas ativas",
        "Equipe completa",
        "Vagas abertas",
        "Mensagens individuais",
    }
    rendered = "\n".join(str(field.value) for field in embed.fields)
    assert "Candidatos:" not in rendered
    assert "https://discord.com/channels/123/701/703" in rendered

    message.edit.reset_mock()
    reused = await TrainingCommands.publish_instructor_course_panel(
        cog, guild, channel, update_existing=False
    )
    assert reused is message
    channel.send.assert_not_awaited()
    message.edit.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("scheduled_text", "should_publish"),
    [("2026-09-28 20:00", True), ("2026-09-29 20:00", False)],
)
async def test_extra_course_modal_publishes_only_rolling_schedule_window(
    service_bundle, monkeypatch, scheduled_text, should_publish
):
    sent = []
    service_bundle["clock"].value = int(
        datetime(2026, 9, 25, 12, tzinfo=ZoneInfo("America/Sao_Paulo")).timestamp() * 1000
    )

    class FakeTextChannel:
        id = 7_100
        name = "📅・ᴄʀᴏɴᴏɢʀᴀᴍᴀ-ᴄᴜʀꜱᴏꜱ"

        async def send(self, **kwargs):
            sent.append(kwargs)
            return SimpleNamespace(id=7_102)

        def history(self, *, limit):
            async def empty():
                if False:
                    yield None

            return empty()

    monkeypatch.setattr(training_commands.discord, "TextChannel", FakeTextChannel)
    channel = FakeTextChannel()
    guild = SimpleNamespace(
        id=GUILD_ID,
        text_channels=[channel],
        get_channel=lambda channel_id: channel if channel_id == channel.id else None,
    )
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    course = await courses.create_course(
        GUILD_ID, 900, internal_code="extra_modal", name="Códigos Q"
    )
    instructor = await courses.upsert_instructor(
        GUILD_ID, 900, discord_id=900, display_name="Instrutor"
    )
    await courses.set_instructor_habilitation(GUILD_ID, 900, instructor["id"], course["id"])
    bot = SimpleNamespace(
        user=SimpleNamespace(id=900),
        config=SimpleNamespace(branding=Branding()),
        services=SimpleNamespace(
            course_system=courses,
            database=service_bundle["database"],
            settings=service_bundle["settings"],
        ),
    )
    cog = SimpleNamespace(bot=bot, services=bot.services)

    async def configured_surface(guild_arg, key, prefixes):
        return await TrainingCommands._configured_surface(cog, guild_arg, key, prefixes)

    async def publish_class(guild_arg, class_id):
        return await TrainingCommands.publish_course_class_message(cog, guild_arg, class_id)

    cog._configured_surface = configured_surface
    cog._delete_course_class_message = lambda guild_arg, row: (
        TrainingCommands._delete_course_class_message(cog, guild_arg, row)
    )
    cog.publish_course_class_message = publish_class
    cog.publish_configured_course_panels = AsyncMock(return_value=[])
    cog.schedule_course_surface_refresh = Mock()
    bot.get_cog = lambda _name: cog
    monkeypatch.setattr(
        training_commands, "require_member", AsyncMock(return_value=SimpleNamespace(id=900))
    )
    monkeypatch.setattr(training_commands, "get_bot", lambda _interaction: bot)
    interaction = SimpleNamespace(
        guild=guild,
        response=SimpleNamespace(defer=AsyncMock(), send_message=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )
    modal = training_commands.ExtraCourseModal(course["id"], instructor["id"])
    modal.scheduled_at._value = scheduled_text
    modal.capacity._value = "10"

    await modal.on_submit(interaction)

    rows = await courses.classes(GUILD_ID)
    assert len(rows) == 1
    assert rows[0]["channel_id"] == channel.id
    assert rows[0]["message_id"] == (7_102 if should_publish else None)
    assert len(sent) == int(should_publish)
    reply = interaction.followup.send.await_args.args[0]
    assert ("publicada" in reply.lower()) is should_publish


@pytest.mark.asyncio
async def test_weekly_projection_recovers_extra_course_without_channel(service_bundle, monkeypatch):
    sent = []

    class FakeTextChannel:
        id = 7_100
        name = "📅・ᴄʀᴏɴᴏɢʀᴀᴍᴀ-ᴄᴜʀꜱᴏꜱ"

        async def send(self, **kwargs):
            sent.append(kwargs)
            return SimpleNamespace(id=7_102)

        def history(self, *, limit):
            async def empty():
                if False:
                    yield None

            return empty()

    monkeypatch.setattr(training_commands.discord, "TextChannel", FakeTextChannel)
    channel = FakeTextChannel()
    guild = SimpleNamespace(
        id=GUILD_ID,
        text_channels=[channel],
        get_channel=lambda channel_id: channel if channel_id == channel.id else None,
    )
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    course = await courses.create_course(
        GUILD_ID, 900, internal_code="orphan_extra", name="Códigos Q"
    )
    created = await courses.create_extra_class(
        GUILD_ID,
        900,
        course_id=course["id"],
        scheduled_at=service_bundle["clock"]() + DAY_MS,
        capacity=10,
    )
    bot = SimpleNamespace(
        user=SimpleNamespace(id=900),
        config=SimpleNamespace(branding=Branding()),
        services=SimpleNamespace(
            course_system=courses,
            database=service_bundle["database"],
            settings=service_bundle["settings"],
        ),
    )
    cog = SimpleNamespace(bot=bot, services=bot.services)
    cog._configured_surface = lambda guild_arg, key, prefixes: (
        TrainingCommands._configured_surface(cog, guild_arg, key, prefixes)
    )

    published = await TrainingCommands.publish_course_class_message(cog, guild, created["id"])

    assert published.id == 7_102
    assert len(sent) == 1
    row = (await courses.classes(GUILD_ID, class_id=created["id"]))[0]
    assert row["channel_id"] == channel.id
    assert row["message_id"] == 7_102


@pytest.mark.asyncio
async def test_extra_course_legacy_card_moves_to_enrollment_schedule(service_bundle, monkeypatch):
    class FakeTextChannel:
        def __init__(self, channel_id, message=None):
            self.id = channel_id
            self.message = message
            self.send = AsyncMock(return_value=SimpleNamespace(id=7_102))

        async def fetch_message(self, message_id):
            assert self.message is not None and message_id == self.message.id
            return self.message

        def history(self, *, limit):
            async def empty():
                if False:
                    yield None

            return empty()

    monkeypatch.setattr(training_commands.discord, "TextChannel", FakeTextChannel)
    old_message = SimpleNamespace(id=7_202, delete=AsyncMock())
    old_channel = FakeTextChannel(7_200, old_message)
    schedule_channel = FakeTextChannel(7_100)
    monkeypatch.setattr(
        training_commands, "COURSE_ORPHAN_CLEANUP_CHANNEL_ID", schedule_channel.id
    )
    guild = SimpleNamespace(
        id=GUILD_ID,
        get_channel=lambda channel_id: {
            old_channel.id: old_channel, schedule_channel.id: schedule_channel
        }.get(channel_id),
    )
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    course = await courses.create_course(
        GUILD_ID, 900, internal_code="legacy_extra", name="Curso extra"
    )
    created = await courses.create_extra_class(
        GUILD_ID, 900, course_id=course["id"],
        scheduled_at=service_bundle["clock"]() + DAY_MS,
        capacity=10, channel_id=old_channel.id,
    )
    await service_bundle["database"].execute(
        "UPDATE course_classes SET message_id=? WHERE id=?",
        (old_message.id, created["id"]),
    )
    bot = SimpleNamespace(
        user=SimpleNamespace(id=900),
        config=SimpleNamespace(branding=Branding()),
        services=SimpleNamespace(
            course_system=courses,
            database=service_bundle["database"],
            settings=service_bundle["settings"],
        ),
    )
    cog = SimpleNamespace(bot=bot, services=bot.services)
    cog._row_value = TrainingCommands._row_value
    cog._delete_course_class_message = lambda guild_arg, row: (
        TrainingCommands._delete_course_class_message(cog, guild_arg, row)
    )

    assert await TrainingCommands.publish_course_class_message(
        cog, guild, created["id"], update_existing=False
    ) is None
    old_message.delete.assert_awaited_once()
    old_channel.send.assert_not_awaited()
    assert (await courses.classes(GUILD_ID, class_id=created["id"]))[0]["message_id"] is None

    published = await TrainingCommands.publish_course_class_message(
        cog, guild, created["id"], update_existing=False
    )
    assert published.id == 7_102
    schedule_channel.send.assert_awaited_once()
    row = (await courses.classes(GUILD_ID, class_id=created["id"]))[0]
    assert (row["channel_id"], row["message_id"]) == (schedule_channel.id, 7_102)


@pytest.mark.asyncio
async def test_reconciliation_retires_extra_card_in_legacy_channel(monkeypatch):
    now = int(datetime(2026, 9, 26, 12, tzinfo=ZoneInfo("America/Sao_Paulo")).timestamp() * 1000)
    class_row = {
        "id": 66, "course_id": 2, "scheduled_at": now + 3_600_000,
        "status": "SCHEDULED", "extra": 1, "channel_id": 7_200, "message_id": 7_202,
    }

    class FakeTextChannel:
        def __init__(self, channel_id, message=None):
            self.id = channel_id
            self.message = message

        async def fetch_message(self, message_id):
            assert self.message is not None and message_id == self.message.id
            return self.message

    monkeypatch.setattr(training_commands.discord, "TextChannel", FakeTextChannel)
    monkeypatch.setattr(training_commands, "COURSE_ORPHAN_CLEANUP_CHANNEL_ID", 7_100)
    monkeypatch.setattr(
        training_commands, "configured_course_timezone", AsyncMock(return_value="America/Sao_Paulo")
    )
    old_message = SimpleNamespace(id=7_202, delete=AsyncMock())
    old_channel = FakeTextChannel(7_200, old_message)
    schedule_channel = FakeTextChannel(7_100)
    guild = SimpleNamespace(
        id=GUILD_ID,
        get_channel=lambda channel_id: {
            old_channel.id: old_channel, schedule_channel.id: schedule_channel
        }.get(channel_id),
    )
    database = SimpleNamespace(execute=AsyncMock())
    cog = SimpleNamespace(
        services=SimpleNamespace(
            database=database,
            course_system=SimpleNamespace(
                clock=lambda: now,
                classes=AsyncMock(return_value=[class_row]),
                intensive_sessions=AsyncMock(return_value=[]),
            ),
        ),
        _remove_course_messages_outside_week=AsyncMock(return_value=True),
        _clean_orphan_course_cards=AsyncMock(return_value=0),
        _row_value=TrainingCommands._row_value,
        publish_course_class_message=AsyncMock(),
        _schedule_window=TrainingCommands._schedule_window,
    )

    assert await TrainingCommands.reconcile_course_schedule_messages(cog, guild) == [
        ("removed", 66)
    ]
    old_message.delete.assert_awaited_once()
    database.execute.assert_awaited_once()
    cog.publish_course_class_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_operational_course_message_is_persistent_recreated_and_terminally_closed(
    service_bundle, monkeypatch
):
    class MissingMessage(Exception):
        pass

    class FakeTextChannel:
        def __init__(self) -> None:
            self.id = 7_100
            self.message = SimpleNamespace(id=7_102, edit=AsyncMock(), delete=AsyncMock())
            self.fetch_message = AsyncMock(side_effect=MissingMessage())
            self.send = AsyncMock(return_value=self.message)

        def history(self, *, limit: int):
            async def empty_history():
                if False:
                    yield None

            return empty_history()

    monkeypatch.setattr(training_commands.discord, "TextChannel", FakeTextChannel)
    monkeypatch.setattr(training_commands.discord, "NotFound", MissingMessage)
    channel = FakeTextChannel()
    training = service_bundle["training"]
    imported = await import_course(service_bundle)
    course_id = int(imported["course_id"])
    course_system = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    primary = await course_system.upsert_instructor(
        GUILD_ID, 900, discord_id=7_101, display_name="Instrutor"
    )
    auxiliary = await course_system.upsert_instructor(
        GUILD_ID, 900, discord_id=7_103, display_name="Auxiliar"
    )
    for profile in (primary, auxiliary):
        await course_system.set_instructor_habilitation(GUILD_ID, 900, profile["id"], course_id)
    cls = await course_system.create_extra_class(
        GUILD_ID,
        900,
        course_id=course_id,
        scheduled_at=service_bundle["clock"]() + DAY_MS,
        capacity=10,
        primary_instructor_id=primary["id"],
        auxiliary_instructor_id=auxiliary["id"],
        channel_id=channel.id,
    )
    bot = SimpleNamespace(
        user=SimpleNamespace(id=900),
        config=SimpleNamespace(branding=Branding()),
        services=SimpleNamespace(
            training=training,
            database=service_bundle["database"],
            course_system=course_system,
        ),
    )
    cog = SimpleNamespace(bot=bot, services=bot.services)
    cog._row_value = TrainingCommands._row_value
    cog._delete_course_class_message = lambda guild, row: TrainingCommands._delete_course_class_message(cog, guild, row)
    guild = SimpleNamespace(id=GUILD_ID, get_channel=lambda _channel_id: channel)

    recreated = await TrainingCommands.publish_course_class_message(cog, guild, cls["id"])

    assert recreated.id == 7_102
    sent = channel.send.await_args.kwargs
    assert next(field for field in sent["embed"].fields if field.name == "Responsável").value == (
        "<@7101>"
    )
    assert next(field for field in sent["embed"].fields if field.name == "Auxiliar(es)").value == (
        "<@7103>"
    )
    assert (
        "Agendado"
        in next(field for field in sent["embed"].fields if field.name == "Situação").value
    )
    assert isinstance(sent["view"], training_commands.CourseClassEnrollmentView)
    assert sent["view"].timeout is None
    assert [item.custom_id for item in sent["view"].children] == [
        f"course.class.enroll.{cls['id']}",
        f"course.class.claim.{cls['id']}",
        f"course.class.manage.{cls['id']}",
    ]
    stored = await service_bundle["database"].fetchone(
        "SELECT channel_id,message_id FROM course_classes WHERE id=?", (cls["id"],)
    )
    assert dict(stored) == {"channel_id": channel.id, "message_id": 7_102}

    await course_system.start_class(GUILD_ID, cls["id"], 900, [])
    await course_system.finish_class(GUILD_ID, cls["id"], 900)
    channel.fetch_message = AsyncMock(return_value=channel.message)
    assert await TrainingCommands.publish_course_class_message(cog, guild, cls["id"]) is None
    channel.message.delete.assert_awaited_once()
    channel.message.edit.assert_not_awaited()
    stored = await service_bundle["database"].fetchone(
        "SELECT message_id FROM course_classes WHERE id=?", (cls["id"],)
    )
    assert stored["message_id"] is None


async def create_event(service_bundle, *, capacity: int = 20, name: str = "Treinamento de Choque"):
    training = service_bundle["training"]
    clock = service_bundle["clock"]
    return await training.create_training(
        GUILD_ID,
        actor_id=900,
        name=name,
        description="Formação operacional da unidade",
        scheduled_at=clock.value + DAY_MS,
        responsible_id=DISCORD_ID,
        capacity=capacity,
        course_name="Operador de Choque",
    )


async def import_course(service_bundle, *, status: str = "OPEN"):
    return await service_bundle["training"].import_catalog_course(
        GUILD_ID,
        actor_id=900,
        internal_code="abordagem_basica",
        name="Abordagem Básica",
        description="Formação fundamental",
        course_role_id=222,
        course_role_name="Curso Abordagem Básica",
        passing_score=90,
        cooldown_days=14,
        enrollment_status=status,
        notes="Fonte histórica",
        source_channel_id=300,
        source_message_id=301,
        source_content_sha256="a" * 64,
        requirements=[(111, "Praças")],
    )


@pytest.mark.asyncio
async def test_training_creation_enrollment_and_message_recovery(service_bundle):
    training = service_bundle["training"]
    event = await create_event(service_bundle)
    event_id = int(event["training_id"])

    enrolled = await training.enroll(GUILD_ID, event_id, DISCORD_ID)
    assert enrolled["enrolled_count"] == 1
    await training.attach_message(GUILD_ID, event_id, 100, 200)
    persisted = await training.persistent_events()
    assert [(row["id"], row["channel_id"], row["message_id"]) for row in persisted] == [
        (event_id, 100, 200)
    ]


@pytest.mark.asyncio
async def test_enrollment_cancel_and_rejoin_do_not_duplicate(service_bundle):
    training = service_bundle["training"]
    database = service_bundle["database"]
    event_id = int((await create_event(service_bundle))["training_id"])
    await training.enroll(GUILD_ID, event_id, DISCORD_ID)
    cancelled = await training.cancel_enrollment(GUILD_ID, event_id, DISCORD_ID)
    assert cancelled["enrolled_count"] == 0
    rejoined = await training.enroll(GUILD_ID, event_id, DISCORD_ID)
    assert rejoined["enrolled_count"] == 1
    row = await database.fetchone(
        "SELECT COUNT(*) AS total FROM training_enrollments WHERE training_id=?",
        (event_id,),
    )
    assert row["total"] == 1


@pytest.mark.asyncio
async def test_capacity_is_protected_under_concurrent_enrollment(service_bundle):
    training = service_bundle["training"]
    members = service_bundle["members"]
    second_id = 789
    await members.create_or_update(
        GUILD_ID,
        second_id,
        discord_nick="Segundo",
        mta_nick="Segundo_Membro",
        character_id="88",
        unit="BGR",
        rank_id=None,
        actor_id=900,
    )
    event_id = int((await create_event(service_bundle, capacity=1))["training_id"])
    results = await asyncio.gather(
        training.enroll(GUILD_ID, event_id, DISCORD_ID),
        training.enroll(GUILD_ID, event_id, second_id),
        return_exceptions=True,
    )
    assert len([result for result in results if isinstance(result, dict)]) == 1
    assert len([result for result in results if isinstance(result, ConflictError)]) == 1


@pytest.mark.asyncio
async def test_non_active_member_cannot_enroll(service_bundle):
    training = service_bundle["training"]
    database = service_bundle["database"]
    event_id = int((await create_event(service_bundle))["training_id"])
    await database.execute(
        "UPDATE members SET status='SUSPENDED' WHERE guild_id=? AND discord_id=?",
        (GUILD_ID, DISCORD_ID),
    )
    with pytest.raises(ConflictError, match="Somente membros ativos"):
        await training.enroll(GUILD_ID, event_id, DISCORD_ID)


@pytest.mark.asyncio
async def test_training_completion_requires_decisions_and_records_course(service_bundle):
    training = service_bundle["training"]
    event_id = int((await create_event(service_bundle))["training_id"])
    await training.enroll(GUILD_ID, event_id, DISCORD_ID)
    await training.close_enrollment(GUILD_ID, event_id, actor_id=900)

    with pytest.raises(ConflictError, match="sem presença e resultado"):
        await training.complete_training(GUILD_ID, event_id, actor_id=900)

    await training.decide_participant(
        GUILD_ID,
        event_id,
        DISCORD_ID,
        actor_id=900,
        attendance="PRESENT",
        result="APPROVED",
    )
    completed = await training.complete_training(GUILD_ID, event_id, actor_id=900)
    assert completed == {
        "training_id": event_id,
        "status": "COMPLETED",
        "participants": 1,
        "approved": 1,
        "failed": 0,
    }
    courses = await training.member_courses(GUILD_ID, DISCORD_ID)
    assert courses[0]["course_name"] == "Operador de Choque"
    assert courses[0]["result"] == "APPROVED"
    evaluation = await service_bundle["database"].fetchone(
        "SELECT * FROM training_evaluations WHERE training_id=?", (event_id,)
    )
    assert evaluation["performance"] == "GOOD"
    assert evaluation["attendance"] == "PRESENT"


@pytest.mark.asyncio
async def test_training_completion_queues_exactly_one_course_role_sync(service_bundle):
    training = service_bundle["training"]
    database = service_bundle["database"]
    await training.import_catalog_course(
        GUILD_ID,
        actor_id=900,
        internal_code="operador_choque",
        name="Operador de Choque",
        description="Qualificação operacional",
        course_role_id=9_900,
        course_role_name="Curso Operador de Choque",
        passing_score=80,
        cooldown_days=7,
        enrollment_status="OPEN",
        notes=None,
        source_channel_id=300,
        source_message_id=302,
        source_content_sha256="b" * 64,
        requirements=[],
    )
    event_id = int((await create_event(service_bundle))["training_id"])
    await training.enroll(GUILD_ID, event_id, DISCORD_ID)
    await training.close_enrollment(GUILD_ID, event_id, actor_id=900)
    await training.decide_participant(
        GUILD_ID,
        event_id,
        DISCORD_ID,
        actor_id=900,
        attendance="PRESENT",
        result="APPROVED",
    )

    await training.complete_training(GUILD_ID, event_id, actor_id=900)

    changes = await database.fetchall("SELECT * FROM qualification_changes WHERE source='TRAINING'")
    outbox = await database.fetchall(
        "SELECT * FROM web_action_outbox WHERE action_type='QUALIFICATION_SYNC'"
    )
    assert len(changes) == 1
    assert changes[0]["action"] == "GRANT"
    assert len(outbox) == 1
    assert outbox[0]["status"] == "PENDING"
    assert json.loads(outbox[0]["payload_json"]) == {
        "course_id": changes[0]["course_id"],
        "granted": True,
        "source": "TRAINING",
    }


@pytest.mark.asyncio
async def test_training_cancellation_is_preserved_in_history(service_bundle):
    training = service_bundle["training"]
    event_id = int((await create_event(service_bundle))["training_id"])
    result = await training.cancel_training(
        GUILD_ID, event_id, actor_id=900, reason="Indisponibilidade do instrutor"
    )
    assert result["status"] == "CANCELLED"
    history = await training.history(GUILD_ID)
    assert history[0]["id"] == event_id
    assert history[0]["status"] == "CANCELLED"


@pytest.mark.asyncio
async def test_course_catalog_import_is_idempotent_and_preserves_requirements(service_bundle):
    await import_course(service_bundle)
    await import_course(service_bundle)
    rows = await service_bundle["training"].catalog(GUILD_ID)
    assert len(rows) == 1
    assert rows[0]["name"] == "Abordagem Básica"
    assert rows[0]["requirement_count"] == 1
    requirements = await service_bundle["training"].course_requirements(
        GUILD_ID, int(rows[0]["id"])
    )
    assert [(row["required_role_id"], row["required_role_name"]) for row in requirements] == [
        (111, "Praças")
    ]


@pytest.mark.asyncio
async def test_course_panel_channel_is_persistent_audited_and_individual(service_bundle):
    imported = await import_course(service_bundle)
    course_id = int(imported["course_id"])
    training = service_bundle["training"]
    configured = await training.configure_course_panel_channel(
        GUILD_ID, course_id, 7_001, actor_id=900
    )
    assert configured["panel_channel_id"] == 7_001
    row = await training.course_by_id(GUILD_ID, course_id)
    assert row["panel_channel_id"] == 7_001
    audit = await service_bundle["database"].fetchone(
        "SELECT action FROM audit_logs WHERE action='COURSE_PANEL_CHANNEL_UPDATED'"
    )
    assert audit["action"] == "COURSE_PANEL_CHANNEL_UPDATED"

    bot = SimpleNamespace(
        config=SimpleNamespace(branding=Branding()),
        services=SimpleNamespace(training=training, database=service_bundle["database"]),
    )
    index = await build_course_catalog_embed(bot, GUILD_ID)
    panel = await build_course_panel_embed(bot, GUILD_ID, course_id)
    assert not index.fields
    assert "1 curso(s) ativo(s)" in index.description
    assert panel.title == "🎓 Abordagem Básica"
    assert any(field.name == "Requisitos" for field in panel.fields)
    view = CoursePanelView("abordagem_basica", "Abordagem Básica", enrollment_open=True)
    assert len(view.children) == 1
    assert view.children[0].custom_id == "choque:course:apply:abordagem_basica:v1"


@pytest.mark.asyncio
async def test_course_application_checks_roles_and_pending_duplicate(service_bundle):
    training = service_bundle["training"]
    await import_course(service_bundle)
    with pytest.raises(ConflictError, match="requisitos de cargo"):
        await training.apply_to_course(GUILD_ID, DISCORD_ID, "abordagem_basica", [])
    applied = await training.apply_to_course(GUILD_ID, DISCORD_ID, "abordagem_basica", [111])
    assert applied["status"] == "PENDING"
    with pytest.raises(ConflictError, match="solicitação pendente"):
        await training.apply_to_course(GUILD_ID, DISCORD_ID, "abordagem_basica", [111])


@pytest.mark.asyncio
async def test_satellite_course_uses_canonical_service_history(service_bundle):
    source_guild_id = GUILD_ID
    target_guild_id = GUILD_ID + 1
    training = service_bundle["training"]
    database = service_bundle["database"]
    settings = service_bundle["settings"]
    training.settings = settings

    source_member = await database.fetchone(
        "SELECT * FROM members WHERE guild_id=? AND discord_id=?",
        (source_guild_id, DISCORD_ID),
    )
    await service_bundle["members"].create_or_update(
        target_guild_id,
        DISCORD_ID,
        discord_nick="Membro REC",
        mta_nick=str(source_member["mta_nick"]),
        character_id=source_member["character_id"],
        unit="BGR",
        rank_id=None,
        actor_id=900,
    )
    now = service_bundle["clock"].value
    await database.execute(
        """
        INSERT INTO shifts(
            guild_id,member_id,status,started_at,ended_at,closed_at,end_reason,
            created_by,created_at,patrol_duration_ms,gross_duration_ms,
            validation_status,automatic_validation_status,validation_source
        ) VALUES(?,?,'CLOSED',?,?,?,?,?,?,?,?,'VALID','VALID','LEGACY')
        """,
        (
            source_guild_id,
            int(source_member["id"]),
            now - 18_000_000,
            now,
            now,
            "TEST_CANONICAL_HISTORY",
            900,
            now,
            18_000_000,
            18_000_000,
        ),
    )
    await settings.set(target_guild_id, "identity_source_guild_id", source_guild_id, actor_id=900)
    imported = await training.import_catalog_course(
        target_guild_id,
        actor_id=900,
        internal_code="curso_rec",
        name="Curso REC",
        description="Curso com histórico canônico",
        course_role_id=333,
        course_role_name="Curso REC",
        passing_score=90,
        cooldown_days=14,
        enrollment_status="OPEN",
        notes=None,
        source_channel_id=400,
        source_message_id=401,
        source_content_sha256="b" * 64,
        requirements=[(444, "Membro REC")],
    )
    await database.execute(
        "UPDATE course_catalog SET minimum_valid_hours_ms=? WHERE id=?",
        (14_400_000, int(imported["course_id"])),
    )

    applied = await training.apply_to_course(target_guild_id, DISCORD_ID, "curso_rec", [444])

    assert applied["status"] == "PENDING"


@pytest.mark.asyncio
async def test_course_application_rejects_closed_and_already_qualified(service_bundle):
    training = service_bundle["training"]
    await import_course(service_bundle, status="CLOSED")
    with pytest.raises(ConflictError, match="inscrições temporariamente encerradas"):
        await training.apply_to_course(GUILD_ID, DISCORD_ID, "abordagem_basica", [111])
    await import_course(service_bundle, status="OPEN")
    with pytest.raises(ConflictError, match="curso já consta nos seus cargos"):
        await training.apply_to_course(GUILD_ID, DISCORD_ID, "abordagem_basica", [111, 222])


@pytest.mark.asyncio
async def test_rejected_course_application_enforces_cooldown(service_bundle):
    training = service_bundle["training"]
    clock = service_bundle["clock"]
    await import_course(service_bundle)
    application = await training.apply_to_course(GUILD_ID, DISCORD_ID, "abordagem_basica", [111])
    await training.decide_course_application(
        GUILD_ID,
        int(application["application_id"]),
        900,
        approved=False,
        reason="Nota insuficiente",
    )
    with pytest.raises(ConflictError, match="nova solicitação disponível"):
        await training.apply_to_course(GUILD_ID, DISCORD_ID, "abordagem_basica", [111])
    clock.advance(14 * DAY_MS)
    second = await training.apply_to_course(GUILD_ID, DISCORD_ID, "abordagem_basica", [111])
    assert int(second["application_id"]) > int(application["application_id"])


@pytest.mark.asyncio
async def test_course_application_decision_is_concurrency_safe(service_bundle):
    training = service_bundle["training"]
    await import_course(service_bundle)
    application = await training.apply_to_course(GUILD_ID, DISCORD_ID, "abordagem_basica", [111])
    results = await asyncio.gather(
        training.decide_course_application(
            GUILD_ID,
            int(application["application_id"]),
            900,
            approved=True,
            reason="Requisitos conferidos",
        ),
        training.decide_course_application(
            GUILD_ID,
            int(application["application_id"]),
            901,
            approved=False,
            reason="Decisão concorrente",
        ),
        return_exceptions=True,
    )
    assert len([result for result in results if isinstance(result, dict)]) == 1
    assert len([result for result in results if isinstance(result, ConflictError)]) == 1
