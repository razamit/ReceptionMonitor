#!/usr/bin/env python3
"""Check store listing text against the limits in docs/store/README.md.
Usage: python3 -I check-limits.py <dir containing en.md and he.md>"""
import re, sys, pathlib
d = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else '.')
bad = 0
for f in ('en.md', 'he.md'):
    t = (d / f).read_text(encoding='utf-8')
    if '\u2014' in t:
        print(f, 'em dash found'); bad += 1
    parts = re.split(r'\n(?=\*\*)', t)
    for p in parts:
        m = re.match(r'\*\*(.+?)\*\*\s*\((?:עד |up to )?(\d+)(?: max)?[^)]*\)\n(.*)', p, re.S)
        if not m: continue
        name, lim, body = m.group(1), int(m.group(2)), m.group(3)
        body = re.split(r'\n\n(?=\*\*|## )', body)[0] if 'תיאור מלא' not in name and 'Full' not in name and 'Description' not in name and 'תיאור' != name else re.split(r'\n## ', body)[0]
        body = body.strip()
        n = len(body)
        ok = n <= lim
        print(f'{f:6} {name:28} {n:5}/{lim}  {"ok" if ok else "OVER"}')
        bad += not ok
sys.exit(1 if bad else 0)
