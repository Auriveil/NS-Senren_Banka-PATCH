# 06｜SCN 逆向完善与 BS5 辅助修正计划

目标：把 SCN→KS 反编译与 BS5 校正做成可复现、可审计、可协作的流水线。任何人都可以按条目认领、提交 PR，并用仓库里的脚本复现结果。本文只写计划与验收标准，不记录完成度。

## 1. 总体目标

1. **SCN→KS 更可信**：能恢复/保留控制流、多声道、首句、异常头部与语言/ruby 结构，输出统一 IR 和异常表。
2. **BS5 修正更可审计**：两轨/三轨对齐、静态检查、素材/音频核对、候选修复全部保留行号与依据，人工确认后提交。
3. **可回归**：每个修复都有最小样例与期望输出；新发现进入缺陷清单或检查规则。

## 2. SCN 逆向完善计划

| 优先级 | 条目 | 输入 | 输出 | 验收标准 | 涉及脚本 |
|---|---|---|---|---|---|
| P0 | 控制流恢复：`select/if/jump/lwrk/gflg` | `.ks.scn` PSB 结构、`flowchart.dat`、BS5 明文 | 控制流映射表（label/条件/跳转/选项文本），缺失项列表 | 能还原/交叉确认的节点写入 IR `flow`；不能确认的明确列入 `missing_flow_ops`，不猜 | 反编译脚本、`ks_ir.py`、`align_ir.py` |
| P0 | 多声道 `voice1..7` 保留 | SCN 语音节点、BS5 多声道样本 | 每句 voice 通道列表；折叠检测报告 | 多声道不再折成 `voice0`；与 BS5 对比能标出丢失声道 | 反编译脚本、`ks_ir.py` |
| P0 | 标签首句修复 | 反编译 dump、BS5 对照 | 首句候选/缺口表（行号+文本+证据） | 候选不自动写入；BS5 有则回填；BS5 无则标 `LABEL_FIRST_TEXT_GAP_CANDIDATE` | 反编译脚本、`ks_ir.py` |
| P1 | `data=` 快照过滤与旁证提取 | KS dump | 过滤后 IR；快照旁证（`loopVoiceList` 等） | 指令流不可含 `data=`；旁证可单独查询 | `ks_ir.py` |
| P1 | 异常 PSB 头部/数组自适应 | `0x9FEB` 数组；203/210/417/521 等头部 | 反编译成功输出或明确失败报告 | 标准→tolerant→p40t 流程可复现；跳过元素/修复点写入日志 | `psb_to_ks_standard.py`、`psb_to_ks_tolerant.py`、`p40t_enhanced.py` |
| P1 | 文本/ruby/语言层规范化 | KS 文本、BS5 文本 | 规范化文本、ruby 片段、语言槽清单 | 比较前统一剥离/忽略规则；ruby 输出只作对照，不以 KS 作为成稿依据 | `ks_ir.py`、`bs5_ir.py`、`align_ir.py` |
| P2 | 回归样例与缺陷清单 | 上述最小样例 | `docs` 缺陷条目 + 测试命令 | 每个缺陷有症状、自查、期望输出；PR 可复现 | `docs\02`、`docs\05`、脚本 |
| P2 | 统一 IR 与异常表 | 全部来源 | `source-ir/1.0` JSON；异常/缺口汇总 | schema 校验通过；所有异常有 code/line/detail | `source_ir_schema_v1_2.json`、`ks_ir.py`、`bs5_ir.py` |

实施建议：

- 先固定 001 为最小回归样例（反编译→IR→对齐全链路），任何反编译改动先跑 001。
- 每个缺陷先写“最小复现”，再改脚本；修完把样本与期望写进 `docs\02` 的缺陷表。
- 控制流恢复优先从 PSB 结构读取真实节点；无法读取时只用 `flowchart.dat`/BS5 做交叉确认，仍无法确认就保留缺口。

## 3. BS5 辅助修正计划

| 优先级 | 条目 | 输入 | 输出 | 验收标准 | 涉及脚本 |
|---|---|---|---|---|---|
| P0 | 两轨/三轨 IR 对齐与差异报表 | `ir_bs5_*.json`、`ir_ks_*.json`（可选 `ir_official_*.json`） | `alignment.tsv/.json`、`summary.json` | 每个书号可生成；category/sim/voice_match/missing_flow_ops 可读 | `bs5_ir.py`、`ks_ir.py`、`align_ir.py` |
| P0 | 静态检查套件 | BS5 草稿 | 编码/四语槽/词表/if-endif/jump-label/归档/sprite/voice/覆盖率报告 | 检查只读不写；命中项可定位到行号；误报可解释 | `lint_bs5.py`、`check_encoding.py`、`check_handbook_rules.py`、`audit_handbook_full.py` |
| P1 | 半自动定位/候选修复 | 检查/对齐输出、BS5/KS 原文 | 候选列表（文件+行号+依据+置信度） | **只提示候选，不自动覆盖**；人工确认后提交 diff | 检查/对齐脚本 |
| P1 | 立绘/差分/素材核对 | BS5 端几何表、`_meta.txt`、`cglist.csv`、token 映射表 | 对照表/偏移检查报告 | 坐标/层数全部来自 BS5 端；change/erase/归档配对可检查 | `fix_ev_offsets.py`、`diff_inventory.py`、素材脚本 |
| P1 | 音频/语音核对 | `.sli`、KS `data=` 快照、`voice.dat`、ogg/opus | loop/fade/stop 对照报告；转码核验日志 | voice loop、loopse、se、streamse 分类正确；时长差 ≤0.05s | `switch_convert_gui.py`、`ks_timeline.py` |
| P1 | 分支/com 规则扫描 | BS5 脚本 | 规则命中清单（跳转缺冒号、com 清场、空槽 change、select 前清场等） | 规则可解释、只读、有正反例 | `check_handbook_rules.py` |
| P2 | 打包→实机回归→回写 | 审核后的 BS5、`patch5.dat` | 测试包、实机记录、回归清单 | 打包回读 0 失败；实机结果写回文档/Issue | DAT 工具、`build_patch5.py`、`_repack_dat.py` |

协作约定：

- 每个条目在 Issue/PR 中写清输入、命令、期望输出与验收结果。
- 新增经验优先落到：规则（`docs\04`/`docs\05`）→ 检查项（脚本）→ 回归样例；不能闭环的保留为计划项。
- 不提交自动覆盖的 BS5 改动；所有 BS5 修改须能回查书号+行号+依据+置信度。

## 4. 里程碑与交付物

1. **M1 最小链路**：001 反编译→IR→对齐→时间线一键可运行（命令与实测输出见 `docs\03`）。
2. **M2 检查闭环**：编码/规则/静态检查可在任意草稿目录运行；候选清单可人工审核。
3. **M3 反编译增强**：控制流、多声道、首句、异常头部达到“可复现 + 有缺口清单”。
4. **M4 打包实机闭环**：DAT 打包→实机测试→问题回写→回归清单。

每个里程碑的交付物：脚本/文档 PR + 实测命令输出 + 已知缺口列表（不写“全部完成”）。