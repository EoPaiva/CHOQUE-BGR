from __future__ import annotations

import asyncio

import pytest

from choque.discord_rate_limit import DiscordRestThrottle


@pytest.mark.asyncio
async def test_throttle_counts_actual_attempts_and_waits_after_budget() -> None:
    now = 0.0
    sleeps: list[float] = []

    async def sleep(delay: float) -> None:
        nonlocal now
        sleeps.append(delay)
        now += delay

    throttle = DiscordRestThrottle(
        max_requests=2,
        window_seconds=30.0,
        clock=lambda: now,
        sleeper=sleep,
    )

    await throttle.acquire()
    await throttle.acquire()
    await throttle.acquire()

    assert sleeps == [30.0]


@pytest.mark.asyncio
async def test_trace_hook_gates_each_request_attempt() -> None:
    calls: list[str] = []
    throttle = DiscordRestThrottle(max_requests=2, window_seconds=30.0)

    async def request() -> None:
        await throttle._on_request_start(None, None, None)  # type: ignore[arg-type]
        calls.append("request")

    await asyncio.gather(request(), request())

    assert calls == ["request", "request"]
