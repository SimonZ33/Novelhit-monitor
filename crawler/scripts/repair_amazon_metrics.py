import os
import sys
import math
import logging

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from crawler.utils.db import Database

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def calculate_bayesian_score(reviews, rating):
    m = 100
    c = 4.2
    v = float(reviews or 0)
    r = float(rating or 0)
    
    if v + m > 0:
        smoothed_rating = (v / (v + m)) * r + (m / (v + m)) * c
    else:
        smoothed_rating = c
        
    scale_factor = math.log10(v + 1)
    score = smoothed_rating * scale_factor * 100000
    return int(score)

def repair_amazon():
    logger.info("🛠️ Starting Amazon Bayesian Score Repair...")
    db = Database()
    
    # 1. Get all Amazon books
    with db.get_pool().connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, review_count, rating, title FROM books WHERE platform = 'amazon'")
            rows = cur.fetchall()
            
            logger.info(f"Found {len(rows)} Amazon books to process.")
            
            updates = []
            for row in rows:
                b_id, reviews, rating, title = row
                score = calculate_bayesian_score(reviews, rating)
                updates.append((score, b_id))
            
            # 2. Batch update reads
            if updates:
                cur.executemany("UPDATE books SET reads = %s WHERE id = %s", updates)
                conn.commit()
                logger.info(f"✅ Successfully updated {len(updates)} Amazon books.")
            
if __name__ == "__main__":
    repair_amazon()
