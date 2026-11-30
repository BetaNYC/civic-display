"""Build index.lua and lockscreen.lua: src/common.lua + src/app.lua / src/lock.lua (the host has no require).
usage: python3 -I x4-app/bundle.py"""
import os, re
HERE = os.path.dirname(os.path.abspath(__file__))
common = open(os.path.join(HERE, 'src', 'common.lua'), encoding='utf-8').read()
for out, part in (('index.lua', 'app.lua'), ('lockscreen.lua', 'lock.lua')):
    body = open(os.path.join(HERE, 'src', part), encoding='utf-8').read()
    text = f'-- built by bundle.py from src/common.lua + src/{part}; edit those\n\n' + common + '\n' + body
    open(os.path.join(HERE, out), 'w', encoding='utf-8', newline='\n').write(text)
    # KD-12: a Lua local is invisible above its definition; a call there reads a nil global and the
    # app dies with "App error, closed" (2026-11-28). Fail the build instead.
    lines = text.split('\n')
    for i, l in enumerate(lines):
        m = re.match(r'\s*local function (\w+)', l)
        if not m: continue
        for j in range(i):
            if re.search(r'\b' + m.group(1) + r'\s*\(', lines[j]) and not lines[j].lstrip().startswith('--'):
                raise SystemExit(f'{out}: {m.group(1)}() used on line {j+1} before its definition on line {i+1}')
    print(out, len(text.encode()), 'B')
