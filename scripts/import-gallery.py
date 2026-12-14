#!/usr/bin/env python3
"""
图集导入 —— 把一个采集 zip 变成站点能用的资源。

输入 zip 结构（采集器标准格式）：
    media/<tweet_id>_<n>.jpg      原图
    meta/<tweet_id>_<n>.jpg.json  单张图的元数据（含 content / date / author）

输出：
    public/assets/<id>/<tweet_id>_<n>.webp   缩略图（长边 ≤ THUMB_MAX）
    assets/manifest.json                     追加/替换一条资源记录

用法：
    ./scripts/import-gallery.py <zip路径> --id <slug> --title <标题> \
        --summary <一句话> [--tags a,b,c] [--status available] [--dry-run]

设计取舍：
- 只生成缩略图，原档留在本地（资源页定位就是「站内预览、原档不公开」）。
- 缩略图长边 900px：九宫格与详情页都够清晰，单张 ~60KB。
- 文件名沿用推文 ID，保留可追溯性（能从站上回到原始出处）。
- 重跑同 id 会替换记录并覆盖图片，不会产生重复条目。
"""

from __future__ import annotations

import argparse
import io
import json
import pathlib
import re
import sys
import zipfile

try:
    from PIL import Image
except ImportError:
    sys.exit("需要 Pillow：pip install Pillow")

ROOT = pathlib.Path(__file__).resolve().parent.parent
PUBLIC_ASSETS = ROOT / "public" / "assets"
MANIFEST = ROOT / "assets" / "manifest.json"

THUMB_MAX = 900
THUMB_QUALITY = 80
# 详情页只放少量预览。图集动辄上百张，全渲染既拖首屏、
# 也让页面变成刷不完的图墙；挑 10 张足够说明「这批图是什么」。
# 想看全部走评论区索取原档（资源页定位本来如此）。
MAX_PREVIEWS = 10


def slug_ok(s: str) -> bool:
    return bool(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", s))


def load_meta(zf: zipfile.ZipFile) -> dict[str, dict]:
    """读出所有 meta/*.json，键 = 图片文件名（不含 .json）。"""
    out: dict[str, dict] = {}
    for name in zf.namelist():
        if name.startswith("meta/") and name.endswith(".json"):
            key = pathlib.PurePosixPath(name).name[: -len(".json")]
            try:
                out[key] = json.loads(zf.read(name))
            except json.JSONDecodeError as e:
                print(f"  ⚠ 跳过坏 meta {name}: {e}")
    return out


def pick_images(zf: zipfile.ZipFile) -> list[str]:
    exts = {".jpg", ".jpeg", ".png", ".webp"}
    return [
        n
        for n in zf.namelist()
        if n.startswith("media/")
        and pathlib.PurePosixPath(n).suffix.lower() in exts
    ]


def make_thumb(raw: bytes, dest: pathlib.Path) -> int:
    """转 webp 并缩放。返回写入字节数。"""
    im = Image.open(io.BytesIO(raw))
    im = im.convert("RGB")  # 统一掉 alpha / 调色板，webp 更稳
    im.thumbnail((THUMB_MAX, THUMB_MAX), Image.LANCZOS)
    dest.parent.mkdir(parents=True, exist_ok=True)
    im.save(dest, "WEBP", quality=THUMB_QUALITY, method=6)
    return dest.stat().st_size


def alt_for(name: str, meta: dict[str, dict]) -> str:
    """用推文正文当 alt；没有正文就退回作者名 + 序号。"""
    m = meta.get(name, {})
    text = (m.get("content") or "").strip()
    if text:
        return re.sub(r"\s+", " ", text)[:120]
    author = (m.get("author") or {}).get("name") or "未知作者"
    return f"{author} 的图片"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("zip_path")
    ap.add_argument("--id", required=True, help="资源 id，小写连字符，决定目录名")
    ap.add_argument("--title", required=True)
    ap.add_argument("--summary", required=True)
    ap.add_argument("--description", default="")
    ap.add_argument("--tags", default="")
    ap.add_argument("--status", default="available", choices=["available", "collecting", "planned"])
    ap.add_argument("--source", default="")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if not slug_ok(args.id):
        return print(f"✗ id 必须是小写字母/数字/连字符：{args.id}") or 1

    zp = pathlib.Path(args.zip_path).expanduser()
    if not zp.exists():
        return print(f"✗ 找不到 zip：{zp}") or 1

    zf = zipfile.ZipFile(zp)
    images = pick_images(zf)
    meta = load_meta(zf)
    if not images:
        return print("✗ zip 里没有图片") or 1

    # 按发布时间倒序（新的在前）；无 meta 的排最后
    def base_of(path: str) -> str:
        return pathlib.PurePosixPath(path).name

    def sort_key(n: str) -> str:
        return meta.get(base_of(n), {}).get("date") or ""

    images.sort(key=sort_key, reverse=True)

    out_dir = PUBLIC_ASSETS / args.id
    print(f"图集 id: {args.id}")
    print(f"图片数: {len(images)}（有 meta 的 {sum(1 for i in images if base_of(i) in meta)} 张）")
    print(f"输出到: {out_dir}")
    if args.dry_run:
        print("（--dry-run，不写文件）")
        for n in images[:5]:
            print(f"  · {n}")
        print(f"  … 共 {len(images)} 张")
        return 0

    previews = []
    total_bytes = 0
    # 只转要用的那几张。早先版本把 48 张全转完再截前 10，
    # 仓库里白白多出 38 个没人引用的 webp（约 1.5MB）。
    to_convert = images[:MAX_PREVIEWS]
    for idx, name in enumerate(to_convert):
        base = pathlib.PurePosixPath(name).stem  # 2106076009220997532_1
        dest = out_dir / f"{base}.webp"
        size = make_thumb(zf.read(name), dest)
        total_bytes += size
        base_name = base_of(name)
        previews.append(
            {
                "src": f"/assets/{args.id}/{base}.webp",
                "alt": alt_for(base_name, meta),
                "caption": (meta.get(base_name, {}).get("date") or ""),
            }
        )
        print(f"  转换 {idx + 1}/{len(to_convert)}")

    # 清掉上次导入留下、但这次不再引用的 webp
    keep = {f"{pathlib.PurePosixPath(n).stem}.webp" for n in to_convert}
    if out_dir.exists():
        stale = [p for p in out_dir.glob("*.webp") if p.name not in keep]
        for p in stale:
            p.unlink()
        if stale:
            print(f"  清理旧预览 {len(stale)} 张")

    dates = [d for d in (meta.get(base_of(n), {}).get("date") for n in images) if d]
    created = min(dates)[:10] if dates else ""
    updated = max(dates)[:10] if dates else ""
    authors = {(meta.get(base_of(n), {}).get("author") or {}).get("name") for n in images}
    authors.discard(None)
    source = args.source or (
        f"X (Twitter) @{'、@'.join(sorted(authors))}" if authors else "本地采集"
    )

    record = {
        "id": args.id,
        "title": args.title,
        "summary": args.summary,
        "kind": "gallery",
        "status": args.status,
        "tags": [t.strip() for t in args.tags.split(",") if t.strip()],
        "scale": f"{len(images)} 张",
        "size": f"{sum(zf.getinfo(i).file_size for i in images) / 1024 / 1024:.1f} MB",
        "created_at": created,
        "updated_at": updated,
        "source": source,
        "format": "JPEG / WebP",
        "previews": previews,
    }
    if args.description:
        record["description"] = args.description

    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assets = data.get("assets", [])
    assets = [a for a in assets if a.get("id") != args.id]  # 重跑时替换
    assets.insert(0, record)
    data["assets"] = assets
    MANIFEST.write_text(
        json.dumps(data, ensure_ascii=False, indent="\t") + "\n", encoding="utf-8"
    )

    print()
    print(f"✓ {len(previews)} 张缩略图 → {out_dir}")
    print(f"✓ 预览总重 {total_bytes / 1024:.0f} KB（原图 {record['size']}）")
    print(f"✓ manifest 已更新（共 {len(assets)} 条资源）")
    print()
    print("下一步：pnpm dev → 看 http://localhost:4321/resources/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
