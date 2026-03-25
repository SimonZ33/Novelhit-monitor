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
from playwright.async_api import async_playwright
import httpx

sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from crawler.utils.db import Database
from crawler.utils.tag_matcher import TagMatcher
from crawler.utils.stealth_utils import StealthUtils, CookieManager
from crawler.config import GOODNOVEL_CONFIG

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 详情页爬取并发限制 (将在 init 中初始化以绑定正确 loop)
DETAIL_PAGE_SEMAPHORE = None

# 配置
MAX_CONCURRENT = GOODNOVEL_CONFIG.get("concurrency", 3)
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


import concurrent.futures

class GoodNovelCrawler:
    def __init__(self):
        self.browser = None
        self.context = None
        self.cookies_str = ""
        self.detail_tasks = set()  # 追踪详情页抓取任务
        self.semaphore = None      # 延迟初始化
        self.executor = concurrent.futures.ThreadPoolExecutor(max_workers=5)
        self.headers = {
            "Content-Type": "application/json;charset=UTF-8",
            "currentlanguage": "en",
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
            "Origin": "https://www.goodnovel.com",
            "Referer": "https://www.goodnovel.com/"
        }

    async def _init_browser_and_cookies(self):
        """启动浏览器获取必要 Cookies"""
        logger.info("🔧 正在通过 Stealth 模式启动 Playwright...")
        pw = await async_playwright().start()
        
        headless = os.getenv("CRAWLER_HEADLESS", "true").lower() != "false"
        
        # setup_stealth_context returns (browser, context)
        self.browser, self.context = await StealthUtils.setup_stealth_context(pw, headless=headless)
        logger.info("✅ GoodNovel 隐身浏览器已启动")
        
        # 访问一次主页获取 Cookies
        page = await self.context.new_page()
        logger.info("正在获取 GoodNovel 会话 Cookies...")
        
        # 尝试最多 3 次获取页面（处理网络不稳定情况）
        for attempt in range(1, 4):
            try:
                # 使用 load 或 domcontentloaded 避免持久化连接导致的超时
                # （GoodNovel 有 WebSocket 等持久化连接）
                await page.goto("https://www.goodnovel.com/", wait_until="load", timeout=20000)
                await StealthUtils.human_like_delay(2000, 3000)
                logger.info("✅ 主页加载成功")
                break
            except Exception as e:
                if attempt < 3:
                    logger.warning(f"⚠️ 尝试 {attempt}/3 - 主页加载失败: {str(e)[:80]}，2秒后重试...")
                    await asyncio.sleep(2)
                else:
                    logger.warning(f"⚠️ 主页加载全部失败，但继续获取 Cookies（可能已有旧 Cookies 在浏览器）")
                    await asyncio.sleep(2)
        
        cookies = await self.context.cookies()
        self.cookies_str = "; ".join([f"{c['name']}={c['value']}" for c in cookies])
        self.headers["Cookie"] = self.cookies_str
        logger.info("✅ Cookies 获取成功")
        await page.close()

    async def init_browser(self):
        """外部调用初始化接口"""
        await self._init_browser_and_cookies()

    async def close(self):
        """外部调用关闭接口"""
        if self.browser:
            await self.browser.close()

    async def run(self):
        await self._init_browser_and_cookies()
        total_count = 0
        try:
            # 1. API 抓取 (Novels & Short Stories)
            total_count += await self._run_category_api_tasks()
            
            # 2. Playwright 抓取 (Rankings，为了 1:1 排名)
            total_count += await self._run_ranking_tasks()
            
            # 3. 等待所有后台详情页爬取任务完成
            if self.detail_tasks:
                logger.info(f"等待 {len(self.detail_tasks)} 个后台详情页爬取任务完成...")
                await asyncio.gather(*self.detail_tasks, return_exceptions=True)
            
            logger.info(f"✅ GoodNovel 爬虫任务全部完成，共处理 {total_count} 本书籍")
            return total_count
        finally:
            if self.browser:
                await self.browser.close()

    async def run_rankings(self):
        """仅运行排行榜同步"""
        await self._init_browser_and_cookies()
        try:
            logger.info("🏆 启动 GoodNovel 排行榜专项同步...")
            await self._run_ranking_tasks()
            
            if self.detail_tasks:
                logger.info(f"等待 {len(self.detail_tasks)} 个后台详情页爬取任务完成...")
                await asyncio.gather(*self.detail_tasks, return_exceptions=True)
            
            logger.info("✅ GoodNovel 排行榜同步完成")
        finally:
            if self.browser:
                await self.browser.close()

    async def _run_category_api_tasks(self):
        """使用 API 抓取两个板块的分类 (Novels & Short Stories)"""
        CATEGORIES = GOODNOVEL_CONFIG.get("categories", {})
        total_processed = 0
        # 抓取 Novels 和 Short Stories (API版)
        for section_name in ["novels", "short_stories"]:
            if section_name not in CATEGORIES:
                continue
                
            genre_links = CATEGORIES[section_name]
            for genre_name, base_url in genre_links.items():
                # 提取 API 资源路径 (例如 Romance-novels)
                genre_resource = base_url.split('/')[-1]
                
                # 构造展示名称 (匹配前端 constants.js)
                section_map = {
                    "novels": "Novels",
                    "short_stories": "Short Stories"
                }
                display_section = section_map.get(section_name, section_name.title())
                
                total_processed += await self._scrape_via_api(genre_name, genre_resource, display_section)
        return total_processed

    async def _scrape_via_api(self, category_name: str, genre: str, section: str):
        """通过 API 循环抓取前 N 页并入库"""
        # 针对每个分类，我们抓取多种排序 (同官方展示)
        sort_types = ["POPULAR", "RECOMMENDATION", "UPDATED"]
        total_processed = 0
        
        async with httpx.AsyncClient(headers=self.headers, timeout=30.0) as client:
            for sort in sort_types:
                logger.info(f"🚀 [API] 正在抓取 {section}/{category_name} - {sort} 排行 (前 {MAX_PAGES} 页)...")
                total_books = 0
                
                for page_no in range(1, MAX_PAGES + 1):
                    payload = {
                        "pageNo": page_no,
                        "pageSize": 20,
                        "genreResourceUrl": genre,
                        "popular": sort,
                        "language": "ENGLISH"
                    }
                    try:
                        resp = await client.post(API_URL, json=payload)
                        if resp.status_code != 200:
                            logger.error(f"❌ API 请求失败 ({resp.status_code}): {genre}")
                            break
                        
                        data = resp.json()
                        records = data.get("data", {}).get("content", {}).get("records", [])
                        
                        # 如果某个排序第一页就无数据，跳过该排序
                        if page_no == 1 and not records:
                            logger.info(f"  - {sort} 排行: 此排序无数据，跳过")
                            break
                        
                        if not records:
                            logger.info(f"  - {sort} 排行第 {page_no} 页: 无数据，停止抓取")
                            break
                        
                        await self._process_api_records(records, category_name, section, sort)
                        total_books += len(records)
                        logger.info(f"  - {sort} 排行第 {page_no} 页: 处理了 {len(records)} 本书")
                        
                        if len(records) < 20: 
                            logger.info(f"  - {sort} 排行: 末页达到，停止抓取")
                            break
                        
                        await asyncio.sleep(1) # 简单频率限制
                        
                    except Exception as e:
                        logger.error(f"❌ API 抓取异常: {e}")
                        break
                
                if total_books > 0:
                    logger.info(f"  ✅ {sort} 排行: 共处理 {total_books} 本书籍")
                    total_processed += total_books
            return total_processed

    async def _process_api_records(self, records, category, section, sort):
        """将 API 返回的记录转换为数据库格式并入库"""
        batch = []
        book_urls = []  # 用于后续详情页爬取
        
        for r in records:
            # 基础字段
            book_id = str(r.get("bookId", ""))
            book_name = r.get("bookName", "")
            # 生成详情页链接 (GoodNovel 格式: /book/Title_BookID)
            safe_title = re.sub(r'[^a-zA-Z0-9]+', '-', book_name).strip('-')
            book_url = f"https://www.goodnovel.com/book/{safe_title}_{book_id}"
            
            # 评分处理 (保持 10 分制原始分)
            rating_raw = float(r.get("ratings", 0) or 0)
            rating = round(min(max(rating_raw, 0), 10), 1)

            # 标签
            tags = r.get("labels", []) or []
            
            book_data = {
                "platform":        "goodnovel",
                "external_id":     book_id,
                "category":        f"{section}-{category}",
                "title":           book_name,
                "author":          r.get("pseudonym", ""),
                "cover_url":       r.get("cover", ""),
                "book_url":        book_url,
                "reads":           _parse_number(r.get("viewCountDisplay", 0)),
                "chapters":        int(r.get("chapterCount", 0) or 0),
                "rating":          rating,
                "review_count":    0, # 搜索接口通常不返回评论数，详情页才有
                "description":     r.get("introduction", ""),
                "original_tags":   tags,
                "standard_tags":   TagMatcher.match([book_name, r.get("introduction", "")] + tags),
                "is_completed":    r.get("bookStatus") == 1,
                "status":          "Completed" if r.get("bookStatus") == 1 else "Ongoing",
                "rank_order":      0, # 分类页不计排名
                "publication_date": r.get("ctime", "").split(' ')[0] if r.get("ctime") else None
            }
            batch.append(book_data)
            book_urls.append(book_url)
            
        if batch:
            # 先入库基础数据
            Database.bulk_upsert_books(batch)
            # 异步爬取详情页补充评论和标签 (分类页已由 API 提供，此处设为 0 以跳过)
            for book_url in book_urls:
                # 从 URL 提取 book_id 用于传参
                bid_match = re.search(r'_(\d+)/?$', book_url)
                if bid_match:
                    bid = bid_match.group(1)
                    task = asyncio.create_task(self._fetch_and_update_details(bid, book_url))
                    self.detail_tasks.add(task)
                    task.add_done_callback(self.detail_tasks.discard)


    async def _run_ranking_tasks(self):
        """抓取榜单 (为了 1:1 排名数据，支持多种维度)"""
        CATEGORIES = GOODNOVEL_CONFIG.get("categories", {})
        if "rankings" not in CATEGORIES:
            return 0
        
        total_processed = 0
        ranking_types = CATEGORIES.get("ranking_types", {"Most Popular": 1})
        
        for ranking_name, base_url in CATEGORIES["rankings"].items():
            # 仅抓取默认的 Most Popular (type=1) 来代表该二级分类，并保持 10 条数据
            url = f"{base_url}?type=1"
            total_processed += await self._scrape_ranking_via_page(ranking_name, url)
        return total_processed

    async def _scrape_ranking_via_page(self, ranking_name: str, url: str):
        """使用 Playwright 抓取榜单页并提取排名"""
        page = await self.context.new_page()
        try:
            logger.info(f"🏆 [Ranking] 正在抓取榜单: {ranking_name}...")
            
            # 增加重试逻辑处理网络波动
            for attempt in range(1, 4):
                try:
                    # 使用 domcontentloaded 增加超时至 30 秒
                    await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                    await StealthUtils.human_like_delay(2000, 3000)
                    break
                except Exception as e:
                    if attempt < 3:
                        logger.warning(f"  ⚠️ 榜单加载重试 {attempt}/3: {str(e)[:50]}")
                        await asyncio.sleep(3)
                    else:
                        raise
            
            # 滚动加载更多 (由 3 次增加到 15 次以确保抓取 100 本)
            for _ in range(15):
                await page.evaluate("window.scrollBy(0, document.body.scrollHeight)")
                await asyncio.sleep(1.5)

            books_data = await page.evaluate("""() => {
                const results = [];
                let items = [];
                const bookLinks = document.querySelectorAll('a[href*="/book/"]');
                const seenUrls = new Set();
                
                bookLinks.forEach((linkEl, index) => {
                    const href = linkEl.href;
                    if (seenUrls.has(href)) return;
                    seenUrls.add(href);
                    let container = linkEl.closest('[class*="item"], [class*="Item"], [class*="card"], [class*="Card"], .book, li, .list-item');
                    if (!container) {
                        container = linkEl.parentElement?.parentElement;
                    }
                    if (container) {
                        items.push({ container: container, linkEl: linkEl });
                    }
                });
                
                items.forEach((item, index) => {
                    const { container, linkEl } = item;
                    let titleEl = container.querySelector('h3, h4, h2, .title, [class*="title"]');
                    if (!titleEl && linkEl.textContent) {
                        titleEl = { innerText: linkEl.textContent.trim() };
                    }
                    const title = titleEl?.innerText?.trim() || '';
                    if (!title) return;
                    
                    const authorEl = container.querySelector('.author, [class*="author"], [class*="pen-name"]');
                    let author = authorEl?.innerText?.trim() || '';
                    if(author.includes('·')) {
                        const parts = author.split('·');
                        author = parts[parts.length - 1].trim();
                    }
                    
                    const readsEl = Array.from(container.querySelectorAll('span')).find(el => 
                        el.textContent.match(/\\d+([KMB])?\\s*(views?|reads?)/i)
                    );
                    const reads_str = readsEl?.innerText?.trim() || '0';
                    
                    const scoreText = container.innerText.match(/(\\d+\\.\\d+)/);
                    const rating_str = scoreText ? scoreText[1] : '0';
                    
                    const coverEl = container.querySelector('img');
                    const cover_url = coverEl?.getAttribute('data-src') || coverEl?.getAttribute('data-original') || coverEl?.src || '';
                    
                    const match = linkEl.href.match(/_(\d+)(?:\/|$)/);
                    const external_id = match ? match[1] : '';
                    
                    if (external_id && linkEl.href) {
                        results.push({
                            rank: index + 1,
                            title: title,
                            book_url: linkEl.href,
                            external_id: external_id,
                            author: author,
                            cover_url: cover_url,
                            reads_str: reads_str,
                            rating_str: rating_str
                        });
                    }
                });
                return results;
            }""")
            
            if not books_data: 
                logger.warning(f"⚠️ 榜单 {ranking_name} 未发现数据，可能页面结构已变更")
                return

            logger.info(f"  - 榜单 {ranking_name}: 找到 {len(books_data)} 本书")
            
            records = []
            for b in books_data:
                rating_raw = float(re.sub(r'[^0-9.]', '', b["rating_str"]) or 0)
                rating = round(min(max(rating_raw, 0), 10), 1)

                records.append({
                    "platform":        "goodnovel",
                    "external_id":     b["external_id"],
                    "category":        f"Rankings-{ranking_name}",
                    "title":           b["title"],
                    "author":          b["author"],
                    "cover_url":       b["cover_url"],
                    "book_url":        b["book_url"],
                    "reads":           _parse_number(b["reads_str"]),
                    "chapters":        0,
                    "rating":          rating,
                    "review_count":    0,
                    "description":     "",
                    "original_tags":   [],
                    "standard_tags":   TagMatcher.match([b["title"]]),
                    "rank_order":      b["rank"],
                    "status":          "ranking"
                })
            
            if records:
                # 只取前 30 条数据
                top_30_records = records[:30]
                
                loop = asyncio.get_running_loop()
                await loop.run_in_executor(None, Database.delete_platform_books, "goodnovel", f"Rankings-{ranking_name}")
                
                id_map = await loop.run_in_executor(None, Database.bulk_upsert_books, top_30_records)
                logger.info(f"  - 成功保存 {len(top_30_records)} 本书籍基础信息")
                
                ranking_records = []
                for r in top_30_records:
                    clean_url = r['book_url'].split('?')[0]
                    book_id = id_map.get(clean_url)
                    if book_id:
                        ranking_records.append({
                            "book_id": book_id,
                            "platform": "goodnovel",
                            "category": f"Rankings-{ranking_name}",
                            "rank_order": r["rank_order"]
                        })
                
                if ranking_records:
                    Database.bulk_upsert_rankings(ranking_records)
                    logger.info(f"  - 成功同步 {len(ranking_records)} 条排名数据到新表")
                
                for r in top_10_records:
                    task = asyncio.create_task(self._fetch_and_update_details(r["external_id"], r["book_url"]))
                    self.detail_tasks.add(task)
                    task.add_done_callback(self.detail_tasks.discard)
                
                return len(top_30_records)
            return 0

        except Exception as e:
            logger.error(f"❌ 抓取榜单 {ranking_name} 失败: {e}")
            return 0
        finally:
            await page.close()

    async def _fetch_and_update_details(self, book_id: str, book_url: str):
        """爬取书籍详情页并更新数据库，增加 24 小时冷却逻辑"""
        # 1. 检查增量限制：如果 24 小时内已同步过详情，则跳过
        try:
            res = Database.fetch_one(
                "SELECT last_details_synced_at, description FROM books WHERE platform = %s AND external_id = %s",
                ("goodnovel", book_id)
            )
            if res:
                last_sync, desc = res
                from datetime import datetime, timedelta
                if last_sync and (datetime.now() - last_sync) < timedelta(hours=24) and desc and len(desc) > 50:
                    # logger.info(f"  ⏭️ 跳过近期已同步书籍: {book_id}")
                    return
        except Exception as e:
            logger.warning(f"  ⚠️ 增量检查失败: {e}")

        if self.semaphore is None:
            self.semaphore = asyncio.Semaphore(3)

        async with self.semaphore: # Use self.semaphore instead of DETAIL_PAGE_SEMAPHORE
            page = None
            try:
                await StealthUtils.human_like_delay(1000, 2000)
                page = await self.context.new_page()
                await page.goto(book_url, wait_until="domcontentloaded", timeout=25000)
                await asyncio.sleep(1)
                
                details = await self._extract_details_from_page(page)
                review_count = details.get('review_count', 0)
                reads = details.get('reads', 0)
                tags = details.get('tags', [])
                rating = details.get('rating', 0.0)
                description = details.get('description', '')
                word_count = details.get('word_count', 0)
                chapters = details.get("chapters", 0)
                updated_at_str = details.get("updated_at", "")
                status = details.get("status", "Ongoing")
                author = details.get("author", "")
            
                if review_count > 0 or reads > 0 or tags or rating > 0 or description or word_count > 0 or chapters > 0 or updated_at_str or status != "Ongoing" or author:
                    loop = asyncio.get_running_loop()
                    await loop.run_in_executor(
                        self.executor,
                        self._update_book_details_sync,
                        book_id, review_count, reads, tags, rating, description, word_count, chapters, updated_at_str, status, author
                    )
                    
                    # 更新最后同步时间
                    Database.execute(
                        "UPDATE books SET last_details_synced_at = NOW() WHERE platform = 'goodnovel' AND external_id = %s",
                        (book_id,)
                    )
                    
                    logger.info(f"  💾 详情页更新成功: reviews={review_count}, reads={reads}, tags={len(tags)}, rating={rating:.1f}, desc_len={len(description)}, chapters={chapters}")
                
            except asyncio.TimeoutError:
                logger.warning(f"  ⏱️ 详情页加载超时（25秒）: {book_url[-60:]}")
            except Exception as e:
                logger.warning(f"  ⚠️ 详情页爬取失败: {book_url[-60:]} - {str(e)[:50]}")
            finally:
                if page:
                    try:
                        await page.close()
                    except Exception:
                        pass

    def _update_book_details_sync(self, book_id: str, review_count: int, reads: int, tags: list, rating: float = 0.0, description: str = "", word_count: int = 0, chapters: int = 0, updated_at_str: str = "", status: str = "Ongoing", author: str = ""):
        """同步方式更新数据库（在线程池中执行），增加重试逻辑"""
        for attempt in range(1, 4):
            try:
                with Database.get_pool().connection() as conn:
                    with conn.cursor() as cur:
                        if review_count > 0:
                            cur.execute(
                                "UPDATE books SET review_count = %s WHERE platform = %s AND external_id = %s",
                                (review_count, "goodnovel", book_id)
                            )
                        if reads > 0:
                            cur.execute(
                                "UPDATE books SET reads = %s WHERE platform = %s AND external_id = %s",
                                (reads, "goodnovel", book_id)
                            )
                        if rating > 0:
                            cur.execute(
                                "UPDATE books SET rating = %s WHERE platform = %s AND external_id = %s",
                                (rating, "goodnovel", book_id)
                            )
                        if description:
                            cur.execute(
                                "SELECT description FROM books WHERE platform = %s AND external_id = %s",
                                ("goodnovel", book_id)
                            )
                            res = cur.fetchone()
                            if not res or not res[0] or len(description) > len(res[0]):
                                cur.execute(
                                    "UPDATE books SET description = %s WHERE platform = %s AND external_id = %s",
                                    (description, "goodnovel", book_id)
                                )
                        if tags or description:
                            cur.execute(
                                "SELECT original_tags, title, description FROM books WHERE platform = %s AND external_id = %s",
                                ("goodnovel", book_id)
                            )
                            result = cur.fetchone()
                            if result:
                                existing_tags = result[0] or []
                                title = result[1] or ""
                                current_desc = description if description else (result[2] or "")
                                merged_tags = list(dict.fromkeys(existing_tags + (tags if tags else [])))
                                
                                # 重新计算 standard_tags
                                all_text = [title, current_desc] + merged_tags
                                matched_tags = TagMatcher.match(all_text)
                                
                                cur.execute(
                                    "UPDATE books SET original_tags = %s, standard_tags = %s WHERE platform = %s AND external_id = %s",
                                    (merged_tags, matched_tags, "goodnovel", book_id)
                                )
                        if word_count > 0:
                            cur.execute(
                                "UPDATE books SET word_count = %s WHERE platform = %s AND external_id = %s",
                                (word_count, "goodnovel", book_id)
                            )
                        if chapters > 0:
                            cur.execute(
                                "UPDATE books SET chapters = %s WHERE platform = %s AND external_id = %s",
                                (chapters, "goodnovel", book_id)
                            )
                        if updated_at_str:
                            # 尝试更新至 publication_date 字段，用于前端 Last Updated
                            cur.execute(
                                "UPDATE books SET publication_date = %s WHERE platform = %s AND external_id = %s",
                                (updated_at_str[:100], "goodnovel", book_id)
                            )
                        if status:
                            is_comp = True if status.lower() == 'completed' else False
                            cur.execute(
                                "UPDATE books SET status = %s, is_completed = %s WHERE platform = %s AND external_id = %s",
                                (status, is_comp, "goodnovel", book_id)
                            )
                        if author:
                            cur.execute(
                                "UPDATE books SET author = %s WHERE platform = %s AND external_id = %s AND (author IS NULL OR author = '' OR author = 'Unknown' OR author ILIKE '%%GoodNovel%%')",
                                (author[:255], "goodnovel", book_id)
                            )
                return
            except Exception as e:
                if attempt < 3:
                    logger.warning(f"  ⚠️ 数据库更新重试 {attempt}/3: {str(e)[:50]}")
                    import time
                    time.sleep(1)
                else:
                    logger.error(f"❌ 数据库最终更新失败: {str(e)[:50]}")

    async def _extract_details_from_page(self, page):
        """从详情页提取评论数和标签，优先使用 JSON-LD 和 __NEXT_DATA__"""
        try:
            details = await page.evaluate("""() => {
                const result = {
                    review_count: 0,
                    reads: 0,
                    rating: 0,
                    description: '',
                    tags: [],
                    word_count: 0,
                    chapters: 0,
                    updated_at: '',
                    status: 'Ongoing',
                    author: ''
                };
                
                try {
                    const nextDataEl = document.getElementById('__NEXT_DATA__');
                    let bookInfo = {};
                    
                    if (typeof window.__INITIAL_STATE__ !== 'undefined') {
                        const state = window.__INITIAL_STATE__;
                        bookInfo = state?.HomeDataModule?.bookInfo || state?.bookInfo || {};
                    } else if (nextDataEl) {
                        const nextData = JSON.parse(nextDataEl.textContent || '{}');
                        bookInfo = nextData.props?.pageProps?.bookInfo || 
                                   nextData.props?.pageProps?.novelInfo || 
                                   nextData.props?.pageProps?.data?.bookInfo || {};
                    }
                    
                    if (bookInfo.bookId || bookInfo.book_id) {
                        if (bookInfo.authorName) result.author = bookInfo.authorName;
                        else if (bookInfo.pseudonym) result.author = bookInfo.pseudonym;
                        else if (bookInfo.authorInfo && bookInfo.authorInfo.authorName) result.author = bookInfo.authorInfo.authorName;
                        // 1. 评论数
                        if (bookInfo.commentTotalNum) result.review_count = parseInt(bookInfo.commentTotalNum);
                        else if (bookInfo.commentCount) result.review_count = parseInt(bookInfo.commentCount);
                        
                        // 2. 评分
                        if (bookInfo.ratings) result.rating = parseFloat(bookInfo.ratings);
                        
                        // 3. 阅读量
                        if (bookInfo.reads) result.reads = parseInt(bookInfo.reads || 0);
                        if (!result.reads && bookInfo.viewCountDisplay) {
                            // 处理 "1.3M" 或 "35.9K" 格式
                            const s = bookInfo.viewCountDisplay.toUpperCase();
                            let val = parseFloat(s.replace(/[KMB,]/g, ''));
                            if (s.includes('K')) val *= 1000;
                            if (s.includes('M')) val *= 1000000;
                            result.reads = Math.round(val);
                        }
                        
                        // 4. 章节数
                        if (bookInfo.chapterNum) result.chapters = parseInt(bookInfo.chapterNum);
                        if (bookInfo.words) result.word_count = parseInt(bookInfo.words);
                        
                        // 5. 更新时间
                        if (bookInfo.updateTime) result.updated_at = bookInfo.updateTime;
                        
                        
                        // 6. 状态的提取（优先处理实际的新版全量参数）
                        if (bookInfo.writeStatus === 'COMPLETE' || bookInfo.writeStatusDisplay === 'Completed') {
                            result.status = 'Completed';
                        } else if (bookInfo.isComplete !== undefined && (bookInfo.isComplete === 1 || bookInfo.isComplete === true)) {
                            result.status = 'Completed';
                        } else if (bookInfo.status !== undefined && (bookInfo.status === 'Completed' || bookInfo.status === 2 || bookInfo.status === '2')) {
                            result.status = 'Completed';
                        }
                        
                        // 简介可能存在于多个字段
                        const intro = bookInfo.description || bookInfo.introduction || bookInfo.intro || bookInfo.desc || bookInfo.summary;
                        if (intro && intro.length > result.description.length) {
                            result.description = intro;
                        }
                        
                        if (bookInfo.labels && Array.isArray(bookInfo.labels)) {
                            result.tags = bookInfo.labels.map(l => l.name || l);
                        } else if (bookInfo.newTagsNames && Array.isArray(bookInfo.newTagsNames)) {
                            result.tags = bookInfo.newTagsNames;
                        }
                    }
                } catch (e) {
                    console.error('JS Error in extraction (INITIAL_STATE check):', e);
                }

                try {
                    const jsonLds = Array.from(document.querySelectorAll('script[type="application/ld+json"]'));
                    for (const ld of jsonLds) {
                        try {
                            const data = JSON.parse(ld.textContent);
                            let agg = null;
                            if (data['@type'] === 'AggregateRating') agg = data;
                            else if (data['@type'] === 'Book' && data.aggregateRating) agg = data.aggregateRating;
                            else if (Array.isArray(data)) {
                                const bookItem = data.find(i => i['@type'] === 'Book' && i.aggregateRating);
                                if (bookItem) agg = bookItem.aggregateRating;
                            }
                            if (agg) {
                                const count = parseInt(agg.reviewCount || agg.ratingCount || 0);
                                if (count > result.review_count) result.review_count = count;
                                if (agg.ratingValue) {
                                    let val = parseFloat(agg.ratingValue);
                                    if (val > result.rating) result.rating = val;
                                }
                                if (agg.description && agg.description.length > result.description.length) {
                                    result.description = agg.description;
                                }
                            }
                        } catch(e) {}
                    }
                } catch (e) {}

                // 兜底提取：阅读量和评论量 (从文本匹配)
                const text = document.body.innerText;
                
                if (result.reads === 0) {
                    const viewsMatch = text.match(/([\\d.,]+)([KMB]?)\\s*(views?|reads?)/i);
                    if (viewsMatch) {
                        let val = parseFloat(viewsMatch[1].replace(/,/g, ''));
                        const unit = viewsMatch[2].toUpperCase();
                        if (unit === 'K') val *= 1000;
                        if (unit === 'M') val *= 1000000;
                        result.reads = Math.round(val);
                    }
                }
                
                if (result.review_count === 0) {
                    const revMatch = text.match(/([\\d.,]+)\\s*(?:\\n*\\s*)reviews?/i);
                    if (revMatch) {
                        result.review_count = parseInt(revMatch[1].replace(/,/g, ''));
                    }
                }
                
                if (result.rating === 0) {
                    const ratingMatch = text.match(/([\\d.]+)\\s*(?:\\n*\\s*)ratings?/i);
                    if (ratingMatch) {
                        result.rating = parseFloat(ratingMatch[1]);
                    }
                }
                
                if (result.word_count === 0) {
                    const wordsMatch = text.match(/([\\d.,]+)\\s*(?:\\n*\\s*)words?/i);
                    if (wordsMatch) {
                        result.word_count = parseInt(wordsMatch[1].replace(/,/g, ''));
                    }
                }
                
                if (result.chapters === 0) {
                    const chaptersMatch = text.match(/([\\d.,]+)\\s*(?:\\n*\\s*)Chapters?/i);
                    if (chaptersMatch) {
                        result.chapters = parseInt(chaptersMatch[1].replace(/,/g, ''));
                    }
                }
                
                if (!result.updated_at) {
                    const updatedMatch = text.match(/Last Updated\\s*(?::|-)?\\s*(\\d{4}-\\d{2}-\\d{2})/i);
                    if (updatedMatch) {
                        result.updated_at = updatedMatch[1];
                    }
                }

                if (!result.description || result.description.length < 20) {
                    const synTitles = Array.from(document.querySelectorAll('h2, h3, h4, span, div, strong'))
                        .filter(el => el.textContent.trim().toLowerCase() === 'synopsis' || el.textContent.trim().toLowerCase() === 'description');
                    
                    if (synTitles.length > 0) {
                        const synTitle = synTitles[synTitles.length - 1];
                        
                        // Look for the next element sibling that contains text
                        let curr = synTitle.nextElementSibling;
                        let found = false;
                        while(curr) {
                            const t = curr.textContent.trim();
                            if (t.length > 20) {
                                result.description = t;
                                found = true;
                                break;
                            }
                            curr = curr.nextElementSibling;
                        }
                        
                        // If not found, try parent's next sibling
                        if (!found && synTitle.parentElement) {
                            let currParentNext = synTitle.parentElement.nextElementSibling;
                            while(currParentNext) {
                                const t = currParentNext.textContent.trim();
                                if (t.length > 20) {
                                    result.description = t;
                                    break;
                                }
                                currParentNext = currParentNext.nextElementSibling;
                            }
                        }
                    }
                }
                
                if (result.tags.length === 0) {
                    const tagEls = document.querySelectorAll('a[href*="/tag/"], .tag, [class*="tag"]');
                    if (tagEls.length > 0) {
                         const tgs = Array.from(tagEls).map(el => el.textContent.trim()).filter(t => t.length > 1);
                         result.tags = Array.from(new Set(tgs));
                    }
                }
                return result;
            }""")
            return details
        except Exception as e:
            logger.warning(f"  ❌ 页面 JS 执行失败: {str(e)[:60]}")
            return {"review_count": 0, "rating": 0, "tags": [], "description": ""}


async def run():
    crawler = GoodNovelCrawler()
    await crawler.run()


if __name__ == "__main__":
    asyncio.run(run())
