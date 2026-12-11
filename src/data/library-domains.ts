/**
 * 知识库领域元数据 —— 单一来源
 *
 * 为什么要集中：领域名/图标/描述原先散在 3 个页面里，加一个新领域要改
 * 三处，漏一处就会出现「首页有、列表页没有」的不一致。
 *
 * 扩展方式：
 *   · 想给领域配图标和描述 → 在 DOMAINS 加一条
 *   · 只加了 md 没登记 → 自动兜底（目录名当标题、默认图标），页面照常出
 *     —— 所以「忘了配」不会导致文档消失，只是少个图标
 */

export interface DomainMeta {
	id: string;
	label: string;
	icon: string;
	desc: string;
}

/** order 决定首页排列顺序；未列出的领域排在最后 */
export const DOMAINS: DomainMeta[] = [
	{
		id: "crawler",
		label: "爬虫与反爬",
		icon: "material-symbols:travel-explore-rounded",
		desc: "平台对抗、渲染、解析、凭证与限流",
	},
	{
		id: "dsa",
		label: "数据结构与算法",
		icon: "material-symbols:account-tree-rounded",
		desc: "常见结构与题型解法、复杂度分析",
	},
	{
		id: "programming",
		label: "编程与工程",
		icon: "material-symbols:code-rounded",
		desc: "Python、FastAPI、项目起步与集成",
	},
	{
		id: "data-engineering",
		label: "数据工程",
		icon: "material-symbols:storage-rounded",
		desc: "SQL 模板、数仓分层、工程实践",
	},
	{
		id: "data-analysis",
		label: "数据分析",
		icon: "material-symbols:analytics-rounded",
		desc: "选品、AB 实验、因果推断",
	},
	{
		id: "machine-learning",
		label: "机器学习",
		icon: "material-symbols:psychology-rounded",
		desc: "核心概念、深度学习速通",
	},
	{
		id: "independent-site",
		label: "独立站",
		icon: "material-symbols:storefront-rounded",
		desc: "技术选型、竞站调研、工具评估",
	},
];

const BY_ID = new Map(DOMAINS.map((d) => [d.id, d]));

/**
 * 取领域元数据。未登记的领域用兜底值 —— 加了新目录就能上线，
 * 不会因为漏登记而从站点上消失。
 */
export function domainMeta(id: string): DomainMeta {
	const known = BY_ID.get(id);
	if (known) return known;
	return {
		id,
		// 目录名做标题：data-engineering → Data Engineering
		label: id
			.split("-")
			.map((w) => (w ? w[0].toUpperCase() + w.slice(1) : w))
			.join(" "),
		icon: "material-symbols:folder-rounded",
		desc: "",
	};
}

/** 已知领域排在前面（按 DOMAINS 顺序），未知的按字母序接在后面 */
export function sortDomains(ids: string[]): string[] {
	const known = DOMAINS.map((d) => d.id).filter((id) => ids.includes(id));
	const unknown = ids.filter((id) => !BY_ID.has(id)).sort();
	return [...known, ...unknown];
}