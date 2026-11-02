from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import discord
import pytest

from choque.errors import PermissionDenied, ValidationError
from cogs.pending_shift_review import (
    ReviewConfirmView,
    ReviewReasonModal,
    open_pending_shift_review,
)

from .conftest import CALL_A, DISCORD_ID, GUILD_ID


@pytest.fixture
async def review_ui(service_bundle):
    bundle = service_bundle
    session = await bundle["shifts"].start_shift(
        GUILD_ID, DISCORD_ID, CALL_A, has_authorized_role=True
    )
    bundle["clock"].advance(30000)
    await bundle["shifts"].recover_shift(GUILD_ID, DISCORD_ID, None, bundle["clock"].value - 3000)
    actor = Mock(spec=discord.Member)
    actor.id = 900
    guild = SimpleNamespace(
        id=GUILD_ID,
        fetch_member=AsyncMock(
            return_value=SimpleNamespace(voice=SimpleNamespace(channel=SimpleNamespace(id=CALL_A)))
        ),
    )
    actor.guild = guild
    services = SimpleNamespace(**bundle)
    services.permissions = SimpleNamespace(has=AsyncMock(return_value=True))
    bot = SimpleNamespace(
        services=services,
        config=SimpleNamespace(
            branding=__import__("choque.config", fromlist=["Branding"]).Branding()
        ),
    )
    interaction = SimpleNamespace(
        user=actor,
        guild=guild,
        client=bot,
        response=SimpleNamespace(defer=AsyncMock(), send_modal=AsyncMock()),
        edit_original_response=AsyncMock(),
        followup=SimpleNamespace(send=AsyncMock()),
        data={},
    )
    return bundle, interaction, session.shift_id


async def test_open_review_selected_session_without_command_or_mutation(review_ui):
    bundle, interaction, shift_id = review_ui
    await open_pending_shift_review(interaction, shift_id)
    kwargs = interaction.edit_original_response.call_args.kwargs
    assert {"Confirmar encerramento", "Continuar em call", "Voltar à central"} == {
        b.label for b in kwargs["view"].children
    }
    assert (await bundle["database"].fetchone("SELECT status FROM shifts WHERE id=?", (shift_id,)))[
        "status"
    ] == "REVIEW_REQUIRED"
    assert len(kwargs["embed"]) < 6000


async def test_modal_only_previews_then_confirmation_uses_canonical_review(review_ui):
    bundle, interaction, shift_id = review_ui
    modal = ReviewReasonModal(interaction.user.id, GUILD_ID, shift_id, "CONFIRMAR")
    modal.reason._value = "Conferência do encerramento pelo operador"
    await modal.on_submit(interaction)
    assert (await bundle["database"].fetchone("SELECT status FROM shifts WHERE id=?", (shift_id,)))[
        "status"
    ] == "REVIEW_REQUIRED"
    view = interaction.followup.send.call_args.kwargs["view"]
    await next(b for b in view.children if b.label == "Confirmar revisão").callback(interaction)
    row = await bundle["database"].fetchone(
        "SELECT status,end_reason FROM shifts WHERE id=?", (shift_id,)
    )
    assert row["status"] == "CLOSED" and row["end_reason"] == "RECOVERY_CONFIRMED"


async def test_continue_uses_current_authorized_voice_and_canonical_rule(review_ui):
    bundle, interaction, shift_id = review_ui
    view = ReviewConfirmView(
        interaction.user.id, GUILD_ID, shift_id, "CONTINUAR", "Retomar serviço em call autorizada"
    )
    await next(b for b in view.children if b.label == "Confirmar revisão").callback(interaction)
    assert (await bundle["database"].fetchone("SELECT status FROM shifts WHERE id=?", (shift_id,)))[
        "status"
    ] == "ACTIVE"
    interaction.guild.fetch_member.assert_awaited_once_with(DISCORD_ID)


async def test_foreign_owner_and_guild_and_revoked_permission_cannot_confirm(review_ui):
    bundle, interaction, shift_id = review_ui
    for owner, guild in [(901, GUILD_ID), (900, 999)]:
        view = ReviewConfirmView(owner, guild, shift_id, "CONFIRMAR", "Verificação legítima")
        with pytest.raises(PermissionDenied):
            await next(b for b in view.children if b.label == "Confirmar revisão").callback(
                interaction
            )
    interaction.client.services.permissions.has.return_value = False
    view = ReviewConfirmView(900, GUILD_ID, shift_id, "CONFIRMAR", "Verificação legítima")
    with pytest.raises(PermissionDenied):
        await next(b for b in view.children if b.label == "Confirmar revisão").callback(interaction)
    assert (await bundle["database"].fetchone("SELECT status FROM shifts WHERE id=?", (shift_id,)))[
        "status"
    ] == "REVIEW_REQUIRED"


async def test_stale_confirmation_cannot_review_a_session_twice(review_ui):
    bundle, interaction, shift_id = review_ui
    await bundle["shifts"].review_shift(
        GUILD_ID, shift_id, "CONFIRMAR", 900, "Primeira revisão válida"
    )
    view = ReviewConfirmView(900, GUILD_ID, shift_id, "CONFIRMAR", "Segunda tentativa")
    with pytest.raises(ValidationError):
        await next(b for b in view.children if b.label == "Confirmar revisão").callback(interaction)
