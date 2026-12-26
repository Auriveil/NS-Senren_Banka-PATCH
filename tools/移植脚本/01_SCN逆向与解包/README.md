# 01_SCN逆向与解包

XP3/Cx 解包、PSB→KS 反编译、脚本提取、KS/BS5 IR 与对齐、参考流程脚本。只含代码/文本，不含游戏素材。

## 路径占位符

- `<PROJECT_ROOT>`：工程根目录（放置 BS5 目录、KS dump、输出等）；
- `<WORK_ROOT>`：批量解包/转换工作根目录；
- `<INPUT_DIR>` / `<OUTPUT_DIR>`：输入包与输出目录。

`ks_ir.py` 默认读仓库 `work\ks\`（`--ks-dir` 可改）；`bs5_ir.py` 默认读仓库 `scripts\`（`--dir` 可改）；`align_ir.py` 全部参数显式传入。其余带固定路径常量的脚本先改占位符再运行。

## 脚本

| 文件 | 用途 | 用法 / 参数 | 依赖 | 可运行 | 限制 |
|---|---|---|---|---|---|
| `xp3list.py` | 列 XP3 条目（新旧索引、zlib/明文、UTF-16 名、名字表） | `py -3 xp3list.py <file.xp3> [--out <txt>] [--full]` | 标准库 | 直接 | 部分加密包只显示 hash |
| `xp3_extract.py` | 提取 XP3 单条目原始段并检测明文 | `py -3 xp3_extract.py <xp3> <target> <out>` | 标准库 | 直接 | 不做 Cx 解密 |
| `xp3_full_unpack.py` | 完整 XP3 解包（zlib+Cx）→明文 PSB | 编辑顶部 `<INPUT_DIR>`/`<OUTPUT_DIR>` 与目标列表 | 同目录 `senren_cx_decrypt.py`/`senren_scheme.txt` | 改路径后 | 模板 |
| `xp3_scan_scn.py` | 列 XP3 内 `.ks.scn`（可关键词过滤） | `py -3 xp3_scan_scn.py <xp3> [关键词...]` | 同目录 `xp3_extract.py` | 直接 | 只列名 |
| `senren_cx_decrypt.py` | Senren Cx 解密核心 | 模块 `decrypt_entry(hash, data)`；测试 `py -3 senren_cx_decrypt.py <file> [hex_hash]` | 标准库 + `senren_scheme.txt` | 直接/模块 | scheme 必须在同目录 |
| `senren_scheme.txt` | Cx 解密数据（ControlBlock 等） | 数据文件 | — | — | 勿改名/移走 |
| `steam_extract_entry.py` | 单条目完整提取（名字表+Cx+解压） | `py -3 steam_extract_entry.py <xp3> <target> <out>` | 同目录 `xp3_extract.py`、`senren_cx_decrypt.py` | 直接 | 目标名需名字表可解析 |
| `p30_adult_extract.py` | `adult.xp3` 全量/单条提取 | `py -3 p30_adult_extract.py <adult.xp3> [<测试条目名>]` | 同目录 `xp3list.py`、`senren_cx_decrypt.py` | 直接 | 输出目录固定为脚本上级相对路径；只对副本运行 |
| `psb_to_ks_standard.py` | PSB v3→KS 标准版 | `py -3 psb_to_ks_standard.py <input.scn> <output.ks>` | 标准库 | 直接 | 异常数组会报错退出；输出需按缺陷表校正 |
| `psb_to_ks_tolerant.py` | PSB v3→KS 宽容版（跳过异常元素并计数） | `py -3 psb_to_ks_tolerant.py <input.scn> <output.ks>` | 标准库 | 直接 | 支持 0x9FEB 变体数组；跳过项需核对 |
| `p40t_enhanced.py` | 头部变体/异常数组增强反编译：417 `oEntries`、521 charset count、203/210 高字节掩码、0x9FEB 宽容 | `py -3 p40t_enhanced.py <input.scn> <output.ks>` | 标准库 | 直接 | 标准/宽容失败时使用；记录跳过点 |
| `extract_bs5.py` | 列 `system.dat` 条目/导出单个 `.bs5` | `py -3 extract_bs5.py <system.dat>`；`py -3 extract_bs5.py <system.dat> <关键字> <out.bs5>` | 标准库 | 直接 | 关键字子串匹配，多个命中取第一个 |
| `ks_ir.py` | SCN-KS dump→`source-ir/1.0` | `py -3 ks_ir.py --book 001 --out work\ir\ir_ks_001.json [--ks-dir <目录>]` | 标准库 | 直接 | 默认 `work\ks\`；`data=` 快照跳过并计数 |
| `bs5_ir.py` | BS5→`source-ir/1.0` | `py -3 bs5_ir.py --book 001 --kind ported --out work\ir\ir_bs5_001.json [--dir <目录>]` | 标准库 | 直接 | 默认 `scripts\`；`--kind official/ported` 仅来源标签 |
| `align_ir.py` | KS/BS5（可选 official）两轨/三轨对齐 | `py -3 align_ir.py --book 001 --ported <ir_bs5> --scn <ir_ks> --out-dir work\align [--official <ir_official>]` | 标准库 | 直接 | 输出 TSV/JSON/summary；无 official 时别传 `--official` |
| `compare_scn_full_v3.py` | Steam vs Switch 指令层全量对比→CSV（参考） | 无 argparse；改 `SW_DIR`/`ST_DIR`/`OUT_CSV` | 标准库 | 改路径后 | 需要两套反编译产物 |
| `build_bs5_base_ir.py` | 参考流程：BS5 规范化/IR/行号映射/对齐 | `py -3 build_bs5_base_ir.py [--only 001,110]` | 标准库 + 外部模块 `bs5_ir/ks_ir/align_ir`（把 `CROSS` 指向本地目录） | 参考流程 | 需准备 `OFF_DIR`/`KS_DIR` 等目录；不直接改原 BS5 |
| `build_r18_rebuild.py` | 参考流程：KS 缺失段→重建稿+置信度/缺口 | `py -3 build_r18_rebuild.py [--only 110]` | 标准库 + `ks_ir`（把 `CROSS` 指向本地目录） | 参考流程 | 需前置对齐输出；重建稿非原稿 |
| `source_ir_schema_v1_2.json` | `source-ir/1.0` JSON Schema | 供 IR 校验/阅读 | 无 | — | 非可执行 |

## 典型命令

```powershell
# 1) 列条目 / 提取
py -3 xp3list.py ..\..\..\work\input\scn.xp3 --out ..\..\..\work\unpack\scn_list.txt
py -3 steam_extract_entry.py ..\..\..\work\input\scn.xp3 "<entry>.ks.scn" ..\..\..\work\unpack\001.ks.scn

# 2) 反编译：标准 → 宽容 → p40t
py -3 psb_to_ks_standard.py ..\..\..\patch_scn\001・アーサー王ver1.07.ks.scn ..\..\..\work\ks\001.ks
py -3 psb_to_ks_tolerant.py ..\..\..\patch_scn\110・芳乃－初体験ver1.01.ks.scn ..\..\..\work\ks\110.ks
py -3 p40t_enhanced.py ..\..\..\patch_scn\417レナ・エニシ.ks.scn ..\..\..\work\ks\417.ks
```

> 建议从仓库根目录运行（`py -3 tools\移植脚本\01_SCN逆向与解包\...`），避免相对路径层级出错。反编译产物只作旁证，缺陷与处置见 `docs\02`、`docs\05`。