"""Synthetic DB and offline transport; the real SDK serializes channel sends."""

from __future__ import annotations

import asyncio
import io
import json
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
import pytest
from discord.ext import commands
from discord.http import handle_message_parameters
from PIL import Image

from choque.errors import PermissionDenied, ValidationError
from choque.invasion_renderer import InvasionRenderer
from choque.settings import SettingsService
from cogs import invasion_publication as publication
from cogs.invasion_commands import InvasionCommands
from tests.test_invasion_auto_assignment import candidate
from tests.test_invasion_runtime import bundle
from tests.test_invasions import ACTOR_ID, GUILD_ID


def payload(params):
    if params.payload is not None:
        return params.payload
    return json.loads(next(p["value"] for p in params.multipart if p["name"] == "payload_json"))


class OfflineMessage:
    def __init__(self, channel, message_id, data):
        self.channel, self.id = channel, message_id
        self.author = channel.guild.me
        self.data = data
        self.embeds = [discord.Embed.from_dict(e) for e in data.get("embeds", [])]
        self.edits = 0
        self.created_at = datetime.now(UTC)

    async def edit(self, *, embed, attachments, view, allowed_mentions):
        with handle_message_parameters(
            embed=embed, attachments=attachments, view=view, allowed_mentions=allowed_mentions
        ) as params:
            self.data = payload(params)
            self.channel.files.extend(file.fp.read() for file in params.files or [])
        self.embeds = [discord.Embed.from_dict(e) for e in self.data.get("embeds", [])]
        self.edits += 1
        return self


class OfflineChannel(discord.TextChannel):
    """Channel.send stays the SDK implementation; only HTTP and history are offline."""

    def __init__(self, guild, channel_id):
        self.guild, self.id = guild, channel_id
        self.messages, self.files, self.sends = {}, [], 0
        self.failure, self.accept_before_timeout = None, False
        self.can_read_history = True
        self._state = SimpleNamespace(
            allowed_mentions=None,
            http=SimpleNamespace(send_message=self.deliver),
            create_message=lambda channel, data: self.messages[int(data["id"])],
            store_view=lambda *args: None,
        )

    async def deliver(self, channel_id, *, params):
        if self.failure:
            raise self.failure
        data = dict(payload(params), id=str(len(self.messages) + 100), channel_id=str(channel_id))
        self.files.extend(file.fp.read() for file in params.files or [])
        message = OfflineMessage(self, int(data["id"]), data)
        self.messages[message.id] = message
        self.sends += 1
        if self.accept_before_timeout:
            self.accept_before_timeout = False
            raise TimeoutError("Response lost after server accepted the message")
        return data

    async def fetch_message(self, message_id):
        if message_id not in self.messages:
            raise discord.NotFound(SimpleNamespace(status=404, reason="Not Found"), "gone")
        return self.messages[message_id]

    async def history(self, **kwargs):
        if not self.can_read_history:
            return
        messages = [m for m in self.messages.values() if m.created_at > kwargs["after"]]
        messages.sort(key=lambda m: m.created_at, reverse=not kwargs["oldest_first"])
        for message in messages[: kwargs["limit"]]:
            yield message

    def permissions_for(self, member):
        return SimpleNamespace(view_channel=True, read_message_history=self.can_read_history)


@pytest.fixture
async def system(tmp_path):
    database, service, _, inv_id, _ = await bundle(tmp_path)
    settings = SettingsService(database)
    guild = SimpleNamespace(id=GUILD_ID, me=SimpleNamespace(id=99))
    admin = OfflineChannel(guild, 201)
    briefing = OfflineChannel(guild, publication.BRIEFING_CHANNEL_ID)
    channels = {admin.id: admin, briefing.id: briefing}
    guild.get_channel = channels.get
    guild.fetch_channel = AsyncMock(side_effect=lambda channel_id: channels[channel_id])
    guild.fetch_member = AsyncMock(return_value=guild.me)
    guild.fetch_roles = AsyncMock(return_value=[])
    await settings.set(GUILD_ID, "invasion_panel_channel_id", admin.id, ACTOR_ID)
    # Deliberately different: the owner's explicit target wins in the CHOQUE guild.
    await settings.set(GUILD_ID, "invasion_briefing_channel_id", 999, ACTOR_ID)
    renderer = InvasionRenderer(tmp_path / "images")
    controller = SimpleNamespace(
        services=SimpleNamespace(
            database=database,
            settings=settings,
            invasions=service,
            modules=SimpleNamespace(require_enabled=AsyncMock()),
        ),
        renderer=renderer,
        bot=SimpleNamespace(user=guild.me),
    )
    controller.publications = publication.InvasionPublication(controller)
    try:
        yield controller, guild, admin, briefing, inv_id
    finally:
        await database.close()


def make_photo(renderer, color):
    stream = io.BytesIO()
    Image.new("RGB", (24, 24), color).save(stream, format="PNG")
    return renderer.ingest_image(stream.getvalue())


async def catalog(controller, inv_id):
    inv = await controller.services.invasions.get_invasion(GUILD_ID, inv_id)
    images = []
    for code, color in [("P1", "red"), ("P2", "blue"), (None, "green")]:
        images.append(
            {
                "key": str(code),
                "label": f"Foto {code}",
                "squad": code,
                "asset": make_photo(controller.renderer, color),
                "markers": {},
            }
        )
    controller.renderer.register_template_images(GUILD_ID, inv["template_id"], images)
    return inv, images


async def test_review_card_then_atomic_approval_updates_existing_message(system):
    controller, guild, admin, _, inv_id = system
    service, publisher = controller.services.invasions, controller.publications
    app = await candidate(service, inv_id)
    await publisher.reviews(guild, admin)
    first = next(iter(admin.messages.values()))
    buttons = first.data["components"][0]["components"]
    assert [b["label"] for b in buttons] == ["Aprovar e escalar", "Recusar"]
    assert f":{app['id']}:{app['version']}:approve" in buttons[0]["custom_id"]
    assert first.data["allowed_mentions"]["parse"] == []
    await service.decide_and_assign_application(
        GUILD_ID, app["id"], ACTOR_ID, approved=True, expected_version=app["version"]
    )
    await publisher.reviews(guild, admin)
    assert admin.sends == 1 and first.edits == 1
    assert "Aprovado · equipe P1" in first.embeds[0].description
    assert not first.data["components"]
    await publication.InvasionPublication(controller).reviews(guild, admin)
    assert admin.sends == 1 and first.edits == 1


async def test_roster_has_all_squads_positions_and_correct_real_photos(system):
    controller, guild, _, briefing, inv_id = system
    inv, images = await catalog(controller, inv_id)
    app = await candidate(controller.services.invasions, inv_id)
    await controller.services.invasions.decide_and_assign_application(
        GUILD_ID,
        app["id"],
        ACTOR_ID,
        approved=True,
        expected_version=app["version"],
        reason="PRIVATE_REASON_DO_NOT_PUBLISH",
    )
    await controller.publications.roster(guild, briefing, inv)
    messages = list(briefing.messages.values())
    p1 = next(m for m in messages if m.embeds[0].title == "P1 · POSIÇÕES")
    p2 = next(m for m in messages if m.embeds[0].title == "P2 · POSIÇÕES")
    assert "Titular 01: Militar" in p1.embeds[0].description
    assert "Vaga livre" in p1.embeds[0].description
    assert "Reserva 01" in p2.embeds[0].description
    assert any("Líder" in m.embeds[0].description for m in messages)
    assert all(len(m.embeds[0].description) <= 4096 for m in messages)
    assert len(briefing.files) == 3
    assert briefing.files[0] == controller.renderer._path(images[0]["asset"]).read_bytes()
    assert briefing.files[1] == controller.renderer._path(images[1]["asset"]).read_bytes()
    assert p1.embeds[0].image.url == "attachment://posicoes.png"
    public_text = " ".join(m.embeds[0].description for m in messages)
    assert "PRIVATE_REASON_DO_NOT_PUBLISH" not in public_text
    assert str(app["discord_id"]) not in public_text
    assert any(
        "Foto de referência ainda não cadastrada" in m.embeds[0].description for m in messages
    )
    count = briefing.sends
    await publication.InvasionPublication(controller).roster(guild, briefing, inv)
    assert briefing.sends == count
    assert sum(m.edits for m in messages) == 0


async def test_timeout_after_accept_recovers_receipt_without_duplicate(system):
    controller, guild, admin, _, _ = system
    admin.accept_before_timeout = True
    publisher = controller.publications
    embed = discord.Embed(title="Teste")
    with pytest.raises(TimeoutError):
        await publisher.publish(guild, admin, "INV_REVIEW_77", embed)
    receipt = await controller.services.settings.get_panel(GUILD_ID, "INV_REVIEW_77")
    assert receipt["message_id"] == 0 and admin.sends == 1
    fresh = publication.InvasionPublication(controller)
    assert await fresh.publish(guild, admin, "INV_REVIEW_77", embed)
    receipt = await controller.services.settings.get_panel(GUILD_ID, "INV_REVIEW_77")
    assert receipt["message_id"] == next(iter(admin.messages))
    assert admin.sends == 1


async def test_unknown_delivery_does_not_blindly_retry(system):
    controller, guild, admin, _, _ = system
    admin.failure = TimeoutError("Transport interrupted")
    with pytest.raises(TimeoutError):
        await controller.publications.publish(
            guild, admin, "INV_REVIEW_78", discord.Embed(title="Teste")
        )
    admin.failure = None
    assert not await publication.InvasionPublication(controller).publish(
        guild, admin, "INV_REVIEW_78", discord.Embed(title="Teste")
    )
    assert admin.sends == 0


async def test_stale_unaccepted_claim_retries_only_after_complete_history(system):
    controller, guild, admin, _, _ = system
    admin.failure = TimeoutError("Interrupted before acceptance")
    with pytest.raises(TimeoutError):
        await controller.publications.publish(
            guild, admin, "INV_REVIEW_88", discord.Embed(title="Teste")
        )
    await controller.services.database.execute(
        "UPDATE panels SET updated_at=updated_at-? WHERE panel_type='INV_REVIEW_88'",
        (publication.DELIVERY_SETTLE_MS + 1000,),
    )
    admin.failure = None
    assert await publication.InvasionPublication(controller).publish(
        guild, admin, "INV_REVIEW_88", discord.Embed(title="Teste")
    )
    assert admin.sends == 1


async def test_delivery_recovery_finds_target_after_more_than_100_messages(system):
    controller, guild, admin, _, _ = system
    for index in range(105):
        admin.messages[index] = OfflineMessage(admin, index, {"embeds": []})
    admin.accept_before_timeout = True
    with pytest.raises(TimeoutError):
        await controller.publications.publish(
            guild, admin, "INV_REVIEW_89", discord.Embed(title="Teste")
        )
    assert await publication.InvasionPublication(controller).publish(
        guild, admin, "INV_REVIEW_89", discord.Embed(title="Teste")
    )
    assert admin.sends == 1


async def test_history_error_never_authorizes_retry(system):
    controller, guild, admin, _, _ = system
    await controller.services.settings.upsert_panel(GUILD_ID, "INV_REVIEW_90", admin.id, 0)
    await controller.services.database.execute(
        "UPDATE panels SET updated_at=updated_at-? WHERE panel_type='INV_REVIEW_90'",
        (publication.DELIVERY_SETTLE_MS + 1000,),
    )

    async def inaccessible_history(**kwargs):
        raise discord.Forbidden(
            SimpleNamespace(status=403, reason="Forbidden"), "history unavailable"
        )
        yield  # Make this an async iterator like Discord.history.

    admin.history = inaccessible_history
    with pytest.raises(discord.Forbidden):
        await controller.publications.publish(
            guild, admin, "INV_REVIEW_90", discord.Embed(title="Teste")
        )
    assert admin.sends == 0


async def test_empty_history_without_read_permission_never_duplicates_accepted_send(system):
    controller, guild, admin, _, _ = system
    admin.accept_before_timeout = True
    with pytest.raises(TimeoutError):
        await controller.publications.publish(
            guild, admin, "INV_REVIEW_91", discord.Embed(title="Teste")
        )
    await controller.services.database.execute(
        "UPDATE panels SET updated_at=updated_at-? WHERE panel_type='INV_REVIEW_91'",
        (publication.DELIVERY_SETTLE_MS + 1000,),
    )
    admin.can_read_history = False
    with pytest.raises(PermissionDenied, match="histórico"):
        await controller.publications.publish(
            guild, admin, "INV_REVIEW_91", discord.Embed(title="Teste")
        )
    assert admin.sends == 1
    receipt = await controller.services.settings.get_panel(GUILD_ID, "INV_REVIEW_91")
    assert receipt["message_id"] == 0


async def test_history_permission_uses_rest_roles_not_stale_gateway_roles(monkeypatch):
    state = SimpleNamespace(user=SimpleNamespace(id=99), self_id=99)
    guild = discord.Guild.__new__(discord.Guild)
    guild.id, guild.owner_id, guild._state = GUILD_ID, 1, state
    member = SimpleNamespace(
        id=99, _roles=discord.utils.SnowflakeList([]), is_timed_out=lambda: False
    )
    guild._members = {99: member}

    def everyone(can_read):
        permissions = discord.Permissions(view_channel=True, read_message_history=can_read)
        return discord.Role(
            guild=guild,
            state=state,
            data={
                "id": str(GUILD_ID),
                "name": "@everyone",
                "permissions": str(permissions.value),
                "position": 0,
                "color": 0,
                "hoist": False,
                "managed": False,
                "mentionable": False,
            },
        )

    cached = everyone(True)
    guild._roles = {GUILD_ID: cached}
    channel = discord.TextChannel(
        state=state,
        guild=guild,
        data={
            "id": "201",
            "name": "briefing",
            "type": 0,
            "position": 0,
            "permission_overwrites": [],
        },
    )
    monkeypatch.setattr(discord.Guild, "fetch_channel", AsyncMock(return_value=channel))
    monkeypatch.setattr(discord.Guild, "fetch_member", AsyncMock(return_value=member))
    roles = AsyncMock(return_value=[everyone(False)])
    monkeypatch.setattr(discord.Guild, "fetch_roles", roles)
    assert channel.permissions_for(member).read_message_history  # Stale Gateway cache says yes.
    with pytest.raises(PermissionDenied, match="histórico"):
        await publication.readable_channel(channel)
    assert guild.default_role is cached  # The live Gateway cache was not changed.
    roles.return_value = [everyone(True)]
    assert await publication.readable_channel(channel) is channel


async def test_definite_discord_rejection_allows_retry_after_permissions_fixed(system):
    controller, guild, admin, _, _ = system
    admin.failure = discord.Forbidden(SimpleNamespace(status=403, reason="Forbidden"), "no access")
    with pytest.raises(discord.Forbidden):
        await controller.publications.publish(
            guild, admin, "INV_REVIEW_79", discord.Embed(title="Teste")
        )
    assert await controller.services.settings.get_panel(GUILD_ID, "INV_REVIEW_79") is None
    admin.failure = None
    assert await controller.publications.publish(
        guild, admin, "INV_REVIEW_79", discord.Embed(title="Teste")
    )
    assert admin.sends == 1


async def test_missing_local_asset_does_not_create_stuck_intent(system):
    controller, guild, admin, _, _ = system
    with pytest.raises(ValidationError):
        await controller.publications.publish(
            guild, admin, "INV_ROSTER_1", discord.Embed(title="Foto"), asset="assets/missing.png"
        )
    assert await controller.services.settings.get_panel(GUILD_ID, "INV_ROSTER_1") is None


async def test_concurrent_publishers_claim_one_send(system):
    controller, guild, admin, _, _ = system
    publishers = [publication.InvasionPublication(controller) for _ in range(2)]
    await asyncio.gather(
        *(
            p.publish(guild, admin, "INV_REVIEW_80", discord.Embed(title="Teste"))
            for p in publishers
        )
    )
    assert admin.sends == 1


async def test_reconcile_keeps_private_review_out_of_requested_public_briefing(system, monkeypatch):
    controller, guild, admin, briefing, inv_id = system
    await candidate(controller.services.invasions, inv_id)
    private = AsyncMock(side_effect=ValidationError("public admin destination"))
    monkeypatch.setattr(publication, "require_private_admin_channel", private)
    await controller.publications.reconcile(guild)
    assert admin.sends == 0
    assert briefing.sends > 0
    assert not any("CANDIDATURA" in m.embeds[0].title for m in briefing.messages.values())
    assert all(m.data["allowed_mentions"]["parse"] == [] for m in briefing.messages.values())


async def test_disabled_module_prevents_all_publication(system):
    controller, guild, admin, briefing, _ = system
    controller.services.modules.require_enabled.side_effect = PermissionDenied("disabled")
    with pytest.raises(PermissionDenied):
        await controller.publications.reconcile(guild)
    assert admin.sends == briefing.sends == 0


async def test_persistent_review_button_reconstruction_keeps_cas_version():
    original = publication.ReviewButton(GUILD_ID, 17, 3, "approve")
    match = original.template.fullmatch(original.custom_id)
    recovered = await publication.ReviewButton.from_custom_id(None, original.item, match)
    assert recovered.custom_id == original.custom_id
    assert recovered.version == 3
    assert publication.review_view(GUILD_ID, {"id": 17, "version": 3}).is_persistent()


async def test_real_bot_load_registers_persistent_reviews_without_gateway(system):
    controller, _, _, _, _ = system
    bot = commands.Bot(command_prefix="!", intents=discord.Intents.none())
    bot.services = controller.services
    try:
        adapter = InvasionCommands(bot)
        await bot.add_cog(adapter)
        assert bot.get_cog("InvasionCommands") is adapter
        assert publication.ReviewButton in bot._connection._view_store._dynamic_items.values()
        assert publication.JoinButton in bot._connection._view_store._dynamic_items.values()
        await bot.remove_cog("InvasionCommands")
        assert publication.ReviewButton not in bot._connection._view_store._dynamic_items.values()
        assert publication.JoinButton not in bot._connection._view_store._dynamic_items.values()
    finally:
        await bot.close()


async def test_revoked_reviewer_permission_cannot_call_domain(monkeypatch):
    domain = AsyncMock()
    controller = SimpleNamespace(
        services=SimpleNamespace(invasions=SimpleNamespace(decide_and_assign_application=domain))
    )
    monkeypatch.setattr(publication, "cog", lambda _: controller)
    monkeypatch.setattr(
        publication, "live_member", AsyncMock(side_effect=PermissionDenied("revoked"))
    )
    with pytest.raises(PermissionDenied):
        await publication.decide(SimpleNamespace(), GUILD_ID, 1, 3, True)
    domain.assert_not_awaited()


async def test_review_from_wrong_channel_cannot_call_domain(system, monkeypatch):
    controller, guild, _, briefing, _ = system
    monkeypatch.setattr(publication, "cog", lambda _: controller)
    monkeypatch.setattr(
        publication, "live_member", AsyncMock(return_value=SimpleNamespace(id=ACTOR_ID))
    )
    click = SimpleNamespace(
        channel_id=briefing.id, client=SimpleNamespace(get_guild=lambda _: guild)
    )
    with pytest.raises(PermissionDenied, match="canal administrativo"):
        await publication.review_actor(click, GUILD_ID)


async def test_approve_button_updates_admin_card_and_public_squad_with_photos(system, monkeypatch):
    controller, guild, admin, briefing, inv_id = system
    await catalog(controller, inv_id)
    app = await candidate(controller.services.invasions, inv_id)
    monkeypatch.setattr(publication, "require_private_admin_channel", AsyncMock())
    monkeypatch.setattr(
        publication, "live_member", AsyncMock(return_value=SimpleNamespace(id=ACTOR_ID))
    )
    controller.refresh_publications = AsyncMock(side_effect=controller.publications.reconcile)
    client = SimpleNamespace(get_guild=lambda _: guild, get_cog=lambda _: controller)
    click = SimpleNamespace(
        client=client,
        guild=guild,
        channel_id=admin.id,
        response=SimpleNamespace(defer=AsyncMock()),
        followup=SimpleNamespace(send=AsyncMock()),
    )
    await controller.publications.reconcile(guild)
    before_count = briefing.sends
    button = publication.ReviewButton(GUILD_ID, app["id"], app["version"], "approve")
    await button.callback(click)
    click.response.defer.assert_awaited_once_with(ephemeral=True)
    feedback = click.followup.send.call_args
    assert "aprovado e escalado" in feedback.args[0]
    assert feedback.kwargs["ephemeral"] is True
    assert feedback.kwargs["allowed_mentions"].to_dict()["parse"] == []
    assert len(await controller.services.invasions.list_assignments(GUILD_ID, inv_id)) == 1
    assert admin.sends == 1 and briefing.sends == before_count
    p1 = next(m for m in briefing.messages.values() if m.embeds[0].title == "P1 · POSIÇÕES")
    assert "Titular 01: Militar" in p1.embeds[0].description
    assert p1.edits == 1 and p1.embeds[0].image.url == "attachment://posicoes.png"
    assert next(iter(admin.messages.values())).data["components"] == []


async def test_deleted_message_recreates_only_known_missing_receipt(system):
    controller, guild, admin, _, _ = system
    publisher = controller.publications
    await publisher.publish(guild, admin, "INV_REVIEW_81", discord.Embed(title="Teste"))
    old = next(iter(admin.messages))
    admin.messages.pop(old)
    assert await publisher.publish(guild, admin, "INV_REVIEW_81", discord.Embed(title="Atualizado"))
    assert admin.sends == 2


async def test_destination_change_does_not_duplicate_or_move_private_card(system):
    controller, guild, admin, briefing, _ = system
    publisher = controller.publications
    await publisher.publish(guild, admin, "INV_REVIEW_82", discord.Embed(title="Privado"))
    with pytest.raises(ValidationError, match="Destino"):
        await publisher.publish(guild, briefing, "INV_REVIEW_82", discord.Embed(title="Privado"))
    assert briefing.sends == 0


async def test_catalog_photo_removal_retires_old_page_and_removes_attachment(system):
    controller, guild, _, briefing, inv_id = system
    inv, images = await catalog(controller, inv_id)
    extra = dict(images[0], key="p1-extra", label="Foto complementar")
    controller.renderer.register_template_images(GUILD_ID, inv["template_id"], images + [extra])
    await controller.publications.roster(guild, briefing, inv)
    old_page = next(
        m for m in briefing.messages.values() if m.embeds[0].title == "P1 · POSIÇÕES · 2"
    )
    controller.renderer.register_template_images(GUILD_ID, inv["template_id"], images)
    await controller.publications.roster(guild, briefing, inv)
    assert old_page.embeds[0].title == "Escala atualizada"
    assert not old_page.data["attachments"]


async def test_operation_one_never_retires_operation_ten_pages(system):
    controller, guild, _, briefing, inv_id = system
    inv, images = await catalog(controller, inv_id)
    key = f"INV_ROSTER_{inv_id}0_999_0"
    embed = discord.Embed(title="Outra operação · P1", description="Escala de outra operação")
    embed.set_image(url="attachment://posicoes.png")
    await controller.publications.publish(guild, briefing, key, embed, asset=images[0]["asset"])
    other = next(iter(briefing.messages.values()))
    await controller.publications.roster(guild, briefing, inv)
    assert other.edits == 0
    assert other.embeds[0].title == "Outra operação · P1"
    assert other.embeds[0].image.url == "attachment://posicoes.png"
