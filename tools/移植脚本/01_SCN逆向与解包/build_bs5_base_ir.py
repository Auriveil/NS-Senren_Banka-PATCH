# -*- coding: utf-8 -*-
"""通用流程：官方 BS5 -> 可读近源脚本 + 统一 IR + 行号映射 + SCN 对齐/缺陷。
只读官方 BS5 与 SCN KS；不触碰 新版BS5/。用法: python build_bs5_base_ir.py [--only 001,110]
"""
import argparse, csv, glob, hashlib, io, json, os, re, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

ROOT = r'<PROJECT_ROOT>'
WORK = r'<WORK_ROOT>'
CROSS = os.path.join(ROOT, '教材临时', 'bs5_scn_crosscheck', 'scripts')
sys.path.insert(0, CROSS)
import bs5_ir, ks_ir, align_ir  # noqa

OFF_DIR = os.path.join(ROOT, 'switch代码')
KS_DIR = os.path.join(ROOT, 'steam解包KS')
OUT_ROOT = os.path.join(WORK, 'reconstruction', 'bs5_base')
REPORT_DIR = os.path.join(WORK, 'reconstruction', 'reports')
TEXT_SEP = '\u2402'


def book_id(name):
    m = re.match(r'^(\d+[a-z]?)', name)
    return m.group(1) if m else name.split('・')[0].split('レ')[0]


def split_bs5_text(raw):
    segs = raw.split(TEXT_SEP)
    if segs and segs[0] == '':
        segs = segs[1:]
    while len(segs) < 4:
        segs.append('')
    return {'en': segs[0], 'ja': segs[1], 'zh_hans': segs[2], 'zh_hant': segs[3]}


def raw_ja_body(t):
    raw = t.get('raw', '')
    segs = split_bs5_text(raw)
    ja = segs['ja'] or t.get('text', '')
    m = re.match(r'^【.*?】：(.*)$', ja)
    return m.group(1) if m else t.get('text', '')


def emit_source(o):
    """生成可读近源脚本文本与 line_map。"""
    lines = []
    lmap = []
    def add(text, src_line, kind, label=''):
        lines.append(text)
        lmap.append({'recon_line': len(lines), 'source_line': src_line, 'kind': kind, 'label': label, 'confidence': 'high'})

    add('# SOURCE RECONSTRUCTION — BS5 BASE (confidence=high)', '', 'header')
    add('# source: %s' % os.path.basename(o['source']['path']), '', 'header')
    add('# sha256: %s  lines: %d' % (o['source']['sha256'], o['source']['line_count']), '', 'header')
    add('# NOTICE: normalized readable near-source script, NOT executable; official BS5 is immutable base.', '', 'header')
    add('', '', 'header')
    text_by_line = {t['line']: t for t in o['texts']}
    select_by_line = {s['line']: s for s in o['flow'].get('selects', [])}
    for st in o['statements']:
        op, line, raw = st['op'], st['line'], st.get('raw', '')
        label = st.get('label', '')
        if op == 'label':
            add('*%s  # @L%d' % (st.get('params', {}).get('name', ''), line), line, 'label', label)
        elif op == 'text':
            t = text_by_line.get(line)
            if not t:
                add(raw + '  # @L%d' % line, line, 'text', label)
                continue
            ja_body = raw_ja_body(t)
            spk = t.get('speaker') or 'null'
            add('【%s】：%s  # @L%d' % (spk, ja_body, line), line, 'text', label)
            langs = t.get('lang', {})
            add('    # en: %s | zh_hans: %s | zh_hant: %s' % (langs.get('en', '').replace('\n', '\\n'), langs.get('zh_hans', '').replace('\n', '\\n'), langs.get('zh_hant', '').replace('\n', '\\n')), line, 'text_langs', label)
        elif op == 'select':
            s = select_by_line.get(line, {'options': st.get('params', {}).get('options', [])})
            opts = s.get('options', [])
            ja = ' '.join('%d:"%s"' % (x['idx'], x.get('texts', {}).get('ja', '')) for x in opts)
            add('@select %s  # @L%d' % (ja, line), line, 'select', label)
            en = ' '.join('%d:"%s"' % (x['idx'], x.get('texts', {}).get('en', '')) for x in opts)
            zh = ' '.join('%d:"%s"' % (x['idx'], x.get('texts', {}).get('zh_hans', '')) for x in opts)
            zt = ' '.join('%d:"%s"' % (x['idx'], x.get('texts', {}).get('zh_hant', '')) for x in opts)
            add('    # en: %s | zh_hans: %s | zh_hant: %s' % (en, zh, zt), line, 'select_langs', label)
        elif op == 'voice':
            add(raw + '  # @L%d' % line, line, 'voice', label)
        else:
            # 保留官方原文（含点号/参数），仅去首尾空白；文本/选择已单独处理
            add(raw + '  # @L%d' % line, line, op, label)
    return '\n'.join(lines) + '\n', lmap


def write_tsv(path, fields, rows):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\t'.join(fields) + '\n')
        for r in rows:
            f.write('\t'.join(str(r.get(k, '')).replace('\t', ' ').replace('\n', '\\n') for k in fields) + '\n')


def build_one(bs5_path, ks_path):
    book = book_id(os.path.basename(bs5_path))
    out_dir = os.path.join(OUT_ROOT, book)
    os.makedirs(out_dir, exist_ok=True)
    o = bs5_ir.parse_bs5(bs5_path, 'official', book)
    source_txt, line_map = emit_source(o)
    src_path = os.path.join(out_dir, '%s.source.txt' % book)
    open(src_path, 'w', encoding='utf-8', newline='\n').write(source_txt)
    write_tsv(os.path.join(out_dir, '%s.line_map.tsv' % book), ['recon_line', 'source_line', 'kind', 'label', 'confidence'], line_map)
    # IR + restoration fields
    o2 = dict(o)
    o2['schema_version'] = 'source-ir/1.2-restoration'
    o2['restoration'] = {
        'stage': 'bs5_base', 'base_kind': 'official_bs5', 'confidence_default': 'high',
        'notice': 'Normalized readable near-source reconstruction from official BS5; official BS5 is immutable base; not executable.',
        'reconstructed_file': os.path.basename(src_path), 'base_sha256': o['source']['sha256'],
    }
    o2['line_map'] = line_map
    # SCN alignment
    s = ks_ir.parse_ks(ks_path, book) if os.path.exists(ks_path) else None
    defects = []
    align_rows = []
    match_n = only_o = only_s = 0
    if s:
        a_o = align_ir.align_texts(o['texts'], s['texts'], 'official', 'scn')
        rows, _, _ = align_ir.build_rows(o, s, None)
        align_rows = rows
        a_p = []
        sumry = align_ir.summarize(o, s, None, a_o, a_p, rows)
        match_n = sumry['align_official_scn']['match']; only_o = sumry['align_official_scn']['a_only']; only_s = sumry['align_official_scn']['b_only']
        write_tsv(os.path.join(out_dir, '%s.scn_alignment.tsv' % book),
                  ['category', 'scn_line', 'scn_label', 'scn_voice', 'scn_text', 'official_line', 'official_label', 'official_voice', 'official_text', 'official_sim', 'official_voice_match'],
                  align_rows)
        json.dump(sumry, open(os.path.join(out_dir, '%s.scn_alignment_summary.json' % book), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        # defects
        off_sel = len(o['flow'].get('selects', [])); ks_sel = len(s['flow'].get('selects', []))
        off_if = len(o['flow'].get('ifs', [])); off_j = len(o['flow'].get('jumps', []))
        if off_sel > 0 and ks_sel == 0:
            defects.append({'book': book, 'defect': 'select_missing', 'count': off_sel, 'evidence': 'official selects=%d, SCN selects=0; labels only' % off_sel})
        if off_if > 0:
            defects.append({'book': book, 'defect': 'if_missing', 'count': off_if, 'evidence': 'official ifs=%d, SCN ifs=0' % off_if})
        if off_j > 0:
            defects.append({'book': book, 'defect': 'jump_missing', 'count': off_j, 'evidence': 'official jumps=%d, SCN jumps=0' % off_j})
        # 官方多 voice 组
        multi = 0; mv_lines = []
        cur = []
        for st in o['statements']:
            if st['op'] == 'voice':
                cur.append(st['line'])
            elif st['op'] == 'text':
                if len(cur) >= 2:
                    multi += 1; mv_lines.append((cur[0], cur[-1], st['line']))
                cur = []
        if multi:
            defects.append({'book': book, 'defect': 'multi_voice_collapsed', 'count': multi, 'evidence': 'official multi-voice groups=%d; SCN all voice channel0; sample=%s' % (multi, str(mv_lines[:3]))})
        if len(s['assets'].get('cg_sflags', [])):
            defects.append({'book': book, 'defect': 'cg_sflag_noise', 'count': len(s['assets']['cg_sflags']), 'evidence': 'SCN cg_ lines=%d; official cg_=0 (gallery sflag, not display)' % len(s['assets']['cg_sflags'])})
        if s.get('runtime_snapshot_lines'):
            defects.append({'book': book, 'defect': 'runtime_snapshot_noise', 'count': s['runtime_snapshot_lines'], 'evidence': 'data= runtime snapshots skipped'})
        # 官方独有文本（可能为标签后首句被吞）
        first_text_by_label = {}
        for t in o['texts']:
            first_text_by_label.setdefault(t.get('label', ''), t)
        for r in align_rows:
            if r['category'] == 'official_only' and r.get('official_line'):
                # 判断是否该标签第一条文本
                ot = next((t for t in o['texts'] if t['line'] == int(r['official_line'])), None)
                is_first = bool(ot and first_text_by_label.get(ot.get('label', ''), {}).get('line') == ot['line'])
                defects.append({'book': book, 'defect': 'official_only_text', 'count': 1,
                                'evidence': 'official L%s (%s) not matched in SCN; %s' % (r['official_line'], r.get('official_label', ''), 'label-first candidate' if is_first else 'unmatched')})
    write_tsv(os.path.join(out_dir, '%s.scn_defects.tsv' % book), ['book', 'defect', 'count', 'evidence'], defects)
    json.dump(o2, open(os.path.join(out_dir, '%s.ir.json' % book), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    # report
    rep = []
    rep.append('# %s 源剧本报告（官方 BS5 基准）\n' % book)
    rep.append('- 官方源：`%s`（%d 行，sha256 `%s`）' % (o['source']['path'], o['source']['line_count'], o['source']['sha256']))
    rep.append('- 可读重建稿：`%s.source.txt`；IR：`%s.ir.json`；行号映射 `%s.line_map.tsv`（%d 行）' % (book, book, book, len(line_map)))
    rep.append('- 统计：labels=%d，statements=%d，texts=%d，select=%d，if=%d，jump=%d，voice=%d' % (
        len(o['labels']), len(o['statements']), len(o['texts']), len(o['flow'].get('selects', [])),
        len(o['flow'].get('ifs', [])), len(o['flow'].get('jumps', [])), len(o['assets'].get('voices', []))))
    if s:
        rep.append('- SCN 对齐：SCN texts=%d；match=%d，official_only=%d，scn_only=%d；SCN 缺陷条目 %d 类' % (len(s['texts']), match_n, only_o, only_s, len(defects)))
    else:
        rep.append('- SCN 对齐：未找到对应 SCN KS（跳过）')
    rep.append('- 证据优先级：官方 BS5 明文 > SCN KS；本文件不修改官方原文、不触碰 `新版BS5`。')
    open(os.path.join(out_dir, '%s.report.md' % book), 'w', encoding='utf-8', newline='\n').write('\n'.join(rep) + '\n')
    return {
        'book': book, 'official_lines': o['source']['line_count'], 'labels': len(o['labels']), 'texts': len(o['texts']),
        'selects': len(o['flow'].get('selects', [])), 'ifs': len(o['flow'].get('ifs', [])), 'jumps': len(o['flow'].get('jumps', [])),
        'voice_ids': len(o['assets'].get('voices', [])), 'recon_lines': len(lines) if False else len(source_txt.splitlines()),
        'source_sha256': o['source']['sha256'], 'scn_texts': len(s['texts']) if s else '',
        'align_match': match_n, 'official_only': only_o, 'scn_only': only_s, 'defect_types': ';'.join(sorted({d['defect'] for d in defects})),
        '_defects': defects,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='')
    a = ap.parse_args()
    only = set(x.strip() for x in a.only.split(',') if x.strip())
    os.makedirs(OUT_ROOT, exist_ok=True); os.makedirs(REPORT_DIR, exist_ok=True)
    files = sorted(glob.glob(os.path.join(OFF_DIR, '*.bs5')))
    inv = []; all_def = []
    for p in files:
        b = book_id(os.path.basename(p))
        if only and b not in only:
            continue
        ks_hits = [k for k in os.listdir(KS_DIR) if k.startswith(b) and k.endswith('.ks')]
        ks_path = os.path.join(KS_DIR, ks_hits[0]) if ks_hits else ''
        r = build_one(p, ks_path)
        all_def.extend(r.pop('_defects'))
        inv.append(r)
        print('A %s lines=%d texts=%d match=%d off_only=%d scn_only=%d' % (b, r['official_lines'], r['texts'], r['align_match'], r['official_only'], r['scn_only']))
    if not only:
        write_tsv(os.path.join(REPORT_DIR, 'bs5_base_inventory.tsv'),
                  ['book', 'official_lines', 'labels', 'texts', 'selects', 'ifs', 'jumps', 'voice_ids', 'recon_lines', 'scn_texts', 'align_match', 'official_only', 'scn_only', 'defect_types', 'source_sha256'], inv)
        write_tsv(os.path.join(REPORT_DIR, 'SCN_defect_list.tsv'), ['book', 'defect', 'count', 'evidence'], all_def)
        print('TOTAL bs5_base', len(inv), 'defects', len(all_def))


if __name__ == '__main__':
    main()