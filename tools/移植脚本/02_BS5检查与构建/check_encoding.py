import os
BASE = r'<PROJECT_ROOT>/新版BS5/scripts'
bad = []
for f in sorted(os.listdir(BASE)):
    if not f.endswith('.bs5'): continue
    b = open(os.path.join(BASE, f), 'rb').read()
    issues = []
    if not b.startswith(b'\xef\xbb\xbf'): issues.append('noBOM')
    body = b[3:]
    lf = body.count(b'\n'); crlf = body.count(b'\r\n')
    if lf != crlf: issues.append('LFEq%d/%d' % (lf, crlf))
    try: body.decode('utf-8')
    except Exception as e: issues.append('notutf8')
    if issues: bad.append((f, issues))
print('encoding issues:', len(bad))
for x in bad: print('  ', x)
