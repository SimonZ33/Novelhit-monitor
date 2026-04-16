-- 1. 为 books 表新增归一化标题字段
ALTER TABLE books ADD COLUMN IF NOT EXISTS normalized_title VARCHAR(255);

-- 2. 创建性能优化索引
-- 加速平台与分类筛选
CREATE INDEX IF NOT EXISTS idx_books_platform_category ON books(platform, category);
-- 加速时间过滤 (updated_at)
CREATE INDEX IF NOT EXISTS idx_books_updated_at ON books(updated_at);
-- 加速归一化标题查询 (聚合用)
CREATE INDEX IF NOT EXISTS idx_books_normalized_title ON books(normalized_title);

-- 3. 为 snapshots 表创建索引，加速趋势计算
-- 趋势计算通常需要按 book_id 过滤并按 scraped_at 倒序取最新一条，或者按 interval 过滤
CREATE INDEX IF NOT EXISTS idx_snapshots_lookup ON book_snapshots(book_id, scraped_at DESC);
