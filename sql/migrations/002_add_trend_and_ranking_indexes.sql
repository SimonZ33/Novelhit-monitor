-- Align production indexes with the dashboard's trend/history query patterns.
CREATE INDEX IF NOT EXISTS idx_snapshots_scraped_lookup
ON book_snapshots(book_id, scraped_at DESC);

CREATE INDEX IF NOT EXISTS idx_rankings_history_lookup
ON book_rankings(book_id, category, ranking_date DESC);
