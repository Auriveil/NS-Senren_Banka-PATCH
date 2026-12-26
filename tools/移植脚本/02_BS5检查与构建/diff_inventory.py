# -*- coding: utf-8 -*-
"""只读盘点：对比 steam 反编译 KS 与 switch 官方 BS5 的日语正文差异。
输出：<PROJECT_ROOT>/差异盘点.tsv 与 控制台摘要
"""
import os, re, sys, io, ast, difflib, glob
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

STEAM = r'<PROJECT_ROOT>/steam解包KS'
SWITCH = r'<PROJECT_ROOT>/switch代码'
OUT = r'<PROJECT_ROOT>/差异盘点.tsv'

ks_re = re.compile(r'^【(.*?)】：(\[\[.*\]\])$')

def steam_texts(path):
    res = []
    with open(path, encoding='utf-8', errors='replace') as f:
        for ln in f:
            ln = ln.rstrip('\n').strip().strip('\x12').strip()
            m = ks_re.match(ln)
            if not m:
                continue
            try:
                arr = ast.literal_eval(m.group(2))
            except Exception:
                continue
            if not arr:
                continue
            # 第一项=[speaker,text] 为日语
            t = arr[0][1] if isinstance(arr[0], (list, tuple)) and len(arr[0]) >= 2 else ''
            res.append(t.replace('\u3000', ' '))
    return res

def switch_texts(path):
    res = []
    with open(path, encoding='utf-8-sig', errors='replace') as f:
        for ln in f:
            ln = ln.rstrip('\r\n')
            if '\u2402' not in ln:
                continue
            segs = ln.split('\u2402')
            # segs[0]=='' ; segs[1]=EN, segs[2]=JP
            if len(segs) < 3:
                continue
            jp = segs[2]
            i = jp.find('】：')
            t = jp[i + 2:] if i >= 0 else jp
            res.append(t.replace('\u3000', ' '))
    return res

def key(name):
    m = re.match(r'^(\d+[ab]?)', name)
    return m.group(1) if m else name

def norm(s):
    s = s.replace(' ', '').replace('\u3000', '')
    s = s.replace('「', '').replace('」', '').replace('“', '').replace('”', '')
    return s

steam_files = {key(os.path.basename(p)): p for p in glob.glob(os.path.join(STEAM, '*.ks'))}
sw_files = {key(os.path.basename(p)): p for p in glob.glob(os.path.join(SWITCH, '*.bs5'))}

rows = []
for k in sorted(steam_files, key=lambda x: (int(re.match(r'\d+', x).group()), x)):
    ks = steam_files[k]
    st = steam_texts(ks)
    sw = sw_files.get(k)
    if not sw:
        rows.append((k, os.path.basename(ks), len(st), 0, len(st), 0, 'MISSING_IN_SWITCH'))
        continue
    swt = switch_texts(sw)
    a = [norm(x) for x in st]
    b = [norm(x) for x in swt]
    sm = difflib.SequenceMatcher(None, b, a, autojunk=False)
    added = 0
    added_runs = 0
    matched = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            matched += (i2 - i1)
        elif tag in ('insert', 'replace'):
            added += max(0, (j2 - j1) - (i2 - i1))
            if j2 > j1:
                added_runs += 1
    rows.append((k, os.path.basename(ks), len(st), len(swt), added, added_runs, 'ok'))

with open(OUT, 'w', encoding='utf-8-sig', newline='') as f:
    f.write('编号\tsteam文件\tsteam行数\tswitch行数\t净增(估)\t差异块数\t状态\n')
    for r in rows:
        f.write('\t'.join(map(str, r)) + '\n')

tot = sum(r[4] for r in rows if r[6] == 'ok')
print('%-6s %-42s %6s %6s %6s %5s %s' % ('key', 'steam', 'ks_n', 'sw_n', 'add', 'runs', 'st'))
for r in rows:
    if r[4] > 0 or r[6] != 'ok' or r[2] != r[3] or r[5] > 0:
        print('%-6s %-42s %6d %6d %6d %5d %s' % (r[0], r[1], r[2], r[3], r[4], r[5], r[6]))
print('TOTAL added(est)=', tot)