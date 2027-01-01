"""Build the Tiberias data and walk blocks from raw sources.
Usage: python3 tools/tiberias_build.py RAW_DIR OUT_DIR   (needs pyproj)
Sources, collected on 1.1.2027:
- registry.json: the Education Ministry registry (data.gov.il, mosdot_edu, code 6700), kindergartens and daycares. The list of
  kindergartens is from here. The municipality publishes an address list only from 8.2020 (KG below), so an address is shown only
  for kindergartens whose ministry record agrees with it.
- shelters.tsv: the municipal list of shelters from 2025 (number, address). SH below has fuller addresses from the list of 2022.
  The site is not open to the cloud server, so it was read in a browser. The 2022 list has names and phones of key holders: not copied.
- govmap.json: GovMap address search (addresses, kindergartens, numbered shelters, playgrounds).
- hw.json, gr.json, bnd.json: OpenStreetMap, bbox 32.735,35.465,32.845,35.575. Boundary: relation 1387273.
- meonot.json (Education Ministry daycares, code 67009) and tipot_all.json (Health Ministry stations).
Names of staff are not in the files and must not be added.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib
from pyproj import Transformer

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 32.7870, 35.5200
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


BR = [[Pf(*p) for p in r[:-1]] for r in rings(next(e for e in ov('bnd.json') if e['id'] == 1387273))]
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
    v['n'] = re.sub(r'\s*טבריה\s*$', '', clean(v['t']))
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
    if v['k'] == 'neighborhood' and v['n'].strip("'") not in hseen and 'תעשייה' not in v['n'] and 'עסקים' not in v['n']:
        x, y = P(v['lat'], v['lon'])
        if inside(x, y):
            hseen.add(v['n']); hoods.append([v['n'].strip("'"), round(x), round(y)])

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
FIX = {'טיילת יגאל אלון': 'יגאל אלון', 'מעלה קק"ל': 'קק"ל', 'שדרות קק"ל': 'קק"ל', 'חיים משה שפירא': 'משה שפירא', 'שפירא משה': 'משה שפירא', 'שפירא': 'משה שפירא',
       'טולדנו': 'טולדאנו', 'טולידאנו': 'טולדאנו', 'רזיאל': 'דוד רזיאל', 'רזיאל דוד': 'דוד רזיאל', 'רזיא-ל': 'דוד רזיאל', 'דוב הוז': 'דב הוז', 'שרת': 'משה שרת', 'אלנטאון': 'שדרות אלנטאון', 'שד אלנטאון': 'שדרות אלנטאון',
       'ויצמן': 'הנשיא ויצמן', 'דהאן שמעון': 'שמעון דהאן', 'שמעון דהן': 'שמעון דהאן', 'שופטים': 'השופטים', 'יפתח גלעדי': 'יפתח הגלעדי', 'אבוחצירה': 'אבו חצירה', 'אבו חצירא': 'אבו חצירה',
       'סמטת הנביאים': 'סמטת הנביאים', 'בן צבי': 'יצחק בן צבי', 'שז"ר': 'זלמן שז"ר', 'בן אליעזר': 'אריה בן אליעזר', 'הרב משה הכהן': 'הרב משה כהן', 'משה הכהן': 'הרב משה כהן', 'וורנר': 'ורנר', 'השיטה': 'שיטה',
       'יוחנן בן זכאי': 'בן זכאי', 'בר גיורא': 'בר גיורה', "תג'ר": "ת'גר", 'רחבעם זאבי גנדי': 'רחבעם (גנדי) זאבי', 'ככר זבוטינסקי': "ככר ז'בוטינסקי", 'אור החיים': 'אור חיים', 'הגפן': 'הגפן',
       'צוק איתן': 'מבצע צוק איתן', 'ליבנה': 'לבנה', 'הנאון': 'הניאון', 'סביון': 'סביונים', 'בהלול ציון': 'ציון בהלול', "ככר ז'בוטינסקי": "ככר ז'בוטינסקי"}
CANON = [a for a in BY if FIX.get(a, a) == a]
for a in sorted(BY, key=lambda a: a not in CANON):
    if a in CANON or a in FIX:
        continue
    best = (0, '')
    for c in BY:
        t = FIX.get(c, c)
        if t not in CANON or c == a:
            continue
        com = [h for h in BY[a] if h in BY[c]]
        s = sum(1 for h in com if math.dist(BY[a][h], BY[c][h]) < 3)
        if s and s >= .6 * len(com):
            best = max(best, (s, t))
    if best[0]:
        FIX[a] = best[1]
    else:
        print('street spelling on its own:', a, len(BY[a]))


def wnorm(w):
    w = w.replace('"', '').replace("'", '')
    return w[1:] if len(w) > 3 and w[0] == 'ה' else w


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'הרב', 'דרך', 'משעול', 'כיכר'}


def key(s):
    ws = [w for w in re.split(r'[\s\-]+', clean(s).replace('״', '"').replace('׳', "'")) if w]
    return ' '.join(sorted(wnorm(w) for w in ws if w.replace("'", '') not in STOP)) or s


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
drop = [k for k in streets if k in ('גן הבנים', 'החניון', 'בי"ס יד חרוצים') or difflib.get_close_matches(key(k), AK, n=1, cutoff=0.86)]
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
RAMAT_EGOZ = (32.77872, 35.51606)   # the family health station that GovMap has near Or Haim street
STREAM = lambda r: r['TEUR_PIKOH1'] + ('. מוכר שאינו רשמי' if 'מוכר' in r['TEUR_MAMAD'] else '')

# kindergartens: the ministry registry. KG: the address in the municipal list of 8.2020, for those that are still in the registry
LISTED, far = set(), []
KG = """507244|יצחק שדה 3
623363|החשמונאים 41
161356|יצחק שדה 1
506923|הדקל 2
507046|ירושלים 36
507103|דוד המלך 16
507277|ירושלים 28
623165|תמר 1
507293|זלמן שז"ר 3
507012|דוד המלך
507186|רבי עקיבא
128397|רותם 10
507350|דוד המלך
507020|סייפן 17
219907|סייפן 13
219899|סייפן 13
507376|הרב מסעוד מלול 6
516021|תמר 1
507145|יצחק שדה 3
507129|ירושלים 36
507111|שדרות הרצל 1
266593|יצחק שדה 2
507285|יהודה הנשיא 14
506931|שטרית 20
506881|אריה בן אליעזר 14
506956|פיק"א 19
507137|השופטים 46
506899|מודיעין 11
119149|רותם 10
507210|אלחדיף 21
507236|יהודה הנשיא 14
147934|גורדון 14
507202|מודיעין 11
505552|ירושלים 28
507152|שדרות הרצל 1
506915|ביאליק 11
506998|הדקל 2
236935|דוד אלעזר 11
173302|דוד אלעזר 11
505537|זלמן שז"ר 7
505578|זלמן שז"ר 7
336289|דוד רזיאל 6
419309|שטרית 20
465963|הרב עוזיאל 4"""
# left out, because the ministry and GovMap agree on another place: 507319 (the list says Ahavat Zion 3), 507343 (Toledano 68)
KG = dict(l.split('|') for l in KG.split('\n'))
# the kindergarten's own point in GovMap
GK = {'161356': (32.80029, 35.52498), '506923': (32.78778, 35.52329), '507046': (32.78259, 35.51886), '507103': (32.79516, 35.52268), '507277': (32.78373, 35.51709), '507293': (32.78046, 35.51521),
      '507012': (32.79484, 35.52403), '507319': (32.78085, 35.50761), '507186': (32.79023, 35.52472), '128397': (32.78816, 35.51994), '507350': (32.79492, 35.52404), '507020': (32.79912, 35.52256),
      '219907': (32.79989, 35.52304), '219899': (32.79988, 35.52300), '507376': (32.77556, 35.51414), '516021': (32.78742, 35.52227), '507145': (32.80008, 35.52475), '507129': (32.78256, 35.51889),
      '507111': (32.79752, 35.53384), '266593': (32.80027, 35.52500), '507285': (32.79484, 35.52874), '506931': (32.78928, 35.52436), '506881': (32.78051, 35.51651), '506956': (32.79078, 35.53581),
      '507137': (32.79184, 35.52208), '506899': (32.79645, 35.53351), '119149': (32.78809, 35.52002), '507210': (32.79150, 35.53767), '507236': (32.79482, 35.52875), '147934': (32.79861, 35.52432),
      '507202': (32.79647, 35.53347), '505552': (32.78365, 35.51717), '507152': (32.79751, 35.53386), '506915': (32.79750, 35.52997), '507343': (32.78111, 35.53958), '236935': (32.78194, 35.51656),
      '173302': (32.78137, 35.51430), '505537': (32.78106, 35.51539), '505578': (32.78106, 35.51540), '336289': (32.77810, 35.51082), '419309': (32.78932, 35.52444), '465963': (32.77813, 35.50962),
      '523944': (32.79185, 35.52808), '419291': (32.79185, 35.52798), '576595': (32.79958, 35.52155), '653808': (32.79514, 35.52269)}
GN = {'אגוי': 'אגו"י', 'חבד': 'חב"ד', 'רמבם': 'רמב"ם', 'תפארת ט': 'תפארת טבריה', 'עלית': 'עילית', 'טבריא': 'טבריה', 'מיחא': 'מיח"א'}
ALLH = [(st, h, q) for st, v in addr.items() for h, q in v.items()]


def near_street(x, y, gap=45):
    """The street of a ministry point that was placed by street and house number. Only when one street is clearly the nearest."""
    b = {}
    for st, h, q in ALLH:
        d = math.dist(q, (x, y))
        if d < b.get(st, 1e9):
            b[st] = d
    t = sorted((d, st) for st, d in b.items())[:2]
    return t[0][1] if t[0][0] <= gap and t[1][0] > 1.4 * t[0][0] else ''


def kname(s):
    s = clean(s)
    m = re.match(r'^(\d+) ?- ?(.*)$', s)
    if m:
        s = m.group(2) + ' ' + str(int(m.group(1)))
    for a, b in GN.items():
        s = re.sub(r'(?<![א-ת])%s(?![א-ת"])' % a, lambda _: b, s)
    s = re.sub(r'\s*-\s*', ', ' if 'ליל' not in s else ' ', s)
    return s if re.match('(גן|גני) ', s) else 'גן ' + s


for sem, r in sorted(REGI.items()):
    if r['TEUR_TAT_SUG_MISGERET'] != 'גן ילדים':
        continue
    q = ITM(r['X'], r['Y'])
    how = r['TEUR_STATUS_GEOCODE']
    exact = 'ומספר בית' in how
    a = KG.get(sem, '')
    g = geocode(a) if a and re.search(r'\d', a) else None
    k = P(*GK[sem]) if sem in GK else None
    if k and g and math.dist(k, g[:2]) > 90:
        far.append((r['SHEM_MOSAD'], a, g[2], round(math.dist(k, g[:2])), 'ministry to address', round(math.dist(q, g[:2])), 'ministry to GovMap', round(math.dist(q, k)), how[9:]))
    if g and not g[2]:
        pt, apx = g[:2], 0
        if k and math.dist(k, g[:2]) < 90:
            pt = k
    elif k:
        pt, apx = k, 0
    elif exact:
        pt, apx = q, 0
    elif g:
        pt, apx = g[:2], g[2]
    else:
        pt, apx = q, 3
    if not a and not ('שכונה' in how or 'מרכז ישוב' in how):
        a = near_street(*q)
    if sem == '236935':   # both GovMap and the ministry (by neighbourhood only) are about 210 m from the municipal address
        apx = 3
    sp = r['TEUR_SUG_CHINUCH'] == 'מיוחד'
    x, y = spread(round(pt[0]), round(pt[1]))
    add({'c': 'gan', 'x': x, 'y': y, 'n': kname(r['SHEM_MOSAD']), 'a': a, 'num': sem, 'src': 'e2', 'sp': 1 if sp else None, 'approx': apx or None, 'meg': ('חינוך מיוחד, ' if sp else '') + STREAM(r)})
print('kindergartens: address far from the GovMap point', far)

# daycares: Education Ministry (code 67009)
dc_approx, dc_far = [], []
DN = {'50823': 'נעמ"ת, בית וגן בשמת', '50716': 'נעמ"ת, רקפת', '50815': 'נעמ"ת, ניצנים', '54049': 'נעמ"ת, תלתן', '51441': "אמונה, טבריה ב'", '51342': 'אמונה, טבריה פלוס', '10393': 'א. רחמים, פעוטון', '77776': 'המשפחתון של רון',
      '11029': "בלומלעך א'", '69187': 'אודם, הגלבוע', '50807': 'ליבי שקד'}
DA = {'54502': 'דוד אלעזר 2', '78352': 'יצחק בן צבי 1', '11329': 'שדרות ספיר 41'}   # the municipal list and the registry point agree, the ministry list says Oranim 20
for m in sorted(json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8')), key=lambda m: str(m['semeL_MISGERET_IRGUNIT'])):
    sem = str(m['semeL_MISGERET_IRGUNIT'])
    st = clean(m['rechoV_MISGERET']).replace("ככר ז'בוטינסקי", "ככר ז'בוטינסקי")
    a = DA.get(sem) or (FIX.get(st, st) + ' ' + str(m['mispaR_BAIT'] or '')).strip()
    g = geocode(a)
    r = REGI.get(sem)
    q = ITM(r['X'], r['Y']) if r else None
    apx = g[2] if g else 3
    if g and q and math.dist(q, g[:2]) > 90:
        dc_far.append((clean(m['sheM_MISGERET_IRGUNIT']), a, apx, round(math.dist(q, g[:2])), r['RAMAT_DIYUK_MIKUM']))
    if (not g or g[2]) and q:
        g = q; apx = 0 if 'גבוהה' in r['RAMAT_DIYUK_MIKUM'] else 3
    if not g:
        print('NO POINT', clean(m['sheM_MISGERET_IRGUNIT']), a); continue
    own = clean(m['sheM_BAALUT'])
    p = {'c': 'daycare', 'n': DN.get(sem) or clean(m['sheM_MISGERET_IRGUNIT']).replace('טבריא', 'טבריה'), 'a': a, 'sem': sem, 'src': 'e', 'approx': apx or None, 't': 'מעון יום בפיקוח משרד החינוך',
         'st': clean(m['teuR_STATUS_RISHUY']), 'own': own,
         'ph': phone(str(m.get('kidomeT_TELEPHONE') or '') + str(m['telephonE_MAON'] or '')), 'rec': 1 if m.get('semeL_MAON_KLKALA_MEHASAVA') else None,
         'warn': 1 if 'צו הפסקה' in (m.get('teuR_SHLAV_TIPUL') or '') else None}
    if apx:
        dc_approx.append((p['n'], a, apx))
    p['x'], p['y'] = spread(round(g[0]), round(g[1]))
    add(p)
print('daycares approx', dc_approx, 'registry point far from the address', dc_far)
print('registry daycares not in the ministry list', [(s, clean(r['SHEM_MOSAD'])) for s, r in REGI.items() if r['TEUR_TAT_SUG_MISGERET'] != 'גן ילדים' and not any(p.get('sem') == s for p in pts)])

# tipat halav: Health Ministry
DAYS = 'אבגדהוש'
for t in json.load(open(os.path.join(RAW, 'tipot_all.json'), encoding='utf-8')):
    town = t['cityName'] == 'טבריה'
    if t.get('close') or not t.get('yCordinate'):
        continue
    x, y = P(t['yCordinate'], t['xCordinate'])
    if not town and dist_to_boundary(x, y) > 1500:
        continue
    st = clean(t['streetName']).strip(' ,')
    ad = (FIX.get(st, st) + ' ' + clean(str(t.get('buildingNum') or ''))).strip()
    g = geocode(ad)
    print('tipa', t['stationName'], ad, 'ministry point to address', g and (round(math.dist(g[:2], (x, y))), g[2]))
    apx = None
    if ad == 'רמת אגוז':
        ad = "רמת אגוז, אור חיים, שיכון ד'"; apx = 3
        x, y = P(*RAMAT_EGOZ)
    hrs = []
    for o in t.get('openingTimes') or []:
        iv = ', '.join(w['intervalOfTime'] for w in o.get('workingHours') or [] if w.get('intervalOfTime'))
        if iv and 1 <= o['dayNumber'] <= 7:
            hrs.append(DAYS[o['dayNumber'] - 1] + '׳ ' + iv)
    p = {'c': 'tipa', 'x': round(x), 'y': round(y), 'n': clean(t['stationName']), 'a': ad, 'own': clean(t['ownerShip']), 'ph': clean(t.get('phone1')), 'st': clean(t.get('status')), 'h': ' | '.join(hrs), 'src': 'm', 'approx': apx}
    if not town:
        p['out'] = 1; p['oc'] = clean(t['cityName'])
    add(p)

# shelters: the municipal list of 2025, with its numbers. The point: the numbered shelter in GovMap, or the exact house.
# the others stay in the list without a point, because a wrong place for a shelter is dangerous
SH = {'150': "ז'בוטינסקי 28", '154': "ז'בוטינסקי 20", '155': "ז'בוטינסקי 12", '158': "ז'בוטינסקי 12", '161': 'הרב קוק 13', '162': 'חנה סנש 5', '167': 'יצחק בן צבי 10', '19': 'הרב משה כהן 37', '16': 'הרב משה כהן 39'}
# shelters inside a place that GovMap has: a school, the library, a community centre
SP = {'44': (32.79733, 35.53240, 'ארליך'), '78': (0, 0, 'ארליך'), '46': (0, 0, 'תחכמוני'), '49': (0, 0, 'יד שטרית'), '79': (0, 0, 'בית ספר - כינר'), '83': (0, 0, 'הר נוף'), '84': (0, 0, 'בית ספר - נופרים'), '102': (0, 0, 'מ"מ איילים'),
      '114': (0, 0, 'מתנ"ס אופק'), '182': (0, 0, 'מפתן נעורים'), '82': (0, 0, 'עמל בגליל'), '87': (0, 0, 'ישיבה תיכונית')}
# GovMap and the municipal address are 139 to 239 m apart, so no point
SCONF = {'6', '40', '47', '80'}
GS = {}
for v in GM:
    m = re.search(r"מקלט (?:ציבורי )?(?:מקלט )?(?:מספר |מס' )?(\d+)$", v['n'])
    if m:
        GS.setdefault(m.group(1), []).append(P(v['lat'], v['lon']))
SPOS, noloc = {}, []
for num, full in rows('shelters.tsv'):
    nb = re.search(r"(שיכון|שכון) \S+|מורדות", full)
    a = re.sub(r"^(שיכון|שכון) \S+ ?", '', full); a = re.sub(r"\s*(שיכון \S+|מורדות|שכונת וותיקים)(?= |$)", '', a)
    a = re.sub(r'^רחוב |(?<= )רחוב ', '', a).strip()
    a = SH.get(num) or a
    inst = bool(re.search('בית ספר|בי"ס|חט"ב|תיכון|בתוך הישיבה', full))
    m = re.match(r'^(.*?\d+)(.*)$', a)
    g = geocode(m.group(1)) if m else None
    k = GS.get(num, [None])[0]
    if k and g and not g[2] and math.dist(k, g[:2]) > 100:
        print('shelter: GovMap is far from the address', num, full, round(math.dist(k, g[:2])))
    poi = None
    if num in SP:
        poi = next((P(v['lat'], v['lon']) for v in GM if SP[num][2] in v['n'] and v['k'] in ('poi', 'institutes')), None)
    pt = k or (g[:2] if g and not g[2] else None) or poi
    p = {'c': 'shelter', 'n': 'מקלט ' + num, 'a': re.sub(r"^(שיכון|שכון) ([אבגד])'? ", r"", full).replace('טולדנו', 'טולדאנו').replace('שכון', 'שיכון'), 'src': 'g', 't': 'מקלט במוסד חינוך, לפי העירייה. בדקו מול המוקד אם הוא פתוח לציבור' if inst else 'מקלט ציבורי, לפי העירייה'}
    if pt and num not in SCONF:
        SPOS[num] = pt
        p['x'], p['y'] = spread(round(pt[0]), round(pt[1]))
    else:
        noloc.append(num + ' ' + full); p.update(x=0, y=0, noLoc=1)
    add(p)
print('shelters', len(SPOS), 'without a point', len(noloc), noloc)

# playgrounds and gardens: OpenStreetMap and GovMap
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
for v in GM:
    if v['k'] in ('poi', 'institutes') and v['n'] in ('מגרש משחקים', 'גן משחקים'):
        add_place('play', play_pts, *P(v['lat'], v['lon']), 'גן שעשועים', '', 'v', 60)
# names: the municipal list of playgrounds next to shelters (17.3.2026): name, street, shelter number
for n, a, num in [('גן חיים', 'אלונים', '51'), ("גן ז'בוטינסקי 1", 'חנה סנש', '188'), ('גן סלח', 'משה שפירא', '127'), ('גן בית וגן', 'שטרית', '80'), ("גן המתנ\"ס, שיכון ד'", 'אור חיים', '190'), ('גן אלנטאון', 'ירושלים', '105'),
                  ('גן כינר', 'גורדון', '53'), ('גן קליין', 'הנביאים', '101'), ('גן אלעד', 'שקד', '217'), ('גן הרוגי המלכות', 'האבות', '124'), ('גן אהבת ציון', 'אהבת ציון', '108'), ("גן שקדים", 'טולדאנו', '6'), ('גן צחי דאלי', 'גוש עציון', '29'),
                  ("גן ז'בוטינסקי 2", "ז'בוטינסקי", '152'), ('גן אחוזת בית', 'אחוזת בית', '50'), ('גן הצנחנים', 'הצנחנים', '28')]:
    s = SPOS.get(num)
    near = sorted((math.dist(s, (p['x'], p['y'])), i) for i, p in enumerate(pts) if p['c'] == 'play' and p['n'] == 'גן שעשועים') if s else []
    if near and near[0][0] < 130:
        p = pts[near[0][1]]; p.update(n=n, a=a, chk=1); print('playground named', n, round(near[0][0]), [round(d) for d, _ in near[1:3]])
    elif s:
        add({'c': 'play', 'x': round(s[0] + 8), 'y': round(s[1] + 8), 'n': n, 'a': a, 'src': 'g', 'approx': 3, 't': 'ליד מקלט ' + num + ', לפי העירייה'}); print('playground at its shelter', n, near[:1])
    else:
        add({'c': 'play', 'x': 0, 'y': 0, 'noLoc': 1, 'n': n, 'a': a, 'src': 'g', 't': 'ליד מקלט ' + num + ', לפי העירייה'}); print('playground without a point', n)
for t, n, (x, y) in G:
    if t.get('leisure') in ('park', 'garden', 'dog_park') and (heb(n) or t['leisure'] != 'garden'):
        dog = t['leisure'] == 'dog_park'
        n = heb(n) if n != 'גן שעשועים' else ''
        add_place('garden', g_pts, x, y, n or ('גינת כלבים' if dog else 'גינה ציבורית'), 'גינת כלבים' if dog else 'פארק' if n.startswith('פארק') else 'גינה ציבורית', 'o', 40)
for v in GM:
    if v['k'] in ('poi', 'institutes', 'parks') and v['n'] in ('גן ציבורי', 'פארק ציבורי', 'גן חיים', 'גן צחי', 'פארק ארכיאולוגי', 'פארק ארכיאולוגי ברקו', 'גן אלנטאון', 'גן העיר'):
        n = 'גינה ציבורית' if v['n'].endswith('ציבורי') else v['n']
        q = P(v['lat'], v['lon'])
        if n != 'גינה ציבורית' and any(p['c'] == 'garden' and p['n'] == n for p in pts):
            continue
        add_place('garden', g_pts, *q, n, 'פארק' if n.startswith('פארק') else 'גינה ציבורית', 'v', 40)

# community: GovMap points; the municipal site for the library and the community centres' phone (04-6731825, the kindergarten booklet)
for n, a, ph, t, h, web, ll in [
        ('הספרייה העירונית, יד שטרית', 'רחל', '04-6739577', 'ספרייה. ווטסאפ 054-7729962', 'א׳, ה׳ 8:30-13:00, 16:00-18:45 | ב׳ 14:00-18:45 | ד׳ 8:30-18:45 | ג׳ סגור', '', (32.79593, 35.52965)),
        ("מתנ\"ס שיכון א'", 'טולדאנו 18', '04-6731825', 'מתנ"ס. הטלפון הוא של רשת המתנ"סים', '', 'https://www.hugim.org.il', (32.78188, 35.53833)),
        ('מתנ"ס אופק', "שיכון ג'", '04-6731825', 'מתנ"ס. הטלפון הוא של רשת המתנ"סים', '', 'https://www.hugim.org.il', (32.78345, 35.5074)),
        ('מתנ"ס פירסט', "שיכון ד'", '04-6731825', 'מתנ"ס. הטלפון הוא של רשת המתנ"סים', '', 'https://www.hugim.org.il', (32.77886, 35.51905)),
        ('המרכז לגיל הרך', 'הרב עוזיאל', '04-6739561', 'מרכז לגיל הרך של העירייה. הטלפון הוא של מחלקת גני הילדים', '', '', (32.77816, 35.50957)),
        ('מרכז קהילתי תקוותנו', '', '', 'מרכז קהילתי', '', '', (32.79203, 35.52515))]:
    x, y = spread(*P(*ll))
    add({'c': 'comm', 'x': x, 'y': y, 'n': n, 'a': a, 'ph': ph, 't': t, 'h': h, 'web': web, 'src': 'g' if ph else 'v'})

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
