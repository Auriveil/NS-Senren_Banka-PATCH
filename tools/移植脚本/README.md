# tools\移植脚本\

本目录是 SCN→KS→BS5 移植相关脚本（仅代码/文本，不含游戏素材）。完整索引与参数见 [`docs\08_移植脚本索引.md`](../../docs/08_移植脚本索引.md)。

## 目录

| 目录 | 内容 | 文件数 |
|---|---|---:|
| `01_SCN逆向与解包\` | XP3/Cx 解包、PSB→KS 反编译、KS/BS5 IR、对齐、参考流程 | 21 个内容文件 + `README.md` |
| `02_BS5检查与构建\` | BS5 静态/规则/编码检查、差异/时间线、补丁 `.dat` 构建 | 10 个脚本 + `README.md` |
| `03_素材与音频\` | Wida/图片/XP3、素材表、音频转换 GUI、依赖副本 | 10 个内容文件 + `README.md` |

## 路径与运行

- 脚本中 `<PROJECT_ROOT>`、`<WORK_ROOT>`、`<GAME_BASE_DIR>`、`<INPUT_DIR>`、`<OUTPUT_DIR>`、`<FFMPEG_EXE>`、`<PSBDECOMPILE_EXE>`、`<PYTHON_EXE>` 等是路径占位符，按本机目录替换。
- 新补的 `ks_ir.py`、`bs5_ir.py` 已默认使用仓库相对路径：`ks_ir.py` 读 `work\ks\`（`--ks-dir` 覆盖），`bs5_ir.py` 读 `scripts\`（`--dir` 覆盖）；`ks_timeline.py` 默认读 `work\ks\`（`--ks-dir` 覆盖）。
- 其余脚本若顶部有固定路径常量，先读代码再改占位符；没有 argparse 的模板脚本不能直接照抄命令运行。
- 建议统一从仓库根目录运行（`py -3 tools\移植脚本\...\script.py ...`），产物写到 `work\`（已在 `.gitignore` 忽略）。

## 常用组合

```powershell
# 001：反编译 → IR → 对齐 → 时间线
New-Item -ItemType Directory -Force work\ks,work\ir,work\align | Out-Null
py -3 tools\移植脚本\01_SCN逆向与解包\psb_to_ks_standard.py patch_scn\001・アーサー王ver1.07.ks.scn work\ks\001.ks
py -3 tools\移植脚本\01_SCN逆向与解包\ks_ir.py --book 001 --out work\ir\ir_ks_001.json
py -3 tools\移植脚本\01_SCN逆向与解包\bs5_ir.py --book 001 --kind ported --out work\ir\ir_bs5_001.json
py -3 tools\移植脚本\01_SCN逆向与解包\align_ir.py --book 001 --ported work\ir\ir_bs5_001.json --scn work\ir\ir_ks_001.json --out-dir work\align
py -3 tools\移植脚本\02_BS5检查与构建\ks_timeline.py 001 --from 0 --to 40
```

## 依赖

- 主流程：Python 3（标准库）。
- 素材/音频：`ffmpeg.exe`、FreeMote `PsbDecompile.exe`（可选）、`openpyxl`、`Pillow`（可选）、`tkinter`。
- DAT 解包/重打包 GUI 工具从 GitHub Releases 下载，使用见 [`docs\07_DAT解包工具说明书.md`](../../docs/07_DAT解包工具说明书.md)。
- 模板/参考脚本需要自备目录与数据：`cglist.csv`、EV 差分位置 JSON、KS dump、`work\input\` 原始包、完整 BS5 目录等。

## 许可

脚本按各自原许可/来源使用；仓库文档与自写脚本按根目录 `LICENSE`（MIT）；游戏剧本/流程/素材版权归原权利人，仅学习研究、不商用。见根目录 `NOTICE.md`。