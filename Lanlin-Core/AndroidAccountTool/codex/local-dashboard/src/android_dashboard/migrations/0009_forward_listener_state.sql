CREATE TABLE IF NOT EXISTS forward_listener_state (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  status TEXT NOT NULL DEFAULT 'stopped',
  last_success_at TEXT,
  last_error TEXT,
  last_error_at TEXT,
  config_version TEXT,
  updated_at TEXT NOT NULL
);
INSERT OR IGNORE INTO forward_listener_state(id, status, updated_at) VALUES (1, 'stopped', datetime('now'));
