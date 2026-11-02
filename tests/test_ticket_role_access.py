from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from choque.errors import ValidationError
from choque.ticket_access import ticket_staff_allowed
from cogs.ticket_commands import TicketCommands

from .conftest import GUILD_ID


async def test_exclusive_ticket_role_is_checked_before_discord_admin_bypass(service_bundle):
    settings, permissions = service_bundle["settings"], service_bundle["permissions"]
    member = SimpleNamespace(
        id=77,
        guild=SimpleNamespace(id=GUILD_ID, owner_id=77),
        roles=[],
        guild_permissions=SimpleNamespace(administrator=True),
    )
    assert await permissions.has(member, "ticket.view")
    await settings.set(GUILD_ID, "ticket_role_exclusive", True, 77)
    await settings.set(GUILD_ID, "ticket_responsible_role_id", 900, 77)
    assert not await permissions.has(member, "ticket.view")
    assert not await permissions.has(member, "ticket.manage")
    assert await permissions.has(member, "member.edit")
    member.roles = [SimpleNamespace(id=900)]
    assert await permissions.has(member, "ticket.view")
    member.roles = []
    assert not await permissions.has(member, "ticket.view")


async def test_role_policy_fails_closed_and_is_guild_scoped(service_bundle):
    settings = service_bundle["settings"]
    await settings.set(GUILD_ID, "ticket_role_exclusive", True, 77)
    assert not await ticket_staff_allowed(settings, GUILD_ID, role_ids=[900])
    await settings.set(GUILD_ID, "ticket_responsible_role_id", 900, 77)
    assert await ticket_staff_allowed(settings, GUILD_ID, role_ids=[900])
    assert not await ticket_staff_allowed(settings, GUILD_ID, discord_id=456)
    assert await ticket_staff_allowed(settings, GUILD_ID + 1, role_ids=[])


def channel_fixture(bundle):
    def role(id):
        item = MagicMock(spec=discord.Role)
        item.id = id
        return item

    everyone, responsible, command = role(123), role(900), role(901)
    requester, bot, participant = MagicMock(), MagicMock(), MagicMock()
    requester.id, bot.id, participant.id = 456, 999, 888
    roles = {900: responsible, 901: command}
    guild = SimpleNamespace(
        id=GUILD_ID,
        default_role=everyone,
        me=bot,
        get_role=roles.get,
        get_member=lambda id: participant,
    )
    cog = TicketCommands.__new__(TicketCommands)
    cog.services = SimpleNamespace(**bundle)
    cog.bot = SimpleNamespace(services=cog.services)
    cog.services.tickets = SimpleNamespace(
        participants=AsyncMock(return_value=[{"discord_id": 888}])
    )
    return cog, guild, requester, responsible, command, participant


async def test_exclusive_overwrites_keep_author_role_bot_without_command_or_participant(
    service_bundle,
):
    settings = service_bundle["settings"]
    await settings.set(GUILD_ID, "ticket_role_exclusive", True, 77)
    await settings.set(GUILD_ID, "ticket_responsible_role_id", 900, 77)
    await service_bundle["database"].execute(
        "INSERT INTO rbac_bindings(guild_id,role_id,profile,created_at,created_by) VALUES (123,901,'COMANDO',1,77)"
    )
    cog, guild, requester, role, command, participant = channel_fixture(service_bundle)
    overwrites = await cog._ticket_overwrites(guild, requester, 1)
    assert overwrites[guild.default_role].view_channel is False
    assert overwrites[requester].view_channel is True
    assert overwrites[role].view_channel is True
    assert overwrites[guild.me].view_channel is True
    assert command not in overwrites and participant not in overwrites
    archive = await cog._ticket_overwrites(
        guild, requester, 1, include_requester=False, include_operational=False
    )
    assert requester not in archive and role in archive
    assert command not in archive and participant not in archive


async def test_exclusive_new_room_rejects_missing_staff_role(service_bundle):
    await service_bundle["settings"].set(GUILD_ID, "ticket_role_exclusive", True, 77)
    cog, guild, requester, *_ = channel_fixture(service_bundle)
    with pytest.raises(ValidationError):
        await cog._ticket_overwrites(guild, requester)


async def test_web_role_projection_requires_current_enabled_mapping(service_bundle):
    settings, db = service_bundle["settings"], service_bundle["database"]
    await service_bundle["permissions"].ensure_defaults(GUILD_ID)
    await settings.set(GUILD_ID, "ticket_role_exclusive", True, 77)
    await settings.set(GUILD_ID, "ticket_responsible_role_id", 900, 77)
    profile = await db.fetchone(
        "SELECT id FROM access_profiles WHERE guild_id=? AND code='MEMBRO'", (GUILD_ID,)
    )
    member = await db.fetchone(
        "SELECT id FROM members WHERE guild_id=? AND discord_id=456", (GUILD_ID,)
    )
    await db.execute(
        "UPDATE members SET identity_sync_status='SYNCED',discord_present=1,discord_roles_synced_at=1 WHERE id=?",
        (member["id"],),
    )
    mapping = await db.execute(
        "INSERT INTO discord_role_mappings(guild_id,discord_role_id,mapping_type,internal_code,display_name,priority,access_profile_id,enabled,created_at,updated_at,created_by) VALUES (123,900,'ACCESS','TICKET_TEST','Tickets',10,?,1,1,1,77)",
        (profile["id"],),
    )
    await db.execute(
        "INSERT INTO member_access_profiles VALUES (?,?,?,?,1,1)",
        (member["id"], profile["id"], mapping, 900),
    )
    assert await ticket_staff_allowed(settings, GUILD_ID, discord_id=456)
    assert not await ticket_staff_allowed(settings, GUILD_ID, discord_id=999)
    await db.execute("UPDATE discord_role_mappings SET enabled=0 WHERE id=?", (mapping,))
    assert not await ticket_staff_allowed(settings, GUILD_ID, discord_id=456)


def test_web_wildcard_does_not_bypass_ticket_role():
    from command_center.security import WebActor

    actor = WebActor(
        guild_id=123,
        discord_id=456,
        member_id=1,
        profile="ADMINISTRADOR",
        profile_name="Admin",
        permissions=frozenset({"*"}),
        authorization_version=1,
        rank_id=None,
        primary_position_id=None,
        primary_position_code=None,
        primary_position_name=None,
        functions=(),
        discord_roles_synced_at=1,
        identity_sync_status="SYNCED",
        discord_present=True,
        technical_bootstrap=True,
        correlation_id="test",
        session_issued_at=1,
        ticket_access_restricted=True,
    )
    assert not actor.can("ticket.view")
    assert not actor.can("ticket.review")
    assert actor.can("member.edit")


async def test_legacy_recruitment_permission_cannot_bypass_ticket_role(service_bundle, monkeypatch):
    from choque.errors import PermissionDenied
    from cogs import ticket_commands as module

    actor = SimpleNamespace(id=456, guild=SimpleNamespace(id=GUILD_ID), roles=[])
    await service_bundle["settings"].set(GUILD_ID, "ticket_role_exclusive", True, 77)
    await service_bundle["settings"].set(GUILD_ID, "ticket_responsible_role_id", 900, 77)
    interaction = SimpleNamespace(
        client=SimpleNamespace(services=SimpleNamespace(**service_bundle)),
        response=SimpleNamespace(send_message=AsyncMock(), defer=AsyncMock()),
    )
    monkeypatch.setattr(module, "require_reviewer", AsyncMock(return_value=actor))
    pending = AsyncMock()
    interaction.client.services.tickets = SimpleNamespace(pending=pending, decide=AsyncMock())
    with pytest.raises(PermissionDenied):
        await module.open_queue(
            interaction, ("CANDIDACY",), permission="recruitment.review", module="RECRUITMENT"
        )
    pending.assert_not_awaited()
    modal = module.TicketDecisionModal(
        1, True, ticket_type="CANDIDACY", permission="recruitment.review", module="RECRUITMENT"
    )
    with pytest.raises(PermissionDenied):
        await modal.on_submit(interaction)
    interaction.client.services.tickets.decide.assert_not_awaited()
    actor.roles = [SimpleNamespace(id=900)]
    assert (
        await module.require_service_ticket_reviewer(
            interaction, "recruitment.review", "RECRUITMENT"
        )
        is actor
    )


async def test_shared_launcher_has_no_ticket_counts_or_database_lookup():
    from choque.config import Branding
    from cogs.ticket_commands import build_admin_queue_embed

    pending = AsyncMock()
    bot = SimpleNamespace(
        config=SimpleNamespace(branding=Branding()),
        services=SimpleNamespace(
            settings=SimpleNamespace(get=AsyncMock(return_value=True)),
            tickets=SimpleNamespace(pending_counts=pending),
        ),
    )
    embed = await build_admin_queue_embed(bot, 123)
    pending.assert_not_awaited()
    assert "Equipe de Tickets" in embed.description
    assert not embed.fields


async def test_ticket_operator_rechecks_role_removal_by_rest(service_bundle):
    from cogs.ticket_commands import has_ticket_operator_access

    settings = service_bundle["settings"]
    await settings.set(123, "ticket_role_exclusive", True, 456)
    await settings.set(123, "ticket_responsible_role_id", 900, 456)
    guild = SimpleNamespace(id=123)
    actor = SimpleNamespace(id=456, guild=guild, roles=[SimpleNamespace(id=900)])
    guild.fetch_member = AsyncMock(return_value=SimpleNamespace(id=456, guild=guild, roles=[]))
    bot = SimpleNamespace(
        services=SimpleNamespace(
            settings=settings, permissions=SimpleNamespace(has=AsyncMock(return_value=True))
        )
    )
    assert not await has_ticket_operator_access(bot, actor)
    bot.services.permissions.has.assert_not_awaited()


async def test_legacy_support_role_and_explicit_deny_are_preserved(service_bundle):
    from cogs.ticket_commands import has_ticket_operator_access, ticket_operator_role_ids

    settings = service_bundle["settings"]
    await settings.set(123, "ticket_responsible_role_id", 900, 456)
    await settings.set(123, "ticket_support_role_ids", [901], 456)
    guild = SimpleNamespace(id=123)
    actor = SimpleNamespace(id=456, guild=guild, roles=[SimpleNamespace(id=901)])
    guild.fetch_member = AsyncMock(return_value=actor)
    permissions = SimpleNamespace(
        has=AsyncMock(return_value=False),
        resolve_member_access=AsyncMock(
            return_value=SimpleNamespace(denied_permissions={"ticket.manage"})
        ),
        permissions_for=AsyncMock(return_value=set()),
    )
    bot = SimpleNamespace(services=SimpleNamespace(settings=settings, permissions=permissions))
    assert await ticket_operator_role_ids(bot, 123) == {900, 901}
    assert not await has_ticket_operator_access(bot, actor)
    await settings.set(123, "ticket_role_exclusive", True, 456)
    assert await ticket_operator_role_ids(bot, 123) == {900}
