"""
Moboreader.com 爬虫 - 支持 Genres 和 Rankings (1:1 还原)
支持提取：评分、点赞数 (Votes)、评论数、阅读量、标签、简介等。
支持 Rankings 的 Daily/Weekly/Monthly 三种维度抓取。
"""

import asyncio
import logging
import re
from datetime import datetime
from urllib.parse import urljoin
from playwright.async_api import async_playwright, Page, Browser
from crawler.utils.db import Database
from crawler.config import MOBOREADER_CONFIG, BROWSER_CONFIG

logger = logging.getLogger(__name__)

class MoboreaderCrawler:
    """Moboreader 爬虫 - 增强版"""
    
    BASE_URL = "https://www.moboreader.com"
    
    def __init__(self):
        self.browser: Browser = None
        self.context = None
        self.semaphore = asyncio.Semaphore(MOBOREADER_CONFIG.get("concurrency", 3))
        
    async def _init_browser(self):
        """初始化浏览器"""
        if not self.browser:
            p = await async_playwright().start()
            self.browser = await p.chromium.launch(
                headless=BROWSER_CONFIG["headless"]
            )
            self.context = await self.browser.new_context(
                user_agent=BROWSER_CONFIG["user_agent"],
                viewport=BROWSER_CONFIG["viewport"]
            )
            logger.info("🚀 Moboreader 浏览器已启动")

    async def run(self):
        """全量爬取任务"""
        try:
            await self._init_browser()
            
            # 1. 抓取 Genres
            genres = MOBOREADER_CONFIG["categories"].get("genres", {})
            for name, url in genres.items():
                logger.info(f"📁 开始抓取 Genre: {name}")
                await self._crawl_category(name, url, is_ranking=False)
                
            # 2. 抓取 Rankings
            rankings = MOBOREADER_CONFIG["categories"].get("rankings", {})
            for name, url in rankings.items():
                logger.info(f"🏆 开始抓取 Ranking: {name}")
                await self._crawl_category(name, url, is_ranking=True)
                
            logger.info("✅ Moboreader 全量任务完成")
            
        except Exception as e:
            logger.error(f"❌ Moboreader 爬取异常: {e}", exc_info=True)
        finally:
            if self.browser:
                await self.browser.close()

    async def _crawl_category(self, category_name: str, url: str, is_ranking: bool = False):
        """分类/榜单抓取逻辑"""
        page = await self.context.new_page()
        try:
            await page.goto(url, wait_until="networkidle", timeout=60000)
            
            if is_ranking:
                # 针对 Ranking，需要点击 Daily/Weekly/Monthly
                time_filters = ["Daily", "Weekly", "Monthly"]
                for t_filter in time_filters:
                    logger.info(f"  ⏱️ 切换排名维度: {t_filter}")
                    # 查找对应按钮并点击
                    btn = page.get_by_text(t_filter, exact=True)
                    if await btn.is_visible():
                        await btn.click()
                        await asyncio.sleep(2) # 等待渲染
                        
                    # 抓序当前维度的书籍
                    max_target = MOBOREADER_CONFIG.get("ranking_top", 50)
                    book_urls = await self._discover_books(page, max_target)
                    await self._process_books(book_urls, f"{category_name}-{t_filter}")
            else:
                # 针对 Genre，直接下拉滚动抓取 100 本
                max_target = MOBOREADER_CONFIG.get("max_books", 100)
                book_urls = await self._discover_books(page, max_target)
                await self._process_books(book_urls, category_name)
                
        except Exception as e:
            logger.error(f"  ❌ 抓取分类 {category_name} 失败: {e}")
        finally:
            await page.close()

    async def _discover_books(self, page: Page, max_count: int) -> list:
        """滚动并提取书籍链接"""
        urls = set()
        scroll_count = 0
        last_count = 0
        
        while len(urls) < max_count and scroll_count < 15:
            # 提取链接
            # 更新选择器: a[href^='/bookDetail/'] 是最稳的
            elements = await page.locator("a[href^='/bookDetail/']").all()
            for el in elements:
                href = await el.get_attribute("href")
                if href:
                    full_url = urljoin(self.BASE_URL, href)
                    urls.add(full_url)
            
            if len(urls) >= max_count:
                break
                
            if len(urls) == last_count and scroll_count > 3:
                break
                
            last_count = len(urls)
            await page.evaluate("window.scrollBy(0, 1000)")
            await asyncio.sleep(1.5)
            scroll_count += 1
            
        return list(urls)[:max_count]

    async def _process_books(self, urls: list, category: str):
        """批量处理书籍详情"""
        tasks = [self._fetch_book_detail(url, category) for url in urls]
        results = await asyncio.gather(*tasks)
        
        valid_books = [r for r in results if r]
        if valid_books:
            count = Database.bulk_upsert_books(valid_books)
            logger.info(f"  💾 成功入库 {count} 本书籍 ({category})")

    async def _fetch_book_detail(self, url: str, category: str):
        """单本书详情抓取"""
        async with self.semaphore:
            page = await self.context.new_page()
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=45000)
                await asyncio.sleep(1) # 等待水合
                
                # 详情解析逻辑
                title = await self._get_text(page, "h1")
                author = await self._get_text(page, ".author-name, a[href*='/author/'] p")
                
                # 评分与评论 (Format: 4.8 (840) )
                rating_area = await self._get_text(page, ".starBox")
                # 正则解析
                rating = 0.0
                review_count = 0
                if rating_area:
                    r_match = re.search(r'(\d+\.?\d*)', rating_area)
                    if r_match: rating = float(r_match.group(1))
                    
                    c_match = re.search(r'\((\d+)\)', rating_area)
                    if c_match: review_count = int(c_match.group(1))
                
                # 阅读量与章节 (Format: 686.3K View  242 Chapters)
                meta_area = await self._get_text(page, ".book-data")
                reads = 0
                chapters = 0
                if meta_area:
                    # 阅读量
                    reads_match = re.search(r'([\d.]+)([KMB])?\s*View', meta_area, re.I)
                    if reads_match:
                        val = float(reads_match.group(1))
                        unit = reads_match.group(2)
                        if unit == 'K': val *= 1000
                        elif unit == 'M': val *= 1000000
                        reads = int(val)
                    
                    # 章节数
                    ch_match = re.search(r'(\d+)\s*Chapters', meta_area, re.I)
                    if ch_match: chapters = int(ch_match.group(1))

                # 简介
                description = await self._get_text(page, ".book-desc")
                
                # 封面
                cover_url = await page.get_attribute(".img-box img", "src")
                if cover_url and not cover_url.startswith("http"):
                    cover_url = urljoin(self.BASE_URL, cover_url)
                
                # 标签
                tag_els = await page.locator(".classifyHover").all_text_contents()
                tags = [t.strip() for t in tag_els if t.strip()]
                
                # 成品书籍对象
                book_data = {
                    "platform": "moboreader",
                    "external_id": self._extract_id(url),
                    "title": title or "Unknown",
                    "author": author or "Unknown",
                    "book_url": url,
                    "cover_url": cover_url,
                    "category": category,
                    "rating": rating,
                    "review_count": review_count,
                    "reads": reads,
                    "chapters": chapters,
                    "description": description,
                    "original_tags": tags,
                    "is_completed": "Completed" in (await page.content()),
                    "status": "Completed" if "Completed" in (await page.content()) else "Ongoing"
                }
                
                return book_data
                
            except Exception as e:
                logger.warning(f"  ⚠️ 解析书籍失败 ({url}): {e}")
                return None
            finally:
                await page.close()

    async def _get_text(self, page: Page, selector: str) -> str:
        try:
            el = page.locator(selector).first
            if await el.is_visible():
                return await el.inner_text()
        except:
            pass
        return ""

    def _extract_id(self, url: str) -> str:
        match = re.search(r'bookDetail/(\d+)', url)
        return match.group(1) if match else ""

async def run_moboreader():
    """入口函数"""
    crawler = MoboreaderCrawler()
    await crawler.run()

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_moboreader())
