# -*- coding: utf-8 -*-
"""三轨对齐：官方BS5 / 移植BS5 ↔ SCN反编译KS。
输出：*_alignment.tsv（以SCN序号为骨架的三轨对照）、*_alignment.json、*_summary.json、
      official_vs_ported.diff。
只读，不改任何脚本。
"""
import argparse, difflib, io, json, os, re, sys
if __name__ == '__main__':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')


def norm_ja(s):
    s = (s or '').replace('\u3000', ' ').replace('\r', '')
    s = re.sub(r'<style="[^"]*">(.*?)</style>', r'\1', s)
    s = re.sub(r'<[^>]+>', '', s)
    s = re.sub(r'\[([^\]]*)\]', '', s)
    s = re.sub(r'\s+', '', s)
    return s


def bigrams(s):
    return {s[i:i + 2] for i in range(len(s) - 1)} if len(s) > 1 else ({s} if s else set())


def similar(a, b):
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    A, B = bigrams(a), bigrams(b)
    if not A or not B:
        return 0.0
    return 2.0 * len(A & B) / (len(A) + len(B))


def align_texts(A, B, a_key='official', b_key='scn'):
    """Needleman-Wunsch；score: match sim/voice, gap -0.36."""
    n, m = len(A), len(B)
    gap = -0.36
    # dp 只存分数，方向回溯
    prev = [gap * j for j in range(m + 1)]
    tb = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        cur = [gap * i] + [0.0] * m
        tb[i][0] = 2
        a = A[i - 1]
        aj = norm_ja(a.get('text', ''))
        av = a.get('voice')
        for j in range(1, m + 1):
            b = B[j - 1]
            bj = norm_ja(b.get('text', ''))
            bv = b.get('voice')
            sim = similar(aj, bj)
            score = sim * 1.0
            if av and bv:
                if av == bv:
                    score += 0.18
                else:
                    score -= 0.25
            diag = prev[j - 1] + score
            up = prev[j] + gap
            left = cur[j - 1] + gap
            if diag >= up and diag >= left:
                cur[j] = diag; tb[i][j] = 1
            elif up >= left:
                cur[j] = up; tb[i][j] = 2
            else:
                cur[j] = left; tb[i][j] = 3
        prev = cur
    i, j = n, m
    pairs = []
    while i > 0 or j > 0:
        d = tb[i][j]
        if i > 0 and j > 0 and d == 1:
            pairs.append((i - 1, j - 1, 'match'))
            i -= 1; j -= 1
        elif i > 0 and (j == 0 or d == 2):
            pairs.append((i - 1, None, 'a_only'))
            i -= 1
        else:
            pairs.append((None, j - 1, 'b_only'))
            j -= 1
    pairs.reverse()
    # 给 match 计算置信度
    out = []
    for ia, ib, st in pairs:
        rec = {'a_idx': ia, 'b_idx': ib, 'status': st}
        if st == 'match':
            a, b = A[ia], B[ib]
            rec['sim'] = round(similar(norm_ja(a.get('text', '')), norm_ja(b.get('text', ''))), 4)
            rec['voice_match'] = (a.get('voice') == b.get('voice')) if (a.get('voice') or b.get('voice')) else None
        out.append(rec)
    return out


def norm_asset(x):
    return (x or '').strip().lower()


def compare_assets(o, s):
    res = {}
    for k in ['scenes', 'sprites', 'bustshots', 'bgm', 'se', 'voices', 'cg_sflags']:
        oa = {norm_asset(x) for x in o.get('assets', {}).get(k, [])}
        sa = {norm_asset(x) for x in s.get('assets', {}).get(k, [])}
        res[k] = {
            'official_count': len(oa), 'scn_count': len(sa),
            'only_official': sorted(oa - sa)[:80], 'only_scn': sorted(sa - oa)[:80],
            'only_official_total': len(oa - sa), 'only_scn_total': len(sa - oa),
            'shared': len(oa & sa),
        }
    return res


def compare_flow(o, s):
    return {
        'official_labels': [l['name'] for l in o.get('labels', [])],
        'scn_labels': [l['name'] for l in s.get('labels', [])],
        'official_selects': o.get('flow', {}).get('selects', []),
        'scn_selects': s.get('flow', {}).get('selects', []),
        'official_ifs': o.get('flow', {}).get('ifs', []),
        'scn_ifs': s.get('flow', {}).get('ifs', []),
        'official_jumps': o.get('flow', {}).get('jumps', []),
        'scn_jumps': s.get('flow', {}).get('jumps', []),
        'scn_missing_flow_ops': s.get('flow', {}).get('missing_flow_ops', []),
    }


def text_cell(t, side):
    if not t:
        return ''
    return t.get('text', '').replace('\t', ' ').replace('\n', '\\n')


def build_rows(o, s, p):
    # SCN 作骨架；对齐 official->scn, ported->scn
    a_o = align_texts(o['texts'] if o else [], s['texts'], 'official', 'scn') if o else []
    a_p = align_texts(p['texts'] if p else [], s['texts'], 'ported', 'scn') if p else []
    o2s, p2s = {}, {}
    for r in a_o:
        if r['status'] == 'match':
            o2s[r['b_idx']] = (r['a_idx'], r['sim'], r['voice_match'])
    for r in a_p:
        if r['status'] == 'match':
            p2s[r['b_idx']] = (r['a_idx'], r['sim'], r['voice_match'])
    rows = []
    for j, b in enumerate(s['texts']):
        om = o2s.get(j); pm = p2s.get(j)
        ot = o['texts'][om[0]] if (o and om) else None
        pt = p['texts'][pm[0]] if (p and pm) else None
        cat = []
        if ot: cat.append('official')
        if pt: cat.append('ported')
        cat.append('scn')
        rows.append({
            'scn_line': b['line'], 'scn_label': b.get('label', ''), 'scn_voice': b.get('voice') or '',
            'scn_text': text_cell(b, 'scn'),
            'official_line': ot['line'] if ot else '', 'official_label': ot.get('label', '') if ot else '',
            'official_voice': (ot.get('voice') or '') if ot else '', 'official_text': text_cell(ot, 'official'),
            'official_sim': om[1] if om else '', 'official_voice_match': om[2] if om else '',
            'ported_line': pt['line'] if pt else '', 'ported_label': pt.get('label', '') if pt else '',
            'ported_voice': (pt.get('voice') or '') if pt else '', 'ported_text': text_cell(pt, 'ported'),
            'ported_sim': pm[1] if pm else '', 'ported_voice_match': pm[2] if pm else '',
            'category': '+'.join(cat),
        })
    # 只在 official / ported 出现的文本
    for r in a_o:
        if r['status'] == 'a_only' and o:
            t = o['texts'][r['a_idx']]
            rows.append({'scn_line': '', 'scn_label': '', 'scn_voice': '', 'scn_text': '',
                         'official_line': t['line'], 'official_label': t.get('label', ''), 'official_voice': t.get('voice') or '',
                         'official_text': text_cell(t, 'official'), 'official_sim': '', 'official_voice_match': '',
                         'ported_line': '', 'ported_label': '', 'ported_voice': '', 'ported_text': '',
                         'ported_sim': '', 'ported_voice_match': '', 'category': 'official_only'})
    for r in a_p:
        if r['status'] == 'a_only' and p:
            t = p['texts'][r['a_idx']]
            rows.append({'scn_line': '', 'scn_label': '', 'scn_voice': '', 'scn_text': '',
                         'official_line': '', 'official_label': '', 'official_voice': '', 'official_text': '',
                         'official_sim': '', 'official_voice_match': '',
                         'ported_line': t['line'], 'ported_label': t.get('label', ''), 'ported_voice': t.get('voice') or '',
                         'ported_text': text_cell(t, 'ported'), 'ported_sim': '', 'ported_voice_match': '',
                         'category': 'ported_only'})
    return rows, a_o, a_p


def summarize(o, s, p, a_o, a_p, rows):
    def stats(a):
        return {'match': sum(1 for x in a if x['status'] == 'match'), 'a_only': sum(1 for x in a if x['status'] == 'a_only'),
                'b_only': sum(1 for x in a if x['status'] == 'b_only')}
    sumry = {
        'texts': {'official': len(o['texts']) if o else None, 'scn': len(s['texts']), 'ported': len(p['texts']) if p else None},
        'align_official_scn': stats(a_o), 'align_ported_scn': stats(a_p),
        'rows': len(rows),
        'scn_only_both': sum(1 for r in rows if r['category'] == 'scn'),
        'official_plus_scn': sum(1 for r in rows if 'official' in r['category'] and 'scn' in r['category']),
        'ported_plus_scn': sum(1 for r in rows if 'ported' in r['category'] and 'scn' in r['category']),
        'all_three': sum(1 for r in rows if r['category'] == 'official+ported+scn'),
        'official_only': sum(1 for r in rows if r['category'] == 'official_only'),
        'ported_only': sum(1 for r in rows if r['category'] == 'ported_only'),
        'official_voice_mismatch': [r for r in rows if 'official' in r['category'] and 'scn' in r['category'] and r['official_voice_match'] is False][:40],
        'ported_voice_mismatch': [r for r in rows if 'ported' in r['category'] and 'scn' in r['category'] and r['ported_voice_match'] is False][:40],
        'low_sim_official': [r for r in rows if r['official_sim'] != '' and float(r['official_sim']) < 0.75][:40],
        'low_sim_ported': [r for r in rows if r['ported_sim'] != '' and float(r['ported_sim']) < 0.75][:40],
    }
    if o:
        sumry['flow_official_scn'] = compare_flow(o, s)
        sumry['assets_official_scn'] = compare_assets(o, s)
    if p:
        sumry['flow_ported_scn'] = compare_flow(p, s)
        sumry['assets_ported_scn'] = compare_assets(p, s)
    sumry['scn_anomalies'] = s.get('anomalies', [])[:40]
    return sumry


def write_diff(a, b, path, fromfile, tofile):
    al = open(a['source']['path'], encoding='utf-8-sig', errors='replace').read().splitlines()
    bl = open(b['source']['path'], encoding='utf-8-sig', errors='replace').read().splitlines()
    d = list(difflib.unified_diff(al, bl, fromfile=fromfile, tofile=tofile, n=2))
    open(path, 'w', encoding='utf-8', newline='\n').write('\n'.join(d) + '\n')
    return len(d)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--book', required=True)
    ap.add_argument('--official', default=None)
    ap.add_argument('--ported', default=None)
    ap.add_argument('--scn', required=True)
    ap.add_argument('--out-dir', required=True)
    a = ap.parse_args()
    o = json.load(open(a.official, encoding='utf-8')) if a.official else None
    p = json.load(open(a.ported, encoding='utf-8')) if a.ported else None
    s = json.load(open(a.scn, encoding='utf-8'))
    os.makedirs(a.out_dir, exist_ok=True)
    rows, a_o, a_p = build_rows(o, s, p)
    sumry = summarize(o, s, p, a_o, a_p, rows)
    fields = ['category', 'scn_line', 'scn_label', 'scn_voice', 'scn_text',
              'official_line', 'official_label', 'official_voice', 'official_text', 'official_sim', 'official_voice_match',
              'ported_line', 'ported_label', 'ported_voice', 'ported_text', 'ported_sim', 'ported_voice_match']
    tsv = os.path.join(a.out_dir, '%s_alignment.tsv' % a.book)
    with open(tsv, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\t'.join(fields) + '\n')
        for r in rows:
            f.write('\t'.join(str(r.get(k, '')) for k in fields) + '\n')
    json.dump({'book': a.book, 'summary': sumry, 'rows': rows}, open(os.path.join(a.out_dir, '%s_alignment.json' % a.book), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    json.dump(sumry, open(os.path.join(a.out_dir, '%s_summary.json' % a.book), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('%s rows=%d official->scn match=%d official_only=%d scn_only=%d ported->scn match=%d ported_only=%d' % (
        a.book, len(rows), sumry['align_official_scn']['match'], sumry['align_official_scn']['a_only'], sumry['align_official_scn']['b_only'],
        sumry['align_ported_scn']['match'], sumry['align_ported_scn']['a_only']))
    if o and p:
        n = write_diff(o, p, os.path.join(a.out_dir, '%s_official_vs_ported.diff' % a.book), 'official', 'ported')
        print('diff lines official vs ported:', n)


if __name__ == '__main__':
    main()
