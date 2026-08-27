"""Process-wide pacing for Discord REST requests.

Discloud applies a process-level request budget that is lower than Discord's
per-route limits.  discord.py already handles Discord's bucket headers, but a
startup/recovery burst can still exceed Discloud's budget before those buckets
are known.  This small limiter is attached to aiohttp's public trace hook so
it also counts retries made inside discord.py's HTTP client.
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable
from time import monotonic
from typing import Any

import aiohttp


class DiscordRestThrottle:
    """Bound actual Discord REST attempts to a rolling process-wide budget."""

    def __init__(
        self,
        *,
        max_requests: int = 180,
        window_seconds: float = 30.0,
        clock: Callable[[], float] = monotonic,
        sleeper: Callable[[float], Awaitable[Any]] = asyncio.sleep,
    ) -> None:
        if max_requests < 1:
            raise ValueError("max_requests must be positive")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._clock = clock
        self._sleeper = sleeper
        self._timestamps: deque[float] = deque()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        """Wait for a slot and reserve it before an HTTP attempt starts."""
        while True:
            async with self._lock:
                now = self._clock()
                cutoff = now - self.window_seconds
                while self._timestamps and self._timestamps[0] <= cutoff:
                    self._timestamps.popleft()
                if len(self._timestamps) < self.max_requests:
                    self._timestamps.append(now)
                    return
                delay = max(0.001, self._timestamps[0] + self.window_seconds - now)
            await self._sleeper(delay)

    def trace_config(self) -> aiohttp.TraceConfig:
        """Return an aiohttp trace config that gates every REST attempt."""
        config = aiohttp.TraceConfig()
        config.on_request_start.append(self._on_request_start)
        return config

    async def _on_request_start(
        self,
        _session: aiohttp.ClientSession,
        _trace_config_ctx: Any,
        _params: aiohttp.TraceRequestStartParams,
    ) -> None:
        await self.acquire()
