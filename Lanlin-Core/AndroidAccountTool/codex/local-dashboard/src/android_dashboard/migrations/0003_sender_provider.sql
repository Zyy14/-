ALTER TABLE forward_sender_mailboxes ADD COLUMN provider TEXT NOT NULL DEFAULT 'smtp';
ALTER TABLE forward_sender_mailboxes ADD COLUMN host TEXT;
ALTER TABLE forward_sender_mailboxes ADD COLUMN port INTEGER;
ALTER TABLE forward_sender_mailboxes ADD COLUMN use_tls INTEGER NOT NULL DEFAULT 1 CHECK (use_tls IN (0, 1));
