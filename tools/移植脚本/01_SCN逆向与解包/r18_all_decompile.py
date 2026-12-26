# -*- coding: utf-8 -*-
"""R18 侧全量反编译：archive/pc_adult_extract/*.scn → output/r18_ks_full/*_real.txt
依赖：p40t_enhanced.py v2（含 417 oEntries / 521 charset count 自适应修复）
用法：python r18_all_decompile.py [-o 输出目录]
"""
import sys, os, io, glob, subprocess, argparse
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

ROOT = r'<WORK_ROOT>'
SRC = os.path.join(ROOT, r'archive\pc_adult_extract')
DECOMP = os.path.join(ROOT, r'work\switch\p40t_enhanced.py')

ap = argparse.ArgumentParser()
ap.add_argument('-o', default=os.path.join(ROOT, r'output\r18_ks_full'))
OUT = ap.parse_args().o
os.makedirs(OUT, exist_ok=True)

def run(cmd):
    r = subprocess.run(cmd, capture_output=True)
    out = (r.stdout or b'').decode('utf-8', 'replace') + (r.stderr or b'').decode('utf-8', 'replace')
    return r.returncode, out

scns = sorted(glob.glob(os.path.join(SRC, '*.scn')))
print('输入 scn: %d' % len(scns))
ok, fail, repaired = 0, [], 0
for s in scns:
    t = os.path.join(OUT, os.path.basename(s).replace('.scn', '_real.txt'))
    rc2, out2 = run([sys.executable, DECOMP, s, t])
    if rc2 == 0 and os.path.exists(t) and os.path.getsize(t) > 0:
        ok += 1
        if '[repair]' in out2:
            repaired += 1
            print('  [修复]', os.path.basename(s), '|', [l for l in out2.splitlines() if '[repair]' in l])
    else:
        fail.append((os.path.basename(s), out2[:200]))
print('=== 反编译 === OK=%d FAIL=%d 修复=%d ===' % (ok, len(fail), repaired))
for f, e in fail:
    print('  FAIL:', f)
    print('   ', e.replace('\n', ' | ')[:200])

reals = sorted(glob.glob(os.path.join(OUT, '*_real.txt')))
print('=== 统计 ===')
print('_real.txt 数:', len(reals))
print('反编译总量: %.2f MB' % (sum(os.path.getsize(x) for x in reals) / 1048576))
tiny = [os.path.basename(x) for x in reals if os.path.getsize(x) < 1024]
print('可疑小文件(<1KB):', tiny if tiny else '无')
