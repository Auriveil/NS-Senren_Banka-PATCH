# -*- coding: utf-8 -*-
"""p40 宽容版 v2：PSB v3 → .ks（跳过异常数组元素，记录跳过点）
- 支持 0x9FEB 类变体数组（110/426/511 等 R18 原生 scn）
- 头部字段自适应修复：
  * 417 型：oEntries（0x24）字段污染 → 校正为 names 区结束点（0x69B）
  * 521 型：charset count（0x2D..0x2F）字段污染（0x584F→0x024F）→ 反向搜索真实边界后写回
"""
import sys, io, struct
sys.setrecursionlimit(20000)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = sys.stdout

if len(sys.argv) < 3:
    print('用法: python p40t_enhanced.py <input.scn> <output.ks>')
    sys.exit(1)
PATH = sys.argv[1]
OUTP = sys.argv[2]
D = bytearray(open(PATH, 'rb').read())
if D[:4] != b'PSB\x00':
    print('非 PSB: %r' % D[:8]); sys.exit(1)
ver = struct.unpack_from('<H', D, 4)[0]
if ver != 3:
    print('版本 %d（仅支持 v3）' % ver); sys.exit(1)
oEnc, oNames, oStrings, oStringsData, oChunkOff, oChunkLen, oChunkData, oEntries, chk = struct.unpack_from('<9I', D, 8)
# 头部变体：203/210 的 oNames 高字节为标志位（0xEC00002C → 0x2C），掩掉高 8 位
oEnc &= 0x00FFFFFF; oNames &= 0x00FFFFFF

class R:
    def __init__(self, pos): self.pos = pos
    def u1(self): v = D[self.pos]; self.pos += 1; return v
    def un(self, n):
        v = 0
        for j in range(n): v |= D[self.pos + j] << (8 * j)
        self.pos += n
        return v

def read_array(pos):
    tag = D[pos]
    cw = tag - 0x0C
    if cw < 1 or cw > 8: raise ValueError('bad array tag %02X' % tag)
    r = R(pos + 1)
    count = r.un(cw)
    et = r.u1()
    ew = et - 0x0C
    if count == 0:
        # 空数组宽容：et 可非法（110 变体省略/乱 et），返回空
        return [], r.pos
    if ew < 0 or ew > 8: raise ValueError('bad entry tag %02X' % et)
    return [r.un(ew) for _ in range(count)], r.pos

# ---- 头部自适应修复（417 oEntries 污染 / 521 charset count 污染）----
REPAIRS = []

def try_parse_names():
    """尝试标准解析 names 区（charset / namesData / nameIndexes）"""
    try:
        charset, p1 = read_array(oNames)
        namesData, p2 = read_array(p1)
        nameIndexes, p3 = read_array(p2)
        return charset, namesData, nameIndexes, p3
    except ValueError:
        return None

def find_array_head_backward(endpos):
    """从 endpos 往前找使数据区恰好结束于 endpos 的数组头，返回 (pos, count, ew)"""
    lo = max(oNames, endpos - 0x4000)
    for pos in range(lo, endpos):
        tag = D[pos]
        cw = tag - 0x0C
        if cw < 1 or cw > 8: continue
        if pos + 1 + cw + 1 > len(D): continue
        count = int.from_bytes(D[pos+1:pos+1+cw], 'little')
        if count <= 0 or count > 0xFFFF: continue
        et = D[pos + 1 + cw]
        ew = et - 0x0C
        if ew < 0 or ew > 8: continue
        if pos + 1 + cw + 1 + count * ew == endpos:
            return pos, count, ew
    return None

rep = try_parse_names()
if rep is None:
    # 521 型：charset count 污染 → 反向定位 namesData 头，反推 charset count
    ni = find_array_head_backward(oEntries)      # nameIndexes 头
    if ni:
        nd = find_array_head_backward(ni[0])     # namesData 头
        if nd:
            ndpos = nd[0]
            cw = D[oNames] - 0x0C
            if D[oNames] in (0x0C, 0x0D, 0x0E) and 1 <= cw <= 8:
                newcnt = (ndpos - oNames - 2 - cw) // 2
                if 0 < newcnt < 0xFFFF:
                    D[oNames+1:oNames+1+cw] = newcnt.to_bytes(cw, 'little')
                    REPAIRS.append('charset count @0x%X: 0x%X → 0x%X' % (oNames+1,
                                 int.from_bytes(D[oNames+1:oNames+1+cw], 'little'), newcnt))
                    rep = try_parse_names()
if rep is None:
    print('names 区解析失败（无法修复）: %s' % PATH); sys.exit(1)
charset, namesData, nameIndexes, p3 = rep
if D[oEntries] not in (0x20, 0x21) and D[p3] in (0x20, 0x21):
    # 417 型：oEntries 字段污染 → 校正为 names 区结束点
    REPAIRS.append('oEntries @0x24: 0x%X → 0x%X' % (oEntries, p3))
    oEntries = p3
for rinfo in REPAIRS:
    print('[repair] %s' % rinfo)
SKIPS = []
def decode_name(idx):
    c = namesData[idx]
    b = bytearray()
    guard = 0
    while c != 0:
        guard += 1
        if guard > len(namesData) or c >= len(namesData): raise ValueError('bad name')
        code = namesData[c]
        if code >= len(charset): raise ValueError('bad charset')
        delta = charset[code]
        if c < delta or c - delta > 0xFF: raise ValueError('bad byte')
        b.append(c - delta)
        c = code
    b.reverse()
    return b.decode('utf-8')
NAMES = []
for _ni, _i in enumerate(nameIndexes):
    try:
        NAMES.append(decode_name(_i))
    except Exception as _e:
        NAMES.append('<name%d>' % _ni)
        SKIPS.append((_ni, _i, 'badname:' + str(_e)[:60]))
soff, _ = read_array(oStrings)
def rz(pos):
    end = pos
    while D[end] != 0: end += 1
    return D[pos:end].decode('utf-8')
STRINGS = [rz(oStringsData + off) for off in soff]

def parse_value(pos, depth=0):
    if depth > 300:
        raise RuntimeError('depth>300 at pos %d' % pos)
    tag = D[pos]; pos += 1
    if tag in (0, 1): return (None, 'null')[tag], pos
    if tag == 2: return False, pos
    if tag == 3: return True, pos
    if 0x04 <= tag <= 0x0C:
        w = tag - 0x04
        raw = 0
        for j in range(w): raw |= D[pos + j] << (8 * j)
        pos += w
        if w and w < 8 and (raw & (1 << (w * 8 - 1))): raw |= (~0) << (w * 8)
        return raw, pos
    if 0x0D <= tag <= 0x14:
        vals, pos = read_array(pos - 1)
        return vals, pos
    if 0x15 <= tag <= 0x18:
        w = tag - 0x14
        idx = 0
        for j in range(w): idx |= D[pos + j] << (8 * j)
        pos += w
        return STRINGS[idx] if idx < len(STRINGS) else None, pos
    if 0x19 <= tag <= 0x1C or 0x22 <= tag <= 0x25:
        w = tag - (0x21 if tag >= 0x22 else 0x18)
        idx = 0
        for j in range(w): idx |= D[pos + j] << (8 * j)
        pos += w
        return ('<res%d>' % idx), pos
    if tag == 0x1D: return 0.0, pos
    if tag == 0x1E: return struct.unpack_from('<f', D, pos)[0], pos + 4
    if tag == 0x1F: return struct.unpack_from('<d', D, pos)[0], pos + 8
    if tag == 0x20:
        arr_start = pos - 1
        offsets, pos = read_array(pos)
        base = pos
        out = []
        for off in offsets:
            tgt = base + off
            if tgt >= len(D):
                SKIPS.append((arr_start, off, 'OOB'))
                out.append(None)
                continue
            try:
                v, _ = parse_value(tgt, depth + 1)
            except (ValueError, RuntimeError) as e:
                SKIPS.append((arr_start, off, str(e)[:70]))
                v = None
            out.append(v)
        return out, pos
    if tag == 0x21:
        nameIdx, pos = read_array(pos)
        offsets, pos = read_array(pos)
        base = pos
        out = {}
        for ni, off in zip(nameIdx, offsets):
            tgt = base + off
            if tgt >= len(D):
                SKIPS.append((pos, off, 'OOB'))
                out[NAMES[ni] if ni < len(NAMES) else '<n%d>' % ni] = None
                continue
            try:
                v, _ = parse_value(tgt, depth + 1)
            except (ValueError, RuntimeError) as e:
                SKIPS.append((pos, off, str(e)[:70]))
                v = None
            out[NAMES[ni] if ni < len(NAMES) else '<n%d>' % ni] = v
        return out, pos
    raise ValueError('unknown tag %02X' % tag)

root, _ = parse_value(oEntries)

def val_to_str(v):
    if v is None: return 'null'
    if v is True: return 'true'
    if v is False: return 'false'
    if isinstance(v, float): return str(round(v, 6))
    return str(v)

def fmt_param(v):
    if isinstance(v, dict):
        return ','.join('%s=%s' % (k, fmt_param(val)) for k, val in v.items() if val is not None and val != 'null')
    if isinstance(v, (list, tuple)):
        return ','.join(fmt_param(x) for x in v)
    return val_to_str(v)

def render_scene(sc, out):
    label = sc.get('label', '')
    out.append('*%s' % label.lstrip('*'))
    texts = sc.get('texts', [])
    lines = sc.get('lines', [])
    for ln in lines:
        if isinstance(ln, int):
            continue
        if isinstance(ln, list) and all(isinstance(x, str) for x in ln) and ln:
            tag = ln[0]
            args = ' '.join(fmt_param(x) for x in ln[1:])
            out.append('%s %s' % (tag, args) if args else tag)
            continue
        if isinstance(ln, list) and len(ln) >= 2 and isinstance(ln[0], int) and isinstance(ln[1], int):
            ti = ln[1]
            if ti < len(texts) and isinstance(texts[ti], list) and len(texts[ti]) >= 3:
                who, _, text = texts[ti][0], texts[ti][1], texts[ti][2]
                if len(texts[ti]) > 7 and isinstance(texts[ti][7], str) and texts[ti][7]:
                    text = texts[ti][7]
                elif len(texts[ti]) > 8 and isinstance(texts[ti][8], str) and texts[ti][8]:
                    text = texts[ti][8]
                varr = texts[ti][3] if len(texts[ti]) > 3 else None
                if isinstance(varr, list) and varr and isinstance(varr[0], dict):
                    vn = varr[0].get('voice')
                    if vn:
                        out.append('voice0 %s' % vn)
                if text and text != 'null':
                    out.append('\u0012【%s】：%s\u0012' % (who, text))
            continue
        if isinstance(ln, list) and ln:
            tag = ln[0]
            rest = ln[1:]
            args = ' '.join(fmt_param(x) for x in rest if x not in (None, 'null'))
            out.append('%s %s' % (tag, args) if args else tag)
            continue
        if isinstance(ln, str) and ln and ln != 'null':
            out.append(ln)
            continue

out = []
for sc in root['scenes']:
    render_scene(sc, out)

with open(OUTP, 'w', encoding='utf-8') as f:
    f.write('\n'.join(out))
print('OK: %s → %s（%d 行，跳过 %d 个异常元素）' % (PATH, OUTP, len(out), len(SKIPS)))
if SKIPS:
    uniq = {}
    for a, o, m in SKIPS:
        uniq.setdefault(a, [0, m])[0] += 1
    for a, (c, m) in sorted(uniq.items()):
        print('  数组@0x%X: %d 次跳过，例: %s' % (a, c, m[:80]))
