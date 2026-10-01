MIGRATION_098 = """
CREATE TABLE invasion_org_setup_requests (
    guild_id INTEGER NOT NULL,
    application_id INTEGER NOT NULL,
    invasion_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING' CHECK(status IN ('PENDING','RESOLVED','ARCHIVED')),
    created_at INTEGER NOT NULL,
    resolved_by INTEGER,
    resolved_at INTEGER,
    PRIMARY KEY(guild_id,application_id),
    FOREIGN KEY(guild_id,invasion_id,application_id)
        REFERENCES invasion_applications(guild_id,invasion_id,id)
);
CREATE TABLE invasion_notification_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    invasion_id INTEGER NOT NULL,
    application_id INTEGER,
    recipient_id INTEGER NOT NULL,
    dedupe_key TEXT NOT NULL,
    message TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING' CHECK(status IN ('PENDING','SENDING','SENT','MANUAL','CANCELLED')),
    attempts INTEGER NOT NULL DEFAULT 0,
    due_at INTEGER NOT NULL,
    lease_until INTEGER,
    lease_token TEXT,
    last_error TEXT,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    UNIQUE(guild_id,dedupe_key,recipient_id),
    FOREIGN KEY(guild_id,invasion_id) REFERENCES invasions(guild_id,id),
    FOREIGN KEY(guild_id,invasion_id,application_id)
        REFERENCES invasion_applications(guild_id,invasion_id,id)
);
CREATE INDEX invasion_jobs_due ON invasion_notification_jobs(status,due_at,id);
"""
