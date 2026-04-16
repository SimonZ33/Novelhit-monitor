"""
反爬虫工具类 - 浏览器指纹隐藏和人类行为模拟
基于 agent-browser skill 最佳实践 
"""

import random
import asyncio
import json
from pathlib import Path
from playwright.async_api import BrowserContext, Page


class StealthUtils:
    """反检测工具类 - 集成所有反爬虫措施"""
    
    # 真实的浏览器特征 (更新至 2024+ 常用 UA)
    REAL_USER_AGENTS = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:135.0) Gecko/20100101 Firefox/135.0",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:135.0) Gecko/20100101 Firefox/135.0",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36 Edg/133.0.0.0"
    ]
    
    # 隐身脚本 - 隐藏自动化特征
    STEALTH_SCRIPT = """
    // 隐藏 webdriver
    Object.defineProperty(navigator, 'webdriver', {
        get: () => undefined
    });
    
    // 覆盖 plugins
    Object.defineProperty(navigator, 'plugins', {
        get: () => [
            {
                0: {type: "application/x-google-chrome-pdf", suffixes: "pdf", description: "Portable Document Format"},
                description: "Portable Document Format",
                filename: "internal-pdf-viewer",
                length: 1,
                name: "Chrome PDF Plugin"
            },
            {
                0: {type: "application/pdf", suffixes: "pdf", description: ""},
                description: "",
                filename: "mhjfbmdgcfjbbpaeojofohoefgiehjai",
                length: 1,
                name: "Chrome PDF Viewer"
            }
        ]
    });
    
    // 覆盖 languages
    Object.defineProperty(navigator, 'languages', {
        get: () => ['en-US', 'en']
    });
    
    // 覆盖 permissions
    const originalQuery = window.navigator.permissions.query;
    window.navigator.permissions.query = (parameters) => (
        parameters.name === 'notifications' ?
            Promise.resolve({ state: Notification.permission }) :
            originalQuery(parameters)
    );
    
    // Chrome runtime
    window.chrome = {
        runtime: {}
    };
    
    // 添加真实的 iframe 属性
    Object.defineProperty(HTMLIFrameElement.prototype, 'contentWindow', {
        get: function() {
            return window;
        }
    });
    """
    
    @staticmethod
    async def setup_stealth_context(playwright, headless=False, use_real_chrome=False):
        """
        创建隐身浏览器上下文
        
        Args:
            playwright: Playwright 实例
            headless: 是否无头模式
            use_real_chrome: 是否使用真实Chrome（需要已安装）
        
        Returns:
            (browser, context) 元组
        """
        # 启动参数 - 隐藏自动化特征
        launch_args = [
            "--disable-blink-features=AutomationControlled",
            "--no-sandbox",
            "--disable-infobars",
            "--disable-dev-shm-usage",
            "--disable-web-security",
            "--disable-features=IsolateOrigins,site-per-process",
            "--allow-running-insecure-content",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-setuid-sandbox",
            "--disable-accelerated-2d-canvas",
            "--disable-gpu"
        ]
        
        launch_options = {
            "headless": headless,
            "args": launch_args,
            "ignore_default_args": ["--enable-automation"],
        }
        
        # 使用真实Chrome
        if use_real_chrome:
            launch_options["channel"] = "chrome"
        
        browser = await playwright.chromium.launch(**launch_options)
        
        # 创建上下文
        context = await browser.new_context(
            user_agent=random.choice(StealthUtils.REAL_USER_AGENTS),
            viewport={'width': 1920, 'height': 1080},
            locale="en-US",
            timezone_id="America/New_York",
            permissions=["geolocation", "notifications"],
            geolocation={"longitude": -74.006, "latitude": 40.7128},  # New York
            color_scheme="light",
            extra_http_headers={
                "Accept-Language": "en-US,en;q=0.9",
                "Accept-Encoding": "gzip, deflate, br",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
                "Sec-Fetch-Dest": "document",
                "Sec-Fetch-Mode": "navigate",
                "Sec-Fetch-Site": "none",
                "Sec-Fetch-User": "?1",
                "Upgrade-Insecure-Requests": "1"
            }
        )
        
        # 注入隐身脚本
        await context.add_init_script(StealthUtils.STEALTH_SCRIPT)
        
        return browser, context
    
    @staticmethod
    async def human_like_delay(min_ms=1000, max_ms=3000):
        """人类般的随机延迟"""
        await asyncio.sleep(random.uniform(min_ms / 1000, max_ms / 1000))
    
    @staticmethod
    async def random_mouse_move(page: Page, movements=5):
        """
        随机鼠标移动 - 模拟人类浏览行为
        
        Args:
            page: Playwright Page 对象
            movements: 移动次数
        """
        for _ in range(movements):
            x = random.randint(100, 1800)
            y = random.randint(100, 900)
            await page.mouse.move(x, y)
            await asyncio.sleep(random.uniform(0.1, 0.3))
    
    @staticmethod
    async def smooth_scroll(page: Page, scroll_times=3, direction="down"):
        """
        平滑滚动 - 模拟真实滚动行为
        
        Args:
            page: Playwright Page 对象
            scroll_times: 滚动次数
            direction: 方向 "down" 或 "up"
        """
        for i in range(scroll_times):
            # 随机滚动距离
            if direction == "down":
                scroll_amount = random.randint(300, 800)
            else:
                scroll_amount = -random.randint(300, 800)
            
            # 分步滚动，更自然
            steps = random.randint(3, 6)
            for step in range(steps):
                await page.evaluate(f"window.scrollBy(0, {scroll_amount / steps})")
                await asyncio.sleep(random.uniform(0.05, 0.15))
            
            # 随机停顿（阅读时间）
            await asyncio.sleep(random.uniform(1.5, 3.5))
    
    @staticmethod
    async def random_page_interaction(page: Page):
        """
        随机页面交互 - 增加真实性
        
        包括：随机点击、hover、滚动
        """
        actions = [
            lambda: StealthUtils.random_mouse_move(page, movements=3),
            lambda: page.mouse.wheel(0, random.randint(50, 200)),
            lambda: asyncio.sleep(random.uniform(1, 3))
        ]
        
        action = random.choice(actions)
        try:
            await action()
        except:
            pass
    
    @staticmethod
    async def wait_for_load(page: Page, wait_for_selector=None, timeout=30000):
        """
        智能等待页面加载
        
        Args:
            page: Playwright Page 对象
            wait_for_selector: 等待的选择器（可选）
            timeout: 超时时间（毫秒）
        """
        try:
            # 等待网络空闲
            await page.wait_for_load_state("networkidle", timeout=timeout)
            
            # 如果指定了选择器，等待选择器
            if wait_for_selector:
                await page.wait_for_selector(wait_for_selector, timeout=timeout)
            
            # 额外的随机等待（模拟阅读）
            await StealthUtils.human_like_delay(1000, 2000)
            
        except Exception as e:
            # 超时不算严重错误
            pass
    
    @staticmethod
    async def bypass_cloudflare_challenge(page: Page, max_wait=120):
        """
        尝试绕过 Cloudflare 验证（增强版）
        
        使用新的CloudflareBypass类，支持：
        1. Cloudflare挑战页面（代理保护）
        2. Turnstile验证码小部件（表单保护）
        
        Args:
            page: Playwright Page 对象
            max_wait: 最大等待时间（秒）
        
        Returns:
            bool: 是否成功通过验证
        """
        try:
            # 导入新的Cloudflare绕过工具
            from crawler.utils.cloudflare_bypass import CloudflareBypass
            
            print("🔍 检测 Cloudflare 验证...", flush=True)
            
            # 使用新的智能绕过方法
            result = await CloudflareBypass.bypass(page, max_wait)
            
            if result:
                print("✅ Cloudflare 验证已通过！", flush=True)
            else:
                print("❌ Cloudflare 验证失败", flush=True)
            
            return result
            
        except ImportError:
            # 如果导入失败，使用旧的简单方法
            print("⚠️ 使用简化的Cloudflare绕过方法", flush=True)
            
            for attempt in range(max_wait // 2):
                title = await page.title()
                
                if "Just a moment" in title or "Cloudflare" in title.lower():
                    print(f"⚠️ Cloudflare 验证页面检测到 (尝试 {attempt + 1}/{max_wait // 2})", flush=True)
                    
                    try:
                        checkbox = await page.query_selector("input[type='checkbox']")
                        if checkbox:
                            await checkbox.click()
                            print("   ✓ 点击了验证框", flush=True)
                    except:
                        pass
                    
                    await asyncio.sleep(2)
                    
                    new_title = await page.title()
                    if "Just a moment" not in new_title and "Cloudflare" not in new_title.lower():
                        print("✅ Cloudflare 验证已通过！", flush=True)
                        return True
                else:
                    return True
            
            print("❌ Cloudflare 验证超时", flush=True)
            return False


class CookieManager:
    """Cookies 持久化管理"""
    
    def __init__(self, storage_dir=None):
        if storage_dir is None:
            # 使用项目根目录下的 .cookies 文件夹
            root_dir = Path(__file__).parent.parent.parent.absolute()
            storage_dir = root_dir / "crawler" / ".cookies"
        
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(exist_ok=True)
    
    def get_cookie_file(self, platform: str):
        """获取平台的 Cookie 文件路径"""
        return self.storage_dir / f"{platform}_cookies.json"
    
    async def save_cookies(self, context: BrowserContext, platform: str):
        """保存 Cookies"""
        try:
            cookies = await context.cookies()
            cookie_file = self.get_cookie_file(platform)
            
            with open(cookie_file, 'w', encoding='utf-8') as f:
                json.dump(cookies, f, indent=2)
            
            print(f"✅ Cookies 已保存: {cookie_file}", flush=True)
            return True
        except Exception as e:
            print(f"❌ 保存 Cookies 失败: {e}", flush=True)
            return False
    
    async def load_cookies(self, context: BrowserContext, platform: str):
        """加载 Cookies"""
        try:
            cookie_file = self.get_cookie_file(platform)
            
            if not cookie_file.exists():
                print(f"ℹ️ 没有找到 {platform} 的 Cookies", flush=True)
                return False
            
            with open(cookie_file, 'r', encoding='utf-8') as f:
                cookies = json.load(f)
            
            await context.add_cookies(cookies)
            print(f"✅ Cookies 已加载: {cookie_file}", flush=True)
            return True
        except Exception as e:
            print(f"❌ 加载 Cookies 失败: {e}", flush=True)
            return False
    
    def clear_cookies(self, platform: str = None):
        """清除 Cookies"""
        try:
            if platform:
                cookie_file = self.get_cookie_file(platform)
                if cookie_file.exists():
                    cookie_file.unlink()
                    print(f"✅ 已清除 {platform} 的 Cookies", flush=True)
            else:
                # 清除所有
                for cookie_file in self.storage_dir.glob("*_cookies.json"):
                    cookie_file.unlink()
                print("✅ 已清除所有 Cookies", flush=True)
            return True
        except Exception as e:
            print(f"❌ 清除 Cookies 失败: {e}", flush=True)
            return False


# 便捷函数
async def create_stealth_browser(playwright, headless=False, use_real_chrome=False):
    """快速创建隐身浏览器"""
    return await StealthUtils.setup_stealth_context(
        playwright, 
        headless=headless,
        use_real_chrome=use_real_chrome
    )
