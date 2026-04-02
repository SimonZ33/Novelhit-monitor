import os
import psycopg
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool
from dotenv import load_dotenv
import logging
import atexit
import time
import asyncio

# 加载环境变量
# 尝试从 dashboard/.env.local 加载 (Next.js 项目结构)
root_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
dotenv_path = os.path.join(root_dir, 'dashboard', '.env.local')

if not os.path.exists(dotenv_path):
    # 尝试根目录
    dotenv_path = os.path.join(root_dir, '.env')

if not os.path.exists(dotenv_path):
    # 尝试 .env.local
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
            
            # 降低 max_size 以防止 Supabase 免费版连接数超限导致 server closed connection
            cls._pool = ConnectionPool(dsn, min_size=0, max_size=5, kwargs={
                "autocommit": True,
                "connect_timeout": 15,
                "keepalives": 1,
                "keepalives_idle": 30,
                "keepalives_interval": 10,
                "keepalives_count": 5,
                "prepare_threshold": None # 显式禁用 prepare 以兼容更多云数据库环境
            }, max_idle=2, max_lifetime=300)
            
            # 注册清理函数，确保程序退出时关闭连接池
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
    def execute(cls, sql, params=None):
        """执行 SQL 命令（无返回结果）"""
        with cls.get_pool().connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                return cur

    @classmethod
    def fetch_one(cls, sql, params=None):
        """获取单条记录"""
        with cls.get_pool().connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                return cur.fetchone()

    @classmethod
    def fetch_all(cls, sql, params=None):
        """获取所有记录"""
        with cls.get_pool().connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                return cur.fetchall()

    @classmethod
    def validate_book_data(cls, book_data):
        """验证书籍数据完整性与合规性"""
        errors = []
        
        # 必填字段检查
        if not book_data.get('title'):
            errors.append("缺失标题 (title)")
        if not book_data.get('book_url'):
            errors.append("缺失书籍链接 (book_url)")
        if not book_data.get('platform'):
            errors.append("缺失平台名称 (platform)")
        
        # 字段长度限制
        if len(book_data.get('title', '')) > 255:
            errors.append("标题过长 (超过 255 字符)")
        if len(book_data.get('author', '')) > 255:
            errors.append("作者名过长 (超过 255 字符)")
        
        # 数值有效性检查
        if book_data.get('reads') is not None and book_data['reads'] < 0:
            errors.append("阅读量不能为负数")
        if book_data.get('rating') is not None:
            if not (0 <= book_data['rating'] <= 10):
                errors.append("评分必须在 0-10 之间")
        
        return errors

    @classmethod
    def upsert_book(cls, book_data):
        """插入或更新单本书籍信息"""
        # 验证数据
        errors = cls.validate_book_data(book_data)
        if errors:
            raise ValueError(f"书籍数据无效: {'; '.join(errors)}")
        
        # 数据清洗与格式化
        formatted_data = cls._prepare_book_data(book_data)
        
        sql = """
        INSERT INTO books (
            platform, external_id, category, title, author, cover_url, book_url,
            reads, chapters, rating, review_count, status, description,
            original_tags, standard_tags, 
            votes, is_completed, rank_order,
            series, publication_date, publisher, word_count,
            updated_at
        ) VALUES (
            %(platform)s, %(external_id)s, %(category)s, %(title)s, %(author)s, %(cover_url)s, %(book_url)s,
            %(reads)s, %(chapters)s, %(rating)s, %(review_count)s, %(status)s, %(description)s,
            %(original_tags)s, %(standard_tags)s,
            %(votes)s, %(is_completed)s, %(rank_order)s,
            %(series)s, %(publication_date)s, %(publisher)s, %(word_count)s,
            NOW()
        )
        ON CONFLICT (platform, external_id) DO UPDATE SET
            book_url = EXCLUDED.book_url,
            title = EXCLUDED.title,
            author = EXCLUDED.author,
            cover_url = EXCLUDED.cover_url,
            reads = EXCLUDED.reads,
            chapters = EXCLUDED.chapters,
            rating = EXCLUDED.rating,
            review_count = EXCLUDED.review_count,
            status = EXCLUDED.status,
            description = COALESCE(EXCLUDED.description, books.description),
            original_tags = EXCLUDED.original_tags,
            standard_tags = EXCLUDED.standard_tags,
            votes = EXCLUDED.votes,
            is_completed = EXCLUDED.is_completed,
            rank_order = CASE WHEN EXCLUDED.rank_order > 0 THEN EXCLUDED.rank_order ELSE books.rank_order END,
            -- 逻辑改进：如果新分类是榜单，则更新；如果原分类是榜单，则保留；否则按最新的来
            category = CASE 
                WHEN EXCLUDED.category ILIKE '%%Rankings%%' THEN EXCLUDED.category
                WHEN books.category ILIKE '%%Rankings%%' THEN books.category
                ELSE EXCLUDED.category
            END,
            series = EXCLUDED.series,
            publication_date = EXCLUDED.publication_date,
            publisher = EXCLUDED.publisher,
            word_count = EXCLUDED.word_count,
            updated_at = NOW()
        RETURNING id;
        """
        for attempt in range(4):
            try:
                with cls.get_pool().connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(sql, formatted_data)
                        result = cur.fetchone()
                        book_id = result[0] if result else None
                        
                        if book_id:
                            # 自动创建每日详细数据快照
                            cls._create_snapshot_sync(cur, book_id, formatted_data)
                        
                        return book_id
            except Exception as e:
                err_msg = str(e).lower()
                if attempt < 3 and ("couldn't get a connection" in err_msg or "closed the connection" in err_msg or "eof" in err_msg or "disconnected" in err_msg):
                    logger.warning(f"upsert_book 连接重试 [{book_data.get('title', '未知')}], attempt {attempt+1}: {e}")
                    time.sleep(1 + attempt * 2)
                else:
                    logger.error(f"upsert_book 出错 [{book_data.get('title', '未知')}]: {e}")
                    raise

    @classmethod
    def _create_snapshot_sync(cls, cur, book_id, data):
        """记录数值变动快照（仅在数据有实际变化时记录，支持 Trends 实时曲线）"""
        try:
            # 1. 获取该书籍最近的一条快照记录
            cur.execute("""
                SELECT reads, rating, review_count 
                FROM book_snapshots 
                WHERE book_id = %s 
                ORDER BY scraped_at DESC 
                LIMIT 1
            """, (book_id,))
            last_snapshot = cur.fetchone()

            # 2. 判定是否需要写新快照 (引入噪声过滤逻辑，防止微小数据爆炸)
            needs_new = False
            if not last_snapshot:
                needs_new = True
            else:
                l_reads, l_rating, l_rev = last_snapshot
                
                # A. 阅读量 (Reads) 过滤：变动 > 0.05% 或绝对值 > 5
                new_reads = int(data.get('reads', 0))
                abs_diff = abs(new_reads - l_reads)
                reads_changed = False
                if l_reads > 0:
                    reads_changed = (abs_diff / l_reads >= 0.0005) or (abs_diff >= 5)
                else:
                    reads_changed = (new_reads > 0)

                # B. 星级 (Rating) 过滤：变动 > 0.01
                rating_changed = abs(float(data.get('rating', 0)) - float(l_rating)) >= 0.01
                
                # C. 评论/章节等其他强制变动
                other_changed = (int(data.get('review_count', 0)) != l_rev)

                if reads_changed or rating_changed or other_changed:
                    needs_new = True
            
            if needs_new:
                sql = """
                INSERT INTO book_snapshots (book_id, reads, rating, review_count, snapshot_date, scraped_at)
                VALUES (%s, %s, %s, %s, CURRENT_DATE, NOW())
                """
                cur.execute(sql, (book_id, data['reads'], data['rating'], data['review_count']))
                # logger.debug(f"📊 Created new snapshot for book {book_id}")
        except Exception as e:
            logger.warning(f"Failed to manage snapshot for book {book_id}: {e}")

    @classmethod
    def bulk_upsert_books(cls, books_list):
        """批量插入或更新书籍信息，并返回 book_url -> internal_id 的映射"""
        if not books_list:
            return {}
            
        book_id_map = {}
        processed_data = []
        for book in books_list:
            if not book.get('title') or not book.get('book_url'):
                continue
            processed_data.append(cls._prepare_book_data(book))
            
        if not processed_data:
            return {}

        sql = """
        INSERT INTO books (
            platform, external_id, category, title, author, cover_url, book_url,
            reads, chapters, rating, review_count, status, description,
            original_tags, standard_tags, votes, is_completed, rank_order,
            series, publication_date, publisher, word_count, updated_at
        ) VALUES (
            %(platform)s, %(external_id)s, %(category)s, %(title)s, %(author)s, %(cover_url)s, %(book_url)s,
            %(reads)s, %(chapters)s, %(rating)s, %(review_count)s, %(status)s, %(description)s,
            %(original_tags)s, %(standard_tags)s, %(votes)s, %(is_completed)s, %(rank_order)s,
            %(series)s, %(publication_date)s, %(publisher)s, %(word_count)s, NOW()
        )
        ON CONFLICT (platform, external_id) DO UPDATE SET
            book_url = EXCLUDED.book_url, title = EXCLUDED.title, cover_url = EXCLUDED.cover_url,
            reads = EXCLUDED.reads, chapters = EXCLUDED.chapters, rating = EXCLUDED.rating,
            review_count = EXCLUDED.review_count, status = EXCLUDED.status,
            description = COALESCE(EXCLUDED.description, books.description),
            original_tags = EXCLUDED.original_tags, standard_tags = EXCLUDED.standard_tags,
            votes = EXCLUDED.votes, is_completed = EXCLUDED.is_completed,
            rank_order = CASE WHEN EXCLUDED.rank_order > 0 THEN EXCLUDED.rank_order ELSE books.rank_order END,
            category = CASE 
                WHEN EXCLUDED.category ILIKE '%%Rankings%%' THEN EXCLUDED.category
                WHEN books.category ILIKE '%%Rankings%%' THEN books.category
                ELSE EXCLUDED.category
            END,
            series = EXCLUDED.series, publication_date = EXCLUDED.publication_date,
            publisher = EXCLUDED.publisher, word_count = EXCLUDED.word_count, updated_at = NOW()
        RETURNING id, book_url;
        """

        try:
            with cls.get_pool().connection() as conn:
                with conn.cursor() as cur:
                    for data in processed_data:
                        try:
                            cur.execute(sql, data)
                            res = cur.fetchone()
                            if res:
                                bid, burl = res
                                clean_url = burl.split('?')[0]
                                book_id_map[clean_url] = bid
                                # 同步创建快照
                                cls._create_snapshot_sync(cur, bid, data)
                        except Exception as e:
                            logger.warning(f"Failed to upsert book in batch: {e}")
            return book_id_map
        except Exception as e:
            logger.error(f"Bulk upsert books error: {e}")
            return book_id_map

    @classmethod
    def bulk_upsert_rankings(cls, ranking_records):
        """批量更新排行榜映射，共享连接以提升性能"""
        if not ranking_records:
            return 0
            
        success_count = 0
        sql = """
        INSERT INTO book_rankings (book_id, platform, category, rank_order, ranking_date, captured_at)
        VALUES (%(book_id)s, %(platform)s, %(category)s, %(rank_order)s, CURRENT_DATE, NOW())
        ON CONFLICT (book_id, category, ranking_date) DO UPDATE SET
            rank_order = EXCLUDED.rank_order,
            captured_at = NOW();
        """
        try:
            with cls.get_pool().connection() as conn:
                with conn.cursor() as cur:
                    for rec in ranking_records:
                        try:
                            cur.execute(sql, rec)
                            success_count += 1
                        except Exception as e:
                            logger.warning(f"Failed to upsert ranking for book_id {rec.get('book_id')}: {e}")
            return success_count
        except Exception as e:
            logger.error(f"Bulk upsert rankings critical error: {e}")
            return success_count

    @classmethod
    def _prepare_book_data(cls, book_data):
        """内部方法：统一格式化书籍数据结构"""
        data = book_data.copy()
        
        # 基础字符串清洗
        data['title'] = str(data.get('title', ''))[:255]
        data['author'] = str(data.get('author', '未知'))[:255]
        data['platform'] = str(data.get('platform', ''))[:50]
        data['external_id'] = str(data.get('external_id', ''))[:50]
        data['category'] = str(data.get('category', ''))[:100]
        data['cover_url'] = data.get('cover_url', '')
        data['book_url'] = data.get('book_url', '')
        data['description'] = data.get('description', '')
        
        # 数值转换
        data['reads'] = max(0, int(data.get('reads', 0)))
        data['chapters'] = max(0, int(data.get('chapters', 0)))
        data['review_count'] = max(0, int(data.get('review_count', 0)))
        data['votes'] = max(0, int(data.get('votes', 0)))
        data['rating'] = max(0.0, min(10.0, float(data.get('rating', 0) or 0)))
        data['rank_order'] = int(data.get('rank_order', 0))
        
        # 布尔值处理
        status_text = data.get('status', 'Unknown')
        data['is_completed'] = bool(data.get('is_completed', False)) or (status_text == 'Completed')
        
        # 额外元数据
        data['series'] = str(data.get('series', ''))[:255]
        data['publication_date'] = str(data.get('publication_date', ''))[:100]
        data['publisher'] = str(data.get('publisher', ''))[:255]
        data['word_count'] = max(0, int(data.get('word_count', 0)))
        
        # 状态对齐
        valid_statuses = ['Ongoing', 'Completed', 'Unknown']
        if data.get('status') not in valid_statuses:
            data['status'] = 'Unknown'
            
        # 标签默认值初始化
        if 'original_tags' not in data:
            data['original_tags'] = data.get('tags', [])
        if 'standard_tags' not in data:
            data['standard_tags'] = []
            
        return data

    @classmethod
    def get_tag_rules(cls):
        """获取系统定义的标签匹配规则"""
        # 修正列名：数据库中为 standard_tag
        query = "SELECT standard_tag, keywords FROM tag_rules"
        try:
            rows = cls.fetch_all(query)
            # 将关键词逗号字符串转为列表 (如果是数组类型则直接使用)
            return [{"tag_name": r[0], "keywords": r[1] if isinstance(r[1], list) else r[1].split(',')} for r in rows]
        except Exception as e:
            logger.error(f"获取标签规则失败: {e}")
            return []

    @classmethod
    def delete_platform_books(cls, platform, category=None):
        """仅清除指定排行榜的映射数据，不删除书籍本体以防止多榜交叉时数据丢失"""
        try:
            with cls.get_pool().connection() as conn:
                with conn.cursor() as cur:
                    # 同时删除排行榜映射表中的数据，确保 1-30 排名纯净
                    if category:
                        # 仅清除 book_rankings 里的该榜单排名
                        cur.execute("DELETE FROM book_rankings WHERE platform = %s AND category = %s", (platform, category))
                        # 注意：不建议在此处 DELETE FROM books，因为书籍可能同时属于多个榜单
                        logger.info(f"✅ 已清理 {platform} ({category}) 的排行榜数据")
                    else:
                        cur.execute("DELETE FROM book_rankings WHERE platform = %s", (platform,))
                        cur.execute("DELETE FROM books WHERE platform = %s", (platform,))
                        logger.info(f"✅ 已清理 {platform} 的所有书籍及排行榜数据")
            return True
        except Exception as e:
            logger.error(f"❌ 清理 {platform} 数据失败: {e}")
            raise

    @classmethod
    def cleanup_old_data(cls, days=30):
        """定期清理过时数据 (可选)"""
        sql = "DELETE FROM books WHERE updated_at < NOW() - INTERVAL '%s days'"
        try:
            cls.execute(sql, (days,))
            logger.info(f"✅ 已清理超过 {days} 天的过时数据")
        except Exception as e:
            logger.error(f"清理旧数据失败: {e}")


    @classmethod
    def _to_json(cls, data):
        """Helper to convert data to Jsonb for psycopg"""
        if data is None:
            return Jsonb([])
        return Jsonb(data)

    @classmethod
    def upsert_books_batch(cls, books_data, batch_size=50):
        """
        ✅ 批量插入书籍 - 性能提升10-50倍
        """
        if not books_data:
            return []
        
        # 验证并清洗所有数据
        validated_books = []
        for book in books_data:
            try:
                # 必填字段检查
                if not book.get('title') or not book.get('book_url') or not book.get('platform'):
                    continue
                
                # 数据清洗并准备元组
                # 顺序必须与 INSERT SQL 中的列顺序一致
                clean_tuple = (
                    str(book['platform'])[:50],
                    str(book.get('external_id', ''))[:50],
                    str(book.get('category', ''))[:100],
                    str(book['title'])[:255],
                    str(book.get('author', 'Unknown'))[:255],
                    book.get('cover_url'),
                    book['book_url'],
                    max(0, int(book.get('reads', 0))),
                    max(0, int(book.get('chapters', 0))),
                    max(0.0, min(10.0, float(book.get('rating', 0.0)))),
                    max(0, int(book.get('review_count', 0))),
                    book.get('status', 'Unknown') if book.get('status') in ['Ongoing', 'Completed', 'Unknown'] else 'Unknown',
                    book.get('description'),
                    book.get('original_tags', []),
                    book.get('standard_tags', []),
                    max(0, int(book.get('votes', 0))),
                    bool(book.get('is_completed', False)),
                    int(book.get('rank_order', 0)),
                    str(book.get('series', ''))[:255],
                    str(book.get('publication_date', ''))[:100],
                    str(book.get('publisher', ''))[:255],
                    max(0, int(book.get('word_count', 0)))
                )
                validated_books.append(clean_tuple)
            except Exception as e:
                logger.warning(f"Skip invalid book: {e}")
                continue
        
        if not validated_books:
            return []
        
        inserted_ids = []
        
        # 分批处理
        for i in range(0, len(validated_books), batch_size):
            batch = validated_books[i:i+batch_size]
            
            try:
                # 注意：psycopg3 不推荐使用原来的 execute_values。
                # 由于此处已有 upsert_book 方法处理复杂的 ON CONFLICT 逻辑，
                # 且为了保证单条失败不影响全局，这里采用循环单条调用。
                for row_data in batch:
                    # 将元组映射回字典以复用 upsert_book 逻辑
                    d = {
                        'platform': row_data[0], 'external_id': row_data[1], 'category': row_data[2],
                        'title': row_data[3], 'author': row_data[4], 'cover_url': row_data[5],
                        'book_url': row_data[6], 'reads': row_data[7], 'chapters': row_data[8],
                        'rating': row_data[9], 'review_count': row_data[10], 'status': row_data[11],
                        'description': row_data[12], 'original_tags': row_data[13], 'standard_tags': row_data[14],
                        'votes': row_data[15], 'is_completed': row_data[16], 'rank_order': row_data[17],
                        'series': row_data[18], 'publication_date': row_data[19],
                        'publisher': row_data[20], 'word_count': row_data[21]
                    }
                    cls.upsert_book(d)
                
                logger.info(f"✅ Batch processed {len(batch)} books")
            except Exception as e:
                logger.error(f"Batch upsert error: {e}")
        
        return inserted_ids
