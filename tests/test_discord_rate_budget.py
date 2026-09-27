from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace

from aiohttp import ClientSession, web
from yarl import URL

from choque.bot import ChoqueBot
from choque.config import AppConfig, Branding
from choque.discord_rate_budget import DiscordRequestBudget, make_discord_http_trace


def test_bot_installs_physical_http_request_budget(tmp_path: Path) -> None:
    bot = ChoqueBot(
        AppConfig(None, tmp_path / "bot.db", tmp_path / "legacy.db", 1, "INFO", Branding()),
        check_mode=True,
    )
    assert bot.http.http_trace is not None
    assert bot.http.http_trace.on_request_headers_sent


def test_background_requests_wait_while_interactions_keep_capacity() -> None:
    class Clock:
        now = 100.0

        def __init__(self) -> None:
            self.sleeps: list[float] = []

        async def sleep(self, seconds: float) -> None:
            self.sleeps.append(seconds)
            self.now += seconds
            await asyncio.sleep(0)

    async def scenario() -> None:
        clock = Clock()
        budget = DiscordRequestBudget(
            total_limit=4,
            background_limit=2,
            window_seconds=30.0,
            clock=lambda: clock.now,
            sleep=clock.sleep,
        )
        await budget.acquire("GET", "guilds")
        await budget.acquire("GET", "guilds")
        await budget.acquire("POST", "interactions", priority=True)
        assert clock.sleeps == []
        await budget.acquire("PATCH", "channels")
        assert clock.sleeps == [30.0]

    asyncio.run(scenario())


def test_total_budget_applies_to_priority_requests_too() -> None:
    async def scenario() -> None:
        now = 0.0
        waits: list[float] = []

        async def sleep(seconds: float) -> None:
            nonlocal now
            waits.append(seconds)
            now += seconds

        budget = DiscordRequestBudget(
            total_limit=3,
            background_limit=1,
            window_seconds=30,
            clock=lambda: now,
            sleep=sleep,
        )
        await budget.acquire("GET", "guilds")
        await budget.acquire("POST", "interactions", priority=True)
        await budget.acquire("POST", "interactions", priority=True)
        await budget.acquire("POST", "interactions", priority=True)
        assert waits == [30.0]

    asyncio.run(scenario())


def test_concurrent_requests_stay_within_rolling_window() -> None:
    async def scenario() -> None:
        now = 0.0
        grants: list[float] = []

        async def sleep(seconds: float) -> None:
            nonlocal now
            now += seconds
            await asyncio.sleep(0)

        budget = DiscordRequestBudget(
            total_limit=3,
            background_limit=2,
            window_seconds=30,
            clock=lambda: now,
            sleep=sleep,
        )

        async def request(index: int) -> None:
            await budget.acquire("GET", "guilds", priority=index % 4 == 0)
            grants.append(now)

        await asyncio.gather(*(request(index) for index in range(12)))
        assert len(grants) == 12
        assert all(sum(start <= value < start + 30 for value in grants) <= 3 for start in grants)

    asyncio.run(scenario())


def test_trace_only_budgets_discord_api_and_redacts_route_ids() -> None:
    async def scenario() -> None:
        budget = DiscordRequestBudget(total_limit=4, background_limit=2)
        calls: list[tuple[str, str, bool]] = []

        async def acquire(method: str, family: str, *, priority: bool = False) -> None:
            calls.append((method, family, priority))

        budget.acquire = acquire  # type: ignore[method-assign]
        callback = make_discord_http_trace(budget).on_request_headers_sent[0]
        for url in (
            "https://discord.com/api/v10/guilds/123/members/456",
            "https://discord.com/api/v10/interactions/123/private-token/callback",
            "https://example.com/api/v10/guilds/123",
        ):
            await callback(None, None, SimpleNamespace(url=URL(url), method="GET"))
        assert calls == [("GET", "guilds", False), ("GET", "interactions", True)]

    asyncio.run(scenario())


def test_trace_budgets_each_physical_redirect_request(monkeypatch) -> None:
    async def scenario() -> None:
        monkeypatch.setattr("choque.discord_rate_budget._DISCORD_HOSTS", frozenset({"127.0.0.1"}))
        app = web.Application()

        async def redirect(_request):
            raise web.HTTPFound("/api/v10/channels/2")

        async def answer(_request):
            return web.Response(text="ok")

        app.router.add_get("/api/v10/guilds/1", redirect)
        app.router.add_get("/api/v10/channels/2", answer)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        try:
            port = site._server.sockets[0].getsockname()[1]
            budget = DiscordRequestBudget(total_limit=4, background_limit=2)
            calls: list[str] = []

            async def acquire(_method: str, family: str, *, priority: bool = False) -> None:
                calls.append(family)

            budget.acquire = acquire  # type: ignore[method-assign]
            async with ClientSession(trace_configs=[make_discord_http_trace(budget)]) as session:
                async with session.get(f"http://127.0.0.1:{port}/api/v10/guilds/1") as response:
                    assert response.status == 200
            assert calls == ["guilds", "channels"]
        finally:
            await runner.cleanup()

    asyncio.run(scenario())


def test_trace_budgets_aiohttp_connection_retry(monkeypatch) -> None:
    async def scenario() -> None:
        monkeypatch.setattr("choque.discord_rate_budget._DISCORD_HOSTS", frozenset({"127.0.0.1"}))
        attempts = 0

        async def handle(reader, writer):
            nonlocal attempts
            await reader.readuntil(b"\r\n\r\n")
            attempts += 1
            if attempts == 2:
                writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nOK")
                await writer.drain()
            writer.close()
            await writer.wait_closed()

        server = await asyncio.start_server(handle, "127.0.0.1", 0)
        try:
            port = server.sockets[0].getsockname()[1]
            budget = DiscordRequestBudget(total_limit=4, background_limit=2)
            calls: list[str] = []

            async def acquire(_method: str, family: str, *, priority: bool = False) -> None:
                calls.append(family)

            budget.acquire = acquire  # type: ignore[method-assign]
            async with ClientSession(trace_configs=[make_discord_http_trace(budget)]) as session:
                async with session.get(f"http://127.0.0.1:{port}/api/v10/guilds/1") as response:
                    assert await response.text() == "OK"
            assert attempts == 2
            assert calls == ["guilds", "guilds"]
        finally:
            server.close()
            await server.wait_closed()

    asyncio.run(scenario())
