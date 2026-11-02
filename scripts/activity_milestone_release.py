"""Reuse the verified symbol overlay for the authorized hours-medal release."""

from __future__ import annotations

import argparse
import ast
import asyncio
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

_support_path = Path(__file__).with_name("_support.py")
if not _support_path.is_file():
    _support_path = Path(__file__).with_name("ranking_tag_release.py")
_spec = importlib.util.spec_from_file_location("_isolated_medal_release_support", _support_path)
release = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release)

TARGET = "cogs/activity_commands.py"
release.TARGETS = {
    TARGET: {
        "MILESTONE_FOOTER": ["MILESTONE_FOOTER", "MILESTONE_HOURS", "MILESTONE_DELIVERY_DELAY"],
        "ActivityCommands": ["ActivityCommands"],
    }
}


def rehearse(root, stage, candidates):
    sandbox = stage / "rehearsal"
    sandbox.mkdir(mode=0o700)
    for folder in ("choque", "cogs", "command_center"):
        for source in (root / folder).rglob("*.py"):
            target = sandbox / source.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source.read_bytes())
    (sandbox / TARGET).write_bytes(candidates[TARGET])
    probe = """
from types import SimpleNamespace
from choque.config import Branding
from cogs.activity_commands import ActivityCommands,MILESTONE_HOURS,MILESTONE_DELIVERY_DELAY
assert MILESTONE_HOURS==tuple(range(100,1001,100)) and MILESTONE_DELIVERY_DELAY>=2
c=ActivityCommands.__new__(ActivityCommands); c.bot=SimpleNamespace(config=SimpleNamespace(branding=Branding()))
for h in MILESTONE_HOURS:
    e=c._milestone_embed(SimpleNamespace(display_name='SDK rehearsal',mention='<@1>'),total_ms=h*3600000,hours=h)
    assert e.footer.text.endswith('H'+str(h)) and len(e)<6000
    assert e.description.count('<@1>')==1 and 'SDK rehearsal' not in e.description
assert callable(ActivityCommands._publish_milestone_announcement)
print('MEDALS_SDK_REHEARSAL_OK')
"""
    subprocess.run(
        [sys.executable, "-I", "-c", f"import sys; sys.path.insert(0,{str(sandbox)!r});" + probe],
        cwd=sandbox,
        check=True,
    )


release.rehearse = rehearse


def build(root, stage, base):
    old = subprocess.check_output(["git", "show", f"{base}:{TARGET}"], cwd=root).decode("utf-8-sig")
    new = (root / TARGET).read_text(encoding="utf-8-sig")
    old_nodes, new_nodes = release.named_nodes(old), release.named_nodes(new)
    for name, names in release.TARGETS[TARGET].items():
        for item in names:
            if (
                item != name
                and item in old_nodes
                and release.fingerprint(old_nodes[item]) != release.fingerprint(new_nodes[item])
            ):
                raise RuntimeError("Existing shared constant changed: " + item)
    changes = {
        name: dict(
            before_ast=release.fingerprint(old_nodes[name]),
            source="\n\n".join(
                ast.get_source_segment(new, new_nodes[n])
                for n in names
                if n == name or n not in old_nodes
            ),
        )
        for name, names in release.TARGETS[TARGET].items()
    }
    release.patch_source(old.encode(), changes)
    stage.mkdir(parents=True, exist_ok=False)
    (stage / "payload.json").write_text(
        json.dumps(dict(targets={TARGET: changes}), ensure_ascii=False), encoding="utf-8"
    )
    shutil.copyfile(__file__, stage / "release.py")
    shutil.copyfile(Path(release.__file__), stage / "_support.py")
    print(json.dumps({p.name: release.sha(p.read_bytes()) for p in stage.iterdir()}))


async def report(root, guild_id, live):
    """Aggregate only; never print member names, tokens, or individual hours."""
    import aiosqlite

    from choque.activity import ActivityService
    from choque.shifts import ShiftService

    class ReadOnly:
        async def fetchall(self, sql, params=()):
            return await (await connection.execute(sql, params)).fetchall()

        async def fetchone(self, sql, params=()):
            return await (await connection.execute(sql, params)).fetchone()

    async with aiosqlite.connect(
        (root / "data/choque_bgr.db").as_uri() + "?mode=ro", uri=True
    ) as connection:
        connection.row_factory = aiosqlite.Row
        db = ReadOnly()
        service = ActivityService(db, None, None, ShiftService(db, None, None))
        candidates = await service.milestone_candidates(guild_id)
        results = {
            str(h): dict(eligible=sum(int(r["total_ms"]) >= h * 3600000 for r in candidates))
            for h in range(100, 1001, 100)
        }
        awards = await db.fetchall(
            "SELECT milestone_hours,status,COUNT(*) n FROM activity_milestone_awards WHERE guild_id=? GROUP BY milestone_hours,status",
            (guild_id,),
        )
        for row in awards:
            if str(row["milestone_hours"]) in results:
                results[str(row["milestone_hours"])][str(row["status"])] = row["n"]
        if live:
            import discord

            from choque.config import AppConfig
            from choque.settings import SettingsService

            settings = SettingsService(db)
            async with discord.Client(intents=discord.Intents.none()) as client:
                await client.login(AppConfig.load().token)
                guild = await client.fetch_guild(guild_id)
                roles = {r.id: r for r in await guild.fetch_roles()}
                member_ids = {int(r["discord_id"]) for r in candidates}
                members = {}
                for discord_id in member_ids:
                    try:
                        members[discord_id] = await guild.fetch_member(discord_id)
                    except discord.NotFound:
                        pass
                    await asyncio.sleep(0.25)
                for h in range(100, 1001, 100):
                    key = (
                        "activity_milestone_role_id"
                        if h == 100
                        else f"activity_milestone_role_{h}_id"
                    )
                    role = roles.get(int(await settings.get(guild_id, key) or 0))
                    eligible = [r for r in candidates if int(r["total_ms"]) >= h * 3600000]
                    results[str(h)].update(
                        role_id=role.id if role else None,
                        safe=bool(
                            role
                            and not role.managed
                            and not role.is_default()
                            and role.permissions.value == 0
                        ),
                        present=sum(int(r["discord_id"]) in members for r in eligible),
                        granted=sum(
                            role in members[int(r["discord_id"])].roles
                            for r in eligible
                            if int(r["discord_id"]) in members
                        ),
                    )
        print(json.dumps(dict(guild_id=guild_id, tiers=results)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "phase", choices=["build", "prepare", "apply", "verify", "rollback", "report"]
    )
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--stage", type=Path)
    parser.add_argument("--base", default="HEAD")
    parser.add_argument("--guild", type=int, default=1146622062895579186)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    if args.phase == "report":
        sys.path.insert(0, str(root))
        asyncio.run(report(root, args.guild, args.live))
        return
    stage = args.stage.resolve()
    if stage == root or stage.name in {"choque", "cogs", "scripts", "data"}:
        raise RuntimeError("Unsafe stage")
    if args.phase == "build":
        build(root, stage, args.base)
    elif args.phase == "prepare":
        release.prepare(root, stage)
    elif args.phase == "apply":
        release.install(root, stage)
    elif args.phase == "verify":
        release.verify(root, stage)
    else:
        release.install(root, stage, rollback=True)


if __name__ == "__main__":
    main()
