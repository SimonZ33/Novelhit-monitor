import sys
import os

# 添加项目根目录到路径
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crawler.utils.db import Database

def clean_data():
    print("🔍 正在扫描数据库中不符合 2024+ & 非印度标准的书籍...")
    
    # 按照之前的规律，标签包含 india, indian, wattpadindia, hindi
    # 时间是 2024-01-01 之前
    
    # 1. 统计符合删除条件的记录
    sql_check = """
    SELECT id, title, publication_date, original_tags 
    FROM books 
    WHERE platform = 'wattpad' 
    AND (
        publication_date < '2024-01-01' 
        OR EXISTS (
            SELECT 1 FROM unnest(original_tags) t 
            WHERE t ILIKE 'india' 
            OR t ILIKE 'indian' 
            OR t ILIKE 'wattpadindia' 
            OR t ILIKE 'hindi'
        )
    )
    """
    
    to_delete = Database.fetch_all(sql_check)
    count = len(to_delete)
    
    if count == 0:
        print("✅ 数据库已经干净，没有发现任何不合规记录。")
        return

    print(f"⚠️ 发现 {count} 本书籍需要清理：")
    for b_id, title, pub_date, tags in to_delete[:5]:
        print(f"  - [{b_id}] {title} (Date: {pub_date}, Tags: {tags[:3]})")
    if count > 5:
        print(f"  ... 以及其他 {count-5} 本。")

    print("\n🚀 正在执行批量清理 (包括关联的快照与排名)...")
    
    # 执行删除 (由于有外键依赖，建议使用 DELETE FROM books)
    sql_delete = """
    DELETE FROM books 
    WHERE platform = 'wattpad' 
    AND (
        publication_date < '2024-01-01' 
        OR EXISTS (
            SELECT 1 FROM unnest(original_tags) t 
            WHERE t ILIKE 'india' 
            OR t ILIKE 'indian' 
            OR t ILIKE 'wattpadindia' 
            OR t ILIKE 'hindi'
        )
    )
    """
    
    try:
        Database.execute(sql_delete)
        print(f"✅ 清理完成，已从数据库移除 {count} 本书籍及其历史数据。")
    except Exception as e:
        print(f"❌ 清理失败: {e}")

if __name__ == "__main__":
    clean_data()
