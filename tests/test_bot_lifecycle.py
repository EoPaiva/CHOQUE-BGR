from __future__ import annotations

import asyncio
import sqlite3
from unittest.mock import AsyncMock

import aiosqlite
import pytest
from discord.ext import commands, tasks

import choque.bot as bot_module
from choque.bot import ChoqueBot
from choque.config import AppConfig, Branding
from choque.database import Database
from choque.settings import SettingsService


@pytest.fixture
def config(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(bot_module, "COGS", ())
    return AppConfig(
        token=None,
        database_path=tmp_path / "lifecycle.db",
        legacy_database_path=tmp_path / "absent-legacy.db",
        default_guild_id=None,
        log_level="INFO",
        branding=Branding(),
    )


@pytest.mark.parametrize("stage", ["open", "migration", "legacy", "cog"])
async def test_close_releases_database_after_partial_setup(config, monkeypatch, stage):
    async def fail(*args, **kwargs):
        raise RuntimeError("setup failed")

    if stage == "open":

        async def partial_open(database):
            database.connection = await aiosqlite.connect(database.path)
            raise RuntimeError("setup failed")

        monkeypatch.setattr(Database, "open", partial_open)
    elif stage == "migration":
        monkeypatch.setattr(Database, "_migrate", fail)
    elif stage == "legacy":
        monkeypatch.setattr(SettingsService, "import_legacy", fail)
    else:

        async def load_extension(bot, extension):
            if extension == "test.failed_extension":
                raise RuntimeError("setup failed")
            cog = LifecycleCog(bot.services.database)
            await bot.add_cog(cog)
            await cog.started.wait()

        monkeypatch.setattr(bot_module, "COGS", ("test.owned_extension", "test.failed_extension"))
        monkeypatch.setattr(ChoqueBot, "load_extension", load_extension)

    bot = ChoqueBot(config, check_mode=True)
    try:
        with pytest.raises(RuntimeError, match="setup failed"):
            await bot.setup_hook()
        database = bot._database
        assert database is not None
        assert not bot._initialized
        cog = bot.get_cog("LifecycleCog")
    finally:
        await bot.close()
    assert database.connection is None
    await bot.close()
    assert database.connection is None
    if stage == "cog":
        assert cog.unloaded == 1
        assert sorted(cog.finalized) == ["loop", "task"]


class LifecycleCog(commands.Cog):
    def __init__(self, database):
        self.database = database
        self.started = asyncio.Event()
        self.finalized = []
        self.unloaded = 0
        self.pending = {1: asyncio.create_task(self.run_owned("task"))}
        self.loop.start()

    async def run_owned(self, label):
        try:
            await asyncio.Event().wait()
        finally:
            # Cancellation cleanup still needs a live connection.
            await self.database.fetchone("SELECT 1")
            self.finalized.append(label)

    @tasks.loop(seconds=60)
    async def loop(self):
        self.started.set()
        await self.run_owned("loop")

    def cog_unload(self):
        self.unloaded += 1
        self.loop.cancel()
        for task in self.pending.values():
            task.cancel()
        self.pending.clear()


@pytest.mark.parametrize("check_mode", [True, False])
async def test_shutdown_drains_owned_cog_tasks_before_database_close(config, check_mode):
    bot = ChoqueBot(config, check_mode=check_mode)
    unrelated = asyncio.create_task(asyncio.Event().wait())
    try:
        await bot.setup_hook()
        database = bot.services.database
        await database.execute("INSERT INTO bot_runtime VALUES (?, ?, ?, ?)", (123, 0, 0, 0))
        cog = LifecycleCog(database)
        await bot.add_cog(cog)
        await cog.started.wait()
        owned = tuple(cog.pending.values()) + (cog.loop.get_task(),)

        await asyncio.gather(bot.close(), bot.close())
        await bot.close()

        assert database.connection is None
        assert cog.unloaded == 1
        assert sorted(cog.finalized) == ["loop", "task"]
        assert all(task.done() for task in owned)
        assert not unrelated.done()
        with sqlite3.connect(config.database_path) as connection:
            clean_shutdown = connection.execute(
                "SELECT clean_shutdown FROM bot_runtime WHERE guild_id=123"
            ).fetchone()[0]
        assert clean_shutdown == int(not check_mode)
    finally:
        unrelated.cancel()
        await asyncio.gather(unrelated, return_exceptions=True)
        await bot.close()


async def test_worker_failure_does_not_skip_other_cleanup(config):
    bot = ChoqueBot(config, check_mode=True)
    await bot.setup_hook()
    database = bot.services.database
    cog = LifecycleCog(database)
    await bot.add_cog(cog)
    await cog.started.wait()
    bot.web_action_worker.close = AsyncMock(side_effect=RuntimeError("worker failed"))
    bot.recruitment_analysis_worker.close = AsyncMock()

    with pytest.raises(RuntimeError, match="worker failed"):
        await bot.close()

    bot.recruitment_analysis_worker.close.assert_awaited_once()
    assert database.connection is None
    assert cog.unloaded == 1
    assert sorted(cog.finalized) == ["loop", "task"]
    with pytest.raises(RuntimeError, match="worker failed"):
        await bot.close()
