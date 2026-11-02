"""Discord transport; database state is owned by OrgTagService, never embeds."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime

import discord

from choque.errors import PermissionDenied, ValidationError
from choque.org_tag_config import APPROVER_ROLE_ID, REQUEST_CHANNEL_ID, TAG_ROLE_ID, OrgTagConfig
from choque.registration_roles import PRIVILEGED_PERMISSIONS


def request_custom_id(request_id):
    return f"choque:orgtag:applied:{request_id}:v1"


def has_button(message, custom_id):
    return any(
        getattr(child, "custom_id", None) == custom_id
        for row in message.components
        for child in row.children
    )


class OrgTagDelivery:
    def __init__(self, bot):
        self.bot = bot
        self.service = bot.services.org_tags
        self.locks = {}

    def guild(self, guild_id):
        guild = self.bot.get_guild(int(guild_id))
        if guild is None:
            raise ValidationError(
                "O bot precisa estar nos servidores configurados para a TAG de Organizações."
            )
        return guild

    async def config(self):
        config = await OrgTagConfig.load(self.bot)
        if config is None:
            raise ValidationError(
                "A solicitação de TAG DC Orgs está desativada pela administração."
            )
        return config

    async def channel(self, guild_id, channel_id):
        channel = await self.guild(guild_id).fetch_channel(int(channel_id))
        if not isinstance(channel, discord.TextChannel) or channel.guild.id != int(guild_id):
            raise ValidationError(
                "O canal de solicitações não corresponde ao servidor configurado."
            )
        return channel

    async def role_for_guild(self, guild_id):
        """Pure guild/role preflight, also used by an authorized rollout."""
        guild = self.guild(guild_id)
        roles = {role.id: role for role in await guild.fetch_roles()}
        role = roles.get(TAG_ROLE_ID)
        bot_member = await guild.fetch_member(self.bot.user.id)
        if not role or role.managed or role.is_default() or role.guild.id != guild.id:
            raise ValidationError("O cargo de TAG de Organizações está indisponível.")
        if any(getattr(role.permissions, name, False) for name in PRIVILEGED_PERMISSIONS):
            raise ValidationError(
                "O cargo de TAG recebeu privilégios incompatíveis; avise a administração."
            )
        privileged = await self.bot.services.database.fetchone(
            "SELECT 1 FROM ranks WHERE guild_id=? AND discord_role_id=? "
            "UNION ALL SELECT 1 FROM discord_role_mappings m "
            "LEFT JOIN access_profiles p ON p.id=m.access_profile_id "
            "WHERE m.guild_id=? AND m.discord_role_id=? AND m.enabled=1 "
            "AND (m.mapping_type IN ('RANK','POSITION') OR (m.mapping_type='ACCESS' AND p.code<>'MEMBRO')) "
            "UNION ALL SELECT 1 FROM course_staff_roles WHERE guild_id=? AND role_id=? "
            "UNION ALL SELECT 1 FROM course_catalog WHERE guild_id=? AND course_role_id=? "
            "UNION ALL SELECT 1 FROM special_unit_guild_resources WHERE guild_id=? "
            "AND ? IN (member_role_id,assistant_role_id,command_role_id) LIMIT 1",
            (
                guild.id,
                role.id,
                guild.id,
                role.id,
                guild.id,
                role.id,
                guild.id,
                role.id,
                guild.id,
                role.id,
            ),
        )
        profiles = await self.bot.services.settings.role_profiles(guild.id, {role.id})
        if privileged or profiles - {"MEMBRO"}:
            raise ValidationError(
                "O cargo de TAG foi vinculado a uma função administrativa ou patente."
            )
        settings = self.bot.services.settings
        reserved = {
            key: value
            for key, value in settings.DEFAULTS.items()
            if key.endswith(("_role_id", "_role_ids"))
        }
        reserved.update(
            {
                key: value
                for (guild_id, key), value in settings.GUILD_DEFAULTS.items()
                if guild_id == guild.id and key.endswith(("_role_id", "_role_ids"))
            }
        )
        for entry in await self.bot.services.database.fetchall(
            "SELECT setting_key,value_json FROM guild_settings WHERE guild_id=? "
            "AND (setting_key GLOB '*_role_id' OR setting_key GLOB '*_role_ids')",
            (guild.id,),
        ):
            reserved[entry["setting_key"]] = json.loads(entry["value_json"])
        if any(
            str(item) == str(TAG_ROLE_ID)
            for value in reserved.values()
            for item in (value if isinstance(value, list) else [value])
        ):
            raise ValidationError("O cargo de TAG está reservado para outra função no sistema.")
        if (
            bot_member.id != self.bot.user.id
            or bot_member.guild.id != guild.id
            or not bot_member.guild_permissions.manage_roles
            or role >= bot_member.top_role
        ):
            raise ValidationError(
                "O bot precisa gerenciar cargos e estar acima do cargo TAG de Organizações."
            )
        return role

    async def target(self, guild_id, discord_id):
        role = await self.role_for_guild(guild_id)
        guild = self.guild(guild_id)
        member = await guild.fetch_member(int(discord_id))
        if member.id != int(discord_id) or member.guild.id != guild.id or member.bot:
            raise ValidationError("O solicitante não foi encontrado no servidor do cargo TAG.")
        return member, role

    async def approver(self, row, actor_id):
        member = await self.guild(row["request_guild_id"]).fetch_member(actor_id)
        if (
            member.id != actor_id
            or member.guild.id != row["request_guild_id"]
            or member.bot
            or not any(role.id == APPROVER_ROLE_ID for role in member.roles)
        ):
            raise PermissionDenied("Você não possui permissão para aplicar TAGs.")
        return member

    def validate_message(self, row, message, *, require_button=True):
        if (
            message.guild.id != row["request_guild_id"]
            or message.channel.id != row["channel_id"]
            or message.author.id != self.bot.user.id
            or (require_button and not has_button(message, request_custom_id(row["id"])))
            or (row["message_id"] is not None and message.id != row["message_id"])
        ):
            raise ValidationError("Este botão não pertence à mensagem original da solicitação.")

    async def reaction(self, channel, message, config):
        try:
            emojis = await channel.guild.fetch_emojis()
            emoji = next(
                (
                    e
                    for e in emojis
                    if (e.id == config.emoji_id if config.emoji_id else e.name == config.emoji_name)
                ),
                None,
            )
            if emoji is None and config.emoji_id:
                emoji = self.bot.get_emoji(config.emoji_id)
            await message.add_reaction(emoji or "⏳")
        except discord.DiscordException:
            # Reaction failure never discards a published request or marks it completed.
            return False
        return True

    async def submit(self, interaction, bgr_id):
        config = await self.config()
        if not interaction.guild or interaction.guild.id != config.source_guild_id:
            raise ValidationError("Use o painel no servidor CHOQUE configurado.")
        source_member = await self.guild(config.source_guild_id).fetch_member(interaction.user.id)
        if (
            source_member.id != interaction.user.id
            or source_member.guild.id != config.source_guild_id
            or source_member.bot
        ):
            raise PermissionDenied("Não foi possível confirmar seu usuário no Discord da CHOQUE.")
        member, _ = await self.target(config.target_guild_id, source_member.id)
        if any(role.id == TAG_ROLE_ID for role in member.roles):
            return "Você já possui a TAG de Organizações."
        channel = await self.channel(config.request_guild_id, REQUEST_CHANNEL_ID)
        active = await self.service.active_for(config.source_guild_id, source_member.id)
        if active and active["status"] == "PENDING":
            try:
                await channel.fetch_message(active["message_id"])
            except discord.NotFound:
                await self.service.mark_message_missing(active["id"])
        row = await self.service.create(
            config.source_guild_id,
            source_member.id,
            interaction.user.name,
            bgr_id,
            request_guild_id=config.request_guild_id,
            target_guild_id=config.target_guild_id,
            channel_id=REQUEST_CHANNEL_ID,
            approver_role_id=APPROVER_ROLE_ID,
            role_id=TAG_ROLE_ID,
        )
        try:
            message = await channel.send(
                embed=self.request_embed(row),
                view=self.request_view(row),
                nonce=row["nonce"],
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except (discord.Forbidden, discord.NotFound) as exc:
            await self.service.mark_send_failed(row["id"])
            raise ValidationError(
                "Não consegui enviar sua solicitação. Avise a administração e tente novamente."
            ) from exc
        except (discord.DiscordException, OSError, TimeoutError) as exc:
            await self.service.mark_send_failed(row["id"], uncertain=True)
            raise ValidationError(
                "O Discord não confirmou o envio. Não repita agora; o bot verificará a solicitação salva."
            ) from exc
        try:
            await self.service.mark_sent(row["id"], message.id)
        except Exception as exc:
            raise ValidationError(
                "O envio ficou com confirmação pendente. Aguarde a recuperação; não abra outra solicitação."
            ) from exc
        reacted = await self.reaction(channel, message, config)
        return "✅ Sua solicitação foi enviada." + (
            " A reação de carregamento ficou indisponível." if not reacted else ""
        )

    async def cleanup(self, row):
        if row["status"] == "COMPLETED":
            return True
        channel = await self.channel(row["request_guild_id"], row["channel_id"])
        try:
            message = await channel.fetch_message(row["message_id"])
        except discord.NotFound:
            await self.service.complete(row["id"])
            return True
        self.validate_message(row, message)
        try:
            await message.delete()
        except discord.NotFound:
            pass
        except discord.DiscordException:
            return False
        await self.service.complete(row["id"])
        return True

    async def approve(self, interaction, request_id):
        config = await self.config()
        lock = self.locks.setdefault(request_id, asyncio.Lock())
        async with lock:
            row = await self.service.get(request_id)
            if row["source_guild_id"] != config.source_guild_id:
                raise ValidationError("A solicitação não pertence a esta configuração.")
            if not interaction.guild or interaction.guild.id != row["request_guild_id"]:
                raise PermissionDenied("Você não possui permissão para aplicar TAGs.")
            await self.approver(row, interaction.user.id)
            if interaction.message is None:
                raise ValidationError("A mensagem original não está disponível.")
            self.validate_message(row, interaction.message)
            if row["status"] in {"PREPARING", "SEND_UNCERTAIN"}:
                row = await self.service.mark_sent(row["id"], interaction.message.id)
            if row["status"] == "COMPLETED":
                return "✅ Esta solicitação já foi concluída."
            if row["status"] == "APPLIED":
                return "✅ TAG já confirmada." + (
                    " Solicitação removida."
                    if await self.cleanup(row)
                    else " A exclusão está pendente e será tentada novamente."
                )
            row = await self.service.claim(row["id"], interaction.user.id)
            try:
                member, role = await self.target(row["target_guild_id"], row["discord_id"])
                await self.approver(row, interaction.user.id)
                await self.service.require_eligible(row["id"])
                if not any(current.id == TAG_ROLE_ID for current in member.roles):
                    await member.add_roles(
                        role,
                        atomic=True,
                        reason=f"TAG DC Orgs • solicitação #{row['id']} • responsável {interaction.user.id}",
                    )
                confirmed = await self.guild(row["target_guild_id"]).fetch_member(row["discord_id"])
                if (
                    confirmed.id != row["discord_id"]
                    or confirmed.guild.id != row["target_guild_id"]
                    or not any(r.id == TAG_ROLE_ID for r in confirmed.roles)
                ):
                    raise ValidationError(
                        "O Discord ainda não confirmou o cargo. A solicitação foi mantida para nova tentativa."
                    )
            except Exception:
                await self.service.release_claim(row["id"], row["claim_token"])
                raise
            row = await self.service.mark_applied(row["id"], row["claim_token"])
            try:
                removed = await self.cleanup(row)
            except discord.DiscordException:
                removed = False
            return "✅ TAG aplicada e confirmada." + (
                " Solicitação removida da fila."
                if removed
                else " A exclusão da mensagem ficou pendente; o bot tentará novamente."
            )

    async def find_sent_message(self, row, channel):
        after = datetime.fromtimestamp(row["created_at"] / 1000, UTC)
        found = []
        async for message in channel.history(limit=200, after=after, oldest_first=True):
            if message.author.id == self.bot.user.id and has_button(
                message, request_custom_id(row["id"])
            ):
                found.append(message)
        if len(found) == 1:
            self.validate_message(row, found[0])
            return found[0]
        return None

    async def reject(self, interaction, request_id, *, reason, expected_version):
        config = await self.config()
        async with self.locks.setdefault(request_id, asyncio.Lock()):
            row = await self.service.get(request_id)
            if row["source_guild_id"] != config.source_guild_id:
                raise ValidationError("A solicitação não pertence a esta configuração.")
            if (not interaction.guild or interaction.guild.id != row["request_guild_id"]
                or interaction.channel_id != row["channel_id"]):
                raise PermissionDenied("Use a solicitação original no servidor de Organizações.")
            await self.approver(row, interaction.user.id)
            if interaction.message is not None:
                self.validate_message(row, interaction.message)
            channel = await self.channel(row["request_guild_id"], row["channel_id"])
            message = await channel.fetch_message(row["message_id"])
            self.validate_message(row, message)
            await self.approver(row, interaction.user.id)
            row = await self.service.reject(request_id, actor_id=interaction.user.id,
                                            reason=reason, expected_version=expected_version)
            rendered = await self.render_rejection(row)
            return "❌ Solicitação de TAG DC Orgs recusada e motivo registrado." + (
                "" if rendered else " A atualização do cartão está pendente e será tentada novamente."
            )

    async def render_rejection(self, row):
        try:
            channel = await self.channel(row["request_guild_id"], row["channel_id"])
            message = await channel.fetch_message(row["message_id"])
            self.validate_message(row, message, require_button=False)
            await message.edit(embed=self.request_embed(row), view=None,
                               allowed_mentions=discord.AllowedMentions.none())
        except discord.NotFound:
            pass
        except (discord.DiscordException, OSError, TimeoutError):
            return False
        await self.service.mark_rejection_rendered(row["id"])
        return True

    async def reconcile_once(self):
        config = await self.config()
        for snapshot in await self.service.pending_recovery():
            if snapshot["source_guild_id"] != config.source_guild_id:
                continue
            async with self.locks.setdefault(snapshot["id"], asyncio.Lock()):
                row = await self.service.get(snapshot["id"])
                try:
                    if row["status"] in {"PREPARING", "SEND_UNCERTAIN"}:
                        channel = await self.channel(row["request_guild_id"], row["channel_id"])
                        message = await self.find_sent_message(row, channel)
                        if message:
                            await self.service.mark_sent(row["id"], message.id)
                            await self.reaction(channel, message, config)
                    elif row["status"] == "APPLYING":
                        member, _ = await self.target(row["target_guild_id"], row["discord_id"])
                        if any(role.id == TAG_ROLE_ID for role in member.roles):
                            row = await self.service.mark_applied(row["id"], row["claim_token"])
                            await self.cleanup(row)
                        else:
                            await self.service.release_claim(row["id"], row["claim_token"])
                    elif row["status"] == "APPLIED":
                        await self.cleanup(row)
                    elif row["status"] == "REJECTED":
                        await self.render_rejection(row)
                except (discord.DiscordException, ValidationError, OSError, TimeoutError):
                    # Preserve the durable row for a later retry; don't grant or resend blindly.
                    continue
            await asyncio.sleep(0.25)
        for snapshot in await self.service.pending_control_updates():
            if snapshot["source_guild_id"] != config.source_guild_id:
                continue
            async with self.locks.setdefault(snapshot["id"], asyncio.Lock()):
                row = await self.service.get(snapshot["id"])
                if row["status"] != "PENDING":
                    continue
                try:
                    channel = await self.channel(row["request_guild_id"], row["channel_id"])
                    message = await channel.fetch_message(row["message_id"])
                    self.validate_message(row, message)
                    await message.edit(embed=self.request_embed(row), view=self.request_view(row),
                                       allowed_mentions=discord.AllowedMentions.none())
                    await self.service.mark_controls_rendered(row["id"])
                except discord.NotFound:
                    await self.service.mark_message_missing(row["id"])
                except (discord.DiscordException, ValidationError, OSError, TimeoutError):
                    await self.service.mark_controls_failed(row["id"])
            await asyncio.sleep(0.25)
