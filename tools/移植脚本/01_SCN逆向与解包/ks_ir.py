# -*- coding: utf-8 -*-
"""SCN反编译KS dump -> Source IR (source-ir/1.0).
仅解析仓库 work/ks/*.ks（SCN 反编译的明文 KS dump），保留行号，不把 data= 运行时快照当源命令。
用法:
  python ks_ir.py --book 001 --out work/ir/ir_ks_001.json
默认读取仓库根目录的 work/ks/；可用 --ks-dir 指定其他目录。
"""
import argparse, ast, hashlib, io, json, os, re, sys
if __name__ == '__main__':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
KS_DIR = os.path.join(ROOT, 'work', 'ks')


def clean_ruby(s):
    s = s or ''
    # SCN 反编译的 ruby 形式：[し]志[な]那... -> 去标记保留正文
    s = re.sub(r'\[([^\]]*)\]', '', s)
    return s.replace('\\n', '\n').strip()


def choose_ja(entry):
    """entry = [speaker, text, variant...]（日文项可能有 ruby 变体）"""
    if not isinstance(entry, list) or len(entry) < 2:
        return '', ''
    speaker = entry[0] if isinstance(entry[0], str) else None
    variants = entry[1:]
    # 有第三项时通常是去 ruby 后的 kanji 正文；否则第二项
    if len(variants) >= 2 and isinstance(variants[1], str):
        body = variants[1]
    else:
        body = variants[0] if isinstance(variants[0], str) else ''
    raw_display = variants[0] if isinstance(variants[0], str) else body
    return clean_ruby(body), raw_display


def parse_text_line(raw, lineno, sid, label, pending_voice):
    pos = raw.find('】：')
    if pos < 0:
        return None, 'NO_TEXT_PREFIX'
    outer = raw[1:pos]
    rest = raw[pos + 2:].strip()
    try:
        arr = ast.literal_eval(rest)
    except Exception as e:
        return None, 'LITERAL_EVAL:%s' % e
    if not isinstance(arr, list) or not arr:
        return None, 'EMPTY_TEXT_ARRAY'
    # 数组顺序：0=ja, 1=en, 2=zh_hans, 3=zh_hant, 4=ko
    names = ['ja', 'en', 'zh_hans', 'zh_hant', 'ko']
    lang, raw_ja, speaker_role = {}, '', None
    for i, entry in enumerate(arr[:5]):
        if not isinstance(entry, list) or len(entry) < 2:
            continue
        if i == 0:
            body, raw_disp = choose_ja(entry)
            speaker_role = entry[0] if isinstance(entry[0], str) else None
            lang['ja'] = body
            raw_ja = raw_disp
        else:
            spk = entry[0] if isinstance(entry[0], str) else None
            lang[names[i]] = entry[1] if isinstance(entry[1], str) else ''
    speaker = None if outer in ('null', '') else outer
    if speaker is None and speaker_role not in (None, 'null'):
        speaker = speaker_role
    voice = pending_voice.get('voice')
    return {
        'tid': sid.replace(':s', ':T'), 'line': lineno, 'label': label, 'sid': sid,
        'speaker': speaker, 'speaker_role': speaker_role, 'voice': voice,
        'voice_raw': pending_voice.get('raw'), 'voice_channel': pending_voice.get('channel'),
        'lang': lang, 'text': lang.get('ja', ''), 'raw_ja_display': raw_ja,
        'raw': raw, 'ruby': (re.findall(r'\[([^\]]*)\]', raw_ja) if raw_ja else []),
    }, None


def parse_update_objects(core):
    objects = []
    anchors = list(re.finditer(r'class=(\w+),link=[^,]*,name=([^,\s]+)', core))
    for i, m in enumerate(anchors):
        nxt = anchors[i + 1].start() if i + 1 < len(anchors) else len(core)
        seg = core[m.start():nxt]
        cls, name = m.group(1), m.group(2)
        d = {'class': cls, 'name': name}
        for k, pat in [
            ('imageFile', r'imageFile=(?:file=)?([^,\s]+)'),
            ('filename', r'filename=([^,\s]+)'),
            ('showmode', r'showmode=(-?\d+)'),
            ('state', r'state=(-?\d+)'),
            ('loop', r'loop=(-?\d+)'),
            ('volume', r'volume=([0-9.]+)'),
            ('time', r'time=(\d+)'),
            ('trans_method', r'trans=method=(\w+)'),
            ('options', r'options=(.*?)(?=,(?:showmode|posName|name|redraw|trans|sync|time|state|volume|loop|method)\b|$)'),
        ]:
            mm = re.search(pat, seg)
            if mm:
                d[k] = mm.group(1)
        objects.append(d)
    if not anchors:
        # bgm / se 常没有 class 锚点：例如 new,bgm,bgm,... replay=filename=bgm01
        fn = re.search(r'filename=([^,\s]+)', core)
        if fn:
            if 'name=bgm' in core or ',bgm,' in core:
                objects.append({'class': 'bgm', 'name': 'bgm', 'filename': fn.group(1)})
            elif 'name=se' in core or ',se,' in core or 'name=lse' in core or ',lse,' in core:
                objects.append({'class': 'se', 'name': 'se', 'filename': fn.group(1)})
    return objects


def parse_ks(path, book):
    data = open(path, 'r', encoding='utf-8-sig', errors='replace').read().splitlines()
    sid_prefix = 'scn:%s' % book
    labels, statements, texts, anomalies = [], [], [], []
    flow = {'selects': [], 'ifs': [], 'jumps': [], 'labels': [], 'missing_flow_ops': []}
    assets = {k: [] for k in ['scenes', 'bgs', 'sprites', 'bustshots', 'archives', 'cg_sflags', 'bgm', 'se', 'voices']}
    pending_voice = {}
    cur_label = ''
    snapshot_count = 0
    scnchart_events = []

    def add_asset(kind_a, val):
        if val and val not in assets[kind_a]:
            assets[kind_a].append(val)

    for idx, raw in enumerate(data):
        lineno = idx + 1
        s = raw.strip().strip('\x12').strip()
        if not s:
            continue
        if re.match(r'^\d+\s+data=', s):
            snapshot_count += 1
            continue
        if s.startswith('*'):
            name = s[1:].strip()
            labels.append({'name': name, 'line': lineno, 'kind': 'other', 'raw': s})
            flow['labels'].append(name)
            cur_label = name
            statements.append({'sid': '%s:%d' % (sid_prefix, lineno), 'line': lineno, 'label': cur_label,
                               'op': 'label', 'args': name, 'params': {'name': name}, 'refs': [], 'branch': [], 'raw': s})
            continue
        sid = '%s:%d' % (sid_prefix, lineno)
        if s.startswith('【') and '】：' in s:
            t, err = parse_text_line(s, lineno, sid, cur_label, pending_voice)
            pending_voice = {}
            if err:
                anomalies.append({'line': lineno, 'code': err, 'detail': s[:160], 'raw': s[:300]})
                continue
            texts.append(t)
            statements.append({'sid': sid, 'line': lineno, 'label': cur_label, 'op': 'text', 'args': '',
                               'params': {'speaker': t['speaker'], 'voice': t['voice']},
                               'refs': ([t['voice']] if t['voice'] else []), 'branch': [], 'raw': s})
            if t['voice']:
                add_asset('voices', t['voice'])
            continue
        mm = re.match(r'^voice(\d+)\s+(.*)$', s)
        if mm:
            ch, args = mm.group(1), mm.group(2).strip()
            vid = args.split('/')[-1].strip()
            pending_voice = {'voice': vid, 'raw': args, 'channel': ch}
            add_asset('voices', vid)
            statements.append({'sid': sid, 'line': lineno, 'label': cur_label, 'op': 'voice', 'args': args,
                               'params': {'channel': ch, 'voice_id': vid}, 'refs': [vid], 'branch': [], 'raw': s})
            continue
        if s.startswith('playvoice'):
            vm = re.search(r'\bvoice\s+([^\s]+)', s)
            vid = vm.group(1).split('/')[-1] if vm else ''
            if vid:
                add_asset('voices', vid)
            statements.append({'sid': sid, 'line': lineno, 'label': cur_label, 'op': 'voice', 'args': s[10:].strip(),
                               'params': {'mode': 'playvoice', 'voice_id': vid}, 'refs': [vid] if vid else [],
                               'branch': [], 'raw': s})
            continue
        if s.startswith('stopvoice') or s.startswith('sysvoice'):
            statements.append({'sid': sid, 'line': lineno, 'label': cur_label, 'op': 'voice_ctl', 'args': s.split(' ', 1)[1] if ' ' in s else '',
                               'params': {'cmd': s.split()[0]}, 'refs': [], 'branch': [], 'raw': s})
            continue
        if s.startswith('cg_'):
            tok = s[3:].strip()
            add_asset('cg_sflags', tok)
            statements.append({'sid': sid, 'line': lineno, 'label': cur_label, 'op': 'cg_sflag', 'args': tok,
                               'params': {'token': tok}, 'refs': [tok], 'branch': [], 'raw': s})
            continue
        if s.startswith('bgm_') or s.startswith('se_'):
            statements.append({'sid': sid, 'line': lineno, 'label': cur_label, 'op': 'audio_key', 'args': s,
                               'params': {'key': s}, 'refs': [], 'branch': [], 'raw': s})
            continue
        if s.startswith('scnchart'):
            mm2 = re.match(r'^scnchart\s+(\w+)\s+(\S+)', s)
            if mm2:
                scnchart_events.append({'line': lineno, 'action': mm2.group(1), 'chart': mm2.group(2)})
            statements.append({'sid': sid, 'line': lineno, 'label': cur_label, 'op': 'scnchart', 'args': s[9:].strip(),
                               'params': {'chart': scnchart_events[-1]['chart'] if scnchart_events else ''}, 'refs': [], 'branch': [], 'raw': s})
            continue
        if s.startswith('envupdate') or s.startswith('delayrun'):
            is_delay = s.startswith('delayrun')
            delay_id = None
            body = s
            if is_delay:
                mm2 = re.match(r'^delayrun\s+(\S+)\s+(.*)$', s)
                delay_id, body = (mm2.group(1), mm2.group(2)) if mm2 else (None, s)
            i = body.find('update ')
            j = body.find('revupdate', i + 7) if i >= 0 else -1
            core = body[i + 7:j] if (i >= 0 and j > i) else (body[i + 7:] if i >= 0 else body)
            objs = parse_update_objects(core)
            refs = []
            for o in objs:
                f = o.get('imageFile')
                if f:
                    refs.append(f)
                    if o['class'] == 'stage':
                        # stage 的 imageFile 是场景/背景；具体是 scene 还是 bg 由 showmode/上下文决定，统一登记
                        add_asset('scenes', f)
                    elif o['class'] == 'event':
                        add_asset('sprites', f)
                    elif o['class'] in ('character', 'msgwin'):
                        add_asset('bustshots', f)
                fn = o.get('filename')
                if fn:
                    refs.append('sound:' + fn)
                    if o['class'] == 'bgm':
                        add_asset('bgm', fn)
                    elif o['class'] == 'se':
                        add_asset('se', fn)
            statements.append({'sid': sid, 'line': lineno, 'label': cur_label,
                               'op': 'delayrun' if is_delay else 'envupdate', 'args': '',
                               'params': {'delay': delay_id, 'objects': objs, 'core': core},
                               'refs': refs, 'branch': [], 'raw': s})
            continue
        # 其他控制/系统命令
        tok = s.split()[0]
        statements.append({'sid': sid, 'line': lineno, 'label': cur_label, 'op': tok, 'args': s[len(tok):].strip(),
                           'params': {}, 'refs': [], 'branch': [], 'raw': s})

    for i, l in enumerate(labels):
        l['end_line'] = labels[i + 1]['line'] - 1 if i + 1 < len(labels) else len(data)
    by_label = {}
    for st in statements:
        by_label.setdefault(st['label'], []).append(st['sid'])
    for l in labels:
        l['statement_ids'] = by_label.get(l['name'], [])
    # 反编译缺失流程语句检测：有 _sel / _A/_B 标签但全文无 select/if/jump 关键字
    if any(re.search(r'(_sel|select\d*)$', l['name']) for l in labels):
        flow['missing_flow_ops'].append('select: labels exist but no select statement in SCN-KS dump')
    if any(re.search(r'_\d+[AB]$', l['name']) for l in labels):
        flow['missing_flow_ops'].append('if/jump: branch labels exist but no if/jump statements in SCN-KS dump')
    # 统计异常
    if not any(st['op'] == 'select' for st in statements):
        anomalies.append({'line': 0, 'code': 'NO_SELECT_OP', 'detail': 'SCN-KS dump has no select command (decompiler lost it)', 'raw': ''})
    return {
        'schema_version': 'source-ir/1.0', 'book': book,
        'source': {'kind': 'scn_ks', 'path': path,
                   'sha256': hashlib.sha256(open(path, 'rb').read()).hexdigest(), 'line_count': len(data),
                   'encoding': 'utf-8-sig',
                   'notes': ['runtime snapshot lines ignored: %d' % snapshot_count]},
        'labels': labels, 'statements': statements, 'texts': texts, 'flow': flow, 'assets': assets,
        'anomalies': anomalies,
        'runtime_snapshot_lines': snapshot_count, 'scnchart_events': scnchart_events,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--book', required=True)
    ap.add_argument('--ks-dir', default=None, help='KS dump 目录（默认仓库根 work/ks/）')
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    d = a.ks_dir or KS_DIR
    hits = [f for f in os.listdir(d) if f.startswith(a.book) and f.endswith('.ks')]
    if not hits:
        raise SystemExit('no ks for book %s in %s' % (a.book, d))
    path = os.path.join(d, hits[0])
    ir = parse_ks(path, a.book)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(ir, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('%s ks lines=%d labels=%d stmts=%d texts=%d snapshots=%d anomalies=%d -> %s' % (
        a.book, ir['source']['line_count'], len(ir['labels']), len(ir['statements']), len(ir['texts']),
        ir['runtime_snapshot_lines'], len(ir['anomalies']), a.out))


if __name__ == '__main__':
    main()
