-- ============================================
-- PostgreSQL 性能优化 (Supabase Best Practices)
-- ============================================

-- 1. 添加复合索引用于常见查询模式
-- Supabase best practice: query-missing-indexes
CREATE INDEX IF NOT EXISTS idx_platform_tag_reads 
ON books(platform, reads DESC) 
WHERE standard_tags IS NOT NULL;

-- 2. 为计数查询优化
-- Supabase best practice: data-pagination
CREATE INDEX IF NOT EXISTS idx_platform_count ON books(platform) 
WHERE platform IS NOT NULL;

-- 3. 部分索引：只索引活跃书籍
-- Supabase best practice: schema-partial-indexes
CREATE INDEX IF NOT EXISTS idx_active_books 
ON books(platform, updated_at DESC, reads DESC) 
WHERE updated_at > NOW() - INTERVAL '30 days';

-- 4. 为作者查询优化
-- Supabase best practice: query-missing-indexes
CREATE INDEX IF NOT EXISTS idx_author_reads 
ON books(author, reads DESC) 
WHERE author IS NOT NULL;

-- 5. 章节数索引（用于排序）
CREATE INDEX IF NOT EXISTS idx_chapters 
ON books(chapters DESC) 
WHERE chapters IS NOT NULL;

-- 6. 设置表统计信息目标
-- Supabase best practice: monitor-query-performance
ALTER TABLE books ALTER COLUMN platform SET STATISTICS 1000;
ALTER TABLE books ALTER COLUMN standard_tags SET STATISTICS 1000;

-- 7. 启用并行查询（如果数据量大）
-- Supabase best practice: query-parallel-workers
ALTER TABLE books SET (parallel_workers = 4);

-- 8. 定期维护
-- Supabase best practice: monitor-maintenance
-- 建议在 cron 任务中运行：
-- VACUUM ANALYZE books;
-- REINDEX TABLE books;

-- 9. 分析查询计划
ANALYZE books;

-- 10. 查看索引使用情况的查询
-- SELECT 
--   schemaname,
--   tablename,
--   indexname,
--   idx_scan as index_scans,
--   idx_tup_read as tuples_read,
--   idx_tup_fetch as tuples_fetched
-- FROM pg_stat_user_indexes 
-- WHERE schemaname = 'public' 
-- ORDER BY idx_scan DESC;
