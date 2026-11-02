import pytest

from scripts.ticket_role_access_rollout import acl, normalized, targets


def test_ticket_acl_allows_only_staff_bot_and_open_requester():
    rules = acl(100, 200, 300, 400)
    assert {(r["id"], r["type"]) for r in rules} == {("100", 0), ("200", 0), ("300", 1), ("400", 1)}
    assert int(rules[0]["deny"]) & 1024
    assert all(int(r["allow"]) & 1024 for r in rules[1:])
    assert normalized(rules) == normalized(list(reversed(rules)))


def test_reconciliation_includes_existing_rooms_and_preserves_closed_retention():
    config = {
        "ticket_active_category_id": 10,
        "ticket_archive_category_id": 11,
        "ticket_transcript_channel_id": 12,
    }
    rooms = [
        {"channel_id": 20, "requester_id": 400, "status": "OPEN"},
        {"channel_id": 21, "requester_id": 401, "status": "ARCHIVED"},
        {"channel_id": 99, "requester_id": 402, "status": "CLOSED"},
    ]
    channels = {cid: {"type": 0 if cid in (12, 20, 21) else 4} for cid in (10, 11, 12, 20, 21)}
    plan = targets(100, 200, 300, config, rooms, channels)
    assert set(plan) == {10, 11, 12, 20, 21}
    assert any(r["id"] == "400" for r in plan[20])
    assert not any(r["id"] == "401" for r in plan[21])
    assert {r["id"] for r in plan[12]} == {"100", "200", "300"}


def test_missing_ticket_resource_blocks_rollout():
    with pytest.raises(RuntimeError, match="Missing ticket resource"):
        targets(100, 200, 300, {}, [], {})


def test_shared_category_is_rejected_before_changing_unrelated_channels():
    config = {
        "ticket_active_category_id": 10,
        "ticket_archive_category_id": 11,
        "ticket_transcript_channel_id": 12,
    }
    channels = {
        10: {"type": 4},
        11: {"type": 4},
        12: {"type": 0},
        99: {"type": 0, "parent_id": "10"},
    }
    with pytest.raises(RuntimeError, match="unrelated"):
        targets(100, 200, 300, config, [], channels)


def test_staff_panel_is_included_but_public_shared_panel_is_rejected():
    config = {
        "ticket_active_category_id": 10,
        "ticket_archive_category_id": 11,
        "ticket_transcript_channel_id": 12,
        "_staff_panel_ids": [13],
    }
    channels = {10: {"type": 4}, 11: {"type": 4}, 12: {"type": 0}, 13: {"type": 0}}
    assert 13 in targets(100, 200, 300, config, [], channels)
    config["_other_panel_ids"] = [13]
    with pytest.raises(RuntimeError, match="shares"):
        targets(100, 200, 300, config, [], channels)


def test_unknown_non_ticket_panel_sharing_channel_is_also_rejected():
    config = {
        "ticket_active_category_id": 10,
        "ticket_archive_category_id": 11,
        "ticket_transcript_channel_id": 12,
        "_staff_panel_ids": [13],
        "_other_panel_ids": [13],
    }
    channels = {10: {"type": 4}, 11: {"type": 4}, 12: {"type": 0}, 13: {"type": 0}}
    with pytest.raises(RuntimeError, match="shares"):
        targets(100, 200, 300, config, [], channels)


def test_explicit_safe_launcher_mode_preserves_shared_channel_acl():
    config = {
        "ticket_active_category_id": 10,
        "ticket_archive_category_id": 11,
        "ticket_transcript_channel_id": 12,
        "_staff_panel_ids": [13],
        "_other_panel_ids": [13],
    }
    channels = {10: {"type": 4}, 11: {"type": 4}, 12: {"type": 0}, 13: {"type": 0}}
    plan = targets(100, 200, 300, config, [], channels, preserve_shared=True)
    assert set(plan) == {10, 11, 12}


def test_shared_launcher_cannot_also_be_private_transcript_resource():
    config = {
        "ticket_active_category_id": 10,
        "ticket_archive_category_id": 11,
        "ticket_transcript_channel_id": 12,
        "_staff_panel_ids": [12],
        "_other_panel_ids": [12],
    }
    channels = {10: {"type": 4}, 11: {"type": 4}, 12: {"type": 0}}
    with pytest.raises(RuntimeError, match="collides"):
        targets(100, 200, 300, config, [], channels, preserve_shared=True)


async def test_existing_shared_message_is_sanitized_and_verified(service_bundle):
    from types import SimpleNamespace

    from choque.config import Branding
    from scripts.ticket_role_access_rollout import sanitize_shared_launchers

    await service_bundle["settings"].set(123, "ticket_role_exclusive", True, 456)
    config = SimpleNamespace(
        database_path=service_bundle["database"].path,
        legacy_database_path=None,
        default_guild_id=123,
        branding=Branding(),
    )
    message = {
        "author": {"id": "300"},
        "content": "",
        "embeds": [{"title": "Legacy counts"}],
        "components": [{"type": 1, "components": []}],
    }

    class Rest:
        def __init__(self):
            self.patches = 0

        async def request(self, method, path, data=None, **kwargs):
            if method == "PATCH":
                self.patches += 1
                message["embeds"] = data["embeds"]
                message["content"] = data["content"]
            return dict(message)

    rest = Rest()
    values = {
        "_other_panel_ids": [13],
        "_staff_panel_messages": [{"channel_id": 13, "message_id": 14}],
    }
    with pytest.raises(RuntimeError, match="verification failed"):
        await sanitize_shared_launchers(config, rest, 300, values, apply=False)
    await sanitize_shared_launchers(config, rest, 300, values, apply=True)
    assert rest.patches == 1
    await sanitize_shared_launchers(config, rest, 300, values, apply=False)
    assert rest.patches == 1


def test_explicit_room_acls_preserve_shared_category_and_unrelated_children():
    config = {
        "ticket_active_category_id": 10,
        "ticket_archive_category_id": 11,
        "ticket_transcript_channel_id": 12,
    }
    rooms = [{"channel_id": 20, "requester_id": 400, "status": "OPEN"}]
    channels = {
        10: {"type": 4},
        11: {"type": 4},
        12: {"type": 0},
        20: {"type": 0, "parent_id": "10"},
        99: {"type": 0, "parent_id": "10"},
    }
    plan = targets(100, 200, 300, config, rooms, channels, preserve_shared_categories=True)
    assert set(plan) == {11, 12, 20}
    assert 10 not in plan and 99 not in plan
    assert any(v["id"] == "400" for v in plan[20])
    assert any(v["id"] == "200" for v in plan[20])


async def test_only_unknown_message_404_can_be_treated_as_already_absent():
    from types import SimpleNamespace

    from scripts.ticket_role_access_rollout import Rest

    class Response:
        status = 404
        code = 10008

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def json(self):
            return {"code": self.code}

    response = Response()
    rest = Rest(SimpleNamespace(request=lambda *args, **kwargs: response))
    assert await rest.request("GET", "/channels/1/messages/2", allow_missing_message=True) is None
    response.code = 10003
    with pytest.raises(RuntimeError, match="HTTP 404"):
        await rest.request("GET", "/channels/1/messages/2", allow_missing_message=True)
    response.status = 403
    response.code = 10008
    with pytest.raises(RuntimeError, match="HTTP 403"):
        await rest.request("GET", "/channels/1/messages/2", allow_missing_message=True)


async def test_unknown_channel_requires_its_own_metadata_route_and_explicit_option():
    from types import SimpleNamespace

    from scripts.ticket_role_access_rollout import Rest

    class Response:
        status = 404

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def json(self):
            return {"code": 10003}

    rest = Rest(SimpleNamespace(request=lambda *args, **kwargs: Response()))
    assert await rest.request("GET", "/channels/1", allow_missing_channel=True) is None
    with pytest.raises(RuntimeError, match="HTTP 404"):
        await rest.request("GET", "/channels/1/messages/2", allow_missing_channel=True)
    with pytest.raises(RuntimeError, match="HTTP 404"):
        await rest.request("GET", "/channels/1", allow_missing_message=True)
