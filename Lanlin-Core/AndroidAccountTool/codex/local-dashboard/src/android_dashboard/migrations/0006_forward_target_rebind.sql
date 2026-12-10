DROP TRIGGER IF EXISTS forward_sender_targets_max_three;

CREATE TRIGGER forward_sender_targets_max_three
BEFORE INSERT ON forward_sender_targets
WHEN (SELECT COUNT(*) FROM forward_sender_targets WHERE sender_id=NEW.sender_id AND active=1) >= 3
BEGIN
  SELECT RAISE(ABORT, '每个发件邮箱最多绑定 3 个目标邮箱');
END;
