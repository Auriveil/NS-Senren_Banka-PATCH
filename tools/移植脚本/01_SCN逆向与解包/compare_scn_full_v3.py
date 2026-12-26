# -*- coding: utf-8 -*-
"""Steam vs Switch 剧本指令层全量对比（v3）
SW 源: scn_all (Switch 本体, 4语言)
ST 源: output/r18_ks_full (Steam R18 补丁全量, 5语言含韩语)
修: 文本行行首 \x12 控制符
"""
import os, re, sys, csv
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

SW_DIR = r'<WORK_ROOT>\work\switch\scn_all'
ST_DIR = r'<WORK_ROOT>\output\r18_ks_full'
OUT_CSV = r'<WORK_ROOT>\work\switch\compare_steam_switch_v3.csv'

RE_VOICE0 = re.compile(r'voice0\s+([^\s,]+)')
RE_BGM_LINE = re.compile(r'^bgm_([^\s,]+)')
RE_CG = re.compile(r'cg_([^\s,]+)')
RE_BG = re.compile(r'imageFile=file=([^,\s]+)')
RE_BGM_SW = re.compile(r'name=bgm,replay=filename=([^,\s]+)')
RE_TRANS = re.compile(r'trans=method=([^,\s]+)')
RE_TEXT = re.compile(r'^\x12?【(.+?)】：')
RE_SEL = re.compile(r'select|@sel|\[sel')

def scene_key(fn):
    m = re.match(r'^(\d{3}[ab]?)', fn)
    return m.group(1) if m else None

def analyze(path):
    st = dict(voice0=0, voice0_uniq=0, bgm_play=0, bgm_play_uniq=0, bgm_sw=0,
              cg=0, cg_ev=0, cg_stand=0, bg=0, bg_uniq=0, se=0, lse=0,
              trans=0, msgoff=0, del_=0, text=0, chapter=0, sel=0)
    v0s = set(); bgms = set(); bgs = set()
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        for line in f:
            m = RE_VOICE0.search(line)
            if m:
                st['voice0'] += 1; v0s.add(m.group(1)); continue
            m = RE_BGM_LINE.match(line)
            if m:
                st['bgm_play'] += 1; bgms.add(m.group(1)); continue
            if line.startswith('chapter '):
                st['chapter'] += 1; continue
            if RE_TEXT.match(line):
                st['text'] += 1
            if RE_SEL.search(line):
                st['sel'] += 1
            is_env = 'envupdate' in line
            if is_env:
                if RE_BGM_SW.search(line): st['bgm_sw'] += 1
                if ',se,se,' in line: st['se'] += 1
                if ',lse,loopse,' in line: st['lse'] += 1
                for mm in RE_CG.finditer(line):
                    nm = mm.group(1)
                    st['cg'] += 1
                    if nm.startswith('ev') and not nm.endswith('.stand'):
                        st['cg_ev'] += 1
                    else:
                        st['cg_stand'] += 1
                for mm in RE_BG.finditer(line):
                    bgs.add(mm.group(1))
                for mm in RE_TRANS.finditer(line):
                    st['trans'] += 1
                if 'msgoff' in line: st['msgoff'] += 1
                if ',del,' in line: st['del_'] += 1
            else:
                for mm in RE_CG.finditer(line):
                    nm = mm.group(1)
                    st['cg'] += 1
                    if nm.startswith('ev') and not nm.endswith('.stand'):
                        st['cg_ev'] += 1
                    else:
                        st['cg_stand'] += 1
                if 'msgoff' in line: st['msgoff'] += 1
                if ',del,' in line: st['del_'] += 1
    st['voice0_uniq'] = len(v0s); st['bgm_play_uniq'] = len(bgms)
    st['bg_uniq'] = len(bgs)
    return st

sw_files = {scene_key(fn): os.path.join(SW_DIR, fn) for fn in os.listdir(SW_DIR)
            if fn.endswith('_real.txt') and scene_key(fn)}
st_files = {scene_key(fn): os.path.join(ST_DIR, fn) for fn in os.listdir(ST_DIR)
            if fn.endswith('_real.txt') and scene_key(fn)}

all_keys = sorted(set(sw_files) | set(st_files),
                  key=lambda x: (int(re.match(r'\d+', x).group()), x))
print('场景数: Switch=%d  Steam=%d  并集=%d' % (len(sw_files), len(st_files), len(all_keys)))
print('仅在 Switch: %s' % sorted(set(sw_files)-set(st_files)))
print('仅在 Steam : %s' % sorted(set(st_files)-set(sw_files)))

rows = []
for k in all_keys:
    a = analyze(sw_files[k]) if k in sw_files else None
    b = analyze(st_files[k]) if k in st_files else None
    rows.append((k, a, b))

dims = ['voice0','voice0_uniq','bgm_play','bgm_play_uniq','bgm_sw','cg','cg_ev','cg_stand',
        'bg_uniq','se','lse','trans','msgoff','del_','text','chapter','sel']
with open(OUT_CSV, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    hdr = []
    for d in dims:
        hdr += ['sw_'+d, 'st_'+d, 'd_'+d]
    w.writerow(['scene'] + hdr)
    for k, a, b in rows:
        def g(x, key): return x[key] if x else 0
        row = [k]
        for d in dims:
            row += [g(a,d), g(b,d), g(a,d)-g(b,d)]
        w.writerow(row)

print('\n==== 全量汇总（维度: 仅Switch 仅Steam 共同差异SW-ST）====')
for d in dims:
    only_sw = sum(g(a,d) for k,a,b in rows if a and not b)
    only_st = sum(g(b,d) for k,a,b in rows if b and not a)
    common = sum(g(a,d)-g(b,d) for k,a,b in rows if a and b)
    print('%-14s 仅Switch=%-6d 仅Steam=%-6d 共同差值=%-7d' % (d, only_sw, only_st, common))

print('\n==== 差异 TOP 场景（含 H 段删减最重的）====')
diffs = []
for k, a, b in rows:
    if a and b:
        diffs.append((k, sum(abs(g(a,d)-g(b,d)) for d in dims)))
diffs.sort(key=lambda x: -x[1])
for k, s in diffs[:15]:
    a, b = next((a,b) for kk,a,b in rows if kk==k)
    print('  %s diff=%d  voice=%d/%d  cg_ev=%d/%d  bgU=%d/%d  trans=%d/%d  text=%d/%d  sel=%d/%d' % (
        k, s, a['voice0'], b['voice0'], a['cg_ev'], b['cg_ev'], a['bg_uniq'], b['bg_uniq'],
        a['trans'], b['trans'], a['text'], b['text'], a['sel'], b['sel']))

print('\nCSV: ' + OUT_CSV)
