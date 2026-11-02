"""Quick scheduling/join UX with real SQLite and offline Discord SDK payloads."""

from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import discord
import pytest

from choque.errors import PermissionDenied, ValidationError
from cogs import invasion_commands as adapter
from cogs import invasion_publication as publication
from cogs import invasion_ui as ui
from tests import test_invasion_publication as transport
from tests.test_invasion_publication import OfflineChannel, catalog
from tests.test_invasion_ux import interaction
from tests.test_invasions import ACTOR_ID, GUILD_ID, MEMBER_ID, SCHEDULED_AT

publication_system = transport.system


@pytest.fixture
async def system(publication_system):
    return publication_system


async def members_channel(controller, guild):
    channel = OfflineChannel(guild, 202)
    previous = guild.get_channel
    guild.get_channel = (
        lambda channel_id: channel if channel_id == channel.id else previous(channel_id)
    )
    await controller.services.settings.set(
        GUILD_ID, "invasion_member_channel_id", channel.id, ACTOR_ID
    )
    return channel


def click_for(controller, guild, user=MEMBER_ID):
    click = interaction(controller, user=user)
    click.guild = guild
    return click


async def test_schedule_button_opens_one_form_with_named_favelas(monkeypatch):
    templates = [
        {"name": "CDD", "code": "CDD", "status": "ACTIVE"},
        {"name": "Jacaré", "code": "JACARE", "status": "ACTIVE"},
        {"name": "Antiga", "code": "OLD", "status": "ARCHIVED"},
    ]
    controller = SimpleNamespace(
        services=SimpleNamespace(
            invasions=SimpleNamespace(list_templates=AsyncMock(return_value=templates))
        )
    )
    click = interaction(controller)
    monkeypatch.setattr(adapter, "live_member", AsyncMock())
    button = next(x for x in adapter.InvasionPanel().children if x.label == "Agendar operação")
    await button.callback(click)
    click.response.defer.assert_not_awaited()
    modal = click.response.send_modal.call_args.args[0]
    assert isinstance(modal, adapter.ScheduleModal)
    serialized = modal.to_dict()
    assert [x["label"] for x in serialized["components"]] == [
        "Favela",
        "Dia",
        "Horário",
        "Nome da operação (opcional)",
    ]
    select = serialized["components"][0]["component"]
    assert select["type"] == 3
    assert [x["label"] for x in select["options"]] == ["CDD", "Jacaré"]
    assert serialized["components"][-1]["component"]["required"] is False


async def test_schedule_form_sdk_submission_creates_open_operation_and_publishes_all_photos(
    system, monkeypatch
):
    controller, guild, admin, briefing, old_id = system
    await catalog(controller, old_id)
    member = await members_channel(controller, guild)
    monkeypatch.setattr(
        adapter, "live_member", AsyncMock(return_value=SimpleNamespace(id=ACTOR_ID))
    )
    monkeypatch.setattr(publication, "require_private_admin_channel", AsyncMock())
    monkeypatch.setattr("choque.invasion_assets.prepare_default_assets", AsyncMock())
    controller.refresh_publications = AsyncMock(side_effect=controller.publications.reconcile)
    templates = await controller.services.invasions.list_templates(GUILD_ID)
    modal = adapter.ScheduleModal(GUILD_ID, templates)
    local = datetime.fromtimestamp(SCHEDULED_AT / 1000, ZoneInfo("America/Sao_Paulo"))
    values = ["JACARE", local.strftime("%d/%m/%Y"), local.strftime("%H:%M"), "Operação fácil"]
    submitted = modal.to_dict()["components"]
    for entry, value in zip(submitted, values, strict=True):
        component = entry["component"]
        component.update({"values": [value]} if component["type"] == 3 else {"value": value})
    click = click_for(controller, guild, ACTOR_ID)
    modal._refresh(click, submitted, {})
    await modal.on_submit(click)
    click.response.defer.assert_awaited_once_with(ephemeral=True)
    inv = next(
        r
        for r in await controller.services.invasions.list_invasions(GUILD_ID)
        if r["title"] == "Operação fácil"
    )
    assert inv["id"] != old_id and inv["status"] == "REGISTRATION_OPEN"
    assert inv["scheduled_at"] == int(local.replace(second=0, microsecond=0).timestamp() * 1000)
    assert inv["title"] == "Operação fácil"
    receipts = await controller.services.database.fetchall(
        "SELECT * FROM panels WHERE panel_type GLOB ?", (f"INV_ROSTER_{inv['id']}_*",)
    )
    assert len(receipts) == 5
    assert len(briefing.files) == 6
    assert member.sends == 2 and admin.sends == 0
    card = next(m for m in member.messages.values() if "Operação fácil" in m.embeds[0].description)
    assert card.data["components"][0]["components"][0]["label"] == "Participar"
    assert "sem formulário ou aprovação manual" in card.embeds[0].description
    assert str(publication.BRIEFING_CHANNEL_ID) in card.embeds[0].description


@pytest.mark.parametrize("date", ["31/02/2026 20:30", "10/10/2026 25:00"])
async def test_invalid_schedule_does_not_create_operation(system, date):
    controller, guild, _, _, _ = system
    before = len(await controller.services.invasions.list_invasions(GUILD_ID))
    with pytest.raises(ValidationError, match="dia e horário"):
        await adapter.schedule_and_publish(
            click_for(controller, guild), GUILD_ID, "JACARE", date, "", ACTOR_ID
        )
    assert len(await controller.services.invasions.list_invasions(GUILD_ID)) == before


async def test_schedule_permission_is_rechecked_on_submit(monkeypatch):
    controller = SimpleNamespace(
        services=SimpleNamespace(invasions=SimpleNamespace(schedule_operation=AsyncMock()))
    )
    click = interaction(controller)
    modal = adapter.ScheduleModal(GUILD_ID, [{"name": "Jacaré", "code": "JACARE"}])
    monkeypatch.setattr(adapter, "live_member", AsyncMock(side_effect=PermissionDenied("revoked")))
    with pytest.raises(PermissionDenied, match="revoked"):
        await modal.on_submit(click)
    controller.services.invasions.schedule_operation.assert_not_awaited()
    click.response.defer.assert_awaited_once_with(ephemeral=True)


async def test_persistent_participate_button_joins_once_and_updates_roster(system, monkeypatch):
    controller, guild, admin, briefing, inv_id = system
    await catalog(controller, inv_id)
    member = await members_channel(controller, guild)
    monkeypatch.setattr(
        adapter, "live_member", AsyncMock(return_value=SimpleNamespace(id=MEMBER_ID))
    )
    monkeypatch.setattr(publication, "require_private_admin_channel", AsyncMock())
    controller.refresh_publications = AsyncMock(side_effect=controller.publications.reconcile)
    await controller.publications.reconcile(guild)
    original = publication.JoinButton(GUILD_ID, inv_id)
    restored = await publication.JoinButton.from_custom_id(
        None, original.item, original.template.fullmatch(original.custom_id)
    )
    assert restored.custom_id == original.custom_id
    assert publication.join_view(GUILD_ID, inv_id).is_persistent()
    click = click_for(controller, guild)
    await restored.callback(click)
    assert "Participação confirmada" in click.followup.send.call_args.args[0]
    assert "Frequência: 60" in click.followup.send.call_args.args[0]
    assert click.followup.send.call_args.kwargs["ephemeral"] is True
    assert admin.sends == 0
    second = click_for(controller, guild)
    await restored.callback(second)
    assert "já participa" in second.followup.send.call_args.args[0]
    assert len(await controller.services.invasions.list_assignments(GUILD_ID, inv_id)) == 1
    assert member.sends == 1
    p1 = next(m for m in briefing.messages.values() if m.embeds[0].title == "P1 · POSIÇÕES")
    assert "Militar" in p1.embeds[0].description
    card = next(iter(member.messages.values()))
    assert "Vagas livres: 40 de 41" in card.embeds[0].description
    await controller.services.invasions.change_state(
        GUILD_ID, inv_id, ACTOR_ID, status="REGISTRATION_CLOSED", expected_version=2
    )
    await controller.publications.reconcile(guild)
    assert card.data["components"][0]["components"][0]["disabled"] is True
    assert "Inscrições encerradas" in card.embeds[0].description


async def test_full_operation_reports_no_assignment_and_permission_deny_blocks_domain(monkeypatch):
    service = SimpleNamespace(join_operation=AsyncMock(return_value={"placement": "FULL"}))
    controller = SimpleNamespace(
        services=SimpleNamespace(invasions=service), refresh_publications=AsyncMock()
    )
    click = interaction(controller, MEMBER_ID)
    monkeypatch.setattr(
        adapter, "live_member", AsyncMock(return_value=SimpleNamespace(id=MEMBER_ID))
    )
    await adapter.join_and_publish(click, GUILD_ID, 1)
    assert "lotada" in click.followup.send.call_args.args[0]
    controller.refresh_publications.assert_not_awaited()
    service.join_operation.reset_mock()
    monkeypatch.setattr(adapter, "live_member", AsyncMock(side_effect=PermissionDenied("denied")))
    with pytest.raises(PermissionDenied):
        await adapter.join_and_publish(click, GUILD_ID, 1)
    service.join_operation.assert_not_awaited()


async def test_main_participate_skips_chooser_when_only_one_operation(monkeypatch):
    controller = SimpleNamespace(
        services=SimpleNamespace(
            invasions=SimpleNamespace(
                list_invasions=AsyncMock(
                    return_value=[{"id": 7, "title": "Jacaré", "status": "REGISTRATION_OPEN"}]
                )
            )
        )
    )
    click = interaction(controller, MEMBER_ID)
    controller.choose = lambda *args, **kwargs: adapter.InvasionCommands.choose(
        controller, *args, **kwargs
    )
    joined = AsyncMock()
    monkeypatch.setattr(adapter, "join_and_publish", joined)
    monkeypatch.setattr(adapter, "live_member", AsyncMock())
    button = next(x for x in adapter.InvasionMemberPanel().children if x.label == "Participar")
    await button.callback(click)
    joined.assert_awaited_once_with(click, GUILD_ID, 7)
    click.followup.send.assert_not_awaited()


async def test_primary_management_hides_technical_menu_but_keeps_all_functions():
    controller = SimpleNamespace(scope=AsyncMock(return_value=None))
    click = interaction(controller)
    main = ui.OperationView(GUILD_ID, 1, True)
    assert all(isinstance(x, discord.ui.Button) for x in main.children)
    more = next(x for x in main.children if x.label == "Mais opções")
    await more.callback(click)
    advanced = click.followup.send.call_args.kwargs["view"]
    assert {x.value for x in advanced.children[0].options} == {
        x[0] for x in ui.AdminActions.ACTIONS
    }


async def test_main_buttons_close_reopen_and_start_without_extra_configuration(system):
    controller, guild, _, _, _ = system
    service = controller.services.invasions
    operation = await service.schedule_operation(
        GUILD_ID, "JACARE", SCHEDULED_AT, "America/Sao_Paulo", ACTOR_ID
    )
    inv_id = operation["id"]
    await service.join_operation(GUILD_ID, inv_id, MEMBER_ID)
    controller.scope = AsyncMock(return_value=None)
    controller.refresh_publications = AsyncMock()
    view = ui.OperationView(GUILD_ID, inv_id, True)
    toggle = next(x for x in view.children if x.label == "Abrir / fechar inscrições")
    await toggle.callback(click_for(controller, guild, ACTOR_ID))
    assert (await service.get_invasion(GUILD_ID, inv_id))["status"] == "REGISTRATION_CLOSED"
    await toggle.callback(click_for(controller, guild, ACTOR_ID))
    assert (await service.get_invasion(GUILD_ID, inv_id))["status"] == "REGISTRATION_OPEN"
    click = click_for(controller, guild, ACTOR_ID)
    await next(x for x in view.children if x.label == "Iniciar").callback(click)
    assert (await service.get_invasion(GUILD_ID, inv_id))["status"] == "ACTIVE"
    assert "Operação iniciada" in click.followup.send.call_args.args[0]
    assert len(await service.list_assignments(GUILD_ID, inv_id)) == 1
    assert not await controller.services.database.fetchall(
        "SELECT * FROM invasion_checklist WHERE invasion_id=?", (inv_id,)
    )


async def test_revoked_manager_cannot_close_or_start_from_old_private_view(system):
    controller, guild, _, _, inv_id = system
    controller.scope = AsyncMock(side_effect=PermissionDenied("revoked"))
    view = ui.OperationView(GUILD_ID, inv_id, True)
    for label in ("Abrir / fechar inscrições", "Iniciar", "Mais opções"):
        click = click_for(controller, guild, ACTOR_ID)
        with pytest.raises(PermissionDenied, match="revoked"):
            await next(x for x in view.children if x.label == label).callback(click)
        click.response.defer.assert_awaited_once_with(ephemeral=True)
    assert (await controller.services.invasions.get_invasion(GUILD_ID, inv_id))[
        "status"
    ] == "REGISTRATION_OPEN"
