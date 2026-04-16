"""
GoodNovel 爬虫 (API 增强版)
支持三种数据来源：
  1. Novels 分类 (通过内部 API: /hwyc/home/book/search)
  2. Short Stories 分类 (通过内部 API: /hwyc/home/book/search)
  3. Rankings 榜单 (通过 Playwright 抓取，保留 1:1 排名)

特点：
- 使用 API 抓取列表，速度提升 10 倍
- 保存原始 Book ID 到 external_id 字段
- 还原 1:1 榜单排名 (rank_order)
"""

import asyncio
import logging
import re
import sys
import os
import json
from datetime import datetime
import httpx
import random
from typing import List, Dict, Any

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode

# 将项目根目录添加到路径
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from crawler.utils.db import Database
from crawler.utils.tag_matcher import TagMatcher
from crawler.utils.stealth_utils import StealthUtils
from crawler.config import GOODNOVEL_CONFIG
from crawler.platforms.base import BaseCrawler

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 配置
MAX_PAGES = GOODNOVEL_CONFIG.get("max_pages", 10)
API_URL = "https://www.goodnovel.com/hwyc/home/book/search"

def _parse_number(s) -> int:
    """将 '1.2M' / '450' / 123 统一转换为整数"""
    if s is None: return 0
    if isinstance(s, (int, float)): return int(s)
    s = str(s).upper().replace(',', '')
    try:
        if 'M' in s:
            return int(float(s.replace('M', '')) * 1_000_000)
        elif 'K' in s:
            return int(float(s.replace('K', '')) * 1_000)
        else:
            return int(float(re.sub(r'[^0-9.]', '', s) or 0))
    except (ValueError, TypeError):
        return 0

class GoodNovelCrawler(BaseCrawler):
    """GoodNovel 爬虫 - 继承自 BaseCrawler"""
    platform = "goodnovel"

    def __init__(self):
        super().__init__()
        self.pending_details = []  # 待补全详情的书籍队列
        # 🛡️ 防御：优先从平台配置获取
        self.batch_size = GOODNOVEL_CONFIG.get("batch_size", self.batch_size)
        self.session_reboot_limit = GOODNOVEL_CONFIG.get("session_reboot_limit", self.session_reboot_limit)
        self.headers = {
            "Content-Type": "application/json;charset=UTF-8",
            "currentlanguage": "en",
            "User-Agent": StealthUtils.REAL_USER_AGENTS[0],
            "Origin": "https://www.goodnovel.com",
            "Referer": "https://www.goodnovel.com/"
        }

    async def run(self) -> int:
        """主入口"""
        logger.info(f"🚀 启动 {self.platform.capitalize()} 现代化爬虫 [基类模式]...")
        TagMatcher.load_rules()
        
        # 0. 获取基础 Cookies (API 请求由于 Crawl4AI 托管，通常不需要手动处理)
        await self._warmup_cookies()
        
        total_count = 0
        try:
            # 第一阶段：API 抓取列表 (不依赖 Crawler 实例，直接运行)
            total_count += await self._run_category_api_tasks()
            
            # 使用基类的上下文管理器处理浏览器任务
            async with AsyncWebCrawler(config=self.browser_config) as crawler:
                # 第二阶段：浏览器抓取榜单 (因为数量较少，不分段，共用一个 session)
                total_count += await self._run_ranking_tasks(crawler)
            
            # 第三阶段：详情页深度补全 (使用基类的分段逻辑，支持 Session 重启)
            if self.pending_details:
                logger.info(f"🔄 准备异步补全 {len(self.pending_details)} 本书籍的详情细节...")
                # 由于 pending_details 包含重复项，先去重
                unique_details = list({url: bid for bid, url in self.pending_details}.items())
                # 转换回 (bid, url) 格式
                unique_tasks = [(bid, url) for url, bid in unique_details]
                
                # 使用批量更新函数作为 flush_func
                total_count += await self.crawl_in_batches(
                    unique_tasks, 
                    self._fetch_and_update_details,
                    flush_func=self._batch_flush_details
                )
            
            logger.info(f"✅ {self.platform.capitalize()} 任务完成，共涉及 {total_count} 本书籍")
            return total_count
        except Exception as e:
            logger.error(f"❌ {self.platform.capitalize()} 任务异常: {e}")
            return total_count

    async def _warmup_cookies(self):
        """预热会话"""
        logger.info("🔧 正在通过 Crawl4AI 预热 GoodNovel 会话...")
        async with AsyncWebCrawler(config=self.browser_config) as crawler:
            await crawler.arun(
                url="https://www.goodnovel.com/",
                config=CrawlerRunConfig(cache_mode=CacheMode.BYPASS, wait_until="domcontentloaded")
            )

    async def _run_category_api_tasks(self):
        """API 抓取逻辑"""
        CATEGORIES = GOODNOVEL_CONFIG.get("categories", {})
        total_processed = 0
        for section in ["novels", "short_stories"]:
            if section in CATEGORIES:
                for genre_name, base_url in CATEGORIES[section].items():
                    genre_resource = base_url.split('/')[-1]
                    display_section = "Novels" if section == "novels" else "Short Stories"
                    total_processed += await self._scrape_via_api(genre_name, genre_resource, display_section)
        return total_processed

    async def _scrape_via_api(self, category_name: str, genre: str, section: str):
        sort_types = ["POPULAR"]  # 🛡️ 性能优化：只抓最热门排序，避免 3x 重复请求
        total_processed = 0
        
        async with httpx.AsyncClient(headers=self.headers, timeout=30.0) as client:
            for sort in sort_types:
                logger.info(f"🚀 [API] 正在抓取 {section}/{category_name} - {sort} 排行 (前 {MAX_PAGES} 页)...")
                total_books = 0
                for page_no in range(1, MAX_PAGES + 1):
                    payload = {
                        "pageNo": page_no, "pageSize": 20, "genreResourceUrl": genre,
                        "popular": sort, "language": "ENGLISH"
                    }
                    try:
                        resp = await client.post(API_URL, json=payload)
                        if resp.status_code != 200: break
                        
                        data = resp.json()
                        records = data.get("data", {}).get("content", {}).get("records", [])
                        if not records: break
                        
                        await self._process_api_records(records, category_name, section, sort)
                        total_books += len(records)
                        if len(records) < 20: break
                        await asyncio.sleep(0.5)
                    except Exception as e:
                        logger.error(f"❌ API 抓取异常: {e}")
                        break
                total_processed += total_books
            return total_processed

    async def _process_api_records(self, records, category, section, sort):
        batch = []
        for r in records:
            book_id = str(r.get("bookId", ""))
            book_name = r.get("bookName", "")
            safe_title = re.sub(r'[^a-zA-Z0-9]+', '-', book_name).strip('-')
            book_url = f"https://www.goodnovel.com/book/{safe_title}_{book_id}"
            
            rating_raw = float(r.get("ratings", 0) or 0)
            rating = round(min(max(rating_raw, 0), 10), 1)

            tags = r.get("labels", []) or []
            book_data = {
                "platform": self.platform, "external_id": book_id, "category": f"{section}-{category}",
                "title": book_name, "author": r.get("pseudonym", ""), "cover_url": r.get("cover", ""),
                "book_url": book_url, "reads": _parse_number(r.get("viewCountDisplay", 0)),
                "chapters": int(r.get("chapterCount", 0) or 0), "rating": rating,
                "description": r.get("introduction", ""), "original_tags": tags,
                "is_completed": r.get("bookStatus") == 1, "status": "Completed" if r.get("bookStatus") == 1 else "Ongoing"
            }
            batch.append(book_data)
            self.pending_details.append((book_id, book_url))
            
        if batch:
            Database.bulk_upsert_books(batch)

    async def _run_ranking_tasks(self, crawler):
        """抓取榜单 (由于种类有限，复用一个 crawler 实例)"""
        CATEGORIES = GOODNOVEL_CONFIG.get("categories", {})
        if "rankings" not in CATEGORIES: return 0
        
        total_processed = 0
        for ranking_name, base_url in CATEGORIES["rankings"].items():
            url = f"{base_url}?type=1" # Most Popular
            total_processed += await self._scrape_ranking_via_page(crawler, ranking_name, url)
        return total_processed

    async def _scrape_ranking_via_page(self, crawler, ranking_name: str, url: str):
        try:
            logger.info(f"🏆 [Ranking] 正在抓取榜单: {ranking_name}...")
            
            RANKING_JS = r"""
            return (() => {
                const results = [];
                const bookLinks = document.querySelectorAll('a[href*="/book/"]');
                const seenUrls = new Set();
                
                bookLinks.forEach((linkEl, index) => {
                    const href = linkEl.href;
                    if (seenUrls.has(href)) return;
                    seenUrls.add(href);
                    let container = linkEl.closest('[class*="item"], [class*="Item"], [class*="card"], [class*="Card"], .book, li, .list-item');
                    if (!container) container = linkEl.parentElement?.parentElement;
                    if (!container) return;

                    const titleEl = container.querySelector('h3, h4, h2, .title, [class*="title"]') || linkEl;
                    const title = titleEl.innerText?.trim() || '';
                    const authorEl = container.querySelector('.author, [class*="author"], [class*="pen-name"]');
                    const author = authorEl?.innerText?.trim() || 'Unknown';
                    const readsEl = Array.from(container.querySelectorAll('span')).find(el => 
                        el.textContent.match(/\d+([KMB])?\s*(views?|reads?)/i)
                    );
                    const matchId = href.match(/_(\d+)(?:\/|$)/);
                    if (matchId) {
                        results.push({
                            rank: results.length + 1, title: title, book_url: href, external_id: matchId[1],
                            author: author, cover_url: container.querySelector('img')?.src || '',
                            reads_str: readsEl?.innerText?.trim() || '0'
                        });
                    }
                });
                return results;
            })();
            """
            
            run_cfg = CrawlerRunConfig(
                cache_mode=CacheMode.BYPASS, magic=True, js_code=[RANKING_JS],
                wait_until="domcontentloaded", page_timeout=self.page_timeout
            )
            result = await crawler.arun(url=url, config=run_cfg)
            if not result or not result.success: return 0
                 
            # 🛡️ 防御：使用基类统一提取逻辑
            books_data = self._extract_js_result(result)
            if not isinstance(books_data, list): return 0

            records = []
            for b in books_data:
                records.append({
                    "platform": self.platform, "external_id": b.get("external_id"),
                    "category": f"Rankings-{ranking_name}", "title": b.get("title"),
                    "author": b.get("author"), "cover_url": b.get("cover_url"), "book_url": b.get("book_url"),
                    "reads": _parse_number(b.get("reads_str")), "rank_order": b.get("rank", 0)
                })
            
            if records:
                top_30 = records[:30]
                Database.delete_platform_books(self.platform, f"Rankings-{ranking_name}")
                id_map = Database.bulk_upsert_books(top_30)
                
                ranking_records = []
                for r in top_30:
                    clean_url = r['book_url'].split('?')[0]
                    book_id = id_map.get(clean_url)
                    if book_id:
                        ranking_records.append({
                            "book_id": book_id, "platform": self.platform,
                            "category": f"Rankings-{ranking_name}", "rank_order": r["rank_order"]
                        })
                if ranking_records: Database.bulk_upsert_rankings(ranking_records)
                
                # 前 10 名补全详情
                for r in top_30[:10]:
                    self.pending_details.append((r["external_id"], r["book_url"]))
                return len(top_30)
            return 0
        except Exception as e:
            logger.error(f"❌ 抓取榜单 {ranking_name} 失败: {e}")
            return 0

    async def _fetch_and_update_details(self, crawler, item):
        """实现基类需要的单个任务抓取逻辑"""
        book_id, book_url = item
        try:
            DETAILS_JS = r"""
            () => {
                const res = { review_count: 0, reads: 0, rating: 0, description: '', word_count: 0, chapters: 0, status: 'Ongoing' };
                try {
                    const getVal = (obj, path) => path.split('.').reduce((acc, part) => acc && acc[part], obj);
                    
                    let bookInfo = getVal(window, '__INITIAL_STATE__.HomeDataModule.bookInfo') || 
                                   getVal(window, '__INITIAL_STATE__.moduleHome.bookInfo');
                    
                    if (!bookInfo || !bookInfo.bookId) {
                        const nextDataEl = document.getElementById('__NEXT_DATA__');
                        if (nextDataEl) {
                            try {
                                const nextData = JSON.parse(nextDataEl.textContent);
                                bookInfo = getVal(nextData, 'props.pageProps.bookInfo') || 
                                           getVal(nextData, 'query.bookInfo');
                            } catch(e) {}
                        }
                    }

                    if (bookInfo) {
                        res.review_count = parseInt(bookInfo.commentTotalNum || 0);
                        res.rating = parseFloat(bookInfo.ratings || 0);
                        // 优先使用 viewCountDisplay 如果 reads 为空
                        res.reads = bookInfo.reads || bookInfo.viewCountDisplay || 0;
                        res.chapters = parseInt(bookInfo.chapterNum || 0);
                        res.word_count = parseInt(bookInfo.words || 0);
                        if (bookInfo.bookStatus === 1 || bookInfo.isComplete === 1) res.status = 'Completed';
                        res.description = bookInfo.introduction || '';
                    }
                    
                    // 兜底：如果描述依然为空，从 DOM 获取
                    if (!res.description) {
                        res.description = document.querySelector('.introduction, [class*="introduction"], .book-desc')?.innerText || '';
                    }
                    // 兜底：如果阅读量依然为0，从 DOM 获取
                    if (!res.reads || res.reads === 0) {
                        const readsEl = Array.from(document.querySelectorAll('span, div')).find(el => 
                            /\d+([KMB])?\s*(views?|reads?)/i.test(el.textContent)
                        );
                        if (readsEl) res.reads = readsEl.textContent.trim();
                    }
                } catch (e) {
                    res.debug_error = e.message;
                }
                return res;
            }
            """
            run_cfg = CrawlerRunConfig(
                cache_mode=CacheMode.BYPASS, magic=True, js_code=[DETAILS_JS],
                wait_until="domcontentloaded", page_timeout=self.page_timeout
            )
            result = await crawler.arun(url=book_url, config=run_cfg)
            if not result or not result.success: return None
                
            # 🛡️ 防御：使用基类统一提取逻辑
            d = self._extract_js_result(result)
            if not isinstance(d, dict): return None
            
            if d.get('review_count') or d.get('reads') or d.get('description'):
                # 处理可能从 DOM 拿到的字符串类型的 reads
                if isinstance(d.get('reads'), str):
                    d['reads'] = _parse_number(d['reads'])
                
                # 不再直接更新数据库，而是返回数据对象供批量处理
                d['external_id'] = book_id
                d['title'] = f"BookID:{book_id}"
                return d
            return None
        except Exception as e:
            logger.warning(f"  ⚠️ 详情提取异常 ({book_id}): {e}")
            return None

    def _batch_flush_details(self, batch_data: List[Dict]) -> int:
        """高性能批量更新详情"""
        if not batch_data: return 0
        try:
            count = Database.bulk_update_book_details(self.platform, batch_data)
            logger.info(f"  📊 [Batch] 批量同步详情完成: {count} 条数据更新")
            return count
        except Exception as e:
            logger.error(f"❌ GoodNovel Batch update failed: {e}")
            return 0

if __name__ == "__main__":
    crawler = GoodNovelCrawler()
    asyncio.run(crawler.run())
