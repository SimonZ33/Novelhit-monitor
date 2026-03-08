import asyncio
import logging
import sys
import os

# 添加项目根目录到路径
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crawler.platforms.joyread import JoyreadCrawler
from crawler.config import JOYREAD_CONFIG

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

async def smoke_test_joyread():
    """Joyread 冒烟测试：只抓取一个分类的前几本书"""
    logger.info("🧪 开始 Joyread 冒烟测试...")
    
    # 临时修改配置，仅测试一个分类，减少翻页
    test_config = {
        "concurrency": 2,
        "max_books": 5,
        "categories": {
            "Werewolf": "https://www.joyread.com/genre?category=Werewolf"
        }
    }
    
    # 我们需要 hack 一下 JOYREAD_CONFIG 或者直接手动调用
    # 鉴于 JoyreadCrawler 内部直接引用了 JOYREAD_CONFIG，
    # 我们直接实例化并手动调用内部方法
    
    crawler = JoyreadCrawler()
    try:
        await crawler._init_browser()
        
        # 仅测试一个分类
        cat_name = "Werewolf"
        cat_url = test_config["categories"][cat_name]
        
        logger.info(f"🎯 正在测试分类: {cat_name}")
        await crawler._crawl_category(cat_name, cat_url)
        
        logger.info("✨ 冒烟测试流程执行完毕。")
    except Exception as e:
        logger.error(f"❌ 测试过程中出错: {e}")
    finally:
        if crawler.browser:
            await crawler.browser.close()

if __name__ == "__main__":
    asyncio.run(smoke_test_joyread())
