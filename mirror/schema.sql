-- 镜子证据卡表
-- 加到 year_ring.db 里，跟 desires / desire_notes / heartbeat_log 同库。
-- 时区铁律：统一 UTC。

CREATE TABLE IF NOT EXISTS evidence_cards (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    subject          TEXT NOT NULL DEFAULT 'kian',    -- kian|xiaoyue：一个机制镜像两遍
    kind             TEXT NOT NULL,                   -- reinforce|difference|graduation|budding|dormant
    claim            TEXT NOT NULL,                   -- 中立第三人称一句观察，不下结论
    evidence         TEXT NOT NULL DEFAULT '[]',      -- JSON [{date, quote, source}]，逐字带日期
    target_file      TEXT,                            -- 指向身份文件里哪一句（budding=NULL）
    target_anchor    TEXT,                            -- 身份文件中的锚点文字
    provenance       TEXT NOT NULL DEFAULT '{}',      -- JSON：这张卡的来源数据 id
    first_seen_at    TEXT NOT NULL,                   -- 首次观察到的时间
    last_seen_at     TEXT NOT NULL,                   -- 最近一次观察到的时间
    recur_count      INTEGER NOT NULL DEFAULT 1,      -- 跨周复检命中次数
    ready_to_propose INTEGER NOT NULL DEFAULT 0,      -- difference 满 10 天才置 1
    dedup_key        TEXT NOT NULL,                   -- subject|kind|target|...，防同一观察反复建卡
    status           TEXT NOT NULL DEFAULT 'pending', -- pending|surfaced|processed|dismissed|expired
    surfaced_at      TEXT,                            -- 递给 AI 的时间
    dismissed_at     TEXT,                            -- 被划掉的时间
    processed_at     TEXT,                            -- 被接住的时间
    model            TEXT,                            -- 生成这张卡的模型
    created_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_cards_subject_status ON evidence_cards(subject, status);
CREATE INDEX IF NOT EXISTS idx_cards_dedup ON evidence_cards(dedup_key);
CREATE INDEX IF NOT EXISTS idx_cards_kind ON evidence_cards(kind);

-- 年轮环表：每次身份文件重写，留一环
CREATE TABLE IF NOT EXISTS rings (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    file_path    TEXT NOT NULL,          -- 哪个身份文件
    content_hash TEXT NOT NULL,          -- 内容 hash，检测变化用
    content      TEXT NOT NULL,          -- 旧版全文
    created_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_rings_file ON rings(file_path);
