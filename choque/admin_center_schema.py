"""Additive metadata for administrative follow-up, independent of source records."""

MIGRATION_103 = """
CREATE TABLE IF NOT EXISTS pending_center_followup (
    guild_id INTEGER NOT NULL CHECK (guild_id > 0),
    source_type TEXT NOT NULL,
    source_id INTEGER NOT NULL CHECK (source_id > 0),
    owner_id INTEGER CHECK (owner_id IS NULL OR owner_id > 0),
    deadline_at INTEGER CHECK (deadline_at IS NULL OR deadline_at > 0),
    note TEXT CHECK (note IS NULL OR length(note) <= 500),
    version INTEGER NOT NULL DEFAULT 1 CHECK (version > 0),
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    updated_by INTEGER NOT NULL CHECK (updated_by > 0),
    PRIMARY KEY (guild_id, source_type, source_id)
);
CREATE INDEX IF NOT EXISTS idx_pending_center_owner
    ON pending_center_followup(guild_id, owner_id);
"""
