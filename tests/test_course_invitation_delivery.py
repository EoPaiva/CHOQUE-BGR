from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from choque.config import Branding
from choque.course_system import CourseManagementService
from cogs.training_commands import InstructorVolunteerView, TrainingCommands


class FakeChannel:
    def __init__(self, channel_id: int = 777) -> None:
        self.id = channel_id
        self.mention = f"<#{channel_id}>"
        self.sent: list[dict] = []

    async def send(self, **kwargs):
        self.sent.append(kwargs)
        return SimpleNamespace(id=900 + len(self.sent), channel=self)


async def test_legacy_invitation_sender_cannot_create_or_deliver_new_projection(
    service_bundle,
):
    clock = service_bundle["clock"]
    courses = CourseManagementService(
        service_bundle["database"], service_bundle["audit"], clock=clock
    )
    course = await courses.create_course(
        123, 456, internal_code="timer-discord", name="Timer Discord"
    )
    await courses.upsert_instructor(123, 456, discord_id=991, display_name="Instrutor")
    cls = await courses.create_extra_class(
        123,
        456,
        course_id=course["id"],
        scheduled_at=clock() + 86_400_000,
        capacity=10,
    )
    channel = FakeChannel()
    guild = SimpleNamespace(id=123, get_member=lambda _discord_id: None)
    cog = TrainingCommands.__new__(TrainingCommands)
    cog.services = SimpleNamespace(
        course_system=courses,
        settings=service_bundle["settings"],
    )
    cog.bot = SimpleNamespace(
        config=SimpleNamespace(branding=Branding()),
        user=SimpleNamespace(id=456),
    )
    cog._course_fallback_channel = AsyncMock(return_value=channel)

    await cog._send_volunteer_invite(
        guild,
        {
            "id": cls["id"],
            "course_name": course["name"],
            "scheduled_at": cls["scheduled_at"],
        },
        role="PRIMARY",
    )

    assert channel.sent == []
    invitation = await service_bundle["database"].fetchone(
        "SELECT * FROM course_staff_invitations WHERE class_id=? AND role='PRIMARY'",
        (cls["id"],),
    )
    assert invitation is None


async def test_cog_load_restores_pending_invitation_view_before_guild_cache_is_ready():
    add_view = Mock()
    cog = TrainingCommands.__new__(TrainingCommands)
    cog.bot = SimpleNamespace(check_mode=True, guilds=[], add_view=add_view)
    cog.services = SimpleNamespace(
        training=SimpleNamespace(persistent_events=AsyncMock(return_value=[])),
        database=SimpleNamespace(fetchall=AsyncMock(return_value=[])),
        course_system=SimpleNamespace(
            pending_staff_invitations=AsyncMock(
                return_value=[
                    {
                        "id": 41,
                        "class_id": 52,
                        "guild_id": 63,
                        "role": "AUXILIARY",
                        "message_id": 74,
                        "dm_message_id": None,
                    }
                ]
            )
        ),
    )

    await cog.cog_load()

    view = add_view.call_args.args[0]
    assert view.invitation_id == 41
    assert view.class_id == 52
    assert view.guild_id == 63
    assert view.role == "AUXILIARY"
    assert all(item.disabled for item in view.children)
    assert add_view.call_args.kwargs["message_id"] == 74


async def test_legacy_invitation_click_retires_queue_without_assigning_staff():
    events: list[str] = []

    async def record(name: str, *args, **kwargs):
        events.append(name)

    def recorder(name: str):
        async def callback(*args, **kwargs):
            await record(name, *args, **kwargs)

        return callback

    async def retire_result(*args, **kwargs):
        await record("retire", *args, **kwargs)
        return []

    course_system = SimpleNamespace(
        accept_staff_invitation=AsyncMock(),
        retire_pending_staff_invitations=AsyncMock(side_effect=retire_result),
    )
    cog = SimpleNamespace(_close_staff_invitation_message=AsyncMock())
    bot = SimpleNamespace(
        services=SimpleNamespace(course_system=course_system),
        get_cog=lambda _name: cog,
    )
    guild = SimpleNamespace(id=63)
    profile = {"discord_id": 991}
    view = InstructorVolunteerView(41, 52, role="PRIMARY", guild_id=63)
    view._guild_and_profile = AsyncMock(return_value=(bot, guild, profile))
    interaction = SimpleNamespace(
        user=SimpleNamespace(id=991),
        response=SimpleNamespace(defer=AsyncMock(side_effect=recorder("defer"))),
        followup=SimpleNamespace(send=AsyncMock(side_effect=recorder("followup"))),
        message=SimpleNamespace(edit=AsyncMock(side_effect=recorder("edit"))),
    )

    await view.accept(interaction)

    assert events[0] == "defer"
    assert events.index("defer") < events.index("retire")
    interaction.response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
    interaction.followup.send.assert_awaited_once()
    course_system.accept_staff_invitation.assert_not_awaited()
