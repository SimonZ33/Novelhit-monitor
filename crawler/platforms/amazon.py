"""
Amazon 爬虫 - Ghost 极限规避版 (Crawl4AI v0.8.6)
核心特性：
1. Magic Mode: 开启 v0.8.6 的高级反爬对抗。
2. Managed Browser: 使用系统托管浏览器，深度模拟真实指纹。
3. Shadow DOM: 扁平化处理，确保提取到隐蔽的书籍元数据。
4. DOM Extraction: 通过 JS 注入精准获取 data-old-hires 原图。
"""

import asyncio
import logging
import sys
import os
import re
import json
import random
from typing import List, Dict
from urllib.parse import urlparse, parse_qs
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode

# 将项目根目录添加到路径
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from crawler.utils.db import Database
from crawler.utils.tag_matcher import TagMatcher
from crawler.utils.stealth_utils import StealthUtils
from crawler.config import AMAZON_CONFIG, BROWSER_CONFIG, CRAWLER_CONFIG
from crawler.platforms.base import BaseCrawler

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 获取配置项
CATEGORIES = AMAZON_CONFIG["categories"]
MAX_CONCURRENT = 1  
MAX_RETRIES = AMAZON_CONFIG.get("captcha_retries", 5)  # 优先使用专用的 captcha_retries配置

# JS 提取脚本 (增加人类行为模拟)
AMAZON_EXTRACT_JS = """
return (async () => {
    // 模拟平滑滚动
    for(let i=0; i<3; i++) {
        window.scrollBy(0, Math.floor(Math.random() * 500) + 200);
        await new Promise(r => setTimeout(r, Math.random() * 500 + 300));
    }
    
    const getElText = (sel) => {
        const el = document.querySelector(sel);
        return el ? el.innerText.trim() : null;
    };

    let img = document.querySelector('#ebooks-img-canvas') ||
              document.querySelector('#landingImage') || 
              document.querySelector('#main-image') || 
              document.querySelector('img[data-old-hires]') ||
              document.querySelector('img.a-dynamic-image');
    
    return {
        title: getElText('#productTitle') || getElText('#ebooksProductTitle') || document.title,
        author: getElText('.author:not(.secondary) a') || getElText('#bylineInfo'),
        src: img ? img.src : null,
        old_hires: img ? img.getAttribute('data-old-hires') : null,
        dynamic: img ? img.getAttribute('data-a-dynamic-image') : null
    };
})()
"""

COOKIE_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".cookies", "amazon_cookies.json")

def _load_amazon_cookies() -> list:
    """加载本地持久化的 Amazon Cookies，只保留 amazon.com 域名下的 Cookie"""
    try:
        if not os.path.exists(COOKIE_FILE):
            logger.warning(f"⚠️ Amazon Cookie 文件不存在: {COOKIE_FILE}")
            return []
        with open(COOKIE_FILE, "r", encoding="utf-8") as f:
            all_cookies = json.load(f)
        # 只注入 amazon.com 相关域名的 Cookie，过滤掉广告追踪 Cookie
        amazon_cookies = [
            c for c in all_cookies
            if "amazon.com" in c.get("domain", "")
        ]
        logger.info(f"  🍪 已加载 {len(amazon_cookies)} 条 Amazon Session Cookies")
        return amazon_cookies
    except Exception as e:
        logger.error(f"  ❌ 加载 Amazon Cookie 失败: {e}")
        return []

class AmazonCrawler(BaseCrawler):
    """Amazon 爬虫 - Ghost 模式版 (继承自 BaseCrawler)"""
    platform = "amazon"

    def __init__(self):
        super().__init__()
        self.processed_asins = set()
        self.batch_size = CRAWLER_CONFIG.get("batch_size", 20)
        self.failure_threshold = 10   
        self.session_reboot_limit = CRAWLER_CONFIG.get("session_reboot_limit", 25)
        # 在浏览器级别注入 Amazon Session Cookies (覆盖基类默认配置)
        self.browser_config = self._get_amazon_browser_config()

    def _get_amazon_browser_config(self) -> BrowserConfig:
        """构建携带 Amazon Session Cookie 的专用浏览器配置"""
        amazon_cookies = _load_amazon_cookies()
        # 🛡️ 防御：固定本 Session 的 UA，避免请求间切换
        ua = random.choice(StealthUtils.REAL_USER_AGENTS)
        return BrowserConfig(
            browser_type="chromium",
            headless=BROWSER_CONFIG.get("headless", True),
            use_managed_browser=True,
            enable_stealth=True,
            java_script_enabled=True,
            user_agent=ua,
            proxy=BROWSER_CONFIG.get("proxy_url") if BROWSER_CONFIG.get("proxy_url") else None,
            extra_args=[
                "--disable-blink-features=AutomationControlled",
                "--disable-web-security",
                "--lang=en-US,en;q=0.9",
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-dev-shm-usage",
                "--disable-infobars"
            ],
            cookies=amazon_cookies if amazon_cookies else None,  # 启用 Cookie 注入模拟真实 Session
            headers=None  # 让 Magic Mode 自动决定最优 Headers
        )

    async def run(self) -> int:
        """主流程入口"""
        logger.info(f"🚀 {self.platform.capitalize()} 爬虫启动 [Ghost 基类模式]...")
        
        asin_categories = self._aggregate_asins()
        if not asin_categories:
            logger.warning("⚠️ 未找到待抓取的 ASIN")
            return 0

        items = list(asin_categories.items())
        random.shuffle(items)
        
        # 🛡️ 防御：严格从配置获取抓取限制
        max_books = AMAZON_CONFIG.get("max_books", 50)
        target_items = items[:max_books]

        # 使用基类的批量抓取引擎，强制锁定并发数=1
        total_saved = await self.crawl_in_batches(target_items, self._scrape_one_item, concurrency=1)
        return total_saved

    def _aggregate_asins(self) -> Dict[str, Dict]:
        asin_data = {}
        for section_name, genre_links in CATEGORIES.items():
            for genre_name, url in genre_links.items():
                full_cat = f"{genre_name} {section_name.capitalize()}"
                try:
                    params = parse_qs(urlparse(url).query)
                    asins = [a.strip() for a in params.get("asins", [""])[0].split(",") if a.strip()]
                    for idx, asin in enumerate(asins):
                        rank = idx + 1
                        if asin not in asin_data:
                            asin_data[asin] = {"categories": [], "rank_order": rank}
                        
                        asin_data[asin]["categories"].append(full_cat)
                        asin_data[asin]["rank_order"] = min(asin_data[asin]["rank_order"], rank)
                except: continue
        return asin_data

    async def _scrape_one_item(self, crawler, item):
        asin, info = item
        return await self._scrape_one_asin_with_retry(crawler, asin, info["categories"], info["rank_order"])


    async def _scrape_one_asin_with_retry(self, crawler, asin, categories, rank_order=0):
        url = f"https://www.amazon.com/dp/{asin}"
        consecutive_empty = 0  # 连续拿到空内容的次数

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                run_cfg = CrawlerRunConfig(
                    cache_mode=CacheMode.BYPASS,
                    magic=True,
                    flatten_shadow_dom=True,
                    js_code=[AMAZON_EXTRACT_JS],
                    wait_until="domcontentloaded",
                    page_timeout=self.page_timeout
                )

                # 第 1 次正常延迟；后续只做短退避（等再久也拿不回空内容）
                if attempt > 1:
                    short_wait = random.randint(10, 20)
                    logger.info(f"  ⏳ {asin} 触发重试 ({attempt}/{MAX_RETRIES})，等待 {short_wait}s...")
                    await asyncio.sleep(short_wait)
                else:
                    delay_range = AMAZON_CONFIG.get("human_delay_range", [2, 5])
                    await asyncio.sleep(random.uniform(delay_range[0], delay_range[1]))

                result = await crawler.arun(url=url, config=run_cfg)

                # 🛡️ 先拿 HTML，不管 success 与否，都进行 CAPTCHA 检测
                raw_html = (result.html or "") if result else ""
                html_lower = raw_html.lower()
                page_title = ((result.metadata or {}).get("title") or "").lower() if result else ""

                is_captcha = (
                    "robot check" in html_lower or
                    "captcha" in html_lower or
                    "verify you are human" in html_lower or
                    "api-services-support@amazon.com" in html_lower or
                    "something went wrong" in page_title or
                    "robot check" in page_title or
                    "tosubmit" in html_lower  # Amazon 低版本验证码表单
                )

                if is_captcha:
                    # 真正的 CAPTCHA：触发长冷却退避
                    cooldown = AMAZON_CONFIG.get("cooldown_period", 60) * attempt + random.randint(20, 60)
                    logger.warning(f"  🚨 {asin} 检测到 CAPTCHA，冷却 {cooldown}s... (Title: {page_title})")
                    logger.info(f"  📄 HTML Snippet: {html_lower[:500].replace(chr(10), ' ')}")
                    await asyncio.sleep(cooldown)
                    continue

                # result.success=False 且不是 CAPTCHA：空内容 / bot 拦截页
                if not result or not result.success:
                    consecutive_empty += 1
                    logger.warning(
                        f"  ⚠️ {asin} 返回空内容 (第 {attempt} 次, 连续空={consecutive_empty}). "
                        f"Title='{page_title}' HTML_len={len(raw_html)}"
                    )
                    # 连续 3 次空：判定该 ASIN 被永久封堵，提前放弃
                    if consecutive_empty >= 3:
                        logger.error(f"  🚫 {asin} 连续 {consecutive_empty} 次空结果，跳过")
                        return None
                    continue

                consecutive_empty = 0  # 拿到有效响应，重置计数器

                # 随机长延迟，模拟真实阅读行为
                await asyncio.sleep(random.uniform(5, 10))

                js_res = self._extract_js_result(result)
                if isinstance(js_res, list) and len(js_res) > 0:
                    js_res = js_res[0]

                details = self._parse_details(asin, result, ", ".join(categories), js_res)

                if details and details.get("title"):
                    if details.get("review_count", 0) < AMAZON_CONFIG.get("min_reviews", 100):
                        return None
                    details["rank_order"] = rank_order
                    return details

            except Exception as e:
                logger.error(f"  ❌ {asin} 运行时异常: {str(e)[:100]}")

        return None


    def _parse_details(self, asin: str, result, category_str: str, js_res: dict) -> dict:
        md = result.markdown or ""
        metadata = result.metadata or {}
        
        # 🛡️ 增强型标题提取：优先使用 JS 结果，次选 metadata，末选正则
        raw_title = ""
        if js_res and isinstance(js_res, dict):
            raw_title = js_res.get("title") or ""
        
        if not raw_title:
            raw_title = metadata.get("title") or ""
            
        title = self.cleanup_title(raw_title)
        title = re.sub(r'^Amazon\.com:\s*', '', title)
        title = re.sub(r'\s-\sKindle\sedition\sby.*$', '', title, flags=re.IGNORECASE)
        
        if not title or "Something went wrong" in title or "Robot Check" in title:
            # 最后的兜底：从 MD 提取
            title_match = re.search(r'#\s*(.*?)\n', md)
            if title_match:
                title = self.cleanup_title(title_match.group(1))

        if not title or "Something went wrong" in title or "Robot Check" in title:
            return None

        cover_url = ""
        if js_res and isinstance(js_res, dict):
            cover_url = js_res.get("old_hires") or ""
            if not cover_url and js_res.get("dynamic"):
                try:
                    dyn_data = json.loads(js_res["dynamic"])
                    img_keys = sorted(dyn_data.keys(), key=len, reverse=True)
                    cover_url = img_keys[0] if img_keys else ""
                except: pass
            if not cover_url: cover_url = js_res.get("src") or ""
        
        if not cover_url:
            m = re.search(r'https://m\.media-amazon\.com/images/I/([^"\s\)]+)', md)
            if m: cover_url = m.group(0)
        
        if cover_url:
            cover_url = re.sub(r'\._.*_\.', '.', cover_url)

        rating = 0.0
        r_match = re.search(r'(\d+\.?\d*)\s+out of 5 stars', md)
        if r_match: rating = float(r_match.group(1))

        review_count = 0
        rev_match = re.search(r'([\d,]+)\s+(?:global\s+)?ratings', md)
        if rev_match: review_count = int(rev_match.group(1).replace(",", ""))

        author = ""
        if js_res and isinstance(js_res, dict):
            author = js_res.get("author") or ""
            # 清洗作者信息 (例如 "by AuthorName (Author)")
            author = re.sub(r'^by\s+', '', author, flags=re.IGNORECASE).strip()
            author = author.split('(')[0].strip()

        if not author:
            auth_match = re.search(r'Kindle edition by (.*?)\.', raw_title, re.IGNORECASE)
            if auth_match: author = auth_match.group(1).strip()
        
        if not author:
            a_match = re.search(r'by\s+([A-Z][A-Za-z.\s]{2,40})', md[:20000])
            if a_match: author = a_match.group(1).strip()

        # 提取 Description (增强版)
        description = ""
        desc_markers = ["Product description", "Book description", "Editorial Reviews"]
        for marker in desc_markers:
            idx = md.find(marker)
            if idx != -1:
                content = md[idx+len(marker):].strip()
                # 截断后续无关章节
                stop_markers = ["Product details", "About the author", "Customer reviews", "Editorial Reviews"]
                first_stop = 3500
                for sm in stop_markers:
                    sm_idx = content.find(sm)
                    if 0 < sm_idx < first_stop:
                        first_stop = sm_idx
                description = content[:first_stop].strip()
                if len(description) > 100:
                    break

        # 提取 Original Tags (面包屑或分类排名)
        original_tags = []
        # 1. 尝试从面包屑提取
        bc_match = re.search(r'Kindle Store\s*[›>]\s*Kindle eBooks\s*[›>]\s*(.*)', md)
        if bc_match:
            tags = [t.strip() for t in re.split(r'[›>]', bc_match.group(1)) if t.strip()]
            original_tags.extend(tags)
        
        # 2. 尝试从 Best Sellers Rank 提取
        rank_sections = re.findall(r'#\d+ in ([\w\s&,]+)\s*\(', md)
        for rs in rank_sections:
            if rs.strip() not in original_tags:
                original_tags.append(rs.strip())

        # 使用 TagMatcher 生成标准标签
        standard_tags = []
        if description or original_tags:
            standard_tags = TagMatcher.match([title, description] + original_tags)

        return {
            "platform": self.platform, "external_id": asin, "title": title, "author": author,
            "book_url": f"https://www.amazon.com/dp/{asin}", "category": category_str, "description": description,
            "rating": rating, "review_count": review_count, "cover_url": cover_url,
            "status": "Completed", "chapters": 0,
            "original_tags": list(set(original_tags)),
            "standard_tags": standard_tags
        }

if __name__ == "__main__":
    crawler = AmazonCrawler()
    asyncio.run(crawler.run())
