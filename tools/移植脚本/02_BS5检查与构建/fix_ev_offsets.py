# -*- coding: utf-8 -*-
import csv, re, os, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
CG = r'<GAME_BASE_DIR>/cglist.csv'
NUM = re.compile(r'^-?\d+(\.\d+)?$')
def build_map():
    rows = list(csv.reader(open(CG, encoding='utf-8-sig')))
    m = {}
    for r in rows:
        toks = ' '.join(r).split()
        for i, t in enumerate(toks):
            if '+' in t and t.startswith('ev'):
                parts = t.split('>')
                if len(parts) == 2:
                    key, xv = parts
                    y = toks[i+1] if i+1 < len(toks) and NUM.match(toks[i+1]) else None
                    if y is not None:
                        m[key] = (xv, y)
    return m
M = build_map()
pat = re.compile(r'^\.?sprite(\d+)\s+(.*)$')
pairo = re.compile(r'(ev\d+[a-z]?/[A-Za-z0-9]+)\+(ev\d+[a-z]?/[A-Za-z0-9]+)(?:>([-0-9.]+),([-0-9.]+))?')
def same(a, b):
    try: return abs(float(a) - float(b)) < 1e-6
    except: return a == b
def check(path, fix=False, verbose=False):
    L = open(path, encoding='utf-8-sig', errors='replace').read().split('\n')
    bad = ok = nomap = 0; out = []
    for l in L:
        if pat.match(l) and '+' in l:
            mm = pairo.search(l)
            if mm:
                key = mm.group(1)+'+'+mm.group(2)
                xy = (mm.group(3), mm.group(4))
                if key in M:
                    want = M[key]
                    if not (same(xy[0], want[0]) and same(xy[1], want[1])):
                        bad += 1
                        if verbose and bad <= 4: print('  MISMATCH', os.path.basename(path), key, 'file', xy, 'want', want)
                        if fix:
                            out.append(l.replace(mm.group(0), '%s+%s>%s,%s' % (mm.group(1), mm.group(2), want[0], want[1]))); continue
                    else: ok += 1
                else: nomap += 1
        out.append(l)
    if fix and bad:
        open(path, 'w', encoding='utf-8-sig', newline='').write('\r\n'.join(out))
    return ok, bad, nomap
if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'check'
    filt = sys.argv[2] if len(sys.argv) > 2 else None
    base = r'<PROJECT_ROOT>/switch代码' if mode == 'official' else r'<PROJECT_ROOT>/新版BS5/scripts'
    fix = (mode == 'fix')
    tot = [0,0,0]
    for f in sorted(os.listdir(base)):
        if not f.endswith('.bs5'): continue
        if filt and not f.startswith(filt): continue
        ok, bad, nm = check(os.path.join(base, f), fix=fix, verbose=True)
        tot[0]+=ok; tot[1]+=bad; tot[2]+=nm
        if bad or nm: print(('FIX' if fix else 'CHECK'), f[:44], 'ok', ok, 'bad', bad, 'nomap', nm)
    print('TOTAL ok/bad/nomap', tot)
