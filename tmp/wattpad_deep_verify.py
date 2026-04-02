
import requests
import re
import json

def verify_wattpad_data(story_id):
    # 1. 获取 API 数据
    api_url = f"https://www.wattpad.com/api/v3/stories/{story_id}"
    api_resp = requests.get(api_url, headers={'User-Agent': 'Mozilla/5.0'}).json()
    api_reads = api_resp.get('readCount')
    
    # 2. 获取 Web 页面数据 (解析 HTML)
    web_url = f"https://www.wattpad.com/story/{story_id}"
    web_html = requests.get(web_url, headers={'User-Agent': 'Mozilla/5.0'}).text
    
    # 尝试从 Next.js 数据中提取
    # 注意: Wattpad 的 DOM 里通常有 {"readCount":...}
    match = re.search(r'"readCount":(\d+)', web_html)
    web_reads = int(match.group(1)) if match else "Not Found"
    
    # 3. 统计并对比
    print(f"Comparison for Story ID {story_id}:")
    print(f"  - API V3 Reads: {api_reads}")
    print(f"  - Web HTML Reads: {web_reads}")
    
    if api_reads == web_reads:
        print("  ✅ Data is identical.")
    else:
        diff = abs(int(api_reads) - int(web_reads)) if isinstance(web_reads, int) else 0
        print(f"  ⚠️ Data Diff found: {diff} reads.")

if __name__ == "__main__":
    verify_wattpad_data("256177703")
