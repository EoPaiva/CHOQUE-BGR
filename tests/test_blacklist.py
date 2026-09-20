from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
import pytest

import cogs.personnel_commands as personnel_commands
from choque.audit import AuditService
from choque.blacklist import BlacklistService
from choque.config import Branding
from choque.database import Database
from choque.errors import ConflictError, NotFoundError, ValidationError
from choque.members import MemberService
from choque.models import MemberStatus
from choque.registration_gate import RegistrationGateService
from choque.settings import SettingsService
from cogs.personnel_commands import (
    BlacklistRevocationConfirmView,
    BlacklistSearchModal,
    PersonnelDisciplineView,
)


@pytest.mark.asyncio
async def test_departure_scan_exonerates_blacklists_and_is_idempotent(tmp_path):
    database = Database(tmp_path / "blacklist.db")
    await database.open()
    settings = SettingsService(database)
    audit = AuditService(database, settings, Branding())
    members = MemberService(database, audit)
    service = BlacklistService(database, audit)
    await members.create_or_update(
        123,
        456,
        discord_nick="Pessoa",
        mta_nick="Pessoa",
        character_id="77",
        unit="BGR",
        rank_id=None,
        actor_id=999,
    )

    summary = await service.scan_departed(
        123,
        set(),
        actor_id=999,
        expected_member_count=0,
    )
    assert summary.exonerated == 1
    assert await service.is_blacklisted(123, 456)
    member = await members.get(123, 456)
    assert member["status"] == "DISMISSED"
    punishment = await database.fetchone(
        "SELECT punishment_type FROM punishments WHERE guild_id=? AND discord_id=?",
        (123, 456),
    )
    assert punishment["punishment_type"] == "DISMISSAL"
    notifications = await database.fetchall(
        "SELECT notification_type FROM career_notifications WHERE guild_id=? ORDER BY id",
        (123,),
    )
    assert {str(row["notification_type"]) for row in notifications} == {
        "DISMISSAL",
        "BLACKLIST",
    }

    second = await service.scan_departed(123, set(), actor_id=999, expected_member_count=0)
    assert second.exonerated == 0
    assert second.already_blacklisted == 0
    assert await database.fetchone(
        "SELECT COUNT(*) AS total FROM member_blacklists WHERE guild_id=? AND discord_id=?",
        (123, 456),
    )
    await database.close()


@pytest.mark.asyncio
async def test_incomplete_snapshot_never_mutates(tmp_path):
    database = Database(tmp_path / "blacklist-incomplete.db")
    await database.open()
    settings = SettingsService(database)
    audit = AuditService(database, settings, Branding())
    members = MemberService(database, audit)
    service = BlacklistService(database, audit)
    await members.create_or_update(
        123,
        456,
        discord_nick="Pessoa",
        mta_nick="Pessoa",
        character_id="77",
        unit="BGR",
        rank_id=None,
        actor_id=999,
    )
    with pytest.raises(ConflictError):
        await service.scan_departed(123, set(), actor_id=999, expected_member_count=1)
    assert not await service.is_blacklisted(123, 456)
    await database.close()


@pytest.mark.asyncio
async def test_member_reappearing_after_snapshot_is_not_exonerated(tmp_path):
    database = Database(tmp_path / "blacklist-race.db")
    await database.open()
    settings = SettingsService(database)
    audit = AuditService(database, settings, Branding())
    members = MemberService(database, audit)
    service = BlacklistService(database, audit)
    await members.create_or_update(
        123,
        456,
        discord_nick="Pessoa",
        mta_nick="Pessoa",
        character_id="77",
        unit="BGR",
        rank_id=None,
        actor_id=999,
    )

    async def present_now(_: int) -> bool:
        return False

    summary = await service.scan_departed(
        123,
        set(),
        actor_id=999,
        expected_member_count=0,
        confirm_absent=present_now,
    )
    assert summary.exonerated == 0
    assert not await service.is_blacklisted(123, 456)
    assert (await members.get(123, 456))["status"] == "ACTIVE"
    await database.close()


@pytest.mark.asyncio
async def test_blacklist_blocks_registration_and_recruitment(tmp_path):
    database = Database(tmp_path / "blacklist-gate.db")
    await database.open()
    settings = SettingsService(database)
    audit = AuditService(database, settings, Branding())
    members = MemberService(database, audit)
    service = BlacklistService(database, audit)
    await members.create_or_update(
        123,
        456,
        discord_nick="Pessoa",
        mta_nick="Pessoa",
        character_id="77",
        unit="BGR",
        rank_id=None,
        actor_id=999,
    )
    await service.apply_departure(123, 456, actor_id=999)
    gate = RegistrationGateService(database, settings, audit)
    assert (await gate.registration_intent(123, 456))["kind"] == "BLACKLIST"
    await settings.set(123, "registration_gate_enabled", True, 999)
    with pytest.raises(ConflictError, match="blacklist"):
        await gate.submit(
            123,
            456,
            mta_nick="Pessoa",
            bgr_id="77",
            idempotency_key="blacklist-test-key",
        )
    await database.close()


@pytest.mark.asyncio
async def test_stale_reactivation_snapshot_cannot_revoke_active_blacklist(tmp_path):
    database = Database(tmp_path / "blacklist-reactivation-race.db")
    await database.open()
    settings = SettingsService(database)
    audit = AuditService(database, settings, Branding())
    members = MemberService(database, audit)
    gate = RegistrationGateService(database, settings, audit)
    member = await members.create_or_update(
        123,
        456,
        discord_nick="Pessoa",
        mta_nick="Pessoa",
        character_id="77",
        unit="BGR",
        rank_id=None,
        actor_id=999,
    )
    record = await gate.reconcile_identity(123, 456)
    await database.execute(
        """
        INSERT INTO member_blacklists(
            guild_id, discord_id, member_id, reason, source, status, created_by, created_at
        ) VALUES (?, ?, ?, ?, ?, 'ACTIVE', ?, ?)
        """,
        (123, 456, int(member["id"]), "Corrida simulada", "TEST", 999, 1),
    )

    with pytest.raises(ConflictError, match="A ficha mudou"):
        await gate.reactivate_by_discord_id(
            123,
            456,
            actor_id=777,
            reason="Clique repetido em snapshot antigo",
            expected_version=int(record["version"]) - 1,
        )
    unchanged = await members.get(123, 456)
    assert unchanged["status"] == "ACTIVE"
    assert await database.fetchone(
        """
        SELECT 1 FROM member_blacklists
        WHERE guild_id=? AND discord_id=? AND status='ACTIVE'
        """,
        (123, 456),
    )
    await database.close()


@pytest.mark.asyncio
async def test_revoked_blacklist_allows_reviewed_reentry_without_silent_reactivation(tmp_path):
    database = Database(tmp_path / "blacklist-reentry.db")
    await database.open()
    settings = SettingsService(database)
    audit = AuditService(database, settings, Branding())
    members = MemberService(database, audit)
    blacklist = BlacklistService(database, audit)
    gate = RegistrationGateService(database, settings, audit)
    await members.create_or_update(
        123,
        456,
        discord_nick="Pessoa",
        mta_nick="Pessoa_Antiga",
        character_id="77",
        unit="BGR",
        rank_id=None,
        actor_id=999,
    )
    await settings.set(123, "registration_gate_enabled", True, 999)
    await gate.reconcile_identity(123, 456)

    await blacklist.apply_departure(123, 456, actor_id=999)
    blocked = await gate.reconcile_identity(123, 456, source="REJOIN")
    assert (blocked["status"], blocked["conflict_code"]) == (
        "BLOCKED",
        "BLACKLIST_ACTIVE",
    )
    await blacklist.revoke(
        123,
        456,
        actor_id=777,
        reason="Retirada administrativa para nova análise",
    )

    reopened = await gate.reconcile_identity(123, 456, source="REJOIN")
    assert (reopened["status"], reopened["conflict_code"]) == (
        "UNREGISTERED",
        "BLACKLIST_REVOKED_REENTRY",
    )
    assert (await members.get(123, 456))["status"] == "DISMISSED"
    intent = await gate.registration_intent(123, 456)
    assert (intent["mode"], intent["kind"]) == (
        "FORM",
        "BLACKLIST_REVOKED_REENTRY",
    )

    submitted = await gate.submit(
        123,
        456,
        mta_nick="Pessoa_Nova",
        bgr_id="78",
    )
    assert (submitted["status"], submitted["conflict_code"]) == (
        "REQUIRES_REVIEW",
        "FORMER_OR_INACTIVE_MEMBER",
    )
    assert int(submitted["conflict_member_id"]) == int(submitted["member_id"])
    assert (await members.get(123, 456))["status"] == "DISMISSED"

    preserved = await gate.reconcile_identity(123, 456, source="REJOIN")
    assert (preserved["id"], preserved["status"]) == (
        submitted["id"],
        "REQUIRES_REVIEW",
    )
    with pytest.raises(ConflictError, match="ficha mudou"):
        await gate.reactivate_by_discord_id(
            123,
            456,
            actor_id=777,
            reason="Snapshot administrativo antigo",
            expected_version=int(submitted["version"]) - 1,
        )
    still_dismissed = await members.get(123, 456)
    active_dismissal = await database.fetchone(
        """
        SELECT status FROM punishments
        WHERE guild_id=? AND discord_id=? AND punishment_type='DISMISSAL'
        """,
        (123, 456),
    )
    assert (still_dismissed["status"], active_dismissal["status"]) == (
        "DISMISSED",
        "ACTIVE",
    )
    await blacklist.apply_departure(
        123,
        456,
        actor_id=999,
        reason="Blacklist reativada durante a revisão",
    )
    approved = await gate.reactivate_by_discord_id(
        123,
        456,
        actor_id=777,
        reason="Reativação aprovada com retirada automática da blacklist",
        expected_version=int(submitted["version"]),
    )
    member = await members.get(123, 456)
    assert (approved["status"], approved["member_status"]) == ("REGISTERED", "ACTIVE")
    assert (member["status"], member["mta_nick"], member["character_id"]) == (
        "ACTIVE",
        "Pessoa_Nova",
        "78",
    )
    punishment = await database.fetchone(
        "SELECT status, revoked_by FROM punishments WHERE guild_id=? AND discord_id=?",
        (123, 456),
    )
    assert (punishment["status"], punishment["revoked_by"]) == ("REVOKED", 777)
    assert not await blacklist.is_blacklisted(123, 456)
    revoked = await database.fetchone(
        """
        SELECT status, revoked_by, revoke_reason FROM member_blacklists
        WHERE guild_id=? AND discord_id=?
        """,
        (123, 456),
    )
    assert (revoked["status"], revoked["revoked_by"], revoked["revoke_reason"]) == (
        "REVOKED",
        777,
        "Reativação aprovada com retirada automática da blacklist",
    )

    await members.change_status(
        123,
        456,
        MemberStatus.DISMISSED,
        888,
        "Novo desligamento posterior à reentrada",
    )
    stale_revocation = await gate.registration_intent(123, 456)
    assert (stale_revocation["mode"], stale_revocation["kind"]) == (
        "BLOCKED",
        "FORMER_MEMBER",
    )
    await database.close()


@pytest.mark.asyncio
async def test_admin_deactivation_stays_blocked_after_blacklist_revocation(tmp_path):
    database = Database(tmp_path / "blacklist-admin-block.db")
    await database.open()
    settings = SettingsService(database)
    audit = AuditService(database, settings, Branding())
    members = MemberService(database, audit)
    blacklist = BlacklistService(database, audit)
    gate = RegistrationGateService(database, settings, audit)
    await members.create_or_update(
        123,
        456,
        discord_nick="Pessoa",
        mta_nick="Pessoa",
        character_id="77",
        unit="BGR",
        rank_id=None,
        actor_id=999,
    )
    await settings.set(123, "registration_gate_enabled", True, 999)
    original = await gate.reconcile_identity(123, 456)
    await gate.deactivate_directory_registration(
        int(original["id"]),
        actor_id=777,
        reason="Bloqueio administrativo anterior ao desligamento",
    )
    await blacklist.apply_departure(123, 456, actor_id=999)
    while_blacklisted = await gate.reconcile_identity(123, 456, source="REJOIN")
    assert (while_blacklisted["status"], while_blacklisted["conflict_code"]) == (
        "BLOCKED",
        "ADMIN_DEACTIVATED",
    )
    await blacklist.revoke(123, 456, actor_id=777, reason="Blacklist revisada")

    intent = await gate.registration_intent(123, 456)
    assert (intent["mode"], intent["kind"]) == ("BLOCKED", "ADMIN_DEACTIVATED")
    with pytest.raises(ConflictError, match="desativado"):
        await gate.submit(123, 456, mta_nick="Pessoa", bgr_id="77")
    reconciled = await gate.reconcile_identity(123, 456, source="REJOIN")
    assert (reconciled["status"], reconciled["conflict_code"]) == (
        "BLOCKED",
        "ADMIN_DEACTIVATED",
    )
    await database.close()


@pytest.mark.asyncio
async def test_rejected_blacklist_reentry_cannot_be_resubmitted(tmp_path):
    database = Database(tmp_path / "blacklist-reentry-rejected.db")
    await database.open()
    settings = SettingsService(database)
    audit = AuditService(database, settings, Branding())
    members = MemberService(database, audit)
    blacklist = BlacklistService(database, audit)
    gate = RegistrationGateService(database, settings, audit)
    await members.create_or_update(
        123,
        456,
        discord_nick="Pessoa",
        mta_nick="Pessoa",
        character_id="77",
        unit="BGR",
        rank_id=None,
        actor_id=999,
    )
    await settings.set(123, "registration_gate_enabled", True, 999)
    await gate.reconcile_identity(123, 456)
    await blacklist.apply_departure(123, 456, actor_id=999)
    await gate.reconcile_identity(123, 456, source="REJOIN")
    await blacklist.revoke(123, 456, actor_id=777, reason="Liberar para avaliação")
    await gate.reconcile_identity(123, 456, source="REJOIN")
    submitted = await gate.submit(123, 456, mta_nick="Pessoa_Nova", bgr_id="78")

    rejected = await gate.reject(
        int(submitted["id"]),
        reviewer_id=777,
        reason="Novo ingresso negado pelo Alto Comando",
        expected_version=int(submitted["version"]),
    )
    assert (rejected["status"], rejected["reviewed_by"]) == ("BLOCKED", 777)
    intent = await gate.registration_intent(123, 456)
    assert (intent["mode"], intent["kind"]) == ("BLOCKED", "FORMER_MEMBER")
    with pytest.raises(ConflictError, match="bloqueado"):
        await gate.submit(123, 456, mta_nick="Outra_Tentativa", bgr_id="79")
    reconciled = await gate.reconcile_identity(123, 456, source="REJOIN")
    assert (reconciled["status"], reconciled["reviewed_by"]) == ("BLOCKED", 777)
    await database.close()


@pytest.mark.asyncio
async def test_revoke_blacklist_preserves_history_and_is_idempotent(tmp_path):
    database = Database(tmp_path / "blacklist-revoke.db")
    await database.open()
    settings = SettingsService(database)
    audit = AuditService(database, settings, Branding())
    members = MemberService(database, audit)
    service = BlacklistService(database, audit)
    await members.create_or_update(
        123,
        456,
        discord_nick="Pessoa",
        mta_nick="Pessoa",
        character_id="77",
        unit="BGR",
        rank_id=None,
        actor_id=999,
    )
    applied = await service.apply_departure(123, 456, actor_id=999, reason="Motivo original")

    revoked, repeated = await asyncio.gather(
        service.revoke(
            123,
            456,
            actor_id=777,
            reason="Revisão administrativa",
        ),
        service.revoke(
            123,
            456,
            actor_id=777,
            reason="Clique repetido",
        ),
    )

    first = next(result for result in (revoked, repeated) if not result["already_revoked"])
    duplicate = next(result for result in (revoked, repeated) if result["already_revoked"])
    assert first == {
        "blacklist_id": applied["blacklist_id"],
        "discord_id": 456,
        "status": "REVOKED",
        "already_revoked": False,
    }
    assert duplicate["already_revoked"] is True
    assert not await service.is_blacklisted(123, 456)
    stored = await database.fetchone(
        "SELECT * FROM member_blacklists WHERE guild_id=? AND discord_id=?",
        (123, 456),
    )
    assert stored["status"] == "REVOKED"
    assert stored["reason"] == "Motivo original"
    assert stored["revoked_by"] == 777
    assert stored["revoke_reason"] in {"Revisão administrativa", "Clique repetido"}
    assert (await members.get(123, 456))["status"] == "DISMISSED"
    logs = await database.fetchall(
        "SELECT * FROM audit_logs WHERE action='MEMBER_BLACKLIST_REVOKED'"
    )
    assert len(logs) == 1
    assert logs[0]["actor_id"] == 777
    assert logs[0]["target_id"] == 456
    assert "Motivo original" in logs[0]["before_json"]
    await database.close()


@pytest.mark.asyncio
async def test_revoke_blacklist_rejects_unknown_record_without_audit(tmp_path):
    database = Database(tmp_path / "blacklist-missing.db")
    await database.open()
    settings = SettingsService(database)
    audit = AuditService(database, settings, Branding())
    service = BlacklistService(database, audit)

    with pytest.raises(NotFoundError, match="não encontrado"):
        await service.revoke(
            123,
            456,
            actor_id=777,
            reason="Revisão administrativa",
        )

    logs = await database.fetchall(
        "SELECT * FROM audit_logs WHERE action='MEMBER_BLACKLIST_REVOKED'"
    )
    assert logs == []
    await database.close()


@pytest.mark.asyncio
async def test_search_active_blacklist_by_name_and_id_is_scoped_to_guild(tmp_path):
    database = Database(tmp_path / "blacklist-search.db")
    await database.open()
    settings = SettingsService(database)
    audit = AuditService(database, settings, Branding())
    members = MemberService(database, audit)
    service = BlacklistService(database, audit)
    member = await members.create_or_update(
        123,
        456,
        discord_nick="Pessoa Alfa",
        mta_nick="Operador_Alfa",
        character_id="77",
        unit="BGR",
        rank_id=None,
        actor_id=999,
    )
    await service.apply_departure(123, 456, actor_id=999, reason="Motivo principal")
    await database.execute(
        """INSERT INTO registration_gate_records(
               guild_id,discord_id,status,access_tier,mta_nick,bgr_id,member_id,
               source,sync_status,version,created_at,updated_at
           ) VALUES (123,456,'REGISTERED','MEMBER','Nome_Da_Central','095',?,
                     'SYSTEM_RECONCILIATION','SYNCED',1,1,1)""",
        (member["id"],),
    )
    await members.create_or_update(
        999,
        654,
        discord_nick="Pessoa Alfa",
        mta_nick="Outro_Alfa",
        character_id="88",
        unit="BGR",
        rank_id=None,
        actor_id=999,
    )
    await service.apply_departure(999, 654, actor_id=999, reason="Outra guild")

    by_discord_name = await service.search_active_entries(123, "pessoa alfa")
    by_mta_name = await service.search_active_entries(123, "operador")
    by_discord_id = await service.search_active_entries(123, "456")
    by_character_id = await service.search_active_entries(123, "77")
    by_registration_name = await service.search_active_entries(123, "nome_da_central")
    by_registration_id = await service.search_active_entries(123, "095")

    assert [int(row["discord_id"]) for row in by_discord_name] == [456]
    assert [int(row["discord_id"]) for row in by_mta_name] == [456]
    assert [int(row["discord_id"]) for row in by_discord_id] == [456]
    assert [int(row["discord_id"]) for row in by_character_id] == [456]
    assert [int(row["discord_id"]) for row in by_registration_name] == [456]
    assert [int(row["discord_id"]) for row in by_registration_id] == [456]
    assert by_registration_name[0]["mta_nick"] == "Nome_Da_Central"
    assert by_registration_id[0]["character_id"] == "095"
    with pytest.raises(ValidationError, match="nome ou ID"):
        await service.search_active_entries(123, "   ")
    await service.revoke(123, 456, actor_id=999, reason="Retirada para teste")
    assert await service.search_active_entries(123, "pessoa alfa") == []
    await database.close()


@pytest.mark.asyncio
async def test_blacklist_management_is_available_inside_discipline_area(monkeypatch):
    entries = [
        {
            "discord_id": 456,
            "discord_nick": "Pessoa",
            "mta_nick": "Pessoa_MTA",
            "reason": "Motivo original",
        }
    ]
    blacklist = SimpleNamespace(active_entries=AsyncMock(return_value=entries))
    bot = SimpleNamespace(services=SimpleNamespace(blacklist=blacklist))
    monkeypatch.setattr(personnel_commands, "get_bot", lambda _interaction: bot)
    response = SimpleNamespace(send_message=AsyncMock())
    interaction = SimpleNamespace(guild=SimpleNamespace(id=123), response=response)
    button = next(item for item in PersonnelDisciplineView().children if item.label == "Blacklist")

    await button.callback(interaction)

    blacklist.active_entries.assert_awaited_once_with(123)
    call = response.send_message.await_args
    assert call.kwargs["ephemeral"] is True
    select = next(
        item for item in call.kwargs["view"].children if isinstance(item, discord.ui.Select)
    )
    assert select.options[0].value == "456"


@pytest.mark.asyncio
async def test_blacklist_management_searches_by_name_and_keeps_search_on_empty_result(monkeypatch):
    entries = [
        {
            "discord_id": 456,
            "discord_nick": "Pessoa",
            "mta_nick": "Pessoa_MTA",
            "reason": "Motivo original",
        }
    ]
    guild = SimpleNamespace(id=123)
    actor = SimpleNamespace(id=777, guild=guild)
    blacklist = SimpleNamespace(search_active_entries=AsyncMock(return_value=entries))
    bot = SimpleNamespace(services=SimpleNamespace(blacklist=blacklist))
    monkeypatch.setattr(personnel_commands, "require_admin", AsyncMock(return_value=actor))
    monkeypatch.setattr(personnel_commands, "get_bot", lambda _interaction: bot)
    response = SimpleNamespace(edit_message=AsyncMock())
    modal = BlacklistSearchModal()
    modal.query._value = "Pessoa"

    await modal.on_submit(SimpleNamespace(response=response))

    blacklist.search_active_entries.assert_awaited_once_with(123, "Pessoa")
    result_view = response.edit_message.await_args.kwargs["view"]
    assert any(isinstance(item, discord.ui.Select) for item in result_view.children)
    assert any(getattr(item, "label", None) == "Buscar por nome" for item in result_view.children)

    blacklist.search_active_entries.return_value = []
    empty_response = SimpleNamespace(edit_message=AsyncMock())
    empty_modal = BlacklistSearchModal()
    empty_modal.query._value = "Inexistente"
    await empty_modal.on_submit(SimpleNamespace(response=empty_response))

    empty_call = empty_response.edit_message.await_args.kwargs
    assert "Nenhum registro ativo" in empty_call["content"]
    assert not any(isinstance(item, discord.ui.Select) for item in empty_call["view"].children)
    assert any(
        getattr(item, "label", None) == "Buscar por nome" for item in empty_call["view"].children
    )


@pytest.mark.asyncio
async def test_blacklist_confirmation_revokes_entry_and_removes_current_role(monkeypatch):
    role = SimpleNamespace(id=81)
    member = SimpleNamespace(id=456, roles=[role], remove_roles=AsyncMock())
    guild = SimpleNamespace(
        id=123,
        get_member=lambda discord_id: member if discord_id == 456 else None,
        get_role=lambda role_id: role if role_id == 81 else None,
    )
    actor = SimpleNamespace(id=777, guild=guild)
    blacklist = SimpleNamespace(revoke=AsyncMock(return_value={"already_revoked": False}))
    registration_gate = SimpleNamespace(
        reconcile_identity=AsyncMock(return_value={"status": "UNREGISTERED"})
    )
    settings = SimpleNamespace(get=AsyncMock(return_value=81))
    personnel_cog = SimpleNamespace(refresh_admin_panel=AsyncMock())
    bot = SimpleNamespace(
        services=SimpleNamespace(
            blacklist=blacklist,
            registration_gate=registration_gate,
            settings=settings,
        ),
        get_cog=lambda name: personnel_cog if name == "PersonnelCommands" else None,
    )
    monkeypatch.setattr(personnel_commands, "require_admin", AsyncMock(return_value=actor))
    monkeypatch.setattr(personnel_commands, "get_bot", lambda _interaction: bot)
    response = SimpleNamespace(edit_message=AsyncMock())
    interaction = SimpleNamespace(response=response)
    entry = {"discord_id": 456}
    confirm = next(
        item
        for item in BlacklistRevocationConfirmView(entry).children
        if item.label == "Confirmar remoção"
    )

    await confirm.callback(interaction)

    blacklist.revoke.assert_awaited_once_with(
        123,
        456,
        actor_id=777,
        reason="Remoção confirmada pela Central Administrativa",
    )
    registration_gate.reconcile_identity.assert_awaited_once_with(
        123, 456, source="REJOIN", actor_id=777
    )
    member.remove_roles.assert_awaited_once()
    personnel_cog.refresh_admin_panel.assert_awaited_once_with(guild)
    assert response.edit_message.await_args.kwargs["view"] is None
    assert "cadastro foi desbloqueado" in response.edit_message.await_args.kwargs["content"]


@pytest.mark.asyncio
async def test_blacklist_revocation_can_be_cancelled_without_mutation():
    response = SimpleNamespace(edit_message=AsyncMock())
    interaction = SimpleNamespace(response=response)
    view = BlacklistRevocationConfirmView({"discord_id": 456})
    cancel = next(item for item in view.children if item.label == "Cancelar")

    await cancel.callback(interaction)

    response.edit_message.assert_awaited_once_with(
        content="Remoção da blacklist cancelada.", embed=None, view=None
    )


@pytest.mark.asyncio
async def test_blacklist_role_failure_keeps_revocation_success_and_reports_warning(monkeypatch):
    role = SimpleNamespace(id=81)
    member = SimpleNamespace(
        id=456,
        roles=[role],
        remove_roles=AsyncMock(side_effect=discord.DiscordException("indisponível")),
    )
    guild = SimpleNamespace(
        id=123,
        get_member=lambda discord_id: member if discord_id == 456 else None,
        get_role=lambda role_id: role if role_id == 81 else None,
    )
    actor = SimpleNamespace(id=777, guild=guild)
    blacklist = SimpleNamespace(revoke=AsyncMock(return_value={"already_revoked": False}))
    registration_gate = SimpleNamespace(
        reconcile_identity=AsyncMock(return_value={"status": "UNREGISTERED"})
    )
    settings = SimpleNamespace(get=AsyncMock(return_value=81))
    bot = SimpleNamespace(
        services=SimpleNamespace(
            blacklist=blacklist,
            registration_gate=registration_gate,
            settings=settings,
        ),
        get_cog=lambda _name: None,
    )
    monkeypatch.setattr(personnel_commands, "require_admin", AsyncMock(return_value=actor))
    monkeypatch.setattr(personnel_commands, "get_bot", lambda _interaction: bot)
    response = SimpleNamespace(edit_message=AsyncMock())
    confirm = next(
        item
        for item in BlacklistRevocationConfirmView({"discord_id": 456}).children
        if item.label == "Confirmar remoção"
    )

    await confirm.callback(SimpleNamespace(response=response))

    blacklist.revoke.assert_awaited_once()
    content = response.edit_message.await_args.kwargs["content"]
    assert "foi removido da blacklist" in content
    assert "não foi possível remover o cargo" in content


@pytest.mark.asyncio
async def test_blacklist_management_denies_unauthorized_actor(monkeypatch):
    denied = personnel_commands.PermissionDenied("sem permissão")
    monkeypatch.setattr(personnel_commands, "require_admin", AsyncMock(side_effect=denied))
    responder = AsyncMock()
    monkeypatch.setattr(personnel_commands, "respond_error", responder)
    interaction = SimpleNamespace()

    allowed = await BlacklistRevocationConfirmView({"discord_id": 456}).interaction_check(
        interaction
    )

    assert allowed is False
    responder.assert_awaited_once_with(interaction, denied)
