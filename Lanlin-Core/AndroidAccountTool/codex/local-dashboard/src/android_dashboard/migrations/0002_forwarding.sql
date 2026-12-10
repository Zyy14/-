CREATE TABLE forward_sender_mailboxes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT NOT NULL COLLATE NOCASE UNIQUE,
  username TEXT,
  password TEXT NOT NULL,
  enabled INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
  status TEXT NOT NULL DEFAULT 'healthy' CHECK (
    status IN ('healthy', 'sending', 'degraded', 'paused', 'auth_failed', 'rate_limited')
  ),
  consecutive_failures INTEGER NOT NULL DEFAULT 0 CHECK (consecutive_failures >= 0),
  sent_count_today INTEGER NOT NULL DEFAULT 0 CHECK (sent_count_today >= 0),
  sent_count_minute INTEGER NOT NULL DEFAULT 0 CHECK (sent_count_minute >= 0),
  sent_count_hour INTEGER NOT NULL DEFAULT 0 CHECK (sent_count_hour >= 0),
  last_sent_at TEXT,
  paused_reason TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE forward_sender_targets (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  sender_id INTEGER NOT NULL REFERENCES forward_sender_mailboxes(id) ON DELETE CASCADE,
  target_email TEXT NOT NULL COLLATE NOCASE,
  google_account TEXT,
  package_name TEXT,
  active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
  created_at TEXT NOT NULL,
  UNIQUE(sender_id, target_email)
);

CREATE TRIGGER forward_sender_targets_max_three
BEFORE INSERT ON forward_sender_targets
WHEN (SELECT COUNT(*) FROM forward_sender_targets WHERE sender_id=NEW.sender_id) >= 3
BEGIN
  SELECT RAISE(ABORT, '每个发件邮箱最多绑定 3 个目标邮箱');
END;

CREATE INDEX forward_sender_targets_email
ON forward_sender_targets(target_email);

CREATE TABLE forward_mail_templates (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  category TEXT NOT NULL,
  subject_template TEXT NOT NULL,
  body_template TEXT NOT NULL,
  enabled INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
  selection_order INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE(name)
);

CREATE TABLE forward_check_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  status TEXT NOT NULL DEFAULT 'preparing' CHECK (
    status IN ('preparing', 'sending', 'waiting', 'completed', 'send_blocked', 'failed', 'cancelled')
  ),
  scope_json TEXT NOT NULL DEFAULT '{}',
  template_mode TEXT NOT NULL DEFAULT 'rotate',
  target_count INTEGER NOT NULL DEFAULT 0 CHECK (target_count >= 0),
  sent_count INTEGER NOT NULL DEFAULT 0 CHECK (sent_count >= 0),
  received_count INTEGER NOT NULL DEFAULT 0 CHECK (received_count >= 0),
  success_count INTEGER NOT NULL DEFAULT 0 CHECK (success_count >= 0),
  delayed_count INTEGER NOT NULL DEFAULT 0 CHECK (delayed_count >= 0),
  timeout_count INTEGER NOT NULL DEFAULT 0 CHECK (timeout_count >= 0),
  send_failed_count INTEGER NOT NULL DEFAULT 0 CHECK (send_failed_count >= 0),
  poll_started_at TEXT,
  send_started_at TEXT,
  send_finished_at TEXT,
  finished_at TEXT,
  error_summary TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE forward_check_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id INTEGER NOT NULL REFERENCES forward_check_runs(id) ON DELETE CASCADE,
  target_email TEXT NOT NULL COLLATE NOCASE,
  google_account TEXT,
  package_name TEXT,
  owner TEXT,
  source_record_id TEXT,
  sender_id INTEGER REFERENCES forward_sender_mailboxes(id),
  template_id INTEGER REFERENCES forward_mail_templates(id),
  token TEXT NOT NULL UNIQUE,
  send_status TEXT NOT NULL DEFAULT 'pending' CHECK (
    send_status IN ('pending', 'sending', 'sent', 'failed')
  ),
  forward_status TEXT NOT NULL DEFAULT 'pending' CHECK (
    forward_status IN ('pending', 'waiting', 'success', 'delayed', 'timeout', 'manual_review')
  ),
  sent_at TEXT,
  received_at TEXT,
  latency_seconds REAL,
  send_error TEXT,
  failure_reason TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE INDEX forward_check_items_run ON forward_check_items(run_id, id);
CREATE INDEX forward_check_items_target ON forward_check_items(target_email, created_at);
CREATE INDEX forward_check_items_status ON forward_check_items(forward_status, send_status);

CREATE TABLE forward_check_messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id INTEGER REFERENCES forward_check_runs(id) ON DELETE SET NULL,
  item_id INTEGER REFERENCES forward_check_items(id) ON DELETE SET NULL,
  message_uid TEXT,
  message_id TEXT,
  sender_email TEXT,
  subject TEXT,
  token TEXT,
  received_at TEXT NOT NULL,
  headers_json TEXT NOT NULL DEFAULT '{}',
  body_excerpt TEXT,
  match_status TEXT NOT NULL DEFAULT 'unmatched' CHECK (
    match_status IN ('matched', 'unmatched', 'duplicate', 'late', 'manual_review')
  ),
  created_at TEXT NOT NULL,
  UNIQUE(message_uid),
  UNIQUE(message_id)
);

CREATE INDEX forward_check_messages_token ON forward_check_messages(token);
CREATE INDEX forward_check_messages_received ON forward_check_messages(received_at);

CREATE TABLE forward_alerts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id INTEGER REFERENCES forward_check_runs(id) ON DELETE SET NULL,
  item_id INTEGER REFERENCES forward_check_items(id) ON DELETE SET NULL,
  sender_id INTEGER REFERENCES forward_sender_mailboxes(id) ON DELETE SET NULL,
  kind TEXT NOT NULL,
  level TEXT NOT NULL CHECK (level IN ('normal', 'high', 'highest')),
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'acknowledged', 'resolved')),
  message TEXT NOT NULL,
  details_json TEXT NOT NULL DEFAULT '{}',
  last_notified_at TEXT,
  created_at TEXT NOT NULL,
  resolved_at TEXT
);

CREATE INDEX forward_alerts_status ON forward_alerts(status, level, created_at);
