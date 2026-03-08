"""
Amazon 验证码本地识别工具
使用 amazoncaptcha 库进行本地 OCR 识别，无需外部 API
"""

import logging
import asyncio
from amazoncaptcha import AmazonCaptcha
from playwright.async_api import Page, TimeoutError

logger = logging.getLogger(__name__)

class AmazonSolver:
    """Amazon 验证码识别与绕过"""

    @staticmethod
    async def is_captcha_page(page: Page) -> bool:
        """检测当前页面是否为验证码或挑战页面"""
        try:
            title = (await page.title()) or ""
            content = (await page.content()) or ""
            
            # 特征词：Robot Check, Enter characters, captcha, Continue shopping, validateCaptcha
            indicators = [
                "robot check",
                "enter the characters you see below",
                "sorry, we just need to make sure you're not a robot",
                "click the button below to continue shopping",
                "validatecaptcha"
            ]
            
            is_blocked = any(ind in title.lower() or ind in content.lower() for ind in indicators)
            if is_blocked:
                logger.info(f"🚨 检测到 Amazon 验证码或挑战页面 (Title: '{title}')")
            else:
                # 记录开头一小段内容用于调试
                snippet = content[:500].replace('\n', ' ')
                logger.debug(f"🔍 暂未检测到阻塞 (Title: '{title}', Snippet: {snippet})")
                
            return is_blocked
        except Exception as e:
            logger.error(f"检测页面状态失败: {e}")
            return False

    @staticmethod
    async def handle_challenges(page: Page) -> bool:
        """处理非 OCR 的挑战（如 'Continue shopping' 按钮）"""
        try:
            # 查找 'Continue shopping' 按钮
            continue_btn = await page.query_selector("button.a-button-text, .a-button-primary button")
            if continue_btn:
                btn_text = await continue_btn.inner_text()
                if "continue shopping" in btn_text.lower():
                    logger.info("✨ 发现 'Continue shopping' 按钮，正在点击...")
                    await continue_btn.click()
                    await page.wait_for_load_state("networkidle", timeout=10000)
                    return True
            return False
        except Exception as e:
            logger.error(f"处理挑战失败: {e}")
            return False

    @staticmethod
    async def solve_captcha(page: Page) -> bool:
        """
        尝试识别并提交验证码
        
        Returns:
            bool: 是否成功提交并跳转（不保证识别正确，仅代表提交动作完成）
        """
        try:
            # 1. 查找验证码图片 URL
            # 通常在 <img> 标签中，且 src 包含 captcha
            img_el = await page.query_selector("img[src*='captcha']")
            if not img_el:
                logger.warning("❌ 未找到验证码图片元素")
                return False
            
            captcha_url = await img_el.get_attribute("src")
            if not captcha_url:
                logger.warning("❌ 无法获取验证码图片 URL")
                return False
            
            logger.info(f"📸 正在识别验证码: {captcha_url}")
            
            # 2. 使用库进行本地识别
            captcha = AmazonCaptcha.fromlink(captcha_url)
            solution = captcha.solve()
            
            if not solution or solution == "Not Solved":
                logger.warning("❌ 验证码识别失败")
                return False
            
            logger.info(f"✅ 识别结果: {solution}")
            
            # 3. 填写并提交
            # 输入框通常是 #captchacharacters
            input_el = await page.query_selector("#captchacharacters")
            if input_el:
                await input_el.fill(solution)
                await asyncio.sleep(1) # 模拟停顿
                
                # 提交按钮
                submit_btn = await page.query_selector("button[type='submit']")
                if submit_btn:
                    await submit_btn.click()
                    logger.info("🚀 验证码已提交，等待页面跳转...")
                    await page.wait_for_load_state("networkidle", timeout=10000)
                    return True
                else:
                    # 尝试回车
                    await page.keyboard.press("Enter")
                    return True
            
            return False
            
        except Exception as e:
            logger.error(f"识别或提交验证码异常: {e}")
            return False

    @staticmethod
    async def bypass_if_needed(page: Page, max_retries: int = 3) -> bool:
        """如果需要，尝试绕过验证码或挑战"""
        for i in range(max_retries):
            if await AmazonSolver.is_captcha_page(page):
                logger.info(f"🔄 尝试绕过验证码/挑战 (第 {i+1}/{max_retries} 次)...")
                
                # 首先检查是否有 OCR 验证码图片
                if await page.query_selector("img[src*='captcha']"):
                    success = await AmazonSolver.solve_captcha(page)
                else:
                    # 否则视为按钮挑战
                    success = await AmazonSolver.handle_challenges(page)
                
                if success:
                    # 再次检查是否还在阻塞页面
                    await asyncio.sleep(2)
                    if not await AmazonSolver.is_captcha_page(page):
                        logger.info("✨ 验证码/挑战绕过成功！")
                        return True
                    else:
                        logger.warning("⚠️ 绕过动作已执行但仍被阻塞，准备重试...")
                else:
                    await asyncio.sleep(2)
            else:
                return True # 不需要绕过或已成功跳转
        
        return not await AmazonSolver.is_captcha_page(page)

if __name__ == "__main__":
    # 简单测试逻辑
    pass
