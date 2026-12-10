-- 0011_scenario_templates.sql

-- 场景表
CREATE TABLE IF NOT EXISTS forward_scenarios (
    slug        TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    category    TEXT NOT NULL DEFAULT '交友',
    description TEXT NOT NULL DEFAULT '',
    enabled     INTEGER NOT NULL DEFAULT 1,
    sort_order  INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 阶段表
CREATE TABLE IF NOT EXISTS forward_scenario_stages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_slug   TEXT NOT NULL REFERENCES forward_scenarios(slug),
    stage           INTEGER NOT NULL,
    stage_name      TEXT NOT NULL,
    system_prompt   TEXT NOT NULL,
    user_prompt     TEXT NOT NULL,
    constraints_json TEXT NOT NULL DEFAULT '{}',
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(scenario_slug, stage)
);

-- 账号进度表
CREATE TABLE IF NOT EXISTS forward_account_progress (
    target_email    TEXT NOT NULL,
    scenario_slug   TEXT NOT NULL REFERENCES forward_scenarios(slug),
    current_stage   INTEGER NOT NULL DEFAULT 1,
    completed       INTEGER NOT NULL DEFAULT 0,
    last_sent_at    TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (target_email, scenario_slug)
);

-- 匹配句模板表
CREATE TABLE IF NOT EXISTS forward_match_phrases (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    category        TEXT NOT NULL,
    phrase_template TEXT NOT NULL,
    variables_json  TEXT NOT NULL DEFAULT '{}',
    enabled         INTEGER NOT NULL DEFAULT 1,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

-- forward_check_items 新增列
ALTER TABLE forward_check_items ADD COLUMN scenario_slug TEXT;
ALTER TABLE forward_check_items ADD COLUMN scenario_stage INTEGER;
ALTER TABLE forward_check_items ADD COLUMN match_phrase TEXT;
ALTER TABLE forward_check_items ADD COLUMN llm_provider TEXT;
ALTER TABLE forward_check_items ADD COLUMN llm_model TEXT;
ALTER TABLE forward_check_items ADD COLUMN generation_prompt TEXT;

-- 种子数据：初始场景
INSERT OR IGNORE INTO forward_scenarios (slug, name, category, description, sort_order) VALUES
    ('老朋友', '老朋友', '交友', '多年不联系的老朋友重新打招呼', 1),
    ('网友',   '网友',   '交友', '网上认识的朋友',             2),
    ('同事',   '前同事', '交友', '前同事联络',                 3),
    ('同学',   '老同学', '交友', '老同学联系',                 4),
    ('旅行分享', '旅行分享', '生活', '分享旅行见闻',           5),
    ('兴趣交流', '兴趣交流', '生活', '共同爱好交流',           6);

-- 种子数据：初始匹配句模板（英语）
INSERT OR IGNORE INTO forward_match_phrases (category, phrase_template, variables_json) VALUES
    ('交友', 'Last time we {activity} together was {time_expr}',
     '{"activity":["had hotpot","went hiking","grabbed dinner","watched a movie","played basketball","went shopping","had coffee","went to karaoke","had a picnic","went jogging"],"time_expr":["last summer","two winters ago","last month","early this year","about half a year ago","back in March","during the holidays","before New Year","the year we graduated","before I moved"]}'),
    ('交友', 'I remember you said you liked {interest}, are you still {verb}',
     '{"interest":["photography","running","cooking","playing guitar","painting","fishing","reading","gardening","hiking","swimming"],"verb":["taking photos","running","trying new recipes","practicing","painting","going out to fish","reading","tending your plants","going on hikes","swimming"]}'),
    ('交友', 'Do you still remember that day at {location}',
     '{"location":["the park","the old town","near the school","the subway station","the mall","the food street","the library","the gym","by the river","on the rooftop"]}'),
    ('交友', 'We were talking about {topic} back {time_expr}',
     '{"time_expr":["last summer","two winters ago","last month","early this year","about half a year ago","in March","during the holidays","before New Year","the year we graduated","before I moved"],"topic":["work stuff","travel plans","getting a new phone","working out","getting a cat","moving apartments","learning to drive","learning to cook","switching jobs","that movie"]}'),
    ('生活', 'This {day_expr} I suddenly thought of something',
     '{"day_expr":["weekend","afternoon","morning","evening","night","late morning","during lunch break","while waiting for the bus","during my walk","while cooking"]}'),
    ('生活', 'Now that {season}, it reminds me of when we {activity} together',
     '{"season":["spring is here","summer has arrived","autumn is coming","the new year is approaching","school is starting","the holidays are here","it is getting warm","the weather is cooling down","the rainy season started","the weekend is here"],"activity":["went hiking","strolled in the park","had barbecue","visited that exhibition","went cycling","hit the beach","went to the hot springs","went skiing","flew kites","went camping"]}'),
    ('生活', 'Do you remember that {place_type} near {location}',
     '{"location":["the school","the old town","our office","the subway","the walking street","the river","our neighborhood","across from the park","next to the cinema","near the market"],"place_type":["noodle shop","coffee place","bookstore","restaurant","bubble tea shop","BBQ stand","snack bar","dessert shop","hotpot place","fast food joint"]}');

-- 种子数据：场景阶段 prompt（邮件正文为英语）
INSERT OR IGNORE INTO forward_scenario_stages (scenario_slug, stage, stage_name, system_prompt, user_prompt) VALUES
('老朋友', 1, '打招呼',
 'You are an ordinary person writing an email to an old friend you have not been in touch with for years. Tone: warm, casual, slightly nostalgic, like a real person reaching out. No formal language, no marketing, no corporate tone. Keep the body between 50 and 120 words. Write entirely in English.',
 'Write a casual email to an old friend you have not contacted in a long time. You just want to say hi and catch up. Keep it natural and relaxed, like a text message but in email format.'),
('老朋友', 2, '聊近况',
 'You are an ordinary person exchanging emails with an old friend. This is your second email — you have already reconnected. Tone: more relaxed and familiar than the first. Keep body between 60 and 150 words. Write entirely in English.',
 'Write a follow-up email to an old friend, continuing from your previous catch-up. Talk about recent life updates — work, hobbies, something funny that happened. Be genuine and casual.'),
('老朋友', 3, '约见面',
 'You are an ordinary person who has been emailing with an old friend for a couple of rounds. The relationship is warmed up. Tone: enthusiastic and casual. Keep body between 40 and 100 words. Write entirely in English.',
 'Write an email to an old friend suggesting you meet up sometime soon. Keep it natural — maybe suggest grabbing coffee or dinner, or doing something you both enjoy.');

INSERT OR IGNORE INTO forward_scenario_stages (scenario_slug, stage, stage_name, system_prompt, user_prompt) VALUES
('网友', 1, '初次聊天',
 'You are someone writing to an online friend you met through a forum or social media. This is your first real email to them. Tone: friendly but slightly reserved, getting to know each other. Keep body between 50 and 120 words. Write entirely in English.',
 'Write a first email to someone you connected with online. You want to get to know them better. Mention a shared interest that brought you together.'),
('网友', 2, '分享趣事',
 'You are writing to an online friend you have exchanged a couple of messages with. Tone: open and fun, sharing something interesting. Keep body between 60 and 150 words. Write entirely in English.',
 'Write an email to your online friend sharing something interesting — a cool article, a funny experience, a new hobby you picked up. Be enthusiastic and genuine.'),
('网友', 3, '约线下',
 'You are writing to an online friend you have been chatting with regularly. You feel comfortable enough to suggest meeting in person. Tone: casual but sincere. Keep body between 40 and 100 words. Write entirely in English.',
 'Write an email suggesting you meet your online friend in person for the first time. Be casual about it — maybe you will be in their city, or suggest a low-key meetup.');

INSERT OR IGNORE INTO forward_scenario_stages (scenario_slug, stage, stage_name, system_prompt, user_prompt) VALUES
('同事', 1, '问候',
 'You are reaching out to a former colleague you have not spoken to since leaving the company. Tone: professional but warm, not stiff. Keep body between 50 and 120 words. Write entirely in English.',
 'Write an email to a former colleague you worked with. You left the company a while ago and want to reconnect. Ask how they are doing and mention something you remember about working together.'),
('同事', 2, '聊工作变动',
 'You are continuing an email exchange with a former colleague. Tone: friendly and professional. Keep body between 60 and 150 words. Write entirely in English.',
 'Write a follow-up email to your former colleague. Share what you have been up to professionally and ask about their career updates.'),
('同事', 3, '推荐机会',
 'You are writing to a former colleague you have been catching up with. Tone: helpful and casual. Keep body between 40 and 100 words. Write entirely in English.',
 'Write an email to your former colleague mentioning a job opportunity, event, or professional resource you think they might find interesting.');

INSERT OR IGNORE INTO forward_scenario_stages (scenario_slug, stage, stage_name, system_prompt, user_prompt) VALUES
('同学', 1, '怀旧',
 'You are writing to an old classmate from school or college. Tone: nostalgic and friendly. Keep body between 50 and 120 words. Write entirely in English.',
 'Write an email to an old classmate. Bring up a fun memory from school days and ask what they have been up to since graduation.'),
('同学', 2, '聊现状',
 'You are continuing an email exchange with an old classmate. Tone: warm and conversational. Keep body between 60 and 150 words. Write entirely in English.',
 'Write a follow-up email to your old classmate sharing what your life looks like now — career, family, where you live. Ask about their life too.'),
('同学', 3, '约聚会',
 'You are writing to an old classmate you have been catching up with. Tone: excited and casual. Keep body between 40 and 100 words. Write entirely in English.',
 'Write an email proposing a class reunion or a small get-together with a few classmates. Be enthusiastic but keep it low-pressure.');

INSERT OR IGNORE INTO forward_scenario_stages (scenario_slug, stage, stage_name, system_prompt, user_prompt) VALUES
('旅行分享', 1, '出发通知',
 'You are writing to a friend to tell them about an upcoming trip. Tone: excited and casual. Keep body between 50 and 120 words. Write entirely in English.',
 'Write an email to a friend telling them you are about to go on a trip. Share where you are going and what you are most excited about.'),
('旅行分享', 2, '途中见闻',
 'You are writing to a friend while traveling. Tone: enthusiastic, descriptive, sharing experiences. Keep body between 60 and 150 words. Write entirely in English.',
 'Write an email to a friend from your trip. Describe something amazing you saw or experienced — the food, the scenery, a funny encounter with locals.'),
('旅行分享', 3, '回来总结',
 'You are writing to a friend after returning from a trip. Tone: reflective and warm. Keep body between 40 and 100 words. Write entirely in English.',
 'Write an email to a friend after getting back from your trip. Share your highlights and say you should travel together sometime.');

INSERT OR IGNORE INTO forward_scenario_stages (scenario_slug, stage, stage_name, system_prompt, user_prompt) VALUES
('兴趣交流', 1, '推荐',
 'You are writing to a friend about a shared hobby or interest. Tone: enthusiastic and genuine. Keep body between 50 and 120 words. Write entirely in English.',
 'Write an email to a friend recommending something related to a hobby you both enjoy — a book, a video, a product, an event. Be specific about why you liked it.'),
('兴趣交流', 2, '讨论',
 'You are continuing a conversation with a friend about a shared interest. Tone: engaged and thoughtful. Keep body between 60 and 150 words. Write entirely in English.',
 'Write an email continuing a discussion about your shared hobby. Share your thoughts, ask their opinion, maybe debate a friendly topic within the interest.'),
('兴趣交流', 3, '约一起',
 'You are writing to a friend to suggest doing your shared hobby together. Tone: casual and inviting. Keep body between 40 and 100 words. Write entirely in English.',
 'Write an email suggesting you and your friend do something together related to your shared interest — attend an event, try a new spot, or just hang out and enjoy the hobby.');
