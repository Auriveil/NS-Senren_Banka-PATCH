# -*- coding: utf-8 -*-
"""集成：把 新版BS5/scripts/*.bs5 合并进 基底/patch5.dat → 新版BS5/patch5.dat
支持：① 覆盖 base 中已有条目（沿用原条目 k） ② 追加 base 中不存在的新条目（k=0xc00067）
用法: python build_patch5.py [--dry]
"""
import os, sys, io, glob, struct, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

MASK = 0xFFFFFFFF
NEW_K = 0xC00067

ROOT = r'<PROJECT_ROOT>'
NEWDIR = os.path.join(ROOT, '新版BS5', 'scripts')
OUTDIR = os.path.join(ROOT, '新版BS5')
BASE_DAT = r'<GAME_BASE_DIR>/patch5.dat'
OUT_DAT = os.path.join(OUTDIR, 'patch5.dat')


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


def enc(data, k, ro=0):
    ks = gen_keystream(k)
    out = bytearray(data)
    for i in range(len(data)):
        a = ro + i
        p = out[a]
        out[a] = ks[a % 253] ^ (((p ^ 0x99) - ks[a % 59]) & 0xFF)
    return out


def parse(f):
    hdr = f[:0x400]
    k1 = struct.unpack_from('<I', hdr, 0xD4)[0]
    k2 = struct.unpack_from('<I', hdr, 0x5C)[0]
    cnt = 0
    for off in range(0x10, 0x3FC, 4):
        cnt = (cnt + struct.unpack_from('<I', hdr, off)[0]) & MASK
    tbl_size = cnt << 4
    tbl = bytes(dec(f[0x400:0x400 + tbl_size], k1))
    p0 = struct.unpack_from('<I', tbl, 0x0C)[0]
    names_start = 0x400 + tbl_size
    names_plain = bytes(dec(f[names_start:p0], k2))
    raw = names_plain.split(b'\x00')
    names = [(raw[i].decode('utf-8', 'replace') if i < len(raw) else '') for i in range(cnt)]
    entries = []
    for i in range(cnt):
        L, bd, k, p = struct.unpack_from('<IIII', tbl, i * 16)
        entries.append({'L': L, 'boundary': bd, 'k': k, 'p': p, 'name': names[i]})
    return k1, k2, cnt, tbl_size, p0, names_plain, entries


def main():
    dry = '--dry' in sys.argv
    f = open(BASE_DAT, 'rb').read()
    k1, k2, cnt, tbl_size, p0, names_plain, entries = parse(f)
    byname = {e['name']: e for e in entries}
    print('base patch5.dat: %d B, %d 条目, p0=0x%X' % (len(f), cnt, p0))

    new_files = sorted(glob.glob(os.path.join(NEWDIR, '*.bs5')))
    repl = {}
    adds = []
    for p in new_files:
        name = 'scripts/' + os.path.basename(p)
        if name in byname:
            repl[name] = p
        else:
            adds.append((name, p))
    print('待覆盖条目 %d，待追加条目 %d' % (len(repl), len(adds)))
    for n, p in adds:
        print('  + %s (%d B)' % (n, os.path.getsize(p)))
    if dry:
        return 0

    new_cnt = cnt + len(adds)
    new_tbl_size = new_cnt << 4
    names_start = 0x400 + new_tbl_size
    names_plain_new = bytearray(names_plain)
    add_entries = []
    for name, p in adds:
        bd = len(names_plain_new)
        names_plain_new += name.encode('utf-8') + b'\x00'
        add_entries.append({'L': 0, 'boundary': bd, 'k': NEW_K, 'name': name, 'src': p})
    p0_new = names_start + len(names_plain_new)

    # 数据区
    data = bytearray()
    out_entries = []
    for e in entries:
        plain = open(repl[e['name']], 'rb').read() if e['name'] in repl else bytes(dec(f[e['p']:e['p'] + e['L']], e['k']))
        ne = {'L': len(plain), 'boundary': e['boundary'], 'k': e['k'], 'p': p0_new + len(data), 'name': e['name']}
        data += enc(plain, e['k'])
        out_entries.append(ne)
    for e in add_entries:
        plain = open(e['src'], 'rb').read()
        e['L'] = len(plain)
        e['p'] = p0_new + len(data)
        data += enc(plain, NEW_K)
        out_entries.append(e)

    # 头部：0x10 处的计数值 +追加数（其余为噪声，和 mod 2^32 即条目数）
    hdr = bytearray(f[:0x400])
    c0 = struct.unpack_from('<I', hdr, 0x10)[0]
    struct.pack_into('<I', hdr, 0x10, (c0 + len(adds)) & MASK)
    chk = 0
    for off in range(0x10, 0x3FC, 4):
        chk = (chk + struct.unpack_from('<I', hdr, off)[0]) & MASK
    assert chk == new_cnt, '头部计数校验失败 %d != %d' % (chk, new_cnt)

    new_tbl = bytearray()
    for e in out_entries:
        new_tbl += struct.pack('<IIII', e['L'], e['boundary'], e['k'], e['p'])
    out = bytearray(hdr)
    out += enc(new_tbl, k1)
    out += enc(names_plain_new, k2)
    out += data

    os.makedirs(OUTDIR, exist_ok=True)
    open(OUT_DAT, 'wb').write(out)
    print('已写 %s (%d B)，条目 %d → %d' % (OUT_DAT, len(out), cnt, new_cnt))

    # 回读验证
    back = open(OUT_DAT, 'rb').read()
    k1b, k2b, cntb, tszb, p0b, namesb, entsb = parse(back)
    fail = 0
    assert cntb == new_cnt and p0b == p0_new and len(entsb) == new_cnt
    for e in entsb:
        plain = bytes(dec(back[e['p']:e['p'] + e['L']], e['k']))
        if e['name'] in repl:
            want = open(repl[e['name']], 'rb').read()
        elif e['name'] in byname:
            oe = byname[e['name']]
            want = bytes(dec(f[oe['p']:oe['p'] + oe['L']], oe['k']))
        else:
            src = dict(adds)[e['name']]
            want = open(src, 'rb').read()
        if plain != want:
            fail += 1
            print('  回读不一致: %s' % e['name'])
    print('回读验证: %d 失败 (0 = 全部一致)；总计 覆盖 %d / 追增 %d / 保留 %d' % (fail, len(repl), len(adds), cnt - len(repl)))

    # 清单
    with open(os.path.join(OUTDIR, 'patch5_build_report.txt'), 'w', encoding='utf-8') as w:
        w.write('生成时间: %s\n' % time.strftime('%Y-%m-%d %H:%M:%S'))
        w.write('base: %s (%d B, %d 条)\n' % (BASE_DAT, len(f), cnt))
        w.write('输出: %s (%d B, %d 条)\n\n' % (OUT_DAT, len(out), new_cnt))
        w.write('== 覆盖 base 已有条目 (%d) ==\n' % len(repl))
        for n in sorted(repl):
            w.write('  %s\n' % n)
        w.write('\n== 追加新条目 (%d) ==\n' % len(adds))
        for n, p in adds:
            w.write('  %s (%d B)\n' % (n, os.path.getsize(p)))
        w.write('\n== 保留 base 原样 (%d) ==\n' % (cnt - len(repl)))
        for e in entries:
            if e['name'] not in repl:
                w.write('  %s\n' % e['name'])
    return 0 if fail == 0 else 1


if __name__ == '__main__':
    sys.exit(main())