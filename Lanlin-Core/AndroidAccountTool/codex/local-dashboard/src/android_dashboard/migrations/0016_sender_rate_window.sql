-- 0016_sender_rate_window.sql
-- 修复发件邮箱每分钟/每小时上限判断：原来的 sent_count_minute/sent_count_hour
-- 只在"距离上次发送超过 60s/3600s"时才重置，持续发送时永不重置，导致实际限速
-- 和后台配置的上限不一致。改为记录最近一段时间内每次真实发送的时间戳，按
-- 滑动窗口统计最近 60s / 3600s 内的发送次数。

ALTER TABLE forward_sender_mailboxes ADD COLUMN recent_sends_json TEXT NOT NULL DEFAULT '[]';
