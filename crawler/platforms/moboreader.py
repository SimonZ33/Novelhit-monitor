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
        self.semaphore = asyncio.Semaphore(15)  # 进一步提高并发到 15
        
    async def _init_browser(self):
        """初始化浏览器"""
        if not self.browser:
            p = await async_playwright().start()
            self.browser, self.context = await StealthUtils.setup_stealth_context(
                p,
                headless=True  # 强制无头模式
            )
            logger.info("🚀 Moboreader 浏览器已启动 (无头模式)")

    async def run_rankings(self):
        """仅运行排行榜同步"""
        logger.info("🏆 启动 Moboreader 排行榜专项同步...")
        await self.run(run_rankings_only=True)

    async def run(self, run_rankings_only=False):
        """爬取任务"""
        try:
            await self._init_browser()
            
            total_processed = 0
            # 1. 抓取 Genres
            if not run_rankings_only:
                genres = MOBOREADER_CONFIG["categories"].get("genres", {})
                for name, url in genres.items():
                    logger.info(f"📁 开始抓取 Genre: {name}")
                    # 优先从排行榜提取详情 (前10本)
                    max_details = 10 if "Rankings" in name else 0  # 分类页跳过详情抓取，只抓列表
                    total_processed += await self._crawl_category(name, url, is_ranking=False, max_details_to_fetch=max_details)
                
            # 2. 抓取 Rankings
            rankings = MOBOREADER_CONFIG["categories"].get("rankings", {})
            for name, url in rankings.items():
                logger.info(f"🏆 开始抓取 Ranking: {name}")
                total_processed += await self._crawl_category(name, url, is_ranking=True)
                
            logger.info(f"✅ Moboreader 任务完成，共处理 {total_processed} 本书籍")
            return total_processed
            
        except Exception as e:
            logger.error(f"❌ Moboreader 爬取异常: {e}", exc_info=True)
        finally:
            if self.browser:
                try:
                    await self.browser.close()
                except Exception:
                    pass # 防止退出时 loop 已经关闭导致的异常

    async def _crawl_category(self, category_name: str, url: str, is_ranking: bool = False, max_details_to_fetch: int = 0):
        """分类/榜单抓取逻辑"""
        page = await self.context.new_page()
        try:
            logger.info(f"  🔗 正在访问分类页: {url}")
            await page.goto(url, wait_until="domcontentloaded", timeout=60000)
            await asyncio.sleep(3) # 给 JS 渲染留一点时间
            
            if is_ranking:
                # 针对 Ranking，需要点击 Daily/Weekly/Monthly
                time_filters = ["Daily", "Weekly", "Monthly"]
                cat_total = 0
                for t_filter in time_filters:
                    logger.info(f"  ⏱️ 切换排名维度: {t_filter}")
                    # 查找对应按钮并点击
                    btn = page.get_by_text(t_filter, exact=True)
                    if await btn.is_visible():
                        logger.info(f"    🖱️ 点击 {t_filter} 按钮")
                        await btn.click()
                        await asyncio.sleep(3) # 等待列表更新
                    else:
                        # 尝试通过 selector 查找
                        btn_alt = page.locator(f"li:has-text('{t_filter}'), span:has-text('{t_filter}')").first
                        if await btn_alt.is_visible():
                            logger.info(f"    🖱️ 点击 {t_filter} 按钮 (通过 selector)")
                            await btn_alt.click()
                            await asyncio.sleep(3)
                        else:
                            logger.warning(f"    ⚠️ 未找到 {t_filter} 筛选按钮，维持当前视图")
                        
                        
                    # 从配置中获取 Top N (默认 50)
                    max_target = MOBOREADER_CONFIG.get("ranking_top", 50)
                    books_brief = await self._discover_books_brief(page, max_target)
                    full_name = f"Rankings-{category_name}-{t_filter}"
                    cat_total += await self._process_books(books_brief, full_name)
                return cat_total
            else:
                # 针对 Genre，直接下拉滚动抓取 100 本
                max_target = 100 # Genre 固定 100
                books_brief = await self._discover_books_brief(page, max_target)
                return await self._process_books(books_brief, category_name, max_details_to_fetch)
                
        except Exception as e:
            logger.error(f"  ❌ 抓取分类 {category_name} 失败: {e}")
            return 0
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
            
            # 使用 rank_cursor 确保序号连续
            rank_cursor = len(books) + 1

            for index, el in enumerate(elements):
                try:
                    href = await el.get_attribute("href")
                    if href:
                        full_url = urljoin(self.BASE_URL, href)
                        if full_url not in visited_urls:
                            visited_urls.add(full_url)
                            books.append({
                                "url": full_url,
                                "rank": rank_cursor # 使用当前的 rank_cursor
                            })
                            rank_cursor += 1
                            new_on_scroll += 1
                            if len(books) >= max_count:
                                break
                except:
                    continue
            
            logger.info(f"  🔍 Scroll {scroll_count+1}: Found {new_on_scroll} NEW books (Total: {len(books)}/{max_count})")
            
            # 停止条件：达到目标，或者长时间没新书
            if len(books) >= max_count:
                break
            
            if scroll_count > 5 and new_on_scroll == 0:
                logger.info("  ⏹️ No more new books found after 5+ scrolls, stopping.")
                break
                
            # 模拟更真实的人类滚动行为
            for _ in range(5):
                await page.mouse.wheel(0, 800)
                await asyncio.sleep(0.3)
            
            await asyncio.sleep(2)
            scroll_count += 1
            
        logger.info(f"  ✨ Discovery finished: Found {len(books)} books total for category.")
        return books[:max_count]

    async def _process_books(self, books_brief: list, category: str, max_details_to_fetch: int = 0):
        """批量处理书籍详情"""
        logger.info(f"  ⚙️ Processing {len(books_brief)} books for category {category}...")
        
        # 如果 max_details_to_fetch > 0，则只抓取前 max_details_to_fetch 本书的详情
        books_to_fetch_details = books_brief
        if max_details_to_fetch > 0:
            books_to_fetch_details = books_brief[:max_details_to_fetch]
            logger.info(f"  ⚠️ Limiting detail fetch to first {max_details_to_fetch} books for category {category}.")

        tasks = [self._fetch_book_detail(b["url"], category, b["rank"]) for b in books_to_fetch_details]
        results = await asyncio.gather(*tasks)
        
        valid_books = [r for r in results if r]
        logger.info(f"  ✅ Gathered {len(valid_books)}/{len(books_to_fetch_details)} valid books for {category}")
        if valid_books:
            loop = asyncio.get_running_loop()
            logger.info(f"  🧹 Deleting old records for category: {category}")
            await loop.run_in_executor(None, Database.delete_platform_books, "moboreader", category)
            
            logger.info(f"  💾 Upserting {len(valid_books)} books for category: {category}")
            id_map = await loop.run_in_executor(None, Database.bulk_upsert_books, valid_books)
            logger.info(f"  💾 成功同步 {len(id_map) if isinstance(id_map, dict) else 0} 本书籍 ({category})")

            # 如果是 Rankings 分类，同步写入 book_rankings 历史表
            if "Rankings" in category and isinstance(id_map, dict) and id_map:
                ranking_records = []
                for book in valid_books:
                    book_id = id_map.get(book.get("book_url", "").split("?")[0])
                    if book_id:
                        ranking_records.append({
                            "book_id": book_id,
                            "platform": "moboreader",
                            "category": category,
                            "rank_order": book.get("rank_order", 0)
                        })
            if ranking_records:
                    await loop.run_in_executor(None, Database.bulk_upsert_rankings, ranking_records)
                    logger.info(f"  🏆 成功写入 {len(ranking_records)} 条排名数据到 book_rankings ({category})")
            
            return len(id_map) if isinstance(id_map, dict) else 0
        return 0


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
                        resp = await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                        if resp and resp.status == 200:
                            break
                    except Exception as e:
                        if attempt == 2: raise e
                        logger.warning(f"      Retry {attempt+1} for {url}: {e}")
                        await asyncio.sleep(3)

                if not resp or resp.status != 200:
                    logger.warning(f"  ❌ URL {url} load failed (Status: {resp.status if resp else 'No Resp'})")
                    return None
                
                # 检查是否被重定向到 hotsearch (通常代表书籍下架或被封)
                if "hotsearch" in page.url or "books/women" in page.url.lower():
                    logger.warning(f"  ⚠️ URL redirected to search/listing, skipping: {url}")
                    return None

                await asyncio.sleep(2) 
                
                # 1. 标题
                title = await self._get_text(page, ".book-name, .title, .detail-title, .book-info h1")
                author = await self._get_text(page, ".author, .author-name, .book-info-author")
                
                logger.debug(f"      Extracted Title: '{title}', Author: '{author}'")
                if not title:
                    # 尝试从 h1 提取
                    try:
                        title = await page.locator("h1").first.inner_text()
                    except Exception:
                        pass # h1 might not exist or be visible
                
                if not title:
                    logger.warning(f"      ❌ Could not extract title for {url}")
                    # return None # 不要直接返回，看看能不能从 JS 提取
                
                # 2. 作者 (处理作者名称中的前缀)
                if author and ":" in author:
                    author = author.split(":")[-1].strip()
                elif author and "By" in author:
                    author = author.replace("By", "").strip()
                
                # 3. 评分与评论
                rating_area = await self._get_text(page, ".star-box, .starBox, .score-box")
                rating = 0.0
                review_count = 0
                if rating_area:
                    try:
                        r_match = re.search(r'(\d+\.?\d*)', rating_area)
                        if r_match: 
                            rating = float(r_match.group(1))
                            logger.debug(f"      Extracted Rating from DOM: {rating}")
                        c_match = re.search(r'\((\d+)\)', rating_area)
                        if c_match: 
                            review_count = int(c_match.group(1))
                            logger.debug(f"      Extracted Reviews from DOM: {review_count}")
                    except (ValueError, TypeError) as e:
                        logger.warning(f"      Rating parsing failed for '{rating_area}': {e}")
                
                # 4. 阅读量与章节 (关键：尝试多种路径)
                reads = 0
                chapters = 0
                word_count = 0
                
                # --- 新增：尝试从 JS 状态中提取 (Moboreader 使用 minified JS call) ---
                try:
                    scripts = await page.locator("script").all()
                    for s in scripts:
                        content = await s.evaluate("el => el.textContent")
                        if not content: continue
                        if "bookLength" in content or "readerNum" in content or "chapterNum" in content:
                            logger.debug(f"      Found candidate script for data extraction (len={len(content)})")
                            # 提取 bookLength="..."
                            bl_match = re.search(r'bookLength="?(\d+)"?', content)
                            if bl_match: 
                                word_count = int(bl_match.group(1))
                                logger.debug(f"      JS word_count: {word_count}")
                            
                            # 提取 readerNum=...
                            rn_match = re.search(r'readerNum=(\d+)', content)
                            if rn_match: 
                                reads = int(rn_match.group(1))
                                logger.debug(f"      JS reads: {reads}")
                            
                            # 提取 chapterNum=...
                            cn_match = re.search(r'chapterNum=(\d+)', content)
                            if cn_match: 
                                chapters = int(cn_match.group(1))
                                logger.debug(f"      JS chapters: {chapters}")
                            
                            # 提取 bookStar=...
                            bs_match = re.search(r'bookStar=(\d+\.?\d*)', content)
                            if bs_match: 
                                try:
                                    rating = float(bs_match.group(1))
                                    logger.debug(f"      JS rating: {rating}")
                                except: pass
                            break
                except Exception as e:
                    logger.debug(f"      JS extraction failed: {e}")

                if not word_count:
                    meta_items = await page.locator(".item, .meta-item, .book-data span, .book-info-item").all_text_contents()
                    for item in meta_items:
                        # 阅读量
                        if not reads and any(k in item for k in ['View', 'Reads', 'Read']):
                            reads_match = re.search(r'([\d.]+)\s*([KMB])?', item, re.I)
                            if reads_match:
                                try:
                                    val_str = reads_match.group(1)
                                    val = float(val_str)
                                    unit = (reads_match.group(2) or '').upper()
                                    if unit == 'K': val *= 1000
                                    elif unit == 'M': val *= 1000000
                                    elif unit == 'B': val *= 1000000000
                                    reads = int(val)
                                    logger.debug(f"      Mapped Reads from '{item}': {reads}")
                                except (ValueError, TypeError) as e:
                                    logger.debug(f"      Failed to parse reads from '{item}': {e}")
                        # 章节数
                        if not chapters and any(k in item for k in ['Chapters', 'Chs']):
                            ch_match = re.search(r'(\d+)', item)
                            if ch_match: 
                                try:
                                    chapters = int(ch_match.group(1))
                                    logger.debug(f"      Mapped Chapters from '{item}': {chapters}")
                                except: pass
                        # 字数 (兜底)
                        if 'Words' in item:
                            w_match = re.search(r'([\d.]+)\s*([KMB])?', item, re.I)
                            if w_match:
                                try:
                                    val_str = w_match.group(1)
                                    val = float(val_str)
                                    unit = (w_match.group(2) or '').upper()
                                    if unit == 'K': val *= 1000
                                    elif unit == 'M': val *= 1000000
                                    word_count = int(val)
                                    logger.debug(f"      Mapped WordCount from '{item}': {word_count}")
                                except (ValueError, TypeError) as e:
                                    logger.debug(f"      Failed to parse words from '{item}': {e}")

                # 5. 上架时间 / 更新时间 (改进：尝试从 Contents 目录抽取最新发布时间)
                pub_date = ""
                try:
                    # 尝试点击 Contents 按钮
                    contents_btn = page.locator("text='Contents', .contents-btn, .contents-trigger").first
                    if await contents_btn.is_visible():
                        logger.info(f"      🖱️ 点击 Contents 按钮以获取更新时间")
                        await contents_btn.click()
                        await asyncio.sleep(2)
                        
                        # 在抽屉(Drawer)中寻找时间
                        drawer = page.locator(".drawer, .contents-list, .chapter-list, .panel-content").first
                        if await drawer.is_visible():
                            drawer_text = await drawer.inner_text()
                            # 优先寻找 "Latest Release" 附近的日期
                            lr_match = re.search(r'Latest Release:.*?(\d{1,2}/\d{1,2}/\d{4}|Yesterday|Today)', drawer_text, re.I | re.S)
                            if lr_match:
                                pub_date = lr_match.group(1)
                                logger.info(f"      📅 [Drawer] Found Latest Release Date: {pub_date}")
                            else:
                                # 寻找第一个日期格式
                                time_match = re.search(r'(Yesterday|Today|\d{1,2}/\d{1,2}/\d{4})', drawer_text, re.I)
                                if time_match:
                                    pub_date = time_match.group(1)
                                    logger.info(f"      📅 [Drawer] Found First Date: {pub_date}")
                    
                    # 兜底：原有的选择器
                    if not pub_date:
                        pub_el = page.locator("p:has-text('Uploaded Time'), p:has-text('Updated Time'), span:has-text('Uploaded Time'), .time, .upload-time").first
                        if await pub_el.is_visible():
                            pub_date_text = await pub_el.inner_text()
                            # 使用正则提取日期，避免被冒号分割错误（如 12:00:51 变成 51）
                            d_match = re.search(r'(\d{1,2}/\d{1,2}/\d{4}|\d{4}-\d{1,2}-\d{1,2}|Yesterday|Today)', pub_date_text, re.I)
                            if d_match:
                                pub_date = d_match.group(1)
                            else:
                                pub_date = pub_date_text.strip()
                except Exception as e:
                    logger.debug(f"      Failed to extract update time: {e}")

                # 6. 简介 (优化选择器，避开章节内容)
                description = await self._get_text(page, ".introduce, .synopsis-content, .book-desc, .summary, .desc-content, p.desc")
                if not description or len(description) < 30:
                    description = await page.evaluate('''() => {
                        // 寻找文本量适中且不在主阅读器的 div/p
                        const elements = Array.from(document.querySelectorAll('div, p'))
                            .filter(el => {
                                const text = el.innerText.trim();
                                // 简介通常在 100-1000 字符之间，章节通常更大
                                return text.length > 50 && text.length < 2000 && !el.closest('.reader, .chapter-content, #reader');
                            });
                        return elements.length > 0 ? elements[0].innerText.trim() : "";
                    }''')
                
                # 7. 封面 (改进：优先从 book-cover 提取)
                cover_url = None
                cover_selectors = [".book-cover img", ".cover img", "img[src*='cover']", "img[src*='book']"]
                for s in cover_selectors:
                    el = page.locator(s).first
                    if await el.is_visible():
                        src = await el.get_attribute("src")
                        if src and "http" in src:
                            cover_url = src
                            break
                
                # 8. 标签
                tag_els = await page.locator(".classifyHover, .tag-item, .book-tags span, .classify, .tags a").all_text_contents()
                tags = [t.strip() for t in tag_els if t.strip() and t.strip() != author and len(t.strip()) < 20]
                
                # 9. Votes
                votes = 0
                votes_text = await self._get_text(page, ".votes-count, :has-text('Votes'), .likes")
                if votes_text:
                    v_match = re.search(r'(\d+)', votes_text)
                    if v_match: votes = int(v_match.group(1))

                # 10. 字数 (补充字段) - 改进选择器
                word_count_dom = 0
                word_el = page.locator(".book-tags span, .book-info span, p, b").filter(has_text=re.compile(r'\d+(K|M)?\s+Words', re.I)).last
                if not await word_el.is_visible():
                    word_el = page.locator(":has-text('Words')").last
                
                if await word_el.is_visible():
                    word_text = await word_el.inner_text()
                    w_match = re.search(r'([\d.]+)([KMB])?', word_text, re.I)
                    if w_match:
                        try:
                            val_str = w_match.group(1)
                            val = float(val_str)
                            unit = (w_match.group(2) or '').upper()
                            if unit == 'K': val *= 1000
                            elif unit == 'M': val *= 1000000
                            word_count_dom = int(val)
                            logger.debug(f"      Mapped word_count_dom from '{word_text}': {word_count_dom}")
                        except (ValueError, TypeError) as e:
                            logger.debug(f"      Failed to parse word_count_dom from '{word_text}': {e}")
                
                # 再次兜底
                if word_count == 0: # If JS extraction failed or didn't find it
                     word_count = word_count_dom # Use DOM extracted value
                     if word_count == 0: # If DOM extraction also failed
                         # 尝试全文搜索数字+Words
                         content = await page.content()
                         match = re.search(r'([\d,]+)\s*Words', content, re.I)
                         if match:
                             word_count = int(match.group(1).replace(',', ''))

                # 成品书籍对象
                # 11. 同步时间 (用于冷却逻辑)
                sync_time = datetime.now()
                
                book_data = {
                    "platform": "moboreader",
                    "external_id": self._extract_id(url),
                    "title": title or "Unknown",
                    "author": author or "Unknown",
                    "book_url": url.split("?")[0],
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
                    "word_count": word_count,
                    "publication_date": pub_date,
                    "is_completed": "Completed" in (await page.content()),
                    "status": "Completed" if "Completed" in (await page.content()) else "Ongoing",
                    "last_sync": sync_time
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
        # 尝试从 query parameter 提取
        query_match = re.search(r'bookId=(\d+)', url)
        if query_match: return query_match.group(1)
        # 尝试从路径提取 (如果有的话)
        path_match = re.search(r'bookDetail/(\d+)', url)
        if path_match: return path_match.group(1)
        return ""

async def run_moboreader():
    """入口函数"""
    crawler = MoboreaderCrawler()
    await crawler.run()

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_moboreader())
