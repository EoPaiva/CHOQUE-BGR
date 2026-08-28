from __future__ import annotations

import asyncio
import sqlite3

from command_center.app import app

from . import test_command_center_api as base_api
from .test_command_center_api import ADMIN_DISCORD_ID, GUILD_ID, _headers

api_client = base_api.api_client

REQUESTER = 9_007_199_254_740_993
PARTICIPANT = 9_007_199_254_740_994


def create_ticket(client, *, guild_id: int = GUILD_ID, ticket_type: str = "OTHER") -> int:
    async def seed() -> int:
        return await app.state.services.tickets.create(
            guild_id,
            REQUESTER,
            ticket_type,
            (
                {"subject": "Acesso", "details": "Detalhes privados", "evidence": "evidencia"}
                if ticket_type == "OTHER"
                else {
                    "details": "Relato privado",
                    "evidence": "prova privada",
                }
            ),
        )

    return client.portal.call(seed)


def test_ticket_queue_and_dossier_are_allowlisted_lossless_and_guild_scoped(api_client):
    client, database_path, _ = api_client
    ticket_id = create_ticket(client)
    foreign_id = create_ticket(client, guild_id=GUILD_ID + 1)

    async def enrich() -> None:
        services = app.state.services
        await services.tickets.bind_room(GUILD_ID, ticket_id, REQUESTER)
        await services.tickets.add_participant(
            GUILD_ID, ticket_id, PARTICIPANT, ADMIN_DISCORD_ID
        )
        await services.tickets.record_transcript(
            GUILD_ID, ticket_id, ADMIN_DISCORD_ID, "minimized", 1, "QA"
        )

    client.portal.call(enrich)
    headers = _headers(ADMIN_DISCORD_ID)
    response = client.get(
        "/v1/tickets?status=ACTIVE&ticket_type=OTHER&claimed=false&limit=10",
        headers=headers,
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert [item["id"] for item in data["items"]] == [ticket_id]
    assert data["items"][0]["requester_id"] == str(REQUESTER)
    assert data["items"][0]["room"]["channel_id"] == str(REQUESTER)
    assert "payload_json" not in response.text

    detail = client.get(f"/v1/tickets/{ticket_id}", headers=headers)
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert body["requester_id"] == str(REQUESTER)
    assert body["room"]["channel_id"] == str(REQUESTER)
    assert body["participants"][0]["discord_id"] == str(PARTICIPANT)
    assert body["transcripts"][0]["message_count"] == 1
    assert body["payload"] == {
        "subject": "Acesso",
        "details": "Detalhes privados",
        "evidence": "evidencia",
    }
    for forbidden in (
        "payload_json",
        "metadata_json",
        "content_sha256",
        "guild_id",
        "request_snapshot_json",
    ):
        assert forbidden not in detail.text
    assert client.get(f"/v1/tickets/{foreign_id}", headers=headers).status_code == 404
    assert client.get("/v1/tickets?status=INVALID", headers=headers).status_code == 422
    assert client.get("/v1/tickets?limit=101", headers=headers).status_code == 422


def test_ticket_queue_rejects_unauthorized_and_operations_resources_are_lossless(api_client):
    client, database_path, _ = api_client
    ticket_id = create_ticket(client)
    with sqlite3.connect(database_path) as db:
        db.execute(
            """
            INSERT INTO discord_resource_registry(
                guild_id, resource_id, resource_type, name, position, active, updated_at
            ) VALUES (?, ?, 'ROLE', 'Cargo grande', 1, 1, 1700000000000)
            """,
            (GUILD_ID, 9_007_199_254_740_995),
        )
        db.commit()
    assert client.get(f"/v1/tickets/{ticket_id}", headers=_headers(8456)).status_code == 403
    operations = client.get("/v1/tickets/operations", headers=_headers(ADMIN_DISCORD_ID))
    assert operations.status_code == 200, operations.text
    resource = next(
        item
        for item in operations.json()["resources"]["roles"]
        if item["resource_id"] == "9007199254740995"
    )
    assert resource["resource_id"] == "9007199254740995"
    assert "payload_json" not in operations.text


def test_generic_ticket_decision_obeys_expected_version_and_reopen_state(service_bundle):
    tickets = service_bundle["tickets"]
    ticket_id = None

    async def scenario():
        nonlocal ticket_id
        ticket_id = await tickets.create(
            GUILD_ID,
            7005,
            "OTHER",
            {"subject": "Versão", "details": "Controle concorrente."},
        )
        await tickets.set_priority(GUILD_ID, ticket_id, 9001, "HIGH")
        try:
            await tickets.decide(
                GUILD_ID,
                ticket_id,
                9001,
                approved=True,
                reason="Aprovado.",
                expected_version=1,
            )
        except Exception as exc:
            assert "atualizado" in str(exc)
        await tickets.bind_room(GUILD_ID, ticket_id, 80050)
        await tickets.close_by_request(GUILD_ID, ticket_id, 7005, "Resolvido.")
        await tickets.mark_room_archived(GUILD_ID, ticket_id, 9001)
        reopened = await tickets.reopen(GUILD_ID, ticket_id, 9001, "Nova evidência.")
        assert reopened["status"] == "IN_REVIEW"
        approved = await tickets.create(
            GUILD_ID,
            7006,
            "OTHER",
            {"subject": "Aprovado", "details": "Não reabrir."},
        )
        await tickets.bind_room(GUILD_ID, approved, 80051)
        await tickets.decide(GUILD_ID, approved, 9001, approved=True, reason="Aprovado.")
        await tickets.mark_room_closed(GUILD_ID, approved, 9001, "Finalizado.")
        await tickets.mark_room_archived(GUILD_ID, approved, 9001)
        try:
            await tickets.reopen(GUILD_ID, approved, 9001, "Tentar reabrir.")
        except Exception as exc:
            assert "Somente" in str(exc)
        else:
            raise AssertionError("ticket aprovado não deveria reabrir")

    asyncio.run(scenario())
