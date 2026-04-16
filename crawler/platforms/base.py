import asyncio
import logging
import random
import sys
import os
from typing import List, Dict, Optional, Any
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode

# 添加项目根目录到路径
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from crawler.utils.db import Database
from crawler.utils.tag_matcher import TagMatcher
from crawler.config import BROWSER_CONFIG, CRAWLER_CONFIG

logger = logging.getLogger(__name__)

class BaseCrawler:
    """
    爬虫基类 - 提供标准化的生命周期管理与韧性机制

    资源管理策略：
    - 每个平台 1 个浏览器进程（通过 main.py Semaphore(2) 限制并发数）
    - 自动管理 CDP 端口，避免多实例端口冲突
    - session_reboot_limit 控制单 Session 处理上限，周期性重启防内存泄漏
    - failure_threshold 熔断保护，防止网络异常下无限循环
    """
    platform = "abstract"
    
    def __init__(self):
        self.consecutive_failures = 0
        self.failure_threshold = 3  # 连续失败熔断阈值
        self.session_reboot_limit = CRAWLER_CONFIG.get("session_reboot_limit", 25) # Session 重启周期
        self.page_timeout = 60000
        # 🛡️ 防御：从配置中心同步行为参数
        self.batch_size = CRAWLER_CONFIG.get("batch_size", 10)
        self.scroll_times = CRAWLER_CONFIG.get("scroll_times", 15)
        self.scroll_delay_min = CRAWLER_CONFIG.get("scroll_delay_min", 2000)
        self.scroll_delay_max = CRAWLER_CONFIG.get("scroll_delay_max", 4000)
        
        self.browser_config = self._get_default_browser_config()
        self.lock = asyncio.Lock() # 并发安全锁
        
    def _get_default_browser_config(self) -> BrowserConfig:
        """
        生成标准化的 Ghost 模式浏览器配置
        """
        # 🛡️ 防御：如果代理导致连接失败，允许在子类中覆盖
        proxy_url = BROWSER_CONFIG.get("proxy_url")
        
        return BrowserConfig(
            browser_type="chromium",
            headless="new" if BROWSER_CONFIG.get("headless", True) else False,
            use_managed_browser=True,
            enable_stealth=True,
            java_script_enabled=True,
            user_agent=BROWSER_CONFIG.get("user_agent"), 
            proxy=proxy_url if proxy_url else None,
            extra_args=[
                "--disable-dev-shm-usage",
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-gpu"
            ]
        )

    async def run(self) -> int:
        """
        标准入口方法。子类应实现特定的逻辑。
        """
        raise NotImplementedError("Subclasses must implement run()")

    async def crawl_in_batches(self, items: List[Any], scrape_func, flush_func=None, concurrency: int = None, use_browser: bool = True) -> int:
        """
        高性能并发抓取逻辑 - 浏览器复用 + 信号量并发控制
        
        :param items: 待处理的任务项列表
        :param scrape_func: 处理单个任务项的协程函数 (需要参数: crawler, item)
        :param flush_func: 自定义入库函数
        :param use_browser: 是否启动浏览器。如果 scrape_func 使用 requests 等非浏览器方式，可设为 False。
        """
        total_saved = 0
        batch_data = []
        target_flush = flush_func or self._flush_to_db
        # 显式传入的 concurrency 优先级最高，其次读配置，最后降回默认 5
        concurrency_limit = concurrency if concurrency is not None else BROWSER_CONFIG.get("concurrency", 5)
        max_retries = 3
        
        # 信号量控制
        semaphore = asyncio.Semaphore(concurrency_limit)
        
        # 加载标签规则 (全局一次)
        TagMatcher.load_rules()

        logger.info(f"🚀 [{self.platform.upper()}] 开始并发抓取流程 (总计: {len(items)}, 并发数: {concurrency_limit}, 重启周期: {self.session_reboot_limit})...")

        async def semaphore_wrapper(crawler_instance, item, index):
            nonlocal total_saved
            async with semaphore:
                result = None
                for attempt in range(max_retries):
                    try:
                        # 随机微小抖动，避免瞬间并发峰值
                        await asyncio.sleep(random.uniform(0.5, 1.5) * (attempt + 1))

                        result = await scrape_func(crawler_instance, item)
                        if result:
                            break

                        logger.warning(f"  ⚠️ 抓取结果为空 (尝试 {attempt+1}/{max_retries}): 索引 {index}")
                    except Exception as e:
                        logger.error(f"  ❌ 抓取任务异常 (尝试 {attempt+1}/{max_retries}, 索引 {index}): {e}")
                        if attempt == max_retries - 1:
                            return

                if result:
                    # 🛡️ 防御：并发安全缓冲区操作
                    async with self.lock:
                        batch_data.append(result)
                        logger.info(f"  ✅ [{len(batch_data)}] 已捕获: {result.get('title', 'Unknown')[:32]}... ({index}/{len(items)})")

                        # 达到 batch_size 就入库
                        if len(batch_data) >= self.batch_size:
                            data_to_flush = batch_data[:]
                            batch_data.clear()
                            # 注意：target_flush 内部应处理好重试
                            saved = target_flush(data_to_flush)
                            total_saved += saved
                else:
                    logger.warning(f"  🚫 抓取任务彻底失败: 索引 {index}")

        # 分块执行，支持 Session 重启
        reboot_limit = self.session_reboot_limit
        for i in range(0, len(items), reboot_limit):
            chunk = items[i:i + reboot_limit]
            chunk_num = i // reboot_limit + 1
            total_chunks = (len(items) + reboot_limit - 1) // reboot_limit
            
            if use_browser:
                logger.info(f"🔄 [{self.platform.upper()}] 启动新浏览器会话 (块 {chunk_num}/{total_chunks}), 处理 {len(chunk)} 个任务...")
                async with AsyncWebCrawler(config=self.browser_config) as crawler:
                    tasks = [semaphore_wrapper(crawler, item, i + j + 1) for j, item in enumerate(chunk)]
                    await asyncio.gather(*tasks)
            else:
                logger.info(f"⚡ [{self.platform.upper()}] 使用非浏览器模式 (块 {chunk_num}/{total_chunks}), 处理 {len(chunk)} 个任务...")
                tasks = [semaphore_wrapper(None, item, i + j + 1) for j, item in enumerate(chunk)]
                await asyncio.gather(*tasks)

        # 最后清理缓冲区
        if batch_data:
            total_saved += target_flush(batch_data)
            
        logger.info(f"🏁 [{self.platform.upper()}] 批量采集结束，成功保存 {total_saved} 条数据")
        return total_saved

    def _flush_to_db(self, data: List[Dict]) -> int:
        """将数据批量写入数据库，并自动同步排行榜快照"""
        try:
            # 1. 基础书籍数据入库
            inserted_map = Database.bulk_upsert_books(data)
            
            # 2. 自动检测并同步排行榜映射 (book_rankings)
            ranking_records = []
            for item in data:
                rank = item.get("rank_order", 0)
                if rank > 0:
                    # 尝试从 id_map 获取 book_id，优先匹配原始 URL，再匹配清洗后的 URL
                    raw_url = item["book_url"]
                    clean_url = raw_url.split('?')[0]
                    book_id = inserted_map.get(raw_url) or inserted_map.get(clean_url)
                    
                    if book_id:
                        ranking_records.append({
                            "book_id": book_id,
                            "platform": self.platform,
                            "category": item.get("category", "General"),
                            "rank_order": rank
                        })
            
            if ranking_records:
                Database.bulk_upsert_rankings(ranking_records)
                logger.info(f"  📊 [{self.platform.upper()}] 已自动同步 {len(ranking_records)} 条排行榜排名记录")
                
            return len(inserted_map)
        except Exception as e:
            logger.error(f"  ❌ 批量入库或排行榜同步失败: {e}")
            return 0

    def cleanup_title(self, title: str) -> str:
        """通用的标题清洗逻辑"""
        if not title: return ""
        # 移除常见的平台前缀/后缀
        title = title.split(" : ")[0].split(" eBook :")[0].strip()
        return title

    def _extract_js_result(self, res, key="results") -> Any:
        """从 Crawl4AI 的 js_execution_result 中健壮地提取数据"""
        if not res: return None
        
        # 处理 v0.8.6+ 可能直接在 result 对象上的情况
        jr = getattr(res, 'js_execution_result', None)
        if jr is None: 
            # 如果 res 本身是字符串（可能是 JSON），尝试解析
            if isinstance(res, str):
                try:
                    import json
                    jr = json.loads(res)
                except:
                    jr = res
            elif isinstance(res, (dict, list)):
                jr = res
            else:
                return None

        # 1. 基础提取逻辑：处理嵌套的 results
        # 有些 JS 脚本返回 { results: [...] }，有些直接返回 [...]
        if isinstance(jr, dict):
            if key in jr:
                data = jr[key]
                # 🛡️ 防御：处理双层嵌套 [[...]]
                if isinstance(data, list) and len(data) == 1 and isinstance(data[0], list):
                    return data[0]
                return data
            
            # 如果没有 key，但字典本身包含业务字段，直接返回
            if any(k in jr for k in ['id', 'title', 'book_url', 'asin', 'url', 'href']):
                return jr
        
        # 2. 如果 jr 已经是列表且非空
        if isinstance(jr, list) and jr:
            # 🛡️ 防御：如果列表第一个元素又是列表，说明是嵌套结果
            if len(jr) == 1 and isinstance(jr[0], list):
                return jr[0]
            return jr

        # 3. 递归搜索：最后的兜底策略
        def deep_search(data):
            if isinstance(data, dict):
                if key in data and data[key]: return data[key]
                for v in data.values():
                    res = deep_search(v)
                    if res: return res
            elif isinstance(data, list):
                for item in data:
                    res = deep_search(item)
                    if res: return res
            return None

        found = deep_search(jr)
        return found if found is not None else []
