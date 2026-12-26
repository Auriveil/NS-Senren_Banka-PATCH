# -*- coding: utf-8 -*-
"""千恋万花 (Senren Banka) XP3 Cx 解密实现（转译自 GARbro KiriKiriCx.cs + Senren scheme）"""
import struct

MASK = 0x00000134
OFFSET = 0x00000736
PROLOG_ORDER = [1, 0, 2]
ODD_BRANCH_ORDER = [3, 1, 2, 4, 0, 5]
EVEN_BRANCH_ORDER = [7, 4, 3, 6, 2, 0, 1, 5]

def load_control_block(path):
    """从 senren_scheme.txt 提取 ControlBlock（1024 uints）"""
    data = open(path, 'rb').read().decode('utf-8', 'replace')
    for line in data.splitlines():
        if line.startswith('ControlBlock'):
            nums = line.split(':', 1)[1].strip().split(',')
            return [int(x) for x in nums]
    raise ValueError('ControlBlock not found')

import os as _os
_SCHEME = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), 'senren_scheme.txt')
if not _os.path.exists(_SCHEME):
    _SCHEME = _os.environ.get('SENREN_SCHEME', _SCHEME)
CONTROL_BLOCK = load_control_block(_SCHEME)

# 字节码枚举（与 C# 一致）
NOP, RETN, MOV_EDI_ARG, PUSH_EBX, POP_EBX, PUSH_ECX, POP_ECX = range(7)
MOV_EAX_EBX, MOV_EBX_EAX, MOV_ECX_EBX = 7, 8, 9
MOV_EAX_CONTROL_BLOCK, MOV_EAX_EDI, MOV_EAX_INDIRECT = 10, 11, 12
ADD_EAX_EBX, SUB_EAX_EBX, IMUL_EAX_EBX = 13, 14, 15
AND_ECX_0F, SHR_EBX_1, SHL_EAX_1, SHR_EAX_CL, SHL_EAX_CL = 16, 17, 18, 19, 20
OR_EAX_EBX, NOT_EAX, NEG_EAX, DEC_EAX, INC_EAX = 21, 22, 23, 24, 25
IMMED = 0x100
MOV_EAX_IMMED = IMMED + 1
AND_EBX_IMMED = IMMED + 2
AND_EAX_IMMED = IMMED + 3
XOR_EAX_IMMED = IMMED + 4
ADD_EAX_IMMED = IMMED + 5
SUB_EAX_IMMED = IMMED + 6

LENGTH_LIMIT = 0x80
U32 = 0xFFFFFFFF

class CxProgram:
    def __init__(self, seed):
        self.m_seed = seed & U32
        self.m_length = 0
        self.m_code = []
        self.m_control_block = CONTROL_BLOCK

    def get_random(self):
        seed = self.m_seed
        self.m_seed = (1103515245 * seed + 12345) & U32
        return (self.m_seed ^ ((seed << 16) & U32) ^ (seed >> 16)) & U32

    def emit(self, code, length=1):
        if self.m_length + length > LENGTH_LIMIT:
            return False
        self.m_length += length
        self.m_code.append(code)
        return True

    def emit_u32(self, x):
        if self.m_length + 4 > LENGTH_LIMIT:
            return False
        self.m_length += 4
        self.m_code.append(x & U32)
        return True

    def emit_nop(self, count):
        if self.m_length + count > LENGTH_LIMIT:
            return False
        self.m_length += count
        return True

    def emit_random(self):
        return self.emit_u32(self.get_random())

    def clear(self):
        self.m_length = 0
        self.m_code = []

    def execute(self, hash):
        eax = ebx = ecx = edi = 0
        stack = []
        immed = 0
        i = 0
        code = self.m_code
        while i < len(code):
            bc = code[i]
            immed = None
            if (bc & IMMED) == IMMED:
                if i + 1 >= len(code):
                    raise Exception('Incomplete IMMED')
                immed = code[i + 1]
                i += 2
            else:
                i += 1
            if bc == NOP:
                pass
            elif bc == MOV_EDI_ARG:
                edi = hash
            elif bc == PUSH_EBX:
                stack.append(ebx)
            elif bc == POP_EBX:
                ebx = stack.pop()
            elif bc == PUSH_ECX:
                stack.append(ecx)
            elif bc == POP_ECX:
                ecx = stack.pop()
            elif bc == MOV_EBX_EAX:
                ebx = eax
            elif bc == MOV_EAX_EDI:
                eax = edi
            elif bc == MOV_ECX_EBX:
                ecx = ebx
            elif bc == MOV_EAX_EBX:
                eax = ebx
            elif bc == AND_ECX_0F:
                ecx &= 0x0f
            elif bc == SHR_EBX_1:
                ebx = (ebx >> 1) & U32
            elif bc == SHL_EAX_1:
                eax = (eax << 1) & U32
            elif bc == SHR_EAX_CL:
                eax = (eax >> (ecx & 31)) & U32
            elif bc == SHL_EAX_CL:
                eax = (eax << (ecx & 31)) & U32
            elif bc == OR_EAX_EBX:
                eax = (eax | ebx) & U32
            elif bc == NOT_EAX:
                eax = (~eax) & U32
            elif bc == NEG_EAX:
                eax = (-eax) & U32
            elif bc == DEC_EAX:
                eax = (eax - 1) & U32
            elif bc == INC_EAX:
                eax = (eax + 1) & U32
            elif bc == ADD_EAX_EBX:
                eax = (eax + ebx) & U32
            elif bc == SUB_EAX_EBX:
                eax = (eax - ebx) & U32
            elif bc == IMUL_EAX_EBX:
                eax = (eax * ebx) & U32
            elif bc == ADD_EAX_IMMED:
                eax = (eax + immed) & U32
            elif bc == SUB_EAX_IMMED:
                eax = (eax - immed) & U32
            elif bc == AND_EBX_IMMED:
                ebx &= immed & U32
            elif bc == AND_EAX_IMMED:
                eax &= immed & U32
            elif bc == XOR_EAX_IMMED:
                eax ^= immed & U32
            elif bc == MOV_EAX_IMMED:
                eax = immed
            elif bc == MOV_EAX_INDIRECT:
                if eax >= len(self.m_control_block):
                    raise Exception('Index out of bounds')
                eax = (~self.m_control_block[eax]) & U32
            elif bc == RETN:
                if stack:
                    raise Exception('Imbalanced stack')
                return eax & U32
            else:
                raise Exception('Invalid bytecode %d' % bc)
        raise Exception('Program without RETN')


def emit_prolog(p, order, r):
    """r: 已消耗随机数的可调用对象列表（闭包内 get_random 需要递增）"""
    return order

def build_program(seed):
    """生成 CxProgram（stage 5..1 尝试；失败 Clear 后保留 LCG 状态，与 C# 一致）"""
    p = CxProgram(seed)
    for stage in range(5, 0, -1):
        if emit_code(p, stage):
            return p
        p.clear()
    raise Exception('Overly large CxEncryption bytecode')


def emit_code(p, stage):
    if not p.emit_nop(5):
        return False
    if not p.emit(MOV_EDI_ARG, 4):
        return False
    if not emit_body(p, stage):
        return False
    if not p.emit_nop(5):
        return False
    if not p.emit(RETN):
        return False
    return True


def emit_body(p, stage):
    if stage == 1:
        return emit_prolog(p)
    if not p.emit(PUSH_EBX):
        return False
    if (p.get_random() & 1) != 0:
        if not emit_body(p, stage - 1):
            return False
    else:
        if not emit_body2(p, stage - 1):
            return False
    if not p.emit(MOV_EBX_EAX, 2):
        return False
    if (p.get_random() & 1) != 0:
        if not emit_body(p, stage - 1):
            return False
    else:
        if not emit_body2(p, stage - 1):
            return False
    if not emit_odd_branch(p):
        return False
    return p.emit(POP_EBX)


def emit_body2(p, stage):
    if stage == 1:
        return emit_prolog(p)
    if (p.get_random() & 1) != 0:
        rc = emit_body(p, stage - 1)
    else:
        rc = emit_body2(p, stage - 1)
    if not rc:
        return False
    return emit_even_branch(p)


def emit_prolog(p):
    order = PROLOG_ORDER[p.get_random() % 3]
    if order == 2:
        return (p.emit_nop(5) and p.emit(MOV_EAX_IMMED, 2)
                and p.emit_u32(p.get_random() & 0x3ff)
                and p.emit(MOV_EAX_INDIRECT, 0))
    elif order == 1:
        return p.emit(MOV_EAX_EDI, 2)
    else:
        return p.emit(MOV_EAX_IMMED) and p.emit_random()


def emit_even_branch(p):
    order = EVEN_BRANCH_ORDER[p.get_random() & 7]
    if order == 0:
        return p.emit(NOT_EAX, 2)
    elif order == 1:
        return p.emit(DEC_EAX)
    elif order == 2:
        return p.emit(NEG_EAX, 2)
    elif order == 3:
        return p.emit(INC_EAX)
    elif order == 4:
        return (p.emit_nop(5) and p.emit(AND_EAX_IMMED)
                and p.emit_u32(0x3ff) and p.emit(MOV_EAX_INDIRECT, 3))
    elif order == 5:
        return (p.emit(PUSH_EBX) and p.emit(MOV_EBX_EAX, 2)
                and p.emit(AND_EBX_IMMED, 2) and p.emit_u32(0xaaaaaaaa)
                and p.emit(AND_EAX_IMMED) and p.emit_u32(0x55555555)
                and p.emit(SHR_EBX_1, 2) and p.emit(SHL_EAX_1, 2)
                and p.emit(OR_EAX_EBX, 2) and p.emit(POP_EBX))
    elif order == 6:
        return p.emit(XOR_EAX_IMMED) and p.emit_random()
    else:
        if (p.get_random() & 1) != 0:
            rc = p.emit(ADD_EAX_IMMED)
        else:
            rc = p.emit(SUB_EAX_IMMED)
        return rc and p.emit_random()


def emit_odd_branch(p):
    order = ODD_BRANCH_ORDER[p.get_random() % 6]
    if order == 0:
        return (p.emit(PUSH_ECX) and p.emit(MOV_ECX_EBX, 2)
                and p.emit(AND_ECX_0F, 3) and p.emit(SHR_EAX_CL, 2)
                and p.emit(POP_ECX))
    elif order == 1:
        return (p.emit(PUSH_ECX) and p.emit(MOV_ECX_EBX, 2)
                and p.emit(AND_ECX_0F, 3) and p.emit(SHL_EAX_CL, 2)
                and p.emit(POP_ECX))
    elif order == 2:
        return p.emit(ADD_EAX_EBX, 2)
    elif order == 3:
        return p.emit(NEG_EAX, 2) and p.emit(ADD_EAX_EBX, 2)
    elif order == 4:
        return p.emit(IMUL_EAX_EBX, 3)
    else:
        return p.emit(SUB_EAX_EBX, 2)


_program_cache = {}

def execute_xcode(hash):
    """按 GARbro ExecuteXCode 语义返回 (ret1, ret2) 元组。
    ret1 = Execute(hash>>7)，ret2 = Execute(~(hash>>7))。
    key1/key2 取自 ret2，key3 及位置异或值取自 ret1。"""
    seed = hash & 0x7f
    if seed not in _program_cache:
        _program_cache[seed] = build_program(seed)
    program = _program_cache[seed]
    hash = (hash >> 7) & U32
    ret1 = program.execute(hash)
    ret2 = program.execute((~hash) & U32)
    return ret1 & U32, ret2 & U32


def decode(key, offset, data):
    """对 data（从 offset 开始）执行 Decode（GARbro KiriKiriCx.Decode 逐行对照）"""
    ret1, ret2 = execute_xcode(key)
    key1 = (ret2 >> 16) & 0xffff
    key2 = ret2 & 0xffff
    key3 = ret1 & 0xff
    if key1 == key2:
        key2 = (key2 + 1) & 0xffff
    if key3 == 0:
        key3 = 1
    n = len(data)
    out = bytearray(data)
    if key2 >= offset and key2 < offset + n:
        out[key2 - offset] ^= (ret1 >> 16) & 0xff
    if key1 >= offset and key1 < offset + n:
        out[key1 - offset] ^= (ret1 >> 8) & 0xff
    for i in range(n):
        out[i] ^= key3
    return bytes(out)


def decrypt_entry(hash, data):
    """解密整个文件数据（offset 从 0 开始）"""
    key = hash & U32
    base_offset = (hash & MASK) + OFFSET
    out = bytearray(data)
    n = len(data)
    pos = 0
    offset = 0
    if offset < base_offset:
        base_length = min(base_offset - offset, n)
        if base_length > 0:
            part = bytes(out[pos:pos + base_length])
            dec = decode(key, offset, part)
            out[pos:pos + base_length] = dec
            offset += base_length
            pos += base_length
    if pos < n:
        key = ((key >> 16) ^ key) & U32
        part = bytes(out[pos:])
        dec = decode(key, offset, part)
        out[pos:] = dec
    return bytes(out)


if __name__ == '__main__':
    import sys
    # 测试：解 PC Config.tjs（已 zlib 解压的密文）
    path = sys.argv[1] if len(sys.argv) > 1 else 'config.tjs'
    hash = int(sys.argv[2], 16) if len(sys.argv) > 2 else 0xA16AD232
    data = open(path, 'rb').read()
    dec = decrypt_entry(hash, data)
    print('head:', ' '.join('%02X' % b for b in dec[:16]))
    print('head text:', repr(dec[:60]))
