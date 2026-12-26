# -*- coding: utf-8 -*-
"""只读校验：对重写后的 BS5 做静态检查（不修改文件）。
用法: python lint_bs5.py <bs5路径> [--key 110]
检查项：
 1 文本行四语字段数(=4段)、JP 字段非空
 2 指令首词是否在官方语料词表内（未知词报警）
 3 if/endif 配平、label 与 jump 目标存在
 4 @OpenArchive/@CloseArchive 配对；spriteN 引用的 ev 图层名存在于 全图包差分位置参数.json；ev 包是否已 Open
 5 voice 编号是否来自反编译 KS（书籍级）
 6 正文覆盖率：与 KS 文本序列做对齐，报告缺行/多行/顺序错位
 7 Cutin / cut_y_sprite / erase 等已知风险点清单（供人工复核）
"""
import os, re, sys, io, glob, ast, json, difflib, argparse
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

ROOT = r'<PROJECT_ROOT>'
OFFICIAL = os.path.join(ROOT, 'switch代码')
REF = r'<GAME_BASE_DIR>/patch5.dat_unpack/scripts'
KS_DIR = os.path.join(ROOT, 'steam解包KS')
EVJSON = r'<GAME_BASE_DIR>/全图包差分位置参数.json'

def build_vocab():
    v = set()
    for d in (OFFICIAL, REF):
        for p in glob.glob(os.path.join(d, '*.bs5')):
            for ln in open(p, encoding='utf-8-sig', errors='replace'):
                s = ln.strip()
                if not s or '\u2402' in s: continue
                m = re.match(r'^\.?([A-Za-z@][A-Za-z0-9@_]*)', s)
                if m: v.add(m.group(1))
    return v

def build_ev():
    d = json.load(open(EVJSON, encoding='utf-8'))
    layers = set(); pics = set()
    for k, im in d['images'].items():
        pics.add(k)
        for l in im['layers']:
            layers.add(l['name'])
    return layers, pics

def ks_texts(key):
    fs = [p for p in glob.glob(os.path.join(KS_DIR, '*.ks')) if os.path.basename(p).startswith(key)]
    if not fs: return [], set()
    texts = []; voices = set()
    for ln in open(fs[0], encoding='utf-8', errors='replace'):
        s = ln.strip().strip('\x12').strip()
        if s.startswith('【'):
            m = re.match(r'^【(.*?)】：(\[\[.*\]\])$', s)
            if m:
                try:
                    arr = ast.literal_eval(m.group(2))
                    t = arr[0][1] if arr else ''
                except Exception:
                    t = s[s.find('】：')+2:]
                texts.append(t)
        else:
            for mm in re.finditer(r'voice\d*\s+([^\s,]+)', s):
                voices.add(mm.group(1))
    # 反编译 dump 里 voice 编号形如 yos110_001；另有 loopvoice 'voice yoshino_loop_401'
    return texts, voices

def norm(t):
    # BS5: 去掉 ruby 注音(整段) 与其它标签；KS: 去掉 [xxx] 假名注音与 %NN; 控制码；统一空白与引号
    t = re.sub(r'<style="rt\d+">.*?</style>', '', t)
    t = re.sub(r'<style="[^"]*">', '', t)
    t = re.sub(r'</style>', '', t)
    t = re.sub(r'<[^>]+>', '', t)
    t = re.sub(r'\[[^\]]*\]', '', t)
    t = re.sub(r's?%[-+0-9]*;', '', t)
    t = re.sub(r'[\s\u3000「」“”"]', '', t)
    return t

def strip_ruby_from_ks(t):
    # KS 文本里 ruby 用 <...> 或其它标记？dump 里常见 [[rb:...]] 之类，保守去掉成对标签
    t = re.sub(r'<[^>]+>', '', t)
    t = re.sub(r'\[\[rb:([^,>]+)[,>][^\]]*\]\]', r'\1', t)
    return t

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('path')
    ap.add_argument('--key', default=None)
    ap.add_argument('--max', type=int, default=40)
    a = ap.parse_args()
    raw = open(a.path, 'rb').read()
    if raw.startswith(b'\xef\xbb\xbf'): pass
    else: print('[WARN] 无 UTF-8 BOM')
    txt = raw.decode('utf-8-sig', errors='replace')
    crlf = raw.count(b'\r\n'); lf = raw.count(b'\n')
    if lf and crlf < lf * 0.9: print('[WARN] 行尾不是 CRLF (%d/%d)' % (crlf, lf))
    lines = txt.replace('\r\n', '\n').split('\n')
    key = a.key or (re.match(r'^(\d+[a-z]?)', os.path.basename(a.path)) or [None, None])[1]
    vocab = build_vocab()
    ev_layers, ev_pics = build_ev()
    kstexts, ksvoices = ks_texts(key) if key else ([], set())

    probs = []; warns = []; notes = []
    labels = set()
    for i, ln in enumerate(lines):
        s = ln.strip()
        if s and not s.startswith('.') and not s.startswith('@') and '\u2402' not in s and re.match(r'^[A-Za-z0-9_\u3040-\u30ff\u4e00-\u9fff]+:{1,2}$', s):
            labels.add(s.rstrip(':'))

    open_arcs = set(); depth = 0; texts = []; cutin = 0; cuty = 0
    sprite_parts = 0
    for i, ln in enumerate(lines):
        s = ln.strip()
        no = i + 1
        if not s: continue
        if '\u2402' in s and not s.startswith('@'):
            # 文本行（@SetChapterName 等指令行内嵌多语字段是官方合法写法，不按文本行校验）
            if not s.startswith('\u2402'):
                probs.append((no, '文本行不以 ␂ 开头'))
            segs = s.split('\u2402')
            if len(segs) != 5:
                probs.append((no, '文本字段数=%d(应为4)' % (len(segs) - 1)))
            if len(segs) > 2:
                jp = segs[2]
                j = jp.find('】：')
                texts.append(jp[j+2:] if j >= 0 else jp)
            continue
        if s.startswith('if '):
            depth += 1; continue
        if s.startswith('elsif ') or s == 'else':
            continue
        if s.startswith('endif'):
            depth -= 1
            if depth < 0: probs.append((no, 'endif 多余'))
            continue
        if s.startswith('@OpenArchive'):
            open_arcs.add(s.split()[-1])
        elif s.startswith('@CloseArchive'):
            m = s.split()[-1]
            if m not in open_arcs: warns.append((no, '@CloseArchive %s 未先 Open' % m))
            open_arcs.discard(m)
        elif s.startswith('@ShowCutin') or s.startswith('@ScrollCutin') or s.startswith('@RestoreCutin'):
            cutin += 1
        if 'cut_y_sprite' in s: cuty += 1
        if s.startswith('jump '):
            tgt = s.split()[1].lstrip(':')
            if not tgt.endswith('.ks') and tgt not in labels and not tgt.startswith('main'):
                warns.append((no, 'jump 目标 label 未找到: ' + tgt))
        # 指令词表
        m = re.match(r'^\.?([A-Za-z@][A-Za-z0-9@_]*)', s)
        if m and m.group(1) not in vocab and m.group(1) not in labels:
            probs.append((no, '未知指令/词: ' + m.group(1)))
            continue
        # sprite ev 图层
        ms = re.match(r'^\.?sprite\d+\s+(.*)$', s)
        if ms:
            body = ms.group(1).split()
            if body and body[0] == 'erase': pass
            elif body and body[0] == 'change': pass
            else:
                tok = body[0]
                for part in tok.split('+'):
                    part = part.split('>')[0]
                    if part.startswith('ev') or '/' in part:
                        sprite_parts += 1
                        if part not in ev_layers:
                            probs.append((no, 'ev 图层不存在: ' + part))
                        arc = part.split('/')[0]
                        if arc not in open_arcs:
                            warns.append((no, 'sprite 使用 %s 但该包未 @OpenArchive' % arc))
        # voice
        mv = re.match(r'^voice\d+\s+(\S+)', s)
        if mv and ksvoices:
            vid = mv.group(1)
            if vid.split('/')[-1] not in ksvoices and not vid.startswith('system/'):
                warns.append((no, 'voice 编号不在 KS: ' + vid))

    if depth != 0: probs.append((0, 'if/endif 不配平 depth=%d' % depth))
    if open_arcs: warns.append((0, '未关闭的 Archive: ' + ','.join(sorted(open_arcs))))

    # 覆盖率
    if kstexts:
        A = [norm(x) for x in kstexts]; B = [norm(x) for x in texts]
        sm = difflib.SequenceMatcher(None, A, B, autojunk=False)
        matched = sum(b.size for b in sm.get_matching_blocks())
        missing = []; extra = 0
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag in ('delete', 'replace'):
                missing += kstexts[i1:i2]
            if tag in ('insert', 'replace'):
                extra += max(0, (j2 - j1) - (i2 - i1))
        print('覆盖率: KS=%d 行, 产出=%d 行, 匹配=%d (%.1f%%), 缺失=%d, 多出=%d' % (
            len(A), len(B), matched, 100.0 * matched / max(1, len(A)), len(missing), extra))
        for t in missing[:8]:
            print('  缺: ' + t[:70])
    print('统计: lines=%d text=%d cutin=%d cut_y=%d sprite_parts=%d' % (len(lines), len(texts), cutin, cuty, sprite_parts))
    if probs:
        print('--- 错误 %d ---' % len(probs))
        for no, m in probs[:a.max]: print('  L%d %s' % (no, m))
        if len(probs) > a.max: print('  ... 共%d条' % len(probs))
    else:
        print('错误: 无')
    if warns:
        print('--- 警告 %d ---' % len(warns))
        for no, m in warns[:a.max]: print('  L%d %s' % (no, m))
        if len(warns) > a.max: print('  ... 共%d条' % len(warns))
    return 0 if not probs else 1

if __name__ == '__main__':
    sys.exit(main())