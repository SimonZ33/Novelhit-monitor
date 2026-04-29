-- 小说书籍表 (标准版)
CREATE TABLE IF NOT EXISTS books (
    id SERIAL PRIMARY KEY,
    platform VARCHAR(50) NOT NULL,        -- 平台 (amazon, wattpad, etc.)
    external_id VARCHAR(50),              -- 官方 ID (如 goodnovel bookId, amazon ASIN)
    category VARCHAR(100),                -- 分类或最后抓取时的榜单
    title VARCHAR(255) NOT NULL,          -- 书名
    author VARCHAR(255),                  -- 作者
    cover_url TEXT,                       -- 封面链接
    book_url TEXT NOT NULL,               -- 详情页链接 (唯一标识)
    reads BIGINT DEFAULT 0,               -- 阅读量
    chapters INTEGER DEFAULT 0,           -- 章节数
    rating DECIMAL(3, 1),                 -- 评分
    review_count INTEGER DEFAULT 0,       -- 评论数
    status VARCHAR(20) DEFAULT 'Unknown', -- 状态 (Ongoing/Completed)
    
    original_tags TEXT[],                 -- 原始标签
    standard_tags TEXT[],                 -- 系统匹配的标准标签
    
    description TEXT,                     -- 简介
    votes BIGINT DEFAULT 0,               -- 获票数
    is_completed BOOLEAN DEFAULT false,   -- 是否完结
    rank_order INTEGER DEFAULT 0,         -- 全局权重/排序
    word_count INTEGER DEFAULT 0,         -- 字数
    
    -- 性能优化与归一化逻辑 (Phase 1)
    normalized_title VARCHAR(255),        -- 归一化书名 (去空格去特殊字符)
    normalized_author VARCHAR(255),       -- 归一化作者 (去空格去特殊字符)
    last_details_synced_at TIMESTAMP,     -- 详情页最后同步深度抓取时间
    
    updated_at TIMESTAMP DEFAULT NOW(),   -- 最后数据更新时间
    created_at TIMESTAMP DEFAULT NOW(),   -- 首次入库时间
    UNIQUE(platform, external_id)         -- 优化的联合唯一键
);

-- 书籍数值变动快照表 (用于趋势分析 & 曲线绘制)
CREATE TABLE IF NOT EXISTS book_snapshots (
    id SERIAL PRIMARY KEY,
    book_id INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    reads BIGINT,
    rating DECIMAL(3, 1),
    review_count INTEGER,
    snapshot_date DATE DEFAULT CURRENT_DATE, -- 记录发生的日期 (用于统计去重)
    scraped_at TIMESTAMP DEFAULT NOW()
);

-- 书籍排行榜快照表 (支持一书多榜，多日期追溯)
CREATE TABLE IF NOT EXISTS book_rankings (
    id SERIAL PRIMARY KEY,
    book_id INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    platform VARCHAR(50) NOT NULL,
    category VARCHAR(100) NOT NULL,          -- 榜单细分名
    rank_order INTEGER NOT NULL,            -- 榜单物理位置
    ranking_date DATE DEFAULT CURRENT_DATE, -- 榜单日期
    captured_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(book_id, category, ranking_date)
);

-- Tag 映射规则表
CREATE TABLE IF NOT EXISTS tag_rules (
    id SERIAL PRIMARY KEY,
    standard_tag VARCHAR(50) UNIQUE NOT NULL, 
    keywords TEXT[] NOT NULL,
    created_at TIMESTAMP DEFAULT NOW()
);

-- 核心索引 (生产级性能基石)
CREATE INDEX IF NOT EXISTS idx_books_platform_ext ON books(platform, external_id);
CREATE INDEX IF NOT EXISTS idx_books_normalized_title ON books(normalized_title);
CREATE INDEX IF NOT EXISTS idx_books_normalized_author ON books(normalized_author);
CREATE INDEX IF NOT EXISTS idx_books_standard_tags ON books USING GIN(standard_tags);
CREATE INDEX IF NOT EXISTS idx_snapshots_lookup ON book_snapshots(book_id, snapshot_date);
CREATE INDEX IF NOT EXISTS idx_snapshots_scraped_lookup ON book_snapshots(book_id, scraped_at DESC);
CREATE INDEX IF NOT EXISTS idx_rankings_lookup ON book_rankings(platform, category, ranking_date);
CREATE INDEX IF NOT EXISTS idx_rankings_history_lookup ON book_rankings(book_id, category, ranking_date DESC);
CREATE INDEX IF NOT EXISTS idx_rankings_order ON book_rankings(rank_order);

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
