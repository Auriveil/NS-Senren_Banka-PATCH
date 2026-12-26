# -*- coding: utf-8 -*-
"""教材（BS5书写指导手册 v1）机械规则全量审计（只读，不改文件）。
用法: python audit_handbook_full.py [--json out.json]
输出每本命中的 G1-G7 / R 规则候选行，供逐本人工/子 agent 复核。
"""
import os, re, sys, io, json, glob
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

BASE = r'<PROJECT_ROOT>/新版BS5/scripts'
OFFICIAL = r'<PROJECT_ROOT>/switch代码'


def parse(fn):
    p = os.path.join(BASE, fn)
    txt = open(p, encoding='utf-8-sig', errors='replace').read()
    return txt.replace('\r\n', '\n').split('\n')


def audit(fn):
    L = parse(fn)
    res = {k: [] for k in ['G1_change_inactive', 'G1_base_switch_change', 'G2_close_unpaired',
                           'G2_close_without_erase', 'G2_open_unclosed', 'G4_aux_unclean',
                           'G4_cg_on_aux', 'G5_white_then_black', 'G6_voice_not_followed_by_text',
                           'G6_text_no_voice_ok', 'G7_jump_missing', 'G7_branch_no_exit',
                           'H_cutin_unpaired', 'I_scene_with_sprite_active', 'I_scene_double',
                           'K_select_bad', 'L_empty_execute', 'N_misc']}
    labels = []
    for i, ln in enumerate(L):
        s = ln.strip()
        if s and not s.startswith('.') and not s.startswith('@') and '\u2402' not in s and '\u2405' not in s and re.match(r'^[^\s:]+:{1,2}$', s):
            labels.append((s.rstrip(':'), i + 1))
    label_set = set(x[0] for x in labels)

    active = {}          # sprite slot -> {'layer','arc','all'}
    arcs = []
    depth = 0
    cutin = []           # list of (line, text)
    cuts = []            # cutin visible layers
    last_cmd_was_text = False
    pending_cmd = False
    prev_scene = None
    in_if = []           # stack of (line, cond)
    for i, ln in enumerate(L):
        no = i + 1
        s = ln.strip()
        if not s:
            continue
        if s.startswith('\u2402'):
            # text line
            last_cmd_was_text = True
            pending_cmd = False
            continue
        if s.startswith('\u2405'):
            # select line: count options in 4 langs
            parts = s.split('\u2405')
            counts = []
            for seg in parts[1:]:
                if seg.strip():
                    counts.append(len(re.findall(r'(?:^|\s)(\d+)\s*[:：]', seg)))
            if len(parts) != 5:
                res['K_select_bad'].append((no, 'select 字段数=%d' % (len(parts) - 1)))
            elif len(set(counts)) > 1:
                res['K_select_bad'].append((no, 'select 各语选项数不一致 %s' % counts))
            last_cmd_was_text = True
            pending_cmd = False
            continue
        if s.startswith('if ') or s.startswith('elsif '):
            if s.startswith('if '):
                depth += 1
                in_if.append(no)
            continue
        if s == 'else':
            continue
        if s.startswith('endif'):
            depth -= 1
            if in_if:
                in_if.pop()
            continue
        if s.startswith('label ') or s.endswith(':'):
            pass
        # jump
        if s.startswith('jump '):
            tgt = s.split()[1]
            if not tgt.startswith(':'):
                if not tgt.endswith('.ks') and not tgt.startswith('main'):
                    res['G7_jump_missing'].append((no, 'jump 无冒号 ' + tgt))
            else:
                t = tgt[1:]
                if t not in label_set and not t.startswith('main'):
                    res['G7_jump_missing'].append((no, 'jump 标签不存在 ' + tgt))
            pending_cmd = False
            continue
        # archive
        if s.startswith('@OpenArchive'):
            arcs.append((s.split()[-1], no))
            continue
        if s.startswith('@CloseArchive'):
            m = s.split()[-1]
            hit = None
            for k in range(len(arcs) - 1, -1, -1):
                if arcs[k][0] == m:
                    hit = k
                    break
            if hit is None:
                res['G2_close_unpaired'].append((no, 'Close %s 无对应 Open' % m))
            else:
                arcs.pop(hit)
            if 'sprite0' in active and active['sprite0']:
                res['G2_close_without_erase'].append((no, 'Close %s 时 sprite0 仍活动 %s' % (m, active['sprite0'].get('layer'))))
            continue
        # cutin
        if s.startswith('@ShowCutin') or s.startswith('@ScrollCutin') or s.startswith('@RestoreCutin'):
            cutin.append((no, s[:90]))
            continue
        if s.startswith('@HideCutin') or s.startswith('@DeleteCutin'):
            if cutin:
                cutin.pop()
            else:
                res['H_cutin_unpaired'].append((no, '多出的 ' + s[:40]))
            continue
        # sprite
        ms = re.match(r'^\.?(sprite(\d+))\s+(.*)$', s)
        if ms:
            slot = ms.group(1)
            nn = int(ms.group(2))
            rest = ms.group(3).strip()
            toks = rest.split()
            if not toks:
                continue
            if toks[0] == 'erase':
                active[slot] = None
                pending_cmd = True
                continue
            is_change = toks[0] == 'change'
            tok = toks[1] if is_change else toks[0]
            base = tok.split('>')[0].split('+')[0]
            layer = base.split('/')[0]
            if is_change:
                cur = active.get(slot)
                if not cur:
                    res['G1_change_inactive'].append((no, '%s change 时槽非活动' % slot))
                else:
                    if cur.get('layer') != layer:
                        res['G1_base_switch_change'].append((no, '%s change 换基底 %s→%s' % (slot, cur.get('layer'), layer)))
                if nn not in (0, 2):
                    res['N_misc'].append((no, '%s change 但槽非0/2' % slot))
            else:
                active[slot] = {'layer': layer, 'arc': base.split('/')[0]}
            if nn >= 1 and layer.startswith('ev'):
                res['G4_cg_on_aux'].append((no, '%s 放 CG %s' % (slot, layer)))
            continue
        # scene
        msc = re.match(r'^\.?(scene)\s+(\S+)', s)
        if msc:
            sc = msc.group(2)
            if sc == '画面_白' and prev_scene == '画面_黒':
                res['G5_white_then_black'].append((no, 'scene 白 紧跟 黑'))
            prev_scene = sc
            if 'sprite0' in active and active['sprite0']:
                res['I_scene_with_sprite_active'].append((no, 'scene %s 时 sprite0 仍活动 %s' % (sc, active['sprite0'].get('layer'))))
            pending_cmd = True
            continue
        # execute
        if s.startswith('execute'):
            if not pending_cmd:
                res['L_empty_execute'].append((no, 'execute 前无新入队命令'))
            pending_cmd = False
            last_cmd_was_text = False
            continue
        # voice
        if s.startswith('voice'):
            # find next non-empty line
            j = i + 1
            while j < len(L) and not L[j].strip():
                j += 1
            nxt = L[j].strip() if j < len(L) else ''
            if not nxt.startswith('\u2402'):
                res['G6_voice_not_followed_by_text'].append((no, s[:50] + ' 下一行: ' + nxt[:30]))
            continue
        # other command
        if s.startswith('@') or s.startswith('.') or re.match(r'^[a-z]', s):
            pending_cmd = True
            continue

    if depth != 0:
        res['N_misc'].append((0, 'if/endif 不配平 depth=%d' % depth))
    if arcs:
        res['G2_open_unclosed'].append((0, '未关闭归档: ' + ','.join(a for a, _ in arcs)))
    for slot, v in active.items():
        if v and slot != 'sprite0':
            res['G4_aux_unclean'].append((len(L), '%s 末尾仍活动 %s' % (slot, v.get('layer'))))
    if active.get('sprite0'):
        res['N_misc'].append((len(L), 'EOF sprite0 仍活动 %s' % active['sprite0'].get('layer')))
    if cutin:
        res['H_cutin_unpaired'].append((len(L), 'EOF 仍有 %d 个 cutin 未藏' % len(cutin)))
    # branch exit check: for each label region, if inside no jump before next label => flag only if region contains select/if jump routing
    for idx, (lab, lno) in enumerate(labels):
        end = labels[idx + 1][1] - 1 if idx + 1 < len(labels) else len(L)
        body = [x.strip() for x in L[lno:end] if x.strip()]
        if any(x.startswith('jump ') for x in body):
            continue
        if any(k in lab for k in ('_A', '_B', '_C')) and body:
            # only info if no jump at end
            pass
    return {k: v for k, v in res.items() if v}


def main():
    out = {}
    files = sorted(f for f in os.listdir(BASE) if f.endswith('.bs5'))
    for fn in files:
        r = audit(fn)
        if r:
            out[fn] = r
    summary = {}
    for fn, r in out.items():
        for k, v in r.items():
            summary.setdefault(k, []).append((fn[:16], len(v)))
    for k in sorted(summary):
        n = sum(x[1] for x in summary[k])
        print('%s: %d 处 / %d 本' % (k, n, len(summary[k])))
        if k not in ('G6_text_no_voice_ok',):
            for fn, c in summary[k][:25]:
                print('   ', fn, c)
    print('--- 无命中 ---', len(files) - len(out), '本')
    if '--json' in sys.argv:
        p = sys.argv[sys.argv.index('--json') + 1]
        json.dump(out, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('written', p)


if __name__ == '__main__':
    main()