"""Human review and restart-safe squad briefings; no Discord Gateway of its own."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from copy import copy
from datetime import UTC, datetime

import discord

from choque.errors import PermissionDenied, ValidationError
from choque.time_utils import utc_now_ms

from .config_ui import respond_error
from .invasion_commands import (
    ErrorModal,
    ErrorView,
    cog,
    live_member,
    require_private_admin_channel,
    send_text,
)

LOGGER = logging.getLogger(__name__)
CHOQUE_GUILD_ID = 1146622062895579186
BRIEFING_CHANNEL_ID = 1557086496157077617
OPEN_STATES = {"REGISTRATION_OPEN", "REGISTRATION_CLOSED", "ACTIVE"}
# Wait for SDK retry/backoff before checking whether a previous send was accepted.
DELIVERY_SETTLE_MS = 5 * 60 * 1000


async def readable_channel(channel):
    """Check REST-fresh membership, roles and overwrites with the SDK resolver."""
    guild = channel.guild
    fresh, member, roles = await asyncio.gather(
        guild.fetch_channel(channel.id), guild.fetch_member(guild.me.id), guild.fetch_roles()
    )
    if not isinstance(fresh, discord.TextChannel) or fresh.guild.id != guild.id:
        raise PermissionDenied("Canal de publicação indisponível.")
    # Resolve against a private snapshot; never overwrite the Gateway guild cache.
    snapshot = copy(guild)
    snapshot._roles = {role.id: role for role in roles}
    resolver = copy(fresh)
    resolver.guild = snapshot
    permissions = resolver.permissions_for(member)
    if not permissions.view_channel or not permissions.read_message_history:
        raise PermissionDenied(
            "O bot precisa visualizar o canal e ler o histórico para recuperar a publicação."
        )
    return fresh


def text(value, limit=120):
    return discord.utils.escape_mentions(discord.utils.escape_markdown(str(value or "")))[:limit]


def decision_text(result):
    if result["placement"] == "REJECTED":
        return "Candidatura recusada."
    if result["placement"] == "FULL":
        return "Candidato aprovado, mas todas as equipes estão lotadas. Ele está aguardando vaga."
    return f"Candidato aprovado e escalado na equipe {text(result['squad_code'])}."


async def review_actor(interaction, guild_id):
    actor = await live_member(interaction, guild_id, "invasion.manage")
    controller = cog(interaction)
    channel_id = await controller.services.settings.get(guild_id, "invasion_panel_channel_id")
    channel = interaction.client.get_guild(guild_id).get_channel(channel_id)
    if not isinstance(channel, discord.TextChannel) or interaction.channel_id != channel_id:
        raise PermissionDenied("Analise a candidatura no canal administrativo de invasões.")
    await require_private_admin_channel(controller, channel.guild, channel)
    return actor


async def decide(interaction, guild_id, app_id, version, approved, reason=None):
    actor = await review_actor(interaction, guild_id)
    controller = cog(interaction)
    result = await controller.services.invasions.decide_and_assign_application(
        guild_id, app_id, actor.id, approved=approved, expected_version=version, reason=reason
    )
    await send_text(interaction, decision_text(result))
    # Discord outages do not turn a committed approval into a false failure.
    await controller.refresh_publications(interaction.guild)


class RejectModal(ErrorModal, title="Recusar candidatura"):
    reason = discord.ui.TextInput(
        label="Motivo", max_length=1000, style=discord.TextStyle.paragraph
    )

    def __init__(self, guild_id, app_id, version):
        super().__init__()
        self.guild_id, self.app_id, self.version = guild_id, app_id, version

    async def on_submit(self, interaction):
        await interaction.response.defer(ephemeral=True)
        await decide(
            interaction, self.guild_id, self.app_id, self.version, False, str(self.reason).strip()
        )


class ReviewButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"invasion:review:(?P<guild>\d+):(?P<app>\d+):(?P<version>\d+):(?P<action>approve|reject)",
):
    def __init__(self, guild_id, app_id, version, action):
        self.guild_id, self.app_id, self.version, self.action = guild_id, app_id, version, action
        super().__init__(
            discord.ui.Button(
                label="Aprovar e escalar" if action == "approve" else "Recusar",
                style=discord.ButtonStyle.success
                if action == "approve"
                else discord.ButtonStyle.danger,
                custom_id=f"invasion:review:{guild_id}:{app_id}:{version}:{action}",
            )
        )

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match["guild"]), int(match["app"]), int(match["version"]), match["action"])

    async def callback(self, interaction):
        try:
            if self.action == "reject":
                # A modal must be the initial response. Bound fresh authorization first.
                await asyncio.wait_for(review_actor(interaction, self.guild_id), timeout=1.8)
                await interaction.response.send_modal(
                    RejectModal(self.guild_id, self.app_id, self.version)
                )
            else:
                await interaction.response.defer(ephemeral=True)
                await decide(interaction, self.guild_id, self.app_id, self.version, True)
        except TimeoutError:
            if not interaction.response.is_done():
                await interaction.response.defer(ephemeral=True)
            await send_text(
                interaction, "A validação demorou. Tente novamente em alguns instantes."
            )
        except Exception as exc:
            await respond_error(interaction, exc)


def review_view(guild_id, app):
    view = ErrorView(timeout=None)
    for action in ("approve", "reject"):
        view.add_item(ReviewButton(guild_id, app["id"], app["version"], action))
    return view


class JoinButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"invasion:join:(?P<guild>\d+):(?P<operation>\d+)",
):
    def __init__(self, guild_id, invasion_id, *, disabled=False):
        self.guild_id, self.invasion_id = guild_id, invasion_id
        super().__init__(
            discord.ui.Button(
                label="Participar",
                style=discord.ButtonStyle.success,
                disabled=disabled,
                custom_id=f"invasion:join:{guild_id}:{invasion_id}",
            )
        )

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match["guild"]), int(match["operation"]))

    async def callback(self, interaction):
        from .invasion_commands import join_and_publish

        try:
            await interaction.response.defer(ephemeral=True)
            await join_and_publish(interaction, self.guild_id, self.invasion_id)
        except Exception as exc:
            await respond_error(interaction, exc)


def join_view(guild_id, invasion_id, *, disabled=False):
    view = ErrorView(timeout=None)
    view.add_item(JoinButton(guild_id, invasion_id, disabled=disabled))
    return view


def chunks(lines, limit=3400):
    pages, current = [], ""
    for line in lines:
        if len(current) + len(line) + 1 > limit:
            pages.append(current)
            current = ""
        current += line + "\n"
    if current:
        pages.append(current)
    return pages or ["Sem posições cadastradas."]


class InvasionPublication:
    def __init__(self, controller):
        self.controller = controller
        self.settings = controller.services.settings
        self.database = controller.services.database
        self.lock = asyncio.Lock()

    async def publish(self, guild, channel, key, embed, *, view=None, asset=None):
        """Reserve a durable intent before send. Unknown delivery never triggers a second send."""
        marker = f"INVASIONS:{guild.id}:{key}"
        payload = embed.to_dict()
        payload.pop("footer", None)
        fingerprint = hashlib.sha256(
            json.dumps(
                {
                    "embed": payload,
                    "asset": asset,
                    "view": view.to_components() if view else [],
                },
                sort_keys=True,
            ).encode()
        ).hexdigest()
        footer = f"{marker} | {fingerprint}"
        embed.set_footer(text=footer)
        panel = await self.database.fetchone(
            "SELECT * FROM panels WHERE guild_id=? AND panel_type=?", (guild.id, key)
        )
        message = None
        retry_absent = False
        if panel:
            if panel["channel_id"] != channel.id:
                raise ValidationError(
                    "Destino de uma publicação mudou; revise antes de republicar."
                )
            if panel["message_id"]:
                try:
                    message = await channel.fetch_message(panel["message_id"])
                except discord.NotFound:
                    pass
            else:
                # Receipts lost after send are recovered by bot author + exact marker.
                history_channel = await readable_channel(channel)
                after = datetime.fromtimestamp((panel["updated_at"] - 1000) / 1000, UTC)
                async for previous in history_channel.history(
                    limit=None, after=after, oldest_first=False
                ):
                    if previous.author.id == self.controller.bot.user.id and any(
                        str(e.footer.text or "").startswith(marker + " | ") for e in previous.embeds
                    ):
                        message = previous
                        await self.settings.upsert_panel(guild.id, key, channel.id, message.id)
                        break
                if message is None:
                    if utc_now_ms() - panel["updated_at"] < DELIVERY_SETTLE_MS:
                        LOGGER.warning("Invasion delivery settling guild=%s key=%s", guild.id, key)
                        return False
                    # Entire history interval completed: no accepted message exists.
                    # Serialize one retry after the prior delivery has settled.
                    await readable_channel(channel)
                    retry_absent = True
        if message and message.author.id != self.controller.bot.user.id:
            raise ValidationError("A mensagem registrada não pertence a este bot.")
        if message and any(e.footer.text == footer for e in message.embeds):
            return True
        kwargs = {"embed": embed, "view": view, "allowed_mentions": discord.AllowedMentions.none()}
        asset_path = self.controller.renderer._path(asset) if asset else None
        if asset_path and (
            not asset_path.is_file() or asset_path.stat().st_size > 10 * 1024 * 1024
        ):
            raise ValidationError("Foto indisponível ou acima de 10 MB; revise o template.")
        if message is None:
            # Cross-process claim: a second runtime can recover, but cannot send concurrently.
            async with self.database.transaction() as connection:
                if panel is None:
                    claimed = await connection.execute(
                        "INSERT OR IGNORE INTO panels(guild_id,panel_type,channel_id,message_id,updated_at) "
                        "VALUES(?,?,?,0,?)",
                        (guild.id, key, channel.id, utc_now_ms()),
                    )
                elif retry_absent:
                    claimed = await connection.execute(
                        "UPDATE panels SET updated_at=? WHERE guild_id=? AND panel_type=? "
                        "AND message_id=0 AND channel_id=? AND updated_at=?",
                        (utc_now_ms(), guild.id, key, channel.id, panel["updated_at"]),
                    )
                else:
                    claimed = await connection.execute(
                        "UPDATE panels SET message_id=0,updated_at=? WHERE guild_id=? AND panel_type=? "
                        "AND message_id=? AND message_id<>0 AND channel_id=?",
                        (utc_now_ms(), guild.id, key, panel["message_id"], channel.id),
                    )
                if claimed.rowcount != 1:
                    return False
        file = discord.File(asset_path, filename="posicoes.png") if asset_path else None
        try:
            if message:
                await message.edit(**kwargs, attachments=[file] if file else [])
            else:
                # Unlike Message.edit, channel.send does not accept view=None.
                if view is None:
                    kwargs.pop("view")
                if file:
                    kwargs["file"] = file
                message = await channel.send(**kwargs)
                await self.settings.upsert_panel(guild.id, key, channel.id, message.id)
        except discord.HTTPException as exc:
            if message is None and 400 <= exc.status < 500 and exc.status not in {408, 429}:
                # Discord definitively rejected the send; no message exists to recover.
                await self.database.execute(
                    "DELETE FROM panels WHERE guild_id=? AND panel_type=? AND channel_id=? AND message_id=0",
                    (guild.id, key, channel.id),
                )
            raise
        finally:
            if file:
                file.close()
        return True

    async def reconcile(self, guild):
        async with self.lock:
            await self.controller.services.modules.require_enabled(guild.id, "INVASIONS")
            service = self.controller.services.invasions
            admin_id = await self.settings.get(guild.id, "invasion_panel_channel_id")
            briefing_id = (
                BRIEFING_CHANNEL_ID
                if guild.id == CHOQUE_GUILD_ID
                else await self.settings.get(guild.id, "invasion_briefing_channel_id")
            )
            admin, briefing = guild.get_channel(admin_id), guild.get_channel(briefing_id)
            member_id = await self.settings.get(guild.id, "invasion_member_channel_id")
            member = guild.get_channel(member_id)
            # Independent lanes: a missing/unsafe admin destination cannot leak a card to briefing.
            if isinstance(admin, discord.TextChannel):
                try:
                    await require_private_admin_channel(self.controller, guild, admin)
                    await self.reviews(guild, admin)
                except Exception:
                    LOGGER.warning("Invasion reviews unavailable guild=%s", guild.id)
            if isinstance(briefing, discord.TextChannel) or isinstance(member, discord.TextChannel):
                for inv in await service.list_invasions(guild.id):
                    published = await self.database.fetchone(
                        "SELECT 1 FROM panels WHERE guild_id=? AND panel_type GLOB ?",
                        (guild.id, f"INV_ROSTER_{inv['id']}_*"),
                    )
                    notice = await self.settings.get_panel(guild.id, f"INV_JOIN_{inv['id']}")
                    if isinstance(member, discord.TextChannel) and (
                        inv["status"] in OPEN_STATES or notice
                    ):
                        try:
                            await self.participation(guild, member, inv, briefing_id)
                        except Exception:
                            LOGGER.warning(
                                "Invasion participation unavailable guild=%s operation=%s",
                                guild.id,
                                inv["id"],
                            )
                    if isinstance(briefing, discord.TextChannel) and (
                        inv["status"] in OPEN_STATES or published
                    ):
                        try:
                            await self.roster(guild, briefing, inv)
                        except Exception:
                            LOGGER.warning(
                                "Invasion roster unavailable guild=%s operation=%s",
                                guild.id,
                                inv["id"],
                            )

    async def participation(self, guild, channel, inv, briefing_id):
        from .invasion_ui import status_label

        service = self.controller.services.invasions
        async with self.database.transaction():
            inv = await service.get_invasion(guild.id, inv["id"])
            squads = await service.invasion_squads(guild.id, inv["id"])
            assignments = await service.list_assignments(guild.id, inv["id"])
        capacity = sum(s["capacity"] for s in squads)
        occupied = sum(a["assignment_type"] in {"MEMBER", "LEADERSHIP"} for a in assignments)
        opened = inv["status"] == "REGISTRATION_OPEN"
        description = f"**{text(inv['title'])}**\nData: <t:{inv['scheduled_at'] // 1000}:F>\n{status_label(inv['status'])}\nVagas livres: {max(0, capacity - occupied)} de {capacity}\n\n"
        description += (
            "Clique em Participar. Você entra automaticamente em uma equipe com vaga livre, sem formulário ou aprovação manual."
            if opened
            else "Inscrições encerradas. Quem já participa pode consultar sua posição no painel."
        )
        if briefing_id:
            description += f"\nFotos e posições: <#{briefing_id}>."
        return await self.publish(
            guild,
            channel,
            f"INV_JOIN_{inv['id']}",
            discord.Embed(title="OPERAÇÃO AGENDADA", description=description, color=0x3B803C),
            view=join_view(guild.id, inv["id"], disabled=not opened),
        )

    async def reviews(self, guild, channel):
        rows = await self.database.fetchall(
            "SELECT a.*,m.mta_nick,i.title,i.status AS operation_status FROM invasion_applications a "
            "JOIN members m ON m.id=a.member_id JOIN invasions i ON i.id=a.invasion_id AND i.guild_id=a.guild_id "
            "WHERE a.guild_id=? AND (a.status='CANDIDATE' OR EXISTS "
            "(SELECT 1 FROM panels p WHERE p.guild_id=a.guild_id AND p.panel_type='INV_REVIEW_'||a.id)) "
            "ORDER BY a.id",
            (guild.id,),
        )
        for app in rows:
            try:
                assignment = await self.database.fetchone(
                    "SELECT s.code,p.name FROM invasion_assignments a LEFT JOIN invasion_squads s ON s.id=a.squad_id "
                    "LEFT JOIN invasion_positions p ON p.id=a.position_id WHERE a.guild_id=? AND a.application_id=? "
                    "AND a.status='ACTIVE'",
                    (guild.id, app["id"]),
                )
                pending = app["status"] == "CANDIDATE" and app[
                    "operation_status"
                ] in OPEN_STATES - {"ACTIVE"}
                status = (
                    "Aguardando aprovação" if pending else "Candidatura encerrada / indisponível"
                )
                if app["status"] == "CONFIRMED":
                    status = (
                        f"Aprovado · equipe {text(assignment['code'] or 'Apoio')} · {text(assignment['name'] or 'Titular')}"
                        if assignment
                        else "Aprovado · aguardando vaga"
                    )
                elif app["status"] == "REJECTED":
                    status = "Recusado"
                embed = discord.Embed(
                    title="📝 CANDIDATURA PARA INVASÃO",
                    color=0x3B803C,
                    description=f"**{text(app['mta_nick'])}**\n{text(app['title'])}\n\n{status}",
                )
                await self.publish(
                    guild,
                    channel,
                    f"INV_REVIEW_{app['id']}",
                    embed,
                    view=review_view(guild.id, app) if pending else None,
                )
            except Exception:
                LOGGER.warning(
                    "Invasion review unavailable guild=%s application=%s", guild.id, app["id"]
                )

    async def roster(self, guild, channel, inv):
        service = self.controller.services.invasions
        # One DB snapshot; no mixed assignment/capacity versions on a concurrent approval.
        async with self.database.transaction():
            inv = await service.get_invasion(guild.id, inv["id"])
            squads = await service.invasion_squads(guild.id, inv["id"])
            assignments = await service.list_assignments(guild.id, inv["id"])
            positions = await service.list_positions(guild.id, inv["id"])
        photos = await asyncio.to_thread(
            self.controller.renderer.list_template_images, guild.id, inv["template_id"]
        )
        active_keys = set()
        all_ok = True
        groups = [(s, [p for p in positions if p["squad_id"] == s["id"]]) for s in squads]
        groups.append((None, [p for p in positions if p["squad_id"] is None]))
        for squad, exclusive in groups:
            code = squad["code"] if squad else "APOIO"
            own = [a for a in assignments if a["squad_id"] == (squad["id"] if squad else None)]
            by_position = {a["position_id"]: a for a in own if a["position_id"]}
            state = {"COMPLETED": "Encerrada", "CANCELLED": "Cancelada"}.get(
                inv["status"], "Escala atual"
            )
            lines = [f"**{text(inv['title'])}** · {state}"]
            if squad:
                lines.append(
                    f"Equipe: {text(squad['name'])} · Frequência: {text(squad['frequency'])}"
                )
            for pos in exclusive:
                assigned = by_position.get(pos["id"])
                lines.append(
                    f"{text(pos['name'])}: {text(assigned['mta_nick']) if assigned else 'Vaga livre'}"
                )
            if squad:
                members = [a for a in own if a["assignment_type"] == "MEMBER"]
                leaders = sum(a["assignment_type"] == "LEADERSHIP" for a in own)
                for index in range(max(len(members), squad["capacity"] - leaders)):
                    name = (
                        text(members[index]["mta_nick"]) if index < len(members) else "Vaga livre"
                    )
                    lines.append(f"Titular {index + 1:02d}: {name}")
                reserves = [a for a in own if a["assignment_type"] == "RESERVE"]
                for index in range(max(len(reserves), squad["reserve_slots"])):
                    name = (
                        text(reserves[index]["mta_nick"]) if index < len(reserves) else "Vaga livre"
                    )
                    lines.append(f"Reserva {index + 1:02d}: {name}")
            images = [p for p in photos if p.get("squad") == (code if squad else None)]
            if not images:
                lines.append("Foto de referência ainda não cadastrada para esta equipe.")
            pages = chunks(lines)
            for index in range(max(len(pages), len(images))):
                photo = images[index] if index < len(images) else None
                embed = discord.Embed(
                    title=f"{text(code)} · POSIÇÕES" + (f" · {index + 1}" if index else ""),
                    description=pages[index]
                    if index < len(pages)
                    else f"**{text(inv['title'])}**\nFoto complementar da equipe.",
                    color=0x3B803C,
                )
                if photo:
                    embed.add_field(name="Foto real", value=text(photo["label"]), inline=False)
                    embed.set_image(url="attachment://posicoes.png")
                key = f"INV_ROSTER_{inv['id']}_{squad['id'] if squad else 0}_{index}"
                active_keys.add(key)
                all_ok = (
                    await self.publish(
                        guild, channel, key, embed, asset=photo["asset"] if photo else None
                    )
                    and all_ok
                )
        # Retire obsolete pages rather than leave a stale roster visible after capacity/photo changes.
        if all_ok:
            old = await self.database.fetchall(
                "SELECT panel_type FROM panels WHERE guild_id=? AND panel_type GLOB ?",
                (guild.id, f"INV_ROSTER_{inv['id']}_*"),
            )
            for receipt in old:
                if receipt["panel_type"] not in active_keys:
                    await self.publish(
                        guild,
                        channel,
                        receipt["panel_type"],
                        discord.Embed(
                            title="Escala atualizada",
                            description="Esta página não faz mais parte da escala. Consulte as posições atuais acima.",
                            color=0x3B803C,
                        ),
                    )
