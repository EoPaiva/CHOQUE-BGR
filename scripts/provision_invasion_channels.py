"""Plan/apply the exclusive Invasions category through REST, preserving history.

The default CLI is a read-only check (including SQLite). ``--apply`` is a separate
operator action and never starts Gateway, runs migrations or enables modules.
The async API accepts the running bot's services and optional panel controller.
Discord Administrator/owner bypass channel denies; application RBAC must still
be checked on every click. Member-specific denies close Discord's role-allow
precedence when canonical RBAC denies one of several roles or a person.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import aiosqlite  # noqa: E402
import discord  # noqa: E402

from choque.audit import AuditService  # noqa: E402
from choque.channel_names import (  # noqa: E402
    format_category_name,
    format_channel_name,
    normalize_stylized_label,
)
from choque.config import AppConfig  # noqa: E402
from choque.database import Database  # noqa: E402
from choque.rbac import PROFILE_METADATA, PermissionService  # noqa: E402
from choque.settings import SettingsService  # noqa: E402
from scripts.activate_invasion_panel import (  # noqa: E402
    acl_fingerprint,
    canonical_overwrites,
)

TARGET_GUILD_ID = 1146622062895579186
CATEGORY_KEY = "invasion_category_id"
CATEGORY_NAME = format_category_name(9, "INVASÕES")
RECOVERY_KEY = "invasion_channels_recovery"
REASON = "Separação autorizada de administração e participação de Invasões"
_LOCKS: dict[int, asyncio.Lock] = {}


@dataclass(frozen=True)
class Surface:
    key: str
    name: str
    private: bool = False
    member_send: bool = False
    member_upload: bool = False
    admin_send: bool = True


SURFACES = (
    Surface(
        "invasion_panel_channel_id",
        format_channel_name("Administracao invasoes", "🛡️"),
        private=True,
    ),
    Surface("invasion_member_channel_id", format_channel_name("Participar invasoes", "🎯")),
    Surface(
        "invasion_chat_channel_id", format_channel_name("Chat invasoes", "💬"), member_send=True
    ),
    Surface("invasion_briefing_channel_id", format_channel_name("Briefing invasoes", "📋")),
    Surface(
        "invasion_media_channel_id",
        format_channel_name("Midias invasoes", "📸"),
        member_send=True,
        member_upload=True,
    ),
    Surface(
        "invasion_logs_channel_id",
        format_channel_name("Registros invasoes", "📜"),
        private=True,
        admin_send=False,
    ),
)


def _platform_admin(member, guild) -> bool:
    return member.id == guild.owner_id or member.guild_permissions.administrator


async def _can(permissions, guild, member, permission: str, *, configured_roles=()) -> bool:
    """Include combined-role and canonical person DENY even for app admins."""
    live = await permissions.permissions_for(guild.id, [role.id for role in member.roles])
    effective = await permissions.resolve_member_access(guild.id, member.id)
    denied = set(getattr(live, "denied", ()))
    denied.update(getattr(effective, "denied_permissions", ()))
    if "*" in denied or permission in denied:
        return False
    if await permissions.has(member, permission):
        return True
    # Same narrowly configured fallback as live_member: setup/responsible
    # roles confer only their operational capability, never participation.
    return permission in {"invasion.manage", "invasion.setup"} and bool(
        {role.id for role in member.roles} & set(configured_roles)
    )


async def build_overwrites(bot, guild, bot_member, members):
    settings, permissions = bot.services.settings, bot.services.permissions
    approved_ids = {
        int(row[0])
        for row in await bot.services.database.fetchall(
            "SELECT discord_role_id FROM ranks WHERE guild_id=? AND active=1 AND discord_role_id IS NOT NULL",
            (guild.id,),
        )
    }
    configured_member_role = await settings.get(guild.id, "member_role_id")
    if configured_member_role:
        approved_ids.add(int(configured_member_role))
    operational_roles = {
        "invasion.manage": {
            int(value)
            for value in await settings.get(guild.id, "invasion_responsible_role_ids", [])
        },
        "invasion.setup": {
            int(value) for value in await settings.get(guild.id, "invasion_setup_role_ids", [])
        },
    }
    roles = {role.id: role for role in guild.roles if not role.is_default()}
    missing = approved_ids - roles.keys()
    if missing:
        raise RuntimeError(f"Approved member roles unavailable: {sorted(missing)}")
    missing_operational = set().union(*operational_roles.values()) - roles.keys()
    if missing_operational:
        raise RuntimeError(
            f"Configured operational roles unavailable: {sorted(missing_operational)}"
        )
    admin_ids, member_ids, operational_ids = set(), set(), set()
    for role in roles.values():
        grants = await permissions.permissions_for(guild.id, [role.id])
        denied = set(getattr(grants, "denied", ()))
        if (
            "*" not in denied
            and "invasion.settings" not in denied
            and ("invasion.settings" in grants or role.permissions.administrator)
        ):
            admin_ids.add(role.id)
        if role.id in approved_ids and "invasion.participate" in grants:
            member_ids.add(role.id)
        if any(
            "*" not in denied
            and permission not in denied
            and (permission in grants or role.id in configured_ids)
            for permission, configured_ids in operational_roles.items()
        ):
            operational_ids.add(role.id)
    if not admin_ids or not member_ids:
        raise RuntimeError("Approved invasion administrator/member roles not determined")

    # Gather once per member; partial REST iteration fails before any mutation.
    access = {}
    bypasses = []
    for member in members:
        if member.guild.id != guild.id:
            raise RuntimeError("REST member belongs to another guild")
        if member.id == bot_member.id:
            continue
        if _platform_admin(member, guild):
            bypasses.append(member.id)
        access[member.id] = (
            await _can(permissions, guild, member, "invasion.settings"),
            await _can(permissions, guild, member, "invasion.participate"),
            any(
                [
                    await _can(
                        permissions, guild, member, permission, configured_roles=configured_ids
                    )
                    for permission, configured_ids in operational_roles.items()
                ]
            ),
        )

    def acl(surface=None):
        private = bool(surface and surface.private)
        operational_entry = surface is None or surface.key == "invasion_member_channel_id"
        visible_roles = admin_ids | (
            (member_ids | (operational_ids if operational_entry else set()))
            if not private
            else set()
        )
        everyone = discord.PermissionOverwrite(
            view_channel=False,
            send_messages=False,
            read_message_history=False,
            attach_files=False,
            embed_links=False,
            create_public_threads=False,
            create_private_threads=False,
            send_messages_in_threads=False,
            mention_everyone=False,
        )
        overwrites = {guild.default_role: everyone}
        for role_id in sorted(admin_ids | member_ids | operational_ids):
            admin = role_id in admin_ids
            visible = role_id in visible_roles
            send = (
                visible
                and bool(surface)
                and (surface.admin_send if admin else surface.member_send and role_id in member_ids)
            )
            upload = send and (admin or surface.member_upload)
            overwrites[roles[role_id]] = discord.PermissionOverwrite(
                view_channel=visible,
                read_message_history=visible,
                send_messages=send,
                attach_files=upload,
                embed_links=upload,
                create_public_threads=False,
                create_private_threads=False,
                send_messages_in_threads=False,
                mention_everyone=False,
            )
        for member in members:
            if member.id == bot_member.id:
                continue
            can_admin, can_member, can_operational = access[member.id]
            role_ids = {role.id for role in member.roles}
            potentially_visible = bool(role_ids & visible_roles)
            # Only deny: do not grant a person access because of an individual
            # wildcard alone, without an approved live operational role.
            authorized = (
                can_admin
                if private
                else can_admin or can_member or (operational_entry and can_operational)
            )
            if potentially_visible and not authorized:
                overwrites[member] = discord.PermissionOverwrite(view_channel=False)
            # A common member with an admin role but denied admin management must
            # also lose admin upload privileges on member/read-only surfaces.
            elif not private and role_ids & admin_ids and not can_admin:
                overwrites[member] = discord.PermissionOverwrite(
                    send_messages=bool(surface and surface.member_send),
                    attach_files=bool(surface and surface.member_upload),
                    embed_links=bool(surface and surface.member_upload),
                )
        overwrites[bot_member] = discord.PermissionOverwrite(
            view_channel=True,
            read_message_history=True,
            send_messages=True,
            embed_links=True,
            attach_files=True,
            manage_messages=True,
        )
        if len(overwrites) > 100:
            raise RuntimeError("Discord overwrite limit exceeded; do not weaken member DENY")
        return overwrites

    return {CATEGORY_KEY: acl(), **{surface.key: acl(surface) for surface in SURFACES}}, {
        "admin_role_ids": sorted(admin_ids),
        "member_role_ids": sorted(member_ids),
        "operational_entry_role_ids": sorted(operational_ids),
        "administrator_bypass_member_ids": bypasses,
        "warning": "Discord Administrator/owner bypass overwrites; callbacks must revalidate RBAC/DENY.",
    }


def _snapshot(channel):
    role_ids = {role.id for role in channel.guild.roles}
    return {
        "id": channel.id,
        "name": channel.name,
        "category_id": getattr(channel, "category_id", None),
        "overwrites": [
            {
                "id": target.id,
                "kind": "role" if target.id in role_ids else "member",
                "allow": overwrite.pair()[0].value,
                "deny": overwrite.pair()[1].value,
            }
            for target, overwrite in channel.overwrites.items()
        ],
    }


def _acl_record(overwrites):
    return sorted([[identifier, *pair] for identifier, pair in acl_fingerprint(overwrites).items()])


async def _restore(guild, channel, snapshot):
    roles = {role.id: role for role in guild.roles}
    overwrites = {}
    for item in snapshot["overwrites"]:
        target = (
            roles.get(item["id"])
            if item["kind"] == "role"
            else await guild.fetch_member(item["id"])
        )
        if target is None:
            raise RuntimeError("Recovery ACL role disappeared; manual recovery required")
        overwrites[target] = discord.PermissionOverwrite.from_pair(
            discord.Permissions(item["allow"]),
            discord.Permissions(item["deny"]),
        )
    kwargs = {
        "name": snapshot["name"],
        "overwrites": overwrites,
        "reason": "Reversão de provisionamento Invasões",
    }
    if isinstance(channel, discord.TextChannel):
        parent = (
            await guild.fetch_channel(snapshot["category_id"]) if snapshot["category_id"] else None
        )
        kwargs.update(category=parent, sync_permissions=False)
    await channel.edit(**kwargs)


async def provision_channels(bot, guild, bot_member, *, apply=False, controller=None):
    """Validate the complete plan before writes, persist recovery before edits.

    Exact old activation ACL is the only historical ACL allowed to change.
    Newly created IDs are saved immediately for retries; failures never delete
    channels/messages and restore edits/settings of historical destinations.
    """
    if guild.id != TARGET_GUILD_ID or bot_member.guild.id != guild.id:
        raise RuntimeError("Deployment target not confirmed")
    async with _LOCKS.setdefault(guild.id, asyncio.Lock()):
        return await _provision(bot, guild, bot_member, apply=apply, controller=controller)


async def _provision(bot, guild, bot_member, *, apply, controller):
    settings = bot.services.settings
    old_recovery = await settings.get(guild.id, RECOVERY_KEY, {})
    if old_recovery.get("status") in {"applying", "recovery_required"}:
        raise RuntimeError("An unfinished recovery journal requires operator review")
    fresh_roles = await guild.fetch_roles()
    if sorted((r.id, r.permissions.value) for r in fresh_roles) != sorted(
        (r.id, r.permissions.value) for r in guild.roles
    ):
        raise RuntimeError("Role inventory changed; fetch a fresh guild before planning")
    channels = list(await guild.fetch_channels())
    members = [member async for member in guild.fetch_members(limit=None)]
    if (
        not members
        or bot_member.id not in {member.id for member in members}
        or len({member.id for member in members}) != len(members)
    ):
        raise RuntimeError("Complete REST member inventory unavailable")
    policies, report = await build_overwrites(bot, guild, bot_member, members)
    legacy_acl = await canonical_overwrites(bot, guild, bot_member, settings)
    previous = {
        key: await settings.get(guild.id, key) for key in [CATEGORY_KEY, *(s.key for s in SURFACES)]
    }
    selected = {}
    preimages = {}
    for key, name, expected_type in [
        (CATEGORY_KEY, CATEGORY_NAME, discord.CategoryChannel),
        *((s.key, s.name, discord.TextChannel) for s in SURFACES),
    ]:
        configured = previous[key]
        matches = [channel for channel in channels if channel.name == name]
        if key == CATEGORY_KEY:
            matches = [
                channel
                for channel in channels
                if isinstance(channel, discord.CategoryChannel)
                and normalize_stylized_label(channel.name).split()[-1:] == ["invasoes"]
            ]
        if len(matches) > 1:
            raise RuntimeError(f"Ambiguous invasion destination: {key}")
        if configured:
            channel = next((channel for channel in channels if channel.id == int(configured)), None)
            if channel is None:
                raise RuntimeError(f"Configured invasion destination unavailable: {key}")
            if matches and matches[0].id != channel.id:
                raise RuntimeError(f"Duplicate configured/named invasion destination: {key}")
        else:
            channel = matches[0] if matches else None
        if channel:
            # fetch_channel avoids accepting a stale cached ACL or foreign ID.
            channel = await guild.fetch_channel(channel.id)
            if not isinstance(channel, expected_type) or channel.guild.id != guild.id:
                raise RuntimeError(f"Wrong type/guild for invasion destination: {key}")
            current = acl_fingerprint(channel.overwrites)
            desired = acl_fingerprint(policies[key])
            known_provisioned = (
                old_recovery.get("status") in {"applied", "publication_pending", "rolled_back"}
                and old_recovery.get("destinations", {}).get(key) == channel.id
                and old_recovery.get("applied_acl", {}).get(key) == _acl_record(channel.overwrites)
            )
            if (
                current != desired
                and not (
                    key == "invasion_panel_channel_id"
                    and configured
                    and current == acl_fingerprint(legacy_acl)
                )
                and not known_provisioned
            ):
                raise RuntimeError(
                    f"Unknown ACL requires an explicit reviewed recovery plan: {key}"
                )
        selected[key] = channel
        if channel:
            preimages[key] = {
                "name": channel.name,
                "category_id": getattr(channel, "category_id", None),
                "acl": _acl_record(channel.overwrites),
            }
    ids = [channel.id for channel in selected.values() if channel]
    if len(ids) != len(set(ids)):
        raise RuntimeError("A destination is assigned to more than one invasion surface")
    category = selected[CATEGORY_KEY]
    if category:
        expected_ids = set(ids)
        if any(
            getattr(channel, "category_id", None) == category.id and channel.id not in expected_ids
            for channel in channels
        ):
            raise RuntimeError("Invasion category contains unrelated historical channels")
    report.update(
        apply=apply,
        destinations={key: channel.id if channel else None for key, channel in selected.items()},
        create=[key for key, channel in selected.items() if channel is None],
    )
    if not apply:
        return report
    if not bot_member.guild_permissions.manage_channels:
        raise RuntimeError("Bot cannot manage invasion channels")
    # Reject drift between review and apply before overwriting a known ACL.
    for key, before in preimages.items():
        fresh = await guild.fetch_channel(selected[key].id)
        current = {
            "name": fresh.name,
            "category_id": getattr(fresh, "category_id", None),
            "acl": _acl_record(fresh.overwrites),
        }
        if fresh.guild.id != guild.id or current != before:
            raise RuntimeError("Invasion destination changed since planning; no writes applied")
        selected[key] = fresh
    category = selected[CATEGORY_KEY]
    recovery = {
        "status": "applying",
        "previous_settings": previous,
        "created": [],
        "edited": [],
        "initial_settings": old_recovery.get("initial_settings", previous),
        "resources_created": old_recovery.get("resources_created", old_recovery.get("created", [])),
        "historical_originals": old_recovery.get(
            "historical_originals", old_recovery.get("edited", [])
        ),
        "destinations": old_recovery.get("destinations", {}),
        "applied_acl": old_recovery.get("applied_acl", {}),
    }
    await settings.set(guild.id, RECOVERY_KEY, recovery, bot_member.id)
    publication_started = False
    try:
        if category is None:
            category = await guild.create_category(
                CATEGORY_NAME, overwrites=policies[CATEGORY_KEY], reason=REASON
            )
            selected[CATEGORY_KEY] = category
            recovery["created"].append({"key": CATEGORY_KEY, "id": category.id})
            recovery["resources_created"].append({"key": CATEGORY_KEY, "id": category.id})
            await settings.set(guild.id, RECOVERY_KEY, recovery, bot_member.id)
            await settings.set(guild.id, CATEGORY_KEY, category.id, bot_member.id)
        elif acl_fingerprint(category.overwrites) != acl_fingerprint(policies[CATEGORY_KEY]):
            recovery["edited"].append(_snapshot(category))
            if category.id not in {item["id"] for item in recovery["historical_originals"]}:
                recovery["historical_originals"].append(_snapshot(category))
            await settings.set(guild.id, RECOVERY_KEY, recovery, bot_member.id)
            category = (
                await category.edit(overwrites=policies[CATEGORY_KEY], reason=REASON) or category
            )
            selected[CATEGORY_KEY] = category
        for surface in SURFACES:
            channel = selected[surface.key]
            if channel is None:
                channel = await guild.create_text_channel(
                    surface.name, category=category, overwrites=policies[surface.key], reason=REASON
                )
                selected[surface.key] = channel
                recovery["created"].append({"key": surface.key, "id": channel.id})
                recovery["resources_created"].append({"key": surface.key, "id": channel.id})
                await settings.set(guild.id, RECOVERY_KEY, recovery, bot_member.id)
                await settings.set(guild.id, surface.key, channel.id, bot_member.id)
            elif (
                channel.category_id != category.id
                or channel.name != surface.name
                or acl_fingerprint(channel.overwrites) != acl_fingerprint(policies[surface.key])
            ):
                recovery["edited"].append(_snapshot(channel))
                if channel.id not in {item["id"] for item in recovery["historical_originals"]}:
                    recovery["historical_originals"].append(_snapshot(channel))
                await settings.set(guild.id, RECOVERY_KEY, recovery, bot_member.id)
                channel = (
                    await channel.edit(
                        name=surface.name,
                        category=category,
                        sync_permissions=False,
                        overwrites=policies[surface.key],
                        reason=REASON,
                    )
                    or channel
                )
                selected[surface.key] = channel
        # Fresh REST verification before publication; exact ACL includes person
        # denies and excludes all residual role/person grants.
        for key, channel in selected.items():
            fresh = await guild.fetch_channel(channel.id)
            if fresh.guild.id != guild.id or acl_fingerprint(fresh.overwrites) != acl_fingerprint(
                policies[key]
            ):
                raise RuntimeError("Post-apply invasion ACL mismatch")
            if key != CATEGORY_KEY and fresh.category_id != category.id:
                raise RuntimeError("Post-apply invasion parent mismatch")
            selected[key] = fresh
        for key, channel in selected.items():
            if await settings.get(guild.id, key) != channel.id:
                await settings.set(guild.id, key, channel.id, bot_member.id)
        recovery.update(
            destinations={key: channel.id for key, channel in selected.items()},
            applied_acl={key: _acl_record(channel.overwrites) for key, channel in selected.items()},
        )
        if controller is not None:
            # Persist the safe routing first. An uncertain publish response must
            # never restore public ACLs around a potentially administrative UI.
            recovery["status"] = "publication_pending"
            await settings.set(guild.id, RECOVERY_KEY, recovery, bot_member.id)
            publication_started = True
            for key, audience in (
                ("invasion_panel_channel_id", "admin"),
                ("invasion_member_channel_id", "member"),
            ):
                await controller.publish_or_refresh(guild, selected[key], audience=audience)
        recovery["status"] = "applied"
        await settings.set(guild.id, RECOVERY_KEY, recovery, bot_member.id)
        await bot.services.audit.record(
            guild.id,
            "INVASION_CHANNELS_PROVISIONED",
            actor_id=bot_member.id,
            after={key: channel.id for key, channel in selected.items()},
        )
    except BaseException:
        if publication_started:
            recovery["status"] = "publication_pending"
            await settings.set(guild.id, RECOVERY_KEY, recovery, bot_member.id)
            raise
        failures = []
        for snapshot in reversed(recovery["edited"]):
            try:
                await _restore(guild, await guild.fetch_channel(snapshot["id"]), snapshot)
            except Exception:
                failures.append(snapshot["id"])
        for key, value in previous.items():
            # Created resources stay mapped for idempotent retry and recovery.
            if key not in {item["key"] for item in recovery["created"]}:
                try:
                    await settings.set(guild.id, key, value, bot_member.id)
                except Exception:
                    failures.append(key)
        recovery.update(
            status="recovery_required" if failures else "rolled_back",
            failures=failures,
            destinations=old_recovery.get("destinations", {}),
            applied_acl=old_recovery.get("applied_acl", {}),
        )
        await settings.set(guild.id, RECOVERY_KEY, recovery, bot_member.id)
        raise
    report["destinations"] = {key: channel.id for key, channel in selected.items()}
    return report


class ExistingCatalogPermissions(PermissionService):
    async def ensure_defaults(self, guild_id):
        if guild_id in self._defaults_ready:
            return
        rows = await self.database.fetchall(
            "SELECT code FROM access_profiles WHERE guild_id=?", (guild_id,)
        )
        if not set(PROFILE_METADATA) <= {str(row[0]) for row in rows}:
            raise RuntimeError(
                "RBAC catalog must already be installed; provisioner cannot bootstrap/migrate"
            )
        self._defaults_ready.add(guild_id)


async def run(*, apply=False):
    """Internal credentials only; no token arguments/output and no Gateway."""
    logging.disable(logging.CRITICAL)
    config = AppConfig.load()
    if config.default_guild_id != TARGET_GUILD_ID or not config.token:
        raise RuntimeError("Deployment target not confirmed")
    if not config.database_path.is_file():
        raise RuntimeError("Existing configured database required")
    database = Database(config.database_path)
    client = discord.Client(intents=discord.Intents(members=True))
    try:
        # Do not call Database.open: that runs migrations and writes defaults.
        mode = "rw" if apply else "ro"
        database.connection = await aiosqlite.connect(
            f"{config.database_path.resolve().as_uri()}?mode={mode}", uri=True
        )
        database.connection.row_factory = aiosqlite.Row
        await database.connection.execute("PRAGMA foreign_keys=ON")
        if not apply:
            await database.connection.execute("PRAGMA query_only=ON")
        settings = SettingsService(database)
        services = SimpleNamespace(
            database=database,
            settings=settings,
            permissions=ExistingCatalogPermissions(settings),
            audit=AuditService(database, settings, config.branding),
        )
        await client.login(config.token)
        guild = await client.fetch_guild(TARGET_GUILD_ID)
        member = await guild.fetch_member(client.user.id)
        return await provision_channels(
            SimpleNamespace(services=services), guild, member, apply=apply
        )
    finally:
        await client.close()
        await database.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Explicit authorized creation/settings action; default is read-only check",
    )
    args = parser.parse_args()
    try:
        print(json.dumps(asyncio.run(run(apply=args.apply)), ensure_ascii=False))
    except Exception as exc:
        # No remote exception string/traceback that may include internal URLs.
        print(
            f"INVASION_CHANNELS_FAILED {type(exc).__name__}; review plan/recovery journal",
            file=sys.stderr,
        )
        raise SystemExit(1) from None
