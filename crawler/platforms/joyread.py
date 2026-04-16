"""
Joyread 爬虫 - 现代化 BaseCrawler 结构
支持 API 监听与 DOM 提取混合模式
"""

import asyncio
import logging
import re
import sys
import os
import random
from datetime import datetime

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode

# 将项目根目录添加到路径
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from crawler.utils.db import Database
from crawler.utils.tag_matcher import TagMatcher
from crawler.config import JOYREAD_CONFIG
from crawler.platforms.base import BaseCrawler

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class JoyreadCrawler(BaseCrawler):
    """Joyread 现代化爬虫 - 继承自 BaseCrawler"""
    platform = "joyread"
    
    def __init__(self):
        super().__init__()
        self.pending_details = []
        self.processed_urls = set()
        self.captured_authors = {} # novel_id -> author
        # 🛡️ 防御：优先从平台配置获取
        self.batch_size = JOYREAD_CONFIG.get("batch_size", self.batch_size)
        self.session_reboot_limit = JOYREAD_CONFIG.get("session_reboot_limit", self.session_reboot_limit)

    async def run(self) -> int:
        """核心运行入口"""
        logger.info(f"🚀 {self.platform.capitalize()} 爬虫启动 [基类模式]...")
        TagMatcher.load_rules()
        total_captured = 0
        
        # 🛡️ 防御：严格从配置获取抓取限制
        max_books = JOYREAD_CONFIG.get("max_books", 100)
        
        # 第一阶段：发现列表书籍
        async with AsyncWebCrawler(config=self.browser_config) as crawler:
            categories = JOYREAD_CONFIG.get("categories", {})
            # 🛡️ 防御：计算每个分类应有的配额，确保不因全局限制跳过后续分类
            per_cat_limit = max_books // len(categories) if categories else 50
            
            for name, url in categories.items():
                cat_name = f"Genres-{name}"
                logger.info(f"📚 正在探索分类: {cat_name} (配额: {per_cat_limit})")
                
                cat_count = 0
                links = await self._discover_books(crawler, url)
                for lnk in links:
                    if isinstance(lnk, dict): lnk = lnk.get('url') or lnk.get('href') or str(lnk)
                    if not lnk or not isinstance(lnk, (str, bytes)): continue
                    
                    if lnk not in self.processed_urls:
                        self.pending_details.append((lnk, cat_name))
                        self.processed_urls.add(lnk)
                        cat_count += 1
                        if cat_count >= per_cat_limit:
                            break
                
                logger.info(f"  📍 分类 {name} 发现 {cat_count} 本新书")
                await asyncio.sleep(random.uniform(2, 4))
                
        # 第二阶段：详情页深度补全
        if self.pending_details:
            logger.info(f"🔄 准备异步补全 {len(self.pending_details)} 本书籍的详情细节...")
            # 限制总量
            target_list = self.pending_details[:max_books]
            total_captured = await self.crawl_in_batches(target_list, self._scrape_one_detail)
            
        logger.info(f"✅ {self.platform.capitalize()} 任务完成，成功同步 {total_captured} 本书籍")
        return total_captured

    async def _discover_books(self, crawler, url):
        """列表探索 - 由于 Crawl4AI 抽象了 Page，此处优先使用注入 JS 的 DOM 提取"""
        SCROLL_JS = r"""
        return (async () => {
            const seenIds = new Set();
            const results = [];
            
            // 🛡️ 尝试自动纠正 URL 参数
            if (window.location.href.includes('category=')) {
                console.log("Detecting category URL, waiting for specific genre content...");
            }

            // 🛡️ 防御：等待书籍容器加载 (增加探测精度)
            let retries = 0;
            while (retries < 15) {
                const links = document.querySelectorAll('a[href*="/detail/"]');
                // 过滤掉导航栏等干扰链接，主要看详情页链接，兼容 /book/detail/123 或 /detail/123
                const bookLinks = Array.from(links).filter(a => /\/detail\/\d+/.test(a.href));
                if (bookLinks.length > 3) break; 
                await new Promise(r => setTimeout(r, 1500));
                retries++;
            }

            // 增加滚动次数和深度
            for (let i = 0; i < 25; i++) {
                document.querySelectorAll('a[href*="/detail/"]').forEach(a => {
                    // 兼容多种链接格式: /detail/123, /book/detail/123, /detail/123-Title
                    // 使用更宽松的匹配以捕获 ID
                    const match = a.href.match(/\/detail\/(\d+)/);
                    if (match && !seenIds.has(match[1])) {
                        seenIds.add(match[1]);
                        results.push(a.href.startsWith('http') ? a.href : window.location.origin + a.href);
                    }
                });
                if (results.length >= 250) break;
                
                // 强制滚动到底部触发加载
                window.scrollTo(0, document.body.scrollHeight);
                await new Promise(r => setTimeout(r, 3000));
                
                // 如果是按分类页面，点击可能存在的 "Load More" (Joyread 有时会有)
                const loadMore = Array.from(document.querySelectorAll('div, span, button')).find(el => 
                    el.innerText && el.innerText.includes('Load More')
                );
                if (loadMore) loadMore.click();
            }
            return results;
        })();
        """
        run_cfg = CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS, 
            magic=True,
            simulate_user=True, # 模拟用户行为避开简单的反爬
            js_code=[SCROLL_JS], 
            wait_until="networkidle", 
            page_timeout=90000
        )
        res = await crawler.arun(url=url, config=run_cfg)
        # 🛡️ 防御：使用基类统一提取逻辑
        data = self._extract_js_result(res)
        if isinstance(data, list): return data
        return []

    async def _scrape_one_detail(self, crawler, item):
        """详情页抓取"""
        book_url, category_name = item
        
        # 🛡️ 防御：校验 URL 格式
        if not book_url or not str(book_url).startswith('http'):
            logger.error(f"  ❌ 无效的书籍 URL: {book_url}")
            return None

        DETAIL_JS = """
        return (() => {
            const res = { title: '', author: '', rating: 0, reviews: 0, reads: 0, chapters: 0, status: '', tags: [], desc: '', cover: '' };
            res.title = document.querySelector('h1')?.innerText?.trim() || '';
            res.author = document.querySelector('.author, .author-info a')?.innerText?.trim() || '';
            
            const stats = document.querySelectorAll('.book-info .num');
            if (stats.length >= 3) {
                res.reads = stats[0].innerText;
                res.chapters = stats[1].innerText;
                res.reviews = stats[2].innerText;
            }
            
            res.rating = document.querySelector('.score')?.innerText || '0';
            res.desc = document.querySelector('.desc-content')?.innerText?.trim() || '';
            res.cover = document.querySelector('.book-cover img')?.src || '';
            res.tags = Array.from(document.querySelectorAll('.tag-item')).map(t => t.innerText.trim());
            return res;
        })();
        """
        run_cfg = CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS, magic=True, 
            js_code=[DETAIL_JS], wait_until="domcontentloaded", page_timeout=self.page_timeout
        )
        res = await crawler.arun(url=book_url, config=run_cfg)
        if not res or not res.success: return None
        
        data = self._extract_js_result(res)
        if not data or not isinstance(data, dict) or not data.get('title'): return None

        book_id = re.search(r'/(\d+)-', book_url)
        book_id = book_id.group(1) if book_id else book_url.split('/')[-1]

        return {
            "platform": self.platform, "external_id": str(book_id), "category": category_name,
            "title": data.get('title'), "author": data.get('author') or 'Unknown',
            "cover_url": data.get('cover'), "book_url": book_url,
            "reads": self._parse_num(data.get('reads', 0)), 
            "chapters": self._parse_num(data.get('chapters', 0)),
            "rating": data.get('rating', 0), 
            "review_count": self._parse_num(data.get('reviews', 0)),
            "description": data.get('desc', ''), "original_tags": data.get('tags', []),
            "status": "Completed" if "completed" in (data.get('status') or "").lower() else "Ongoing"
        }

    def _parse_num(self, val):
        if not val: return 0
        s = str(val).upper().strip()
        try:
            mult = 1
            if 'M' in s: mult = 1000000; s = s.replace('M', '')
            elif 'K' in s: mult = 1000; s = s.replace('K', '')
            s = re.sub(r'[^0-9.]', '', s)
            return int(float(s) * mult) if s else 0
        except: return 0

if __name__ == "__main__":
    crawler = JoyreadCrawler()
    asyncio.run(crawler.run())
