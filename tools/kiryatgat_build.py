"""Build the Kiryat Gat data and walk blocks from raw sources.
Usage: python3 tools/kiryatgat_build.py RAW_DIR OUT_DIR   (needs shapely)
Sources, collected on 25.12.2026:
- gis.json: the municipal GIS in gis-net (https://v5.gis-net.co.il/v5/k_gat, service K_gat/k_gat_public on arcgis006), read from a
  browser tab on the app, without staff names. {layer id: [[attributes, geometry lon/lat], ...]}: 3 daycares, 5 kindergartens (an old
  school year), 16 parks, 17 playgrounds, 22 libraries, 29 community centres, 34 shelters, 39 small shelters, 68 garden plots,
  94 municipal buildings, 96 house numbers, 99 quarters, 102 city line.
- muni.json, typed from the municipality: kg and priv are the kindergarten lists for תשפ״ח in the registration booklet
  (https://online.fliphtml5.com/oecuv/zdzl/, pages 15-20; ח compulsory, ט pre-compulsory, ר multi-age, ד two ages), sh is the list of
  usable public shelters (https://www.qiryat-gat.muni.il/מקלטים-בקריית-גת/).
- osm.json from OpenStreetMap through Overpass: hw, gr, poi, adr. bbox 31.555,34.70,31.665,34.84.
- meonot.json (Education Ministry daycares; Kiryat Gat is code 26302) and tipot.json (Health Ministry).
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

RAW, OUT = sys.argv[1], sys.argv[2]
rd = lambda n: json.load(open(os.path.join(RAW, n), encoding='utf-8'))
G, W, O = rd('gis.json'), rd('muni.json'), rd('osm.json')
LAT0, LON0 = 31.612, 34.766
CO = math.cos(math.radians(LAT0)) * 111320
P = lambda lat, lon: (round((lon - LON0) * CO), round((lat - LAT0) * 110540))
Pf = lambda lat, lon: ((lon - LON0) * CO, (lat - LAT0) * 110540)


def enc(pts):
    pts = [(round(x), round(y)) for x, y in pts]
    o = [pts[0][0], pts[0][1]]
    for (a, b), (c, d) in zip(pts, pts[1:]):
        if (c - a, d - b) == (0, 0):
            continue
        o += [c - a, d - b]
    return o


def dp(pts, eps):
    if len(pts) < 3:
        return pts
    (x1, y1), (x2, y2) = pts[0], pts[-1]
    dx, dy = x2 - x1, y2 - y1
    L = math.hypot(dx, dy) or 1e-9
    best, bi = -1, 0
    for i in range(1, len(pts) - 1):
        x, y = pts[i]
        d = abs(dy * (x - x1) - dx * (y - y1)) / L if (dx or dy) else math.hypot(x - x1, y - y1)
        if d > best:
            best, bi = d, i
    if best <= eps:
        return [pts[0], pts[-1]]
    return dp(pts[:bi + 1], eps)[:-1] + dp(pts[bi:], eps)


def pip(x, y, ring):
    c = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]; xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            c = not c
        j = i
    return c


def clean(s):
    s = str(s if s is not None else '')
    s = s.replace('​', '').replace('\xa0', ' ').replace('‎', '').replace('‏', '')
    return re.sub(r'\s+', ' ', s.replace('\r', ' ').replace('\n', ' ')).strip()


def stitch(members):
    segs = [[(p['lat'], p['lon']) for p in m['geometry']] for m in members
            if m.get('type') == 'way' and m.get('role') in ('outer', '') and m.get('geometry')]
    rings = []
    while segs:
        r = segs.pop(0)
        changed = True
        while r[0] != r[-1] and changed:
            changed = False
            for i, s in enumerate(segs):
                if s[0] == r[-1]: r = r + s[1:]
                elif s[-1] == r[-1]: r = r + s[::-1][1:]
                elif s[-1] == r[0]: r = s + r[1:]
                elif s[0] == r[0]: r = s[::-1] + r[1:]
                else: continue
                segs.pop(i); changed = True; break
        rings.append(r)
    return rings


def ecenter(e):
    if 'lat' in e:
        return e['lat'], e['lon']
    if 'center' in e:
        return e['center']['lat'], e['center']['lon']
    g = e.get('geometry') or [q for m in e.get('members', []) for q in (m.get('geometry') or [])]
    g = [q for q in g if q]
    return (sum(q['lat'] for q in g) / len(g), sum(q['lon'] for q in g) / len(g)) if g else None


def centroid(best):
    a = cx = cy = 0
    for (x1, y1), (x2, y2) in zip(best, best[1:] + best[:1]):
        f = x1 * y2 - x2 * y1
        a += f; cx += (x1 + x2) * f; cy += (y1 + y2) * f
    if abs(a) < 1e-6:
        return sum(p[0] for p in best) / len(best), sum(p[1] for p in best) / len(best)
    x, y = cx / (3 * a), cy / (3 * a)
    if not pip(x, y, best):
        x, y = sum(p[0] for p in best) / len(best), sum(p[1] for p in best) / len(best)
    return x, y


# ---------- boundary: the municipal city line (GIS 102) ----------
BR = [[Pf(b, a) for a, b in r][:-1] for r in G['102'][0][1]]
BR = [r for r in BR if len(r) > 3]
inside = lambda x, y: sum(pip(x, y, r) for r in BR) % 2 == 1
bx = [p[0] for r in BR for p in r]; by = [p[1] for r in BR for p in r]
BB = (min(bx) - 1300, min(by) - 1300, max(bx) + 1300, max(by) + 1300)
inbb = lambda x, y: BB[0] <= x <= BB[2] and BB[1] <= y <= BB[3]


def dist_to_boundary(x, y):
    best = 1e18
    for r in BR:
        for (x1, y1), (x2, y2) in zip(r, r[1:] + r[:1]):
            vx, vy = x2 - x1, y2 - y1
            l2 = vx * vx + vy * vy or 1
            t = max(0, min(1, ((x - x1) * vx + (y - y1) * vy) / l2))
            best = min(best, math.hypot(x - x1 - t * vx, y - y1 - t * vy))
    return best


boundary = [enc(dp(r + r[:1], 1.5)) for r in BR]

# ---------- quarters (GIS 99) ----------
QF = {'ההפעלה': 'ההעפלה', 'אבני החושן (כרמי גת)': 'כרמי גת, אבני החושן', 'האשה העבריה (כרמי גת)': 'כרמי גת, האישה העברייה', 'הנחלים (כרמי גת)': 'כרמי גת, הנחלים'}
QP, HP, hoods = {}, [], []
for a, g in G['99']:
    nm = re.sub(r'^רובע ', '', clean(a['field_1']))
    nm = QF.get(nm, nm)
    rs = [[Pf(q, p) for p, q in r][:-1] for r in g]
    QP[nm] = unary_union([Polygon(r).buffer(0) for r in rs])
    HP += [(nm, r) for r in rs]
    c = QP[nm].representative_point() if QP[nm].geom_type != 'Polygon' or not QP[nm].contains(QP[nm].centroid) else QP[nm].centroid
    hoods.append([nm, round(c.x), round(c.y)])
hood_at = lambda x, y: next((n for n, r in HP if pip(x, y, r)), '')

# ---------- OSM roads ----------
RC = {'motorway': 0, 'trunk': 0, 'motorway_link': 0, 'trunk_link': 0, 'primary': 1, 'primary_link': 1,
      'secondary': 2, 'secondary_link': 2, 'tertiary': 3, 'tertiary_link': 3,
      'residential': 4, 'unclassified': 4, 'living_street': 4, 'road': 4,
      'service': 5, 'pedestrian': 5}
WALK = set(RC) - {'motorway', 'motorway_link', 'trunk_link'} | {'footway', 'path', 'steps', 'cycleway', 'track', 'corridor'}
roads, labels_src, walk_ways = [], [], []
for e in O['hw']['elements']:
    tg = e.get('tags') or {}
    h = tg.get('highway')
    g = [(q['lat'], q['lon']) for q in (e.get('geometry') or []) if q]
    if len(g) < 2:
        continue
    pts = [Pf(a, b) for a, b in g]
    if not any(inbb(x, y) for x, y in pts):
        continue
    if h in RC and tg.get('area') != 'yes':
        roads.append([RC[h]] + enc(dp(pts, 1.5)))
        nm = clean(tg.get('name:he') or tg.get('name'))
        if nm and re.search('[֐-׿]', nm):
            labels_src.append((nm, RC[h], pts))
    if h in WALK and tg.get('area') != 'yes' and tg.get('access') not in ('private', 'no') and tg.get('foot') not in ('no', 'private'):
        walk_ways.append(pts)

LCLS = {0: 0, 1: 1, 2: 1, 3: 2, 4: 3, 5: 3}
labels, placed = [], collections.defaultdict(list)
for nm, rc, pts in sorted(labels_src, key=lambda t: (t[1], -sum(math.dist(a, b) for a, b in zip(t[2], t[2][1:])))):
    L = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
    if L < 70:
        continue
    half, acc = L / 2, 0
    for a, b in zip(pts, pts[1:]):
        d = math.dist(a, b)
        if acc + d >= half and d > 0:
            t = (half - acc) / d
            x, y = a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])
            ang = math.atan2(b[1] - a[1], b[0] - a[0])
            break
        acc += d
    if not inside(x, y):
        continue
    if any(math.dist((x, y), q) < 260 for q in placed[nm]):
        continue
    placed[nm].append((x, y))
    labels.append([nm, round(x), round(y), round(ang, 2), LCLS[rc]])

# ---------- OSM green ----------
GT = {'park': 0, 'garden': 0, 'grass': 0, 'meadow': 0, 'village_green': 0, 'recreation_ground': 0, 'dog_park': 0, 'playground': 0,
      'water': 1, 'pitch': 2, 'forest': 3, 'wood': 3, 'scrub': 3, 'cemetery': 3, 'orchard': 3}
green, osm_pt = [], []
for e in O['gr']['elements']:
    tg = e.get('tags') or {}
    c = ecenter(e)
    if c:
        osm_pt.append((tg, c))
    rings = []
    if e['type'] == 'way' and e.get('geometry'):
        rings = [[Pf(q['lat'], q['lon']) for q in e['geometry'] if q]]
    elif e['type'] == 'relation':
        rings = [[Pf(a, b) for a, b in r] for r in stitch(e.get('members', []))]
    k = tg.get('leisure') or tg.get('landuse') or tg.get('natural') or ('water' if tg.get('water') else None)
    if k not in GT:
        continue
    for r in rings:
        if len(r) < 3 or not any(inbb(x, y) for x, y in r):
            continue
        s = dp(r, 1.5)
        if len(s) >= 3:
            green.append([GT[k]] + enc(s))


def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


def norm_st(s):
    s = clean(s).replace('״', '"').replace('׳', "'").replace("''", '"')
    return re.sub(r'^(רח\'|רחוב)\s+', '', s)


# ---------- address index: municipal house numbers (GIS 96), OSM addresses, OSM street names ----------
def skey(s):
    ws = [w for w in re.split(r'[\s\-]+', re.sub(r"[\"'״׳.]", '', s)) if w and w not in ('שד', 'שדרות', 'שדרת', 'רחוב', 'רח', 'רחבת', 'משעול')]
    return ' '.join(sorted(ws))


addr = collections.defaultdict(dict)
gis_n = 0
for st0, h, ent, lon, lat in G['96']:
    st = norm_st(st0)
    hn = clean(h) + clean(ent)
    x, y = P(lat, lon)
    if not st or not re.fullmatch(r'\d{1,3}[א-ת]?', hn) or hn == '0' or not inside(x, y):
        continue
    if hn not in addr[st]:
        addr[st][hn] = (x, y); gis_n += 1
# the municipal house numbers of גאון הירדן start at 55: three buildings of other GIS sets give the northern part of the street
for h, xy in (('1', (-1156, 330)), ('10', (-1133, 289)), ('31', (-1054, 111))):
    addr['גאון הירדן'].setdefault(h, xy)
by_key = {skey(n): n for n in addr}
streets, osm_n = {}, 0
for e in O['adr']['elements']:
    tg = e.get('tags') or {}
    st, hn = norm_st(tg.get('addr:street', '')), clean(tg.get('addr:housenumber', '')).replace("'", '')
    c = ecenter(e)
    if not st or not c or not re.search('[א-ת]', st) or not re.fullmatch(r'\d{1,3}[א-ת]?', hn):
        continue
    x, y = P(*c)
    st = by_key.get(skey(st), st)
    if not inside(x, y) or hn in addr.get(st, {}):
        continue
    addr[st][hn] = (x, y); osm_n += 1
    by_key.setdefault(skey(st), st)
addr = collections.defaultdict(dict, {k: v for k, v in addr.items() if v})
for nm, rc, pl in sorted(labels_src, key=lambda t: -sum(math.dist(a, b) for a, b in zip(t[2], t[2][1:]))):
    nm = norm_st(nm)
    if nm in streets or re.search(r'\d', nm) or skey(nm) in by_key:
        continue
    mid = pl[len(pl) // 2]
    if inside(*mid):
        streets[nm] = [round(mid[0]), round(mid[1])]
addr_out = {st: [[h, x, y] for h, (x, y) in sorted(v.items(), key=lambda kv: numkey(kv[0]))] for st, v in addr.items()}
streets = {k: v for k, v in streets.items() if k not in addr_out}


def wnorm(w):
    w = w.replace('"', '').replace("'", '').replace('״', '').replace('׳', '')
    if len(w) > 3 and w[0] == 'ה':
        w = w[1:]
    return {'דויד': 'דוד', 'ככר': 'כיכר', 'קבוץ': 'קיבוץ', 'וייצמן': 'ויצמן', 'צהל': 'צהל'}.get(w, w)


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'דרך', 'הרב', 'דר', 'כיכר', 'ככר', 'סמטת', 'סימטת', 'רחבת', 'משעול', 'שדרת', 'פרופ', "פרופ'", 'הנביא', 'הנביאה'}


def key(s):
    s = re.sub(r'\([^)]*\)', ' ', s)
    ws = [w for w in re.split(r'[\s\-]+', clean(s).replace('״', '"').replace('׳', "'")) if w]
    ws = [w for w in ws if w.replace("'", '').replace('"', '') not in {q.replace('"', '').replace("'", '') for q in STOP}]
    return ' '.join(sorted(wnorm(w) for w in ws))


SK = collections.defaultdict(list)
for nm in set(addr_out) | set(streets):
    if nm not in SK[key(nm)]:
        SK[key(nm)].append(nm)


def best_street(st):
    k = key(st)
    if k in SK:
        return sorted(SK[k], key=lambda n: (n not in addr_out, n))[0]
    k2 = k.replace(' ', '')
    for kk, v in SK.items():
        if kk.replace(' ', '') == k2:
            return v[0]
    m = difflib.get_close_matches(k, list(SK), n=1, cutoff=0.84)
    if m:
        print('street fuzzy:', st, '->', SK[m[0]][0])
        return SK[m[0]][0]
    return None


def split_addr(a):
    a = clean(a).replace('״', '"').replace('׳', "'")
    m = re.match(r'^(.*?)\s*(\d+)\s*([א-ת](?=\s|$|/))?', a)
    if not m or not m.group(1):
        return a, ''
    return m.group(1).strip(' ,'), m.group(2) + (m.group(3) or '')


def geocode(a):
    """(x, y, approx, street) or None. approx 2 = nearby house number, 3 = street midpoint."""
    st, hn = split_addr(a)
    s2 = best_street(st)
    if s2 and s2 in addr:
        v = addr[s2]
        if hn in v:
            return v[hn] + (0, s2)
        if hn and re.sub('[א-ת]$', '', hn) in v:
            return v[re.sub('[א-ת]$', '', hn)] + (0, s2)
        nums = [(numkey(h)[0], h) for h in v if numkey(h)[0] < 10 ** 6]
        if hn and nums:
            n = numkey(hn)[0]
            same = [t for t in nums if t[0] % 2 == n % 2] or nums
            t = min(same, key=lambda t: abs(t[0] - n))
            return v[t[1]] + (2 if abs(t[0] - n) <= 6 else 3, s2)
        if nums:
            t = sorted(nums)[len(nums) // 2]
            return v[t[1]] + (3, s2)
    if s2 and s2 in streets:
        return tuple(streets[s2]) + (3, s2)
    return None


# ---------- points ----------
pts = []


def add(p):
    x, y = p['x'], p['y']
    if not p.get('noLoc') and not p.get('out') and not inside(x, y):
        print('outside, dropped:', p['c'], p['n'], p.get('a'))
        return False
    p['city'] = 'r'
    q = {k: v for k, v in p.items() if v not in (None, '', [])}
    pts.append(q)
    return q


def phone(s):
    d = re.sub(r'\D', '', str(s or ''))
    if len(d) == 7:
        d = '08' + d  # Kiryat Gat landlines are written without the prefix in the GIS
    if re.fullmatch(r'0[23489]\d{7}', d):
        return d[:2] + '-' + d[2:]
    if re.fullmatch(r'0[57]\d{8}', d):
        return d[:3] + '-' + d[3:]
    return ''


def spread(qs):
    """several places in one building share a point: move them a few metres so each can be tapped"""
    seen = collections.Counter()
    for q in qs:
        k = (q['x'], q['y']); i = seen[k]; seen[k] += 1
        if i:
            r = 9 + 5 * (i // 6)
            q['x'] += round(r * math.cos(i * 1.05)); q['y'] += round(r * math.sin(i * 1.05))


# kindergartens: the booklet for תשפ״ח is the current list. The GIS gives the point (by institution code, or by the same address) and
# the phone. The registration zone is the quarter in the booklet; Chabad and שפרינצק are not assigned by zone.
GK = [{'n': clean(a.get('name')), 'sem': str(a.get('symbol') or ''), 'a': clean(a.get('address_registered')), 'ph': phone(a.get('phone')),
       'sp': a.get('hanam') == 'מיוחד', 'meg': clean(a.get('trend')), 'xy': P(g[1], g[0])} for a, g in G['5'] if g]
BYSEM = {k['sem']: k for k in GK if k['sem']}
fixa = lambda a: re.sub(r"^(שד'|שד) ", 'שדרות ', clean(a)).replace('שדרות לכיש כרמי גת', 'שדרות לכיש')
akey = lambda a: (key(split_addr(a)[0]), split_addr(a)[1])
AFT = {'נ': 'תוכנית ניצנים', 'י': 'יום חינוך ארוך (יוח"א)'}
AGE = {'ח': '5', 'ט': '3,4', 'ר': '3,4,5', 'ד': '', 'ט+ח': '3,4,5'}
kg_loc, listed, moved = collections.Counter(), [], []


def locate(p, a, sem=''):
    """exact house number first, then the GIS point with the same address, then the GIS point with the same code"""
    g = geocode(a)
    k = BYSEM.get(sem)
    if k and g and not g[2] and math.dist(k['xy'], g[:2]) < 150:
        p['x'], p['y'] = k['xy']; kg_loc['gis code'] += 1; return
    same = [q for q in GK if q['a'] and akey(q['a']) == akey(a) and akey(a)[1]]
    if same and (not g or g[2] or math.dist(same[0]['xy'], g[:2]) < 150):
        p['x'], p['y'] = same[0]['xy']; kg_loc['gis address'] += 1; return
    if g and not g[2]:
        if k:
            moved.append((p['n'], sem, a, k['a'], round(math.dist(k['xy'], g[:2]))))
        p['x'], p['y'] = g[:2]; kg_loc['house number'] += 1; return
    if k and akey(k['a'])[0] == akey(a)[0]:
        p['x'], p['y'] = k['xy']; kg_loc['gis code, near number'] += 1; return
    if k and not g:
        p['x'], p['y'] = k['xy']; kg_loc['gis code, no street'] += 1; print('by code only', p['n'], a, k['a']); return
    if g:
        p['x'], p['y'], p['approx'] = g[0], g[1], g[2]; kg_loc['approx'] += 1; print('kg approx', p['n'], a, g); return
    p['x'], p['y'], p['noLoc'] = 0, 0, 1; kg_loc['none'] += 1; print('KG NO LOCATION', p['n'], a)


for z, n, stage, sem, meg, gender, aft, a in W['kg']:
    free = 'חב"ד' in meg or 'שפרינצק' in n
    p = {'c': 'gan', 'n': 'גן ' + n, 'a': fixa(a), 'num': sem, 'age': AGE[stage], 'aft': AFT[aft], 'src': 'w',
         'meg': meg + (', ' + gender if gender else ''), 'zn': z + ('. השיבוץ לפי מועד הרישום, ולא לפי אזור' if free else '')}
    locate(p, p['a'], sem)
    p['ph'] = BYSEM[sem]['ph'] if sem in BYSEM and BYSEM[sem]['ph'].startswith('08') else ''
    q = add(p)
    if q:
        listed.append(q)
for n, stage, a, ph in W['priv']:
    p = {'c': 'gan', 'n': 'גני ' + n, 'a': a, 'age': AGE[stage], 'ph': ph, 'src': 'w', 'meg': 'חרדי, מוכר שאינו רשמי',
         'zn': 'לא לפי אזור. הרישום בעמותה ובאגף החינוך החרדי'}
    locate(p, a)
    q = add(p)
    if q:
        listed.append(q)
# special education: the booklet only says there are 49 such kindergartens, so the ones on the municipal map are shown with a note
special, old = [], []
codes = {k[3] for k in W['kg']}
for k in GK:
    if k['sem'] in codes or not k['n']:
        continue
    if not k['sp']:
        old.append((k['n'], k['sem'], k['a'])); continue
    nm = re.sub(r'\s*-?\s*(חנ"?מ|טיפולי.*)$', '', k['n']).strip()
    nm = re.sub(r'^לב מנחם$', 'לב מנחם', nm).replace('שחף-אור הנר', 'שחף, אור הנר')
    q = add({'c': 'gan', 'n': 'גן ' + nm, 'a': fixa(k['a']), 'num': k['sem'], 'ph': k['ph'], 'sp': 1, 'x': k['xy'][0], 'y': k['xy'][1], 'src': 'g',
             'meg': 'חינוך מיוחד' + (', ' + k['meg'] if k['meg'] else ''), 'zn': 'לא לפי אזור. מופיע במפת העירייה בלבד, לבירור: מרכז מריאן'})
    if q:
        special.append(q)
spread(listed + special)
print('kg', len(listed), dict(kg_loc), 'special', len(special), 'not in the booklet, not added', len(old), old)
print('moved since the GIS', moved)

# daycares: Education Ministry (code 26302), located by address. Notes on two addresses that differ in the municipal daycare booklet.
M = rd('meonot.json')
DCG = {str(a.get('symbol')): P(g[1], g[0]) for a, g in G['3'] if a.get('symbol')}
DCA = {'6910': 'משעול גושן 7', '11687': 'ירמיהו 3'}
dc_approx = []
for m in M:
    rec = str(m.get('semeL_MAON_KLKALA_MEHASAVA') or '')
    hn = {'0': '', '3321': '33'}.get(str(m['mispaR_BAIT'] or '').strip(), str(m['mispaR_BAIT'] or '').strip())
    a = fixa((clean(m['rechoV_MISGERET']) + ' ' + hn).strip())
    # code 118 is רבי דוד אבודרהם at the ministry and המרגלית in OpenStreetMap: a renamed street, and the municipality has number 100 under המרגלית
    if m['codE_RECHOV_MISGERET'] == 118 and 'מרגלית' not in a:
        a = 'המרגלית ' + hn
    g = geocode(a)
    if rec in DCG:
        g = DCG[rec] + (0, '')
    p = {'c': 'daycare', 'n': re.sub(r'\s*-?\s*\(נדיבי.*$', '', clean(m['sheM_MISGERET_IRGUNIT']).replace(' -מיל', ' מיל')).strip(' -').replace('הלמידה מיל', 'הלמידה, מיל"ה'), 'a': a,
         'st': clean(m['teuR_STATUS_RISHUY']), 'ph': phone(str(m.get('kidomeT_TELEPHONE') or '') + str(m.get('telephonE_MAON') or '')),
         'own': clean(m['sheM_BAALUT']), 'sem': str(m['semeL_MISGERET_IRGUNIT']), 'src': 'e', 't': 'מעון יום בפיקוח משרד החינוך'}
    if m['codE_RECHOV_MISGERET'] == 118 and 'אבודרהם' in m['rechoV_MISGERET']:
        p['a'] += ' (במשרד החינוך: רבי דוד אבודרהם ' + hn + ')'
    if rec in DCA:
        p['a'] += ' (בחוברת העירייה: ' + DCA[rec] + ')'
    if rec:
        p['rec'] = 1
    if 'צו הפסקה' in (m.get('teuR_SHLAV_TIPUL') or ''):
        p['warn'] = 1
    if g:
        p['x'], p['y'] = g[0], g[1]
        if g[2]:
            p['approx'] = g[2]; dc_approx.append((p['n'], a, g[2], g[3]))
        p['hood'] = hood_at(p['x'], p['y'])
    else:
        p['x'], p['y'], p['noLoc'] = 0, 0, 1; print('DC NO LOCATION', p['n'], a)
    add(p)
spread([p for p in pts if p['c'] == 'daycare' and not p.get('noLoc')])
print('dc approx', dc_approx)

# tipat halav: Health Ministry, in the city plus stations within 1.2 km outside it
DAYS = 'אבגדהוש'
for t in rd('tipot.json'):
    if t.get('close'):
        continue
    x, y = P(t['yCordinate'], t['xCordinate'])
    cn = clean(t['cityName'])
    ins = inside(x, y)
    if not ins and dist_to_boundary(x, y) > 1200:
        continue
    hrs = []
    for o in t.get('openingTimes') or []:
        iv = ', '.join(w['intervalOfTime'] for w in o.get('workingHours') or [] if w.get('intervalOfTime'))
        if iv and 1 <= o['dayNumber'] <= 7:
            hrs.append(DAYS[o['dayNumber'] - 1] + ' ' + iv)
    ad = fixa(clean(t['streetName']) + ' ' + clean(str(t.get('buildingNum') or '')))
    if clean(t.get('addressComments')):
        ad += ', ' + clean(t['addressComments'])
    p = {'c': 'tipa', 'x': x, 'y': y, 'n': re.sub(r'\s+', ' ', clean(t['stationName'])), 'a': ad, 'own': clean(t['ownerShip']),
         'ph': clean(t.get('phone1')), 'st': clean(t.get('status')), 'h': ' | '.join(hrs), 'src': 'm', 'hood': hood_at(x, y)}
    if not ins:
        p['out'] = 1; p['oc'] = cn
    add(p)
spread([p for p in pts if p['c'] == 'tipa'])

# playgrounds: municipal (GIS 17, without five marked as private), then OSM more than 40 m away
play_pts = []
for a, g in G['17']:
    if 'פרטי' in clean(a.get('remarks')):
        continue
    x, y = P(g[1], g[0])
    if any(math.dist((x, y), q) < 12 for q in play_pts):
        continue
    nm = clean(a.get('name')).replace('גן גאון הירדן גן גאון הירדן', 'גאון הירדן').replace(' / ', ', ')
    base = {'מותאם לבעלי מוגבלויות': 'גן שעשועים מונגש', 'מותאם לפעוטות': 'גן שעשועים לפעוטות'}.get(clean(a.get('type')), 'גן שעשועים')
    if add({'c': 'play', 'x': x, 'y': y, 'n': base + (', ' + nm if nm else ''), 'hood': hood_at(x, y), 'src': 'g'}):
        play_pts.append((x, y))
for e in O['poi']['elements']:
    tg, c = e['tags'], ecenter(e)
    if tg.get('leisure') != 'playground' or not c or tg.get('access') in ('private', 'no'):
        continue
    x, y = P(*c)
    if inside(x, y) and not any(math.dist((x, y), q) < 40 for q in play_pts) and add({'c': 'play', 'x': x, 'y': y, 'n': 'גן שעשועים', 'hood': hood_at(x, y), 'src': 'o'}):
        play_pts.append((x, y))

# gardens: municipal parks (GIS 16), named neighbourhood gardens and promenades from the maintenance plots (GIS 68), then OSM
g_pts = []


def garden(nm, x, y, t, src, area, extra=None):
    if any(math.dist((x, y), q[:2]) < max(q[2], 45) or (nm and q[3] == nm and math.dist((x, y), q[:2]) < 300) for q in g_pts):
        return
    q = add({'c': 'garden', 'x': round(x), 'y': round(y), 'n': nm or 'גינה ציבורית', 't': t, 'hood': hood_at(x, y), 'src': src, **(extra or {})})
    if q:
        g_pts.append((x, y, min(150, math.sqrt(area / math.pi) + 15), nm))


kind = lambda n: next((k for k in ('פארק', 'טיילת', 'שדרה') if n.startswith(k)), 'גינה ציבורית')
for a, g in sorted(G['16'], key=lambda t: -max(Polygon([Pf(q, p) for p, q in r]).area for r in t[1])):
    r = max(([Pf(q, p) for p, q in r][:-1] for r in g), key=lambda r: Polygon(r).area)
    nm = clean(a.get('name'))
    bld = '(בהקמה)' in nm
    nm = nm.replace(' (בהקמה)', '')
    acc = any(clean(b.get('name')) == nm for b, _ in G['14'])
    x, y = centroid(r)
    garden(nm, x, y, kind(nm) + (', מונגש לפי העירייה' if acc else ', בהקמה לפי מפת העירייה' if bld else ''), 'g', Polygon(r).area)
PLOT = {'גן שכונתי - דינה': 'גינת דינה', 'טיילת  משה ואהרון': 'טיילת משה ואהרון', 'טיילת הבשן': 'טיילת הבשן', 'פארק ציבורי- רחוב הכרמל': 'פארק הכרמל',
        'טיילת התמרים': 'טיילת התמרים', 'טיילת הפרחים': 'טיילת הפרחים', 'גן שכונתי בקוממיות המרגלית': 'גינה שכונתית, הקוממיות פינת המרגלית',
        "גן שכונתי שד' יחזקאל + חורש": 'גינה שכונתית, שדרת יחזקאל', 'גן שכונתי מבוא ישעיהו': 'גינה שכונתית, מבוא ישעיהו', 'גן שכונתי שמואל הנביא': 'גינה שכונתית, שמואל הנביא',
        'גן שכונתי שמגר בן ענת': 'גינה שכונתית, שמגר בן ענת', "גן שכונתי רח' מולדת פינת הגבורה": 'גינה שכונתית, המולדת פינת הגבורה',
        'גן שכונתי החיל האלמוני\\ הגבורה': 'גינה שכונתית, החייל האלמוני פינת הגבורה', 'גן שכונתי כיכר שלמה המלך': 'גינה שכונתית, שלמה המלך',
        'גן שכונתי ככר דוד המלך': 'גינה שכונתית, דוד המלך', "גן שכונתי רח' הגבורה\\ פינת השריון": 'גינה שכונתית, הגבורה פינת השריון',
        'גן שכונתי אקסודוס+ שדרות עצים מסביב': 'גינה שכונתית, אקסודוס', 'גן שכונתי כיכר המכתש הקטן': 'גינה שכונתית, כיכר המכתש הקטן',
        "גן שכונתי (סולימני) אדוריים  21-3": 'גינה שכונתית, אדוריים', 'גן האיבצן + פס ירק': 'גינה שכונתית, רחבת איבצן', 'גן שכונתי כיכר שאול המלך': 'גינה שכונתית, שאול המלך'}
PLOT = {clean(k): v for k, v in PLOT.items()}
used = set()
for a, g in sorted(G['68'], key=lambda t: -(max((Polygon([Pf(q, p) for p, q in r]).area for r in t[1] or []), default=0))):
    nm = PLOT.get(clean(a.get('garden_name')))
    if not nm or not g or nm in used:
        continue
    used.add(nm)
    r = max(([Pf(q, p) for p, q in r][:-1] for r in g), key=lambda r: Polygon(r).area)
    garden(nm, *centroid(r), kind(nm), 'g', Polygon(r).area)
print('plots not found', set(PLOT.values()) - used)
g = geocode('רחבת גרופית')
if g:
    add({'c': 'garden', 'x': g[0], 'y': g[1], 'n': 'הגינה הקהילתית', 'a': 'גרופית, שער דרום', 't': 'גינה קהילתית של רשת המתנ"סים', 'approx': 3, 'hood': hood_at(*g[:2]), 'src': 'w'})
    g_pts.append((g[0], g[1], 10, ''))
for e in O['poi']['elements']:
    c = ecenter(e)
    if e['tags'].get('leisure') == 'dog_park' and c and inside(*P(*c)):
        x, y = P(*c)
        add({'c': 'garden', 'x': x, 'y': y, 'n': 'גינת כלבים', 't': 'גינת כלבים', 'hood': hood_at(x, y), 'src': 'o'})
area_of = {}
for e in O['gr']['elements']:
    if e['type'] == 'way' and len(e.get('geometry') or []) > 3:
        area_of[('way', e['id'])] = Polygon([Pf(q['lat'], q['lon']) for q in e['geometry']]).area
small = 0
for e in sorted(O['poi']['elements'], key=lambda e: (not e['tags'].get('name'), -area_of.get((e['type'], e['id']), 0))):
    tg, c = e['tags'], ecenter(e)
    if tg.get('leisure') not in ('park', 'garden') or not c or tg.get('access') in ('private', 'no') or not inside(*P(*c)):
        continue
    nm = clean(tg.get('name:he') or tg.get('name'))
    nm = nm if re.search('[א-ת]', nm) else ''
    ar = area_of.get((e['type'], e['id']), 400)
    if not nm and (tg['leisure'] == 'garden' or ar < 300):
        small += 1; continue
    garden(nm, *P(*c), kind(nm), 'o', ar)
print('small unnamed OSM greens left out', small)

# community and culture: the community-centre network's website, municipal buildings (GIS 94, 22, 29) and OSM
bld = lambda n: next(P(g[1], g[0]) for a, g in G['94'] if clean(a['name']) == n)
osm_at = lambda n: next(P(*ecenter(e)) for e in O['poi']['elements'] if clean(e['tags'].get('name:he') or e['tags'].get('name')) == n)
lib = lambda n: next(P(g[1], g[0]) for a, g in G['22'] if clean(a['שם']) == n)
MT = 'https://matnaskg.org.il/'
C = [
    (osm_at('מתנ"ס כרמי גת'), 'מתנ"ס כרמי גת', 'נופך 4', '08-6252296', 'מתנ"ס, עם ג׳ימבורי לגיל הרך', "ג׳ימבורי: א׳ עד ה׳ 10:00-19:00", MT, 'w'),
    (bld('בית רחל'), 'בית רחל, ג׳ימבורי עולם המים', 'הארז 40', '08-6620863', 'ג׳ימבורי לגיל חצי שנה עד 6, של רשת המתנ"סים', "א׳ עד ה׳ 10:00-19:00", MT, 'w'),
    (bld('מרכז לגיל הרך'), 'מרכז מריאן לגיל הרך', 'שדרות העצמאות 28', '08-6812368', 'מרכז לגיל הרך. מרכז את הרישום לגני הילדים', '', '', 'g'),
    (bld('ספריה העירונית'), 'הספרייה העירונית', 'שדרות העצמאות 45', '08-6813888', 'ספרייה, עם שעת סיפור לילדים', "א׳ עד ה׳ 10:00-18:45, ו׳ 08:00-12:45", MT, 'w'),
    (bld('כותר פיס ספריה'), 'כותר פיס, ספרייה', 'המעפיל 1', '08-6818762', 'ספרייה, לפי העירייה', '', '', 'g'),
    (lib('ספריית החסידות'), 'ספריית החסידות', 'גאון הירדן 31', '08-6602275', 'ספרייה, לפי העירייה', '', '', 'g'),
    (osm_at('היכל התרבות קריית גת'), 'היכל התרבות', '', '', 'היכל תרבות', '', MT, 'o')]
for xy, n, a, ph, t, h, web, src in C:
    add({'c': 'comm', 'x': xy[0], 'y': xy[1], 'n': n, 'a': a, 'ph': ph, 't': t, 'h': h, 'web': web, 'hood': hood_at(*xy), 'src': src})
for a, g in G['29']:
    n = clean(a['name'])
    if 'ילדים' not in clean(a.get('crowd')):
        continue
    x, y = P(g[1], g[0])
    n = {'רובע מגדים\\תמרים': 'מרכז קהילתי המגדים', 'קמפוס נביאים': 'קמפוס נביאים'}.get(n, 'מרכז קהילתי ' + n)
    ad = {'קמפוס נביאים': 'מבוא ישעיהו 1', 'מרכז קהילתי הערבה': 'כיכר המכתש הקטן', 'מרכז קהילתי נחשון': 'מבצע נחשון'}.get(n, re.sub('^רחוב ', '', clean(a['address'])))
    add({'c': 'comm', 'x': x, 'y': y, 'n': n, 'a': ad, 'ph': '08-6354960' if 'קמפוס' in n else phone(a.get('phone')),
         't': 'מרכז קהילתי, לפי העירייה: ' + clean(a['crowd']), 'hood': hood_at(x, y), 'src': 'g'})

# public shelters: the municipal list of usable shelters, at the GIS point with the same number (GIS 34)
# numbers 15 and 215 are swapped between the map and the list (both by address and by quarter)
SWAP = {'15': '215', '215': '15'}
SH = collections.defaultdict(list)
for a, g in G['34']:
    SH[clean(a.get('shelter_nu'))].append((clean(a.get('address')), P(g[1], g[0])))
for qr, a0, num, lv, acc in W['sh']:
    num2 = '207' if num == '217' and 'הגפן' in a0 else num  # a typing error in the list: 207 on the map, and 217 is on ניל"י
    base = re.sub(r'\s+(ליד|מול|מאחורי)\s+', ' ', a0)
    g = geocode(base)
    p = {'c': 'shelter', 'n': 'מקלט ' + num2 + ("'" if re.fullmatch('[א-ת]', num2) else ''), 'a': a0, 't': 'מקלט ציבורי, לפי העירייה', 'lv': lv, 'acc': acc or '', 'src': 'w'}
    if len(num2) == 2 and re.fullmatch('[א-ת]+', num2):
        p['n'] = 'מקלט ' + num2[0] + '"' + num2[1]
    gn = SWAP.get(num2, num2)
    if gn in SH:
        x, y = SH[gn][0][1]
        if g and math.dist((x, y), g[:2]) > 200:
            print('shelter far from its address', num2, a0, SH[num2][0][0], round(math.dist((x, y), g[:2])), g[2:])
        if num2 == '17':  # the map puts it in another quarter; the list and the street agree on הפרחים
            x, y, p['approx'] = g[0], g[1], 2
    elif g:
        x, y = g[:2]
        p['approx'] = g[2] or 2; print('shelter by address', num, a0, g)
    else:
        print('SHELTER NO LOCATION', num, a0); continue
    p['x'], p['y'], p['hood'] = x, y, hood_at(x, y)
    add(p)
MF = {'חניית מגע"ר': 'הרימון, חניית המגע"ר', 'תחנת הסעים תחנה מרכזית': 'התחנה המרכזית', 'כניסה צפונית כיוון צפון שד לכיש': 'שדרות לכיש, הכניסה הצפונית לעיר',
      'סטרומה 1 - סיננטי': 'סטרומה 1, ליד המגרש הסינתטי', 'פארק אגוז (מאחורי הקיוסק)': 'פארק אגוז', 'מגרש שסיננטי )(צה"ל 11)': 'שדרות צה"ל 11, ליד המגרש הסינתטי',
      'חניית קופ"ח כללית - שד גת 139': 'שדרות גת 139, חניית קופת חולים כללית', 'קופת חולים כלללית - שבטי ישראל 27': 'שבטי ישראל 27, ליד קופת חולים כללית',
      'שוק בגדים -שד פז 34': 'שדרת פ"ז 34', 'שדרת פז 70 - חניה מרכז מסחרי סמוך לבית הלחם': 'שדרת פ"ז 70, חניית המרכז המסחרי', 'הקוממיות 97 (מנהל הנדסה)': 'הקוממיות 97',
      'בית העלמין -] ישראל פולק 46': 'ישראל פולק 46, בית העלמין', 'אדוריים 2 (תחנת הסעים)': 'אדוריים 2, תחנת ההסעים', 'מרכזון הכרמל - הכרמל 10': 'הכרמל 10, המרכז המסחרי',
      'בית ספר שבז"י (גני ילדים)(': 'בית ספר שבז"י, ליד גני הילדים', 'בית ספר שבז"י - (גני ילדים)': 'בית ספר שבז"י, ליד גני הילדים', 'שד העצמאות 68 (השירות הפסיכולוגי)': 'שדרות העצמאות 68',
      'כניסה צפונית - שד לכיש 71': 'שדרות לכיש 71', 'מרכזון סטרומה - משעול המכתש': 'משעול המכתש, המרכז המסחרי', 'שד העצמאות 37': 'שדרות העצמאות 37',
      'שד העצמאות 37 חניית מתנ"ס סמוך לקו"פח כללית': 'שדרות העצמאות 37, חניית המתנ"ס', 'האדמו"ר מחב"ד 12': 'האדמו"ר מחב"ד 12', 'ביה"ס חינוך מיוחד': 'ליד בית הספר לחינוך מיוחד',
      '1 ספורטאק מסלול ריצה': 'ספורטק כרמי גת, מסלול הריצה', 'ספורטאקמסלול ריצה 2': 'ספורטק כרמי גת, מסלול הריצה', 'כניסה ספורטאק': 'ספורטק כרמי גת, הכניסה',
      'ספורטאק מגרשים': 'ספורטק כרמי גת, המגרשים', 'ספורטאק ליד הדשא': 'ספורטק כרמי גת, ליד הדשא', 'רחבת 12 חנויות': 'רחבת 12 החנויות', 'בית העלמין מזרחי': 'בית העלמין, החלק המזרחי'}
for a, g in G['39']:
    st = clean(a.get('street'))
    if re.match(r'\d+[א-ת]', st):
        continue  # a test record
    x, y = P(g[1], g[0])
    add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מיגונית', 'a': MF.get(st, st), 't': 'מיגונית, לפי מפת העירייה', 'hood': hood_at(x, y), 'src': 'g'})

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

# ---------- registration zones: the quarters of the booklet, drawn from the municipal quarters ----------
# the booklet puts the kindergartens of the GIS quarter השופטים under מלכי ישראל. הנביאים has only Chabad kindergartens (no zone), and
# פ"ז, החורש, המלאכה and the industrial area are not in the booklet at all.
ZQ = {'מלכי ישראל': ['מלכי ישראל', 'השופטים'], 'בני ישראל': ['בני ישראל'], 'הפרחים': ['הפרחים'], 'המגדים': ['המגדים'], 'גליקסון': ['גליקסון'],
      'אתרי המקרא': ['אתרי המקרא'], 'שער דרום וההעפלה': ['שער דרום', 'ההעפלה'], 'הקוממיות': ['הקוממיות'], 'צה"ל': ['צה"ל'], 'הבנים ורמות דוד': ['הבנים', 'רמות דוד'],
      'כרמי גת': ['כרמי גת, אבני החושן', 'כרמי גת, האישה העברייה', 'כרמי גת, הנחלים']}
zones = []
for z, qs in ZQ.items():
    u = unary_union([QP[q].buffer(12) for q in qs]).buffer(-12)
    polys = [u] if u.geom_type == 'Polygon' else list(u.geoms)
    zones.append({'n': 'אזור רישום ' + z, 'city': 'r', 'r': [enc(dp(list(p.exterior.coords), 1.5)[:-1]) for p in polys if p.area > 500]})
    print('zone', z, len(polys), 'outside it:', [p['n'] for p in pts if p['c'] == 'gan' and p.get('zn') == z and not u.contains(Point(p['x'], p['y']))])

print('address index: gis', gis_n, 'osm', osm_n)

# ---------- walking network ----------
Q = 2.5
key = lambda p: (round(p[0] / Q), round(p[1] / Q))
cnt = collections.Counter()
ways = []
for w in walk_ways:
    if not any(inbb(x, y) for x, y in w):
        continue
    ks = [key(p) for p in w]
    ways.append((w, ks))
    for i, k in enumerate(ks):
        cnt[k] += 1 if 0 < i < len(ks) - 1 else 2
jid, JX = {}, []
edges = []
for w, ks in ways:
    start = 0
    for i in range(1, len(w)):
        if i == len(w) - 1 or cnt[ks[i]] >= 2:
            seg = w[start:i + 1]
            a, b = ks[start], ks[i]
            for k, p in ((a, seg[0]), (b, seg[-1])):
                if k not in jid:
                    jid[k] = len(JX); JX.append((k[0] * Q, k[1] * Q))
            L = sum(math.dist(p, q) for p, q in zip(seg, seg[1:]))
            if jid[a] != jid[b] or L > 5:
                edges.append((jid[a], jid[b], L, seg))
            start = i
par = list(range(len(JX)))


def fd(i):
    while par[i] != i:
        par[i] = par[par[i]]; i = par[i]
    return i


for a, b, _, _ in edges:
    par[fd(a)] = fd(b)
comp = collections.Counter(fd(i) for i in range(len(JX)))
big = comp.most_common(1)[0][0]
keep = [i for i in range(len(JX)) if fd(i) == big]
remap = {o: n for n, o in enumerate(keep)}
j = []
px = py = 0
for o in keep:
    x, y = round(JX[o][0]), round(JX[o][1])
    j += [x - px, y - py]; px, py = x, y
e_out = []
for a, b, L, seg in edges:
    if a not in remap or b not in remap or (a == b and L < 5):
        continue
    mid = dp(seg, 1.5)[1:-1]
    r = [remap[a], remap[b], max(1, round(L))]
    qx, qy = round(JX[a][0]), round(JX[a][1])
    for x, y in mid:
        x, y = round(x), round(y)
        r += [x - qx, y - qy]; qx, qy = x, y
    e_out.append(r)

data = {'boundary': boundary, 'roads': roads, 'green': green, 'hoods': hoods, 'addr': addr_out, 'streets': streets,
        'pts': pts, 'zones': zones, 'labels': labels}
os.makedirs(OUT, exist_ok=True)
json.dump(data, open(os.path.join(OUT, 'data.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
json.dump({'j': j, 'e': e_out}, open(os.path.join(OUT, 'walk.json'), 'w'), separators=(',', ':'))
c = collections.Counter(p['c'] for p in pts)
print('points', dict(c))
print('by src', dict(collections.Counter((p['c'], p['src']) for p in pts)))
print('roads', len(roads), 'green', len(green), 'labels', len(labels), 'streets idx', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('walk nodes', len(keep), 'of', len(JX), 'edges', len(e_out))
print('sizes', len(json.dumps(data, ensure_ascii=False, separators=(',', ':'))), len(json.dumps({'j': j, 'e': e_out}, separators=(',', ':'))))
