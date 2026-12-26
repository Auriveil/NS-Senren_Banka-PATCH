# -*- coding: utf-8 -*-
"""BS5 -> Source IR (source-ir/1.0).
仅做规范化解析，不修改任何脚本。用法:
  python bs5_ir.py --book 001 --kind ported --out work/ir/ir_bs5_001.json
默认读取仓库根目录的 scripts/；可用 --dir 指定其他 BS5 目录。
"""
import argparse, hashlib, io, json, os, re, sys
if __name__ == '__main__':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
OFFICIAL_DIR = os.path.join(ROOT, 'scripts')
PORTED_DIR = os.path.join(ROOT, 'scripts')
TEXT_SEP = '\u2402'  # ␂
SEL_SEP = '\u2405'   # ␅


def norm_text(s):
    s = re.sub(r'<style="[^"]*">(.*?)</style>', r'\1', s or '')
    s = re.sub(r'<[^>]+>', '', s)
    return s.replace('\\n', '\n').strip()


def parse_text_line(raw, lineno, sid, label, pending_voice):
    segs = raw.split(TEXT_SEP)
    if segs and segs[0] == '':
        segs = segs[1:]
    langs = {}
    names = ['en', 'ja', 'zh_hans', 'zh_hant']
    for i, name in enumerate(names):
        langs[name] = segs[i] if i < len(segs) else ''
    raw_ja = langs['ja'] or (segs[0] if segs else '')
    m = re.match(r'^【(.*?)】：(.*)$', raw_ja)
    speaker, body = (m.group(1), m.group(2)) if m else (None, raw_ja)
    # 若日文段没有说话人标记，再尝试其他语言段（个别行）
    if speaker is None:
        for k in ('en', 'zh_hans', 'zh_hant'):
            mm = re.match(r'^【(.*?)】：(.*)$', langs.get(k, ''))
            if mm:
                speaker = mm.group(1)
                break
    ruby = re.findall(r'<style="[^"]*">(.*?)</style>', raw_ja)
    return {
        'tid': sid.replace(':s', ':T'),
        'line': lineno, 'label': label, 'sid': sid,
        'speaker': speaker, 'voice': pending_voice.get('voice'),
        'voice_raw': pending_voice.get('raw'), 'voice_channel': pending_voice.get('channel'),
        'lang': {k: norm_text(v) for k, v in langs.items() if v != ''},
        'text': norm_text(body), 'raw': raw, 'ruby': ruby,
    }


def parse_select_line(raw):
    segs = raw.split(SEL_SEP)
    if segs and segs[0] == '':
        segs = segs[1:]
    langs = ['en', 'ja', 'zh_hans', 'zh_hant']
    options = {}
    for li, seg in enumerate(segs[:4]):
        body = re.sub(r'^select\s*', '', seg.strip())
        for m in re.finditer(r'(\d+)\s*:\s*"((?:[^"\\]|\\.)*)"', body):
            idx = int(m.group(1))
            options.setdefault(idx, {})[langs[li]] = m.group(2).replace('\\"', '"')
    return [{'idx': i, 'texts': options[i]} for i in sorted(options)]


def parse_kv_tail(s):
    out = {}
    for m in re.finditer(r'([A-Za-z_]+):([^\s]+)', s):
        out[m.group(1)] = m.group(2)
    return out


def parse_bs5(path, kind, book):
    data = open(path, 'r', encoding='utf-8-sig', errors='replace').read().splitlines()
    sid_prefix = '%s:%s' % (kind, book)
    labels = []
    cur_label = ''
    branch_stack = []
    statements = []
    texts = []
    flow = {'selects': [], 'ifs': [], 'jumps': [], 'labels': []}
    assets = {k: [] for k in ['scenes', 'bgs', 'sprites', 'bustshots', 'archives', 'cg_sflags', 'bgm', 'se', 'voices']}
    anomalies = []
    pending_voice = {}
    pending_label_line = None
    label_by_name = {}

    def add_asset(kind_a, val):
        if val and val not in assets[kind_a]:
            assets[kind_a].append(val)

    for idx, raw in enumerate(data):
        lineno = idx + 1
        s = raw.strip()
        if not s:
            continue
        sid = '%s:%d' % (sid_prefix, lineno)
        # labels
        m = re.match(r'^([^\s:：]+):\s*$', s)
        if m and not s.startswith('@'):
            name = m.group(1)
            kind_lbl = 'other'
            if re.search(r'_\d+com$', name) or name.endswith('_com') or name == 'com_part_1':
                kind_lbl = 'com'
            elif re.search(r'_\d+[AB]$', name):
                kind_lbl = 'branch_A' if name.endswith('A') else 'branch_B'
            elif re.search(r'(_sel|select\d*)$', name):
                kind_lbl = 'select'
            elif re.search(r'after|おまけ|omake', name, re.I):
                kind_lbl = 'after'
            elif name.startswith('dummy'):
                kind_lbl = 'dummy'
            elif re.match(r'^(yos|com|part|chapter)', name, re.I):
                kind_lbl = 'entry'
            labels.append({'name': name, 'line': lineno, 'kind': kind_lbl, 'raw': s})
            label_by_name[name] = len(labels) - 1
            if labels and len(labels) > 1:
                labels[-2]['end_line'] = lineno - 1
            cur_label = name
            branch_stack = []
            flow['labels'].append(name)
            statements.append({'sid': sid, 'line': lineno, 'label': cur_label, 'op': 'label',
                               'args': name, 'params': {'name': name}, 'refs': [], 'branch': [], 'raw': s})
            continue
        # text line
        if s.startswith(TEXT_SEP):
            t = parse_text_line(s, lineno, sid, cur_label, pending_voice)
            pending_voice = {}
            texts.append(t)
            statements.append({'sid': sid, 'line': lineno, 'label': cur_label, 'op': 'text',
                               'args': '', 'params': {'speaker': t['speaker'], 'voice': t['voice']},
                               'refs': ([t['voice']] if t['voice'] else []), 'branch': list(branch_stack), 'raw': s})
            if t['voice']:
                add_asset('voices', t['voice'])
            continue
        # select line
        if s.startswith(SEL_SEP):
            opts = parse_select_line(s)
            flow['selects'].append({'line': lineno, 'label': cur_label, 'options': opts})
            statements.append({'sid': sid, 'line': lineno, 'label': cur_label, 'op': 'select',
                               'args': '', 'params': {'options': opts}, 'refs': [], 'branch': list(branch_stack), 'raw': s})
            continue
        # @ system commands
        if s.startswith('@'):
            mm = re.match(r'^@(\w+)\s*(.*)$', s)
            cmd = '@' + (mm.group(1) if mm else '')
            args = mm.group(2) if mm else ''
            refs = []
            if cmd in ('@OpenArchive', '@CloseArchive'):
                refs = [a for a in args.split() if a]
                for a in refs:
                    add_asset('archives', a)
            elif cmd == '@SetBackgroundMoan':
                # 官方写法：@SetBackgroundMoan loop/芳乃/yoshino_loop_401
                v = args.split('/')[-1].strip() if args else ''
                refs = [args.strip()] if args.strip() else []
                params = {'voice': v, 'path': args.strip()}
                if v:
                    add_asset('voices', v)
            elif cmd == '@StopBackgroundMoan':
                params = {} if not args else {'raw': args}
            else:
                params = parse_kv_tail(args)
            statements.append({'sid': sid, 'line': lineno, 'label': cur_label, 'op': ('background_moan' if cmd == '@SetBackgroundMoan' else ('stop_background_moan' if cmd == '@StopBackgroundMoan' else cmd)),
                               'args': args, 'params': params, 'refs': refs, 'branch': list(branch_stack), 'raw': s})
            continue
        # normal commands; optional leading dot = local scope
        local = s.startswith('.')
        body = s[1:] if local else s
        mm = re.match(r'^([^\s]+)\s*(.*)$', body)
        if not mm:
            statements.append({'sid': sid, 'line': lineno, 'label': cur_label, 'op': 'other', 'local': local,
                               'args': '', 'params': {}, 'refs': [], 'branch': list(branch_stack), 'raw': s})
            continue
        token, args = mm.group(1), mm.group(2)
        op = token
        params = {}
        refs = []
        if token.startswith('voice'):
            vm = re.match(r'^voice(\d+)$', token)
            ch = vm.group(1) if vm else '0'
            voice_id = args.split('/')[-1].strip() if args else ''
            pending_voice = {'voice': voice_id, 'raw': args, 'channel': ch}
            add_asset('voices', voice_id)
            params = {'channel': ch, 'voice_id': voice_id}
            refs = [voice_id] if voice_id else []
            op = 'voice'
        elif token.startswith('bgm'):
            params = {'channel': token[3:], 'sound': args.split()[0] if args.split() else '', **parse_kv_tail(args)}
            if params.get('sound') not in ('stop', 'fadeout', 'volume', 'pause', 'resume', ''):
                add_asset('bgm', params.get('sound'))
            op = 'bgm'
        elif token.startswith('streamse'):
            params = {'channel': token[8:], 'sound': args.split()[0] if args.split() else '', **parse_kv_tail(args)}
            if params.get('sound') not in ('stop', 'fadeout', 'volume', ''):
                add_asset('se', params.get('sound'))
            op = 'streamse'
        elif token.startswith('se') and token[2:].isdigit():
            params = {'channel': token[2:], 'sound': args.split()[0] if args.split() else '', **parse_kv_tail(args)}
            if params.get('sound') not in ('stop', 'fadeout', 'volume', ''):
                add_asset('se', params.get('sound'))
            op = 'se'
        elif token == 'scene':
            name = args.split()[0] if args.split() else ''
            params = {'name': name, **parse_kv_tail(args)}
            add_asset('scenes', name)
            refs = [name] if name else []
            op = 'scene'
        elif token == 'bg':
            toks = args.split()
            params = {'mode': toks[0] if toks else '', 'name': toks[1] if (len(toks) > 1 and toks[0] not in ('enlarge', 'change', 'erase', 'tint', 'reset', 'scroll')) else '', **parse_kv_tail(args)}
            add_asset('bgs', params.get('name'))
            op = 'bg'
        elif re.match(r'^bustshot\d+$', token):
            expr = args
            if expr.startswith('change '):
                expr = expr[7:]
            for bm in re.finditer(r'(?:^|[\s+<])([^\s/+<>]+)/', expr):
                add_asset('bustshots', bm.group(1))
            params = {'raw_assets': expr, **parse_kv_tail(args)}
            op = 'bustshot'
        elif re.match(r'^sprite\d+$', token):
            expr = args
            if expr.startswith('change '):
                expr = expr[7:]
            for part in expr.split('+'):
                p0 = part.split('>')[0].strip()
                if '/' in p0 and not p0.startswith('erase'):
                    refs.append(p0)
                    add_asset('sprites', p0.split('/')[0])
            params = {'raw_assets': expr, **parse_kv_tail(args)}
            op = 'sprite'
        elif token == 'if':
            branch_stack.append(args.strip())
            flow['ifs'].append({'line': lineno, 'label': cur_label, 'cond': args.strip()})
            params = {'cond': args.strip()}
            op = 'if'
        elif token == 'else':
            if branch_stack:
                branch_stack[-1] = '!(%s)' % branch_stack[-1]
            op = 'else'
        elif token == 'endif':
            if branch_stack:
                branch_stack.pop()
            op = 'endif'
        elif token == 'jump':
            target = args.strip()
            params = {'target': target}
            flow['jumps'].append({'line': lineno, 'label': cur_label, 'target': target})
            op = 'jump'
        elif token == 'wait':
            params = {'raw': args, **parse_kv_tail(args)}
            op = 'wait'
        elif token == 'select':
            params = {'raw': args}
            op = 'select'
        elif re.match(r'^(lwrk|gflg)\[', token):
            params = {'raw': args}
            refs = []
            op = 'assign'
        else:
            params = {'raw': args, **parse_kv_tail(args)}
        statements.append({'sid': sid, 'line': lineno, 'label': cur_label, 'local': local, 'op': op,
                           'args': args, 'params': params, 'refs': refs, 'branch': list(branch_stack), 'raw': s})

    if labels:
        labels[-1]['end_line'] = len(data)
    # 附加 statement_ids 到 labels
    by_label = {}
    for st in statements:
        by_label.setdefault(st['label'], []).append(st['sid'])
    for l in labels:
        l['statement_ids'] = by_label.get(l['name'], [])
    # 检测 BS5 中未匹配常见语法的未知命令（供后续补规则）
    known = {'text', 'select', 'label', 'voice', 'bgm', 'streamse', 'se', 'scene', 'bg', 'bustshot', 'sprite',
             'if', 'else', 'endif', 'jump', 'wait', 'assign', 'execute', 'clear', 'quakeex', 'quake', 'film',
             'sight', 'cancelskipping', 'return', 'movie', 'msgwin', 'msgoff', 'meswinchange'}
    for st in statements:
        if st['op'] not in known and not st['op'].startswith('@'):
            anomalies.append({'line': st['line'], 'code': 'UNKNOWN_OP', 'detail': st['op'], 'raw': st['raw']})
    return {
        'schema_version': 'source-ir/1.0', 'book': book,
        'source': {'kind': '%s_bs5' % ('official' if kind == 'official' else 'ported'), 'path': path,
                   'sha256': hashlib.sha256(open(path, 'rb').read()).hexdigest(), 'line_count': len(data),
                   'encoding': 'utf-8-sig'},
        'labels': labels, 'statements': statements, 'texts': texts, 'flow': flow, 'assets': assets, 'anomalies': anomalies,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--book', required=True)
    ap.add_argument('--kind', choices=['official', 'ported'], required=True)
    ap.add_argument('--dir', default=None, help='BS5 目录（默认仓库根 scripts/）')
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    d = a.dir or (OFFICIAL_DIR if a.kind == 'official' else PORTED_DIR)
    hits = [f for f in os.listdir(d) if f.startswith(a.book) and f.endswith('.bs5')]
    if not hits:
        raise SystemExit('no bs5 for book %s in %s' % (a.book, d))
    path = os.path.join(d, hits[0])
    ir = parse_bs5(path, a.kind, a.book)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(ir, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('%s %s lines=%d labels=%d stmts=%d texts=%d selects=%d unknown=%d -> %s' % (
        a.book, a.kind, ir['source']['line_count'], len(ir['labels']), len(ir['statements']), len(ir['texts']),
        len(ir['flow']['selects']), len(ir['anomalies']), a.out))


if __name__ == '__main__':
    main()
