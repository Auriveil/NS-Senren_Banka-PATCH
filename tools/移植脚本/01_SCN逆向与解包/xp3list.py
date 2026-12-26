# -*- coding: utf-8 -*-
"""
xp3list.py v3 - 列出 XP3(KiriKiri, 新版+旧版, 含柚子社) 归档内文件清单
支持: 索引偏移在 0x0B / 0x18; 索引 zlib 压缩或明文; 文件名 UTF-16;
     柚子社 "sen:"/"yuz:"/"dls:" hash->文件名映射表恢复真实文件名
用法: python xp3list.py <file.xp3> [--out <txt>] [--full]
"""
import struct
import sys
import zlib
import os
import hashlib

XP3_SIG = b"XP3\r\n \n\x1a"


def read_u16le(data, off): return struct.unpack_from("<H", data, off)[0]
def read_u32le(data, off): return struct.unpack_from("<I", data, off)[0]
def read_u64le(data, off): return struct.unpack_from("<Q", data, off)[0]
def read_i64le(data, off): return struct.unpack_from("<q", data, off)[0]


def md5_name(name):
    """GARbro FilenameMap.GetMd5Hash: 小写名 UTF-16LE 的 MD5 hex"""
    b = name.lower().encode("utf-16-le")
    return hashlib.md5(b).hexdigest()


def parse(path):
    with open(path, "rb") as f:
        head = f.read(0x40)
        if head[:8] != XP3_SIG:
            raise ValueError("不是XP3文件: %s" % path)
        dir_offset = read_i64le(head, 0x0B)
        if dir_offset <= 0 or dir_offset >= os.path.getsize(path):
            dir_offset = read_i64le(head, 0x18)
        f.seek(dir_offset)
        first4 = f.read(4)
        if len(first4) == 4 and first4 == b"\x80\x00\x00\x00":
            f.read(5)
            dir_offset = read_i64le(f.read(8), 0)
        f.seek(dir_offset)
        htype = f.read(1)
        if len(htype) != 1:
            raise ValueError("索引偏移越界")
        htype = htype[0]
        if htype == 0:
            header_size = read_i64le(f.read(8), 0)
            index_data = f.read(header_size)
        elif htype == 1:
            packed_size = read_i64le(f.read(8), 0)
            header_size = read_i64le(f.read(8), 0)
            packed = f.read(packed_size)
            index_data = zlib.decompress(packed)
        else:
            raise ValueError("未知索引类型 %d @ 0x%X" % (htype, dir_offset))

        # 先在索引里收集 "sen:"/"yuz:"/"dls:" 名字表段
        name_map = {}  # md5(name) -> name
        hash_map = {}  # hash -> name
        sen_entries = []
        off = 0
        size = len(index_data)
        while off + 12 <= size:
            sig = read_u32le(index_data, off)
            entry_size = read_i64le(index_data, off + 4)
            off += 12
            if entry_size < 0 or off + entry_size > size:
                break
            entry_end = off + entry_size
            if (sig >> 24) == 0x3A and entry_size >= 0x10:
                # "yuz:"/"sen:"/"dls:" 名字映射段
                data_off = read_i64le(index_data, off)
                unpacked = read_u32le(index_data, off + 8)
                packed = read_u32le(index_data, off + 12)
                if packed > 0 and packed < 0x2000000:
                    sen_entries.append((data_off, unpacked, packed))
            off = entry_end

        # 读取并解析名字表
        for data_off, unpacked, packed in sen_entries:
            try:
                f.seek(data_off)
                blob = f.read(packed)
                if not blob:
                    continue
                try:
                    names_data = zlib.decompress(blob)
                except Exception:
                    names_data = blob  # 未压缩
                parse_names(names_data, name_map, hash_map)
            except Exception:
                pass  # 单段失败不影响主索引

        files = parse_index(index_data, name_map, hash_map)
    return files


def parse_names(data, name_map, hash_map):
    off = 0
    size = len(data)
    while off + 12 <= size:
        sig = read_u32le(data, off)
        entry_size = read_i64le(data, off + 4)
        off += 12
        if entry_size < 0 or off + entry_size > size:
            break
        entry_end = off + entry_size
        if off + 6 <= entry_end:
            h = read_u32le(data, off)
            nlen = read_u16le(data, off + 4)
            if off + 6 + nlen * 2 <= entry_end:
                raw = data[off + 6: off + 6 + nlen * 2]
                name = raw.decode("utf-16-le", "replace")
                name_map[md5_name(name)] = name
                hash_map[h] = name
        off = entry_end


def parse_index(data, name_map, hash_map=None):
    if hash_map is None:
        hash_map = {}
    files = []
    off = 0
    size = len(data)
    while off + 12 <= size:
        sig = read_u32le(data, off)
        entry_size = read_i64le(data, off + 4)
        off += 12
        if entry_size < 0 or off + entry_size > size:
            break
        entry_end = off + entry_size
        if sig == 0x656C6946:  # "File"
            cur = off
            name = None
            unpacked = 0
            packed = 0
            is_enc = 0
            seg_off = 0
            adlr = 0
            while cur + 12 <= entry_end:
                sec_sig = read_u32le(data, cur)
                sec_size = read_i64le(data, cur + 4)
                cur += 12
                if sec_size < 0 or cur + sec_size > entry_end:
                    break
                sec_end = cur + sec_size
                if sec_sig == 0x6F666E69:  # "info"
                    if cur + 22 <= sec_end:
                        is_enc = read_u32le(data, cur)
                        unpacked = read_u64le(data, cur + 4)
                        packed = read_u64le(data, cur + 12)
                        nlen = read_u16le(data, cur + 20)
                        if cur + 22 + nlen * 2 <= sec_end:
                            raw = data[cur + 22: cur + 22 + nlen * 2]
                            name = raw.decode("utf-16-le", "replace")
                elif sec_sig == 0x6D676573:  # "segm"
                    cnt = sec_size // 0x1C
                    if cnt > 0 and cur + 0x1C <= sec_end:
                        seg_off = read_u64le(data, cur + 4)
                elif sec_sig == 0x726C6461:  # "adlr"
                    if sec_size >= 4 and cur + 4 <= sec_end:
                        adlr = read_u32le(data, cur)
                cur = sec_end
            if name:
                real = hash_map.get(adlr) or name_map.get(name) or name
                files.append({
                    "name": real,
                    "size": unpacked,
                    "packed": packed,
                    "enc": is_enc,
                    "hash": adlr,
                    "offset": seg_off,
                })
        off = entry_end
    return files


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    path = sys.argv[1]
    full = "--full" in sys.argv
    out = None
    if "--out" in sys.argv:
        out = sys.argv[sys.argv.index("--out") + 1]
    files = parse(path)
    lines = []
    for fi in sorted(files, key=lambda x: x["name"]):
        if full:
            lines.append("%s\t%d\t%d\t0x%X\t0x%X\t%d" % (
                fi["name"], fi["size"], fi["packed"], fi["offset"], fi["hash"], fi["enc"]))
        else:
            lines.append("%s\t%d" % (fi["name"], fi["size"]))
    text = "\n".join(lines)
    if out:
        with open(out, "w", encoding="utf-8") as fo:
            fo.write(text + "\n")
        print("written: %s (%d files)" % (out, len(files)))
    else:
        print("%d files:" % len(files))
        print(text)


if __name__ == "__main__":
    main()
