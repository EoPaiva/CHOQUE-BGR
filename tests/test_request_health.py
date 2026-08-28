from command_center.health import BOT_SIGNAL_MAX_AGE_MS, request_health

from .conftest import GUILD_ID


def test_health_does_not_treat_initialization_as_a_bot_measurement():
    snapshot = {
        "components": [
            {
                "component_key": "BOT_GATEWAY",
                "last_signal_at": 100,
                "created_at": 100,
                "detected_state": "OPERACIONAL",
            }
        ]
    }
    result = request_health(snapshot, 100)
    assert result["components"][0]["state"] == "UNKNOWN"
    assert result["components"][0]["observed_at"] is None


def test_health_expires_old_signals_and_ignores_manual_overrides():
    snapshot = {
        "components": [
            {
                "component_key": "BOT_GATEWAY",
                "last_signal_at": 200,
                "created_at": 100,
                "detected_state": "INDISPONIVEL",
                "state": "OPERACIONAL",
            }
        ]
    }
    assert request_health(snapshot, 201)["components"][0]["state"] == "INDISPONIVEL"
    assert (
        request_health(snapshot, 200 + BOT_SIGNAL_MAX_AGE_MS + 1)["components"][0]["state"]
        == "UNKNOWN"
    )
    assert request_health(snapshot, 199)["components"][0]["state"] == "UNKNOWN"


async def test_inbox_count_is_uncapped_and_guild_scoped(service_bundle):
    db, operations = service_bundle["database"], service_bundle["operations"]
    async with db.transaction() as connection:
        await connection.executemany(
            "INSERT INTO member_applications(guild_id,discord_id,mta_nick,status,submitted_at) VALUES (?,?,?,'PENDING',?)",
            [(GUILD_ID, 9000 + index, "test", index + 1) for index in range(140)]
            + [(GUILD_ID + 1, 12345, "other guild", 500)],
        )
    summary = await operations.administrative_inbox_summary(GUILD_ID)
    assert summary["total"] == 140
    assert summary["counts"]["MEMBER_APPLICATION"] == 140
    assert len(await operations.administrative_inbox(GUILD_ID)) == 100
