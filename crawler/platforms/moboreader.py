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
from crawler.utils.stealth_utils import StealthUtils

logger = logging.getLogger(__name__)

class MoboreaderCrawler:
    """Moboreader 爬虫 - 增强版"""
    
    BASE_URL = "https://www.moboreader.com"
    
    def __init__(self):
        self.browser: Browser = None
        self.context = None
        self.semaphore = asyncio.Semaphore(10)  # 提高并发到 10
        
    async def _init_browser(self):
        """初始化浏览器"""
        if not self.browser:
            p = await async_playwright().start()
            self.browser, self.context = await StealthUtils.setup_stealth_context(
                p,
                headless=True  # 强制无头模式
            )
            logger.info("🚀 Moboreader 浏览器已启动 (无头模式)")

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
                try:
                    await self.browser.close()
                except Exception:
                    pass # 防止退出时 loop 已经关闭导致的异常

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
                        
                        
                    max_target = 50 # Ranking 固定 50
                    books_brief = await self._discover_books_brief(page, max_target)
                    full_name = f"{category_name}-{t_filter}"
                    await self._process_books(books_brief, full_name)
            else:
                # 针对 Genre，直接下拉滚动抓取 100 本
                max_target = 100 # Genre 固定 100
                books_brief = await self._discover_books_brief(page, max_target)
                await self._process_books(books_brief, category_name)
                
        except Exception as e:
            logger.error(f"  ❌ 抓取分类 {category_name} 失败: {e}")
        finally:
            await page.close()

    async def _discover_books_brief(self, page: Page, max_count: int) -> list:
        """滚动并提取书籍简要信息 (包含 URL 和 排名)"""
        books = []
        scroll_count = 0
        visited_urls = set()
        
        start_time = asyncio.get_event_loop().time()
        
        while len(books) < max_count and scroll_count < 20:
            # 检查总时长，防止单个分类卡死
            if asyncio.get_event_loop().time() - start_time > 300: # 5分钟发现上限
                logger.warning("  ⚠️ Discovery timeout reached (5 mins), proceeding with what we found.")
                break
            # 提取当前页面所有链接
            # 提取当前页面所有链接 - 优化选择器并限制范围
            elements = await page.locator(".book-item a[href^='/bookDetail/'], .list-item a[href^='/bookDetail/'], a[href^='/bookDetail/']").all()
            new_on_scroll = 0
            
            for el in elements:
                try:
                    href = await el.get_attribute("href")
                    if href:
                        full_url = urljoin(self.BASE_URL, href)
                        if full_url not in visited_urls:
                            visited_urls.add(full_url)
                            current_rank = len(books) + 1
                            books.append({
                                "url": full_url,
                                "rank": current_rank
                            })
                            new_on_scroll += 1
                            if len(books) >= max_count:
                                break
                except:
                    continue
            
            logger.info(f"  🔍 Scroll {scroll_count+1}: Found {new_on_scroll} NEW books (Total: {len(books)}/{max_count})")
            
            # 停止条件：达到目标，或者长时间没新书
            if len(books) >= max_count:
                break
            
            if scroll_count > 15 and new_on_scroll == 0:
                logger.info("  ⏹️ No more new books found after 15+ scrolls, stopping.")
                break
                
            # 模拟更真实的人类滚动行为
            for _ in range(5):
                await page.mouse.wheel(0, 800)
                await asyncio.sleep(0.3)
            
            await asyncio.sleep(2)
            scroll_count += 1
            
        logger.info(f"  ✨ Discovery finished: Found {len(books)} books total for category.")
        return books[:max_count]

    async def _process_books(self, books_brief: list, category: str):
        """批量处理书籍详情"""
        logger.info(f"  ⚙️ Processing {len(books_brief)} books for category {category}...")
        tasks = [self._fetch_book_detail(b["url"], category, b["rank"]) for b in books_brief]
        results = await asyncio.gather(*tasks)
        
        valid_books = [r for r in results if r]
        logger.info(f"  ✅ Gathered {len(valid_books)}/{len(books_brief)} valid books for {category}")
        if valid_books:
            # 批量 Upsert (使用 run_in_executor 防止阻塞, 兼容 Python 3.8)
            loop = asyncio.get_running_loop()
            # 只有在有新数据时才删除旧数据，最小化空窗期
            logger.info(f"  🧹 Deleting old records for category: {category}")
            await loop.run_in_executor(None, Database.delete_platform_books, "moboreader", category)
            
            logger.info(f"  💾 Upserting {len(valid_books)} books for category: {category}")
            count = await loop.run_in_executor(None, Database.bulk_upsert_books, valid_books)
            logger.info(f"  💾 成功同步 {count} 本书籍 ({category})")

    async def _fetch_book_detail(self, url: str, category: str, rank: int):
        """单本书详情抓取"""
        async with self.semaphore:
            page = await self.context.new_page()
            try:
                # 增加重试逻辑与更长的超时
                logger.debug(f"    📖 Fetching detail: {url}")
                resp = None
                for attempt in range(3):
                    try:
                        resp = await page.goto(url, wait_until="networkidle", timeout=120000)
                        if resp and resp.status == 200:
                            break
                    except Exception as e:
                        if attempt == 2: raise e
                        logger.warning(f"      Retrying ({attempt+1}/3) for {url} due to: {e}")
                        await asyncio.sleep(5)

                if not resp or resp.status != 200:
                    logger.warning(f"  ❌ URL {url} load failed (Status: {resp.status if resp else 'No Resp'})")
                    return None
                
                # 检查是否被重定向到 hotsearch (通常代表书籍下架或被封)
                if "hotsearch" in page.url or "books/women" in page.url.lower():
                    logger.warning(f"  ⚠️ URL redirected to search/listing, skipping: {url}")
                    return None

                await asyncio.sleep(2) 
                
                # 1. 标题
                title = await self._get_text(page, "h1")
                
                # 2. 作者
                author = await self._get_text(page, ".author-name, .author-box p, .author, .author span")
                if author and ":" in author:
                    author = author.split(":")[-1].strip()
                
                # 3. 评分与评论
                rating_area = await self._get_text(page, ".star-box, .starBox, .score-box")
                rating = 0.0
                review_count = 0
                if rating_area:
                    r_match = re.search(r'(\d+\.?\d*)', rating_area)
                    if r_match: rating = float(r_match.group(1))
                    c_match = re.search(r'\((\d+)\)', rating_area)
                    if c_match: review_count = int(c_match.group(1))
                
                # 4. 阅读量与章节 (关键：使用 .item 容器并关键字匹配)
                reads = 0
                chapters = 0
                meta_items = await page.locator(".item, .meta-item, .book-data span").all_text_contents()
                for item in meta_items:
                    # 阅读量
                    if 'View' in item:
                        reads_match = re.search(r'([\d.]+)([KMB])?', item, re.I)
                        if reads_match:
                            val = float(reads_match.group(1))
                            unit = reads_match.group(2)
                            if unit == 'K': val *= 1000
                            elif unit == 'M': val *= 1000000
                            reads = int(val)
                    # 章节数
                    if 'Chapters' in item:
                        ch_match = re.search(r'(\d+)', item)
                        if ch_match: chapters = int(ch_match.group(1))

                # 5. 上架时间
                pub_date = ""
                pub_el = page.locator("p:has-text('Uploaded Time'), p:has-text('Updated Time'), span:has-text('Uploaded Time')").first
                if await pub_el.is_visible():
                    pub_date_text = await pub_el.inner_text()
                    pub_date = pub_date_text.split(":")[-1].strip()

                # 6. 简介
                description = await self._get_text(page, ".book-desc, .desc-content, .desc-txt, p.desc")
                if not description or len(description) < 10:
                    description = await page.evaluate('''() => {
                        const p = Array.from(document.querySelectorAll('p')).find(el => el.innerText.length > 200);
                        return p ? p.innerText : "";
                    }''')
                
                # 7. 封面 (通过包含 coverbig 的 URL 过滤)
                cover_url = None
                imgs = await page.locator("img").all()
                for img in imgs:
                    src = await img.get_attribute("src")
                    if src and ("coverbig" in src or "cover" in src):
                        if not src.startswith("http"):
                            cover_url = urljoin(self.BASE_URL, src)
                        else:
                            cover_url = src
                        break
                
                # 8. 标签
                tag_els = await page.locator(".classifyHover, .tag-item, .book-tags span, .classify").all_text_contents()
                tags = [t.strip() for t in tag_els if t.strip() and t.strip() != author]
                
                # 9. Votes
                votes = 0
                votes_text = await self._get_text(page, ".votes-count, :has-text('Votes')")
                if votes_text:
                    v_match = re.search(r'(\d+)', votes_text)
                    if v_match: votes = int(v_match.group(1))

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
                    "original_tags": list(set(tags)),
                    "rank_order": rank,
                    "votes": votes,
                    "publication_date": pub_date,
                    "is_completed": "Completed" in (await page.content()),
                    "status": "Completed" if "Completed" in (await page.content()) else "Ongoing"
                }
                
                return book_data
                
            except Exception as e:
                logger.warning(f"  ⚠️ 解析书籍失败 ({url}): {e}")
                return None
            finally:
                try:
                    if not page.is_closed():
                        await page.close()
                except Exception:
                    pass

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
