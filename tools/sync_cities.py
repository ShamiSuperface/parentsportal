"""Rebuild the city list on the home page and the sitemap from cities.json.
Usage: python3 tools/sync_cities.py   (run from the repo root)
cities.json is the one source for the list of cities: the home page and sitemap come from here,
and every city page reads it at runtime for its "other city" switch.

Fields in cities.json: slug, name, region (home page group), desc (kept for older pages),
aliases (optional, extra spellings for the home page search).
The counts on each card, the totals line, and the city outlines used by "איתור העיר שלי"
are read from each city's own page (the data and city blocks), so they never need hand edits."""
import json, re, html, math

SITE = 'https://parentsportal.org.il'
REGION_ORDER = ['גוש דן', 'השרון', 'השפלה', 'ירושלים והסביבה', 'הצפון', 'הדרום']
cities = json.load(open('cities.json', encoding='utf-8'))
for c in cities:
    assert re.fullmatch(r'[a-z-]+', c['slug']) and c['name'] and c.get('region'), c

def block(s, bid):
    m = re.search(r'<script[^>]*id="%s"[^>]*>(.*?)</script>' % bid, s, re.S)
    return json.loads(m.group(1))

def simplify(pts, tol):
    """Douglas-Peucker on [(x,y)] in metres."""
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts); keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        (x1, y1), (x2, y2) = pts[a], pts[b]
        dx, dy = x2 - x1, y2 - y1; L = math.hypot(dx, dy) or 1e-9
        best, bi = -1, -1
        for i in range(a + 1, b):
            d = abs(dy * (pts[i][0] - x1) - dx * (pts[i][1] - y1)) / L
            if d > best: best, bi = d, i
        if best > tol:
            keep[bi] = True; stack += [(a, bi), (bi, b)]
    return [p for p, k in zip(pts, keep) if k]

def city_info(slug):
    s = open(f'{slug}/index.html', encoding='utf-8').read()
    d, cfg = block(s, 'data'), block(s, 'city')
    lat0, lon0 = cfg['lat0'], cfg['lon0']
    kx = math.cos(math.radians(lat0)) * 111320; ky = 110540
    n = {}
    for p in d['pts']:
        n[p['c']] = n.get(p['c'], 0) + 1
    rings = []
    for r in d['boundary']:
        xy = [(r[0], r[1])]
        for i in range(2, len(r), 2):
            xy.append((xy[-1][0] + r[i], xy[-1][1] + r[i + 1]))
        h = len(xy) // 2  # a ring starts and ends at the same point, so simplify each half
        xy = simplify(xy[:h + 1], 25)[:-1] + simplify(xy[h:], 25)
        rings.append([v for x, y in xy for v in (round(lon0 + x / kx, 5), round(lat0 + y / ky, 5))])
    return n, rings, [round(lat0, 4), round(lon0, 4)]

e = html.escape
fmt = lambda v: f'{v:,}'
info = {c['slug']: city_info(c['slug']) for c in cities}

regions = [r for r in REGION_ORDER if any(c['region'] == r for c in cities)]
regions += sorted({c['region'] for c in cities} - set(regions))
parts = []
for i, r in enumerate(regions):
    group = sorted((c for c in cities if c['region'] == r), key=lambda c: c['name'])
    tiles = []
    for c in group:
        n = info[c['slug']][0]
        names = '|'.join([c['name']] + c.get('aliases', []))
        meta = f'{fmt(n.get("gan", 0))} גנים · {fmt(n.get("daycare", 0))} מעונות'
        tiles.append(f'<li data-name="{e(names)}"><a class="tile" href="/{c["slug"]}/"><span class="n">{e(c["name"])}</span>'
                     f'<span class="m">{meta}</span></a></li>')
    word = 'עיר אחת' if len(group) == 1 else f'{len(group)} ערים'
    parts.append(f'<section class="region" data-group aria-labelledby="rg{i}"><h2 id="rg{i}">{e(r)} <small>{word}</small></h2>'
                 f'<ul class="grid">{"".join(tiles)}</ul></section>')
nav = '<nav class="cities" aria-label="ערים">' + ''.join(parts) + '</nav>'

tot = lambda k: sum(info[c['slug']][0].get(k, 0) for c in cities)
stats = (f'<p class="stats" id="stats"><span><b>{len(cities)}</b> ערים</span><span><b>{fmt(tot("gan"))}</b> גני ילדים</span>'
         f'<span><b>{fmt(tot("daycare"))}</b> מעונות יום</span><span><b>{fmt(tot("play"))}</b> גני שעשועים</span></p>')

geo = json.dumps([{'s': c['slug'], 'n': c['name'], 'c': info[c['slug']][2], 'b': info[c['slug']][1]} for c in cities],
                 ensure_ascii=False, separators=(',', ':'))
geo = f'<script type="application/json" id="cityGeo">{geo}</script>'

s = open('index.html', encoding='utf-8').read()
for pat, rep in [(r'<nav class="cities" aria-label="ערים">.*?</nav>', nav),
                 (r'<p class="stats" id="stats">.*?</p>', stats),
                 (r'<script type="application/json" id="cityGeo">.*?</script>', geo)]:
    s, k = re.subn(pat, lambda m: rep, s, count=1, flags=re.S)
    assert k == 1, pat
open('index.html', 'w', encoding='utf-8').write(s)

sm = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
      f'  <url><loc>{SITE}/</loc></url>\n'
      + ''.join(f'  <url><loc>{SITE}/{c["slug"]}/</loc></url>\n' for c in cities)
      + f'  <url><loc>{SITE}/privacy/</loc></url>\n'
      + '</urlset>\n')
open('sitemap.xml', 'w', encoding='utf-8').write(sm)
print('home page and sitemap:', ', '.join(c['slug'] for c in cities))
