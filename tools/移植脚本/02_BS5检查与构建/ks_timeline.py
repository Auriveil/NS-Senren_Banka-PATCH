# -*- coding: utf-8 -*-
"""只读：把反编译 KS dump 渲染成人可读的时间线（场景/文本/语音/立绘/CG/背景/音频变化）。
用法:
  python ks_timeline.py 110                # 整本
  python ks_timeline.py 110 --from 400 --to 520   # 只输出文本序号 [400,520) 区间
  python ks_timeline.py 110 --scene yos_part_11   # 只输出 label 含该串的分段
  python ks_timeline.py 110 --grep 文字    # 只输出含该文字的文本行(带序号)与邻近命令
"""
import os, re, sys, io, glob, argparse, ast
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
KS_DIR = os.path.join(ROOT, 'work', 'ks')

def load(key, ks_dir=None):
    fs = [p for p in glob.glob(os.path.join(ks_dir or KS_DIR, '*.ks')) if os.path.basename(p).startswith(key)]
    if not fs:
        print('NO KS', key); sys.exit(1)
    return fs[0]

def jp_text(s):
    m = re.match(r'^【(.*?)】：(\[\[.*\]\])$', s)
    if not m: return None
    try:
        arr = ast.literal_eval(m.group(2))
    except Exception:
        return (m.group(1), s[s.find('】：')+2:][:120])
    if not arr: return (m.group(1), '')
    return (m.group(1), arr[0][1])

def strip_ruby(t):
    # KS 文本里 ruby 以 <style="rt2">汉字</style> 形式出现，去掉标签保留正文
    t = re.sub(r'<style="rt2">(.*?)</style>', r'\1', t)
    t = re.sub(r'<[^>]+>', '', t)
    return t

def parse_env(u):
    """u = envupdate 的 update 段。返回可读摘要列表"""
    out = []
    # 按对象切：锚点为 class=xxx,link=...,name=yyy —— 把流切成每段包含其前面的属性
    anchors = list(re.finditer(r'class=(\w+),link=[^,]*,name=([^,\s]+)', u))
    segs = []
    for idx, m in enumerate(anchors):
        nxt = anchors[idx + 1].start() if idx + 1 < len(anchors) else len(u)
        pre = u[(anchors[idx - 1].end() if idx > 0 else 0):m.start()]
        seg = u[m.start():nxt]
        cls, name = m.group(1), m.group(2)
        d = {}
        # 后置属性（属于本对象）
        for k in ('imageFile', 'showmode', 'posName', 'order', 'xpos', 'ypos', 'zpos', 'filename', 'state', 'volume', 'loop', 'time', 'value', 'hideact', 'method', 'action', 'leveloffset', 'zoomy', 'zoomx', 'visvalue'):
            mm = re.search(r'(?<![A-Za-z])' + k + r'=([^,\s]+)', seg)
            if mm: d[k] = mm.group(1)
        for k in ('xpos', 'ypos', 'zpos', 'order', 'action', 'leveloffset', 'hideact', 'visvalue'):
            if k not in d:
                mm = re.search(r'(?<![A-Za-z])' + k + r'=([^,\s]+)', pre)
                if mm: d[k] = mm.group(1)
        if 'imageFile' in d:
            d['imageFile'] = d['imageFile'].replace('file=', '')
        mo = re.search(r'options=(.*?)(?=,(?:showmode|posName|name|redraw|trans|sync|time|state|volume|loop|method)\b|$)', seg)
        if mo: d['options'] = mo.group(1)
        tr = re.search(r'trans=(?:method=)?(\w+)', seg)
        if tr and tr.group(1) not in ('msgoff',): d['trans'] = tr.group(1)
        if 'trans=msgoff=true' in seg: d['msgoff'] = '1'
        if 'hideact' in seg and d.get('showmode') == '2': d['HIDE'] = '1'
        # 拼摘要
        if cls in ('stage', 'event', 'character', 'layer'):
            s = '%s %s' % (cls, name)
            for k in ('imageFile', 'options', 'posName', 'showmode', 'xpos', 'ypos', 'zpos', 'order', 'trans', 'time', 'HIDE'):
                if k in d: s += ' %s=%s' % (k, d[k])
            out.append('ENV ' + s)
        elif cls == 'bgm' or name == 'bgm':
            s = 'BGM'
            for k in ('filename', 'state', 'volume', 'loop', 'time'):
                if k in d: s += ' %s=%s' % (k, d[k])
            out.append(s)
        elif cls in ('se',) or name == 'se':
            s = 'SE'
            for k in ('filename', 'state', 'volume', 'time'):
                if k in d: s += ' %s=%s' % (k, d[k])
            out.append(s)
        elif cls in ('loopse', 'msgwin', 'face', 'env'):
            pass
        else:
            out.append('ENV[%s %s] %s' % (cls, name, {k: v for k, v in d.items() if k in ('imageFile','showmode','state','time','value','volume','filename')}))
    if not anchors:
        if 'name=bgm' in u or ',bgm,' in u:
            d = {}
            for k in ('filename', 'state', 'volume', 'loop', 'time'):
                mm = re.search(r'(?<![A-Za-z])' + k + r'=([^,\s]+)', u)
                if mm: d[k] = mm.group(1)
            out.append('BGM ' + ' '.join('%s=%s' % kv for kv in d.items()))
        elif 'replay=' in u and 'filename=' in u:
            d = {}
            for k in ('filename', 'state', 'volume', 'loop', 'time'):
                mm = re.search(r'(?<![A-Za-z])' + k + r'=([^,\s]+)', u)
                if mm: d[k] = mm.group(1)
            out.append('SE ' + ' '.join('%s=%s' % kv for kv in d.items()))
    # new,xxx,class 形式
    for mm in re.finditer(r'new,([^,]+),(character|event|stage|layer)', u):
        if 'class=' not in u: out.append('NEW %s %s' % (mm.group(2), mm.group(1)))
    if not out:
        for k in ('select', 'showdate', 'meswinchange'):
            if k in u: out.append('ENV ' + k)
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('key')
    ap.add_argument('--from', dest='frm', type=int, default=0)
    ap.add_argument('--to', dest='to', type=int, default=10**9)
    ap.add_argument('--scene', default=None)
    ap.add_argument('--grep', default=None)
    ap.add_argument('--ks-dir', default=None, help='KS dump 目录（默认仓库根 work/ks/）')
    a = ap.parse_args()
    path = load(a.key, a.ks_dir)
    tidx = 0
    scene = ''
    in_scene_print = True
    last_voice = ''
    pending = []
    lines = [l.strip().strip('\x12').strip() for l in open(path, encoding='utf-8', errors='replace')]

    def flush_pending():
        nonlocal pending
        for p in pending: print(p)
        pending = []

    for ln in lines:
        if not ln: continue
        if ln.startswith('*'):
            flush_pending(); scene = ln[1:]; last_voice = ''
            if a.frm <= tidx < a.to and (a.scene is None or a.scene in scene):
                print('=== LABEL *%s' % scene)
            continue
        t = jp_text(ln)
        if t is not None:
            tidx += 1
            if not (a.frm <= tidx < a.to): continue
            if a.scene is not None and a.scene not in scene: continue
            if a.grep and a.grep not in t[1]: continue
            print('[T%d] 【%s】%s%s' % (tidx, t[0], ('{%s} ' % last_voice) if last_voice else '', strip_ruby(t[1])[:150]))
            last_voice = ''
            continue
        s = ln
        if s.startswith('voice0 ') or s.startswith('playvoice '):
            last_voice = s.split(' ', 1)[1].strip(); continue
        if not (a.frm <= tidx < a.to): continue
        if a.scene is not None and a.scene not in scene: continue
        if a.grep: continue
        # 其他语句
        if s.startswith('envupdate '):
            u = s
            i = u.find('update ')
            j = u.find(' revupdate')
            core = u[i+7:j] if (i >= 0 and j > i) else (u[i+7:] if i >= 0 else u)
            for x in parse_env(core): print('   ' + x)
        elif s.startswith('delayrun'):
            k = s.find('envupdate')
            if k >= 0:
                u = s[k:]; i = u.find('update '); j = u.find(' revupdate')
                core = u[i+7:j] if (i >= 0 and j > i) else u
                for x in parse_env(core): print('   (delay) ' + x)
        elif re.match(r'^\d+ data=', s):
            continue  # 运行时状态快照行，略
        elif s.startswith('chapter'):
            print('   CHAPTER ' + s)
        elif s.startswith('scnchart') or s.startswith('select') or s.startswith('jump') or s.startswith('save') or s.startswith('load'):
            print('   ' + s[:160])
        elif s.startswith('bgm_'):
            print('   BGMKEY ' + s)
        elif s.startswith('cg_'):
            print('   CGKEY ' + s)
        elif s.startswith('se_'):
            print('   SEKEY ' + s)
        elif s.startswith('meswinchange') or s.startswith('showdate'):
            print('   ' + s[:120])
        elif s.startswith('wait'):
            print('   WAIT ' + s[:80])
        elif re.match(r'^[a-z_]+[\d]+', s):
            # 例如 voice0 已在上面处理；其余控制行
            print('   ? ' + s[:140])
        else:
            pass
    flush_pending()

if __name__ == '__main__':
    main()