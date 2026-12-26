# -*- coding: utf-8 -*-
"""教材配套检查：check_handbook_rules.py

用法：
    python check_handbook_rules.py                  # 扫 新版BS5\scripts 全量
    python check_handbook_rules.py 110              # 只扫 文件名以 110 开头的书
    python check_handbook_rules.py --dir <目录>
    python check_handbook_rules.py --json <输出.json>

检查项（对应《BS5书写指导手册》第 4/8/11 章）：
  HR01 SPLIT_EXEC    : execute -> 1 条命令 -> execute（中间无台词/选择行），即"叠两次 execute"。
  HR01B EXEC_EXEC    : 两个 execute 紧挨（中间无任何命令）。
  HR02 COM_HEAD_CLEAR: <...>com: 标签后、首句台词之前出现 erase 或 scene/.scene（com 头清场）。
  HR03 CUT_Y_SPRITE  : 含 cut_y_sprite 的 @ShowCutin 行清单（需逐场对照 KS 判定去/留）。
  HR04 JUMP_NO_COLON  : 本地标签 jump 缺冒号（卡死）。
  HR05 COM_HEAD_SPRITE: com 头写 spriteN（判合法重开 or 写死某分支）。
  HR06 PRESELECT_CLEAR: select 行前（上一句台词之后）出现无依据的
                        @CloseArchive / 立绘或 CG erase / scene 换景（会清掉选项前 CG）。
  HR07 END_RESIDUE    : 场景/分支结束处立绘残留：
                        ① @CloseArchive 时 sprite0 仍显示同一归档且未被随后替换；
                        ② @OpenTitleMenu 前 bustshot / sprite0 / 辅助槽未清理；
                        ③ EOF 前 sprite0 / 辅助槽仍活动。
  INFO WAITFALSE     : execute WAIT:False 计数（只统计，不判错）。

注意：本工具只读，不改任何 .bs5；命中项是"需人工核对/返修"的清单，不是自动结论。
"""
import os
import re
import sys
import io
import json

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

DEFAULT_DIR = r'<PROJECT_ROOT>/新版BS5/scripts'

EXEC_RE = re.compile(r'^execute(\s+WAIT\s*:\s*\w+)?\s*$')
LABEL_RE = re.compile(r'^[^\s:]+(?::\d+)?:$')
COM_LABEL_RE = re.compile(r'^[^\s:]*com(?::\d+)?:$', re.I)


def is_text(s):
    return s.startswith('\u2402') or s.startswith('\u2405')


def is_cmd(s):
    return (not is_text(s)) and (not LABEL_RE.match(s)) and (not s.startswith('if ')) \
        and s not in ('else', 'endif') and ('=' not in s.split(' ')[0])


def check_file(path):
    raw = open(path, encoding='utf-8-sig', errors='replace').read()
    L = [x.rstrip('\r\n') for x in raw.split('\n')]
    n = len(L)
    S = [x.strip() for x in L]
    res = {'file': os.path.basename(path), 'hr01': [], 'hr01b': [], 'hr02': [], 'hr03': [], 'hr04': [], 'hr05': [], 'hr06': [], 'hr07': [], 'waitfalse': 0}
    LABELS = set(S[i][:-1] for i in range(n) if LABEL_RE.match(S[i]) and not is_text(S[i]))

    # HR04 jump 本地标签缺冒号
    for i in range(n):
        m = re.match(r'^jump\s+(\S+)', S[i])
        if not m:
            continue
        tgt = m.group(1)
        if tgt.startswith(':'):
            continue
        if tgt in LABELS or tgt.rstrip(':') in LABELS:
            res['hr04'].append({'line': i + 1, 'text': S[i][:80]})

    def nxt(i):
        j = i + 1
        while j < n and S[j] == '':
            j += 1
        return j

    # HR01 / HR01B
    for i in range(n):
        if not EXEC_RE.match(S[i]):
            continue
        if 'WAIT' in S[i] and 'False' in S[i]:
            res['waitfalse'] += 1
        j = nxt(i)
        if j >= n:
            continue
        if EXEC_RE.match(S[j]):
            res['hr01b'].append({'line': i + 1, 'next': j + 1})
            continue
        if is_cmd(S[j]):
            k = nxt(j)
            if k < n and EXEC_RE.match(S[k]):
                res['hr01'].append({'line': i + 1, 'mid_line': j + 1, 'mid': S[j][:120], 'line2': k + 1})

    # HR02 com head
    for i in range(n):
        if not COM_LABEL_RE.match(S[i]):
            continue
        # 取 com 后到首个台词/选择行(或最多 12 个非空行)之前的内容
        seg = []
        j = i + 1
        while j < n and len(seg) < 12:
            if S[j] == '':
                j += 1
                continue
            if is_text(S[j]):
                break
            seg.append((j + 1, S[j]))
            j += 1
        hits = [(ln, t) for (ln, t) in seg
                if ('erase' in t) or re.match(r'^\.?scene\s', t)]
        if hits:
            res['hr02'].append({'label_line': i + 1, 'label': S[i], 'lines': hits})
        # HR05 com 头写 spriteN（固定 CG 帧 / change / 重开，需人工判：合法重开 or 写死某分支）
        sh = [(ln, t) for (ln, t) in seg if re.match(r'^\.?sprite[0-9]', t)]
        if sh:
            res['hr05'].append({'label_line': i + 1, 'label': S[i], 'lines': sh})

    # HR03 cut_y_sprite
    cur_label = ''
    for i in range(n):
        if LABEL_RE.match(S[i]):
            cur_label = S[i]
        if 'cut_y_sprite' in S[i]:
            ctx = [S[k][:110] for k in range(max(0, i - 2), min(n, i + 3))]
            res['hr03'].append({'line': i + 1, 'label': cur_label, 'text': S[i][:140], 'ctx': ctx})

    # HR06 select 前无依据清场（上一句台词之后、选择行之前）
    CLEAN_RE = re.compile(r'^\.?(?:sprite\d+|bustshot\d+)\s+erase\b|^@CloseArchive\b|^\.?scene\s|^@ClearScreen\b')
    for i in range(n):
        if not S[i].startswith('\u2405select'):
            continue
        j = i - 1
        while j >= 0 and not (S[j].startswith('\u2402') or S[j].startswith('\u2405')):
            j -= 1
        win = [(k + 1, S[k][:110]) for k in range(j + 1, i) if S[k] and CLEAN_RE.match(S[k])]
        if win:
            res['hr06'].append({'select_line': i + 1, 'lines': win})

    # HR07 场景/分支/结局处的立绘残留
    active = {}
    for i in range(n):
        s = S[i]
        m = re.match(r'^\.?(sprite\d+|bustshot\d+)\s+erase\b', s)
        if m:
            active.pop(m.group(1), None)
            continue
        m = re.match(r'^\.?(sprite\d+|bustshot\d+)\s+(?:change\s+)?(\S+)', s)
        if m and not s.startswith('@'):
            slot, tok = m.group(1), m.group(2)
            if slot.startswith('bustshot') or slot.startswith('sprite'):
                cur = active.get(slot, {})
                order = cur.get('order', 100 if slot == 'sprite0' else 0)
                mo = re.search(r'\bORDER:(-?\d+)', s)
                if mo:
                    order = int(mo.group(1))
                active[slot] = {'file': tok[:40], 'order': order, 'line': i + 1}
            continue
        m = re.match(r'^@CloseArchive\s+(\S+)', s)
        if m:
            arch = m.group(1)
            a = active.get('sprite0')
            if a and a['order'] >= 0:
                base = a['file'].split('/')[0].split('+')[0]
                replaced = any(re.match(r'^\.?sprite0\s+', S[k]) for k in range(i + 1, min(n, i + 12)))
                if base == arch and not replaced:
                    res['hr07'].append({'line': i + 1, 'what': 'CloseArchive %s 时 sprite0 仍显示 %s(L%d)' % (arch, a['file'], a['line'])})
        if '@OpenTitleMenu' in s:
            bad = sorted(k for k, v in active.items() if k.startswith('bustshot') or v['order'] >= 0)
            if bad:
                res['hr07'].append({'line': i + 1, 'what': 'OpenTitleMenu 前未清理: ' + ', '.join('%s(L%d)' % (k, active[k]['line']) for k in bad)})
    ended_title = any('@OpenTitleMenu' in S[k] for k in range(max(0, n - 10), n))
    if not ended_title:
        bad = sorted(k for k, v in active.items() if k.startswith('sprite') and v['order'] >= 0)
        if bad:
            res['hr07'].append({'line': n, 'what': 'EOF 前未清理: ' + ', '.join('%s(L%d)' % (k, active[k]['line']) for k in bad)})

    return res


def main():
    args = sys.argv[1:]
    d = DEFAULT_DIR
    key = None
    out_json = None
    i = 0
    while i < len(args):
        if args[i] == '--dir' and i + 1 < len(args):
            d = args[i + 1]
            i += 2
        elif args[i] == '--json' and i + 1 < len(args):
            out_json = args[i + 1]
            i += 2
        else:
            key = args[i]
            i += 1

    files = sorted(f for f in os.listdir(d) if f.endswith('.bs5') and (key is None or f.startswith(key)))
    allres = []
    tot = {'hr01': 0, 'hr01b': 0, 'hr02': 0, 'hr03': 0, 'hr04': 0, 'hr05': 0, 'hr06': 0, 'hr07': 0, 'waitfalse': 0}
    files_hit = {'hr01': 0, 'hr02': 0, 'hr03': 0, 'hr04': 0, 'hr05': 0, 'hr06': 0, 'hr07': 0}
    for f in files:
        r = check_file(os.path.join(d, f))
        allres.append(r)
        for k in ('hr01', 'hr01b', 'hr02', 'hr03', 'hr04', 'hr05', 'hr06', 'hr07'):
            tot[k] += len(r[k])
            if k in files_hit and r[k]:
                files_hit[k] += 1
        tot['waitfalse'] += r['waitfalse']

    print('== check_handbook_rules  dir=%s  files=%d ==' % (d, len(files)))
    print('HR01 SPLIT_EXEC     : %d 处 / %d 本' % (tot['hr01'], files_hit['hr01']))
    print('HR01B EXEC_EXEC     : %d 处' % tot['hr01b'])
    print('HR02 COM_HEAD_CLEAR : %d 处 / %d 本' % (tot['hr02'], files_hit['hr02']))
    print('HR03 CUT_Y_SPRITE   : %d 行 / %d 本（逐场对 KS 判定去留）' % (tot['hr03'], files_hit['hr03']))
    print('HR04 JUMP_NO_COLON  : %d 处 / %d 本（本地标签 jump 缺冒号→卡死）' % (tot['hr04'], files_hit['hr04']))
    print('HR05 COM_HEAD_SPRITE: %d 处 / %d 本（com 头写 spriteN：判合法重开 or 写死某分支）' % (tot['hr05'], files_hit['hr05']))
    print('HR06 PRESELECT_CLEAR: %d 处 / %d 本（select 前清场：应让 CG/场景自然延续）' % (tot['hr06'], files_hit['hr06']))
    print('HR07 END_RESIDUE    : %d 处 / %d 本（Close/结局处立绘/CG 未擦除）' % (tot['hr07'], files_hit['hr07']))
    print('INFO execute WAIT:False : %d' % tot['waitfalse'])
    print()
    for r in allres:
        if r['hr01'] or r['hr01b'] or r['hr02'] or r['hr03'] or r['hr04'] or r['hr05'] or r['hr06'] or r['hr07']:
            print('---', r['file'])
            for h in r['hr01']:
                print('  [HR01] L%d execute -> L%d `%s` -> L%d execute' % (h['line'], h['mid_line'], h['mid'], h['line2']))
            for h in r['hr01b']:
                print('  [HR01B] L%d execute 紧挨 L%d execute' % (h['line'], h['next']))
            for h in r['hr02']:
                print('  [HR02] L%d `%s` 后清场: %s' % (h['label_line'], h['label'], '; '.join('L%d %s' % x for x in h['lines'])[:220]))
            for h in r['hr03']:
                print('  [HR03] L%d [%s] %s' % (h['line'], h['label'], h['text']))
            for h in r['hr04']:
                print('  [HR04] L%d jump 缺冒号: %s' % (h['line'], h['text']))
            for h in r['hr05']:
                print('  [HR05] L%d `%s` 头写 sprite: %s' % (h['label_line'], h['label'], '; '.join('L%d %s' % x for x in h['lines'])[:220]))
            for h in r['hr06']:
                print('  [HR06] L%d select 前清场: %s' % (h['select_line'], '; '.join('L%d %s' % x for x in h['lines'])[:240]))
            for h in r['hr07']:
                print('  [HR07] L%d %s' % (h['line'], h['what']))
    if out_json:
        with open(out_json, 'w', encoding='utf-8') as fp:
            json.dump({'dir': d, 'totals': tot, 'files': allres}, fp, ensure_ascii=False, indent=1)
        print('\njson ->', out_json)


if __name__ == '__main__':
    main()