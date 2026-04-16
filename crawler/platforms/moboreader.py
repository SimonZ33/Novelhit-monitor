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
        logger.info(f"🚀 {self.platform.capitalize()} 爬虫启动 [混合模式]...")
        TagMatcher.load_rules()
        total_captured = 0
        
        # 1. 列表探索使用 Playwright (Crawl4AI)
        async with AsyncWebCrawler(config=self.browser_config) as crawler:
            # 1. 探索 Genres
            genres = MOBOREADER_CONFIG["categories"].get("genres", {})
            for name, url in genres.items():
                cat_name = f"Genres-{name}"
                logger.info(f"📁 探索分类: {cat_name}")
                links = await self._discover_books(crawler, url, is_ranking=False)
                for rank, lnk in enumerate(links, 1):
                    if isinstance(lnk, dict): lnk = lnk.get('url') or lnk.get('href') or str(lnk)
                    if not lnk or not isinstance(lnk, (str, bytes)): continue

                    if lnk not in self.processed_urls:
                        # 限制每个分类抓取前 20 本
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

        # 3. 详情页深度补全 (使用 Requests 混合模式，不需要浏览器会话)
        if self.pending_details:
            logger.info(f"🔄 准备异步补全 {len(self.pending_details)} 本书籍的详情细节...")
            # 🛡️ 防御：Moboreader 极其容易触发反爬或连接重置，强制降低并发为 2
            # 设置 use_browser=False
            total_captured = await self.crawl_in_batches(
                self.pending_details, self._scrape_one_detail, concurrency=2, use_browser=False
            )
            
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
        run_cfg = CrawlerRunConfig(cache_mode=CacheMode.BYPASS, magic=False, js_code=[JS_CODE], wait_until="domcontentloaded")
        res = await crawler.arun(url=url, config=run_cfg)
        return self._extract_js_result(res) or []

    async def _scrape_one_detail(self, crawler, item):
        """详情页抓取 - Requests + SSR 解析模式"""
        import requests
        from bs4 import BeautifulSoup
        from crawler.config import BROWSER_CONFIG

        # 🛡️ 防御：支持传入 URL 字符串或 (URL, Category, Rank) 元组
        if isinstance(item, (list, tuple)):
            book_url, category_name, rank_order = item
        else:
            book_url = item
            category_name = "General"
            rank_order = 0
            
        max_retries = 2
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
            'Accept-Language': 'en-US,en;q=0.9',
            'Referer': 'https://www.moboreader.com/'
        }
        
        proxy_url = BROWSER_CONFIG.get("proxy_url")
        proxies = {"http": proxy_url, "https": proxy_url} if proxy_url else None

        for attempt in range(max_retries):
            try:
                await asyncio.sleep(random.uniform(1.0, 2.5))
                response = requests.get(book_url, headers=headers, proxies=proxies, timeout=15)
                
                if response.status_code != 200:
                    logger.warning(f"  ⚠️ [Attempt {attempt+1}] 请求失败: {response.status_code} | {book_url}")
                    continue

                html = response.text
                soup = BeautifulSoup(html, 'html.parser')
                
                # 1. 提取标题 (优先 Meta)
                title = ""
                title_meta = soup.find('meta', property='og:title')
                if title_meta:
                    tc = title_meta.get('content', '')
                    # 清洗标题，移除 " novel on MoboReader" 等后缀
                    title = tc.split(' novel ')[0].split(' - ')[0].strip()
                
                if not title:
                    title_el = soup.find('h1') or soup.select_one('.book-name')
                    title = title_el.get_text(strip=True) if title_el else ""

                if not title:
                    continue

                # 2. 提取作者
                author = "Unknown"
                author_meta = soup.find('meta', property='og:book:author')
                if author_meta:
                    author = author_meta.get('content', 'Unknown')
                
                # 3. 提取描述和封面
                desc = ""
                desc_meta = soup.find('meta', property='og:description')
                if desc_meta:
                    desc = desc_meta.get('content', '')
                
                cover = ""
                cover_meta = soup.find('meta', property='og:image')
                if cover_meta:
                    cover = cover_meta.get('content', '')
                
                # 4. 提取标签
                tags = [t.get('content', '') for t in soup.find_all('meta', property='og:book:tag')]
                tags = [t for t in tags if t]
                
                # 5. 提取阅读量、章节、评分 (通过文本正则匹配)
                res = {
                    "rating": 0.0, "reviews": 0, "reads": 0, "chapters": 0, "status": "Ongoing"
                }

                # 获取平铺文本以便正则匹配
                text_content = soup.get_text(separator=' ', strip=True)
                
                # 评分: 优先匹配 "4.5 (298)" 或 "4.5 ratings"
                # 匹配 (1.0-5.0) 后面可能跟着 (数字) 和 ratings
                score_match = re.search(r'([1-5]\.\d)\s*(?:\((\d+)\))?\s*ratings?', text_content)
                if score_match:
                    res["rating"] = float(score_match.group(1))
                    if score_match.group(2):
                        res["reviews"] = int(score_match.group(2))
                else:
                    # 最后的兜底：直接从 HTML 源码找简单的评分标记
                    score_simple = re.search(r'([1-5]\.\d)\s*<!---->', html)
                    if score_simple:
                        res["rating"] = float(score_simple.group(1))
                
                # 章节: "510 Chapters"
                chap_match = re.search(r'(\d+)\s+Chapters', text_content, re.IGNORECASE)
                if chap_match: 
                    res["chapters"] = int(chap_match.group(1))
                
                # 阅读量: "1.5M View" 或 "1.5M Views"
                view_match = re.search(r'(\d+\.?\d*)([KM]?)\s+Views?', text_content, re.IGNORECASE)
                if view_match:
                    v = float(view_match.group(1))
                    unit = view_match.group(2).upper()
                    if unit == 'K': v *= 1000
                    elif unit == 'M': v *= 1000000
                    res["reads"] = int(v)
                
                if "Completed" in text_content: 
                    res["status"] = "Completed"

                # 6. 提取外部 ID
                parts = book_url.rstrip('/').split('/')
                # ID 通常是 /bookDetail/12345/Title 中的 12345
                ext_id = parts[-2] if parts[-1].isalpha() or '-' in parts[-1] else parts[-1]

                return {
                    "platform": self.platform, "external_id": ext_id, "category": category_name,
                    "title": title, "author": author,
                    "cover_url": cover, "book_url": book_url.split('?')[0],
                    "reads": res['reads'], "chapters": res['chapters'],
                    "rating": res['rating'], "review_count": res['reviews'],
                    "description": desc, "original_tags": tags,
                    "status": res['status'],
                    "rank_order": rank_order
                }

            except Exception as e:
                logger.error(f"  ❌ [Attempt {attempt+1}] SSR 解析异常: {e} | {book_url}")
                
        return None

if __name__ == "__main__":
    crawler = MoboreaderCrawler()
    asyncio.run(crawler.run())
