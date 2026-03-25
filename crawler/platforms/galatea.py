"""
Galatea 爬虫 - 针对 galatea.com 的 Next.js 结构优化版
"""

import asyncio
import logging
import sys
import os
import re
from datetime import datetime
from playwright.async_api import async_playwright

# 将项目根目录添加到路径
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from crawler.utils.db import Database
from crawler.utils.tag_matcher import TagMatcher
from crawler.utils.stealth_utils import StealthUtils, CookieManager
from crawler.config import GALATEA_CONFIG

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 从配置中读取
CATEGORIES = GALATEA_CONFIG["categories"]
MAX_CONCURRENT_DETAILS = GALATEA_CONFIG["concurrency"]

class GalateaCrawler:
    """Galatea 自动化爬虫类"""
    
    def __init__(self):
        self.browser = None
        self.context = None
        self.processed_urls = set()
        self.cookie_manager = CookieManager()

    async def run_rankings(self):
        """仅运行排行榜同步 (Galatea 当前全量即榜单)"""
        await self.start()

    async def start(self):
        """开始采集任务"""
        logger.info("🚀 Galatea 爬虫启动中...")
        total_saved = 0
        async with async_playwright() as p:
            # 浏览器初始化
            self.browser, self.context = await StealthUtils.setup_stealth_context(p, headless=True, use_real_chrome=False)
            
            # 尝试加载 Cookie (如果以后需要登录)
            await self.cookie_manager.load_cookies(self.context, "galatea")
            
            TagMatcher.load_rules()

            for category_name, url in CATEGORIES.items():
                logger.info(f"📚 处理关键词: {category_name}")
                total_saved += await self.scrape_category(category_name, url)
                await StealthUtils.human_like_delay(3000, 6000)

            if self.browser: await self.browser.close()
            logger.info(f"✅ Galatea 爬虫任务全部完成，共处理 {total_saved} 本书籍")
            return total_saved

    async def scrape_category(self, category_name, url):
        """抓取分类列表页"""
        page = await self.context.new_page()
        try:
            # Galatea 使用客户端渲染，需等待网络空闲并预留渲染时间
            await page.goto(url, wait_until="networkidle", timeout=60000)
            await asyncio.sleep(5)
            await StealthUtils.bypass_cloudflare_challenge(page)
            
            # 多次滚动以确保加载所有书籍（Galatea 分类通常包含 10-20 本书）
            for _ in range(3):
                await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                await asyncio.sleep(2)
            
            # 提取所有书籍链接 (修正 URL 模式: 从 /en/s/ 变更为 /en/story/)
            book_links = await page.evaluate("""() => {
                const links = Array.from(document.querySelectorAll('a[href*="/en/story/"]'));
                return [...new Set(links.map(a => a.href))];
            }""")
            
            logger.info(f"📖 发现 {len(book_links)} 本书籍")
            
            if book_links:
                # 传入 enumerate 序号作为排名依据
                return await self.scrape_details_concurrently(list(enumerate(book_links, start=1)), category_name)
            return 0

        except Exception as e:
            logger.error(f"❌ 抓取分类 {category_name} 失败: {e}")
            return 0
        finally:
            await page.close()

    async def scrape_details_concurrently(self, indexed_book_urls, category_name):
        """并发采集详情"""
        sem = asyncio.Semaphore(MAX_CONCURRENT_DETAILS)
        batch_data = []
        
        async def scrape_one(rank, url):
            if url in self.processed_urls: return
            async with sem:
                res = await self.scrape_detail(url, category_name, rank)
                if res: 
                    batch_data.append(res)
                    self.processed_urls.add(url)
        
        await asyncio.gather(*[scrape_one(rank, u) for rank, u in indexed_book_urls])
        
        if batch_data:
            loop = asyncio.get_running_loop()
            id_map = await loop.run_in_executor(None, Database.bulk_upsert_books, batch_data)
            logger.info(f"✅ 已保存 {len(batch_data)} 本书籍到数据库")
            
            # 同步写入 book_rankings 历史记录（基于列表序号）
            if isinstance(id_map, dict) and id_map:
                ranking_records = []
                for book in batch_data:
                    book_id = id_map.get(book.get("book_url", "").split("?")[0])
                    if book_id and book.get("rank_order", 0) > 0:
                        ranking_records.append({
                            "book_id": book_id,
                            "platform": "galatea",
                            "category": category_name,
                            "rank_order": book["rank_order"]
                        })
                if ranking_records:
                    await loop.run_in_executor(None, Database.bulk_upsert_rankings, ranking_records)
                    logger.info(f"🏆 已写入 {len(ranking_records)} 条排名数据到 book_rankings ({category_name})")
            
            return len(batch_data)
        return 0

    async def scrape_detail(self, book_url, category_name, rank_order=0):
        """解析书籍详情页"""
        page = await self.context.new_page()
        try:
            # 详情页加载较慢，增加超时时间到 60s，并使用 networkidle
            await page.goto(book_url, wait_until="networkidle", timeout=60000)
            await asyncio.sleep(3)
            
            # 执行解析脚本
            data = await page.evaluate("""() => {
                const labels = Array.from(document.querySelectorAll('div, span, p'));
                const title = document.querySelector('h1')?.innerText?.trim() || '';
                
                // 更精准的作者选择器
                const authorLabel = labels.find(el => el.innerText?.trim().toUpperCase() === 'AUTHOR');
                const author = authorLabel ? authorLabel.nextElementSibling?.innerText?.trim() : (document.querySelector('a[href*="/en/a/"]')?.innerText?.trim() || '');
                
                // 查找 Reads 和 Chapters
                let readsStr = '0';
                let chaptersStr = '0';
                
                // 更精准的选择器：查找标签为 READS/CHAPTERS 的元素
                
                const readsLabel = labels.find(el => el.innerText?.trim().toUpperCase() === 'READS');
                if (readsLabel) {
                    readsStr = readsLabel.nextElementSibling?.innerText?.trim() || '0';
                }
                
                const chaptersLabel = labels.find(el => el.innerText?.trim().toUpperCase() === 'CHAPTERS');
                if (chaptersLabel) {
                    chaptersStr = chaptersLabel.nextElementSibling?.innerText?.trim() || '0';
                }

                // 改进封面选择：优先从 header 区域的主图中提取
                let cover = '';
                const mainImg = document.querySelector('header img.object-cover');
                if (mainImg && mainImg.src) {
                    const src = mainImg.src;
                    // 如果是 Next.js 优化后的 URL，提取原始地址
                    if (src.includes('url=')) {
                        const urlParams = new URLSearchParams(src.split('?')[1]);
                        cover = urlParams.get('url') || src;
                    } else {
                        cover = src;
                    }
                }
                
                if (!cover) {
                    // 兜底策略：查找包含 story/cover 的图片
                    const fallbackImg = Array.from(document.querySelectorAll('img')).find(img => 
                        img.src && (img.src.includes('story/cover') || img.src.includes('getgalatea.com/uploads'))
                    );
                    if (fallbackImg) {
                        const src = fallbackImg.src;
                        if (src.includes('url=')) {
                            const urlParams = new URLSearchParams(src.split('?')[1]);
                            cover = urlParams.get('url') || src;
                        } else {
                            cover = src;
                        }
                    }
                }
                
                // 标签
                const tagEls = Array.from(document.querySelectorAll('a[href*="/en/c/"]'));
                const tags = tagEls.map(el => el.innerText.trim()).filter(t => t && !t.includes('Categories') && t.length < 30);
                
                // 精准提取简介：直接锁定 div.space-y-6 > div.whitespace-pre-wrap 结构
                let descParts = [];
                
                // 方法1：通过 Summary 按钮定位关联的 space-y-6 容器
                const summaryTab = Array.from(document.querySelectorAll('button')).find(btn => btn.innerText.includes('Summary'));
                let summaryContainer = null;
                if (summaryTab) {
                    const parentContainer = summaryTab.closest('div').parentElement;
                    summaryContainer = parentContainer.querySelector('.space-y-6');
                }
                
                // 方法2：如果方法1失败，直接在页面中查找
                if (!summaryContainer) {
                    summaryContainer = document.querySelector('.space-y-6');
                }
                
                if (summaryContainer) {
                    // 只取 space-y-6 的直接子元素 .whitespace-pre-wrap
                    const wraps = Array.from(summaryContainer.querySelectorAll(':scope > .whitespace-pre-wrap'));
                    descParts = wraps.map(el => el.innerText?.trim()).filter(t => t && t.length > 0);
                }
                
                // 相似书籍
                const similarSection = Array.from(document.querySelectorAll('h2, h3')).find(h => h.innerText.includes('SIMILAR BOOKS'));
                const recs = [];
                if (similarSection) {
                    const container = similarSection.nextElementSibling;
                    const recLinks = Array.from(container.querySelectorAll('a[href*="/en/story/"]'));
                    recLinks.forEach(link => {
                        const recTitle = link.querySelector('h3, h4, div')?.innerText?.trim() || '';
                        const recCover = link.querySelector('img')?.src || '';
                        if (link.href && recTitle) {
                            recs.push({ title: recTitle, cover: recCover, url: link.href });
                        }
                    });
                }
                
                // 年龄限制
                const ageText = document.body.innerText.match(/Age Rating:?\\s*([0-9+]+)/i)?.[1] || '';

                // 评分 (Galatea 显示星级评分，通常在带 aria-label 的 span 中)
                let ratingStr = '0';
                const ratingEl = document.querySelector('[aria-label*="star"], [aria-label*="rating"], [class*="rating"] span, [class*="star"] span');
                if (ratingEl) {
                    const ratingMatch = (ratingEl.getAttribute('aria-label') || ratingEl.innerText || '').match(/([0-9.]+)/);
                    if (ratingMatch) ratingStr = ratingMatch[1];
                }
                // 兜底：从 __NEXT_DATA__ 获取 rating
                let reviewCountStr = '0';

                // 尝试从 Next.js JSON 数据中提取发布日期、评分和评论数
                let publishDate = '';
                try {
                    const nextData = JSON.parse(document.getElementById('__NEXT_DATA__')?.innerText || '{}');
                    const story = nextData.props?.pageProps?.story || {};
                    if (story.created_at) {
                        publishDate = story.created_at.split('T')[0];
                    } else if (story.published_at) {
                        publishDate = story.published_at.split('T')[0];
                    }
                    // 从 API 数据中获取评分和评论数
                    if (story.rating || story.average_rating) {
                        ratingStr = String(story.rating || story.average_rating || 0);
                    }
                    if (story.review_count || story.reviews_count || story.comment_count) {
                        reviewCountStr = String(story.review_count || story.reviews_count || story.comment_count || 0);
                    }
                    const storyId = String(nextData.props?.pageProps?.story?.id || '');
                    return { title, author, cover, readsStr, chaptersStr, tags, descParts, recs, ageText, publishDate, ratingStr, reviewCountStr, storyId };
                } catch (e) {
                    // 如果解析失败，依然返回已解析的 DOM 数据
                    return { title, author, cover, readsStr, chaptersStr, tags, descParts, recs, ageText, publishDate, ratingStr, reviewCountStr, storyId: '', err: e.message };
                }
            }""")
            
            if not data['title']: return None

            # 外部 ID (使用从 __NEXT_DATA__ 提取的 id, fallback 为 url 中的 slug)
            external_id = data.get('storyId')
            if not external_id:
                # 增强空值校验
                if book_url and '/' in book_url:
                    external_id = book_url.split('/')[-1]
                else:
                    external_id = 'unknown'

            # 转换数值
            reads = 0
            # 移除所有非数字、非K/M符号的字符 (如 🔥)
            r_str = re.sub(r'[^0-9KM.]', '', data['readsStr'].upper())
            
            try:
                if 'M' in r_str:
                    reads = int(float(r_str.replace('M', '')) * 1000000)
                elif 'K' in r_str:
                    reads = int(float(r_str.replace('K', '')) * 1000)
                else:
                    reads = int(float(r_str) if r_str else 0)
            except ValueError:
                reads = 0
            
            try:
                # 同样处理章节数，移除可能存在的非数字字符
                c_str = re.sub(r'[^0-9]', '', str(data['chaptersStr']))
                chapters = int(c_str) if c_str else 0
            except ValueError:
                chapters = 0

            # 转换评分
            try:
                rating = float(data.get('ratingStr', '0') or 0)
            except (ValueError, TypeError):
                rating = 0.0

            # 转换评论数
            try:
                review_count = int(re.sub(r'[^0-9]', '', str(data.get('reviewCountStr', '0'))) or 0)
            except (ValueError, TypeError):
                review_count = 0

            return {
                "platform": "galatea",
                "external_id": external_id,
                "category": category_name,
                "title": data['title'],
                "author": data['author'],
                "cover_url": data['cover'],
                "book_url": book_url,
                "reads": reads,
                "chapters": chapters,
                "rating": rating,
                "review_count": review_count,
                "publication_date": data.get('publishDate') or '',
                "description": '\n\n'.join(data.get('descParts', [])),
                "status": "Ongoing",  # Galatea 全为连载/未知，统一标 Ongoing
                "original_tags": data['tags'],
                "recommendations": data['recs'],
                "standard_tags": TagMatcher.match([data['title'], '\n\n'.join(data.get('descParts', []))] + data['tags']),
                "is_completed": False,
                "rank_order": rank_order,
            }
        except Exception as e:
            logger.warning(f"⚠️ 解析详情页 {book_url} 出错: {e}")
            return None
        finally:
            await page.close()

if __name__ == "__main__":
    crawler = GalateaCrawler()
    asyncio.run(crawler.start())
