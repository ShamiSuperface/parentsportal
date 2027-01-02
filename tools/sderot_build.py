"""Build the Sderot data and walk blocks from raw sources.
Usage: python3 tools/sderot_build.py RAW_DIR OUT_DIR   (needs pyproj)
Sources, collected on 2.1.2027:
- registry.json: the Education Ministry registry (data.gov.il, mosdot_edu, code 1031), kindergartens and daycares.
- ganim.tsv: the kindergarten list of 2025-26 in the municipality's registration booklet for 2026-27. The municipal site (sderot.muni.gov.il)
  and the booklet are not open to the cloud server and were read in a browser. In five rows the printed code belongs to another
  kindergarten (568030, 666255, 666271, 776393, 621060): the code here follows the registry's name.
- meonot.json (Education Ministry daycares, code 10314, staff names removed) and tipot_all.json (Health Ministry stations).
- g_miguniot_0525_0.json (protective shelters, July 2025) and g_neighborhood_1_0.json: the city's own ArcGIS Online account, sderotgis.
- govmap.json: GovMap address search. hw.json, gr.json, bnd.json, places.json: OpenStreetMap, bbox 31.49,34.555,31.56,34.64. Boundary: relation 1380001.
Names of staff are not in the files and must not be added.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib
from pyproj import Transformer

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 31.5265, 34.5970
CO = math.cos(math.radians(LAT0)) * 111320
P = lambda lat, lon: (round((lon - LON0) * CO), round((lat - LAT0) * 110540))
Pf = lambda lat, lon: ((lon - LON0) * CO, (lat - LAT0) * 110540)


def ov(name):
    return json.load(open(os.path.join(RAW, name), encoding='utf-8'))['elements']


O = {'hw': [{'tg': e.get('tags') or {}, 'g': [[p['lat'], p['lon']] for p in e.get('geometry') or []]} for e in ov('hw.json') if e['type'] == 'way'],
     'gr': [{'tg': e.get('tags') or {}, 'g': [[p['lat'], p['lon']] for p in e.get('geometry') or []]} for e in ov('gr.json') if e['type'] == 'way']}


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
    s = s.replace('\u200b', '').replace('\xa0', ' ').replace('\u200e', '').replace('\u200f', '')
    return re.sub(r'\s+', ' ', s.replace('\r', ' ').replace('\n', ' ')).strip()


# ---------- boundary: OSM relation, all the parts ----------
def rings(rel):
    segs = [[(p['lat'], p['lon']) for p in m['geometry']] for m in rel['members'] if m['type'] == 'way' and m.get('role') != 'inner' and m.get('geometry')]
    out = []
    while segs:
        r = segs.pop(0)
        while r[0] != r[-1]:
            i = next(i for i, s in enumerate(segs) if r[-1] in (s[0], s[-1]))
            s = segs.pop(i)
            r += s[1:] if s[0] == r[-1] else s[::-1][1:]
        out.append(r)
    return out


BR = [[Pf(*p) for p in r[:-1]] for r in rings(next(e for e in ov('bnd.json') if e['id'] == 1380001))]
BR.sort(key=len, reverse=True)
inside = lambda x, y: sum(pip(x, y, r) for r in BR) % 2 == 1
bx = [p[0] for r in BR for p in r]; by = [p[1] for r in BR for p in r]
BB = (min(bx) - 1300, min(by) - 1300, max(bx) + 1300, max(by) + 1300)
inbb = lambda x, y: BB[0] <= x <= BB[2] and BB[1] <= y <= BB[3]


def dist_to_boundary(x, y):
    best = 1e18
    for (x1, y1), (x2, y2) in ((a, b) for r in BR for a, b in zip(r, r[1:] + r[:1])):
        vx, vy = x2 - x1, y2 - y1
        l2 = vx * vx + vy * vy or 1
        t = max(0, min(1, ((x - x1) * vx + (y - y1) * vy) / l2))
        best = min(best, math.hypot(x - x1 - t * vx, y - y1 - t * vy))
    return best


boundary = [enc(dp(r + [r[0]], 1.0)[:-1]) for r in BR]

def rows(name):
    return [l.rstrip('\n').split('|') for l in open(os.path.join(RAW, name), encoding='utf-8') if l.strip() and l[0] != '#']


# ---------- sources ----------
REGI = {str(r['SEMEL_MOSAD']): r for r in json.load(open(os.path.join(RAW, 'registry.json'), encoding='utf-8'))}
GM = list(json.load(open(os.path.join(RAW, 'govmap.json'), encoding='utf-8')).values())
for v in GM:
    v['n'] = re.sub(r'\s*שדרות\s*$', '', clean(v['t']))
POI_EL = ov('gr.json') + [e for e in ov('bnd.json') if (e.get('tags') or {}).get('leisure')]


def ctr(e):
    if 'lat' in e:
        return P(e['lat'], e['lon'])
    if e.get('geometry'):
        r = [P(p['lat'], p['lon']) for p in e['geometry']]
        return tuple(round(q) for q in (centroid(r[:-1]) if r[0] == r[-1] and len(r) > 3 else r[0]))
    b = e.get('bounds')
    return P((b['minlat'] + b['maxlat']) / 2, (b['minlon'] + b['maxlon']) / 2) if b else None


def centroid(r):
    a = cx = cy = 0
    for (x1, y1), (x2, y2) in zip(r, r[1:] + r[:1]):
        w = x1 * y2 - x2 * y1
        a += w; cx += (x1 + x2) * w; cy += (y1 + y2) * w
    return (cx / (3 * a), cy / (3 * a)) if abs(a) > 1e-6 else r[0]


# the municipality's own neighbourhood areas
def gis(name):
    return [(f['attributes'], f['geometry']) for f in json.load(open(os.path.join(RAW, 'g_' + name + '_0.json'), encoding='utf-8'))['features']]


HN = {'נאות המיסדים': 'נאות המייסדים', 'נאות המוזיקה מרכז': 'נאות המוזיקה'}
HR = [(HN.get(a['reg_name'], a['reg_name']), [[Pf(q[1], q[0]) for q in r] for r in g['rings']]) for a, g in gis('neighborhood_1') if a['reg_name'] != 'שכונה בתכנון']
hoods = [[n] + [round(q) for q in centroid(max(rs, key=len)[:-1])] for n, rs in HR]


def hood(x, y):
    """The neighbourhood of a point, or the nearest one up to 60 m away (the areas leave out the roads)."""
    for n, rs in HR:
        if sum(pip(x, y, r) for r in rs) % 2:
            return n
    d, n = min((min(math.hypot(x - a[0] - t * (b[0] - a[0]), y - a[1] - t * (b[1] - a[1])) for r in rs for a, b in zip(r, r[1:]) for t in (0, .25, .5, .75, 1)), n) for n, rs in HR)
    return n if d < 60 else None


# ---------- OSM roads ----------
RC = {'motorway': 0, 'trunk': 0, 'motorway_link': 0, 'trunk_link': 0, 'primary': 1, 'primary_link': 1,
      'secondary': 2, 'secondary_link': 2, 'tertiary': 3, 'tertiary_link': 3,
      'residential': 4, 'unclassified': 4, 'living_street': 4, 'road': 4,
      'service': 5, 'pedestrian': 5}
WALK = set(RC) - {'motorway', 'motorway_link', 'trunk_link'} | {'footway', 'path', 'steps', 'cycleway', 'track', 'corridor'}
roads, labels_src, walk_ways = [], [], []
for e in O['hw']:
    tg = e.get('tg') or {}
    h = tg.get('highway')
    g = e.get('g') or []
    if len(g) < 2:
        continue
    pts = [Pf(a, b) for a, b in g]
    if not any(inbb(x, y) for x, y in pts):
        continue
    if h in RC and tg.get('area') != 'yes':
        roads.append([RC[h]] + enc(dp(pts, 1.5)))
        nm = clean(tg.get('name:he') or tg.get('name'))
        if nm and re.search('[\u0590-\u05ff]', nm):
            labels_src.append((nm, RC[h], pts))
    if h in WALK and tg.get('area') != 'yes' and tg.get('access') not in ('private', 'no') and tg.get('foot') not in ('no', 'private'):
        walk_ways.append(pts)

LCLS = {0: 0, 1: 1, 2: 1, 3: 2, 4: 3, 5: 3}
labels, placed = [], collections.defaultdict(list)
for nm, rc, pts in sorted(labels_src, key=lambda t: (t[1], -sum(math.dist(a, b) for a, b in zip(t[2], t[2][1:])))):
    L = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
    if L < 60:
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
    if any(math.dist((x, y), q) < 220 for q in placed[nm]):
        continue
    placed[nm].append((x, y))
    labels.append([nm, round(x), round(y), round(ang, 2), LCLS[rc]])

# ---------- OSM green ----------
GT = {'park': 0, 'garden': 0, 'grass': 0, 'meadow': 0, 'village_green': 0, 'recreation_ground': 0, 'dog_park': 0, 'playground': 0,
      'water': 1, 'pitch': 2, 'forest': 3, 'wood': 3, 'scrub': 3, 'cemetery': 3, 'orchard': 3}
green = []
for e in O['gr']:
    tg = e.get('tg') or {}
    k = tg.get('leisure') or tg.get('landuse') or tg.get('natural') or ('water' if tg.get('water') else None)
    if k not in GT or not e.get('g'):
        continue
    r = [Pf(a, b) for a, b in e['g']]
    if len(r) < 3 or not any(inbb(x, y) for x, y in r):
        continue
    s = dp(r, 1.5)
    if len(s) >= 3:
        green.append([GT[k]] + enc(s))


# ---------- address index: GovMap house numbers ----------
def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


# one spelling for each street. GovMap repeats each house under several spellings of its street: spellings whose houses
# stand on the same points are one street
BY = collections.defaultdict(dict)
for v in GM:
    m = re.match(r'^(.*?)\s+(\d+)\s*([א-ת]?)$', v['n']) if v['k'] == 'address' else None
    if m and re.search('[א-ת]{2}', m.group(1)):
        x, y = P(v['lat'], v['lon'])
        if inside(x, y) or dist_to_boundary(x, y) < 60:
            BY[m.group(1)].setdefault(m.group(2) + m.group(3), (x, y))
def wnorm(w):
    w = w.replace('"', '').replace("'", '')
    return w[1:] if len(w) > 3 and w[0] == 'ה' else w


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'הרב', 'דרך', 'משעול', 'כיכר', 'נתיב'}


def key(s):
    ws = [w for w in re.split(r'[\s\-]+', clean(s).replace('״', '"').replace('׳', "'")) if w]
    return ' '.join(sorted(wnorm(w) for w in ws if w.replace("'", '') not in STOP)) or s


OSMN = {clean(e['tg'].get('name:he') or e['tg'].get('name')) for e in O['hw']}
# numbers of plots and of flats (446, 472), far beyond the houses of the street
for a in BY:
    BY[a] = {h: q for h, q in BY[a].items() if int(re.match(r'\d+', h).group()) <= 200}
BY = {a: v for a, v in BY.items() if v}
par = {a: a for a in BY}


def root(a):
    while par[a] != a:
        a = par[a]
    return a


def spelling(a, c):
    """The same name written in two ways. A street that was renamed stays in the index under both names."""
    x, y = key(a.replace("חט'", '')), key(c.replace('חטיבת ', ''))
    return difflib.SequenceMatcher(None, x, y).ratio() > .75 or set(x.split()) <= set(y.split()) or set(y.split()) <= set(x.split())


L_ = sorted(BY)
for i, a in enumerate(L_):
    for c in L_[i + 1:]:
        com = [h for h in BY[a] if h in BY[c]]
        same = sum(1 for h in com if math.dist(BY[a][h], BY[c][h]) < 3)
        if same and same >= .6 * len(com) and not spelling(a, c):
            print('renamed street, both names kept:', a, c)
        elif same and same >= .6 * len(com):
            par[root(a)] = root(c)
grp = collections.defaultdict(list)
for a in BY:
    grp[root(a)].append(a)
PREF = set()
FIX = {}
for g in grp.values():
    best = max(g, key=lambda a: (a in PREF, a in OSMN, len(BY[a]), len(a)))
    for a in g:
        if a != best:
            FIX[a] = best
    if len(g) > 1:
        print('one street:', best, '<-', [a for a in g if a != best])
CANON = [a for a in BY if a not in FIX]


addr = collections.defaultdict(dict)
streets = {}
for a, v in sorted(BY.items(), key=lambda t: t[0] not in CANON):
    for h, q in v.items():
        addr[FIX.get(a, a)].setdefault(h, q)
for e in O['hw']:
    nm = clean(e['tg'].get('name:he') or e['tg'].get('name'))
    nm = FIX.get(nm, nm)
    if not nm or not re.search('[א-ת]', nm) or re.search('^(כביש|כיכר|שביל|טיילת|ואדי|דרך גבעת|דרך חיץ|מערת|ירידה)', nm) or nm in addr or nm in streets or len(e['g']) < 2 or key(nm) in {key(k) for k in addr}:
        continue
    q = [Pf(a, b) for a, b in e['g']]
    x, y = q[len(q) // 2]
    if inside(x, y):
        streets[nm] = [round(x), round(y)]
AK = [key(k) for k in addr]
drop = [k for k in streets if difflib.get_close_matches(key(k), AK, n=1, cutoff=0.86)]
print('street spellings dropped:', drop, 'kept:', [k for k in streets if k not in drop])
streets = {k: v for k, v in streets.items() if k not in drop}
# other spellings of streets that have house numbers, and names that are not streets
OTHER = {'הורד', 'כניסת ספקים', 'רימון - בית ספר למוסיקה', '"כיכר "הפנתרים השחורים', 'עוקף שדרות', 'כירנור', 'מונטיפיורי', 'גיורא יוספטל', 'אליהו גולומב', 'ש"י עגנון', 'הרב בר חן', 'גרנית'}
streets = {k: v for k, v in streets.items() if k not in OTHER}
addr['גרנית'] = addr['גרניט']   # the municipality and OpenStreetMap write גרנית, GovMap writes גרניט
# streets that only GovMap has, without house numbers
for v in GM:
    n = v['n']
    if v['k'] == 'street' and n not in FIX and n not in addr and n not in streets and not n.startswith('כיכר') and key(n) not in {key(k) for k in list(addr) + list(streets)}:
        x, y = P(v['lat'], v['lon'])
        if inside(x, y) and not difflib.get_close_matches(key(n), [key(k) for k in list(addr) + list(streets)], n=1, cutoff=0.86):
            streets[n] = [x, y]; print('street from GovMap only:', n)
addr_out = {st: [[h, x, y] for h, (x, y) in sorted(v.items(), key=lambda kv: numkey(kv[0]))] for st, v in addr.items()}
SK = {key(n): n for n in list(streets) + list(addr_out)}


def split_addr(a):
    a = clean(a).replace('״', '"').replace('׳', "'")
    m = re.match(r'^(.*?)\s*(\d+)\s*([א-ת](?=\s|$|/))?', a)
    if not m or not m.group(1):
        return a, ''
    return m.group(1).strip(' ,'), m.group(2) + (m.group(3) or '')


# the municipality's or the ministry's spelling -> GovMap's
ALIAS = {'הרב שלום איפרגן': 'דרך הרב שלום איפרגן', 'דרך הרב שלום איפר': 'דרך הרב שלום איפרגן', 'הרב עובדיה יוסף': 'הרב יוסף עובדיה', 'ישראל אבוחצירה': 'ישראל אבו חצירא',
         'משעול דגניה': 'דגניה', 'פעמונית': 'משעול פעמונית', 'נחל הירדן': 'שדרות נחל הירדן', 'בר לב': 'חיים בר לב', 'משעול קק"ל': 'קרן קיימת לישראל', 'נתן אלבז': 'נתן אלבז'}


def geocode(a):
    """(x, y, approx, street) or None. approx 2 = nearby house number, 3 = street midpoint."""
    st, hn = split_addr(a)
    st = ALIAS.get(st, st)
    st = FIX.get(st, st)
    s2 = st if st in addr or st in streets else SK.get(key(st))
    if not s2:
        m = difflib.get_close_matches(key(st), list(SK), n=1, cutoff=0.84)
        if m:
            s2 = SK[m[0]]; print('street fuzzy:', st, '->', s2)
    if s2 in addr:
        v = addr[s2]
        b = re.sub('[א-ת]$', '', hn)
        for h in (hn, b, b + 'א'):
            if h and h in v:
                return v[h] + (0, s2)
        nums = [(numkey(h)[0], h) for h in v]
        if hn:
            n = numkey(hn)[0]
            t = min([t for t in nums if t[0] % 2 == n % 2] or nums, key=lambda t: abs(t[0] - n))
            if abs(t[0] - n) > 6:
                t = min(nums, key=lambda t: abs(t[0] - n))
            return v[t[1]] + (2 if abs(t[0] - n) <= 6 else 3, s2)
        cx = sum(q[0] for q in v.values()) / len(v); cy = sum(q[1] for q in v.values()) / len(v)
        return min(v.values(), key=lambda q: math.dist(q, (cx, cy))) + (3, s2)
    if s2:
        return tuple(streets[s2]) + (3, s2)
    return None


# ---------- points ----------
pts = []


def add(p):
    x, y = p['x'], p['y']
    if not p.get('noLoc') and not p.get('out') and not inside(x, y):
        if p['c'] not in ('play', 'garden'):
            print('outside, dropped:', p['c'], p['n'], p.get('a'))
        return False
    p['city'] = 'r'
    p['hood'] = hood(x, y) if not p.get('out') else None
    q = {k: v for k, v in p.items() if v not in (None, '', [])}
    pts.append(q)
    return q


def phone(s):
    s = re.sub(r'[^\d-]', '', s or '')
    d = s.replace('-', '')
    if re.fullmatch(r'0[23489]\d{7}', d):
        return d[:2] + '-' + d[2:]
    if re.fullmatch(r'0[57]\d{8}', d):
        return d[:3] + '-' + d[3:]
    return ''


same_addr = collections.defaultdict(int)


def spread(x, y):
    """Places that share a point are spread 5 m apart so each can be tapped."""
    k = same_addr[(x, y)]; same_addr[(x, y)] += 1
    if k:
        return round(x + 5 * math.cos(k * 2.1)), round(y + 5 * math.sin(k * 2.1))
    return x, y


TO84 = Transformer.from_crs(2039, 4326, always_xy=True)
ITM = lambda x, y: P(*TO84.transform(float(x), float(y))[::-1])
STREAM = lambda r: r['TEUR_PIKOH1'] + ('. מוכר שאינו רשמי' if 'מוכר' in r['TEUR_MAMAD'] else '')

# kindergartens: the municipality's list (name, ages, address, stream) joined by institution code to the ministry's registry. Many
# kindergartens moved and both the registry and GovMap keep old points, so the municipal address wins. When GovMap lacks the house
# number, PT below gives the point, or else the nearest house is used
REGP = lambda sem: ITM(REGI[sem]['X'], REGI[sem]['Y'])
# addresses whose house number is not in GovMap: one point for each address, and how exact it is (None = exact, 2 = near, 3 = the street only)
PT = {'שאר ישוב 15': (P(31.53012, 34.60313), None),        # GovMap names both kindergartens there, on a kindergarten building in OpenStreetMap
      'שאר ישוב 35': (P(31.52921, 34.60273), None),        # GovMap: גן פעמונית
      'סחלב 4': (P(31.53175, 34.59842), None),             # GovMap: גן אנפה
      'המעפילים 51': (P(31.53487, 34.59272), None),        # GovMap: ארז and לוטוס, on a kindergarten building in OpenStreetMap
      'המעפילים 33': (REGP('639138'), None),               # the registry, "very high" accuracy, 75 m from number 51
      'הרב שלום איפרגן 30': ({'תמר': P(31.52197, 34.58894), 'סחלב': P(31.5221, 34.58891), 'חצב': P(31.52156, 34.58898), 'רותם': P(31.52167, 34.58895)}, 2),   # GovMap names all four there, next to number 12
      'הרב שלום איפרגן 2': (P(31.52088, 34.59052), 2),     # GovMap: חבצלת and נורית, on a kindergarten in OpenStreetMap
      'נחל דולב 18': (REGP('762609'), 2), 'הרבי מלובביץ׳ 6': (REGP('666263'), 2), 'קרן היסוד 21': (REGP('533521'), 2), 'לובה אליאב 4': (REGP('792713'), 2),   # between the neighbouring numbers
      'משה דיין 903': (REGP('568030'), 3), 'אהבת ציון': (REGP('656322'), 3), 'פעמונית': (REGP('765941'), 3)}
GG = [(re.sub(r'^(גן ילדים - |גן ילדים )(גן )?', '', v['n']).replace('גן ', '', 1), P(v['lat'], v['lon'])) for v in GM if v['k'] in ('poi', 'institutes') and v['n'].startswith('גן ') and 'ציבורי' not in v['n']]
DIFF = {'650697', '679217', '679233', '575464'}   # the stream on the municipal list is not the registry's
seen = set()
for sem, n, age, a, st, rem in rows('ganim.tsv'):
    r = REGI[sem]
    seen.add(sem)
    sp = r['TEUR_SUG_CHINUCH'] == 'מיוחד'
    if sp != (st == 'חינוך מיוחד'):
        print('special education differs', sem, n)
    pik = 'ממלכתי דתי' if 'ממלכתי דתי' in st + rem else 'ממלכתי'
    if 'מוכר' in st:
        meg = 'חרדי. ' + st + ('. ' + rem if rem else '')
    else:
        meg = 'חינוך מיוחד, ' + rem if sp else st
        if (pik != r['TEUR_PIKOH1']) != (sem in DIFF):
            print('stream differs', sem, n, pik, r['TEUR_PIKOH1'])
        if sem in DIFF:
            meg += '. זרם אחר לפי מאגר משרד החינוך'
    g = geocode(a)
    q, apx = g[:2], g[2] or None
    if a in PT:
        q, apx = PT[a]
        if isinstance(q, dict):
            q = q[n]
    if apx or a in PT:
        print('kindergarten point', sem, n, a, '| estimated:', apx, 'from the nearest house', round(math.dist(q, g[:2])), 'registry', round(math.dist(q, REGP(sem))))
    elif math.dist(q, REGP(sem)) > 400:
        print('registry point far from the address', n, a, round(math.dist(q, REGP(sem))))
    x, y = spread(round(q[0]), round(q[1]))
    add({'c': 'gan', 'n': n if n.startswith('גן ') else 'גן ' + n, 'num': sem, 'src': 'eu', 'sp': 1 if sp else None, 'meg': meg, 'a': a if not a.endswith(' 903') else 'משה דיין, מגרש 903',
         'age': age, 'x': x, 'y': y, 'approx': apx})
RN = {'767798': 'גן ילדים שדרות 20', '729962': 'גן ילדים שדרות 01'}
for sem, r in REGI.items():
    if r['TEUR_TAT_SUG_MISGERET'] == 'גן ילדים' and sem not in seen:
        sp = r['TEUR_SUG_CHINUCH'] == 'מיוחד'
        q = REGP(sem)
        n = RN.get(sem) or clean(r['SHEM_MOSAD'])
        print('registry only', sem, n, r['TEUR_PIKOH1'], r['TEUR_MAMAD'], r['TEUR_SUG_CHINUCH'], r['RAMAT_DIYUK_MIKUM'], r['TEUR_SHLAV_HINUH'], r['TEUR_SIBAT_STATUS'])
        x, y = spread(round(q[0]), round(q[1]))
        add({'c': 'gan', 'n': n if n.startswith('גן ') else 'גן ' + n, 'num': sem, 'src': 'e2', 'sp': 1 if sp else None, 'meg': ('חינוך מיוחד, ' if sp else '') + STREAM(r) + '. לא מופיע ברשימת העירייה', 'x': x, 'y': y, 'approx': None if r['RAMAT_DIYUK_MIKUM'] == 'גבוהה מאוד' else 3})

# daycares: Education Ministry (code 10314)
dc_approx, dc_far = [], []
HIGH = lambda r: r['RAMAT_DIYUK_MIKUM'] == 'גבוהה מאוד'
DN = {'65854': 'מעון מיקה 1, בראשית', '66779': 'מעון מיקה 2, סיפור מתוק', '67140': 'מעון מיקה 3, צליל', '77214': 'מעון מיקה 4, כלניות', '88195': 'מעון נחל דולב', '11074': 'מעון מיקה 6, שדרות בפארק',
      '66787': 'מעון ויצו המעפילים', '65342': 'מעון ויצו הרצוג', '65367': 'מעון ויצו רפפורט', '67108': 'מעון נעמ״ת אקליפטוס', '65748': 'מעון נעמ״ת צאלון', '66258': 'מעון איילת', '65821': 'מעון ברקת', '11834': 'מעון לשם',
      '66746': 'מעון ספיר', '66324': 'מעון שוהם', '66563': 'מעון חיה מושקה', '11857': 'מעון שירה משולם', '12376': 'מעון אנאל', '12341': 'מעון אנאל שקדיה', '10555': 'מעון טיף וטף'}
DP = {'66779': P(31.52988, 34.58905), '66258': P(31.5258, 34.58843)}   # GovMap: מעון יום מיקה 2, מעונות איילת
DA = {'65854': 'בר לב 4', '66779': 'בר לב 4', '66258': 'הרב שלום איפרגן 20', '66746': 'משה דיין 9', '66605': 'נתן אלבז 22', '11857': 'זלמן שז״ר 36'}   # the city's address, or a fuller spelling
for m in sorted(json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8')), key=lambda m: str(m['semeL_MISGERET_IRGUNIT'])):
    if m['codE_YISHUV_MISGERET'] != 10314:
        continue
    sem = str(m['semeL_MISGERET_IRGUNIT'])
    st = re.sub(r'^(רח|רחוב|שכ)\s+', '', clean(m['rechoV_MISGERET'])).strip()
    a = DA.get(sem) or (FIX.get(st, st) + ' ' + str(m['mispaR_BAIT'] or '')).strip()
    g = geocode(a)
    r = REGI.get(sem)
    q = ITM(r['X'], r['Y']) if r else None
    apx = g[2] if g else 3
    if sem in DP:
        g, q, apx = DP[sem] + (0,), None, 0
    if g and q and math.dist(q, g[:2]) > 120:
        dc_far.append((clean(m['sheM_MISGERET_IRGUNIT']), a, apx, round(math.dist(q, g[:2])), r['RAMAT_DIYUK_MIKUM']))
    if (not g or g[2]) and q:
        g = q; apx = 0 if HIGH(r) else 3
    if not g:
        print('NO POINT', clean(m['sheM_MISGERET_IRGUNIT']), a); continue
    p = {'c': 'daycare', 'n': DN.get(sem) or clean(m['sheM_MISGERET_IRGUNIT']), 'a': a, 'sem': sem, 'src': 'e', 'approx': apx or None, 't': 'מעון יום בפיקוח משרד החינוך',
         'st': clean(m['teuR_STATUS_RISHUY']), 'own': clean(m['sheM_BAALUT']),
         'ph': phone(str(m.get('kidomeT_TELEPHONE') or '') + str(m['telephonE_MAON'] or '')), 'rec': 1 if m.get('semeL_MAON_KLKALA_MEHASAVA') else None,
         'warn': 1 if 'צו הפסקה' in (m.get('teuR_SHLAV_TIPUL') or '') else None}
    if apx:
        dc_approx.append((p['n'], a, apx, g[:2], geocode(a), r and r['RAMAT_DIYUK_MIKUM']))
    p['x'], p['y'] = spread(round(g[0]), round(g[1]))
    add(p)
print('daycares approx', dc_approx, 'registry point far from the address', dc_far)
print('registry daycares not in the ministry list', [(s, clean(r['SHEM_MOSAD'])) for s, r in REGI.items() if r['TEUR_TAT_SUG_MISGERET'] != 'גן ילדים' and not any(p.get('sem') == s for p in pts)])

# tipat halav: Health Ministry
DAYS = 'אבגדהוש'
for t in json.load(open(os.path.join(RAW, 'tipot_all.json'), encoding='utf-8')):
    town = t['cityName'] == 'שדרות'
    ad = (clean(t['streetName']).strip(' ,') + ' ' + clean(str(t.get('buildingNum') or ''))).strip()
    if t.get('close') or not t.get('yCordinate'):
        continue
    x, y = P(t['yCordinate'], t['xCordinate'])
    if town:
        g = geocode(ad)
        print('station', ad, 'ministry point to address', g and (round(math.dist(g[:2], (x, y))), g[2:]))
        if g and not g[2]:
            x, y = g[:2]
        x, y = spread(x, y)
    elif dist_to_boundary(x, y) > 1200:
        continue
    hrs = []
    for o in t.get('openingTimes') or []:
        iv = ', '.join(w['intervalOfTime'] for w in o.get('workingHours') or [] if w.get('intervalOfTime'))
        if iv and 1 <= o['dayNumber'] <= 7:
            hrs.append(DAYS[o['dayNumber'] - 1] + ' ' + iv)
    p = {'c': 'tipa', 'x': round(x), 'y': round(y), 'n': clean(t['stationName']), 'a': ad, 'own': clean(t['ownerShip']), 'ph': {'3555': '*3555'}.get(clean(t.get('phone1')), clean(t.get('phone1'))), 'st': clean(t.get('status')), 'h': ' | '.join(hrs), 'src': 'm'}
    if not town:
        p['out'] = 1; p['oc'] = clean(t['cityName'])
    add(p)

# playgrounds and gardens: OpenStreetMap and GovMap, and then the municipality's table
play_pts, g_pts = [], []


def add_place(c, lst, x, y, n, t, src, gap):
    if any(math.dist((x, y), q) < gap for q in lst):
        return
    if add({'c': c, 'x': round(x), 'y': round(y), 'n': n, 't': t, 'src': src}):
        lst.append((x, y))


heb = lambda n: n if re.search('[א-ת]', n) else ''
G = [(t, clean(t.get('name:he') or t.get('name')), ctr(e)) for e in POI_EL for t in [e.get('tags') or {}] if ctr(e)]
G.sort(key=lambda q: not q[1])
for t, n, (x, y) in G:
    if t.get('leisure') == 'playground':
        add_place('play', play_pts, x, y, heb(n) or 'גן שעשועים', '', 'o', 12)
# a GovMap playground within 30 m of a kindergarten (its own yard) or 35 m of a sports pitch is left out
YARD = [(p['x'], p['y']) for p in pts if p['c'] in ('gan', 'daycare')] + [q for _, q in GG]
PITCH = [q for t, _, q in G if t.get('leisure') == 'pitch']
for v in GM:
    if v['k'] == 'poi' and v['n'] == 'מגרש משחקים':
        q = P(v['lat'], v['lon'])
        if min(math.dist(q, p) for p in YARD) < 30 or PITCH and min(math.dist(q, p) for p in PITCH) < 35:
            print('GovMap playground left out', q); continue
        add_place('play', play_pts, *q, 'גן שעשועים', '', 'v', 60)
for t, n, (x, y) in G:
    if t.get('leisure') in ('park', 'garden', 'dog_park') and (heb(n) or t['leisure'] != 'garden'):
        dog = t['leisure'] == 'dog_park'
        n = heb(n) if n != 'גן שעשועים' else ''
        add_place('garden', g_pts, x, y, n or ('גינת כלבים' if dog else 'גינה ציבורית'), 'גינת כלבים' if dog else 'פארק' if n.startswith('פארק') else 'גינה ציבורית', 'o', 40)
for v in GM:
    if v['k'] == 'poi' and re.match(r'גן ציבורי|פארק', v['n']):
        n = re.sub(r'^פארק - ', 'פארק ', v['n'])
        n = 'גינה ציבורית' if n in ('גן ציבורי', 'פארק ציבורי') else n
        q = P(v['lat'], v['lon'])
        twin = [p for p in pts if p['c'] == 'garden' and math.dist(q, (p['x'], p['y'])) < 90]
        if twin:
            t = min(twin, key=lambda p: math.dist(q, (p['x'], p['y'])))
            if t['n'] == 'גינה ציבורית' and n != t['n']:
                t['n'] = n; print('named by GovMap:', n)
            continue
        add_place('garden', g_pts, *q, n, 'פארק' if n.startswith('פארק') else 'גינה ציבורית', 'v', 40)

# community: the municipal site and the community centre's site, then GovMap
CITY_ = 'https://sderot.muni.gov.il/he/leisure-and-community/culture-and-leisure/'
MS = 'https://matnas-sderot.org.il/'
for n, a, ph, t, h, web, q in [
        ('הבית הפתוח לגיל הרך', 'אהבת ציון 16', '08-6899110', 'מרכז עירוני לגיל הרך: תוכניות להורים וילדים, משחקייה לגיל 2 עד 6, הדרכת הורים ויחידה להתפתחות הילד. לפי אתר העירייה, בלי תאריך עדכון', 'מזכירות: א׳-ה׳ 08:30-13:00', CITY_ + 'open-house-early-childhood', None),
        ('המשחקייה העירונית', 'פריז 12', '', 'משחקייה למשפחות. שעות הפעילות מתפרסמות בעמוד הפייסבוק שלה', '', CITY_ + 'playroom', None),
        ('המוזיאון הראשון שלי', 'שאר ישוב 14', '', 'מוזיאון פעיל לגיל 2 עד 6, בליווי מבוגר. כרטיס: תושבי העיר 30 ש״ח, תושבי העוטף 35 ש״ח, אחרים 40 ש״ח', '', MS, None),
        ('מתנ״ס שדרות', 'בר לב 4', '08-6611555', 'מתנ״ס: חוגים, תרבות ושלוחת ספרייה', 'שלוחת הספרייה: א׳, ד׳ 14:00-19:00', MS, P(31.52912, 34.58715)),
        ('מתנ״ס שדרות, שלוחת הכרמים', 'הרב עובדיה יוסף 56', '08-6611555', 'מתנ״ס: חוגים ופעילות', '', MS, None),
        ('הספרייה העירונית', 'מנחם בגין 1', '08-6897198', 'ספרייה, עם מדור "עולם הילד"', 'א׳, ג׳, ד׳ 09:00-17:00 | ב׳, ה׳ 10:30-19:00', CITY_ + 'municipal-library', P(31.527031, 34.601411)),
        ('מרכז חוסן שדרות', 'הרצל 68', '08-6611150', 'תמיכה וטיפול רגשי לילדים, להורים ולמשפחות', '', '', P(31.52176, 34.59231))]:
    g = q + (0,) if q else geocode(a)
    print('community', n, a, g)
    x, y = spread(round(g[0]), round(g[1]))
    add({'c': 'comm', 'x': x, 'y': y, 'n': n, 'a': a, 'ph': ph, 't': t, 'h': h, 'web': web, 'src': 'g', 'approx': g[2] or None})
GC = {'מרכז קהילתי פיס': 'מרכז קהילתי פיס', 'מתנ"ס - בן גוריון': 'מתנ״ס בן גוריון', 'שלוחת מתנ"ס': 'שלוחת מתנ״ס'}
for v in GM:
    if v['k'] == 'poi' and v['n'] in GC:
        q = P(v['lat'], v['lon'])
        add({'c': 'comm', 'x': round(q[0]), 'y': round(q[1]), 'n': GC[v['n']], 't': 'מרכז קהילתי', 'src': 'v'})

# shelters: GovMap's public shelters, then OpenStreetMap's, then the protective shelters ("מיגונית") on the city's own map
SH = []
for v in GM:
    m = re.match(r'^מקלט (?:ציבורי|מספר (\d+))$', v['n'])
    if m:
        add_place('shelter', SH, *P(v['lat'], v['lon']), 'מקלט ציבורי' + (' ' + m.group(1) if m.group(1) else ''), '', 'v', 12)
for e in ov('places.json'):
    if (e.get('tags') or {}).get('shelter_type') == 'bomb_shelter':
        add_place('shelter', SH, *P(e['center']['lat'], e['center']['lon']), 'מקלט ציבורי', '', 'o', 30)
HOUSE = [(x, y, st, h) for st, v in addr_out.items() for h, x, y in v]
MG, bad = [], []
for a, g in gis('miguniot_0525'):
    c = clean(a['comment'])
    x, y = P(g['y'], g['x'])
    if 'לא תקין' in c or 'לא נראית' in c:
        bad.append((x, y)); continue
    if any(math.dist((x, y), q) < 3 for q in MG):
        print('same protective shelter twice', x, y); continue
    hx, hy, st, h = min(HOUSE, key=lambda t: math.dist((x, y), t[:2]))
    near = f'ליד {st} {h}' if math.dist((x, y), (hx, hy)) <= 45 else ''
    ok_ = c.startswith('תקין')
    if add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מיגונית', 'a': near, 't': 'מיגונית. ' + ('סומנה תקינה במפת העירייה מיולי 2025' if ok_ else 'במפת העירייה מיולי 2025 אין סימון שהיא תקינה'), 'src': 'g'}):
        MG.append((x, y))
print('protective shelters', len(MG), 'marked as not in order and left out', len(bad))
gv = {P(v['lat'], v['lon']) for v in GM if v['n'] == 'מיגונית'}
print('GovMap protective shelters', len(gv), 'farther than 25 m from the city list', sum(1 for q in gv if min(math.dist(q, r) for r in MG + bad) > 25))

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets), list(streets))
zones = []

# ---------- walking network ----------
Q = 2.5
key2 = lambda p: (round(p[0] / Q), round(p[1] / Q))
cnt = collections.Counter()
ways = []
for w in walk_ways:
    if not any(inbb(x, y) for x, y in w):
        continue
    ks = [key2(p) for p in w]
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
print('roads', len(roads), 'green', len(green), 'labels', len(labels))
print('walk nodes', len(keep), 'of', len(JX), 'edges', len(e_out))
print('sizes', len(json.dumps(data, ensure_ascii=False, separators=(',', ':'))), len(json.dumps({'j': j, 'e': e_out}, separators=(',', ':'))))
