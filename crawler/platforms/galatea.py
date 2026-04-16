"""
Galatea 爬虫 - 针对 galatea.com 的 Next.js 结构优化版
"""

import asyncio
import logging
import sys
import os
import re
import random
import json
from datetime import datetime

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode

# 将项目根目录添加到路径
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from crawler.utils.db import Database
from crawler.utils.tag_matcher import TagMatcher
from crawler.utils.stealth_utils import StealthUtils
from crawler.config import GALATEA_CONFIG
from crawler.platforms.base import BaseCrawler

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 配置
CATEGORIES = GALATEA_CONFIG["categories"]

class GalateaCrawler(BaseCrawler):
    """Galatea 现代化爬虫 - 继承自 BaseCrawler"""
    platform = "galatea"
    
    def __init__(self):
        super().__init__()
        self.pending_details = []
        self.processed_urls = set()
        # 🛡️ 防御：优先从平台配置获取
        self.batch_size = GALATEA_CONFIG.get("batch_size", self.batch_size)
        self.session_reboot_limit = GALATEA_CONFIG.get("session_reboot_limit", self.session_reboot_limit)

    async def run(self) -> int:
        """主入口"""
        logger.info(f"🚀 {self.platform.capitalize()} 爬虫启动 [基类模式]...")
        TagMatcher.load_rules()
        total_captured = 0

        # 第一阶段：发现分类页书籍链接
        async with AsyncWebCrawler(config=self.browser_config) as crawler:
            for category_name, url in CATEGORIES.items():
                logger.info(f"📚 正在探索分类: {category_name}")
                try:
                    links = await self._discover_story_links(crawler, url)
                    for rank, link in enumerate(links, start=1):
                        # 防御：确保 link 是字符串（若 JS 返回 dict 则提取 href 字段）
                        if isinstance(link, dict):
                            link = link.get('href') or link.get('url') or str(link)
                        if not isinstance(link, str) or not link:
                            continue
                        if link not in self.processed_urls:
                            self.pending_details.append((link, category_name, rank))
                            self.processed_urls.add(link)
                except Exception as cat_err:
                    logger.error(f"  ❌ {category_name} 分类探索失败: {cat_err}")
                await asyncio.sleep(random.uniform(2, 4))

        # 第二阶段：分段抓取详情页 (集成基类熔断与重启机制)
        if self.pending_details:
            logger.info(f"🔄 准备异步补全 {len(self.pending_details)} 本书籍的详情细节...")
            total_captured = await self.crawl_in_batches(self.pending_details, self._scrape_one_detail)
                
        logger.info(f"✅ {self.platform.capitalize()} 任务完成，成功同步 {total_captured} 本书籍")
        return total_captured

    async def _discover_story_links(self, crawler, url):
        """发现链接逻辑"""
        SCROLL_JS = r"""
        return (async () => {
            const scroll = async (dist) => {
                window.scrollBy(0, dist);
                await new Promise(r => setTimeout(r, 200));
            };
            await scroll(400); await scroll(-200); await scroll(600);
            await new Promise(r => setTimeout(r, 2000));
            
            const links = Array.from(document.querySelectorAll('a[href*="/en/story/"]'));
            return [...new Set(links.map(a => a.href))];
        })();
        """
        run_cfg = CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS, magic=True, 
            js_code=[SCROLL_JS], wait_until="networkidle", page_timeout=60000
        )
        res = await crawler.arun(url=url, config=run_cfg)
        # 🛡️ 防御：使用基类统一提取逻辑
        result = self._extract_js_result(res)
        if isinstance(result, list):
            return [r for r in result if isinstance(r, str) and r]
        return []

    async def _scrape_one_detail(self, crawler, item):
        """适配基类的单个任务抓取"""
        book_url, category_name, rank_order = item
        
        DETAIL_JS = r"""
        return (() => {
            const labels = Array.from(document.querySelectorAll('div, span, p'));
            const title = document.querySelector('h1')?.innerText?.trim() || '';
            const authorLabel = labels.find(el => el.innerText?.trim().toUpperCase() === 'AUTHOR');
            const author = authorLabel ? authorLabel.nextElementSibling?.innerText?.trim() : (document.querySelector('a[href*="/en/a/"]')?.innerText?.trim() || '');
            
            let readsStr = '0', chaptersStr = '0';
            const readsLabel = labels.find(el => el.innerText?.trim().toUpperCase() === 'READS');
            if (readsLabel) readsStr = readsLabel.nextElementSibling?.innerText?.trim() || '0';
            const chaptersLabel = labels.find(el => el.innerText?.trim().toUpperCase() === 'CHAPTERS');
            if (chaptersLabel) chaptersStr = chaptersLabel.nextElementSibling?.innerText?.trim() || '0';

            const mainImg = document.querySelector('header img.object-cover');
            let cover = mainImg?.src || '';
            if (cover.includes('url=')) cover = new URLSearchParams(cover.split('?')[1]).get('url') || cover;

            const tags = Array.from(document.querySelectorAll('a[href*="/en/c/"]')).map(el => el.innerText.trim()).filter(t => t && t.length < 30);
            const desc = Array.from(document.querySelectorAll('.whitespace-pre-wrap')).map(el => el.innerText?.trim()).join('\n\n');
            
            const nextData = JSON.parse(document.getElementById('__NEXT_DATA__')?.innerText || '{}');
            const story = nextData.props?.pageProps?.story || {};
            return {
                title, author, cover, readsStr, chaptersStr, tags, desc,
                rating: story.average_rating || 0,
                review_count: story.review_count || 0,
                storyId: String(story.id || '')
            };
        })();
        """
        run_cfg = CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS, magic=True, 
            flatten_shadow_dom=True, js_code=[DETAIL_JS], 
            wait_until="domcontentloaded", page_timeout=self.page_timeout
        )
        res = await crawler.arun(url=book_url, config=run_cfg)
        if not res or not res.success: return None
        
        # 🛡️ 防御：使用基类统一提取逻辑
        data = self._extract_js_result(res)
        if not isinstance(data, dict) or not data.get('title'): return None

        # 归一化字段
        ext_id = data.get('storyId') or book_url.split('/')[-1]
        reads = self._parse_reads(data.get('readsStr', '0'))
        
        return {
            "platform": self.platform, "external_id": ext_id, "category": category_name,
            "title": data.get('title'), "author": data.get('author'),
            "cover_url": data.get('cover'), "book_url": book_url,
            "reads": reads, "chapters": int(re.sub(r'[^0-9]', '', str(data.get('chaptersStr', '0'))) or 0),
            "rating": float(data.get('rating') or 0), "review_count": int(data.get('review_count') or 0),
            "description": data.get('desc', ''), "status": "Ongoing", "rank_order": rank_order
        }

    def _parse_reads(self, s):
        s = str(s).upper().replace(',', '')
        try:
            if 'M' in s: return int(float(s.replace('M', '')) * 1000000)
            if 'K' in s: return int(float(s.replace('K', '')) * 1000)
            return int(float(re.sub(r'[^0-9.]', '', s) or 0))
        except: return 0

if __name__ == "__main__":
    crawler = GalateaCrawler()
    asyncio.run(crawler.run())
