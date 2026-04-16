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
        """核心运行入口 - 适配递归分类组 (已切换至 SSR 模式)"""
        logger.info(f"🚀 {self.platform.capitalize()} 爬虫启动 (RankingOnly={run_rankings_only}) [SSR 模式]...")
        TagMatcher.load_rules()
        total_saved = 0
        max_books = WATTPAD_CONFIG.get("max_books", 100)
        
        categories_groups = WATTPAD_CONFIG.get("categories", {})
        
        # 平铺所有待抓取分类
        flat_tasks = []
        for group_name, content in categories_groups.items():
            if not isinstance(content, dict): continue
            
            for genre_name, url_or_subgroup in content.items():
                is_ranking = (group_name == "special") or ("Top 10" in genre_name)
                if run_rankings_only and not is_ranking:
                    continue
                    
                if isinstance(url_or_subgroup, str):
                    full_name = genre_name if group_name == "special" else f"{genre_name} {group_name.capitalize()}"
                    flat_tasks.append((full_name, url_or_subgroup, genre_name, group_name))
                elif isinstance(url_or_subgroup, dict):
                    for sub_name, sub_url in url_or_subgroup.items():
                        if isinstance(sub_url, str):
                            full_name = f"{genre_name} - {sub_name}"
                            flat_tasks.append((full_name, sub_url, genre_name, group_name))

        async with aiohttp.ClientSession() as session:
            for full_name, url, genre_name, group_name in flat_tasks:
                if total_saved >= max_books and not run_rankings_only:
                    break
                    
                try:
                    # 1. 采集列表 ID (SSR 模式)
                    story_ids = await self._discover_story_ids_ssr(session, full_name, url)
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
                
                await asyncio.sleep(random.uniform(2, 5))
                    
        logger.info(f"✅ {self.platform.capitalize()} 任务完成，成功同步 {total_saved} 本书籍")
        return total_saved

    async def _discover_story_ids_ssr(self, session, category_name, url):
        """发现 ID 逻辑 - 使用 aiohttp 抓取 SSR 页面，彻底解决浏览器超时"""
        headers = {
            'User-Agent': random.choice(StealthUtils.REAL_USER_AGENTS),
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate',  # 强制使用 gzip/deflate 避免 br 报错
            'Referer': 'https://www.wattpad.com/'
        }
        
        try:
            async with session.get(url, headers=headers, timeout=20) as resp:
                if resp.status != 200:
                    logger.warning(f"  🚨 SSR 请求失败 ({resp.status}): {url}")
                    return []
                
                html = await resp.text()
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(html, 'html.parser')
                
                # 403 检测
                if "Access Denied" in html or "robot check" in html.lower():
                    logger.error(f"  🚨 Wattpad SSR 检测到屏蔽 (Access Denied)")
                    return []

                story_ids = []
                # 模式 1：Top 10 (Home Page)
                if "Top 10" in category_name:
                    links = soup.select('a[href*="/story/"]')
                    for link in links:
                        href = link.get('href', '')
                        m = re.search(r'/story/(\d+)', href)
                        if m:
                            s_id = m.group(1)
                            if s_id not in story_ids:
                                story_ids.append(s_id)
                    return story_ids[:10]

                # 模式 2：通用列表
                links = soup.find_all('a', href=True)
                for link in links:
                    href = link['href']
                    if '/story/' in href:
                        # 格式通常是 /story/123456-title
                        parts = href.split('/story/')
                        if len(parts) > 1:
                            s_id = parts[1].split('-')[0].split('?')[0]
                            if s_id and s_id.isdigit() and s_id not in story_ids:
                                story_ids.append(s_id)
                
                max_per_cat = WATTPAD_CONFIG.get("max_per_cat", 100)
                logger.info(f"  🔍 SSR [{category_name}] 发现 {len(story_ids)} 个 ID")
                return story_ids[:max_per_cat]

        except Exception as e:
            logger.error(f"  ❌ SSR 发现异常 ({category_name}): {e}")
            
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
