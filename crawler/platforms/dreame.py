"""
Dreame 爬虫 - 基于 Playwright 和 __NEXT_DATA__ 解析
支持 Genres 和 Rankings 分类
"""

import asyncio
import logging
import sys
import os
import re
import json
import random
from datetime import datetime

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode

# 将项目根目录添加到路径
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from crawler.utils.db import Database
from crawler.utils.tag_matcher import TagMatcher
from crawler.config import DREAME_CONFIG
from crawler.platforms.base import BaseCrawler

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 配置
CATEGORIES = DREAME_CONFIG["categories"]
MAX_PAGES = DREAME_CONFIG["max_pages"]

class DreameCrawler(BaseCrawler):
    """Dreame 现代化爬虫 - 继承自 BaseCrawler"""
    platform = "dreame"
    
    def __init__(self, headless=True):
        super().__init__()
        self.pending_details = []
        self.processed_urls = set()
        # 🛡️ 防御：优先从平台配置获取
        self.batch_size = DREAME_CONFIG.get("batch_size", self.batch_size)
        self.session_reboot_limit = DREAME_CONFIG.get("session_reboot_limit", self.session_reboot_limit)

    async def run(self, run_genres=True, run_rankings=True) -> int:
        """核心运行逻辑"""
        logger.info(f"🚀 {self.platform.capitalize()} 爬虫启动 [Requests-SSR 模式]...")
        TagMatcher.load_rules()
        total_captured = 0
        
        # 1. 列表探索 (Requests 模式)
        # 第一阶段：探索 Genres
        if run_genres:
            for name, url in CATEGORIES.get("genres", {}).items():
                logger.info(f"📚 处理分类: {name}")
                await self._scrape_category_list_requests(name, url, is_ranking=False)
                await asyncio.sleep(random.uniform(1, 2))

        # 第二阶段：探索 Rankings
        if run_rankings:
            for name, url in CATEGORIES.get("rankings", {}).items():
                logger.info(f"🏆 处理榜单: {name}")
                await self._scrape_category_list_requests(name, url, is_ranking=True)
                await asyncio.sleep(random.uniform(1, 2))
                    
        # 第二阶段：详情页深度补全
        if self.pending_details:
            logger.info(f"🔄 准备异步补全 {len(self.pending_details)} 本书籍的详情细节...")
            # 🚀 优化：详情页解析使用 requests 模式，无需启动浏览器
            total_captured = await self.crawl_in_batches(self.pending_details, self._scrape_one_detail, use_browser=False)
            
        logger.info(f"✅ {self.platform.capitalize()} 任务完成，成功同步 {total_captured} 本书籍")
        return total_captured

    async def _scrape_category_list_requests(self, category_name, base_url, is_ranking=False):
        """列表页探索 - Requests 模式"""
        import requests
        from crawler.config import BROWSER_CONFIG
        
        max_p = MAX_PAGES
        prefix = "Rankings" if is_ranking else "Genres"
        full_cat = f"{prefix}-{category_name}"
        category_captured = 0
        
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
            'Accept-Language': 'en-US,en;q=0.9',
            'Referer': 'https://www.dreame.com/'
        }
        proxy_url = BROWSER_CONFIG.get("proxy_url")
        proxies = {"http": proxy_url, "https": proxy_url} if proxy_url else None

        for page in range(1, max_p + 1):
            url = f"{base_url}?page={page}" if page > 1 else base_url
            logger.info(f"  🔗 [列表第 {page} 页]: {url}")
            
            try:
                await asyncio.sleep(random.uniform(0.5, 1.5))
                response = requests.get(url, headers=headers, proxies=proxies, timeout=20)
                if response.status_code != 200:
                    logger.warning(f"  ⚠️ [Page {page}] 请求失败: {response.status_code}")
                    break
                
                # 解析 __NEXT_DATA__
                match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', response.text)
                books = []
                if match:
                    try:
                        data = json.loads(match.group(1))
                        def find_list(obj):
                            nonlocal books
                            if not obj or not isinstance(obj, (dict, list)) or books: return
                            if isinstance(obj, list):
                                if len(obj) >= 3 and (obj[0].get('bookId') or obj[0].get('id')) and (obj[0].get('author_name') or obj[0].get('name')):
                                    books = obj
                                    return
                                for item in obj: find_list(item)
                            elif isinstance(obj, dict):
                                for v in obj.values(): find_list(v)
                        
                        # 兼容 python 的递归查找
                        def find_list_py(obj):
                            nonlocal books
                            if books: return
                            if isinstance(obj, list):
                                # 🛡️ 改进：增加对书籍特征字段的校验，避免误捕获分类列表
                                if len(obj) > 0 and isinstance(obj[0], dict):
                                    first = obj[0]
                                    has_id = first.get('bookId') or first.get('id')
                                    has_book_marker = first.get('bookName') or first.get('book_name') or first.get('authorName') or first.get('author_name')
                                    if has_id and has_book_marker:
                                        books = obj
                                        return
                                for item in obj: find_list_py(item)
                            elif isinstance(obj, dict):
                                for v in obj.values(): find_list_py(v)
                        
                        find_list_py(data.get('props', {}).get('pageProps', {}))
                    except Exception as e:
                        logger.error(f"  ❌ 解析 __NEXT_DATA__ 失败: {e}")
                
                if not books:
                    # 备选：正则匹配 /story/(\d+)
                    story_ids = re.findall(r'/story/(\d+)', response.text)
                    books = [{"id": sid} for sid in set(story_ids)]
                
                if not books:
                    logger.warning(f"  ⚠️ [Page {page}] 未发现书籍列表数据")
                    break
                
                for idx, b in enumerate(books):
                    b_id = str(b.get('bookId') or b.get('id') or '')
                    if not b_id: continue
                    b_url = f"https://www.dreame.com/story/{b_id}"
                    
                    if b_url not in self.processed_urls:
                        b['url'] = b_url
                        rank = (page - 1) * 20 + idx + 1 if is_ranking else 0
                        self.pending_details.append((b, full_cat, rank))
                        self.processed_urls.add(b_url)
                        category_captured += 1
                
                logger.info(f"  📍 [Page {page}] 当前分类捕获: {category_captured} 本 | 总累积: {len(self.pending_details)} 本")
                if len(books) < 10: break # 可能到底了
                
            except Exception as e:
                logger.error(f"  ❌ [Page {page}] 请求异常: {e}")
                break

    async def _scrape_one_detail(self, crawler, item):
        """
        详情页抓取 - 混合模式 (优先使用 requests + __NEXT_DATA__)
        由于 Dreame 详情页是 SSR，且 Playwright/Chromium 极度消耗内存导致 OOM，
        此处改用轻量级解析方案，仅在必要时使用浏览器。
        """
        import requests
        raw_item, category_name, rank_order = item
        book_url = raw_item.get('url')
        if not book_url: return None

        max_retries = 2
        data = None
        
        # 🛡️ 防御：使用 requests 模拟正常浏览器头
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9',
            'Referer': 'https://www.dreame.com/'
        }

        for attempt in range(max_retries):
            try:
                # 随机延迟，避免被封
                await asyncio.sleep(random.uniform(1.0, 2.5))
                
                # 使用 requests 抓取 (如果项目有统一的 proxy，建议从 config 获取)
                from crawler.config import BROWSER_CONFIG
                proxy_url = BROWSER_CONFIG.get("proxy_url")
                proxies = {"http": proxy_url, "https": proxy_url} if proxy_url else None
                
                response = requests.get(book_url, headers=headers, proxies=proxies, timeout=15)
                if response.status_code != 200:
                    logger.warning(f"  ⚠️ [Attempt {attempt+1}] 详情页请求失败: {response.status_code} | URL: {book_url}")
                    continue
                
                # 正则解析 __NEXT_DATA__
                match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', response.text)
                if not match:
                    logger.warning(f"  ⚠️ [Attempt {attempt+1}] 未在源码中发现 __NEXT_DATA__ | URL: {book_url}")
                    continue
                
                full_json = json.loads(match.group(1))
                novel = full_json.get('props', {}).get('pageProps', {}).get('novelInfo', {}).get('novel')
                
                if not novel:
                    logger.warning(f"  ⚠️ [Attempt {attempt+1}] novelInfo.novel 节点缺失 | URL: {book_url}")
                    continue
                
                # 数据清洗与映射
                data = {
                    "id": str(novel.get('id') or novel.get('bookId') or ''),
                    "title": novel.get('name') or novel.get('book_name') or novel.get('novelName') or novel.get('title') or '',
                    "author": novel.get('author_name') or novel.get('authorName') or novel.get('pseudonym') or 'Unknown',
                    "cover": novel.get('cover_url') or novel.get('cover') or '',
                    "description": novel.get('descr') or novel.get('description') or '',
                    "tags": (novel.get('tag') or []),
                    "status": novel.get('status'),
                    "reads": novel.get('read_num') or novel.get('readCount') or novel.get('total_click') or 0,
                    "chapters": novel.get('chapter_num') or novel.get('chapterNum') or 0,
                    "review_count": novel.get('follow_num') or novel.get('followCount') or novel.get('commentCount') or 0,
                    "rating": novel.get('score') or novel.get('c_rating') or 0
                }
                
                # 特殊处理 tags (可能是对象列表)
                if data['tags'] and isinstance(data['tags'][0], dict):
                    data['tags'] = [t.get('name') or t.get('tag_name') or str(t) for t in data['tags']]
                
                if data['title']:
                    break # 成功抓取，退出重试
                
            except Exception as e:
                logger.error(f"  ❌ [Attempt {attempt+1}] 详情页解析异常: {e} | URL: {book_url}")
                if attempt == max_retries - 1: return None

        if not data or not data.get('title'): return None

        return {
            "platform": self.platform, "external_id": data['id'], "category": category_name,
            "title": data['title'], "author": data['author'],
            "cover_url": data['cover'], "book_url": book_url.split('?')[0],
            "reads": int(data.get('reads') or 0), "chapters": int(data.get('chapters') or 0),
            "rating": float(data.get('rating') or 0), "review_count": int(data.get('review_count') or 0),
            "description": data.get('description', ''), "original_tags": data.get('tags', []),
            "status": "Completed" if data.get('status') == 1 else "Ongoing",
            "rank_order": rank_order
        }

if __name__ == "__main__":
    crawler = DreameCrawler()
    asyncio.run(crawler.run())
