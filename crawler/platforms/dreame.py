"""
Dreame 爬虫 - 基于 Playwright 和 __NEXT_DATA__ 解析
支持 Genres 和 Rankings 分类，抓取深度 10 页
"""

import asyncio
import logging
import sys
import os
import re
import json
from datetime import datetime

# 添加项目根目录到路径
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from playwright.async_api import async_playwright
from crawler.utils.db import Database
from crawler.utils.tag_matcher import TagMatcher
from crawler.utils.stealth_utils import StealthUtils
from crawler.config import DREAME_CONFIG

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class DreameCrawler:
    """Dreame 自动化爬虫类"""
    
    def __init__(self, headless=True):
        self.browser = None
        self.context = None
        self.headless = headless
        self.processed_urls = set()
        self.tag_matcher = TagMatcher()

    async def start(self):
        """开始采集任务 (全量)"""
        logger.info("🚀 Dreame 爬虫启动中 (全量)...")
        return await self._run_task(run_genres=True, run_rankings=True)

    async def run_rankings(self):
        """仅运行排行榜同步"""
        logger.info("🏆 启动 Dreame 排行榜专项同步...")
        await self._run_task(run_genres=False, run_rankings=True)

    async def _run_task(self, run_genres=True, run_rankings=True):
        """核心运行逻辑"""
        # 加载标签规则
        self.tag_matcher.load_rules()
        total_count = 0
        
        async with async_playwright() as p:
            # 浏览器初始化
            try:
                self.browser, self.context = await StealthUtils.setup_stealth_context(p, headless=self.headless)
                logger.info("✅ 浏览器上下文初始化成功")
            except Exception as e:
                logger.error(f"❌ 浏览器初始化失败: {e}")
                return
            
            # 1. 处理 Genres
            if run_genres:
                genres = DREAME_CONFIG["categories"].get("genres", {})
                for name, url in genres.items():
                    logger.info(f"📚 处理分类: {name}")
                    total_count += await self.scrape_category(name, url, is_ranking=False, prefix="Genres")
                    await StealthUtils.human_like_delay(3000, 6000)

            # 2. 处理 Rankings
            if run_rankings:
                rankings = DREAME_CONFIG["categories"].get("rankings", {})
                for name, url in rankings.items():
                    logger.info(f"🏆 处理榜单: {name}")
                    total_count += await self.scrape_category(name, url, is_ranking=True, prefix="Rankings")
                    await StealthUtils.human_like_delay(3000, 6000)

            if self.browser: await self.browser.close()
            logger.info(f"✅ Dreame 任务处理完成，共处理 {total_count} 本书籍")
            return total_count

    async def scrape_category(self, category_name, url, is_ranking=False, prefix=""):
        """爬取单个分类/榜单"""
        full_category = f"{prefix}-{category_name}" if prefix else category_name
        logger.info(f"📚 处理分类: {full_category}")
        page = await self.context.new_page()
        # 如果是榜单，抓取前 3 页以获取前 30 本
        max_pages = 3 if is_ranking else DREAME_CONFIG["max_pages"]
        total_books = 0
        rank_cursor = 1
        
        try:
            for current_page in range(1, max_pages + 1):
                # 构造分页 URL，确保不产生 ?page=2?page=3
                base_url = url.split('?')[0]
                current_url = f"{base_url}?page={current_page}" if current_page > 1 else base_url
                
                logger.info(f"  🔗 正在访问 [第 {current_page} 页]: {current_url}")
                
                # 网络重试机制 (应对 net::ERR_NETWORK_CHANGED)
                for retry in range(3):
                    try:
                        await page.goto(current_url, wait_until="domcontentloaded", timeout=60000)
                        break
                    except Exception as e:
                        if retry == 2: raise e
                        logger.warning(f"  ⚠️ 网络波动，正在进行第 {retry+1} 次重试...")
                        await asyncio.sleep(2)

                # 滚动页面以触发懒加载
                if is_ranking:
                    logger.info("  📜 正在滚动页面以触发内容加载...")
                    await page.evaluate("""async () => {
                        for (let i = 0; i < 4; i++) {
                            window.scrollBy(0, window.innerHeight);
                            await new Promise(resolve => setTimeout(resolve, 800));
                        }
                    }""")
                
                await StealthUtils.human_like_delay(2000, 4000)
                
                # 不同页面类型使用不同提取策略
                if is_ranking:
                    # 榜单页：优先从 DOM 提取以保证 1:1 排名还原
                    page_data = await page.evaluate("""(args) => {
                        const { currentPage, offset } = args;
                        const results = [];
                        const items = document.querySelectorAll('div[class*="RankItem_ranking-book-content"]');
                        if (items.length === 0) return null; 
                        
                        items.forEach((el, index) => {
                            const container = el.closest('div[class*="RankItem_ranking-list-item"]');
                            const rankEl = container ? container.querySelector('div[class*="RankItem_ranking-book-num"] span') : null;
                            const titleEl = el.querySelector('[class*="RankItem_book-name"]');
                            const linkEl = el.querySelector('a[href^="/story/"]');
                            const authorEl = el.querySelector('[class*="RankItem_book-author"]');
                            
                            // 提取统计数据 (Reads, Chapters, Rating, Review Count)
                            const dataItems = Array.from(el.querySelectorAll('[class*="story_data-item"]'));
                            let reads = 0, chapters = 0, rating = 0, review_count = 0;
                            
                            dataItems.forEach(item => {
                                const text = item.innerText.toLowerCase();
                                const valStr = item.querySelector('[class*="story_data-num"]')?.innerText || '0';
                                const val = parseFloat(valStr.replace(/[kmb]/g, '').replace(/,/g, '')) * 
                                            (valStr.toLowerCase().includes('k') ? 1000 : 
                                             valStr.toLowerCase().includes('m') ? 1000000 : 1);
                                
                                if (text.includes('read') || text.includes('view')) reads = Math.floor(val);
                                else if (text.includes('chap')) chapters = Math.floor(val);
                                else if (text.includes('score') || text.includes('rate') || item.querySelector('.star')) rating = parseFloat(valStr);
                                else if (text.includes('comment') || text.includes('review') || text.includes('follow')) review_count = Math.floor(val);
                            });

                            if (titleEl && linkEl) {
                                results.push({
                                    id: linkEl.href.match(/story\\/(\\d+)/)?.[1] || '',
                                    url: linkEl.href,
                                    title: titleEl.innerText.trim(),
                                    author: authorEl ? authorEl.innerText.trim() : 'Unknown',
                                    reads: reads,
                                    chapters: chapters,
                                    review_count: review_count,
                                    rating: rating,
                                    cover_url: (() => {
                                        const img = el.querySelector('img');
                                        if (!img) return '';
                                        const src = img.getAttribute('src') || '';
                                        const dataSrc = img.getAttribute('data-src') || img.getAttribute('srcset') || '';
                                        if (src.toLowerCase().endsWith('.svg') || src.includes('placeholder')) {
                                            return dataSrc || src;
                                        }
                                        return src || dataSrc;
                                    })(),
                                    rank_order: rankEl ? parseInt(rankEl.innerText) : (offset + index)
                                });
                            }
                        });
                        return results;
                    }""", {"currentPage": current_page, "offset": rank_cursor})
                else:
                    # Genres 分类页：继续使用 __NEXT_DATA__
                    page_data = await page.evaluate("""() => {
                        try {
                            const nextData = JSON.parse(document.getElementById('__NEXT_DATA__').innerHTML);
                            const list = nextData.props.pageProps.genreData?.list || 
                                         nextData.props.pageProps.rankingData?.list || 
                                         nextData.props.pageProps.info?.list ||
                                         nextData.props.pageProps.data?.list || [];
                            return list.map(item => {
                                const title = item.book_name || item.name || '';
                                const slug = title.toLowerCase().replace(/[^a-z0-9]/g, '-');
                                return {
                                    id: item.id?.toString(),
                                    url: `https://www.dreame.com/story/${item.id}-${slug}.html`,
                                    title: title,
                                    author: item.author_name || item.author || 'Unknown',
                                    reads: item.read_num || item.readCount || 0,
                                    cover_url: item.cover_url || item.cover || '',
                                    chapters: item.chapter_num || item.chapters || 0,
                                    rating: item.score || item.rating || 0,
                                    review_count: item.follow_num || item.followCount || item.commentCount || item.comment_count || 0,
                                    description: item.descr || item.description || '',
                                    tags: (item.tag || item.tags || []).map(t => t.name || t),
                                    publication_date: item.create_time || item.createdAt || '',
                                    status: item.status,
                                    word_count: item.word_num || item.wordCount || 0
                                };
                            });
                        } catch (e) { return null; }
                    }""")

                # 榜单页回退机制：如果 DOM 提取失败，或者关键字段（如封面）漏抓了，则尝试 __NEXT_DATA__
                if is_ranking and (page_data is None or any(not b.get('cover_url') or '.svg' in b.get('cover_url', '') for b in page_data)):
                    logger.warning(f"  ⚠️ 第 {current_page} 页 DOM 提取失败，尝试 __NEXT_DATA__ 回退")
                    page_data = await page.evaluate("""(args) => {
                        const { currentPage, offset } = args;
                        try {
                            const nextData = JSON.parse(document.getElementById('__NEXT_DATA__').innerHTML);
                            const list = nextData.props.pageProps.genreData?.list || 
                                         nextData.props.pageProps.rankingData?.list || 
                                         nextData.props.pageProps.info?.list ||
                                         nextData.props.pageProps.data?.list || [];
                            return list.map((item, index) => {
                                const title = item.book_name || item.name || '';
                                const slug = title.toLowerCase().replace(/[^a-z0-9]/g, '-');
                                return {
                                    id: item.id?.toString(),
                                    url: `https://www.dreame.com/story/${item.id}-${slug}.html`,
                                    title: title,
                                    author: item.author_name || item.author || 'Unknown',
                                    reads: item.read_num || item.readCount || 0,
                                    cover_url: item.cover_url || item.cover || '',
                                    chapters: item.chapter_num || item.chapters || 0,
                                    rating: item.score || item.rating || 0,
                                    review_count: item.follow_num || item.followCount || item.commentCount || item.comment_count || 0,
                                    description: item.descr || item.description || '',
                                    tags: (item.tag || item.tags || []).map(t => t.name || t),
                                    publication_date: item.create_time || item.createdAt || '',
                                    status: item.status,
                                    rank_order: offset + index
                                };
                            });
                        } catch (e) { return null; }
                    }""", {"currentPage": current_page, "offset": rank_cursor})

                if page_data is None:
                    logger.error(f"  ❌ 第 {current_page} 页提取失败")
                    break

                if not page_data:
                    logger.warning(f"  ⚠️ 第 {current_page} 页未找到任何书籍项")
                    break
                    
                if is_ranking:
                    # 获取当前已经爬取的数量，以便截断本页数据，确保总数不超过 30
                    remaining = 30 - total_books
                    if remaining <= 0:
                        break
                    page_data = page_data[:remaining]
                    
                    # 在第一页时清理该榜单的旧数据，避免掉出榜单的书籍出现排名重复
                    if current_page == 1:
                        loop = asyncio.get_running_loop()
                        await loop.run_in_executor(None, Database.delete_platform_books, "dreame", full_category)

                logger.info(f"  📊 抓取到 {len(page_data)} 本书籍。数据样例: {page_data[0].get('title')} (Rank: {page_data[0].get('rank_order', 0)})")

                # 详情采集或入库
                concurrency = DREAME_CONFIG["concurrency"]
                for i in range(0, len(page_data), concurrency):
                    batch_items = page_data[i : i + concurrency]
                    tasks = []
                    for idx, item in enumerate(batch_items):
                        # 过滤以 'Best' 开头的小说 (合集或广告项)
                        if item.get('title') and item.get('title').lower().startswith('best'):
                            logger.info(f"  ⏭️ 跳过以 'Best' 开头的内容: {item.get('title')}")
                            continue

                        # 设置排名并递增
                        item_rank = rank_cursor if is_ranking else 0
                        rank_cursor += 1
                        
                        # 封面高清化
                        if item.get('cover_url') and '@' in item['cover_url']:
                            item['cover_url'] = item['cover_url'].split('@')[0]
                            
                        tasks.append(self.scrape_item(item, full_category, item_rank))
                    
                    results = await asyncio.gather(*tasks)
                    valid_results = [r for r in results if r]
                    if valid_results:
                        id_map = Database.bulk_upsert_books(valid_results)
                        total_books += len(id_map)
                        
                        # 如果是排行榜，同步到榜单表
                        if is_ranking:
                            ranking_records = []
                            for r in valid_results:
                                clean_url = r['book_url'].split('?')[0]
                                bid = id_map.get(clean_url)
                                if bid:
                                    ranking_records.append({
                                        "book_id": bid,
                                        "platform": "dreame",
                                        "category": full_category,
                                        "rank_order": r.get("rank_order", 0)
                                    })
                            if ranking_records:
                                Database.bulk_upsert_rankings(ranking_records)
                
                logger.info(f"  ✅ 第 {current_page} 页处理完成，累计入库: {total_books}")
            return total_books
        finally:
            await page.close()

    async def scrape_item(self, item, category_name, rank_order=0):
        """处理单本书籍，必要时进入详情页补全数据"""
        book_url = item['url']
        base_url = book_url.split('?')[0]
        
        # 去重
        if rank_order == 0 and base_url in self.processed_urls:
            return None

        # 检查列表数据是否足够完整 (Dreame 列表 JSON 通常很全，但简介有时会被截断，且 Follow 数可能在某些列表页缺失)
        if not item.get('description') or len(item.get('description', '')) < 100 or not item.get('review_count'):
            detail_data = await self.fetch_detail_data(book_url)
            if detail_data:
                item.update(detail_data)

        if not item.get('title'):
            return None

        self.processed_urls.add(base_url)
        standard_tags = self.tag_matcher.match([item['title'], item.get('description', '')] + (item.get('tags') or []))

        return {
            "platform": "dreame",
            "external_id": item['id'],
            "category": category_name,
            "title": item['title'],
            "author": item['author'] or 'Unknown',
            "cover_url": item['cover_url'],
            "book_url": base_url,
            "reads": int(item.get('reads') or 0),
            "chapters": int(item.get('chapters') or 0),
            "rating": float(item.get('rating') or 0),
            "review_count": int(item.get('review_count') or 0),
            "word_count": int(item.get('wordCount') or item.get('word_count') or 0),
            "publication_date": item.get('publication_date') or '',
            "description": item.get('description') or '',
            "original_tags": item.get('tags') or [],
            "standard_tags": standard_tags,
            "rank_order": rank_order,
            "is_completed": item.get('status') == 1,
            "status": "Completed" if item.get('status') == 1 else "Ongoing"
        }

    async def fetch_detail_data(self, book_url):
        """进入详情页提取完整 JSON 数据"""
        page = await self.context.new_page()
        try:
            # 网络重试机制
            for retry in range(3):
                try:
                    await page.goto(book_url, wait_until="domcontentloaded", timeout=45000)
                    break
                except Exception as e:
                    if retry == 2: return None
                    logger.warning(f"  ⚠️ 详情页网络波动，正在重试 ({retry+1}/3)...")
                    await asyncio.sleep(2)
                    
            return await page.evaluate("""() => {
                try {
                    const nextData = JSON.parse(document.getElementById('__NEXT_DATA__').innerHTML);
                    const novel = nextData.props.pageProps.novelInfo.novel;
                    return {
                        description: novel.descr || novel.description || '',
                        tags: (novel.tag || []).map(t => t.name || t),
                        status: novel.status,
                        wordCount: novel.wordCount || novel.word_num || 0,
                        chapters: novel.chapterNum || novel.chapters || novel.chapter_num || 0,
                        reads: novel.readCount || novel.read_num || 0,
                        review_count: novel.follow_num || novel.followCount || novel.collect_num || novel.comment_num || novel.commentCount || 0,
                        rating: novel.score || novel.rating || 0
                    };
                } catch (e) { return null; }
            }""")
        except Exception as e:
            logger.error(f"❌ Error in fetch_detail_data ({book_url}): {e}")
            return None
        finally: await page.close()



if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--headless", action="store_true", default=True)
    args = parser.parse_args()
    
    crawler = DreameCrawler(headless=args.headless)
    asyncio.run(crawler.start())
