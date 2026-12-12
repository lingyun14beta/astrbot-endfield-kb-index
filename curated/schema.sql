PRAGMA foreign_keys = ON;

-- 三个真实游戏服；日/韩/台/港/东南亚/欧美是地区，不单独建服。
CREATE TABLE servers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    timezone TEXT NOT NULL,
    launch_at TEXT,
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE regions (
    id TEXT PRIMARY KEY,
    server_id TEXT NOT NULL REFERENCES servers(id),
    name TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE sources (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    url TEXT NOT NULL DEFAULT '',
    source_type TEXT NOT NULL CHECK (source_type IN ('official', 'community', 'manual')),
    server_id TEXT REFERENCES servers(id),
    region_id TEXT REFERENCES regions(id),
    last_checked TEXT,
    status TEXT NOT NULL DEFAULT 'active'
);

-- 联名本体；同一合作方只保留一条。
CREATE TABLE collabs (
    id TEXT PRIMARY KEY,
    partner TEXT NOT NULL,
    franchise TEXT NOT NULL DEFAULT '',
    partner_type TEXT NOT NULL DEFAULT 'brand',
    canonical_name TEXT NOT NULL,
    aliases TEXT NOT NULL DEFAULT '[]',
    description TEXT NOT NULL DEFAULT ''
);

-- 一次具体落地；同一联名在不同服务器/地区可以有多条。
CREATE TABLE collab_instances (
    id TEXT PRIMARY KEY,
    collab_id TEXT NOT NULL REFERENCES collabs(id) ON DELETE CASCADE,
    server_id TEXT NOT NULL REFERENCES servers(id),
    region_id TEXT REFERENCES regions(id),
    form TEXT NOT NULL CHECK (form IN ('game', 'web', 'offline', 'merch', 'platform')),
    direction TEXT NOT NULL CHECK (direction IN ('two_way', 'one_way')),
    title TEXT NOT NULL,
    start_at TEXT,
    end_at TEXT,
    timezone TEXT NOT NULL,
    all_day INTEGER NOT NULL DEFAULT 0 CHECK (all_day IN (0, 1)),
    date_precision TEXT NOT NULL DEFAULT 'day'
        CHECK (date_precision IN ('datetime', 'day', 'month', 'unknown')),
    status TEXT NOT NULL DEFAULT 'unknown'
        CHECK (status IN ('announced', 'upcoming', 'live', 'ended', 'unknown')),
    source_id TEXT REFERENCES sources(id),
    announcement_url TEXT NOT NULL DEFAULT '',
    rewards TEXT NOT NULL DEFAULT '',
    confidence TEXT NOT NULL DEFAULT 'unverified'
        CHECK (confidence IN ('confirmed', 'community', 'unverified')),
    notes TEXT NOT NULL DEFAULT ''
);

CREATE TABLE instance_docs (
    instance_id TEXT NOT NULL REFERENCES collab_instances(id) ON DELETE CASCADE,
    doc_id TEXT NOT NULL,
    PRIMARY KEY (instance_id, doc_id)
);

-- 给以后的分类/专题用；联名是第一个 topic。
CREATE TABLE topics (
    id TEXT PRIMARY KEY,
    parent_id TEXT REFERENCES topics(id),
    slug TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'list',
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE topic_instances (
    topic_id TEXT NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
    instance_id TEXT NOT NULL REFERENCES collab_instances(id) ON DELETE CASCADE,
    PRIMARY KEY (topic_id, instance_id)
);

CREATE TABLE meta (
    k TEXT PRIMARY KEY,
    v TEXT NOT NULL
);

-- 联名之外的前瞻条目（展会、周年活动等），不进联名列表。
CREATE TABLE forward_events (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'event',
    start_at TEXT,
    end_at TEXT,
    timezone TEXT NOT NULL DEFAULT 'Asia/Shanghai',
    region TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX idx_instances_collab ON collab_instances(collab_id);
CREATE INDEX idx_instances_server ON collab_instances(server_id);
CREATE INDEX idx_instances_region ON collab_instances(region_id);
CREATE INDEX idx_instances_start ON collab_instances(start_at);
CREATE INDEX idx_topic_instances_topic ON topic_instances(topic_id);
