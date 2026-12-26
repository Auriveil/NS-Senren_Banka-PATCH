# 02_BS5检查与构建

BS5 静态检查、规则/编码审计、差异与时间线、补丁 `.dat` 构建脚本。写操作（`build_patch5.py`、`fix_ev_offsets.py fix`）只对副本执行并先备份。

## 路径占位符

- `<PROJECT_ROOT>`：工程根目录（BS5 目录、KS dump、`cglist.csv` 等）；
- `<GAME_BASE_DIR>`：基底素材目录（含待合并基底 `.dat`、EV JSON 等）。

`ks_timeline.py` 已默认读仓库 `work\ks\`，可用 `--ks-dir` 覆盖；`check_handbook_rules.py --dir scripts` 可直接扫仓库脚本。

## 脚本

| 文件 | 用途 | 用法 / 参数 | 依赖 | 可运行 | 限制 |
|---|---|---|---|---|---|
| `lint_bs5.py` | 只读静态检查 BS5：四语槽、词表、if/endif、标签/jump、OpenArchive、ev 层、voice、正文覆盖率、风险点 | `py -3 lint_bs5.py <bs5> [--key 110] [--max 40]` | 标准库 + 外部 `OFFICIAL`/`REF`/`KS_DIR`/`EVJSON` | 改顶部常量后 | 需要语料/EV JSON；报告为候选非自动结论 |
| `check_encoding.py` | 检查目录 `.bs5` BOM/换行/UTF-8 | 无 argparse；改顶部 `BASE` | 标准库 | 改路径后 | 默认目录为占位符 |
| `check_handbook_rules.py` | 手册规则 HR01–HR07 + `WAIT:False` 统计（只读） | `py -3 check_handbook_rules.py [书号前缀] [--dir <目录>] [--json <out>]` | 标准库 | 直接（加 `--dir scripts`） | 命中项需人工核对/返修；不自动改文件 |
| `audit_handbook_full.py` | 机械规则全量审计（G1–G7/R 候选） | `py -3 audit_handbook_full.py [--json <out>]` | 标准库 + `BASE`/`OFFICIAL` | 改顶部常量后 | 只读；候选需人工复核 |
| `build_patch5.py` | 把 BS5 目录合并进基底 `.dat`（同名替换+追加），输出新 `.dat`、回读验证与报告 | `py -3 build_patch5.py [--dry]` | 标准库 | 改占位符后 | 只对 R18 v1.5 基底副本运行；先 `--dry` |
| `patch5_entries.py` | 列出 Wida `.dat` 条目名 | `py -3 patch5_entries.py <dat>` | 标准库 | 直接 | 只列名 |
| `diff_inventory.py` | 盘点 KS 与 BS5 正文差异，输出 TSV | 无 argparse；改 `STEAM`/`SWITCH`/`OUT` | 标准库 | 改路径后 | 需要两套目录 |
| `ks_timeline.py` | 把 KS dump 渲染成可读时间线 | `py -3 ks_timeline.py <key> [--from N] [--to N] [--scene <子串>] [--grep <文字>] [--ks-dir <目录>]` | 标准库 | 直接 | 默认 `work\ks\`；`data=` 快照默认跳过 |
| `show_diff.py` | 显示某书 KS 与 BS5 的正文对齐差异段 | `py -3 show_diff.py <key> [--full]` | 标准库 | 改路径后 | 需要 KS dump 与 BS5 目录 |
| `fix_ev_offsets.py` | 按 `cglist.csv` 核对/修复 sprite 差分偏移 | `py -3 fix_ev_offsets.py [check|fix|official] [书号前缀]` | 标准库 + `cglist.csv` | 改路径后 | 默认 `check` 只读；`fix` 原地写回需备份；`official` 查另一目录 |

## 典型命令

```powershell
# 规则检查（直接扫仓库 scripts 或指定草稿目录）
py -3 tools\移植脚本\02_BS5检查与构建\check_handbook_rules.py --dir scripts
py -3 tools\移植脚本\02_BS5检查与构建\check_handbook_rules.py --dir work\bs5_work 110

# 时间线（默认 work\ks\）
py -3 tools\移植脚本\02_BS5检查与构建\ks_timeline.py 001 --from 0 --to 40
py -3 tools\移植脚本\02_BS5检查与构建\ks_timeline.py 001 --scene 001_01A

# 打包：先 dry-run，再正式（BASE_DAT 指向 R18 v1.5 基底副本）
py -3 tools\移植脚本\02_BS5检查与构建\build_patch5.py --dry
py -3 tools\移植脚本\02_BS5检查与构建\build_patch5.py
```

`lint_bs5.py`、`audit_handbook_full.py`、`check_encoding.py`、`build_patch5.py`、`show_diff.py`、`diff_inventory.py`、`fix_ev_offsets.py` 使用前需先读顶部常量并替换 `<...>` 占位符；所需 `scripts`、`work\ks`、EV 差分 JSON、`cglist.csv`、基底 `.dat` 由使用者准备。