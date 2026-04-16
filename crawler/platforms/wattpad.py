"""
Wattpad 模拟浏览器 + API 混合爬虫 (基类标准版)
1. 使用 Browser 采集列表页 Story ID
2. 使用 V3 API 批量获取元数据
"""

import asyncio
import logging
import sys
import os
import re
import random
import aiohttp
from datetime import datetime

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode

# 将项目根目录添加到路径
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from crawler.utils.db import Database
from crawler.utils.tag_matcher import TagMatcher
from crawler.utils.stealth_utils import StealthUtils
from crawler.config import WATTPAD_CONFIG, BROWSER_CONFIG, CRAWLER_CONFIG
from crawler.platforms.base import BaseCrawler

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class WattpadCrawler(BaseCrawler):
    """Wattpad 混合爬虫 - 继承自 BaseCrawler"""
    platform = "wattpad"
    
    def __init__(self):
        super().__init__()
        self.api_url_template = "https://www.wattpad.com/api/v3/stories/{id}"
        self.filter_date = datetime(2023, 1, 1) # 放宽日期限制
        self.black_tags = {'india', 'indian', 'wattpadindia', 'hindi'}
        self.batch_size = CRAWLER_CONFIG.get("batch_size", 10)
        self.session_reboot_limit = CRAWLER_CONFIG.get("session_reboot_limit", 15)

    async def run(self, run_rankings_only=False) -> int:
        """核心运行入口 - 适配递归分类组"""
        logger.info(f"🚀 {self.platform.capitalize()} 爬虫启动 (RankingOnly={run_rankings_only}) [递归架构]...")
        TagMatcher.load_rules()
        total_saved = 0
        max_books = WATTPAD_CONFIG.get("max_books", 100)
        max_per_cat = WATTPAD_CONFIG.get("max_per_cat", 40)
        
        try:
            async with AsyncWebCrawler(config=self.browser_config) as crawler:
                categories_groups = WATTPAD_CONFIG.get("categories", {})
                
                # 平铺所有待抓取分类
                flat_tasks = []
                for group_name, content in categories_groups.items():
                    # 某些分类组可能是嵌套字典，也可能直接是 {name: url}
                    if not isinstance(content, dict): continue
                    
                    for genre_name, url_or_subgroup in content.items():
                        # 判定是否为榜单 (special 组通常是榜单)
                        is_ranking = (group_name == "special") or ("Top 10" in genre_name)
                        if run_rankings_only and not is_ranking:
                            continue
                            
                        if isinstance(url_or_subgroup, str):
                            full_name = genre_name if group_name == "special" else f"{genre_name} {group_name.capitalize()}"
                            flat_tasks.append((full_name, url_or_subgroup, genre_name, group_name))
                        elif isinstance(url_or_subgroup, dict):
                            # 处理二级嵌套 (如果有的话)
                            for sub_name, sub_url in url_or_subgroup.items():
                                if isinstance(sub_url, str):
                                    full_name = f"{genre_name} - {sub_name}"
                                    flat_tasks.append((full_name, sub_url, genre_name, group_name))

                for full_name, url, genre_name, group_name in flat_tasks:
                    if total_saved >= max_books and not run_rankings_only:
                        break
                        
                    try:
                        # 1. 采集列表 ID
                        story_ids = await self._discover_story_ids(crawler, full_name, url)
                        if not story_ids:
                            logger.warning(f"  ⚠️ {full_name}: 未发现任何 Story ID，跳过")
                            continue
                        
                        # 2. API 获取详情
                        books = await self._fetch_details_via_api(story_ids, genre_name, group_name)
                        
                        # 3. 数据入库
                        if books:
                            # 如果非榜单且超过最大限制，截取
                            if not run_rankings_only and total_saved + len(books) > max_books:
                                remaining = max_books - total_saved
                                books_to_save = books[:remaining]
                            else:
                                books_to_save = books
                                
                            id_map = Database.bulk_upsert_books(books_to_save)
                            if isinstance(id_map, dict) and id_map:
                                total_saved += len(id_map)
                                ranking_records = []
                                for book in books_to_save:
                                    clean_url = book.get("book_url", "").split("?")[0]
                                    book_id = id_map.get(clean_url)
                                    if book_id and book.get("rank_order", 0) > 0:
                                        ranking_records.append({
                                            "book_id": book_id, "platform": self.platform,
                                            "category": full_name, "rank_order": book["rank_order"]
                                        })
                                if ranking_records:
                                    Database.bulk_upsert_rankings(ranking_records)
                                logger.info(f"  ✅ {full_name}: 入库 {len(id_map)} 本 (累计: {total_saved})")
                                    
                    except Exception as cat_err:
                        logger.error(f"  ❌ {full_name} 分类处理失败 (已跳过): {cat_err}")
                        continue
                    
                    await asyncio.sleep(random.uniform(3, 6))
        except Exception as e:
            logger.error(f"❌ Wattpad 浏览器会话崩溃: {e}")
                    
        logger.info(f"✅ {self.platform.capitalize()} 任务完成，成功同步 {total_saved} 本书籍")
        return total_saved

    async def _discover_story_ids(self, crawler, category_name, url):
        """发现 ID 逻辑 - 优化滚动与提取，增加 403 检测"""
        is_top_10 = "Top 10" in category_name
        scroll_times = self.scroll_times
        delay_min = self.scroll_delay_min
        delay_max = self.scroll_delay_max
        max_per_cat = WATTPAD_CONFIG.get("max_per_cat", 200)

        JS_CODE = fr"""
        return (async () => {{
            const isTop10 = {str(is_top_10).lower()};
            const wait = (ms) => new Promise(r => setTimeout(r, ms));
            
            // 403 检测
            if (document.title.includes("403") || document.body.innerText.includes("Access Denied")) {{
                return {{ error: "403_FORBIDDEN" }};
            }}

            if (isTop10) {{
                // Top 10 逻辑：等待元素加载
                for(let i=0; i<5; i++) {{
                    const imgs = document.querySelectorAll('img[data-testid="rank"]');
                    if(imgs.length >= 5) break;
                    await wait(1000);
                }}
                const extracted = [];
                document.querySelectorAll('img[data-testid="rank"]').forEach(img => {{
                    const link = img.closest('a[href*="/story/"]');
                    if (link) {{
                        const parts = link.href.split('/story/');
                        if(parts.length > 1) {{
                            const s_id = parts[1].split('-')[0].split('?')[0];
                            if (s_id) extracted.push(s_id);
                        }}
                    }}
                }});
                return Array.from(new Set(extracted)).slice(0, 10);
            }}
            
            // 通用分类列表逻辑：动态滚动抓取 (带增量检测)
            const seenIds = new Set();
            const scrollCount = {scroll_times};
            let noNewCount = 0;
            
            for (let i = 0; i < scrollCount; i++) {{
                const beforeCount = seenIds.size;
                document.querySelectorAll('a[href*="/story/"]').forEach(a => {{
                    const parts = a.href.split('/story/');
                    if(parts.length > 1) {{
                        const s_id = parts[1].split('-')[0].split('?')[0];
                        if (s_id && /^\d+$/.test(s_id)) seenIds.add(s_id);
                    }}
                }});
                
                const foundNew = seenIds.size > beforeCount;
                if (foundNew) {{
                    noNewCount = 0;
                }} else {{
                    noNewCount++;
                }}

                if (seenIds.size >= {max_per_cat}) break;
                // 如果连续 3 次滚动没发现新 ID，提前结束
                if (noNewCount >= 3 && seenIds.size > 0) break;
                
                window.scrollBy(0, 2000);
                await wait(Math.floor(Math.random() * ({delay_max} - {delay_min} + 1)) + {delay_min});
            }}
            return Array.from(seenIds).slice(0, {max_per_cat});
        }})();
        """
        run_cfg = CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS, 
            magic=True, 
            js_code=[JS_CODE], 
            wait_until="networkidle",
            page_timeout=self.page_timeout,
            user_agent=random.choice(StealthUtils.REAL_USER_AGENTS)  # 从真实 UA 池轮换
        )
        
        try:
            res = await crawler.arun(url=url, config=run_cfg)
            # 🛡️ 防御：使用增强后的基类提取逻辑
            data = self._extract_js_result(res)
            
            if isinstance(data, dict) and data.get("error") == "403_FORBIDDEN":
                logger.error(f"  🚨 Wattpad 触发 403 屏蔽")
                return []

            if isinstance(data, list): 
                logger.info(f"  🔍 [{category_name}] 发现 {len(data)} 个候选 ID")
                return data
        except Exception as e:
            logger.error(f"  ❌ 列表发现异常 ({category_name}): {e}")
            
        return []

    async def _fetch_details_via_api(self, story_ids, genre_name, group_name):
        """API 批量抓取"""
        threshold = WATTPAD_CONFIG.get("thresholds", {}).get(genre_name, 0)
        is_new = group_name == "new"
        full_cat = f"{genre_name} {group_name.capitalize()}" if group_name != "special" else genre_name
        
        sem = asyncio.Semaphore(15)
        async with aiohttp.ClientSession() as session:
            tasks = [self._fetch_one_api(session, s_id, sem) for s_id in story_ids]
            raw_data_list = await asyncio.gather(*tasks)
            
            books = []
            for idx, data in enumerate(raw_data_list):
                if not data: continue
                try:
                    c_date = datetime.strptime(data.get('createDate', '2000-01-01')[:10], "%Y-%m-%d")
                    if c_date < self.filter_date: continue
                    tags = [t.lower() for t in data.get('tags', [])]
                    if any(bt in tags for bt in self.black_tags): continue
                    reads = data.get('readCount', 0)
                    if is_new and reads < threshold: continue
                    
                    books.append({
                        'platform': self.platform, 'external_id': str(data.get('id')),
                        'title': data.get('title', '').strip(), 'author': data.get('user', {}).get('name', 'Unknown'),
                        'book_url': f"https://www.wattpad.com/story/{data.get('id')}",
                        'cover_url': data.get('cover', ''), 'reads': reads,
                        'votes': data.get('voteCount', 0), 'chapters': data.get('numParts', 0),
                        'review_count': data.get('commentCount', 0), 'status': 'Completed' if data.get('completed') else 'Ongoing',
                        'description': data.get('description', ''), 'publication_date': data.get('createDate', ''),
                        'original_tags': data.get('tags', []), 'category': full_cat, 'rank_order': idx + 1
                    })
                except: continue
                
            if is_new:
                books.sort(key=lambda x: x['reads'], reverse=True)
                for i, b in enumerate(books): b['rank_order'] = i + 1
            return books

    async def _fetch_one_api(self, session, story_id, sem):
        async with sem:
            url = self.api_url_template.format(id=story_id)
            try:
                # 增加随机 User-Agent
                headers = {'User-Agent': random.choice(StealthUtils.REAL_USER_AGENTS)}  # 真实 UA 轮换
                async with session.get(url, headers=headers, timeout=10) as resp:
                    if resp.status == 200: return await resp.json()
                    elif resp.status == 403: logger.warning(f"  🚨 API 403: {story_id}")
            except: pass
            return None

if __name__ == "__main__":
    crawler = WattpadCrawler()
    asyncio.run(crawler.run())
