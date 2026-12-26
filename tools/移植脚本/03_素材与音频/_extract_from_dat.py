# -*- coding: utf-8 -*-
"""从 system.dat 提取指定场景 bs5 并反编译（复用 repack_system_dat 的解密逻辑）"""
import sys, io, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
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

def dec(data, k, ro=0):
    ks = gen_keystream(k)
    out = bytearray(data)
    for i in range(len(data)):
        a = ro + i
        v = (ks[a % 253] ^ out[a])
        v = (ks[a % 59] + v) & 0xFF
        out[a] = v ^ 0x99
    return out

def list_entries(dat):
    f = open(dat, 'rb').read()
    hdr = f[:0x400]
    k1 = struct.unpack_from('<I', hdr, 0xD4)[0]
    k2 = struct.unpack_from('<I', hdr, 0x5C)[0]
    cnt = 0
    for off in range(0x10, 0x3FC, 4):
        cnt = (cnt + struct.unpack_from('<I', hdr, off)[0]) & MASK
    tbl_size = (cnt << 4) & MASK
    tbl = bytes(dec(f[0x400:0x400 + tbl_size], k1))
    p0 = struct.unpack_from('<I', tbl, 0x0C)[0]
    names_start = 0x400 + tbl_size
    names_plain = bytes(dec(f[names_start:p0], k2))
    raw = names_plain.split(b'\x00')
    names = [raw[i].decode('utf-8', errors='replace') if i < len(raw) else '' for i in range(cnt)]
    entries = []
    for i in range(cnt):
        f0, f1, f2, f3 = struct.unpack_from('<IIII', tbl, i * 16)
        entries.append({'L': f0, 'k': f2, 'p': f3, 'name': names[i]})
    return f, entries

def extract(dat, name_match, out):
    f, entries = list_entries(dat)
    hits = [e for e in entries if name_match in e['name']]
    for e in hits:
        plain = bytes(dec(f[e['p']:e['p'] + e['L']], e['k']))
        with open(out, 'wb') as fo:
            fo.write(plain)
        print('OK [%s] %d B -> %s' % (e['name'], e['L'], out))
    if not hits:
        print('!! 未找到 %s ; 前20个条目:' % name_match)
        for e in entries[:20]:
            print('   ', e['name'])

if __name__ == '__main__':
    extract(sys.argv[1], sys.argv[2], sys.argv[3])
