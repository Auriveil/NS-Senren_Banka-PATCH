# -*- coding: utf-8 -*-
"""全年齢侧全量管线：scn.xp3 → 明文 scn → 反编译 ks 文本（_real.txt）
依赖：tools/xp3_full_unpack.py（含 QRC/ERC 头校正 + oNames 字段校正）
      tools/p40t_enhanced.py 或 work/switch/p40t_enhanced.py（宽容反编译，异常元素跳过不阻塞）
用法：python unpack_all_decompile.py [-o 输出目录]   （默认 <仓库根>/output/scn_all）
"""
import sys, os, io, glob, subprocess, argparse
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

def find_root():
    d = os.path.dirname(os.path.abspath(__file__))
    while True:
        if os.path.exists(os.path.join(d, 'input', 'steam', 'scn.xp3')):
            return d
        nd = os.path.dirname(d)
        if nd == d:
            raise SystemExit('未找到 input/steam/scn.xp3（请在仓库内运行）')
        d = nd

ROOT = find_root()
XP3 = os.path.join(ROOT, r'input\steam\scn.xp3')
UNPACK = os.path.join(ROOT, r'tools\xp3_full_unpack.py')
DECOMP = os.path.join(ROOT, r'tools\p40t_enhanced.py')
if not os.path.exists(DECOMP):
    DECOMP = os.path.join(ROOT, r'work\switch\p40t_enhanced.py')

ap = argparse.ArgumentParser()
ap.add_argument('-o', default=os.path.join(ROOT, r'output\scn_all'))
SCN_ALL = ap.parse_args().o
os.makedirs(SCN_ALL, exist_ok=True)

def run(cmd):
    r = subprocess.run(cmd, capture_output=True)
    out = (r.stdout or b'').decode('utf-8', 'replace') + (r.stderr or b'').decode('utf-8', 'replace')
    return r.returncode, out

# 1) 全量解包（幂等）
rc, out = run([sys.executable, UNPACK, XP3, '-o', SCN_ALL])
print('=== 解包 === rc=%d' % rc)
errs = [l for l in out.splitlines() if 'FAIL' in l and 'protected' not in l]
if errs: print('\n'.join(errs[:10]))

# 2) 全量反编译
scns = sorted(glob.glob(os.path.join(SCN_ALL, '*_plain.ks.scn')))
ok, fail = 0, []
for s in scns:
    t = s.replace('_plain.ks.scn', '_real.txt')
    rc2, out2 = run([sys.executable, DECOMP, s, t])
    if rc2 == 0 and os.path.exists(t) and os.path.getsize(t) > 0:
        ok += 1
    else:
        fail.append(os.path.basename(s))
print('=== 反编译 === OK=%d FAIL=%d' % (ok, len(fail)))
if fail:
    for f in fail: print('  FAIL:', f)

# 3) 统计
reals = sorted(glob.glob(os.path.join(SCN_ALL, '*_real.txt')))
print('=== 统计 ===')
print('明文 scn 数:', len(scns))
print('_real.txt 数:', len(reals))
print('反编译总量: %.2f MB' % (sum(os.path.getsize(x) for x in reals) / 1048576))
tiny = [os.path.basename(x) for x in reals if os.path.getsize(x) < 1024]
print('可疑小文件(<1KB):', tiny if tiny else '无')
