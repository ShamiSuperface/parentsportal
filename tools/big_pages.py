#!/usr/bin/env python3
"""עמודי עיר גדולים: גוגל קורא רק את 2MB הראשונים של עמוד, ולכן בעמוד שעובר את LIMIT מוציאים נתונים לקבצים נפרדים.

split (ברירת המחדל): מוציא את רשת ההליכה ל־walk.js, ואם צריך גם את אינדקס הכתובות ל־addr.js.
join: מחזיר הכול לתוך העמוד. **להריץ לפני כל סקריפט שקורא או משנה את addr או את walk**, ואחריו split.
אחרי split, השדה addr שבבלוק data הוא null, כך שסקריפט שלא עבר join נעצר בשגיאה ולא כותב נתונים חלקיים.
שני הכיוונים בטוחים להרצה חוזרת. קוד העמוד זהה בכל הערים, וקורא את הנתונים מהעמוד או מהקבצים.

הרצה משורש המאגר: python3 tools/big_pages.py [split|join]
"""
import hashlib, json, os, re, sys

LIMIT = 1_800_000
MAIN = '<script>\n(()=>{\nconst D='
RETRY = "onerror=\"try{if(!sessionStorage.ppgeo){sessionStorage.ppgeo=1;location.reload()}}catch(e){}\""
D_OLD = "const D=JSON.parse(document.getElementById('data').textContent);"
D_NEW = D_OLD + "const GEO=window.PP_GEO||{};if(!D.addr)D.addr=GEO.addr?JSON.parse(GEO.addr):{};"
W_OLD = "const W=JSON.parse(document.getElementById('walk').textContent);"
W_NEW = "const wn=document.getElementById('walk'),W=JSON.parse(wn?wn.textContent:GEO.walk||'{\"j\":[],\"e\":[]}');"
WALK = re.compile(r'<script id="walk" type="application/json">(.*?)</script>\n', re.S)
TAG = re.compile(r'<script src="(walk|addr)\.js\?v=\w+"[^>]*></script>\n')
PRE = re.compile(r'<link rel="preload" href="(?:walk|addr)\.js\?v=\w+" as="script">\n')


def code(s, f):
    for old, new in ((D_OLD, D_NEW), (W_OLD, W_NEW)):
        if new not in s:
            assert s.count(old) == 1, (f, old)
            s = s.replace(old, new)
    return s


def addr_span(s):
    """מיקום הערך של addr בתוך הבלוק data."""
    a = s.index('<script id="data" type="application/json">')
    i = s.index('"addr":', a) + 7
    assert i < s.index('</script>', a)
    return i, i + json.JSONDecoder().raw_decode(s[i:])[1]


def read_js(slug, k):
    t = open(f'{slug}/{k}.js', encoding='utf-8').read()
    return json.loads(re.fullmatch(r'\(window\.PP_GEO=window\.PP_GEO\|\|\{\}\)\.%s=(.*);\n' % k, t, re.S)[1])


def do_join(s, slug):
    for k in TAG.findall(s):
        raw = read_js(slug, k)
        if k == 'walk':
            i = s.index('<script id="city"')
            s = s[:i] + f'<script id="walk" type="application/json">{raw}</script>\n' + s[i:]
        else:
            a, b = addr_span(s)
            assert s[a:b] == 'null', slug
            s = s[:a] + raw + s[b:]
    s = PRE.sub('', TAG.sub('', s))
    for k in ('walk', 'addr'):
        if os.path.exists(f'{slug}/{k}.js'):
            os.remove(f'{slug}/{k}.js')
    return s


def do_split(s, slug):
    out = []
    for k in ('walk', 'addr'):
        if len(s.encode()) <= LIMIT:
            break
        if k == 'walk':
            raw = WALK.search(s)[1]
            s = WALK.sub('', s)
        else:
            a, b = addr_span(s)
            raw, s = s[a:b], s[:a] + 'null' + s[b:]
        js = f'(window.PP_GEO=window.PP_GEO||{{}}).{k}={json.dumps(raw, ensure_ascii=False)};\n'
        open(f'{slug}/{k}.js', 'w', encoding='utf-8').write(js)
        out.append((k, hashlib.sha256(js.encode()).hexdigest()[:8], len(js.encode())))
    if out:
        assert s.count(MAIN) == 1, slug
        s = s.replace(MAIN, ''.join(f'<script src="{k}.js?v={v}" {RETRY}></script>\n' for k, v, _ in out) + MAIN)
        s = s.replace('<style>', ''.join(f'<link rel="preload" href="{k}.js?v={v}" as="script">\n' for k, v, _ in out) + '<style>', 1)
    assert len(s.encode()) <= LIMIT, slug
    return s, out


if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'split'
    assert mode in ('split', 'join'), mode
    big = 0
    for c in json.load(open('cities.json', encoding='utf-8')):
        f = f'{c["slug"]}/index.html'
        s = code(do_join(open(f, encoding='utf-8').read(), c['slug']), f)
        if mode == 'split':
            s, out = do_split(s, c['slug'])
            if out:
                print(c['slug'], f'{len(s.encode()):,}', out)
        open(f, 'w', encoding='utf-8').write(s)
        big = max(big, len(s.encode()))
    print(f'{mode}: העמוד הגדול ביותר {big:,} בתים')
