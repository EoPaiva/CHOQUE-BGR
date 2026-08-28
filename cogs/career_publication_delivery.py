from __future__ import annotations

import json
import logging

import discord

from choque.errors import ConflictError, NotFoundError
from cogs.career_publication_ui import CareerPublicationView

LOGGER = logging.getLogger(__name__)


class CareerPublicationDelivery:
    """Movement-only delivery. Ambiguous sends are adopted, never blindly repeated."""

    def __init__(self, bot, embed_factory):
        self.bot = bot
        self.services = bot.services
        self.embed_factory = embed_factory

    def embed(self, row):
        payload = json.loads(row["payload_json"])
        payload.update(
            {
                "occurred_at": payload.get("occurred_at") or row["created_at"],
                "public_reason": row["public_reason"],
                "reason_version": row["reason_version"],
                "reason_editor_id": row["reason_editor_id"],
                "reason_edited_at": row["reason_edited_at"],
            }
        )
        embed = self.embed_factory(str(row["notification_type"]), payload)
        embed.set_footer(text=f"CHOQUE:career:{row['id']} • motivo v{row['reason_version']}")
        return embed

    async def _once(self, row, channel, embed, *, dm=False):
        message_field = "dm_message_id" if dm else "channel_message_id"
        start_field = "dm_delivery_started_at" if dm else "delivery_started_at"
        if row[message_field]:
            return await channel.fetch_message(int(row[message_field]))
        marker = f"CHOQUE:career:{row['id']} •"
        if row[start_field] is not None:
            async for message in channel.history(limit=100):
                if message.author.id == self.bot.user.id and any(
                    (item.footer.text or "").startswith(marker) for item in message.embeds
                ):
                    return message
            raise ConflictError(
                "Entrega anterior incerta: marcador não localizado. Conferência humana necessária; reenvio bloqueado."
            )
        now = self.services.career.clock()
        await self.services.database.execute(
            f"UPDATE career_notifications SET {start_field}=? WHERE id=?",
            (now, row["id"]),
        )
        try:
            kwargs = {
                "embed": embed,
                "nonce": int(row["id"]),
                "allowed_mentions": discord.AllowedMentions.none(),
            }
            if not dm:
                kwargs["view"] = CareerPublicationView()
            return await channel.send(**kwargs)
        except (discord.Forbidden, discord.NotFound):
            # These are definite rejections; network/timeouts remain ambiguous.
            await self.services.database.execute(
                f"UPDATE career_notifications SET {start_field}=NULL WHERE id=?",
                (row["id"],),
            )
            raise

    async def deliver(self, row):
        now = self.services.career.clock()
        if json.loads(row["payload_json"]).get("source") == "DISCORD_SYNC":
            await self.services.database.execute(
                "UPDATE career_notifications SET status='FAILED', attempts=6, last_error=? WHERE id=?",
                ("Publicação técnica bloqueada; histórico preservado.", row["id"]),
            )
            return
        try:
            guild = self.bot.get_guild(int(row["guild_id"]))
            if guild is None:
                raise NotFoundError("Servidor do boletim indisponível.")
            channel_id = row["channel_id"] or await self.services.settings.get(
                guild.id, row["channel_setting_key"]
            )
            channel = guild.get_channel(int(channel_id)) if channel_id else None
            if not isinstance(channel, discord.TextChannel):
                raise NotFoundError("Canal do boletim não encontrado.")
            await self.services.database.execute(
                "UPDATE career_notifications SET channel_id=? WHERE id=?",
                (channel.id, row["id"]),
            )
            embed = self.embed(row)
            message = await self._once(row, channel, embed)
            await self.services.database.execute(
                "UPDATE career_notifications SET channel_message_id=?, updated_at=? WHERE id=?",
                (message.id, now, row["id"]),
            )
            dm_error = None
            if row["target_discord_id"] and not row["dm_message_id"]:
                target_id = int(row["target_discord_id"])
                target = guild.get_member(target_id) or self.bot.get_user(target_id)
                try:
                    target = target or await self.bot.fetch_user(target_id)
                    dm = await target.create_dm()
                    await self.services.database.execute(
                        "UPDATE career_notifications SET dm_channel_id=? WHERE id=?",
                        (dm.id, row["id"]),
                    )
                    dm_message = await self._once(row, dm, embed, dm=True)
                    await self.services.database.execute(
                        "UPDATE career_notifications SET dm_message_id=?, updated_at=? WHERE id=?",
                        (dm_message.id, now, row["id"]),
                    )
                except (discord.Forbidden, discord.NotFound):
                    dm_error = "DM indisponível; boletim público entregue."
            await self.services.database.execute(
                "UPDATE career_notifications SET status='DELIVERED', delivered_at=?, last_error=?, "
                "rendered_reason_version=?, publication_version=1, updated_at=? WHERE id=? AND status='PROCESSING'",
                (now, dm_error, row["reason_version"], now, row["id"]),
            )
            if row["notification_type"] == "PROMOTION" and str(row["correlation_id"]).startswith(
                "career-notification-"
            ):
                await self.services.database.execute(
                    "UPDATE career_progression_events SET published_at=? WHERE personnel_action_id=?",
                    (now, row["subject_id"]),
                )
        except Exception as exc:
            delay = min(300_000, 5_000 * 2 ** min(int(row["attempts"] or 0) + 1, 6))
            await self.services.database.execute(
                "UPDATE career_notifications SET status='FAILED', available_at=?, last_error=?, updated_at=? WHERE id=?",
                (now + delay, str(exc)[:500], now, row["id"]),
            )
            LOGGER.warning(
                "Boletim de carreira %s aguarda recuperação (%s)", row["id"], type(exc).__name__
            )

    async def refresh_reasons(self):
        now = self.services.career.clock()
        rows = await self.services.database.fetchall(
            "SELECT * FROM career_notifications WHERE notification_type IN ('PROMOTION','DEMOTION') "
            "AND status='DELIVERED' AND (reason_version>rendered_reason_version OR publication_version=0) "
            "AND channel_message_id IS NOT NULL AND available_at<=? ORDER BY id LIMIT 10",
            (now,),
        )
        for row in rows:
            try:
                if json.loads(row["payload_json"]).get("source") == "DISCORD_SYNC":
                    await self.services.database.execute(
                        "UPDATE career_notifications SET publication_version=1, last_error=? WHERE id=?",
                        ("Boletim técnico legado preservado, sem novos controles.", row["id"]),
                    )
                    continue
                guild = self.bot.get_guild(int(row["guild_id"]))
                channel_id = row["channel_id"] or (
                    await self.services.settings.get(guild.id, row["channel_setting_key"])
                    if guild
                    else None
                )
                channel = guild.get_channel(int(channel_id)) if guild and channel_id else None
                if not channel:
                    raise NotFoundError("Canal original do boletim não encontrado.")
                message = await channel.fetch_message(int(row["channel_message_id"]))
                if message.author.id != self.bot.user.id:
                    raise ConflictError("A mensagem não pertence ao bot.")
                await message.edit(
                    embed=self.embed(row),
                    view=CareerPublicationView(),
                    allowed_mentions=discord.AllowedMentions.none(),
                )
                await self.services.database.execute(
                    "UPDATE career_notifications SET rendered_reason_version=?, publication_version=1, channel_id=?, last_error=NULL "
                    "WHERE id=? AND reason_version=?",
                    (row["reason_version"], channel.id, row["id"], row["reason_version"]),
                )
            except Exception as exc:
                await self.services.database.execute(
                    "UPDATE career_notifications SET available_at=?, last_error=? WHERE id=?",
                    (now + 60_000, f"Edição pendente: {type(exc).__name__}", row["id"]),
                )
