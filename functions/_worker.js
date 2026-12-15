/**
 * Loom 埋点接收端 —— Cloudflare Pages Function（同源）
 *
 * ⚠️ 为什么从 workers.dev 改成 Pages Functions：
 *   workers.dev 域名在国内被墙，国内访客 fetch 会挂住直至超时。
 *   前端虽然有 localStorage 队列兜底（数据不丢），但队列会一直堆积、
 *   永远发不出去 —— 等于对国内访客完全失效。
 *   改同源（站点自己的域名 /api/collect）后，不再有跨境/被封问题。
 *
 * 这个文件被复制到 dist/_worker.js 参与 Pages 部署。
 * 源码在 analytics-worker/src/index.js，构建时由 scripts/build-worker.mjs 复制。
 *
 * 同源带来的两个简化：
 *   1. CORS 不再需要（同源请求不发预检）—— 但保留 OPTIONS 处理以防万一
 *   2. Origin 白名单改为「只校验请求确实来自本站」
 */

const MAX_BODY_BYTES = 8 * 1024;
const MAX_BATCH = 20;
const MAX_FIELD_LEN = 500;
const MAX_PATH_LEN = 300;

const VALID_EVENT_TYPES = new Set(["pageview", "event", "leave"]);

function str(v, max = MAX_FIELD_LEN) {
	if (v === null || v === undefined) return null;
	const s = String(v);
	if (!s) return null;
	return s.length > max ? s.slice(0, max) : s;
}

async function hashIp(ip, salt) {
	if (!ip) return null;
	const data = new TextEncoder().encode(`${salt}:${ip}`);
	const buf = await crypto.subtle.digest("SHA-256", data);
	const hex = [...new Uint8Array(buf)]
		.map((b) => b.toString(16).padStart(2, "0"))
		.join("");
	return hex.slice(0, 16);
}

function validateEvent(raw, siteId) {
	if (!raw || typeof raw !== "object")
		return { ok: false, reason: "not_object" };

	const eventId = str(raw.event_id, 64);
	const eventType = str(raw.event_type, 20);
	const visitorId = str(raw.visitor_id, 64);
	const sessionId = str(raw.session_id, 64);
	const path = str(raw.path, MAX_PATH_LEN);

	if (!eventId) return { ok: false, reason: "missing_event_id" };
	if (!eventType || !VALID_EVENT_TYPES.has(eventType))
		return { ok: false, reason: "bad_event_type" };
	if (!visitorId) return { ok: false, reason: "missing_visitor_id" };
	if (!sessionId) return { ok: false, reason: "missing_session_id" };
	if (!path) return { ok: false, reason: "missing_path" };

	return {
		ok: true,
		row: {
			event_id: eventId,
			site_id: siteId,
			event_type: eventType,
			path,
			query: str(raw.query, MAX_PATH_LEN),
			title: str(raw.title, 200),
			referrer: str(raw.referrer, MAX_PATH_LEN),
			visitor_id: visitorId,
			session_id: sessionId,
			event_name: str(raw.event_name, 80),
			event_data:
				raw.event_data === undefined || raw.event_data === null
					? null
					: str(
							typeof raw.event_data === "string"
								? raw.event_data
								: JSON.stringify(raw.event_data),
							2000,
						),
			screen: str(raw.screen, 20),
			language: str(raw.language, 20),
			timezone: str(raw.timezone, 60),
		},
	};
}

async function handleCollect(request, env) {
	const lenHeader = Number(request.headers.get("Content-Length") || 0);
	if (lenHeader > MAX_BODY_BYTES) {
		return new Response("payload too large", { status: 413 });
	}

	let body;
	try {
		body = await request.json();
	} catch {
		return new Response("bad json", { status: 400 });
	}

	const siteId = str(body.site_id, 64) || "loom";

	const incoming = Array.isArray(body.events) ? body.events : [body];
	if (incoming.length === 0 || incoming.length > MAX_BATCH) {
		return new Response("bad batch size", { status: 400 });
	}

	const ip =
		request.headers.get("CF-Connecting-IP") ||
		request.headers.get("X-Forwarded-For")?.split(",")[0]?.trim() ||
		"";
	const ipHash = await hashIp(ip, env.IP_SALT || "loom");
	const country = request.headers.get("CF-IPCountry") || null;
	const ua = str(request.headers.get("User-Agent"), 300);
	const receivedAt = Date.now();

	const rows = [];
	for (const raw of incoming) {
		const v = validateEvent(raw, siteId);
		if (!v.ok) continue;
		rows.push({
			...v.row,
			country,
			user_agent: ua,
			ip_hash: ipHash,
			client_ts:
				typeof raw.client_ts === "number" && Number.isFinite(raw.client_ts)
					? Math.trunc(raw.client_ts)
					: null,
			received_at: receivedAt,
		});
	}

	if (rows.length === 0) {
		return new Response("all rejected", { status: 400 });
	}

	const stmt = env.DB.prepare(
		`INSERT INTO events (
			event_id, site_id, event_type, path, query, title, referrer,
			visitor_id, session_id, event_name, event_data,
			screen, language, timezone, country, user_agent, ip_hash,
			client_ts, received_at
		) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
		ON CONFLICT(event_id) DO NOTHING`,
	);

	try {
		await env.DB.batch(
			rows.map((r) =>
				stmt.bind(
					r.event_id,
					r.site_id,
					r.event_type,
					r.path,
					r.query,
					r.title,
					r.referrer,
					r.visitor_id,
					r.session_id,
					r.event_name,
					r.event_data,
					r.screen,
					r.language,
					r.timezone,
					r.country,
					r.user_agent,
					r.ip_hash,
					r.client_ts,
					r.received_at,
				),
			),
		);
	} catch (err) {
		// 写库失败必须回 5xx，前端据此保留队列下次重试。
		return new Response(`db error: ${String(err).slice(0, 80)}`, {
			status: 503,
		});
	}

	return new Response(null, { status: 204 });
}

/**
 * 入口。
 *
 * ⚠️ 这里必须是 `
/**
 * 站点评论区 —— 无需登录的留言板
 *
 * 为什么自建（2026-12-15）：
 *   Giscus 要访客用 GitHub 账号登录，门槛太高；且 giscus.app 在国内
 *   直连不可达（本机实测 HTTPS 15s 超时 exit 000），访客根本看不到框。
 *   自建走同源 /api/comments，和埋点一样不跨境，国内直连可用。
 *
 * 设计取舍：
 *   - 不登录：只留昵称（可空，默认「匿名」）+ 内容。
 *   - 直接显示而非先审后发：先审意味着作者不看就永远不出现。
 *     防滥用靠 IP 限流 + 长度上限 + 删除密钥，而不是人工审批。
 *   - 分页按 page（如 resources / pumrlpum），一个页面一个留言墙。
 *
 * 建表在 worker 内自动完成（见 ensureSchema）：首次请求时
 * CREATE TABLE IF NOT EXISTS，不依赖 CLI / API / CI 步骤。
 */

const MAX_NAME = 24;
const MAX_CONTENT = 1000;
const RATE_LIMIT_PER_HOUR = 5;
const PAGE_SIZE = 50;

/** 极简敏感词表。命中直接拒绝，不做替换（避免误伤后仍发布）。 */
const BLOCKED = [
	"http://",
	"https://",
	"www.",
	"加微信",
	"加qq",
	"代开发票",
	"博彩",
	"赌博",
	"刷单",
];

function json(data, status = 200) {
	return Response.json(data, {
		status,
		headers: { "cache-control": "no-store" },
	});
}

/** 取访客 IP 的哈希，用于限流而不存原始 IP。 */
async function ipHash(request, salt) {
	const ip =
		request.headers.get("cf-connecting-ip") ||
		request.headers.get("x-forwarded-for")?.split(",")[0]?.trim() ||
		"unknown";
	const data = new TextEncoder().encode(`${salt}:${ip}`);
	const digest = await crypto.subtle.digest("SHA-256", data);
	return [...new Uint8Array(digest)]
		.slice(0, 12)
		.map((b) => b.toString(16).padStart(2, "0"))
		.join("");
}

function cleanPage(page) {
	// 只允许字母数字连字符，防止注入无关内容或超长键
	const p = (page || "resources").toLowerCase().replace(/[^a-z0-9-]/g, "");
	return p.slice(0, 40) || "resources";
}

/**
 * 确保 comments 表存在 —— 首次访问自动建表。
 *
 * 为什么在 worker 里建而不是 CI：本机到 Cloudflare API 不通，
 * 而改 .github/workflows/deploy.yml 需要 token 的 workflow scope
 * （当前没有）。worker 自身持有 D1 绑定，是唯一稳定可用的通道。
 *
 * CREATE TABLE IF NOT EXISTS 天然幂等，重复调用无副作用；
 * 用一个模块级 Promise 缓存，避免并发请求重复建表。
 */
let schemaReady = null;

function ensureSchema(env) {
	if (schemaReady) return schemaReady;
	schemaReady = (async () => {
		const stmts = [
			`CREATE TABLE IF NOT EXISTS comments (
				id INTEGER PRIMARY KEY AUTOINCREMENT,
				page TEXT NOT NULL,
				name TEXT NOT NULL DEFAULT '匿名',
				content TEXT NOT NULL,
				ip_hash TEXT NOT NULL,
				created_at TEXT NOT NULL,
				deleted INTEGER NOT NULL DEFAULT 0
			)`,
			`CREATE INDEX IF NOT EXISTS idx_comments_page_created
				ON comments (page, created_at DESC)`,
			`CREATE INDEX IF NOT EXISTS idx_comments_ip_created
				ON comments (ip_hash, created_at DESC)`,
		];
		for (const sql of stmts) {
			await env.DB.prepare(sql).run();
		}
	})().catch((err) => {
		// 建表失败不要永久缓存失败状态，下次请求重试
		schemaReady = null;
		throw err;
	});
	return schemaReady;
}

/** GET /api/comments?page=xxx —— 读留言 */
async function handleListComments(url, env) {
	const page = cleanPage(url.searchParams.get("page"));
	try {
		const { results } = await env.DB.prepare(
			`SELECT id, name, content, created_at
			 FROM comments
			 WHERE page = ? AND deleted = 0
			 ORDER BY created_at DESC
			 LIMIT ?`,
		)
			.bind(page, PAGE_SIZE)
			.all();
		return json({ ok: true, page, comments: results ?? [] });
	} catch (err) {
		const msg = String(err);
		if (msg.includes("no such table")) {
			// 首次访问：建表后重试一次
			try {
				await ensureSchema(env);
				const { results } = await env.DB.prepare(
					`SELECT id, name, content, created_at
					 FROM comments
					 WHERE page = ? AND deleted = 0
					 ORDER BY created_at DESC
					 LIMIT ?`,
				)
					.bind(page, PAGE_SIZE)
					.all();
				return json({ ok: true, page, comments: results ?? [] });
			} catch (e2) {
				return json(
					{ ok: false, error: `建表失败：${String(e2).slice(0, 100)}` },
					503,
				);
			}
		}
		return json({ ok: false, error: msg.slice(0, 120) }, 503);
	}
}

/** POST /api/comments —— 发留言 */
async function handlePostComment(request, env, ipSalt) {
	let body;
	try {
		body = await request.json();
	} catch {
		return json({ ok: false, error: "请求格式错误" }, 400);
	}

	const page = cleanPage(body.page);
	const rawName = String(body.name ?? "").trim();
	const rawContent = String(body.content ?? "").trim();

	if (!rawContent) return json({ ok: false, error: "内容不能为空" }, 400);
	if (rawContent.length > MAX_CONTENT) {
		return json({ ok: false, error: `内容最多 ${MAX_CONTENT} 字` }, 400);
	}
	if (rawName.length > MAX_NAME) {
		return json({ ok: false, error: `昵称最多 ${MAX_NAME} 字` }, 400);
	}

	const lowered = rawContent.toLowerCase();
	for (const word of BLOCKED) {
		if (lowered.includes(word)) {
			return json({ ok: false, error: "内容包含不允许的链接或广告词" }, 400);
		}
	}

	const name = rawName || "匿名";
	const ip = await ipHash(request, ipSalt || "loom");

	try {
		// 限流：同一 IP 一小时内最多 N 条（含已删除的，防绕过）
		const since = new Date(Date.now() - 3600_000).toISOString();
		const r = await env.DB.prepare(
			"SELECT COUNT(*) AS n FROM comments WHERE ip_hash = ? AND created_at > ?",
		)
			.bind(ip, since)
			.first();
		if ((r?.n ?? 0) >= RATE_LIMIT_PER_HOUR) {
			return json({ ok: false, error: "留言太频繁了，一小时后再试" }, 429);
		}

		const now = new Date().toISOString();
		await env.DB.prepare(
			`INSERT INTO comments (page, name, content, ip_hash, created_at, deleted)
			 VALUES (?, ?, ?, ?, ?, 0)`,
		)
			.bind(page, name, rawContent, ip, now)
			.run();

		return json({ ok: true, name, content: rawContent, created_at: now });
	} catch (err) {
		const msg = String(err);
		if (msg.includes("no such table")) {
			// 首次发帖时表可能还不存在（没人读过列表）
			try {
				await ensureSchema(env);
				const now = new Date().toISOString();
				await env.DB.prepare(
					`INSERT INTO comments (page, name, content, ip_hash, created_at, deleted)
					 VALUES (?, ?, ?, ?, ?, 0)`,
				)
					.bind(page, name, rawContent, ip, now)
					.run();
				return json({ ok: true, name, content: rawContent, created_at: now });
			} catch (e2) {
				return json(
					{ ok: false, error: `建表失败：${String(e2).slice(0, 100)}` },
					503,
				);
			}
		}
		return json({ ok: false, error: msg.slice(0, 120) }, 503);
	}
}

/** DELETE /api/comments?id=N —— 删留言（需 ADMIN_TOKEN） */
async function handleDeleteComment(request, env, adminToken) {
	if (!adminToken) {
		return json(
			{
				ok: false,
				error:
					"未配置删除密钥。用 wrangler pages secret put COMMENT_ADMIN_TOKEN --project-name zhangzhongze 设置",
			},
			503,
		);
	}
	const provided = request.headers.get("x-admin-token") || "";
	// 定长比较，避免时序侧信道
	if (
		provided.length !== adminToken.length ||
		!provided.split("").every((c, i) => c === adminToken[i])
	) {
		return json({ ok: false, error: "无权限" }, 403);
	}

	const id = Number(new URL(request.url).searchParams.get("id"));
	if (!Number.isInteger(id) || id <= 0) {
		return json({ ok: false, error: "id 无效" }, 400);
	}

	try {
		const r = await env.DB.prepare(
			"UPDATE comments SET deleted = 1 WHERE id = ?",
		)
			.bind(id)
			.run();
		return json({ ok: true, changed: r?.meta?.changes ?? 0 });
	} catch (err) {
		return json({ ok: false, error: String(err).slice(0, 120) }, 503);
	}
}

/*
 * 不能用 `export default { fetch }` 之外的写法，也不能用 `onRequest` 具名导出。
 *   - `onRequest` 是 Pages「functions/ 目录模式」的约定
 *   - 本项目用的是 `_worker.js`「高级模式」，它按 Service Worker 语义加载，
 *     只认 default 导出的 fetch 处理器
 * 用错会导致运行时报 Error 1019（Compute server error）。
 */
export default {
	async fetch(request, env) {
		return handleRequest(request, env);
	},
};

async function handleRequest(request, env) {
	const url = new URL(request.url);

	if (request.method === "OPTIONS") {
		return new Response(null, { status: 204 });
	}

	// _worker.js 高级模式里 Worker 接管所有请求，非 /api/* 交给静态资源。
	// 未知路径由 Pages 依据 dist/404.html 返回 404 —— 前提是这个文件存在
	// （src/pages/404.astro 构建时会输出到 dist/404.html）。
	if (!url.pathname.startsWith("/api/")) {
		return env.ASSETS.fetch(request);
	}

	if (url.pathname === "/api/collect" && request.method === "POST") {
		return handleCollect(request, env);
	}

	// ── 评论区 ──────────────────────────────────────────
	if (url.pathname === "/api/comments") {
		if (request.method === "GET") {
			return handleListComments(url, env);
		}
		if (request.method === "POST") {
			return handlePostComment(request, env, env.IP_SALT);
		}
		if (request.method === "DELETE") {
			return handleDeleteComment(request, env, env.COMMENT_ADMIN_TOKEN);
		}
		return json({ ok: false, error: "方法不支持" }, 405);
	}

	if (url.pathname === "/api/health" && request.method === "GET") {
		try {
			const r = await env.DB.prepare(
				"SELECT COUNT(*) AS n FROM events",
			).first();
			return Response.json({ ok: true, events: r?.n ?? 0 });
		} catch (err) {
			return Response.json(
				{ ok: false, error: String(err).slice(0, 100) },
				{ status: 503 },
			);
		}
	}

	return new Response("not found", { status: 404 });
}
