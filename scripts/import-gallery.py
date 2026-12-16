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
    # 新图集
    ./scripts/import-gallery.py <zip> --id <slug> --title <标题> --summary <一句话>

    # 已有图集追加新图（同一 id 即增量合并）
    ./scripts/import-gallery.py <新zip> --id <slug>

设计取舍：
- 只生成缩略图，原档留在本地（资源页定位就是「站内预览、原档不公开」）。
- 缩略图长边 900px：九宫格与详情页都够清晰，单张 ~60KB。
- 文件名沿用推文 ID，保留可追溯性（能从站上回到原始出处）。

增量语义（2026-12-15 用户明确要求）：
- 同一 id 再跑一次 = 合并，不是覆盖。新图并入，旧图保留。
- 图片按文件名去重（推文 ID 天然唯一），重复导入同一张不会产生副本。
- 每个图集在 public/assets/<id>/index.json 存完整索引（全部图片，
  不只是站上展示的那 10 张），下次导入据此合并，并知道总数。
- 只在本地生成前 N 张预览的 webp；索引记录全部，避免仓库膨胀。
- 元数据文件是权威来源：重跑同一 id 时，新 zip 里的 meta 会更新旧条目
  （采集器补全了正文/日期的情况）。
"""

from __future__ import annotations

import argparse
import io
import json
import math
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
# 预览张数：不强制具体数字（用户 2026-12-15：「不强求数量」）。
# 只设上限 —— 小于 10 张，即最多 9 张；图集本身不足 9 张就全放。
# 不做下限约束：只有 3、4 张的图集也是完整内容，不该被拦。
MAX_PREVIEWS = 9

# ── 预览排序：按互动热度打分 ──────────────────────────
# 用户口径（2026-12-15）：用 favorite/retweet/reply/quote/bookmark/view
# 加权打分，取 top。直接加权会被 view_count（30 万级）吃掉全部差异，
# 所以每项先取 log1p 压到同一量级，再加权。
# 权重分配（用户 2026-12-15 拍板）：
#   收藏 .60 + 书签 .25 = .85 直接指定，是绝对主导的两项；
#   其余四项按各自原比例 .15/.15/.05/.05 等比缩小到合计 .15。
#   结果是转推/回复各 .0562、引用/浏览各 .0187。
# 为什么收藏压过浏览：收藏是观众主动留下的强信号，浏览划过去就算。
# 实测贡献占比：收藏 69.6% / 书签 21.4% / 转推 3.4% / 浏览 3.2% /
# 回复 2.4% / 引用 0.1%。
ENGAGEMENT_WEIGHTS = {
    "favorite_count": 0.60,
    "bookmark_count": 0.25,
    "retweet_count": 0.0562,
    "reply_count": 0.0562,
    "quote_count": 0.0187,
    "view_count": 0.0187,
}
# 这些字段存进索引，方便日后调权重重排而不必重读 zip
ENGAGEMENT_FIELDS = tuple(ENGAGEMENT_WEIGHTS)


def engagement_score(m: dict) -> float:
    """互动热度分。各指标取 log1p 消除量级差，再按权重累加。"""
    total = 0.0
    for field, weight in ENGAGEMENT_WEIGHTS.items():
        v = m.get(field)
        if isinstance(v, int) and v > 0:
            total += weight * math.log1p(v)
    return round(total, 4)


def slug_ok(s: str) -> bool:
    return bool(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", s))


class Source:
    """
    统一的图集来源 —— 目录或 zip 都按同一套接口取图。

    为什么需要：采集器有两种产出形态
      - zip：media/x.jpg 或 <账号>/media/x.jpg
      - 解包目录：<账号>/media/、<账号>/meta/
    两者数据完全一样，只是外层包装不同。早期脚本只认 zip，
    目录形式会报「没有图片」。
    """

    def __init__(self, path: pathlib.Path):
        self.path = path
        self.is_zip = path.is_file() and path.suffix.lower() == ".zip"
        self._zf = zipfile.ZipFile(path) if self.is_zip else None

    # ── 统一取「条目名」用于探测前缀 ──────────────────
    def names(self) -> list[str]:
        if self.is_zip:
            return self._zf.namelist()
        # 目录模式：返回相对于 path 的 POSIX 路径
        return [
            p.relative_to(self.path).as_posix()
            for p in self.path.rglob("*")
            if p.is_file()
        ]

    def read(self, name: str) -> bytes:
        if self.is_zip:
            return self._zf.read(name)
        return (self.path / name).read_bytes()

    def size(self, name: str) -> int:
        if self.is_zip:
            return self._zf.getinfo(name).file_size
        return (self.path / name).stat().st_size


def detect_prefix(names: list[str]) -> str:
    """
    采集器有两种打包方式：
        media/x.jpg              （无外层目录）
        <账号>/media/x.jpg       （多套一层账号目录）
    返回 media/ 之前的前缀（含结尾斜杠，无前缀则空串）。
    """
    for n in names:
        idx = n.find("media/")
        if idx == 0:
            return ""
        if idx > 0:
            return n[:idx]
    return ""


def load_meta(src: "Source", prefix: str = "") -> dict[str, dict]:
    """读出所有 <prefix>meta/*.json，键 = 图片文件名（不含 .json）。"""
    out: dict[str, dict] = {}
    marker = prefix + "meta/"
    for name in src.names():
        if name.startswith(marker) and name.endswith(".json"):
            key = pathlib.PurePosixPath(name).name[: -len(".json")]
            try:
                out[key] = json.loads(src.read(name))
            except json.JSONDecodeError as e:
                print(f"  ⚠ 跳过坏 meta {name}: {e}")
    return out


def pick_images(src: "Source", prefix: str = "") -> list[str]:
    exts = {".jpg", ".jpeg", ".png", ".webp"}
    marker = prefix + "media/"
    return [
        n
        for n in src.names()
        if n.startswith(marker) and pathlib.PurePosixPath(n).suffix.lower() in exts
    ]


def make_thumb(raw: bytes, dest: pathlib.Path) -> int:
    """转 webp 并缩放。返回写入字节数。"""
    im = Image.open(io.BytesIO(raw))
    im = im.convert("RGB")  # 统一掉 alpha / 调色板，webp 更稳
    im.thumbnail((THUMB_MAX, THUMB_MAX), Image.LANCZOS)
    dest.parent.mkdir(parents=True, exist_ok=True)
    im.save(dest, "WEBP", quality=THUMB_QUALITY, method=6)
    return dest.stat().st_size


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("zip_path", help="图集 zip 或解包后的目录")
    ap.add_argument("--id", required=True, help="资源 id，小写连字符，决定目录名")
    ap.add_argument("--title", default="", help="新图集必填；增量可省略（沿用旧值）")
    ap.add_argument("--summary", default="", help="新图集必填；增量可省略（沿用旧值）")
    ap.add_argument("--description", default="")
    ap.add_argument("--tags", default="")
    ap.add_argument(
        "--status",
        default="",
        choices=["", "available", "collecting", "planned"],
        help="新图集默认 available；增量省略则沿用旧值",
    )
    ap.add_argument("--source", default="")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if not slug_ok(args.id):
        return print(f"✗ id 必须是小写字母/数字/连字符：{args.id}") or 1

    zp = pathlib.Path(args.zip_path).expanduser()
    if not zp.exists():
        return print(f"✗ 找不到路径：{zp}") or 1

    src = Source(zp)
    prefix = detect_prefix(src.names())
    if prefix:
        print(f"检测到外层目录：{prefix}（自动剥离）")
    images = pick_images(src, prefix)
    meta = load_meta(src, prefix)
    if not images:
        return print("✗ 没有图片（期望 media/ 或 <账号>/media/）") or 1

    # ── 读既有索引（增量合并用）─────────────────────────────
    out_dir = PUBLIC_ASSETS / args.id
    index_path = out_dir / "index.json"
    existing_index: dict[str, dict] = {}
    if index_path.exists():
        try:
            idx = json.loads(index_path.read_text(encoding="utf-8"))
            existing_index = {e["file"]: e for e in idx.get("images", [])}
        except (json.JSONDecodeError, KeyError) as e:
            return print(f"✗ 索引损坏 {index_path}: {e}") or 1

    is_incremental = bool(existing_index)
    if is_incremental:
        print(f"已有索引：{len(existing_index)} 张，本次做增量合并")
        if not args.title or not args.summary:
            # 沿用 manifest 里现有的标题/摘要
            data_prev = json.loads(MANIFEST.read_text(encoding="utf-8"))
            prev = next((a for a in data_prev.get("assets", []) if a.get("id") == args.id), None)
            if prev:
                args.title = args.title or prev.get("title", "")
                args.summary = args.summary or prev.get("summary", "")
    if not args.title or not args.summary:
        return print("✗ 新图集必须给 --title 和 --summary") or 1

    # 按发布时间倒序（新的在前）；无 meta 的排最后
    def base_of(path: str) -> str:
        return pathlib.PurePosixPath(path).name

    print(f"图集 id: {args.id}")
    print(f"本次来源: {len(images)} 张（有 meta 的 {sum(1 for i in images if base_of(i) in meta)} 张）")
    print(f"输出到: {out_dir}")

    # ── 合并：本次 zip 覆盖同名的旧条目，其余旧图保留 ──────
    merged: dict[str, dict] = dict(existing_index)
    for name in images:
        bn = base_of(name)
        m = meta.get(bn, {})
        stem = pathlib.PurePosixPath(name).stem
        merged[bn] = {
            "file": bn,
            "stem": stem,
            "date": m.get("date") or "",
            "author": (m.get("author") or {}).get("name") or "",
            "content": (m.get("content") or "").strip(),
            "bytes": src.size(name),
            "src": f"/assets/{args.id}/{stem}.webp",
            # 同一推文的多张图共用一组指标，用于去重时挑代表图
            "tweet_id": str(m.get("tweet_id") or m.get("conversation_id") or bn),
            "score": engagement_score(m),
            **{f: m.get(f, 0) for f in ENGAGEMENT_FIELDS},
        }

    # 按互动热度降序；同分再用日期兜底（新的在前）
    all_images = sorted(
        merged.values(),
        key=lambda e: (e.get("score") or 0, e.get("date") or ""),
        reverse=True,
    )
    print(f"合并后总计: {len(all_images)} 张（新增 {len(merged) - len(existing_index)}）")

    if args.dry_run:
        print("（--dry-run，不写文件）")
        for e in all_images[:5]:
            print(f"  · {e['file']}")
        print(f"  … 共 {len(all_images)} 张")
        return 0

    # ── 只为「站上要展示的前 N 张」生成 webp ───────────────
    # 全量图集可能上千张，全转会把仓库撑爆；索引里记全量，
    # 磁盘上只留展示用的那几张。已有 webp 不重复转换。
    previews = []
    total_bytes = 0
    # 按推文去重：一条推文可能有多张图（同一 tweet_id 同分）。
    # 不去重的话，9 个名额会被 4~5 条推文占满，预览看起来重复。
    # 每条推文只保留分数最高的一张（即列表里最先出现的那张）。
    deduped: list[dict] = []
    seen_tweets: set[str] = set()
    for e in all_images:
        tid = e.get("tweet_id") or e.get("file") or ""
        if tid in seen_tweets:
            continue
        seen_tweets.add(tid)
        deduped.append(e)
        if len(deduped) >= MAX_PREVIEWS:
            break
    to_show = deduped
    if len(deduped) < MAX_PREVIEWS:
        print(
            f"  按推文去重后仅 {len(deduped)} 条内容"
            f"（共 {len(all_images)} 张图，{len({e.get('tweet_id') for e in all_images})} 条推文）"
        )
    # 本次 zip 里有的文件名 → 可现场转换；其余靠已有 webp
    zip_by_base = {base_of(n): n for n in images}

    converted = 0
    for idx, entry in enumerate(to_show):
        stem = entry["stem"]
        dest = out_dir / f"{stem}.webp"
        bn = entry["file"]
        if bn in zip_by_base:
            size = make_thumb(src.read(zip_by_base[bn]), dest)
            converted += 1
        elif dest.exists():
            size = dest.stat().st_size
        else:
            # 索引里有、但本地缺图且本次 zip 没带 —— 跳过并在末尾提示
            print(f"  ⚠ 缺图 {bn}（索引有记录，本地无文件，本次 zip 也没带）")
            continue
        total_bytes += size
        text = (entry.get("content") or "").strip()
        previews.append(
            {
                "src": f"/assets/{args.id}/{stem}.webp",
                "alt": (text[:120] if text else f"{entry.get('author') or '未知作者'} 的图片"),
                "caption": entry.get("date") or "",
            }
        )

    print(f"  预览 {len(previews)} 张（本次转换 {converted}，复用 {len(previews) - converted}）")
    if previews:
        top = to_show[0]
        print(
            f"  热度最高：{top['file']}（分 {top.get('score')}，"
            f"收藏 {top.get('favorite_count', 0)}）"
        )

    # 清掉不再被引用的 webp（只清本 id 目录内、且不在预览列表里的）
    keep = {f"{e['stem']}.webp" for e in to_show}
    stale = [q for q in out_dir.glob("*.webp") if q.name not in keep]
    for q in stale:
        q.unlink()
    if stale:
        print(f"  清理旧预览 {len(stale)} 张")

    # ── 写完整索引（全部图片，供下次合并与总数统计）─────────
    out_dir.mkdir(parents=True, exist_ok=True)
    index_path.write_text(
        json.dumps(
            {"id": args.id, "total": len(all_images), "images": all_images},
            ensure_ascii=False,
            indent="\t",
        )
        + "\n",
        encoding="utf-8",
    )

    # 统计以「合并后的全量」为准，不是本次 zip
    dates = [e.get("date") for e in all_images if e.get("date")]
    created = min(dates)[:10] if dates else ""
    updated = max(dates)[:10] if dates else ""
    authors = {e.get("author") for e in all_images if e.get("author")}
    total_orig_bytes = sum(e.get("bytes") or 0 for e in all_images)
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assets = data.get("assets", [])
    prev = next((a for a in assets if a.get("id") == args.id), None)

    # 来源：显式指定优先；否则按索引里的作者推断；都没有则沿用旧值
    if args.source:
        source = args.source
    elif authors:
        source = f"X (Twitter) @{'、@'.join(sorted(authors))}"
    else:
        source = prev.get("source", "本地采集") if prev else "本地采集"

    record = {
        "id": args.id,
        "title": args.title,
        "summary": args.summary,
        "kind": "gallery",
        # 增量导入时，未显式指定的字段沿用旧值
        "status": (
            args.status
            if args.status
            else (prev.get("status", "available") if prev else "available")
        ),
        "tags": (
            [t.strip() for t in args.tags.split(",") if t.strip()]
            if args.tags
            else (prev.get("tags", []) if prev else [])
        ),
        "scale": f"{len(all_images)} 张",
        "size": f"{total_orig_bytes / 1024 / 1024:.1f} MB",
        "created_at": created or (prev.get("created_at", "") if prev else ""),
        "updated_at": updated,
        "source": source,
        "format": "JPEG / WebP",
        "previews": previews,
    }
    if args.description:
        record["description"] = args.description
    elif prev and prev.get("description"):
        record["description"] = prev["description"]

    assets = [a for a in assets if a.get("id") != args.id]
    assets.insert(0, record)
    data["assets"] = assets
    MANIFEST.write_text(
        json.dumps(data, ensure_ascii=False, indent="\t") + "\n", encoding="utf-8"
    )

    print()
    print(f"✓ 图集共 {len(all_images)} 张，站上展示 {len(previews)} 张 → {out_dir}")
    print(f"✓ 预览总重 {total_bytes / 1024:.0f} KB（原图合计 {record['size']}）")
    print(f"✓ 索引已写 {index_path.name}，manifest 共 {len(assets)} 条资源")

    # 孤儿检查：manifest 有记录但目录已不在（手工删目录时容易漏）
    orphans = [a["id"] for a in assets if not (PUBLIC_ASSETS / a["id"]).exists()]
    if orphans:
        print()
        print(f"⚠ 以下图集在清单里有记录，但 public/assets/ 下没有目录：")
        for o in orphans:
            print(f"    · {o}")
        print("  若是误删，重跑导入即可恢复；确认不要了就从 assets/manifest.json 删掉该条。")

    print()
    print("下一步：pnpm dev → 看 http://localhost:4321/resources/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
