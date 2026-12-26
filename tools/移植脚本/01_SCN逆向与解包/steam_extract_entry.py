# -*- coding: utf-8 -*-
"""柚子社加密 XP3 完整提取：sen名字表 + adlr + Cx解密 + zlib解压"""
import struct, zlib, sys, os, hashlib

sys.path.insert(0, os.path.dirname(__file__))
import xp3_extract as X
from senren_cx_decrypt import decrypt_entry

def parse_full(xp3):
    """返回 {real_name: {offset, packed, size, adlr, comp}}"""
    with open(xp3, 'rb') as f:
        head = f.read(0x40)
        dir_offset = X.read_i64le(head, 0x0B)
        f.seek(dir_offset)
        first4 = f.read(4)
        if first4 == b'\x80\x00\x00\x00':
            f.read(5)
            dir_offset = X.read_i64le(f.read(8), 0)
        f.seek(dir_offset)
        htype = f.read(1)[0]
        if htype == 0:
            header_size = X.read_i64le(f.read(8), 0)
            index_data = f.read(header_size)
        else:
            packed_size = X.read_i64le(f.read(8), 0)
            header_size = X.read_i64le(f.read(8), 0)
            index_data = zlib.decompress(f.read(packed_size))

        # sen: 名字表
        hash_map = {}
        off = 0
        size = len(index_data)
        while off + 12 <= size:
            sig = X.read_u32le(index_data, off)
            entry_size = X.read_i64le(index_data, off + 4)
            off += 12
            if entry_size < 0 or off + entry_size > size:
                break
            entry_end = off + entry_size
            if (sig >> 24) == 0x3A:
                data_off = struct.unpack_from('<Q', index_data, off)[0]
                packed = X.read_u32le(index_data, off + 12)
                f.seek(data_off)
                blob = f.read(packed)
                try:
                    names = zlib.decompress(blob)
                except Exception:
                    names = blob
                no = 0
                nsize = len(names)
                while no + 12 <= nsize:
                    nsig = X.read_u32le(names, no)
                    nsz = X.read_i64le(names, no + 4)
                    no += 12
                    if nsz < 0 or no + nsz > nsize:
                        break
                    nend = no + nsz
                    if no + 6 <= nend:
                        h = X.read_u32le(names, no)
                        nlen = X.read_u16le(names, no + 4)
                        if no + 6 + nlen * 2 <= nend:
                            nm = names[no + 6: no + 6 + nlen * 2].decode('utf-16-le', 'replace')
                            hash_map[h] = nm
                    no = nend
            off = entry_end

        # File 条目
        files = {}
        off = 0
        while off + 12 <= size:
            sig = X.read_u32le(index_data, off)
            entry_size = X.read_i64le(index_data, off + 4)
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
                comp = 0
                while cur + 12 <= entry_end:
                    sec_sig = X.read_u32le(index_data, cur)
                    sec_size = X.read_i64le(index_data, cur + 4)
                    cur += 12
                    if sec_size < 0 or cur + sec_size > entry_end:
                        break
                    sec_end = cur + sec_size
                    if sec_sig == 0x6F666E69 and cur + 22 <= sec_end:
                        is_enc = X.read_u32le(index_data, cur)
                        unpacked = struct.unpack_from('<Q', index_data, cur + 4)[0]
                        packed = struct.unpack_from('<Q', index_data, cur + 12)[0]
                        nlen = X.read_u16le(index_data, cur + 20)
                        if cur + 22 + nlen * 2 <= sec_end:
                            name = index_data[cur + 22: cur + 22 + nlen * 2].decode('utf-16-le', 'replace')
                    elif sec_sig == 0x6D676573:
                        cnt = sec_size // 0x1C
                        if cnt > 0 and cur + 0x1C <= sec_end:
                            seg_off = struct.unpack_from('<Q', index_data, cur + 4)[0]
                            comp = struct.unpack_from('<i', index_data, cur)[0]
                    elif sec_sig == 0x726C6461 and sec_size >= 4:
                        adlr = X.read_u32le(index_data, cur)
                    cur = sec_end
                if name:
                    real = hash_map.get(adlr) or name
                    files[real] = {'offset': seg_off, 'size': unpacked, 'packed': packed, 'enc': is_enc, 'adlr': adlr, 'comp': comp}
            off = entry_end
    return files

def extract_full(xp3, target, outpath):
    files = parse_full(xp3)
    t2 = target.replace('\\', '/')
    key = None
    for k in files:
        if k.replace('\\', '/') == t2:
            key = k
            break
    if key is None:
        print('NOT FOUND:', target)
        return None
    info = files[key]
    with open(xp3, 'rb') as f:
        f.seek(info['offset'])
        raw = f.read(info['packed'])
    print('target:', key, 'packed=%d size=%d enc=0x%X adlr=0x%08X comp=%d' % (
        info['packed'], info['size'], info['enc'], info['adlr'], info['comp']))
    # 解密链：Cx 解密 → zlib 解压（GARbro: Xp3Stream 先 zlib 后 Cx？实测两向试）
    dec = decrypt_entry(info['adlr'], raw)
    print('dec head:', ' '.join('%02X' % b for b in dec[:16]))
    # 尝试 zlib
    try:
        plain = zlib.decompress(dec)
        print('zlib after Cx OK: %d -> %d' % (len(dec), len(plain)))
        print('plain head:', ' '.join('%02X' % b for b in plain[:16]))
        print('plain text:', repr(plain[:80]))
        with open(outpath, 'wb') as fo:
            fo.write(plain)
        return plain
    except Exception as e:
        print('zlib after Cx fail:', e)
        # PSB 无需 zlib（comp=0），dec 即最终产物
        plain = dec
        with open(outpath, 'wb') as fo:
            fo.write(dec)
        return dec

if __name__ == '__main__':
    xp3 = sys.argv[1]
    target = sys.argv[2]
    out = sys.argv[3]
    extract_full(xp3, target, out)
