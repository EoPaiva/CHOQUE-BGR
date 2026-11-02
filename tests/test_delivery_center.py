import pytest

from choque.delivery_center import DeliveryCenter, classify_queue, page_items


def test_queue_separates_retry_exhaustion_cooldown_and_legacy():
    assert classify_queue("FAILED", 10, 0, 100, 10) == "esgotado"
    assert classify_queue("FAILED", 1, 200, 100, 10) == "aguardando próxima tentativa"
    assert classify_queue("FAILED", 20, 0, 100, None) == "falhou; nova tentativa pendente"
    assert classify_queue("PROCESSING", 1, 0, 100, 10) == "processando"
    assert classify_queue("FAILED", 1, None, 100, 10) == "legado"


def test_page_bounds():
    items = list(range(51))
    assert page_items(items, -1, 20) == (items[:20], 0, 3)
    assert page_items(items, 99, 20) == (items[40:], 2, 3)


@pytest.mark.asyncio
async def test_real_schema_health_is_scoped_and_handles_missing_tables(service_bundle):
    database = service_bundle["database"]
    now = service_bundle["clock"]()
    for guild, status, attempts, created in [
        (123, "FAILED", 10, now),
        (999, "FAILED", 10, now),
        (123, "PENDING", 0, now - 90_000_000),
    ]:
        await database.execute(
            "INSERT INTO web_action_outbox(guild_id,action_type,requested_by,correlation_id,status,attempts,available_at,created_at) VALUES(?,?,?,?,?,?,?,?)",
            (guild, "RANK_SYNC", 1, f"{guild}-{status}", status, attempts, now, created),
        )
    reader = DeliveryCenter(database, service_bundle["settings"], service_bundle["clock"])
    result = await reader.health(123, {"orgs", "medalhas", "carreira"})
    assert result["Web"]["esgotado"] == 1
    assert result["Web"]["fora da janela"] == 1
    assert result["Orgs"] == {}
    assert all(value is not None for value in result.values())


@pytest.mark.asyncio
async def test_receipt_paging_and_isolation(service_bundle):
    db = service_bundle["database"]
    for i in range(25):
        await db.execute(
            "INSERT INTO career_notifications(guild_id,notification_type,subject_id,target_discord_id,payload_json,status,available_at,correlation_id,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                123 if i < 23 else 999,
                "PROMOTION",
                i,
                456,
                '{"secret":"never"}',
                "DELIVERED",
                1,
                f"c-{i}",
                1,
                1,
            ),
        )
    reader = DeliveryCenter(db, service_bundle["settings"], service_bundle["clock"])
    rows, more = await reader.receipts(123, 456, "carreira", 0, 20)
    tail, more_tail = await reader.receipts(123, 456, "carreira", 1, 20)
    assert len(rows) == 20 and more
    assert len(tail) == 3 and not more_tail
    assert "payload_json" not in rows[0]
    receipt_id = rows[0]["id"]
    assert (await reader.receipt(123, 456, "carreira", receipt_id))["id"] == receipt_id
    assert await reader.receipt(999, 456, "carreira", receipt_id) is None
    assert await reader.receipt(123, 789, "carreira", receipt_id) is None
    assert not (await reader.receipts(999, 123456, "carreira"))[0]


@pytest.mark.asyncio
async def test_org_receipts_2000_rows_are_paginated_and_scoped():
    import aiosqlite

    class DB:
        def __init__(self, connection):
            self.connection = connection

        async def fetchall(self, sql, params):
            return await (await self.connection.execute(sql, params)).fetchall()

    async with aiosqlite.connect(":memory:") as connection:
        connection.row_factory = aiosqlite.Row
        await connection.execute(
            "CREATE TABLE org_tag_requests(id INTEGER PRIMARY KEY, request_guild_id INTEGER, target_guild_id INTEGER, discord_id INTEGER, role_id INTEGER, channel_id INTEGER, message_id INTEGER, status TEXT, created_at INTEGER, updated_at INTEGER, approved_at INTEGER)"
        )
        await connection.executemany(
            "INSERT INTO org_tag_requests VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            [
                (i, 1 if i <= 2000 else 2, 3, 4, 5, 6, 7, "COMPLETED", 1, 1, 1)
                for i in range(1, 2002)
            ],
        )
        reader = DeliveryCenter(DB(connection), None, lambda: 1)
        rows, more = await reader.receipts(1, 4, "orgs", 99, 20)
        assert len(rows) == 20 and not more
        assert rows[0]["id"] == 20 and rows[-1]["id"] == 1


@pytest.mark.asyncio
async def test_missing_schema_is_unavailable_not_healthy():
    import sqlite3

    class Missing:
        async def fetchall(self, sql, params):
            raise sqlite3.OperationalError("no such table")

    result = await DeliveryCenter(Missing(), None, lambda: 1).health(
        1, {"orgs", "medalhas", "carreira"}
    )
    assert result and all(value is None for value in result.values())


@pytest.mark.asyncio
async def test_rec_refresh_with_old_application_is_outside_window():
    import aiosqlite

    class DB:
        def __init__(self, connection):
            self.connection = connection

        async def fetchall(self, sql, params):
            return await (await self.connection.execute(sql, params)).fetchall()

    now = 1_700_000_000_000
    async with aiosqlite.connect(":memory:") as db:
        db.row_factory = aiosqlite.Row
        await db.execute(
            "CREATE TABLE recruitment_applications(id INTEGER, guild_id INTEGER, updated_at INTEGER)"
        )
        await db.execute(
            "CREATE TABLE recruitment_notification_outbox(guild_id INTEGER, application_id INTEGER, event_type TEXT, status TEXT, attempts INTEGER, available_at INTEGER, created_at INTEGER, last_error TEXT)"
        )
        await db.execute("INSERT INTO recruitment_applications VALUES(1,1,?)", (now - 100_000_000,))
        await db.execute(
            "INSERT INTO recruitment_notification_outbox VALUES(1,1,'RECRUITMENT_PUBLIC_STATUS','PENDING',0,?,?,NULL)",
            (now, now),
        )
        health = await DeliveryCenter(DB(db), None, lambda: now).health(1)
        assert health["REC"] == {"fora da janela": 1}


@pytest.mark.asyncio
async def test_audit_claim_and_stale_exhausted_career(service_bundle):
    db = service_bundle["database"]
    now = service_bundle["clock"]()
    await db.execute(
        "INSERT INTO audit_logs(correlation_id,guild_id,action,created_at,delivery_status,delivery_attempts) VALUES('claim-test',123,'TEST',?,'PENDING',0)",
        (now,),
    )
    row = await db.fetchone("SELECT id FROM audit_logs WHERE correlation_id='claim-test'")
    await db.execute(
        "INSERT INTO audit_delivery_claims(audit_id,claim_token,claimed_at) VALUES(?,?,?)",
        (row["id"], "claim-token", now),
    )
    await db.execute(
        "INSERT INTO career_notifications(guild_id,notification_type,subject_id,payload_json,status,attempts,available_at,correlation_id,created_at,updated_at) VALUES(123,'PROMOTION',1,'{}','PROCESSING',6,?,'stale-career',?,?)",
        (now, now, now - 120_001),
    )
    reader = DeliveryCenter(db, service_bundle["settings"], service_bundle["clock"])
    result = await reader.health(123, {"carreira"})
    assert result["Auditoria"]["processando"] == 1
    assert result["Carreira"]["esgotado"] == 1
    assert "Medalhas" not in result and "Orgs" not in result
    assert "Carreira" not in await reader.health(123, set())


@pytest.mark.asyncio
async def test_expired_audit_claim_is_not_processing(service_bundle):
    db = service_bundle["database"]
    now = service_bundle["clock"]()
    await db.execute(
        "INSERT INTO audit_logs(correlation_id,guild_id,action,created_at,delivery_status,delivery_attempts) VALUES('old-claim',123,'TEST',?,'PENDING',0)",
        (now,),
    )
    row = await db.fetchone("SELECT id FROM audit_logs WHERE correlation_id='old-claim'")
    await db.execute(
        "INSERT INTO audit_delivery_claims(audit_id,claim_token,claimed_at) VALUES(?,?,?)",
        (row["id"], "old-token", now - 300_001),
    )
    health = await DeliveryCenter(db, service_bundle["settings"], service_bundle["clock"]).health(
        123
    )
    assert health["Auditoria"].get("processando", 0) == 0
    assert health["Auditoria"]["pendente"] >= 1


def test_known_and_unknown_queue_states_are_portuguese():
    assert classify_queue("REJECTED", 0, 0, 1, None) == "rejeitado"
    assert classify_queue("PREPARING", 0, 0, 1, None) == "em preparação"
    assert classify_queue("SEND_FAILED", 0, 0, 1, None) == "envio falhou"
    assert classify_queue("SEND_UNCERTAIN", 0, 0, 1, None) == "envio incerto"
    assert classify_queue("ABSENT", 0, 0, 1, None) == "membro ausente"
    assert classify_queue("NEW_STATUS", 0, 0, 1, None) == "situação a identificar"
