from __future__ import annotations

from types import SimpleNamespace

import pytest

from choque.discord_privacy import recruitment_review_channel_exposures
from choque.security import SecurityService


@pytest.mark.asyncio
async def test_discord_audit_reports_unauthorized_recruitment_reader(service_bundle) -> None:
    guild_id = 123
    channel_id = 4567
    unauthorized_role = SimpleNamespace(
        id=800,
        managed=False,
        permissions=SimpleNamespace(administrator=False),
    )
    default_role = SimpleNamespace(
        id=guild_id,
        managed=False,
        permissions=SimpleNamespace(administrator=False),
    )
    bot_role = SimpleNamespace(
        id=801,
        managed=True,
        permissions=SimpleNamespace(administrator=False),
    )

    class Channel:
        id = channel_id

        def __init__(self) -> None:
            self.guild = SimpleNamespace(id=guild_id)

        def permissions_for(self, role):
            return SimpleNamespace(view_channel=getattr(role, "id", None) in {800, 801})

        @property
        def overwrites(self):
            return {}

    channel = Channel()
    me = SimpleNamespace(
        id=999,
        roles=[default_role, bot_role],
        guild_permissions=SimpleNamespace(
            administrator=False,
            ban_members=False,
            kick_members=False,
            manage_guild=False,
            manage_channels=False,
            manage_webhooks=False,
        ),
    )
    guild = SimpleNamespace(
        id=guild_id,
        default_role=default_role,
        roles=[default_role, unauthorized_role, bot_role],
        me=me,
        members=[me],
        chunked=True,
        owner=None,
        get_channel=lambda requested_id: channel if requested_id == channel_id else None,
    )
    await service_bundle["settings"].set(
        guild_id, "recruitment_review_channel_id", channel_id, None
    )
    security = SecurityService(
        service_bundle["database"],
        service_bundle["settings"],
        service_bundle["audit"],
        service_bundle["permissions"],
    )

    findings = await security.audit_discord_guild(guild)

    assert {
        "code": "SENSITIVE_CHANNEL_UNAUTHORIZED:recruitment_review_channel_id:ROLE:800",
        "severity": "CRITICAL",
    } in findings
    assert all("ROLE:801" not in finding["code"] for finding in findings)


@pytest.mark.asyncio
async def test_recruitment_privacy_uses_combined_member_access_after_role_grant() -> None:
    default_role = SimpleNamespace(
        id=123,
        managed=False,
        permissions=SimpleNamespace(administrator=False),
    )
    granted_role = SimpleNamespace(
        id=810,
        managed=False,
        permissions=SimpleNamespace(administrator=False),
    )
    denied_role = SimpleNamespace(
        id=811,
        managed=False,
        permissions=SimpleNamespace(administrator=False),
    )
    bot_role = SimpleNamespace(
        id=812,
        managed=True,
        permissions=SimpleNamespace(administrator=False),
    )
    member = SimpleNamespace(
        id=900,
        roles=[default_role, granted_role, denied_role],
        guild_permissions=SimpleNamespace(administrator=False),
    )
    bot_member = SimpleNamespace(id=999, roles=[default_role, bot_role])
    guild = SimpleNamespace(
        id=123,
        default_role=default_role,
        roles=[default_role, granted_role, denied_role, bot_role],
        members=[member, bot_member],
        me=bot_member,
        chunked=True,
    )

    class Channel:
        def __init__(self) -> None:
            self.guild = SimpleNamespace(id=123)
            self.overwrites = {}

        def permissions_for(self, target):
            return SimpleNamespace(
                view_channel=target is member or getattr(target, "id", None) in {810, 812}
            )

    class CombinedAccess:
        async def permissions_for(self, _guild_id, role_ids, **_kwargs):
            return {"recruitment.read"} if 810 in role_ids else set()

        async def has(self, target, permission):
            assert target is member
            assert permission == "recruitment.read"
            return False  # A second role or member override DENYs the grant.

    exposures = await recruitment_review_channel_exposures(
        guild, Channel(), CombinedAccess()
    )

    assert "ROLE:810" not in exposures
    assert "MEMBER:900" in exposures
