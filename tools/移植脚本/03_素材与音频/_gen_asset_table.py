# -*- coding: utf-8 -*-
"""生成《Steam素材对比与Switch移植对照表》(xlsx)
Sheet1: Steam 原版(全年齢) vs R18补丁(adult/adult2/patch) 素材对比
Sheet2: Switch 缺失素材 ↔ Steam 对应素材 移植对照
Sheet3: wide 口径说明与证据
"""
import os, io, sys
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

ROOT = r'<WORK_ROOT>\work\switch\steam_unpack'
ADULT = r'<WORK_ROOT>\archive\pc_adult_extract'

def fs(p):
    try:
        return os.path.getsize(p)
    except OSError:
        return 0

def fmt_size(n):
    if n < 1024:
        return '%d B' % n
    if n < 1048576:
        return '%.1f KB' % (n / 1024)
    return '%.1f MB' % (n / 1048576)

def files_in(d, exts=None):
    out = []
    if not os.path.isdir(d):
        return out
    for f in os.listdir(d):
        p = os.path.join(d, f)
        if os.path.isfile(p) and (exts is None or f.lower().endswith(exts)):
            out.append((f, fs(p)))
    return out

# ---------- 数据收集 ----------
nude = files_in(os.path.join(ROOT, 'fgimage', '裸加工'), ('.png', '.tlg'))
ev_root = files_in(os.path.join(ROOT, 'evimage'), ('.pimg', '.png'))
sd = files_in(os.path.join(ROOT, 'evimage', 'SD'), ('.png',))
bg = files_in(os.path.join(ROOT, 'bgimage'), ('.png', '.PNG'))
adult2 = files_in(os.path.join(ROOT, 'adult2'), ('.pimg',))
adult_tlg = files_in(ADULT, ('.tlg',))
adult_png = files_in(ADULT, ('.png',))
adult_scn = files_in(ADULT, ('.scn',))
patch_scn = files_in(os.path.join(ROOT, 'patch'), ('.scn',))
patch_extra_scn = files_in(os.path.join(ROOT, 'patch_extra'), ('.scn',))
scn_all = files_in(os.path.join(ROOT, 'scn'), ('.scn',))

# ---------- Sheet1: 立绘配对 ----------
sheet1_rows = []
nude_names = {f[:-4] for f, _ in nude}
adult_names = {f[:-4] for f, _ in adult_tlg}
for f, s in sorted(nude):
    stem = f[:-4]
    a = stem + '.tlg'
    a_size = fs(os.path.join(ADULT, a))
    if a_size:
        sheet1_rows.append(('立绘(裸加工)', f, 'fgimage\\裸加工', fmt_size(s),
                           a, 'adult.xp3', fmt_size(a_size), '引用级替换：R18版同名TLG覆盖', 'dress=裸 引用同名'))
    else:
        sheet1_rows.append(('立绘(裸加工)', f, 'fgimage\\裸加工', fmt_size(s),
                           '(无)', '-', '-', '原版独有', '-'))
# adult 中新增的（原版无同名）立绘
for f, s in sorted(adult_tlg):
    stem = f[:-4]
    if stem not in nude_names:
        sheet1_rows.append(('立绘(adult新增)', '(无原版同名)', '-', '-', f, 'adult.xp3', fmt_size(s), 'R18补丁独有', '-'))

# ---------- Sheet1: CG 配对 (evimage ↔ adult2) ----------
ev_names = {f.split('.')[0] for f, _ in ev_root}
ad2_names = {f.split('.')[0] for f, _ in adult2}
for f, s in sorted(ev_root):
    stem = f.split('.')[0]
    a2 = stem + '.pimg'
    a2_size = fs(os.path.join(ROOT, 'adult2', a2))
    censored = 'censored' in f
    if a2_size:
        sheet1_rows.append(('CG(事件)', f, 'evimage.xp3', fmt_size(s),
                           a2, 'adult2.xp3', fmt_size(a2_size),
                           ('引用级替换：未和谐版覆盖' if censored else '同引用名覆盖(R18)'), stem))
    else:
        sheet1_rows.append(('CG(事件)', f, 'evimage.xp3', fmt_size(s),
                           '(adult2无同名)', '-', '-',
                           ('原版和谐版(censored)，adult2无覆盖' if censored else '原版全年齢CG，R18无覆盖'), stem))
for f, s in sorted(adult2):
    stem = f.split('.')[0]
    if stem not in ev_names:
        sheet1_rows.append(('CG(事件·H新增)', '(无原版同名)', '-', '-', f, 'adult2.xp3', fmt_size(s),
                            'R18补丁独有(H段CG，原版全年齢剧本不引用)', stem))
# adult EV PNG
for f, s in sorted(adult_png):
    if f.upper().startswith('EV'):
        sheet1_rows.append(('CG(adult高清PNG)', '(无)', '-', '-', f, 'adult.xp3', fmt_size(s),
                            'R18补丁独有(H段CG)', f[:-4]))

# ---------- Sheet1: 背景/剧本 ----------
for f, s in sorted(bg):
    sheet1_rows.append(('背景', f, 'bgimage.xp3', fmt_size(s), '(无R18对应)', '-', '-', '全年齢/R18共用', f[:-4]))
for f, s in sorted(scn_all):
    sheet1_rows.append(('剧本(原版)', f, 'scn.xp3', fmt_size(s), '(patch有同名R18剧本)', 'patch.xp3', '-', '剧本级替换：R18补丁覆盖剧本', f[:-4]))
for f, s in sorted(patch_scn):
    if f not in {x[0] for x in scn_all}:
        sheet1_rows.append(('剧本(R18补丁)', '(原版无同名)', '-', '-', f, 'patch.xp3', fmt_size(s), 'R18独有场景', f[:-4]))
for f, s in sorted(patch_extra_scn):
    sheet1_rows.append(('剧本(patch_extra)', '(原版无同名或修订)', '-', '-', f, 'patch_extra.xp3', fmt_size(s), 'R18增量剧本(部分场景修订)', f[:-4]))

# ---------- Sheet2: Switch 移植对照 ----------
# Switch 全年齢素材(wida)已知; R18 移植需要注入的素材 ↔ Steam 来源
sheet2_rows = []
# R18 立绘 36 (adult TLG → Switch sprites.dat)
for f, s in sorted(adult_tlg):
    sheet2_rows.append(('R18立绘', f, 'adult.xp3 (TLG5)', fmt_size(s),
                        'Switch sprites.dat (wida层)', 'TLG→WebP(VP8L)+wida封装', 'cglist/vcglist 补 R18 层'))
for f, s in sorted(adult2):
    sheet2_rows.append(('R18事件CG', f, 'adult2.xp3 (pimg/PSB)', fmt_size(s),
                        'Switch evcg.dat (wida组)', 'pimg→WebP+wida封装', 'cglist/vcglist 补 R18 配方'))
for f, s in sorted(adult_png):
    if f.upper().startswith('EV'):
        sheet2_rows.append(('R18事件CG(高清)', f, 'adult.xp3 (PNG)', fmt_size(s),
                            'Switch evcg.dat (wida组)', 'PNG→WebP+wida封装', 'cglist/vcglist 补 R18 配方'))
for f, s in sorted(nude):
    stem = f[:-4]
    a = stem + '.tlg'
    if fs(os.path.join(ADULT, a)):
        continue
    sheet2_rows.append(('全年齢裸加工立绘(移植参考)', f, 'fgimage.xp3 (PNG)', fmt_size(s),
                        'Switch sprites.dat (已有全年齢层)', '仅参考画面构成', '-'))
# 背景
sheet2_rows.append(('背景(无R18差异)', 'bgimage.xp3 97张', 'fgimage.xp3 (PNG)', '-',
                    'Switch bg.dat (wida)', '无需移植(共用)', '-'))

# ---------- Sheet3: wide 口径 ----------
sheet3_rows = [
    ('关键词', '范围', '命中数', '说明'),
    ('wide', 'fgimage.xp3(1793)', 0, 'Steam 立绘包无 wide 命名文件'),
    ('wide', 'evimage.xp3(410)', 0, 'Steam CG包无 wide 命名文件'),
    ('wide', 'bgimage.xp3(97)', 0, 'Steam 背景包无 wide 命名文件'),
    ('wide', 'data.xp3(185)', 0, 'Steam 字体/UI包无 wide 命名文件'),
    ('wide', 'patch/patch_extra/adult/adult2', 0, 'Steam R18补丁各包无 wide 命名文件'),
    ('wide', 'Switch dat_internal_paths.txt(40953条)', 0, 'Switch 内部路径表无 wide 路径'),
    ('wide', 'imagediffmap.csv(3449行)', 0, '差分图层表无 wide 层名'),
    ('1080', 'adult.xp3 OP视频', '4', 'en/tw/cn/OP_1080.mp4(98-130MB) — 唯一"1080宽屏"命名'),
    ('说明', '-', '-', 'Steam 版全素材无 "wide" 文件名。疑似指向：A) Switch 宽屏(wida)素材；B) Android 版 fgimage1080；C) 口语化的"宽屏CG"。请确认口径'),
]

# ---------- 写入 xlsx ----------
wb = Workbook()
ws1 = wb.active
ws1.title = 'Steam素材对比(原版vsR18)'
hdr1 = ['素材类别', '原版文件名', '原版位置', '原版大小', 'R18文件名', 'R18位置', 'R18大小', '替换类型', '引用标识']
ws1.append(hdr1)
for r in sheet1_rows:
    ws1.append(list(r))

ws2 = wb.create_sheet('Switch移植对照')
hdr2 = ['素材类别', '文件名', '来源(Steam)', '格式/大小', 'Switch注入目标', '格式转换', '索引表更新']
ws2.append(hdr2)
for r in sheet2_rows:
    ws2.append(list(r))

ws3 = wb.create_sheet('wide口径说明')
for r in sheet3_rows:
    ws3.append(list(r))

# 样式
hdr_font = Font(bold=True, color='FFFFFF')
hdr_fill = PatternFill('solid', fgColor='4472C4')
thin = Side(style='thin', color='CCCCCC')
border = Border(left=thin, right=thin, top=thin, bottom=thin)
for ws in (ws1, ws2, ws3):
    for c in ws[1]:
        c.font = hdr_font
        c.fill = hdr_fill
        c.alignment = Alignment(horizontal='center', vertical='center')
    for row in ws.iter_rows(min_row=1, max_row=ws.max_row, max_col=ws.max_column):
        for c in row:
            c.border = border
            if c.row > 1:
                c.alignment = Alignment(vertical='center', wrap_text=True)
    # 列宽
    widths = None
    if ws is ws1:
        widths = [16, 30, 20, 10, 30, 14, 12, 30, 22]
    elif ws is ws2:
        widths = [16, 30, 24, 16, 24, 22, 24]
    else:
        widths = [10, 32, 10, 60]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = 'A2'

out = r'<WORK_ROOT>\work\switch\Steam素材对比与Switch移植对照表.xlsx'
wb.save(out)
print('已生成:', out)
print('Sheet1 行数:', ws1.max_row - 1, ' Sheet2 行数:', ws2.max_row - 1)
print('Sheet1 素材类别分布:')
from collections import Counter
c = Counter(r[0] for r in sheet1_rows)
for k, v in c.most_common():
    print('  %s: %d' % (k, v))
