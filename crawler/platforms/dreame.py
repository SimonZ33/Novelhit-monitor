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
        """开始采集任务"""
        logger.info("🚀 Dreame 爬虫启动中...")
        
        # 加载标签规则
        self.tag_matcher.load_rules()
        logger.info("✅ 标签规则加载完成")
        
        async with async_playwright() as p:
            logger.info("🌐 正在初始化浏览器...")
            # 浏览器初始化
            try:
                self.browser, self.context = await StealthUtils.setup_stealth_context(p, headless=self.headless)
                logger.info("✅ 浏览器上下文初始化成功")
            except Exception as e:
                logger.error(f"❌ 浏览器初始化失败: {e}")
                return
            
            # 处理 Genres
            genres = DREAME_CONFIG["categories"].get("genres", {})
            for name, url in genres.items():
                logger.info(f"📚 处理分类: {name}")
                await self.scrape_category(name, url, is_ranking=False, prefix="Genres")
                await StealthUtils.human_like_delay(3000, 6000)

            # 处理 Rankings
            rankings = DREAME_CONFIG["categories"].get("rankings", {})
            if rankings:
                # logger.info("🏆 开始清除旧榜单数据，为覆盖更新做准备...")
                # self._delete_old_rankings()
                
                for name, url in rankings.items():
                    logger.info(f"🏆 处理榜单: {name}")
                    await self.scrape_category(name, url, is_ranking=True, prefix="Rankings")
                    await StealthUtils.human_like_delay(3000, 6000)

            if self.browser: await self.browser.close()
            logger.info("✅ Dreame 爬虫任务全部完成")

    async def scrape_category(self, category_name, url, is_ranking=False, prefix=""):
        """爬取单个分类/榜单"""
        full_category = f"{prefix}-{category_name}" if prefix else category_name
        logger.info(f"📚 处理分类: {full_category}")
        page = await self.context.new_page()
        max_pages = DREAME_CONFIG["max_pages"]
        total_books = 0
        
        try:
            for current_page in range(1, max_pages + 1):
                # 构造分页 URL，确保不产生 ?page=2?page=3
                base_url = url.split('?')[0]
                current_url = f"{base_url}?page={current_page}" if current_page > 1 else base_url
                
                logger.info(f"  🔗 正在访问 [第 {current_page} 页]: {current_url}")
                await page.goto(current_url, wait_until="domcontentloaded", timeout=60000)
                await StealthUtils.human_like_delay(2000, 4000)
                
                # 不同页面类型使用不同提取策略
                if is_ranking:
                    # 榜单页：优先从 DOM 提取以保证 1:1 排名还原
                    page_data = await page.evaluate("""() => {
                        const results = [];
                        // 选择器：匹配包含 ranking-book-content 的容器
                        const items = document.querySelectorAll('div[class*="RankItem_ranking-book-content"]');
                        if (items.length === 0) return null; 
                        
                        items.forEach((el, index) => {
                            // 查找排名: 用户提供的 .RankItem_ranking-book-num__vf235 及其 span
                            const container = el.closest('div[class*="RankItem_ranking-list-item"]');
                            const rankEl = container ? container.querySelector('div[class*="RankItem_ranking-book-num"] span') : null;
                            const titleEl = el.querySelector('[class*="RankItem_book-name"]');
                            const linkEl = el.querySelector('a[href^="/story/"]');
                            const authorEl = el.querySelector('[class*="RankItem_book-author"]');
                            
                            if (titleEl && linkEl) {
                                results.push({
                                    id: linkEl.href.match(/story\\/(\\d+)/)?.[1] || '',
                                    url: linkEl.href,
                                    title: titleEl.innerText.trim(),
                                    author: authorEl ? authorEl.innerText.trim() : 'Unknown',
                                    cover_url: el.querySelector('img')?.src || '',
                                    rank_order: rankEl ? parseInt(rankEl.innerText) : (index + 1)
                                });
                            }
                        });
                        return results;
                    }""")
                else:
                    # Genres 分类页：继续使用 __NEXT_DATA__ (更全)
                    page_data = await page.evaluate("""() => {
                        try {
                            const nextData = JSON.parse(document.getElementById('__NEXT_DATA__').innerHTML);
                            const list = nextData.props.pageProps.genreData?.list || 
                                         nextData.props.pageProps.rankingData?.list || 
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
                                    review_count: item.score_count || item.review_count || 0,
                                    description: item.descr || item.description || '',
                                    tags: (item.tag || item.tags || []).map(t => t.name || t),
                                    publication_date: item.create_time || item.createdAt || ''
                                };
                            });
                        } catch (e) { return null; }
                    }""")
                
                if page_data is None:
                    # 如果是榜单页且 DOM 失败，尝试 __NEXT_DATA__ 回退
                    if is_ranking:
                         logger.warning(f"  ⚠️ 第 {current_page} 页 DOM 提取失败，尝试 __NEXT_DATA__ 回退")
                         page_data = await page.evaluate("""() => {
                            try {
                                const nextData = JSON.parse(document.getElementById('__NEXT_DATA__').innerHTML);
                                const list = nextData.props.pageProps.genreData?.list || 
                                             nextData.props.pageProps.rankingData?.list || 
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
                                        review_count: item.score_count || item.review_count || 0,
                                        description: item.descr || item.description || '',
                                        tags: (item.tag || item.tags || []).map(t => t.name || t),
                                        publication_date: item.create_time || item.createdAt || ''
                                    };
                                });
                            } catch (e) { return null; }
                        }""")
                         if page_data is None:
                             logger.error(f"  ❌ 第 {current_page} 页 __NEXT_DATA__ 回退提取也失败")
                             break
                    else:
                        logger.error(f"  ❌ 第 {current_page} 页数据提取严重错误")
                        break

                if not page_data:
                    logger.warning(f"  ⚠️ 第 {current_page} 页未找到任何书籍项")
                    break

                logger.info(f"  📊 抓取到 {len(page_data)} 本书籍。数据样例: {page_data[0].get('title')} (Rank: {page_data[0].get('rank_order', 0)})")

                # 详情采集或入库
                concurrency = DREAME_CONFIG["concurrency"]
                for i in range(0, len(page_data), concurrency):
                    batch_items = page_data[i : i + concurrency]
                    tasks = []
                    for idx, item in enumerate(batch_items):
                        # 如果是榜单页且有抓取到排名，优先使用；否则计算排名
                        item_rank = item.get('rank_order') or ((current_page - 1) * len(page_data) + i + idx + 1 if is_ranking else 0)
                        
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
                
        finally:
            await page.close()

    async def scrape_item(self, item, category_name, rank_order=0):
        """处理单本书籍，必要时进入详情页补全数据"""
        book_url = item['url']
        base_url = book_url.split('?')[0]
        
        # 去重
        if rank_order == 0 and base_url in self.processed_urls:
            return None

        # 检查列表数据是否足够完整 (Dreame 列表 JSON 通常很全，但简介有时会被截断)
        if not item.get('description') or len(item.get('description', '')) < 100:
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
            "publication_date": item.get('publication_date') or '',
            "description": item.get('description') or '',
            "original_tags": item.get('tags') or [],
            "standard_tags": standard_tags,
            "rank_order": rank_order,
            "is_completed": True,
            "status": "Completed"
        }

    async def fetch_detail_data(self, book_url):
        """进入详情页提取完整 JSON 数据"""
        page = await self.context.new_page()
        try:
            await page.goto(book_url, wait_until="domcontentloaded", timeout=45000)
            return await page.evaluate("""() => {
                try {
                    const nextData = JSON.parse(document.getElementById('__NEXT_DATA__').innerHTML);
                    const novel = nextData.props.pageProps.novelInfo.novel;
                    return {
                        description: novel.descr || '',
                        tags: (novel.tag || []).map(t => t.name)
                    };
                } catch (e) { return null; }
            }""")
        except: return None
        finally: await page.close()

    def _delete_old_rankings(self):
        """删除所有旧的 Dreame 榜单数据（覆盖更新）"""
        try:
            with Database.get_pool().connection() as conn:
                with conn.cursor() as cur:
                    # 删除所有 dreame 平台的 Rankings- 前缀分类数据
                    cur.execute(
                        "DELETE FROM books WHERE platform = %s AND category LIKE %s",
                        ("dreame", "Rankings-%")
                    )
                    logger.info(f"  ✅ 已清除旧的 Dreame 榜单数据 (Rankings-*)")
        except Exception as e:
            logger.warning(f"  ⚠️ 清除旧数据失败: {str(e)[:60]}")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--headless", action="store_true", default=True)
    args = parser.parse_args()
    
    crawler = DreameCrawler(headless=args.headless)
    asyncio.run(crawler.start())
