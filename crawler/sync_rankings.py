import asyncio
import os
import sys
from datetime import datetime

# 将项目根目录添加到路径中
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 动态导入所有爬虫
from crawler.platforms.goodnovel import GoodNovelCrawler
from crawler.platforms.dreame import DreameCrawler
from crawler.platforms.wattpad import WattpadCrawler
from crawler.platforms.galatea import GalateaCrawler
from crawler.platforms.epub import EpubCrawler
from crawler.platforms.moboreader import MoboreaderCrawler
from crawler.platforms.joyread import JoyreadCrawler

async def sync_all_rankings(target_platforms=None):
    """集中运行所有平台的排行榜抓取，填补数据缺口"""
    print(f"🚀 开始全量排行榜同步任务: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    platforms = [
        ("GoodNovel", GoodNovelCrawler),
        ("Dreame", DreameCrawler),
        ("Wattpad", WattpadCrawler),
        ("Galatea", GalateaCrawler),
        ("Epub", EpubCrawler),
        ("Moboreader", MoboreaderCrawler),
        ("Joyread", JoyreadCrawler),
    ]
    
    if target_platforms:
        targets_lower = [t.lower() for t in target_platforms]
        platforms = [p for p in platforms if p[0].lower() in targets_lower]
        if not platforms:
            print(f"❌ 没有找到匹配的爬虫平台: {target_platforms}")
            return
    
    for name, CrawlerClass in platforms:
        try:
            print(f"\n🔹 正在处理 {name} 排行榜...")
            crawler = CrawlerClass()
            
            # 兼容性处理：如果爬虫没有专门的 run_rankings，则回退到通用的 run()
            if hasattr(crawler, 'run_rankings'):
                await crawler.run_rankings()
            else:
                await crawler.run()
                
            print(f"✅ {name} 同步完成")
            
            # 给操作系统一点时间回收资源 (防止 Windows Pipe 忙碌)
            await asyncio.sleep(3)
        except Exception as e:
            print(f"❌ {name} 同步失败: {e}")
            # 不打印冗长的堆栈，除非是调试模式
            # traceback.print_exc()

    print(f"\n🏁 任务结束: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

if __name__ == "__main__":
    targets = sys.argv[1:] if len(sys.argv) > 1 else None
    
    # Windows 异步兼容处理 (Playwright 需要 ProactorEventLoop 来运行子进程)
    if os.name == 'nt':
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    
    try:
        asyncio.run(sync_all_rankings(targets))
    except KeyboardInterrupt:
        print("\n⚠️ 任务被用户中断")
    except Exception as e:
        print(f"❌ 运行异常: {e}")
