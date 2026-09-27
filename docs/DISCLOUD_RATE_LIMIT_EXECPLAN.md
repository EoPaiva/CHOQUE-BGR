# Discloud Discord API budget and backup cadence

## Evidence and scope

- Discloud Activity reports repeated shutdown at `301/300 req/30s` for the Discord API. Its RAM graph and `ramKilled=false` do not establish an OOM.
- The app starts many Discord reconciliation loops at READY. The current `discord.py` client has per-route handling but no application-wide request budget below Discloud's threshold.
- The daily security-backup loop runs immediately after READY, so each restart can create another backup. Existing historical backups must be preserved.
- Dashboard auto-restart is off even though `discloud.config` requests it. Changing the running app is outside this local code fix.

## Work

1. Add failing tests for a shared physical HTTP-request budget and restart-safe backup cadence.
2. Pace each Discord API HTTP transmission below the provider's 300/30s ceiling, reserving capacity for interactions, with redacted aggregate diagnostics. Pin the tested aiohttp release used by the trace hook.
3. Skip a recent validated backup and check hourly so a restart does not create another copy or defer the next backup excessively.
4. Run focused and full tests, lint/format/compile checks, and review the diff/security boundary.

## Acceptance and rollback

- Simulated requests cannot exceed the configured application budget in any rolling 30-second interval; interaction responses retain reserved capacity.
- Restarting during a valid backup's first 24 hours creates no new copy; an absent or stale backup is replaced.
- No old backup is deleted, no secrets or production data enter Git, and no deploy/restart/Discord mutation is performed as part of this plan.
- Rollback is the code revert after preserving the pre-deploy release and database backups; production validation requires a separately authorized rollout and observed Discloud Activity/logs.

## Status

- Implemented local pacing on `on_request_headers_sent`, including retries/redirects, at 210 total / 170 background requests per rolling 30 seconds.
- Implemented restart-safe backup cadence with a 24-hour validity check and hourly wakeup; the hash check runs off the event loop.
- Full project-venv suite: 1,169 passed, 1 skipped. Focused limiter/backup tests, repository Ruff,
  format/compile checks, and dependency consistency passed. A separate read-only review found no
  remaining blocker after its retry/manifest/checksum findings were corrected.
- Not deployed or restarted. Before a production cut, obtain a fresh explicit exception for the
  `SECURITY.md` FAIL gate, preserve rollback, confirm a single bot instance, and observe Discloud
  Activity plus Discord interaction ACKs through and after the startup reconciliation window.
