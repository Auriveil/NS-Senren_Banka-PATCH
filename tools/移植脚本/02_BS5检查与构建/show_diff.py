# -*- coding: utf-8 -*-
"""只读：显示某本书 steam KS 与官方 switch BS5 的正文对齐差异段（用于定位需补写的 R18 段）。
用法: python show_diff.py 110 [--full]
"""
import os, re, sys, io, ast, difflib, glob, argparse
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

STEAM = r'<PROJECT_ROOT>/steam解包KS'
SWITCH = r'<PROJECT_ROOT>/switch代码'
ks_re = re.compile(r'^【(.*?)】：(\[\[.*\]\])$')

def steam_texts(path):
    res = []
    for ln in open(path, encoding='utf-8', errors='replace'):
        s = ln.rstrip('\n').strip().strip('\x12').strip()
        m = ks_re.match(s)
        if not m: continue
        try: arr = ast.literal_eval(m.group(2))
        except Exception: continue
        if not arr: continue
        t = arr[0][1] if isinstance(arr[0], (list, tuple)) and len(arr[0]) >= 2 else ''
        sp = m.group(1)
        res.append((sp, t.replace('\u3000', ' ')))
    return res

def switch_texts(path):
    res = []
    for ln in open(path, encoding='utf-8-sig', errors='replace'):
        ln = ln.rstrip('\r\n')
        if '\u2402' not in ln: continue
        segs = ln.split('\u2402')
        if len(segs) < 3: continue
        jp = segs[2]
        i = jp.find('】：')
        res.append((jp[1:jp.find('】')] if i >= 0 else '?', (jp[i+2:] if i >= 0 else jp).replace('\u3000', ' ')))
    return res

def norm(s):
    return s.replace(' ', '').replace('\u3000', '').replace('「', '').replace('」', '')

ap = argparse.ArgumentParser()
ap.add_argument('key')
ap.add_argument('--full', action='store_true')
a = ap.parse_args()
ksp = [p for p in glob.glob(os.path.join(STEAM, '*.ks')) if os.path.basename(p).startswith(a.key)]
swp = [p for p in glob.glob(os.path.join(SWITCH, '*.bs5')) if os.path.basename(p).startswith(a.key)]
print('KS:', ksp, '\nSW:', swp)
st = steam_texts(ksp[0]) if ksp else []
sw = switch_texts(swp[0]) if swp else []
A = [norm(x[1]) for x in sw]; B = [norm(x[1]) for x in st]
sm = difflib.SequenceMatcher(None, A, B, autojunk=False)
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == 'equal':
        if a.full: print('  = sw[%d:%d] ks[%d:%d] (%d)' % (i1, i2, j1, j2, i2 - i1))
        continue
    print('>> %s sw[%d:%d](%d) ks[%d:%d](%d)' % (tag.upper(), i1, i2, i2 - i1, j1, j2, j2 - j1))
    if i1 > 0: print('   [sw before] %s' % (sw[i1-1][1][:40],))
    lim = 99999 if a.full else 14
    for k in range(j1, min(j2, j1 + lim)):
        print('   + ks[%d] %s %s' % (k, st[k][0], st[k][1][:60]))
    if j2 - j1 > lim: print('   ... (%d more)' % (j2 - j1 - lim))
    if j2 < len(st): print('   [ks after] %s %s' % (st[j2][0], st[j2][1][:40]))
    for k in range(i1, min(i2, i1 + 10)):
        print('   - sw[%d] %s %s' % (k, sw[k][0], sw[k][1][:60]))