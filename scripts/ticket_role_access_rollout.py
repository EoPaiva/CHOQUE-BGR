"""Preview/reconcile ticket channel ACLs using the existing bot's REST identity.

No Gateway connection, message reads or automatic role assignments. Snapshots stay
on the provider and contain only ACL/configuration metadata, never credentials.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sqlite3
import sys
from pathlib import Path

import aiohttp
import discord

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from choque.config import AppConfig  # noqa: E402

ROLE_NAME = "🎫 Equipe de Tickets"
TICKET_PERMISSIONS = (
    "ticket.view",
    "ticket.review",
    "ticket.manage",
    "ticket.claim",
    "ticket.participants.manage",
    "ticket.priority.manage",
    "ticket.notify",
    "ticket.transcript",
    "ticket.reopen",
    "admin.inbox.view",
)
KEYS = (
    "ticket_responsible_role_id",
    "ticket_role_exclusive",
    "ticket_active_category_id",
    "ticket_archive_category_id",
    "ticket_transcript_channel_id",
)


def overwrite(target, kind, **values):
    allow, deny = discord.PermissionOverwrite(**values).pair()
    return {"id": str(target), "type": kind, "allow": str(allow.value), "deny": str(deny.value)}


def acl(guild_id, role_id, bot_id, requester_id=None, *, read_only=False):
    result = [
        overwrite(guild_id, 0, view_channel=False),
        overwrite(
            role_id,
            0,
            view_channel=True,
            read_message_history=True,
            send_messages=not read_only,
            attach_files=not read_only,
            embed_links=not read_only,
            manage_messages=not read_only,
        ),
        overwrite(
            bot_id,
            1,
            view_channel=True,
            read_message_history=True,
            send_messages=True,
            attach_files=True,
            embed_links=True,
            manage_messages=True,
            manage_channels=True,
        ),
    ]
    if requester_id and int(requester_id) != int(bot_id):
        result.append(
            overwrite(
                requester_id,
                1,
                view_channel=True,
                read_message_history=True,
                send_messages=not read_only,
                attach_files=not read_only,
                embed_links=not read_only,
            )
        )
    return result


def normalized(overwrites):
    return sorted(
        (str(v["id"]), int(v["type"]), int(v.get("allow", 0)), int(v.get("deny", 0)))
        for v in overwrites
    )


class Rest:
    def __init__(self, session):
        self.session = session

    async def request(
        self, method, path, data=None, *, allow_missing_message=False, allow_missing_channel=False
    ):
        for _ in range(6):
            async with self.session.request(
                method, "https://discord.com/api/v10" + path, json=data
            ) as response:
                if response.status == 429:
                    body = await response.json()
                    await asyncio.sleep(float(body.get("retry_after", 2)) + 0.25)
                    continue
                if (
                    response.status == 404
                    and method == "GET"
                    and (allow_missing_message or allow_missing_channel)
                ):
                    body = await response.json()
                    if allow_missing_message and body.get("code") == 10008:
                        return None  # Unknown Message: already removed.
                    if (
                        allow_missing_channel
                        and path.count("/") == 2
                        and path.startswith("/channels/")
                        and body.get("code") == 10003
                    ):
                        return None  # Unknown Channel, explicitly checked by its own route.
                if response.status >= 400:
                    # Never include response bodies: they can contain private data.
                    raise RuntimeError(f"Discord REST {method} {path}: HTTP {response.status}")
                result = await response.json() if response.status != 204 else None
            if method != "GET":
                await asyncio.sleep(1)
            return result
        raise RuntimeError("Discord rate limit persisted; rerun this idempotent reconciliation.")


def settings_and_rooms(config):
    with sqlite3.connect(config.database_path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        values = {
            row["setting_key"]: json.loads(row["value_json"])
            for row in db.execute(
                f"SELECT setting_key,value_json FROM guild_settings WHERE guild_id=? AND setting_key IN ({','.join('?' for _ in KEYS)})",
                (config.default_guild_id, *KEYS),
            )
        }
        rooms = [
            dict(row)
            for row in db.execute(
                "SELECT ticket_id,channel_id,requester_id,status FROM ticket_rooms WHERE guild_id=?",
                (config.default_guild_id,),
            )
        ]
        panel_rows = db.execute(
            "SELECT panel_type,channel_id,message_id FROM panels WHERE guild_id=?",
            (config.default_guild_id,),
        ).fetchall()
        values["_staff_panel_ids"] = [
            int(row[1]) for row in panel_rows if row[0] in ("TICKET_ADMIN", "RECRUITMENT_ADMIN")
        ]
        values["_other_panel_ids"] = [
            int(row[1]) for row in panel_rows if row[0] not in ("TICKET_ADMIN", "RECRUITMENT_ADMIN")
        ]
        values["_staff_panel_messages"] = [
            {"channel_id": int(row[1]), "message_id": int(row[2])}
            for row in panel_rows
            if row[0] in ("TICKET_ADMIN", "RECRUITMENT_ADMIN")
        ]
        native = db.execute(
            "SELECT value_json FROM guild_settings WHERE guild_id=? AND setting_key='recruitment_review_channel_id'",
            (config.default_guild_id,),
        ).fetchone()
        values["_native_review_channel_id"] = json.loads(native[0]) if native else None
    return values, rooms


def targets(
    guild_id,
    role_id,
    bot_id,
    values,
    rooms,
    channels,
    *,
    preserve_shared=False,
    preserve_shared_categories=False,
):
    result = {}
    for room in rooms:
        channel_id = int(room["channel_id"])
        if channel_id not in channels:
            continue  # Channels previously removed by the normal retention policy.
        if channels[channel_id]["type"] != 0:
            raise RuntimeError("Ticket room is not a guild text channel")
        active = room["status"] == "OPEN"
        result[channel_id] = acl(
            guild_id,
            role_id,
            bot_id,
            room["requester_id"] if active else None,
            read_only=not active,
        )
    for key in KEYS[2:]:
        channel_id = values.get(key)
        if not channel_id:
            raise RuntimeError("Missing ticket resource setting: " + key)
        channel_id = int(channel_id)
        if channel_id not in channels:
            raise RuntimeError("Configured ticket resource no longer exists: " + key)
        expected_type = 0 if key == "ticket_transcript_channel_id" else 4
        if channels[channel_id]["type"] != expected_type:
            raise RuntimeError("Wrong Discord resource type for " + key)
        result[channel_id] = acl(
            guild_id, role_id, bot_id, read_only=key != "ticket_active_category_id"
        )
    categories = {
        int(values["ticket_active_category_id"]),
        int(values["ticket_archive_category_id"]),
    }
    if len(categories) != 2:
        raise RuntimeError("Active/archive categories must be distinct")
    for cid in values.get("_staff_panel_ids", []):
        if cid in values.get("_other_panel_ids", []) or cid == values.get(
            "_native_review_channel_id"
        ):
            if preserve_shared:
                if cid in result:
                    raise RuntimeError("Shared launcher collides with a private ticket resource")
                # The released launcher contains no counts or ticket data; its
                # callbacks independently enforce the role boundary.
                continue
            raise RuntimeError(
                "Ticket staff panel shares a channel with another public/native flow"
            )
        if cid not in channels or channels[cid]["type"] != 0:
            raise RuntimeError("Ticket staff panel channel no longer exists")
        result[cid] = acl(guild_id, role_id, bot_id)
    unrelated = [
        cid
        for cid, channel in channels.items()
        if int(channel.get("parent_id") or 0) in categories and cid not in result
    ]
    if unrelated:
        if not preserve_shared_categories:
            raise RuntimeError(
                "Ticket categories contain unrelated channels; refusing inherited ACL changes"
            )
        shared_categories = {int(channels[cid]["parent_id"]) for cid in unrelated}
        for cid in shared_categories:
            result.pop(cid, None)
        # Each actual room still receives its complete explicit ACL. Category
        # inheritance and unrelated children are deliberately left untouched.
    return result


async def sanitize_shared_launchers(config, rest, bot_id, values, *, apply, known_channel_ids=None):
    from types import SimpleNamespace

    from choque.database import Database
    from choque.settings import SettingsService
    from cogs.ticket_commands import build_admin_queue_embed

    shared_ids = set(values.get("_other_panel_ids", []))
    native = values.get("_native_review_channel_id")
    if native:
        shared_ids.add(int(native))
    shared = [
        row for row in values.get("_staff_panel_messages", []) if row["channel_id"] in shared_ids
    ]
    db = Database(config.database_path, config.legacy_database_path)
    await db.open()
    try:
        settings = SettingsService(db)
        if await settings.get(config.default_guild_id, "ticket_role_exclusive", False) is not True:
            raise RuntimeError(
                "Cannot sanitize a shared launcher before the exclusive policy is active"
            )
        bot = SimpleNamespace(config=config, services=SimpleNamespace(settings=settings))
        # No tickets service is supplied: an old unsanitized renderer fails closed
        # instead of silently rendering live ticket counts.
        embed = await build_admin_queue_embed(bot, config.default_guild_id)
        if embed.fields:
            raise RuntimeError("Shared ticket launcher contains unexpected data fields")
        expected = embed.to_dict()
        for row in shared:
            if known_channel_ids is not None and row["channel_id"] not in known_channel_ids:
                channel = await rest.request(
                    "GET", f"/channels/{row['channel_id']}", allow_missing_channel=True
                )
                if channel is not None:
                    raise RuntimeError(
                        "Legacy ticket panel points outside the configured guild; refusing to edit"
                    )
                print("STALE_TICKET_PANEL_CHANNEL_ALREADY_ABSENT")
                continue
            path = f"/channels/{row['channel_id']}/messages/{row['message_id']}"
            before = await rest.request("GET", path, allow_missing_message=True)
            if before is None:
                # A stale panel registry is not permission to recreate a message.
                # There is no existing message to sanitize; 403/other404 still fail.
                print("SHARED_TICKET_LAUNCHER_ALREADY_ABSENT")
                continue
            if int(before["author"]["id"]) != int(bot_id):
                raise RuntimeError("Shared launcher is not authored by this bot")
            if apply:
                await rest.request(
                    "PATCH",
                    path,
                    {"content": None, "embeds": [expected], "allowed_mentions": {"parse": []}},
                )
            fresh = await rest.request("GET", path)
            embeds = fresh.get("embeds", [])
            if fresh.get("content") or len(embeds) != 1:
                raise RuntimeError("Shared launcher content is not sanitized")
            actual = embeds[0]
            if (
                actual.get("title") != expected.get("title")
                or actual.get("description") != expected.get("description")
                or actual.get("fields")
            ):
                raise RuntimeError("Shared launcher verification failed")
            if fresh.get("components", []) != before.get("components", []):
                raise RuntimeError("Shared launcher controls changed unexpectedly")
        print("SHARED_TICKET_LAUNCHERS_VERIFIED", len(shared), "counts=none controls=preserved")
    finally:
        await db.close()


async def configure_database(config, role_id):
    from choque.audit import AuditService
    from choque.database import Database
    from choque.settings import SettingsService
    from choque.time_utils import utc_now_ms

    db = Database(config.database_path, config.legacy_database_path)
    await db.open()
    try:
        settings = SettingsService(db)
        audit = AuditService(db, settings, config.branding)
        now = utc_now_ms()
        actor_id = 395061579101503491
        async with db.transaction() as connection:
            await connection.execute(
                "INSERT OR IGNORE INTO access_profiles(guild_id,code,name,priority,enabled,created_at,updated_at) VALUES (?,'TICKET_AGENT','Equipe de Tickets',65,1,?,?)",
                (config.default_guild_id, now, now),
            )
            cursor = await connection.execute(
                "SELECT id FROM access_profiles WHERE guild_id=? AND code='TICKET_AGENT'",
                (config.default_guild_id,),
            )
            profile_id = int((await cursor.fetchone())[0])
            cursor = await connection.execute(
                "SELECT permission,effect FROM access_profile_permissions WHERE access_profile_id=?",
                (profile_id,),
            )
            existing = await cursor.fetchall()
            if any(row[0] not in TICKET_PERMISSIONS or row[1] != "ALLOW" for row in existing):
                raise RuntimeError(
                    "Existing ticket profile has unexpected grants; refusing to change it"
                )
            await connection.executemany(
                "INSERT OR IGNORE INTO access_profile_permissions(access_profile_id,permission,effect,created_at,updated_at) VALUES (?,?,'ALLOW',?,?)",
                [(profile_id, permission, now, now) for permission in TICKET_PERMISSIONS],
            )
            await connection.execute(
                "INSERT INTO discord_role_mappings(guild_id,discord_role_id,mapping_type,internal_code,display_name,priority,access_profile_id,enabled,created_at,updated_at,created_by) VALUES (?,?,'ACCESS','TICKET_AGENT','Equipe de Tickets',65,?,1,?,?,?) ON CONFLICT(guild_id,discord_role_id,mapping_type) DO UPDATE SET access_profile_id=excluded.access_profile_id,enabled=1,updated_at=excluded.updated_at",
                (config.default_guild_id, role_id, profile_id, now, now, actor_id),
            )
            await settings.set(
                config.default_guild_id, "ticket_responsible_role_id", role_id, actor_id, connection
            )
            await settings.set(
                config.default_guild_id, "ticket_role_exclusive", True, actor_id, connection
            )
            await audit.record(
                config.default_guild_id,
                "TICKET_ROLE_ACCESS_ENABLED",
                actor_id=actor_id,
                after={"role_id": role_id, "exclusive": True, "auto_assign": False},
                connection=connection,
            )
    finally:
        await db.close()


async def run(args):
    config = AppConfig.load()
    if not config.token or not config.default_guild_id:
        raise RuntimeError("Existing bot environment is not available")
    guild_id = config.default_guild_id
    values, rooms = settings_and_rooms(config)
    async with aiohttp.ClientSession(
        headers={"Authorization": "Bot " + config.token}, timeout=aiohttp.ClientTimeout(total=30)
    ) as session:
        rest = Rest(session)
        bot = await rest.request("GET", "/users/@me")
        roles = await rest.request("GET", f"/guilds/{guild_id}/roles")
        matches = [role for role in roles if role["name"] == ROLE_NAME and not role.get("managed")]
        if len(matches) > 1 or any(int(role["permissions"]) != 0 for role in matches):
            raise RuntimeError("Ambiguous ticket role or unexpected global permissions")
        role = matches[0] if matches else None
        channels = {
            int(ch["id"]): ch for ch in await rest.request("GET", f"/guilds/{guild_id}/channels")
        }
        preview = targets(
            guild_id,
            int(role["id"]) if role else 1,
            int(bot["id"]),
            values,
            rooms,
            channels,
            preserve_shared=args.preserve_shared_launcher,
            preserve_shared_categories=args.preserve_shared_categories,
        )
        print(
            "TICKET_ACL_PREVIEW",
            json.dumps(
                {
                    "role_exists": role is not None,
                    "role_id": role["id"] if role else None,
                    "channels": len(preview),
                    "historical_rooms": len(rooms),
                    "current_room_channels": sum(int(r["channel_id"]) in channels for r in rooms),
                    "auto_assign": False,
                    "shared_launcher_acl_preserved": args.preserve_shared_launcher,
                }
            ),
        )
        if not args.apply and not args.verify:
            return
        protected_acl = {
            cid: normalized(channel.get("permission_overwrites", []))
            for cid, channel in channels.items()
            if cid not in preview
        }
        if args.apply:
            args.snapshot.parent.mkdir(parents=True, exist_ok=True)
            if not args.snapshot.exists():
                snapshot = {
                    "guild_id": guild_id,
                    "settings": values,
                    "protected_acl": {str(cid): value for cid, value in protected_acl.items()},
                    "overwrites": {
                        str(cid): channels[cid].get("permission_overwrites", []) for cid in preview
                    },
                }
                with args.snapshot.open("x", encoding="utf-8") as stream:
                    json.dump(snapshot, stream, indent=2)
                os.chmod(args.snapshot, 0o600)
            else:
                if json.loads(args.snapshot.read_text(encoding="utf-8"))["guild_id"] != guild_id:
                    raise RuntimeError("Snapshot belongs to a different guild")
            if role is None:
                role = await rest.request(
                    "POST",
                    f"/guilds/{guild_id}/roles",
                    {"name": ROLE_NAME, "permissions": "0", "hoist": False, "mentionable": False},
                )
                print("TICKET_ROLE_CREATED", role["id"])
                snapshot = json.loads(args.snapshot.read_text(encoding="utf-8"))
                snapshot["created_role_id"] = role["id"]
                args.snapshot.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
            if values.get("ticket_role_exclusive") is not True:
                # A pre-existing same-name role may already have holders. Do not
                # silently turn it into privileged ticket access.
                snapshot = json.loads(args.snapshot.read_text(encoding="utf-8"))
                if str(snapshot.get("created_role_id", "")) != str(role["id"]):
                    raise RuntimeError("Existing role was not created by this rollout")
                after = 0
                while True:
                    page = await rest.request(
                        "GET", f"/guilds/{guild_id}/members?limit=1000&after={after}"
                    )
                    if any(str(role["id"]) in member["roles"] for member in page):
                        raise RuntimeError(
                            "Ticket role already has holders; explicit assignment authorization needed"
                        )
                    if len(page) < 1000:
                        break
                    after = int(page[-1]["user"]["id"])
            elif int(values.get("ticket_responsible_role_id", 0)) != int(role["id"]):
                raise RuntimeError("Existing named role differs from the configured ticket role")
            # Enable the guard before reconciling old channels so new rooms use
            # the restricted policy while the existing rooms are being updated.
            await configure_database(config, int(role["id"]))
            values, rooms = settings_and_rooms(config)
            if args.preserve_shared_launcher:
                await sanitize_shared_launchers(
                    config, rest, bot["id"], values, apply=True, known_channel_ids=set(channels)
                )
            preview = targets(
                guild_id,
                int(role["id"]),
                int(bot["id"]),
                values,
                rooms,
                channels,
                preserve_shared=args.preserve_shared_launcher,
                preserve_shared_categories=args.preserve_shared_categories,
            )
            for cid, wanted in preview.items():
                if normalized(channels[cid].get("permission_overwrites", [])) != normalized(wanted):
                    await rest.request(
                        "PATCH", f"/channels/{cid}", {"permission_overwrites": wanted}
                    )
        if role is None:
            raise RuntimeError("Ticket role has not been created")
        # Re-read both configuration/room inventory and Discord after changes.
        values, rooms = settings_and_rooms(config)
        if args.preserve_shared_launcher:
            await sanitize_shared_launchers(
                config, rest, bot["id"], values, apply=False, known_channel_ids=set(channels)
            )
        assert values.get("ticket_role_exclusive") is True
        assert int(values.get("ticket_responsible_role_id", 0)) == int(role["id"])
        fresh = {
            int(ch["id"]): ch for ch in await rest.request("GET", f"/guilds/{guild_id}/channels")
        }
        wanted = targets(
            guild_id,
            int(role["id"]),
            int(bot["id"]),
            values,
            rooms,
            fresh,
            preserve_shared=args.preserve_shared_launcher,
            preserve_shared_categories=args.preserve_shared_categories,
        )
        failures = [
            cid
            for cid, expected in wanted.items()
            if normalized(fresh[cid].get("permission_overwrites", [])) != normalized(expected)
        ]
        preserved = [
            cid
            for cid, expected in protected_acl.items()
            if cid not in fresh
            or normalized(fresh[cid].get("permission_overwrites", [])) != expected
        ]
        if preserved:
            raise RuntimeError(
                f"Unrelated ACL changed during rollout for {len(preserved)} channels; inspect without automatic rollback"
            )
        if failures:
            raise RuntimeError(
                f"Ticket ACL verification incomplete for {len(failures)} channels; retry reconciliation"
            )
        print(
            "TICKET_ROLE_ACL_VERIFIED",
            json.dumps(
                {
                    "role_id": role["id"],
                    "channels": len(wanted),
                    "auto_assigned_members": 0,
                    "unrelated_channel_acls_preserved": len(protected_acl),
                    "requester_access": "open rooms",
                    "administrator_bypass": "Discord platform",
                }
            ),
        )


def main():
    parser = argparse.ArgumentParser()
    operation = parser.add_mutually_exclusive_group()
    operation.add_argument("--apply", action="store_true")
    operation.add_argument("--verify", action="store_true")
    parser.add_argument(
        "--preserve-shared-launcher",
        action="store_true",
        help="Only after deploying/verifying the generic role-guarded launcher",
    )
    parser.add_argument(
        "--preserve-shared-categories",
        action="store_true",
        help="Keep shared category and unrelated child ACLs; restrict rooms explicitly",
    )
    parser.add_argument(
        "--snapshot", type=Path, default=Path("data/security_backups/ticket-role-acl-20261102.json")
    )
    asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    main()
