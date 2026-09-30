"""Additive operational persistence; registration/assignment schema remains compatible."""

MIGRATION_097 = """
ALTER TABLE invasions ADD COLUMN started_at INTEGER;
ALTER TABLE invasions ADD COLUMN completed_at INTEGER;
ALTER TABLE invasions ADD COLUMN checkin_closed_at INTEGER;

CREATE TABLE invasion_preferences (
    guild_id INTEGER NOT NULL,
    member_id INTEGER NOT NULL,
    discord_id INTEGER NOT NULL,
    preferences_json TEXT NOT NULL,
    experience TEXT NOT NULL DEFAULT '',
    updated_at INTEGER NOT NULL,
    PRIMARY KEY(guild_id, member_id),
    FOREIGN KEY(guild_id, member_id, discord_id)
        REFERENCES members(guild_id, id, discord_id) ON UPDATE CASCADE ON DELETE RESTRICT
);
CREATE TABLE invasion_attendance (
    guild_id INTEGER NOT NULL,
    invasion_id INTEGER NOT NULL,
    member_id INTEGER NOT NULL,
    discord_id INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('PRESENT','ABSENT')),
    checked_at INTEGER,
    updated_at INTEGER NOT NULL,
    actor_id INTEGER NOT NULL,
    reason TEXT,
    PRIMARY KEY(guild_id, invasion_id, member_id),
    FOREIGN KEY(guild_id, invasion_id) REFERENCES invasions(guild_id, id),
    FOREIGN KEY(guild_id, member_id, discord_id)
        REFERENCES members(guild_id, id, discord_id) ON UPDATE CASCADE ON DELETE RESTRICT
);
CREATE TABLE invasion_media (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    invasion_id INTEGER NOT NULL,
    assignment_id INTEGER NOT NULL,
    url TEXT NOT NULL CHECK(length(url) BETWEEN 1 AND 2048),
    kind TEXT NOT NULL CHECK(kind IN ('IMAGE','VIDEO','CLIP','EVIDENCE','LINK')),
    note TEXT NOT NULL DEFAULT '',
    created_by INTEGER NOT NULL,
    created_at INTEGER NOT NULL,
    UNIQUE(guild_id, invasion_id, id),
    UNIQUE(guild_id, invasion_id, id, assignment_id),
    FOREIGN KEY(guild_id, invasion_id, assignment_id)
        REFERENCES invasion_assignments(guild_id, invasion_id, id)
);
CREATE TABLE invasion_kills (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    invasion_id INTEGER NOT NULL,
    assignment_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 1000),
    media_id INTEGER NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'PENDING' CHECK(status IN ('PENDING','APPROVED','REJECTED')),
    version INTEGER NOT NULL DEFAULT 1 CHECK(version > 0),
    created_by INTEGER NOT NULL,
    created_at INTEGER NOT NULL,
    decided_by INTEGER,
    decided_at INTEGER,
    decision_reason TEXT,
    FOREIGN KEY(guild_id, invasion_id, assignment_id)
        REFERENCES invasion_assignments(guild_id, invasion_id, id),
    FOREIGN KEY(guild_id, invasion_id, media_id, assignment_id)
        REFERENCES invasion_media(guild_id, invasion_id, id, assignment_id)
);
CREATE INDEX ix_invasion_kills_pending ON invasion_kills(guild_id,invasion_id,status,id);
CREATE TABLE invasion_occurrences (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    invasion_id INTEGER NOT NULL,
    assignment_id INTEGER NOT NULL,
    description TEXT NOT NULL CHECK(length(description) BETWEEN 1 AND 2000),
    media_id INTEGER,
    status TEXT NOT NULL DEFAULT 'PENDING' CHECK(status IN ('PENDING','APPROVED','REJECTED')),
    version INTEGER NOT NULL DEFAULT 1 CHECK(version > 0),
    created_by INTEGER NOT NULL,
    created_at INTEGER NOT NULL,
    decided_by INTEGER,
    decided_at INTEGER,
    decision_reason TEXT,
    FOREIGN KEY(guild_id, invasion_id, assignment_id)
        REFERENCES invasion_assignments(guild_id, invasion_id, id),
    FOREIGN KEY(guild_id, invasion_id, media_id, assignment_id)
        REFERENCES invasion_media(guild_id, invasion_id, id, assignment_id)
);
CREATE TABLE invasion_checklist (
    guild_id INTEGER NOT NULL,
    invasion_id INTEGER NOT NULL,
    item TEXT NOT NULL CHECK(item IN ('VISUAL','BRIEFING','REVIEW')),
    fingerprint TEXT NOT NULL,
    confirmed_by INTEGER NOT NULL,
    confirmed_at INTEGER NOT NULL,
    PRIMARY KEY(guild_id,invasion_id,item),
    FOREIGN KEY(guild_id,invasion_id) REFERENCES invasions(guild_id,id)
);
CREATE TABLE invasion_final_snapshots (
    guild_id INTEGER NOT NULL,
    invasion_id INTEGER NOT NULL,
    snapshot_json TEXT NOT NULL,
    report TEXT NOT NULL,
    closed_by INTEGER NOT NULL,
    closed_at INTEGER NOT NULL,
    PRIMARY KEY(guild_id,invasion_id),
    FOREIGN KEY(guild_id,invasion_id) REFERENCES invasions(guild_id,id)
);
CREATE TRIGGER invasion_final_snapshots_no_update BEFORE UPDATE ON invasion_final_snapshots
BEGIN SELECT RAISE(ABORT,'Final invasion snapshot is immutable'); END;
CREATE TRIGGER invasion_final_snapshots_no_delete BEFORE DELETE ON invasion_final_snapshots
BEGIN SELECT RAISE(ABORT,'Final invasion snapshot is immutable'); END;
CREATE TRIGGER invasion_media_no_update BEFORE UPDATE ON invasion_media
BEGIN SELECT RAISE(ABORT,'Invasion evidence is immutable'); END;
CREATE TRIGGER invasion_media_no_delete BEFORE DELETE ON invasion_media
BEGIN SELECT RAISE(ABORT,'Invasion evidence is immutable'); END;
CREATE TRIGGER invasion_events_no_update BEFORE UPDATE ON invasion_events
BEGIN SELECT RAISE(ABORT,'Invasion history is immutable'); END;
CREATE TRIGGER invasion_events_no_delete BEFORE DELETE ON invasion_events
BEGIN SELECT RAISE(ABORT,'Invasion history is immutable'); END;
CREATE TRIGGER invasion_assignment_events_no_update BEFORE UPDATE ON invasion_assignment_events
BEGIN SELECT RAISE(ABORT,'Invasion staffing history is immutable'); END;
CREATE TRIGGER invasion_assignment_events_no_delete BEFORE DELETE ON invasion_assignment_events
BEGIN SELECT RAISE(ABORT,'Invasion staffing history is immutable'); END;
"""
