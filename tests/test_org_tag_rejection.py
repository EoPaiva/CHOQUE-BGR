import asyncio

import pytest

from choque.errors import ConflictError, ValidationError
from choque.org_tag_config import APPROVER_ROLE_ID, REQUEST_CHANNEL_ID, TAG_ROLE_ID
from choque.org_tags import OrgTagService
from choque.org_tags_schema import MIGRATION_100

from .conftest import DISCORD_ID, GUILD_ID


@pytest.fixture
async def org_request(service_bundle):
    db = service_bundle["database"]
    if not await db.fetchone("SELECT 1 FROM sqlite_master WHERE name='org_tag_requests'"):
        for statement in db._sql_statements(MIGRATION_100):
            await db.execute(statement)
    await db.execute(
        "INSERT INTO registration_gate_records(guild_id,discord_id,status,access_tier,mta_nick,bgr_id,source,created_at,updated_at) "
        "VALUES (?,?,'REGISTERED','MEMBER','Choque_User','77','ADMIN_APPROVAL',?,?)",
        (GUILD_ID, DISCORD_ID, service_bundle["clock"](), service_bundle["clock"]()),
    )
    service = OrgTagService(
        db, service_bundle["settings"], service_bundle["audit"], clock=service_bundle["clock"]
    )
    row = await service.create(
        GUILD_ID,
        DISCORD_ID,
        "user",
        "77",
        request_guild_id=222,
        target_guild_id=333,
        channel_id=REQUEST_CHANNEL_ID,
        approver_role_id=APPROVER_ROLE_ID,
        role_id=TAG_ROLE_ID,
    )
    row = await service.mark_sent(row["id"], 888)
    return service, row, service_bundle


@pytest.mark.asyncio
async def test_org_rejection_has_own_terminal_state_reason_and_audit(org_request):
    service, row, bundle = org_request
    result = await service.reject(
        row["id"],
        actor_id=900,
        reason="Cadastro da organização divergente",
        expected_version=row["version"],
    )
    assert result["status"] == "REJECTED"
    assert result["rejected_by"] == 900
    assert result["rejection_reason"] == "Cadastro da organização divergente"
    assert result["rejected_at"] == bundle["clock"]()
    assert result["approved_by"] is None and result["claim_token"] is None
    audit = await bundle["database"].fetchone(
        "SELECT actor_id,reason FROM audit_logs WHERE action='ORG_TAG_REJECTED'"
    )
    assert dict(audit) == {"actor_id": 900, "reason": "Cadastro da organização divergente"}
    assert await service.active_for(GUILD_ID, DISCORD_ID) is None
    new = await service.create(
        GUILD_ID,
        DISCORD_ID,
        "user",
        "77",
        request_guild_id=222,
        target_guild_id=333,
        channel_id=REQUEST_CHANNEL_ID,
        approver_role_id=APPROVER_ROLE_ID,
        role_id=TAG_ROLE_ID,
    )
    assert new["id"] != row["id"]


@pytest.mark.asyncio
async def test_org_approval_rejection_race_has_exactly_one_winner(org_request):
    service, row, bundle = org_request
    results = await asyncio.gather(
        service.claim(row["id"], 901),
        service.reject(
            row["id"],
            actor_id=900,
            reason="Recusado pelo responsável",
            expected_version=row["version"],
        ),
        return_exceptions=True,
    )
    assert sum(isinstance(item, ConflictError) for item in results) == 1
    assert (await service.get(row["id"]))["status"] in {"APPLYING", "REJECTED"}


@pytest.mark.asyncio
async def test_org_rejection_rejects_stale_version_empty_reason_and_claimed_request(org_request):
    service, row, bundle = org_request
    for reason in ("", "  ", "aa", "a" * 501):
        with pytest.raises(ValidationError):
            await service.reject(
                row["id"], actor_id=900, reason=reason, expected_version=row["version"]
            )
    with pytest.raises(ConflictError):
        await service.reject(
            row["id"], actor_id=900, reason="Motivo válido", expected_version=row["version"] - 1
        )
    await service.claim(row["id"], 901)
    current = await service.get(row["id"])
    with pytest.raises(ConflictError):
        await service.reject(
            row["id"], actor_id=900, reason="Motivo válido", expected_version=current["version"]
        )
