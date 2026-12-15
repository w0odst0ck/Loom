-- 评论区表 —— 由部署流程对 D1 执行（幂等）
-- 为什么单独一份：wrangler d1 execute 是唯一可靠的建表方式，
-- 且要在部署阶段跑（本机 CF API 不通，CI 能通）。
CREATE TABLE IF NOT EXISTS comments (
	id          INTEGER PRIMARY KEY AUTOINCREMENT,
	page        TEXT    NOT NULL,           -- 留言墙归属：resources / <图集 id>
	name        TEXT    NOT NULL DEFAULT '匿名',
	content     TEXT    NOT NULL,
	ip_hash     TEXT    NOT NULL,           -- 只存哈希，不存原 IP
	created_at  TEXT    NOT NULL,           -- ISO8601
	deleted     INTEGER NOT NULL DEFAULT 0  -- 软删除，保留审计
);

CREATE INDEX IF NOT EXISTS idx_comments_page_created
	ON comments (page, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_comments_ip_created
	ON comments (ip_hash, created_at DESC);
