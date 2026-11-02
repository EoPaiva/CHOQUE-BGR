from __future__ import annotations

import asyncio
import io
import sqlite3
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from PIL import Image

from choque.errors import ConflictError, PermissionDenied, ValidationError
from choque.invasion_operations import InvasionOperations, evidence_url
from choque.invasion_renderer import InvasionRenderer
from choque.invasion_scheduler import InvasionNotificationService
from cogs.invasion_commands import InvasionPanel, ResolveView, live_member
from tests.test_invasions import (
    ACTOR_ID,
    GUILD_ID,
    MEMBER_ID,
    NOW,
    SCHEDULED_AT,
    _add_member,
    _bundle,
    _confirmed_application,
)


async def bundle(tmp_path):
    db, base = await _bundle(tmp_path)
    clock = [NOW]
    service = InvasionOperations(db, base.audit, clock=lambda: clock[0])
    notifications = InvasionNotificationService(db, base.audit, service)
    await service.ensure_default_templates(GUILD_ID)
    inv = await service.create_invasion(
        GUILD_ID,
        "JACARE",
        scheduled_at=SCHEDULED_AT,
        timezone="America/Sao_Paulo",
        actor_id=ACTOR_ID,
    )
    await service.open_registration(GUILD_ID, inv["id"], ACTOR_ID, expected_version=1)
    return db, service, notifications, inv["id"], clock


@pytest.mark.asyncio
async def test_declared_setup_and_regularization_are_distinct_idempotent_and_restart_safe(tmp_path):
    db, service, notices, inv, clock = await bundle(tmp_path)
    try:
        app = await service.register_interest(GUILD_ID, inv, MEMBER_ID)
        await notices.declare_setup(GUILD_ID, app["id"], MEMBER_ID, False, expected_version=1)
        await notices.declare_setup(GUILD_ID, app["id"], MEMBER_ID, False, expected_version=1)
        assert len(await notices.list_pending(GUILD_ID)) == 1
        assert (await db.fetchone("SELECT COUNT(*) FROM invasion_notification_jobs"))[0] == 1
        fresh = InvasionNotificationService(db, service.audit, service)
        released = await fresh.resolve_setup(GUILD_ID, app["id"], ACTOR_ID)
        assert released["status"] == "CANDIDATE"
        assert not await fresh.list_pending(GUILD_ID)
        with pytest.raises(ConflictError):
            await fresh.resolve_setup(GUILD_ID, app["id"], ACTOR_ID)
        assert (await db.fetchone("SELECT COUNT(*) FROM tag_requests"))[0] == 0
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_canonical_identity_and_other_owner_fail_closed(tmp_path):
    db, service, notices, inv, _ = await bundle(tmp_path)
    try:
        app = await service.register_interest(GUILD_ID, inv, MEMBER_ID)
        with pytest.raises(ValidationError):
            await notices.declare_setup(GUILD_ID, app["id"], ACTOR_ID, True, expected_version=1)
        await db.execute("UPDATE members SET status='DISMISSED' WHERE discord_id=?", (MEMBER_ID,))
        with pytest.raises(ValidationError):
            await notices.declare_setup(GUILD_ID, app["id"], MEMBER_ID, True, expected_version=1)
        assert not await notices.list_pending(GUILD_ID)
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_presence_window_absences_and_atomic_reserve_promotion(tmp_path):
    db, service, _, inv, clock = await bundle(tmp_path)
    try:
        reserve_id = MEMBER_ID + 1
        await _add_member(db, reserve_id)
        owner = await _confirmed_application(service, inv, MEMBER_ID)
        reserve = await _confirmed_application(service, inv, reserve_id)
        assignment = await service.assign_candidate(
            GUILD_ID, inv, owner["id"], ACTOR_ID, assignment_type="MEMBER", squad_code="P1"
        )
        await service.assign_candidate(
            GUILD_ID, inv, reserve["id"], ACTOR_ID, assignment_type="RESERVE", squad_code="P1"
        )
        with pytest.raises(ConflictError):
            await service.check_in(GUILD_ID, inv, MEMBER_ID)
        clock[0] = SCHEDULED_AT - 20 * 60000
        await service.check_in(GUILD_ID, inv, reserve_id)
        await service.check_in(GUILD_ID, inv, reserve_id)
        clock[0] = SCHEDULED_AT - 10 * 60000
        with pytest.raises(ConflictError):
            await service.check_in(GUILD_ID, inv, MEMBER_ID)
        await service.close_checkin(GUILD_ID, inv)
        summary = await service.absence_summary(GUILD_ID, inv)
        assert summary["absent"][0]["discord_id"] == MEMBER_ID
        assert summary["reserves"][0]["discord_id"] == reserve_id
        with pytest.raises(ConflictError):
            await service.substitute(
                GUILD_ID,
                assignment["id"],
                reserve["id"],
                ACTOR_ID,
                expected_version=99,
                reason="Presença",
            )
        assert (
            len(await service.list_assignments(GUILD_ID, inv)) == 2
        )  # failed promotion fully rolled back
        changed = await service.substitute(
            GUILD_ID,
            assignment["id"],
            reserve["id"],
            ACTOR_ID,
            expected_version=1,
            reason="Presença",
        )
        assert changed["discord_id"] == reserve_id
        assert len(await service.list_assignments(GUILD_ID, inv)) == 1
        assert (await service.list_assignments(GUILD_ID, inv))[0]["attendance"] == "PRESENT"
        with pytest.raises(ConflictError):
            await service.substitute(
                GUILD_ID,
                assignment["id"],
                owner["id"],
                ACTOR_ID,
                expected_version=1,
                reason="Obsoleto",
            )
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_result_evidence_human_validation_immutable_final_snapshot(tmp_path):
    db, service, _, inv, _ = await bundle(tmp_path)
    try:
        app = await _confirmed_application(service, inv, MEMBER_ID)
        await service.assign_candidate(
            GUILD_ID, inv, app["id"], ACTOR_ID, assignment_type="MEMBER", squad_code="P1"
        )
        closed = await service.change_state(
            GUILD_ID, inv, ACTOR_ID, status="REGISTRATION_CLOSED", expected_version=2
        )
        with pytest.raises(ConflictError):
            await service.change_state(
                GUILD_ID, inv, ACTOR_ID, status="ACTIVE", expected_version=closed["version"]
            )
        active = await service.change_state(
            GUILD_ID,
            inv,
            ACTOR_ID,
            status="ACTIVE",
            expected_version=closed["version"],
            reason="Exercício reduzido autorizado",
        )
        media = await service.record_media(GUILD_ID, inv, MEMBER_ID, "https://example.org/video")
        with pytest.raises(ValidationError):
            await service.record_result(GUILD_ID, inv, MEMBER_ID, description="Kill", quantity=1)
        result = await service.record_result(
            GUILD_ID, inv, MEMBER_ID, description="Comprovação", quantity=2, media_id=media
        )
        with pytest.raises(ConflictError):
            await service.decide_result(
                GUILD_ID,
                result,
                MEMBER_ID,
                kind="kills",
                approved=True,
                expected_version=1,
                reason="Eu mesmo",
            )
        await service.decide_result(
            GUILD_ID,
            result,
            ACTOR_ID,
            kind="kills",
            approved=True,
            expected_version=1,
            reason="Evidência conferida",
        )
        await service.change_state(
            GUILD_ID, inv, ACTOR_ID, status="COMPLETED", expected_version=active["version"]
        )
        history = await service.history(GUILD_ID, inv)
        assert "2 kills validadas" in history["report"]
        with pytest.raises(sqlite3.IntegrityError):
            await db.execute("UPDATE invasion_final_snapshots SET report=?", ("Alterado",))
        with pytest.raises(ConflictError):
            await service.record_media(GUILD_ID, inv, MEMBER_ID, "https://example.org/late")
        assert not await db.fetchall("PRAGMA foreign_key_check")
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_departure_archives_application_and_assignment_without_losing_history(tmp_path):
    db, service, notices, inv, _ = await bundle(tmp_path)
    try:
        app = await _confirmed_application(service, inv, MEMBER_ID)
        await service.assign_candidate(
            GUILD_ID, inv, app["id"], ACTOR_ID, assignment_type="MEMBER", squad_code="P1"
        )
        await service.member_departed(GUILD_ID, MEMBER_ID)
        await service.member_departed(GUILD_ID, MEMBER_ID)
        assert (await service.get_application(GUILD_ID, app["id"]))["status"] == "WITHDRAWN"
        assert not await service.list_assignments(GUILD_ID, inv)
        assert (await db.fetchone("SELECT COUNT(*) FROM invasion_assignments"))[0] == 1
        await notices.enqueue_due_reminders(GUILD_ID)
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_notification_role_dedup_delivery_failure_and_uncertain_restart(tmp_path):
    db, service, notices, inv, clock = await bundle(tmp_path)
    try:
        app = await service.register_interest(GUILD_ID, inv, MEMBER_ID)
        await notices.declare_setup(GUILD_ID, app["id"], MEMBER_ID, False, expected_version=1)
        responsible = SimpleNamespace(
            id=ACTOR_ID,
            bot=False,
            roles=[
                SimpleNamespace(id=1544463608535056485),
                SimpleNamespace(id=1146622063004635306),
            ],
            send=AsyncMock(),
        )
        guild = SimpleNamespace(
            chunked=True, members=[responsible], fetch_member=AsyncMock(return_value=responsible)
        )
        access = SimpleNamespace(denied_permissions=())
        permissions = SimpleNamespace(
            resolve_member_access=AsyncMock(return_value=access),
            permissions_for=AsyncMock(return_value=set()),
        )
        bot = SimpleNamespace(
            get_guild=lambda _: guild, services=SimpleNamespace(permissions=permissions)
        )
        await notices.dispatch(bot, GUILD_ID)
        # A DENY introduced after fanout must be revalidated before the DM.
        access.denied_permissions = ("invasion.setup",)
        await notices.dispatch(bot, GUILD_ID)
        assert responsible.send.await_count == 0
        assert (
            await db.fetchone(
                "SELECT last_error FROM invasion_notification_jobs WHERE recipient_id=?",
                (ACTOR_ID,),
            )
        )[0] == "permission_denied"
        access.denied_permissions = ()
        await db.execute(
            "UPDATE invasion_notification_jobs SET status='PENDING' WHERE recipient_id=?",
            (ACTOR_ID,),
        )
        await asyncio.gather(notices.dispatch(bot, GUILD_ID), notices.dispatch(bot, GUILD_ID))
        assert responsible.send.await_count == 1
        clock[0] += 180000
        await db.execute(
            "UPDATE invasion_notification_jobs SET status='SENDING',lease_until=0 WHERE recipient_id=?",
            (ACTOR_ID,),
        )
        await notices.dispatch(bot, GUILD_ID)
        assert responsible.send.await_count == 1
        assert (
            await db.fetchone(
                "SELECT status FROM invasion_notification_jobs WHERE recipient_id=?", (ACTOR_ID,)
            )
        )[0] == "MANUAL"
    finally:
        await db.close()


@pytest.mark.parametrize(
    "url",
    [
        "http://example.org",
        "https://127.0.0.1/a",
        "https://192.168.1.1",
        "https://[::1]",
        "https://admin:secret@example.org",
        "https://localhost/x",
        "https://example.internal/a",
    ],
)
def test_evidence_urls_no_credentials_or_private_network(url):
    with pytest.raises(ValidationError):
        evidence_url(url)


def test_renderer_preserves_real_image_and_scope_and_cache(tmp_path):
    renderer = InvasionRenderer(tmp_path / "storage")
    image = Image.new("RGB", (200, 100), "red")
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    asset = renderer.ingest_image(stream.getvalue())
    renderer.configure_template(1, "1", asset, {"P1:LEADER": {"x": 0.5, "y": 0.5}})
    projection = {
        "guild_id": 1,
        "id": 2,
        "template_id": 1,
        "title": "Teste",
        "entries": [
            {"position_key": "P1:LEADER", "name": "Membro", "role": "Líder", "secret": "never"}
        ],
    }
    first = renderer.render_inv(projection)
    assert not first.fallback and not first.cache_hit
    assert renderer.render_inv(projection).cache_hit
    projection["entries"][0]["secret"] = "changed hidden value"
    assert renderer.render_inv(projection).cache_hit
    projection["entries"][0]["name"] = "Outro"
    assert renderer.render_inv(projection).cache_key != first.cache_key
    projection["template_id"] = 99
    assert renderer.render_inv(projection).fallback
    with pytest.raises(ValidationError):
        renderer.configure_template(1, "1", "../../out.png", {})


@pytest.mark.asyncio
async def test_live_role_removed_and_explicit_deny_reject_resolution():
    member = SimpleNamespace(id=7, roles=[SimpleNamespace(id=1544463608535056485)])
    guild = SimpleNamespace(fetch_member=AsyncMock(return_value=member))
    settings = SimpleNamespace(get=AsyncMock(return_value=[1544463608535056485]))
    permissions = SimpleNamespace(
        has=AsyncMock(return_value=False),
        resolve_member_access=AsyncMock(
            return_value=SimpleNamespace(denied_permissions={"invasion.setup"})
        ),
        permissions_for=AsyncMock(return_value=set()),
    )
    services = SimpleNamespace(
        permissions=permissions,
        settings=settings,
        modules=SimpleNamespace(require_enabled=AsyncMock()),
    )
    controller = SimpleNamespace(services=services)
    client = SimpleNamespace(get_cog=lambda _: controller, get_guild=lambda _: guild)
    interaction = SimpleNamespace(client=client, guild=None, user=SimpleNamespace(id=7))
    with pytest.raises(PermissionDenied):
        await live_member(interaction, 1, "invasion.setup")
    permissions.resolve_member_access.return_value = SimpleNamespace(denied_permissions=set())
    assert await live_member(interaction, 1, "invasion.setup") == member
    member.roles = []
    with pytest.raises(PermissionDenied):
        await live_member(interaction, 1, "invasion.setup")
    assert InvasionPanel().is_persistent() and ResolveView(1, 2).is_persistent()


def test_whole_bot_bootstrap_loads_invasions_without_network_or_real_database(tmp_path):
    # discord.py reloads/unloads extension modules. A separate interpreter prevents
    # invalidating the cog class references and monkeypatches collected by other tests.
    import subprocess
    import sys
    from pathlib import Path

    script = """
import asyncio, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from choque.bot import ChoqueBot
from choque.config import AppConfig, Branding
from choque.database import MIGRATIONS
async def check():
    config = AppConfig(None, Path('smoke.db'), Path('absent.db'), int(sys.argv[2]), 'WARNING', Branding())
    bot = ChoqueBot(config, check_mode=True)
    try:
        await bot.setup_hook()
        assert 'InvasionCommands' in bot.cogs
        assert 'OrgTagCommands' in bot.cogs
        assert bot.services.org_tags is not None
        assert bot.services.invasions is not None
        assert (await bot.services.database.fetchone('SELECT MAX(version) FROM schema_migrations'))[0] == MIGRATIONS[-1][0]
    finally:
        await bot.close()
asyncio.run(check())
"""
    result = subprocess.run(
        [sys.executable, "-c", script, str(Path(__file__).resolve().parents[1]), str(GUILD_ID)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
