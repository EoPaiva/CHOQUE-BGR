"""Persistent controls for the CHOQUE Security panel and incident cards.

The controller owns authorization, incident state, audit records and Discord
moderation. Every controller response must be ephemeral. In particular, it must
check ``security.manage`` again when a confirmed action is submitted and must
check Discord permissions and role hierarchy before a manual ban.
"""

from __future__ import annotations

from typing import Protocol

import discord


class ShieldController(Protocol):
    async def handle_action(
        self,
        interaction: discord.Interaction,
        action: str,
        incident_id: int | None = None,
    ) -> None:
        """Authorize, execute and respond ephemerally to a panel action."""


class ShieldPanelView(discord.ui.View):
    """Register once on startup with ``bot.add_view(ShieldPanelView(controller))``."""

    def __init__(self, controller: ShieldController) -> None:
        super().__init__(timeout=None)
        self.controller = controller

    @discord.ui.button(
        label="⚠️ Protocolo Antirraid",
        style=discord.ButtonStyle.danger,
        custom_id="shield:v1:panel:raid_toggle",
    )
    async def raid_toggle(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self.controller.handle_action(interaction, "raid_toggle")

    @discord.ui.button(
        label="🔒 Quarentenas",
        style=discord.ButtonStyle.primary,
        custom_id="shield:v1:panel:quarantines",
    )
    async def quarantines(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self.controller.handle_action(interaction, "quarantines")

    @discord.ui.button(
        label="📑 Histórico",
        style=discord.ButtonStyle.secondary,
        custom_id="shield:v1:panel:history",
    )
    async def history(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self.controller.handle_action(interaction, "history")

    @discord.ui.button(
        label="⚙️ Configurações",
        style=discord.ButtonStyle.secondary,
        custom_id="shield:v1:panel:settings",
    )
    async def settings(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self.controller.handle_action(interaction, "settings")


class ShieldIncidentView(discord.ui.View):
    """Register per card on startup with its ``message_id`` and incident ID.

    The latter is retained across the ephemeral confirmation interaction, which
    no longer carries the original incident card's message ID.
    """

    def __init__(self, controller: ShieldController, incident_id: int) -> None:
        super().__init__(timeout=None)
        if incident_id <= 0:
            raise ValueError("incident_id must be positive")
        self.controller = controller
        self.incident_id = incident_id

    @discord.ui.button(
        label="Evidências",
        style=discord.ButtonStyle.primary,
        custom_id="shield:v1:incident:evidence",
    )
    async def evidence(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self.controller.handle_action(interaction, "evidence", self.incident_id)

    async def _ask_confirmation(self, interaction: discord.Interaction, action: str) -> None:
        descriptions = {
            "release": "Liberar a conta da quarentena?",
            "false_positive": "Marcar o incidente como falso positivo e liberar a conta?",
            "ban": "Banir manualmente esta conta? Confira as evidências e a hierarquia antes de confirmar.",
        }
        await interaction.response.send_message(
            descriptions[action],
            view=ShieldConfirmationView(
                self.controller, action, self.incident_id, interaction.user.id
            ),
            ephemeral=True,
        )

    @discord.ui.button(
        label="Liberar",
        style=discord.ButtonStyle.success,
        custom_id="shield:v1:incident:release",
    )
    async def release(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self._ask_confirmation(interaction, "release")

    @discord.ui.button(
        label="Falso positivo",
        style=discord.ButtonStyle.secondary,
        custom_id="shield:v1:incident:false_positive",
    )
    async def false_positive(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self._ask_confirmation(interaction, "false_positive")

    @discord.ui.button(
        label="Banir manualmente",
        style=discord.ButtonStyle.danger,
        custom_id="shield:v1:incident:ban",
    )
    async def ban(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        await self._ask_confirmation(interaction, "ban")


class ShieldConfirmationView(discord.ui.View):
    """Short-lived, actor-bound confirmation; the incident card stays persistent."""

    def __init__(
        self,
        controller: ShieldController,
        action: str,
        incident_id: int,
        owner_id: int,
    ) -> None:
        if action not in {"release", "false_positive", "ban"}:
            raise ValueError("unsupported confirmation action")
        super().__init__(timeout=120)
        self.controller = controller
        self.action = action
        self.incident_id = incident_id
        self.owner_id = owner_id
        self._submitted = False

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Esta confirmação pertence a outro responsável.", ephemeral=True
            )
            return False
        return True

    @discord.ui.button(label="Confirmar", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        if self._submitted:
            await interaction.response.send_message(
                "Esta confirmação já foi enviada.", ephemeral=True
            )
            return
        self._submitted = True
        try:
            await self.controller.handle_action(interaction, self.action, self.incident_id)
        except Exception:
            self._submitted = False
            raise

    @discord.ui.button(label="Cancelar", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:
        if self._submitted:
            await interaction.response.send_message(
                "Esta confirmação já foi enviada.", ephemeral=True
            )
            return
        await interaction.response.edit_message(
            content="Ação cancelada. Nenhuma alteração foi feita.", view=None
        )
        self.stop()
