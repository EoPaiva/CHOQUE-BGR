"""Shared pacing of physical Discord HTTP requests below the host's safety ceiling.

discord.py already handles per-route 429s.  The hosting provider additionally
terminates the process at 300 requests in any 30-second window, regardless of
whether Discord would accept or retry them.  An aiohttp trace covers retries as
well as the first attempt, unlike wrapping HTTPClient.request.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import Counter, deque
from collections.abc import Awaitable, Callable

from aiohttp import TraceConfig

LOGGER = logging.getLogger(__name__)
WINDOW_SECONDS = 30.0
TOTAL_LIMIT = 210
BACKGROUND_LIMIT = 170
_DISCORD_HOSTS = frozenset({"discord.com", "discordapp.com"})
_KNOWN_FAMILIES = frozenset(
    {"applications", "channels", "gateway", "guilds", "interactions", "oauth2", "users", "webhooks"}
)


class DiscordRequestBudget:
    def __init__(
        self,
        *,
        total_limit: int = TOTAL_LIMIT,
        background_limit: int = BACKGROUND_LIMIT,
        window_seconds: float = WINDOW_SECONDS,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        if not 0 < background_limit < total_limit or window_seconds <= 0:
            raise ValueError("Invalid Discord request budget")
        self.total_limit = total_limit
        self.background_limit = background_limit
        self.window_seconds = window_seconds
        self._clock = clock
        self._sleep = sleep
        self._lock = asyncio.Lock()
        self._requests: deque[tuple[float, bool, str]] = deque()
        self._last_log_at = float("-inf")

    async def acquire(self, method: str, family: str, *, priority: bool = False) -> None:
        # Wait outside the lock so interaction callbacks can use their reserve
        # while a large reconciliation batch is being paced.
        while True:
            async with self._lock:
                now = self._clock()
                cutoff = now - self.window_seconds
                while self._requests and self._requests[0][0] <= cutoff:
                    self._requests.popleft()
                background = [entry for entry in self._requests if entry[1]]
                full = len(self._requests) >= self.total_limit
                background_full = not priority and len(background) >= self.background_limit
                if not full and not background_full:
                    self._requests.append((now, not priority, family))
                    return
                oldest = self._requests[0][0] if full else background[0][0]
                wait_seconds = max(0.001, oldest + self.window_seconds - now)
                if now - self._last_log_at >= self.window_seconds:
                    counts = Counter(entry[2] for entry in self._requests)
                    LOGGER.warning(
                        "Discord REST budget pacing %s %s for %.1fs; %s requests in window; families=%s",
                        method,
                        family,
                        wait_seconds,
                        len(self._requests),
                        dict(sorted(counts.items())),
                    )
                    self._last_log_at = now
            await self._sleep(wait_seconds)


def make_discord_http_trace(budget: DiscordRequestBudget) -> TraceConfig:
    trace = TraceConfig()

    async def on_request_headers_sent(_session, _context, params) -> None:
        url = params.url
        if url.host not in _DISCORD_HOSTS:
            return
        parts = url.path.strip("/").split("/")
        if len(parts) < 3 or parts[0] != "api" or not parts[1].startswith("v"):
            return
        # Never log request URLs, IDs, tokens, or query strings.
        family = parts[2] if parts[2] in _KNOWN_FAMILIES else "other"
        await budget.acquire(
            params.method,
            family,
            priority=family in {"interactions", "webhooks"},
        )

    # aiohttp emits request_start once per logical call, but headers_sent for
    # every actual transmission, including internal retries and redirects.
    trace.on_request_headers_sent.append(on_request_headers_sent)
    return trace
