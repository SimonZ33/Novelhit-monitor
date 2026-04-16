"""
Epub 爬虫 - 集成 Cloudflare 绕过与 BaseCrawler 韧性机制
"""

import asyncio
import logging
import sys
import os
import re
import random
from datetime import datetime

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode

# 将项目根目录添加到路径
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from crawler.utils.db import Database
from crawler.utils.tag_matcher import TagMatcher
from crawler.config import EPUB_CONFIG
from crawler.platforms.base import BaseCrawler

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 配置
CATEGORIES = EPUB_CONFIG["categories"]

class EpubCrawler(BaseCrawler):
    """Epub 现代化爬虫 - 继承自 BaseCrawler"""
    platform = "epub"
    
    def __init__(self):
        super().__init__()
        self.pending_details = []
        self.processed_urls = set()

    async def run(self, run_rankings_only=False) -> int:
        """主入口 - 高性能架构版"""
        logger.info(f"🚀 {self.platform.capitalize()} 爬虫启动 (RankingOnly={run_rankings_only}) [并发架构]...")
        TagMatcher.load_rules()
        total_captured = 0

        # 全局复用这一个 crawler 实例
        async with AsyncWebCrawler(config=self.browser_config) as crawler:
            # 第一阶段：发现列表页书籍链接
            for category_name, config in CATEGORIES.items():
                is_ranking = config.get("is_ranking", False) or "Hottest" in category_name or "/hottest/" in config["url"]
                if run_rankings_only and not is_ranking:
                    continue
                
                logger.info(f"📚 处理分类: {category_name}")
                base_url = config["url"]
                max_pages = config.get("max_pages", 1)
                
                current_rank = 1
                for page in range(1, max_pages + 1):
                    # 兼容分页逻辑
                    if is_ranking and page == 1:
                        url = base_url
                    else:
                        connector = "&" if "?" in base_url else "?"
                        url = f"{base_url}{connector}page={page}"
                    
                    logger.info(f"  🔗 [第 {page} 页]: {url}")
                    
                    links, has_next = await self._discover_links(crawler, url)
                    if not links:
                        logger.warning(f"  ⚠️ 未能在页面发现书籍链接 (URL: {url})")
                        # 如果第一页就没抓到，尝试重试一次
                        if page == 1:
                            await asyncio.sleep(5)
                            links, has_next = await self._discover_links(crawler, url)
                    
                    for lnk in links:
                        if lnk not in self.processed_urls:
                            self.pending_details.append((lnk, category_name, config.get("min_reads", 0), is_ranking, current_rank))
                            self.processed_urls.add(lnk)
                            current_rank += 1
                    
                    # 如果没有下一页，或者榜单已抓满 100 条且非分页模式，则跳出
                    if not has_next:
                        break
                    if is_ranking and current_rank > 100 and max_pages == 1:
                        break
                        
                    await asyncio.sleep(random.uniform(2, 4))

            # 第二阶段：高性能并发抓取详情页
            if self.pending_details:
                logger.info(f"🔄 准备并发补全 {len(self.pending_details)} 本书籍的详情细节...")
                # 注意：此处直接传入已开启的 crawler 实例，crawl_in_batches 内部会进行信号量控制
                # 这种写法不再需要分段重启浏览器
                total_captured = await self.crawl_in_batches(self.pending_details, self._scrape_one_detail)
            
        logger.info(f"✅ {self.platform.capitalize()} 任务完成，成功处理 {total_captured} 本书籍")
        return total_captured

    async def _discover_links(self, crawler, url):
        SCROLL_JS = """
        return (async () => {
            const wait = (ms) => new Promise(r => setTimeout(r, ms));
            const getLinks = () => {
                let links = Array.from(document.querySelectorAll('a[href*="/book/"]'));
                return [...new Set(links.map(a => a.href))]
                    .filter(h => h && h.includes('/book/') && !h.includes('/read/') && !h.includes('/search'));
            };

            // 等待基础元素加载
            for(let i=0; i<10; i++) {
                if(document.querySelectorAll('a[href*="/book/"]').length > 5) break;
                await wait(1000);
            }

            let urls = getLinks();
            
            // 滚动以触发可能的动态加载
            window.scrollBy(0, 1000);
            await wait(1500);
            window.scrollBy(0, 1000);
            await wait(1500);
            
            urls = getLinks();

            const hasNext = !!document.querySelector('.pagination .next, a[rel="next"], a.next-page, .next > a') || 
                            !!Array.from(document.querySelectorAll('a')).find(a => {
                                const txt = a.innerText.toLowerCase();
                                return txt === 'next' || txt.includes('next »') || txt.includes('next page');
                            });
            return { urls, hasNext };
        })();
        """
        # 统一使用 networkidle 确保动态内容和翻页器加载完成
        run_cfg = CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS, magic=True, 
            js_code=[SCROLL_JS], 
            wait_until="networkidle",
            page_timeout=120000
        )
        # 增加重试机制
        for attempt in range(2):
            res = await crawler.arun(url=url, config=run_cfg)
            if res and res.success:
                # 🛡️ 防御：使用 BaseCrawler 提供的统一提取逻辑
                data = self._extract_js_result(res)
                # 如果 JS 直接返回了 dict 列表包装，尝试取第一个
                if isinstance(data, list) and len(data) > 0 and isinstance(data[0], dict):
                    data = data[0]
                
                links = data.get("urls", []) if isinstance(data, dict) else []
                if links:
                    return links, data.get("hasNext", False)
                logger.warning(f"  ⚠️ 第 {attempt+1} 次尝试未发现链接 (URL: {url})，准备重试...")
                await asyncio.sleep(3)
            else:
                msg = res.error_message if res else "Unknown error"
                logger.error(f"  ❌ 第 {attempt+1} 次抓取失败: {msg}")
                await asyncio.sleep(5)

        return [], False

    async def _scrape_one_detail(self, crawler, item):
        book_url, category_name, min_reads, is_ranking, rank_order = item
        
        DETAIL_JS = r"""
        return (async () => {
            const wait = (ms) => new Promise(r => setTimeout(r, ms));
            
            // 等待核心内容加载
            for(let i=0; i<5; i++) {
                if(document.querySelector('h1')) break;
                await wait(1000);
            }

            const title = document.querySelector('h1')?.innerText?.trim() || '';
            const author = document.querySelector('a[rel="author"]')?.innerText?.trim() || 
                           document.querySelector('.book-author')?.innerText?.trim() || 'Unknown';
            
            const viewsContainer = Array.from(document.querySelectorAll('span.text-secondary, .book-info span'))
                                        .find(el => el.innerText.includes('Views'));
            const reads = viewsContainer?.querySelector('span')?.innerText?.trim() || 
                          viewsContainer?.innerText?.replace(/Views:?/i, '').trim() || '0';
            
            const cover = document.querySelector('img.img-thumbnail, .book-cover img, .book-img img')?.src || '';
            const desc = document.querySelector('.fmt article, .fmt, .book-description, #description')?.innerText?.trim() || '';
            
            const chapters = (document.body.innerText.match(/(\d+)\s+Chapters/i) || [0, 0])[1];
            const rating = (document.body.innerText.match(/Rating:?\s*(\d+\.?\d*)/i) || [0, 0])[1];
            const tags = Array.from(document.querySelectorAll('.genre-tags a, a[href*="/genre/"], .book-genres a'))
                              .map(el => el.innerText.trim());
            
            return { title, author, reads, cover, desc, chapters, rating, tags };
        })();
        """
        run_cfg = CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS, magic=True, 
            js_code=[DETAIL_JS], wait_until="networkidle", page_timeout=self.page_timeout
        )
        res = await crawler.arun(url=book_url, config=run_cfg)
        if not res or not res.success: return None
        
        # 🛡️ 防御：使用 BaseCrawler 提供的统一提取逻辑
        data = self._extract_js_result(res)
        if isinstance(data, list) and len(data) > 0 and isinstance(data[0], dict):
            data = data[0]
        
        if not isinstance(data, dict) or not data.get('title'): return None

        reads = self._parse_reads(data.get('reads', '0'))
        if reads < min_reads: return None

        result = {
            "platform": self.platform, "external_id": book_url.split('/')[-1], "category": category_name,
            "title": data.get('title'), "author": data.get('author'),
            "cover_url": data.get('cover'), "book_url": book_url,
            "reads": reads, "chapters": int(data.get('chapters') or 0),
            "rating": float(data.get('rating') or 0), "description": data.get('desc', ''),
            "original_tags": data.get('tags', []), "status": "Ongoing",
            "rank_order": rank_order if is_ranking else 0
        }

        return result

    def _parse_reads(self, s):
        s = str(s).upper().replace(',', '')
        try:
            if 'M' in s: return int(float(s.replace('M', '')) * 1000000)
            if 'K' in s: return int(float(s.replace('K', '')) * 1000)
            return int(re.sub(r'[^0-9]', '', s) or 0)
        except: return 0

if __name__ == "__main__":
    crawler = EpubCrawler()
    asyncio.run(crawler.run())
