import type {
	ExpressiveCodeConfig,
	LicenseConfig,
	NavBarConfig,
	ProfileConfig,
	SiteConfig,
} from "./types/config";
import { LinkPreset } from "./types/config";

/**
 * 知识库开关 —— 2026-12-15 用户决定暂时下线
 *
 * 为什么做成开关而不是删代码：文档要全部重写，页面结构本身没问题，
 * 重写一部分后要重新上线。一个布尔量控制三处：顶栏链接、首页入口卡、
 * 路由生成。改回 true 即恢复，不用翻代码改多处。
 *
 * 关闭时 /library/* 仍会构建（Astro 静态路由），只是站上不再有入口。
 * 若要连直接访问也挡掉，得在 404 或 middleware 里处理 —— 当前不需要。
 */
export const libraryEnabled = false;

export const siteConfig: SiteConfig = {
	title: "Loom",
	subtitle: "把散落的数据织成一匹布",
	lang: "zh_CN", // Language code, e.g. 'en', 'zh_CN', 'ja', etc.
	themeColor: {
		hue: 250, // Default hue for the theme color, from 0 to 360. e.g. red: 0, teal: 200, cyan: 250, pink: 345
		fixed: false, // Hide the theme color picker for visitors
	},
	banner: {
		enable: false,
		src: "assets/images/demo-banner.png", // Relative to the /src directory. Relative to the /public directory if it starts with '/'
		position: "center", // Equivalent to object-position, only supports 'top', 'center', 'bottom'. 'center' by default
		credit: {
			enable: false, // Display the credit text of the banner image
			text: "", // Credit text to be displayed
			url: "", // (Optional) URL link to the original artwork or artist's page
		},
	},
	toc: {
		enable: true, // Display the table of contents on the right side of the post
		depth: 2, // Maximum heading depth to show in the table, from 1 to 3
	},
	favicon: [
		{
			src: "/brand/icon-32.png",
			theme: "light",
			sizes: "32x32",
		},
		{
			src: "/brand/icon-32.png",
			theme: "dark",
			sizes: "32x32",
		},
	],
};

export const navBarConfig: NavBarConfig = {
	links: [
		LinkPreset.Home,
		{
			name: "看板",
			url: "/dashboards/",
		},
		{
			name: "资源",
			url: "/resources/",
		},
		// 知识库暂时下线（见 libraryEnabled）
		...(libraryEnabled ? [{ name: "知识库", url: "/library/" }] : []),
		{
			name: "工具",
			url: "/tools/",
		},
		{
			name: "GitHub",
			url: "https://github.com/w0odst0ck", // Internal links should not include the base path, as it is automatically added
			external: true, // Show an external link icon and will open in a new tab
		},
	],
};

export const profileConfig: ProfileConfig = {
	name: "Loom",
	bio: "个人数据中台 · 看板 / 资源 / 工具",

	links: [
		{
			name: "GitHub",
			icon: "fa6-brands:github",
			url: "https://github.com/w0odst0ck",
		},
	],
};

export const licenseConfig: LicenseConfig = {
	enable: true,
	name: "CC BY-NC-SA 4.0",
	url: "https://creativecommons.org/licenses/by-nc-sa/4.0/",
};

export const expressiveCodeConfig: ExpressiveCodeConfig = {
	// Note: Some styles (such as background color) are being overridden, see the astro.config.mjs file.
	// Please select a dark theme, as this blog theme currently only supports dark background color
	theme: "github-dark",
};
