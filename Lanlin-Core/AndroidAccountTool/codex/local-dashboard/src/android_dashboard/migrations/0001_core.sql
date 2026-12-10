CREATE TABLE users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL COLLATE NOCASE UNIQUE,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('admin', 'operator')),
  active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
  session_epoch INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE sessions (
  token_hash TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  csrf_hash TEXT NOT NULL,
  session_epoch INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  last_seen_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);

CREATE TABLE audit_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  actor_id INTEGER REFERENCES users(id),
  action TEXT NOT NULL,
  target TEXT NOT NULL,
  details_json TEXT NOT NULL,
  result TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE sync_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  actor_id INTEGER REFERENCES users(id),
  status TEXT NOT NULL CHECK (
    status IN ('running', 'completed', 'failed', 'interrupted')
  ),
  stage TEXT NOT NULL,
  table_index INTEGER NOT NULL DEFAULT 0,
  table_count INTEGER NOT NULL DEFAULT 0,
  record_count INTEGER NOT NULL DEFAULT 0,
  source TEXT NOT NULL,
  snapshot_version_id INTEGER,
  error_summary TEXT,
  started_at TEXT NOT NULL,
  finished_at TEXT
);

CREATE UNIQUE INDEX one_running_sync
ON sync_runs(status) WHERE status = 'running';

CREATE TABLE snapshot_versions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source TEXT NOT NULL,
  sync_run_id INTEGER REFERENCES sync_runs(id),
  status TEXT NOT NULL CHECK (
    status IN ('staging', 'current', 'superseded', 'failed')
  ),
  source_json TEXT NOT NULL,
  table_count INTEGER NOT NULL DEFAULT 0,
  record_count INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  published_at TEXT
);

CREATE TABLE snapshot_tables (
  version_id INTEGER NOT NULL
    REFERENCES snapshot_versions(id) ON DELETE CASCADE,
  table_id TEXT NOT NULL,
  table_name TEXT NOT NULL,
  fields_json TEXT NOT NULL,
  records_json TEXT NOT NULL,
  PRIMARY KEY (version_id, table_name)
);

CREATE TABLE dashboard_state (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  current_snapshot_id INTEGER REFERENCES snapshot_versions(id)
);

INSERT INTO dashboard_state(id, current_snapshot_id) VALUES (1, NULL);

CREATE TABLE migration_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  snapshot_version_id INTEGER NOT NULL REFERENCES snapshot_versions(id),
  actor_id INTEGER REFERENCES users(id),
  status TEXT NOT NULL CHECK (status IN ('previewed', 'exported')),
  output_directory TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE migration_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  migration_run_id INTEGER NOT NULL
    REFERENCES migration_runs(id) ON DELETE CASCADE,
  table_name TEXT NOT NULL,
  record_id TEXT NOT NULL,
  locator TEXT NOT NULL,
  category TEXT NOT NULL,
  current_value TEXT NOT NULL,
  target_value TEXT NOT NULL,
  recommended_action TEXT NOT NULL,
  reason TEXT NOT NULL
);

-- Temporary compatibility tables for the existing read-only prototype.
CREATE TABLE IF NOT EXISTS snapshots (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source TEXT NOT NULL,
  fetched_at TEXT NOT NULL,
  payload TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS migration_previews (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL,
  source TEXT NOT NULL,
  payload TEXT NOT NULL
);
