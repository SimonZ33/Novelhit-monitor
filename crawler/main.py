"""
小说竞对监控平台 - 爬虫入口脚本
对齐 Quiz_monitor 结构
"""

import sys
import os
import asyncio
import logging

# 添加项目根目录到路径
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# 飞书机器人
from crawler.utils.feishu import FeishuBot
from crawler.utils.db import Database
import time


async def run_amazon():
    """运行Amazon爬虫"""
    try:
        from crawler.platforms.amazon import AmazonCrawler
        logger.info("🚀 启动 Amazon 爬虫...")
        crawler = AmazonCrawler()
        count = await crawler.start()
        logger.info(f"✅ Amazon 爬虫完成，处理 {count} 本书籍")
        return count
    except Exception as e:
        logger.error(f"❌ Amazon 爬虫失败: {e}")
        return 0


async def run_wattpad():
    """运行Wattpad爬虫"""
    try:
        from crawler.platforms.wattpad import WattpadCrawler
        logger.info("🚀 启动 Wattpad 爬虫...")
        crawler = WattpadCrawler()
        count = await crawler.start()
        logger.info(f"✅ Wattpad 爬虫完成，处理 {count} 本书籍")
        return count
    except Exception as e:
        logger.error(f"❌ Wattpad 爬虫失败: {e}")
        return 0


async def run_epub():
    """运行Epub爬虫"""
    try:
        from crawler.platforms.epub import EpubCrawler
        logger.info("🚀 启动 Epub 爬虫...")
        crawler = EpubCrawler()
        count = await crawler.start()
        logger.info(f"✅ Epub 爬虫完成，处理 {count} 本书籍")
        return count
    except Exception as e:
        logger.error(f"❌ Epub 爬虫失败: {e}")
        return 0


async def run_galatea():
    """运行Galatea爬虫"""
    try:
        from crawler.platforms.galatea import GalateaCrawler
        logger.info("🚀 启动 Galatea 爬虫...")
        crawler = GalateaCrawler()
        count = await crawler.start()
        logger.info(f"✅ Galatea 爬虫完成，处理 {count} 本书籍")
        return count
    except Exception as e:
        logger.error(f"❌ Galatea 爬虫失败: {e}")
        return 0


async def run_goodnovel():
    """运行GoodNovel爬虫"""
    try:
        from crawler.platforms.goodnovel import GoodNovelCrawler
        logger.info("🚀 启动 GoodNovel 爬虫...")
        crawler = GoodNovelCrawler()
        count = await crawler.run()
        logger.info(f"✅ GoodNovel 爬虫完成，处理 {count} 本书籍")
        return count
    except Exception as e:
        logger.error(f"❌ GoodNovel 爬虫失败: {e}")
        return 0


async def run_dreame():
    """运行Dreame爬虫"""
    try:
        from crawler.platforms.dreame import DreameCrawler
        logger.info("🚀 启动 Dreame 爬虫...")
        crawler = DreameCrawler()
        count = await crawler.start()
        logger.info(f"✅ Dreame 爬虫完成，处理 {count} 本书籍")
        return count
    except Exception as e:
        logger.error(f"❌ Dreame 爬虫失败: {e}")
        return 0


async def run_joyread():
    """运行Joyread爬虫"""
    try:
        from crawler.platforms.joyread import JoyreadCrawler
        logger.info("🚀 启动 Joyread 爬虫...")
        crawler = JoyreadCrawler()
        count = await crawler.run()
        logger.info(f"✅ Joyread 爬虫完成，处理 {count} 本书籍")
        return count
    except Exception as e:
        logger.error(f"❌ Joyread 爬虫失败: {e}")
        return 0


async def run_moboreader():
    """运行Moboreader爬虫"""
    try:
        from crawler.platforms.moboreader import MoboreaderCrawler
        logger.info("🚀 启动 Moboreader 爬虫...")
        crawler = MoboreaderCrawler()
        count = await crawler.run()
        logger.info(f"✅ Moboreader 爬虫完成，处理 {count} 本书籍")
        return count
    except Exception as e:
        logger.error(f"❌ Moboreader 爬虫失败: {e}")
        return 0


async def send_summary_notification(platforms_stats=None, duration_str="未知"):
    """发送飞书汇总通知"""
    try:
        # 简单统计数据
        total_books = Database.fetch_one("SELECT COUNT(*) FROM books")[0]
        detailed_count = Database.fetch_one("SELECT COUNT(*) FROM books WHERE description IS NOT NULL AND description != ''")[0]
        rate = f"{(detailed_count/total_books*100):.1f}%" if total_books > 0 else "0%"
        
        # 如果没有传入平台统计，则尝试从数据库获取当天的抓取记录
        if platforms_stats is None:
            try:
                # 统计过去 24 小时内更新过的书籍数量
                # 这避免了跨时区带来的 CURRENT_DATE (午夜) 切换问题，也适配 GitHub Actions 任何时间的执行
                stats_query = """
                    SELECT platform, COUNT(*) as count
                    FROM books
                    WHERE updated_at >= NOW() - INTERVAL '24 HOURS'
                    GROUP BY platform
                """
                rows = Database.fetch_all(stats_query)
                
                # 初始化默认结构
                platforms_stats = {
                    "Joyread": {"success": True, "count": 0},
                    "Epub": {"success": True, "count": 0},
                    "Galatea": {"success": True, "count": 0},
                    "GoodNovel": {"success": True, "count": 0},
                    "Dreame": {"success": True, "count": 0},
                    "Moboreader": {"success": True, "count": 0},
                    "Amazon": {"success": True, "count": 0},
                    "Wattpad": {"success": True, "count": 0},
                }
                
                # 使用数据库结果填充
                found_platforms = False
                for row in rows:
                    p_name, p_count = row
                    # 匹配平台名称（忽略大小写，因为数据库 and 代码中可能有差异）
                    for key in platforms_stats.keys():
                        if key.lower() == p_name.lower():
                            platforms_stats[key]["count"] = p_count
                            found_platforms = True
                            break
                
                if not found_platforms:
                    logger.warning("⚠️ 数据库中未找到当天的抓取记录（book_snapshots）")
                    
            except Exception as e:
                logger.error(f"❌ 从数据库获取抓取统计失败: {e}")
                # 回退到全 0 默认值
                platforms_stats = {
                    "Joyread": {"success": True, "count": 0},
                    "Epub": {"success": True, "count": 0},
                    "Galatea": {"success": True, "count": 0},
                    "GoodNovel": {"success": True, "count": 0},
                    "Dreame": {"success": True, "count": 0},
                    "Moboreader": {"success": True, "count": 0},
                    "Amazon": {"success": True, "count": 0},
                    "Wattpad": {"success": True, "count": 0},
                }

        bot = FeishuBot()
        summary = {
            "status": "success",
            "total_books": total_books,
            "completion_rate": rate,
            "duration": duration_str,
            "platforms": platforms_stats
        }
        card = bot.generate_summary_card(summary)
        bot.send_card(card)
        logger.info("📢 飞书汇总通知已发送")
    except Exception as e:
        logger.error(f"❌ 发送飞书通知失败: {e}")


async def run_all():
    """运行所有爬虫"""
    start_time = time.time()
    logger.info("🚀 启动所有爬虫...")
    
    platforms_stats = {}
    
    # 定义要运行的平台任务
    tasks = [
        ("Wattpad", run_wattpad),
        ("Amazon", run_amazon),
        ("Epub", run_epub),
        ("Galatea", run_galatea),
        ("GoodNovel", run_goodnovel),
        ("Dreame", run_dreame),
        ("Joyread", run_joyread),
        ("Moboreader", run_moboreader),
    ]
    
    for name, func in tasks:
        try:
            count = await func()
            platforms_stats[name] = {"success": True, "count": count}
        except Exception as e:
            logger.error(f"❌ {name} 任务异常: {e}")
            platforms_stats[name] = {"success": False, "count": 0}

    duration_sec = time.time() - start_time
    duration_str = f"{int(duration_sec // 60)}m {int(duration_sec % 60)}s"
    
    logger.info("✅ 所有爬虫完成")
    
    # 发送飞书通知
    await send_summary_notification(platforms_stats, duration_str)


def print_usage():
    """打印使用说明"""
    print("""
╔══════════════════════════════════════════════════════════╗
║          小说竞对监控平台 - 爬虫启动工具                 ║
╚══════════════════════════════════════════════════════════╝

使用方法:
    python main.py [platform]

参数:
    amazon      - 运行 Amazon 爬虫
    wattpad     - 运行 Wattpad 爬虫
    epub        - 运行 Epub 爬虫
    galatea     - 运行 Galatea 爬虫
    goodnovel   - 运行 GoodNovel 爬虫
    dreame      - 运行 Dreame 爬虫
    joyread     - 运行 Joyread 爬虫
    moboreader  - 运行 Moboreader 爬虫
    all         - 运行所有爬虫 (默认)
    notify      - 仅运行飞书通知

示例:
    python main.py moboreader
    python main.py joyread
    python main.py all
    """)


async def main():
    """主逻辑入口 - 包含计时与通知触发"""
    start_time = time.time()
    arg = sys.argv[1].lower() if len(sys.argv) > 1 else 'all'
    
    if arg == 'help' or arg == '--help' or arg == '-h':
        print_usage()
        return

    platforms_stats = {}
    
    # 1. 执行具体任务
    if arg == 'all':
        await run_all()
        return # run_all 内部已经处理了计时和通知
        
    elif arg == 'notify':
        await send_summary_notification()
        return

    # 映射表
    platform_map = {
        'amazon': ("Amazon", run_amazon),
        'wattpad': ("Wattpad", run_wattpad),
        'epub': ("Epub", run_epub),
        'galatea': ("Galatea", run_galatea),
        'goodnovel': ("GoodNovel", run_goodnovel),
        'dreame': ("Dreame", run_dreame),
        'joyread': ("Joyread", run_joyread),
        'moboreader': ("Moboreader", run_moboreader),
    }

    if arg in platform_map:
        display_name, func = platform_map[arg]
        try:
            count = await func()
            platforms_stats[display_name] = {"success": True, "count": count}
        except Exception as e:
            logger.error(f"❌ {display_name} 任务执行失败: {e}")
            platforms_stats[display_name] = {"success": False, "count": 0}
    else:
        print_usage()
        return

    # 2. 计算时长并打印日志 (不再自动发送单个平台的飞书通知)
    duration_sec = time.time() - start_time
    duration_str = f"{int(duration_sec // 60)}m {int(duration_sec % 60)}s"
    
    logger.info(f"🏁 任务完成，总耗时: {duration_str}")
    # await send_summary_notification(platforms_stats, duration_str) # 取消单站通知


import traceback


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("\n⚠️ 用户中断, 正在安全关闭...")
        sys.exit(0)
    except Exception as e:
        logger.error(f"\n❌ 程序终止: {e}")
        traceback.print_exc()
        sys.exit(1)
