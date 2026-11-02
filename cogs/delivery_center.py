"""Discord interface for read-only delivery evidence."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import discord

from choque.delivery_center import DeliveryCenter
from choque.embeds import branded_embed
from choque.errors import PermissionDenied, ValidationError
from choque.org_tag_config import APPROVER_ROLE_ID
from choque.time_utils import utc_now_ms
from cogs.config_ui import respond_error


def safe_label(value: object) -> str:
    return str(value or "Sem descrição")[:100]


def format_date(value: object) -> str:
    if isinstance(value, int) and value > 100_000_000_000:
        return f"<t:{value // 1000}:F>"
    return "data legada ou indisponível"


async def authorize(interaction: discord.Interaction, owner_id: int, guild_id: int) -> set[str]:
    if not interaction.guild or interaction.guild.id != guild_id or interaction.user.id != owner_id:
        raise PermissionDenied("Este painel pertence a outro usuário ou servidor.")
    if not isinstance(interaction.user, discord.Member):
        raise PermissionDenied("Este painel exige um membro do servidor.")
    permissions = interaction.client.services.permissions
    for permission in ("admin.inbox.view", "status.view.details"):
        if not await permissions.has(interaction.user, permission):
            raise PermissionDenied("Você não possui permissão para consultar esta central.")
    sources = set()
    if await permissions.has(interaction.user, "activity.view.all"):
        sources.add("medalhas")
    if await permissions.has(interaction.user, "personnel.manage"):
        sources.add("carreira")
    if any(
        role.id == APPROVER_ROLE_ID for role in interaction.user.roles
    ) and await permissions.has(interaction.user, "tag.queue.view"):
        sources.add("orgs")
    return sources


def service(interaction: discord.Interaction) -> DeliveryCenter:
    services = interaction.client.services
    return DeliveryCenter(services.database, services.settings, utc_now_ms)


class DeliveryView(discord.ui.View):
    def __init__(self, owner_id: int, guild_id: int):
        super().__init__(timeout=600)
        self.owner_id = owner_id
        self.guild_id = guild_id
        self.member_id: int | None = None
        self.source = "medalhas"
        self.page = 0
        self.rows: list[dict] = []
        self.selected: dict | None = None
        self.selected_key: tuple[int, int, str, int] | None = None
        self.screen = "home"
        self.sources: set[str] = set()
        self.rebuild()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        try:
            await interaction.response.defer(ephemeral=True)
            self.sources = await authorize(interaction, self.owner_id, self.guild_id)
            if self.screen in {"list", "detail"} and self.source not in self.sources:
                self.rows, self.selected, self.selected_key = [], None, None
                custom_id = (getattr(interaction, "data", None) or {}).get("custom_id", "")
                if custom_id == "delivery:source:v1" and self.sources:
                    return True
                if custom_id == "delivery:list:v1" and self.sources:
                    self.source = next(
                        source
                        for source in ("medalhas", "carreira", "orgs")
                        if source in self.sources
                    )
                    self.page = 0
                    return True
                if custom_id == "delivery:home:v1":
                    return True
                self.screen = "home"
                await self.show(interaction)
                return False
            return True
        except Exception as exc:
            await respond_error(interaction, exc)
            return False

    async def on_error(
        self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item
    ) -> None:
        await respond_error(interaction, error)

    def rebuild(self) -> None:
        self.clear_items()
        if self.screen == "home":
            self.add_item(Action("Saúde das filas", "health", discord.ButtonStyle.primary))
            if self.sources:
                self.add_item(MemberSelect())
        elif self.screen == "health":
            self.add_item(Action("Atualizar", "health", discord.ButtonStyle.primary))
            self.add_item(Action("Voltar", "home"))
        elif self.screen == "list":
            self.add_item(SourceSelect(self.sources))
            if self.rows:
                self.add_item(
                    ReceiptSelect(self.rows, self.guild_id, self.member_id, self.source, self.page)
                )
            self.add_item(Action("Anterior", "prev", disabled=self.page == 0))
            self.add_item(Action("Próxima", "next"))
            self.add_item(Action("Atualizar", "list", discord.ButtonStyle.primary))
            self.add_item(Action("Voltar", "home"))
        else:
            self.add_item(
                Action(
                    "Conferir no Discord",
                    "verify",
                    discord.ButtonStyle.primary,
                    key=self.selected_key,
                )
            )
            self.add_item(Action("Voltar", "list"))

    async def show(self, interaction: discord.Interaction) -> None:
        title = "CHOQUE • Central de entregas"
        if self.screen == "home":
            description = (
                "**Saúde das filas** mostra o andamento das entregas.\n**Selecionar membro** permite consultar comprovantes e conferi-los no Discord."
                if self.sources
                else "**Saúde das filas** mostra o andamento das entregas. Você não possui acesso às origens de comprovantes."
            )
        elif self.screen == "health":
            data = await service(interaction).health(self.guild_id, self.sources)
            lines = []
            for name, counts in data.items():
                summary = (
                    ", ".join(f"{k}: {v}" for k, v in sorted(counts.items()))
                    if counts
                    else (
                        "sem registros" if counts is not None else "dados indisponíveis ou legados"
                    )
                )
                lines.append(f"**{name}** — {summary}")
            description = (
                "\n".join(lines)
                + "\n\nAuditoria pendente não significa mensagem falhada. Totais representam registros, não verificações no Discord."
            )
        elif self.screen == "list":
            try:
                self.rows, more = await service(interaction).receipts(
                    self.guild_id, self.member_id, self.source, self.page
                )
            except Exception as exc:
                import sqlite3

                if isinstance(exc, sqlite3.OperationalError):
                    self.rows, more = [], False
                    description = "Dados indisponíveis ou anteriores à migração."
                else:
                    raise
            else:
                description = (
                    f"Membro <@{self.member_id}> • {self.source.title()} • página {self.page + 1}\nSelecione um registro para consultar os detalhes."
                    if self.rows
                    else "Nenhum registro nesta página."
                )
            self.rebuild()
            for child in self.children:
                if isinstance(child, Action) and child.action == "next":
                    child.disabled = not more
        else:
            row = self.selected or {}
            states = {
                "PENDING": "Pendente",
                "PROCESSING": "Em processamento",
                "FAILED": "Falhou",
                "DELIVERED": "Entregue",
                "COMPLETED": "Concluído",
                "SENT": "Enviado",
                "APPLIED": "Cargo aplicado; finalização pendente",
                "REJECTED": "Rejeitado",
                "SEND_FAILED": "Envio falhou",
                "SEND_UNCERTAIN": "Envio incerto",
                "PREPARING": "Preparando",
                "APPLYING": "Aplicando",
            }
            status = states.get(str(row.get("status")), "Situação não reconhecida")
            fields = [f"**Situação:** {status}"]
            if view_source := self.source:
                if view_source == "medalhas":
                    fields.append(f"**Marco:** {row.get('milestone_hours', '—')} horas")
                    fields.append(
                        f"**Cargo previsto:** <@&{row['role_id']}>"
                        if row.get("role_id")
                        else "**Cargo previsto:** não informado"
                    )
                    fields.append(
                        f"**Concessão registrada:** {format_date(row.get('role_granted_at'))}"
                        if row.get("role_granted_at")
                        else "**Concessão registrada:** ainda não registrada"
                    )
                    fields.append(
                        f"**Aviso registrado:** {format_date(row.get('announced_at'))}"
                        if row.get("announced_at")
                        else "**Aviso:** ainda não registrado"
                    )
                elif view_source == "orgs":
                    fields.append(
                        f"**Cargo solicitado:** <@&{row['role_id']}>"
                        if row.get("role_id")
                        else "**Cargo solicitado:** não informado"
                    )
                    fields.append(
                        "**Pedido:** mensagem registrada"
                        if row.get("message_id")
                        else "**Pedido:** mensagem não registrada"
                    )
                else:
                    types = {
                        "PROMOTION": "Promoção",
                        "DEMOTION": "Rebaixamento",
                        "MERIT": "Mérito",
                        "OFFICER_SUBMITTED": "Solicitação de oficial",
                        "OFFICER_DECISION": "Decisão de oficial",
                        "DISMISSAL": "Desligamento",
                        "BLACKLIST": "Lista restritiva",
                    }
                    fields.append(
                        f"**Registro:** {types.get(str(row.get('notification_type')), 'Movimentação de carreira')}"
                    )
                    fields.append(
                        f"**Aviso registrado:** {format_date(row.get('delivered_at'))}"
                        if row.get("delivered_at")
                        else "**Aviso:** ainda não registrado"
                    )
            when = row.get("updated_at")
            fields.append(
                f"**Atualizado:** <t:{when // 1000}:F>"
                if isinstance(when, int) and when > 100_000_000_000
                else "**Atualizado:** data legada ou indisponível"
            )
            fields.append(
                f"**Tentativas:** {row['attempts']}" if row.get("attempts") is not None else ""
            )
            description = (
                "\n".join(fields)
                + "\n\nComprovante registrado; use **Conferir no Discord** para consultar o estado atual."
            )
        self.rebuild() if self.screen != "list" else None
        embed = branded_embed(
            interaction.client.config.branding, title=title, description=description[:3900]
        )
        await interaction.edit_original_response(embed=embed, view=self)


class MemberSelect(discord.ui.UserSelect):
    def __init__(self):
        super().__init__(
            placeholder="Selecionar membro",
            min_values=1,
            max_values=1,
            custom_id="delivery:member:v1",
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        view: DeliveryView = self.view
        member = self.values[0]
        if not isinstance(member, discord.Member) or member.guild.id != view.guild_id:
            raise ValidationError("Selecione um membro deste servidor.")
        if not view.sources:
            raise PermissionDenied("Você não possui acesso às origens de comprovantes.")
        view.selected, view.selected_key, view.rows = None, None, []
        view.member_id, view.page, view.screen = member.id, 0, "list"
        view.source = next(
            source for source in ("medalhas", "carreira", "orgs") if source in view.sources
        )
        await view.show(interaction)


class SourceSelect(discord.ui.Select):
    def __init__(self, sources: set[str]):
        options = [
            discord.SelectOption(label=label, value=source)
            for source, label in (
                ("medalhas", "Medalhas"),
                ("carreira", "Carreira"),
                ("orgs", "Organizações"),
            )
            if source in sources
        ]
        super().__init__(
            placeholder="Filtrar por origem", options=options, custom_id="delivery:source:v1"
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        view: DeliveryView = self.view
        if self.values[0] not in view.sources:
            raise PermissionDenied("Origem não autorizada.")
        view.selected, view.selected_key, view.rows = None, None, []
        view.source, view.page = self.values[0], 0
        await view.show(interaction)


class ReceiptSelect(discord.ui.Select):
    def __init__(self, rows: list[dict], guild_id: int, member_id: int, source: str, page: int):
        self.scope = (guild_id, member_id, source, page)
        self.ids = {int(row["id"]) for row in rows}
        super().__init__(
            placeholder="Abrir comprovante",
            custom_id="delivery:receipt:v1",
            options=[
                discord.SelectOption(
                    label=safe_label(
                        f"Registro {index + 1} • "
                        + {
                            "PENDING": "Pendente",
                            "PROCESSING": "Processando",
                            "FAILED": "Falhou",
                            "DELIVERED": "Entregue",
                            "COMPLETED": "Concluído",
                            "REJECTED": "Rejeitado",
                            "APPLIED": "Aplicado",
                        }.get(str(row["status"]), "Consulte detalhes")
                    ),
                    value=str(row["id"]),
                )
                for index, row in enumerate(rows)
            ],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        view: DeliveryView = self.view
        if (
            self.scope != (view.guild_id, view.member_id, view.source, view.page)
            or view.source not in view.sources
        ):
            raise ValidationError("Esta lista mudou. Atualize e selecione novamente.")
        try:
            receipt_id = int(self.values[0])
        except (ValueError, IndexError):
            raise ValidationError("Seleção inválida.") from None
        if receipt_id not in self.ids:
            raise ValidationError("Seleção inválida.")
        guild_id, member_id, source, page = self.scope
        row = await service(interaction).receipt(guild_id, member_id, source, receipt_id)
        if (
            self.scope != (view.guild_id, view.member_id, view.source, view.page)
            or source not in view.sources
        ):
            raise ValidationError("Esta lista mudou. Atualize e selecione novamente.")
        if row is None:
            raise ValidationError("Comprovante indisponível. Atualize a lista.")
        view.selected = row
        view.selected_key = (guild_id, member_id, source, receipt_id)
        view.screen = "detail"
        await view.show(interaction)


class Action(discord.ui.Button):
    def __init__(
        self,
        label: str,
        action: str,
        style: discord.ButtonStyle = discord.ButtonStyle.secondary,
        disabled: bool = False,
        key: tuple | None = None,
    ):
        super().__init__(
            label=label, style=style, custom_id=f"delivery:{action}:v1", disabled=disabled
        )
        self.action = action
        self.key = key

    async def callback(self, interaction: discord.Interaction) -> None:
        view: DeliveryView = self.view
        if self.action == "verify":
            if self.key is None or self.key != view.selected_key:
                raise ValidationError("Este comprovante mudou. Atualize a lista.")
            await verify(interaction, view, self.key)
            return
        if self.action == "prev":
            view.page = max(0, view.page - 1)
            view.screen = "list"
        elif self.action == "next":
            view.page += 1
            view.screen = "list"
        else:
            view.screen = self.action
        await view.show(interaction)


async def verify(
    interaction: discord.Interaction, view: DeliveryView, key: tuple[int, int, str, int]
) -> None:
    guild_id, member_id, source, receipt_id = key
    if (
        key != view.selected_key
        or (guild_id, member_id, source) != (view.guild_id, view.member_id, view.source)
        or source not in view.sources
    ):
        raise ValidationError("Este comprovante mudou. Atualize a lista.")
    row = await service(interaction).receipt(guild_id, member_id, source, receipt_id)
    if row is None:
        raise ValidationError("Comprovante indisponível. Atualize a lista.")
    if (
        key != view.selected_key
        or (guild_id, member_id, source) != (view.guild_id, view.member_id, view.source)
        or source not in view.sources
    ):
        raise ValidationError("Este comprovante mudou. Atualize a lista.")
    view.selected = row
    results = []
    guild = interaction.guild
    now = datetime.now(UTC).strftime("%d/%m/%Y %H:%M UTC")
    try:
        if source == "carreira":
            results.append("Carreira histórica: o cargo atual não é exigido como prova.")
        else:
            role_id = row.get("role_id")
            if source == "orgs" and row.get("status") == "REJECTED":
                results.append("Solicitação rejeitada: cargo não é esperado.")
            elif role_id:
                target_guild = guild
                if source == "orgs" and row.get("target_guild_id") != guild.id:
                    target_guild = interaction.client.get_guild(int(row["target_guild_id"]))
                if target_guild is None:
                    results.append(
                        "Cargo: servidor de destino indisponível; consulta inconclusiva."
                    )
                else:
                    roles = await asyncio.wait_for(target_guild.fetch_roles(), timeout=8)
                    member = await asyncio.wait_for(target_guild.fetch_member(member_id), timeout=8)
                    if not any(role.id == role_id for role in roles):
                        results.append("Cargo não existe no servidor de destino.")
                    else:
                        results.append(
                            "Cargo presente."
                            if any(role.id == role_id for role in member.roles)
                            else "Cargo ausente."
                        )
            channel_id = row.get("announcement_channel_id") or row.get("channel_id")
            message_id = row.get("announcement_message_id") or row.get("message_id")
            if channel_id and message_id:
                try:
                    channel = await asyncio.wait_for(guild.fetch_channel(channel_id), timeout=8)
                except discord.NotFound:
                    results.append("Canal ausente; mensagem inconclusiva.")
                else:
                    try:
                        message = await asyncio.wait_for(
                            channel.fetch_message(message_id), timeout=8
                        )
                        results.append(
                            "Mensagem presente."
                            if not (source == "orgs" and row.get("status") == "COMPLETED")
                            else "Mensagem ainda presente; era esperada sua remoção."
                        )
                        results.append(
                            f"Reações atualmente visíveis: {sum(reaction.count for reaction in message.reactions)}."
                        )
                    except discord.NotFound:
                        results.append(
                            "Mensagem removida conforme esperado."
                            if source == "orgs" and row.get("status") == "COMPLETED"
                            else "Mensagem ausente."
                        )
            else:
                results.append("Mensagem: sem identificador registrado; inconclusivo.")
    except discord.NotFound:
        results.append("Membro ausente no servidor.")
    except (TimeoutError, discord.Forbidden, discord.HTTPException):
        results.append("Consulta ao Discord inconclusiva: acesso negado, falha ou tempo esgotado.")
    await interaction.followup.send(f"Conferência em {now}\n" + "\n".join(results), ephemeral=True)


async def open_delivery_center(interaction: discord.Interaction) -> None:
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        if interaction.guild is None:
            raise ValidationError("Este painel só pode ser usado no servidor.")
        view = DeliveryView(interaction.user.id, interaction.guild.id)
        view.sources = await authorize(interaction, view.owner_id, view.guild_id)
        await view.show(interaction)
    except Exception as exc:
        await respond_error(interaction, exc)
