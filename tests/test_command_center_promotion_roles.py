from __future__ import annotations

import asyncio
import sqlite3

import httpx
import pytest

from choque.promotion_policy import DEFAULT_PROGRESSION, HIGH_COMMAND_BYPASS_ROLE_ID

from .test_command_center_api import (
    ADMIN_DISCORD_ID,
    GUILD_ID,
    MEMBER_DISCORD_ID,
    _headers,
    api_client,  # noqa: F401 - reuse the isolated API/database fixture
)

COURSE_ROLE_ID = DEFAULT_PROGRESSION[0].required_course_role_id


@pytest.fixture
def promotion_client(api_client):  # noqa: F811 - pytest resolves the imported fixture
    client, path, seeded = api_client
    client.portal.call(
        client.app.state.services.career.ensure_default_progression, GUILD_ID, ADMIN_DISCORD_ID
    )
    # The actual default Recruta -> Soldado rule requires eight validated hours.
    now = 1_700_000_000_000
    with sqlite3.connect(path) as connection:
        connection.execute(
            """
            INSERT INTO shifts(
                guild_id, member_id, status, started_at, ended_at, closed_at,
                end_reason, created_by, created_at, gross_duration_ms,
                patrol_duration_ms, validation_status, automatic_validation_status,
                validation_source, validated_at
            ) VALUES (?, ?, 'CLOSED', ?, ?, ?, 'TEST', ?, ?, ?, ?, 'VALID',
                      'VALID', 'AUTO', ?)
            """,
            (
                GUILD_ID,
                seeded["member_id"],
                now - 28_800_000,
                now,
                now,
                ADMIN_DISCORD_ID,
                now - 28_800_000,
                28_800_000,
                28_800_000,
                now,
            ),
        )
    return client, path, seeded


def _mock_discord(monkeypatch: pytest.MonkeyPatch, handler):
    real_client = httpx.AsyncClient
    monkeypatch.setenv("DISCORD_TOKEN", "test-discord-token")
    monkeypatch.setattr(
        "command_center.services.httpx.AsyncClient",
        lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs),
    )


def _promote(client, seeded, *, extra_body=None, extra_headers=None):
    return client.post(
        f"/v1/members/{MEMBER_DISCORD_ID}/rank",
        headers={**_headers(ADMIN_DISCORD_ID), **(extra_headers or {})},
        json={
            "target_rank_id": seeded["soldier_rank"],
            "action": "PROMOTION",
            "reason": "Requisitos verificados na Web",
            **(extra_body or {}),
        },
    )


def _assert_no_promotion(path):
    with sqlite3.connect(path) as connection:
        assert (
            connection.execute(
                "SELECT r.name FROM members m JOIN ranks r ON r.id=m.rank_id "
                "WHERE m.guild_id=? AND m.discord_id=?",
                (GUILD_ID, MEMBER_DISCORD_ID),
            ).fetchone()[0]
            == "Recruta"
        )
        assert connection.execute("SELECT COUNT(*) FROM personnel_actions").fetchone()[0] == 0
        assert (
            connection.execute(
                "SELECT COUNT(*) FROM web_action_outbox WHERE action_type='RANK_SYNC'"
            ).fetchone()[0]
            == 0
        )


@pytest.mark.parametrize(
    ("member_roles", "actor_roles", "expected_status", "bypass"),
    [
        ([str(COURSE_ROLE_ID)], [], 200, False),
        ([], [], 409, False),
        ([str(COURSE_ROLE_ID + 1)], [], 409, False),
        ([], [str(HIGH_COMMAND_BYPASS_ROLE_ID)], 200, True),
    ],
)
def test_web_promotion_uses_current_discord_roles(
    promotion_client, monkeypatch, member_roles, actor_roles, expected_status, bypass
):
    client, path, seeded = promotion_client
    calls = []

    def handler(request):
        assert request.url.host == "discord.com"
        assert request.headers["authorization"] == "Bot test-discord-token"
        calls.append(request.url.path)
        member_id = int(request.url.path.rsplit("/", 1)[-1])
        roles = actor_roles if member_id == ADMIN_DISCORD_ID else member_roles
        return httpx.Response(200, json={"user": {"id": str(member_id)}, "roles": roles})

    _mock_discord(monkeypatch, handler)
    response = _promote(client, seeded)
    assert response.status_code == expected_status
    assert set(calls) == {
        f"/api/v10/guilds/{GUILD_ID}/members/{ADMIN_DISCORD_ID}",
        f"/api/v10/guilds/{GUILD_ID}/members/{MEMBER_DISCORD_ID}",
    }
    if expected_status == 200:
        result = response.json()["result"]
        assert result["high_command_bypass"] is bypass
        assert result["promotion_requirements"]["course_verification_source"] == "DISCORD_ROLE"
        with sqlite3.connect(path) as connection:
            assert connection.execute(
                "SELECT COUNT(*) FROM audit_logs WHERE action='PROMOTION_HIGH_COMMAND_BYPASS'"
            ).fetchone()[0] == int(bypass)
    else:
        assert "curso" in response.json()["detail"].lower()
        _assert_no_promotion(path)


@pytest.mark.parametrize(
    "failure",
    [
        "missing_token",
        "timeout",
        "rate_limit",
        "not_found",
        "invalid_identity",
        "invalid_roles",
        "invalid_json",
    ],
)
def test_web_promotion_fails_closed_when_current_roles_unavailable(
    promotion_client, monkeypatch, failure
):
    client, path, seeded = promotion_client

    def handler(request):
        member_id = request.url.path.rsplit("/", 1)[-1]
        if failure == "timeout":
            raise httpx.ReadTimeout("simulated timeout", request=request)
        if failure == "rate_limit":
            return httpx.Response(429)
        if failure == "not_found":
            return httpx.Response(404)
        if failure == "invalid_json":
            return httpx.Response(200, content=b"not-json")
        return httpx.Response(
            200,
            json={
                "user": {"id": "99999" if failure == "invalid_identity" else member_id},
                "roles": [True] if failure == "invalid_roles" else [str(COURSE_ROLE_ID)],
            },
        )

    _mock_discord(monkeypatch, handler)
    if failure == "missing_token":
        monkeypatch.delenv("DISCORD_TOKEN", raising=False)
        monkeypatch.delenv("TOKEN", raising=False)
    response = _promote(client, seeded)
    assert response.status_code == (403 if failure == "not_found" else 503)
    if response.status_code == 503:
        assert "verificar os cargos atuais" in response.json()["detail"]
    _assert_no_promotion(path)


def test_web_promotion_rejects_body_roles_and_ignores_header_roles(promotion_client, monkeypatch):
    client, path, seeded = promotion_client

    def handler(request):
        return httpx.Response(
            200,
            json={
                "user": {"id": request.url.path.rsplit("/", 1)[-1]},
                "roles": [],
            },
        )

    _mock_discord(monkeypatch, handler)
    assert (
        _promote(
            client,
            seeded,
            extra_body={
                "actor_role_ids": [HIGH_COMMAND_BYPASS_ROLE_ID],
                "member_role_ids": [COURSE_ROLE_ID],
            },
        ).status_code
        == 422
    )
    assert (
        _promote(
            client,
            seeded,
            extra_headers={
                "X-Actor-Role-IDs": str(HIGH_COMMAND_BYPASS_ROLE_ID),
                "X-Member-Role-IDs": str(COURSE_ROLE_ID),
            },
        ).status_code
        == 409
    )
    _assert_no_promotion(path)


def test_web_promotion_bounds_total_lookup_time_and_cancels_requests(promotion_client, monkeypatch):
    client, path, seeded = promotion_client
    cancelled = []
    timeouts = []
    real_timeout = asyncio.timeout

    def fast_timeout(delay):
        timeouts.append(delay)
        return real_timeout(0.01)

    async def blocked_roles(self, guild_id, discord_id):
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.append(discord_id)

    monkeypatch.setattr("command_center.app.asyncio.timeout", fast_timeout)
    monkeypatch.setattr(
        "command_center.services.CommandCenterServices.current_discord_role_ids", blocked_roles
    )
    response = _promote(client, seeded)
    assert response.status_code == 503
    assert timeouts == [10]
    assert set(cancelled) == {ADMIN_DISCORD_ID, MEMBER_DISCORD_ID}
    _assert_no_promotion(path)


def test_web_demotion_does_not_require_discord_roles(promotion_client, monkeypatch):
    client, path, seeded = promotion_client
    with sqlite3.connect(path) as connection:
        recruit_rank = connection.execute(
            "SELECT rank_id FROM members WHERE guild_id=? AND discord_id=?",
            (GUILD_ID, MEMBER_DISCORD_ID),
        ).fetchone()[0]
        connection.execute(
            "UPDATE members SET rank_id=? WHERE guild_id=? AND discord_id=?",
            (seeded["soldier_rank"], GUILD_ID, MEMBER_DISCORD_ID),
        )

    def handler(request):
        pytest.fail("Demotion must not query Discord")

    _mock_discord(monkeypatch, handler)
    response = client.post(
        f"/v1/members/{MEMBER_DISCORD_ID}/rank",
        headers=_headers(ADMIN_DISCORD_ID),
        json={"target_rank_id": recruit_rank, "action": "DEMOTION", "reason": "Rebaixamento QA"},
    )
    assert response.status_code == 200
    assert response.json()["result"]["to_rank_name"] == "Recruta"
