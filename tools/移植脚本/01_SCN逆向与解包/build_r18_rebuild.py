# -*- coding: utf-8 -*-
"""重建流程：SCN KS 中官方 BS5 缺失的 R18/after 片段 -> 可读重建稿 + 置信度 + 缺口。
严格标记 RECONSTRUCTED / NOT ORIGINAL；不补写 SCN 缺失的 select/if/jump/多声道/吞首句。
只读 SCN KS 与前置对齐结果；不触碰 新版BS5/。用法: python build_r18_rebuild.py [--only 110]
"""
import argparse, csv, glob, hashlib, io, json, os, re, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

ROOT = r'<PROJECT_ROOT>'
WORK = r'<WORK_ROOT>'
CROSS = os.path.join(ROOT, '教材临时', 'bs5_scn_crosscheck', 'scripts')
sys.path.insert(0, CROSS)
import ks_ir  # noqa

KS_DIR = os.path.join(ROOT, 'steam解包KS')
OFF_DIR = os.path.join(ROOT, 'switch代码')
BASE_ROOT = os.path.join(WORK, 'reconstruction', 'bs5_base')
OUT_ROOT = os.path.join(WORK, 'reconstruction', 'r18_rebuild')
REPORT_DIR = os.path.join(WORK, 'reconstruction', 'reports')


def book_id(name):
    m = re.match(r'^(\d+[a-z]?)', name)
    return m.group(1) if m else name.split('・')[0].split('レ')[0]


def find_file(d, book, ext):
    hits = [f for f in os.listdir(d) if f.startswith(book) and f.endswith(ext)]
    return os.path.join(d, hits[0]) if hits else ''


def read_tsv(path):
    with open(path, encoding='utf-8') as f:
        return list(csv.DictReader(f, delimiter='\t'))


def write_tsv(path, fields, rows):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\t'.join(fields) + '\n')
        for r in rows:
            f.write('\t'.join(str(r.get(k, '')).replace('\t', ' ').replace('\n', '\\n') for k in fields) + '\n')


def env_summary(st):
    objs = st.get('params', {}).get('objects', [])
    parts = []
    for o in objs:
        cls = o.get('class', '?'); name = o.get('name', '')
        bits = [cls, name]
        if o.get('imageFile'):
            bits.append('imageFile=%s' % o['imageFile'])
        if o.get('showmode'):
            bits.append('showmode=%s' % o['showmode'])
        if o.get('trans_method'):
            bits.append('trans=%s' % o['trans_method'])
        if o.get('time'):
            bits.append('time=%s' % o['time'])
        if o.get('state'):
            bits.append('state=%s' % o['state'])
        parts.append('[' + ' '.join(bits) + ']')
    if not parts:
        core = st.get('params', {}).get('core', '')
        parts = [core[:220]]
    return ' '.join(parts)


def emit_statement(st, is_scn_only_text, text_by_line):
    """返回 (lines, confidence_item, gap_code)"""
    op = st['op']; line = st['line']; raw = st.get('raw', ''); label = st.get('label', '')
    out = []
    def item(kind, conf, evidence, gap=''):
        return {'item_id': '%s:%d:%s' % (book, line, op), 'book': book, 'kind': kind, 'scn_line': line,
                'recon_line': '', 'confidence': conf, 'evidence': evidence, 'gap_code': gap}
    if op == 'label':
        out.append(('*%s  # @SCN L%d | [HIGH][LABEL]' % (st.get('params', {}).get('name', ''), line), 'label', 'high', 'SCN label directly present', ''))
    elif op == 'text':
        t = text_by_line[line]
        conf = 'high' if is_scn_only_text else 'high'
        tag = '[HIGH][SCN-ONLY]' if is_scn_only_text else '[HIGH][CONTEXT: official-aligned]'
        ja = t.get('text', '')
        spk = t.get('speaker') or 'null'
        out.append(('【%s】：%s  # @SCN L%d | %s' % (spk, ja, line, tag), 'text', 'high',
                    ('text directly present in SCN-KS; voice=' + str(t.get('voice') or '')) if is_scn_only_text else 'text present in SCN and aligned to official BS5 (context)', ''))
        langs = t.get('lang', {})
        out.append(('    # en: %s | zh_hans: %s | zh_hant: %s' % (langs.get('en', '').replace('\n', '\\n'), langs.get('zh_hans', '').replace('\n', '\\n'), langs.get('zh_hant', '').replace('\n', '\\n')), 'text_langs', 'medium', 'language layers present in SCN; ko layer omitted (SCN only)', ''))
    elif op == 'voice':
        # voice0 行或 playvoice；保留原文，便于还原 loop/多语言
        out.append((raw + '  # @SCN L%d | [HIGH]' % line, 'voice', 'high', 'voice/playvoice directly present in SCN-KS', ''))
    elif op == 'voice_ctl':
        out.append((raw + '  # @SCN L%d | [HIGH]' % line, 'voice_ctl', 'high', 'stopvoice/sysvoice present in SCN-KS', ''))
    elif op in ('envupdate', 'delayrun'):
        summ = env_summary(st)
        prefix = '@delayrun %s @envupdate' % st.get('params', {}).get('delay') if op == 'delayrun' else '@envupdate'
        out.append(('%s %s  # @SCN L%d | [MEDIUM] normalized envupdate; token needs imageevalmap/imagediffmap' % (prefix, summ, line), 'envupdate', 'medium', 'SCN envupdate objects parsed; performance params normalized; token->storage needs mapping table', ''))
    elif op == 'cg_sflag':
        out.append(('# [IGNORED][MEDIUM] cg_%s  @SCN L%d — gallery/read sflag, not display command' % (st.get('args', ''), line), 'cg_ignored', 'low', 'SCN cg_ sflag only; official BS5 has no cg_ display command', ''))
    elif op == 'scnchart':
        out.append(('# [scnchart] %s  @SCN L%d' % (st.get('args', ''), line), 'scnchart', 'medium', 'SCN scene-chart entry evidence', ''))
    elif op == 'audio_key':
        out.append(('# [audio-key] %s  @SCN L%d | [MEDIUM]' % (raw, line), 'audio_key', 'medium', 'SCN audio key line; no direct BS5 equivalent needed', ''))
    else:
        out.append(('%s  # @SCN L%d | [MEDIUM]' % (raw, line), op, 'medium', 'SCN dump command preserved; semantics untrusted if control-flow', ''))
    return out


def build_one(ks_path):
    book = book_id(os.path.basename(ks_path))
    out_dir = os.path.join(OUT_ROOT, book)
    os.makedirs(out_dir, exist_ok=True)
    s = ks_ir.parse_ks(ks_path, book)
    off_path = find_file(OFF_DIR, book, '.bs5')
    has_off = bool(off_path)
    align_path = os.path.join(BASE_ROOT, book, '%s.scn_alignment.tsv' % book)
    scn_only_lines = set()
    official_texts = 0; matched = 0; official_only = 0
    if has_off:
        if os.path.exists(align_path):
            rows = read_tsv(align_path)
            for r in rows:
                cat = r.get('category', '')
                if r.get('scn_line'):
                    if cat == 'scn':
                        scn_only_lines.add(int(r['scn_line']))
                    elif 'official' in cat:
                        matched += 1
                if cat == 'official_only':
                    official_only += 1
            official_texts = matched + official_only
        else:
            # 没有前置对齐时保守处理：整个 SCN 标为未对齐重建（但仍提示需补跑对齐）
            scn_only_lines = {t['line'] for t in s['texts']}
    else:
        scn_only_lines = {t['line'] for t in s['texts']}

    # 找出含 SCN-only 文本的标签块
    labels = s['labels']
    label_by_line = {}
    for l in labels:
        label_by_line[l['line']] = l
    # 将 statement 归入当前 label
    cur_label = ''
    stmts_by_label = {}
    for st in s['statements']:
        if st['op'] == 'label':
            cur_label = st['params'].get('name', '')
        stmts_by_label.setdefault(cur_label, []).append(st)
    target_labels = []
    if not has_off:
        target_labels = [l['name'] for l in labels if l['name']]
    else:
        for l in labels:
            name = l['name']
            if any(st['op'] == 'text' and st['line'] in scn_only_lines for st in stmts_by_label.get(name, [])):
                target_labels.append(name)
        # 若 scn-only 文本不在任何标签下，也加入空标签块
        if any(st['op'] == 'text' and st['line'] in scn_only_lines for st in stmts_by_label.get('', [])):
            target_labels.insert(0, '')

    text_by_line = {t['line']: t for t in s['texts']}
    lines = []; lmap = []; conf_items = []; gaps = []
    def add(line, src_line, kind, label, conf, evidence='', gap=''):
        lines.append(line)
        lmap.append({'recon_line': len(lines), 'source_line': src_line, 'kind': kind, 'label': label, 'confidence': conf, 'evidence': evidence, 'gap_code': gap})

    add('# RECONSTRUCTED DRAFT FROM SCN-KS — NOT ORIGINAL SOURCE / NOT EXECUTABLE', '', 'header', '', 'low', 'SCN reconstruction; see confidence/gaps')
    add('# book: %s  official_bs5: %s' % (book, 'YES' if has_off else 'NO (after-only)'), '', 'header', '', 'high')
    add('# base: %s' % os.path.basename(ks_path), '', 'header', '', 'high')
    add('# legend: [HIGH]=directly in SCN-KS; [MEDIUM]=normalized/needs mapping; [LOW][GAP]=absent/ambiguous, NOT invented', '', 'header', '', 'high')
    add('# official BS5 is immutable and NOT modified; this file is a reconstruction draft only.', '', 'header', '', 'high')
    if has_off:
        add('# scope: labels containing SCN-only (R18/adult) text; official-aligned lines kept as context.', '', 'header', '', 'medium')
    else:
        add('# scope: full book (no official BS5 counterpart); all text is SCN-derived reconstruction.', '', 'header', '', 'medium')

    label_set = set(target_labels)
    for lname in target_labels:
        st_list = stmts_by_label.get(lname, [])
        if not st_list and lname == '':
            st_list = s['statements'][:0]
        # 本块内是否含 scn-only text
        has_only = any(st['op'] == 'text' and st['line'] in scn_only_lines for st in st_list)
        # 官方本只保留 R18/after 实际范围（首条 scn-only 文本前 2 条到末条 scn-only 文本），避免把整段官方上下文当重建稿
        if has_only and has_off:
            idxs = [i for i, st in enumerate(st_list) if st['op'] == 'text' and st['line'] in scn_only_lines]
            if idxs:
                st_list = st_list[max(0, idxs[0] - 2):idxs[-1] + 1]
        # 块内缺口说明（不臆造内容）
        if lname:
            gaps.append({'book': book, 'code': 'LABEL_FIRST_TEXT_GAP_CANDIDATE', 'scn_line': next((st['line'] for st in st_list), ''), 'label': lname,
                         'severity': 'low', 'detail': 'SCN 反编译可能吞掉标签后第一条正文；本块首句需与官方/原始字节码核对，不可假定完整'})
        # 分支/控制流缺口：书内存在 _sel/_A/_B/_com 标签或官方缺陷有 select/if/jump
        lb_names = [l['name'] for l in labels]
        branch_like = any(re.search(r'(_sel|select\d*|_\d+[AB]|_com)$', n) for n in lb_names)
        if branch_like and has_only:
            gaps.append({'book': book, 'code': 'BRANCH_CONTROL_FLOW_GAP', 'scn_line': next((st['line'] for st in st_list), ''), 'label': lname,
                         'severity': 'high', 'detail': 'SCN dump 无 select/if/jump/lwrk/gflg；该分支段控制流与选项文本无法从 dump 恢复，需官方 BS5 或改进反编译器'})
        # 多声道缺口：SCN 全部 voice0；任意 R18 块都可能丢 voice1..7
        if has_only:
            gaps.append({'book': book, 'code': 'MULTIVOICE_COLLAPSED', 'scn_line': next((st['line'] for st in st_list), ''), 'label': lname,
                         'severity': 'medium', 'detail': 'SCN 把 voice1..7 折叠为 voice0；若原段为多人/多语音，本重建稿只保留剩余 basename，另一声道缺失'})
        # 显式保留本块标签行（切片可能从标签之后开始）
        if lname and not (st_list and st_list[0]['op'] == 'label'):
            lline = next((l['line'] for l in labels if l['name'] == lname), '')
            add('*%s  # @SCN L%s | [HIGH][LABEL]' % (lname, lline), lline, 'label', lname, 'high', 'SCN label directly present', '')
        for st in st_list:
            is_only = st['op'] == 'text' and st['line'] in scn_only_lines
            outs = emit_statement(st, is_only, text_by_line)
            for txt, kind, conf, ev, gap in outs:
                add(txt, st['line'], kind, lname, conf, ev, gap)
                if gap:
                    gaps.append({'book': book, 'code': gap, 'scn_line': st['line'], 'label': lname, 'severity': 'medium', 'detail': ev})
                conf_items.append({'item_id': '%s:%d:%s' % (book, st['line'], kind), 'book': book, 'kind': kind, 'scn_line': st['line'],
                                   'recon_line': len(lines), 'confidence': conf, 'evidence': ev, 'gap_code': gap})
        add('', '', 'blank', lname, 'high')

    # 全局缺口：SCN 快照/cg_sflag 噪声
    if s.get('runtime_snapshot_lines'):
        gaps.append({'book': book, 'code': 'SNAPSHOT_IGNORED', 'scn_line': '', 'label': '', 'severity': 'medium',
                     'detail': 'SCN data= 运行时快照 %d 行整体跳过（非源命令）' % s['runtime_snapshot_lines']})
    if s['assets'].get('cg_sflags'):
        gaps.append({'book': book, 'code': 'CG_SFLAG_IGNORED', 'scn_line': '', 'label': '', 'severity': 'low',
                     'detail': 'SCN cg_* 图鉴/已读 sflag %d 条不作为显示命令' % len(s['assets']['cg_sflags'])})

    # 写文件
    frag_path = os.path.join(out_dir, '%s.r18_after_fragment.source.txt' % book)
    open(frag_path, 'w', encoding='utf-8', newline='\n').write('\n'.join(lines) + '\n')
    write_tsv(os.path.join(out_dir, '%s.confidence.tsv' % book), ['item_id', 'book', 'kind', 'scn_line', 'recon_line', 'confidence', 'evidence', 'gap_code'], conf_items)
    write_tsv(os.path.join(out_dir, '%s.gaps.tsv' % book), ['book', 'code', 'scn_line', 'label', 'severity', 'detail'], gaps)
    ir = {
        'schema_version': 'source-ir/1.2-restoration', 'book': book,
        'source': {'kind': 'scn_ks_reconstruction', 'path': ks_path, 'sha256': hashlib.sha256(open(ks_path, 'rb').read()).hexdigest(),
                   'line_count': s['source']['line_count'], 'encoding': 'utf-8-sig'},
        'restoration': {'stage': 'r18_rebuild', 'base_kind': 'scn_ks', 'confidence_default': 'mixed',
                        'notice': 'RECONSTRUCTED DRAFT FROM SCN-KS — NOT ORIGINAL SOURCE. Select/if/jump/multi-voice/label-first gaps are marked low/unknown and not invented.',
                        'reconstructed_file': os.path.basename(frag_path), 'base_sha256': hashlib.sha256(open(ks_path, 'rb').read()).hexdigest(),
                        'has_official_bs5': has_off, 'official_bs5_path': off_path},
        'target_labels': target_labels, 'scn_only_text_lines': sorted(scn_only_lines),
        'line_map': lmap, 'confidence_items': conf_items, 'gaps': gaps,
        'stats': {'scn_texts': len(s['texts']), 'official_texts': official_texts, 'official_matched': matched,
                  'official_only': official_only, 'scn_only_texts': len(scn_only_lines), 'fragment_lines': len(lines),
                  'high': sum(1 for x in conf_items if x['confidence'] == 'high'),
                  'medium': sum(1 for x in conf_items if x['confidence'] == 'medium'),
                  'low': sum(1 for x in conf_items if x['confidence'] == 'low'),
                  'gaps': len(gaps)},
        'texts': [t for t in s['texts'] if t['line'] in scn_only_lines],
    }
    json.dump(ir, open(os.path.join(out_dir, '%s.r18_after_fragment.ir.json' % book), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    rep = []
    rep.append('# %s R18/after 重建报告（SCN-KS，非原稿）\n' % book)
    rep.append('- 官方 BS5：%s' % ('有（只读底本，不修改）' if has_off else '无（after-only 全本重建）'))
    rep.append('- SCN 文本 %d；官方文本 %d；SCN-only 文本 %d；片段行数 %d' % (len(s['texts']), official_texts, len(scn_only_lines), len(lines)))
    rep.append('- 置信度条目：high %d / medium %d / low %d；缺口 %d 条' % (ir['stats']['high'], ir['stats']['medium'], ir['stats']['low'], len(gaps)))
    rep.append('- **本文件为从 SCN 反编译 KS 重建的草稿，不是原始脚本**；`select/if/jump`、`voice1..7`、标签后首句等硬缺口标 [LOW][GAP]，未补写猜测内容。')
    if s.get('runtime_snapshot_lines'):
        rep.append('- 已跳过 `data=` 运行时快照 %d 行；`cg_*` %d 行仅作图鉴 sflag，不作显示指令。' % (s['runtime_snapshot_lines'], len(s['assets'].get('cg_sflags', []))))
    if gaps:
        from collections import Counter
        c = Counter(g['code'] for g in gaps)
        rep.append('- 缺口分布：' + '；'.join('%s=%d' % kv for kv in c.most_common()))
    rep.append('- 产物：`%s.r18_after_fragment.source.txt`、`%s.r18_after_fragment.ir.json`、`%s.confidence.tsv`、`%s.gaps.tsv`' % (book, book, book, book))
    open(os.path.join(out_dir, '%s.report.md' % book), 'w', encoding='utf-8', newline='\n').write('\n'.join(rep) + '\n')
    return {
        'book': book, 'official_exists': 'yes' if has_off else 'no', 'scn_texts': len(s['texts']), 'official_texts': official_texts,
        'matched': matched, 'official_only': official_only, 'scn_only_texts': len(scn_only_lines), 'fragment_lines': len(lines),
        'target_labels': ';'.join(target_labels), 'high': ir['stats']['high'], 'medium': ir['stats']['medium'], 'low': ir['stats']['low'],
        'gaps': len(gaps), '_gaps': gaps,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='')
    a = ap.parse_args()
    only = set(x.strip() for x in a.only.split(',') if x.strip())
    os.makedirs(OUT_ROOT, exist_ok=True); os.makedirs(REPORT_DIR, exist_ok=True)
    inv = []; all_gaps = []
    for p in sorted(glob.glob(os.path.join(KS_DIR, '*.ks'))):
        b = book_id(os.path.basename(p))
        if only and b not in only:
            continue
        r = build_one(p)
        all_gaps.extend(r.pop('_gaps'))
        inv.append(r)
        print('B %s official=%s scn_only=%d fragment_lines=%d high=%d med=%d low=%d gaps=%d' % (
            b, r['official_exists'], r['scn_only_texts'], r['fragment_lines'], r['high'], r['medium'], r['low'], r['gaps']))
    if not only:
        write_tsv(os.path.join(REPORT_DIR, 'r18_rebuild_inventory.tsv'),
                  ['book', 'official_exists', 'scn_texts', 'official_texts', 'matched', 'official_only', 'scn_only_texts', 'fragment_lines', 'target_labels', 'high', 'medium', 'low', 'gaps'], inv)
        write_tsv(os.path.join(REPORT_DIR, 'r18_rebuild_gaps.tsv'), ['book', 'code', 'scn_line', 'label', 'severity', 'detail'], all_gaps)
        print('TOTAL r18_rebuild', len(inv), 'gaps', len(all_gaps))


if __name__ == '__main__':
    main()