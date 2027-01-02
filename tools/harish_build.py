"""Build the Harish data and walk blocks from raw sources.
Usage: python3 tools/harish_build.py RAW_DIR OUT_DIR   (needs pyproj)
Sources, collected on 1.1.2027:
- ganim.tsv: the municipal map of kindergarten compounds for 2026/27 (a PDF on harish.muni.il, read in a browser because the site is not
  open to the cloud server). It gives the address, stream and age group of each kindergarten, and wins over the other sources.
- registry.json: the Education Ministry registry (data.gov.il, mosdot_edu, code 1247): institution codes and points.
- gis/: the municipality's ArcGIS Online layers (services5.arcgis.com/4GxvX8zjsGgYi1FH): kindergarten compounds, house numbers,
  neighbourhoods, parks and playgrounds, protected spaces open to the public.
- meonot.json (Education Ministry daycares, code 12476, staff names removed) and tipot_all.json (Health Ministry stations).
- govmap.json: GovMap address search. hw.json, gr.json, bnd.json: OpenStreetMap, bbox 32.44,35.01,32.49,35.085. Boundary: relation 1398023.
Names and mobile numbers of staff are not in the files and must not be added.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib
from pyproj import Transformer

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 32.4625, 35.0485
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


BR = [[Pf(*p) for p in r[:-1]] for r in rings(next(e for e in ov('bnd.json') if e['id'] == 1398023))]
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
    v['n'] = re.sub(r'\s*חריש\s*$', '', clean(v['t']))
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
    return [(f['attributes'], f['geometry']) for f in json.load(open(os.path.join(RAW, 'gis', name + '_0.json'), encoding='utf-8'))['features']]


HN = {'חורש': 'החורש', 'פרחים': 'הפרחים', 'מעוף': 'מעו״ף'}
HR = [(HN.get(a['Neighborhood'], a['Neighborhood']), [[Pf(q[1], q[0]) for q in r] for r in g['rings']]) for a, g in gis('NeighborhoodForStoryMap')]
hoods = [[n] + [round(q) for q in centroid(max(rs, key=len)[:-1])] for n, rs in HR]


def hood(x, y):
    """The neighbourhood of a point, or the nearest one up to 120 m away (the areas leave out the roads and the edges)."""
    for n, rs in HR:
        if sum(pip(x, y, r) for r in rs) % 2:
            return n
    d, n = min((min(math.hypot(x - a[0] - t * (b[0] - a[0]), y - a[1] - t * (b[1] - a[1])) for r in rs for a, b in zip(r, r[1:]) for t in (0, .25, .5, .75, 1)), n) for n, rs in HR)
    return n if d < 120 else None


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
for a_, g_ in gis('AddressForOrto'):   # the municipality's own house numbers come first
    m = re.match(r'^(.*?)\s+(\d+)\s*([א-ת]?)$', clean(a_['AddressString2']))
    if m and re.search('[א-ת]{2}', m.group(1)) and 'ידוע' not in m.group(1):
        BY[m.group(1)].setdefault(m.group(2) + m.group(3), P(g_['y'], g_['x']))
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
par[root('יקינתון')] = root('יקינטון')
grp = collections.defaultdict(list)
for a in BY:
    grp[root(a)].append(a)
PREF = {'יקינטון'}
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
    if not nm or not re.search('[א-ת]', nm) or re.search('^(כביש|כיכר|כניסה|מתחם|שביל|טיילת|ואדי|דרך גבעת|דרך חיץ|מערת|ירידה)', nm) or nm in addr or nm in streets or len(e['g']) < 2 or key(nm) in {key(k) for k in addr}:
        continue
    q = [Pf(a, b) for a, b in e['g']]
    x, y = q[len(q) // 2]
    if inside(x, y):
        streets[nm] = [round(x), round(y)]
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

# kindergartens: the municipal map for 2026/27 (name, address, stream, age), and the ministry's registry for codes.
# The point is the municipality's point for the compound, and otherwise the address
CL = {clean(a['ClusterName']): P(g['y'], g['x']) for a, g in gis('KinderGardensView')}
MEG = {'ממ"ד': 'ממלכתי דתי', 'ממ"ד תורני': 'ממלכתי דתי, תורני', 'ממ"ד רבי חייא': 'ממלכתי דתי, מעיינות רבי חייא', 'ממ"ד חב"ד': 'ממלכתי דתי, חב״ד',
       'ממ"ד מונטסורי': 'ממלכתי דתי, מונטסורי', 'ממלכתי מונטסורי': 'ממלכתי, מונטסורי'}
AGE = {'ח': '5', 'ט': '3,4', 'טח': '3,4,5'}


def gname(n):
    n = re.sub(r'[\'"׳״]', '', clean(n).replace('_', ' '))
    return re.sub(r'\(.*', '', re.sub(r'^גן ', '', n)).strip().replace('אהל שרה', 'אוהל שרה')


# the same kindergarten under another name in the registry (טוהר ה is a typing slip for טוהר א: same code range, same stream)
ALIAS = {'מעיינות רבי חייא': 'גפן', 'גורן': 'גורן א', 'טוהר ה': 'טוהר א'}
RG = collections.defaultdict(list)
for sem, r in sorted(REGI.items()):
    if r['TEUR_TAT_SUG_MISGERET'] == 'גן ילדים':
        n = gname(r['SHEM_MOSAD'])
        RG[ALIAS.get(n, n)].append(sem)
taken = set()
for a, n, m, k in rows('ganim.tsv'):
    c = [x for x in RG.get(n, []) if 'מוכר' not in REGI[x]['TEUR_MAMAD'] and (REGI[x]['TEUR_SUG_CHINUCH'] == 'מיוחד') == (k == 'מ')]
    sem = c[0] if len(c) == 1 else None
    if not sem:
        print('not in the registry:', n, a, RG.get(n))
    else:
        taken.add(sem)
    r = REGI.get(sem)
    st = MEG.get(m, m) or (r and r['TEUR_PIKOH1']) or ''
    if r and m and not (r['TEUR_PIKOH1'] == st or st.startswith(r['TEUR_PIKOH1'] + ',')):
        print('stream differs:', n, m, r['TEUR_PIKOH1'])
    g = geocode(a)
    q = CL.get(a)
    if q and math.dist(q, g[:2]) > 60:
        print('compound far from its address', a, round(math.dist(q, g[:2])), g[2])
    if not q:
        print('compound not on the municipal point map', a, g)
    x, y = spread(*(q or g[:2]))
    add({'c': 'gan', 'x': round(x), 'y': round(y), 'n': 'גן ' + re.sub(r' ([אב])$', r' \1׳', n), 'a': a, 'num': sem, 'src': 'g', 'age': AGE.get(k), 'meg': ('חינוך מיוחד, ' if k == 'מ' else '') + st,
         'sp': 1 if k == 'מ' else None, 'approx': None if q else g[2] or None})
# kindergartens the registry has and the municipal map does not: recognized (not municipal) ones, and a few official ones
NOTE = ' (לא מופיע במפת הגנים של העירייה לתשפ״ז)'
for n, c in RG.items():
    for sem in c:
        if sem in taken:
            continue
        r = REGI[sem]
        x, y = ITM(r['X'], r['Y'])
        sp = r['TEUR_SUG_CHINUCH'] == 'מיוחד'
        off = 'מוכר' not in r['TEUR_MAMAD']
        nm = re.sub(r'\s*-?\s*חרי(ש)?(?=\s|$)', '', re.sub(r'^(גני|גן) פרח|^פרח', 'גני פרח', clean(r['SHEM_MOSAD']).replace('_', ' '))).replace(' - ', ', ').strip()
        nm = re.sub(r', חר$', '', nm)
        nm = nm if nm.startswith(('גן ', 'גני ')) else 'גן ' + nm
        print('registry only:', sem, r['SHEM_MOSAD'], '->', nm, r['TEUR_PIKOH1'], off, r['RAMAT_DIYUK_MIKUM'], round(x), round(y), inside(x, y))
        x, y = spread(round(x), round(y))
        add({'c': 'gan', 'x': x, 'y': y, 'n': re.sub(r' ([אב])$', r' \1׳', nm), 'num': sem, 'src': 'e2', 'sp': 1 if sp else None,
             'meg': ('חינוך מיוחד, ' if sp else '') + r['TEUR_PIKOH1'] + (NOTE if off else ', מוכר שאינו רשמי'), 'approx': None if r['RAMAT_DIYUK_MIKUM'] == 'גבוהה מאוד' else 3})

# daycares: Education Ministry (code 12476)
for m in sorted(json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8')), key=lambda m: str(m['semeL_MISGERET_IRGUNIT'])):
    sem = str(m['semeL_MISGERET_IRGUNIT'])
    st = re.sub(r'^(רח|רחוב)\s+', '', clean(m['rechoV_MISGERET'])).strip()
    a = (FIX.get(st, st) + ' ' + str(m['mispaR_BAIT'] or '')).strip()
    g = geocode(a)
    r = REGI.get(sem)
    q = ITM(r['X'], r['Y']) if r else None
    if g and q and math.dist(q, g[:2]) > 120:
        print('daycare: registry point far from the address', clean(m['sheM_MISGERET_IRGUNIT']), a, round(math.dist(q, g[:2])), r['RAMAT_DIYUK_MIKUM'])
    if not g:
        print('NO POINT', clean(m['sheM_MISGERET_IRGUNIT']), a); continue
    if g[2]:
        print('daycare approx', clean(m['sheM_MISGERET_IRGUNIT']), a, g[2])
    p = {'c': 'daycare', 'n': re.sub(r'\s*-\s*', ' - ', clean(m['sheM_MISGERET_IRGUNIT'])), 'a': a, 'sem': sem, 'src': 'e', 'approx': g[2] or None, 't': 'מעון יום בפיקוח משרד החינוך',
         'st': clean(m['teuR_STATUS_RISHUY']), 'own': clean(m['sheM_BAALUT']),
         'ph': phone(str(m.get('kidomeT_TELEPHONE') or '') + str(m['telephonE_MAON'] or '')), 'rec': 1 if m.get('semeL_MAON_KLKALA_MEHASAVA') else None,
         'warn': 1 if 'צו הפסקה' in (m.get('teuR_SHLAV_TIPUL') or '') else None}
    p['x'], p['y'] = spread(round(g[0]), round(g[1]))
    add(p)
print('registry daycares not in the ministry list', [(s, clean(r['SHEM_MOSAD'])) for s, r in REGI.items() if r['TEUR_TAT_SUG_MISGERET'] != 'גן ילדים' and not any(p.get('sem') == s for p in pts)])

# tipat halav: Health Ministry, at the address
DAYS = 'אבגדהוש'
for t in json.load(open(os.path.join(RAW, 'tipot_all.json'), encoding='utf-8')):
    town = t['cityName'] == 'חריש'
    ad = (clean(t['streetName']).strip(' ,') + ' ' + clean(str(t.get('buildingNum') or ''))).strip()
    if t.get('close') or not (town or t.get('yCordinate')):
        continue
    if town:
        g = geocode(ad)
        print('station', clean(t['stationName']), ad, g, t.get('yCordinate') and round(math.dist(g[:2], P(t['yCordinate'], t['xCordinate']))))
        x, y = spread(round(g[0]), round(g[1]))
    else:
        x, y = P(t['yCordinate'], t['xCordinate'])
        if dist_to_boundary(x, y) > 1200:
            continue
        print('station nearby', t['cityName'], clean(t['stationName']), round(dist_to_boundary(x, y)))
    hrs = []
    for o in t.get('openingTimes') or []:
        iv = ', '.join(w['intervalOfTime'] for w in o.get('workingHours') or [] if w.get('intervalOfTime'))
        if iv and 1 <= o['dayNumber'] <= 7:
            hrs.append(DAYS[o['dayNumber'] - 1] + ' ' + iv)
    p = {'c': 'tipa', 'x': round(x), 'y': round(y), 'n': clean(t['stationName']) + (', כללית' if clean(t['stationName']) == 'טיפת חלב חריש' else ''), 'a': ad, 'own': clean(t['ownerShip']), 'ph': clean(t.get('phone1')), 'st': clean(t.get('status')), 'h': ' | '.join(hrs), 'src': 'm'}
    if not town:
        p['out'] = 1; p['oc'] = clean(t['cityName'])
    add(p)

# playgrounds and gardens: the municipality's park areas, and then what OpenStreetMap and GovMap add outside them
PARK = []


def near_park(x, y, d):
    for r in PARK:
        if pip(x, y, r) or min(math.dist((x, y), q) for q in r) < d:
            return True
    return False


yes = lambda v: bool(clean(v)) and not clean(v).startswith(('לא', 'מתוכננת'))
for a, g in gis('ENG_ShatzpStatusPublicView'):
    rs = [[Pf(q[1], q[0]) for q in r[:-1]] for r in g['rings']]
    big = max(rs, key=len)
    PARK += rs
    x, y = centroid(big)
    if not pip(x, y, big):   # a curved strip: take its vertex nearest to the centre
        x, y = min(big, key=lambda q: math.dist(q, (x, y)))
    ss = [clean(a[k]).replace('_', ' ') for k in ('Street1', 'Street2', 'Street3', 'Street4') if clean(a.get(k))]
    ss = [s for i, s in enumerate(ss) if s not in ss[:i]]
    play = yes(a['Playground'])
    n = clean(a['ShatzpName']) or clean(a['TemporaryName'])
    n = {'וואדי צפוני': 'הוואדי הצפוני', 'העירוני': 'הפארק העירוני', 'הפרחים': 'פארק הפרחים', 'שקד': 'גן שקד', 'חדף': 'גן חדף', 'דולב': 'גן דולב', 'מרווה': 'גן מרווה'}.get(n, n)
    n = n or ('גן שעשועים' if play else 'גינה ציבורית') + (', ' + ss[0] if ss else '')
    f = []
    if play:
        f.append('מתקני שעשועים')
        if yes(a['IntegratedToddlerFacility']):
            f.append('מתקן לפעוטות')
        if yes(a['ExtremeIntegratedFacility']):
            f.append('מתקני אקסטרים')
    for k, t in (('Sandbox', 'ארגז חול'), ('WheelFacility', 'מתקן לגלגלים'), ('GymFacility', 'מתקני כושר'), ('lawn', 'מדשאה'), ('Shade', 'פרגולה'), ('DogPark', 'גינת כלבים'), ('CommunityPark', 'גינה קהילתית')):
        if yes(a[k]):
            f.append(t)
    acc = clean(a['Accessibility'])
    if 'כולל מתקן' in acc:
        f.append('מתקן משחק נגיש' if play else 'מתקן נגיש')
    add({'c': 'play' if play else 'garden', 'x': round(x), 'y': round(y), 'n': n, 'a': ', '.join(ss), 't': ', '.join(f) or ('' if play else 'גינה ציבורית'), 'acc': 1 if yes(acc) else None, 'src': 'g'})
play_pts = [(p['x'], p['y']) for p in pts if p['c'] == 'play']
g_pts = [(p['x'], p['y']) for p in pts if p['c'] == 'garden']


def add_place(c, lst, x, y, n, t, src, gap):
    if near_park(x, y, 20) or any(math.dist((x, y), q) < gap for q in lst):
        return
    if add({'c': c, 'x': round(x), 'y': round(y), 'n': n, 't': t, 'src': src}):
        lst.append((x, y)); print('outside the municipal parks:', c, src, n, round(x), round(y))


heb = lambda n: '' if 'משח' in re.sub('[\u0591-\u05c7]', '', n) or not re.search('[א-ת]', n) else n
G = [(t, clean(t.get('name:he') or t.get('name')), ctr(e)) for e in POI_EL for t in [e.get('tags') or {}] if ctr(e)]
G.sort(key=lambda q: not q[1])
for t, n, (x, y) in G:
    if t.get('leisure') == 'playground':
        add_place('play', play_pts, x, y, heb(n) or 'גן שעשועים', '', 'o', 12)
for v in GM:
    if v['k'] == 'poi' and v['n'] == 'מגרש משחקים':
        add_place('play', play_pts, *P(v['lat'], v['lon']), 'גן שעשועים', '', 'v', 60)
for t, n, (x, y) in G:
    if t.get('leisure') in ('park', 'garden', 'dog_park') and (heb(n) or t['leisure'] != 'garden'):
        dog = t['leisure'] == 'dog_park'
        add_place('garden', g_pts, x, y, heb(n) or ('גינת כלבים' if dog else 'גינה ציבורית'), 'גינת כלבים' if dog else 'פארק' if n.startswith('פארק') else 'גינה ציבורית', 'o', 40)

# community: the municipal site
WEB = 'https://harish.muni.il/'
for n, a, ph, t, h in [
        ('מרכז תרבות ופנאי שוהם', 'שוהם 73', '04-6186352', 'מרכז קהילתי: חוגים, תרבות ומרכז המוזיקה', 'קבלת קהל א׳-ד׳ 15:00-19:00 | מענה טלפוני א׳-ה׳ 10:30-13:00'),
        ('מרכז ספורט וקהילה בצוותא', 'הקהילה 9', '', 'מרכז קהילתי וספורט', ''),
        ('בית הקהילה', 'גפן 80', '', 'מרכז קהילתי ומרכז נוער', ''),
        ('הספרייה העירונית', 'לוטם 10', '*6719', 'ספרייה, קומה 2', 'א׳, ב׳, ה׳ 09:00-12:00 | א׳, ג׳, ד׳, ה׳ 16:00-18:45')]:
    g = geocode(a)
    print('community', n, a, g)
    x, y = spread(round(g[0]), round(g[1]))
    add({'c': 'comm', 'x': x, 'y': y, 'n': n, 'a': a, 'ph': ph, 't': t, 'h': h, 'web': WEB, 'src': 'g', 'approx': g[2] or None})

# protected spaces open to the public, from the municipality's map. The town has no list of public shelters.
# Places marked closed are left out. Names of private people are taken out of the shop names
PX = [(r'^.*(?=משרד תיווך)', ''), (r'^(פרו באדי) - .*', r'\1'), (r'^\S+ \S+ מספרה$', 'מספרה'), (r'^מספרה \S+ \+ ', 'מספרה ו'), (r'^(סוכנות ביטוח) \S+ (לשעבר)$', r'\1 \2')]
PN = [('ניסים סנטר זול (ממתקי ניסים)', 'ממתקי ניסים'), ('ניסים סנטר זול ממתקים', 'ממתקי ניסים'),
      ('ממד בתוך בניין מגורים משרת את החנויות הסמוכות לבניין המגורים (כניסה בקומת קרקע)', 'ממ״ד בבניין מגורים, כניסה בקומת קרקע'),
      ('קופ""ח', 'קופ״ח'), ('מבנה רב תכליתי - מרחב מוגן ליד', 'מבנה רב תכליתי'), ('מרום סנטר - מרכז מסחרי', 'מרום סנטר'), ('מרכז מסחרי מתחם מרום', 'מרום סנטר'), ('הדר קוסמטיקס', 'הדר קוסמטיק'),
      (' - השמאלית ביותר', ', השמאלית ביותר'), ('ביה"ס- ', 'בית הספר '), ('מתנ"ס', 'מתנ״ס'), ('עמר טקסטיל', 'חנות טקסטיל'), ('אשכול גנים - ', 'אשכול גנים '), ('מאפיית מזרחי תפעול', 'מאפייה'), ('מינימרקט מה שצריך', 'מינימרקט')]
done, closed = {}, []
for a, g in gis('MainStreetShelters_241222_view'):
    ad = clean(a['Address']).replace(' חריש', '').replace('התנופה', 'תנופה')
    n, o = clean(a['NameBusiness']), clean(a['OpenClosed'])
    for q, w in PX:
        n = re.sub(q, w, n)
    for q, w in PN:
        n = n.replace(q, w)
    hr = next((clean(v) for k, v in a.items() if 'שעות' in k and v), '')
    x, y = P(g['y'], g['x'])
    if o == 'סגור':
        closed.append((n, ad)); continue
    if (n, ad) in done and n:
        print('same place twice:', n, ad); continue
    done[(n, ad)] = 1
    q = geocode(ad) if re.search(r'\d', ad) else None
    if q and not q[2] and math.dist(q[:2], (x, y)) > 120:
        print('protected space far from its address, shown without it', n, ad, round(math.dist(q[:2], (x, y))))
        ad = ''
    x, y = spread(round(x), round(y))
    t = 'מרחב מוגן ציבורי, ' + ('פתוח תמיד' if 'תמיד' in o else f'פתוח רק כשהמבנה פתוח. שעות לפי מפת העירייה: {hr}' + (' (בהודעת העירייה ממרץ 2026: 08:00-16:00)' if '20:00' in hr else '') if hr else 'פתוח רק כשהעסק או המבנה פתוח')
    add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מרחב מוגן' + (', ' + n if n else ''), 'a': ad, 't': t, 'src': 'g'})
print('closed, not shown', closed)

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
