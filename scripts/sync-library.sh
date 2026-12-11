#!/usr/bin/env bash
# sync-library.sh —— 把 study-vault 的知识文档同步到 Loom
#
# 设计取舍：
#   只同步 Markdown 原文，不同步旧站的 HTML/JS/JSON。
#   Loom 自己有 astro-expressive-code（代码高亮）+ pagefind（搜索）+ remark-math
#   （公式），用原生渲染能统一视觉，也不依赖 jsdelivr 这类国内不通的 CDN。
#
# 排除：
#   misc/  （雅思内容，不公开）
#   _index.md（各领域索引，Loom 自己按 domain 分组生成）
#
# 用法：
#   ./scripts/sync-library.sh          # 同步
#   ./scripts/sync-library.sh --dry-run
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# ROOT = loom/site；study-vault 与 loom 同级在 projects/ 下
SRC="${LIBRARY_SRC:-$ROOT/../../study-vault/knowledge}"
DEST="$ROOT/src/content/library"

DRY=0
[[ "${1:-}" == "--dry-run" ]] && DRY=1

[ -d "$SRC" ] || { echo "✗ 源目录不存在：$SRC" >&2; exit 1; }

python3 - "$SRC" "$DEST" "$DRY" <<'PY'
import sys, re, shutil, yaml
from pathlib import Path

src, dest, dry = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3] == "1"

SKIP_DOMAINS = {"misc"}   # 雅思内容，用户明确不公开

files = sorted(src.rglob("*.md"))
kept, skipped = [], []

for f in files:
    rel = f.relative_to(src)
    domain = rel.parts[0] if len(rel.parts) > 1 else "_"
    if domain in SKIP_DOMAINS:
        skipped.append(str(rel)); continue
    if f.name == "_index.md" or f.name.startswith("_"):
        skipped.append(str(rel)); continue
    # 黑名单而非白名单：新增领域目录不需要改本脚本，
    # 否则「加了一个领域但忘了登记」会导致该领域整批静默丢失。
    kept.append((f, rel, domain))

print(f"源: {src}")
print(f"目标: {dest}")
print(f"收录 {len(kept)} 篇 / 跳过 {len(skipped)} 篇")
if skipped:
    print("跳过：", ", ".join(skipped[:6]) + (" …" if len(skipped) > 6 else ""))

if dry:
    print("\n(--dry-run，未写入)")
    sys.exit(0)

if dest.exists():
    shutil.rmtree(dest)
dest.mkdir(parents=True, exist_ok=True)

written = 0
for f, rel, domain in kept:
    text = f.read_text(encoding="utf-8")

    # 切 frontmatter：必须锚定文件**开头**的 --- 到紧随的 ---，
    # 不能用 find("\n---") —— 正文里常见水平分隔线，会切错
    # （实测 data-engineering/01-sql-templates.md 第 12 行就有一条 ---，
    #   把正文当成了 frontmatter，Astro 报 domain: Required）。
    m = re.match(r"^---\s*\n(.*?)\n---\s*(?:\n|$)", text, re.S)
    if m:
        raw_fm, body = m.group(1), text[m.end():]
    else:
        raw_fm, body = "", text

    # 解析成 dict 再重新序列化，避免手工拼字符串出错
    try:
        meta = yaml.safe_load(raw_fm) if raw_fm.strip() else {}
        if not isinstance(meta, dict):
            meta = {}
    except yaml.YAMLError:
        # 源 frontmatter 本身坏了 —— 保留原文，只补必需字段
        meta = {}

    meta["domain"] = domain
    if not meta.get("title"):
        hm = re.search(r"^#\s+(.+)$", body, re.M)
        meta["title"] = hm.group(1).strip() if hm else rel.stem

    # 日期字段 yaml 会解析成 date 对象，dump 时统一成 ISO 字符串
    for k in ("created", "updated"):
        v = meta.get(k)
        if hasattr(v, "isoformat"):
            meta[k] = v.isoformat()

    # tags 里可能有纯数字（"1688" 被 YAML 当成 int）→ schema 要求 string
    if isinstance(meta.get("tags"), list):
        meta["tags"] = [str(t) for t in meta["tags"]]
    if isinstance(meta.get("cards"), list):
        meta["cards"] = [str(c) for c in meta["cards"]]

    fm_text = yaml.safe_dump(meta, allow_unicode=True, sort_keys=False, default_flow_style=False)

    out = dest / domain / f.name
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(f"---\n{fm_text}---\n\n{body.lstrip()}", encoding="utf-8")
    written += 1

print(f"\n✅ 写入 {written} 篇 → {dest}")
print("   下一步：pnpm build")
PY