"""Additive registration roles delivered by the existing, paced durable outbox."""

from __future__ import annotations

import asyncio
import json
import os
import uuid
from pathlib import Path

import discord

from .time_utils import utc_now_ms

SETTING = "registration_extra_role_ids"
PAYLOAD_FLAG = "registration_extra_roles_only"
PACE_SECONDS = 1.0
PROOFS = Path(".runtime_checks/registration-extra-roles")
PRIVILEGED_PERMISSIONS = (
    "administrator",
    "manage_guild",
    "manage_roles",
    "manage_channels",
    "manage_webhooks",
    "ban_members",
    "kick_members",
    "moderate_members",
    "mention_everyone",
    "view_audit_log",
    "manage_messages",
    "manage_threads",
    "manage_events",
    "manage_nicknames",
    "manage_expressions",
    "mute_members",
    "deafen_members",
    "move_members",
    "create_instant_invite",
    "view_guild_insights",
    "view_creator_monetization_analytics",
    "create_events",
    "create_expressions",
    "pin_messages",
    "bypass_slowmode",
)


def extra_roles_only(row) -> bool:
    try:
        return json.loads(row["payload_json"] or "{}").get(PAYLOAD_FLAG) is True
    except (ValueError, TypeError, AttributeError):
        return False


def role_can_view(channel, default_role, role) -> bool:
    """Resolve visibility from fresh roles/overwrites, never the guild cache."""
    value = default_role.permissions.value | role.permissions.value
    targets = (default_role,) if role.id == default_role.id else (default_role, role)
    for target in targets:
        allow, deny = channel.overwrites_for(target).pair()
        value = (value & ~deny.value) | allow.value
    return bool(value & discord.Permissions(view_channel=True).value)


class RegistrationRolesService:
    def __init__(self, database, settings, audit, *, sleep=asyncio.sleep, clock=utc_now_ms):
        self.database, self.settings, self.audit = database, settings, audit
        self.sleep, self.clock = sleep, clock
        self.channel_inventory = {}

    async def role_ids(self, guild_id: int) -> tuple[int, ...]:
        values = await self.settings.get(guild_id, SETTING, [])
        if not isinstance(values, list) or len(values) > 20:
            raise ValueError("Configuração de cargos adicionais inválida")
        if any(
            isinstance(value, bool) or not str(value).isdigit() or int(value) <= 0
            for value in values
        ):
            raise ValueError("ID de cargo adicional inválido")
        return tuple(sorted({int(value) for value in values}))

    async def eligible_ids(self, guild_id: int, *, discord_id: int | None = None) -> list[int]:
        gate_enabled = bool(await self.settings.get(guild_id, "registration_gate_enabled", False))
        rows = await self.database.fetchall(
            """SELECT m.discord_id FROM members m
               LEFT JOIN registration_gate_records r
                 ON r.guild_id=m.guild_id AND r.discord_id=m.discord_id
               WHERE m.guild_id=? AND m.status IN ('ACTIVE','AWAY','RESERVE')
                 AND (? IS NULL OR m.discord_id=?)
                 AND ((r.status='REGISTERED' AND r.member_id=m.id)
                      OR (?=0 AND r.id IS NULL))
                 AND NOT EXISTS (SELECT 1 FROM member_blacklists b
                     WHERE b.guild_id=m.guild_id AND b.discord_id=m.discord_id AND b.status='ACTIVE')
               ORDER BY m.id""",
            (guild_id, discord_id, discord_id, int(gate_enabled)),
        )
        return [int(row["discord_id"]) for row in rows]

    async def validate_roles(self, guild, role_ids: tuple[int, ...]) -> list:
        """Reject hierarchy/staff/rank drift; never modify the roles themselves."""
        roles = {role.id: role for role in await guild.fetch_roles()}
        default_role = roles.get(guild.id)
        if (
            not default_role
            or not default_role.is_default()
            or default_role.permissions.administrator
        ):
            raise ValueError("Cargo padrão ausente ou com administração global")
        # Use the fresh complete guild inventory, not stale stored panel IDs.
        # Cover every currently private channel without reading any messages.
        private_channels = await guild.fetch_channels()
        if not private_channels or any(
            channel.guild.id != guild.id for channel in private_channels
        ):
            raise ValueError("Inventário de canais vazio ou de outro servidor")
        configured_channel_ids = set()
        for key in (
            "shield_central_channel_id",
            "audit_channel_id",
            "registration_approval_channel_id",
            "registration_history_channel_id",
            "recruitment_review_channel_id",
            "recruitment_queue_channel_id",
            "ticket_transcript_channel_id",
        ):
            identifier = await self.settings.get(guild.id, key)
            if identifier:
                configured_channel_ids.add(int(identifier))
        self.channel_inventory[guild.id] = {
            "count": len(private_channels),
            "configured_absent": len(
                configured_channel_ids - {channel.id for channel in private_channels}
            ),
        }
        configured = {
            key: value
            for key, value in self.settings.DEFAULTS.items()
            if key.endswith(("_role_id", "_role_ids")) and key != SETTING
        }
        for row in await self.database.fetchall(
            "SELECT setting_key,value_json FROM guild_settings WHERE guild_id=?",
            (guild.id,),
        ):
            if (
                row["setting_key"].endswith(("_role_id", "_role_ids"))
                and row["setting_key"] != SETTING
            ):
                configured[row["setting_key"]] = json.loads(row["value_json"])
        reserved_ids = {
            int(item)
            for value in configured.values()
            for item in (value if isinstance(value, list) else [value])
            if item and not isinstance(item, bool) and str(item).isdigit()
        }
        bot_member = guild.me
        if not bot_member or not bot_member.guild_permissions.manage_roles:
            raise ValueError("Bot sem permissão para gerenciar cargos")
        validated = []
        for role_id in role_ids:
            role = roles.get(role_id)
            if not role or role.managed or role.is_default() or not role < bot_member.top_role:
                raise ValueError(f"Cargo indisponível ou fora da hierarquia: {role_id}")
            if any(
                getattr(role.permissions, permission, False)
                for permission in PRIVILEGED_PERMISSIONS
            ):
                raise ValueError(f"Cargo com privilégio administrativo: {role_id}")
            profiles = await self.settings.role_profiles(guild.id, {role_id})
            if profiles - {"MEMBRO"}:
                raise ValueError(f"Cargo com perfil privilegiado: {role_id}")
            functional = await self.database.fetchone(
                """SELECT 1 FROM ranks WHERE guild_id=? AND discord_role_id=?
                   UNION ALL SELECT 1 FROM discord_role_mappings
                     WHERE guild_id=? AND discord_role_id=? AND enabled=1
                       AND (mapping_type IN ('RANK','POSITION')
                            OR (mapping_type='ACCESS' AND access_profile_id IN
                                (SELECT id FROM access_profiles WHERE guild_id=? AND code<>'MEMBRO')))
                   UNION ALL SELECT 1 FROM course_staff_roles WHERE guild_id=? AND role_id=?
                   UNION ALL SELECT 1 FROM course_catalog WHERE guild_id=? AND course_role_id=?
                   UNION ALL SELECT 1 FROM special_unit_guild_resources WHERE guild_id=?
                     AND ? IN (member_role_id,assistant_role_id,command_role_id)
                   LIMIT 1""",
                (
                    guild.id,
                    role_id,
                    guild.id,
                    role_id,
                    guild.id,
                    guild.id,
                    role_id,
                    guild.id,
                    role_id,
                    guild.id,
                    role_id,
                ),
            )
            if functional:
                raise ValueError(f"Cargo de patente ou função: {role_id}")
            if any(
                role_can_view(channel, default_role, role)
                and not role_can_view(channel, default_role, default_role)
                for channel in private_channels
            ):
                raise ValueError(f"Cargo libera área administrativa privada: {role_id}")
            if role_id in reserved_ids:
                raise ValueError(f"Cargo já configurado para estado/função no sistema: {role_id}")
            validated.append(role)
        return validated

    async def enqueue_member(
        self,
        guild_id: int,
        discord_id: int,
        *,
        actor_id: int,
        current_role_ids: set[int] | None = None,
        batch: str | None = None,
    ) -> int | None:
        role_ids = await self.role_ids(guild_id)
        if not role_ids or (current_role_ids is not None and set(role_ids) <= current_role_ids):
            return None
        if not await self.eligible_ids(guild_id, discord_id=discord_id):
            return None
        async with self.database.transaction() as connection:
            cursor = await connection.execute(
                """SELECT id,payload_json,status FROM web_action_outbox
                   WHERE guild_id=? AND target_discord_id=? AND action_type='MEMBER_SYNC'
                     AND status IN ('PENDING','PROCESSING','FAILED') AND attempts<10""",
                (guild_id, discord_id),
            )
            for row in await cursor.fetchall():
                if extra_roles_only(row):
                    return int(row["id"])
            correlation = f"registration-extra:{batch}:{discord_id}" if batch else str(uuid.uuid4())
            existing = await connection.execute(
                "SELECT id FROM web_action_outbox WHERE correlation_id=?",
                (correlation,),
            )
            if row := await existing.fetchone():
                return int(row["id"])
            now = self.clock()
            cursor = await connection.execute(
                """INSERT INTO web_action_outbox(guild_id,action_type,target_discord_id,payload_json,
                       requested_by,correlation_id,available_at,created_at)
                   VALUES (?,'MEMBER_SYNC',?,?,?,?,?,?)""",
                (
                    guild_id,
                    discord_id,
                    json.dumps({PAYLOAD_FLAG: True, "batch": batch}),
                    actor_id,
                    correlation,
                    now,
                    now,
                ),
            )
            return int(cursor.lastrowid)

    async def enqueue_existing(self, guild_id: int, *, actor_id: int, batch: str) -> list[int]:
        jobs = []
        for discord_id in await self.eligible_ids(guild_id):
            job_id = await self.enqueue_member(guild_id, discord_id, actor_id=actor_id, batch=batch)
            if job_id is not None:
                jobs.append(job_id)
        return jobs

    def save_proof(self, row, status: str, **fields) -> None:
        PROOFS.mkdir(mode=0o700, parents=True, exist_ok=True)
        PROOFS.chmod(0o700)
        target = PROOFS / f"{int(row['id'])}.json"
        temporary = target.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(
                {
                    "at": self.clock(),
                    "guild_id": int(row["guild_id"]),
                    "job_id": int(row["id"]),
                    "status": status,
                    **fields,
                }
            ),
            encoding="utf-8",
        )
        temporary.chmod(0o600)
        os.replace(temporary, target)

    async def dispatch(self, row, guild) -> None:
        if guild.id != int(row["guild_id"]):
            raise ValueError("Guild da entrega não corresponde à fila")
        target_id = int(row["target_discord_id"])
        role_ids = await self.role_ids(guild.id)
        if not role_ids or not await self.eligible_ids(guild.id, discord_id=target_id):
            self.save_proof(row, "SKIPPED", reason="NO_LONGER_ELIGIBLE_OR_DISABLED")
            return
        roles = await self.validate_roles(guild, role_ids)
        try:
            member = await guild.fetch_member(target_id)
        except discord.NotFound:
            self.save_proof(row, "SKIPPED", reason="NOT_IN_GUILD")
            return
        if member.bot:
            self.save_proof(row, "SKIPPED", reason="BOT")
            return
        before = {role.id for role in member.roles}
        for role in roles:
            if role.id in before:
                continue
            if role_ids != await self.role_ids(guild.id):
                raise RuntimeError("Configuração de cargos mudou durante a entrega")
            if not await self.eligible_ids(guild.id, discord_id=target_id):
                self.save_proof(row, "SKIPPED", reason="REGISTRATION_CHANGED")
                return
            refreshed_roles = await self.validate_roles(guild, role_ids)
            role = next(item for item in refreshed_roles if item.id == role.id)
            await member.add_roles(
                role, atomic=True, reason="Cargos adicionais do cadastro • fila autorizada"
            )
            await self.sleep(PACE_SECONDS)
        verified = await guild.fetch_member(target_id)
        after = {role.id for role in verified.roles}
        if role_ids != await self.role_ids(guild.id) or not await self.eligible_ids(
            guild.id, discord_id=target_id
        ):
            raise RuntimeError("Cadastro ou configuração mudou na conferência final")
        await self.validate_roles(guild, role_ids)
        if not set(role_ids) <= after:
            raise RuntimeError("Discord ainda não confirmou todos os cargos adicionais")
        if not before <= after:
            raise RuntimeError("Os cargos anteriores mudaram durante a entrega")
        correlation = f"{row['correlation_id']}:audit:registration-extra-{row['id']}"
        recorded = await self.database.fetchone(
            "SELECT guild_id,target_id,action FROM audit_logs WHERE correlation_id=?",
            (correlation,),
        )
        if recorded:
            if (int(recorded["guild_id"]), int(recorded["target_id"]), recorded["action"]) != (
                guild.id,
                target_id,
                "REGISTRATION_EXTRA_ROLES_VERIFIED",
            ):
                raise RuntimeError("Correlação da entrega adicional já vinculada a outra ação")
        else:
            await self.audit.record(
                guild.id,
                "REGISTRATION_EXTRA_ROLES_VERIFIED",
                target_id=target_id,
                actor_id=int(row["requested_by"]),
                after={
                    "job_id": int(row["id"]),
                    "role_ids": list(role_ids),
                    "previous_roles_preserved": True,
                    "added": len(set(role_ids) - before),
                },
                correlation_id=correlation,
            )
        self.save_proof(
            row,
            "VERIFIED",
            role_ids=list(role_ids),
            previous_roles_preserved=True,
            added=len(set(role_ids) - before),
        )
