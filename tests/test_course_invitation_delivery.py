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


async def test_invitation_message_shows_durable_thirty_minute_timer_and_persists_projection(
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

    assert len(channel.sent) == 1
    invitation = await service_bundle["database"].fetchone(
        "SELECT * FROM course_staff_invitations WHERE class_id=? AND role='PRIMARY'",
        (cls["id"],),
    )
    deadline = int(invitation["expires_at"]) // 1000
    description = channel.sent[0]["embed"].description
    assert f"<t:{deadline}:R>" in description
    assert f"<t:{deadline}:F>" in description
    assert invitation["expires_at"] == clock() + 30 * 60_000
    assert invitation["channel_id"] == channel.id
    assert invitation["message_id"] == 901
    custom_ids = {item.custom_id for item in channel.sent[0]["view"].children}
    assert custom_ids == {
        f"course.staff_invitation.accept.{invitation['id']}",
        f"course.staff_invitation.decline.{invitation['id']}",
    }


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
    assert add_view.call_args.kwargs["message_id"] == 74


async def test_accept_invitation_acknowledges_discord_before_domain_and_panel_work():
    events: list[str] = []

    async def record(name: str, *args, **kwargs):
        events.append(name)

    def recorder(name: str):
        async def callback(*args, **kwargs):
            await record(name, *args, **kwargs)

        return callback

    async def accept_result(*args, **kwargs):
        await record("domain", *args, **kwargs)
        return {"status": "ACCEPTED", "class_id": 52}

    course_system = SimpleNamespace(accept_staff_invitation=AsyncMock(side_effect=accept_result))
    cog = SimpleNamespace(refresh_course_surfaces=AsyncMock(side_effect=recorder("refresh")))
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
    assert events.index("defer") < events.index("domain")
    assert events.index("followup") < events.index("refresh")
    interaction.response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
    interaction.followup.send.assert_awaited_once()
