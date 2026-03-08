-- 为 books 表增加推荐字段 (JSONB 格式)
-- 包含：封面，小说名，阅读数，章节数，是否完结，同类标签
ALTER TABLE books ADD COLUMN IF NOT EXISTS recommendations JSONB DEFAULT '[]';

-- 添加注释
COMMENT ON COLUMN books.recommendations IS '同类相关推荐列表 (封面, 标题, 阅读数, 章节, 完结状态, 标签)';
