#!/usr/bin/env bash
# publish-notes —— 一键盘点：Windows 侧写完笔记 → 提交 → 同步 Loom → 部署
#
# 设计取舍：
#   作者只在 Windows 侧写文档（D:\ZZZ\NOTES\study-vault），不碰 WSL、不碰 git。
#   这条链路把「提交 study-vault」「同步到 Loom」「构建部署」串成一步，
#   避免每次手工敲四五行还漏步骤（漏 push 就白改）。
#
# 用法：
#   publish-notes              # 全流程
#   publish-notes --dry-run    # 只看会发生什么
#
# 退出码：
#   0  成功（或没有变更）
#   1  某一步失败（会指出是哪一步）
set -uo pipefail

VAULT="$HOME/.openclaw/workspace/projects/study-vault"
LOOM="$HOME/.openclaw/workspace/projects/loom/site"

DRY=0
[[ "${1:-}" == "--dry-run" ]] && DRY=1

say() { printf '\n\033[1m▸ %s\033[0m\n' "$*"; }
ok()  { printf '  \033[32m✓\033[0m %s\n' "$*"; }
err() { printf '  \033[31m✗\033[0m %s\n' "$*" >&2; }

[ -d "$VAULT" ] || { err "找不到笔记库: $VAULT"; exit 1; }
[ -d "$LOOM" ]  || { err "找不到 Loom: $LOOM"; exit 1; }

# ── 第 1 步：笔记库提交 ──────────────────────────────────────
say "1/4 检查笔记库变更"
cd "$VAULT" || exit 1

CHANGES=$(git status --porcelain | wc -l | tr -d ' ')
if [ "$CHANGES" -eq 0 ]; then
	ok "没有新变更"
else
	ok "$CHANGES 个文件有变化"
	git status --short | sed 's/^/     /' | head -20
	if [ "$DRY" -eq 0 ]; then
		git add -A
		# 提交信息带上文件数，便于回溯
		git commit -q -m "docs: 更新笔记（$CHANGES 个文件）"
		ok "已提交"
	fi
fi

# ── 第 2 步：推送笔记库 ──────────────────────────────────────
say "2/4 推送笔记库到 GitHub"
if [ "$DRY" -eq 1 ]; then
	ok "（dry-run 跳过）"
else
	if git push -q 2>&1 | grep -qE 'error|fatal|rejected'; then
		err "推送失败，检查网络或远程状态"
		exit 1
	fi
	ok "已推送"
fi

# ── 第 3 步：同步到 Loom ─────────────────────────────────────
say "3/4 同步到 Loom"
cd "$LOOM" || exit 1
if [ "$DRY" -eq 1 ]; then
	./scripts/sync-library.sh --dry-run
else
	if ! ./scripts/sync-library.sh; then
		err "同步失败"
		exit 1
	fi
fi

# ── 第 4 步：构建 + 部署 ─────────────────────────────────────
say "4/4 构建并部署"
if [ "$DRY" -eq 1 ]; then
	ok "（dry-run 跳过构建）"
	echo
	echo "dry-run 完成，未做任何改动。"
	exit 0
fi

export PATH="$HOME/.nvm/versions/node/v24.16.0/bin:$PATH"
export COREPACK_ENABLE_DOWNLOAD_PROMPT=0

if ! corepack pnpm build > /tmp/publish-notes-build.log 2>&1; then
	err "构建失败，日志：/tmp/publish-notes-build.log"
	tail -20 /tmp/publish-notes-build.log >&2
	exit 1
fi
ok "构建通过"

# 只有知识库内容真的变了才提交 Loom
if git diff --quiet -- src/content/library; then
	ok "Loom 内容无变化，跳过部署"
	echo
	echo "完成。"
	exit 0
fi

git add -A
git commit -q -m "docs: 同步笔记库 $(date +%Y-%m-%d)"
ok "Loom 已提交"

if git push -q 2>&1 | grep -qE 'error|fatal|rejected'; then
	err "Loom 推送失败"
	exit 1
fi
ok "已推送，Cloudflare Pages 正在部署（约 1 分钟）"

echo
echo "──────────────────────────────────────────"
echo "完成。约 1 分钟后可访问："
echo "  https://zhangzhongze.pages.dev/library/"
echo "──────────────────────────────────────────"