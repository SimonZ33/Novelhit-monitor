"""
Cloudflare Turnstile 验证码绕过工具
支持两种类型：
1. 独立Turnstile验证码（表单保护）
2. Cloudflare挑战页面（代理保护）
"""

import asyncio
import logging
from playwright.async_api import Page, TimeoutError as PlaywrightTimeout

logger = logging.getLogger(__name__)


class CloudflareBypass:
    """Cloudflare Turnstile 验证码绕过"""
    
    # Cloudflare 验证页面特征
    CF_CHALLENGE_INDICATORS = [
        "Just a moment",
        "Checking your browser",
        "DDoS protection by Cloudflare",
        "Cloudflare Ray ID",
        "cf-browser-verification",
        "cf_chl_opt"
    ]
    
    # Turnstile 验证码选择器
    TURNSTILE_SELECTORS = [
        "iframe[src*='challenges.cloudflare.com']",
        "iframe[src*='turnstile']",
        "div.cf-turnstile",
        "input[name='cf-turnstile-response']",
        "#cf-turnstile",
        "[data-sitekey]"
    ]
    
    # 验证成功的标志
    SUCCESS_INDICATORS = [
        "cf_clearance",  # Cookie名称
        "cf-chl-bypass"
    ]
    
    @staticmethod
    async def detect_cloudflare(page: Page) -> dict:
        """
        检测Cloudflare验证类型
        
        Returns:
            {
                'has_challenge': bool,
                'challenge_type': 'turnstile_widget' | 'challenge_page' | None,
                'details': str
            }
        """
        result = {
            'has_challenge': False,
            'challenge_type': None,
            'details': ''
        }
        
        try:
            # 获取页面内容
            title = await page.title()
            content = await page.content()
            url = page.url
            
            # 检查是否为挑战页面
            is_challenge_page = any(indicator in title or indicator in content 
                                   for indicator in CloudflareBypass.CF_CHALLENGE_INDICATORS)
            
            if is_challenge_page:
                result['has_challenge'] = True
                result['challenge_type'] = 'challenge_page'
                result['details'] = f"检测到Cloudflare挑战页面: {title}"
                logger.info(f"🔍 {result['details']}")
                return result
            
            # 检查是否有Turnstile小部件
            for selector in CloudflareBypass.TURNSTILE_SELECTORS:
                try:
                    element = await page.query_selector(selector)
                    if element:
                        result['has_challenge'] = True
                        result['challenge_type'] = 'turnstile_widget'
                        result['details'] = f"检测到Turnstile验证码小部件: {selector}"
                        logger.info(f"🔍 {result['details']}")
                        return result
                except:
                    continue
            
            # 检查是否有cf_clearance cookie（已通过验证）
            cookies = await page.context.cookies()
            has_clearance = any(c['name'] == 'cf_clearance' for c in cookies)
            
            if has_clearance:
                logger.info("✅ 已有cf_clearance cookie，无需验证")
            
        except Exception as e:
            logger.error(f"检测Cloudflare时出错: {e}")
        
        return result
    
    @staticmethod
    async def bypass_challenge_page(page: Page, max_wait: int = 120) -> bool:
        """
        绕过Cloudflare挑战页面
        
        策略：
        1. 等待自动验证（Cloudflare通常会自动通过）
        2. 模拟人类行为（鼠标移动、等待）
        3. 检测验证是否完成
        
        Args:
            page: Playwright Page对象
            max_wait: 最大等待时间（秒）
        
        Returns:
            bool: 是否成功通过
        """
        logger.info("🔄 尝试绕过Cloudflare挑战页面...")
        
        start_time = asyncio.get_event_loop().time()
        check_interval = 2  # 每2秒检查一次
        
        while (asyncio.get_event_loop().time() - start_time) < max_wait:
            try:
                # 模拟人类行为
                await CloudflareBypass._simulate_human_behavior(page)
                
                # 等待一段时间
                await asyncio.sleep(check_interval)
                
                # 检查是否通过验证
                detection = await CloudflareBypass.detect_cloudflare(page)
                
                if not detection['has_challenge']:
                    logger.info("✅ Cloudflare挑战页面已通过！")
                    return True
                
                # 检查URL是否改变（可能已跳转）
                current_url = page.url
                if not any(indicator in await page.title() 
                          for indicator in CloudflareBypass.CF_CHALLENGE_INDICATORS):
                    logger.info("✅ 页面已跳转，验证通过！")
                    return True
                
                elapsed = int(asyncio.get_event_loop().time() - start_time)
                logger.debug(f"⏳ 等待验证通过... ({elapsed}/{max_wait}秒)")
                
            except Exception as e:
                logger.error(f"绕过过程中出错: {e}")
                await asyncio.sleep(check_interval)
        
        logger.error(f"❌ Cloudflare挑战页面验证超时 ({max_wait}秒)")
        return False
    
    @staticmethod
    async def bypass_turnstile_widget(page: Page, max_wait: int = 60) -> bool:
        """
        绕过Turnstile验证码小部件
        
        策略：
        1. 查找iframe
        2. 尝试点击验证框
        3. 等待验证完成
        
        Args:
            page: Playwright Page对象
            max_wait: 最大等待时间（秒）
        
        Returns:
            bool: 是否成功通过
        """
        logger.info("🔄 尝试绕过Turnstile验证码小部件...")
        
        try:
            # 策略1: 查找并点击Turnstile iframe
            iframe_found = False
            for selector in CloudflareBypass.TURNSTILE_SELECTORS:
                try:
                    # 等待iframe加载
                    await page.wait_for_selector(selector, timeout=5000)
                    
                    # 尝试获取iframe
                    if 'iframe' in selector:
                        frames = list(page.frames)  # 转换为列表
                        for frame in frames:
                            if 'turnstile' in frame.url or 'challenges.cloudflare' in frame.url:
                                logger.info(f"✓ 找到Turnstile iframe: {frame.url}")
                                iframe_found = True
                                
                                # 等待iframe内容加载
                                await asyncio.sleep(2)
                                
                                # 尝试在iframe中查找并点击验证框
                                try:
                                    checkbox = await frame.query_selector("input[type='checkbox']")
                                    if checkbox:
                                        await checkbox.click()
                                        logger.info("✓ 点击了验证框")
                                        await asyncio.sleep(2)
                                except Exception as e:
                                    logger.debug(f"点击验证框失败: {e}")
                                
                                break
                    else:
                        # 非iframe的Turnstile元素
                        element = await page.query_selector(selector)
                        if element:
                            logger.info(f"✓ 找到Turnstile元素: {selector}")
                            # 尝试点击
                            try:
                                await element.click()
                                logger.info("✓ 点击了Turnstile元素")
                                await asyncio.sleep(2)
                            except:
                                pass
                            iframe_found = True
                            break
                    
                    if iframe_found:
                        break
                        
                except PlaywrightTimeout:
                    continue
                except Exception as e:
                    logger.debug(f"处理选择器 {selector} 时出错: {e}")
                    continue
            
            # 策略2: 等待验证完成
            start_time = asyncio.get_event_loop().time()
            while (asyncio.get_event_loop().time() - start_time) < max_wait:
                # 检查是否有cf-turnstile-response（验证成功的标志）
                try:
                    response_input = await page.query_selector("input[name='cf-turnstile-response']")
                    if response_input:
                        value = await response_input.get_attribute("value")
                        if value and len(value) > 0:
                            logger.info("✅ Turnstile验证码已完成！")
                            return True
                except:
                    pass
                
                # 检查验证码是否消失
                detection = await CloudflareBypass.detect_cloudflare(page)
                if not detection['has_challenge']:
                    logger.info("✅ Turnstile验证码已通过！")
                    return True
                
                await asyncio.sleep(2)
            
            logger.warning(f"⚠️ Turnstile验证码超时 ({max_wait}秒)")
            return False
            
        except Exception as e:
            logger.error(f"绕过Turnstile小部件时出错: {e}")
            return False
    
    @staticmethod
    async def bypass(page: Page, max_wait: int = 120) -> bool:
        """
        智能绕过Cloudflare验证
        自动检测验证类型并使用相应策略
        
        Args:
            page: Playwright Page对象
            max_wait: 最大等待时间（秒）
        
        Returns:
            bool: 是否成功通过
        """
        # 检测Cloudflare类型
        detection = await CloudflareBypass.detect_cloudflare(page)
        
        if not detection['has_challenge']:
            logger.info("✅ 无需Cloudflare验证")
            return True
        
        # 根据类型选择策略
        if detection['challenge_type'] == 'challenge_page':
            return await CloudflareBypass.bypass_challenge_page(page, max_wait)
        elif detection['challenge_type'] == 'turnstile_widget':
            return await CloudflareBypass.bypass_turnstile_widget(page, max_wait // 2)
        else:
            logger.warning("⚠️ 未知的Cloudflare验证类型")
            return False
    
    @staticmethod
    async def _simulate_human_behavior(page: Page):
        """模拟人类行为"""
        try:
            # 随机鼠标移动
            import random
            x = random.randint(100, 800)
            y = random.randint(100, 600)
            await page.mouse.move(x, y)
            
            # 随机小幅滚动
            scroll = random.randint(-100, 100)
            await page.evaluate(f"window.scrollBy(0, {scroll})")
            
        except Exception as e:
            logger.debug(f"模拟人类行为时出错: {e}")
    
    @staticmethod
    async def wait_for_clearance_cookie(page: Page, max_wait: int = 120) -> bool:
        """
        等待cf_clearance cookie出现
        
        Args:
            page: Playwright Page对象
            max_wait: 最大等待时间（秒）
        
        Returns:
            bool: 是否获得cookie
        """
        logger.info("⏳ 等待cf_clearance cookie...")
        
        start_time = asyncio.get_event_loop().time()
        
        while (asyncio.get_event_loop().time() - start_time) < max_wait:
            cookies = await page.context.cookies()
            
            for cookie in cookies:
                if cookie['name'] == 'cf_clearance':
                    logger.info(f"✅ 获得cf_clearance cookie: {cookie['value'][:20]}...")
                    return True
            
            await asyncio.sleep(2)
        
        logger.warning(f"⚠️ 未获得cf_clearance cookie ({max_wait}秒)")
        return False


# 便捷函数
async def bypass_cloudflare(page: Page, max_wait: int = 120) -> bool:
    """
    便捷函数：绕过Cloudflare验证
    
    Args:
        page: Playwright Page对象
        max_wait: 最大等待时间（秒）
    
    Returns:
        bool: 是否成功通过
    """
    return await CloudflareBypass.bypass(page, max_wait)
