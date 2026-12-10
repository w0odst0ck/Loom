#!/usr/bin/env python3
"""
从 GitHub Release 生成工具卡片条目 → 追加到 Loom 工具页。

为什么需要：
  tools.astro 里的卡片是手写的 TypeScript。每加一个扩展要查 release 的
  产物名、文件大小、拼下载 URL，容易写错（尤其 tag 前缀 v 和文件名里的
  版本号不一定一致）。这个脚本直接问 GitHub API，避免手抄。

用法：
  ./scripts/add-tool.py <repo> --name "显示名" --desc "一句话说明" [选项]

  # 最简：只有扩展包
  ./scripts/add-tool.py w0odst0ck/x-media-grab \\
      --name "X Media Grab" --desc "下载 X.com 帖子图片" --tag Chrome

  # 多产物（扩展 + 桌面版），用 --asset 指定要哪些，可改标签
  ./scripts/add-tool.py w0odst0ck/PageHarvest \\
      --name "选品工具 · PageHarvest" --desc "商品页转 Excel" \\
      --tag "1688 · 京东 · 震坤行" \\
      --asset "*.zip:扩展 v{ver}" --asset "*.exe:Windows 版"

  # 只要部分产物（默认全部）
  ./scripts/add-tool.py owner/repo --name X --desc Y --asset "*.zip" --asset "*.exe"

  # 先看会生成什么，不写文件
  ./scripts/add-tool.py owner/repo --name X --desc Y --dry-run

产物规则：
  --asset 接受 "模式:标签" 形式，模式是文件名通配（fnmatch）。
  {ver} 占位符会被替换成 tag 去掉前导 v 后的版本号。
  不传 --asset 时，所有非源码包产物都收录，标签用「扩展 v{ver}」。

写入位置：
  默认写 <repo>/src/data/tools.ts（构建期被 tools.astro 读取）。
  不直接改 astro 文件 —— 让数据与模板分离，脚本只管数据。
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
from pathlib import Path

# 脚本位于 <repo>/scripts/add-tool.py，仓库根即上一级
ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / "src" / "data" / "tools.ts"


def run_gh(repo: str) -> dict:
    """取最新 release 的 tag、发布时间、产物列表。"""
    try:
        out = subprocess.run(
            [
                "gh", "release", "view", "--repo", repo,
                "--json", "tagName,publishedAt,assets",
            ],
            capture_output=True, text=True, timeout=60, check=True,
        )
    except FileNotFoundError:
        sys.exit("✗ 找不到 gh CLI，先装：https://cli.github.com")
    except subprocess.CalledProcessError as e:
        msg = (e.stderr or "").strip()
        if "release not found" in msg.lower() or "no releases" in msg.lower():
            sys.exit(f"✗ {repo} 没有 release。先发一版，或手动写卡片。")
        sys.exit(f"✗ gh 调用失败：{msg[:300]}")
    return json.loads(out.stdout)


def download_url(repo: str, tag: str, name: str) -> str:
    """
    拼浏览器可用的下载地址。
    注意 gh 返回的 assets[].url 是 API 端点（需要 token），
    给用户点的是 releases/download 路径。
    """
    return f"https://github.com/{repo}/releases/download/{tag}/{name}"


def human_size(n: int) -> str:
    """字节 → 人类可读。工具包通常 <1MB 或十几 MB。"""
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.0f} KB"
    return f"{n / (1024 * 1024):.0f} MB"


def parse_asset_spec(spec: str) -> tuple[str, str]:
    """'*.zip:扩展 v{ver}' → ('*.zip', '扩展 v{ver}')"""
    if ":" in spec:
        pat, label = spec.rsplit(":", 1)
        return pat.strip(), label.strip()
    return spec.strip(), "下载"


def version_of(tag: str) -> str:
    """v0.3.0 → 0.3.0；release-1.2 → release-1.2（去掉前导 v 即可）"""
    return tag[1:] if tag.startswith("v") else tag


def collect_assets(repo: str, assets: list[dict], specs: list[str], tag: str) -> list[dict]:
    """
    按 spec 筛产物。没给 spec 就全收（排除 GitHub 自动生成的源码包，
    它们在 release.assets 里本来就不出现，所以无需额外过滤）。
    """
    ver = version_of(tag)
    ver_plain = re.sub(r"^v", "", tag)

    picks: list[dict] = []
    if not specs:
        for a in assets:
            picks.append({
                "label": f"下载 v{ver_plain}",
                "href": download_url(repo, tag, a["name"]),
                "note": human_size(a["size"]),
            })
        return picks

    for spec in specs:
        pat, label = parse_asset_spec(spec)
        matched = [a for a in assets if fnmatch.fnmatch(a["name"], pat)]
        if not matched:
            print(f"  ⚠️ 没有产物匹配 {pat}（可选：{[a['name'] for a in assets]}）",
                  file=sys.stderr)
            continue
        for a in matched:
            picks.append({
                "label": label.replace("{ver}", ver).replace("{ver_plain}", ver_plain),
                "href": download_url(repo, tag, a["name"]),
                "note": human_size(a["size"]),
            })
    return picks


def ts_literal(obj: dict, indent: int = 2) -> str:
    """把 dict 转成 TypeScript 对象字面量（保持可读、按项目风格缩进 tab）。"""
    pad = "\t" * indent
    pad_in = "\t" * (indent + 1)
    lines = ["{"]
    for k, v in obj.items():
        if v is None:
            continue
        if isinstance(v, list):
            if not v:
                continue
            if all(isinstance(x, str) for x in v):
                inner = ", ".join(json.dumps(x, ensure_ascii=False) for x in v)
                lines.append(f"{pad_in}{k}: [{inner}],")
            else:
                lines.append(f"{pad_in}{k}: [")
                for item in v:
                    one = ", ".join(
                        f"{kk}: {json.dumps(vv, ensure_ascii=False)}"
                        for kk, vv in item.items() if vv is not None
                    )
                    lines.append(f"{pad_in}\t{{ {one} }},")
                lines.append(f"{pad_in}],")
        else:
            lines.append(f"{pad_in}{k}: {json.dumps(v, ensure_ascii=False)},")
    lines.append(pad + "}")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(
        description="从 GitHub Release 生成工具卡片，写入 tools.registry.ts",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    ap.add_argument("repo", help="owner/repo，例如 w0odst0ck/x-media-grab")
    ap.add_argument("--name", required=True, help="卡片标题")
    ap.add_argument("--desc", required=True, help="一句话说明")
    ap.add_argument("--tag", default="Chrome", help="右下角标签，默认 Chrome")
    ap.add_argument("--kind", default="extension",
                    choices=["extension", "web", "local"], help="工具形态")
    ap.add_argument("--asset", action="append", default=[],
                    metavar="PATTERN[:LABEL]",
                    help="要收录的产物通配，可多次。不传则全收")
    ap.add_argument("--install", action="append", default=[],
                    help="安装步骤，可多次。默认按 kind=extension 给三步")
    ap.add_argument("--status", default="可用", choices=["可用", "开发中", "本机"])
    ap.add_argument("--dry-run", action="store_true", help="只打印，不写文件")
    args = ap.parse_args()

    print(f"→ 读取 {args.repo} 最新 release…")
    rel = run_gh(args.repo)
    tag = rel["tagName"]
    assets = rel.get("assets") or []
    if not assets:
        sys.exit(f"✗ {args.repo} 的 {tag} 没有产物附件")

    print(f"   tag={tag}  产物 {len(assets)} 个：{[a['name'] for a in assets]}")
    downloads = collect_assets(args.repo, assets, args.asset, tag)
    if not downloads:
        sys.exit("✗ 筛选后没有产物，检查 --asset 是否写错")

    install = args.install
    if not install and args.kind == "extension":
        install = [
            "下载 zip，解压到一个长期保留的文件夹（别放下载目录，清了就失效）",
            "打开 <code>chrome://extensions</code>，右上角开启「开发者模式」",
            "点「加载已解压的扩展程序」，选中刚解压的文件夹",
        ]

    entry = {
        "name": args.name,
        "desc": args.desc,
        "kind": args.kind,
        "tag": args.tag,
        "status": args.status,
        "downloads": downloads,
        "install": install or None,
        "repo": args.repo,
        "version": tag,
    }

    body = ts_literal(entry, 1)
    print("\n生成的卡片：")
    print(body)

    if args.dry_run:
        print("\n(--dry-run，未写入)")
        return

    if not REGISTRY.exists():
        sys.exit(f"✗ 找不到 {REGISTRY}，先跑 tools.astro 的重构")

    text = REGISTRY.read_text(encoding="utf-8")
    marker = "export const tools: Tool[] = ["
    if marker not in text:
        sys.exit(f"✗ {REGISTRY} 里找不到 {marker}")

    # 去重：必须 repo 与 version 出现在同一张卡片里才算重复。
    # 早先版本分别全文搜两个字符串 —— 两个不同仓库都用 v1.0 时会误判。
    for block in re.split(r"\n\t\{", text):
        if f'repo: "{args.repo}"' in block and f'version: "{tag}"' in block:
            print(f"\n⚠️ {args.repo} {tag} 已在注册表里，跳过写入。")
            return

    head, rest = text.split(marker, 1)
    close = rest.rfind("];")
    if close == -1:
        sys.exit("✗ tools 数组没有正确闭合")

    new_text = f"{head}{marker}{rest[:close].rstrip()}\n\t{body},\n{rest[close:]}"
    REGISTRY.write_text(new_text, encoding="utf-8")
    print(f"\n✅ 已写入 {REGISTRY.relative_to(ROOT)}")
    print("   下一步：pnpm lint:css && pnpm build")


if __name__ == "__main__":
    main()