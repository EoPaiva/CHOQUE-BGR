from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from choque.errors import ConflictError, PermissionDenied, ValidationError
from cogs import invasion_commands as adapter
from cogs import invasion_ui as ui
from tests.test_invasion_runtime import bundle
from tests.test_invasions import ACTOR_ID, GUILD_ID, MEMBER_ID, _add_member, _confirmed_application


def interaction(controller=None, user=ACTOR_ID):
    return SimpleNamespace(
        user=SimpleNamespace(id=user),
        guild_id=GUILD_ID,
        guild=None,
        client=SimpleNamespace(get_cog=lambda _: controller),
        response=SimpleNamespace(
            defer=AsyncMock(),
            send_modal=AsyncMock(),
            send_message=AsyncMock(),
            edit_message=AsyncMock(),
        ),
        followup=SimpleNamespace(send=AsyncMock()),
    )


def last_view(click):
    return click.followup.send.call_args.kwargs["view"]


async def select(view, click, index=0):
    selector = view.children[0]
    selector._values = [selector.options[index].value]
    await selector.callback(click)


@pytest.mark.asyncio
async def test_persistent_panels_separate_member_and_admin_actions():
    admin, member = adapter.InvasionPanel(), adapter.InvasionMemberPanel()
    assert admin.is_persistent() and member.is_persistent()
    assert {x.custom_id for x in admin.children} == {
        "invasion:manage:v1",
        "invasion:schedule:v3",
        "invasion:more:v3",
    }
    assert {x.custom_id for x in member.children} == {
        "invasion:participate:v2",
        "invasion:position:v3",
        "invasion:membermore:v3",
    }
    participant = ui.OperationView(GUILD_ID, 1)
    manager = ui.OperationView(GUILD_ID, 1, True)
    leader = ui.OperationView(GUILD_ID, 1, True, leader=True)
    assert len(participant.children) == 4
    assert len(manager.children) == 5
    assert {x.value for x in leader.children[0].options} == ui.AdminActions.LEADER_ACTIONS
    assert all(not isinstance(x, ui.AdminActions) for x in manager.children)
    advanced = ui.OperationView(GUILD_ID, 1, True, advanced=True)
    assert len(advanced.children[0].options) == len(ui.AdminActions.ACTIONS)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "name,permission",
    [
        ("create", "invasion.manage"),
        ("templates", "invasion.settings"),
        ("manage", "invasion.manage"),
        ("member", "invasion.manage"),
    ],
)
async def test_legacy_admin_callbacks_ack_before_live_authorization_and_reject_member(
    monkeypatch, name, permission
):
    click = interaction()

    async def reject(interaction, guild, required):
        click.response.defer.assert_awaited_once_with(ephemeral=True)
        assert required == permission
        raise PermissionDenied("Acesso negado")

    monkeypatch.setattr(adapter, "live_member", reject)
    button = next(
        x
        for x in adapter.InvasionPanel(legacy=True).children
        if x.custom_id == f"invasion:{name}:v1"
    )
    with pytest.raises(PermissionDenied):
        await button.callback(click)
    click.response.send_modal.assert_not_awaited()
    click.followup.send.assert_not_awaited()


@pytest.mark.asyncio
async def test_pagination_reaches_all_51_named_choices():
    rows = [{"name": f"Militar {i}"} for i in range(51)]
    selected = AsyncMock()
    view = ui.PagedChoice(rows, selected, label=lambda x: x["name"])
    click = interaction()
    assert len(view.children[0].options) == 25
    await view.children[2].callback(click)
    await view.children[2].callback(click)
    assert len(view.children[0].options) == 1
    assert view.children[2].disabled
    await select(view, click)
    selected.assert_awaited_once_with(click, rows[50])
    click.response.defer.assert_awaited_once()


@pytest.mark.asyncio
async def test_modal_open_revalidates_access_and_submit_does_not_trust_old_view(monkeypatch):
    authorization = AsyncMock(side_effect=PermissionDenied("Cargo removido"))
    monkeypatch.setattr(ui, "live_member", authorization)
    factory = AsyncMock()
    view = ui.FormButton(GUILD_ID, "invasion.settings", factory)
    click = interaction()
    with pytest.raises(PermissionDenied):
        await view.children[0].callback(click)
    factory.assert_not_called()
    click.response.send_modal.assert_not_awaited()


@pytest.mark.asyncio
async def test_template_simple_fields_capture_version_and_reject_stale_edit(tmp_path, monkeypatch):
    db, service, notices, inv, clock = await bundle(tmp_path)
    try:
        template = dict(
            next(r for r in await service.list_templates(GUILD_ID) if r["code"] == "JACARE")
        )
        squads = [dict(r) for r in await service.template_squads(GUILD_ID, "JACARE")]
        modal = ui.SquadModal(GUILD_ID, template, squads, squads[0])
        assert [x.label for x in modal.children] == [
            "Quantidade de vagas (titulares)",
            "Frequência do rádio",
            "Quantidade de reservas",
        ]
        modal.capacity._value, modal.frequency._value, modal.reserves._value = "11", "60", "2"
        await service.configure_squad_capacity(
            GUILD_ID, "JACARE", "P1", 12, ACTOR_ID, expected_version=template["version"]
        )
        click = interaction(SimpleNamespace(services=SimpleNamespace(invasions=service)))
        monkeypatch.setattr(ui, "live_member", AsyncMock(return_value=SimpleNamespace(id=ACTOR_ID)))
        with pytest.raises(ConflictError):
            await modal.on_submit(click)
        assert (await service.template_squads(GUILD_ID, "JACARE"))[0]["capacity"] == 12
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_result_review_uses_named_record_and_evidence_cas_with_real_domain(
    tmp_path, monkeypatch
):
    db, service, notices, inv, clock = await bundle(tmp_path)
    try:
        app = await _confirmed_application(service, inv, MEMBER_ID)
        await service.assign_candidate(
            GUILD_ID, inv, app["id"], ACTOR_ID, assignment_type="MEMBER", squad_code="P1"
        )
        closed = await service.change_state(
            GUILD_ID, inv, ACTOR_ID, status="REGISTRATION_CLOSED", expected_version=2
        )
        await service.change_state(
            GUILD_ID,
            inv,
            ACTOR_ID,
            status="ACTIVE",
            expected_version=closed["version"],
            reason="Exercício reduzido",
        )
        media = await service.record_media(GUILD_ID, inv, MEMBER_ID, "https://example.org/video")
        result = await service.record_result(
            GUILD_ID, inv, MEMBER_ID, description="Evidência conferida", quantity=2, media_id=media
        )
        controller = SimpleNamespace(
            services=SimpleNamespace(invasions=service), scope=AsyncMock(return_value=None)
        )
        click = interaction(controller)
        monkeypatch.setattr(ui, "live_member", AsyncMock(return_value=SimpleNamespace(id=ACTOR_ID)))
        await ui.admin_action(click, GUILD_ID, inv, "kills")
        assert last_view(click).children[0].options[0].label == "Militar_Test"
        await select(last_view(click), click)
        assert "https://example.org/video" in click.followup.send.call_args.args[0]
        await select(last_view(click), click)
        await last_view(click).children[0].callback(click)
        modal = click.response.send_modal.call_args.args[0]
        assert modal.reason.required
        modal.reason._value = "Vídeo verificado"
        await modal.on_submit(click)
        row = await db.fetchone("SELECT * FROM invasion_kills WHERE id=?", (result,))
        assert row["status"] == "APPROVED" and row["version"] == 2
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_assignment_named_squad_function_and_vehicle_preserves_domain_actions():
    service = SimpleNamespace(
        invasion_squads=AsyncMock(return_value=[{"name": "P1", "code": "P1"}])
    )
    controller = SimpleNamespace(
        services=SimpleNamespace(invasions=service), scope=AsyncMock(return_value=None)
    )
    click = interaction(controller)
    await ui.assign_choices(click, GUILD_ID, 1, {"id": 4, "mta_nick": "Militar", "version": 3})
    squad_view = last_view(click)
    await select(squad_view, click)
    assert {x.value for x in last_view(click).children[0].options} == {str(x) for x in range(5)}
    assert [x.label for x in last_view(click).children[0].options] == [
        "Titular",
        "Reserva",
        "Líder",
        "Vice-líder",
        "2º Vice",
    ]
    await select(squad_view, click, 1)
    assert len(last_view(click).children[0].options) == 7
    assert all(
        "HELI_" not in x.label and "ARMORED_" not in x.label
        for x in last_view(click).children[0].options
    )


@pytest.mark.asyncio
async def test_publish_both_panels_updates_distinct_persistent_records(monkeypatch):
    monkeypatch.setattr("choque.invasion_assets.prepare_default_assets", AsyncMock())
    settings = SimpleNamespace(get_panel=AsyncMock(return_value=None), upsert_panel=AsyncMock())
    bot = SimpleNamespace(
        services=SimpleNamespace(
            settings=settings,
            database=SimpleNamespace(),
            invasions=object(),
            permissions=SimpleNamespace(
                permissions_for=AsyncMock(return_value={"invasion.settings"})
            ),
        ),
        add_view=lambda _: None,
        add_dynamic_items=lambda _: None,
    )
    controller = adapter.InvasionCommands(bot)
    default = SimpleNamespace(id=1, is_default=lambda: True)
    admin_role = SimpleNamespace(
        id=2, is_default=lambda: False, permissions=SimpleNamespace(administrator=False)
    )
    guild = SimpleNamespace(
        id=GUILD_ID, default_role=default, roles=[default, admin_role], me=SimpleNamespace(id=99)
    )
    admin = SimpleNamespace(
        id=10,
        guild=guild,
        permissions_for=lambda role: SimpleNamespace(view_channel=role.id == 2),
        overwrites={},
        send=AsyncMock(return_value=SimpleNamespace(id=20)),
    )
    member = SimpleNamespace(id=11, send=AsyncMock(return_value=SimpleNamespace(id=21)))
    await controller.publish_or_refresh(guild, admin)
    await controller.publish_or_refresh(guild, member, audience="member")
    assert isinstance(admin.send.call_args.kwargs["view"], adapter.InvasionPanel)
    assert isinstance(member.send.call_args.kwargs["view"], adapter.InvasionMemberPanel)
    assert settings.upsert_panel.await_args_list[0].args == (GUILD_ID, "INVASIONS", 10, 20)
    assert settings.upsert_panel.await_args_list[1].args == (GUILD_ID, "INVASIONS_MEMBERS", 11, 21)


def test_readable_briefing_hides_internal_identifiers_and_statuses():
    assert (
        ui.plain_text("#123 Militar — RESERVE — PRESENT")
        == "Militar — Reserva — Presença confirmada"
    )


@pytest.mark.asyncio
async def test_manual_presence_and_reserve_substitution_use_names_and_snapshot_version(
    tmp_path, monkeypatch
):
    db, service, notices, inv, clock = await bundle(tmp_path)
    try:
        first = await _confirmed_application(service, inv, MEMBER_ID)
        await service.assign_candidate(
            GUILD_ID, inv, first["id"], ACTOR_ID, assignment_type="MEMBER", squad_code="P1"
        )
        await _add_member(db, MEMBER_ID + 1)
        reserve = await _confirmed_application(service, inv, MEMBER_ID + 1)
        await service.assign_candidate(
            GUILD_ID, inv, reserve["id"], ACTOR_ID, assignment_type="RESERVE", squad_code="P1"
        )
        controller = SimpleNamespace(
            services=SimpleNamespace(invasions=service), scope=AsyncMock(return_value=None)
        )
        click = interaction(controller)
        monkeypatch.setattr(ui, "live_member", AsyncMock(return_value=SimpleNamespace(id=ACTOR_ID)))
        await ui.admin_action(click, GUILD_ID, inv, "presence")
        await select(last_view(click), click)
        await last_view(click).children[0].callback(click)
        modal = click.response.send_modal.call_args.args[0]
        modal.reason._value = "Presença conferida no rádio"
        await modal.on_submit(click)
        assert (await service.list_assignments(GUILD_ID, inv))[0]["attendance"] == "PRESENT"
        await ui.admin_action(click, GUILD_ID, inv, "replace")
        await select(last_view(click), click)
        await select(last_view(click), click)
        await last_view(click).children[0].callback(click)
        modal = click.response.send_modal.call_args.args[0]
        modal.reason._value = "Promover reserva disponível"
        await modal.on_submit(click)
        rows = await service.list_assignments(GUILD_ID, inv)
        assert len(rows) == 1 and rows[0]["application_id"] == reserve["id"]
        assert rows[0]["assignment_type"] == "MEMBER"
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_photo_catalog_includes_general_references_excludes_other_squad_and_shows_image(
    tmp_path, monkeypatch
):
    from PIL import Image

    from choque.invasion_renderer import InvasionRenderer

    renderer = InvasionRenderer(tmp_path / "visuals")
    import io

    stream = io.BytesIO()
    Image.new("RGB", (10, 10), "green").save(stream, format="PNG")
    asset = renderer.ingest_image(stream.getvalue())
    renderer.register_template_images(
        GUILD_ID,
        1,
        [
            {"key": "general", "label": "Bailão", "squad": None, "asset": asset, "markers": {}},
            {"key": "p1", "label": "P1", "squad": "P1", "asset": asset, "markers": {}},
            {"key": "p2", "label": "P2", "squad": "P2", "asset": asset, "markers": {}},
        ],
    )
    controller = SimpleNamespace(
        renderer=renderer, services=SimpleNamespace(audit=SimpleNamespace(record=AsyncMock()))
    )
    monkeypatch.setattr(ui, "live_member", AsyncMock(return_value=SimpleNamespace(id=ACTOR_ID)))
    click = interaction(controller)
    view = ui.TemplateActions(GUILD_ID, {"id": 1}, [], {"code": "P1"})
    await next(x for x in view.children if x.label == "Escolher foto de referência").callback(click)
    assert [x.label for x in last_view(click).children[0].options] == ["Bailão", "P1"]
    await select(last_view(click), click)
    assert "não são vagas individuais" in click.followup.send.call_args.args[0]
    assert "file" in click.followup.send.call_args.kwargs


@pytest.mark.asyncio
async def test_live_modal_authorization_timeout_answers_instead_of_opening_modal(monkeypatch):
    async def timed_out(*args, **kwargs):
        # Close the passed coroutine as wait_for normally cancels it, avoiding test leaks.
        args[0].close()
        raise TimeoutError

    monkeypatch.setattr(ui.asyncio, "wait_for", timed_out)
    click = interaction()
    view = ui.FormButton(GUILD_ID, "invasion.settings", lambda: None)
    await view.children[0].callback(click)
    click.response.send_message.assert_awaited_once()
    click.response.send_modal.assert_not_awaited()


@pytest.mark.asyncio
async def test_add_favela_wizard_saves_only_valid_named_squads_and_is_available_for_creation(
    tmp_path, monkeypatch
):
    db, service, notices, inv, clock = await bundle(tmp_path)
    try:
        controller = SimpleNamespace(services=SimpleNamespace(invasions=service), renderer=None)
        click = interaction(controller)
        monkeypatch.setattr(ui, "live_member", AsyncMock(return_value=SimpleNamespace(id=ACTOR_ID)))
        monkeypatch.setattr("choque.invasion_assets.prepare_default_assets", AsyncMock())
        name_modal = ui.NewTemplateModal(GUILD_ID)
        name_modal.name._value = "Vila Nova"
        await name_modal.on_submit(click)
        initial = last_view(click)
        assert initial.save.disabled
        assert not any(r["name"] == "Vila Nova" for r in await service.list_templates(GUILD_ID))
        await initial.add.callback(click)
        squad_modal = click.response.send_modal.call_args.args[0]
        squad_modal.name._value = "Equipe Norte"
        squad_modal.capacity._value, squad_modal.frequency._value, squad_modal.reserves._value = (
            "10",
            "70",
            "2",
        )
        await squad_modal.on_submit(click)
        ready = last_view(click)
        assert not ready.save.disabled
        assert "Equipe Norte" in click.followup.send.call_args.args[0]
        assert "S_" not in click.followup.send.call_args.args[0]
        await ready.save.callback(click)
        template = next(
            r for r in await service.list_templates(GUILD_ID) if r["name"] == "Vila Nova"
        )
        squads = await service.template_squads(GUILD_ID, template["code"])
        assert squads[0]["name"] == "Equipe Norte" and squads[0]["capacity"] == 10
        await ui.choose_template(click, GUILD_ID, creating=True)
        index = next(
            i for i, x in enumerate(last_view(click).children[0].options) if x.label == "Vila Nova"
        )
        await select(last_view(click), click, index)
        await last_view(click).children[0].callback(click)
        creation = click.response.send_modal.call_args.args[0]
        assert (
            isinstance(creation, adapter.CreateModal) and creation.template_code == template["code"]
        )
        assert len(creation.children) == 2
        assert not any("Código" in x.label or "Versão" in x.label for x in creation.children)
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_visual_paginates_101_members_without_dropping_names_or_expanding_scope(monkeypatch):
    entries = [{"name": f"Militar {i}", "discord_id": i} for i in range(101)]
    projection = {"title": "CDD", "entries": entries}
    service = SimpleNamespace(projection=AsyncMock(return_value=projection))
    renderer = SimpleNamespace(
        render_inv=Mock(return_value=SimpleNamespace(fallback=False, path="image.png"))
    )
    controller = SimpleNamespace(services=SimpleNamespace(invasions=service), renderer=renderer)
    click = interaction()
    monkeypatch.setattr(adapter.discord, "File", lambda path: path)
    await adapter.InvasionCommands.visual(controller, click, GUILD_ID, 1, squad_id=8)
    service.projection.assert_awaited_once_with(GUILD_ID, 1, squad_id=8)
    pages = [call.args[0] for call in renderer.render_inv.call_args_list]
    assert [len(page["entries"]) for page in pages] == [100, 1]
    assert [r["name"] for page in pages for r in page["entries"]] == [r["name"] for r in entries]
    assert pages[0]["title"] == "CDD • página 1 de 2"
    assert pages[1]["title"] == "CDD • página 2 de 2"
    assert projection["title"] == "CDD"
    assert click.followup.send.await_count == 2


class Grants(set):
    def __init__(self, values=(), denied=()):
        super().__init__(values)
        self.denied = set(denied)


@pytest.mark.asyncio
@pytest.mark.parametrize("source", ["person", "role"])
@pytest.mark.parametrize("denial", ["*", "invasion.settings"])
async def test_owner_grant_cannot_bypass_explicit_deny_in_callback_or_upload(source, denial):
    permissions = SimpleNamespace(
        has=AsyncMock(return_value=True),
        resolve_member_access=AsyncMock(
            return_value=SimpleNamespace(
                denied_permissions={denial} if source == "person" else set()
            )
        ),
        permissions_for=AsyncMock(
            return_value=Grants({"*"}, {denial} if source == "role" else set())
        ),
    )
    settings = SimpleNamespace(get=AsyncMock(return_value=10))
    invasions = SimpleNamespace(list_templates=AsyncMock())
    member = SimpleNamespace(id=ACTOR_ID, roles=[SimpleNamespace(id=7)], bot=False)
    guild = SimpleNamespace(id=GUILD_ID, fetch_member=AsyncMock(return_value=member))
    bot_user = object()
    controller = SimpleNamespace(
        services=SimpleNamespace(
            permissions=permissions,
            settings=settings,
            invasions=invasions,
            modules=SimpleNamespace(require_enabled=AsyncMock()),
        ),
        bot=SimpleNamespace(user=bot_user),
    )
    click = interaction(controller)
    click.client.get_guild = lambda _: guild
    button = next(
        x
        for x in adapter.InvasionPanel(legacy=True).children
        if x.custom_id == "invasion:templates:v1"
    )
    with pytest.raises(PermissionDenied):
        await button.callback(click)
    click.response.defer.assert_awaited_once()
    permissions.has.assert_not_awaited()
    attachment = SimpleNamespace(size=10, read=AsyncMock())
    message = SimpleNamespace(
        guild=guild,
        author=member,
        attachments=[attachment],
        mentions=[bot_user],
        content="foto CDD",
        channel=SimpleNamespace(id=10),
        reply=AsyncMock(),
    )
    await adapter.InvasionCommands.on_message(controller, message)
    permissions.has.assert_not_awaited()
    invasions.list_templates.assert_not_awaited()
    attachment.read.assert_not_awaited()
    message.reply.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["manager", "setup", "ordinary"])
async def test_operational_roles_open_private_responsible_area_from_member_panel(monkeypatch, kind):
    member = SimpleNamespace(
        id=ACTOR_ID, roles=[SimpleNamespace(id=77)] if kind != "ordinary" else []
    )
    guild = SimpleNamespace(id=GUILD_ID, fetch_member=AsyncMock(return_value=member))

    async def configured(guild, key, default=None):
        return (
            [77]
            if (kind == "manager" and key == "invasion_responsible_role_ids")
            or (kind == "setup" and key == "invasion_setup_role_ids")
            else []
        )

    permissions = SimpleNamespace(
        has=AsyncMock(return_value=False),
        resolve_member_access=AsyncMock(return_value=None),
        permissions_for=AsyncMock(return_value=set()),
    )
    controller = SimpleNamespace(
        choose=AsyncMock(),
        services=SimpleNamespace(
            permissions=permissions,
            settings=SimpleNamespace(get=configured),
            modules=SimpleNamespace(require_enabled=AsyncMock()),
        ),
    )
    click = interaction(controller)
    click.client.get_guild = lambda _: guild
    pending = AsyncMock()
    monkeypatch.setattr(ui, "choose_pending", pending)
    button = next(
        x
        for x in adapter.InvasionMemberPanel(legacy=True).children
        if x.custom_id == "invasion:responsible:v2"
    )
    if kind == "ordinary":
        with pytest.raises(PermissionDenied):
            await button.callback(click)
        controller.choose.assert_not_awaited()
        pending.assert_not_awaited()
    else:
        await button.callback(click)
        if kind == "manager":
            controller.choose.assert_awaited_once_with(click, GUILD_ID, admin=True)
            assert isinstance(last_view(click), ui.ResponsibleArea)
            assert {x.label for x in last_view(click).children} == {
                "Agendar operação",
                "Pendências de setagem",
                "Templates / fotos",
            }
        else:
            pending.assert_awaited_once_with(click, GUILD_ID)
    click.response.defer.assert_awaited_once_with(ephemeral=True)


@pytest.mark.asyncio
async def test_leader_replacement_dropdown_only_exposes_own_squad_reserve_or_leadership():
    assignments = [
        {
            "id": 1,
            "application_id": 1,
            "squad_id": 8,
            "mta_nick": "Titular próprio",
            "squad_name": "Equipe Norte",
            "position_name": "Militar",
            "assignment_type": "MEMBER",
        },
        {
            "id": 2,
            "application_id": 2,
            "squad_id": 8,
            "mta_nick": "Reserva própria",
            "squad_name": "Equipe Norte",
            "position_name": None,
            "assignment_type": "RESERVE",
        },
        {
            "id": 3,
            "application_id": 3,
            "squad_id": 9,
            "mta_nick": "Reserva de outro esquadrão",
            "squad_name": "Equipe Sul",
            "position_name": None,
            "assignment_type": "RESERVE",
        },
    ]
    apps = [
        {"id": x["application_id"], "status": "CONFIRMED", "mta_nick": x["mta_nick"]}
        for x in assignments
    ] + [{"id": 4, "status": "CONFIRMED", "mta_nick": "Candidato ainda não escalado"}]
    service = SimpleNamespace(
        get_invasion=AsyncMock(return_value={"version": 1}),
        list_assignments=AsyncMock(return_value=assignments),
        list_applications=AsyncMock(return_value=apps),
    )
    controller = SimpleNamespace(
        scope=AsyncMock(return_value=8), services=SimpleNamespace(invasions=service)
    )
    click = interaction(controller)
    await ui.admin_action(click, GUILD_ID, 1, "replace")
    assert all("outro" not in x.label for x in last_view(click).children[0].options)
    await select(last_view(click), click)
    assert [x.label for x in last_view(click).children[0].options] == ["Reserva própria"]


@pytest.mark.asyncio
async def test_admin_publication_rejects_public_channel_before_assets_or_send(monkeypatch):
    assets = AsyncMock()
    monkeypatch.setattr("choque.invasion_assets.prepare_default_assets", assets)
    settings = SimpleNamespace(get_panel=AsyncMock(), upsert_panel=AsyncMock())
    controller = adapter.InvasionCommands(
        SimpleNamespace(
            services=SimpleNamespace(settings=settings, database=SimpleNamespace()),
            add_view=lambda _: None,
            add_dynamic_items=lambda _: None,
        )
    )
    guild = SimpleNamespace(id=GUILD_ID, default_role=SimpleNamespace(id=1))
    channel = SimpleNamespace(
        guild=guild, permissions_for=lambda _: SimpleNamespace(view_channel=True), send=AsyncMock()
    )
    with pytest.raises(ValidationError, match="canal privado"):
        await controller.publish_or_refresh(guild, channel)
    assets.assert_not_awaited()
    channel.send.assert_not_awaited()
    settings.upsert_panel.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("unsafe", ["role_grant_missing", "role_deny", "individual_deny"])
async def test_admin_channel_guard_rejects_effective_unauthorized_access(unsafe):
    default = SimpleNamespace(id=1, is_default=lambda: True)
    role = SimpleNamespace(
        id=2,
        is_default=lambda: False,
        permissions=SimpleNamespace(administrator=False),
    )
    member = SimpleNamespace(id=5, roles=[role])
    guild = SimpleNamespace(
        id=GUILD_ID,
        default_role=default,
        roles=[default, role],
        me=SimpleNamespace(id=99),
        fetch_member=AsyncMock(return_value=member),
    )
    target = Mock(id=5)
    permissions = SimpleNamespace(
        permissions_for=AsyncMock(
            return_value=Grants(
                {"invasion.settings"} if unsafe != "role_grant_missing" else set(),
                {"*"} if unsafe == "role_deny" else set(),
            )
        ),
        resolve_member_access=AsyncMock(return_value=SimpleNamespace(denied_permissions={"*"})),
        has=AsyncMock(return_value=True),
    )
    controller = SimpleNamespace(
        services=SimpleNamespace(
            permissions=permissions, modules=SimpleNamespace(require_enabled=AsyncMock())
        )
    )
    channel = SimpleNamespace(
        guild=guild,
        permissions_for=lambda r: SimpleNamespace(view_channel=r.id == 2),
        overwrites={target: SimpleNamespace(view_channel=True)}
        if unsafe == "individual_deny"
        else {},
    )
    with pytest.raises(ValidationError):
        await adapter.require_private_admin_channel(controller, guild, channel)


@pytest.mark.asyncio
async def test_admin_channel_guard_accepts_inherent_discord_administrator_visibility():
    default = SimpleNamespace(id=1, is_default=lambda: True)
    role = SimpleNamespace(
        id=2, is_default=lambda: False, permissions=SimpleNamespace(administrator=True)
    )
    guild = SimpleNamespace(
        id=GUILD_ID, default_role=default, roles=[default, role], me=SimpleNamespace(id=99)
    )
    permissions = SimpleNamespace(permissions_for=AsyncMock(return_value=Grants({"*"}, {"*"})))
    controller = SimpleNamespace(services=SimpleNamespace(permissions=permissions))
    channel = SimpleNamespace(
        guild=guild,
        permissions_for=lambda r: SimpleNamespace(view_channel=r.id == 2),
        overwrites={},
    )
    await adapter.require_private_admin_channel(controller, guild, channel)
    permissions.permissions_for.assert_not_awaited()
