/**
 * 工具注册表 —— 数据与模板分离
 *
 * 为什么单独一个文件：
 *   scripts/add-tool.py 从 GitHub Release 自动生成条目时只改这个文件，
 *   不碰 tools.astro 的模板与样式。手写也改这里。
 *
 * 加工具：
 *   ./scripts/add-tool.py w0odst0ck/<repo> --name "名称" --desc "说明"
 *   或手动往下面数组加一条。
 */

export interface ToolDownload {
	label: string;
	href: string;
	note?: string;
}

export interface Tool {
	name: string;
	desc: string;
	/** extension=下载安装 / web=点开就用 / local=本机服务 */
	kind: "web" | "extension" | "local";
	href?: string;
	downloads?: ToolDownload[];
	tag: string;
	status: "可用" | "开发中" | "本机";
	install?: string[];
	/** 来源仓库，便于日后更新时定位 */
	repo?: string;
	version?: string;
}

export const tools: Tool[] = [
	{
		name: "X Media Grab",
		desc: "把 X.com 帖子里你喜欢的图片存下来。限速运行、不需要登录账号、不批量抓取——只处理你自己点开看到的帖子。",
		kind: "extension",
		tag: "Chrome",
		status: "可用",
		downloads: [
			{ label: "扩展 v0.3.0", href: "https://github.com/w0odst0ck/x-media-grab/releases/download/v0.3.0/x-media-grab-0.3.0-chrome.zip", note: "82 KB" },
		],
		install: [
			"下载 zip，解压到一个长期保留的文件夹（别放下载目录，清了就失效）",
			"打开 <code>chrome://extensions</code>，右上角开启「开发者模式」",
			"点「加载已解压的扩展程序」，选中刚解压的文件夹",
		],
		repo: "w0odst0ck/x-media-grab",
		version: "v0.3.0",
	},
	{
		name: "选品工具 · PageHarvest",
		desc: "把 1688 / 震坤行 / 京东的商品页变成 Excel。数据全部在本地处理，不上传服务器。",
		kind: "extension",
		tag: "1688 · 京东 · 震坤行",
		status: "可用",
		downloads: [
			{ label: "扩展 v2.1", href: "https://github.com/w0odst0ck/PageHarvest/releases/download/v2.1/pageharvest-extension.zip", note: "378 KB" },
			{ label: "Windows 版", href: "https://github.com/w0odst0ck/PageHarvest/releases/download/v2.1/PageHarvest.exe", note: "13 MB" },
			{ label: "网页版（免安装）", href: "/pageharvest/app.html", note: "直接打开" },
		],
		install: [
			"扩展：解压 zip → <code>chrome://extensions</code> → 开发者模式 → 加载已解压的扩展程序",
			"Windows 版：双击 exe 直接运行",
			"网页版：点「网页版」链接，上传商品页 ZIP 即可",
		],
		repo: "w0odst0ck/PageHarvest",
		version: "v2.1",
	},
	{
		name: "达人采集 · MediaCrawler",
		desc: "抖音 / B站 达人画像与作品采集，写入本地数仓，用于筛选潜在合作对象。",
		kind: "local",
		href: "http://localhost:8100",
		tag: "抖音 · B站",
		status: "本机",
	},
];