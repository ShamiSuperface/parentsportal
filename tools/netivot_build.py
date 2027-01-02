"""Build the Netivot data and walk blocks from raw sources.
Usage: python3 tools/netivot_build.py RAW_DIR OUT_DIR   (needs pyproj)
Sources, collected on 2.1.2027:
- registry.json: the Education Ministry registry (data.gov.il, mosdot_edu, code 246), kindergartens and daycares.
- ganim.tsv: the municipal kindergarten list, www.netivot.muni.il (not open to the cloud server, read in a browser).
- gis_*.json: the municipality's public maps, ArcGIS Online, services7.arcgis.com/thA42rK5GLTTowD8: houses, kindergarten and daycare buildings,
  public buildings, public shelters, street shelters, playgrounds, public open areas, boundary and neighbourhoods.
- meonot.json (Education Ministry daycares, code 2469, staff names removed) and tipot_all.json (Health Ministry stations).
- govmap.json: GovMap address search. hw.json: OpenStreetMap roads, bbox 31.375,34.545,31.465,34.64. osm_poi.tsv: parks and playgrounds (OSM API).
Names of staff are not in the files and must not be added.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib
from pyproj import Transformer

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 31.4215, 34.5830
CO = math.cos(math.radians(LAT0)) * 111320
P = lambda lat, lon: (round((lon - LON0) * CO), round((lat - LAT0) * 110540))
Pf = lambda lat, lon: ((lon - LON0) * CO, (lat - LAT0) * 110540)


def load(name):
    return json.load(open(os.path.join(RAW, name), encoding='utf-8'))


def gis(name):
    return [(q['a'], q['g']) for q in load('gis_' + name + '.json')]


O = {'hw': [{'tg': e.get('tags') or {}, 'g': [[p['lat'], p['lon']] for p in e.get('geometry') or []]} for e in load('hw.json')['elements'] if e['type'] == 'way']}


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


# ---------- boundary: the municipality's map, the city and Noam industrial park ----------
ring = lambda r: [Pf(q[1], q[0]) for q in r[:-1]]
BR = [ring(r) for _, g in gis('bound') for r in g['rings']]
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
REGI = {str(r['SEMEL_MOSAD']): r for r in load('registry.json')}
GM = list(load('govmap.json').values())
for v in GM:
    v['n'] = re.sub(r'\s*נתיבות\s*$', '', clean(v['t']))


def centroid(r):
    a = cx = cy = 0
    for (x1, y1), (x2, y2) in zip(r, r[1:] + r[:1]):
        w = x1 * y2 - x2 * y1
        a += w; cx += (x1 + x2) * w; cy += (y1 + y2) * w
    return (cx / (3 * a), cy / (3 * a)) if abs(a) > 1e-6 else r[0]


HN = {'נווה נוי', 'נטעים', 'קריית מנחם', 'משה"ב', 'הורד', 'הרב צבאן', 'נתיבות הוותיקה', 'פארק נעם', 'החורש', 'רמות מאיר', 'מעלות הנחל', 'נווה שרון', 'רמות יורם', 'נתיבות מערב'}
HR = [(clean(a['F02']), ring(r)) for a, g in gis('hoods') for r in g['rings'] if clean(a['F02']) in HN]
hoods, done = [], set()
for n, r in sorted(HR, key=lambda t: -len(t[1])):
    if n not in done:
        done.add(n)
        x, y = centroid(r)
        hoods.append([n, round(x), round(y)])
print('neighbourhoods', len(hoods), HN - done)
hood_of = lambda x, y: next((n for n, r in HR if pip(x, y, r)), None)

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

# ---------- green: the municipality's public open areas ----------
SHATZ = [ring(r) for _, g in gis('shatzap') for r in g['rings'][:1]]
green = []
for r in SHATZ:
    q = dp(r, 1.5)
    if len(q) >= 3:
        green.append([0] + enc(q))


# ---------- address index: the municipality's house points, and GovMap ----------
def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


def wnorm(w):
    w = w.replace('"', '').replace("'", '')
    return w[1:] if len(w) > 3 and w[0] == 'ה' else w


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'הרב', 'דרך', 'משעול', 'כיכר', 'נתיב'}


def key(s):
    ws = [w for w in re.split(r'[\s\-]+', clean(s).replace('״', '"').replace('׳', "'")) if w]
    return ' '.join(sorted(wnorm(w) for w in ws if w.replace("'", '') not in STOP)) or s


OSMN = {clean(e['tg'].get('name:he') or e['tg'].get('name')) for e in O['hw']}
# the municipality's points come first, and GovMap adds the streets and numbers that are not there. SAME: one street under two spellings
SAME = {'אחד עשרה הנקדות': 'אחת עשרה הנקודות', 'אצל': 'אצ"ל', 'בילו': 'ביל"ו', 'גו עמר': "ג'ו עמר", 'יובל': 'היובל', "הרב יורם אברג'ל": "הרב יורם אברג'ל", 'הרב יורם אברגל': "הרב יורם אברג'ל",
        'חי הכהן': 'הרב חי הכהן', 'החזון איש': 'חזון איש', 'חיל אויר': 'חיל האוויר', 'חיל אוויר': 'חיל האוויר', 'ירושלים': 'שדרות ירושלים', 'לחי': 'לח"י', 'מפעיל': 'מעפיל', 'נחל בוהו': 'נחל בוהן',
        'רימון': 'הרימון', 'סשא ארגוב': 'סשה ארגוב', 'צהל': 'צה"ל', 'פלמח': 'פלמ"ח', 'קהילת יעקב': 'קהילות יעקב', 'כיסוסית': 'קיסוסית', 'שדות ויצמן': 'שדרות ויצמן', 'ויצמן': 'שדרות ויצמן',
        'אריק איינשטין': 'אריק איינשטיין', 'נחל המעינות': 'נחל המעיינות', 'נחל זויתן': 'נחל זוויתן', 'יצחק ורדימון': 'ורדימון', 'רב יוסף הכהן': 'הרב יוסף הכהן', 'בעלי מלאכה': 'בעלי המלאכה',
        'ד"ר יוסף סמלו': 'ד"ר יוסף סמילו', 'הרב מזוז': 'הרב מזוז', 'שדי חמד': 'שדי חמד'}
addr = collections.defaultdict(dict)
for a, g in gis('houses'):
    st, h = clean(a['str_name']), clean(a['House']).replace(' ', '')
    if st and re.fullmatch(r'\d+[א-ת]?', h) and g:
        addr[SAME.get(st, st)].setdefault(h, P(g['y'], g['x']))
muni = {st: len(v) for st, v in addr.items()}
far = []
for v in GM:
    m = re.match(r'^(.*?)\s+(\d+)\s*([א-ת]?)$', v['n']) if v['k'] == 'address' else None
    if not m or not re.search('[א-ת]{2}', m.group(1)) or int(m.group(2)) > 1500:   # higher numbers are plots, in two streets that have houses up to 170
        continue
    st = SAME.get(m.group(1), m.group(1))
    q = P(v['lat'], v['lon'])
    if not inside(*q):
        continue
    if st in muni and m.group(2) + m.group(3) in addr[st]:
        d = math.dist(q, addr[st][m.group(2) + m.group(3)])
        if d > 60:
            far.append((st, m.group(2), round(d)))
        continue
    addr[st].setdefault(m.group(2) + m.group(3), q)
print('streets', len(addr), 'only GovMap', sorted(set(addr) - set(muni)))
print('house number far between the two sources', len(far), far[:12])
K_ = collections.defaultdict(list)
for st in addr:
    K_[key(st)].append(st)
print('same key', [v for v in K_.values() if len(v) > 1], 'near', [(a, difflib.get_close_matches(a, [b for b in addr if b != a], n=1, cutoff=.85)) for a in addr if difflib.get_close_matches(a, [b for b in addr if b != a], n=1, cutoff=.85)])
FIX = dict(SAME)
streets = {}
OSM_SKIP = '^(כביש|כיכר|שביל|טיילת|ואדי|נחל|מחלף|צומת|מסלול)'
for e in O['hw']:
    nm = clean(e['tg'].get('name:he') or e['tg'].get('name'))
    nm = FIX.get(nm, nm)
    if not nm or not re.search('[א-ת]', nm) or re.search(OSM_SKIP, nm) or nm in addr or nm in streets or len(e['g']) < 2 or key(nm) in {key(k) for k in addr}:
        continue
    q = [Pf(a, b) for a, b in e['g']]
    x, y = q[len(q) // 2]
    if inside(x, y):
        streets[nm] = [round(x), round(y)]
AK = [key(k) for k in addr]
drop = [k for k in streets if k != 'הקידמה' and difflib.get_close_matches(key(k), AK, n=1, cutoff=0.86)]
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
    if not p.get('noLoc') and not p.get('out'):
        p['hood'] = hood_of(x, y)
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

NUMS = [(q, st, h) for st, v in addr.items() for h, q in v.items()]


def near_house(x, y, lim):
    d, st, h = min((math.dist((x, y), q), st, h) for q, st, h in NUMS)
    return st + ' ' + h if d <= lim else ''


# kindergartens, 1: the municipality's list for 2026-27 (name, address, ages), at the building on its map
HIGH = lambda r: r['RAMAT_DIYUK_MIKUM'] == 'גבוהה מאוד'
GB = {str(a['מספר']): P(g['y'], g['x']) for a, g in gis('ganim')}
RK = {clean(r['SHEM_MOSAD']): s for s, r in REGI.items() if r['TEUR_TAT_SUG_MISGERET'] == 'גן ילדים' and not r['TEUR_PIKOH1'].startswith('חרדי') and r['TEUR_SUG_CHINUCH'] != 'מיוחד'}
RK.update({clean(r['SHEM_MOSAD']): s for s, r in REGI.items() if r['SHEM_MOSAD'].startswith('ממח')})
ALIAS = {'אברהם': "אברהם ב'", 'רמב"ם': 'רמבם', 'שקמה': 'שיקמה', 'פשוש': "פשוש - ג'ו ג'וזף", 'ענבל': 'ענבל - אן ואדם', 'חירות': 'חרות', 'חב"ד מעורב': 'חבד מעורב',
         'ממלכתי חרדי בנות, חובה': 'ממח בנות חובה', 'ממלכתי חרדי בנים, חובה': 'ממח בנים חובה'}
SW = {'': 'ממלכתי דתי', 't': 'ממלכתי דתי, תורני', 'm': 'ממלכתי', 'h': 'ממלכתי חרדי'}
seen = set()
for n, k, a, age, b in rows('ganim.tsv'):
    sem = RK.get(ALIAS.get(n, n))
    g = geocode(a) if re.search(r'\d', a) else None
    if b:
        q, apx = GB[b], None
        if g and not g[2] and math.dist(g[:2], q) > 90:
            print('building far from the address', n, a, round(math.dist(g[:2], q)))
    else:
        q, apx = g[:2], g[2] or None
        print('kindergarten by address', n, a, g[2:], [(x, round(math.dist(p, q))) for x, p in GB.items() if math.dist(p, q) < 90])
    if sem:
        seen.add(sem)
        r = REGI[sem]
        if (r['TEUR_PIKOH1'] == 'ממלכתי') != (k == 'm') or r['TEUR_SUG_CHINUCH'] == 'מיוחד':
            print('stream differs', n, r['TEUR_PIKOH1'], k)
    else:
        print('not in the registry', n, a)
    x, y = spread(round(q[0]), round(q[1]))
    add({'c': 'gan', 'n': 'גן ' + n, 'num': sem, 'src': 'mu', 'meg': SW[k], 'a': a if a != 'יוסף אבו' else 'יוסף אבו, מתחם מגדלי מנהטן', 'age': age, 'x': x, 'y': y, 'approx': apx})

# kindergartens, 2: the rest of the registry, special education and the recognised haredi ones. The registry gives a point and no address
CUT = {'בית המדרש הספרדי בנו': 'בית המדרש הספרדי, בנות', 'בית המדרש הספרדי בני': 'בית המדרש הספרדי, בנים', 'ייטב לב-מפי עולל': 'ייטב לב, מפי עוללים', 'מעיין החינוך התו': 'מעיין החינוך התורני',
       'אוהלי יעקב-אהבת': 'אוהלי יעקב, אהבת מרים', 'אוהלי יעקב-אהבת מרים': 'אוהלי יעקב, אהבת מרים', 'אוהלי יעקב אהבת מרים': 'אוהלי יעקב, אהבת מרים', 'מוסדי עולם - בניין א': 'מוסדי עולם, בניין אב',
       'מוסדי עולם בניין אב': 'מוסדי עולם, בניין אב', 'בנין אב-נחל המעינות': 'בניין אב, נחל המעיינות', 'משך חכמה בנין אב': 'משך חכמה, בניין אב', 'משך חכמה מלכי ישראל': 'משך חכמה, מלכי ישראל',
       'נווה_רוז 1': 'נווה רוז 1', "באר מרים ב'' 3": 'באר מרים ב׳ 3', 'גן חבד': 'חב"ד', 'תפארת ישראל': 'תפארת ישראל'}
SKIP = {s for s, r in REGI.items() if r['SHEM_MOSAD'].startswith('ממח חבד')}   # no usable location, and probably the two state-haredi ones on the municipal list
CENTRE = ITM(161465, 592465)   # the middle of the town: no location at all
near_n, apx_n = 0, 0
for sem, r in sorted(REGI.items()):
    if r['TEUR_TAT_SUG_MISGERET'] != 'גן ילדים' or sem in seen:
        continue
    if sem in SKIP:
        print('not shown', sem, r['SHEM_MOSAD']); continue
    n = clean(r['SHEM_MOSAD'])
    m = re.match(r'^(\d\d) -(.*)$', n)
    if m:
        n = m.group(2)
    n = CUT.get(n, n)
    n = re.sub(r'\s*-\s*', ', ', re.sub(r'(\d)?\s?-? נתיבות$', r'\1', n)).strip(' ,') + (' ' + str(int(m.group(1))) if m else '')
    n = re.sub(r" ([א-ו])'(?=\s|$)", r' \1׳', n)
    sp = r['TEUR_SUG_CHINUCH'] == 'מיוחד'
    x, y = ITM(r['X'], r['Y'])
    exact = 'מספר בית' in r['TEUR_STATUS_GEOCODE']
    assert math.dist((x, y), CENTRE) > 5, n
    a = near_house(x, y, 25) if exact else ''
    near_n += bool(a); apx_n += not exact
    x, y = spread(round(x), round(y))
    add({'c': 'gan', 'n': n if n.startswith(('גן ', 'גני ', 'מרכז גני')) else 'גן ' + n, 'num': sem, 'src': 'e2', 'sp': 1 if sp else None, 'meg': ('חינוך מיוחד, ' if sp else '') + STREAM(r),
         'a': 'ליד ' + a if a else '', 'x': x, 'y': y, 'approx': None if exact else 3})
print('registry only: next to a house', near_n, 'approximate', apx_n)

# daycares: Education Ministry (code 2469). Landlines from the municipality's list, by the daycare code
TEL = {'8402': '08-6581475', '8186': '08-6581376', '8701': '073-3875850', '8192': '073-3875920', '8810': '08-6605738', '8837': '08-3731359', '8859': '08-3730999', '100009': '08-6243656',
       '24679': '08-6497179', '11400': '08-6215483', '79418': '08-6259672', '8341': '08-9942414', '8340': '08-9942787', '8215': '08-9970506', '8704': '08-9108750', '8855': '08-6534204',
       '8210': '08-9945151', '8251': '08-9940926'}
DN = {'12329': 'אלומה, אור קטן שמאיר עולם שלם', '65425': 'אהבת מרים', '65656': 'בית וגן, משכן התורה', '65755': 'גן חנינה, חב"ד', '96156': 'גן חנינה, חב"ד', '65714': 'אמונה נתיבות', '65706': 'אמונה נתיבות החדשה',
      '66480': 'הדקל', '65185': 'נתיב קט, קריית מנחם', '10015': 'נאות מרים', '65359': 'רינת חנניה', '38976': 'פנינת נתיבות'}
DS = {'אלה': 'אלה', 'גפן': 'גפן', 'הרמב"ם': 'הרמב"ם', 'ורדימון יצחק': 'ורדימון', 'שד ירושלים': 'שדרות ירושלים', 'החזון איש': 'חזון איש', 'ניסנית': 'ניסנית'}
for m in sorted(load('meonot.json'), key=lambda m: str(m['semeL_MISGERET_IRGUNIT'])):
    sem = str(m['semeL_MISGERET_IRGUNIT'])
    st = clean(m['rechoV_MISGERET'])
    a = (DS.get(st) or FIX.get(st, st)) + ('' if str(m['mispaR_BAIT']) == '0' else ' ' + str(m['mispaR_BAIT']))
    g = geocode(a)
    r = REGI.get(sem)
    q = ITM(r['X'], r['Y']) if r else None
    d = g and q and round(math.dist(q, g[:2]))
    print('daycare', sem, clean(m['sheM_MISGERET_IRGUNIT']), '|', a, g and g[2:], 'registry', r and r['RAMAT_DIYUK_MIKUM'], d)
    apx = g[2] if g else 3
    if q and r['RAMAT_DIYUK_MIKUM'] != 'בינונית' and (not g or g[2]):
        g, apx = q, 0 if HIGH(r) else 3
    if not g:
        print('NO POINT'); continue
    n = DN.get(sem) or clean(m['sheM_MISGERET_IRGUNIT'])
    p = {'c': 'daycare', 'n': n if n.startswith(('מעון', 'הפעוטון')) else 'מעון ' + n, 'a': a, 'sem': sem, 'src': 'e', 'approx': apx or None, 't': 'מעון יום בפיקוח משרד החינוך',
         'st': clean(m['teuR_STATUS_RISHUY']), 'own': clean(m['sheM_BAALUT']),
         'ph': TEL.get(str(m.get('semeL_MAON_KLKALA_MEHASAVA'))) or phone(str(m.get('kidomeT_TELEPHONE') or '') + str(m['telephonE_MAON'] or '')), 'rec': 1 if m.get('semeL_MAON_KLKALA_MEHASAVA') else None,
         'warn': 1 if 'צו הפסקה' in (m.get('teuR_SHLAV_TIPUL') or '') else None}
    p['x'], p['y'] = spread(round(g[0]), round(g[1]))
    add(p)
print('registry daycares not in the ministry list', [s for s, r in REGI.items() if r['TEUR_TAT_SUG_MISGERET'] == 'מעון יום' and not any(p.get('sem') == s for p in pts)])

# tipat halav: Health Ministry list and hours, at the buildings on the municipality's map
DAYS = 'אבגדהוש'
TP = {'מסעוד אלפסי': (P(31.42534, 34.5992), 'מסעוד אלפסי, סמוך לרחוב הגיבורים'), 'הרב צבאן': (P(31.42141, 34.57749), 'הרב צבאן 27')}
for t in load('tipot_all.json'):
    town = t['cityName'] == 'נתיבות'
    if t.get('close') or not t.get('yCordinate'):
        continue
    x, y = P(t['yCordinate'], t['xCordinate'])
    ad = (clean(t['streetName']).strip(' ,') + ' ' + clean(str(t.get('buildingNum') or ''))).strip()
    if town:
        q, a2 = next(v for k, v in TP.items() if k in ad)
        print('station', clean(t['stationName']), ad, 'moved', round(math.dist(q, (x, y))))
        (x, y), ad = q, a2
    elif dist_to_boundary(x, y) > 1200:
        continue
    else:
        print('station nearby', t['cityName'], clean(t['stationName']), round(dist_to_boundary(x, y)))
    hrs = []
    for o in t.get('openingTimes') or []:
        iv = ', '.join(w['intervalOfTime'] for w in o.get('workingHours') or [] if w.get('intervalOfTime'))
        if iv and 1 <= o['dayNumber'] <= 7:
            hrs.append(DAYS[o['dayNumber'] - 1] + ' ' + iv)
    p = {'c': 'tipa', 'x': round(x), 'y': round(y), 'n': clean(t['stationName']), 'a': ad, 'own': clean(t['ownerShip']), 'ph': clean(t.get('phone1')), 'st': clean(t.get('status')), 'h': ' | '.join(hrs), 'src': 'm'}
    if not town:
        p['out'] = 1; p['oc'] = clean(t['cityName'])
    add(p)

# playgrounds: the municipality's map, and then what GovMap and OpenStreetMap add
play_pts, g_pts = [], []


def add_place(c, lst, x, y, n, t, src, gap, a=''):
    if any(math.dist((x, y), q) < gap for q in lst):
        return False
    if add({'c': c, 'x': round(x), 'y': round(y), 'n': n, 'a': a, 't': t, 'src': src}):
        lst.append((x, y))
        return True


PLAYR = []
for a, g in gis('play'):
    if clean(a['Area_type']) != 'גינה קהילתית' or 'מגרש' in clean(a['Name']):
        continue
    r = ring(g['rings'][0])
    PLAYR.append(r)
    x, y = centroid(r)
    h = near_house(x, y, 60)
    add_place('play', play_pts, x, y, 'גן שעשועים', '', 'g', 1, 'ליד ' + h if h else '')
GP = [P(v['lat'], v['lon']) for v in GM if v['k'] == 'poi' and v['n'] == 'מגרש משחקים']
print('municipal playgrounds', len(play_pts), 'GovMap ones', len(GP), 'of them within 60 m of a municipal one', sum(any(math.dist(q, p) < 60 for p in play_pts) for q in GP))
OP = [(k, n, P(float(a), float(b))) for k, n, a, b in rows('osm_poi.tsv')]
for src, L in (('v', GP), ('o', [q for k, n, q in OP if k == 'playground'])):
    for q in L:
        h = near_house(*q, 60)
        add_place('play', play_pts, *q, 'גן שעשועים', '', src, 60, 'ליד ' + h if h else '')

# gardens: a park that stands on one of the municipality's public open areas is from the municipality's map
near_r = lambda q, rs, d: any(pip(*q, r) or min(math.dist(q, e) for e in r) < d for r in rs)
for k, n, q in OP:
    if k == 'playground':
        continue
    h = near_house(*q, 60) if not n else ''
    add_place('garden', g_pts, *q, n or ('גינת כלבים' if k == 'dog_park' else 'גינה ציבורית'), 'גינת כלבים' if k == 'dog_park' else 'פארק' if n.startswith('פארק') else 'גינה ציבורית',
              'g' if near_r(q, SHATZ, 5) and k == 'park' and not n else 'o', 40, 'ליד ' + h if h else '')
for v in GM:
    if v['k'] == 'poi' and re.match(r'פארק (האגם|האימהות|קק"ל)|גן ציבורי', v['n']):
        n = {'פארק האימהות': 'פארק האימהות'}.get(v['n'], 'גינה ציבורית' if v['n'].startswith('גן') else v['n'])
        q = P(v['lat'], v['lon'])
        twin = [p for p in pts if p['c'] == 'garden' and p['n'].split()[:2] == n.split()[:2] and math.dist(q, (p['x'], p['y'])) < 300 and n != 'גינה ציבורית']
        if twin:
            twin[0]['src'] = 'v'
        else:
            h = near_house(*q, 60)
            add_place('garden', g_pts, *q, n, 'פארק' if n.startswith('פארק') else 'גינה ציבורית', 'v', 40, 'ליד ' + h if h else '')

# community: the municipality's public buildings map and its site
MS = 'https://www.netivot.muni.il/'
for n, a, ph, t, h, ll in [
        ('מתנ"ס נתיבות', 'שדרות ירושלים 6', '', 'מתנ"ס', '', (31.42481, 34.59978)),
        ('הספרייה העירונית', 'שדרות ירושלים 195', '077-9109132', 'ספרייה', 'א׳-ה׳ 09:00-18:45', (31.41955, 34.57895)),
        ('עולם הילד, המרכז לגיל הרך', 'הרב צבאן 31', '073-2903676', 'מרכז עירוני לגיל הרך: ג׳ימבורי לגיל לידה עד 9 (15 ₪ לילד), התפתחות הילד, מרכז הורות וקבוצות בוקר', 'ג׳ימבורי: א׳-ד׳ 11:00-13:45, 16:00-18:45 | ה׳ 11:00-13:45', (31.42241, 34.57805)),
        ('מרכז פיס לילד ולמשפחה', 'הרב צבאן 19', '', 'מרכז עירוני להורים ולמשפחות', '', (31.41949, 34.57666)),
        ('משכן פיס לאמנויות הבמה', 'הגפן', '', 'היכל תרבות', '', (31.41588, 34.58602)),
        ('היכל התרבות החרדי', 'הרב בקשי דורון 1', '', 'היכל תרבות', '', (31.42845, 34.59082)),
        ('קונסרבטוריון נתיבות', 'שדרות ירושלים 177', '', 'לימודי מוזיקה', '', (31.41891, 34.58052)),
        ('מתנ"סון חרדי', 'שלום בונייך', '', 'מרכז קהילתי', '', (31.42589, 34.58753)),
        ('מרכז קהילתי לעולי אתיופיה', 'שדרות ירושלים 161', '', 'מרכז קהילתי', '', (31.41756, 34.58603))]:
    x, y = spread(*P(*ll))
    add({'c': 'comm', 'x': x, 'y': y, 'n': n, 'a': a, 'ph': ph, 't': t, 'h': h, 'src': 'g'})

# public shelters: the number, the address and the point from the municipality's map, the type from its second map, accessibility from its site
S25 = {int(a['מספר']): (clean(a['כתובת']), clean(a['מיקום']), g) for a, g in gis('shelters25') if g and re.fullmatch(r'\d+', clean(a['מספר']))}
ACC = {10, 11, 13, 18, 21, 23, 24, 27, 31, 34, 36, 37} | set(range(40, 74))
TXT = {55: 'מאחורי בית הספר ע"ש המר', 53: 'הרב צבאן 3', 46: 'ערבה 2'}
S72 = {}
for a, g in gis('shelters'):
    m = re.search(r'\d+', clean(a['ייעוד_מבנה']))
    S72[int(m.group()) if m else 46] = (clean(a['כתובת']), P(g['y'], g['x']))
for no in sorted(set(S72) | set(S25)):
    a, q = S72.get(no) or ('', None)
    b, lv, g2 = S25.get(no) or ('', '', None)
    if g2 and q and math.dist(q, P(g2['y'], g2['x'])) > 60:
        print('shelter on two points', no, a, '/', b, round(math.dist(q, P(g2['y'], g2['x']))))
    if not q:
        print('shelter only on the second map', no, b); q = P(g2['y'], g2['x'])
    a = TXT.get(no) or a or b
    a = re.sub(r'^ירושלים', 'שדרות ירושלים', a)
    lv = {'תת-קרקע': 'תת־קרקעי', 'עילי': 'מעל הקרקע'}.get(lv, '')
    add({'c': 'shelter', 'x': q[0], 'y': q[1], 'n': 'מקלט ציבורי %d' % no, 'a': a, 't': 'מקלט ציבורי', 'lv': lv, 'acc': 1 if no in ACC else None, 'src': 'g'})
ms = 0
for a, g in gis('migun24'):
    if 'לא מוצב' in clean(a['סוג']) + clean(a['הערות_01']) or not g:
        continue
    x, y = P(g['y'], g['x'])
    w = re.sub(r'^(סמוךל?|סמוך) ל', '', clean(a['כתובת'])).strip()
    w = re.sub(r'^(ל)(?=חיל)', '', w).replace('חיל אויר', 'חיל האוויר').replace('הנדסה1', 'הנדסה 1')
    h = near_house(x, y, 50)
    ad = 'ליד ' + w if clean(a['כתובת']).startswith('סמוך') else w or ('ליד ' + h if h else '')
    x, y = spread(x, y)
    ms += bool(add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מיגונית', 'a': ad, 't': 'מיגונית ברחוב, לפי העירייה' + ('. יש בה נעילה' if clean(a['נעילה']) == 'יש' else ''), 'src': 'g'}))
print('street shelters', ms)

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
