"""Extend the immutable v100 request schema without rewriting request history."""

from .org_tags_schema import MIGRATION_100

_TABLE, _REST = MIGRATION_100.split("CREATE UNIQUE INDEX ux_org_tag_requests_source_open", 1)
_TABLE = _TABLE.replace(
    "CREATE TABLE org_tag_requests (", "CREATE TABLE org_tag_requests_v101 (", 1
)
_TABLE = _TABLE.replace(
    "'SEND_FAILED', 'SEND_UNCERTAIN'", "'SEND_FAILED', 'SEND_UNCERTAIN', 'REJECTED'", 1
)
_TABLE = _TABLE.replace(
    "    version INTEGER NOT NULL DEFAULT 1",
    "    rejected_by INTEGER CHECK(rejected_by > 0),\n"
    "    rejected_at INTEGER,\n"
    "    rejection_reason TEXT,\n"
    "    rejected_message_updated_at INTEGER,\n"
    "    controls_version INTEGER NOT NULL DEFAULT 1 CHECK(controls_version IN (1,2)),\n"
    "    controls_retry_at INTEGER NOT NULL DEFAULT 0,\n"
    "    version INTEGER NOT NULL DEFAULT 1",
    1,
)
_TABLE = _TABLE.replace(
    "    CHECK(status NOT IN ('PENDING'",
    "    CHECK(status != 'REJECTED' OR (rejected_by IS NOT NULL AND rejected_at IS NOT NULL\n"
    "        AND rejection_reason IS NOT NULL AND length(trim(rejection_reason)) BETWEEN 3 AND 500\n"
    "        AND approved_by IS NULL AND claim_token IS NULL)),\n"
    "    CHECK(status NOT IN ('PENDING'",
    1,
)
_COLUMNS = """id,registration_id,registration_code,source_guild_id,request_guild_id,
target_guild_id,discord_id,username,role_id,approver_role_id,channel_id,message_id,
status,claim_token,claimed_by,approved_by,approved_at,nonce,created_at,updated_at,version"""
MIGRATION_101 = (
    _TABLE
    + f"INSERT INTO org_tag_requests_v101({_COLUMNS}) SELECT {_COLUMNS} FROM org_tag_requests;\n"
    + "UPDATE sqlite_sequence SET seq=MAX(seq,COALESCE((SELECT seq FROM sqlite_sequence "
    "WHERE name='org_tag_requests'),0)) WHERE name='org_tag_requests_v101';\n"
    + "DROP TABLE org_tag_requests;\nALTER TABLE org_tag_requests_v101 RENAME TO org_tag_requests;\n"
    + ("CREATE UNIQUE INDEX ux_org_tag_requests_source_open" + _REST).replace(
        "('COMPLETED', 'SEND_FAILED')", "('COMPLETED', 'SEND_FAILED', 'REJECTED')"
    )
)
