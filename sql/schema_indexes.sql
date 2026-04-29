-- ============================================
-- 性能优化索引
-- ============================================

-- 1. 更新时间索引(用于查询最新数据)
CREATE INDEX IF NOT EXISTS idx_updated_at ON books(updated_at DESC);

-- 2. 作者索引(查询作者作品)
CREATE INDEX IF NOT EXISTS idx_author ON books(author);

-- 3. 复合索引: platform + reads (分平台热门排序)
CREATE INDEX IF NOT EXISTS idx_platform_reads ON books(platform, reads DESC);

-- 4. 复合索引: platform + updated_at (分平台最新)
CREATE INDEX IF NOT EXISTS idx_platform_updated ON books(platform, updated_at DESC);

-- 5. 状态索引(筛选完结/连载)
CREATE INDEX IF NOT EXISTS idx_status ON books(status);

-- 6. 评分索引(按评分排序)
CREATE INDEX IF NOT EXISTS idx_rating ON books(rating DESC) WHERE rating IS NOT NULL;

-- 7. GIN索引: 标签数组(加速标签查询)
CREATE INDEX IF NOT EXISTS idx_standard_tags ON books USING GIN(standard_tags);

-- 8. 部分索引: 只索引热门书籍(reads > 100000)
CREATE INDEX IF NOT EXISTS idx_hot_books ON books(reads DESC, rating DESC) 
WHERE reads > 100000;

-- 9. Global 模式优化索引 (无 platform 前缀)
CREATE INDEX IF NOT EXISTS idx_global_reads ON books(reads DESC);
CREATE INDEX IF NOT EXISTS idx_normalized_title ON books(normalized_title);

-- 10. 趋势/详情回溯查询索引
CREATE INDEX IF NOT EXISTS idx_snapshots_scraped_lookup ON book_snapshots(book_id, scraped_at DESC);
CREATE INDEX IF NOT EXISTS idx_rankings_history_lookup ON book_rankings(book_id, category, ranking_date DESC);

-- 分析表,更新统计信息
ANALYZE books;
ANALYZE tag_rules;
