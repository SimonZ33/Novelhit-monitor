import os
import psycopg
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool
from dotenv import load_dotenv
import logging
import atexit
import time
import re

# 加载环境变量
root_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
dotenv_path = os.path.join(root_dir, 'dashboard', '.env.local')

if not os.path.exists(dotenv_path):
    dotenv_path = os.path.join(root_dir, '.env')
if not os.path.exists(dotenv_path):
    dotenv_path = os.path.join(root_dir, '.env.local')

load_dotenv(dotenv_path)

logger = logging.getLogger(__name__)

class Database:
    """数据库管理类，处理连接池与核心增删改查逻辑"""
    _pool = None

    @classmethod
    def get_pool(cls):
        """获取或初始化数据库连接池"""
        if cls._pool is None:
            dsn = os.getenv('POSTGRES_URL') or os.getenv('DATABASE_URL')
            if not dsn:
                raise ValueError("未在环境变量中找到 DATABASE_URL")
            
            cls._pool = ConnectionPool(dsn, min_size=0, max_size=5, kwargs={
                "autocommit": True,
                "connect_timeout": 15,
                "keepalives": 1,
                "keepalives_idle": 30,
                "keepalives_interval": 10,
                "keepalives_count": 5,
                "prepare_threshold": None
            }, max_idle=2, max_lifetime=300, 
            check=ConnectionPool.check_connection)
            
            atexit.register(cls.close_pool)
            logger.info("✅ 数据库连接池已创建")
            
        return cls._pool

    @classmethod
    def close_pool(cls):
        """优雅关闭连接池"""
        if cls._pool is not None:
            try:
                cls._pool.close()
                logger.info("✅ 数据库连接池已安全关闭")
            except Exception as e:
                logger.error(f"❌ 关闭连接池时出错: {e}")
            finally:
                cls._pool = None

    @classmethod
    def _retry_on_db_error(cls, func, *args, **kwargs):
        """通用的数据库重连重试包装器"""
        for attempt in range(3):
            try:
                return func(*args, **kwargs)
            except (psycopg.OperationalError, psycopg.InternalError) as e:
                err_msg = str(e).lower()
                is_lost = any(x in err_msg for x in ["closed", "lost", "eof", "broken", "disconnected"])
                if attempt < 2 and is_lost:
                    logger.warning(f"⚠️ 数据库连接丢失，正在重试 ({attempt+1})...")
                    cls.close_pool()
                    time.sleep(1 + attempt * 2)
                    continue
                raise
        return None

    @classmethod
    def execute(cls, sql, params=None):
        def _exec():
            with cls.get_pool().connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(sql, params)
                    return cur
        return cls._retry_on_db_error(_exec)

    @classmethod
    def fetch_all(cls, sql, params=None):
        def _fetch():
            with cls.get_pool().connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(sql, params)
                    return cur.fetchall()
        return cls._retry_on_db_error(_fetch)

    @classmethod
    def fetch_one(cls, sql, params=None):
        def _fetch():
            with cls.get_pool().connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(sql, params)
                    return cur.fetchone()
        return cls._retry_on_db_error(_fetch)

    @classmethod
    def _prepare_book_data(cls, book_data):
        """统一格式化书籍数据结构"""
        data = book_data.copy()
        data['title'] = str(data.get('title', ''))[:255]
        data['author'] = str(data.get('author', 'Unknown'))[:255]
        data['platform'] = str(data.get('platform', ''))[:50]
        data['external_id'] = str(data.get('external_id', ''))[:50]
        data['category'] = str(data.get('category', ''))[:100]
        data['cover_url'] = data.get('cover_url', '')
        data['book_url'] = data.get('book_url', '')
        data['description'] = data.get('description', '')
        data['reads'] = max(0, int(data.get('reads', 0)))
        data['chapters'] = max(0, int(data.get('chapters', 0)))
        data['review_count'] = max(0, int(data.get('review_count', 0)))
        data['votes'] = max(0, int(data.get('votes', 0)))
        data['rating'] = max(0.0, min(10.0, float(data.get('rating', 0) or 0)))
        data['rank_order'] = int(data.get('rank_order', 0))
        status_text = data.get('status', 'Unknown')
        data['is_completed'] = bool(data.get('is_completed', False)) or (status_text == 'Completed')
        data['series'] = str(data.get('series', ''))[:255]
        data['publication_date'] = str(data.get('publication_date', ''))[:100]
        data['publisher'] = str(data.get('publisher', ''))[:255]
        data['word_count'] = max(0, int(data.get('word_count', 0)))
        
        valid_statuses = ['Ongoing', 'Completed', 'Unknown']
        if data.get('status') not in valid_statuses:
            data['status'] = 'Unknown'
            
        data['original_tags'] = data.get('original_tags') or data.get('tags') or []
        data['standard_tags'] = data.get('standard_tags') or []
        
        data['normalized_title'] = re.sub(r'[^a-zA-Z0-9]', '', data['title']).lower().strip()
        data['normalized_author'] = re.sub(r'[^a-zA-Z0-9]', '', data['author']).lower().strip()
        return data

    @classmethod
    def bulk_upsert_books(cls, books_list, batch_size=50):
        """
        🚀 高性能批量插入书籍 (Psycopg 3 优化版)
        """
        if not books_list:
            return {}

        processed_data = []
        for book in books_list:
            if not book.get('title') or not book.get('book_url') or not book.get('platform'):
                continue
            processed_data.append(cls._prepare_book_data(book))
        
        if not processed_data:
            return {}

        sql = """
        INSERT INTO books (
            platform, external_id, category, title, author, cover_url, book_url,
            reads, chapters, rating, review_count, status, description,
            original_tags, standard_tags, votes, is_completed, rank_order,
            series, publication_date, publisher, word_count, updated_at, 
            normalized_title, normalized_author
        ) VALUES (
            %(platform)s, %(external_id)s, %(category)s, %(title)s, %(author)s, %(cover_url)s, %(book_url)s,
            %(reads)s, %(chapters)s, %(rating)s, %(review_count)s, %(status)s, %(description)s,
            %(original_tags)s, %(standard_tags)s, %(votes)s, %(is_completed)s, %(rank_order)s,
            %(series)s, %(publication_date)s, %(publisher)s, %(word_count)s, NOW(), 
            %(normalized_title)s, %(normalized_author)s
        )
        ON CONFLICT (platform, external_id) DO UPDATE SET
            book_url = EXCLUDED.book_url, title = EXCLUDED.title, author = EXCLUDED.author,
            cover_url = EXCLUDED.cover_url, reads = EXCLUDED.reads, chapters = EXCLUDED.chapters, 
            rating = EXCLUDED.rating, review_count = EXCLUDED.review_count, status = EXCLUDED.status,
            description = CASE 
                WHEN LENGTH(COALESCE(EXCLUDED.description, '')) > LENGTH(COALESCE(books.description, '')) THEN EXCLUDED.description 
                ELSE books.description 
            END,
            original_tags = EXCLUDED.original_tags, standard_tags = EXCLUDED.standard_tags,
            votes = EXCLUDED.votes, is_completed = EXCLUDED.is_completed,
            rank_order = CASE WHEN EXCLUDED.rank_order > 0 THEN EXCLUDED.rank_order ELSE books.rank_order END,
            normalized_title = EXCLUDED.normalized_title,
            normalized_author = EXCLUDED.normalized_author,
            category = CASE 
                WHEN EXCLUDED.category ILIKE '%%Rankings%%' THEN EXCLUDED.category
                WHEN books.category ILIKE '%%Rankings%%' THEN books.category
                ELSE EXCLUDED.category
            END,
            series = EXCLUDED.series, publication_date = EXCLUDED.publication_date,
            publisher = EXCLUDED.publisher, word_count = EXCLUDED.word_count, updated_at = NOW()
        RETURNING id, book_url;
        """

        def _bulk_exec():
            book_id_map = {}
            with cls.get_pool().connection() as conn:
                with conn.cursor() as cur:
                    for i in range(0, len(processed_data), batch_size):
                        batch = processed_data[i:i+batch_size]
                        for item in batch:
                            try:
                                cur.execute(sql, item)
                                res = cur.fetchone()
                                if res:
                                    bid, burl = res
                                    book_id_map[burl.split('?')[0]] = bid
                                    cls._create_snapshot_sync(cur, bid, item)
                            except Exception as e:
                                logger.warning(f"Batch item error: {e}")
            return book_id_map

        return cls._retry_on_db_error(_bulk_exec)

    @classmethod
    def _create_snapshot_sync(cls, cur, book_id, data):
        """记录数值变动快照 (增加保底记录逻辑)"""
        try:
            # 1. 获取最后一条记录，增加 scraped_at 统计时间检查
            cur.execute("""
                SELECT reads, rating, review_count, scraped_at FROM book_snapshots 
                WHERE book_id = %s ORDER BY scraped_at DESC LIMIT 1
            """, (book_id,))
            last = cur.fetchone()

            needs_new = not last
            if last:
                l_reads, l_rating, l_rev, l_scraped_at = last
                new_reads = int(data.get('reads', 0))
                abs_diff = abs(new_reads - l_reads)
                
                # 调低门槛：只要有 1 个阅读量变动或超过 0.01% 就记录
                reads_changed = (abs_diff / l_reads >= 0.0001) or (abs_diff >= 1) if l_reads > 0 else (new_reads > 0)
                rating_changed = abs(float(data.get('rating', 0)) - float(l_rating)) >= 0.01
                other_changed = (int(data.get('review_count', 0)) != l_rev)
                
                # 保底逻辑：如果距离上次快照超过 22 小时，强制产生一条新记录（保证趋势图不连断）
                from datetime import datetime, timedelta
                time_passed = datetime.now() - l_scraped_at if l_scraped_at else timedelta(hours=24)
                time_trigger = time_passed > timedelta(hours=22)
                
                needs_new = reads_changed or rating_changed or other_changed or time_trigger
            
            if needs_new:
                cur.execute("""
                    INSERT INTO book_snapshots (book_id, reads, rating, review_count, snapshot_date, scraped_at)
                    VALUES (%s, %s, %s, %s, CURRENT_DATE, NOW())
                """, (book_id, data['reads'], data['rating'], data['review_count']))
        except Exception as e:
            logger.warning(f"Snapshot failed for {book_id}: {e}")

    @classmethod
    def bulk_update_book_details(cls, platform, updates_list, batch_size=50):
        """
        🚀 高性能批量更新书籍详情
        updates_list: [{"external_id": "...", "reads": 100, ...}, ...]
        """
        if not updates_list: return 0
        
        sql = """
        UPDATE books SET 
            review_count = %(review_count)s, 
            reads = %(reads)s, 
            rating = %(rating)s, 
            chapters = %(chapters)s, 
            word_count = %(word_count)s, 
            status = %(status)s,
            description = CASE 
                WHEN LENGTH(%(description)s) > LENGTH(COALESCE(description, '')) THEN %(description)s 
                ELSE description 
            END,
            last_details_synced_at = NOW(),
            updated_at = NOW()
        WHERE platform = %(platform)s AND external_id = %(external_id)s
        """
        
        def _exec():
            count = 0
            with cls.get_pool().connection() as conn:
                with conn.cursor() as cur:
                    for i in range(0, len(updates_list), batch_size):
                        batch = updates_list[i:i+batch_size]
                        for item in batch:
                            try:
                                item['platform'] = platform
                                # 确保字段存在，避免 SQL 报错
                                for field in ['review_count', 'reads', 'rating', 'chapters', 'word_count', 'status', 'description']:
                                    if field not in item: item[field] = None
                                
                                cur.execute(sql, item)
                                count += cur.rowcount
                            except Exception as e:
                                logger.warning(f"Detail update error for {item.get('external_id')}: {e}")
            return count
        return cls._retry_on_db_error(_exec)

    @classmethod
    def bulk_upsert_rankings(cls, ranking_records):
        """批量更新排行榜映射"""
        if not ranking_records: return 0
        sql = """
        INSERT INTO book_rankings (book_id, platform, category, rank_order, ranking_date, captured_at)
        VALUES (%(book_id)s, %(platform)s, %(category)s, %(rank_order)s, CURRENT_DATE, NOW())
        ON CONFLICT (book_id, category, ranking_date) DO UPDATE SET
            rank_order = EXCLUDED.rank_order, captured_at = NOW();
        """
        def _exec():
            count = 0
            with cls.get_pool().connection() as conn:
                with conn.cursor() as cur:
                    for rec in ranking_records:
                        try:
                            cur.execute(sql, rec)
                            count += 1
                        except: continue
            return count
        return cls._retry_on_db_error(_exec)

    @classmethod
    def get_tag_rules(cls):
        try:
            rows = cls.fetch_all("SELECT standard_tag, keywords FROM tag_rules")
            return [{"tag_name": r[0], "keywords": r[1] if isinstance(r[1], list) else r[1].split(',')} for r in rows]
        except: return []

    @classmethod
    def delete_platform_books(cls, platform, category=None):
        try:
            with cls.get_pool().connection() as conn:
                with conn.cursor() as cur:
                    if category:
                        cur.execute("DELETE FROM book_rankings WHERE platform = %s AND category = %s", (platform, category))
                    else:
                        cur.execute("DELETE FROM book_rankings WHERE platform = %s", (platform,))
                        cur.execute("DELETE FROM books WHERE platform = %s", (platform,))
            return True
        except Exception as e:
            logger.error(f"Cleanup {platform} failed: {e}")
            raise
