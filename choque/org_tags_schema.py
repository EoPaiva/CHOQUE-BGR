"""Additive persistence for Discord Organizations TAG requests (not MTA TAGs)."""

MIGRATION_100 = """
CREATE TABLE org_tag_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    registration_id INTEGER NOT NULL REFERENCES registration_gate_records(id) ON DELETE RESTRICT,
    registration_code TEXT NOT NULL,
    source_guild_id INTEGER NOT NULL CHECK(source_guild_id > 0),
    request_guild_id INTEGER NOT NULL CHECK(request_guild_id > 0),
    target_guild_id INTEGER NOT NULL CHECK(target_guild_id > 0),
    discord_id INTEGER NOT NULL CHECK(discord_id > 0),
    username TEXT NOT NULL CHECK(length(trim(username)) BETWEEN 1 AND 100),
    role_id INTEGER NOT NULL CHECK(role_id > 0),
    approver_role_id INTEGER NOT NULL CHECK(approver_role_id > 0),
    channel_id INTEGER NOT NULL CHECK(channel_id > 0),
    message_id INTEGER CHECK(message_id > 0),
    status TEXT NOT NULL CHECK(status IN (
        'PREPARING', 'PENDING', 'APPLYING', 'APPLIED', 'COMPLETED',
        'SEND_FAILED', 'SEND_UNCERTAIN'
    )),
    claim_token TEXT,
    claimed_by INTEGER CHECK(claimed_by > 0),
    approved_by INTEGER CHECK(approved_by > 0),
    approved_at INTEGER,
    nonce TEXT NOT NULL UNIQUE CHECK(length(nonce) = 24),
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    version INTEGER NOT NULL DEFAULT 1 CHECK(version > 0),
    CHECK(status NOT IN ('PENDING','APPLYING','APPLIED','COMPLETED') OR message_id IS NOT NULL),
    CHECK((claim_token IS NULL) = (claimed_by IS NULL)),
    CHECK(status != 'APPLYING' OR claim_token IS NOT NULL),
    CHECK(status NOT IN ('APPLIED','COMPLETED') OR
        (approved_by IS NOT NULL AND approved_at IS NOT NULL))
);

CREATE UNIQUE INDEX ux_org_tag_requests_source_open
ON org_tag_requests(source_guild_id, discord_id)
WHERE status NOT IN ('COMPLETED', 'SEND_FAILED');
CREATE UNIQUE INDEX ux_org_tag_requests_target_open
ON org_tag_requests(target_guild_id, discord_id)
WHERE status NOT IN ('COMPLETED', 'SEND_FAILED');
CREATE INDEX ix_org_tag_requests_recovery ON org_tag_requests(status, updated_at, id);

-- Identity and delivery destinations are captured once, never inferred from embeds.
CREATE TRIGGER org_tag_requests_immutable_identity
BEFORE UPDATE OF registration_id, registration_code, source_guild_id, request_guild_id,
    target_guild_id, discord_id, username, role_id, approver_role_id, channel_id,
    nonce, created_at ON org_tag_requests
BEGIN
    SELECT RAISE(ABORT, 'org_tag_requests identity snapshot is immutable');
END;
CREATE TRIGGER org_tag_requests_immutable_message
BEFORE UPDATE OF message_id ON org_tag_requests
WHEN OLD.message_id IS NOT NULL AND NEW.message_id IS NOT OLD.message_id
BEGIN
    SELECT RAISE(ABORT, 'org_tag_requests delivery receipt is immutable');
END;
"""
