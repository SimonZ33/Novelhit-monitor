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

    async def run_rankings(self):
        """仅运行排行榜同步"""
        logger.info("🏆 启动 Epub 排行榜专项同步...")
        await self.start(run_rankings_only=True)

    async def start(self, run_rankings_only=False):
        """开始采集任务"""
        logger.info(f"🚀 Epub 爬虫启动中 (RankingOnly={run_rankings_only})...")
        async with async_playwright() as p:
            # 浏览器初始化
            self.browser, self.context = await StealthUtils.setup_stealth_context(p, headless=True, use_real_chrome=True)
            
            # 加载会话
            await self.cookie_manager.load_cookies(self.context, "epub")
            
            # 初始化匹配规则
            TagMatcher.load_rules()

            total_saved = 0
            for category_name, config in CATEGORIES.items():
                if run_rankings_only and category_name != "Rankings":
                    continue
                    
                logger.info(f"📚 处理分类: {category_name} (Max Pages: {config['max_pages']}, Min Reads: {config['min_reads']})")
                total_saved += await self.scrape_category(
                    category_name,
                    config["url"],
                    config["max_pages"],
                    config.get("min_reads", 0)
                )
                await self.cookie_manager.save_cookies(self.context, "epub")
                await StealthUtils.human_like_delay(5000, 10000)

            if self.browser: await self.browser.close()
            logger.info(f"✅ Epub 任务全部完成，共处理 {total_saved} 本书籍")
            return total_saved

    async def scrape_category(self, category_name, base_url, max_pages, min_reads=0):
        """抓取分类的分页列表 (支持翻页或滚动)"""
        page = await self.context.new_page()
        total_saved = 0
        
        try:
            # 检查是否为榜单页 (通常不支持标准翻页，需要滚动)
            is_ranking = "/hottest/" in base_url
            
            if is_ranking:
                logger.info(f"📜 检测到榜单页，使用滚动加载: {base_url}")
                await page.goto(base_url, wait_until="domcontentloaded", timeout=60000)
                await StealthUtils.bypass_cloudflare_challenge(page)
                
                # 执行滚动加载 (模拟翻 3 页的效果，每页约 30-40 本)
                # 我们滚动 5 次以获取足够的数据
                for i in range(5):
                    logger.info(f"  🔻 正在滚动加载榜单数据 ({i+1}/5)...")
                    await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    await StealthUtils.human_like_delay(2000, 4000)
                
                # 滚动完成后提取所有链接
                book_links = await self._extract_links(page)
                if book_links:
                    valid_links = [l for l in book_links if l.split('?')[0] not in self.processed_urls]
                    saved = await self.scrape_details_concurrently(valid_links, category_name, min_reads)
                    total_saved += saved
                    for l in valid_links: self.processed_urls.add(l.split('?')[0])
            
            else:
                # 常规分类页使用分页逻辑
                for current_page in range(1, max_pages + 1):
                    url = base_url
                    if current_page > 1:
                        connector = "&" if "?" in url else "?"
                        url = f"{url}{connector}page={current_page}"
                    
                    logger.info(f"🔗 正在访问 [分类第 {current_page} 页]: {url}")
                    await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                    cf_passed = await StealthUtils.bypass_cloudflare_challenge(page)
                    if not cf_passed: break
                    
                    await page.evaluate("window.scrollBy(0, 500)")
                    await StealthUtils.human_like_delay(1000, 2000)
                    
                    book_links = await self._extract_links(page)
                    if not book_links: break
    
                    valid_links = [l for l in book_links if l.split('?')[0] not in self.processed_urls]
                    if valid_links:
                        saved = await self.scrape_details_concurrently(valid_links, category_name, min_reads)
                        total_saved += saved
                        for l in valid_links: self.processed_urls.add(l.split('?')[0])
    
                    if not await page.query_selector('.pagination .next, a[rel="next"]'): break
                    await StealthUtils.human_like_delay(2000, 5000)

            return total_saved
        finally:
            await page.close()

    async def _extract_links(self, page):
        """统一提取书籍链接逻辑"""
        return await page.evaluate("""() => {
            let links = Array.from(document.querySelectorAll('.book-card a[href*="/book/"], .embla__slide a[href*="/book/"], .list-group-item a[href*="/book/"], .book-item a[href*="/book/"]'));
            if (links.length === 0) {
                links = Array.from(document.querySelectorAll('a[href*="/book/"]'));
            }
            return [...new Set(links.map(a => a.href))]
                .filter(h => !h.includes('/read/') && !h.includes('/search') && h.split('/').length > 4);
        }""")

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
                
                // 作者：尝试 rel="author" 或详情列表中的 Creator
                let author = document.querySelector('a[rel="author"]')?.innerText?.trim();
                if (!author) {
                    const creatorEl = Array.from(document.querySelectorAll('.list-group-item'))
                        .find(el => el.innerText.includes('Creator:'));
                    author = creatorEl ? creatorEl.innerText.replace('Creator:', '').trim() : 'Unknown';
                }
                
                // 精确获取阅读量 (Views)
                // 结构: <span class="text-secondary">Views <span>5.1K</span></span>
                const viewsContainer = Array.from(document.querySelectorAll('span.text-secondary'))
                    .find(el => el.innerText.includes('Views'));
                const reads = viewsContainer?.querySelector('span')?.innerText?.trim() || '0';
                
                // 发布日期 (优先使用 time[datetime])
                const timeEl = document.querySelector('time[datetime]');
                let pubDate = timeEl ? timeEl.getAttribute('datetime') : '';
                
                if (!pubDate) {
                    const dateEl = Array.from(document.querySelectorAll('.list-group-item'))
                        .find(el => el.innerText.includes('Date:'));
                    pubDate = dateEl ? dateEl.innerText.replace('Date:', '').trim() : '';
                }
                
                // 封面
                const cover = document.querySelector('img.img-thumbnail, .book-cover img')?.src || '';
                
                // 简介：epub.pub 详情页正文通常在 .fmt 类中
                const descEl = document.querySelector('.fmt article, .fmt, .book-description, #description');
                const desc = descEl?.innerText?.trim() || '';
                
                // 章节数
                const chaptersEl = Array.from(document.querySelectorAll('.list-group-item'))
                    .find(el => el.innerText.includes('Chapters') || el.innerText.includes('Table of Contents'));
                const chapters = chaptersEl ? (chaptersEl.innerText.match(/\\d+/) || [0])[0] : 0;

                // 评分
                const ratingEl = document.querySelector('.star-rating + span, .rating-value, .score');
                const rating = ratingEl ? (ratingEl.innerText.match(/\\d+\\.?\\d*/) || [0])[0] : 0;

                // 评论数
                const reviewsEl = Array.from(document.querySelectorAll('span'))
                    .find(s => /^\\(\\d+\\)$/.test(s.innerText.trim()));
                const reviews = reviewsEl ? reviewsEl.innerText.replace(/[()]/g, '').trim() : 0;

                // 标签/分类 (Tags)
                const tagEls = document.querySelectorAll('.genre-tags a, .tag-list a, a[href*="/genre/"], a[href*="/tag/"]');
                const tags = Array.from(new Set(Array.from(tagEls).map(el => el.innerText.trim()).filter(Boolean)));

                // 连载状态 (Completed/Ongoing)
                const pageText = document.body.innerText;
                const isCompleted = /(completed|finished)/i.test(pageText);
                const status = isCompleted ? 'Completed' : 'Ongoing';

                return { title, author, reads, cover, desc, chapters, rating, reviews, pubDate, tags, status };
            }""")
            
            if not metadata['title']: return None

            # 转换数值
            reads = 0
            # 改进后的解析逻辑：处理 "5.1K", "2.3M", "1,234 Views" 等
            r_str = str(metadata.get('reads', '0')).upper().strip()
            # 移除非数字、非小数点、非K/M的字符
            r_clean = re.sub(r'[^0-9.KM]', '', r_str)
            
            try:
                if 'M' in r_clean:
                    reads = int(float(r_clean.replace('M', '')) * 1000000)
                elif 'K' in r_clean:
                    reads = int(float(r_clean.replace('K', '')) * 1000)
                else:
                    # 处理带逗号或其他分隔符的纯数字
                    num_only = re.sub(r'[^0-9]', '', r_clean)
                    reads = int(num_only) if num_only else 0
            except Exception as e:
                logger.warning(f"⚠️ Failed to parse reads '{r_str}': {e}")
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
                "status": metadata.get('status', 'Completed'),
                "is_completed": metadata.get('status', 'Completed') == 'Completed',
                "description": metadata['desc'],
                "original_tags": metadata.get('tags', []),
                "standard_tags": TagMatcher.match([metadata['title'], metadata['desc']] + metadata.get('tags', [])),
            }
        except Exception as e:
            logger.error(f"❌ Error in scrape_detail ({book_url}): {e}")
            return None
        finally: await page.close()

if __name__ == "__main__":
    crawler = EpubCrawler()
    asyncio.run(crawler.start())
