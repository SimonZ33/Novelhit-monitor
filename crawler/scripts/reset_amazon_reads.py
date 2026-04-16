import os
import sys
import logging

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from crawler.utils.db import Database

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def reset_amazon():
    logger.info("🛠️ Resetting Amazon reads to 0...")
    db = Database()
    
    with db.get_pool().connection() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE books SET reads = 0 WHERE platform = 'amazon'")
            count = cur.rowcount
            conn.commit()
            logger.info(f"✅ Successfully reset {count} Amazon books to reads=0.")

if __name__ == "__main__":
    reset_amazon()
