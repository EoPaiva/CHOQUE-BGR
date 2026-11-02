import pytest

from choque.errors import ValidationError
from choque.pending_center import SOURCES, PendingCenter


@pytest.mark.asyncio
async def test_all_sources_query_and_scope(service_bundle):
    s = PendingCenter(service_bundle["database"], service_bundle["audit"], service_bundle["clock"])
    rows, total = await s.list_items(123, SOURCES)
    assert total == len(rows) == 0
    with pytest.raises(ValidationError):
        await s.list_items(123, {"ABSENCE"}, source="INTEGRITY")


@pytest.mark.asyncio
async def test_pages_cas_and_resolved(service_bundle):
    db, audit, clock = (service_bundle[k] for k in ("database", "audit", "clock"))
    center = PendingCenter(db, audit, clock)
    for i in range(105):
        await db.execute(
            "INSERT INTO integrity_findings(guild_id,finding_type,fix_class,evidence_json,fingerprint,status,detected_at) VALUES (?,?,'REQUIRES_REVIEW','{}',?,'OPEN',?)",
            (123, "X", str(i), i + 1),
        )
    await db.execute(
        "INSERT INTO integrity_findings(guild_id,finding_type,fix_class,evidence_json,fingerprint,status,detected_at) VALUES (999,'X','REQUIRES_REVIEW','{}','foreign','OPEN',1)"
    )
    first, total = await center.list_items(123, {"INTEGRITY"})
    last, _ = await center.list_items(123, {"INTEGRITY"}, page=10)
    assert total == 105 and len(first) == 10 and len(last) == 5
    assert first[0]["created"] == 1
    item_id = first[0]["id"]
    await center.update(
        123, "INTEGRITY", item_id, 0, 456, owner_id=456, deadline_at=None, note="teste"
    )
    with pytest.raises(ValidationError):
        await center.update(
            123, "INTEGRITY", item_id, 0, 456, owner_id=None, deadline_at=None, note=None
        )
    with pytest.raises(ValidationError):
        await center.update(
            999, "INTEGRITY", item_id, 0, 456, owner_id=None, deadline_at=None, note=None
        )
    await db.execute("UPDATE integrity_findings SET status='RESOLVED' WHERE id=?", (item_id,))
    with pytest.raises(ValidationError):
        await center.update(
            123, "INTEGRITY", item_id, 1, 456, owner_id=None, deadline_at=None, note=None
        )
    found, count = await center.list_items(123, {"INTEGRITY"}, search="not present")
    assert found == [] and count == 0


@pytest.mark.asyncio
async def test_ticket_update_uses_source_alias_and_native_owner(service_bundle):
    db, audit, clock = (service_bundle[k] for k in ("database", "audit", "clock"))
    center = PendingCenter(db, audit, clock)
    item_id = await db.execute(
        "INSERT INTO service_tickets(guild_id,discord_id,ticket_type,status,payload_json,submitted_at,updated_at,claimed_by) VALUES (123,456,'OTHER','PENDING','{}',10,10,456)"
    )
    row = await center.get_item(123, "SERVICE_TICKET", item_id)
    assert row["owner_id"] == 456
    await center.update(
        123, "SERVICE_TICKET", item_id, 0, 456, owner_id=456, deadline_at=None, note=None
    )
    assert (await center.get_item(123, "SERVICE_TICKET", item_id))["version"] == 1


@pytest.mark.asyncio
async def test_reference_deadline_prioritizes_and_can_be_removed(service_bundle):
    db, audit, clock = (service_bundle[k] for k in ("database", "audit", "clock"))
    center = PendingCenter(db, audit, clock)
    await db.connection.execute("PRAGMA foreign_keys=OFF")
    try:
        item_id = await db.execute("""INSERT INTO recruitment_applications(guild_id,public_id,campaign_id,form_version_id,discord_id,bgr_id,candidate_nick,age,status,idempotency_key,started_at,submitted_at,created_at,updated_at)
          VALUES (123,'pub',1,1,900,'bgr','Nome Unico',20,'SUBMITTED','key',1,1,1,1)""")
        rows, total = await center.list_items(
            123, {"RECRUITMENT_APPLICATION"}, overdue=True, search="nome unico"
        )
        assert total == 1 and rows[0]["deadline_reference"] and rows[0]["deadline_at"] == 604800001
        await center.update(
            123,
            "RECRUITMENT_APPLICATION",
            item_id,
            0,
            456,
            owner_id=456,
            deadline_at=rows[0]["deadline_at"],
            note=None,
        )
        row = await center.get_item(123, "RECRUITMENT_APPLICATION", item_id)
        assert row["deadline_reference"] and row["deadline_at"] == 604800001
        await center.update(
            123,
            "RECRUITMENT_APPLICATION",
            item_id,
            1,
            456,
            owner_id=456,
            deadline_at=None,
            note=None,
        )
        row = await center.get_item(123, "RECRUITMENT_APPLICATION", item_id)
        assert row["deadline_at"] is None and not row["deadline_reference"]
        assert (await center.list_items(123, {"RECRUITMENT_APPLICATION"}, overdue=True))[1] == 0
    finally:
        await db.connection.execute("PRAGMA foreign_keys=ON")


@pytest.mark.asyncio
async def test_reject_three_forged_sources_and_prioritize_overdue(service_bundle):
    db, audit, clock = (service_bundle[k] for k in ("database", "audit", "clock"))
    center = PendingCenter(db, audit, clock)
    for kind in ("OTHER", "INTEGRITY; DROP TABLE members", ""):
        with pytest.raises(ValidationError):
            await center.update(123, kind, 1, 0, 456, owner_id=None, deadline_at=None, note=None)
    for i in range(2):
        await db.execute(
            "INSERT INTO integrity_findings(guild_id,finding_type,fix_class,evidence_json,fingerprint,status,detected_at) VALUES (123,'X','REQUIRES_REVIEW','{}',?,'OPEN',?)",
            (f"priority-{i}", i + 1),
        )
    items, _ = await center.list_items(123, {"INTEGRITY"})
    await center.update(
        123, "INTEGRITY", items[1]["id"], 0, 456, owner_id=456, deadline_at=clock() - 1, note=None
    )
    rows, _ = await center.list_items(123, {"INTEGRITY"})
    assert rows[0]["id"] == items[1]["id"]
