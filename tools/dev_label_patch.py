"""Add the "התפתחות הילד" label to child development centres (points with dev:1).
The centres stay under "מרכזי קהילה" (user's decision, 4.12.2026); the label makes them
easy to spot in the results list and on the card. Shared code: applied to every city page.
Usage: python3 tools/dev_label_patch.py   (run from the repo root; idempotent)"""
import glob, sys

REPL = [
    # style: same pill as "מוכר לסבסוד", in the community-centre colour
    (".recb{display:inline-block;",
     ".recb.devb{background:color-mix(in srgb,var(--c-comm) 18%,var(--surface))}\n"
     ".card h2 .recb{font-family:var(--f-body);font-size:.78rem;padding:1px 8px}\n"
     ".recb{display:inline-block;"),
    # results list row
    ("el('span',{class:'rn'},p.n,p.rec?el('span',{class:'recb'},'מוכר לסבסוד'):null,",
     "el('span',{class:'rn'},p.n,p.rec?el('span',{class:'recb'},'מוכר לסבסוד'):null,p.dev?el('span',{class:'recb devb'},'התפתחות הילד'):null,"),
    # card title
    ("card.append(el('h2',{},p.n));",
     "card.append(el('h2',{},p.n,p.dev?el('span',{class:'recb devb'},'התפתחות הילד'):null));"),
]
MARK = ".devb{"

files = sorted(glob.glob('*/index.html'))
for f in files:
    s = open(f, encoding='utf-8').read()
    if MARK in s:
        print(f, 'already patched'); continue
    for a, b in REPL:
        if s.count(a) != 1:
            sys.exit(f'{f}: anchor found {s.count(a)} times: {a[:60]}')
        s = s.replace(a, b)
    open(f, 'w', encoding='utf-8').write(s)
    print(f, 'patched')
