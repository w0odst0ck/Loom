import { getCollection } from "astro:content";
import rss from "@astrojs/rss";
import { url } from "@utils/url-utils";
import type { APIContext } from "astro";
import MarkdownIt from "markdown-it";
import sanitizeHtml from "sanitize-html";
import { siteConfig } from "@/config";

/**
 * RSS 订阅源 —— 输出知识库最近更新的文章。
 *
 * 为什么改成读 library 而不是 posts：
 * 站点的对外内容现在全在知识库（library）里，posts 集合是 Fuwari 模板遗留、
 * 一直是空的。继续读空集合的话，订阅者永远收不到新文章，
 * 而且构建时会刷 100+ 条 "collection posts does not exist"。
 */
const parser = new MarkdownIt();

function stripInvalidXmlChars(str: string): string {
	return str.replace(
		// biome-ignore lint/suspicious/noControlCharactersInRegex: https://www.w3.org/TR/xml/#charsets
		/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F-\x9F\uFDD0-\uFDEF\uFFFE\uFFFF]/g,
		"",
	);
}

export async function GET(context: APIContext) {
	const docs = await getCollection("library");

	// 按更新时间倒序，最多 50 条（RSS 阅读器不需要全量）
	const items = docs
		.map((d) => ({
			doc: d,
			date: d.data.updated ?? d.data.created,
			title:
				d.data.title ?? (d.id.split("/").pop() ?? d.id).replace(/\.md$/, ""),
		}))
		.sort((a, b) => {
			const av = a.date?.valueOf() ?? 0;
			const bv = b.date?.valueOf() ?? 0;
			return bv - av;
		})
		.slice(0, 50);

	return rss({
		title: siteConfig.title,
		description: siteConfig.subtitle || "No description",
		site: context.site ?? "https://zhangzhongze.pages.dev",
		items: items.map(({ doc, date, title }) => {
			const content = typeof doc.body === "string" ? doc.body : "";
			return {
				title,
				pubDate: date ?? new Date(),
				description: "",
				// 详情页路径：/library/<domain>/<slug>/（slug 要剥 .md）
				link: url(`/library/${doc.id.replace(/\.md$/, "")}/`),
				content: sanitizeHtml(parser.render(stripInvalidXmlChars(content)), {
					allowedTags: sanitizeHtml.defaults.allowedTags.concat(["img"]),
				}),
			};
		}),
		customData: `<language>${siteConfig.lang}</language>`,
	});
}
