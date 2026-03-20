-- 创建书籍排行榜表 (支持一书多榜)
CREATE TABLE IF NOT EXISTS book_rankings (
    id SERIAL PRIMARY KEY,
    book_id INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    platform VARCHAR(50) NOT NULL,
    category VARCHAR(100) NOT NULL, -- 如 'Rankings-Romance-Hottest'
    rank_order INTEGER NOT NULL,
    captured_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(book_id, category)
);

-- 索引：加速按平台和榜单分类查询排名
CREATE INDEX IF NOT EXISTS idx_book_rankings_lookup ON book_rankings(platform, category, rank_order);
