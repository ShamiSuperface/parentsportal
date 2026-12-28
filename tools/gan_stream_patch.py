"""Shared code (all cities), 28.12.2026: the row of a kindergarten in the lists shows its stream as well as its ages.
Before, a kindergarten with known ages showed only them, so a parent could not tell an Arab, religious or state kindergarten without
opening the card. The row keeps the stream itself: remarks about ages, buildings and sources stay on the card.
Idempotent. Run from the repository root, also after a new city: python3 tools/gan_stream_patch.py"""
import json, sys

OLD = "p.c==='gan'?(ageTxt(p.age)||p.meg||'')"
NEW = "p.c==='gan'?(p.age?[streamTxt(p.meg),ageTxt(p.age)].filter(Boolean).join(' · '):p.meg||'')"
ANCHOR = 'const subline=p=>['
FN = ("/* the stream of a kindergarten for a list row that also shows ages: without remarks on ages, buildings and sources */\n"
      "const streamTxt=m=>(m||'').replace(/\\s*\\([^)]*(?:מפת|ברשימ|מופיע)[^)]*\\)/g,'').split(/[,.:]\\s+/).filter(t=>t&&!/חובה|גילא|כיתות|חטיבה|מופיע|\\d עד \\d|לפי |הקבלה/.test(t)).join(', ');\n")

for c in json.load(open('cities.json', encoding='utf-8')):
    f = f"{c['slug']}/index.html"
    s = open(f, encoding='utf-8').read()
    if 'const streamTxt=' in s:
        continue
    for a in (OLD, ANCHOR):
        if s.count(a) != 1:
            sys.exit(f'{f}: anchor found {s.count(a)} times: {a!r}')
    s = s.replace(OLD, NEW).replace(ANCHOR, FN + ANCHOR)
    open(f, 'w', encoding='utf-8').write(s)
    print(c['slug'], 'patched')
