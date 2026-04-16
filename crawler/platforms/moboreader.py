"""
Moboreader.com 爬虫 - 现代化 BaseCrawler 结构
支持 Genres 和 Rankings (Daily/Weekly/Monthly)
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
from crawler.config import MOBOREADER_CONFIG
from crawler.platforms.base import BaseCrawler

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class MoboreaderCrawler(BaseCrawler):
    """Moboreader 现代化爬虫 - 继承自 BaseCrawler"""
    platform = "moboreader"
    
    def __init__(self):
        super().__init__()
        self.pending_details = []
        self.processed_urls = set()
        # 🛡️ 防御：优先从平台配置获取
        self.batch_size = MOBOREADER_CONFIG.get("batch_size", self.batch_size)
        self.session_reboot_limit = MOBOREADER_CONFIG.get("session_reboot_limit", self.session_reboot_limit)

    async def run(self) -> int:
        """核心运行入口"""
        logger.info(f"🚀 {self.platform.capitalize()} 爬虫启动 [基类模式]...")
        TagMatcher.load_rules()
        total_captured = 0
        
        async with AsyncWebCrawler(config=self.browser_config) as crawler:
            # 1. 探索 Genres
            genres = MOBOREADER_CONFIG["categories"].get("genres", {})
            for name, url in genres.items():
                cat_name = f"Genres-{name}"
                logger.info(f"📁 探索分类: {cat_name}")
                links = await self._discover_books(crawler, url, is_ranking=False)
                for rank, lnk in enumerate(links, 1):
                    # 安全性保护：如果 lnk 是字典（可能来自 Crawl4AI 的某些版本包装），提取 URL 文本
                    if isinstance(lnk, dict): lnk = lnk.get('url') or lnk.get('href') or str(lnk)
                    if not lnk or not isinstance(lnk, (str, bytes)): continue

                    if lnk not in self.processed_urls:
                        # 🛡️ 修复 B6：只对入队的 URL 标记已处理
                        # rank > 20 不入队也不标记，以便 Rankings 模块仍能抓到该书
                        if rank <= 20:
                            self.pending_details.append((lnk, cat_name, 0))
                            self.processed_urls.add(lnk)
                await asyncio.sleep(random.uniform(2, 4))
                
            # 2. 探索 Rankings
            rankings = MOBOREADER_CONFIG["categories"].get("rankings", {})
            for name, url in rankings.items():
                logger.info(f"🏆 探索榜单: {name}")
                for t_filter in ["Daily", "Weekly", "Monthly"]:
                    logger.info(f"  ⏱ 维度: {t_filter}")
                    cat_name = f"Rankings-{name}-{t_filter}"
                    links = await self._discover_books(crawler, url, is_ranking=True, t_filter=t_filter)
                    for rank, lnk in enumerate(links, 1):
                        if isinstance(lnk, dict): lnk = lnk.get('url') or lnk.get('href') or str(lnk)
                        if not lnk or not isinstance(lnk, (str, bytes)): continue
                        
                        if lnk not in self.processed_urls:
                            self.pending_details.append((lnk, cat_name, rank))
                            self.processed_urls.add(lnk)
                    await asyncio.sleep(random.uniform(2, 4))

        # 3. 详情页深度补全
        if self.pending_details:
            logger.info(f"🔄 准备异步补全 {len(self.pending_details)} 本书籍的详情细节...")
            total_captured = await self.crawl_in_batches(self.pending_details, self._scrape_one_detail)
            
        logger.info(f"✅ {self.platform.capitalize()} 任务完成，成功同步 {total_captured} 本书籍")
        return total_captured

    async def _discover_books(self, crawler, url, is_ranking=False, t_filter="ALL"):
        """列表探索"""
        max_target = MOBOREADER_CONFIG.get("ranking_top", 50) if is_ranking else 50
        
        JS_CODE = f"""
        return (async () => {{
            if ("{t_filter}" !== "ALL") {{
                const target = "{t_filter}";
                const btns = Array.from(document.querySelectorAll('li, span, button')).filter(el => el.textContent.trim() === target);
                for (let btn of btns) {{
                    if (btn.offsetParent !== null) {{
                        btn.click();
                        await new Promise(r => setTimeout(r, 3000));
                        break;
                    }}
                }}
            }}
            
            const results = [];
            for (let i = 0; i < 5; i++) {{
                const els = document.querySelectorAll('a[href^="/bookDetail/"]');
                els.forEach(el => {{
                    const href = el.getAttribute('href');
                    if (href && results.length < {max_target}) {{
                        const fullUrl = "https://www.moboreader.com" + href;
                        if (!results.includes(fullUrl)) results.push(fullUrl);
                    }}
                }});
                if (results.length >= {max_target}) break;
                window.scrollBy(0, 1000);
                await new Promise(r => setTimeout(r, 1000));
            }}
            return results;
        }})();
        """
        run_cfg = CrawlerRunConfig(cache_mode=CacheMode.BYPASS, magic=True, js_code=[JS_CODE], wait_until="domcontentloaded")
        res = await crawler.arun(url=url, config=run_cfg)
        return self._extract_js_result(res) or []

    async def _scrape_one_detail(self, crawler, item):
        """详情页抓取"""
        book_url, category_name, rank_order = item
        
        DETAIL_JS = """
        return (() => {
            const res = { title: '', author: '', rating: 0, reviews: 0, reads: 0, chapters: 0, status: '', tags: [], desc: '', cover: '' };
            res.title = document.querySelector('h1, .book-name')?.innerText?.trim() || '';
            const aEl = document.querySelector('.author, .author-name');
            if (aEl) res.author = aEl.innerText.replace(/By/i, '').trim();
            
            const txt = document.querySelector('.star-box')?.innerText || '';
            res.rating = parseFloat(txt.match(/(\\d+\\.?\\d*)/)?.[0] || 0);
            res.reviews = parseInt(txt.match(/\\((\\d+)\\)/)?.[1] || 0);

            document.querySelectorAll('.info span, .view').forEach(eb => {
                const t = eb.innerText.toLowerCase();
                if(t.includes('read') || t.includes('view')) {
                    const m = t.match(/(\\d+\\.?\\d*)([km]?)/i);
                    if(m) {
                        let v = parseFloat(m[1]);
                        if(m[2].toLowerCase()==='k') v*=1000;
                        if(m[2].toLowerCase()==='m') v*=1000000;
                        res.reads = Math.round(v);
                    }
                }
                if(t.includes('chap')) res.chapters = parseInt(t.match(/\\d+/)?.[0] || 0);
            });
            
            res.status = document.querySelector('.status')?.innerText?.trim() || '';
            res.desc = document.querySelector('.description, .synopsis')?.innerText?.trim() || '';
            res.cover = document.querySelector('.book-cover img')?.src || '';
            res.tags = Array.from(document.querySelectorAll('.tag, .book-label span')).map(el => el.innerText.trim());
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

        return {
            "platform": self.platform, "external_id": book_url.split('/')[-1], "category": category_name,
            "title": data.get('title'), "author": data.get('author') or 'Unknown',
            "cover_url": data.get('cover'), "book_url": book_url,
            "reads": data.get('reads', 0), "chapters": data.get('chapters', 0),
            "rating": data.get('rating', 0), "review_count": data.get('reviews', 0),
            "description": data.get('desc', ''), "original_tags": data.get('tags', []),
            "status": "Completed" if "completed" in (data.get('status') or "").lower() else "Ongoing",
            "rank_order": rank_order
        }

if __name__ == "__main__":
    crawler = MoboreaderCrawler()
    asyncio.run(crawler.run())
