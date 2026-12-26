# 03｜IR 转换与 BS5 移植教程

从 SCN 反编译出来的 KS dump 和 Switch 端 BS5 是两种完全不同的文本。直接肉眼 diff 会在 ruby、四语槽、快照、标签差异里迷路。本教程把它们先规范化成同一套 `source-ir/1.0` JSON，再对齐、定位差异、逐行写 BS5。

## 1. 为什么要 IR

IR 解决四件事：

1. **统一结构**：BS5 与 SCN-KS 都解析成 `labels / statements / texts / flow / assets / anomalies`，同一套字段比较。
2. **保留 1-based 行号**：每条 statement/text 都能回到原文件物理行号，便于人工复核和留痕。
3. **只做底稿与裁决材料**：IR 不替代原文，也不自动生成成品 BS5；它给出配对、相似度、语音是否匹配、流程缺口与异常列表。
4. **可追溯**：`sid/tid` 含来源、书号、行号，任何结论都能写清“依据 BS5 L___ 与 KS L___”。

Schema 文件：`tools\移植脚本\01_SCN逆向与解包\source_ir_schema_v1_2.json`（`$id = source-ir/1.0`）。

## 2. IR 结构

| 字段 | 内容 | 用法 |
|---|---|---|
| `schema_version` | 固定 `source-ir/1.0` | 校验版本 |
| `book` | 3 位/带字母书号，如 `001`、`508b` | 对齐索引 |
| `source` | `kind`（`official_bs5` / `ported_bs5` / `scn_ks`）、`path`、`sha256`、`line_count`、`encoding`、`notes` | 记录输入指纹与行数 |
| `labels` | 标签 `name / line / end_line / kind / statement_ids / raw` | 定位场景、分支入口、com |
| `statements` | 逐行规范语句：`sid / line / op / args / params / refs / branch / raw` | 看流程、命令、分支栈 |
| `texts` | 每条正文/台词：`tid / line / label / speaker / voice / voice_channel / lang / text / raw / ruby` | 文本对齐、语音匹配、四语检查 |
| `flow` | `selects / ifs / jumps / labels / missing_flow_ops` | 检查控制流是否完整 |
| `assets` | `scenes / bgs / sprites / bustshots / archives / cg_sflags / bgm / se / voices` | 粗略资产清单与差异线索 |
| `anomalies` | `line / code / detail / raw` | 反编译/解析异常（如 `NO_SELECT_OP`） |

行号与 ID：

- 所有 `line` 都是源文件 1-based 物理行号；`end_line` 可选。
- `sid` 形如 `来源:书号:行号`，如 `scn:001:18`、`ported:001:25`；`texts[].tid` 同源。
- KS 的 `runtime_snapshot_lines` 记录被跳过的 `data=` 快照数；`scnchart_events` 记录 `scnchart` 旁证。
- 解析器输出只读，不写回 `.ks`/`.bs5`。

## 3. 可运行的 001 全流程（已实测）

以下命令都在仓库根目录执行（Windows PowerShell，`py -3` 可用 Python 3；本文实测 Python 3.15.2）。先建工作目录：

```powershell
New-Item -ItemType Directory -Force work\ks,work\ir,work\align | Out-Null
```

### 3.1 反编译 001 SCN

```powershell
py -3 tools\移植脚本\01_SCN逆向与解包\psb_to_ks_standard.py patch_scn\001・アーサー王ver1.07.ks.scn work\ks\001.ks
```

实测输出：

```text
OK: patch_scn\001・アーサー王ver1.07.ks.scn → work\ks\001.ks（3095 行）
```

### 3.2 SCN-KS → IR

```powershell
py -3 tools\移植脚本\01_SCN逆向与解包\ks_ir.py --book 001 --out work\ir\ir_ks_001.json
```

默认读取 `work\ks\001*.ks`；若 dump 在别处加 `--ks-dir <目录>`。实测：

```text
001 ks lines=3095 labels=12 stmts=2555 texts=803 snapshots=540 anomalies=1 -> work\ir\ir_ks_001.json
```

### 3.3 BS5 → IR

```powershell
py -3 tools\移植脚本\01_SCN逆向与解包\bs5_ir.py --book 001 --kind ported --out work\ir\ir_bs5_001.json
```

默认读取仓库根 `scripts\001*.bs5`；要读别的目录加 `--dir <bs5目录>`。`--kind` 只是来源标签：本仓库脚本用 `ported`，如果你另有官方 BS5 目录可用 `official`（配合 `--dir`）。实测：

```text
001 ported lines=2406 labels=5 stmts=2406 texts=812 selects=1 unknown=0 -> work\ir\ir_bs5_001.json
```

### 3.4 对齐

```powershell
py -3 tools\移植脚本\01_SCN逆向与解包\align_ir.py --book 001 --ported work\ir\ir_bs5_001.json --scn work\ir\ir_ks_001.json --out-dir work\align
```

实测输出：

```text
001 rows=812 official->scn match=0 official_only=0 scn_only=0 ported->scn match=803 ported_only=9
```

`work\align\` 产物：

| 文件 | 内容 |
|---|---|
| `001_alignment.tsv` | 逐文本行对齐表（17 列，见 §4） |
| `001_alignment.json` | 同上，带完整行对象 |
| `001_summary.json` | 统计与缺口/风险清单 |

001 实测摘要：

- KS：3095 行、12 标签、2555 语句、803 文本、540 条 `data=` 快照、1 个异常（`NO_SELECT_OP`）。
- BS5：2406 行、5 标签、2406 语句、812 文本、1 个 select、0 个 unknown。
- 对齐：812 行；`ported+scn` 803；`ported_only` 9；`scn_only` 0；`ported_voice_mismatch` 0；`low_sim_ported` 2。
- `flow.scn_missing_flow_ops`（summary 内）列出：`select: labels exist but no select statement in SCN-KS dump`、`if/jump: branch labels exist but no if/jump statements in SCN-KS dump`。
- 9 条 `ported_only` 是 BS5 有而 KS 没有的文本（如开场附加文本/分支独有句），需人工判断来源，不要自动删。
- 2 条低相似度是 ruby 剥离造成的假阳性（如 `志し那な都つ荘` ↔ `しなつ荘`），不是错句。

### 3.5 时间线核对

```powershell
py -3 tools\移植脚本\02_BS5检查与构建\ks_timeline.py 001 --from 0 --to 12
```

默认读 `work\ks\`（可用 `--ks-dir` 覆盖）。实测输出从 `*com_part_1:2` 开始，含 `[T1] 【将臣】「………」`、`[T4] 【運転手】{uts001_001} ...`、`ENV stage stage imageFile=空_青空 ...` 等，便于人工读场景与语音。

## 4. 怎么读对齐表

`001_alignment.tsv` 列：`category, scn_line, scn_label, scn_voice, scn_text, official_line, official_label, official_voice, official_text, official_sim, official_voice_match, ported_line, ported_label, ported_voice, ported_text, ported_sim, ported_voice_match`。

`category` 取值：

| category | 含义 | 处置 |
|---|---|---|
| `official+ported+scn` | 三轨都匹配（传了 `--official` 才有） | 重点核对；通常可信度最高 |
| `ported+scn` | 提供的 BS5 与 SCN-KS 都有且匹配 | 以 BS5 为基底；KS 同位置作旁证 |
| `official_only` | 仅官方 BS5 有（三轨模式） | 查是否版本/段落差异，保留 BS5 |
| `ported_only` | 提供的 BS5 有、SCN-KS 无 | 人工判断：BS5 独有文本/分支/附加内容，不盲删 |
| `scn` | 仅 SCN-KS 有（无 BS5 对应） | 可能是 R18/after/KS 独有；按重建流程处理并标来源 |
| `scn_only`（summary） | 同 `scn` 统计别名 | 同上 |

关键列：

- `sim`：文本相似度（0–1）。<0.8 先查 ruby、假名化、省略号、掩码词；不是错句的唯一证据。
- `voice_match`：两侧语音 ID 是否匹配；`None` 表示该行至少一侧无语音。False 要人工核对声道/语音 ID。
- `missing_flow_ops`：SCN-KS 中确认丢失的控制流（如 `select`、`if/jump`）。它不是“原脚本没有分支”。
- `anomalies`：解析异常，例 `NO_SELECT_OP`（标签有 `*_sel` 但无 select 命令）。

如果传 `--official`（三轨模式）：

```powershell
py -3 tools\移植脚本\01_SCN逆向与解包\align_ir.py --book 001 --official work\ir\ir_official_001.json --ported work\ir\ir_bs5_001.json --scn work\ir\ir_ks_001.json --out-dir work\align
```

没有官方 BS5 时只用 `--ported` 两轨即可；不要为了凑三轨伪造 `official` IR。

## 5. 单本移植工序

| 步骤 | 输入 | 动作 | 输出/判定 |
|---|---|---|---|
| 1 选本 | 书号 | 确认 `patch_scn\<书号>*.ks.scn` 与 `scripts\<书号>*.bs5` 是否存在 | 缺 BS5 则先从 R18 v1.5 补丁获取 |
| 2 反编译 | `.ks.scn` | standard → tolerant → p40t 依次尝试 | `work\ks\<书号>.ks`；记录行数/跳过数 |
| 3 双轨 IR | KS + BS5 | `ks_ir.py`、`bs5_ir.py` | `work\ir\ir_ks_*.json`、`ir_bs5_*.json` |
| 4 对齐读差异 | 两个 IR | `align_ir.py`；看 summary 与 tsv | 列出 `scn_only`/`ported_only`/低 sim/语音异常/缺控制流 |
| 5 拆场与锚点 | 对齐表 + 原文件 | 按标签拆段；标出每段文本锚、语音、演出帧、分支入口 | 工作笔记（书号+行号对照） |
| 6 手写 BS5 | BS5 明文 + KS 旁证 | 逐段逐行写；只补 BS5 没有的 R18/after 或修确认缺陷 | `work\bs5_work\<书号>.bs5`（UTF-8 BOM + CRLF） |
| 7 素材/偏移 | 素材 token、差分记录 | 过 `imageevalmap→imagediffmap→归档/层/坐标`；立绘全量对照 BS5 端 | 素材/偏移确认表；未确认标 GAP |
| 8 静态检查 | 草稿 BS5 | `check_encoding`、规则扫描、lint（按需） | 编码/规则问题清单；逐条处理 |
| 9 打包实机 | 通过检查的 BS5 | 按 `docs\07` 替换进 `patch5.dat` 打包上机 | 实机现象；回归记录写回经验/Issue |

## 6. 指令映射与重建原则

| 源语义 | BS5 写法 | 要点 |
|---|---|---|
| 台词四语 | `␂EN␂日本語␂简中␂繁中` | 四槽必须齐全；`\n` 与 `<style="rtN">` 保留；说话人前加 `【名】：` 或英文 `【Name】：` |
| 选择肢 | `␅select 0:"EN" 1:"EN"␅select 0:"JP" 1:"JP"␅select 0:"简" 1:"简"␅select 0:"繁" 1:"繁"` | 四槽同选项数；选项文本按 BS5 明文/证据，不猜 |
| 选择分支 | `if lwrk[0] == 0` → `lwrk[...] = ...` → `jump :标签` → `endif`；分支标签块 → `jump :com` | 标签跳转必须带冒号 `:label`；com 默认继承选后状态 |
| 条件/跳转 | `if <cond>` / `else` / `endif`；`jump :label` | 只写有证据的条件与目标；KS 缺控制流时查 BS5/flowchart/上游证据 |
| 语音 | `voice0 <folder>/<id>`、`voice1 ...` 等 | 多声道按 BS5 保留；同句多个 voice 连续排在文本前 |
| CG/差分 | `@OpenArchive` → `sprite0 <archive>/<layer>@x,y` → `change` → `sprite0 erase` → `@CloseArchive` | 偏移取 `_meta.txt`/内联坐标；token 必须过映射链 |
| 立绘 | `bustshot0 <素材>@x,y+... Z:.. Y:.. X:.. TIME:..`；`bustshotN change ...`；`bustshotN erase` | 槽号独立；所有几何/裁切/层数按 BS5 端；首次全量、换装/换人全量 |
| BGM/SE | `bgm ...`、`se ...`、`streamse0 ...`、`@SetBackgroundMoan`/`@StopBackgroundMoan` | 循环/fade 以配套记录为准；不把 `loopse`/`streamse` 当 voice loop |
| 系统宏 | `@...` | 逗号分字段，按源码/明文参数写；不自行发明宏 |

重建原则：

1. **BS5 明文为主基底**：同书号有 BS5 的段落，保持原命令、四语文本、多声道与标签结构，不用 KS 改写。
2. **KS 只作旁证/补写来源**：BS5 缺失的 R18/after 段，按 KS 的文本、语音、演出快照 + 映射表 + 原始包记录重建。
3. **控制流必须交叉确认**：KS 不提供 `select/if/jump` 时，查 BS5 同段、`flowchart.dat`、分支标签上下文、上游 flag 置位；仍无证据就标 `BRANCH_CONTROL_FLOW_GAP`。
4. **重建稿显式标注**：无 BS5 明文的段落必须标 `RECONSTRUCTED DRAFT FROM SCN-KS — NOT ORIGINAL SOURCE / NOT EXECUTABLE`，不与 BS5 基底混在一起，不冒充原稿。
5. **禁止批量直转**：IR/对齐/检查只给底稿和候选，最终 BS5 必须逐行审校，并记录“书号 + 行号 + 依据 + 置信度 + diff”。

## 7. 常见问题

- **BS5 IR 解析出来 0 个文本？** 检查 `--dir` 是否指到 `scripts\`，文件名是否以书号开头，文件是否为 UTF-8 BOM。
- **KS IR 找不到文件？** `ks_ir.py` 默认读 `work\ks\`；先跑反编译，或用 `--ks-dir` 指向实际 dump 目录。
- **对齐只有 `ported_only`/`scn`，没有 `ported+scn`？** 检查 `--book` 是否一致、KS 是否反编译到了同书号、BS5 是否对应版本。
- **`official` 没数据？** 本仓库不带官方 BS5 三轨源；`--official` 需要你另外准备官方 BS5 IR。没有就只用 `--ported`。
- **TSV 里 `voice_match=False` 很多？** 先确认 KS 的 `voice0` 是否只保留 basename、BS5 是否是组合语音；按 `docs\05` 的语音规则核对，不要直接改成一致。
- **能直接拿 IR 生成 BS5 吗？** 不能。IR 是对齐与留痕工具；BS5 需要按 `docs\04` 逐行书写。