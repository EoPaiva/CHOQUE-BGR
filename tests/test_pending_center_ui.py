from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from choque.errors import PermissionDenied
from cogs import pending_center
from cogs.pending_center import SOURCES, OriginalButton, PendingView


@pytest.mark.asyncio
async def test_view_component_limits_and_missing_route_disabled():
    view = PendingView(10, 20)
    view.permitted = set(SOURCES)
    view.rebuild()
    assert len(view.children) <= 25
    assert len(view.children[0].options) <= 25
    assert OriginalButton("ADMIN_REQUEST", None).disabled


@pytest.mark.asyncio
async def test_authorize_checks_owner_guild_and_revoked_permissions(monkeypatch):
    class Member:
        id = 10

    monkeypatch.setattr(pending_center.discord, "Member", Member)
    member = Member()
    permissions = SimpleNamespace(has=AsyncMock(return_value=True))
    interaction = SimpleNamespace(
        guild=SimpleNamespace(id=20),
        user=member,
        client=SimpleNamespace(services=SimpleNamespace(permissions=permissions)),
    )
    assert len(await pending_center.allowed(interaction, 10, 20)) == 13
    with pytest.raises(PermissionDenied):
        await pending_center.allowed(interaction, 11, 20)
    with pytest.raises(PermissionDenied):
        await pending_center.allowed(interaction, 10, 21)
    permissions.has = AsyncMock(side_effect=lambda member, perm: perm != "integrity.view")
    with pytest.raises(PermissionDenied):
        await pending_center.allowed(interaction, 10, 20, "INTEGRITY")
    permissions.has = AsyncMock(return_value=False)
    with pytest.raises(PermissionDenied):
        await pending_center.allowed(interaction, 10, 20)


@pytest.mark.asyncio
async def test_modal_confirmation_has_no_write_until_confirm(service_bundle, monkeypatch):
    db, audit, clock = (service_bundle[k] for k in ("database", "audit", "clock"))
    item_id = await db.execute(
        "INSERT INTO integrity_findings(guild_id,finding_type,fix_class,evidence_json,fingerprint,status,detected_at) VALUES (123,'X','REQUIRES_REVIEW','{}','modal','OPEN',1)"
    )

    class Member:
        def __init__(self, id, guild):
            self.id, self.guild, self.mention = id, guild, f"<@{id}>"

    monkeypatch.setattr(pending_center.discord, "Member", Member)
    guild = SimpleNamespace(id=123)
    actor = Member(456, guild)
    guild.get_member = lambda member_id: actor if member_id == 456 else None
    p = SimpleNamespace(has=AsyncMock(return_value=True))
    client = SimpleNamespace(services=SimpleNamespace(database=db, audit=audit, permissions=p))
    interaction = SimpleNamespace(
        guild=guild,
        user=actor,
        client=client,
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
        edit_original_response=AsyncMock(),
    )
    v = PendingView(456, 123)
    v.selected = await pending_center.PendingCenter(db, audit, clock).get_item(
        123, "INTEGRITY", item_id
    )
    modal = pending_center.EditModal(v, "adjust", 456)
    modal.hours._value = "24"
    modal.note._value = "Aguardando análise"
    await modal.on_submit(interaction)
    assert (
        await db.fetchone(
            "SELECT version FROM pending_center_followup WHERE source_id=?", (item_id,)
        )
        is None
    )
    confirmation = interaction.followup.send.await_args.kwargs["view"]
    await confirmation.children[0].callback(interaction)
    row = await db.fetchone(
        "SELECT owner_id, note, version FROM pending_center_followup WHERE source_id=?", (item_id,)
    )
    assert dict(row) == {"owner_id": 456, "note": "Aguardando análise", "version": 1}
    assert await db.fetchone(
        "SELECT id FROM audit_logs WHERE action='PENDING_FOLLOWUP_UPDATED' AND target_id=?",
        (item_id,),
    )


@pytest.mark.asyncio
async def test_confirmation_revoked_assignee_and_stale_are_rejected(service_bundle, monkeypatch):
    db, audit, clock = (service_bundle[k] for k in ("database", "audit", "clock"))
    item_id = await db.execute(
        "INSERT INTO integrity_findings(guild_id,finding_type,fix_class,evidence_json,fingerprint,status,detected_at) VALUES (123,'X','REQUIRES_REVIEW','{}','revoke','OPEN',1)"
    )

    class Member:
        def __init__(self, id, guild):
            self.id, self.guild = id, guild

    monkeypatch.setattr(pending_center.discord, "Member", Member)
    guild = SimpleNamespace(id=123)
    actor, target = Member(456, guild), Member(789, guild)
    guild.get_member = lambda member_id: {456: actor, 789: target}.get(member_id)
    permissions = SimpleNamespace(
        has=AsyncMock(side_effect=lambda m, p: not (m.id == 789 and p == "admin.inbox.view"))
    )
    client = SimpleNamespace(
        services=SimpleNamespace(database=db, audit=audit, permissions=permissions)
    )
    interaction = SimpleNamespace(
        guild=guild,
        user=actor,
        client=client,
        response=SimpleNamespace(defer=AsyncMock()),
        edit_original_response=AsyncMock(),
    )
    errors = AsyncMock()
    monkeypatch.setattr(pending_center, "respond_error", errors)
    v = PendingView(456, 123)
    item = await pending_center.PendingCenter(db, audit, clock).get_item(123, "INTEGRITY", item_id)
    confirm = pending_center.ConfirmView(v, item, 789, None, None, privileged=True)
    await confirm.children[0].callback(interaction)
    assert errors.await_count == 1
    assert (
        await db.fetchone(
            "SELECT version FROM pending_center_followup WHERE source_id=?", (item_id,)
        )
        is None
    )
    permissions.has = AsyncMock(return_value=True)
    center = pending_center.PendingCenter(db, audit, clock)
    await center.update(
        123, "INTEGRITY", item_id, 0, 456, owner_id=456, deadline_at=None, note=None
    )
    await confirm.children[0].callback(interaction)
    assert errors.await_count == 2
    assert (
        await db.fetchone(
            "SELECT version FROM pending_center_followup WHERE source_id=?", (item_id,)
        )
    )["version"] == 1


@pytest.mark.asyncio
async def test_gate_opens_selected_record_even_outside_queue(monkeypatch):
    from types import SimpleNamespace

    from cogs import personnel_commands

    monkeypatch.setattr(personnel_commands, "require_registration_permission", AsyncMock())
    bot = SimpleNamespace(
        get_cog=lambda name: object(),
        services=SimpleNamespace(
            registration_gate=SimpleNamespace(
                get=AsyncMock(
                    return_value={
                        "id": 101,
                        "guild_id": 123,
                        "status": "PENDING",
                        "mta_nick": "N",
                        "version": 7,
                    }
                )
            )
        ),
    )
    interaction = SimpleNamespace(
        client=bot,
        guild=SimpleNamespace(id=123),
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )
    view = PendingView(456, 123, bot)
    view.selected = {"type": "REGISTRATION_GATE", "id": 101}
    view.rebuild()
    button = next(x for x in view.children if isinstance(x, pending_center.OriginalButton))
    await button.callback(interaction)
    bot.services.registration_gate.get.assert_awaited_once_with(101)
    gate_view = interaction.followup.send.await_args.kwargs["view"]
    assert gate_view.registration_id == 101 and gate_view.expected_version == 7


@pytest.mark.asyncio
async def test_filters_use_components_and_edit_has_no_typed_ids():
    from cogs.pending_center import EditModal, OwnerFilterSelect, OwnerUserSelect, date_label

    view = PendingView(456, 123)
    assert any(isinstance(x, OwnerFilterSelect) for x in view.children)
    assert any(isinstance(x, OwnerUserSelect) for x in view.children)
    view.selected = {
        "type": "INTEGRITY",
        "id": 1,
        "owner_id": 456,
        "note": None,
        "deadline_at": None,
        "version": 0,
    }
    modal = EditModal(view, "adjust", 456)
    assert len(modal.children) == 2
    assert all("ID" not in component.label for component in modal.children)
    assert date_label(None) == "Horário não registrado"
    assert date_label("legado") == "Horário não registrado"


@pytest.mark.asyncio
async def test_forbidden_sources_and_forged_selected_item():
    from choque.errors import ValidationError

    view = PendingView(456, 123)
    view.rows = [{"type": "INTEGRITY", "id": 1, "display_name": None}]
    select = pending_center.ItemSelect(view.rows)
    view.add_item(select)
    select._values = ["INTEGRITY:999"]
    with pytest.raises(ValidationError):
        await select.callback(SimpleNamespace())


@pytest.mark.asyncio
async def test_detail_embed_bounds_and_legacy_date(monkeypatch):
    from choque.config import Branding

    monkeypatch.setattr(pending_center, "allowed", AsyncMock(return_value={"INTEGRITY"}))
    row = {
        "type": "INTEGRITY",
        "id": 1,
        "owner_id": None,
        "note": "x" * 5000,
        "deadline_at": None,
        "deadline_reference": False,
        "created": None,
        "status": "OPEN",
        "display_name": "n" * 1000,
        "wait_reason": "r" * 5000,
        "version": 0,
    }
    monkeypatch.setattr(
        pending_center, "service", lambda _: SimpleNamespace(get_item=AsyncMock(return_value=row))
    )
    interaction = SimpleNamespace(
        client=SimpleNamespace(config=SimpleNamespace(branding=Branding())),
        edit_original_response=AsyncMock(),
    )
    view = PendingView(1, 2)
    view.selected = row
    await view.show(interaction)
    embed = interaction.edit_original_response.await_args.kwargs["embed"]
    assert len(embed) < 6000
    assert "Horário não registrado" in embed.description
    assert len(view.children) <= 25


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "source, table, decision_source",
    [
        ("ADMIN_REQUEST", "administrative_requests", "ADMIN"),
        ("ABSENCE", "absence_requests", "ABSENCE"),
    ],
)
async def test_request_route_opens_exact_item(
    service_bundle, monkeypatch, source, table, decision_source
):
    from cogs import request_commands

    db = service_bundle["database"]
    member = await db.fetchone("SELECT id FROM members WHERE guild_id=123 AND discord_id=456")
    if source == "ABSENCE":
        item_id = await db.execute(
            "INSERT INTO absence_requests(guild_id,member_id,discord_id,starts_at,ends_at,reason,status,submitted_at) VALUES (123,?,456,1,2,'teste','PENDING',1)",
            (member["id"],),
        )
    else:
        item_id = await db.execute(
            "INSERT INTO administrative_requests(guild_id,member_id,discord_id,request_type,payload_json,status,submitted_at) VALUES (123,?,456,'DATA_CHANGE','{}','PENDING',1)",
            (member["id"],),
        )
    monkeypatch.setattr(request_commands, "require_request_admin", AsyncMock())
    bot = SimpleNamespace(get_cog=lambda name: object(), services=SimpleNamespace(database=db))
    interaction = SimpleNamespace(
        client=bot,
        guild=SimpleNamespace(id=123),
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )
    view = PendingView(456, 123, bot)
    view.selected = {"type": source, "id": item_id}
    view.rebuild()
    button = next(c for c in view.children if isinstance(c, pending_center.OriginalButton))
    await button.callback(interaction)
    native = interaction.followup.send.await_args.kwargs["view"]
    assert native.request_id == item_id and native.source == decision_source


@pytest.mark.asyncio
async def test_service_ticket_route_opens_selected_native_view(service_bundle, monkeypatch):
    from cogs import ticket_commands

    db, audit = service_bundle["database"], service_bundle["audit"]
    item_id = await db.execute(
        "INSERT INTO service_tickets(guild_id,discord_id,ticket_type,status,payload_json,submitted_at,updated_at) VALUES (123,456,'OTHER','PENDING','{}',1,1)"
    )
    monkeypatch.setattr(ticket_commands, "require_reviewer", AsyncMock())
    monkeypatch.setattr(ticket_commands, "ticket_detail_embed", lambda bot, ticket: "embed")
    bot = SimpleNamespace(
        get_cog=lambda name: object(),
        services=SimpleNamespace(database=db, audit=audit, tickets=service_bundle["tickets"]),
    )
    interaction = SimpleNamespace(
        client=bot,
        guild=SimpleNamespace(id=123),
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )
    view = PendingView(456, 123, bot)
    view.selected = {"type": "SERVICE_TICKET", "id": item_id}
    view.rebuild()
    button = next(c for c in view.children if isinstance(c, pending_center.OriginalButton))
    await button.callback(interaction)
    native = interaction.followup.send.await_args.kwargs["view"]
    assert (
        native.ticket_id == item_id and native.ticket_type == "OTHER" and native.module == "TICKETS"
    )


@pytest.mark.asyncio
async def test_recruitment_route_opens_exact_native_card(service_bundle):
    from choque.config import Branding

    db, audit = service_bundle["database"], service_bundle["audit"]
    await db.connection.execute("PRAGMA foreign_keys=OFF")
    try:
        item_id = await db.execute("""INSERT INTO recruitment_applications(guild_id,public_id,campaign_id,form_version_id,discord_id,bgr_id,candidate_nick,age,status,idempotency_key,started_at,submitted_at,created_at,updated_at)
        VALUES (123,'rec-route',1,1,999,'22','Nick',20,'SUBMITTED','rec-route',1,1,1,1)""")
        settings = SimpleNamespace(get=AsyncMock(return_value="https://example.test"))
        bot = SimpleNamespace(
            get_cog=lambda name: object(),
            config=SimpleNamespace(branding=Branding()),
            services=SimpleNamespace(database=db, audit=audit, settings=settings),
        )
        interaction = SimpleNamespace(
            client=bot,
            guild=SimpleNamespace(id=123),
            response=SimpleNamespace(defer=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
        )
        view = PendingView(456, 123, bot)
        view.selected = {"type": "RECRUITMENT_APPLICATION", "id": item_id}
        view.rebuild()
        button = next(c for c in view.children if isinstance(c, pending_center.OriginalButton))
        await button.callback(interaction)
        native = interaction.followup.send.await_args.kwargs["view"]
        assert any(str(item_id) in (getattr(c, "custom_id", None) or "") for c in native.children)
        assert interaction.followup.send.await_args.kwargs["embed"].fields[1].value == "Nick"
    finally:
        await db.connection.execute("PRAGMA foreign_keys=ON")


@pytest.mark.asyncio
async def test_shift_opens_exact_selected_review_without_prior_ack(monkeypatch):
    from cogs import pending_shift_review

    opener = AsyncMock()
    monkeypatch.setattr(pending_shift_review, "open_pending_shift_review", opener)
    bot = SimpleNamespace(get_cog=lambda name: object())
    interaction = SimpleNamespace(response=SimpleNamespace(defer=AsyncMock()))
    view = PendingView(456, 123, bot)
    view.selected = {"type": "SHIFT_REVIEW", "id": 99}
    view.rebuild()
    button = next(c for c in view.children if isinstance(c, pending_center.OriginalButton))
    assert not button.disabled
    await button.callback(interaction)
    opener.assert_awaited_once_with(interaction, 99)
    interaction.response.defer.assert_not_awaited()


@pytest.mark.asyncio
async def test_confirm_after_source_resolves_does_not_write(service_bundle, monkeypatch):
    db, audit, clock = (service_bundle[k] for k in ("database", "audit", "clock"))
    item_id = await db.execute(
        "INSERT INTO integrity_findings(guild_id,finding_type,fix_class,evidence_json,fingerprint,status,detected_at) VALUES (123,'X','REQUIRES_REVIEW','{}','resolved-ui','OPEN',1)"
    )

    class Member:
        def __init__(self, id, guild):
            self.id, self.guild = id, guild

    monkeypatch.setattr(pending_center.discord, "Member", Member)
    guild = SimpleNamespace(id=123)
    actor = Member(456, guild)
    guild.get_member = lambda _: actor
    bot = SimpleNamespace(
        services=SimpleNamespace(
            database=db, audit=audit, permissions=SimpleNamespace(has=AsyncMock(return_value=True))
        )
    )
    interaction = SimpleNamespace(
        guild=guild,
        user=actor,
        client=bot,
        response=SimpleNamespace(defer=AsyncMock()),
        edit_original_response=AsyncMock(),
    )
    errors = AsyncMock()
    monkeypatch.setattr(pending_center, "respond_error", errors)
    panel = PendingView(456, 123)
    snapshot = await pending_center.PendingCenter(db, audit, clock).get_item(
        123, "INTEGRITY", item_id
    )
    confirm = pending_center.ConfirmView(panel, snapshot, 456, None, "novo")
    await db.execute("UPDATE integrity_findings SET status='RESOLVED' WHERE id=?", (item_id,))
    await confirm.children[0].callback(interaction)
    assert errors.await_count == 1
    assert (
        await db.fetchone(
            "SELECT version FROM pending_center_followup WHERE source_id=?", (item_id,)
        )
        is None
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("source", ["COURSE_APPLICATION", "ACTIVITY_SWAP"])
async def test_native_route_opens_item_120_outside_first_25(service_bundle, monkeypatch, source):
    from cogs import operations_commands, training_commands

    db = service_bundle["database"]
    member = await db.fetchone("SELECT id FROM members WHERE guild_id=123 AND discord_id=456")
    member_id = int(member["id"])
    async with db.transaction() as conn:
        if source == "COURSE_APPLICATION":
            for i in range(120):
                cur = await conn.execute(
                    """INSERT INTO course_catalog(guild_id,internal_code,name,description,course_role_id,course_role_name,passing_score,source_channel_id,source_message_id,source_content_sha256,created_at,updated_at)
                    VALUES (123,?,?,'d',?,'role',70,1,?,'hash',1,1)""",
                    (f"course-{i}", f"Curso {i}", 1000 + i, 1000 + i),
                )
                await conn.execute(
                    "INSERT INTO course_applications(guild_id,course_id,member_id,discord_id,status,eligibility_json,submitted_at) VALUES (123,?, ?,456,'PENDING','{}',?)",
                    (cur.lastrowid, member_id, i + 1),
                )
            rows = await db.fetchall(
                "SELECT id FROM course_applications WHERE guild_id=123 ORDER BY id"
            )
            monkeypatch.setattr(training_commands, "require_training_admin", AsyncMock())
            monkeypatch.setattr(
                training_commands, "build_course_application_embed", lambda bot, row: "embed"
            )
        else:
            for i in range(120):
                await conn.execute(
                    "INSERT INTO activity_swap_requests(guild_id,requester_member_id,requester_discord_id,target_member_id,target_discord_id,activity_name,reason,status,submitted_at) VALUES (123,?,456,?,456,?,'teste','WAITING_COMMAND',?)",
                    (member_id, member_id, f"Atividade {i}", i + 1),
                )
            rows = await db.fetchall(
                "SELECT id FROM activity_swap_requests WHERE guild_id=123 ORDER BY id"
            )
            monkeypatch.setattr(operations_commands, "require_admin", AsyncMock())
    item_id = int(rows[-1]["id"])
    bot = SimpleNamespace(get_cog=lambda name: object(), services=SimpleNamespace(database=db))
    interaction = SimpleNamespace(
        client=bot,
        guild=SimpleNamespace(id=123),
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )
    panel = PendingView(456, 123, bot)
    panel.selected = {"type": source, "id": item_id}
    panel.rebuild()
    await next(c for c in panel.children if isinstance(c, pending_center.OriginalButton)).callback(
        interaction
    )
    native = interaction.followup.send.await_args.kwargs["view"]
    assert (native.application_id if source == "COURSE_APPLICATION" else native.swap_id) == item_id
    assert item_id == int(rows[119]["id"]) and item_id != int(rows[24]["id"])


@pytest.mark.asyncio
async def test_patrol_flag_never_opens_commander_override():
    bot = SimpleNamespace(get_cog=lambda name: object())
    button = pending_center.OriginalButton("PATROL_COMMANDER_FLAG", bot)
    assert button.disabled
    with pytest.raises(pending_center.ValidationError):
        await button.callback(SimpleNamespace())


@pytest.mark.asyncio
@pytest.mark.parametrize("source", ["REGISTRATION_GATE", "COURSE_APPLICATION", "ACTIVITY_SWAP"])
async def test_native_permission_is_revalidated_before_open(monkeypatch, source):
    from cogs import operations_commands, personnel_commands, training_commands

    denied = AsyncMock(side_effect=PermissionDenied("Permissão do fluxo original ausente."))
    if source == "REGISTRATION_GATE":
        monkeypatch.setattr(personnel_commands, "require_registration_permission", denied)
    elif source == "COURSE_APPLICATION":
        monkeypatch.setattr(training_commands, "require_training_admin", denied)
    else:
        monkeypatch.setattr(operations_commands, "require_admin", denied)
    database = SimpleNamespace(fetchone=AsyncMock())
    gate = SimpleNamespace(get=AsyncMock())
    bot = SimpleNamespace(
        get_cog=lambda _: object(),
        services=SimpleNamespace(database=database, registration_gate=gate),
    )
    interaction = SimpleNamespace(
        client=bot,
        guild=SimpleNamespace(id=123),
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )
    view = PendingView(456, 123, bot)
    view.selected = {"type": source, "id": 120}
    view.rebuild()
    button = next(c for c in view.children if isinstance(c, pending_center.OriginalButton))
    with pytest.raises(PermissionDenied):
        await button.callback(interaction)
    interaction.followup.send.assert_not_awaited()
    database.fetchone.assert_not_awaited()
    gate.get.assert_not_awaited()
