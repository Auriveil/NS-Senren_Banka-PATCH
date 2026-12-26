# -*- coding: utf-8 -*-
"""BS5 提取器：从 Switch system.dat 导出指定脚本条目（明文）
与 repack_system_dat.py 共用同一套 M1 解密逻辑。

用法:
  python extract_bs5.py <system.dat>                    # 列出全部条目（名字/大小/密钥）
  python extract_bs5.py <system.dat> <目标名或关键字> <输出.bs5>   # 导出单个条目明文
                                                       # 关键字子串匹配（如 "206" 匹配所有含 206 的条目，取第一个）
示例:
  python extract_bs5.py input\\system.dat
  python extract_bs5.py input\\system.dat "206・茉子" output\\206.bs5
"""
import sys, io, struct, os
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

def load_entries(path):
    f = bytearray(open(path, 'rb').read())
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
    raw_names = names_plain.split(b'\x00')
    names = [raw_names[i].decode('utf-8', errors='replace') if i < len(raw_names) else '' for i in range(cnt)]
    entries = []
    for i in range(cnt):
        f0, f1, f2, f3 = struct.unpack_from('<IIII', tbl, i * 16)
        entries.append({'L': f0, 'boundary': f1, 'k': f2, 'p': f3, 'name': names[i]})
    return entries, f

def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    dat = sys.argv[1]
    entries, f = load_entries(dat)
    print('== system.dat 条目清单（%d 条）==' % len(entries))
    if len(sys.argv) == 2:
        for e in sorted(entries, key=lambda x: x['p']):
            print('  %-72s L=%d k=0x%X' % (e['name'], e['L'], e['k']))
        print('用法: python extract_bs5.py <dat> <关键字> <输出.bs5>  # 导出单条目')
        return 0
    key, out = sys.argv[2], sys.argv[3]
    hit = [e for e in entries if key in e['name']]
    if not hit:
        sys.exit('!! 未找到名字包含 [%s] 的条目' % key)
    e = hit[0]
    if len(hit) > 1:
        print('!! 匹配到多个，取第一个: %s' % ' / '.join(x['name'] for x in hit))
    plain = bytes(dec(f[e['p']:e['p'] + e['L']], e['k']))
    d = os.path.dirname(os.path.abspath(out))
    if d and not os.path.isdir(d):
        os.makedirs(d)
    with open(out, 'wb') as g:
        g.write(plain)
    print('已导出 [%s] → %s (%d B, 回读 %d 首字节: %r)' % (e['name'], out, len(plain), 16, plain[:16]))

if __name__ == '__main__':
    main()
