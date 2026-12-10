# 工具卡片注册脚本

从 GitHub Release 自动生成工具卡片，写进 `site/src/data/tools.ts`。

## 为什么用它

手写卡片要查三样东西，容易错：

- release 的 tag（`v0.3.0` 还是 `0.3.0`）
- 产物文件名（版本号可能和 tag 不一致）
- 文件大小（要手算 KB/MB）

脚本直接问 GitHub API，不会写错。

## 基本用法

```bash
cd ~/.openclaw/workspace/projects/loom

# 最简：所有产物都收录
./scripts/add-tool.py w0odst0ck/x-media-grab \
    --name "X Media Grab" \
    --desc "把 X.com 帖子里你喜欢的图片存下来"

# 先看会生成什么，不写文件
./scripts/add-tool.py w0odst0ck/x-media-grab \
    --name "X" --desc "Y" --dry-run
```

## 多产物：`--asset`

```bash
./scripts/add-tool.py w0odst0ck/PageHarvest \
    --name "选品工具 · PageHarvest" \
    --desc "把商品页变成 Excel" \
    --tag "1688 · 京东 · 震坤行" \
    --asset "*.zip:扩展 v{ver}" \
    --asset "*.exe:Windows 版"
```

- 格式：`<文件名通配>:<标签>`
- `{ver}` 会替换成 tag 去掉前导 v 的版本号（`v2.1` → `2.1`）
- 不传 `--asset` 则全部收录，标签统一为「下载 v版本」

## 全部参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `repo` | 必填 | `owner/repo` |
| `--name` | 必填 | 卡片标题 |
| `--desc` | 必填 | 一句话说明 |
| `--tag` | `Chrome` | 右下角标签 |
| `--kind` | `extension` | `extension` / `web` / `local` |
| `--asset` | 全部 | 产物筛选，可多次 |
| `--install` | 三步扩展流程 | 安装步骤，可多次 |
| `--status` | `可用` | `可用` / `开发中` / `本机` |
| `--dry-run` | 关 | 只打印不写入 |

## 去重

同一个 repo + 同一个 tag 已存在时会跳过，重复跑不会堆重复条目。
**升级到新版本时要手动改旧条目的 version**（脚本不自动替换旧版本）。

## 加完之后

```bash
cd site
pnpm lint:css && pnpm build
git add -A && git commit -m "feat(tools): 注册 <工具名>" && git push
```

## 默认安装步骤

`--kind extension` 且没传 `--install` 时，自动生成 Chrome 扩展三步：

1. 下载 zip，解压到长期保留的文件夹
2. `chrome://extensions` 开开发者模式
3. 加载已解压的扩展程序
