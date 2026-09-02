"""One durable public message per ADV; never mutates the disciplinary decision."""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import UTC, datetime

import discord

from choque.embeds import branded_embed
from choque.errors import ValidationError
from choque.time_utils import discord_timestamp

SEVERITIES = {
    "LEVE": ("🟢", "Leve"),
    "MODERADA": ("🟡", "Moderada"),
    "GRAVE": ("🟠", "Grave"),
    "GRAVISSIMA": ("🔴", "Gravíssima"),
    "ADMINISTRATIVA": ("🔴", "Gravíssima"),
}
STATUSES = {
    "ACTIVE": "EM VIGOR",
    "EXPIRED": "PRAZO ENCERRADO",
    "FULFILLED": "CUMPRIDA",
    "REVOKED": "REVOGADA",
}
INDEX_MARKER = "CHOQUE • ÍNDICE DE ADVs INDIVIDUAIS"
LOGGER = logging.getLogger(__name__)


def public_text(value, limit: int) -> str:
    # Free text must not inject additional mentions or Discord formatting.
    escaped = discord.utils.escape_markdown(discord.utils.escape_mentions(str(value or "—")))
    return escaped if len(escaped) <= limit else escaped[:limit - 1].rstrip("\\") + "…"


def adv_marker(guild_id: int, punishment_id: int) -> str:
    return f"CHOQUE • REGISTRO DISCIPLINAR • {guild_id}/ADV-{punishment_id}"


def build_adv_message(bot, row: dict) -> tuple[str, discord.Embed]:
    severity = str(row.get("severity") or row.get("warning_type") or "MODERADA")
    icon, severity_label = SEVERITIES.get(severity, ("⚪", public_text(severity, 60)))
    status = str(row["status"])
    member_name = public_text(row.get("mta_nick") or row.get("discord_nick") or "Militar", 120)
    content = f"━━━━━━━━━━ 🛡️ REGISTRO DISCIPLINAR ━━━━━━━━━━\n<@{int(row['discord_id'])}> • **{member_name}**"
    embed = branded_embed(
        bot.config.branding,
        title=f"🪖 CHOQUE — ADVERTÊNCIA DISCIPLINAR Nº {row['id']}",
        description=(
            f"**SITUAÇÃO: {STATUSES.get(status, public_text(status, 60))}**\n\n"
            "**Disciplina, hierarquia e responsabilidade.**\n"
            "Este registro formaliza uma decisão disciplinar do Comando. "
            "O integrante deve observar o regulamento e as determinações da corporação."
        ),
        color=0x8B1E1E if status == "ACTIVE" else 0x58656D,
    )
    embed.timestamp = datetime.fromtimestamp(int(row["created_at"]) / 1000, UTC)
    embed.add_field(name="🎖️ Patente", value=public_text(row.get("rank_name") or "Não definida", 200))
    embed.add_field(name="⚖️ Gravidade", value=f"{icon} {severity_label}")
    embed.add_field(name="📋 Motivo da advertência", value=public_text(row["reason"], 1024), inline=False)
    embed.add_field(name="📅 Aplicação", value=discord_timestamp(int(row["starts_at"]), "F"), inline=False)
    ends_at = row.get("ends_at")
    duration = row.get("duration_days")
    period = f"{int(duration)} dia(s)" if duration is not None else "Prazo legado"
    if ends_at is not None:
        period += f"\nTérmino: {discord_timestamp(int(ends_at), 'F')}"
        if status == "ACTIVE":
            period += f" • {discord_timestamp(int(ends_at), 'R')}"
    else:
        period = "Sem prazo definido no registro original."
    embed.add_field(name="⏳ Vigência", value=period, inline=False)
    ended_at = row.get("revoked_at") if status == "REVOKED" else row.get("fulfilled_at")
    if status == "EXPIRED":
        ended_at = ends_at
    if ended_at is not None and status != "ACTIVE":
        embed.add_field(name="📁 Encerramento", value=discord_timestamp(int(ended_at), "F"), inline=False)
    embed.add_field(
        name="🛡️ Determinação do Comando",
        value=("Mantenha postura, respeito e comprometimento com a CHOQUE. "
               "Eventual revisão deve ser solicitada pelos canais administrativos."
               if status == "ACTIVE" else "Medida encerrada. Registro preservado para consulta e auditoria."),
        inline=False,
    )
    embed.set_footer(text=adv_marker(int(row["guild_id"]), int(row["id"])))
    return content, embed


class AdvPublisher:
    """Called under the cog's single-writer lock; pending sends survive restarts."""

    def __init__(self, bot):
        self.bot = bot
        self.db = bot.services.database
        self.clock = bot.services.discipline.clock

    async def _fetch(self, channel, message_id):
        try:
            message = await channel.fetch_message(int(message_id))
        except discord.NotFound:
            return None
        if message.author.id != self.bot.user.id:
            raise ValidationError("Mensagem de ADV pertence a outro autor; revisão necessária.")
        return message

    async def _recover(self, channel, marker, attempted_at):
        # No arbitrary last-N cutoff: an acknowledged send may precede many other messages.
        after = datetime.fromtimestamp((int(attempted_at) - 300_000) / 1000, UTC)
        async for message in channel.history(limit=None, after=after, oldest_first=True):
            if message.author.id == self.bot.user.id and any(
                embed.footer.text == marker for embed in message.embeds
            ):
                return message
        return None

    async def publish(self, guild, channel):
        rows = await self.db.fetchall(
            """SELECT p.*, m.mta_nick, m.discord_nick, r.name AS rank_name
            FROM punishments p
            JOIN members m ON m.id=p.member_id AND m.guild_id=p.guild_id
            LEFT JOIN ranks r ON r.id=m.rank_id
            LEFT JOIN discipline_adv_messages a ON a.guild_id=p.guild_id AND a.punishment_id=p.id
            WHERE p.guild_id=? AND p.punishment_type='WARNING'
              AND (p.status='ACTIVE' OR (a.punishment_id IS NOT NULL AND
                (a.rendered_status IS NULL OR a.rendered_status!=p.status)))
            ORDER BY p.created_at,p.id""", (guild.id,),
        )
        for row in rows:
            try:
                await self._publish_warning(guild, channel, dict(row))
            except (discord.HTTPException, OSError, ValidationError):
                # One inaccessible message must not block the remaining members.
                LOGGER.exception("Falha ao publicar ADV %s na guild %s; retentativa preservada", row["id"], guild.id)
        return await self._publish_index(guild, channel)

    async def _publish_warning(self, guild, channel, row):
        now = self.clock()
        await self.db.execute(
            """INSERT OR IGNORE INTO discipline_adv_messages
            (guild_id,punishment_id,channel_id,attempted_at,updated_at) VALUES(?,?,?,?,?)""",
            (guild.id, row["id"], channel.id, now, now),
        )
        state = await self.db.fetchone(
            "SELECT * FROM discipline_adv_messages WHERE guild_id=? AND punishment_id=?",
            (guild.id, row["id"]),
        )
        if int(state["channel_id"]) != channel.id:
            old_channel = guild.get_channel(int(state["channel_id"]))
            if old_channel:
                old = await self._fetch(old_channel, state["message_id"]) if state["message_id"] else (
                    await self._recover(old_channel, adv_marker(guild.id, row["id"]), state["attempted_at"])
                )
                if old:
                    await old.edit(content=f"Registro ADV #{row['id']} transferido para {channel.mention}.",
                                   embeds=[], view=None, allowed_mentions=discord.AllowedMentions.none())
            await self.db.execute(
                """UPDATE discipline_adv_messages SET channel_id=?,message_id=NULL,
                rendered_hash=NULL,attempted_at=? WHERE guild_id=? AND punishment_id=?""",
                (channel.id, now, guild.id, row["id"]),
            )
            state = dict(state) | {"message_id": None, "rendered_hash": None, "attempted_at": now}
        message = await self._fetch(channel, state["message_id"]) if state["message_id"] else (
            await self._recover(channel, adv_marker(guild.id, row["id"]), state["attempted_at"])
        )
        content, embed = build_adv_message(self.bot, row)
        digest = hashlib.sha256(json.dumps([content, embed.to_dict()], sort_keys=True).encode()).hexdigest()
        kwargs = dict(content=content, embed=embed, allowed_mentions=discord.AllowedMentions.none())
        if message is None:
            # A deleted message starts a new durable attempt before any network send.
            if state["message_id"]:
                await self.db.execute(
                    """UPDATE discipline_adv_messages SET message_id=NULL,attempted_at=?
                    WHERE guild_id=? AND punishment_id=?""", (now, guild.id, row["id"]),
                )
            message = await channel.send(**kwargs)
        elif digest != state["rendered_hash"] or message.id != state["message_id"]:
            await message.edit(**kwargs, view=None)
        await self.db.execute(
            """UPDATE discipline_adv_messages SET message_id=?,rendered_status=?,rendered_hash=?,
            updated_at=? WHERE guild_id=? AND punishment_id=?""",
            (message.id, row["status"], digest, now, guild.id, row["id"]),
        )

    async def _publish_index(self, guild, channel):
        count = await self.db.fetchone(
            "SELECT count(*) FROM punishments WHERE guild_id=? AND punishment_type='WARNING' AND status='ACTIVE'",
            (guild.id,),
        )
        embed = branded_embed(
            self.bot.config.branding, title="🛡️ CHOQUE — CONTROLE DISCIPLINAR",
            description=f"**{count[0]} advertência(s) em vigor.**\n\n"
            "Cada ADV possui uma mensagem individual neste canal, com identificação do militar, "
            "motivo, gravidade e prazo. O encerramento atualiza a mesma mensagem; o histórico permanece preservado.",
        )
        embed.set_footer(text=INDEX_MARKER)
        stored = await self.db.fetchall(
            "SELECT * FROM discipline_adv_panel_pages WHERE guild_id=? ORDER BY page_number", (guild.id,),
        )
        current = next((r for r in stored if r["page_number"] == 1 and r["channel_id"] == channel.id), None)
        message = await self._fetch(channel, current["message_id"]) if current else None
        if message is None:
            async for candidate in channel.history(limit=100):
                if candidate.author.id == self.bot.user.id and any(
                    e.footer.text == INDEX_MARKER for e in candidate.embeds
                ):
                    message = candidate
                    break
        if message:
            await message.edit(content=None, embed=embed, view=None, allowed_mentions=discord.AllowedMentions.none())
        else:
            message = await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
        for old in stored:
            if old["channel_id"] == channel.id and old["message_id"] == message.id:
                continue
            old_channel = guild.get_channel(int(old["channel_id"]))
            old_message = await self._fetch(old_channel, old["message_id"]) if old_channel else None
            if old_message:
                await old_message.edit(
                    content=f"🛡️ Formato atualizado: uma mensagem por ADV. Consulte {message.jump_url}.",
                    embeds=[], view=None, allowed_mentions=discord.AllowedMentions.none(),
                )
        async with self.db.transaction() as db:
            await db.execute("DELETE FROM discipline_adv_panel_pages WHERE guild_id=?", (guild.id,))
            await db.execute(
                "INSERT INTO discipline_adv_panel_pages VALUES(?,1,?,?,?)",
                (guild.id, channel.id, message.id, self.clock()),
            )
            await self.bot.services.settings.upsert_panel(guild.id, "ADV", channel.id, message.id)
        if not message.pinned:
            try:
                await message.pin(reason="CHOQUE: índice das advertências individuais")
            except discord.HTTPException:
                pass
        return message
