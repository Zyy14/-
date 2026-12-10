ALTER TABLE forward_check_items ADD COLUMN language TEXT NOT NULL DEFAULT 'zh' CHECK (language IN ('zh', 'en'));

CREATE INDEX forward_check_items_language ON forward_check_items(language);
