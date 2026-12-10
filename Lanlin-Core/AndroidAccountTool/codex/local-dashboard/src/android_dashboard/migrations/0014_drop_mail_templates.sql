-- 0014_drop_mail_templates.sql
-- 自定义邮件模板管理页面已下线（转发检查统一使用「场景管理」的 LLM
-- 生成内容，内置模板仍通过代码中的 default_templates() 提供"模板轮换"
-- 回退内容）。历史自定义模板数据已失效，随功能一起移除。
--
-- forward_check_items.template_id 引用 forward_mail_templates(id)，外键
-- 约束定义嵌在建表 DDL 中，SQLite 不支持 ALTER 移除约束，因此需要
-- 重建 forward_check_items 去掉该外键后再删除 forward_mail_templates。

-- 1) 重建 forward_check_items，去掉 template_id 上的外键约束
CREATE TABLE forward_check_items_new (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id INTEGER NOT NULL REFERENCES forward_check_runs(id) ON DELETE CASCADE,
  target_email TEXT NOT NULL COLLATE NOCASE,
  google_account TEXT,
  package_name TEXT,
  owner TEXT,
  source_record_id TEXT,
  sender_id INTEGER REFERENCES forward_sender_mailboxes(id),
  template_id INTEGER,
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
  updated_at TEXT NOT NULL,
  language TEXT NOT NULL DEFAULT 'zh' CHECK (language IN ('zh', 'en')),
  template_name TEXT,
  template_category TEXT,
  template_version TEXT,
  message_subject TEXT,
  message_body TEXT,
  scenario_slug TEXT,
  scenario_stage INTEGER,
  match_phrase TEXT,
  llm_provider TEXT,
  llm_model TEXT,
  generation_prompt TEXT,
  lifecycle TEXT
);

INSERT INTO forward_check_items_new
  SELECT id, run_id, target_email, google_account, package_name, owner,
         source_record_id, sender_id, NULL, token, send_status, forward_status,
         sent_at, received_at, latency_seconds, send_error, failure_reason,
         created_at, updated_at, language, template_name, template_category,
         template_version, message_subject, message_body, scenario_slug,
         scenario_stage, match_phrase, llm_provider, llm_model,
         generation_prompt, lifecycle
  FROM forward_check_items;

DROP TABLE forward_check_items;
ALTER TABLE forward_check_items_new RENAME TO forward_check_items;

CREATE INDEX forward_check_items_run ON forward_check_items(run_id, id);
CREATE INDEX forward_check_items_target ON forward_check_items(target_email, created_at);
CREATE INDEX forward_check_items_status ON forward_check_items(forward_status, send_status);

-- 2) 删除自定义邮件模板表
DROP TABLE forward_mail_templates;
