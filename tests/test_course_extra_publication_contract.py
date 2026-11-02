from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from zoneinfo import ZoneInfo

import discord
import pytest

import cogs.training_commands as training_commands
from choque.config import Branding
from choque.course_system import CourseManagementService
from cogs.training_commands import ExtraCourseModal, TrainingCommands

SCHEDULE_CHANNEL_ID = 1543694594443714610
GUILD_ID = 1541908574463070311


class FakeTextChannel:
    def __init__(self, channel_id: int) -> None:
        self.id = channel_id
        self.sent_message = SimpleNamespace(id=7102)
        self.send = AsyncMock(return_value=self.sent_message)
        self.fetch_message = AsyncMock(return_value=self.sent_message)

    def history(self, *, limit: int):
        async def empty():
            if False:
                yield None

        return empty()


@pytest.mark.asyncio
async def test_extra_course_modal_publishes_to_schedule_immediately(monkeypatch):
    schedule = FakeTextChannel(SCHEDULE_CHANNEL_ID)
    monkeypatch.setattr(training_commands.discord, "TextChannel", FakeTextChannel)
    created = AsyncMock(return_value={"id": 66})
    publisher = AsyncMock(return_value=schedule.sent_message)
    cog = SimpleNamespace(
        _configured_surface=AsyncMock(return_value=schedule),
        publish_course_class_message=publisher,
        schedule_course_surface_refresh=Mock(),
        publish_configured_course_panels=AsyncMock(),
    )
    bot = SimpleNamespace(
        services=SimpleNamespace(course_system=SimpleNamespace(create_extra_class=created)),
        get_cog=lambda name: cog if name == "TrainingCommands" else None,
    )
    monkeypatch.setattr(training_commands, "get_bot", lambda interaction: bot)
    monkeypatch.setattr(
        training_commands, "require_member", AsyncMock(return_value=SimpleNamespace(id=900))
    )
    scheduled_at = int(
        datetime(2026, 9, 28, 20, tzinfo=ZoneInfo("America/Sao_Paulo")).timestamp() * 1000
    )
    monkeypatch.setattr(
        training_commands, "parse_course_datetime", AsyncMock(return_value=scheduled_at)
    )
    guild = SimpleNamespace(
        id=GUILD_ID,
        get_channel=lambda channel_id: schedule if channel_id == schedule.id else None,
    )
    interaction = SimpleNamespace(
        guild=guild,
        response=SimpleNamespace(defer=AsyncMock(), send_message=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )
    modal = ExtraCourseModal(course_id=5, instructor_id=3)
    modal.scheduled_at._value = "2026-09-28 20:00"
    modal.capacity._value = "20"

    await modal.on_submit(interaction)

    interaction.response.defer.assert_awaited_once()
    assert created.await_args.kwargs["channel_id"] == schedule.id
    publisher.assert_awaited_once_with(guild, 66)
    cog.publish_configured_course_panels.assert_not_awaited()
    assert "publicada" in interaction.followup.send.await_args.args[0].lower()


@pytest.mark.asyncio
async def test_extra_course_next_week_uses_schedule_channel_in_rolling_window(monkeypatch):
    schedule = FakeTextChannel(SCHEDULE_CHANNEL_ID)
    old_channel = FakeTextChannel(8000)
    monkeypatch.setattr(training_commands.discord, "TextChannel", FakeTextChannel)
    now = int(datetime(2026, 9, 27, 12, tzinfo=ZoneInfo("America/Sao_Paulo")).timestamp() * 1000)
    scheduled_at = int(
        datetime(2026, 9, 28, 20, tzinfo=ZoneInfo("America/Sao_Paulo")).timestamp() * 1000
    )
    row = {
        "id": 66,
        "course_id": 5,
        "status": "SCHEDULED",
        "scheduled_at": scheduled_at,
        "extra": 1,
        "channel_id": old_channel.id,
        "message_id": None,
    }
    database = SimpleNamespace(fetchone=AsyncMock(), execute=AsyncMock())
    course_system = SimpleNamespace(classes=AsyncMock(return_value=[row]), clock=lambda: now)
    services = SimpleNamespace(course_system=course_system, database=database)
    bot = SimpleNamespace(user=SimpleNamespace(id=900), services=services)
    cog = SimpleNamespace(
        bot=bot,
        services=services,
        _configured_surface=AsyncMock(return_value=schedule),
        _delete_course_class_message=AsyncMock(return_value=True),
    )
    guild = SimpleNamespace(
        id=GUILD_ID,
        get_channel=lambda channel_id: {
            schedule.id: schedule,
            old_channel.id: old_channel,
        }.get(channel_id),
    )
    monkeypatch.setattr(
        training_commands,
        "configured_course_timezone",
        AsyncMock(return_value="America/Sao_Paulo"),
    )
    monkeypatch.setattr(
        training_commands,
        "build_course_class_embed",
        AsyncMock(return_value=discord.Embed(title="Curso extra")),
    )

    message = await TrainingCommands.publish_course_class_message(cog, guild, 66)

    assert message is schedule.sent_message
    schedule.send.assert_awaited_once()
    old_channel.send.assert_not_awaited()
    assert database.execute.await_args.args[1][:2] == (schedule.id, schedule.sent_message.id)


@pytest.mark.asyncio
async def test_extra_course_old_card_is_removed_before_schedule_republication(monkeypatch):
    schedule = FakeTextChannel(SCHEDULE_CHANNEL_ID)
    old_channel = FakeTextChannel(8000)
    monkeypatch.setattr(training_commands.discord, "TextChannel", FakeTextChannel)
    now = int(datetime(2026, 9, 27, 12, tzinfo=ZoneInfo("America/Sao_Paulo")).timestamp() * 1000)
    row = {
        "id": 66,
        "course_id": 5,
        "status": "SCHEDULED",
        "scheduled_at": now + 60_000,
        "extra": 1,
        "channel_id": old_channel.id,
        "message_id": 7001,
    }
    services = SimpleNamespace(
        course_system=SimpleNamespace(classes=AsyncMock(return_value=[row]), clock=lambda: now),
        database=SimpleNamespace(fetchone=AsyncMock(), execute=AsyncMock()),
    )
    cog = SimpleNamespace(
        services=services,
        bot=SimpleNamespace(user=SimpleNamespace(id=900), services=services),
        _configured_surface=AsyncMock(return_value=schedule),
        _delete_course_class_message=AsyncMock(return_value=True),
    )
    guild = SimpleNamespace(
        id=GUILD_ID,
        get_channel=lambda channel_id: {
            schedule.id: schedule,
            old_channel.id: old_channel,
        }.get(channel_id),
    )
    monkeypatch.setattr(
        training_commands,
        "configured_course_timezone",
        AsyncMock(return_value="America/Sao_Paulo"),
    )
    monkeypatch.setattr(
        training_commands,
        "build_course_class_embed",
        AsyncMock(return_value=discord.Embed(title="Curso extra")),
    )

    message = await TrainingCommands.publish_course_class_message(cog, guild, 66)

    assert message is None
    cog._delete_course_class_message.assert_awaited_once_with(guild, row)
    schedule.send.assert_not_awaited()


@pytest.mark.asyncio
async def test_reconciliation_recovers_existing_extra_next_week_without_duplication(
    service_bundle, monkeypatch
):
    schedule = FakeTextChannel(SCHEDULE_CHANNEL_ID)
    monkeypatch.setattr(training_commands.discord, "TextChannel", FakeTextChannel)
    clock = service_bundle["clock"]
    clock.value = int(
        datetime(2026, 9, 27, 12, tzinfo=ZoneInfo("America/Sao_Paulo")).timestamp() * 1000
    )
    monday = int(datetime(2026, 9, 28, 20, tzinfo=ZoneInfo("America/Sao_Paulo")).timestamp() * 1000)
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=clock
    )
    course = await courses.create_course(
        GUILD_ID, 900, internal_code="extra_recovery", name="Códigos Q"
    )
    created = await courses.create_extra_class(
        GUILD_ID,
        900,
        course_id=course["id"],
        scheduled_at=monday,
        capacity=20,
        channel_id=schedule.id,
    )
    services = SimpleNamespace(
        course_system=courses,
        database=service_bundle["database"],
        settings=service_bundle["settings"],
    )
    bot = SimpleNamespace(
        user=SimpleNamespace(id=900),
        config=SimpleNamespace(branding=Branding()),
        services=services,
    )
    cog = SimpleNamespace(
        bot=bot,
        services=services,
        _week_window=TrainingCommands._week_window,
        _schedule_window=getattr(
            TrainingCommands, "_schedule_window", TrainingCommands._week_window
        ),
        _configured_surface=AsyncMock(return_value=schedule),
        _remove_course_messages_outside_week=AsyncMock(return_value=True),
        _clean_orphan_course_cards=AsyncMock(return_value=0),
    )
    cog.publish_course_class_message = lambda guild_arg, class_id, **kwargs: (
        TrainingCommands.publish_course_class_message(cog, guild_arg, class_id, **kwargs)
    )
    guild = SimpleNamespace(
        id=GUILD_ID,
        get_channel=lambda channel_id: schedule if channel_id == schedule.id else None,
    )
    monkeypatch.setattr(
        training_commands,
        "build_course_class_embed",
        AsyncMock(return_value=discord.Embed(title="Curso extra")),
    )

    first = await TrainingCommands.reconcile_course_class_messages(
        cog, guild, update_existing=False
    )
    second = await TrainingCommands.reconcile_course_class_messages(
        cog, guild, update_existing=False
    )

    assert first == second == [created["id"]]
    schedule.send.assert_awaited_once()
    rows = await courses.classes(GUILD_ID, class_id=created["id"])
    assert rows[0]["message_id"] == schedule.sent_message.id
    assert rows[0]["channel_id"] == schedule.id
