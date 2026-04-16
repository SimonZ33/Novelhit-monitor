"""
小说竞对监控平台 - 爬虫入口脚本
对齐 Quiz_monitor 结构
"""

import sys
import os
import asyncio
import logging
import time
import traceback

# 添加项目根目录到路径
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

from crawler.utils.feishu import FeishuBot
from crawler.utils.db import Database

async def run_platform(name: str):
    """通用平台运行入口"""
    try:
        module_name = name.lower()
        class_name = f"{name}Crawler"
        
        # 特殊类名处理
        if module_name == "goodnovel": class_name = "GoodNovelCrawler"
        
        logger.info(f"🚀 正在调度平台: {name}...")
        
        # 动态导入
        try:
            module = __import__(f"crawler.platforms.{module_name}", fromlist=[class_name])
            crawler_class = getattr(module, class_name)
            crawler = crawler_class()
        except (ImportError, AttributeError) as e:
            logger.error(f"❌ 无法加载平台 {name}: {e}")
            return 0
        
        # 统一调用 .run()
        # 检查是否有 run 方法，如果没有则尝试调用 start (兼容旧爬虫)
        if hasattr(crawler, 'run'):
            count = await crawler.run()
        elif hasattr(crawler, 'start'):
            logger.warning(f"⚠️ 平台 {name} 尚未升级至 BaseCrawler (正在使用 .start() 运行)...")
            count = await crawler.start()
        else:
            logger.error(f"❌ 平台 {name} 不符合 Crawler 接口规范")
            return 0
            
        logger.info(f"✅ {name} 任务完成，入库 {count} 本书籍")
        return count
    except Exception as e:
        logger.error(f"❌ {name} 平台运行崩溃: {e}")
        traceback.print_exc()
        return 0

async def send_summary_notification(platforms_stats=None, duration_str="未知"):
    """发送飞书汇总通知"""
    try:
        # 1. 基础统计
        total_books = Database.fetch_one("SELECT COUNT(*) FROM books")[0]
        detailed_count = Database.fetch_one("SELECT COUNT(*) FROM books WHERE description IS NOT NULL AND description != ''")[0]
        
        # 2. 耗时解析
        rate = f"{(detailed_count/total_books*100):.1f}%" if total_books > 0 else "0%"
        
        # 3. 平台抓取状况汇总
        if platforms_stats is None:
            try:
                stats_query = """
                    SELECT platform, COUNT(*) as count
                    FROM books
                    WHERE updated_at >= NOW() - INTERVAL '24 HOURS'
                    GROUP BY platform
                """
                rows = Database.fetch_all(stats_query)
                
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
                
                for row in rows:
                    p_name, p_count = row
                    for key in platforms_stats.keys():
                        if key.lower() == p_name.lower():
                            platforms_stats[key]["count"] = p_count
                            break
            except Exception as e:
                logger.error(f"❌ 获取通知统计失败: {e}")
                platforms_stats = {}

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
    """顺序运行所有爬虫 (单浏览器策略)
    
    设计决策：
    - 串行而非并行：避免多浏览器同时运行 → 内存可控、端口无冲突、[INIT] 只出现1次
    - 平台间 gc.collect() 确保上一个浏览器进程完全释放后再启动下一个
    - 如需并行，请将 MAX_CONCURRENT 改为 2，并确保系统内存 > 8GB
    """
    import gc
    start_time = time.time()
    logger.info("🚀 启动顺序调度引擎（单浏览器策略，避免资源争抢）...")
    
    platforms = ["Wattpad", "Amazon", "Epub", "Galatea", "GoodNovel", "Dreame", "Joyread", "Moboreader"]
    platforms_stats = {}
    
    for p in platforms:
        logger.info(f"\n{'='*50}")
        logger.info(f"▶️  开始调度: {p}")
        logger.info(f"{'='*50}")
        count = await run_platform(p)
        platforms_stats[p] = {"success": True, "count": count}
        
        # 平台间显式触发 GC，确保浏览器进程彻底释放
        gc.collect()
        await asyncio.sleep(3)  # 给 OS 3秒回收端口和文件句柄

    duration_sec = time.time() - start_time
    duration_str = f"{int(duration_sec // 60)}m {int(duration_sec % 60)}s"
    
    logger.info(f"🏁 所有任务结束，总耗时: {duration_str}")
    await send_summary_notification(platforms_stats, duration_str)

def print_usage():
    """打印使用说明"""
    print("""使用方法: python main.py [platform|all|notify]
平台选项: amazon, wattpad, epub, galatea, goodnovel, dreame, joyread, moboreader""")

async def main():
    """主程序入口"""
    start_time = time.time()
    arg = sys.argv[1].lower() if len(sys.argv) > 1 else 'all'
    
    if arg in ['help', '--help', '-h']:
        print_usage()
        return

    if arg == 'all':
        await run_all()
        return
        
    if arg == 'notify':
        await send_summary_notification()
        return

    # 平台名称标准化映射
    name_map = {
        'amazon': "Amazon", 'wattpad': "Wattpad", 'epub': "Epub",
        'galatea': "Galatea", 'goodnovel': "GoodNovel", 'dreame': "Dreame",
        'joyread': "Joyread", 'moboreader': "Moboreader"
    }

    if arg in name_map:
        clean_name = name_map[arg]
        count = await run_platform(clean_name)
        
        duration_sec = time.time() - start_time
        duration_str = f"{int(duration_sec // 60)}m {int(duration_sec % 60)}s"
        logger.info(f"🏁 {clean_name} 执行完毕，耗时: {duration_str}")
        # 🛡️ 修复 B3：单平台运行也发送飞书通知，确保 GitHub Actions 单 Phase 也有告警
        await send_summary_notification(
            {clean_name: {"success": count > 0, "count": count}},
            duration_str
        )
    else:
        logger.error(f"⚠️ 未知命令: {arg}")
        print_usage()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("\n⚠️ 用户中断, 正在安全关闭...")
        sys.exit(0)
    except Exception as e:
        logger.error(f"\n❌ 终端级崩溃: {e}")
        traceback.print_exc()
        sys.exit(1)
