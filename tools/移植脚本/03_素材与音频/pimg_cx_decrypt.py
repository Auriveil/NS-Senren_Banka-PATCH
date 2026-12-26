# -*- coding: utf-8 -*-
"""adult2.xp3 R18 CG pimg 提取 + Cx 解密集成：ev111a.pimg 端到端验证"""
import io, os, sys, struct, importlib.util
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

# 复用 senren_cx_decrypt 的解密逻辑
spec = importlib.util.spec_from_file_location('cx', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'senren_cx_decrypt.py'))
cx = importlib.util.module_from_spec(spec)
sys.modules['cx'] = cx
spec.loader.exec_module(cx)

# 复用 xp3 解析（import 需防止执行 main）
def read_u32le(data, off): return struct.unpack_from("<I", data, off)[0]
def read_i64le(data, off): return struct.unpack_from("<q", data, off)[0]
def read_u16le(data, off): return struct.unpack_from("<H", data, off)[0]

def parse_xp3_with_hash(path):
    """返回 {name: {offset,size,packed,enc,adlr}} 含 hash(adlr)"""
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
            import zlib
            packed_size = read_i64le(f.read(8), 0)
            header_size = read_i64le(f.read(8), 0)
            index_data = zlib.decompress(f.read(packed_size))
        hash_map = {}
        off = 0
        size = len(index_data)
        while off + 12 <= size:
            sig = read_u32le(index_data, off)
            entry_size = read_i64le(index_data, off + 4)
            off += 12
            if entry_size < 0 or off + entry_size > size: break
            entry_end = off + entry_size
            if (sig >> 24) == 0x3A:
                data_off = struct.unpack_from("<Q", index_data, off)[0]
                packed = read_u32le(index_data, off + 12)
                f.seek(data_off)
                blob = f.read(packed)
                try:
                    import zlib as z2
                    names = z2.decompress(blob)
                except Exception:
                    names = blob
                no = 0; nsize = len(names)
                while no + 12 <= nsize:
                    nsig = read_u32le(names, no)
                    nsz = read_i64le(names, no + 4)
                    no += 12
                    if nsz < 0 or no + nsz > nsize: break
                    nend = no + nsz
                    if no + 6 <= nend:
                        h = read_u32le(names, no)
                        nlen = read_u16le(names, no + 4)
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
                name = None
                unpacked = 0; packed = 0; is_enc = 0; seg_off = 0; adlr = 0
                while cur + 12 <= entry_end:
                    sec_sig = read_u32le(index_data, cur)
                    sec_size = read_i64le(index_data, cur + 4)
                    cur += 12
                    if sec_size < 0 or cur + sec_size > entry_end: break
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
                    files[real] = {"offset": seg_off, "size": unpacked, "packed": packed, "enc": is_enc, "adlr": adlr}
            off = entry_end
    return files

XP3 = r'<WORK_ROOT>\input\patches\adult2.xp3'
TARGET = 'ev111a.pimg'
OUT = r'<WORK_ROOT>\work\switch\pimg_test\ev111a_plain.pimg'

files = parse_xp3_with_hash(XP3)
key = None
for k in files:
    if k.replace('\\', '/') == TARGET:
        key = k; break
if key is None:
    raise KeyError('not found ' + TARGET)
info = files[key]
print('条目: %s enc=0x%X adlr(hash)=0x%08X packed=%d' % (key, info['enc'], info['adlr'], info['packed']))
with open(XP3, 'rb') as f:
    f.seek(info['offset'])
    raw = f.read(info['packed'])
print('密文头: %s' % raw[:16].hex(' '))
dec = cx.decrypt_entry(info['adlr'], raw)
print('明文头: %s' % dec[:16].hex(' '))
print('明文前 40 文本: %r' % dec[:40])
open(OUT, 'wb').write(dec)
print('已输出 %s (%d B)' % (OUT, len(dec)))
