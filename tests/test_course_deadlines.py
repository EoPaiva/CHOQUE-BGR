import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from choque.config import Branding
from choque.course_system import CourseManagementService
from cogs.training_commands import TrainingCommands


async def prepare(bundle, *, minutes=60):
    courses = CourseManagementService(bundle["database"], bundle["audit"], clock=bundle["clock"])
    course = await courses.create_course(123, 456, internal_code="deadline", name="Deadline")
    for discord_id, name in ((991, "Alpha"), (992, "Bravo")):
        await courses.upsert_instructor(123, 456, discord_id=discord_id, display_name=name)
    cls = await courses.create_extra_class(
        123,
        456,
        course_id=course["id"],
        scheduled_at=bundle["clock"]() + minutes * 60_000,
        capacity=10,
    )
    return courses, cls


@pytest.mark.parametrize("role", ["PRIMARY", "AUXILIARY"])
async def test_invitation_deadline_is_capped_at_course_start(service_bundle, role):
    courses, cls = await prepare(service_bundle, minutes=10)
    invitation = await courses.create_next_staff_invitation(123, cls["id"], role=role)
    assert invitation["expires_at"] == cls["scheduled_at"]
    service_bundle["clock"].advance(10 * 60_000)
    assert not await courses.staff_invitation_is_live(invitation["id"])
    result = await courses.accept_staff_invitation(invitation["id"], invitation["discord_id"], 456)
    assert result["status"] == "EXPIRED"
    assert await courses.create_next_staff_invitation(123, cls["id"], role=role) is None


@pytest.mark.parametrize("minutes", [0, -1, -240])
async def test_no_invitation_for_started_class(service_bundle, minutes):
    courses, cls = await prepare(service_bundle, minutes=minutes)
    assert await courses.create_next_staff_invitation(123, cls["id"], role="PRIMARY") is None


async def test_legacy_two_hour_invitation_expires_at_thirty_minutes_after_restart(service_bundle):
    courses, cls = await prepare(service_bundle, minutes=180)
    invitation = await courses.create_next_staff_invitation(123, cls["id"], role="PRIMARY")
    await service_bundle["database"].execute(
        "UPDATE course_staff_invitations SET expires_at=created_at+7200000 WHERE id=?",
        (invitation["id"],),
    )
    service_bundle["clock"].advance(30 * 60_000)
    restarted = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    assert await restarted.create_next_staff_invitation(123, cls["id"], role="PRIMARY") is None
    expired = await restarted.expire_due_staff_invitations(123)
    assert [row["id"] for row in expired] == [invitation["id"]]
    following = await restarted.create_next_staff_invitation(123, cls["id"], role="PRIMARY")
    assert following["instructor_id"] != invitation["instructor_id"]
    assert following["expires_at"] == service_bundle["clock"]() + 30 * 60_000


async def test_legacy_invitation_cannot_be_accepted_or_declined_as_live_after_start(service_bundle):
    courses, cls = await prepare(service_bundle, minutes=5)
    invitation = await courses.create_next_staff_invitation(123, cls["id"], role="PRIMARY")
    await service_bundle["database"].execute(
        "UPDATE course_staff_invitations SET expires_at=created_at+7200000 WHERE id=?",
        (invitation["id"],),
    )
    service_bundle["clock"].advance(5 * 60_000)
    result = await courses.decline_staff_invitation(invitation["id"], invitation["discord_id"])
    assert result["status"] == "EXPIRED"
    assert await courses.create_next_staff_invitation(123, cls["id"], role="PRIMARY") is None


async def test_expiry_worker_closes_started_class_without_notifying_next(service_bundle):
    courses, cls = await prepare(service_bundle, minutes=10)
    invitation = await courses.create_next_staff_invitation(123, cls["id"], role="PRIMARY")
    service_bundle["clock"].advance(10 * 60_000)
    cog = TrainingCommands.__new__(TrainingCommands)
    cog.services = SimpleNamespace(course_system=courses, database=service_bundle["database"])
    cog._close_staff_invitation_message = AsyncMock()
    cog._send_volunteer_invite = AsyncMock()
    await cog.process_expired_staff_invitations(SimpleNamespace(id=123))
    cog._close_staff_invitation_message.assert_awaited_once()
    assert cog._close_staff_invitation_message.call_args.args[1]["id"] == invitation["id"]
    cog._send_volunteer_invite.assert_not_awaited()


async def test_cancelled_class_pending_invitation_is_closed_by_worker(service_bundle):
    courses, cls = await prepare(service_bundle)
    invitation = await courses.create_next_staff_invitation(123, cls["id"], role="PRIMARY")
    await courses.cancel_class(123, cls["id"], 456, "cancelada")
    expired = await courses.expire_due_staff_invitations(123)
    assert [row["id"] for row in expired] == [invitation["id"]]
    assert await courses.create_next_staff_invitation(123, cls["id"], role="PRIMARY") is None


async def test_slow_channel_send_crossing_start_skips_dm_and_disables_controls(service_bundle):
    courses, cls = await prepare(service_bundle, minutes=1)
    member = SimpleNamespace(send=AsyncMock())
    channel = SimpleNamespace(id=555, mention="<#555>")

    async def slow_send(**kwargs):
        service_bundle["clock"].advance(60_000)
        return SimpleNamespace(id=556, channel=channel)

    channel.send = AsyncMock(side_effect=slow_send)
    cog = TrainingCommands.__new__(TrainingCommands)
    cog.services = SimpleNamespace(course_system=courses, settings=service_bundle["settings"])
    cog.bot = SimpleNamespace(config=SimpleNamespace(branding=Branding()))
    cog._course_fallback_channel = AsyncMock(return_value=channel)
    cog._close_staff_invitation_message = AsyncMock()
    await cog._send_volunteer_invite(
        SimpleNamespace(id=123, get_member=lambda _: member),
        {**dict(cls), "course_name": "Deadline"},
        role="PRIMARY",
    )
    channel.send.assert_not_awaited()
    member.send.assert_not_awaited()
    cog._close_staff_invitation_message.assert_not_awaited()


async def test_synced_panels_do_not_skip_reminders_and_reminder_failure_keeps_staff_worker(
    monkeypatch,
):
    monkeypatch.setattr(
        "cogs.training_commands.source_cutover_is_read_only", AsyncMock(return_value=False)
    )
    cog = TrainingCommands.__new__(TrainingCommands)
    guild = SimpleNamespace(id=123)
    cog.bot = SimpleNamespace(check_mode=False, guilds=[guild])
    cog.services = SimpleNamespace(
        course_system=SimpleNamespace(
            clock=lambda: 1_700_000_000_000,
            generate_classes=AsyncMock(),
            retire_pending_staff_invitations=AsyncMock(return_value=[]),
        ),
        database=SimpleNamespace(
            fetchone=AsyncMock(
                return_value={
                    "schedule_status": "SYNCED",
                    "instructor_status": "SYNCED",
                }
            )
        ),
    )
    cog._start_reminders = SimpleNamespace(
        dispatch=AsyncMock(side_effect=RuntimeError("indisponível"))
    )
    cog.sync_role_based_staff = AsyncMock()
    cog.reconcile_departed_instructors = AsyncMock()
    cog._close_staff_invitation_message = AsyncMock()
    cog.dispatch_weekly_instructor_agenda = AsyncMock()
    cog.dispatch_unfilled_course_volunteers = AsyncMock()
    cog.reconcile_course_class_messages = AsyncMock()
    cog.reconcile_instructor_roster = AsyncMock()
    await TrainingCommands._refresh_course_schedule_loop.coro(cog)
    cog._start_reminders.dispatch.assert_awaited_once_with(cog.bot, guild)
    cog.dispatch_unfilled_course_volunteers.assert_not_awaited()


async def test_schedule_worker_continues_after_one_guild_fails():
    cog = TrainingCommands.__new__(TrainingCommands)
    guilds = [SimpleNamespace(id=123), SimpleNamespace(id=456)]
    cog.bot = SimpleNamespace(check_mode=False, guilds=guilds)
    cog._refresh_course_schedule_for_guild = AsyncMock(
        side_effect=[RuntimeError("guild indisponível"), None]
    )

    await TrainingCommands._refresh_course_schedule_loop.coro(cog)

    assert cog._refresh_course_schedule_for_guild.await_count == 2
    assert [call.args[0] for call in cog._refresh_course_schedule_for_guild.await_args_list] == guilds


@pytest.mark.parametrize("action", ["create", "accept", "decline"])
async def test_waiting_for_database_lock_cannot_cross_course_deadline(service_bundle, action):
    courses, cls = await prepare(service_bundle, minutes=1)
    invitation = await courses.create_next_staff_invitation(123, cls["id"], role="PRIMARY")
    clock = service_bundle["clock"]
    clock.advance(60_000 - 1)
    async with service_bundle["database"].transaction():
        if action == "create":
            operation = courses.create_next_staff_invitation(123, cls["id"], role="AUXILIARY")
        elif action == "accept":
            operation = courses.accept_staff_invitation(
                invitation["id"], invitation["discord_id"], 456
            )
        else:
            operation = courses.decline_staff_invitation(invitation["id"], invitation["discord_id"])
        pending = asyncio.create_task(operation)
        await asyncio.sleep(0)
        assert not pending.done()
        clock.advance(2)
    result = await pending
    if action == "create":
        assert result is None
    else:
        assert result["status"] == "EXPIRED"
