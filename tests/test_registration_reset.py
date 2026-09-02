from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from choque.config import Branding
from choque.errors import ConflictError, NotFoundError, PermissionDenied, ValidationError
from choque.registration_gate import RESULT_DELIVERY_CLAIM_TTL_MS, RegistrationGateService
from choque.web_outbox import WebActionWorker
from cogs import personnel_commands as ui
from cogs.registration_gate_system import RegistrationGateSystem

from .conftest import DISCORD_ID, GUILD_ID
from .test_identity_sync import FakeGuild, FakeMember, FakeRole


async def prepare(bundle):
    await bundle["settings"].set(GUILD_ID, "registration_gate_enabled", True, DISCORD_ID)
    return await bundle["registration_gate"].reconcile_identity(GUILD_ID, DISCORD_ID)


async def reset(bundle, record):
    return await bundle["registration_gate"].reset_for_new_registration(
        GUILD_ID, record["id"], actor_id=900, expected_version=record["version"],
        reason="Refazer preenchimento da Portaria",
    )


async def blacklist(bundle):
    await bundle["database"].execute(
        """INSERT INTO member_blacklists(guild_id,discord_id,member_id,reason,source,created_by,created_at)
        SELECT guild_id,discord_id,id,'Bloqueio vigente','TEST',900,1 FROM members
        WHERE guild_id=? AND discord_id=?""", (GUILD_ID, DISCORD_ID),
    )


@pytest.mark.asyncio
async def test_reset_blanks_form_but_keeps_history_and_audits_snapshot(service_bundle):
    db = service_bundle["database"]
    record = await prepare(service_bundle)
    await db.execute(
        """INSERT INTO shifts(guild_id,member_id,status,started_at,ended_at,created_by,created_at)
        VALUES(?,?,'CLOSED',1,3600001,900,1)""", (GUILD_ID, record["member_id"]),
    )
    await db.execute(
        """INSERT INTO punishments(guild_id,member_id,discord_id,punishment_type,
        warning_type,reason,starts_at,status,created_by,created_at)
        VALUES(?,?,?,'WARNING','LEVE','Histórico preservado',1,'ACTIVE',900,1)""",
        (GUILD_ID, record["member_id"], DISCORD_ID),
    )
    course_id = await db.execute(
        """INSERT INTO course_catalog(guild_id,internal_code,name,description,course_role_id,
        course_role_name,passing_score,source_channel_id,source_message_id,source_content_sha256,
        created_at,updated_at) VALUES(?,'TEST','Curso','Teste',700,'Curso',70,800,801,'test',1,1)""",
        (GUILD_ID,),
    )
    await db.execute(
        """INSERT INTO course_applications(guild_id,course_id,member_id,discord_id,status,
        eligibility_json,submitted_at) VALUES(?,?,?,?,'APPROVED','{}',1)""",
        (GUILD_ID, course_id, record["member_id"], DISCORD_ID),
    )
    tables = ("members", "shifts", "punishments", "course_catalog", "course_applications")
    before = {name: [dict(row) for row in await db.fetchall(f"SELECT * FROM {name}")] for name in tables}
    cleared = await reset(service_bundle, record)
    assert cleared["id"] == record["id"]
    assert cleared["member_id"] == record["member_id"]
    assert cleared["status"] == "UNREGISTERED"
    assert cleared["sync_status"] == "NOT_REQUIRED"
    assert cleared["last_reset_at"] is not None
    for column in ("mta_nick", "bgr_id", "recruitment_application_id", "idempotency_key",
                   "submitted_at", "completed_at", "reviewed_at", "reviewed_by", "review_reason",
                   "review_channel_id", "review_message_id", "result_channel_id", "result_message_id"):
        assert cleared[column] is None
    for name in tables:
        assert [dict(row) for row in await db.fetchall(f"SELECT * FROM {name}")] == before[name]
    audit = await db.fetchone("SELECT * FROM audit_logs WHERE action='REGISTRATION_RESET_FOR_NEW_SUBMISSION'")
    assert json.loads(audit["before_json"])["mta_nick"] == record["mta_nick"]
    assert audit["actor_id"] == 900
    assert await db.fetchall("PRAGMA foreign_key_check") == []


@pytest.mark.asyncio
@pytest.mark.parametrize("bgr_id", ["77", "88"])
async def test_fresh_form_requires_review_and_changes_identity_only_after_approval(service_bundle, bgr_id):
    gate = service_bundle["registration_gate"]
    db = service_bundle["database"]
    record = await prepare(service_bundle)
    original = dict(await db.fetchone("SELECT * FROM members WHERE id=?", (record["member_id"],)))
    cleared = await reset(service_bundle, record)
    assert (await gate.registration_intent(GUILD_ID, DISCORD_ID))["mode"] == "FORM"
    with pytest.raises(ConflictError, match="preencha"):
        await gate.request_existing_member_review(GUILD_ID, DISCORD_ID)
    pending = await gate.submit(GUILD_ID, DISCORD_ID, mta_nick="Novo Nick", bgr_id=bgr_id)
    assert pending["status"] == "REQUIRES_REVIEW"
    assert pending["last_reset_at"] == cleared["last_reset_at"]
    assert dict(await db.fetchone("SELECT * FROM members WHERE id=?", (record["member_id"],))) == original
    approved = await gate.link_existing_member(
        record["id"], member_id=record["member_id"], reviewer_id=900, reason="Dados conferidos",
        expected_version=pending["version"],
    )
    assert approved["status"] == "REGISTERED"
    member = dict(await db.fetchone("SELECT * FROM members WHERE id=?", (record["member_id"],)))
    assert member["mta_nick"] == "Novo Nick"
    assert member["character_id"] == bgr_id
    for key in original.keys() - {"mta_nick", "character_id", "updated_at"}:
        assert member[key] == original[key]
    assert (await gate.registration_intent(GUILD_ID, DISCORD_ID))["kind"] == "REGISTERED"
    assert await gate.reset_preserves_member_access(GUILD_ID, DISCORD_ID) is False
    assert (await db.fetchone("SELECT COUNT(*) FROM members"))[0] == 1


@pytest.mark.asyncio
async def test_reset_is_cas_scoped_and_repeat_does_not_duplicate_audit(service_bundle):
    gate = service_bundle["registration_gate"]
    record = await prepare(service_bundle)
    with pytest.raises(NotFoundError):
        await gate.reset_for_new_registration(GUILD_ID + 1, record["id"], actor_id=900,
                                             expected_version=record["version"], reason="Refazer ficha")
    with pytest.raises(ValidationError):
        await gate.reset_for_new_registration(GUILD_ID, record["id"], actor_id=900,
                                             expected_version=record["version"], reason=" ")
    results = await asyncio.gather(reset(service_bundle, record), reset(service_bundle, record), return_exceptions=True)
    assert sum(isinstance(result, ConflictError) for result in results) == 1
    current = await gate.get(record["id"])
    assert dict(await reset(service_bundle, current)) == dict(current)
    assert (await service_bundle["database"].fetchone(
        "SELECT COUNT(*) FROM audit_logs WHERE action='REGISTRATION_RESET_FOR_NEW_SUBMISSION'"))[0] == 1


@pytest.mark.asyncio
async def test_unlinked_reset_accepts_fresh_identity_and_creates_member_after_review(service_bundle):
    gate = service_bundle["registration_gate"]
    await prepare(service_bundle)
    record = await gate.reconcile_identity(GUILD_ID, 789)
    await reset(service_bundle, record)
    pending = await gate.submit(GUILD_ID, 789, mta_nick="Novo militar", bgr_id="88")
    assert pending["status"] == "REQUIRES_REVIEW"
    assert pending["member_id"] is None
    approved = await gate.approve_new_member(pending["id"], reviewer_id=900, reason="Conferido",
                                           discord_nick="Novo militar", expected_version=pending["version"])
    assert approved["status"] == "REGISTERED"
    assert approved["mta_nick"] == "Novo militar"
    assert approved["bgr_id"] == "88"
    assert approved["member_id"] is not None


@pytest.mark.asyncio
@pytest.mark.parametrize("block", ["blacklist", "inactive"])
async def test_reset_cannot_bypass_blacklist_or_dismissal(service_bundle, block):
    record = await prepare(service_bundle)
    db = service_bundle["database"]
    if block == "blacklist":
        await blacklist(service_bundle)
    else:
        await db.execute("UPDATE members SET status='DISMISSED' WHERE id=?", (record["member_id"],))
    with pytest.raises(ConflictError):
        await reset(service_bundle, record)
    assert (await service_bundle["registration_gate"].get(record["id"]))["last_reset_at"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize("block", ["blacklist", "inactive", "collision"])
async def test_new_review_rechecks_member_constraints(service_bundle, block):
    gate = service_bundle["registration_gate"]
    db = service_bundle["database"]
    record = await prepare(service_bundle)
    await reset(service_bundle, record)
    pending = await gate.submit(GUILD_ID, DISCORD_ID, mta_nick="Novo", bgr_id="88")
    if block == "blacklist":
        await blacklist(service_bundle)
    elif block == "inactive":
        await db.execute("UPDATE members SET status='DISMISSED' WHERE id=?", (record["member_id"],))
    else:
        await db.execute("""INSERT INTO members(guild_id,discord_id,mta_nick,character_id,joined_at,created_at,updated_at)
                          VALUES(?,999,'Outro','88',1,1,1)""", (GUILD_ID,))
    with pytest.raises(ConflictError):
        await gate.link_existing_member(record["id"], member_id=record["member_id"], reviewer_id=900,
                                        reason="Conferir", expected_version=pending["version"])
    assert (await db.fetchone("SELECT character_id FROM members WHERE id=?", (record["member_id"],)))[0] == "77"


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["link", "approve", "reject", "correct"])
@pytest.mark.parametrize("stale", [True, False])
async def test_old_decisions_cannot_touch_new_cycle(service_bundle, action, stale):
    gate = service_bundle["registration_gate"]
    record = await prepare(service_bundle)
    await reset(service_bundle, record)
    pending = await gate.submit(GUILD_ID, DISCORD_ID, mta_nick="Novo", bgr_id="88")
    kwargs = dict(reviewer_id=900, reason="Decisão antiga", expected_version=record["version"] if stale else None)
    with pytest.raises(ConflictError, match="ficha mudou"):
        if action == "link":
            await gate.link_existing_member(record["id"], member_id=record["member_id"], **kwargs)
        elif action == "approve":
            await gate.approve_new_member(record["id"], discord_nick="Novo", **kwargs)
        elif action == "correct":
            await gate.correct_bgr_id(record["id"], bgr_id="99", **kwargs)
        else:
            await gate.reject(record["id"], **kwargs)
    assert all(value == pending[key] for key, value in dict(await gate.get(record["id"])).items())


@pytest.mark.asyncio
async def test_reset_survives_restart_rejoin_and_stale_sync_results(service_bundle):
    record = await prepare(service_bundle)
    cleared = await reset(service_bundle, record)
    gate = RegistrationGateService(service_bundle["database"], service_bundle["settings"], service_bundle["audit"])
    reconciled = await gate.reconcile_identity(GUILD_ID, DISCORD_ID, source="REJOIN")
    assert all(reconciled[key] == value for key, value in dict(cleared).items())
    for success in (True, False):
        assert await gate.mark_sync(record["id"], success=success, error="antigo") is False
        worker = WebActionWorker(service_bundle["database"], service_bundle["rank_sync"], service_bundle["audit"], object())
        await worker._mark_registration_sync(GUILD_ID, DISCORD_ID, success=success, actor_id=900,
                                             error="antigo", correlation_id="old-sync")
    assert dict(await gate.get(record["id"])) == dict(cleared)
    assert await gate.claim_review_result_delivery(record["id"]) is None
    assert await gate.claim_review_cleanup(record["id"]) is None


@pytest.mark.asyncio
async def test_reset_refuses_live_delivery_then_removes_only_expired_claim(service_bundle, monkeypatch):
    record = await prepare(service_bundle)
    db = service_bundle["database"]
    monkeypatch.setattr("choque.registration_gate.utc_now_ms", lambda: 10_000_000)
    await db.execute("INSERT INTO registration_delivery_claims VALUES(?,'RESULT','claimed',?)", (record["id"], 10_000_000))
    with pytest.raises(ConflictError, match="operação em andamento"):
        await reset(service_bundle, record)
    await db.execute("UPDATE registration_delivery_claims SET claimed_at=?", (10_000_000 - RESULT_DELIVERY_CLAIM_TTL_MS - 1,))
    await reset(service_bundle, record)
    assert await db.fetchone("SELECT 1 FROM registration_delivery_claims") is None


@pytest.mark.asyncio
async def test_form_reset_does_not_create_role_deadline_or_change_discord_access(service_bundle):
    gate = service_bundle["registration_gate"]
    db = service_bundle["database"]
    await db.execute("""INSERT INTO ranks(guild_id,name,prefix,level,discord_role_id,rbac_profile,created_at)
                        VALUES(?,'Major','MAJ',10,88001,'COMANDO',1)""", (GUILD_ID,))
    debt, _ = await gate.ensure_rank_registration_compliance(GUILD_ID, DISCORD_ID, 88001)
    record = await prepare(service_bundle)
    await db.execute("UPDATE rank_registration_compliance SET status='EXPIRING' WHERE id=?", (debt["id"],))
    with pytest.raises(ConflictError, match="operação em andamento"):
        await reset(service_bundle, record)
    await db.execute("UPDATE rank_registration_compliance SET status='PENDING' WHERE id=?", (debt["id"],))
    cleared = await reset(service_bundle, record)
    assert (await db.fetchone("SELECT status FROM rank_registration_compliance"))[0] == "CANCELLED"
    assert await gate.ensure_rank_registration_compliance(GUILD_ID, DISCORD_ID, 88001) == (None, False)
    guild = FakeGuild([FakeRole(88001, "Major")])
    member = FakeMember(guild, DISCORD_ID, [guild.get_role(88001)], nick="Nome atual")
    bot = SimpleNamespace(services=SimpleNamespace(**service_bundle), check_mode=True, add_view=Mock())
    cog = RegistrationGateSystem(bot)
    assert await cog._expected_role_state(member, cleared) == (set(), set())
    assert await cog.sync_member_access(member, record) is True  # Even an old REGISTERED snapshot.
    assert member.nick == "Nome atual"
    assert [role.id for role in member.roles] == [88001]
    assert not cog._locks[(GUILD_ID, DISCORD_ID)].locked()


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["permission", "guild", "confirmation", None])
async def test_reset_modal_is_permission_scoped_confirmed_and_deferred(service_bundle, monkeypatch, failure):
    record = await prepare(service_bundle)
    bot = SimpleNamespace(services=SimpleNamespace(**service_bundle), config=SimpleNamespace(branding=Branding()))
    interaction = SimpleNamespace(
        guild=SimpleNamespace(id=GUILD_ID + (failure == "guild")), client=bot,
        response=SimpleNamespace(defer=AsyncMock()), edit_original_response=AsyncMock(),
    )
    permission = AsyncMock(return_value=SimpleNamespace(id=900))
    if failure == "permission":
        permission.side_effect = PermissionDenied("Sem permissão")
    monkeypatch.setattr(ui, "require_registration_permission", permission)
    modal = ui.RegistrationDirectoryResetModal(record)
    modal.reason._value = "Refazer formulário"
    modal.confirmation._value = "NAO" if failure == "confirmation" else "ZERAR"
    if failure:
        with pytest.raises({"permission": PermissionDenied, "guild": NotFoundError, "confirmation": ValidationError}[failure]):
            await modal.on_submit(interaction)
        interaction.response.defer.assert_not_awaited()
        assert (await service_bundle["registration_gate"].get(record["id"]))["last_reset_at"] is None
    else:
        await modal.on_submit(interaction)
        interaction.response.defer.assert_awaited_once_with(ephemeral=True)
        interaction.edit_original_response.assert_awaited_once()
        assert (await service_bundle["registration_gate"].get(record["id"]))["status"] == "UNREGISTERED"
    permission.assert_awaited_once_with(interaction, "registration.directory.manage")


@pytest.mark.asyncio
async def test_review_view_propagates_version_to_all_decision_forms(monkeypatch):
    monkeypatch.setattr(ui, "require_registration_permission", AsyncMock())
    view = ui.GateRegistrationDecisionView(10, expected_version=7)
    interaction = SimpleNamespace(response=SimpleNamespace(send_modal=AsyncMock(), send_message=AsyncMock()))
    for button in view.children:
        if button.label == "Vincular perfil":
            await button.callback(interaction)
            linked = interaction.response.send_message.call_args.kwargs["view"]
            assert linked.children[0].expected_version == 7
        else:
            await button.callback(interaction)
            assert interaction.response.send_modal.call_args.args[0].expected_version == 7


@pytest.mark.asyncio
async def test_migration85_preserves_existing_registration(tmp_path, monkeypatch):
    import choque.database as database_module
    path = tmp_path / "registration84.db"
    with monkeypatch.context() as patch:
        patch.setattr(database_module, "MIGRATIONS", tuple(item for item in database_module.MIGRATIONS if item[0] <= 84))
        db = database_module.Database(path)
        await db.open()
        try:
            await db.execute("""INSERT INTO registration_gate_records(guild_id,discord_id,status,access_tier,
                source,sync_status,mta_nick,bgr_id,created_at,updated_at)
                VALUES(123,456,'REGISTERED','MEMBER','ADMIN_APPROVAL','SYNCED','Original','77',1,1)""")
            original = dict(await db.fetchone("SELECT * FROM registration_gate_records"))
        finally:
            await db.close()
    db = database_module.Database(path)
    await db.open()
    try:
        upgraded = dict(await db.fetchone("SELECT * FROM registration_gate_records"))
        assert upgraded.pop("last_reset_at") is None
        assert upgraded == original
        assert await db.fetchall("PRAGMA foreign_key_check") == []
    finally:
        await db.close()
