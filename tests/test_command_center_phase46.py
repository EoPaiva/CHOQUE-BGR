from __future__ import annotations

import json
import sqlite3

from . import test_command_center_api as base_api
from .test_command_center_api import (
    ADMIN_DISCORD_ID,
    GUILD_ID,
    MEMBER_DISCORD_ID,
    _headers,
)

api_client = base_api.api_client


def test_discipline_web_decisions_are_versioned_audited_and_queued(api_client):
    client, database_path, seeded = api_client
    now = 1_700_000_000_000
    with sqlite3.connect(database_path) as connection:
        punishment_id = connection.execute(
            """
            INSERT INTO punishments(
                guild_id, member_id, discord_id, punishment_type, warning_type,
                severity, reason, starts_at, status, created_by, created_at
            ) VALUES (?, ?, ?, 'WARNING', 'LEVE', 'LEVE', 'Registro inicial', ?,
                      'ACTIVE', ?, ?)
            """,
            (GUILD_ID, seeded["member_id"], MEMBER_DISCORD_ID, now, ADMIN_DISCORD_ID, now),
        ).lastrowid
        connection.commit()

    response = client.post(
        f"/v1/discipline/measures/{punishment_id}/fulfill",
        headers=_headers(ADMIN_DISCORD_ID),
        json={"expected_version": 1, "reason": "Revisão administrativa concluída"},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "FULFILLED"
    assert payload["version"] == 2
    assert payload["discord_id"] == str(MEMBER_DISCORD_ID)
    assert payload["sync_status"] == "PENDING"

    stale = client.post(
        f"/v1/discipline/measures/{punishment_id}/fulfill",
        headers=_headers(ADMIN_DISCORD_ID),
        json={"expected_version": 1, "reason": "Tentativa repetida"},
    )
    assert stale.status_code == 409

    with sqlite3.connect(database_path) as connection:
        outbox = connection.execute(
            """
            SELECT action_type, target_discord_id, payload_json, status
            FROM web_action_outbox WHERE correlation_id LIKE 'discipline-adv-refresh-%'
            ORDER BY id DESC LIMIT 1
            """
        ).fetchone()
    assert outbox[0] == "PANEL_REFRESH"
    assert outbox[1] is None
    assert json.loads(outbox[2])["panel"] == "DISCIPLINE_ADV"
    assert outbox[3] == "PENDING"


def test_training_web_decision_is_manager_only_and_exposes_safe_pending_projection(api_client):
    client, database_path, seeded = api_client
    now = 1_700_000_000_000
    with sqlite3.connect(database_path) as connection:
        course_id = connection.execute(
            """
            INSERT INTO course_catalog(
                guild_id, internal_code, name, description, course_role_id,
                course_role_name, passing_score, source_channel_id, source_message_id,
                source_content_sha256, active, created_at, updated_at, enrollment_status
            ) VALUES (?, 'phase46', 'Curso Fase 46', 'Descrição pública', 946001,
                      'Curso Fase 46', 70, 946002, 946003, ?, 1, ?, ?, 'OPEN')
            """,
            (GUILD_ID, "a" * 64, now, now),
        ).lastrowid
        application_id = connection.execute(
            """
            INSERT INTO course_applications(
                guild_id, course_id, member_id, discord_id, eligibility_json, submitted_at
            ) VALUES (?, ?, ?, ?, '{}', ?)
            """,
            (GUILD_ID, course_id, seeded["member_id"], MEMBER_DISCORD_ID, now),
        ).lastrowid
        connection.commit()

    overview = client.get("/v1/trainings", headers=_headers(ADMIN_DISCORD_ID))
    assert overview.status_code == 200, overview.text
    application = overview.json()["applications"][0]
    assert application == {
        "id": application_id,
        "discord_id": str(MEMBER_DISCORD_ID),
        "mta_nick": "Membro_Teste",
        "course_id": course_id,
        "course_name": "Curso Fase 46",
        "status": "PENDING",
        "submitted_at": now,
        "version": 1,
    }
    assert "eligibility_json" not in overview.text

    denied = client.post(
        f"/v1/trainings/applications/{application_id}/decision",
        headers=_headers(MEMBER_DISCORD_ID),
        json={"approved": True, "expected_version": 1, "reason": "Sem autorização"},
    )
    assert denied.status_code == 403

    decided = client.post(
        f"/v1/trainings/applications/{application_id}/decision",
        headers=_headers(ADMIN_DISCORD_ID),
        json={"approved": True, "expected_version": 1, "reason": "Requisitos conferidos"},
    )
    assert decided.status_code == 200, decided.text
    assert decided.json()["status"] == "APPROVED"
    replay = client.post(
        f"/v1/trainings/applications/{application_id}/decision",
        headers=_headers(ADMIN_DISCORD_ID),
        json={"approved": False, "expected_version": 1, "reason": "Tentativa repetida"},
    )
    assert replay.status_code == 409
