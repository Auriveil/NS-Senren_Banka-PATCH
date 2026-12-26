# -*- coding: utf-8 -*-
"""P30: adult.xp3 全量提取 — Cx 解密(SenrenCxCrypt) + zlib 解压 + 明文直写
流程: xp3list 索引 → 读段数据 → 按 enc 走解密/直写 → zlib 解压 → 落盘
验证: 解压后长度 == 索引 size; 失败计数
用法: python p30_adult_extract.py <单文件测试名>  (不传参数则全量)"""
import sys, io, os, zlib, struct
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xp3list import parse
import senren_cx_decrypt as cx

ARC = sys.argv[1] if len(sys.argv) > 1 else None
if ARC is None:
    print('用法: python p30_adult_extract.py <adult.xp3> [<测试条目名>]')
    sys.exit(1)
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'output', 'adult_extract')
TEST = sys.argv[2] if len(sys.argv) > 2 else None

files = parse(ARC)
print('索引文件数:', len(files))

def safe_name(name):
    name = name.replace('/', '_').replace('\\', '_')
    for ch in ':*?"<>|':
        name = name.replace(ch, '_')
    return name.strip()

def one(fi, fh):
    fh.seek(fi['offset'])
    raw = fh.read(fi['packed'])
    if fi['packed'] == fi['size'] and fi['enc'] == 0:
        return raw, 'plain'
    # 先试 Cx 解密 (senren 加密文件)
    if fi['enc'] & 0x80000000:
        dec = cx.decrypt_entry(fi['hash'] & 0xFFFFFFFF, raw)
        try:
            z = zlib.decompress(dec)
            if len(z) == fi['size']:
                return z, 'cx+zlib'
        except Exception:
            pass
        if len(dec) == fi['size']:
            return dec, 'cx-only'
        # len 不匹配 → fallback: 不解密直接 zlib (非 senren 加密的普通 zlib 文件)
        try:
            z = zlib.decompress(raw)
            if len(z) == fi['size']:
                return z, 'zlib-fallback'
        except Exception:
            pass
        return dec, 'cx-raw'
    # 无加密 → 直接 zlib
    try:
        return zlib.decompress(raw), 'zlib'
    except Exception:
        return raw, 'plain'

fails = []
with open(ARC, 'rb') as fh:
    for fi in files:
        rel = safe_name(fi['name'].replace('/', os.sep))
        dst = os.path.join(OUT, rel)
        try:
            data, mode = one(fi, fh)
            if len(data) != fi['size']:
                fails.append((fi['name'], 'len %d != %d' % (len(data), fi['size'])))
                continue
            d = os.path.dirname(dst)
            if d and not os.path.exists(d):
                os.makedirs(d)
            with open(dst, 'wb') as fo:
                fo.write(data)
            if TEST and fi['name'] == TEST:
                print('测试文件 %s: mode=%s %dB head=%r' % (fi['name'], mode, len(data), data[:80]))
        except Exception as e:
            fails.append((fi['name'], type(e).__name__ + ': ' + str(e)[:100]))

print('完成: 失败 %d' % len(fails))
for n, e in fails[:10]:
    print('  FAIL %-45s %s' % (n[:45], e))
