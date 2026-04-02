"""
Wattpad 模拟浏览器 + API 混合爬虫
1. 使用 Playwright 采集列表页 Story ID (绕过 V4 列表接口封锁)
2. 使用 V3 API 批量获取详细元数据 (Author, Votes, Parts, Comments, Date)
"""

import sys
import os
import asyncio
import logging
import random
import re
from datetime import datetime
from playwright.async_api import async_playwright
import aiohttp

# 添加项目根目录到路径
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from crawler.utils.db import Database
from crawler.utils.tag_matcher import TagMatcher
from crawler.utils.stealth_utils import StealthUtils
from crawler.config import WATTPAD_CONFIG

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('wattpad_playwright.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class WattpadCrawler:
    """Wattpad Playwright + API 混合爬虫"""
    
    def __init__(self, headless=True):
        self.db = Database()
        self.tag_matcher = TagMatcher()
        self.headless = headless
        self.api_url_template = "https://www.wattpad.com/api/v3/stories/{id}"
        logger.info(f"🚀 Wattpad 混合爬虫初始化完成 (headless={headless})")
    
    async def run_rankings(self):
        """仅运行排行榜同步"""
        logger.info("🏆 启动 Wattpad 排行榜专项同步...")
        # Wattpad 的特殊逻辑：直接调用核心采集，但限制分类组
        await self.start(run_rankings_only=True)

    async def start(self, run_rankings_only=False):
        """启动爬虫任务"""
        try:
            # 加载标签规则
            if not self.tag_matcher.load_rules():
                logger.error("❌ 无法加载标签规则，爬虫停止")
                return
            
            # 1. 不再进行全局清理旧数据，仅进行增量更新或分类覆盖
            logger.info("🧹 跳过全局数据清理，以备增量或覆盖更新")

            # 2. 启动浏览器
            total_count = 0
            async with async_playwright() as p:
                browser, context = await StealthUtils.setup_stealth_context(p, headless=self.headless)
                page = await context.new_page()
                
                categories_groups = WATTPAD_CONFIG.get("categories", {})
                for group_name, genres in categories_groups.items():
                    # 特殊逻辑：如果是排行榜模式，仅跑 special 组
                    if run_rankings_only and group_name != "special":
                        continue
                        
                    for genre_name, url in genres.items():
                        # 构造完整的分类名称以匹配数据库
                        # 如果是 special 分类则直接使用名称，否则拼接如 "Romance Hot"
                        if group_name == "special":
                            full_name = genre_name
                        else:
                            full_name = f"{genre_name} {group_name.capitalize()}"
                            
                        try:
                            # 采集列表 ID
                            story_ids = await self.scrape_category_ids(page, full_name, url)
                            if not story_ids:
                                logger.warning(f"  ⚠️ 分类 [{full_name}] 未采集到 ID")
                                continue
                            
                            # 获取详情
                            books = await self.fetch_details_batch(story_ids, genre_name, group_name)
                            
                            # 数据入库
                            if books:
                                id_map = Database.bulk_upsert_books(books)
                                count = len(id_map) if isinstance(id_map, dict) else 0
                                total_count += count
                                logger.info(f"  💾 分类[{full_name}]: 成功入库 {count} 本详细数据")
                                
                                # 同步写入 book_rankings 历史记录
                                if isinstance(id_map, dict) and id_map:
                                    ranking_records = []
                                    for book in books:
                                        book_id = id_map.get(book.get("book_url", "").split("?")[0])
                                        if book_id and book.get("rank_order", 0) > 0:
                                            ranking_records.append({
                                                "book_id": book_id,
                                                "platform": "wattpad",
                                                "category": full_name,
                                                "rank_order": book["rank_order"]
                                            })
                                    if ranking_records:
                                        Database.bulk_upsert_rankings(ranking_records)
                                        logger.info(f"  🏆 分类[{full_name}]: 成功写入 {len(ranking_records)} 条排名数据")
                        except Exception as e:
                            logger.error(f"❌ 采集分类 [{full_name}] 失败: {e}", exc_info=True)
                
                await browser.close()
            
            logger.info("="*60)
            logger.info(f"✅ Wattpad 采集任务全部完成，共处理 {total_count} 本书籍")
            logger.info("="*60)
            return total_count
            
        except Exception as e:
            logger.error(f"❌ 爬虫运行异常: {e}", exc_info=True)
            return 0

    async def scrape_category_ids(self, page, category_name, url):
        """抓取列表页，提取 Story ID 和原始顺序"""
        logger.info(f"📚 正在打开分类页: {category_name} -> {url}")
        
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        except:
            await page.goto(url, wait_until="load", timeout=60000)
            
        await asyncio.sleep(3)
        
        is_top_10 = (category_name == "Top 10 in the US")
        
        if is_top_10:
            logger.info("  🎯 启用 Top 10 专属采集策略")
            # 策略 1: 寻找标有 rank 的图片 (这是 US IP 下特有的 Top 10 视图特征)
            try:
                await page.wait_for_selector("img[data-testid='rank']", timeout=15000)
                logger.info("  ✅ 找到 Top 10 的专属 rank 图标结构")
                results = await page.evaluate("""() => {
                    const extracted = [];
                    // 找到所有包含了 rank 等级的 img
                    const rankImgs = document.querySelectorAll('img[data-testid="rank"]');
                    rankImgs.forEach(img => {
                        // 它的最近的 a 标签包裹着链接
                        const link = img.closest('a[href*="/story/"]');
                        if (link) {
                            const match = link.href.match(/\\/story\\/(\\d+)/);
                            if (match) {
                                extracted.push(match[1]);
                            }
                        }
                    });
                    // 去重，保留前 10
                    return Array.from(new Set(extracted)).slice(0, 10);
                }""")
                if results:
                    return results
            except Exception as e:
                logger.warning(f"  ⚠️ Top 10 rank 图片策略失败: {e}，可能没有美国 IP 权限")
                
            return [] # Top10 专属页面拿不到就返回空
            
        # 滚动加载 Hot/New 分类，基于全局坐标去重和排序
        # 以应对懒加载和 DOM 重用机制造成的单页元素不足
        seen_ids = set()
        all_items = []
        
        logger.info(f"  🔄 开始滚动并持续抽取")
        for scroll_round in range(25):
            current_batch = await page.evaluate("""() => {
                const results = [];
                
                // 探测真正的榜单起点
                let startY = 0;
                const firstGridItem = document.querySelector('.HsS0N');
                if (firstGridItem) {
                    startY = firstGridItem.getBoundingClientRect().top + window.scrollY;
                }
                
                // 阈值：容差50px，剔除头部轮播图
                const thresholdY = startY > 100 ? startY - 50 : 0;
                const elements = document.querySelectorAll('a[href*="/story/"]');
                
                elements.forEach(el => {
                    const rect = el.getBoundingClientRect();
                    if (rect.width === 0 || rect.height === 0) return;
                    
                    const y = rect.top + window.scrollY;
                    if (y < thresholdY) return;
                    
                    const href = el.getAttribute('href');
                    if (href) {
                        const match = href.match(/\\/story\\/(\\d+)/);
                        if (match) {
                            results.push({
                                id: match[1],
                                y: y,
                                x: rect.left + window.scrollX
                            });
                        }
                    }
                });
                return results;
            }""")
            
            for item in current_batch:
                sid = item['id']
                if sid not in seen_ids:
                    seen_ids.add(sid)
                    all_items.append(item)
            
            logger.info(f"  🔄 滚动第 {scroll_round + 1} 轮，当前累计去重 story 数: {len(seen_ids)}")
            
            if len(seen_ids) >= 200:
                logger.info(f"  ✅ 已抓满至少 200 项故事")
                break
                
            await page.evaluate("window.scrollBy(0, 1000)")
            await asyncio.sleep(random.uniform(1.0, 2.0))
            
        logger.info(f"  ✅ 页面遍历完成，共抓取到 {len(all_items)} 个独立故事定位信息")
        
        # 全局按提取的绝对物理坐标排序，不受懒加载出库影响
        all_items.sort(key=lambda item: (item['y'], item['x']))
        
        final_ids = []
        final_seen = set()
        for item in all_items:
            sid = item['id']
            if sid not in final_seen:
                final_seen.add(sid)
                final_ids.append(sid)
                if len(final_ids) >= 200:
                    break
        
        return final_ids

    async def fetch_details_batch(self, story_ids, genre_name, group_name):
        """批量获取详情并执行策略化排序 (Hot 原样, New 按阅读数降序)"""
        logger.info(f"  📥 正在获取 {len(story_ids)} 本书的详细元数据...")
        
        # 题材配置阈值
        threshold = WATTPAD_CONFIG.get("thresholds", {}).get(genre_name, 0)
        is_new = group_name == "new"
        full_category_name = f"{genre_name} {group_name.capitalize()}" if group_name != "special" else genre_name
        
        # 设定核心过滤标准 (2024.1.1 之后 & 剔除印度标签)
        FILTER_DATE = datetime(2024, 1, 1)
        BLACK_TAGS = {'india', 'indian', 'wattpadindia', 'hindi'}
        
        # 1. 并发请求详情 (引入信号量控制并发，防止 429/403)
        sem = asyncio.Semaphore(10)
        results_map = {}
        async with aiohttp.ClientSession() as session:
            tasks = [self.fetch_single_story(session, s_id, sem) for s_id in story_ids]
            results = await asyncio.gather(*tasks)
            for res in results:
                if res and str(res.get('id')):
                    results_map[str(res.get('id'))] = res
        
        # 2. 按采集时的原始物理顺序重新组装
        books = []
        for s_id in story_ids:
            data = results_map.get(str(s_id))
            if not data:
                continue
                
            try:
                # --- 核心过滤逻辑 ---
                # A. 时间过滤 (仅限 2024-01-01 之后)
                create_date_str = data.get('createDate', '')
                if create_date_str:
                    try:
                        # Wattpad 日期格式通常为 "2024-03-20T12:00:00Z"
                        create_date = datetime.strptime(create_date_str[:10], "%Y-%m-%d")
                        if create_date < FILTER_DATE:
                            continue
                    except:
                        pass
                
                # B. 类别与标签过滤 (剔除印度标签)
                tags = [t.lower() for t in data.get('tags', [])]
                if any(bt in tags for bt in BLACK_TAGS):
                    continue
                
                # C. 阅读量阈值过滤
                reads = data.get('readCount', 0)
                if is_new and reads < threshold:
                    continue
                    
                book_data = {
                    'platform': 'wattpad',
                    'external_id': str(data.get('id', '')),
                    'title': data.get('title', '').strip(),
                    'author': data.get('user', {}).get('name', 'Unknown'),
                    'book_url': data.get('url', f"https://www.wattpad.com/story/{data.get('id')}"),
                    'cover_url': data.get('cover', ''),
                    'reads': reads,
                    'votes': data.get('voteCount', 0),
                    'chapters': data.get('numParts', 0),
                    'review_count': data.get('commentCount', 0),
                    'rating': 0.0,
                    'status': 'Completed' if data.get('completed') else 'Ongoing',
                    'description': data.get('description', ''),
                    'publication_date': data.get('createDate', ''),
                    'original_tags': data.get('tags', []),
                    'standard_tags': self.tag_matcher.match([data.get('title', '')] + data.get('tags', [])),
                    'category': full_category_name,
                    'rank_order': 0 # 临时占位，稍后如果是 Hot 则直接赋值
                }
                books.append(book_data)
            except Exception as e:
                logger.warning(f"解析详情失败: {e}")

        # 3. 策略化全量排序权重处理
        if is_new:
            # NEW 分类: 阅读数 (Reads) 降序
            books.sort(key=lambda x: x['reads'], reverse=True)
            logger.info(f"  🔥 NEW 榜单通过 Reads [降序] 对 {len(books)} 本书进行了强制重排")
        else:
            # HOT 榜单: 保持采集时的原样顺序 (即 story_ids 里的顺序)
            # 由于上面循环已经是按 story_ids 顺序 append 的，此处仅需标记 rank 即可
            logger.info(f"  🚀 HOT 榜单已成功复刻官网原始热度次序")

        # 4. 最终分发 rank_order 编码
        for i, b in enumerate(books):
            b['rank_order'] = i + 1
                
        return books

                
        return books

    async def fetch_single_story(self, session, story_id):
        """获取单本书的详情数据 (V3 API)"""
        url = self.api_url_template.format(id=story_id)
        # 增加随机微小延迟，降低 API 压力频率
        await asyncio.sleep(random.uniform(0.1, 0.3))
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
        }
        try:
            async with session.get(url, headers=headers, timeout=10) as resp:
                if resp.status == 200:
                    return await resp.json()
                return None
        except:
            return None

if __name__ == "__main__":
    crawler = WattpadCrawler(headless=True)
    asyncio.run(crawler.start())
