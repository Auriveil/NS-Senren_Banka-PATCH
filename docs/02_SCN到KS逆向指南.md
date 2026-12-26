# 02｜SCN 到 KS 逆向指南

SCN（`.ks.scn`）是 PSB v3 二进制字节码，不是可读文本。KS dump 是对其中消息、快照、标签的有损展开，适合做文本/语音/演出旁证，不能当控制流权威。本文讲清：如何从 XP3 解出 SCN、如何把 SCN 反编译成 KS dump、产物长什么样、哪些地方不能信。

## 1. 先确认你的输入

仓库已经提供明文 `.ks.scn`：

- `base_scn\`：25 个 Steam 本体 `.ks.scn`；
- `patch_scn\`：92 个 Steam 补丁 `.ks.scn`（R18/after 相关看这里）。

如果只需要反编译仓库里的这两组文件，可跳过第 2 节的 XP3/Cx 解包，直接从第 3 节开始。只有需要从自己的 `scn.xp3`、`adult.xp3` 或其他包补充文件时，才需要解包。

## 2. XP3/Cx 解包与解密

工具都在 `tools\移植脚本\01_SCN逆向与解包\`，只依赖 Python 3 标准库（除特别说明外）：

| 脚本 | 用途 | 用法 |
|---|---|---|
| `xp3list.py` | 列 XP3 条目（新旧索引、zlib/明文、UTF-16 名、sen/yuz/dls 名字表） | `py -3 xp3list.py <file.xp3> [--out <txt>] [--full]` |
| `xp3_extract.py` | 提取指定条目原始段并检测明文 | `py -3 xp3_extract.py <xp3> <target> <out>` |
| `xp3_scan_scn.py` | 列出 XP3 内的 `.ks.scn`，可按关键词过滤 | `py -3 xp3_scan_scn.py <xp3> [关键词...]` |
| `xp3_full_unpack.py` | 完整 XP3 解包（zlib + Cx）→明文 PSB；固定路径模板 | 编辑脚本顶部 `<INPUT_DIR>` / `<OUTPUT_DIR>` 后运行 |
| `senren_cx_decrypt.py` | Cx 解密核心模块 / 自测 | 模块 `decrypt_entry(hash, data)`；或 `py -3 senren_cx_decrypt.py <file> [hex_hash]` |
| `senren_scheme.txt` | Cx 解密数据（ControlBlock 等） | 与 `senren_cx_decrypt.py` 同目录，勿改名 |
| `steam_extract_entry.py` | 单条目完整提取（名字表 + Cx + 解压） | `py -3 steam_extract_entry.py <xp3> <target> <out>` |
| `p30_adult_extract.py` | 批量/单条目提取 `adult.xp3` | `py -3 p30_adult_extract.py <adult.xp3> [<测试条目名>]` |

示例：

```powershell
py -3 tools\移植脚本\01_SCN逆向与解包\xp3list.py work\input\scn.xp3 --out work\unpack\scn_list.txt
py -3 tools\移植脚本\01_SCN逆向与解包\xp3_scan_scn.py work\input\scn.xp3 001
py -3 tools\移植脚本\01_SCN逆向与解包\steam_extract_entry.py work\input\scn.xp3 "<条目名>.ks.scn" work\unpack\001.ks.scn
```

要点：

- 先 `xp3list.py` 确认条目名；显示为 hash/乱码通常是缺名字表，用 `steam_extract_entry.py` 或完整解包器。
- Cx 条目必须带同目录 `senren_scheme.txt`；解密后再看输出是否以 `PSB\x00\x03` 开头。
- 所有解包、解密都写到自己 `work\` 下的副本，不动原始包。

## 3. SCN → KS 反编译：三选一

三者都需要 Python 3，输出都是 UTF-8 文本 `.ks`。先试标准版；失败或怀疑变体再换。

| 脚本 | 适用场景 | 命令（在仓库根目录） |
|---|---|---|
| `psb_to_ks_standard.py` | 常规 PSB v3；遇到不支持的元素会报错退出 | `py -3 tools\移植脚本\01_SCN逆向与解包\psb_to_ks_standard.py patch_scn\001・アーサー王ver1.07.ks.scn work\ks\001.ks` |
| `psb_to_ks_tolerant.py` | 跳过异常数组元素并记录；用于 `0x9FEB` 异常数组（如 110/426/511 一类） | `py -3 tools\移植脚本\01_SCN逆向与解包\psb_to_ks_tolerant.py patch_scn\110・芳乃－初体験ver1.01.ks.scn work\ks\110.ks` |
| `p40t_enhanced.py` | 头部字段污染的 PSB 自适应：417 型 `oEntries` 污染、521 型 charset count 污染；并掩掉 203/210 的 `oNames/oEnc` 高字节标志；同样支持 0x9FEB 宽容 | `py -3 tools\移植脚本\01_SCN逆向与解包\p40t_enhanced.py patch_scn\417レナ・エニシ.ks.scn work\ks\417.ks` |

先建目录：

```powershell
New-Item -ItemType Directory -Force work\ks,work\ir,work\align | Out-Null
```

选择顺序：

1. 先跑 `psb_to_ks_standard.py`。成功则记录行数与 SHA256。
2. 标准版报异常结构/数组错误：用 `psb_to_ks_tolerant.py`；命令会输出跳过异常元素的数量，>0 时记下位置并在后续核对。
3. 标准/宽容版出现头部字段错位或标签/文本整体异常，且书号属于 203/210/417/521 一类头部变体：用 `p40t_enhanced.py`。
4. 批量流程可参考 `unpack_all_decompile.py`、`r18_all_decompile.py`（`p40t_enhanced.py` 已在本目录，但脚本仍假定 `work/switch` 等目录布局；先读源码改路径再跑）。

## 4. KS dump 长什么样

反编译产物不是原始脚本，通常包含：

- 标签行：`*com_part_1`、`*001_01A`、`*001_01com`、`*dummy1`、`*name:2` 等；
- 文本行：`【说话人】：[[...]]`，数组里可能同时有日/英/简/繁/韩等语言；旁白说话人常是 `null`；
- 语音：`voice0 <path>`、`playvoice loop ...`、`stopvoice ...`、`sysvoice eyecatch ...`；
- 演出：`envupdate ... imageFile=file=...`、`delayrun ...`、`scnchart enter ...`；
- 快照：`data=...`（运行时状态转储，不是源命令）；
- 图鉴/已读标志：`cg_<token>`；
- 其他：`wait ...`、`select` 占位标签、`_A/_B/_com` 分支标签等。

可读化查看：

```powershell
# ks_timeline.py 默认读取 work\ks\，可用 --ks-dir 指定其他目录
py -3 tools\移植脚本\02_BS5检查与构建\ks_timeline.py 001
py -3 tools\移植脚本\02_BS5检查与构建\ks_timeline.py 001 --from 0 --to 40
py -3 tools\移植脚本\02_BS5检查与构建\ks_timeline.py 001 --scene 001_01A
py -3 tools\移植脚本\02_BS5检查与构建\ks_timeline.py 001 --grep お客さん
```

输出包括 `[Tn] 【说话人】{voice} 文本`、`ENV ...`、`BGM/SE`、`CHAPTER`、`WAIT` 等信息；`data=` 行默认跳过。想看原始行号请直接打开 `work\ks\001.ks`。

## 5. 已知缺陷与识别方法

| 缺陷 | 症状 | 自查 | 正确依据 / 处置 |
|---|---|---|---|
| `select/if/jump` 控制流丢失 | 全本搜不到 `select`、语句级 `if`、`jump`、`lwrk/gflg`，只剩 `*_sel`、`*_A/_B/_com` 标签 | 搜索 `select`、`if `、`jump`、`lwrk[`、`gflg[`；若标签存在但语句为空，看 IR `flow.missing_flow_ops` / `anomalies` | 有 BS5 明文按明文补回；没有就标 `BRANCH_CONTROL_FLOW_GAP`，不要猜选项/条件/跳转 |
| 多声道折叠为 `voice0` | 所有语音都写成 `voice0`；KS 只留一条 basename，folder 前缀丢失 | 与 BS5 同句对照：BS5 可能有 `voice1..7` 或组合说话人 | 声道号与数量只信 BS5；KS 的 basename 可作语音 ID 旁证 |
| 标签后首句被吞 | `*<label>` 后第一条消息缺失，第二条起正常 | 对齐时首句总错位；自动候选常混入 ruby/省略号假阳性 | 逐句对照 BS5；BS5 也缺则标 `LABEL_FIRST_TEXT_GAP_CANDIDATE`，候选不直接补 |
| `data=` 是运行时快照 | 行内出现 `imageFile=... showmode=...`、坐标、`loopVoiceList` 等组合状态 | 以 `数字 data=` 开头，不是正常指令 | 不写入 BS5、不回填显示命令；可提取 `loopVoiceList` 作为音频 fade 旁证 |
| `cg_*` 只设图鉴/已读 sflag | 大量 `cg_xxx` 行，同行没有显示参数 | 与 BS5 对照，BS5 通常无对应 `cg_*` 指令 | 不进显示指令流；显示看 `envupdate`/`scene`/`sprite`/`bustshot`；token 需过 `imageevalmap→imagediffmap` |
| ruby 表示差异 | KS 是 `[假名]汉字` 或假名化文本，BS5 是 `<style="rtN">` | 低相似度段落先剥离 ruby 再比 | 终端 ruby 按 BS5 明文重写；不要从 KS 反推 `rtN` |
| 韩语层/多语差异 | KS 数组多一列韩文，BS5 只有英/日/简繁四语 | 比较时忽略韩语层 | 韩语只作残留，不作剧情/台词裁决 |
| 异常 PSB 头部/数组 | 标准版报 `bad array` 或字段错位；417/521 头部污染；203/210 项表高字节标志 | 查看报错行、书号；试 tolerant / p40t_enhanced | tolerant 跳过异常元素并计数；p40t 修复头部/掩码；跳过项在后续标缺口 |

补充：

- `if 1` 可能是反编译中的 else 回退臂，不一定是恒真条件；不要据此判断逻辑。
- `dummy1..5`、`*name:2` 等拆分标签只作对齐定位，不当正式跳转目标。
- `scnchart` 只作场景归属旁证；分支权重与拓扑以 `flowchart.dat`、BS5 控制流或 `scnchartdata.tjs` 为准。
- `%138;` 出现在 KS 文本里通常是反编译噪声，不要写进 BS5；BS5 原本保留的 `●` 掩码词保持原样。
- 未识别 token 记为 `unknown_op`，补规则后再归类，不猜类型。

## 6. 反编译后立即做三件事

1. 保存只读副本：`work\ks\<书号>.ks` 不再修改，后续写新文件。
2. 生成 IR 并对齐：进入 `docs\03` 的 `ks_ir.py` / `bs5_ir.py` / `align_ir.py` 流程。
3. 记录产物信息：书号、源文件、行数、SHA256、所用反编译器、跳过元素/异常数。后续所有差异都能回溯到这一步。