from __future__ import annotations

import asyncio
import logging
import time
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, cast

import discord
from discord.ext import commands

from choque.channel_names import command_role_target_name
from choque.models import MemberStatus
from choque.rank_sync import COMMAND_UNIT_FIXED_ROLE_IDS, ReconciliationSummary

LOGGER = logging.getLogger(__name__)


class RankSyncSystem(commands.Cog):
    """Gateway adapter for the central Discord identity pipeline."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = cast("ChoqueBot", bot)
        self.services = self.bot.services
        self._pending: dict[tuple[int, int], asyncio.Task[None]] = {}
        self._reconciled_guilds: set[int] = set()
        self._reconcile_lock = asyncio.Lock()
        self._periodic_task: asyncio.Task[None] | None = None
        self._audit_recovery_task: asyncio.Task[None] | None = None
        self._last_periodic_reconciliation: dict[int, float] = {}
        self._seen_member_audit_ids: dict[int, set[int]] = {}
        self._audit_recovery_disabled_guilds: set[int] = set()

    @property
    def pending_count(self) -> int:
        return len(self._pending)

    async def cog_load(self) -> None:
        if self.bot.check_mode or self._periodic_task is not None:
            return
        self._periodic_task = asyncio.create_task(
            self._periodic_reconciliation_loop(),
            name="identity-periodic-reconciliation",
        )
        self._audit_recovery_task = asyncio.create_task(
            self._audit_recovery_loop(),
            name="identity-audit-recovery",
        )

    def cog_unload(self) -> None:
        for task in tuple(self._pending.values()):
            task.cancel()
        self._pending.clear()
        if self._periodic_task:
            self._periodic_task.cancel()
            self._periodic_task = None
        if self._audit_recovery_task:
            self._audit_recovery_task.cancel()
            self._audit_recovery_task = None

    async def _refresh_hierarchy(self, guild: discord.Guild) -> None:
        cog = self.bot.get_cog("HierarchyCommands")
        refresh = getattr(cog, "refresh_configured_panel", None)
        if refresh:
            try:
                await refresh(guild)
            except (discord.Forbidden, discord.HTTPException):
                LOGGER.exception("Falha ao atualizar painel de hierarquia da guild %s", guild.id)

    async def _reconcile_unit_command_nicknames(self, guild: discord.Guild) -> int:
        """Restore rank prefixes for members previously labeled with ``CMD-*``.

        Unit-command roles are kept intact.  Only the visible nickname is
        reconciled, and only for members already available in the guild cache,
        so this corrective pass adds no member-fetch burst during startup.
        """
        rows = await self.services.database.fetchall(
            """
            SELECT command_role_id
            FROM special_unit_guild_resources
            WHERE guild_id=? AND command_role_id IS NOT NULL
            """,
            (guild.id,),
        )
        command_role_ids = set(COMMAND_UNIT_FIXED_ROLE_IDS.values())
        command_role_ids.update(int(row["command_role_id"]) for row in rows)
        if not command_role_ids:
            return 0

        actor_id = self.bot.user.id if self.bot.user else None
        updated = 0
        for member in guild.members:
            legacy_nickname = str(member.nick or "").lstrip().upper()
            if (
                member.bot
                or not legacy_nickname.startswith(("[CMD-", "CMD-"))
                or not command_role_ids.intersection(int(role.id) for role in member.roles)
            ):
                continue
            try:
                result = await self.services.rank_sync.sync_from_member(
                    member,
                    source="UNIT_COMMAND_PREFIX_BACKFILL",
                    actor_id=actor_id,
                    # This is intentionally a nickname-only corrective pass.
                    # Unit command assignments and every other Discord role
                    # remain exactly as they were.
                    apply_rank_role_changes=False,
                )
            except Exception:
                LOGGER.exception(
                    "Falha ao restaurar prefixo de patente do membro %s na guild %s",
                    member.id,
                    guild.id,
                )
                continue
            if result.registered:
                updated += 1
        return updated

    async def _standardize_command_roles(self, guild: discord.Guild) -> None:
        """Repair command-role emoji/name presentation once, without changing access."""
        if self.bot.guild_id and guild.id != self.bot.guild_id:
            return
        bot_member = guild.me
        if bot_member is None:
            return
        targets: dict[str, list[discord.Role]] = {}
        for role in guild.roles:
            target = command_role_target_name(role.name)
            if target is not None:
                targets.setdefault(target, []).append(role)
        for target, roles in targets.items():
            if len(roles) != 1:
                LOGGER.warning(
                    "Padronização de cargo ignorada por duplicidade na guild %s: %s",
                    guild.id,
                    target,
                )
                continue
            role = roles[0]
            if role.managed or role >= bot_member.top_role or role.name == target:
                continue
            try:
                await role.edit(name=target, reason="CHOQUE - BGR • padronização visual de cargos")
            except (discord.Forbidden, discord.HTTPException):
                LOGGER.exception(
                    "Falha ao padronizar cargo de comando %s na guild %s",
                    role.id,
                    guild.id,
                )

    async def _run_debounced(
        self, member: discord.Member, delay: float, source: str
    ) -> None:
        try:
            await asyncio.sleep(delay)
            actor_id = (
                await self._role_change_actor(member)
                if source == "DISCORD_ROLE_CHANGE"
                else None
            )
            if (
                source == "DISCORD_ROLE_CHANGE" and self.bot.user is not None
                and actor_id == self.bot.user.id
            ):
                source = "DISCORD_BOT_ROLE_CHANGE"
            result = await self.services.rank_sync.sync_from_member(
                member,
                source=source,
                actor_id=actor_id,
            )
            if result.db_changed:
                await self._refresh_hierarchy(member.guild)
            await self._mirror_identity_to_satellites(member)
        except asyncio.CancelledError:
            raise
        except Exception:
            LOGGER.exception(
                "Falha na sincronização de identidade da guild %s, membro %s",
                member.guild.id,
                member.id,
            )
        finally:
            key = (member.guild.id, member.id)
            if self._pending.get(key) is asyncio.current_task():
                self._pending.pop(key, None)

    async def _role_change_actor(self, member: discord.Member) -> int | None:
        """Best-effort attribution for a recent manual rank-role change."""
        cutoff = datetime.now(UTC) - timedelta(seconds=30)
        audit_logs = getattr(member.guild, "audit_logs", None)
        if not callable(audit_logs):
            return None
        try:
            async for entry in audit_logs(
                limit=12,
                action=discord.AuditLogAction.member_role_update,
            ):
                target_id = getattr(entry.target, "id", None)
                if target_id != member.id or entry.created_at < cutoff:
                    continue
                user_id = getattr(entry.user, "id", None)
                return int(user_id) if user_id is not None else None
        except (discord.Forbidden, discord.HTTPException):
            LOGGER.warning(
                "Não foi possível atribuir a alteração recente de patente da guild %s.",
                member.guild.id,
            )
        return None

    async def _recover_recent_member_audits(self, guild: discord.Guild) -> int:
        """Recover role/nickname updates missed by the local member cache.

        Discord audit entries are only a recovery signal.  The final member state is
        always fetched from Discord and reconciled through RankSync, so online and
        offline members follow the same canonical path.
        """
        if guild.id in self._audit_recovery_disabled_guilds:
            return 0
        audit_logs = getattr(guild, "audit_logs", None)
        if not callable(audit_logs):
            return 0

        cutoff = datetime.now(UTC) - timedelta(minutes=15)
        entries: list[tuple[int, str, object]] = []
        try:
            for action, source in (
                (discord.AuditLogAction.member_role_update, "DISCORD_ROLE_CHANGE"),
                (discord.AuditLogAction.member_update, "DISCORD_NICKNAME_CHANGE"),
            ):
                async for entry in audit_logs(limit=50, action=action):
                    if entry.created_at < cutoff:
                        break
                    entries.append((int(entry.id), source, entry))
        except discord.Forbidden:
            self._audit_recovery_disabled_guilds.add(guild.id)
            LOGGER.warning(
                "Recuperação de identidade por auditoria indisponível na guild %s.",
                guild.id,
            )
            return 0
        except discord.HTTPException:
            LOGGER.exception(
                "Falha temporária ao consultar auditoria de identidade da guild %s.",
                guild.id,
            )
            return 0

        seen = self._seen_member_audit_ids.setdefault(guild.id, set())
        changed = 0
        for entry_id, source, entry in sorted(entries, key=lambda item: item[0]):
            if entry_id in seen:
                continue
            target_id = getattr(getattr(entry, "target", None), "id", None)
            if target_id is None:
                seen.add(entry_id)
                continue
            member = guild.get_member(int(target_id))
            if member is None:
                try:
                    member = await guild.fetch_member(int(target_id))
                except discord.NotFound:
                    seen.add(entry_id)
                    continue
                except (discord.Forbidden, discord.HTTPException):
                    LOGGER.exception(
                        "Falha ao buscar membro %s para recuperação de identidade.",
                        target_id,
                    )
                    continue
            if member.bot:
                seen.add(entry_id)
                continue
            actor_id = getattr(getattr(entry, "user", None), "id", None)
            event_source = source
            if (
                source == "DISCORD_ROLE_CHANGE" and self.bot.user is not None
                and actor_id == self.bot.user.id
            ):
                event_source = "DISCORD_BOT_ROLE_CHANGE"
            try:
                result = await self.services.rank_sync.sync_from_member(
                    member,
                    source=event_source,
                    actor_id=int(actor_id) if actor_id is not None else None,
                    correlation_id=f"discord-member-audit-{entry_id}",
                )
                await self._mirror_identity_to_satellites(member)
            except Exception:
                LOGGER.exception(
                    "Falha ao recuperar identidade do membro %s na guild %s.",
                    target_id,
                    guild.id,
                )
                continue
            seen.add(entry_id)
            changed += int(result.db_changed)

        if len(seen) > 200:
            self._seen_member_audit_ids[guild.id] = set(sorted(seen)[-200:])
        if changed:
            await self._refresh_hierarchy(guild)
        return changed

    async def _schedule(
        self, member: discord.Member, *, source: str = "DISCORD_ROLE_CHANGE"
    ) -> None:
        key = (member.guild.id, member.id)
        previous = self._pending.get(key)
        if previous:
            previous.cancel()
        delay = float(
            await self.services.settings.get(
                member.guild.id, "rank_sync_debounce_seconds", 1.0
            )
        )
        task = asyncio.create_task(
            self._run_debounced(member, max(0.0, min(delay, 10.0)), source),
            name=f"identity-sync:{member.guild.id}:{member.id}",
        )
        self._pending[key] = task

    async def _linked_satellite_guilds(
        self, source_guild_id: int
    ) -> list[discord.Guild]:
        linked: list[discord.Guild] = []
        for guild in tuple(self.bot.guilds):
            if guild.id == source_guild_id:
                continue
            configured = await self.services.settings.get(
                guild.id, "identity_source_guild_id"
            )
            try:
                matches = configured is not None and int(configured) == source_guild_id
            except (TypeError, ValueError):
                LOGGER.warning(
                    "identity_source_guild_id inválido na guild %s: %r",
                    guild.id,
                    configured,
                )
                continue
            if matches:
                linked.append(guild)
        return linked

    async def _mirror_identity_to_satellites(
        self, source_member: discord.Member
    ) -> int:
        """Mirror one canonical member to every explicitly linked satellite guild."""
        mirrored = 0
        for target_guild in await self._linked_satellite_guilds(source_member.guild.id):
            target_member = target_guild.get_member(source_member.id)
            if target_member is None:
                try:
                    target_member = await target_guild.fetch_member(source_member.id)
                except discord.NotFound:
                    continue
                except (discord.Forbidden, discord.HTTPException):
                    LOGGER.exception(
                        "Falha ao buscar membro %s na guild espelho %s",
                        source_member.id,
                        target_guild.id,
                    )
                    continue
            try:
                mirrored += int(
                    await self._mirror_source_identity(
                        target_member,
                        source_member=source_member,
                    )
                )
            except (discord.Forbidden, discord.HTTPException):
                LOGGER.exception(
                    "Falha ao aplicar identidade do membro %s na guild espelho %s",
                    source_member.id,
                    target_guild.id,
                )
        return mirrored

    async def _satellite_owned_role_ids(self, guild_id: int) -> set[int]:
        """Roles controlled by recruitment/courses must not be removed by the bridge."""
        rows = await self.services.database.fetchall(
            """
            SELECT candidate_role_id AS role_id
            FROM recruitment_campaigns
            WHERE guild_id=? AND candidate_role_id IS NOT NULL
            UNION
            SELECT course_role_id AS role_id
            FROM course_catalog
            WHERE guild_id=?
            """,
            (guild_id, guild_id),
        )
        return {int(row["role_id"]) for row in rows}

    async def _mirror_source_identity(
        self,
        member: discord.Member,
        *,
        source_member: discord.Member | None = None,
    ) -> bool:
        """Bootstrap a member in a module-only guild from the canonical guild.

        The bridge is opt-in through guild settings and mirrors only roles listed
        in the audited role map.  It never copies Discord permissions wholesale.
        """
        source_guild_id = await self.services.settings.get(
            member.guild.id, "identity_source_guild_id"
        )
        role_map = await self.services.settings.get(
            member.guild.id, "identity_source_role_map", {}
        )
        if not source_guild_id or not isinstance(role_map, dict):
            return False
        source_guild = self.bot.get_guild(int(source_guild_id))
        if source_guild is None:
            return False
        if (
            source_member is not None
            and (
                source_member.guild.id != source_guild.id
                or source_member.id != member.id
            )
        ):
            return False
        source_member = source_member or source_guild.get_member(member.id)
        if source_member is None:
            try:
                source_member = await source_guild.fetch_member(member.id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                return False
        source_record = await self.services.members.get(source_guild.id, member.id)
        if not source_record:
            return False
        target_rank_id = None
        if source_record["rank_level"] is not None:
            target_rank = await self.services.database.fetchone(
                "SELECT id FROM ranks WHERE guild_id=? AND level=? AND active=1",
                (member.guild.id, int(source_record["rank_level"])),
            )
            target_rank_id = int(target_rank["id"]) if target_rank else None
        status = MemberStatus(str(source_record["status"]))
        target_record = await self.services.members.get(member.guild.id, member.id)
        identity_changed = target_record is None or any(
            (
                str(target_record["discord_nick"]) != source_member.display_name,
                str(target_record["mta_nick"]) != str(source_record["mta_nick"]),
                target_record["character_id"] != source_record["character_id"],
                target_record["unit"] != source_record["unit"],
                str(target_record["status"]) != status.value,
                target_rank_id is not None
                and target_record["rank_id"] != target_rank_id,
            )
        )
        if identity_changed:
            await self.services.members.create_or_update(
                member.guild.id,
                member.id,
                discord_nick=source_member.display_name,
                mta_nick=str(source_record["mta_nick"]),
                character_id=source_record["character_id"],
                unit=source_record["unit"],
                rank_id=target_rank_id,
                actor_id=self.bot.user.id if self.bot.user else member.id,
                status=status,
            )
        if target_record is None or int(target_record["joined_at"]) != int(
            source_record["joined_at"]
        ):
            await self.services.database.execute(
                "UPDATE members SET joined_at=? WHERE guild_id=? AND discord_id=?",
                (int(source_record["joined_at"]), member.guild.id, member.id),
            )
        source_roles = {int(role.id) for role in source_member.roles}
        mirrored: dict[int, discord.Role] = {}
        mapped_target_ids: set[int] = set()
        bot_member = member.guild.me
        if bot_member is None:
            return True
        satellite_owned_role_ids = await self._satellite_owned_role_ids(member.guild.id)
        for raw_source_role_id, raw_target_role_id in role_map.items():
            try:
                source_role_id = int(raw_source_role_id)
                target_role_id = int(raw_target_role_id)
            except (TypeError, ValueError):
                continue
            role = member.guild.get_role(target_role_id)
            if role is not None and not role.managed and role < bot_member.top_role:
                mapped_target_ids.add(role.id)
                if source_role_id in source_roles:
                    mirrored[role.id] = role
        current_role_ids = {int(role.id) for role in member.roles}
        missing = [
            role for role_id, role in mirrored.items() if role_id not in current_role_ids
        ]
        additions_succeeded = True
        if missing:
            try:
                await member.add_roles(
                    *missing,
                    reason="CHOQUE - BGR • espelho autorizado de identidade entre servidores",
                )
            except (discord.Forbidden, discord.HTTPException):
                additions_succeeded = False
                LOGGER.exception(
                    "Falha ao adicionar cargos espelhados do membro %s na guild %s",
                    member.id,
                    member.guild.id,
                )
        stale = [
            role
            for role in member.roles
            if int(role.id) in mapped_target_ids
            and int(role.id) not in satellite_owned_role_ids
            and int(role.id) not in mirrored
        ]
        if stale and additions_succeeded:
            try:
                await member.remove_roles(
                    *stale,
                    reason="CHOQUE - BGR • remoção de cargo ausente no servidor principal",
                )
            except (discord.Forbidden, discord.HTTPException):
                LOGGER.exception(
                    "Falha ao remover cargos espelhados do membro %s na guild %s",
                    member.id,
                    member.guild.id,
                )
        if member.nick != source_member.nick:
            try:
                await member.edit(
                    nick=source_member.nick,
                    reason="CHOQUE - BGR • espelho de nome do servidor principal",
                )
            except (discord.Forbidden, discord.HTTPException):
                LOGGER.exception(
                    "Falha ao espelhar o nome do membro %s na guild %s",
                    member.id,
                    member.guild.id,
                )
        return True

    async def _import_satellite_approval(self, member: discord.Member) -> bool:
        """Import a REC approval when the recruit reaches the canonical guild."""
        recruitment = getattr(self.services, "recruitment", None)
        importer = getattr(recruitment, "import_approved_identity_to_source", None)
        if not callable(importer):
            return False
        actor_id = self.bot.user.id if self.bot.user else member.id
        imported = await importer(member.guild.id, member.id, actor_id=actor_id)
        return imported is not None

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        if after.bot:
            return
        before_ids = {int(role.id) for role in before.roles}
        after_ids = {int(role.id) for role in after.roles}
        relevant_roles = await self.services.rank_sync.role_change_is_relevant(
            after.guild.id, before_ids, after_ids
        )
        nickname_changed = before.nick != after.nick and bool(
            await self.services.settings.get(
                after.guild.id, "enforce_member_nickname", True
            )
        )
        role_changed = before_ids != after_ids
        mirrors_to_satellite = bool(
            (role_changed or before.nick != after.nick)
            and await self._linked_satellite_guilds(after.guild.id)
        )
        if relevant_roles or nickname_changed or mirrors_to_satellite:
            await self._schedule(
                after,
                source=(
                    "DISCORD_ROLE_CHANGE"
                    if role_changed
                    else "DISCORD_NICKNAME_CHANGE"
                ),
            )

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        if member.bot:
            return
        key = (member.guild.id, member.id)
        pending = self._pending.pop(key, None)
        if pending:
            pending.cancel()
        try:
            result = await self.services.rank_sync.mark_discord_absent(
                member.guild.id,
                member.id,
                source="DISCORD_MEMBER_REMOVE",
            )
        except Exception:
            LOGGER.exception(
                "Falha ao revogar identidade do membro ausente %s na guild %s",
                member.id,
                member.guild.id,
            )
            return
        if result.db_changed:
            await self._refresh_hierarchy(member.guild)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if member.bot:
            return
        try:
            await self._import_satellite_approval(member)
            await self._mirror_source_identity(member)
        except Exception:
            LOGGER.exception(
                "Falha ao espelhar identidade do membro %s na guild %s",
                member.id,
                member.guild.id,
            )
        registered = await self.services.database.fetchone(
            "SELECT 1 FROM members WHERE guild_id=? AND discord_id=?",
            (member.guild.id, member.id),
        )
        if registered:
            await self._schedule(member, source="DISCORD_MEMBER_JOIN")

    async def reconcile_guild(
        self,
        guild: discord.Guild,
        *,
        source: str = "STARTUP_RECONCILIATION",
    ) -> tuple[int, int]:
        summary = await self.services.rank_sync.reconcile_guild(
            guild,
            source=source,
            batch_delay_seconds=0.05 if source == "PERIODIC_RECONCILIATION" else 0.0,
        )
        if summary.changed:
            await self._refresh_hierarchy(guild)
        return summary.checked, summary.changed

    async def run_reconciliation_job(
        self,
        job_id: int,
        guild: discord.Guild,
        *,
        source: str = "PANEL_ACTION",
    ) -> ReconciliationSummary:
        """Thin UI adapter; workers call the service directly."""
        summary = await self.services.rank_sync.process_reconciliation_job(
            job_id,
            guild,
            source=source,
        )
        if summary.changed:
            await self._refresh_hierarchy(guild)
        return summary

    async def _periodic_reconciliation_loop(self) -> None:
        try:
            await self.bot.wait_until_ready()
            while not self.bot.is_closed():
                await asyncio.sleep(300)
                now = time.monotonic()
                for guild in tuple(self.bot.guilds):
                    interval_hours = float(
                        await self.services.settings.get(
                            guild.id, "identity_reconciliation_interval_hours", 6
                        )
                    )
                    interval_seconds = max(3600.0, min(interval_hours * 3600.0, 604800.0))
                    last_run = self._last_periodic_reconciliation.get(guild.id, now)
                    if now - last_run < interval_seconds:
                        self._last_periodic_reconciliation.setdefault(guild.id, now)
                        continue
                    async with self._reconcile_lock:
                        try:
                            summary = await self.services.rank_sync.reconcile_guild(
                                guild,
                                source="PERIODIC_RECONCILIATION",
                                batch_delay_seconds=0.05,
                            )
                        except Exception:
                            LOGGER.exception(
                                "Falha na reconciliação periódica da guild %s", guild.id
                            )
                        else:
                            self._last_periodic_reconciliation[guild.id] = (
                                time.monotonic()
                                if summary.failed == 0
                                else time.monotonic() - interval_seconds
                            )
                            if summary.changed:
                                await self._refresh_hierarchy(guild)
                            LOGGER.info(
                                "Reconciliação periódica da guild %s: "
                                "%s verificados, %s alterados, %s ausentes, %s falhas",
                                guild.id,
                                summary.checked,
                                summary.changed,
                                summary.absent,
                                summary.failed,
                            )
        except asyncio.CancelledError:
            raise
        except Exception:
            LOGGER.exception("Loop periódico de reconciliação de identidade interrompido")

    async def _audit_recovery_loop(self) -> None:
        try:
            await self.bot.wait_until_ready()
            while not self.bot.is_closed():
                intervals: list[float] = []
                for guild in tuple(self.bot.guilds):
                    configured = float(
                        await self.services.settings.get(
                            guild.id, "rank_audit_recovery_interval_seconds", 20
                        )
                    )
                    intervals.append(max(10.0, min(configured, 300.0)))
                    async with self._reconcile_lock:
                        try:
                            await self._recover_recent_member_audits(guild)
                        except Exception:
                            LOGGER.exception(
                                "Falha inesperada na recuperação de identidade da guild %s.",
                                guild.id,
                            )
                await asyncio.sleep(min(intervals, default=20.0))
        except asyncio.CancelledError:
            raise
        except Exception:
            LOGGER.exception("Loop de recuperação de identidade por auditoria interrompido")

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        if self.bot.check_mode:
            return
        async with self._reconcile_lock:
            for guild in self.bot.guilds:
                if guild.id in self._reconciled_guilds:
                    continue
                try:
                    await self._standardize_command_roles(guild)
                    await self._reconcile_unit_command_nicknames(guild)
                    for member in guild.members:
                        if not member.bot:
                            await self._import_satellite_approval(member)
                            await self._mirror_source_identity(member)
                    await self._recover_recent_member_audits(guild)
                    summary = await self.services.rank_sync.reconcile_guild(
                        guild,
                        source="STARTUP_RECONCILIATION",
                        # A full reconciliation may include historical
                        # registrations that are not present in the local
                        # member cache. Pace that Discord fetch workload so a
                        # reconnect never floods the member endpoint.
                        batch_delay_seconds=0.5,
                    )
                except Exception:
                    LOGGER.exception(
                        "Falha na reconciliação de identidade da guild %s", guild.id
                    )
                    continue
                self._reconciled_guilds.add(guild.id)
                interval_hours = float(
                    await self.services.settings.get(
                        guild.id, "identity_reconciliation_interval_hours", 6
                    )
                )
                interval_seconds = max(3600.0, min(interval_hours * 3600.0, 604800.0))
                self._last_periodic_reconciliation[guild.id] = (
                    time.monotonic()
                    if summary.failed == 0
                    else time.monotonic() - interval_seconds
                )
                if summary.changed:
                    await self._refresh_hierarchy(guild)
                LOGGER.info(
                    "Reconciliação de identidade concluída na guild %s: "
                    "%s verificados, %s alterados, %s ausentes, %s falhas",
                    guild.id,
                    summary.checked,
                    summary.changed,
                    summary.absent,
                    summary.failed,
                )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(RankSyncSystem(bot))


if TYPE_CHECKING:
    from choque.bot import ChoqueBot
