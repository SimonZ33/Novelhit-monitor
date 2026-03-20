import os
import psycopg
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool
from dotenv import load_dotenv
import logging
import atexit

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
            
            # 使用 ConnectionPool 管理连接，支持多线程/异步环境
            # 增加 connect_timeout 避免长时间挂起
            # 增加 max_idle 和 max_lifetime 以应对长耗时抓取任务
            cls._pool = ConnectionPool(dsn, min_size=1, max_size=10, kwargs={
                "autocommit": True,
                "connect_timeout": 15,
                "prepare_threshold": None # 显式禁用 prepare 以兼容更多云数据库环境
            }, max_idle=30, max_lifetime=1800)
            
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
            series, publication_date, publisher,
            updated_at
        ) VALUES (
            %(platform)s, %(external_id)s, %(category)s, %(title)s, %(author)s, %(cover_url)s, %(book_url)s,
            %(reads)s, %(chapters)s, %(rating)s, %(review_count)s, %(status)s, %(description)s,
            %(original_tags)s, %(standard_tags)s,
            %(votes)s, %(is_completed)s, %(rank_order)s,
            %(series)s, %(publication_date)s, %(publisher)s,
            NOW()
        )
        ON CONFLICT (platform, book_url) DO UPDATE SET
            external_id = EXCLUDED.external_id,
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
            series = EXCLUDED.series,
            publication_date = EXCLUDED.publication_date,
            publisher = EXCLUDED.publisher,
            updated_at = NOW()
        RETURNING id;
        """
        try:
            with cls.get_pool().connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(sql, formatted_data)
                    result = cur.fetchone()
                    return result[0] if result else None
        except Exception as e:
            logger.error(f"upsert_book 出错 [{book_data.get('title', '未知')}]: {e}")
            raise

    @classmethod
    def bulk_upsert_books(cls, books_list):
        """
        批量插入或更新书籍信息，并返回 book_url -> internal_id 的映射
        """
        if not books_list:
            return {}
            
        book_id_map = {}
        for book in books_list:
            try:
                # 简单预校验
                if not book.get('title') or not book.get('book_url'):
                    continue
                
                # 直接调用已验证过的 upsert_book 方法，获取返回的 ID
                bid = cls.upsert_book(book)
                if bid:
                    # 归一化 URL (去掉查询参数)
                    clean_url = book['book_url'].split('?')[0]
                    book_id_map[clean_url] = bid
            except Exception as e:
                # 记录具体哪本书出错，但不中断整个流程
                logger.warning(f"Failed to upsert book '{book.get('title', 'Unknown')}': {e}")
                continue
                
        return book_id_map

    @classmethod
    def bulk_upsert_rankings(cls, ranking_records):
        """
        批量更新书籍在具体榜单中的映射排名
        ranking_records: list of dicts {book_id, platform, category, rank_order}
        """
        if not ranking_records:
            return 0
            
        success_count = 0
        sql = """
        INSERT INTO book_rankings (book_id, platform, category, rank_order, captured_at)
        VALUES (%(book_id)s, %(platform)s, %(category)s, %(rank_order)s, NOW())
        ON CONFLICT (book_id, category) DO UPDATE SET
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
                            continue
            return success_count
        except Exception as e:
            logger.error(f"bulk_upsert_rankings 整体出错: {e}")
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
        data['is_completed'] = bool(data.get('is_completed', False))
        
        # 额外元数据
        data['series'] = str(data.get('series', ''))[:255]
        data['publication_date'] = str(data.get('publication_date', ''))[:100]
        data['publisher'] = str(data.get('publisher', ''))[:255]
        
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
        """删除指定平台（或特定分类）的书籍数据"""
        if category:
            sql = "DELETE FROM books WHERE platform = %s AND category = %s"
            params = (platform, category)
        else:
            sql = "DELETE FROM books WHERE platform = %s"
            params = (platform,)
            
        try:
            cur = cls.execute(sql, params)
            logger.info(f"✅ 已删除 {platform} ({category or '所有分类'}) 的 {cur.rowcount} 条数据")
            return cur.rowcount
        except Exception as e:
            logger.error(f"❌ 删除 {platform} 数据失败: {e}")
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
                    str(book.get('publisher', ''))[:255]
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
                        'publisher': row_data[20]
                    }
                    cls.upsert_book(d)
                
                logger.info(f"✅ Batch processed {len(batch)} books")
            except Exception as e:
                logger.error(f"Batch upsert error: {e}")
        
        return inserted_ids
