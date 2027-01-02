"""Build the Kiryat Tivon data and walk blocks from raw sources.
Usage: python3 tools/kiryattivon_build.py RAW_DIR OUT_DIR   (needs pyproj, numpy, scipy, shapely)
Sources, collected on 1.1.2027:
- ganim.tsv, zones.tsv and shelters.tsv (numbers and addresses): the council's site, www.ktv.org.il: kindergartens of 2026/27, the
  table of kindergartens by street, and the shelter list of 31.3.2026. The site is not open to the cloud server, read in a browser.
- gis_ganim.tsv, gis_play.tsv and the points in shelters.tsv: the council's map, v5.gis-net.co.il/v5/k_tivon (layers 41, 37, 44).
- registry.json: the Education Ministry registry (data.gov.il, mosdot_edu, code 2300), kindergartens and daycares.
- meonot.json (Education Ministry daycares, code 23002, staff names removed) and tipot_all.json (Health Ministry stations).
- govmap.json: GovMap address search. hw.json, gr.json, bnd.json: OpenStreetMap, bbox 32.67,35.08,32.755,35.17. Boundary: relation 1401800.
- the community network's site, www.matnastiv.co.il, and the library's, tivon-lib.co.il: addresses and hours are in this script.
Names of staff are not in the files and must not be added.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib
from pyproj import Transformer

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 32.7130, 35.1230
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


BR = [[Pf(*p) for p in r[:-1]] for r in rings(next(e for e in ov('bnd.json') if e['id'] == 1401800))]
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


# one name for each street: GovMap, OpenStreetMap and the ministries spell some of them in other ways
NAMES = {'הנרייטה סאלד': 'הנרייטה סולד', 'מרדכי (טננבוים)': 'מרדכי טננבוים', 'מרדכי': 'מרדכי טננבוים', 'אלה': 'שיכון אלה', 'שכון אלה': 'שיכון אלה',
         'האחים פיש': 'סמטת האחים פיש', 'מוטה גור': 'מרדכי גור', 'גור מרדכי': 'מרדכי גור', 'קרן קימת לישראל': 'קרן קיימת', 'קרן קיימת לישראל': 'קרן קיימת',
         'יוסף שפרינצק': 'שפרינצק', 'שרת': 'משה שרת', 'בר לב': 'חיים בר לב', 'סיתונית': 'סתוונית', 'סימטת הליבנה': 'סמטת הליבנה', 'סימטת החרוב': 'סמטת החרוב',
         'החרוב': 'סמטת החרוב', 'הלבנה': 'סמטת הליבנה', 'ויצמן (חיים)': 'חיים ויצמן', 'סנש חנה': 'חנה סנש', 'קק"ל': 'קרן קיימת', 'קרית עמל': 'קריית עמל', 'דרך קרית עמל': 'קריית עמל'}
# ---------- sources ----------
REGI = {str(r['SEMEL_MOSAD']): r for r in json.load(open(os.path.join(RAW, 'registry.json'), encoding='utf-8'))}
GM = list(json.load(open(os.path.join(RAW, 'govmap.json'), encoding='utf-8')).values())
for v in GM:
    v['n'] = re.sub(r'\s*קריית טבעון\s*$', '', clean(v['t'])).strip("' " if v['k'] == 'neighborhood' else ' ')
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


# neighbourhood names on the map: GovMap gives one point for each, not an area, so places do not get a neighbourhood
hoods, hseen = [], set()
for v in GM:
    if v['k'] == 'neighborhood' and v['n'] not in hseen and 'תעשייה' not in v['n'] and 'עסקים' not in v['n']:
        x, y = P(v['lat'], v['lon'])
        if inside(x, y):
            hseen.add(v['n']); hoods.append([v['n'], round(x), round(y)])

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
            BY[NAMES.get(m.group(1), m.group(1))].setdefault(m.group(2) + m.group(3), (x, y))
def wnorm(w):
    w = w.replace('"', '').replace("'", '')
    return w[1:] if len(w) > 3 and w[0] == 'ה' else w


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'הרב', 'דרך', 'משעול', 'כיכר', 'נתיב'}


def key(s):
    ws = [w for w in re.split(r'[\s\-]+', clean(s).replace('״', '"').replace('׳', "'")) if w]
    return ' '.join(sorted(wnorm(w) for w in ws if w.replace("'", '') not in STOP)) or s


OSMN = {NAMES.get(clean(e['tg'].get('name:he') or e['tg'].get('name')), clean(e['tg'].get('name:he') or e['tg'].get('name'))) for e in O['hw']}
# numbers that are two houses typed as one (6817, 472)
for a in BY:
    BY[a] = {h: q for h, q in BY[a].items() if int(re.match(r'\d+', h).group()) <= 130}
BY = {a: v for a, v in BY.items() if v}
par = {a: a for a in BY}


def root(a):
    while par[a] != a:
        a = par[a]
    return a


def spelling(a, c):
    """The same name written in two ways. A street that was renamed stays in the index under both names."""
    x, y = key(a.replace("חט'", '')), key(c.replace('חטיבת ', ''))
    if 'גולני' in a and 'גולני' in c:
        return True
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
PREF = {'הנרייטה סולד', 'מרדכי טננבוים'}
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
    nm = NAMES.get(nm, nm); nm = FIX.get(nm, nm)
    if not nm or not re.search('[א-ת]', nm) or re.search('^(קישור|עוקף|דרך העמקים|כביש|כיכר|שביל|טיילת|ואדי|דרך גבעת|דרך חיץ|מערת|ירידה)', nm) or nm in addr or nm in streets or len(e['g']) < 2 or key(nm) in {key(k) for k in addr}:
        continue
    q = [Pf(a, b) for a, b in e['g']]
    x, y = q[len(q) // 2]
    if inside(x, y):
        streets[nm] = [round(x), round(y)]
for v in GM:   # streets that GovMap has as one point, with no house numbers
    nm = NAMES.get(v['n'], v['n'])
    if v['k'] == 'street' and nm not in addr and nm not in streets and key(nm) not in {key(k) for k in list(addr) + list(streets)} and nm not in ('מרכז גורדון', 'רכבת העמק'):
        x, y = P(v['lat'], v['lon'])
        if inside(x, y):
            streets[nm] = [x, y]; print('street point from GovMap:', nm)
AK = [key(k) for k in addr]
drop = [k for k in streets if difflib.get_close_matches(key(k), AK, n=1, cutoff=0.86)]
print('street spellings dropped:', drop, 'kept:', [k for k in streets if k not in drop])
streets = {k: v for k, v in streets.items() if k not in drop}
addr_out = {st: [[h, x, y] for h, (x, y) in sorted(v.items(), key=lambda kv: numkey(kv[0]))] for st, v in addr.items()}
SK = {key(n): n for n in list(streets) + list(addr_out)}


def split_addr(a):
    a = clean(a).replace('״', '"').replace('׳', "'")
    m = re.match(r'^(.*?)\s*(\d+)\s*([א-ת](?=\s|$|/))?', a)
    if not m or not m.group(1):
        return a, ''
    return m.group(1).strip(' ,'), m.group(2) + (m.group(3) or '')


def geocode(a):
    """(x, y, approx, street) or None. approx 2 = nearby house number, 3 = street midpoint."""
    st, hn = split_addr(a)
    st = NAMES.get(st, st); st = FIX.get(st, st)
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

# ---------- registration streets: every street is in one row of the council's table ----------
ESTATE = ['מנחם בגין', 'אלכסנדר פן', 'אריק שרון', 'קרת', 'ש"ב אורבך', 'יצחק שמיר', 'יוסף בורג', 'יצחק נבון', 'שולמית אלוני', 'עמוס עוז', 'מרים רות', "ש' שלום"]   # the streets of Tzel Oranim
ZST = {'סנש חנה': 'חנה סנש', 'זייד אלכסנדר': 'אלכסנדר זייד', 'אלעזר דוד': 'דוד אלעזר', 'ברלב חיים': 'חיים בר לב', 
       'סולד הנריאטה': 'הנרייטה סולד', 'אבשלום': 'סמטת אבשלום', 'הורדים': 'הוורדים', 'מרוה': 'מרווה', 'הלוטם': 'משעול הלוטם',
       'הלבנה': 'סמטת הליבנה', 'הפרגים': 'סמטת הפרגים', 'בן גוריון': 'כיכר בן גוריון'}
RULES, zmiss = [], []
for sts, yg, old in rows('zones.tsv'):
    for st in [w for t in sts.split(',') for w in (ESTATE if t == '@צל אורנים' else [t])]:
        m = re.match(r'(.*) (\d+)-(\d+)$', st)
        st, lo, hi = (m.group(1), int(m.group(2)), int(m.group(3))) if m else (st, 0, 10 ** 6)
        st = ZST.get(st, st); st = NAMES.get(st, st); st = FIX.get(st, st)
        st = st if st in addr_out or st in streets else SK.get(key(st), st)
        if st not in addr_out and st not in streets:
            zmiss.append(st)
        RULES.append((st, lo, hi, {'t': tuple(yg.split(',')), 'h': tuple(old.replace("'", '׳').split(','))}))
print('zone streets with no location', zmiss)
rule = lambda st, n: next((r[3] for r in RULES if r[0] == st and r[1] <= n <= r[2]), None)
print('streets in the index that the table does not have', [st for st in list(addr_out) + list(streets) if not any(r[0] == st for r in RULES)])

# kindergartens: the council's list (address, phone, ages), at the point on the council's map. Stream and code: the registry.
# The recognised kindergartens are not on that list: the registry, and the council's map when it has them
GP = {n: P(*map(float, q.split(','))) for q, n in rows('gis_ganim.tsv')}
HIGH = lambda r: r['RAMAT_DIYUK_MIKUM'] == 'גבוהה מאוד'
CITYW = 'מכל היישוב, בלי חלוקה לפי רחוב'
AFT = 'צהרון בגני המועצה, 14:00 עד 17:00, לפי אתר המועצה. ההרשמה נפרדת'
hv = lambda L: L[0] if len(L) == 1 else ', '.join(L[:-1]) + ' ו' + L[-1]
seen = set()
for n, sem, a, tel, age, note in rows('ganim.tsv'):
    r = REGI[sem]; seen.add(sem)
    sp = r['TEUR_SUG_CHINUCH'] == 'מיוחד'
    rel = 'דתי' in r['TEUR_PIKOH1']
    q = GP[n]; g = geocode(a)
    print('gan', n, a, 'map to address', g and (round(math.dist(q, g[:2])), g[2]), 'to registry', round(math.dist(q, ITM(r['X'], r['Y']))))
    n = n.replace("'", '׳')
    kd = 't' if age == '3,4' else 'h'
    if sp:
        zn = 'לא לפי אזור. השיבוץ דרך ועדת זכאות ואפיון'
    elif rel:
        zn = CITYW
    else:
        L = [st + (f' {lo} עד {hi}' if hi < 900 else f' מ־{lo}' if lo else '') for st, lo, hi, z in RULES if n in z[kd]]
        zn = ', '.join(L) if len(L) <= 12 else f'{len(L)} רחובות, לפי טבלת המועצה. הזינו כתובת כדי לראות אילו גנים משויכים אליה'
    x, y = spread(*q)
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + n.replace('"', '״').replace("'", '׳'), 'a': a, 'ph': phone(tel), 'num': sem, 'src': 'g', 'sp': 1 if sp else None, 'age': age,
         'meg': ', '.join(w for w in ['חינוך מיוחד' if sp else '', STREAM(r), note] if w), 'zn': zn, 'aft': None if sp else AFT})
for sem, r in sorted(REGI.items()):
    if r['TEUR_TAT_SUG_MISGERET'] != 'גן ילדים' or sem in seen:
        continue
    n = re.sub('^גן ', '', clean(r['SHEM_MOSAD'])); m = ITM(r['X'], r['Y'])
    assert 'מוכר' in r['TEUR_MAMAD'], n
    q = GP.get(n) or m
    print('recognised', n, 'map to registry', round(math.dist(q, m)))
    x, y = spread(*q)
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + n, 'num': sem, 'src': 'ge' if n in GP else 'e2', 'meg': STREAM(r), 'zn': 'לא לפי אזור. גן מוכר שאינו רשמי. לבירור: אגף החינוך במועצה', 'approx': None if n in GP or HIGH(r) else 3})

# daycares: Education Ministry (code 23002)
dc_approx, dc_far = [], []
DN = {'11795': 'מעון בעדי', '50617': 'מעון עילאי', '10752': 'פעוטון לי-רון', '75275': 'פעוטון מעיין', '98186': 'פעוטון נמשים'}
DA = {}
for m in sorted(json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8')), key=lambda m: str(m['semeL_MISGERET_IRGUNIT'])):
    if m['codE_YISHUV_MISGERET'] != 23002:
        continue
    sem = str(m['semeL_MISGERET_IRGUNIT'])
    st = re.sub(r'^(רח|רחוב|שכ)\s+', '', clean(m['rechoV_MISGERET'])).strip()
    st = NAMES.get(st, st)
    a = DA.get(sem) or (FIX.get(st, st) + ' ' + str(m['mispaR_BAIT'] or '')).strip()
    g = geocode(a)
    r = REGI.get(sem)
    q = ITM(r['X'], r['Y']) if r else None
    apx = g[2] if g else 3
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
        dc_approx.append((p['n'], a, apx))
    p['x'], p['y'] = spread(round(g[0]), round(g[1]))
    add(p)
print('daycares approx', dc_approx, 'registry point far from the address', dc_far)
print('registry daycares not in the ministry list', [(s, clean(r['SHEM_MOSAD'])) for s, r in REGI.items() if r['TEUR_TAT_SUG_MISGERET'] != 'גן ילדים' and not any(p.get('sem') == s for p in pts)])

# tipat halav: Health Ministry. The town's station has no coordinates there, so it stands at its address
DAYS = 'אבגדהוש'
for t in json.load(open(os.path.join(RAW, 'tipot_all.json'), encoding='utf-8')):
    town = 'קרית טבעון' in clean(t['cityName']).replace('קריית', 'קרית')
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
        iv = ', '.join(w['intervalOfTime'].replace(':0-', ':00-') for w in o.get('workingHours') or [] if w.get('intervalOfTime'))
        if iv and 1 <= o['dayNumber'] <= 7:
            hrs.append(DAYS[o['dayNumber'] - 1] + ' ' + iv)
    p = {'c': 'tipa', 'x': round(x), 'y': round(y), 'n': clean(t['stationName']), 'a': ad, 'own': clean(t['ownerShip']), 'ph': {'3555': '*3555', '5400': '*5400'}.get(clean(t.get('phone1')), clean(t.get('phone1'))), 'st': clean(t.get('status')), 'h': ' | '.join(hrs), 'src': 'm'}
    if not town:
        p['out'] = 1; p['oc'] = clean(t['cityName'])
    add(p)

# playgrounds: the council's map first, then OpenStreetMap and GovMap. Courts in school yards are left out
SCHOOLS = [P(float(q[0]), float(q[1])) for q in [(32.72427, 35.13874), (32.71751, 35.12727), (32.71034, 35.1212)]]
play_pts, g_pts = [], []


def add_place(c, lst, x, y, n, t, src, gap):
    if any(math.dist((x, y), q) < gap for q in lst):
        return
    if add({'c': c, 'x': round(x), 'y': round(y), 'n': n, 't': t, 'src': src}):
        lst.append((x, y))


for (q,) in rows('gis_play.tsv'):
    add_place('play', play_pts, *P(*map(float, q.split(','))), 'גן שעשועים', '', 'g', 25)
heb = lambda n: n if re.search('[א-ת]', n) else ''
G = [(t, clean(t.get('name:he') or t.get('name')), ctr(e)) for e in POI_EL for t in [e.get('tags') or {}] if ctr(e)]
G.sort(key=lambda q: not q[1])
for t, n, (x, y) in G:
    if t.get('leisure') == 'playground':
        add_place('play', play_pts, x, y, heb(n) or 'גן שעשועים', '', 'o', 45)
for v in GM:
    if v['k'] == 'poi' and v['n'] == 'מגרש משחקים' and min(math.dist(P(v['lat'], v['lon']), q) for q in SCHOOLS) > 90:
        add_place('play', play_pts, *P(v['lat'], v['lon']), 'גן שעשועים', '', 'v', 60)
for t, n, (x, y) in G:
    if t.get('leisure') in ('park', 'garden', 'dog_park') and (heb(n) or t['leisure'] != 'garden'):
        dog = t['leisure'] == 'dog_park'
        n = heb(n) if n != 'גן שעשועים' else ''
        add_place('garden', g_pts, x, y, n or ('גינת כלבים' if dog else 'גינה ציבורית'), 'גינת כלבים' if dog else 'פארק' if n.startswith('פארק') else 'גינה ציבורית', 'o', 40)
for v in GM:
    if v['k'] == 'poi' and re.match(r'(גן|פארק) (?!ילדים|אירועים|חובה)', v['n']):
        n = re.sub(r'^פארק ציבורי (עירוני )?(?=גן )', '', v['n'])
        n = re.sub(r'^פארק ציבורי (עירוני )?', 'פארק ', n)
        n = 'גינה ציבורית' if n.startswith(('גן ציבורי', 'פארק ציבורי')) else n
        q = P(v['lat'], v['lon'])
        w = key(n.split(' ', 1)[1])
        twin = [p for p in pts if p['c'] == 'garden' and (math.dist(q, (p['x'], p['y'])) < 90 or w.split()[-1] in key(p['n']).split() and math.dist(q, (p['x'], p['y'])) < 350)]
        if twin:
            t = min(twin, key=lambda p: math.dist(q, (p['x'], p['y'])))
            if t['n'] == 'גינה ציבורית' and n != t['n']:
                t['n'] = n; print('named by GovMap:', n)
            continue
        add_place('garden', g_pts, *q, n, 'פארק' if n.startswith('פארק') else 'גינה ציבורית', 'v', 40)

# community: the community network's and the library's sites, and the council's list of community centres
MS = 'https://www.matnastiv.co.il/'
for n, a, ph, t, h, web, ll in [
        ('מתנ״ס קריית טבעון, הרשת הקהילתית', 'דגניות 12', '04-9038100', 'מתנ״ס: חוגים ופעילות לילדים ולמשפחות', 'א׳-ד׳ 08:00-13:00, 16:00-18:00 | ה׳ 08:00-14:00', MS, (32.72083, 35.12762)),
        ('ענפים, מרכז לגיל הרך ומשחקייה', 'אלונים 44', '04-9038100', 'משחקייה לגילי 4 חודשים עד 6 שנים, בליווי מבוגר. 25 ש״ח לילד, או 100 ש״ח לחודש. הטלפון הוא של המתנ״ס', 'א׳, ג׳, ד׳ 09:00-12:00 | א׳, ג׳, ד׳, ה׳ 16:00-19:00', MS + '298/', (32.716398, 35.129543)),
        ('מרכז קהילתי רמת טבעון', 'מורן 18', '', 'מרכז קהילתי של הרשת הקהילתית', '', MS, (32.73435, 35.14472)),
        ('מרכז קהילתי נרקיס', 'המרגניות 3', '', 'מרכז קהילתי של הרשת הקהילתית', '', MS, (32.72660, 35.14087)),
        ('מרכז קהילתי קריית חרושת', 'הנרייטה סולד 10', '', 'מרכז קהילתי של הרשת הקהילתית', '', MS, (32.690653, 35.109218)),
        ('מרכז קהילתי צל אורנים', 'מנחם בגין 1', '', 'מרכז קהילתי של הרשת הקהילתית', '', MS, (32.715150, 35.104560)),
        ('מרכז ההנצחה והספרייה הציבורית', 'המגדל 2', '04-9835506', 'ספרייה ומרכז תרבות, עם שעות סיפור', '', 'https://tivon-lib.co.il/', (32.71229, 35.12664)),
        ('הקונסרבטוריון', 'כצנלסון 35', '04-9831142', 'בית ספר למוזיקה', '', '', (32.706806, 35.125245))]:
    g = geocode(a)
    q = P(*ll) if ll else g[:2]
    print('community', n, a, g and (round(math.dist(q, g[:2])), g[2]))
    x, y = spread(round(q[0]), round(q[1]))
    add({'c': 'comm', 'x': x, 'y': y, 'n': n, 'a': a, 'ph': ph, 't': t, 'h': h, 'web': web, 'src': 'g', 'approx': None if ll else g[2] or None})

# shelters and protected bins: the council's list and map
for no, a, q in rows('shelters.tsv'):
    x, y = P(*map(float, q.split(',')))
    g = geocode(a.split(',')[0])
    if no.isdigit() and g and not g[2] and math.dist((x, y), g[:2]) > 90:
        print('shelter point far from its address', no, a, round(math.dist((x, y), g[:2])))
    nm, t = ('מיגונית', 'מיגונית, לפי המפה של המועצה') if no == 'm' else ('מקלט', 'מקלט ציבורי. מופיע במפה של המועצה ולא ברשימת המקלטים שלה ממרץ 2026') if no == '-' else ('מקלט ' + no, 'מקלט ציבורי')
    add({'c': 'shelter', 'x': x, 'y': y, 'n': nm, 'a': a, 't': t, 'src': 'g'})

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets), list(streets))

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

# ---------- registration zones ----------
# Every house gets the kindergartens of its street in the council's table, once for the young ones (t) and once for the older ones (h).
# A zone is one such set: the union of the Voronoi cells of its houses, cut 90 m from them, so open land gets no zone.
import numpy as np
from scipy.spatial import Voronoi
from shapely.geometry import Polygon, Point
from shapely.ops import unary_union


def gset(st, n, kd):
    r = rule(st, n)
    return r[kd] if r else ()


HA = [(x, y, st, numkey(h)[0]) for st, v in addr_out.items() for h, x, y in v] + [(x, y, st, 0) for st, (x, y) in streets.items()]
uniq = {(x, y): (st, n) for x, y, st, n in reversed(HA)}
S = list(uniq)
town = unary_union([Polygon(q).buffer(0) for q in BR])
vor = Voronoi(np.array(S + [(sx * 20000, sy * 20000) for sx in (-1, 1) for sy in (-1, 1)], dtype=float))
zones = []
for kd in 'th':
    cells, none = collections.defaultdict(list), collections.Counter()
    for i, xy in enumerate(S):
        z = gset(*uniq[xy], kd)
        reg = vor.regions[vor.point_region[i]]
        if not z:
            none[uniq[xy][0]] += 1
        elif reg and -1 not in reg:
            cells[z].append(Polygon([vor.vertices[k] for k in reg]).intersection(Point(xy).buffer(90)))
    print('kind', kd, 'sets', len(cells), 'houses with no kindergarten', dict(none))
    for z, cl in sorted(cells.items()):
        g = unary_union(cl).buffer(1).buffer(-1).intersection(town).simplify(1)
        polys = [q for q in getattr(g, 'geoms', [g]) if q.area > 20]
        zones.append({'n': 'אזור רישום ' + hv(z), 'city': 'r', 'k': kd, 'r': [enc(list(q.coords)[:-1]) for p in polys for q in [p.exterior] + list(p.interiors)]})
        print(' ', kd, hv(z), len(cl), 'houses', len(polys), 'parts')


def zat(x, y, kd):
    for z in zones:
        if z['k'] == kd and sum(pip(x, y, dec(q)) for q in z['r']) % 2:
            return z['n']


def dec(a):
    o = [(a[0], a[1])]
    for i in range(2, len(a), 2):
        o.append((o[-1][0] + a[i], o[-1][1] + a[i + 1]))
    return o


bad = [(kd, st, n, zat(x, y, kd)) for (x, y), (st, n) in uniq.items() for kd in 'th' if zat(x, y, kd) != (('אזור רישום ' + hv(gset(st, n, kd))) if gset(st, n, kd) else None)]
print('houses whose zone on the map differs from the table', len(bad), 'of', len(uniq) * 2, bad[:20])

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
