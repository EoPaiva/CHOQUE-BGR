"""Append-only cancellation ledger; raw attendance and validation remain intact."""

MIGRATION_099 = """
-- Some pre-versioned snapshots have an implicit migration floor and omit the
-- empty adjustment table. Create only the missing dependency, without data.
CREATE TABLE IF NOT EXISTS shift_adjustments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    shift_id INTEGER NOT NULL REFERENCES shifts(id) ON DELETE RESTRICT,
    delta_ms INTEGER NOT NULL,
    reason TEXT NOT NULL,
    actor_id INTEGER NOT NULL,
    created_at INTEGER NOT NULL
);

-- Migration 002 replaced the old shift-leading segment index with a guild-
-- leading one. Correlated totals and validation reads also need this prefix.
CREATE INDEX ix_accounting_segments_shift_started ON shift_segments(shift_id, started_at);
CREATE INDEX ix_accounting_adjustments_shift ON shift_adjustments(shift_id);

CREATE TABLE shift_hour_resets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    member_id INTEGER NOT NULL REFERENCES members(id) ON DELETE RESTRICT,
    discord_id INTEGER NOT NULL,
    period TEXT NOT NULL CHECK(period IN ('week','month','total')),
    start_at INTEGER NOT NULL,
    reset_at INTEGER NOT NULL CHECK(reset_at >= start_at),
    timezone TEXT NOT NULL,
    actor_id INTEGER NOT NULL,
    reason TEXT NOT NULL CHECK(length(trim(reason)) BETWEEN 3 AND 500),
    idempotency_key TEXT NOT NULL,
    UNIQUE(guild_id, idempotency_key)
);
CREATE INDEX ix_shift_hour_resets_member ON shift_hour_resets(guild_id, member_id, id);

CREATE TABLE shift_segment_cancellations (
    reset_id INTEGER NOT NULL REFERENCES shift_hour_resets(id) ON DELETE RESTRICT,
    segment_id INTEGER NOT NULL REFERENCES shift_segments(id) ON DELETE RESTRICT,
    start_at INTEGER NOT NULL,
    end_at INTEGER NOT NULL CHECK(end_at > start_at),
    PRIMARY KEY(reset_id, segment_id)
);
CREATE INDEX ix_shift_segment_cancellations_segment
ON shift_segment_cancellations(segment_id, start_at, end_at);

CREATE TABLE shift_adjustment_cancellations (
    reset_id INTEGER NOT NULL REFERENCES shift_hour_resets(id) ON DELETE RESTRICT,
    adjustment_id INTEGER NOT NULL REFERENCES shift_adjustments(id) ON DELETE RESTRICT,
    PRIMARY KEY(reset_id, adjustment_id)
);
CREATE INDEX ix_shift_adjustment_cancellations_adjustment
ON shift_adjustment_cancellations(adjustment_id);

CREATE TRIGGER shift_hour_resets_no_update BEFORE UPDATE ON shift_hour_resets
BEGIN SELECT RAISE(ABORT, 'Hour resets are append-only'); END;
CREATE TRIGGER shift_hour_resets_no_delete BEFORE DELETE ON shift_hour_resets
BEGIN SELECT RAISE(ABORT, 'Hour resets are append-only'); END;
CREATE TRIGGER shift_segment_cancellations_no_update BEFORE UPDATE ON shift_segment_cancellations
BEGIN SELECT RAISE(ABORT, 'Hour cancellations are append-only'); END;
CREATE TRIGGER shift_segment_cancellations_no_delete BEFORE DELETE ON shift_segment_cancellations
BEGIN SELECT RAISE(ABORT, 'Hour cancellations are append-only'); END;
CREATE TRIGGER shift_adjustment_cancellations_no_update BEFORE UPDATE ON shift_adjustment_cancellations
BEGIN SELECT RAISE(ABORT, 'Hour cancellations are append-only'); END;
CREATE TRIGGER shift_adjustment_cancellations_no_delete BEFORE DELETE ON shift_adjustment_cancellations
BEGIN SELECT RAISE(ABORT, 'Hour cancellations are append-only'); END;

-- These are rebuildable mathematical projections, maintained only during reset
-- transactions. Attendance and cancellation history above remain append-only.
CREATE TABLE shift_accounting_segments (
    segment_id INTEGER PRIMARY KEY REFERENCES shift_segments(id) ON DELETE RESTRICT,
    cancelled_ms INTEGER NOT NULL CHECK(cancelled_ms >= 0)
);
CREATE TABLE shift_accounting_fragments (
    segment_id INTEGER NOT NULL REFERENCES shift_accounting_segments(segment_id) ON DELETE RESTRICT,
    started_at INTEGER NOT NULL,
    ended_at INTEGER,
    is_empty INTEGER NOT NULL DEFAULT 0 CHECK(is_empty IN (0,1)),
    PRIMARY KEY(segment_id, started_at)
);

-- A single flattenable SELECT keeps guild/member/shift predicates indexable.
-- Untouched segments require no projection row or historical backfill. A final
-- open fragment follows the original segment's later close without a rewrite.
CREATE VIEW accounted_shift_segments AS
SELECT ss.id, ss.guild_id, ss.shift_id, ss.voice_channel_id,
       COALESCE(f.started_at, ss.started_at) AS started_at,
       CASE WHEN f.segment_id IS NULL OR f.ended_at IS NULL THEN ss.ended_at
            WHEN ss.ended_at IS NULL THEN f.ended_at
            ELSE MIN(f.ended_at, ss.ended_at) END AS ended_at,
       ss.end_reason, ss.counts_toward_patrol_minimum
FROM shift_segments ss
LEFT JOIN shift_accounting_fragments f ON f.segment_id=ss.id
WHERE COALESCE(f.is_empty, 0)=0;

CREATE VIEW accounted_shift_adjustments AS
SELECT sa.* FROM shift_adjustments sa
WHERE NOT EXISTS(SELECT 1 FROM shift_adjustment_cancellations c WHERE c.adjustment_id=sa.id);

CREATE VIEW accounted_shifts AS
SELECT s.*,
       MAX(0, s.patrol_duration_ms - COALESCE((
           SELECT SUM(projection.cancelled_ms)
           FROM shift_segments ss
           JOIN shift_accounting_segments projection ON projection.segment_id=ss.id
           WHERE ss.shift_id=s.id AND ss.counts_toward_patrol_minimum=1
       ), 0)) AS accounted_patrol_duration_ms
FROM shifts s;
"""
