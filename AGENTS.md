# AGENTS.md｜接手 AI 工作守则

面向在本仓库内协助移植、检查或写文档的 AI 助手。

## 阅读顺序

`README.md` → `docs\01_文件与版本说明.md` → `docs\02_SCN到KS逆向指南.md` → `docs\03_IR转换与BS5移植教程.md` → `docs\04_BS5书写指导.md` → `docs\05_经验与避坑清单.md` → `docs\06_SCN逆向完善与BS5辅助修正计划.md`。动手前再读脚本目录对应的 `README.md`。

## 权威优先级

```text
BS5 明文 / 实机证据  >  原始包与官方记录（KS 快照、映射表、素材/音频 sidecar）  >  KS 反编译 dump
```

PC 端只用于角色/衣装/`face_id` 命名与身份配对，不提供 BS5 立绘几何。

## 红线

- 不臆造控制流（`select/if/jump`）、参数、声道、立绘坐标、`lwrk/gflg` 语义或素材映射。
- 不批量直转 BS5；脚本只做底稿、对齐、检查与候选提示，成品逐行确认。
- 不把重建稿冒充原稿；R18/after 重建段必须显式标注 `NOT ORIGINAL`。
- 不修改 `base_scn\`、`patch_scn\`、`scripts\` 既有文件；写操作只对副本。
- 未验证不写“成功/已修复/已一致”；没有证据就标 `GAP` 或待验证。

## 标准命令（在仓库根目录执行；先建 `work\ks`、`work\ir`、`work\align`）

```powershell
py -3 tools\移植脚本\01_SCN逆向与解包\psb_to_ks_standard.py patch_scn\001・アーサー王ver1.07.ks.scn work\ks\001.ks
py -3 tools\移植脚本\01_SCN逆向与解包\ks_ir.py --book 001 --out work\ir\ir_ks_001.json
py -3 tools\移植脚本\01_SCN逆向与解包\bs5_ir.py --book 001 --kind ported --out work\ir\ir_bs5_001.json
py -3 tools\移植脚本\01_SCN逆向与解包\align_ir.py --book 001 --ported work\ir\ir_bs5_001.json --scn work\ir\ir_ks_001.json --out-dir work\align
py -3 tools\移植脚本\02_BS5检查与构建\ks_timeline.py 001 --from 0 --to 40
```

## 改动记录格式

```text
[书号] [文件/标签] Lxxx
- 结论：<一句话>
- 依据：BS5 L___ / KS L___ / 素材或音频记录 / 实机
- 置信度：HIGH / MEDIUM / LOW / GAP
- 处置：keep_bs5 / fill_from_bs5 / keep_scn_as_recon / mark_gap / ignore_noise
- diff：<改前 → 改后>
```

## 遇到缺证据

保留疑问，按 `docs\06_SCN逆向完善与BS5辅助修正计划.md` 的条目补证或提交 Issue；不要用猜测闭环，也不要把临时假设写成规则。