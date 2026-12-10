-- 0013_sender_max_targets.sql
-- 每个发件邮箱最多绑定的目标邮箱数改为可按邮箱单独配置（原来固定为 3）。

ALTER TABLE forward_sender_mailboxes ADD COLUMN max_targets INTEGER NOT NULL DEFAULT 3;

DROP TRIGGER IF EXISTS forward_sender_targets_max_three;

CREATE TRIGGER forward_sender_targets_max_three
BEFORE INSERT ON forward_sender_targets
WHEN (SELECT COUNT(*) FROM forward_sender_targets WHERE sender_id=NEW.sender_id AND active=1)
     >= (SELECT max_targets FROM forward_sender_mailboxes WHERE id=NEW.sender_id)
BEGIN
  SELECT RAISE(ABORT, '已达到该发件邮箱的最大目标绑定数');
END;
