from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
import pytest
import pytest_asyncio

from choque.course_bridge import FLAG, TARGET_SETTING, CourseQualificationBridge
from choque.course_catalog_seed import CURRENT_COURSE_CODES, CURRENT_COURSES
from choque.course_reminders import COURSE_DISCORD_INVITE_URL
from choque.course_system import CourseManagementService

MAIN, REC, THIRD, MEMBER = 123, 222, 333, 456


class Role:
    def __init__(self, role_id, name, *, permissions=0, managed=False):
        self.id, self.name = role_id, name
        self.permissions = discord.Permissions(permissions)
        self.managed = managed
        self.edit = AsyncMock(side_effect=self._edit)

    async def _edit(self, *, name, **kwargs):
        self.name = name
        return self


class Member:
    def __init__(self, guild, roles=()):
        self.id, self.guild, self.bot = MEMBER, guild, False
        self.roles = list(roles)
        self.nick = "[SD] Preservado"
        self.add_roles = AsyncMock(side_effect=self._add)
        self.remove_roles = AsyncMock(side_effect=self._remove)

    async def _add(self, role, **kwargs):
        if role.id not in {r.id for r in self.roles}:
            self.roles.append(role)

    async def _remove(self, role, **kwargs):
        self.roles = [r for r in self.roles if r.id != role.id]


class Guild:
    def __init__(self, guild_id):
        self.id = guild_id
        self.roles = []
        self.members = {}
        self.audit_events = []
        self.audit_error = None
        self.channels = {}
        self.create_role = AsyncMock(side_effect=self._create_role)
        self.fetch_member = AsyncMock(side_effect=self._fetch_member)

    async def fetch_roles(self):
        return list(self.roles)

    async def _create_role(self, *, name, permissions, **kwargs):
        role = Role(self.id * 10_000 + len(self.roles), name, permissions=permissions.value)
        self.roles.append(role)
        return role

    def get_role(self, role_id):
        return next((role for role in self.roles if role.id == role_id), None)

    def get_channel(self, channel_id):
        return self.channels.get(channel_id)

    async def _fetch_member(self, discord_id):
        if discord_id not in self.members:
            raise discord.NotFound(
                SimpleNamespace(status=404, reason="Not Found"), "Unknown Member"
            )
        return self.members[discord_id]

    async def audit_logs(self, *, limit, action, after=None, oldest_first=False):
        assert action == discord.AuditLogAction.member_role_update
        if self.audit_error is not None:
            raise self.audit_error
        rows = [entry for entry in self.audit_events if after is None or entry.id > after.id]
        for entry in sorted(rows, key=lambda entry: entry.id, reverse=not oldest_first)[:limit]:
            yield entry


@pytest_asyncio.fixture
async def bridge_setup(service_bundle):
    db, clock = service_bundle["database"], service_bundle["clock"]
    settings = service_bundle["settings"]
    courses = CourseManagementService(db, service_bundle["audit"], clock=clock)
    guilds = {guild_id: Guild(guild_id) for guild_id in (MAIN, REC, THIRD)}
    rank = Role(900, "Soldado", permissions=discord.Permissions.manage_roles.flag)
    guilds[MAIN].roles.append(rank)
    for index, spec in enumerate(CURRENT_COURSES):
        role = Role(10_000 + index, spec.completion_role_name)
        guilds[REC].roles.append(role)
        await courses.create_course(
            REC,
            MEMBER,
            internal_code=spec.internal_code,
            name=spec.name,
            description=spec.description,
            course_role_id=role.id,
            course_role_name=spec.completion_role_name,
        )
    await courses.create_course(
        MAIN,
        MEMBER,
        internal_code="legacy_course",
        name="Curso antigo",
        course_role_id=901,
        course_role_name="Curso antigo",
    )
    guilds[MAIN].roles.append(Role(901, "Curso antigo"))
    for guild_id in (MAIN, REC):
        if guild_id != MAIN:
            await service_bundle["members"].create_or_update(
                guild_id,
                MEMBER,
                discord_nick="Discord User",
                mta_nick="Choque_User",
                character_id="77",
                unit="BGR",
                rank_id=None,
                actor_id=MEMBER,
            )
        guilds[guild_id].members[MEMBER] = Member(
            guilds[guild_id], [rank] if guild_id == MAIN else []
        )
    bot = SimpleNamespace(get_guild=guilds.get, user=SimpleNamespace(id=999))
    await settings.set(MAIN, FLAG, True, MEMBER)
    await settings.set(MAIN, TARGET_SETTING, REC, MEMBER)
    await settings.set(REC, "identity_source_guild_id", MAIN, MEMBER)
    bridge = CourseQualificationBridge(
        db, settings, service_bundle["audit"], bot, MAIN, clock=clock
    )
    await bridge.provision_catalog()
    await bridge.ingest_audit()
    return SimpleNamespace(
        db=db,
        clock=clock,
        settings=settings,
        bridge=bridge,
        bot=bot,
        guilds=guilds,
        audit=service_bundle["audit"],
        operations=service_bundle["operations"],
        members=service_bundle["members"],
        training=service_bundle["training"],
        rank=rank,
    )


async def change(setup, guild_id, *, code="codigos_q", granted=True):
    setup.clock.advance(1)
    course = (await setup.bridge.courses(guild_id))[code]
    return await setup.operations.set_member_qualification(
        guild_id,
        MEMBER,
        course["id"],
        granted=granted,
        actor_id=MEMBER,
        reason="Alteração de qualificação para teste.",
        source="WEB",
        enqueue_discord_sync=False,
    )


async def shared(setup, code="codigos_q"):
    return await setup.db.fetchone(
        "SELECT * FROM course_shared_qualifications WHERE source_guild_id=? AND discord_id=? AND internal_code=?",
        (MAIN, MEMBER, code),
    )


async def role_for(setup, guild_id, code="codigos_q"):
    course = (await setup.bridge.courses(guild_id))[code]
    return setup.guilds[guild_id].get_role(course["course_role_id"])


async def drain(setup):
    for _ in range(30):
        if not await setup.bridge.deliver_one():
            return
    pytest.fail("Entrega não estabilizou dentro do limite de teste")


async def record_audit(setup, guild_id, *, added=(), removed=(), actor_id=777, event_at=None):
    guild = setup.guilds[guild_id]
    cursor = int(await setup.settings.get(MAIN, f"course_bridge_audit_cursor_{guild_id}") or 0)
    entry_id = max([cursor, *(entry.id for entry in guild.audit_events)]) + 1
    entry = SimpleNamespace(
        id=entry_id,
        user=SimpleNamespace(id=actor_id),
        target=SimpleNamespace(id=MEMBER),
        before=SimpleNamespace(roles=list(removed)),
        after=SimpleNamespace(roles=list(added)),
        created_at=datetime.fromtimestamp((event_at or setup.clock()) / 1000, UTC),
    )
    guild.audit_events.append(entry)
    return entry


async def test_bridge_requires_optin_and_verified_pair_and_ignores_third_guild(bridge_setup):
    s = bridge_setup
    assert (
        await s.db.fetchone(
            "SELECT 1 FROM guild_settings WHERE setting_key LIKE 'recruitment_courses_dc2_%'"
        )
        is None
    )
    assert await s.bridge.pair() == (MAIN, REC)
    await s.settings.set(MAIN, FLAG, False, MEMBER)
    assert await s.bridge.pair() is None
    assert await s.bridge.provision_catalog() == 0
    assert await s.bridge.ingest() == 0
    assert await s.bridge.deliver_one() is False
    await s.settings.set(MAIN, FLAG, True, MEMBER)
    await s.settings.set(REC, "identity_source_guild_id", THIRD, MEMBER)
    assert await s.bridge.pair() is None
    await s.settings.set(REC, "identity_source_guild_id", MAIN, MEMBER)
    member = Member(s.guilds[THIRD], [await role_for(s, REC)])
    before = Member(s.guilds[THIRD])
    assert await s.bridge.observe_roles(before, member) == set()
    await s.bridge.import_roles(THIRD, member)
    await s.bridge.member_joined(member)
    assert await shared(s) is None
    assert s.guilds[THIRD].fetch_member.await_count == 0


@pytest.mark.parametrize("invalid_target", [None, "", "not-a-guild", {}, -1, 0, MAIN, THIRD])
async def test_bridge_rejects_missing_malformed_self_or_unlinked_target(
    bridge_setup, invalid_target
):
    s = bridge_setup
    await s.settings.set(MAIN, TARGET_SETTING, invalid_target, MEMBER)
    assert await s.bridge.pair() is None
    assert await s.bridge.provision_catalog() == 0
    assert await s.bridge.ingest() == 0
    assert await s.bridge.deliver_one() is False
    assert (
        await s.db.fetchone(
            "SELECT 1 FROM guild_settings WHERE setting_key LIKE 'recruitment_courses_dc2_%'"
        )
        is None
    )


async def test_catalog_mirrors_seven_completions_without_staff_identity_or_agenda(bridge_setup):
    s = bridge_setup
    before_members = [dict(r) for r in await s.db.fetchall("SELECT * FROM members ORDER BY id")]
    assert await s.bridge.provision_catalog() == 7
    main, rec = await s.bridge.courses(MAIN), await s.bridge.courses(REC)
    assert set(main) == set(rec) == CURRENT_COURSE_CODES
    for code in main:
        assert main[code]["name"] == rec[code]["name"]
        assert main[code]["course_role_name"] == rec[code]["course_role_name"]
        assert main[code]["course_role_id"] != rec[code]["course_role_id"]
        assert main[code]["enrollment_status"] == "CLOSED"
        role = s.guilds[MAIN].get_role(main[code]["course_role_id"])
        assert role.permissions.value == 0
    old = await s.db.fetchone(
        "SELECT active FROM course_catalog WHERE internal_code='legacy_course'"
    )
    assert old["active"] == 0
    assert s.guilds[MAIN].get_role(901) is not None
    assert s.guilds[MAIN].create_role.await_count == 7
    for table in (
        "course_classes",
        "course_schedule_rules",
        "course_staff_roles",
        "course_instructor_profiles",
    ):
        assert await s.db.fetchone(f"SELECT 1 FROM {table} WHERE guild_id=?", (MAIN,)) is None
    assert before_members == [
        dict(r) for r in await s.db.fetchall("SELECT * FROM members ORDER BY id")
    ]
    assert s.guilds[MAIN].members[MEMBER].roles == [s.rank]
    assert s.guilds[MAIN].members[MEMBER].nick == "[SD] Preservado"


@pytest.mark.parametrize("origin,destination", [(MAIN, REC), (REC, MAIN)])
async def test_ledger_grant_revoke_bidirectional_and_restart_idempotent(
    bridge_setup, origin, destination
):
    s = bridge_setup
    await change(s, origin)
    assert await s.bridge.ingest() == 1
    await drain(s)
    for guild_id in (origin, destination):
        assert await role_for(s, guild_id) in s.guilds[guild_id].members[MEMBER].roles
        assert [
            r["internal_code"]
            for r in await s.operations.current_member_qualifications(guild_id, MEMBER)
        ] == ["codigos_q"]
    s.bridge = CourseQualificationBridge(s.db, s.settings, s.audit, s.bot, MAIN, clock=s.clock)
    assert await s.bridge.ingest() == 0
    assert await s.bridge.deliver_one() is False
    assert (await shared(s))["revision"] == 1
    await change(s, destination, granted=False)
    assert await s.bridge.ingest() == 1
    await drain(s)
    assert (await shared(s))["revision"] == 2
    for guild_id in (origin, destination):
        assert await role_for(s, guild_id) not in s.guilds[guild_id].members[MEMBER].roles
        assert await s.operations.current_member_qualifications(guild_id, MEMBER) == []


async def test_backfill_unions_roles_but_never_revives_explicit_revocation(bridge_setup):
    s = bridge_setup
    main_member, rec_member = s.guilds[MAIN].members[MEMBER], s.guilds[REC].members[MEMBER]
    main_member.roles.append(await role_for(s, MAIN, "copom"))
    rec_member.roles.append(await role_for(s, REC, "abordagem"))
    await s.bridge.import_roles(MAIN, main_member)
    await s.bridge.import_roles(REC, rec_member)
    await drain(s)
    for guild_id in (MAIN, REC):
        roles = s.guilds[guild_id].members[MEMBER].roles
        assert await role_for(s, guild_id, "copom") in roles
        assert await role_for(s, guild_id, "abordagem") in roles
    await change(s, MAIN, code="copom", granted=False)
    await s.bridge.ingest()
    await s.bridge.import_roles(REC, rec_member)
    assert (await shared(s, "copom"))["granted"] == 0
    await drain(s)
    assert await role_for(s, REC, "copom") not in rec_member.roles
    assert s.rank in main_member.roles


async def test_absent_destination_is_durable_and_resumes_when_member_joins(bridge_setup):
    s = bridge_setup
    returning = s.guilds[REC].members.pop(MEMBER)
    await change(s, MAIN)
    await s.bridge.ingest()
    await drain(s)
    row = await s.db.fetchone(
        "SELECT status FROM course_qualification_deliveries WHERE guild_id=?", (REC,)
    )
    assert row["status"] == "ABSENT"
    assert (await shared(s))["granted"] == 1
    s.guilds[REC].members[MEMBER] = returning
    await s.bridge.member_joined(returning)
    await drain(s)
    assert await role_for(s, REC) in returning.roles
    assert (
        await s.db.fetchone(
            "SELECT status FROM course_qualification_deliveries WHERE guild_id=?", (REC,)
        )
    )["status"] == "SENT"


async def test_role_failure_does_not_block_other_destination_and_retries(bridge_setup):
    s = bridge_setup
    role = await role_for(s, MAIN)
    role.permissions = discord.Permissions(manage_roles=True)
    await change(s, REC)
    await s.bridge.ingest()
    await drain(s)
    statuses = {
        r["guild_id"]: r["status"]
        for r in await s.db.fetchall("SELECT guild_id,status FROM course_qualification_deliveries")
    }
    assert statuses == {MAIN: "FAILED", REC: "SENT"}
    assert role not in s.guilds[MAIN].members[MEMBER].roles
    role.permissions = discord.Permissions.none()
    s.clock.advance(300_000)
    await drain(s)
    assert role in s.guilds[MAIN].members[MEMBER].roles


async def test_gateway_echo_is_noop_but_manual_role_removal_propagates(bridge_setup):
    s = bridge_setup
    before = Member(s.guilds[REC])
    await change(s, MAIN)
    await s.bridge.ingest()
    await drain(s)
    live = s.guilds[REC].members[MEMBER]
    role = await role_for(s, REC)
    await record_audit(s, REC, added=[role], actor_id=s.bot.user.id)
    managed = await s.bridge.observe_roles(before, live)
    assert role.id in managed
    assert (await shared(s))["revision"] == 1
    removed_from = Member(s.guilds[REC], live.roles)
    live.roles.remove(role)
    s.clock.advance(1)
    await record_audit(s, REC, removed=[role])
    await s.bridge.observe_roles(removed_from, live)
    assert (await shared(s))["granted"] == 0
    assert (await shared(s))["revision"] == 2
    await drain(s)
    assert await role_for(s, MAIN) not in s.guilds[MAIN].members[MEMBER].roles
    assert s.rank in s.guilds[MAIN].members[MEMBER].roles


async def test_old_gateway_payload_without_audit_change_never_regrants(bridge_setup):
    s = bridge_setup
    role = await role_for(s, REC)
    await change(s, MAIN)
    await s.bridge.ingest()
    await drain(s)
    stale_after = Member(s.guilds[REC], [role])
    await change(s, MAIN, granted=False)
    await s.bridge.ingest()
    await drain(s)
    assert role not in s.guilds[REC].members[MEMBER].roles
    await s.bridge.observe_roles(Member(s.guilds[REC]), stale_after)
    assert (await shared(s))["granted"] == 0
    assert (await shared(s))["revision"] == 2


async def test_incomplete_rec_catalog_preserves_principal_without_role_creation(bridge_setup):
    s = bridge_setup
    before = [
        dict(row)
        for row in await s.db.fetchall("SELECT * FROM course_catalog WHERE guild_id=?", (MAIN,))
    ]
    await s.db.execute(
        "UPDATE course_catalog SET active=0 WHERE guild_id=? AND internal_code='codigos_q'", (REC,)
    )
    with pytest.raises(RuntimeError, match="Catálogo REC2 incompleto"):
        await s.bridge.provision_catalog()
    assert s.guilds[MAIN].create_role.await_count == 7
    assert before == [
        dict(row)
        for row in await s.db.fetchall("SELECT * FROM course_catalog WHERE guild_id=?", (MAIN,))
    ]


async def test_provision_rejects_privileged_completion_role_without_changing_permissions(
    bridge_setup,
):
    s = bridge_setup
    role = await role_for(s, MAIN)
    role.permissions = discord.Permissions(administrator=True)
    with pytest.raises(RuntimeError, match="privilégios"):
        await s.bridge.provision_catalog()
    assert role.permissions.administrator
    role.edit.assert_not_awaited()


@pytest.mark.parametrize("origin,destination", [(MAIN, REC), (REC, MAIN)])
async def test_manual_completion_role_grant_is_recorded_and_mirrored(
    bridge_setup, origin, destination
):
    s = bridge_setup
    live = s.guilds[origin].members[MEMBER]
    before = Member(s.guilds[origin], live.roles)
    live.roles.append(await role_for(s, origin))
    await record_audit(s, origin, added=[await role_for(s, origin)])
    await s.bridge.observe_roles(before, live)
    await drain(s)
    assert (await shared(s))["granted"] == 1
    assert (await shared(s))["revision"] == 1
    assert await role_for(s, destination) in s.guilds[destination].members[MEMBER].roles
    for guild_id in (MAIN, REC):
        assert [
            row["internal_code"]
            for row in await s.operations.current_member_qualifications(guild_id, MEMBER)
        ] == ["codigos_q"]


async def test_historical_completion_import_is_idempotent_and_respects_newer_tombstone(
    bridge_setup,
):
    s = bridge_setup
    course = (await s.bridge.courses(REC))["codigos_q"]
    member = await s.db.fetchone(
        "SELECT id FROM members WHERE guild_id=? AND discord_id=?", (REC, MEMBER)
    )
    await s.db.execute(
        "INSERT INTO member_qualifications(guild_id,member_id,discord_id,course_name,result,responsible_id,recorded_at) VALUES(?,?,?,?,'APPROVED',?,?)",
        (REC, member["id"], MEMBER, course["name"], MEMBER, s.clock() - 60_000),
    )
    await s.bridge.import_history()
    assert (await shared(s))["granted"] == 1
    await s.bridge.import_history()
    assert (await shared(s))["revision"] == 1
    await change(s, MAIN, granted=False)
    await s.bridge.ingest()
    await s.bridge.import_history()
    assert (await shared(s))["granted"] == 0
    assert (await shared(s))["revision"] == 2
    await drain(s)
    for guild_id in (MAIN, REC):
        assert await role_for(s, guild_id) not in s.guilds[guild_id].members[MEMBER].roles


async def test_own_delayed_grant_echo_after_revoke_before_remote_removal_cannot_resurrect(
    bridge_setup,
):
    s = bridge_setup
    await change(s, MAIN)
    await s.bridge.ingest()
    await drain(s)
    role = await role_for(s, REC)
    live = s.guilds[REC].members[MEMBER]
    assert role in live.roles
    await change(s, MAIN, granted=False)
    await s.bridge.ingest()
    assert (await shared(s))["granted"] == 0
    # The old REST grant's gateway echo arrives while the remote revoke is still pending.
    assert role in live.roles
    await record_audit(s, REC, added=[role], actor_id=s.bot.user.id)
    await s.bridge.observe_roles(Member(s.guilds[REC]), live)
    assert (await shared(s))["granted"] == 0
    assert (await shared(s))["revision"] == 2
    await drain(s)
    assert role not in live.roles


async def test_restart_recovers_manual_audit_change_without_gateway_event(bridge_setup):
    s = bridge_setup
    await change(s, MAIN)
    await s.bridge.ingest()
    await drain(s)
    role = await role_for(s, REC)
    s.clock.advance(1)
    s.guilds[REC].members[MEMBER].roles.remove(role)
    await record_audit(s, REC, removed=[role])
    s.bridge = CourseQualificationBridge(s.db, s.settings, s.audit, s.bot, MAIN, clock=s.clock)
    await drain(s)
    assert (await shared(s))["granted"] == 0
    assert await role_for(s, MAIN) not in s.guilds[MAIN].members[MEMBER].roles


async def test_missing_audit_permission_pauses_unverifiable_deliveries(bridge_setup):
    s = bridge_setup
    await change(s, MAIN)
    await s.bridge.ingest()
    s.clock.advance(15_000)
    s.guilds[REC].audit_error = discord.Forbidden(
        SimpleNamespace(status=403, reason="Forbidden"), "Missing audit permission"
    )
    with pytest.raises(discord.Forbidden):
        await s.bridge.deliver_one()
    for guild_id in (MAIN, REC):
        s.guilds[guild_id].members[MEMBER].add_roles.assert_not_awaited()
    assert (await shared(s))["granted"] == 1


async def test_registration_created_after_ingest_is_projected_during_delivery(bridge_setup):
    s = bridge_setup
    newcomer = 789
    for guild_id in (MAIN, REC):
        fake = Member(s.guilds[guild_id])
        fake.id = newcomer
        s.guilds[guild_id].members[newcomer] = fake
    await s.members.create_or_update(
        MAIN,
        newcomer,
        discord_nick="Novo",
        mta_nick="Novo",
        character_id="88",
        unit="BGR",
        rank_id=None,
        actor_id=MEMBER,
    )
    course = (await s.bridge.courses(MAIN))["codigos_q"]
    await s.operations.set_member_qualification(
        MAIN,
        newcomer,
        course["id"],
        granted=True,
        actor_id=MEMBER,
        reason="Conclusão de curso antes do cadastro no REC2.",
        source="WEB",
        enqueue_discord_sync=False,
    )
    await s.bridge.ingest()
    assert (
        await s.db.fetchone(
            "SELECT 1 FROM qualification_changes WHERE guild_id=? AND discord_id=?", (REC, newcomer)
        )
        is None
    )
    await s.members.create_or_update(
        REC,
        newcomer,
        discord_nick="Novo",
        mta_nick="Novo",
        character_id="88",
        unit="BGR",
        rank_id=None,
        actor_id=MEMBER,
    )
    await drain(s)
    qualifications = await s.operations.current_member_qualifications(REC, newcomer)
    assert [row["internal_code"] for row in qualifications] == ["codigos_q"]
    assert await role_for(s, REC) in s.guilds[REC].members[newcomer].roles


async def test_catalog_rename_preserves_role_id_and_existing_holders(bridge_setup):
    s = bridge_setup
    role = await role_for(s, MAIN)
    role.name = "Nome antigo do curso"
    member = s.guilds[MAIN].members[MEMBER]
    member.roles.append(role)
    await s.bridge.provision_catalog()
    assert (await s.bridge.courses(MAIN))["codigos_q"]["course_role_id"] == role.id
    assert role in member.roles
    assert role.name == (await s.bridge.courses(REC))["codigos_q"]["course_role_name"]
    role.edit.assert_awaited_once()
    assert s.guilds[MAIN].create_role.await_count == 7


async def protect_role(setup, guild_id, kind):
    course = (await setup.bridge.courses(guild_id))["codigos_q"]
    role = await role_for(setup, guild_id)
    assert role.permissions.value == 0
    if kind == "rank":
        await setup.db.execute(
            "INSERT INTO ranks(guild_id,name,level,discord_role_id,created_at) VALUES(?,'Patente protegida',99,?,?)",
            (guild_id, role.id, setup.clock()),
        )
    elif kind == "rbac":
        await setup.db.execute(
            "INSERT INTO rbac_bindings(guild_id,role_id,profile,created_at) VALUES(?,?,'COMANDO',?)",
            (guild_id, role.id, setup.clock()),
        )
    else:
        await setup.db.execute(
            "INSERT INTO course_staff_roles(guild_id,course_id,staff_type,role_id,role_name,created_at,updated_at) VALUES(?,?,'INSTRUCTOR',?,?,?,?)",
            (guild_id, course["id"], role.id, role.name, setup.clock(), setup.clock()),
        )
    return role


@pytest.mark.parametrize("kind", ["rank", "rbac", "staff"])
async def test_zero_permission_protected_destination_role_is_never_granted(bridge_setup, kind):
    s = bridge_setup
    role = await protect_role(s, MAIN, kind)
    await change(s, REC)
    await s.bridge.ingest()
    await drain(s)
    assert role not in s.guilds[MAIN].members[MEMBER].roles
    s.guilds[MAIN].members[MEMBER].add_roles.assert_not_awaited()
    assert (
        await s.db.fetchone(
            "SELECT status FROM course_qualification_deliveries WHERE guild_id=?", (MAIN,)
        )
    )["status"] == "FAILED"
    assert await role_for(s, REC) in s.guilds[REC].members[MEMBER].roles


@pytest.mark.parametrize("kind", ["rank", "rbac", "staff"])
async def test_protected_source_role_is_not_imported_as_completion(bridge_setup, kind):
    s = bridge_setup
    role = await protect_role(s, REC, kind)
    member = s.guilds[REC].members[MEMBER]
    member.roles.append(role)
    await s.bridge.import_roles(REC, member)
    assert await shared(s) is None


@pytest.mark.parametrize("kind", ["rank", "rbac", "staff"])
async def test_protected_source_role_audit_is_not_a_completion_grant(bridge_setup, kind):
    s = bridge_setup
    role = await protect_role(s, REC, kind)
    await record_audit(s, REC, added=[role])
    await s.bridge.ingest_audit()
    assert await shared(s) is None


async def test_projection_repair_after_sent_delivery_and_late_registration_is_idempotent(
    bridge_setup,
):
    s = bridge_setup
    newcomer = 790
    for guild_id in (MAIN, REC):
        fake = Member(s.guilds[guild_id])
        fake.id = newcomer
        s.guilds[guild_id].members[newcomer] = fake
    await s.members.create_or_update(
        MAIN,
        newcomer,
        discord_nick="Novo",
        mta_nick="Novo",
        character_id="89",
        unit="BGR",
        rank_id=None,
        actor_id=MEMBER,
    )
    await s.operations.set_member_qualification(
        MAIN,
        newcomer,
        (await s.bridge.courses(MAIN))["codigos_q"]["id"],
        granted=True,
        actor_id=MEMBER,
        reason="Qualificação anterior ao cadastro REC2.",
        source="WEB",
        enqueue_discord_sync=False,
    )
    await s.bridge.ingest()
    await drain(s)
    deliveries = await s.db.fetchall(
        "SELECT status FROM course_qualification_deliveries WHERE discord_id=?", (newcomer,)
    )
    assert [row["status"] for row in deliveries] == ["SENT", "SENT"]
    await s.members.create_or_update(
        REC,
        newcomer,
        discord_nick="Novo",
        mta_nick="Novo",
        character_id="89",
        unit="BGR",
        rank_id=None,
        actor_id=MEMBER,
    )
    await s.bridge.repair_projections()
    await s.bridge.repair_projections()
    rows = await s.db.fetchall(
        "SELECT action FROM qualification_changes WHERE guild_id=? AND discord_id=?",
        (REC, newcomer),
    )
    assert [row["action"] for row in rows] == ["GRANT"]
    assert [row["result"] for row in await s.training.member_courses(REC, newcomer)] == ["APPROVED"]


async def test_revocation_delivered_before_older_backfill_grant(bridge_setup):
    s = bridge_setup
    await change(s, MAIN)
    await s.bridge.ingest()
    await drain(s)
    member = s.guilds[REC].members[MEMBER]
    member.roles.append(await role_for(s, REC, "abordagem"))
    await s.bridge.import_roles(REC, member)
    await change(s, MAIN, granted=False)
    await s.bridge.ingest()
    assert await s.bridge.deliver_one()
    assert await s.bridge.deliver_one()
    for guild_id in (MAIN, REC):
        assert await role_for(s, guild_id) not in s.guilds[guild_id].members[MEMBER].roles
    assert await role_for(s, MAIN, "abordagem") not in s.guilds[MAIN].members[MEMBER].roles
    await drain(s)
    assert await role_for(s, MAIN, "abordagem") in s.guilds[MAIN].members[MEMBER].roles


async def test_my_courses_main_includes_rec_completion_and_later_revocation(bridge_setup):
    s = bridge_setup
    await change(s, REC)
    await s.bridge.ingest()
    rows = await s.training.member_courses(MAIN, MEMBER)
    assert [(row["course_name"], row["result"]) for row in rows] == [("Códigos Q", "APPROVED")]
    await change(s, REC, granted=False)
    await s.bridge.ingest()
    rows = await s.training.member_courses(MAIN, MEMBER)
    assert [(row["course_name"], row["result"]) for row in rows] == [("Códigos Q", "REVOKED")]


class CatalogMessage:
    def __init__(self, channel, message_id, author, embed):
        self.id, self.author, self.embeds = message_id, author, [embed]
        self.jump_url = f"https://discord.com/channels/{MAIN}/{channel.id}/{message_id}"
        self.edit = AsyncMock(side_effect=self._edit)

    async def _edit(self, *, embed, **kwargs):
        self.embeds = [embed]


class CatalogChannel:
    def __init__(self, bot_user):
        self.id, self.bot_user = 55_555, bot_user
        self.messages = {}
        self.send = AsyncMock(side_effect=self._send)

    async def _send(self, *, embed, **kwargs):
        message = CatalogMessage(self, len(self.messages) + 1, self.bot_user, embed)
        self.messages[message.id] = message
        return message

    async def fetch_message(self, message_id):
        if message_id not in self.messages:
            raise discord.NotFound(
                SimpleNamespace(status=404, reason="Not Found"), "Unknown Message"
            )
        return self.messages[message_id]

    async def history(self, *, limit):
        for message in list(self.messages.values())[-limit:]:
            yield message


async def test_catalog_message_has_all_courses_and_link_and_edits_without_duplicate_controls(
    bridge_setup,
):
    s = bridge_setup
    channel = CatalogChannel(s.bot.user)
    s.guilds[MAIN].channels[channel.id] = channel
    await s.settings.set(MAIN, "course_catalog_channel_id", channel.id, MEMBER)
    await s.bridge.refresh_catalog_message()
    channel.send.assert_awaited_once()
    sent = channel.send.call_args.kwargs
    assert sent.get("view") is None
    assert not sent["allowed_mentions"].roles
    message = next(iter(channel.messages.values()))
    embed = message.embeds[0]
    for course in CURRENT_COURSES:
        assert course.name in embed.description
    assert COURSE_DISCORD_INVITE_URL in " ".join(field.value for field in embed.fields)
    assert "REC2" in " ".join(field.value for field in embed.fields)
    await s.bridge.refresh_catalog_message()
    channel.send.assert_awaited_once()
    assert message.edit.call_args.kwargs["view"] is None
    panel = await s.settings.get_panel(MAIN, "COURSE_CATALOG")
    assert panel["message_id"] == message.id
    # A message accepted before a crash is recovered from channel history if its DB pointer was lost.
    await s.db.execute(
        "DELETE FROM panels WHERE guild_id=? AND panel_type='COURSE_CATALOG'", (MAIN,)
    )
    await s.bridge.refresh_catalog_message()
    channel.send.assert_awaited_once()
    assert len(channel.messages) == 1
    assert (await s.settings.get_panel(MAIN, "COURSE_CATALOG"))["message_id"] == message.id


async def test_catalog_does_not_overwrite_another_authors_message(bridge_setup):
    s = bridge_setup
    channel = CatalogChannel(s.bot.user)
    s.guilds[MAIN].channels[channel.id] = channel
    message = CatalogMessage(
        channel, 500, SimpleNamespace(id=888), discord.Embed(title="Anotação humana")
    )
    channel.messages[message.id] = message
    await s.settings.set(MAIN, "course_catalog_channel_id", channel.id, MEMBER)
    await s.settings.upsert_panel(MAIN, "COURSE_CATALOG", channel.id, message.id)
    with pytest.raises(RuntimeError, match="outro autor"):
        await s.bridge.refresh_catalog_message()
    message.edit.assert_not_awaited()
    channel.send.assert_not_awaited()


async def test_bootstrap_stale_peer_snapshot_cannot_override_manual_revoke_after_baseline(
    bridge_setup,
):
    s = bridge_setup
    baseline = int(await s.settings.get(MAIN, "course_bridge_baseline_at"))
    role_main = await role_for(s, MAIN)
    role_rec = await role_for(s, REC)
    s.guilds[MAIN].members[MEMBER].roles.append(role_main)
    s.guilds[REC].members[MEMBER].roles.append(role_rec)
    s.clock.advance(10)
    s.guilds[MAIN].members[MEMBER].roles.remove(role_main)
    revoke_at = s.clock()
    await record_audit(s, MAIN, removed=[role_main])
    # A long member enumeration sees the stale course role on the other server later.
    s.clock.advance(10)
    await s.bridge.import_roles(REC, s.guilds[REC].members[MEMBER])
    assert (await shared(s))["granted"] == 1
    assert (await shared(s))["event_at"] == baseline
    await s.bridge.ingest_audit()
    assert (await shared(s))["granted"] == 0
    assert (await shared(s))["event_at"] == revoke_at
    await drain(s)
    assert role_rec not in s.guilds[REC].members[MEMBER].roles


async def test_unknown_actor_on_unrelated_role_does_not_block_course_deliveries(bridge_setup):
    s = bridge_setup
    entry = await record_audit(s, MAIN, added=[s.rank])
    entry.user = None
    await change(s, REC)
    await s.bridge.ingest()
    assert await s.bridge.ingest_audit()
    await drain(s)
    assert await role_for(s, MAIN) in s.guilds[MAIN].members[MEMBER].roles
    assert int(await s.settings.get(MAIN, f"course_bridge_audit_cursor_{MAIN}")) == entry.id


async def test_explicit_qualification_role_mapping_remains_importable_and_deliverable(bridge_setup):
    s = bridge_setup
    for guild_id in (MAIN, REC):
        role = await role_for(s, guild_id)
        await s.db.execute(
            "INSERT INTO discord_role_mappings(guild_id,discord_role_id,mapping_type,internal_code,display_name,created_at,updated_at) VALUES(?,?,'QUALIFICATION','codigos_q',?,?,?)",
            (guild_id, role.id, role.name, s.clock(), s.clock()),
        )
        assert await s.bridge.protected_role(guild_id, role.id) is None
    assert await s.bridge.provision_catalog() == 7
    rec_member = s.guilds[REC].members[MEMBER]
    rec_member.roles.append(await role_for(s, REC))
    await s.bridge.import_roles(REC, rec_member)
    assert (await shared(s))["granted"] == 1
    await drain(s)
    for guild_id in (MAIN, REC):
        assert await role_for(s, guild_id) in s.guilds[guild_id].members[MEMBER].roles
    assert [
        row["status"]
        for row in await s.db.fetchall("SELECT status FROM course_qualification_deliveries")
    ] == ["SENT", "SENT"]


async def test_new_individual_evaluation_after_bootstrap_syncs_on_live_worker_tick(bridge_setup):
    from cogs.course_bridge_system import CourseBridgeSystem

    s = bridge_setup
    await s.settings.set(MAIN, "course_bridge_backfill_done", True, MEMBER)
    cog = object.__new__(CourseBridgeSystem)
    cog.bot, cog.bridge, cog.prepared = s.bot, s.bridge, True
    cog.next_catalog_refresh = s.clock() + 1_800_000
    course = (await s.bridge.courses(REC))["codigos_q"]
    member = await s.db.fetchone(
        "SELECT id FROM members WHERE guild_id=? AND discord_id=?", (REC, MEMBER)
    )
    s.clock.advance(100)
    await s.db.execute(
        "INSERT INTO member_qualifications(guild_id,member_id,discord_id,course_name,result,responsible_id,recorded_at) VALUES(?,?,?,?,'APPROVED',?,?)",
        (REC, member["id"], MEMBER, course["name"], MEMBER, s.clock()),
    )
    await CourseBridgeSystem.reconcile.coro(cog)
    assert (await shared(s))["granted"] == 1
    for guild_id in (MAIN, REC):
        assert await role_for(s, guild_id) in s.guilds[guild_id].members[MEMBER].roles
    await change(s, MAIN, granted=False)
    await CourseBridgeSystem.reconcile.coro(cog)
    await CourseBridgeSystem.reconcile.coro(cog)
    assert (await shared(s))["granted"] == 0
    assert (await shared(s))["revision"] == 2
    for guild_id in (MAIN, REC):
        assert await role_for(s, guild_id) not in s.guilds[guild_id].members[MEMBER].roles


async def test_bootstrap_course_ingest_is_bounded_per_worker_tick():
    from cogs.course_bridge_system import CourseBridgeSystem

    bridge = SimpleNamespace(
        pair=AsyncMock(return_value=(MAIN, REC)),
        ingest_audit=AsyncMock(return_value=True),
        provision_catalog=AsyncMock(),
        ingest=AsyncMock(return_value=500),
        import_history=AsyncMock(),
        repair_projections=AsyncMock(),
        deliver_one=AsyncMock(return_value=False),
        settings=SimpleNamespace(get=AsyncMock(return_value=True)),
        clock=lambda: 0,
    )
    cog = object.__new__(CourseBridgeSystem)
    cog.bot = SimpleNamespace()
    cog.bridge = bridge
    cog.prepared = False
    cog.next_catalog_refresh = 1_800_000

    await CourseBridgeSystem.reconcile.coro(cog)

    # One bootstrap batch and one regular worker batch are enough; the next
    # tick continues from the stored cursor rather than spinning indefinitely.
    assert bridge.ingest.await_count == 2
