PRAGMA foreign_keys = ON;

-- 公告原始索引；只在本机抓取与审阅，不分发给插件用户。
CREATE TABLE IF NOT EXISTS announcements (
    source_id TEXT NOT NULL,
    lang TEXT NOT NULL,
    cid TEXT NOT NULL,
    tab TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    display_time INTEGER NOT NULL DEFAULT 0,
    brief TEXT NOT NULL DEFAULT '',
    cover TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    content_html TEXT NOT NULL DEFAULT '',
    fetched_at TEXT NOT NULL DEFAULT '',
    is_candidate INTEGER NOT NULL DEFAULT 0 CHECK (is_candidate IN (0, 1)),
    candidate_reason TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (source_id, lang, cid)
);

CREATE TABLE IF NOT EXISTS fetch_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT NOT NULL,
    lang TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    pages INTEGER NOT NULL DEFAULT 0,
    total INTEGER NOT NULL DEFAULT 0,
    ok INTEGER NOT NULL DEFAULT 0 CHECK (ok IN (0, 1)),
    error TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_announcements_time ON announcements(display_time);
CREATE INDEX IF NOT EXISTS idx_announcements_candidate ON announcements(is_candidate, display_time);
