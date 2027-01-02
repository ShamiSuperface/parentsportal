"""Build the Beer Sheva data and walk blocks from raw sources.
Usage: python3 tools/beersheva_build.py RAW_DIR OUT_DIR   (needs pyproj)
Sources, collected on 2.1.2027:
- muni.json: the municipality's kindergarten list for 2026/27 (GanimList.aspx on beer-sheva.muni.il, read in a browser because the site is
  not open to the cloud server): name, age group, stream, neighbourhood, address, phone. It wins over the other sources.
- br7/: the municipality's open data (data.gov.il, updated 27.12.2026): house numbers, streets, kindergarten points, playgrounds with
  equipment, public shelters, dog gardens, community centres.
- registry.json: the Education Ministry registry (data.gov.il, mosdot_edu): institution codes, special education and points.
- meonot.json (Education Ministry daycares, code 90001, staff names removed) and tipot_all.json (Health Ministry stations).
- hw.json, gr.json, bnd.json, poi.json: OpenStreetMap, bbox 31.195,34.715,31.315,34.875. Boundary: relation 1377264.
Names and mobile numbers of staff are not in the files and must not be added.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib
from pyproj import Transformer

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 31.2520, 34.7915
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


BR = [[Pf(*p) for p in r[:-1]] for r in rings(next(e for e in ov('bnd.json') if e['id'] == 1377264))]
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


def rec(name):
    d = json.load(open(os.path.join(RAW, 'br7', name + '.json'), encoding='utf-8'))
    return d if isinstance(d, list) else d['records']


REGI = {str(r['SEMEL_MOSAD']): r for r in json.load(open(os.path.join(RAW, 'registry.json'), encoding='utf-8'))}
MU = json.load(open(os.path.join(RAW, 'muni.json'), encoding='utf-8'))


def centroid(r):
    a = cx = cy = 0
    for (x1, y1), (x2, y2) in zip(r, r[1:] + r[:1]):
        w = x1 * y2 - x2 * y1
        a += w; cx += (x1 + x2) * w; cy += (y1 + y2) * w
    return (cx / (3 * a), cy / (3 * a)) if abs(a) > 1e-6 else r[0]


def ctr(e):
    if 'lat' in e:
        return P(e['lat'], e['lon'])
    if e.get('geometry'):
        r = [P(p['lat'], p['lon']) for p in e['geometry']]
        return tuple(round(q) for q in (centroid(r[:-1]) if r[0] == r[-1] and len(r) > 3 else r[0]))
    b = e.get('bounds')
    return P((b['minlat'] + b['maxlat']) / 2, (b['minlon'] + b['maxlon']) / 2) if b else None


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


# ---------- address index: the municipality's house numbers ----------
def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


def wnorm(w):
    w = w.replace('"', '').replace("'", '')
    return w[1:] if len(w) > 3 and w[0] == 'ה' else w


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'שדרת', 'הרב', 'דרך', 'משעול', 'סמטת', 'סמ', 'כיכר', 'ככר', 'נתיב', 'רחבת', 'פינת', 'פרופ', 'דר'}


def key(s):
    ws = [w for w in re.split(r'[\s\-]+', re.sub(r'\(.*?\)', ' ', clean(s)).replace('״', '"').replace('׳', "'").replace("''", '"')) if w]
    return ' '.join(sorted(wnorm(w) for w in ws if w.replace("'", '').replace('"', '') not in STOP)) or s


OSMN = collections.Counter(clean(e['tg'].get('name:he') or e['tg'].get('name')) for e in O['hw'] if e['tg'].get('highway') not in ('footway', 'path', 'steps', 'cycleway', 'track'))
OKEY = {}
for n in sorted(OSMN, key=lambda n: OSMN[n]):
    if re.search('[א-ת]', n):
        OKEY[key(n)] = n
# the municipality writes the surname first and short forms. The display name is OpenStreetMap's when it has the same words
ROW = {'סמ': 'סמטת', 'שד': 'שדרות', 'ככר': 'כיכר'}


def shown(n):
    k = key(n)
    o = OKEY.get(k)
    if o and KN[k] == 1 and (' ' in k or n.startswith(('שד ', 'סמ '))):
        return n if "'" in n and o == n.replace("'", '') else o
    w = n.split(' ')
    return ' '.join([ROW.get(w[0], w[0])] + w[1:])


KN = collections.Counter(key(n) for n in {clean(r['streetName']) for r in rec('addresses-br7')})
addr = collections.defaultdict(dict)
FIX, HOODV = {}, []
NB = {'א': 'שכונה א׳', 'ב': 'שכונה ב׳', 'ג': 'שכונה ג׳', 'ד': 'שכונה ד׳', 'ה': 'שכונה ה׳', 'ו': 'שכונה ו׳', 'ט': 'שכונה ט׳', 'יא': 'שכונה י״א', 'עיר עתיקה': 'העיר העתיקה',
      'א. תעשיה': 'אזור התעשייה', 'מ. אזרחי': 'המרכז האזרחי', 'קרית יהודית': 'קריית יהודית', 'הפארק': 'שכונת הפארק', 'רמות - קריית הייטק': 'קריית ההייטק', 'ב - קריית גנים': 'קריית גנים'}
CODE = {r['קוד']: NB.get(r['שכונה'], r['שכונה']) for r in rec('streets-of-the-city-br7') if r['קוד'] and r['שכונה']}
names = collections.defaultdict(set)
for r in rec('addresses-br7'):
    n = clean(r['streetName'])
    if re.fullmatch(r'\d+', n):
        continue
    x, y = P(r['lat'], r['lon'])
    if not inside(x, y):
        continue
    s = shown(n)
    names[s].add(n)
    FIX[n] = s
    l = clean(r['letter'])
    h = str(r['HouseNuber']) + (l if re.fullmatch(r'[א-ת]|/\d', l) else '')
    addr[s].setdefault(h, (x, y))
    if CODE.get(r['StreetCode']):
        HOODV.append((x, y, CODE[r['StreetCode']]))
for s, v in names.items():
    if len(v) > 1:
        print('two municipal names, one street:', s, v)
print('renamed for display', sum(a != b for a, b in FIX.items()), [(a, b) for a, b in FIX.items() if a != b][:25])

# a short municipal name gets OpenStreetMap's full name ("ביאליק" -> "חיים נחמן ביאליק") when its houses stand along that street,
# so that the search finds both forms
LINE = collections.defaultdict(list)
for e in O['hw']:
    n = clean(e['tg'].get('name:he') or e['tg'].get('name'))
    if e['tg'].get('highway') in RC and re.fullmatch(r'[א-ת"\'\- ]+', n):
        q = [Pf(a, b) for a, b in e['g']]
        for a, b in zip(q, q[1:]):
            m = max(1, int(math.dist(a, b) // 25))
            LINE[n] += [(a[0] + (b[0] - a[0]) * i / m, a[1] + (b[1] - a[1]) * i / m) for i in range(m + 1)]
full = {}
for s, v in addr.items():
    w = set(key(s).split())
    if s in ('גרשון', 'יאיר', 'אלדד', 'תלמה', 'רחבת בן נון', 'רחבת גדעון', 'הנגבי'):   # another person, or a typing slip there
        continue
    for n, q in LINE.items():
        z = set(key(n).split())
        if w < z and n not in addr and max(len(t) for t in w) > 2:
            hs = list(v.values())[::max(1, len(v) // 12)]
            ok = sum(any(abs(p[0] - a) < 70 and abs(p[1] - b) < 70 for a, b in q) for p in hs) / len(hs)
            if ok > .7 and ok > full.get(s, (0, ''))[0]:
                full[s] = (ok, n)
dup = collections.Counter(n for _, n in full.values())
full = {s: n for s, (_, n) in full.items() if dup[n] == 1}
print('full names', len(full), list(full.items())[:400])
addr = collections.defaultdict(dict, {full.get(s, s): v for s, v in addr.items()})
FIX = {a: full.get(b, b) for a, b in FIX.items()}

# neighbourhoods: by the street of the nearest house numbers (the municipality gives one neighbourhood for each street)
HG = collections.defaultdict(list)
for q in HOODV:
    HG[q[0] // 200, q[1] // 200].append(q)


def hood(x, y):
    gx, gy = round(x) // 200, round(y) // 200
    c = sorted((math.dist((x, y), q[:2]), q[2]) for i in (-2, -1, 0, 1, 2) for j in (-2, -1, 0, 1, 2) for q in HG.get((gx + i, gy + j), []))[:15]
    c = [n for d, n in c if d < 350]
    return collections.Counter(c).most_common(1)[0][0] if c else None


hoods = []
for n in sorted({q[2] for q in HOODV}):
    c = [q for q in HOODV if q[2] == n]
    x, y = sorted(q[0] for q in c)[len(c) // 2], sorted(q[1] for q in c)[len(c) // 2]
    if len(c) >= 15 and n not in ('אזור התעשייה', 'עמק שרה', 'קריית ההייטק'):
        hoods.append([n, x, y])
hoods += [['נחל בקע', *P(31.2235, 34.7752)]] if not any('בקע' in h[0] for h in hoods) else []

streets = {}
AK = {key(k) for k in addr}
AW = {k: {w for w in key(k).split() if len(w) > 2} for k in addr}


def known(nm, line):
    """The same street with numbers under a shorter or a longer name: a shared word, and houses along the line."""
    ws = {w for w in key(nm).split() if len(w) > 2}
    return any(ws & w and any(math.dist(p, q) < 60 for p in line for q in addr[k].values()) for k, w in AW.items() if ws & w)


for e in O['hw']:
    nm = clean(e['tg'].get('name:he') or e['tg'].get('name'))
    if not nm or not re.search('[א-ת]', nm) or re.search('^(כביש|כניסה|מתחם|שביל|טיילת|נחל|ואדי|גשר|מחלף|צומת|כיכר|ככר|מעלה|מיון|אשפוז|תחנת|בית אבות|עופר|מרכז|מיח|ניסתר|פארק|חניון|סינגל|רכבת)', nm) or nm in streets or len(e['g']) < 2 or key(nm) in AK:
        continue
    if e['tg'].get('highway') not in RC:
        continue
    q = [Pf(a, b) for a, b in e['g']]
    x, y = q[len(q) // 2]
    if inside(x, y) and not known(nm, q) and not difflib.get_close_matches(key(nm), list(AK), n=1, cutoff=0.86):
        streets[nm] = [round(x), round(y)]
addr_out = {st: [[h, x, y] for h, (x, y) in sorted(v.items(), key=lambda kv: numkey(kv[0]))] for st, v in addr.items()}
SK = {key(n): n for n in list(streets) + list(addr_out)}
NUMK = {key(n): n for n in addr_out}


def part(k):
    """One street only whose name holds all the words of k, or the other way round."""
    w = set(k.split())
    c = {n for q, n in NUMK.items() if w <= set(q.split()) or (len(q) > 3 and set(q.split()) <= w)}
    return c.pop() if len(c) == 1 else None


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
    s2 = st if st in addr or st in streets else SK.get(key(st)) or part(key(st))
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

def gname(n):
    n = re.sub(r'\(.*?\)', ' ', clean(n))
    n = re.sub(r'[\'"׳״]', '', n).replace('_', ' ')
    n = re.sub(r'^(גן|כתת|כיתת)\s+', '', n.strip())
    return re.sub(r'\s+', ' ', n).strip(' -/,')


D = lambda a, b: math.dist(a[:2], b[:2])
GP = collections.defaultdict(list)   # the municipality's kindergarten points, by name
for r in rec('education-br7'):
    if r['type'] == 'גן ילדים' and r['lat']:
        GP[gname(r['Institutio'])].append(P(r['lat'], r['lon']))
RG = collections.defaultdict(list)
for sem, r in sorted(REGI.items()):
    if r['TEUR_TAT_SUG_MISGERET'] == 'גן ילדים':
        RG[gname(r['SHEM_MOSAD']), r['TEUR_SUG_CHINUCH'] == 'מיוחד'].append(sem)
RP = lambda s: ITM(REGI[s]['X'], REGI[s]['Y'])

# the same kindergarten under another name in the registry (codes), or in the municipal points (names)
SEM = {'משגב': ['662825'], 'אגם תכלת': ['516500'], 'אור': ['702969'], 'שלהבת': ['702688'], 'אמרי יוסף': ['702001'], 'כנפי הרוח': ['533554'], 'יונה': ['173443'], 'טלה': ['473819'],
       'ירדן': ['267112'], 'מי מרום': ['267096'], 'סתוונית': ['382523'], 'סלעית': ['453373'], 'גלבוע': ['704643'], 'שמים': ['677666'], 'עדה יונת': ['790014'],
       'חט"צ בן גוריון': ['119594', '126631', '900829'], 'חט"צ היובל': ['382234', '127977'], 'חט"צ הרצוג': ['447797', '447805', '447813'], 'חט"צ נווה מנחם': ['119560', '900787', '900795'],
       'חט"צ נאות לון': ['126599', '142836'], 'חט"צ נווה שלום': ['155150', '155168', '187286'], 'חט"צ נווה במדבר': ['900803', '900811'], 'חט"צ יפה נוף': ['574681'],
       'חט"צ יצחק נבון': ['574665', '574673'], 'חט"צ רמות': ['705343', '705368'], 'חט"צ הגר, דו לשוני': ['379313', '316729', '316786'], 'אפיקים בנגב (בוטן, משמש)': ['119602', '516492'],
       'כולנו': ['579037'], 'חברות': ['574764'], 'אגו"י': ['33217'], 'אוצר החיים 04': ['548198'], 'בנות חיל 01': ['548149'], 'בנות חיל 02': ['548156'], 'חניכי התורה': ['760405', '760397'],
       'השם יסעדני (רות)': ['740282'], 'שובו': ['188730'], 'דרור': ['132944', '132951'], 'נצני חומש': ['316745']}
GIS = {'סתוונית': 'סיתוונית', 'סלעית': 'סלעית בנות', 'פסטוק': 'פיסטוק', 'נחמה ליבוביץ': 'נחמה לייבוביץ', 'חט"צ בן גוריון': 'בן גוריון שיטה', 'חט"צ היובל': 'היובל', 'חט"צ הרצוג': 'הרצוג סער',
       'חט"צ נווה מנחם': 'ארז נווה מנחם', 'חט"צ נאות לון': 'לון', 'חט"צ נווה שלום': 'חטצ נווה שלום', 'חט"צ נווה במדבר': 'נווה במדבר', 'חט"צ יפה נוף': 'יפה נוף חטצ', 'חט"צ יצחק נבון': 'ענבל חטצ יצחק נבון',
       'חט"צ רמות': 'חטצ רמות', 'חט"צ יובלים': 'יובלים', 'חט"צ הגר, דו לשוני': 'הגר דו לשוני - גשר', 'אפיקים בנגב (בוטן, משמש)': 'בוטן', 'חיה מושקא': 'חיה מושקה חבד', 'אגו"י': 'אגוי'}
# spellings of streets in the municipal list
ST = {'יהושוע יבין': 'ייבין יהושע', 'יהושע יבין': 'ייבין יהושע', 'שרשבסקי יוסף': 'שרשבסקי', 'שלום ציון': 'רחבת שלומציון', 'יוסף בן מתיתיהו': 'יוסף בן מתתיהו', 'גיורא יוסף טל': 'יוספטל גיורא',
      'גיורא יוספטל': 'יוספטל גיורא', 'אליהו מויאל': 'מויאל', 'שמחה הולצברג': 'הולצברג', "מינץ'": 'מינץ', 'רחבת שטרית': 'שיטרית', 'גרשון שלום': 'גרשם שלום', 'מרים ילין שטקליס': 'ילן-שטקליס מרים',
      'חביבה רייך': 'רייק חביבה', 'עין גדי': 'עין גדי', 'החידא': 'החיד"א', 'צפת': 'צפת', "ז'בוטינסקי": "ז'בוטינסקי זאב", 'יהודה גור': 'גור יהודה', "דולצ'ין אריה": "דולצ'ין אריה",
      'הזוהר (סהנדרין)': 'הזוהר', 'משעול ניצנה': 'משעול ניצנה'}
# moved: the list and the registry agree on the new address, and the municipality's point is the old one
MOVED = {'אחדות', 'גאולה', 'חיה מושקא', 'מנחם', 'יהלום', 'ספיר'}
TEMP = {'עבדת': 'לפי דף השינויים של העירייה פועל זמנית בתאשור 9, נאות הדרים', 'לכיש': 'לפי דף השינויים של העירייה פועל זמנית בתאשור 9, נאות הדרים',
        'מיתר': 'לפי דף השינויים של העירייה פועל זמנית ביעקב עורבי, קריית גנים'}
AGE = {'חובה': '5', 'חובה (אוטונומי)': '5', 'טרום': '3,4', 'תלת גילאי': '3,4,5', 'חטצ': '5', 'חט"צ': '5'}
used, rows = set(), {}


def nicer(n):
    return clean(n).replace('"', '״').replace("'", '׳')


for r in MU['gan'][0][1:]:
    full, age, meg, nb, a, ph = [clean(q) for q in r]
    if full == 'סהר':   # the cells of this row are shifted in the list; the other kindergartens of the compound are at this address
        age, meg, nb, a = '', age, meg, 'מולכו שלמה 6'
    reg = 'על אזורי' in full or 'על איזורי' in full or 'ע"א' in full or 'על-אזורי' in full + meg
    demo, out, mont, anth, boys = 'דמוקרטי' in full, 'למידה חוץ גנית' in full or 'למידה חוץ' in full, 'מונטוסורי' in full, 'אנטרופוסופי' in full, re.search('בנים|בנות', full)
    hab = 'חב"ד' in meg or a.startswith('מרדכי מקלף 77') or a.startswith('בר ניסן 44')
    base = re.sub(r'\(.*?\)', ' ', full) if 'אפיקים' not in full and 'רות)' not in full else full
    if re.match(r'(גן )?חט"?צ', base):
        q = re.sub(r'^חט"?צ\s*', '', base).strip()
        L = ['חט"צ ' + {'נבון': 'יצחק נבון', 'הגר- דו לשוני': 'הגר, דו לשוני'}.get(q, q)]
    elif 'אפיקים' in base:
        L = ['אפיקים בנגב (בוטן, משמש)']
    elif 'חניכי התורה' in base:
        L = ['חניכי התורה']
    elif base in ('אגוי', 'גן חלוץ'):
        L = ['אגו"י']; a = 'החלוץ 2'
    elif 'קאפח' in base:
        L = [base]
    else:
        L = [{'מישגב': 'משגב', 'אמרי-יוסף': 'אמרי יוסף', 'הגר - כולנו': 'כולנו', 'הגר - חברות': 'חברות', 'חילזון': 'כנפי הרוח', 'גלבוע בנים- ת"ת': 'גלבוע', 'סלעית -בנות': 'סלעית', "נחמה ליבוביץ'": 'נחמה ליבוביץ', 'השם יסעדני (רות)': 'השם יסעדני (רות)',
              'אוצר החיים- 04': 'אוצר החיים 04', 'גן הדסים': 'הדסים'}.get(q.strip(' ,'), q.strip(' ,')) for q in base.split('/')]
    a0 = re.sub(r'\s*-? ?(בתוך|ליד|קרוב|בחניה).*$', '', a).strip(' -')
    st, hn = split_addr(a0)
    st = st.strip(' -')
    st = FIX.get(ST.get(st, st), ST.get(st, st))
    g = geocode((st + ' ' + hn).strip()) if st else None
    ad = ((g[3] if g else st) + ' ' + hn).strip()
    if st == 'יעקב עורבי':   # a new street that the house numbers do not have yet; the index only has one with a similar name
        g, ad = None, 'יעקב עורבי, קריית גנים'
    for n in L:
        c = [x for x in SEM.get(n) or RG.get((gname(n), False), []) if x in REGI]
        if len(c) > 1 and not n.startswith('חט') and n not in SEM:
            print('several codes', n, c)
        used |= set(c)
        q = GP.get(GIS.get(n, gname(n)), [])
        if n in ('הלל', 'מורשת', 'דרור') and g:
            q = sorted(q, key=lambda p: D(p, g))[:1]
        rp = [RP(x) for x in c]
        ap = None
        if q and n not in MOVED:
            xy = min(q, key=lambda p: D(p, g)) if g else q[0]
            if g and not g[2] and D(xy, g) > 260:
                print('point far from the address', n, ad, round(D(xy, g)), 'registry to point', [round(D(xy, p)) for p in rp])
        elif g and g[2] in (0, 2):
            xy, ap = g[:2], g[2] or None
            if rp and D(rp[0], g) > 300:
                print('registry far from the address', n, ad, round(D(rp[0], g)))
        elif rp:
            xy, ap = rp[0], None
            print('at the registry point', n, ad, REGI[c[0]]['RAMAT_DIYUK_MIKUM'], g and round(D(xy, g)))
        elif g:
            xy, ap = g[:2], 3
            print('street only', n, ad)
        else:
            print('NO POINT', n, a); continue
        s = meg or (c and REGI[c[0]]['TEUR_PIKOH1']) or ('ממלכתי' if n in ('ים', 'תכלת', 'שמים', 'חברות') or 'הגר' in n else '')
        s = re.sub(r'\s*[\-–]\s*חב"ד| \(על-אזורי\)', '', s)
        if c and 'מוכר' not in s and REGI[c[0]]['TEUR_PIKOH1'] != s:
            print('stream differs', n, s, REGI[c[0]]['TEUR_PIKOH1'])
        if s == 'מוכר שאינו רשמי' and c:
            s = REGI[c[0]]['TEUR_PIKOH1'] + ', ' + s
        x = [s] + ['חב״ד'] * bool(hab) + ['מסלול דמוקרטי'] * (demo or n in ('צמרת', 'נוף')) + ['מונטסורי'] * (mont or n == 'תכלת') + ['אנתרופוסופי'] * anth + ['דו־לשוני'] * ('דו לשוני' in n or n in ('כולנו', 'חברות')) + ['למידה חוץ גנית'] * out
        x += ([boys.group(0)] if boys else []) + ['כיתת גן בבית ספר (חט״צ)'] * n.startswith('חט') + ['על־אזורי'] * reg
        if n in TEMP:
            x.append(TEMP[n])
        m = ', '.join(x)
        k = (n, ad)
        if k in rows or (n in ('כולנו', 'שלהבת') and any(z[0] == n for z in rows)):
            o = rows[k] if k in rows else next(v for z, v in rows.items() if z[0] == n)
            ages = sorted(set((o.get('age') or '').split(',')) | set(AGE.get(age, '').split(',')) - {''})
            o['age'] = ','.join(t for t in ages if t)
            o['ph'] = o.get('ph') or phone(ph)
            print('same kindergarten twice in the list', n, ad, o['age']); continue
        rows[k] = {'c': 'gan', 'xy': xy, 'n': ('' if n.startswith(('חט', 'השם', 'בנות', 'אוצר')) else 'גן ') + nicer(n), 'a': ad, 'num': c[0] if len(c) == 1 else None, 'age': AGE.get(age), 'meg': m,
                   'ph': phone(ph) if phone(ph).startswith(('08', '07')) else '', 'src': 'g', 'approx': ap}
# on the municipality's other kindergarten pages: two new ones, and the recognized ones that it lists apart
EXTRA = [('גן אמונה', 'מוריה 46', '813113', 'ממלכתי דתי, חב״ד, בנים', None), ('גן הודיה', 'מוריה 46', '813121', 'ממלכתי דתי, חב״ד, בנות', None),
         ('גן אורנה', 'טשרניחובסקי 13', '45534', 'ממלכתי, מוכר שאינו רשמי', None), ('גן איגום הפלאים', 'מבצע נחשון', '310656', 'ממלכתי, מוכר שאינו רשמי', None),
         ('גן יפית', 'חז"ל 104', '476119', 'ממלכתי, מוכר שאינו רשמי', None), ('גן תאנה, אשל אברהם', 'שד ירושלים 72', '463927', 'ממלכתי, מוכר שאינו רשמי', '4,5'),
         ('גן סביון', 'עמיר אנדה', '456418', 'ממלכתי, מוכר שאינו רשמי', None), ('גן טבע', 'הרב טנא שלמה', '475301', 'ממלכתי, מוכר שאינו רשמי', None)]
for n, a, s, m, ag in EXTRA:
    st, hn = split_addr(a)
    g = geocode((FIX.get(st, st) + ' ' + hn).strip())
    q = GP.get({'גן אמונה': 'אמונה בנים חבד', 'גן הודיה': 'הודיה בנות חבד'}.get(n, '-'))
    xy, ap = (q[0], None) if q else (g[:2], g[2] or None) if g[2] != 3 else (RP(s), None)
    print('extra', n, g[3], hn, g[2], 'registry', round(D(RP(s), g)), q and round(D(q[0], g)))
    used.add(s)
    rows[n, a] = {'c': 'gan', 'xy': xy, 'n': n, 'a': (g[3] + ' ' + hn).strip(), 'num': s, 'age': ag, 'meg': m, 'src': 'g', 'approx': ap}
for p in rows.values():
    x, y = spread(*[round(q) for q in p.pop('xy')])
    add({**p, 'x': round(x), 'y': round(y)})
print('municipal kindergartens', len(rows))

# what only the registry has: special education, recognized ones and a few official ones
CLOSED = {'לביא', 'ענן', 'נוי', 'ריף', 'פילפלון', 'נצני חומש', 'ידיד', 'נוגה', 'תאיר', 'נרקיס', 'טווס', 'זית'}
NOTE = ' (לא מופיע ברשימת הגנים של העירייה לתשפ״ז)'
MOV = '. בנתוני העירייה הגן מופיע במקום אחר, וכדאי לוודא את הכתובת'
shut = []
used.add('900837')   # the second class of חט"צ יחדיו
for (n, sp), L in RG.items():
    for s in L:
        if s in used:
            continue
        r = REGI[s]
        off = 'מוכר' not in r['TEUR_MAMAD']
        if n in CLOSED and not sp and off:
            shut.append(n); continue
        x, y = RP(s)
        q = min(GP.get(n, []), key=lambda p: D(p, (x, y)), default=None) if off else None
        far = q and D(q, (x, y))
        ok = r['RAMAT_DIYUK_MIKUM'] == 'גבוהה מאוד'
        if not sp:
            print('registry only', s, clean(r['SHEM_MOSAD']), r['TEUR_PIKOH1'], off, r['RAMAT_DIYUK_MIKUM'], far and round(far), hood(x, y))
        elif far and far > 300:
            print('special: point far from the registry', s, n, round(far), r['RAMAT_DIYUK_MIKUM'])
        if q and far < 1200:
            x, y = q; ok = True
        nm = clean(r['SHEM_MOSAD']).replace('_', ' ')
        nm = re.sub(r'^(\d)(\d) ?-\s*(בנות חיל|אוצר החיים)$', lambda m: f'{m.group(3)} {m.group(2)}{m.group(1)}', nm)   # the digits are reversed in the file
        nm = {'צעד קדימה לחנמ': 'צעד קדימה', 'צעד קדימה לחמ': 'צעד קדימה', 'גן החלומות עמותת גדו': 'גן החלומות', "חט'יחדיו": 'חט"צ יחדיו', 'חניכי התורה תורת יהו': 'חניכי התורה', 'עמותת השם יסעדני': 'השם יסעדני', 'כתת גלעד': 'כיתת גן גלעד',
              'כתת מצלתיים': 'כיתת גן מצלתיים', 'תומכי תמימים-גני ברא': 'גני תומכי תמימים', 'אוצר החיים-טלי': 'אוצר החיים', 'גן חדש שובו באר שבע': 'גן שובו'}.get(nm, nm)
        nm = nm if nm.startswith(('גן ', 'גני ', 'חט', 'כיתת', 'בנות', 'אוצר', 'השם', 'צעד', 'חניכי')) else 'גן ' + nm
        x, y = spread(round(x), round(y))
        add({'c': 'gan', 'x': round(x), 'y': round(y), 'n': nicer(nm), 'num': s, 'src': 'e2', 'sp': 1 if sp else None,
             'meg': ('חינוך מיוחד, ' if sp else '') + r['TEUR_PIKOH1'] + ('' if sp and off else NOTE if off else ', מוכר שאינו רשמי') + (MOV if far and far >= 1200 else ''), 'approx': None if ok else 3})
print('closed by the municipality, not shown', shut)
names_ = {gname(p['n']) for p in pts}
print('municipal points with no kindergarten in the lists', sorted(n for n in GP if n not in names_ and n not in GIS.values()))

# daycares: Education Ministry (code 90001)
DC = [(P(r['lat'], r['lon']), clean(r['name'])) for r in rec('daycares-br7') if r['lat']]
for m in sorted(json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8')), key=lambda m: str(m['semeL_MISGERET_IRGUNIT'])):
    sem = str(m['semeL_MISGERET_IRGUNIT'])
    st = re.sub(r'^(רח|רחוב)\s+', '', clean(m['rechoV_MISGERET'])).strip()
    hn = str(m['mispaR_BAIT'] or '')
    if hn == '3126':   # two numbers typed as one; the municipality's list has Tabenkin 3
        hn = '3'
    a = (FIX.get(st, st) + ' ' + hn).strip()
    g = geocode(a)
    r = REGI.get(sem)
    q = RP(sem) if r else None
    if g and q and D(q, g) > 150 or g and g[2]:
        print('daycare check', clean(m['sheM_MISGERET_IRGUNIT']), a, 'approx', g[2], 'registry', q and round(D(q, g)), r and r['RAMAT_DIYUK_MIKUM'], 'municipal', min((round(D(p, g)), n) for p, n in DC))
    if not g:
        print('NO POINT', clean(m['sheM_MISGERET_IRGUNIT']), a); continue
    if g[2] and q and D(q, g) < 700 and 'גבוהה' in r['RAMAT_DIYUK_MIKUM']:   # the registry's point is closer than a nearby house number
        g = (*q, 0, g[3])
    p = {'c': 'daycare', 'n': re.sub(r'\s*-\s*', ' - ', clean(m['sheM_MISGERET_IRGUNIT'])), 'a': (g[3] + ' ' + hn).strip(), 'sem': sem, 'src': 'e', 'approx': g[2] or None, 't': 'מעון יום בפיקוח משרד החינוך',
         'st': clean(m['teuR_STATUS_RISHUY']), 'own': clean(m['sheM_BAALUT']),
         'ph': phone(str(m.get('kidomeT_TELEPHONE') or '') + str(m['telephonE_MAON'] or '')), 'rec': 1 if m.get('semeL_MAON_KLKALA_MEHASAVA') else None,
         'warn': 1 if 'צו הפסקה' in (m.get('teuR_SHLAV_TIPUL') or '') else None}
    p['x'], p['y'] = spread(round(g[0]), round(g[1]))
    add(p)
print('registry daycares not in the ministry list', [(s, clean(r['SHEM_MOSAD'])) for s, r in REGI.items() if 'מעון' in r['TEUR_TAT_SUG_MISGERET'] and not any(p.get('sem') == s for p in pts)])

# tipat halav: Health Ministry
DAYS = 'אבגדהוש'
for t in json.load(open(os.path.join(RAW, 'tipot_all.json'), encoding='utf-8')):
    town = t['cityName'] == 'באר שבע'
    st, hn = clean(t['streetName']).strip(' ,'), clean(str(t.get('buildingNum') or ''))
    if t.get('close') or not (town or t.get('yCordinate')):
        continue
    if town and not st:
        print('station without an address, not shown', clean(t['stationName'])); continue
    pt = P(t['yCordinate'], t['xCordinate']) if t.get('yCordinate') else None
    if town:
        g = geocode((FIX.get(st, st) + ' ' + hn).strip())
        print('station', clean(t['stationName']), st, hn, g, pt and g and round(D(g, pt)))
        ad = ((g[3] if g else st) + ' ' + hn).strip()
        x, y = spread(*[round(q) for q in (g if g and g[2] != 3 else pt or g)[:2]])
    else:
        x, y = pt; ad = (st + ' ' + hn).strip()
        if dist_to_boundary(x, y) > 1200:
            continue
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

# playgrounds: the municipality's layer with the equipment, and then what OpenStreetMap adds
play_pts, g_pts = [], []
ANY = [(x, y, s, h) for s, v in addr.items() for h, (x, y) in v.items()]
AG = collections.defaultdict(list)
for q in ANY:
    AG[q[0] // 150, q[1] // 150].append(q)


def near(x, y, lim):
    """The nearest house number, as a landmark for places that come without an address."""
    c = [(math.dist((x, y), q[:2]), q) for i in (-1, 0, 1) for j in (-1, 0, 1) for q in AG.get((round(x) // 150 + i, round(y) // 150 + j), [])]
    d, q = min(c, default=(1e9, None))
    return f'ליד {q[2]} {q[3]}' if d < lim else ''


def num(v):
    v = str(v or '').strip()
    return int(v) if v.isdigit() and int(v) < 13 else 0


def cnt_(k, one, many):
    return [] if not k else [one] if k == 1 else [f'{k} {many}']


for r in rec('playground-datagov-br7'):
    if not r['lat']:
        continue
    x, y = P(r['lat'], r['lon'])
    n = clean(r['Name'])
    n = re.sub(r"\s*מס'? ?אתר \d+\.?|\(שטח א' \d+\)|\(מתחם ב' \d+\)|\s+\d{3}$|\s*-1$", '', n).strip(' .-')
    n = re.sub(r"\s*\(שטח א'.*$", '', n)
    n = re.sub(r'^שצ"?פ\s*', '', n)
    n = re.sub(r'\.(?=\S)', ', ', n).replace('מתח5', 'מתחם 5').replace('מתחם1', 'מתחם 1').replace('מתחם6', 'מתחם 6').replace('שריג6', 'שריג 6').replace('מתחם4, פארק רמות', 'פארק רמות, מתחם 4').replace('מתחם 5, פארק רמות', 'פארק רמות, מתחם 5').replace('פארק רמות.', 'פארק רמות,')
    n = re.sub(r'(?<=[א-ת])(?=\d)', ' ', re.sub(r'^\d{3}\s+', '', n))
    n = re.sub(r'\s*-\s*', ' - ', re.sub(r'\s+', ' ', n))
    if re.fullmatch(r'[\d ]*', n) or n in ('עמותות', 'דירה להשכיר', 'משולשים') or re.fullmatch(r'מתחם ?\d', n):
        n = ''
    comb = num(r['combined1']) + num(r['combined2']) + num(r['combined3'])
    f = cnt_(comb, 'מתקן משולב', 'מתקנים משולבים') + cnt_(num(r['SpecialCom']), 'מתקן משולב מיוחד', 'מתקנים משולבים מיוחדים') + cnt_(num(r['Swing']), 'נדנדה', 'נדנדות') + cnt_(num(r['slid']), 'מגלשה', 'מגלשות') + cnt_(num(r['carrousel']), 'קרוסלה', 'קרוסלות') + \
        cnt_(num(r['spring']), 'מתקן קפיץ', 'מתקני קפיץ') + cnt_(num(r['omega']), 'אומגה', 'מתקני אומגה')
    t = ', '.join(f)
    sh = {'יש': 'יש הצללה', 'אי': 'אין הצללה'}.get(clean(r['shadowing']), '')
    su = clean(r['surface']).replace('סינטטי', 'סינתטי')
    t = '. '.join(q for q in (t, sh, 'משטח: ' + su.replace('משטח ', '') if su else '') if q)
    nm = n if n.startswith(('פארק', 'גן ', 'כיכר', 'טיילת', 'חורשת')) else 'גן שעשועים' + (', ' + n if n else '')
    k = add({'c': 'play', 'x': x, 'y': y, 'n': nm, 'a': near(x, y, 120), 't': t, 'src': 'g'})
    if k:
        play_pts.append((x, y))
for r in rec('dog-gardens-br7'):
    if r['lat']:
        x, y = P(r['lat'], r['lon'])
        n = re.sub(r"\s*-?\s*שכ'?\s*\S+'?$", '', clean(r['name'])).strip(' -')
        n = re.sub(r'^גינת (כלבים )?', '', n)
        if add({'c': 'garden', 'x': x, 'y': y, 'n': 'גינת כלבים' + (', ' + n if n else ''), 'a': near(x, y, 120), 't': 'גינת כלבים', 'src': 'g'}):
            g_pts.append((x, y))


def add_place(c, lst, x, y, n, t, src, gap):
    if any(math.dist((x, y), q) < gap for q in lst):
        return
    if add({'c': c, 'x': round(x), 'y': round(y), 'n': n, 't': t, 'src': src}):
        lst.append((x, y))


heb = lambda n: '' if 'משח' in re.sub('[\u0591-\u05c7]', '', n) or not re.search('[א-ת]', n) else n
G = [(t, clean(t.get('name:he') or t.get('name')), ctr(e)) for e in ov('gr.json') for t in [e.get('tags') or {}] if ctr(e)]
G.sort(key=lambda q: not q[1])
for t, n, (x, y) in G:
    if t.get('leisure') == 'playground' and t.get('access') not in ('private', 'no'):
        add_place('play', play_pts, x, y, heb(n) or 'גן שעשועים', '', 'o', 60)
for t, n, (x, y) in G:
    if t.get('leisure') in ('park', 'garden', 'dog_park') and (heb(n) or t['leisure'] != 'garden') and t.get('access') not in ('private', 'no'):
        dog = t['leisure'] == 'dog_park'
        add_place('garden', g_pts, x, y, heb(n) or ('גינת כלבים' if dog else 'גינה ציבורית'), 'גינת כלבים' if dog else 'פארק' if n.startswith('פארק') else 'גינה ציבורית', 'o', 40)

# community centres: kivunim7.co.il (the city's company), at the municipality's points
CC = [(clean(r['Name']), P(r['lat'], r['lon'])) for r in rec('community-centers-br7')]
K = 'https://kivunim7.co.il/'
KA = 'https://www.kivunim7.co.il/activities/'
for n, a, ph, t, h, w in [
        ('מרכז קהילתי רמות', 'שד הערים התאומות 20', '08-6414444', '', 'א׳-ה׳ 09:00-14:00, 16:00-19:00', K + 'center/רמות/'),
        ('מרכז קהילתי נווה זאב', 'דב רונאל 6', '08-6226909', '', 'א׳, ב׳, ד׳, ה׳ 08:00-12:00, 15:00-19:00 | ג׳ 08:00-16:00', K + 'center/מרכז-קהילתי-נווה-זאב/'),
        ('מרכז קהילתי הפארק', 'נחל יהל 1', '08-6290084', '', '08:30-16:00', K + 'center/מרכז-קהילתי-הפארק/'),
        ('מרכז קהילתי כלניות', 'מארי קירי 16', '08-6226900', '', 'א׳-ה׳ 08:00-17:00', K + 'center/מרכז-קהילתי-כלניות/'),
        ('מרכז קהילתי י״א', 'נמיר מרדכי 11', '', '', '', KA), ('מרכז קהילתי מרגליות', 'ההגנה 10', '', '', '', KA), ('מרכז קהילתי נירים', 'סנהדרין 99', '', '', '', KA),
        ('מרכז קהילתי נעורים', 'אלכסנדר ינאי 12', '', '', '', KA), ('מרכז קהילתי נווה נוי', 'כרכום 85', '', '', '', KA), ('מרכז קהילתי נחל בקע', 'פרטוש עדן 29', '', '', '', KA),
        ('מרכז קהילתי פלח 5', 'שד הנשיא הרצוג חיים 2', '', '', '', KA), ('מתנ״ס ע״ש יורי שטרן', 'הצנחנים 57', '', '', '', KA), ('מתנ״ס קהילתי חרדי', 'אבוחצירא 3', '', '', '', KA),
        ('מתחם טאובל', 'ארלוזורוב 50', '08-6290069', 'מתחם ספורט וקהילה', '', KA), ('בית סמואל', 'חת"ם סופר 3', '', 'מוקד קהילתי', '', KA), ('מרכז הצעירים', 'הרצל 12', '', 'מרכז צעירים', '', KA),
        ('לונדע, מוזיאון הילדים', 'דוד הראובני 25', '', 'מוזיאון ילדים', '', KA),
        ('הספרייה העירונית', 'דרך המשחררים 12', '08-6277899', 'ספרייה, כולל אולם ילדים', '', 'https://www.facebook.com/sifriabeersheva/')]:
    st, hn = split_addr(a)
    g = geocode((FIX.get(st, st) + ' ' + hn).strip())
    pre = {'מרכז קהילתי רמות': 'מתנ"ס רמו', 'מרכז קהילתי נווה זאב': 'מתנ"ס נוו', 'מרכז קהילתי הפארק': 'מתנ"ס הפא', 'מרכז קהילתי כלניות': 'מתנ"ס כלנ', 'מרכז קהילתי י״א': "מתנ\"ס - י'", 'מרכז קהילתי נירים': 'מתנ"ס ניר', 'מרכז קהילתי נעורים': 'מתנ"ס נעו',
           'מרכז קהילתי נווה נוי': 'מתנ"ס נוו', 'מרכז קהילתי נחל בקע': 'מתנ"ס נחל', 'מרכז קהילתי פלח 5': 'מתנ"ס פלח', 'מתנ״ס קהילתי חרדי': 'מתנ"ס חרד', 'מתחם טאובל': 'מתנ"ס טאו', 'מרכז הצעירים': 'מרכז הצע'}.get(n)
    q = [p for m, p in CC if pre and m.startswith(pre)]
    if len(q) > 1:
        q = [q[1] if 'נוי' in n else q[0]]
    print('community', n, a, g, q and g and round(D(q[0], g)))
    ap = None
    if q:
        x, y = q[0]
    else:
        x, y, ap = g[0], g[1], g[2] or None
    x, y = spread(round(x), round(y))
    add({'c': 'comm', 'x': x, 'y': y, 'n': n, 'a': ((g[3] if g and a != 'אבוחצירא 3' else st) + ' ' + hn).strip(), 'ph': ph, 't': t or 'מרכז קהילתי', 'h': h, 'web': w, 'src': 'g', 'approx': ap})
# the other centres in the municipality's open data, and the early childhood centre
for n, pre, a, t in [('מרכז קהילתי בית פאני קפלן', 'מתנ"ס פאנ', 'קלאוזנר 15', 'מרכז קהילתי'), ('מתנ״ס לוין', 'מתנ"ס לוי', 'אליהו הנביא', 'מרכז קהילתי')]:
    x, y = next(p for m, p in CC if m.startswith(pre))
    add({'c': 'comm', 'x': x, 'y': y, 'n': n, 'a': a, 't': t, 'src': 'g'})
g = geocode('אליהו הנביא 5')
x, y = spread(round(g[0]), round(g[1]))
add({'c': 'comm', 'x': x, 'y': y, 'n': 'המרכז לגיל הרך, מרכז הורים וילדים', 'a': 'אליהו הנביא 5', 'ph': '08-6206301', 't': 'מרכז לגיל הרך. ההפניה דרך השירותים החברתיים', 'web': 'https://www.beer-sheva.muni.il/Residents/Education/KdamYesodi/GilRach/Pages/EarlyChildhoodCenter.aspx', 'src': 'g', 'approx': g[2] or None})
cc = [(p['x'], p['y']) for p in pts if p['c'] == 'comm']
for e in ov('poi.json'):
    t = e.get('tags') or {}
    n = clean(t.get('name:he') or t.get('name'))
    if t.get('amenity') in ('community_centre', 'library') and heb(n) and not re.search('אב"ג|הספרייה המרכזית|גאה|חוגים|חברתי|ליקויי|הספריה העירונית', n):
        c = e.get('center') or e
        x, y = P(c['lat'], c['lon'])
        if min(math.dist((x, y), q) for q in cc) > 120 and add({'c': 'comm', 'x': x, 'y': y, 'n': n, 't': 'מרכז קהילתי', 'src': 'o'}):
            print('community from OSM', n, hood(x, y))

# public shelters: the municipality's open data, number only
for r in sorted(rec('shelters-br7'), key=lambda r: clean(r['name'])):
    if r['lat']:
        x, y = spread(*P(r['lat'], r['lon']))
        add({'c': 'shelter', 'x': round(x), 'y': round(y), 'n': 'מקלט ' + clean(r['name']), 'a': near(x, y, 120), 't': 'מקלט ציבורי, לפי נתוני העירייה', 'src': 'g'})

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
