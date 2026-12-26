# -*- coding: utf-8 -*-
"""从 XP3 提取指定文件原始段数据, 检测是否明文"""
import struct, sys, zlib, os

def read_u32le(data, off): return struct.unpack_from("<I", data, off)[0]
def read_i64le(data, off): return struct.unpack_from("<q", data, off)[0]
def read_u16le(data, off): return struct.unpack_from("<H", data, off)[0]

def parse_xp3(path):
    """返回 {name: {offset, size, packed, enc, hash}}"""
    with open(path, "rb") as f:
        head = f.read(0x40)
        dir_offset = read_i64le(head, 0x0B)
        f.seek(dir_offset)
        first4 = f.read(4)
        if first4 == b"\x80\x00\x00\x00":
            f.read(5)
            dir_offset = read_i64le(f.read(8), 0)
        f.seek(dir_offset)
        htype = f.read(1)[0]
        if htype == 0:
            header_size = read_i64le(f.read(8), 0)
            index_data = f.read(header_size)
        else:
            packed_size = read_i64le(f.read(8), 0)
            header_size = read_i64le(f.read(8), 0)
            index_data = zlib.decompress(f.read(packed_size))
        # 收集名字表
        hash_map = {}
        off = 0
        size = len(index_data)
        while off + 12 <= size:
            sig = read_u32le(index_data, off)
            entry_size = read_i64le(index_data, off + 4)
            off += 12
            if entry_size < 0 or off + entry_size > size:
                break
            entry_end = off + entry_size
            if (sig >> 24) == 0x3A:
                data_off = struct.unpack_from("<Q", index_data, off)[0]
                packed = read_u32le(index_data, off + 12)
                f.seek(data_off)
                blob = f.read(packed)
                try:
                    names = zlib.decompress(blob)
                except Exception:
                    names = blob
                no = 0
                nsize = len(names)
                while no + 12 <= nsize:
                    nsig = read_u32le(names, no)
                    nsz = read_i64le(names, no + 4)
                    no += 12
                    if nsz < 0 or no + nsz > nsize:
                        break
                    nend = no + nsz
                    if no + 6 <= nend:
                        h = read_u32le(names, no)
                        nlen = read_u16le(names, no + 4)
                        if no + 6 + nlen * 2 <= nend:
                            nm = names[no + 6: no + 6 + nlen * 2].decode("utf-16-le", "replace")
                            hash_map[h] = nm
                    no = nend
            off = entry_end
        # 解析 File 条目
        files = {}
        off = 0
        while off + 12 <= size:
            sig = read_u32le(index_data, off)
            entry_size = read_i64le(index_data, off + 4)
            off += 12
            if entry_size < 0 or off + entry_size > size:
                break
            entry_end = off + entry_size
            if sig == 0x656C6946:
                cur = off
                name = None
                unpacked = 0
                packed = 0
                is_enc = 0
                seg_off = 0
                adlr = 0
                while cur + 12 <= entry_end:
                    sec_sig = read_u32le(index_data, cur)
                    sec_size = read_i64le(index_data, cur + 4)
                    cur += 12
                    if sec_size < 0 or cur + sec_size > entry_end:
                        break
                    sec_end = cur + sec_size
                    if sec_sig == 0x6F666E69 and cur + 22 <= sec_end:
                        is_enc = read_u32le(index_data, cur)
                        unpacked = struct.unpack_from("<Q", index_data, cur + 4)[0]
                        packed = struct.unpack_from("<Q", index_data, cur + 12)[0]
                        nlen = read_u16le(index_data, cur + 20)
                        if cur + 22 + nlen * 2 <= sec_end:
                            name = index_data[cur + 22: cur + 22 + nlen * 2].decode("utf-16-le", "replace")
                    elif sec_sig == 0x6D676573:
                        cnt = sec_size // 0x1C
                        if cnt > 0 and cur + 0x1C <= sec_end:
                            seg_off = struct.unpack_from("<Q", index_data, cur + 4)[0]
                    elif sec_sig == 0x726C6461 and sec_size >= 4:
                        adlr = read_u32le(index_data, cur)
                    cur = sec_end
                if name:
                    real = hash_map.get(adlr) or name
                    files[real] = {"offset": seg_off, "size": unpacked, "packed": packed, "enc": is_enc}
            off = entry_end
    return files


def extract(path, files, target, outpath):
    # 同时支持 / 与 \ 路径
    t2 = target.replace("\\", "/")
    key = None
    for k in files:
        if k.replace("\\", "/") == t2:
            key = k
            break
    if key is None:
        raise KeyError("not found: %s" % target)
    info = files[key]
    with open(path, "rb") as f:
        f.seek(info["offset"])
        raw = f.read(info["packed"])
    with open(outpath, "wb") as fo:
        fo.write(raw)
    return info, raw

if __name__ == "__main__":
    xp3 = sys.argv[1]
    target = sys.argv[2]
    out = sys.argv[3]
    files = parse_xp3(xp3)
    info, raw = extract(xp3, files, target, out)
    print("target: %s size=%d packed=%d enc=0x%X" % (target, info["size"], info["packed"], info["enc"]))
    print("first32 hex:", " ".join("%02X" % b for b in raw[:32]))
    try:
        print("first64 ascii:", raw[:64].decode("utf-8", "replace"))
    except Exception:
        pass
