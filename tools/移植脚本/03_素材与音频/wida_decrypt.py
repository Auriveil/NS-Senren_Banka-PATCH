# -*- coding: utf-8 -*-
"""从 evcg.dat 正确解密提取 wida（数据区 dd(k)），并分析解密后内部格式"""
import io, os, sys, struct, math
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

MASK = 0xFFFFFFFF
def gen_keystream(k):
    buf = bytearray(256)
    w11 = (k * 0x1CDF + 0xA74C) & MASK
    w9 = (w11 ^ ((w11 << 17) & MASK)) & MASK
    for i in range(256):
        w11 = (w11 - k) & MASK
        w11 = (w11 + w9) & MASK
        w9 = (w11 + 0x38) & MASK
        idx = w9 & 0xEF
        v = (idx * w11) & MASK
        w11 = v >> 1
        buf[i] = v & 0xFF
    return buf

def dd(data, k, ro=0, wo=0):
    ks = gen_keystream(k)
    n = len(data)
    out = bytearray(data)
    for i in range(n):
        a = ro + i
        v = ks[a % 253] ^ out[a]
        v = (ks[a % 59] + v) & 0xFF
        v ^= 0x99
        out[wo + i] = v
    return out

def entropy(b):
    if not b: return 0.0
    freq = [0]*256
    for x in b: freq[x] += 1
    n = len(b); e = 0.0
    for c in freq:
        if c:
            p = c/n
            e -= p*math.log2(p)
    return e

def parse(dat_path):
    f = open(dat_path, 'rb').read()
    hdr = f[:0x400]
    k1 = struct.unpack_from('<I', hdr, 0xD4)[0]
    k2 = struct.unpack_from('<I', hdr, 0x5C)[0]
    cnt = 0
    for off in range(0x10, 0x3FC, 4):
        cnt = (cnt + struct.unpack_from('<I', hdr, off)[0]) & MASK
    tbl_size = (cnt << 4) & MASK
    tbl = dd(f[0x400:0x400 + tbl_size], k1)
    total = struct.unpack_from('<I', tbl, 0x0C)[0]
    names_start = 0x400 + tbl_size
    names_buf = dd(f[names_start:names_start + total - names_start], k2)
    names = []
    pos = 0
    while pos < len(names_buf):
        end = names_buf.find(b'\x00', pos)
        if end < 0: break
        try:
            names.append(names_buf[pos:end].decode('utf-8'))
        except Exception:
            names.append('BIN:' + names_buf[pos:end].hex())
        pos = end + 1
    entries = []
    for i in range(cnt):
        e = struct.unpack_from('<4I', tbl, i * 16)
        entries.append(e)
    return names, entries, f

DAT = r'<WORK_ROOT>\archive\switch_nsp_archive\romfs_r18\Data\StreamingAssets\evcg.dat'
names, entries, f = parse(DAT)
print('evcg.dat 解析: 表条目 %d, 名字 %d' % (len(entries), len(names)))
OUT = r'<WORK_ROOT>\work\switch\wida_dec'
os.makedirs(OUT, exist_ok=True)

WANTS = ['evimage/ev101a.wida', 'evimage/ev107a.wida', 'evimage/ev701a.wida', 'evimage/ev111a.wida', 'evimage/ev108a.wida']
for want in WANTS:
    if want not in names:
        print('\n[%s] 不存在' % want)
        continue
    i = names.index(want)
    L, boundary, k, p = entries[i]
    raw = f[p:p + L]
    dec = dd(raw, k)
    fn = os.path.join(OUT, os.path.basename(want))
    open(fn, 'wb').write(dec)
    print('\n[%s] 条目#%d L=%d p=0x%X k=0x%08X' % (want, i, L, p, k))
    print('  加密态熵: %.4f  解密态熵: %.4f' % (entropy(raw), entropy(dec)))
    print('  解密头 64B: %s' % dec[:64].hex(' '))
    print('  解密头可打印: %r' % dec[:64])
    # 常见魔数
    for mname, m in [('PNG', b'\x89PNG\r\n\x1a\n'), ('JPEG', b'\xff\xd8\xff'), ('WEBP', b'RIFF'),
                     ('GIF', b'GIF8'), ('TLG6', b'TLG6'), ('PSB', b'PSB\x00'), ('OggS', b'OggS'),
                     ('ZLIB', b'\x78\x9c'), ('LZ4', b'\x04\x22\x4d\x18'), ('ZSTD', b'\x28\xb5\x2f\xfd')]:
        idx = dec.find(m)
        if idx >= 0:
            print('  魔数 %s @ 0x%X' % (mname, idx))
