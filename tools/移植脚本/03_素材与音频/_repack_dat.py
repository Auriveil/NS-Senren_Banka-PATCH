# -*- coding: utf-8 -*-
"""通用 Wida 容器 repack：同长替换 + 新增条目
用法: python _repack_dat.py <in.dat> <out.dat> [--replace name=file] [--add name=file]
  多个 --replace/--add 可重复。
逻辑:
  1. parse 原容器(hdr/表区/名字区/数据区)
  2. 原条目数据原样保留; 替换条目 → 新数据追加尾部改 L/p; 新增条目 → 追加 entry+name+数据
  3. hdr[0x10] += 新增数 (Σ 语义)
  4. 组装: hdr + 新表区(enc k1) + 新名字区(enc k2) + 数据区
  5. 回读验证: 全条目解密比对
"""
import sys, io, os, struct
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

def enc(data, k, ro=0):
    ks = gen_keystream(k)
    out = bytearray(data)
    for i in range(len(data)):
        a = ro + i
        p = out[a]
        out[a] = ks[a % 253] ^ (((p ^ 0x99) - ks[a % 59]) & 0xFF)
    return out

def parse(dat):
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
    names = names_plain.split(b'\x00')
    if len(names) < cnt:
        # 名字区可能无尾部 \0; 补齐
        names = names_plain.split(b'\x00')[:cnt]
    while len(names) < cnt:
        names.append(b'')
    entries = []
    for i in range(cnt):
        L, boundary, k, p = struct.unpack_from('<IIII', tbl, i * 16)
        entries.append(dict(L=L, boundary=boundary, k=k, p=p, name=names[i] if i < len(names) else b''))
    return hdr, k1, k2, cnt, tbl, p0, names_start, names_plain, entries, f

def main():
    args = sys.argv[1:]
    if len(args) < 3:
        print(__doc__)
        return 2
    DAT, NEW = args[0], args[1]
    repl = {}
    add = {}
    i = 2
    while i < len(args):
        a = args[i]
        if a == '--replace' and i + 1 < len(args):
            t, p = args[i + 1].split('=', 1)
            repl[t] = p
            i += 2
        elif a == '--add' and i + 1 < len(args):
            t, p = args[i + 1].split('=', 1)
            add[t] = p
            i += 2
        else:
            print('!! 未知参数: %s' % a)
            return 2
    hdr, k1, k2, cnt, tbl, p0, names_start, names_plain, entries, f = parse(DAT)
    print('解析: cnt=%d 数据区起点=0x%X 文件长=0x%X 替换=%d 新增=%d' % (cnt, p0, len(f), len(repl), len(add)))

    # 校验替换/新增名字唯一
    for n in repl:
        if n not in {e['name'].decode('utf-8', errors='replace') for e in entries}:
            print('!! 替换目标不存在: %s' % n)
            return 1
    for n in add:
        if n in {e['name'].decode('utf-8', errors='replace') for e in entries}:
            print('!! 新增名字已存在: %s' % n)
            return 1
    # 新增与替换不允许重名
    for n in add:
        if n in repl:
            print('!! add 与 replace 重名: %s' % n)
            return 1

    new_names = bytearray(names_plain)
    # 新名字区确定后，数据区起点 = 0x400 + 新表区 + 新名字区
    add_nbytes = 0
    for n in add:
        add_nbytes += len(n.encode('utf-8')) + 1
    new_tbl_size = ((len(entries) + len(add)) << 4) & MASK
    p0_new = 0x400 + new_tbl_size + len(names_plain) + add_nbytes
    new_entries = []
    new_data = bytearray()
    hit_replace = set()

    for e in entries:
        nm = e['name'].decode('utf-8', errors='replace')
        p, L, k = e['p'], e['L'], e['k']
        if nm in repl:
            plain = open(repl[nm], 'rb').read()
            hit_replace.add(nm)
            new_e = dict(L=len(plain), boundary=e['boundary'], k=k, p=p0_new + len(new_data), name=e['name'])
            new_data += enc(plain, k)
            print('  REPLACE [%s] %d→%d B' % (nm, L, len(plain)))
        else:
            # 原条目: 密文原样复制；实际位置 = 新数据区起点 + 已组装数据长度
            # （有替换条目时替换数据插入中间，原 p 平移 delta 不再成立）
            rel = len(new_data)
            new_data += f[p:p + L]
            new_e = dict(L=L, boundary=e['boundary'], k=k, p=p0_new + rel, name=e['name'])
        new_entries.append(new_e)

    for n in repl:
        if n not in hit_replace:
            print('!! 未命中替换: %s' % n)
            return 1

    # 新增
    for n, p in add.items():
        plain = open(p, 'rb').read()
        k = 0xC00067 & MASK  # 新条目用固定 key（可调）
        # boundary = 该名字在名字区中的偏移（官方语义：boundary==name_off，游戏据此定位名字）
        boundary = len(new_names)
        new_e = dict(L=len(plain), boundary=boundary, k=k, p=p0_new + len(new_data), name=n.encode('utf-8'))
        new_data += enc(plain, k)
        new_names += n.encode('utf-8') + b'\x00'
        new_entries.append(new_e)
        print('  ADD [%s] %d B @0x%X b=0x%X' % (n, len(plain), new_e['p'], boundary))

    new_cnt = len(new_entries)
    new_tbl_size = (new_cnt << 4) & MASK

    # 组装: hdr(改 0x10) + 新表区 + 新名字区 + 新数据区
    new_hdr = bytearray(hdr)
    v10 = struct.unpack_from('<I', new_hdr, 0x10)[0]
    struct.pack_into('<I', new_hdr, 0x10, (v10 + (new_cnt - cnt)) & MASK)

    new_tbl = bytearray()
    for e in new_entries:
        new_tbl += struct.pack('<IIII', e['L'], e['boundary'], e['k'], e['p'])

    out = bytearray()
    out += new_hdr
    out += enc(bytes(new_tbl), k1)
    out += enc(bytes(new_names), k2)
    out += new_data
    open(NEW, 'wb').write(bytes(out))
    print('已写 %s (%d B, 原 %d B, %+d)' % (NEW, len(out), len(f), len(out) - len(f)))

    # 回读验证
    h2, k12, k22, cnt2, tbl2, p02, ns2, np2, entries2, f2 = parse(NEW)
    print('回读: cnt=%d (期望 %d)' % (cnt2, new_cnt))
    fail = 0
    # boundary 语义校验: boundary == 名字区偏移
    b_off = 0
    b_map = {}
    for nm in np2.split(b'\x00')[:cnt2]:
        b_map[nm] = b_off
        b_off += len(nm) + 1
    b_bad = 0
    for e in entries2:
        if e['boundary'] != b_map.get(e['name'], -1):
            b_bad += 1
            if b_bad <= 5:
                print('  !! boundary 不匹配: %s b=0x%X want=0x%X' % (e['name'].decode('utf-8', 'replace'), e['boundary'], b_map.get(e['name'], -1)))
    if b_bad:
        print('boundary 校验: %d 失败 (官方语义 boundary==name_off)' % b_bad)
        fail += b_bad
    # 原条目按名字索引
    orig_by_name = {}
    for oe in entries:
        orig_by_name[oe['name'].decode('utf-8', errors='replace')] = oe
    for e in entries2:
        nm = e['name'].decode('utf-8', errors='replace')
        plain = bytes(dec(f2[e['p']:e['p'] + e['L']], e['k']))
        if nm in repl:
            expect = open(repl[nm], 'rb').read()
        elif nm in add:
            expect = open(add[nm], 'rb').read()
        else:
            oe = orig_by_name.get(nm)
            if oe is None:
                continue
            expect = bytes(dec(f[oe['p']:oe['p'] + oe['L']], oe['k']))
        if plain != expect:
            fail += 1
            print('  !! 回读不一致: %s (%d vs %d B)' % (nm, len(plain), len(expect)))
    print('回读验证: %d 失败 (0=全部一致)' % fail)
    return 0 if fail == 0 else 1

if __name__ == '__main__':
    sys.exit(main())
