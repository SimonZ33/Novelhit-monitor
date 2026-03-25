"""
Amazon 爬虫 - 基于 ASIN 的高效抓取策略
从官方 "See More" 专题页 URL 中提取 ASIN 列表，直接批量访问详情页
无需解析动态列表页，无需 MIN_REVIEWS 过滤
"""

import asyncio
import logging
import sys
import os
from typing import List
from urllib.parse import urlparse, parse_qs

# 将项目根目录添加到路径，以便直接运行
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from playwright.async_api import async_playwright
import re
import random
from crawler.utils.db import Database
from crawler.utils.tag_matcher import TagMatcher
from crawler.utils.stealth_utils import StealthUtils, CookieManager
from crawler.utils.amazon_solver import AmazonSolver

from crawler.config import AMAZON_CONFIG

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 获取配置项
CATEGORIES = AMAZON_CONFIG["categories"]

# 并发控制
MAX_CONCURRENT_DETAILS = 1  # 保持单并发以防火
MAX_RETRIES = AMAZON_CONFIG.get("captcha_retries", 3)
RETRY_DELAY = 5            # 重试间隔（秒）

# 截图保存目录
SCREENSHOT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "debug_screenshots")
os.makedirs(SCREENSHOT_DIR, exist_ok=True)


def extract_asins_from_url(url: str) -> List[str]:
    """从 Amazon "See More" URL 中提取 ASIN 列表"""
    try:
        params = parse_qs(urlparse(url).query)
        asin_str = params.get("asins", [""])[0]
        asins = [a.strip() for a in asin_str.split(",") if a.strip()]
        return asins
    except Exception as e:
        logger.error(f"提取 ASIN 失败: {e}")
        return []


def asin_to_detail_url(asin: str) -> str:
    """将 ASIN 转换为 Amazon 详情页 URL"""
    return f"https://www.amazon.com/dp/{asin}"


class AmazonCrawler:
    """Amazon 爬虫 - ASIN 直接详情页策略"""

    def __init__(self):
        self.browser = None
        self.context = None
        self.cookie_manager = CookieManager()
        self.processed_asins = set()

    async def start(self):
        """启动爬虫流程"""
        logger.info("🚀 Amazon 爬虫启动中 (ASIN策略)...")
        async with async_playwright() as p:
            logger.info("正在启动隐身浏览器...")

            self.browser, self.context = await StealthUtils.setup_stealth_context(
                p,
                headless=True,
                use_real_chrome=False
            )

            await self.cookie_manager.load_cookies(self.context, "amazon")

            # 初始化标签匹配器
            try:
                if TagMatcher.load_rules():
                    logger.info("✅ 标签匹配规则加载成功")
                else:
                    logger.warning("⚠️ 标签规则加载失败，将跳过标签匹配")
            except Exception as e:
                logger.error(f"❌ 加载标签规则时发生异常: {e}")

            # === 第一步：汇总所有分类的 ASIN → 备录每个 ASIN 所属的全部分类 ===
            logger.info("\n📊 汇总所有分类的 ASIN 列表...")
            asin_categories = {}  # {asin: [cat1, cat2, ...]}

            for section_name, genre_links in CATEGORIES.items():
                for genre_name, url in genre_links.items():
                    # 还原为原来的 "Genre Section" 格式以保持数据库一致性
                    # 例如 "Romance popular"
                    full_category_name = f"{genre_name} {section_name.capitalize()}"
                    asins = extract_asins_from_url(url)
                    if not asins:
                        logger.warning(f"⚠️ 分类 {full_category_name} 未提取到 ASIN，跳过")
                        continue
                    
                    for asin in asins:
                        if asin not in asin_categories:
                            asin_categories[asin] = []
                        asin_categories[asin].append(full_category_name)
                    
                    logger.info(f"  - [{full_category_name}]: 提取到 {len(asins)} 个 ASIN")

            total_unique = len(asin_categories)
            multi_cat = sum(1 for cats in asin_categories.values() if len(cats) > 1)
            logger.info(f"✅ 共 {total_unique} 个唯一 ASIN，其中 {multi_cat} 个跨多个分类")

            # === 第二步：每个 ASIN 只抓一次详情页，category 存储所有分类(逗号分隔) ===
            saved = await self.scrape_asins_concurrently(asin_categories)
            logger.info(f"\n✅ 全部完成，共保存 {saved} 条记录")

            # 保存 Cookies
            if self.context:
                await self.cookie_manager.save_cookies(self.context, "amazon")

            if self.browser:
                await self.browser.close()
            logger.info("✅ Amazon 爬虫全部任务完成")
            return saved

    async def scrape_asins_concurrently(self, asin_categories: dict) -> int:
        """并发抓取 ASIN 详情页，每个 ASIN 只抓一次，category 存储所有分类"""
        sem = asyncio.Semaphore(MAX_CONCURRENT_DETAILS)
        batch_data = []

        async def scrape_one(asin: str, categories: List[str]):
            async with sem:
                book_url = asin_to_detail_url(asin)
                category_str = ", ".join(categories)
                
                success = False
                for attempt in range(MAX_RETRIES + 1):
                    try:
                        if attempt > 0:
                            logger.info(f"  🔄 正在重试 {asin} (第 {attempt} 次)...")
                            await StealthUtils.human_like_delay(3000, 6000)
                        else:
                            await StealthUtils.human_like_delay(1500, 3500)

                        details = await self.scrape_book_details(asin, book_url)
                        if not details.get("title"):
                            # 404 或无效 ASIN，直接退出，不重试
                            if details.get("_skip_retries"):
                                logger.info(f"  🚫 跳过 {asin}: ASIN 无效（404）")
                                return
                            if attempt < MAX_RETRIES:
                                continue
                            logger.warning(f"  ⚠️ 跳过 {asin}: 始终未找到标题")
                            return

                        # 评论数过滤
                        min_reviews = AMAZON_CONFIG.get("min_reviews", 100)
                        review_count = details.get("review_count", 0)
                        if review_count < min_reviews:
                            logger.info(f"  ⏭️ 过滤 {asin}: 评论数({review_count}) < {min_reviews}")
                            return

                        full_data = {
                            **details,
                            "platform": "amazon",
                            "book_url": book_url,
                            "category": category_str,
                        }
                        full_data["standard_tags"] = TagMatcher.match(
                            [full_data.get("title", ""), full_data.get("description", "")]
                            + full_data.get("original_tags", [])
                        )
                        batch_data.append(full_data)
                        cat_display = category_str if len(category_str) < 40 else category_str[:37] + "..."
                        logger.info(f"  ✅ [{len(batch_data)}] {details.get('title', asin)[:50]} [{cat_display}]")

                        # 每 5 本书保存一次
                        if len(batch_data) >= 5:
                            saved = Database.bulk_upsert_books(batch_data)
                            logger.info(f"  💾 已自动保存 {saved} 本书到数据库")
                            batch_data.clear()
                        
                        success = True
                        break

                    except Exception as e:
                        logger.error(f"  ❌ 抓取详情失败 {asin} (尝试 {attempt+1}/{MAX_RETRIES+1}): {e}")
                        if "closed" in str(e).lower():
                            # 如果上下文关闭，尝试重新创建浏览器/上下文
                            logger.warning("  🚨 检测到浏览器上下文关闭，稍后尝试恢复...")
                            await asyncio.sleep(5)
                        if attempt >= MAX_RETRIES:
                            return

        await asyncio.gather(*[scrape_one(asin, cats) for asin, cats in asin_categories.items()])

        if batch_data:
            saved = Database.bulk_upsert_books(batch_data)
            return saved
        return 0

    async def scrape_book_details(self, asin: str, book_url: str) -> dict:
        """抓取书籍详情页核心数据"""
        details = {
            "title": "",
            "external_id": asin,
            "author": "",
            "description": "",
            "original_tags": [],
            "series": "",
            "publication_date": "",
            "publisher": "",
            "rating": 0.0,
            "review_count": 0,
            "chapters": 0,
            "cover_url": "",
            "recommendations": [],
        }
        
        if not self.context:
            logger.error("      ❌ 浏览器上下文不存在，跳过当前爬取")
            return details

        page = await self.context.new_page()
        try:
            await page.set_extra_http_headers({"Referer": "https://www.amazon.com/"})
            logger.info(f"      🔍 访问: {book_url}")
            await page.goto(book_url, wait_until="domcontentloaded", timeout=60000)

            # === 404 快速跳过 (无效 ASIN，不重试) ===
            page_title = await page.title()
            page_url = page.url
            if "page not found" in page_title.lower() or "/s?k=" in page_url:
                logger.info(f"      🚫 ASIN {asin} 404 不存在，直接跳过")
                details["_skip_retries"] = True
                return details

            # === 自动化 Bypass 集成 (包含验证码和 'Continue shopping' 挑战) ===
            if await AmazonSolver.is_captcha_page(page):
                success = await AmazonSolver.bypass_if_needed(page, max_retries=MAX_RETRIES)
                if not success:
                    # 保存诊断截图
                    screenshot_path = os.path.join(SCREENSHOT_DIR, f"blocked_{asin}.png")
                    await page.screenshot(path=screenshot_path)
                    logger.warning(f"      ⚠️ 验证码/挑战绕过失败，截图已保存: {screenshot_path}")
                    return details

            # 模拟一点人类滚动行为
            if random.random() > 0.5:
                await StealthUtils.smooth_scroll(page, scroll_times=1)

            await asyncio.sleep(2)

            # ── 书名 ──────────────────────────────────────────
            title_el = await page.query_selector("#productTitle, #ebooksProductTitle, .kindle-title")
            if title_el:
                details["title"] = (await title_el.inner_text()).strip()

            # ── 作者 ──────────────────────────────────────────
            author_el = await page.query_selector(".author .a-link-normal, #bylineInfo .a-link-normal")
            if author_el:
                details["author"] = (await author_el.inner_text()).strip()

            # ── 评分 ──────────────────────────────────────────
            rating_el = await page.query_selector("#acrPopover .a-icon-alt, span.a-icon-alt")
            if rating_el:
                rating_text = (await rating_el.inner_text()).strip()
                m = re.search(r"(\d+\.?\d*)", rating_text)
                if m:
                    details["rating"] = float(m.group(1))

            # ── 评论数 ────────────────────────────────────────
            review_el = await page.query_selector("#acrCustomerReviewText, #acrCustomerReviewLink")
            if review_el:
                review_text = (await review_el.inner_text()).replace(",", "")
                m = re.search(r"(\d+)", review_text)
                if m:
                    details["review_count"] = int(m.group(1))

            # ── 章节/页数 (Print Length) ─────────────────────
            pages_el = await page.query_selector(
                "#rpi-attribute-book_details-ebook_pages .rpi-attribute-value span, "
                "#rpi-attribute-book_details-fiona_pages .rpi-attribute-value span"
            )
            if pages_el:
                pages_text = (await pages_el.inner_text()).strip()
                m = re.search(r"(\d+)", pages_text)
                if m:
                    details["chapters"] = int(m.group(1))

            if not details.get("chapters"):
                dt = await page.evaluate(
                    "() => document.querySelector('#detailBullets_feature_div, #productDetailsTable')?.innerText || ''"
                )
                m = re.search(r"Print length\s*[:：]\s*(\d+)", dt)
                if m:
                    details["chapters"] = int(m.group(1))

            # ── 系列信息 ──────────────────────────────────────
            series_el = await page.query_selector(
                "#rpi-attribute-book_details-series .rpi-attribute-value span, "
                "#bookSeriesInternalLink, #seriesInternalLink"
            )
            if series_el:
                details["series"] = (await series_el.inner_text()).strip()

            # ── 出版日期 ──────────────────────────────────────
            pub_date_el = await page.query_selector(
                "#rpi-attribute-book_details-publication_date .rpi-attribute-value span"
            )
            if pub_date_el:
                details["publication_date"] = (await pub_date_el.inner_text()).strip()

            if not details["publication_date"]:
                dt = await page.evaluate(
                    "() => document.querySelector('#detailBullets_feature_div, #productDetailsTable')?.innerText || ''"
                )
                # 支持多种格式: "March 19, 2026", "Mar 19, 2026", "19 Mar 2026", "2026-03-19"
                patterns = [
                    r"Publication date\s*[:：]\s*([A-Z][a-z]+\s+\d{1,2},\s+\d{4})",
                    r"Publication date\s*[:：]\s*(\d{1,2}\s+[A-Z][a-z]+\s+\d{4})",
                    r"Publication date\s*[:：]\s*(\d{4}-\d{2}-\d{2})",
                    r"Release date\s*[:：]\s*([A-Z][a-z]+\s+\d{1,2},\s+\d{4})"
                ]
                for pattern in patterns:
                    m = re.search(pattern, dt, re.IGNORECASE)
                    if m:
                        details["publication_date"] = m.group(1).strip()
                        break

            # ── 出版商 ────────────────────────────────────────
            pub_el = await page.query_selector(
                "#rpi-attribute-book_details-publisher .rpi-attribute-value span"
            )
            if pub_el:
                details["publisher"] = (await pub_el.inner_text()).strip()

            # ── 描述 ──────────────────────────────────────────
            desc_el = await page.query_selector("#bookDescription_feature_div, #item_description")
            if desc_el:
                details["description"] = (await desc_el.inner_text()).strip()

            # ── 封面图 ────────────────────────────────────────
            cover_el = await page.query_selector(
                "#imgBlkFront, #ebooksImgBlkFront, #main-image, #landingImage, #imgTagWrapperId img"
            )
            if cover_el:
                cover_url = (
                    await cover_el.get_attribute("data-old-hires")
                    or await cover_el.get_attribute("data-a-dynamic-image")
                    or await cover_el.get_attribute("src")
                )
                if cover_url and cover_url.startswith("{"):
                    try:
                        import json
                        img_dict = json.loads(cover_url)
                        cover_url = list(img_dict.keys())[-1]
                    except Exception:
                        pass
                details["cover_url"] = cover_url or ""

            if not details["title"]:
                # 保存未找到标题的截图以便调试
                screenshot_path = os.path.join(SCREENSHOT_DIR, f"notitle_{asin}.png")
                await page.screenshot(path=screenshot_path, full_page=True)
                logger.debug(f"      📸 [DEBUG] 未找到标题，已保存截图: {screenshot_path}")

            if details["title"]:
                logger.debug(
                    f"      ✅ 书名: {details['title'][:40]} | "
                    f"评分: {details['rating']} | 评论: {details['review_count']}"
                )

            # ── 连载状态 ──────────────────────────────────────
            # Amazon Kindle 通过系列名称或页面文本中的关键字判断是否完结
            series_str = details.get("series", "").lower()
            page_text = await page.evaluate("() => document.body.innerText")
            is_completed = (
                "complete series" in series_str
                or "complete novel" in series_str
                or "complete series" in page_text.lower()
                or "complete collection" in page_text.lower()
                or "the complete" in page_text.lower()[:500]
            )
            details["status"] = "Completed" if is_completed else "Ongoing"
            details["is_completed"] = is_completed

        except Exception as e:
            logger.error(f"      ❌ 详情页解析异常 {asin}: {e}")
        finally:
            try:
                await page.close()
            except:
                pass
        return details


if __name__ == "__main__":
    crawler = AmazonCrawler()
    asyncio.run(crawler.start())
