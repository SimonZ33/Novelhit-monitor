import sys
import os
import logging

# 添加项目根目录到路径
current_dir = os.path.dirname(os.path.abspath(__file__))
root_dir = os.path.abspath(os.path.join(current_dir, '..', '..'))
sys.path.append(root_dir)

from crawler.utils.db import Database

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def migrate():
    queries = [
        # 1. 为 books 表增加同步冷却时间戳
        "ALTER TABLE books ADD COLUMN IF NOT EXISTS last_details_synced_at TIMESTAMP;",
        
        # 2. 创建 book_snapshots 表
        """
        CREATE TABLE IF NOT EXISTS book_snapshots (
            id SERIAL PRIMARY KEY,
            book_id INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
            reads BIGINT,
            rating DECIMAL(3, 1),
            review_count INTEGER,
            scraped_at TIMESTAMP DEFAULT NOW()
        );
        """,
        
        # 3. 补全 snapshot_date 字段 (如果表已存在)
        "ALTER TABLE book_snapshots ADD COLUMN IF NOT EXISTS snapshot_date DATE DEFAULT CURRENT_DATE;",
        
        # 4. 清理 book_snapshots 重复项 (如果已存在重复数据)
        """
        DELETE FROM book_snapshots a USING book_snapshots b 
        WHERE a.id < b.id AND a.book_id = b.book_id AND a.snapshot_date = b.snapshot_date;
        """,
        
        # 5. 为快照创建每日唯一索引
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_book_snapshots_daily ON book_snapshots(book_id, snapshot_date);",
        
        # 6. 改造 book_rankings 增加日期字段
        "ALTER TABLE book_rankings ADD COLUMN IF NOT EXISTS ranking_date DATE DEFAULT CURRENT_DATE;",
        
        # 7. 清理 book_rankings 重复项
        """
        DELETE FROM book_rankings a USING book_rankings b 
        WHERE a.id < b.id AND a.book_id = b.book_id AND a.category = b.category AND a.ranking_date = b.ranking_date;
        """,
        
        # 8. 重构索引
        "ALTER TABLE book_rankings DROP CONSTRAINT IF EXISTS book_rankings_book_id_category_key;",
        "DROP INDEX IF EXISTS idx_book_rankings_daily_snapshot;",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_book_rankings_daily_snapshot ON book_rankings(book_id, category, ranking_date);"
    ]
    
    try:
        pool = Database.get_pool()
        with pool.connection() as conn:
            with conn.cursor() as cur:
                for sql in queries:
                    logger.info(f"Executing: {sql.strip().splitlines()[0]}...")
                    cur.execute(sql)
        logger.info("✅ 数据库迁移成功完成")
    except Exception as e:
        logger.error(f"❌ 数据库迁移失败: {e}")
        sys.exit(1)

if __name__ == "__main__":
    migrate()
