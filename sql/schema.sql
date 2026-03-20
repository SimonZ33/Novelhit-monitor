-- 小说书籍表 (更新版)
CREATE TABLE IF NOT EXISTS books (
    id SERIAL PRIMARY KEY,
    platform VARCHAR(50) NOT NULL,        -- 平台 (amazon, wattpad, etc.)
    external_id VARCHAR(50),              -- 官方 ID (如 goodnovel bookId)
    category VARCHAR(100),                -- 原网分类 (Breadcrumb/Genre)
    title VARCHAR(255) NOT NULL,          -- 书名
    author VARCHAR(255),                  -- 作者
    cover_url TEXT,                       -- 封面链接
    book_url TEXT NOT NULL,               -- 详情页链接 (唯一标识)
    reads BIGINT DEFAULT 0,               -- 阅读量
    chapters INTEGER DEFAULT 0,           -- 章节数
    publication_date TEXT,                -- 出版时间 (字符串格式)
    series TEXT,                          -- 系列
    publisher TEXT,                       -- 出版商
    rating DECIMAL(3, 1),                 -- 评分
    review_count INTEGER DEFAULT 0,       -- 评论数
    status VARCHAR(20) DEFAULT 'Unknown', -- 状态
    
    original_tags TEXT[],                 -- 原网Tag (爬虫抓取的原始标签)
    standard_tags TEXT[],                 -- 标准Tag (匹配后的通用标签)
    
    description TEXT,                     -- 简介
    votes BIGINT DEFAULT 0,               -- 获票数
    is_completed BOOLEAN DEFAULT false,   -- 是否完结
    rank_order INTEGER DEFAULT 0,         -- 排名权重
    recommendations JSONB DEFAULT '[]',    -- 推荐列表 (封面, 标题, 阅读数, 章节, 完结, 标签)
    updated_at TIMESTAMP DEFAULT NOW(),   -- 最后抓取时间
    created_at TIMESTAMP DEFAULT NOW(),   -- 首次入库时间
    UNIQUE(platform, book_url)            -- 防止重复
);

-- Tag 映射规则表
CREATE TABLE IF NOT EXISTS tag_rules (
    id SERIAL PRIMARY KEY,
    standard_tag VARCHAR(50) UNIQUE NOT NULL,  -- 标准Tag名
    keywords TEXT[] NOT NULL,              -- 匹配关键词列表
    created_at TIMESTAMP DEFAULT NOW()
);

-- 索引
CREATE INDEX idx_platform_category ON books(platform, category);
CREATE INDEX idx_external_id ON books(external_id);
CREATE INDEX idx_reads ON books(reads DESC);
CREATE INDEX idx_standard_tags ON books USING GIN(standard_tags); -- GIN索引加速数组查询

-- 预插入21个通用Tag规则
INSERT INTO tag_rules (standard_tag, keywords) VALUES
('Cheating Romance', ARRAY['cheating husband', 'betrayed wife']),
('Groveling Romance', ARRAY['betrayal', 'regret', 'grovel', 'apology', 'sorry']),
('Forbidden Romance', ARRAY['agegap', 'forbidden', 'affair', 'dominant']),
('Second Chance', ARRAY['secondchance', 'rekindled', 'fallinginloveagian', 'oldlove']),
('Triangle Romance', ARRAY['lovetriangle']),
('MC Romance', ARRAY['mc', 'biker', 'motorcycle']),
('Mafia Romance', ARRAY['mafia', 'mafiaboss', 'mafiafamily', 'mob', 'gangs', 'gangsters', 'crime', 'criminal', 'kidnapped']),
('Dark Romance', ARRAY['dark romance']),
('Sex Romance', ARRAY['sex', 'steamy', 'erotic', 'mature', '18+', 'daddy', 'seduction']),
('Enemies-to-lovers', ARRAY['enemies-to-lovers']),
('Friends-to-lovers', ARRAY['friends-to-lovers']),
('Fake love', ARRAY['fake love', 'arranged marriage', 'contract marriage']),
('Billionaire', ARRAY['billionaire', 'boss', 'ceo', 'possessive']),
('Face-slapping', ARRAY['convenience wife', 'rejected', 'revenge']),
('Age gap', ARRAY['daddy', 'uncle', 'daughter']),
('Reborn/Rebirth', ARRAY['weak to strong', 'strong women', 'revenge']),
('Forced marriage', ARRAY['arranged marriage']),
('LGBTQ+', ARRAY['bl', 'boyxboy', 'gay', 'girlxgirl', 'lesbian', 'gaylove', 'bisexual']),
('Werewolf', ARRAY['mate', 'fated mate', 'alpha', 'omega', 'luna', 'rejected luna', 'pack', 'matebond', 'supernatural']),
('New Adult/Contemporary', ARRAY['billionaire', 'young adult', 'chicklit', 'slow burn', 'college', 'bad boy']),
('Short Stories', ARRAY['short chapters', 'completed'])
ON CONFLICT (standard_tag) DO UPDATE SET keywords = EXCLUDED.keywords;
