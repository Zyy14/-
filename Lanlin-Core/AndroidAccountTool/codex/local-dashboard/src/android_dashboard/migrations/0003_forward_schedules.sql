CREATE TABLE forward_check_schedules (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  enabled INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
  frequency TEXT NOT NULL DEFAULT 'daily' CHECK (frequency IN ('daily')),
  run_time TEXT NOT NULL,
  timezone TEXT NOT NULL DEFAULT 'Asia/Shanghai',
  scope_json TEXT NOT NULL DEFAULT '{}',
  template_mode TEXT NOT NULL DEFAULT 'rotate',
  next_run_at TEXT,
  last_run_at TEXT,
  last_run_id INTEGER REFERENCES forward_check_runs(id) ON DELETE SET NULL,
  last_error TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE INDEX forward_check_schedules_due
ON forward_check_schedules(enabled, next_run_at);
