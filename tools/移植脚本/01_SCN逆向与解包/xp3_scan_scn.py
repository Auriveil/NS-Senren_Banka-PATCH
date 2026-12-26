# -*- coding: utf-8 -*-
"""列指定 xp3 的 scn 清单（按名称关键词过滤）
用法: python xp3_scan_scn.py <xp3路径> [关键词...]
"""
import sys, io, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
from xp3_extract import parse_xp3

args = sys.argv[1:]
if not args:
    print('用法: python xp3_scan_scn.py <xp3路径> [关键词...]'); sys.exit(1)
p = args[0]
keys = args[1:]
print('==', os.path.basename(p))
try:
    names = parse_xp3(p)
except Exception as e:
    print('  FAIL:', str(e)[:100]); sys.exit(1)
print('  文件数:', len(names))
scns = sorted(n for n in names if n.lower().endswith('.ks.scn'))
print('  scn 数:', len(scns))
for n in scns:
    if not keys or any(k in n for k in keys):
        print('    *', n, names[n]['size'])
if len(scns) <= 10:
    for n in scns: print('    ', n)
