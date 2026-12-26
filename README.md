# 千恋＊万花 SCN→KS→BS5 移植资料包

本仓库提供 Steam 本体/补丁 `.ks.scn`、Switch 端 R18 v1.5 BS5 剧本、SCN→KS 逆向与 IR 转换教程、BS5 书写指导、避坑经验、移植脚本，以及从 GitHub Releases 获取的 DAT 解包/重打包工具。目标是把“从 SCN 得到可运行 BS5”的整套方法、工具与证据链放在仓库里，任何人拿到仓库即可自行开展工作。

## 目录

```text
.
├── README.md / LICENSE / NOTICE.md / CONTRIBUTING.md / AGENTS.md
├── base_scn\           Steam 本体 25 个 .ks.scn（PSB v3 二进制）
├── patch_scn\          Steam 补丁 92 个 .ks.scn（含 R18/after 脚本）
├── scripts\            Switch 端 R18 v1.5 的 46 个 .bs5 + flowchart.dat
├── docs\               文件说明、逆向、IR 移植、BS5 书写、避坑、计划、工具说明、脚本索引
└── tools\移植脚本\
    ├── 01_SCN逆向与解包\    XP3/Cx、PSB→KS、KS/BS5 IR、对齐与参考流程脚本
    ├── 02_BS5检查与构建\    静态检查、规则扫描、差异/时间线、打包脚本
    └── 03_素材与音频\       Wida/图片/XP3 解包、素材表、ogg→opus 转换工具
```

`tools\DAT解打包\DAT解包.exe` 不放入仓库，从 GitHub Releases 下载；使用说明见 [`docs\07_DAT解包工具说明书.md`](docs/07_DAT解包工具说明书.md)。

## 现状

当前 R18 v1.0 与 R18 v1.5 剧本一致，剧情表现相同，以便之前游玩中的 bug 可以快速确定以及修复。不过本项目基于 R18 v1.5 开展。R18 v1.5 已移植完全部素材，包含 after 的页面 UI 素材和配套 afterstory.csv，不过当前只能实现 after 按键的显现与其他按键参与重排，其功能暂未实现。

## 快速开始

1. 读 [`docs\01_文件与版本说明.md`](docs/01_文件与版本说明.md) 与 [`docs\02_SCN到KS逆向指南.md`](docs/02_SCN到KS逆向指南.md)，确认目录、格式与版本口径。
2. 反编译 SCN：在仓库根目录运行 `py -3 tools\移植脚本\01_SCN逆向与解包\psb_to_ks_standard.py <scn> work\ks\<书号>.ks`（异常时换 tolerant / p40t_enhanced）。
3. 生成并对齐 IR：按 [`docs\03_IR转换与BS5移植教程.md`](docs/03_IR转换与BS5移植教程.md) 的 001 示例跑 `ks_ir.py`、`bs5_ir.py`、`align_ir.py`，读 `work\align\<书号>_alignment.tsv`。
4. 逐行写 BS5：以 [`docs\04_BS5书写指导.md`](docs/04_BS5书写指导.md) 为规则、[`docs\05_经验与避坑清单.md`](docs/05_经验与避坑清单.md) 为排错手册；写完全部用 `02_BS5检查与构建` 的静态检查与规则扫描核对。
5. 打包上机：用 Releases 的 DAT 工具按 [`docs\07_DAT解包工具说明书.md`](docs/07_DAT解包工具说明书.md) 解包 `patch5.dat`、替换改好的 `.bs5`、重打包并放到 Switch 大气层目录测试。

## 文档索引

| 文档 | 解决什么问题 |
|---|---|
| [`docs\01_文件与版本说明.md`](docs/01_文件与版本说明.md) | 各目录是什么、版本关系、文件格式、只读核查命令 |
| [`docs\02_SCN到KS逆向指南.md`](docs/02_SCN到KS逆向指南.md) | XP3/Cx 解包、SCN 反编译三选一、KS dump 结构与反编译缺陷 |
| [`docs\03_IR转换与BS5移植教程.md`](docs/03_IR转换与BS5移植教程.md) | `source-ir/1.0` 结构、可运行的 001 全流程、单本移植工序与指令映射 |
| [`docs\04_BS5书写指导.md`](docs/04_BS5书写指导.md) | BS5 物理格式、命令语法、执行模型、分支/com、CG/差分、立绘、音频、本尾与自查 |
| [`docs\05_经验与避坑清单.md`](docs/05_经验与避坑清单.md) | 反编译/文本/立绘/差分/音频/CG token/分支标志的高频坑与处置 |
| [`docs\06_SCN逆向完善与BS5辅助修正计划.md`](docs/06_SCN逆向完善与BS5辅助修正计划.md) | 可认领的改进阶段、输入输出、验收标准与配套脚本 |
| [`docs\07_DAT解包工具说明书.md`](docs/07_DAT解包工具说明书.md) | Releases 的 DAT 工具如何解包、替换 BS5、重打包、上机与恢复 |
| [`docs\08_移植脚本索引.md`](docs/08_移植脚本索引.md) | 三组脚本的用途、参数、依赖与可运行性；常用组合与缺失依赖 |

## 工具与脚本

- **DAT 解包/重打包工具**：GitHub Releases 下载 `DAT解包.exe`（及随附配置，如有）；操作见 `docs\07`。
- **移植脚本**：全部在 `tools\移植脚本\`，索引见 [`docs\08_移植脚本索引.md`](docs/08_移植脚本索引.md)。脚本内 `<PROJECT_ROOT>`、`<WORK_ROOT>`、`<GAME_BASE_DIR>` 等为本地路径占位符，按需替换。
- **依赖**：主流程只需 Python 3；素材/音频脚本另需 `ffmpeg.exe`、FreeMote `PsbDecompile.exe`、`openpyxl`/`Pillow`（按脚本需要），详见 `docs\08`。
- 临时产物统一放 `work\`（已在 `.gitignore` 忽略）。

## 协作与许可

欢迎直接 Fork、提交 PR 或 Issue，无需事前申请或等待批准。提交时写清改了哪本书/哪一行、依据（SCN/KS 行号、实机或日志）与验证结果；不要提交游戏本体、素材或大二进制。详见 [`CONTRIBUTING.md`](CONTRIBUTING.md) 与 [`AGENTS.md`](AGENTS.md)。

游戏剧本、流程图与素材版权归原权利人，仅学习研究、不商用；文档与自写脚本采用 MIT；工具按各原许可/Release 说明使用；R18 内容仅限成年人并遵守当地法规。见 [`LICENSE`](LICENSE)、[`NOTICE.md`](NOTICE.md)。