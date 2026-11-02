from __future__ import annotations

import asyncio
import copy
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
import pytest

from choque.rbac import PermissionService
from scripts import provision_invasion_channels as provisioner


class Role:
    def __init__(self, identifier, *, default=False, administrator=False):
        self.id, self.default = identifier, default
        self.permissions = discord.Permissions(
            view_channel=True, send_messages=True, administrator=administrator
        )

    def is_default(self):
        return self.default


class Member:
    def __init__(self, guild, identifier, roles, *, denied=(), bot=False):
        self.id, self.guild, self.roles = identifier, guild, [guild.default_role, *roles]
        self.denied, self.bot = set(denied), bot
        self.guild_permissions = discord.Permissions(
            manage_channels=bot, administrator=any(role.permissions.administrator for role in roles)
        )


class Channel:
    def __init__(self, guild, identifier, name, *, category=None, overwrites=None):
        self.guild, self.id, self.name = guild, identifier, name
        self.category_id = category.id if category else None
        self.overwrites = dict(overwrites or {})
        self.history = ["historical-message"]
        self.edit_count = 0

    async def edit(self, **kwargs):
        self.edit_count += 1
        self.guild.writes.append(("edit", self.id))
        for key in ("name", "overwrites"):
            if key in kwargs:
                setattr(self, key, kwargs[key])
        if "category" in kwargs:
            self.category_id = kwargs["category"].id if kwargs["category"] else None
        return self

    def permissions_for(self, member):
        # Discord's actual role aggregation: role allows win over other role
        # denies; the final member overwrite wins over role grants.
        if member.guild_permissions.administrator or member.id == self.guild.owner_id:
            return discord.Permissions.all()
        value = self.guild.default_role.permissions.value
        for role in member.roles:
            value |= role.permissions.value
        result = discord.Permissions(value)
        everyone = self.overwrites.get(self.guild.default_role, discord.PermissionOverwrite())
        allow, deny = everyone.pair()
        result.handle_overwrite(allow.value, deny.value)
        role_allow, role_deny = 0, 0
        for role in member.roles:
            if role.is_default():
                continue
            allow, deny = self.overwrites.get(role, discord.PermissionOverwrite()).pair()
            role_allow |= allow.value
            role_deny |= deny.value
        result.handle_overwrite(role_allow, role_deny)
        allow, deny = self.overwrites.get(member, discord.PermissionOverwrite()).pair()
        result.handle_overwrite(allow.value, deny.value)
        return result


class TextChannel(Channel):
    pass


class CategoryChannel(Channel):
    pass


class Guild:
    def __init__(self):
        self.id = provisioner.TARGET_GUILD_ID
        self.owner_id = 999
        self.default_role = Role(self.id, default=True)
        self.roles = [
            self.default_role,
            Role(1),
            Role(2),
            Role(3),
            Role(4),
            Role(5, administrator=True),
        ]
        self.channels, self.members, self.writes = [], [], []
        self.next_id = 100
        self.fail_creation_at = None
        self.fail_members = False

    async def fetch_channels(self):
        return list(self.channels)

    async def fetch_roles(self):
        return list(self.roles)

    async def fetch_channel(self, identifier):
        return next(channel for channel in self.channels if channel.id == identifier)

    async def fetch_member(self, identifier):
        return next(member for member in self.members if member.id == identifier)

    async def fetch_members(self, *, limit):
        assert limit is None
        for index, member in enumerate(self.members):
            if self.fail_members and index:
                raise RuntimeError("REST inventory unavailable")
            yield member

    def _create(self, kind, name, **kwargs):
        if self.fail_creation_at == self.next_id:
            raise RuntimeError("simulated create failure")
        channel = kind(
            self,
            self.next_id,
            name,
            category=kwargs.get("category"),
            overwrites=kwargs["overwrites"],
        )
        self.next_id += 1
        self.channels.append(channel)
        self.writes.append(("create", channel.id))
        return channel

    async def create_category(self, name, **kwargs):
        return self._create(CategoryChannel, name, **kwargs)

    async def create_text_channel(self, name, **kwargs):
        return self._create(TextChannel, name, **kwargs)


class Permissions:
    def __init__(self):
        self.grants = {
            1: {"invasion.settings", "invasion.participate"},
            2: {"invasion.participate"},
        }
        self.denies = {3: {"invasion.settings"}, 4: {"*"}}

    async def permissions_for(self, guild_id, role_ids):
        grants, denies = set(), set()
        for role_id in role_ids:
            grants.update(self.grants.get(role_id, ()))
            denies.update(self.denies.get(role_id, ()))
        return PermissionService._effective_permissions(grants, denies)

    async def resolve_member_access(self, guild_id, member_id):
        member = next(member for member in self.guild.members if member.id == member_id)
        return SimpleNamespace(denied_permissions=member.denied)

    async def has(self, member, permission):
        grants = await self.permissions_for(member.guild.id, [role.id for role in member.roles])
        return permission in grants and permission not in member.denied and "*" not in member.denied


class Settings:
    def __init__(self):
        self.values = {"member_role_id": 2}
        self.writes = []

    async def get(self, guild_id, key, default=None):
        return copy.deepcopy(self.values.get(key, default))

    async def set(self, guild_id, key, value, actor_id):
        self.writes.append(key)
        self.values[key] = copy.deepcopy(value)


@pytest.fixture
def environment(monkeypatch):
    monkeypatch.setattr(provisioner.discord, "TextChannel", TextChannel)
    monkeypatch.setattr(provisioner.discord, "CategoryChannel", CategoryChannel)
    guild, settings, permissions = Guild(), Settings(), Permissions()
    permissions.guild = guild
    role = {role.id: role for role in guild.roles}
    admin = Member(guild, 11, [role[1]])
    ordinary = Member(guild, 12, [role[2]])
    extra_deny = Member(guild, 13, [role[1], role[2], role[3]])
    personal_deny = Member(guild, 14, [role[1], role[2]], denied={"invasion.settings"})
    denied_all = Member(guild, 15, [role[1], role[2], role[4]])
    visitor = Member(guild, 16, [])
    platform_admin = Member(guild, 17, [role[5]], denied={"*"})
    bot_member = Member(guild, 99, [], bot=True)
    guild.members = [
        admin,
        ordinary,
        extra_deny,
        personal_deny,
        denied_all,
        visitor,
        platform_admin,
        bot_member,
    ]
    bot = SimpleNamespace(
        services=SimpleNamespace(
            settings=settings,
            permissions=permissions,
            database=SimpleNamespace(fetchall=AsyncMock(return_value=[(1,), (2,)])),
            audit=SimpleNamespace(record=AsyncMock()),
        )
    )
    return SimpleNamespace(
        guild=guild,
        settings=settings,
        bot=bot,
        bot_member=bot_member,
        admin=admin,
        ordinary=ordinary,
        extra_deny=extra_deny,
        personal_deny=personal_deny,
        denied_all=denied_all,
        visitor=visitor,
        platform_admin=platform_admin,
        permissions=permissions,
    )


async def execute(env, **kwargs):
    return await provisioner.provision_channels(env.bot, env.guild, env.bot_member, **kwargs)


def channel(env, key):
    return next(channel for channel in env.guild.channels if channel.id == env.settings.values[key])


async def add_legacy_panel(env):
    overwrites = await provisioner.canonical_overwrites(
        env.bot, env.guild, env.bot_member, env.settings
    )
    panel = TextChannel(env.guild, 777, "🎯・central-invasões", overwrites=overwrites)
    env.guild.channels.append(panel)
    env.settings.values["invasion_panel_channel_id"] = panel.id
    return panel


async def test_default_is_read_only_and_reports_seven_destinations(environment):
    result = await execute(environment)
    assert len(result["create"]) == 7
    assert not environment.guild.writes
    assert not environment.settings.writes
    environment.bot.services.audit.record.assert_not_awaited()


async def test_apply_idempotence_and_separate_admin_member_acl(environment):
    env = environment
    controller = SimpleNamespace(publish_or_refresh=AsyncMock())
    first = await execute(env, apply=True, controller=controller)
    await execute(env, apply=True, controller=controller)
    assert len(env.guild.channels) == 7
    assert len(env.guild.writes) == 7  # no second create/edit
    assert len(env.settings.values[provisioner.RECOVERY_KEY]["resources_created"]) == 7
    assert first["destinations"] == {key: env.settings.values[key] for key in first["destinations"]}
    assert [call.kwargs["audience"] for call in controller.publish_or_refresh.await_args_list] == [
        "admin",
        "member",
        "admin",
        "member",
    ]
    admin = channel(env, "invasion_panel_channel_id")
    member = channel(env, "invasion_member_channel_id")
    category = channel(env, provisioner.CATEGORY_KEY)
    logs = channel(env, "invasion_logs_channel_id")
    assert admin.permissions_for(env.admin).view_channel
    assert not admin.permissions_for(env.ordinary).view_channel
    assert category.permissions_for(env.ordinary).view_channel
    assert member.permissions_for(env.ordinary).view_channel
    assert not member.permissions_for(env.ordinary).send_messages
    assert not logs.permissions_for(env.ordinary).view_channel
    assert not logs.permissions_for(env.admin).send_messages
    assert logs.permissions_for(env.bot_member).send_messages
    for key in first["destinations"]:
        assert not channel(env, key).permissions_for(env.visitor).view_channel
        assert not channel(env, key).permissions_for(env.denied_all).view_channel
    assert channel(env, "invasion_chat_channel_id").permissions_for(env.ordinary).send_messages
    assert not channel(env, "invasion_chat_channel_id").permissions_for(env.ordinary).attach_files
    assert channel(env, "invasion_media_channel_id").permissions_for(env.ordinary).attach_files
    assert (
        not channel(env, "invasion_briefing_channel_id").permissions_for(env.ordinary).send_messages
    )


async def test_combined_role_deny_and_canonical_person_deny_override_admin_role_allow(environment):
    env = environment
    await execute(env, apply=True)
    admin = channel(env, "invasion_panel_channel_id")
    for member in (env.extra_deny, env.personal_deny):
        assert admin.overwrites[member].view_channel is False
        assert not admin.permissions_for(member).view_channel
        assert channel(env, "invasion_member_channel_id").permissions_for(member).view_channel
        assert not channel(env, "invasion_member_channel_id").permissions_for(member).send_messages
        assert not channel(env, "invasion_briefing_channel_id").permissions_for(member).attach_files


@pytest.mark.parametrize(
    ("permission", "setting"),
    [
        ("invasion.setup", "invasion_setup_role_ids"),
        ("invasion.manage", "invasion_responsible_role_ids"),
    ],
)
async def test_configured_operator_without_rank_only_reaches_private_operational_entry(
    environment, permission, setting
):
    env = environment
    operator_role, deny_role = Role(6), Role(7)
    env.guild.roles.extend([operator_role, deny_role])
    env.settings.values[setting] = [operator_role.id]
    env.permissions.denies[deny_role.id] = {permission}
    operator = Member(env.guild, 20, [operator_role])
    denied_role = Member(env.guild, 21, [operator_role, deny_role])
    denied_person = Member(env.guild, 22, [operator_role], denied={permission})
    env.guild.members.extend([operator, denied_role, denied_person])
    result = await execute(env, apply=True)
    assert operator_role.id in result["operational_entry_role_ids"]
    assert operator_role.id not in result["admin_role_ids"]
    assert operator_role.id not in result["member_role_ids"]
    assert await provisioner._can(
        env.permissions, env.guild, operator, permission, configured_roles={6}
    )
    assert not await provisioner._can(env.permissions, env.guild, operator, "invasion.participate")
    assert channel(env, provisioner.CATEGORY_KEY).permissions_for(operator).view_channel
    entry = channel(env, "invasion_member_channel_id")
    assert entry.permissions_for(operator).view_channel
    assert not entry.permissions_for(operator).send_messages
    assert not entry.permissions_for(operator).attach_files
    for member in (denied_role, denied_person):
        assert not channel(env, provisioner.CATEGORY_KEY).permissions_for(member).view_channel
        assert not entry.permissions_for(member).view_channel
        assert not await provisioner._can(
            env.permissions, env.guild, member, permission, configured_roles={6}
        )
    for key in (
        "invasion_panel_channel_id",
        "invasion_chat_channel_id",
        "invasion_media_channel_id",
        "invasion_briefing_channel_id",
        "invasion_logs_channel_id",
    ):
        assert not channel(env, key).permissions_for(operator).view_channel
        assert not channel(env, key).overwrites[operator_role].attach_files


async def test_canonical_manager_without_participation_gets_entry_only(environment):
    env = environment
    manager_role = Role(6)
    env.guild.roles.append(manager_role)
    env.permissions.grants[6] = {"invasion.manage"}
    manager = Member(env.guild, 20, [manager_role])
    env.guild.members.append(manager)
    await execute(env, apply=True)
    assert channel(env, "invasion_member_channel_id").permissions_for(manager).view_channel
    assert not channel(env, "invasion_panel_channel_id").permissions_for(manager).view_channel
    assert not channel(env, "invasion_media_channel_id").permissions_for(manager).view_channel


async def test_discord_administrator_bypasses_channel_deny_but_is_reported(environment):
    env = environment
    result = await execute(env, apply=True)
    assert env.platform_admin.id in result["administrator_bypass_member_ids"]
    admin = channel(env, "invasion_panel_channel_id")
    assert admin.overwrites[env.platform_admin].view_channel is False
    assert admin.permissions_for(env.platform_admin).view_channel  # Discord platform behavior
    assert not await provisioner._can(
        env.permissions, env.guild, env.platform_admin, "invasion.settings"
    )


async def test_legacy_panel_moved_and_restricted_without_deleting_history(environment):
    env = environment
    legacy = await add_legacy_panel(env)
    assert legacy.permissions_for(env.ordinary).view_channel
    await execute(env)  # check alone does not remove old grants
    assert legacy.permissions_for(env.ordinary).view_channel
    await execute(env, apply=True)
    assert channel(env, "invasion_panel_channel_id").id == 777
    assert legacy.history == ["historical-message"]
    assert not legacy.permissions_for(env.ordinary).view_channel
    assert legacy.category_id == env.settings.values[provisioner.CATEGORY_KEY]
    journal = env.settings.values[provisioner.RECOVERY_KEY]
    assert journal["edited"][0]["id"] == legacy.id
    assert journal["edited"][0]["category_id"] is None


@pytest.mark.parametrize("rogue_kind", ["role", "member", "denial"])
async def test_unknown_acl_never_overwritten_even_on_historical_panel(environment, rogue_kind):
    env = environment
    panel = await add_legacy_panel(env)
    target = env.visitor if rogue_kind == "member" else env.guild.roles[3]
    panel.overwrites[target] = discord.PermissionOverwrite(view_channel=rogue_kind != "denial")
    with pytest.raises(RuntimeError, match="Unknown ACL"):
        await execute(env, apply=True)
    assert not env.guild.writes
    assert not env.settings.writes
    assert panel.history


async def test_provisioned_acl_can_add_fresh_person_deny_but_rejects_unknown_drift(environment):
    env = environment
    await execute(env, apply=True)
    env.admin.denied.add("invasion.settings")
    await execute(env, apply=True)
    admin = channel(env, "invasion_panel_channel_id")
    assert not admin.permissions_for(env.admin).view_channel
    admin.overwrites[env.visitor] = discord.PermissionOverwrite(view_channel=True)
    before = len(env.guild.writes)
    with pytest.raises(RuntimeError, match="Unknown ACL"):
        await execute(env, apply=True)
    assert len(env.guild.writes) == before


async def test_partial_rest_member_inventory_blocks_before_creation(environment):
    environment.guild.fail_members = True
    with pytest.raises(RuntimeError, match="REST inventory"):
        await execute(environment, apply=True)
    assert not environment.guild.writes
    assert not environment.settings.writes


async def test_partial_creation_preserves_created_ids_and_retries_without_duplicates(environment):
    env = environment
    env.guild.fail_creation_at = 103
    with pytest.raises(RuntimeError, match="simulated create failure"):
        await execute(env, apply=True)
    assert len(env.guild.channels) == 3
    journal = env.settings.values[provisioner.RECOVERY_KEY]
    assert len(journal["created"]) == 3
    assert journal["status"] == "rolled_back"
    assert all(env.settings.values[item["key"]] == item["id"] for item in journal["created"])
    env.guild.fail_creation_at = None
    await execute(env, apply=True)
    assert len(env.guild.channels) == 7
    assert len({channel.name for channel in env.guild.channels}) == 7
    assert len(env.settings.values[provisioner.RECOVERY_KEY]["resources_created"]) == 7


async def test_prepublication_failure_rolls_back_historical_acl_move_and_settings(environment):
    env = environment
    legacy = await add_legacy_panel(env)
    before = provisioner.acl_fingerprint(legacy.overwrites)
    env.guild.fail_creation_at = 101  # category created, legacy moved, member create fails
    with pytest.raises(RuntimeError, match="simulated create failure"):
        await execute(env, apply=True)
    assert provisioner.acl_fingerprint(legacy.overwrites) == before
    assert legacy.category_id is None
    assert legacy.name == "🎯・central-invasões"
    assert legacy.history == ["historical-message"]
    assert env.settings.values["invasion_panel_channel_id"] == legacy.id
    assert len(env.guild.channels) == 2  # category and history preserved, never delete
    assert env.settings.values[provisioner.RECOVERY_KEY]["status"] == "rolled_back"
    env.guild.fail_creation_at = None
    await execute(env, apply=True)
    assert len(env.guild.channels) == 7


async def test_uncertain_publication_preserves_private_acl_and_can_retry(environment):
    env = environment
    legacy = await add_legacy_panel(env)
    controller = SimpleNamespace(
        publish_or_refresh=AsyncMock(side_effect=RuntimeError("publish failed"))
    )
    with pytest.raises(RuntimeError, match="publish failed"):
        await execute(env, apply=True, controller=controller)
    assert not legacy.permissions_for(env.ordinary).view_channel
    assert legacy.category_id == env.settings.values[provisioner.CATEGORY_KEY]
    assert legacy.history == ["historical-message"]
    assert env.settings.values[provisioner.RECOVERY_KEY]["status"] == "publication_pending"
    controller.publish_or_refresh.side_effect = None
    await execute(env, apply=True, controller=controller)
    assert len(env.guild.channels) == 7
    assert env.settings.values[provisioner.RECOVERY_KEY]["status"] == "applied"
    assert (
        env.settings.values[provisioner.RECOVERY_KEY]["historical_originals"][0]["name"]
        == "🎯・central-invasões"
    )


async def test_same_process_concurrent_apply_has_single_channel_set(environment):
    env = environment
    await asyncio.gather(execute(env, apply=True), execute(env, apply=True))
    assert len(env.guild.channels) == 7
    assert len(env.guild.writes) == 7


async def test_new_deny_failure_retains_previous_provisioned_proof_for_safe_retry(environment):
    env = environment
    await execute(env, apply=True)
    old = channel(env, "invasion_panel_channel_id")
    env.admin.denied.add("invasion.settings")
    original = env.bot.services.audit.record.side_effect
    env.bot.services.audit.record.side_effect = RuntimeError("audit unavailable")
    with pytest.raises(RuntimeError, match="audit unavailable"):
        await execute(env, apply=True)
    assert old.permissions_for(env.admin).view_channel
    env.bot.services.audit.record.side_effect = original
    await execute(env, apply=True)
    assert not old.permissions_for(env.admin).view_channel


async def test_acl_change_after_plan_is_rejected_before_writes(environment):
    env = environment
    await execute(env, apply=True)
    original_fetch = env.guild.fetch_channel
    calls = 0

    async def changed_fetch(identifier):
        nonlocal calls
        calls += 1
        result = await original_fetch(identifier)
        if calls == 8:  # seven planning reads, first apply preimage read
            result.overwrites[env.visitor] = discord.PermissionOverwrite(view_channel=True)
        return result

    env.guild.fetch_channel = changed_fetch
    before = len(env.guild.writes)
    with pytest.raises(RuntimeError, match="changed since planning"):
        await execute(env, apply=True)
    assert len(env.guild.writes) == before


async def test_unknown_destinations_duplicates_and_wrong_guild_fail_closed(environment):
    env = environment
    env.settings.values["invasion_panel_channel_id"] = 888
    with pytest.raises(RuntimeError, match="Configured invasion destination unavailable"):
        await execute(env, apply=True)
    env.settings.values.pop("invasion_panel_channel_id")
    env.guild.channels = [
        TextChannel(env.guild, 77, provisioner.SURFACES[0].name),
        TextChannel(env.guild, 78, provisioner.SURFACES[0].name),
    ]
    with pytest.raises(RuntimeError, match="Ambiguous"):
        await execute(env, apply=True)
    env.guild.id = 123
    with pytest.raises(RuntimeError, match="target not confirmed"):
        await execute(env, apply=True)
    assert not env.guild.writes


async def test_missing_roles_or_complete_admin_catalog_block_before_creation(environment):
    env = environment
    env.settings.values["member_role_id"] = 404
    with pytest.raises(RuntimeError, match="member roles unavailable"):
        await execute(env, apply=True)
    env.settings.values["member_role_id"] = 2
    env.permissions.grants[1] = {"invasion.participate"}
    env.guild.roles[-1].permissions.administrator = False
    with pytest.raises(RuntimeError, match="roles not determined"):
        await execute(env, apply=True)


async def test_category_is_exclusive_and_does_not_adopt_historical_extra_children(environment):
    env = environment
    await execute(env, apply=True)
    parent = channel(env, provisioner.CATEGORY_KEY)
    env.guild.channels.append(TextChannel(env.guild, 700, "unrelated-history", category=parent))
    before = len(env.guild.writes)
    with pytest.raises(RuntimeError, match="unrelated historical"):
        await execute(env, apply=True)
    assert len(env.guild.writes) == before


async def test_cli_check_uses_readonly_existing_database_rest_and_no_bootstrap(
    environment, monkeypatch, tmp_path
):
    env = environment
    path = tmp_path / "fixture.db"
    path.touch()
    config = SimpleNamespace(
        token="fixture-credential", default_guild_id=env.guild.id, database_path=path, branding=None
    )
    monkeypatch.setattr(provisioner.AppConfig, "load", lambda: config)
    connection = SimpleNamespace(execute=AsyncMock())
    connect = AsyncMock(return_value=connection)
    monkeypatch.setattr(provisioner.aiosqlite, "connect", connect)
    database = SimpleNamespace(connection=None, close=AsyncMock(), open=AsyncMock())
    monkeypatch.setattr(provisioner, "Database", lambda _: database)
    client = SimpleNamespace(
        login=AsyncMock(),
        close=AsyncMock(),
        fetch_guild=AsyncMock(return_value=env.guild),
        user=SimpleNamespace(id=env.bot_member.id),
    )
    monkeypatch.setattr(provisioner.discord, "Client", lambda **kwargs: client)
    monkeypatch.setattr(provisioner, "SettingsService", lambda _: env.settings)
    monkeypatch.setattr(provisioner, "ExistingCatalogPermissions", lambda _: env.permissions)
    monkeypatch.setattr(provisioner, "AuditService", lambda *args: env.bot.services.audit)
    core = AsyncMock(return_value={"apply": False})
    monkeypatch.setattr(provisioner, "provision_channels", core)
    monkeypatch.setattr(provisioner.logging, "disable", lambda _: None)
    assert await provisioner.run() == {"apply": False}
    assert "mode=ro" in connect.await_args.args[0]
    assert connect.await_args.kwargs["uri"]
    database.open.assert_not_awaited()
    assert core.await_args.kwargs == {"apply": False}
    assert any(
        call.args == ("PRAGMA query_only=ON",) for call in connection.execute.await_args_list
    )
    client.login.assert_awaited_once_with("fixture-credential")
    client.close.assert_awaited_once()
    database.close.assert_awaited_once()
