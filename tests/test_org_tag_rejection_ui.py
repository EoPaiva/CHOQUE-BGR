from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from choque.config import Branding
from choque.errors import ConflictError, PermissionDenied, ValidationError
from choque.org_tag_config import APPROVER_ROLE_ID, REQUEST_CHANNEL_ID
from cogs import org_tag_commands as ui

from .test_org_tag_rejection import org_request as org_request_fixture

org_request = org_request_fixture


@pytest.fixture
async def org_ui(org_request):
    service, row, bundle = org_request
    actor = SimpleNamespace(id=900, bot=False, roles=[SimpleNamespace(id=APPROVER_ROLE_ID)])
    guild = SimpleNamespace(id=222)
    actor.guild = guild
    guild.fetch_member = AsyncMock(return_value=actor)
    bot = SimpleNamespace(
        guild_id=row["source_guild_id"],
        user=SimpleNamespace(id=777),
        check_mode=True,
        services=SimpleNamespace(
            org_tags=service, database=bundle["database"], settings=bundle["settings"]
        ),
        config=SimpleNamespace(branding=Branding()),
        get_guild=lambda guild_id: guild if guild_id == 222 else None,
        add_view=lambda view: None,
        add_dynamic_items=lambda *items: None,
        remove_dynamic_items=lambda *items: None,
    )
    controller = ui.OrgTagCommands(bot)
    bot.get_cog = lambda name: controller if name == "OrgTagCommands" else None
    for key, value in {
        "org_tag_enabled": True,
        "org_tag_request_guild_id": 222,
        "org_tag_role_guild_id": 333,
        "org_tag_panel_channel_id": 444,
    }.items():
        await bundle["settings"].set(row["source_guild_id"], key, value, 900)

    class Message:
        id = 888
        author = bot.user
        edits = []
        fail = False

        async def edit(self, **kwargs):
            if self.fail:
                raise OSError("offline transport")
            self.edits.append(kwargs)
            view = kwargs.get("view")
            self.components = (
                []
                if view is None
                else [
                    SimpleNamespace(
                        children=[SimpleNamespace(custom_id=c.custom_id) for c in view.children]
                    )
                ]
            )

    message = Message()
    message.edits = []
    message.guild = guild
    channel = SimpleNamespace(id=REQUEST_CHANNEL_ID, guild=guild)
    message.channel = channel
    message.components = [
        SimpleNamespace(
            children=[
                SimpleNamespace(custom_id=c.custom_id)
                for c in controller.request_view(row).children
            ]
        )
    ]
    channel.fetch_message = AsyncMock(return_value=message)
    controller.channel = AsyncMock(return_value=channel)
    interaction = SimpleNamespace(
        client=bot,
        guild=guild,
        channel_id=REQUEST_CHANNEL_ID,
        user=actor,
        message=message,
        response=SimpleNamespace(defer=AsyncMock(), send_modal=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )
    yield controller, row, interaction, actor, message
    controller.cog_unload()


@pytest.mark.asyncio
async def test_org_tag_card_rejection_is_persistent_and_distinct_from_mta_tags(org_ui):
    controller, row, interaction, actor, message = org_ui
    view = controller.request_view(row)
    assert view.is_persistent()
    assert [child.item.label for child in view.children] == ["TAG Aplicada", "Recusar solicitação"]
    button = next(child for child in view.children if child.item.label == "Recusar solicitação")
    await button.callback(interaction)
    modal = interaction.response.send_modal.call_args.args[0]
    modal.reason._value = "Dados precisam de correção"
    await modal.on_submit(interaction)
    current = await controller.service.get(row["id"])
    assert current["status"] == "REJECTED" and current["rejected_by"] == actor.id
    assert current["rejected_message_updated_at"] is not None
    assert message.edits[-1]["view"] is None
    assert "Recusada" in str(message.edits[-1]["embed"].to_dict())
    assert "Dados precisam de correção" not in str(message.edits[-1]["embed"].to_dict())


@pytest.mark.asyncio
async def test_org_refusal_rechecks_approver_role_when_modal_is_submitted(org_ui):
    controller, row, interaction, actor, message = org_ui
    button = ui.OrgTagRejectButton(row["id"])
    await button.callback(interaction)
    modal = interaction.response.send_modal.call_args.args[0]
    modal.reason._value = "Dados incorretos"
    actor.roles = []
    with pytest.raises(PermissionDenied):
        await modal.on_submit(interaction)
    assert (await controller.service.get(row["id"]))["status"] == "PENDING"
    assert message.edits == []


@pytest.mark.asyncio
@pytest.mark.parametrize("forged", ["guild", "message", "author"])
async def test_org_refusal_rejects_wrong_server_or_forged_request_message(org_ui, forged):
    controller, row, interaction, actor, message = org_ui
    if forged == "guild":
        interaction.guild = SimpleNamespace(id=999)
    elif forged == "message":
        message.id = 999
    else:
        message.author = SimpleNamespace(id=999)
    with pytest.raises((PermissionDenied, ValidationError)):
        await controller.reject(
            interaction, row["id"], reason="Motivo válido", expected_version=row["version"]
        )
    assert (await controller.service.get(row["id"]))["status"] == "PENDING"


@pytest.mark.asyncio
async def test_org_refusal_cannot_commit_outdated_modal(org_ui):
    controller, row, interaction, actor, message = org_ui
    await ui.OrgTagRejectButton(row["id"]).callback(interaction)
    modal = interaction.response.send_modal.call_args.args[0]
    modal.reason._value = "Motivo válido"
    claimed = await controller.service.claim(row["id"], 901)
    await controller.service.release_claim(row["id"], claimed["claim_token"])
    with pytest.raises(ConflictError):
        await modal.on_submit(interaction)
    assert message.edits == []


@pytest.mark.asyncio
async def test_org_rejected_card_recovers_failed_edit_without_resending_or_granting(org_ui):
    controller, row, interaction, actor, message = org_ui
    message.fail = True
    await controller.reject(
        interaction, row["id"], reason="Motivo válido", expected_version=row["version"]
    )
    current = await controller.service.get(row["id"])
    assert current["status"] == "REJECTED" and current["rejected_message_updated_at"] is None
    message.fail = False
    await controller.reconcile_once()
    assert (await controller.service.get(row["id"]))["rejected_message_updated_at"] is not None
    assert len(message.edits) == 1 and message.edits[0]["view"] is None


@pytest.mark.asyncio
async def test_org_refusal_reports_committed_decision_when_post_commit_lookup_fails(org_ui):
    controller, row, interaction, actor, message = org_ui
    channel = message.channel
    controller.channel.side_effect = [channel, OSError("offline lookup")]
    result = await controller.reject(
        interaction, row["id"], reason="Motivo válido", expected_version=row["version"]
    )
    assert "recusada" in result and "pendente" in result
    assert (await controller.service.get(row["id"]))["status"] == "REJECTED"
    controller.channel.side_effect = None
    await controller.reconcile_once()
    assert (await controller.service.get(row["id"]))["rejected_message_updated_at"] is not None


@pytest.mark.asyncio
async def test_org_failed_legacy_card_batch_does_not_starve_later_requests(org_ui):
    controller, row, interaction, actor, message = org_ui
    service = controller.service
    for i in range(1, 12):
        await service.database.execute(
            "INSERT INTO registration_gate_records(guild_id,discord_id,status,access_tier,mta_nick,bgr_id,source,created_at,updated_at) "
            "VALUES (?,?,'REGISTERED','MEMBER','Test',?,'ADMIN_APPROVAL',1,1)",
            (row["source_guild_id"], 2000 + i, str(2000 + i)),
        )
        new = await service.create(
            row["source_guild_id"],
            2000 + i,
            "user",
            str(2000 + i),
            request_guild_id=222,
            target_guild_id=333,
            channel_id=REQUEST_CHANNEL_ID,
            approver_role_id=APPROVER_ROLE_ID,
            role_id=row["role_id"],
        )
        await service.mark_sent(new["id"], 888 + i)
    await service.database.execute("UPDATE org_tag_requests SET controls_version=1")
    controller.channel.side_effect = OSError("old cards temporarily inaccessible")
    await controller.reconcile_once()
    # Failed first ten cards retain their rows and retry later; later cards still
    # reach the renderer while their retry deadline has not arrived.
    pending = await service.pending_control_updates()
    assert [r["id"] for r in pending] == [11, 12]
    service.clock = lambda: 1700000300000
    pending = await service.pending_control_updates()
    assert [r["id"] for r in pending][:2] == [11, 12]


@pytest.mark.asyncio
async def test_org_old_pending_card_receives_refusal_button_on_reconciliation(org_ui):
    controller, row, interaction, actor, message = org_ui
    await controller.service.database.execute(
        "UPDATE org_tag_requests SET controls_version=1 WHERE id=?", (row["id"],)
    )
    message.components[0].children = message.components[0].children[:1]
    await controller.reconcile_once()
    assert "Recusar solicitação" in [
        child.item.label for child in message.edits[0]["view"].children
    ]
    assert (await controller.service.get(row["id"]))["controls_version"] == 2
