# -*- coding: utf-8 -*-
"""Steam xp3 批量解包（千恋 Cx 解密，纯 Python，复用 senren_cx_decrypt.py）
用法: python _unpack_steam_bulk.py <xp3路径> <输出目录> [<xp3路径2> <输出目录2> ...]
"""
import sys, os, io, struct, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import senren_cx_decrypt as cx
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

def read_u32le(d, o): return struct.unpack_from("<I", d, o)[0]
def read_u16le(d, o): return struct.unpack_from("<H", d, o)[0]
def read_u64le(d, o): return struct.unpack_from("<Q", d, o)[0]
def read_i64le(d, o): return struct.unpack_from("<q", d, o)[0]

def parse_index_full(path):
    blob = open(path, "rb").read()
    dir_offset = read_i64le(blob, 0x0B)
    first4 = blob[dir_offset:dir_offset + 4]
    if first4 == b"\x80\x00\x00\x00":
        dir_offset = read_u64le(blob, dir_offset + 9)
    htype = blob[dir_offset]
    if htype == 0:
        header_size = read_i64le(blob, dir_offset + 1)
        index_data = blob[dir_offset + 9: dir_offset + 9 + header_size]
    else:
        packed_size = read_i64le(blob, dir_offset + 1)
        header_size = read_i64le(blob, dir_offset + 9)
        index_data = zlib.decompress(blob[dir_offset + 17: dir_offset + 17 + packed_size])
    hash_map = {}
    off = 0; size = len(index_data)
    while off + 12 <= size:
        sig = read_u32le(index_data, off)
        entry_size = read_i64le(index_data, off + 4)
        off += 12
        if entry_size < 0 or off + entry_size > size: break
        entry_end = off + entry_size
        if (sig >> 24) == 0x3A:
            data_off = struct.unpack_from("<Q", index_data, off)[0]
            packed = read_u32le(index_data, off + 12)
            names_blob = blob[data_off: data_off + packed]
            try: names = zlib.decompress(names_blob)
            except Exception: names = names_blob
            no = 0; nsize = len(names)
            while no + 12 <= nsize:
                nsig = read_u32le(names, no); nsz = read_i64le(names, no + 4)
                no += 12
                if nsz < 0 or no + nsz > nsize: break
                nend = no + nsz
                if no + 6 <= nend:
                    h = read_u32le(names, no); nlen = read_u16le(names, no + 4)
                    if no + 6 + nlen * 2 <= nend:
                        nm = names[no + 6: no + 6 + nlen * 2].decode("utf-16-le", "replace")
                        hash_map[h] = nm
                no = nend
        off = entry_end
    files = {}
    off = 0
    while off + 12 <= size:
        sig = read_u32le(index_data, off)
        entry_size = read_i64le(index_data, off + 4)
        off += 12
        if entry_size < 0 or off + entry_size > size: break
        entry_end = off + entry_size
        if sig == 0x656C6946:
            cur = off
            name = None; unpacked = 0; is_enc = 0; adlr = 0
            segments = []
            while cur + 12 <= entry_end:
                sec_sig = read_u32le(index_data, cur)
                sec_size = read_i64le(index_data, cur + 4)
                cur += 12
                if sec_size < 0 or cur + sec_size > entry_end: break
                sec_end = cur + sec_size
                if sec_sig == 0x6F666E69 and cur + 22 <= sec_end:
                    is_enc = read_u32le(index_data, cur)
                    unpacked = struct.unpack_from("<Q", index_data, cur + 4)[0]
                    nlen = read_u16le(index_data, cur + 20)
                    if cur + 22 + nlen * 2 <= sec_end:
                        name = index_data[cur + 22: cur + 22 + nlen * 2].decode("utf-16-le", "replace")
                elif sec_sig == 0x6D676573:
                    cnt = sec_size // 0x1C
                    sc = cur
                    for _ in range(cnt):
                        compressed = read_u32le(index_data, sc)
                        seg_off = struct.unpack_from("<Q", index_data, sc + 4)[0]
                        seg_size = struct.unpack_from("<Q", index_data, sc + 12)[0]
                        seg_packed = struct.unpack_from("<Q", index_data, sc + 20)[0]
                        segments.append((compressed, seg_off, seg_size, seg_packed))
                        sc += 0x1C
                elif sec_sig == 0x726C6461 and sec_size >= 4:
                    adlr = read_u32le(index_data, cur)
                cur = sec_end
            if name:
                real = hash_map.get(adlr) or name
                files[real] = {"segments": segments, "enc": is_enc, "hash": adlr, "unpacked": unpacked}
        off = entry_end
    return files

def unpack_file(xp3, info):
    out = b""
    blob = open(xp3, "rb").read()
    for (compressed, seg_off, seg_size, seg_packed) in info["segments"]:
        data = blob[seg_off: seg_off + seg_packed]
        if compressed:
            data = zlib.decompress(data)
        out += data
    if info["enc"]:
        out = cx.decrypt_entry(info["hash"] & 0xFFFFFFFF, out)
    return out

def do_unpack(xp3, outdir):
    os.makedirs(outdir, exist_ok=True)
    files = parse_index_full(xp3)
    print(f'== {os.path.basename(xp3)}: {len(files)} entries')
    n = 0; fail = 0
    for name, info in sorted(files.items()):
        rel = name.replace('/', os.sep).replace('\\', os.sep)
        dst = os.path.join(outdir, rel)
        try:
            data = unpack_file(xp3, info)
            os.makedirs(os.path.dirname(dst) or outdir, exist_ok=True)
            with open(dst, 'wb') as f:
                f.write(data)
            n += 1
        except Exception as e:
            fail += 1
            print(f'  FAIL {name}: {str(e)[:100]}')
    print(f'== {os.path.basename(xp3)}: extracted {n}, failed {fail}')

if __name__ == '__main__':
    args = sys.argv[1:]
    for i in range(0, len(args), 2):
        do_unpack(args[i], args[i + 1])
