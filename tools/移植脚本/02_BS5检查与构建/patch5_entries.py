# -*- coding: utf-8 -*-
"""列出 .dat (Wida 加密多文件) 的条目名。用法: python patch5_entries.py <dat>"""
import sys, io, struct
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

def entries(path):
    f = open(path, 'rb').read()
    hdr = f[:0x400]
    k1 = struct.unpack_from('<I', hdr, 0xD4)[0]
    k2 = struct.unpack_from('<I', hdr, 0x5C)[0]
    cnt = 0
    for off in range(0x10, 0x3FC, 4):
        cnt = (cnt + struct.unpack_from('<I', hdr, off)[0]) & MASK
    tbl_size = (cnt << 4) & MASK
    tbl = dec(f[0x400:0x400 + tbl_size], k1)
    p0 = struct.unpack_from('<I', tbl, 0x0C)[0]
    names_plain = dec(f[0x400 + tbl_size:p0], k2)
    raw = names_plain.split(b'\x00')
    return [(raw[i].decode('utf-8', 'replace') if i < len(raw) else '') for i in range(cnt)]

if __name__ == '__main__':
    for n in entries(sys.argv[1]):
        print(repr(n))