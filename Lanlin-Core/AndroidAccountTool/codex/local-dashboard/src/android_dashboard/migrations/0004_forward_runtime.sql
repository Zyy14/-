CREATE TABLE forward_mailbox_state (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  last_uid INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL
);
INSERT INTO forward_mailbox_state(id, last_uid, updated_at) VALUES (1, 0, CURRENT_TIMESTAMP);

ALTER TABLE forward_sender_mailboxes ADD COLUMN max_per_minute INTEGER NOT NULL DEFAULT 20;
ALTER TABLE forward_sender_mailboxes ADD COLUMN max_per_hour INTEGER NOT NULL DEFAULT 200;
ALTER TABLE forward_sender_mailboxes ADD COLUMN failure_threshold INTEGER NOT NULL DEFAULT 3;
ALTER TABLE forward_sender_mailboxes ADD COLUMN last_error TEXT;
ALTER TABLE forward_sender_mailboxes ADD COLUMN connection_test_at TEXT;
ALTER TABLE forward_sender_mailboxes ADD COLUMN connection_test_error TEXT;
