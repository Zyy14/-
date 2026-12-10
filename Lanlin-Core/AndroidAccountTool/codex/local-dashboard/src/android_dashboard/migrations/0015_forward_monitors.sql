-- 0015_forward_monitors.sql

CREATE TABLE IF NOT EXISTS forward_monitors (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    target_email            TEXT NOT NULL UNIQUE COLLATE NOCASE,
    relay_email             TEXT COLLATE NOCASE,
    google_account          TEXT,
    lifecycle               TEXT NOT NULL DEFAULT '',
    setup_status            TEXT NOT NULL DEFAULT 'pending_setup'
                            CHECK(setup_status IN ('pending_setup','awaiting_heartbeat','active','paused','excluded')),
    setup_marked_at         TEXT,
    heartbeat_token         TEXT UNIQUE,
    expected_interval_hours INTEGER NOT NULL DEFAULT 48,
    grace_factor            REAL    NOT NULL DEFAULT 1.5,
    natural_silence_hours   INTEGER NOT NULL DEFAULT 120,
    health_status           TEXT NOT NULL DEFAULT 'unknown'
                            CHECK(health_status IN ('unknown','healthy','heartbeat_missing','silent')),
    last_heartbeat_at       TEXT,
    last_natural_at         TEXT,
    last_signal_at          TEXT,
    created_at              TEXT NOT NULL,
    updated_at              TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_monitors_setup ON forward_monitors(setup_status);
CREATE INDEX IF NOT EXISTS idx_monitors_health ON forward_monitors(health_status);
CREATE INDEX IF NOT EXISTS idx_monitors_token ON forward_monitors(heartbeat_token);
CREATE INDEX IF NOT EXISTS idx_monitors_relay ON forward_monitors(relay_email);

CREATE TABLE IF NOT EXISTS forward_monitor_events (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    monitor_id      INTEGER NOT NULL REFERENCES forward_monitors(id) ON DELETE CASCADE,
    event_type      TEXT NOT NULL CHECK(event_type IN ('heartbeat','natural')),
    message_uid     TEXT,
    sender_email    TEXT,
    subject         TEXT,
    received_at     TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_monitor_events_received ON forward_monitor_events(received_at);
CREATE INDEX IF NOT EXISTS idx_monitor_events_monitor ON forward_monitor_events(monitor_id, received_at);
