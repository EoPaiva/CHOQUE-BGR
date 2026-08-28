from __future__ import annotations

import asyncio
import json
import sqlite3
import time

import pytest

from command_center.app import app

from . import test_command_center_api as base_api
from .test_command_center_api import (
    ADMIN_DISCORD_ID,
    GUILD_ID,
    INSTRUCTOR_DISCORD_ID,
    MEMBER_DISCORD_ID,
    _headers,
    _signed_headers,
)

api_client = base_api.api_client
REQUESTER = 1541908574463070311


def create_transfer(client, guild_id=GUILD_ID):
    async def seed():
        services = app.state.services
        await services.settings.set(guild_id, "transfer_max_rank_level", 2, ADMIN_DISCORD_ID)
        return await services.tickets.create(
            guild_id,
            REQUESTER,
            "TRANSFER",
            {
                "mta_nick": "Transferido_Teste",
                "character_id": "99",
                "origin_organization": "Polícia Militar",
                "origin_rank": "Cabo",
                "motivation": "Mudança de unidade.",
            },
        )

    return client.portal.call(seed)


def decision(version=1, approved=True, rank=None):
    result = {
        "expected_version": version,
        "approved": approved,
        "reason": "Documentação analisada.",
    }
    if rank is not None:
        result["approved_rank_id"] = rank
    return result


def set_reviewer_permissions(path, *, transfer, registration):
    with sqlite3.connect(path) as db:
        profile = db.execute("SELECT id FROM access_profiles WHERE code='INSTRUTOR'").fetchone()[0]
        for permission, allowed in (
            ("ticket.review", transfer),
            ("recruitment.review", registration),
        ):
            db.execute(
                """INSERT OR REPLACE INTO access_profile_permissions
                (access_profile_id, permission, effect, created_at, updated_at)
                VALUES (?, ?, ?, 1, 1)""",
                (profile, permission, "GRANT" if allowed else "DENY"),
            )


def test_transfer_minimal_contract_and_guild_boundary(api_client):
    client, path, _ = api_client
    ticket = create_transfer(client)
    foreign = create_transfer(client, GUILD_ID + 1)
    headers = _headers(ADMIN_DISCORD_ID)
    response = client.get("/v1/transfers", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert [row["ticket_id"] for row in data["items"]] == [ticket]
    assert data["has_more"] is False
    detail = client.get(f"/v1/transfers/{ticket}", headers=headers)
    assert detail.status_code == 200
    row = detail.json()
    assert row["requester_id"] == str(REQUESTER)
    assert row["protocol"] == f"TRF-{GUILD_ID}-{ticket:06d}"
    assert row["origin_rank"] == "Cabo" and row["origin_organization"] == "Polícia Militar"
    assert row["registration"] is None
    assert [rank["level"] for rank in row["rank_options"]] == [1, 2]
    assert [event["event_type"] for event in row["history"]] == ["SUBMITTED"]
    for forbidden in (
        "payload_json",
        "request_snapshot_json",
        "metadata_json",
        "discord_role_id",
        "guild_id",
        "member_application_id",
    ):
        assert forbidden not in detail.text
    assert client.get(f"/v1/transfers/{foreign}", headers=headers).status_code == 404
    assert client.get("/v1/transfers?limit=101", headers=headers).status_code == 422
    assert client.get("/v1/transfers?status=INVALID", headers=headers).status_code == 422
    assert client.get("/v1/transfers", headers=_headers(MEMBER_DISCORD_ID)).status_code == 403
    # Keep the command role but remove both permissions explicitly.
    set_reviewer_permissions(path, transfer=False, registration=False)
    assert client.get("/v1/transfers", headers=_headers(INSTRUCTOR_DISCORD_ID)).status_code == 403
    with sqlite3.connect(path) as db:
        db.execute("UPDATE transfer_cases SET status='REJECTED' WHERE ticket_id=?", (ticket,))
    assert client.get("/v1/transfers", headers=headers).json()["items"] == []
    assert len(client.get("/v1/transfers?status=ALL", headers=headers).json()["items"]) == 1


def test_transfer_permissions_are_separate_and_foreign_mutations_are_hidden(api_client):
    client, path, seeded = api_client
    ticket = create_transfer(client)
    foreign = create_transfer(client, GUILD_ID + 1)
    headers = _headers(INSTRUCTOR_DISCORD_ID)
    set_reviewer_permissions(path, transfer=False, registration=True)
    assert client.get("/v1/transfers", headers=headers).status_code == 200
    assert client.get(f"/v1/transfers/{ticket}", headers=headers).json()["rank_options"] == []
    assert (
        client.post(
            f"/v1/transfers/{ticket}/decision",
            headers=headers,
            json=decision(rank=seeded["soldier_rank"]),
        ).status_code
        == 403
    )
    set_reviewer_permissions(path, transfer=True, registration=False)
    assert (
        client.post(
            f"/v1/transfers/{ticket}/decision",
            headers=headers,
            json=decision(rank=seeded["soldier_rank"]),
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/v1/transfers/{ticket}/registration-decision", headers=headers, json=decision(2)
        ).status_code
        == 403
    )
    set_reviewer_permissions(path, transfer=False, registration=True)
    assert (
        client.post(
            f"/v1/transfers/{ticket}/registration-decision", headers=headers, json=decision(2)
        ).status_code
        == 200
    )
    for stage in ("decision", "registration-decision"):
        assert (
            client.post(
                f"/v1/transfers/{foreign}/{stage}",
                headers=_headers(ADMIN_DISCORD_ID),
                json=decision(),
            ).status_code
            == 404
        )


def test_transfer_registration_binding_checked_again_inside_transaction(api_client):
    from choque.errors import ConflictError

    client, path, seeded = api_client
    ticket = create_transfer(client)
    assert (
        client.post(
            f"/v1/transfers/{ticket}/decision",
            headers=_headers(ADMIN_DISCORD_ID),
            json=decision(rank=seeded["soldier_rank"]),
        ).status_code
        == 200
    )
    with sqlite3.connect(path) as db:
        application = db.execute(
            "SELECT member_application_id FROM transfer_cases WHERE ticket_id=?", (ticket,)
        ).fetchone()[0]
        # Simulate a previous round's application becoming detached before commit.
        db.execute(
            "UPDATE transfer_cases SET status='PENDING', member_application_id=NULL, version=version+1 WHERE ticket_id=?",
            (ticket,),
        )

    async def stale_application():
        await app.state.services.members.review_application(
            application,
            ADMIN_DISCORD_ID,
            True,
            "Revisão antiga.",
            "Transferido_Teste",
            transfer_ticket_id=ticket,
            expected_transfer_version=2,
            expected_guild_id=GUILD_ID,
        )

    with pytest.raises(ConflictError, match="protocolo mudou"):
        client.portal.call(stale_application)
    with sqlite3.connect(path) as db:
        assert (
            db.execute(
                "SELECT status FROM member_applications WHERE id=?", (application,)
            ).fetchone()[0]
            == "PENDING"
        )
        assert (
            db.execute("SELECT COUNT(*) FROM members WHERE discord_id=?", (REQUESTER,)).fetchone()[
                0
            ]
            == 0
        )
    detail = client.get(f"/v1/transfers/{ticket}", headers=_headers(ADMIN_DISCORD_ID)).json()
    assert detail["registration"] is None


def test_two_explicit_decisions_pin_rank_and_reject_replay(api_client):
    client, path, seeded = api_client
    ticket = create_transfer(client)
    headers = _headers(ADMIN_DISCORD_ID)
    url = f"/v1/transfers/{ticket}"
    assert (
        client.post(url + "/registration-decision", headers=headers, json=decision()).status_code
        == 409
    )
    assert client.post(url + "/decision", headers=headers, json=decision()).status_code == 422
    with sqlite3.connect(path) as db:
        high = db.execute("SELECT id FROM ranks WHERE level=100").fetchone()[0]
    assert (
        client.post(url + "/decision", headers=headers, json=decision(rank=high)).status_code == 422
    )
    assert (
        client.post(
            url + "/decision", headers=headers, json=decision(rank=seeded["soldier_rank"])
        ).status_code
        == 200
    )
    row = client.get(url, headers=headers).json()
    assert row["status"] == "APPROVED" and row["registration"]["status"] == "PENDING"
    with sqlite3.connect(path) as db:
        assert (
            db.execute("SELECT COUNT(*) FROM members WHERE discord_id=?", (REQUESTER,)).fetchone()[
                0
            ]
            == 0
        )
        application = db.execute(
            "SELECT member_application_id FROM transfer_cases WHERE ticket_id=?", (ticket,)
        ).fetchone()[0]
    # Generic Inbox must never skip the versioned dossier for either decision.
    for kind, item in (("SERVICE_TICKET", ticket), ("MEMBER_APPLICATION", application)):
        assert (
            client.post(
                f"/v1/inbox/{kind}/{item}/decision",
                headers=headers,
                json={"approved": True, "reason": "Analisado."},
            ).status_code
            == 422
        )
    registration = decision(row["version"])
    assert (
        client.post(
            url + "/registration-decision",
            headers=headers,
            json={**registration, "approved_rank_id": high},
        ).status_code
        == 422
    )
    assert (
        client.post(url + "/registration-decision", headers=headers, json=decision(1)).status_code
        == 409
    )
    assert (
        client.post(url + "/registration-decision", headers=headers, json=registration).status_code
        == 200
    )
    assert (
        client.post(url + "/registration-decision", headers=headers, json=registration).status_code
        == 409
    )
    row = client.get(url, headers=headers).json()
    assert row["status"] == "APPLIED"
    assert [event["event_type"] for event in row["history"]] == ["SUBMITTED", "APPROVED", "APPLIED"]
    with sqlite3.connect(path) as db:
        assert (
            db.execute("SELECT rank_id FROM members WHERE discord_id=?", (REQUESTER,)).fetchone()[0]
            == seeded["soldier_rank"]
        )
        assert (
            db.execute(
                "SELECT COUNT(*) FROM web_action_outbox WHERE target_discord_id=?", (REQUESTER,)
            ).fetchone()[0]
            == 1
        )


def test_transfer_reopened_form_requires_current_version(api_client):
    client, _, seeded = api_client
    ticket = create_transfer(client)

    async def reopen():
        tickets = app.state.services.tickets
        await tickets.bind_room(GUILD_ID, ticket, 81200)
        await tickets.close_by_request(GUILD_ID, ticket, REQUESTER, "Desistência registrada.")
        await tickets.mark_room_archived(GUILD_ID, ticket, ADMIN_DISCORD_ID)
        await tickets.reopen(GUILD_ID, ticket, ADMIN_DISCORD_ID, "Nova documentação.")

    client.portal.call(reopen)
    url = f"/v1/transfers/{ticket}"
    headers = _headers(ADMIN_DISCORD_ID)
    assert (
        client.post(
            url + "/decision", headers=headers, json=decision(rank=seeded["soldier_rank"])
        ).status_code
        == 409
    )
    row = client.get(url, headers=headers).json()
    assert row["status"] == "PENDING" and row["registration"] is None
    assert (
        client.post(
            url + "/decision",
            headers=headers,
            json=decision(row["version"], rank=seeded["soldier_rank"]),
        ).status_code
        == 200
    )


@pytest.mark.parametrize("stage", ["decision", "registration-decision"])
def test_transfer_mutations_require_recent_signed_session_and_reject_nonce_replay(
    api_client, stage
):
    client, _, seeded = api_client
    ticket = create_transfer(client)
    if stage == "registration-decision":
        assert (
            client.post(
                f"/v1/transfers/{ticket}/decision",
                headers=_headers(ADMIN_DISCORD_ID),
                json=decision(rank=seeded["soldier_rank"]),
            ).status_code
            == 200
        )
    url = f"/v1/transfers/{ticket}/{stage}"
    payload = decision(2 if stage == "registration-decision" else 1, approved=False)
    body = json.dumps(payload)
    old = _signed_headers(
        "POST", url, discord_id=ADMIN_DISCORD_ID, body=body, issued_at=int(time.time()) - 3600
    )
    old["Content-Type"] = "application/json"
    assert client.post(url, headers=old, content=body).status_code == 401
    headers = _signed_headers("POST", url, discord_id=ADMIN_DISCORD_ID, body=body)
    headers["Content-Type"] = "application/json"
    assert client.post(url, headers=headers, content=body).status_code == 200
    assert client.post(url, headers=headers, content=body).status_code == 401


def test_transfer_registration_rollback_and_concurrent_decisions(api_client, monkeypatch):
    client, path, seeded = api_client
    ticket = create_transfer(client)
    headers = _headers(ADMIN_DISCORD_ID)
    url = f"/v1/transfers/{ticket}"
    assert (
        client.post(
            url + "/decision", headers=headers, json=decision(rank=seeded["soldier_rank"])
        ).status_code
        == 200
    )
    audit = app.state.services.members.audit
    original = audit.record

    async def fail_late(guild_id, action, **kwargs):
        if action == "MEMBER_APPLICATION_REVIEWED":
            raise RuntimeError("synthetic audit failure")
        return await original(guild_id, action, **kwargs)

    with monkeypatch.context() as scoped:
        scoped.setattr(audit, "record", fail_late)
        with pytest.raises(RuntimeError, match="synthetic audit failure"):
            client.post(url + "/registration-decision", headers=headers, json=decision(2))
    with sqlite3.connect(path) as db:
        assert (
            db.execute("SELECT status FROM transfer_cases WHERE ticket_id=?", (ticket,)).fetchone()[
                0
            ]
            == "APPROVED"
        )
        assert (
            db.execute("SELECT COUNT(*) FROM members WHERE discord_id=?", (REQUESTER,)).fetchone()[
                0
            ]
            == 0
        )
        assert (
            db.execute(
                "SELECT COUNT(*) FROM web_action_outbox WHERE target_discord_id=?", (REQUESTER,)
            ).fetchone()[0]
            == 0
        )

    async def race():
        return await asyncio.gather(
            *[
                asyncio.to_thread(
                    client.post,
                    url + "/registration-decision",
                    headers=headers,
                    json=decision(2, approved=approved),
                )
                for approved in (True, False)
            ]
        )

    results = asyncio.run(race())
    assert sorted(result.status_code for result in results) == [200, 409]
