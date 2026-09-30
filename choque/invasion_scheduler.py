from __future__ import annotations

import asyncio
import uuid

import discord

from .errors import ConflictError, ValidationError

SETUP_ROLE_IDS = (1544463608535056485, 1146622063004635306)


class InvasionNotificationService:
    def __init__(self, database, audit, invasions):
        self.database, self.audit, self.invasions = database, audit, invasions
        self.settings = audit.settings

    async def enqueue(self, conn, guild, inv, key, recipient, message, app=None):
        now = self.invasions.clock()
        await conn.execute(
            """INSERT OR IGNORE INTO invasion_notification_jobs
            (guild_id,invasion_id,application_id,recipient_id,dedupe_key,message,due_at,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?,?,?)""",
            (guild, inv, app, recipient, key, message, now, now, now),
        )

    async def declare_setup(
        self, guild_id, application_id, discord_id, has_tag, *, expected_version
    ):
        async with self.database.transaction() as conn:
            app = await self.invasions._get_application_for_update(conn, guild_id, application_id)
            if app["discord_id"] != discord_id:
                raise ValidationError("Candidatura pertence a outro membro.")
            await self.invasions._assert_active_member(conn, app)
            if app["version"] != expected_version or app["status"] != "AWAITING_SETUP":
                raise ConflictError("A candidatura já foi atualizada.")
            inv = await self.invasions._get_open_invasion(
                conn, guild_id, app["invasion_id"], self.invasions.clock()
            )
            self.invasions._assert_setup_open(inv, self.invasions.clock())
            if has_tag:
                ready = await self.invasions.confirm_setup(
                    guild_id, application_id, discord_id, expected_version=expected_version
                )
                result = await self.invasions.submit_application(
                    guild_id, application_id, discord_id, expected_version=ready["version"]
                )
                await conn.execute(
                    "UPDATE invasion_org_setup_requests SET status='RESOLVED',resolved_by=?,"
                    "resolved_at=? WHERE guild_id=? AND application_id=? AND status='PENDING'",
                    (discord_id, self.invasions.clock(), guild_id, application_id),
                )
                return result
            inserted = await conn.execute(
                "INSERT OR IGNORE INTO invasion_org_setup_requests"
                "(guild_id,application_id,invasion_id,created_at) VALUES (?,?,?,?)",
                (guild_id, application_id, app["invasion_id"], self.invasions.clock()),
            )
            # Recipient zero denotes deferred role fanout, not a real Discord user.
            await self.enqueue(
                conn,
                guild_id,
                app["invasion_id"],
                f"setup:{application_id}",
                0,
                f"Pendência de setagem da organização • operação #{app['invasion_id']}\n"
                f"Membro <@{discord_id}> • ID {discord_id}\nConfirme após regularizar. Não altera o cargo BGR.",
                application_id,
            )
            if inserted.rowcount:
                await self.invasions._event(
                    conn,
                    guild_id,
                    app["invasion_id"],
                    discord_id,
                    "invasion_setup_pending",
                    after={"application_id": application_id},
                )
            return app

    async def resolve_setup(self, guild_id, application_id, actor_id, *, expected_version=None):
        async with self.database.transaction() as conn:
            app = await self.invasions._get_application_for_update(conn, guild_id, application_id)
            request = await (
                await conn.execute(
                    "SELECT * FROM invasion_org_setup_requests WHERE guild_id=? "
                    "AND application_id=? AND status='PENDING'",
                    (guild_id, application_id),
                )
            ).fetchone()
            if request is None:
                raise ConflictError("A pendência já foi encerrada.")
            ready = await self.invasions.confirm_setup(
                guild_id,
                application_id,
                actor_id,
                expected_version=expected_version
                if expected_version is not None
                else app["version"],
            )
            result = await self.invasions.submit_application(
                guild_id, application_id, app["discord_id"], expected_version=ready["version"]
            )
            await conn.execute(
                "UPDATE invasion_org_setup_requests SET status='RESOLVED',resolved_by=?,resolved_at=? "
                "WHERE guild_id=? AND application_id=?",
                (actor_id, self.invasions.clock(), guild_id, application_id),
            )
            await self.enqueue(
                conn,
                guild_id,
                app["invasion_id"],
                f"resolved:{application_id}",
                app["discord_id"],
                f"Setagem regularizada. Sua candidatura na operação #{app['invasion_id']} está liberada para análise.",
                application_id,
            )
            return result

    async def list_pending(self, guild_id):
        return await self.database.fetchall(
            "SELECT r.*,a.discord_id,a.version FROM invasion_org_setup_requests r "
            "JOIN invasion_applications a ON a.id=r.application_id WHERE r.guild_id=? AND r.status='PENDING' "
            "ORDER BY r.created_at",
            (guild_id,),
        )

    async def enqueue_due_reminders(self, guild_id):
        now = self.invasions.clock()
        async with self.database.transaction() as conn:
            operations = await (
                await conn.execute(
                    "SELECT * FROM invasions WHERE guild_id=? "
                    "AND status IN ('REGISTRATION_OPEN','REGISTRATION_CLOSED') AND checkin_open_at<=?",
                    (guild_id, now),
                )
            ).fetchall()
            for inv in operations:
                if now >= inv["checkin_close_at"]:
                    await self.invasions.close_checkin(guild_id, inv["id"])
                    await self.enqueue(
                        conn,
                        guild_id,
                        inv["id"],
                        f"absence:{inv['id']}",
                        0,
                        f"Check-in da operação #{inv['id']} encerrado. Confira ausências e reservas na Central.",
                    )
                else:
                    assignments = await (
                        await conn.execute(
                            "SELECT discord_id FROM invasion_assignments WHERE guild_id=? "
                            "AND invasion_id=? AND status='ACTIVE'",
                            (guild_id, inv["id"]),
                        )
                    ).fetchall()
                    for row in assignments:
                        await self.enqueue(
                            conn,
                            guild_id,
                            inv["id"],
                            f"checkin:{inv['id']}",
                            row["discord_id"],
                            f"Check-in aberto • operação #{inv['id']}. Confirme sua presença na Central de Invasões.",
                        )
            await conn.execute(
                "UPDATE invasion_org_setup_requests SET status='ARCHIVED' WHERE guild_id=? AND status='PENDING' "
                "AND application_id IN (SELECT a.id FROM invasion_applications a JOIN invasions i ON i.id=a.invasion_id "
                "WHERE a.guild_id=? AND (a.status IN ('WITHDRAWN','REJECTED') OR i.status IN ('COMPLETED','CANCELLED')))",
                (guild_id, guild_id),
            )

    async def dispatch(self, bot, guild_id, *, limit=20, view_factory=None):
        guild = bot.get_guild(guild_id)
        if guild is None:
            return
        now = self.invasions.clock()
        # A crash during Discord send has unknown outcome: manual review, never a blind duplicate DM.
        await self.database.execute(
            "UPDATE invasion_notification_jobs SET status='MANUAL',last_error='delivery_uncertain',"
            "updated_at=? WHERE guild_id=? AND status='SENDING' AND lease_until<?",
            (now, guild_id, now),
        )
        jobs = await self.database.fetchall(
            "SELECT * FROM invasion_notification_jobs WHERE guild_id=? "
            "AND status='PENDING' AND due_at<=? ORDER BY id LIMIT ?",
            (guild_id, now, limit),
        )
        for job in jobs:
            inv = await self.invasions.get_invasion(guild_id, job["invasion_id"])
            stale = inv["status"] in {"COMPLETED", "CANCELLED"}
            if job["dedupe_key"].startswith("checkin:") and now >= inv["checkin_close_at"]:
                stale = True
            if job["dedupe_key"].startswith("setup:"):
                pending = await self.database.fetchone(
                    "SELECT 1 FROM invasion_org_setup_requests WHERE guild_id=? AND "
                    "application_id=? AND status='PENDING'",
                    (guild_id, job["application_id"]),
                )
                stale = stale or not pending
            if stale:
                await self.database.execute(
                    "UPDATE invasion_notification_jobs SET status='CANCELLED' WHERE id=? AND status='PENDING'",
                    (job["id"],),
                )
                continue
            if not job["recipient_id"]:
                roles = await self.settings.get(
                    guild_id, "invasion_setup_role_ids", list(SETUP_ROLE_IDS)
                )
                if not guild.chunked:
                    await asyncio.wait_for(guild.chunk(cache=True), timeout=45)
                permission = (
                    "invasion.setup"
                    if job["dedupe_key"].startswith("setup:")
                    else "invasion.manage"
                )
                recipients = set()
                for member in guild.members:
                    if not member.bot and any(r.id in roles for r in member.roles):
                        if await self._recipient_allowed(bot, guild_id, member, permission):
                            recipients.add(member.id)
                async with self.database.transaction() as conn:
                    for recipient in recipients:
                        await self.enqueue(
                            conn,
                            guild_id,
                            job["invasion_id"],
                            job["dedupe_key"],
                            recipient,
                            job["message"],
                            job["application_id"],
                        )
                    await conn.execute(
                        "UPDATE invasion_notification_jobs SET status=?,last_error=? WHERE id=? AND status='PENDING'",
                        (
                            "SENT" if recipients else "MANUAL",
                            None if recipients else "no_responsible",
                            job["id"],
                        ),
                    )
                continue
            token = uuid.uuid4().hex
            async with self.database.transaction() as conn:
                claimed = await conn.execute(
                    "UPDATE invasion_notification_jobs SET status='SENDING',lease_token=?,lease_until=?,"
                    "attempts=attempts+1,updated_at=? WHERE id=? AND status='PENDING'",
                    (token, now + 120000, now, job["id"]),
                )
                if claimed.rowcount != 1:
                    continue
            try:
                member = await guild.fetch_member(job["recipient_id"])
                if job["dedupe_key"].startswith(("setup:", "absence:")):
                    roles = await self.settings.get(
                        guild_id, "invasion_setup_role_ids", list(SETUP_ROLE_IDS)
                    )
                    if not any(r.id in roles for r in member.roles):
                        await self._finish(job, token, "CANCELLED", "role_removed")
                        continue
                    permission = (
                        "invasion.setup"
                        if job["dedupe_key"].startswith("setup:")
                        else "invasion.manage"
                    )
                    if not await self._recipient_allowed(bot, guild_id, member, permission):
                        await self._finish(job, token, "CANCELLED", "permission_denied")
                        continue
                view = (
                    view_factory(guild_id, job["application_id"])
                    if view_factory and job["dedupe_key"].startswith("setup:")
                    else None
                )
                await member.send(
                    job["message"], view=view, allowed_mentions=discord.AllowedMentions.none()
                )
            except discord.Forbidden:
                await self._finish(job, token, "MANUAL", "dm_forbidden")
            except discord.NotFound:
                await self._finish(job, token, "CANCELLED", "member_departed")
            except (TimeoutError, discord.HTTPException):
                await self._finish(job, token, "MANUAL", "delivery_uncertain")
            else:
                await self._finish(job, token, "SENT", None)

    async def _recipient_allowed(self, bot, guild_id, member, permission):
        permissions = bot.services.permissions
        access = await permissions.resolve_member_access(guild_id, member.id)
        live = await permissions.permissions_for(guild_id, [r.id for r in member.roles])
        denied = set(access.denied_permissions) if access else set()
        denied.update(getattr(live, "denied", ()))
        return permission not in denied and "*" not in denied

    async def _finish(self, job, token, status, error):
        async with self.database.transaction() as conn:
            cursor = await conn.execute(
                "UPDATE invasion_notification_jobs SET status=?,last_error=?,updated_at=? "
                "WHERE id=? AND status='SENDING' AND lease_token=?",
                (status, error, self.invasions.clock(), job["id"], token),
            )
            if cursor.rowcount:
                await self.invasions._event(
                    conn,
                    job["guild_id"],
                    job["invasion_id"],
                    0,
                    "invasion_notice",
                    after={"job": job["id"], "status": status, "error": error},
                )
