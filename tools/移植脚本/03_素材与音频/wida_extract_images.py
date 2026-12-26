# -*- coding: utf-8 -*-
"""修正解析器：按真实 offset 提取每张图数据，探测图片编码格式"""
import io, os, sys, struct
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

def parse_wida(path):
    data = open(path, 'rb').read()
    magic = data[0:4]
    total = struct.unpack_from('<I', data, 4)[0]
    items = []
    pos = 8
    while pos + 2 <= len(data):
        ln = data[pos]
        if ln == 0 or pos + 1 + ln > len(data):
            break
        try:
            name = data[pos+1:pos+1+ln].decode('utf-16-le')
        except Exception:
            break
        after = pos + 1 + ln
        if after + 12 > len(data): break
        o = struct.unpack_from('<I', data, after)[0]
        w = struct.unpack_from('<H', data, after+4)[0]
        h = struct.unpack_from('<H', data, after+6)[0]
        ox = struct.unpack_from('<h', data, after+8)[0]
        oy = struct.unpack_from('<h', data, after+10)[0]
        items.append(dict(name=name, off=o, w=w, h=h, ox=ox, oy=oy, pos=pos))
        pos = after + 12
    return magic, total, items, data

def entropy(b):
    from collections import Counter
    c = Counter(b)
    n = len(b)
    import math
    return -sum((v/n)*math.log2(v/n) for v in c.values()) if n else 0.0

SAMPLE = r'<WORK_ROOT>\work\switch\wida_dec\ev101a.wida'
magic, total, items, data = parse_wida(SAMPLE)
print('magic=%s total=%d 图=%d 头+元数据=%dB' % (magic.hex(' '), total, len(items), len(data)-total))

# 数据区起点 = 头+元数据区
base = len(data) - total
print('数据区起点 base=0x%X (%d)' % (base, base))
# 每条数据区间 [base+off, base+next_off)
sizes = []
for i, it in enumerate(items):
    nxt = items[i+1]['off'] if i+1 < len(items) else total
    sizes.append(nxt - it['off'])
    start = base + it['off']
    seg = data[start:start+min(32, sizes[-1])]
    print('  %-12s off=%10d  size=%9d  w=%-4d h=%-4d ox=%-4d oy=%-4d  头16B: %s' %
          (it['name'], it['off'], sizes[-1], it['w'], it['h'], it['ox'], it['oy'], seg[:16].hex(' ')))

# 提取 Aa/Ba/Ab 三个代表性数据
OUT = r'<WORK_ROOT>\work\switch\wida_extract'
os.makedirs(OUT, exist_ok=True)
for want in ['ev101a/Aa', 'ev101a/Ba', 'ev101a/Ab', 'ev101a/Ac']:
    it = next(x for x in items if x['name'] == want)
    idx = items.index(it)
    sz = sizes[idx]
    start = base + it['off']
    raw = data[start:start+sz]
    fn = os.path.join(OUT, want.replace('/', '_') + '.bin')
    open(fn, 'wb').write(raw)
    print('\n[%s] 提取 %dB → %s  熵=%.4f' % (want, sz, fn, entropy(raw)))

# 尝试 PIL 解码 Aa
try:
    from PIL import Image
    import io as _io
    for want in ['ev101a_Aa.bin', 'ev101a_Ba.bin']:
        fn = os.path.join(OUT, want)
        raw = open(fn, 'rb').read()
        for fmt, magicn in [('PNG', b'\x89PNG'), ('JPEG', b'\xff\xd8'), ('WEBP', b'RIFF'), ('GIF', b'GIF8'), ('BMP', b'BM')]:
            if raw[:len(magicn)] == magicn:
                print('%s 直接是 %s' % (want, fmt))
                break
        try:
            im = Image.open(fn)
            print('%s PIL 可打开: %s %s' % (want, im.format, im.size))
        except Exception as e:
            print('%s PIL 失败: %s' % (want, e))
except ImportError:
    print('PIL 不可用')
