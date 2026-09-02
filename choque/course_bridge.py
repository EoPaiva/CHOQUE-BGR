"""Completion-only replication. Never copies identity, staff or schedules."""
from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime

import discord

from .course_catalog_seed import CURRENT_COURSE_CODES
from .course_reminders import COURSE_DISCORD_INVITE_URL
from .source_cutover import linked_recruitment_target
from .time_utils import utc_now_ms

FLAG = "course_qualification_bridge_enabled"
TARGET_SETTING = "course_qualification_bridge_target_guild_id"
PREFIX = "course-bridge:"


class CourseQualificationBridge:
    def __init__(self, database, settings, audit, bot, source_guild_id, *, clock=utc_now_ms):
        self.database, self.settings, self.audit = database, settings, audit
        self.bot, self.source, self.clock = bot, int(source_guild_id or 0), clock
        # The single gateway owns deliveries. Serialize REST writes and role
        # observations so delayed gateway echoes cannot overwrite newer state.
        self.lock = asyncio.Lock()
        self.audit_ready_at = None

    async def pair(self):
        if not await self.settings.get(self.source, FLAG, False):
            return None
        raw_target = await self.settings.get(self.source, TARGET_SETTING)
        try:
            target = int(raw_target)
        except (TypeError, ValueError):
            return None
        if target == self.source or not await linked_recruitment_target(
            self.database, self.source, target
        ):
            return None
        return self.source, target

    async def courses(self, guild_id):
        rows = await self.database.fetchall(
            "SELECT * FROM course_catalog WHERE guild_id=? AND active=1", (guild_id,)
        )
        return {r["internal_code"]: r for r in rows if r["internal_code"] in CURRENT_COURSE_CODES}

    async def protected_role(self, guild_id, role_id):
        return await self.database.fetchone(
            """SELECT 1 FROM discord_role_mappings WHERE guild_id=? AND discord_role_id=?
              AND mapping_type!='QUALIFICATION'
            UNION ALL SELECT 1 FROM course_staff_roles WHERE guild_id=? AND role_id=?
            UNION ALL SELECT 1 FROM ranks WHERE guild_id=? AND discord_role_id=?
            UNION ALL SELECT 1 FROM rbac_bindings WHERE guild_id=? AND role_id=?""",
            (guild_id, role_id) * 4,
        )

    async def provision_catalog(self):
        """Mirror REC2 catalog, reusing/creating only zero-permission completion roles."""
        async with self.lock:
            pair = await self.pair()
            if not pair:
                return 0
            source, target = pair
            guild = self.bot.get_guild(source)
            if guild is None:
                raise RuntimeError("Principal indisponível para catálogo")
            courses = await self.courses(target)
            if set(courses) != CURRENT_COURSE_CODES:
                raise RuntimeError("Catálogo REC2 incompleto; principal preservado")
            roles = await guild.fetch_roles()
            mapped = []
            for code, course in courses.items():
                name = course["course_role_name"]
                existing = await self.database.fetchone(
                    "SELECT course_role_id FROM course_catalog WHERE guild_id=? AND internal_code=?",
                    (source, code),
                )
                role = next((r for r in roles if existing and r.id == existing[0]), None)
                if role is None:
                    matches = [r for r in roles if r.name == name]
                    if len(matches) > 1:
                        raise RuntimeError("Cargo de conclusão ambíguo; revisão necessária")
                    role = matches[0] if matches else None
                protected = role and await self.protected_role(source, role.id)
                if role and (role.managed or role.permissions.value != 0 or protected):
                    raise RuntimeError("Cargo de conclusão com privilégios; revisão necessária")
                if role is None:
                    role = await guild.create_role(
                        name=name, permissions=discord.Permissions.none(), mentionable=True,
                        reason="CHOQUE: espelho de conclusão do catálogo REC2",
                    )
                    roles.append(role)
                elif role.name != name:
                    await role.edit(name=name, reason="CHOQUE: nome do curso atualizado pelo REC2")
                mapped.append((course, role.id))
            now = self.clock()
            async with self.database.transaction() as db:
                for course, role_id in mapped:
                    await db.execute(
                        """INSERT INTO course_catalog(guild_id,internal_code,name,description,
                        course_role_id,course_role_name,passing_score,cooldown_days,enrollment_status,
                        source_channel_id,source_message_id,source_content_sha256,active,created_at,updated_at)
                        VALUES(?,?,?,?,?,?,?,?,'CLOSED',0,?,'course-bridge',1,?,?)
                        ON CONFLICT(guild_id,internal_code) DO UPDATE SET name=excluded.name,
                        description=excluded.description,course_role_id=excluded.course_role_id,
                        course_role_name=excluded.course_role_name,passing_score=excluded.passing_score,
                        active=1,enrollment_status='CLOSED',updated_at=excluded.updated_at""",
                        (source, course["internal_code"], course["name"], course["description"],
                         role_id, course["course_role_name"], course["passing_score"],
                         course["cooldown_days"], -int(course["id"]), now, now),
                    )
                await db.execute(
                    f"UPDATE course_catalog SET active=0,enrollment_status='CLOSED',updated_at=? "
                    f"WHERE guild_id=? AND internal_code NOT IN ({','.join('?' for _ in courses)})",
                    (now, source, *courses),
                )
            return len(mapped)

    async def refresh_catalog_message(self):
        pair = await self.pair()
        if not pair:
            return
        guild = self.bot.get_guild(self.source)
        channel_id = await self.settings.get(self.source, "course_catalog_channel_id")
        channel = guild.get_channel(int(channel_id)) if guild and channel_id else None
        if channel is None:
            raise RuntimeError("Canal do catálogo principal indisponível")
        courses = await self.courses(self.source)
        embed = discord.Embed(
            title="🪖 CHOQUE • CENTRO DE FORMAÇÃO",
            description="**CATÁLOGO ATUAL DE CURSOS**\n\n" + "\n".join(
                f"🎓 **{c['name']}**\n└ Conclusão: <@&{c['course_role_id']}>" for c in courses.values()
            ), colour=0x8B1E1E,
        )
        embed.add_field(name="📍 Inscrições, turmas e cronograma", inline=False,
                        value=f"A operação de cursos acontece no **REC2**.\n{COURSE_DISCORD_INVITE_URL}")
        embed.add_field(name="🛡️ Qualificações sincronizadas", inline=False,
                        value="As conclusões são compartilhadas entre o principal e o REC2. "
                        "Cargos de instrutor e auxiliar não representam conclusão de curso.")
        embed.set_footer(text="CHOQUE BGR • Disciplina, preparo e excelência")
        panel = await self.settings.get_panel(self.source, "COURSE_CATALOG")
        message = None
        if panel and int(panel["channel_id"]) == channel.id:
            try:
                message = await channel.fetch_message(int(panel["message_id"]))
            except discord.NotFound:
                pass
        if message:
            if message.author.id != self.bot.user.id:
                raise RuntimeError("Mensagem de catálogo pertence a outro autor")
            await message.edit(embed=embed, view=None, allowed_mentions=discord.AllowedMentions.none())
        else:
            # Recover a send completed just before a process/DB interruption.
            async for candidate in channel.history(limit=100):
                if candidate.author.id == self.bot.user.id and any(
                    e.title == embed.title for e in candidate.embeds
                ):
                    message = candidate
                    await message.edit(embed=embed, view=None)
                    break
            if message is None:
                message = await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
            await self.settings.upsert_panel(self.source, "COURSE_CATALOG", channel.id, message.id)
        # Only known bot-owned legacy panels; history remains, obsolete controls close.
        panels = await self.database.fetchall(
            "SELECT channel_id,message_id FROM course_panel_messages WHERE guild_id=?", (self.source,)
        )
        for old in panels:
            old_channel = guild.get_channel(int(old["channel_id"]))
            if old_channel is None or int(old["message_id"]) == message.id:
                continue
            try:
                old_message = await old_channel.fetch_message(int(old["message_id"]))
                if old_message.author.id == self.bot.user.id:
                    await old_message.edit(embed=discord.Embed(
                        title="📚 CHOQUE • Registro histórico de cursos",
                        description=f"O catálogo vigente está em {message.jump_url}.\n"
                        f"Turmas e inscrições: {COURSE_DISCORD_INVITE_URL}", colour=0x8B1E1E,
                    ), view=None)
            except discord.NotFound:
                continue

    async def _project(self, db, pair, discord_id, code, granted, revision):
        for guild_id in pair:
            row = await (await db.execute(
                """SELECT m.id AS member_id,c.id AS course_id FROM members m
                JOIN course_catalog c ON c.guild_id=m.guild_id AND c.internal_code=? AND c.active=1
                WHERE m.guild_id=? AND m.discord_id=? AND m.status='ACTIVE'""",
                (code, guild_id, discord_id),
            )).fetchone()
            if row:
                await db.execute(
                    """INSERT OR IGNORE INTO qualification_changes(guild_id,member_id,discord_id,
                    course_id,action,source,reason,correlation_id,recorded_at)
                    VALUES(?,?,?,?,?,'SYSTEM','Sincronização de conclusão principal/REC2',?,?)""",
                    (guild_id, row["member_id"], discord_id, row["course_id"],
                     "GRANT" if granted else "REVOKE",
                     f"{PREFIX}{self.source}:{discord_id}:{code}:{revision}:{guild_id}", self.clock()),
                )

    async def _set(self, db, pair, discord_id, code, granted, event_at, origin, *, only_new=False):
        if code not in CURRENT_COURSE_CODES:
            return False
        old = await (await db.execute(
            "SELECT * FROM course_shared_qualifications WHERE source_guild_id=? AND discord_id=? AND internal_code=?",
            (self.source, discord_id, code),
        )).fetchone()
        if old and (only_new or event_at < old["event_at"]):
            return False
        if old and bool(old["granted"]) == granted:
            await db.execute(
                "UPDATE course_shared_qualifications SET event_at=max(event_at,?) WHERE source_guild_id=? AND discord_id=? AND internal_code=?",
                (event_at, self.source, discord_id, code),
            )
            return False
        revision = int(old["revision"]) + 1 if old else 1
        await db.execute(
            """INSERT INTO course_shared_qualifications VALUES(?,?,?,?,?,?,?)
            ON CONFLICT(source_guild_id,discord_id,internal_code) DO UPDATE SET
            granted=excluded.granted,revision=excluded.revision,event_at=excluded.event_at,origin=excluded.origin""",
            (self.source, discord_id, code, int(granted), revision, event_at, origin),
        )
        await self._project(db, pair, discord_id, code, granted, revision)
        for guild_id in pair:
            await db.execute(
                """INSERT INTO course_qualification_deliveries(source_guild_id,discord_id,
                internal_code,guild_id,revision,status,available_at) VALUES(?,?,?,?,?,'PENDING',?)
                ON CONFLICT(source_guild_id,discord_id,internal_code,guild_id) DO UPDATE SET
                revision=excluded.revision,status='PENDING',attempts=0,available_at=excluded.available_at,last_error=NULL""",
                (self.source, discord_id, code, guild_id, revision, self.clock()),
            )
        await self.audit.record(
            self.source, "COURSE_SHARED_QUALIFICATION_CHANGED", target_id=discord_id,
            before={"granted": bool(old["granted"])} if old else None,
            after={"internal_code": code, "granted": granted, "revision": revision, "origin": origin},
            correlation_id=f"{PREFIX}{self.source}:{discord_id}:{code}:{revision}:audit", connection=db,
        )
        return True

    async def ingest(self):
        async with self.lock:
            pair = await self.pair()
            if not pair:
                return 0
            checkpoint = int(await self.settings.get(self.source, "course_bridge_cursor", 0))
            rows = await self.database.fetchall(
                """SELECT q.*,c.internal_code FROM qualification_changes q
                JOIN course_catalog c ON c.id=q.course_id AND c.guild_id=q.guild_id
                WHERE q.guild_id IN (?,?) AND q.id>? AND q.correlation_id NOT LIKE 'course-bridge:%'
                ORDER BY q.id LIMIT 500""", (*pair, checkpoint),
            )
            async with self.database.transaction() as db:
                for row in rows:
                    await self._set(db, pair, row["discord_id"], row["internal_code"],
                                    row["action"] == "GRANT", row["recorded_at"], f"ledger:{row['id']}")
                if rows:
                    await db.execute(
                        """INSERT INTO guild_settings(guild_id,setting_key,value_json,updated_at,updated_by)
                        VALUES(?,'course_bridge_cursor',?,?,0) ON CONFLICT(guild_id,setting_key)
                        DO UPDATE SET value_json=excluded.value_json,updated_at=excluded.updated_at""",
                        (self.source, json.dumps(int(rows[-1]["id"])), self.clock()),
                    )
            return len(rows)

    async def import_history(self):
        """Repair earlier completed courses whose role job was silently skipped.

        Keep original completion timestamps: an explicit later revocation wins.
        No fuzzy equivalences or duplication of class/attendance history.
        """
        async with self.lock:
            pair = await self.pair()
            if not pair:
                return
            rows = await self.database.fetchall(
                """WITH candidates AS (
                SELECT q.discord_id,c.internal_code,q.completed_at AS event_at
                FROM course_qualifications q JOIN course_catalog c
                  ON c.id=q.course_id AND c.guild_id=q.guild_id
                WHERE q.guild_id IN (?,?) AND q.result='APPROVED'
                UNION ALL
                SELECT q.discord_id,c.internal_code,q.recorded_at AS event_at
                FROM member_qualifications q JOIN course_catalog c
                  ON c.guild_id=q.guild_id AND lower(c.name)=lower(q.course_name)
                WHERE q.guild_id IN (?,?) AND q.result='APPROVED'
                ) SELECT c.* FROM candidates c LEFT JOIN course_shared_qualifications s
                  ON s.source_guild_id=? AND s.discord_id=c.discord_id AND s.internal_code=c.internal_code
                WHERE c.internal_code IN ({codes}) AND (s.event_at IS NULL OR c.event_at>s.event_at)
                ORDER BY c.event_at LIMIT 500""".format(codes=','.join('?' for _ in CURRENT_COURSE_CODES)),
                (*pair, *pair, self.source, *CURRENT_COURSE_CODES),
            )
            async with self.database.transaction() as db:
                for row in rows:
                    await self._set(db, pair, row["discord_id"], row["internal_code"], True,
                                    row["event_at"], "completion-history")

    async def import_roles(self, guild_id, member, *, only_new=True):
        """Import only exact current completion roles, never staff/legacy roles."""
        async with self.lock:
            pair = await self.pair()
            if not pair or guild_id not in pair or member.bot:
                return
            courses = await self.courses(guild_id)
            role_ids = {r.id for r in member.roles}
            baseline = await self._baseline()
            safe_codes = set()
            for code, course in courses.items():
                role = next((r for r in member.roles if r.id == course["course_role_id"]), None)
                if (role and not role.managed and role.permissions.value == 0
                        and not await self.protected_role(guild_id, role.id)):
                    safe_codes.add(code)
            async with self.database.transaction() as db:
                for code, course in courses.items():
                    if course["course_role_id"] in role_ids and code in safe_codes:
                        await self._set(db, pair, member.id, code, True, baseline,
                                        f"roles:{guild_id}", only_new=only_new)

    async def _baseline(self):
        baseline = await self.settings.get(self.source, "course_bridge_baseline_at")
        if baseline is None:
            baseline = self.clock()
            await self.settings.set(self.source, "course_bridge_baseline_at", baseline, actor_id=0)
        return int(baseline)

    async def observe_roles(self, before, after):
        """Return role IDs handled here; legacy observer must not echo these."""
        pair = await self.pair()
        if not pair or after.guild.id not in pair or after.bot:
            return set()
        courses = await self.courses(after.guild.id)
        managed = {c["course_role_id"] for c in courses.values()}
        changed = ({r.id for r in before.roles} ^ {r.id for r in after.roles}) & managed
        if not changed:
            return managed
        await self.ingest()
        await self.ingest_audit()
        return managed

    async def ingest_audit(self):
        """Consume human/external role deltas, not ambiguous gateway snapshots.

        Persistent audit cursors also recover missed events after restart. Own
        writes are never a new grant/revoke, even when their gateway echo is late.
        Failure to verify provenance pauses deliveries instead of inventing intent.
        """
        async with self.lock:
            self.audit_ready_at = None
            pair = await self.pair()
            if not pair:
                return False
            baseline = await self._baseline()
            caught_up = True
            for guild_id in pair:
                guild = self.bot.get_guild(guild_id)
                if guild is None:
                    raise RuntimeError("Guild indisponível para auditoria de cursos")
                key = f"course_bridge_audit_cursor_{guild_id}"
                cursor = await self.settings.get(self.source, key)
                kwargs = {"action": discord.AuditLogAction.member_role_update}
                if cursor is None:
                    # The snapshot is anchored before enumeration starts. It
                    # must never outrank a manual revoke during a long bootstrap.
                    cursor = discord.utils.time_snowflake(datetime.fromtimestamp(baseline / 1000, UTC))
                    await self.settings.set(self.source, key, cursor, actor_id=0)
                rows = [entry async for entry in guild.audit_logs(
                    limit=100, after=discord.Object(id=int(cursor)), oldest_first=True, **kwargs
                )]
                caught_up = caught_up and len(rows) < 100
                courses = await self.courses(guild_id)
                by_role = {}
                for code, course in courses.items():
                    role = guild.get_role(course["course_role_id"])
                    if (role and not role.managed and role.permissions.value == 0
                            and not await self.protected_role(guild_id, role.id)):
                        by_role[role.id] = code
                async with self.database.transaction() as db:
                    for entry in sorted(rows, key=lambda e: e.id):
                        deltas = [(granted, by_role[role.id])
                                  for granted, diff in ((False, entry.before), (True, entry.after))
                                  for role in getattr(diff, "roles", []) if role.id in by_role]
                        if not deltas:
                            continue
                        if entry.user is None:
                            raise RuntimeError("Ator da alteração de curso não verificável")
                        if entry.user.id == self.bot.user.id:
                            continue
                        target_id = getattr(entry.target, "id", None)
                        if not target_id:
                            continue
                        for granted, code in deltas:
                            await self._set(
                                db, pair, target_id, code, granted,
                                int(entry.created_at.timestamp() * 1000),
                                f"discord-audit:{guild_id}:{entry.id}",
                            )
                    if rows:
                        await self.settings.set(self.source, key, max(e.id for e in rows),
                                                actor_id=0, connection=db)
            if caught_up:
                self.audit_ready_at = self.clock()
            return caught_up

    async def member_joined(self, member):
        pair = await self.pair()
        if not pair or member.guild.id not in pair or member.bot:
            return
        await self.ingest()
        await self.import_roles(member.guild.id, member)
        async with self.lock:
            async with self.database.transaction() as db:
                rows = await (await db.execute(
                    "SELECT * FROM course_shared_qualifications WHERE source_guild_id=? AND discord_id=?",
                    (self.source, member.id),
                )).fetchall()
                for row in rows:
                    await self._project(db, pair, member.id, row["internal_code"],
                                        bool(row["granted"]), row["revision"])
                await db.execute(
                    "UPDATE course_qualification_deliveries SET status='PENDING',available_at=?,last_error=NULL "
                    "WHERE source_guild_id=? AND guild_id=? AND discord_id=?",
                    (self.clock(), self.source, member.guild.id, member.id),
                )

    async def repair_projections(self):
        """Registration may finish after join or after role delivery."""
        async with self.lock:
            pair = await self.pair()
            if not pair:
                return
            rows = await self.database.fetchall(
                """SELECT DISTINCT s.* FROM course_shared_qualifications s
                JOIN members m ON m.discord_id=s.discord_id AND m.guild_id IN (?,?) AND m.status='ACTIVE'
                WHERE s.source_guild_id=? AND NOT EXISTS (
                  SELECT 1 FROM qualification_changes q WHERE q.correlation_id=
                  'course-bridge:'||s.source_guild_id||':'||s.discord_id||':'||s.internal_code||':'||s.revision||':'||m.guild_id
                ) LIMIT 100""", (*pair, self.source),
            )
            async with self.database.transaction() as db:
                for row in rows:
                    await self._project(db, pair, row["discord_id"], row["internal_code"],
                                        bool(row["granted"]), row["revision"])

    async def deliver_one(self):
        if self.audit_ready_at is None or self.clock() - self.audit_ready_at >= 15_000:
            if not await self.ingest_audit():
                return False
        async with self.lock:
            pair = await self.pair()
            if not pair:
                return False
            row = await self.database.fetchone(
                """SELECT d.*,s.granted FROM course_qualification_deliveries d
                JOIN course_shared_qualifications s USING(source_guild_id,discord_id,internal_code)
                WHERE d.source_guild_id=? AND d.status!='SENT' AND d.available_at<=?
                ORDER BY s.granted,
                  CASE WHEN s.origin LIKE 'roles:%' OR s.origin='completion-history' THEN 1 ELSE 0 END,
                  d.available_at,d.discord_id,d.internal_code,d.guild_id LIMIT 1""",
                (self.source, self.clock()),
            )
            if not row:
                return False
            status, error = "SENT", None
            try:
                if row["guild_id"] not in pair:
                    raise RuntimeError("Destino fora do vínculo autorizado")
                guild = self.bot.get_guild(row["guild_id"])
                if guild is None:
                    raise RuntimeError("Guild indisponível")
                course = (await self.courses(row["guild_id"])).get(row["internal_code"])
                if not course:
                    raise RuntimeError("Mapeamento de curso indisponível")
                role = guild.get_role(course["course_role_id"])
                if (role is None or role.managed or role.permissions.value != 0
                        or await self.protected_role(guild.id, role.id)):
                    raise RuntimeError("Cargo de conclusão ausente ou privilegiado")
                if row["granted"] and await self.database.fetchone(
                    "SELECT 1 FROM members WHERE guild_id IN (?,?) AND discord_id=? AND status!='ACTIVE' LIMIT 1",
                    (*pair, row["discord_id"]),
                ):
                    raise RuntimeError("Concessão suspensa: cadastro inativo")
                member = await guild.fetch_member(row["discord_id"])
                async with self.database.transaction() as db:
                    await self._project(db, pair, row["discord_id"], row["internal_code"],
                                        bool(row["granted"]), row["revision"])
                present = role.id in {r.id for r in member.roles}
                if bool(row["granted"]) != present:
                    action = member.add_roles if row["granted"] else member.remove_roles
                    await action(role, reason="CHOQUE: sincronização de conclusão principal ↔ REC2")
            except discord.NotFound:
                status, error = "ABSENT", "Membro ausente; retomar no ingresso"
            except (discord.DiscordException, RuntimeError) as exc:
                status, error = "FAILED", type(exc).__name__ + ": " + str(exc)[:160]
            await self.database.execute(
                """UPDATE course_qualification_deliveries SET status=?,last_error=?,attempts=attempts+1,
                available_at=? WHERE source_guild_id=? AND discord_id=? AND internal_code=? AND guild_id=? AND revision=?""",
                (status, error, self.clock() + 300_000, self.source, row["discord_id"],
                 row["internal_code"], row["guild_id"], row["revision"]),
            )
            return True

    async def handles_outbox(self, row, payload):
        pair = await self.pair()
        if not pair or int(row["guild_id"]) not in pair:
            return False
        courses = await self.courses(int(row["guild_id"]))
        if not any(c["id"] == int(payload.get("course_id") or 0) for c in courses.values()):
            return False
        # Drain the source ledger before acknowledging durable fanout, including
        # a burst larger than one ingestion page. Delivery is independently durable.
        while await self.ingest() == 500:
            pass
        return True
