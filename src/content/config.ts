import { defineCollection, z } from "astro:content";

const postsCollection = defineCollection({
	schema: z.object({
		title: z.string(),
		published: z.date(),
		updated: z.date().optional(),
		draft: z.boolean().optional().default(false),
		description: z.string().optional().default(""),
		image: z.string().optional().default(""),
		tags: z.array(z.string()).optional().default([]),
		category: z.string().optional().nullable().default(""),
		lang: z.string().optional().default(""),

		/* For internal use */
		prevTitle: z.string().default(""),
		prevSlug: z.string().default(""),
		nextTitle: z.string().default(""),
		nextSlug: z.string().default(""),
	}),
});
const specCollection = defineCollection({
	schema: z.object({}),
});

/**
 * 知识库文档 —— 来自 study-vault/knowledge，由 scripts/sync-library.sh 同步。
 *
 * 只收录技术领域（misc 雅思内容不公开）。
 * domain 用于分组，由同步脚本按目录名写入，不依赖旧站的 JSON 索引。
 */
const libraryCollection = defineCollection({
	type: "content",
	schema: z.object({
		title: z.string().optional(),
		domain: z.string(),
		/** 原文用 status: active 标记已完成的笔记 */
		status: z.string().optional().default("active"),
		created: z.coerce.date().optional(),
		updated: z.coerce.date().optional(),
		tags: z.array(z.string()).optional().default([]),
		/** 原文里关联的复习卡 id —— 本站不做复习，保留字段但不用 */
		cards: z.array(z.string()).optional().default([]),
	}),
});

export const collections = {
	posts: postsCollection,
	spec: specCollection,
	library: libraryCollection,
};
