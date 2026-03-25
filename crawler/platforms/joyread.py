"""
Joyread 爬虫 (通过 Playwright + DOM 解析)
支持不同分类的小说爬取，包括：
  - Genres（Werewolf, Billionaire, Contemporary, Dark Romance, Rebirth, Mafia, Young Adult, New Adult）
  - Short Stories (moboreader.com)

特点：
- 使用 Playwright 抓取动态加载内容
- 提取详情页信息：作者、标题、评论数、评分、章节数、上架时间、平台、阅读数、tag、简介、封面
- 分类+详情页2层爬取架构
- 支持前100本小说爬取
"""

import asyncio
import logging
import re
import sys
import os
from datetime import datetime
from playwright.async_api import async_playwright

sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from crawler.utils.db import Database
from crawler.utils.tag_matcher import TagMatcher
from crawler.utils.stealth_utils import StealthUtils
from crawler.config import JOYREAD_CONFIG

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 信号量限制并发详情页爬取
DETAIL_PAGE_SEMAPHORE = asyncio.Semaphore(3)


class JoyreadCrawler:
    def __init__(self):
        self.browser = None
        self.context = None
        self.captured_authors = {}  # novel_id -> author_name

    async def _init_browser(self):
        """启动 Playwright 浏览器"""
        logger.info("🔧 正在通过 Stealth 模式启动 Playwright...")
        pw = await async_playwright().start()
        
        headless = os.getenv("CRAWLER_HEADLESS", "true").lower() != "false"
        
        self.browser, self.context = await StealthUtils.setup_stealth_context(pw, headless=headless)
        logger.info("✅ Joyread 隐身浏览器已启动")

    async def run_rankings(self):
        """仅运行排行榜同步 (Joyread 当前配置即榜单)"""
        await self.run()

    async def run(self):
        """主爬虫入口"""
        try:
            await self._init_browser()
            count = await self._crawl_all_categories()
            return count
        except Exception as e:
            logger.error(f"❌ Joyread 爬虫出错: {e}")
            return 0
        finally:
            if self.browser:
                await self.browser.close()
                logger.info("✅ 浏览器已关闭")

    async def _crawl_all_categories(self):
        """爬取所有分类"""
        categories = JOYREAD_CONFIG.get("categories", {})
        total_count = 0
        for category_name, category_url in categories.items():
            logger.info(f"\n🎯 开始爬取分类: {category_name}")
            try:
                total_count += await self._crawl_category(category_name, category_url)
                logger.info(f"✅ 分类 {category_name} 爬取完成\n")
            except Exception as e:
                logger.error(f"❌ 分类 {category_name} 爬取失败: {str(e)[:100]}")
                continue
        return total_count

    async def _crawl_category(self, category_name: str, category_url: str):
        """爬取单个分类 (增加 API 拦截支持)"""
        page = await self.context.new_page()
        book_urls = set()

        # 监听 API 响应
        async def handle_response(response):
            # 记录所有 200 响应以辅助调试
            if response.status == 200:
                url = response.url
                if "api" in url:
                    logger.debug(f"      🔗 API Response: {url}")
                
                if "/api/category/novels" in url or "/api/novel/category" in url:
                    try:
                        data = await response.json()
                        logger.info(f"      🎯 成功捕获匹配内容的 API: {url}")
                        # 尝试多种可能的 JSON 结构
                        novels = []
                        if isinstance(data, dict):
                            # 情况 1: data -> list
                            # 情况 2: data -> list -> list
                            # 情况 3: list 直接在根目录
                            res_data = data.get("data", {})
                            if isinstance(res_data, list): 
                                novels = res_data
                            elif isinstance(res_data, dict):
                                novels = res_data.get("list", []) or res_data.get("novels", [])
                        elif isinstance(data, list):
                            novels = data
                        
                        for novel in novels:
                            novel_id = novel.get("id") or novel.get("novel_id")
                            novel_name = novel.get("book_name") or novel.get("title") or novel.get("novel_name")
                            if novel_id and novel_name:
                                import re
                                # 修正 slug 逻辑，处理特殊字符
                                clean_name = re.sub(r'[^a-zA-Z0-9]+', '-', str(novel_name)).strip('-').lower()
                                final_url = f"https://www.joyread.com/{novel_id}-{clean_name}"
                                if final_url not in book_urls:
                                    book_urls.add(final_url)
                                    logger.info(f"      📥 API 提取成功: {novel_name} ({novel_id})")
                                
                                # 同时记录作者 (如果有)
                                author = novel.get("author_name") or novel.get("author")
                                if author:
                                    self.captured_authors[str(novel_id)] = author
                    except Exception as e:
                        logger.warning(f"      ⚠️ 解析 API ({url}) 失败: {e}")

        page.on("response", handle_response)

        try:
            logger.info(f"  📖 正在访问 {category_url}...")
            await page.goto(category_url, wait_until="networkidle", timeout=30000)
            
            # 滚动加载更多内容以触发 API
            last_height = await page.evaluate("document.body.scrollHeight")
            scroll_count = 0
            max_scrolls = 5  # 本地测试限制滚动次数
            
            while scroll_count < max_scrolls:
                await page.evaluate("window.scrollBy(0, document.body.scrollHeight)")
                await asyncio.sleep(3)  # 增加等待时间，确保 API 请求完成
                
                new_height = await page.evaluate("document.body.scrollHeight")
                if new_height == last_height and scroll_count > 2: # 至少滚动3次
                    break
                last_height = new_height
                scroll_count += 1
                logger.info(f"  ⬇️ 滚动加载第 {scroll_count} 次...")
            
            # 额外等待最后一波 API
            await asyncio.sleep(2)

            # 合并 DOM 提取的内容 (作为后备)
            dom_urls = await self._extract_book_links(page)
            for url in dom_urls:
                book_urls.add(url)

            logger.info(f"  📚 总计发现 {len(book_urls)} 本书籍")
            
            # 转换回列表并按需截断
            final_urls = list(book_urls)
            max_books = JOYREAD_CONFIG.get("max_books", 100)
            
            # 爬取详情页
            return await self._fetch_book_details(final_urls[:max_books], category_name)
            
        finally:
            await page.close()

    async def _extract_book_links(self, page):
        """从列表页提取书籍链接 (针对 Joyread 的 JS 跳转优化)"""
        book_urls_info = await page.evaluate("""() => {
            const results = [];
            const cards = document.querySelectorAll('.m-list, .top-title, [class*="book-item"]');
            
            cards.forEach(card => {
                // 尝试从不同的类名中寻找 ID 和 Title
                // 结合浏览器 subagent 的观察，.m-list 是容器
                // 虽然没有 a 标签，但详情页 URL 遵循 /id-slug 模式
                
                let title = "";
                let id = "";
                
                // 查找标题元素
                const titleEl = card.querySelector('.top-title, .title, h3');
                if (titleEl) title = titleEl.innerText.trim();
                
                // 查找封面或卡片上的 ID (如果有的话，通常在 dataset 或链接中)
                // 如果实在没找到 ID，我们尝试从其它地方获取
                const imgEl = card.querySelector('img');
                if (imgEl && imgEl.src) {
                    const idMatch = imgEl.src.match(/\/(\d+)\./) || imgEl.src.match(/book\/(\d+)/);
                    if (idMatch) id = idMatch[1];
                }

                // 作为后备方案，如果是在分类页，有时 ID 也会在一些隐藏元素或属性里
                // 这里我们尽量根据 DOM 结构构造
                if (title && id) {
                    const slug = title.replace(/[^a-z0-9]/gi, '-').replace(/-+/g, '-');
                    results.push(`https://www.joyread.com/${id}-${slug}`);
                }
            });
            
            return {
                urls: [...new Set(results)],
                totalFound: results.length
            };
        }""")
        
        if isinstance(book_urls_info, dict):
            urls = book_urls_info.get('urls', [])
            logger.info(f"    📊 页面结构分析: 找到 {len(urls)} 个特征匹配书籍")
            return urls
        
        return []

    async def _fetch_book_details(self, book_urls: list, category_name: str):
        """并发爬取书籍详情页"""
        total_saved = 0
        tasks = []
        for book_url in book_urls:
            tasks.append(self._fetch_and_save_book(book_url, category_name))
            
            # 并发限制
            if len(tasks) >= 3:
                results = await asyncio.gather(*tasks)
                total_saved += sum(1 for r in results if r)
                tasks = []
        
        if tasks:
            results = await asyncio.gather(*tasks)
            total_saved += sum(1 for r in results if r)
            
        return total_saved

    async def _fetch_and_save_book(self, book_url: str, category_name: str):
        """爬取单本书籍详情和保存到数据库"""
        async with DETAIL_PAGE_SEMAPHORE:
            page = await self.context.new_page()
            try:
                logger.info(f"  🔍 爬取详情页: {book_url[:60]}...")
                
                try:
                    await page.goto(book_url, wait_until="domcontentloaded", timeout=10000)
                except Exception as e:
                    logger.warning(f"  ⚠️  访问超时: {str(e)[:50]}")
                    return
                
                await StealthUtils.human_like_delay(1000, 2000)
                
                # 提取书籍数据
                book_data = await self._parse_book_details(page, book_url, category_name)
                
                if book_data:
                    # 保存到数据库
                    try:
                        Database.upsert_book(book_data)
                        logger.info(f"    ✅ 已保存: {book_data['title'][:40]}")
                        return True
                    except Exception as e:
                        logger.warning(f"    ⚠️  数据库保存失败: {str(e)[:50]}")
                
            except Exception as e:
                logger.error(f"  ❌ 详情页爬取失败: {str(e)[:80]}")
            finally:
                await page.close()
            return False

    async def _parse_book_details(self, page, book_url: str, category_name: str):
        """从详情页解析书籍信息"""
        try:
            book_data_js = await page.evaluate("""() => {
                const result = {
                    title: '',
                    author: '',
                    cover_url: '',
                    description: '',
                    rating: 0,
                    review_count: 0,
                    reads: 0,
                    chapters: 0,
                    votes: 0, // 对应截图中的 Likes
                    category: '',
                    status: '',
                    tags: [], // 存储多标签
                    is_completed: false,
                    publication_date: ''
                };
                
                // 1. 标题 (Surrogate for Alpha Dom)
                const titleEl = document.querySelector('.info-wrap > div:first-child');
                if (titleEl) result.title = titleEl.textContent?.trim() || '';

                // 1.5 作者 (新增冗余搜索)
                const authorSelectors = ['.author', '.book-author', '.writer', '.author-name', '.info-author', '.detail-author'];
                for (const sel of authorSelectors) {
                    const el = document.querySelector(sel);
                    if (el && el.textContent?.trim() && el.textContent.trim().toLowerCase() !== 'unknown') {
                        result.author = el.textContent.replace(/^By\s+/i, '').trim();
                        break;
                    }
                }
                
                // Fallback for author in info-wrap if it's the 3rd or 4th div
                if (!result.author) {
                    const divs = Array.from(document.querySelectorAll('.info-wrap > div'));
                    for (const div of divs) {
                        const text = div.textContent || '';
                        if (text.toLowerCase().includes('author:') || text.toLowerCase().startsWith('by ')) {
                            result.author = text.replace(/author:|by\s+/i, '').trim();
                            break;
                        }
                    }
                }
                
                // 2. 元数据解析 (Werewolf | Completed | Chapter 1609)
                const metaEl = document.querySelector('.info-wrap > div:nth-child(2)');
                if (metaEl) {
                    const text = metaEl.textContent || '';
                    const parts = text.split('|').map(p => p.trim());
                    if (parts.length >= 1) result.category = parts[0];
                    if (parts.length >= 2) {
                        result.status = parts[1];
                        result.is_completed = parts[1].toLowerCase().includes('completed');
                    }
                    if (parts.length >= 3) {
                        const cm = parts[2].match(/\\d+/);
                        if (cm) result.chapters = parseInt(cm[0]);
                    }
                }
                
                // 3. 阅读数、点赞数、评分、评论数
                // 阅读数 (1.7M Reads)
                const rEl = document.querySelector('.info-like > div:nth-child(1) span:nth-child(1)') || 
                            Array.from(document.querySelectorAll('span')).find(s => s.innerText.includes('Reads'));
                if (rEl) {
                    let rText = rEl.textContent.toUpperCase();
                    let reads_num = parseFloat(rText.replace(/[^0-9.]/g, '')) || 0;
                    if (rText.includes('M')) reads_num *= 1000000;
                    else if (rText.includes('K')) reads_num *= 1000;
                    result.reads = parseInt(reads_num);
                }
                
                // 点赞数 (114373 Likes)
                const lEl = document.querySelector('.info-like > div:nth-child(2) span:nth-child(1)') ||
                            Array.from(document.querySelectorAll('span')).find(s => s.innerText.includes('Likes'));
                if (lEl) result.votes = parseInt(lEl.textContent.replace(/\D/g, '')) || 0;
                
                // 评分 (9.7)
                const sEl = document.querySelector('.info-like > div:nth-child(3) span:nth-child(1)') ||
                            document.querySelector('.score, .rating-num');
                if (sEl) result.rating = parseFloat(sEl.textContent) || 0;
                
                // 评论数 (92 Comments)
                const cEl = document.querySelector('.info-like > div:nth-child(3) span:nth-child(2)') ||
                            Array.from(document.querySelectorAll('span')).find(s => s.innerText.includes('Comments'));
                if (cEl) result.review_count = parseInt(cEl.textContent.replace(/\D/g, '')) || 0;

                // 4. 封面图
                const coverImg = document.querySelector('.detail-top .img-wrap img, .book-cover img, img.lazy');
                if (coverImg) result.cover_url = coverImg.src || '';

                // 5. 简介 (Synopsis)
                const descEl = document.querySelector('.detail-bottom > div:first-child, .synopsis, .description, .book-intro, .intro-content');
                if (descEl) result.description = descEl.innerText.trim();
                else {
                    const sections = Array.from(document.querySelectorAll('h2, h3'));
                    const synopHeader = sections.find(h => h.innerText.toLowerCase().includes('synopsis') || h.innerText.toLowerCase().includes('introduction'));
                    if (synopHeader && synopHeader.nextElementSibling) {
                        result.description = synopHeader.nextElementSibling.innerText.trim();
                    }
                }

                // 6. 标签 (Tags)
                const tagEls = document.querySelectorAll('.tag-list');
                tagEls.forEach(el => {
                    const t = el.innerText.trim();
                    if (t && !result.tags.includes(t)) result.tags.push(t);
                });

                // 7. 出版日期 (Heuristic)
                const allText = document.body.innerText;
                const pubMatch = allText.match(/(?:Updated|Published|Released) on\s*[:：]?\s*([A-Z][a-z]+\s+\d{1,2},\s+\d{4})/i) || 
                                allText.match(/(?:Updated|Published|Released)\s*[:：]\s*(\d{4}-\d{2}-\d{2})/i);
                if (pubMatch) result.publication_date = pubMatch[1].trim();

                return result;
            }""")
            
            if not book_data_js.get('title'):
                logger.warning(f"  ⚠️  无法提取标题，跳过此书籍")
                return None
            
            # 构建完整的书籍数据
            external_id = self._extract_book_id(book_url)
            
            # 优先从 API 捕获的字典中获取作者
            author = book_data_js.get('author')
            if (not author or author.lower() == 'unknown') and external_id in self.captured_authors:
                author = self.captured_authors[external_id]
                logger.info(f"    🖋️  通过 API 缓存补全作者: {author}")

            book_data = {
                "platform": "joyread",
                "external_id": external_id,
                "category": category_name or book_data_js.get('category', 'Unknown'),
                "title": book_data_js.get('title', ''),
                "author": author or 'Unknown',
                "cover_url": book_data_js.get('cover_url', ''),
                "book_url": book_url,
                "reads": book_data_js.get('reads', 0),
                "chapters": book_data_js.get('chapters', 0),
                "votes": book_data_js.get('votes', 0), # 映射截图中的 Likes
                "rating": book_data_js.get('rating', 0),
                "review_count": book_data_js.get('review_count', 0),
                "description": book_data_js.get('description', ''),
                "original_tags": book_data_js.get('tags', []),
                "standard_tags": TagMatcher.match([
                    book_data_js.get('title', ''),
                    book_data_js.get('description', '')
                ] + book_data_js.get('tags', [])),
                "is_completed": book_data_js.get('is_completed', False),
                "status": "Completed" if book_data_js.get('is_completed', False) else "Ongoing",
                "publication_date": book_data_js.get('publication_date', ''),
                "rank_order": 0
            }
            
            return book_data
            
        except Exception as e:
            logger.error(f"  ❌ 解析详情页失败: {str(e)[:80]}")
            return None

    def _extract_book_id(self, book_url: str) -> str:
        """从URL提取书籍ID (支持 {id}-slug 格式)"""
        # 匹配 URL 中的纯数字部分，通常在最后一部分的开头
        # 例如: https://www.joyread.com/5010-alpha-amarah -> 5010
        match = re.search(r'/(\d+)-', book_url)
        if match:
            return match.group(1)
            
        match = re.search(r'/book/(\d+)', book_url)
        if match:
            return match.group(1)
        
        # 兜底：获取最后一段
        parts = book_url.rstrip('/').split('/')
        return parts[-1] if parts else "unknown"
