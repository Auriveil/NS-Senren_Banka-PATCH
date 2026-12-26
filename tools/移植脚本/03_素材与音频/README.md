# 03_素材与音频

Wida/DAT、图片/PSB、XP3 解包、素材对照表与 ogg→opus 音频转换脚本。只含代码/文本，不含游戏素材。

## 路径占位符

- `<WORK_ROOT>`：原 Steam/Switch 工作目录（如 `archive\`、`work\switch\`、`input\` 的上级）；
- `<FFMPEG_EXE>`：`ffmpeg.exe` 路径；`<PSBDECOMPILE_EXE>`：FreeMote `PsbDecompile.exe` 路径；`<PYTHON_EXE>`：Python 解释器路径。

模板脚本中的具体目录/样例条目需按你的素材替换；所有写操作只对副本执行。

## 脚本

| 文件 | 用途 | 用法 / 参数 | 依赖 | 可运行 | 限制 |
|---|---|---|---|---|---|
| `switch_convert_gui.py` | GUI 转换工具：pimg/PSB→wida、PNG/JPG→WebP、XP3/目录 ogg→opus（libopus 48kHz 单声道 64k VBR，`.sli` 成对复制可选） | GUI 运行；`py -3 switch_convert_gui.py --selftest` | Python 3 + tkinter；`ffmpeg.exe`；`PsbDecompile.exe`（pimg 页）；Pillow 可选；同目录 `senren_cx_decrypt.py`/`senren_scheme.txt` | 直接（GUI） | 默认 ffmpeg/FreeMote 路径为占位符，在界面/常量设置；pimg 页依赖 FreeMote |
| `_repack_dat.py` | 通用 Wida `.dat` 重打包（同名替换+新增+回读比对） | `py -3 _repack_dat.py <in.dat> <out.dat> [--replace name=file] [--add name=file]` | 标准库 | 直接 | 输出新文件；先备份，不覆盖原 `.dat` |
| `_extract_from_dat.py` | 从 `.dat` 按名字子串提取条目 | `py -3 _extract_from_dat.py <dat> <name_match> <out>` | 标准库 | 直接 | 多个匹配会依次写入同一 `out`（覆盖），名字尽量具体 |
| `_gen_asset_table.py` | 生成 Steam↔Switch 素材对照 xlsx（模板） | 无 argparse；编辑 `ROOT`、`ADULT`、输出路径占位符 | `openpyxl` | 改路径后 | 输入目录布局需匹配脚本预期 |
| `wida_decrypt.py` | 从 `evcg.dat` 解密指定 wida 条目并分析格式（模板） | 无 argparse；编辑 `DAT`、`OUT`、`WANTS` | 标准库 | 改路径后 | 默认只处理少量样例条目 |
| `wida_extract_images.py` | 解析 wida、按偏移提取图片并探测编码（模板） | 无 argparse；编辑 `SAMPLE`、`OUT` 与目标列表 | 标准库；PIL 可选 | 改路径后 | 默认样例层 |
| `pimg_cx_decrypt.py` | 从 `adult2.xp3` 提取 pimg 并 Cx 解密（单条样例模板） | 无 argparse；编辑 `XP3`、`TARGET`、`OUT` | 标准库 + 同目录 `senren_cx_decrypt.py` | 改路径后 | 演示单个条目 |
| `_unpack_steam_bulk.py` | 批量解包 Steam XP3（纯 Python，Cx 解密） | `py -3 _unpack_steam_bulk.py <xp3> <outdir> [<xp3> <outdir> ...]` | 标准库 + 同目录 `senren_cx_decrypt.py` | 直接 | 输出目录需可写；只解包不做格式转换 |
| `senren_cx_decrypt.py` / `senren_scheme.txt` | Cx 解密依赖副本（供本目录脚本 import） | 模块 `decrypt_entry(hash, data)` | 标准库 | 模块 | 勿改名/移走 |

## 典型命令

```powershell
# 批量解包 XP3
py -3 tools\移植脚本\03_素材与音频\_unpack_steam_bulk.py work\input\scn.xp3 work\unpack\scn

# 从 .dat 提取 / 重打包
py -3 tools\移植脚本\03_素材与音频\_extract_from_dat.py work\input\system.dat "110・芳乃" work\unpack\110.bs5
py -3 tools\移植脚本\03_素材与音频\_repack_dat.py work\input\base.dat work\out\new.dat --replace "110・芳乃－初体験ver1.01.bs5=work\bs5_work\110.bs5"

# 音频/素材 GUI 自检
py -3 tools\移植脚本\03_素材与音频\switch_convert_gui.py --selftest
```

## 外部依赖

- `ffmpeg.exe`（ogg→opus / WebP）、`PsbDecompile.exe`（FreeMote，可选）；
- `tkinter`（GUI）、`openpyxl`（`_gen_asset_table.py`）、`Pillow`（部分图片路径，可选）；
- 模板脚本的输入/输出路径与样例条目按你的素材修改；只对副本操作。