#!/usr/bin/env python3
"""
按当前权重重排已有图集的预览，不重读 zip。

为什么单独一个脚本：ENGAGEMENT_WEIGHTS 改了以后，index.json 里
存着每张图的六项指标原值，重算 score 就能重排。不需要重新解压
几百 MB 的 zip、也不需要重新转 WebP（图片文件本来就还在）。

用法:
    ./scripts/rescore-gallery.py            # 重排全部图集
    ./scripts/rescore-gallery.py soogz1     # 只重排指定图集
    ./scripts/rescore-gallery.py --dry-run  # 只看会怎么变，不写文件
"""

from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
PUBLIC_ASSETS = ROOT / "public" / "assets"
MANIFEST = ROOT / "assets" / "manifest.json"

MAX_PREVIEWS = 9
ENGAGEMENT_WEIGHTS = {
    "favorite_count": 0.60,
    "bookmark_count": 0.25,
    "retweet_count": 0.0562,
    "reply_count": 0.0562,
    "quote_count": 0.0187,
    "view_count": 0.0187,
}


def score(e: dict) -> float:
    total = 0.0
    for field, weight in ENGAGEMENT_WEIGHTS.items():
        v = e.get(field)
        if isinstance(v, int) and v > 0:
            total += weight * math.log1p(v)
    return round(total, 4)


def pick(images: list[dict]) -> list[dict]:
    """按热度排序 + 按推文去重，取前 MAX_PREVIEWS 条。"""
    ranked = sorted(images, key=lambda e: (score(e), e.get("date") or ""), reverse=True)
    seen: set[str] = set()
    out: list[dict] = []
    for e in ranked:
        tid = e.get("tweet_id") or e.get("file") or ""
        if tid in seen:
            continue
        seen.add(tid)
        out.append(e)
        if len(out) >= MAX_PREVIEWS:
            break
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("gallery_id", nargs="?", help="只重排这个图集；省略则全部")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assets = manifest.get("assets", [])
    targets = [a for a in assets if not args.gallery_id or a["id"] == args.gallery_id]
    if not targets:
        return print(f"✗ 找不到图集 {args.gallery_id}") or 1

    for asset in targets:
        gid = asset["id"]
        index_path = PUBLIC_ASSETS / gid / "index.json"
        if not index_path.exists():
            print(f"⚠ {gid}: 无 index.json，跳过（需重跑 import-gallery.py）")
            continue

        idx = json.loads(index_path.read_text(encoding="utf-8"))
        before = [p["src"] for p in asset.get("previews", [])]

        # 重算每张图的分数并写回索引
        for e in idx["images"]:
            e["score"] = score(e)

        picked = pick(idx["images"])
        after = [f"/assets/{gid}/{e['stem']}.webp" for e in picked]

        # 校验：选中的图片文件必须存在
        missing = [s for s in after if not (PUBLIC_ASSETS / gid / pathlib.PurePath(s).name).exists()]
        if missing:
            print(f"⚠ {gid}: 缺 {len(missing)} 个 webp 文件，跳过（需重跑 import）")
            for m in missing[:3]:
                print(f"    {pathlib.PurePath(m).name}")
            continue

        # 顺序也算变化 —— 热度重排常常只是名次互换，集合不变
        changed = before != after
        print(f"{gid:16} {'变化' if changed else '未变'}  {len(after)} 张")
        if changed and args.dry_run:
            added = [pathlib.PurePath(s).name for s in after if s not in before]
            removed = [pathlib.PurePath(s).name for s in before if s not in after]
            if added:
                print(f"    + {', '.join(added[:4])}")
            if removed:
                print(f"    - {', '.join(removed[:4])}")

        if args.dry_run:
            continue

        # 写回预览列表
        asset["previews"] = [
            {
                "src": f"/assets/{gid}/{e['stem']}.webp",
                "alt": (e.get("content") or "").strip()[:120]
                or f"{e.get('author') or '未知作者'} 的图片",
                "caption": e.get("date") or "",
            }
            for e in picked
        ]

        index_path.write_text(
            json.dumps(idx, ensure_ascii=False, indent="\t") + "\n", encoding="utf-8"
        )

        # 删掉不再引用的 webp（保留索引里其他图的不动——它们本来就没转）
        keep = {f"{e['stem']}.webp" for e in picked}
        stale = [p for p in (PUBLIC_ASSETS / gid).glob("*.webp") if p.name not in keep]
        for p in stale:
            p.unlink()
        if stale:
            print(f"    清理 {len(stale)} 个旧预览")

    if args.dry_run:
        print("\n（--dry-run，未写文件）")
        return 0

    MANIFEST.write_text(
        json.dumps(manifest, ensure_ascii=False, indent="\t") + "\n", encoding="utf-8"
    )
    print(f"\n✓ manifest 已更新（{len(targets)} 个图集）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())