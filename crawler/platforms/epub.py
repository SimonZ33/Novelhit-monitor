"""
Epub 爬虫 - 集成 Cloudflare 绕过
"""

import asyncio
import logging
import sys
import os
from datetime import datetime, timezone

# 将项目根目录添加到路径，以便直接运行
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from playwright.async_api import async_playwright
import random
import re
from crawler.utils.db import Database
from crawler.utils.tag_matcher import TagMatcher
from crawler.utils.stealth_utils import StealthUtils, CookieManager

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

from crawler.config import EPUB_CONFIG

# 取出配置项
CATEGORIES = EPUB_CONFIG["categories"]
MAX_CONCURRENT_DETAILS = EPUB_CONFIG["concurrency"]

class EpubCrawler:
    """Epub 自动化爬虫类"""
    
    def __init__(self):
        self.browser = None
        self.context = None
        self.processed_urls = set()
        self.cookie_manager = CookieManager()

    async def start(self):
        """开始采集任务"""
        logger.info("🚀 Epub 爬虫启动中...")
        async with async_playwright() as p:
            # 浏览器初始化
            self.browser, self.context = await StealthUtils.setup_stealth_context(p, headless=True, use_real_chrome=True)
            
            # 加载会话
            await self.cookie_manager.load_cookies(self.context, "epub")
            
            # 初始化匹配规则
            TagMatcher.load_rules()

            for category_name, config in CATEGORIES.items():
                logger.info(f"📚 处理分类: {category_name} (Max Pages: {config['max_pages']}, Min Reads: {config['min_reads']})")
                await self.scrape_category(
                    category_name,
                    config["url"],
                    config["max_pages"],
                    config.get("min_reads", 0)
                )
                await self.cookie_manager.save_cookies(self.context, "epub")
                await StealthUtils.human_like_delay(5000, 10000)

            if self.browser: await self.browser.close()
            logger.info("✅ Epub 爬虫任务全部完成")

    async def scrape_category(self, category_name, base_url, max_pages, min_reads=0):
        """抓取分类的分页列表"""
        page = await self.context.new_page()
        total_saved = 0
        
        try:
            for current_page in range(1, max_pages + 1):
                url = base_url
                if current_page > 1:
                    url += f"&page={current_page}" if "?" in url else f"?page={current_page}"
                
                logger.info(f"🔗 正在访问 [第 {current_page} 页]: {url}")
                await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                
                # 检查并处理 Cloudflare 挑战
                cf_passed = await StealthUtils.bypass_cloudflare_challenge(page)
                if not cf_passed: break
                
                await StealthUtils.random_mouse_move(page)
                
                # 提取详情页链接
                book_links = await page.evaluate("""() => {
                    const links = Array.from(document.querySelectorAll('a[href*="/book/"]'));
                    return [...new Set(links.map(a => a.href))].filter(h => !h.includes('/read/'));
                }""")
                
                if not book_links: break

                # 并发采集 (传入 min_reads 过滤)
                valid_links = [l for l in book_links if l.split('?')[0] not in self.processed_urls]
                if valid_links:
                    saved = await self.scrape_details_concurrently(valid_links, category_name, min_reads)
                    total_saved += saved
                    for l in valid_links: self.processed_urls.add(l.split('?')[0])

                # 翻页检测
                if not await page.query_selector('.pagination .next, a[rel="next"]'): break
                await StealthUtils.human_like_delay(2000, 5000)

        finally:
            await page.close()

    async def scrape_details_concurrently(self, book_urls, category_name, min_reads=0):
        """深入采集书籍详情"""
        sem = asyncio.Semaphore(MAX_CONCURRENT_DETAILS)
        batch_data = []
        
        async def scrape_one(url):
            async with sem:
                await StealthUtils.human_like_delay(1000, 3000)
                res = await self.scrape_detail(url, category_name)
                if res:
                    # 应用 min_reads 过滤
                    if res.get('reads', 0) >= min_reads:
                        batch_data.append(res)
                    else:
                        logger.debug(f"  过滤: {res.get('title', '')} 阅读量 {res.get('reads', 0)} < {min_reads}")
        
        await asyncio.gather(*[scrape_one(u) for u in book_urls])
        
        if batch_data:
            return Database.bulk_upsert_books(batch_data)
        return 0

    async def scrape_detail(self, book_url, category_name):
        """解析单本书籍详情页"""
        page = await self.context.new_page()
        try:
            await page.goto(book_url, wait_until="domcontentloaded", timeout=60000)
            await StealthUtils.bypass_cloudflare_challenge(page)
            
            # 提取元数据
            metadata = await page.evaluate("""() => {
                const title = document.querySelector('h1')?.innerText?.trim() || '';
                const author = document.querySelector('a[rel="author"]')?.innerText?.trim() || 'Unknown';
                
                // 元数据行 (例如: ML Broome · Views 25.2K · 2 months ago)
                const metaText = document.querySelector('h1')?.parentElement?.innerText || '';
                const metaParts = metaText.split('·').map(p => p.trim());
                
                // 阅读量
                const readsPart = metaParts.find(p => p.includes('Views')) || '0';
                const reads = readsPart.replace('Views', '').trim();
                
                // 发布日期
                const pubDate = metaParts.length > 2 ? metaParts[metaParts.length - 1] : '';
                
                // 封面
                const cover = document.querySelector('img.img-thumbnail, .book-cover img')?.src || '';
                const desc = document.querySelector('.book-description, #description')?.innerText?.trim() || '';
                
                // 章节数 (epub.pub 页面通常没有直接显示总章节，尝试寻找特定标识)
                const chaptersEl = Array.from(document.querySelectorAll('div, span, li')).find(el => el.innerText.includes('Chapters'));
                const chapters = chaptersEl ? (chaptersEl.innerText.match(/\\d+/) || [0])[0] : 0;

                // 评分
                const ratingEl = document.querySelector('.rating-value, .score, .stars');
                const rating = ratingEl ? (ratingEl.innerText.match(/\d+\.?\d*/) || [0])[0] : 0;

                // 评论数 (括号中的数字，例如 "(123)")
                const reviewsEl = Array.from(document.querySelectorAll('span')).find(s => /^\(\d+\)$/.test(s.innerText.trim()));
                const reviews = reviewsEl ? reviewsEl.innerText.replace(/[()]/g, '').trim() : 0;

                return { title, author, reads, cover, desc, chapters, rating, reviews, pubDate };
            }""")
            
            if not metadata['title']: return None

            # 转换数值
            reads = 0
            r_str = metadata['reads'].upper().replace(' ', '')
            try:
                if 'M' in r_str:
                    reads = int(float(r_str.replace('M', '')) * 1000000)
                elif 'K' in r_str:
                    reads = int(float(r_str.replace('K', '')) * 1000)
                else:
                    reads = int(re.sub(r'[^0-9]', '', r_str) or 0)
            except:
                reads = 0

            return {
                "platform": "epub",
                "external_id": book_url.split('/')[-1] if '/' in book_url else '',
                "category": category_name,
                "title": metadata['title'],
                "author": metadata['author'],
                "cover_url": metadata['cover'],
                "book_url": book_url,
                "reads": reads,
                "review_count": int(metadata['reviews'] or 0),
                "publication_date": metadata['pubDate'],
                "chapters": int(metadata['chapters'] or 0),
                "rating": float(metadata['rating'] or 0),
                "status": "Completed",
                "description": metadata['desc'],
                "is_completed": True
            }
        except: return None
        finally: await page.close()

if __name__ == "__main__":
    crawler = EpubCrawler()
    asyncio.run(crawler.start())
