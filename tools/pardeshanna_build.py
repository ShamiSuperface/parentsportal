"""Build the Pardes Hanna-Karkur data and walk blocks from raw sources.
Usage: python3 tools/pardeshanna_build.py RAW_DIR OUT_DIR   (needs pyproj)
Sources, collected on 31.12.2026:
- mosdot.json: the Education Ministry registry of institutions (data.gov.il, resource 2055063b-93e8-4d6a-b2c5-c253d18c0cf6,
  code 7800). It is the kindergarten list: stream, special education, institution number. Ages, addresses and phones come from ganim.json.
- govmap.json: GovMap address search: house numbers, neighbourhoods, kindergarten points, playgrounds.
- shelters.json: the council's shelter map (Google My Maps, linked from www.pardes-hanna-karkur.muni.il/shelters/).
- meonot.json (Education Ministry daycares, code 78006) and tipot.json (Health Ministry stations).
- hw.json, gr.json, poi.json, boundary.json: OpenStreetMap (Overpass).
- ganim.json: the council's kindergarten booklet for 2026-27, a scanned PDF linked from its registration page (typed by hand from the scan:
  stream, name, phone, address, ages; 79 rows, one for each official kindergarten in the registry). The council site blocks the cloud,
  so the booklet was read in Chrome. It has no staff names.
Staff names are not in the files and must not be added.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib
from pyproj import Transformer

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 32.4735, 34.9760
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


# ---------- boundary: OpenStreetMap, relation 1392849 ----------
load = lambda f: json.load(open(os.path.join(RAW, f), encoding='utf-8'))
RING = [Pf(a, b) for a, b in max(load('boundary.json'), key=len)]
if RING[0] == RING[-1]:
    RING.pop()
BR = [RING]
inside = lambda x, y: pip(x, y, RING)
bx = [p[0] for p in RING]; by = [p[1] for p in RING]
BB = (min(bx) - 1300, min(by) - 1300, max(bx) + 1300, max(by) + 1300)
inbb = lambda x, y: BB[0] <= x <= BB[2] and BB[1] <= y <= BB[3]


def dist_to_boundary(x, y):
    best = 1e18
    for (x1, y1), (x2, y2) in zip(RING, RING[1:] + RING[:1]):
        vx, vy = x2 - x1, y2 - y1
        l2 = vx * vx + vy * vy or 1
        t = max(0, min(1, ((x - x1) * vx + (y - y1) * vy) / l2))
        best = min(best, math.hypot(x - x1 - t * vx, y - y1 - t * vy))
    return best


boundary = [enc(dp(RING + [RING[0]], 1.0)[:-1])]

# ---------- neighbourhoods: GovMap points ----------
TAIL = r'\s*פרדס חנה-כרכור\s*$'
GM = list(load('govmap.json').values())
for v in GM:
    v['n'] = re.sub(TAIL, '', clean(v['t']))
    v['xy'] = P(v['lat'], v['lon'])
POI_EL = ov('poi.json')


def ctr(e):
    if 'lat' in e:
        return P(e['lat'], e['lon'])
    c = e.get('center')
    return P(c['lat'], c['lon']) if c else None


hoods = [[v['n'], *v['xy']] for v in GM if v['k'] == 'neighborhood' and v['n'] and inside(*v['xy'])]
hood_at = lambda x, y: ''   # points only, no polygons: a place is not assigned to a neighbourhood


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


def wnorm(w):
    w = w.replace('"', '').replace("'", '')
    return w[1:] if len(w) > 3 and w[0] == 'ה' else w


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'הרב', 'דרך', 'משעול', 'כיכר'}


def key(s):
    ws = [w for w in re.split(r'[\s\-]+', clean(s).replace('״', '"').replace('׳', "'")) if w]
    return ' '.join(sorted(wnorm(w) for w in ws if w.replace("'", '') not in STOP)) or s


addr = collections.defaultdict(dict)
streets = {}
for v in GM:
    if v['k'] != 'address':
        continue
    m = re.match(r'^(.*?)\s+(\d+)\s*([א-ת]?)$', v['n'])
    if m and re.search('[א-ת]{2}', m.group(1)) and (inside(*v['xy']) or dist_to_boundary(*v['xy']) < 60):
        addr[m.group(1)].setdefault(m.group(2) + m.group(3), v['xy'])
# GovMap keeps some streets under two spellings: the one with more numbers is kept
byk = collections.defaultdict(list)
for st in addr:
    byk[key(st)].append(st)
FIX = {}
for k, v in byk.items():
    v.sort(key=lambda s: -len(addr[s]))
    for o in v[1:]:
        print('same street:', o, len(addr[o]), '->', v[0], len(addr[v[0]]))
        FIX[o] = v[0]
        for h, q in addr.pop(o).items():
            addr[v[0]].setdefault(h, q)
AK0 = {key(k) for k in addr}
for v in GM:
    if v['k'] == 'street' and v['n'] not in addr and key(v['n']) not in AK0 and re.search('[א-ת]{2}', v['n']) and not re.fullmatch(r"(רח\S*\s*)?[\d/א-ת]{1,3}", v['n']) and inside(*v['xy']):
        streets.setdefault(v['n'], list(v['xy']))
for e in O['hw']:
    nm = clean(e['tg'].get('name:he') or e['tg'].get('name'))
    if not nm or not re.search('[א-ת]{2}', nm) or nm in addr or nm in streets or len(e['g']) < 2 or key(nm) in AK0 or key(nm) in {key(k) for k in streets}:
        continue
    x, y = P(*e['g'][len(e['g']) // 2])
    if inside(x, y):
        streets[nm] = [x, y]
AK = [key(k) for k in addr]
drop = [(k, difflib.get_close_matches(key(k), AK, n=1, cutoff=0.88)) for k in streets]
drop = {k: m for k, m in drop if m}
print('street spellings dropped:', drop)
print('streets without numbers:', [k for k in streets if k not in drop])
streets = {k: v for k, v in streets.items() if k not in drop}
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


DN = {'50773': 'מעון ולדנברג, הפרדס', '52027': 'מעון נטע', '54320': 'מעון נוגה', '51052': 'מעון נווה פרדסים', '67744': 'מעון פרדס חנה', '86124': 'מעון רימון', '12007': 'אצלנו בחצר', '90787': 'הבית של יעלי'}
# ---------- points ----------
pts = []


def add(p):
    x, y = p['x'], p['y']
    if not p.get('noLoc') and not p.get('out') and not inside(x, y):
        if p['c'] not in ('play', 'garden'):
            print('outside, dropped:', p['c'], p['n'], p.get('a'))
        return False
    p['city'] = 'r'
    if not p.get('noLoc'):
        p['hood'] = hood_at(x, y)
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



def near_addr(x, y, lim=70):
    """The registry has no addresses: the nearest house number is shown as "near"."""
    d, st, h = min((math.dist((x, y), q), st, h) for st, v in addr.items() for h, q in v.items())
    return f'סמוך ל{st} {h}' if d <= lim else ''


# kindergartens: the ministry registry, at the GovMap point of the same name when it is near the registry point
TO84 = Transformer.from_crs(2039, 4326, always_xy=True)


def gn(s):
    s = re.sub(r'["\'׳״]', '', clean(s))
    s = re.sub(r'^גן ילדים\s*-?\s*', '', s)
    s = re.sub(r'^גן ', '', s)
    s = re.sub(r'^ה(?=ברוש|דקל|פרחים)', '', s)
    return {'שיבולים': 'שיבולים', 'ציפורן': 'צפורן', 'איקליפטוס': 'אקליפטוס-שבולים', 'דובדובן': 'דובדבן', 'יקינתון': 'יקינטון', 'מירב': 'מרב'}.get(s, s)


GP = collections.defaultdict(list)
for v in GM:
    if v['k'] in ('poi', 'institutes') and v['n'].startswith('גן ילדים') and v['xy'] not in GP[gn(v['n'])]:
        GP[gn(v['n'])].append(v['xy'])
# The council booklet: ages, address, phone, and the kindergarten's special character
BK = {}
for st, n, ph, a, ages in load('ganim.json'):
    m = re.match(r"^(.*?)(?: \((.*)\))?$", n)
    lo, hi = int(ages[0]), int(ages[-1])
    BK[gn(m.group(1))] = {'st': st, 'n': m.group(1), 'x': m.group(2), 'ph': phone(ph if ph[0] == '0' else '04' + ph), 'a': a, 'age': ','.join(map(str, range(lo, hi + 1)))}
BKN = {'סיגלית- חבד': 'סיגלית', 'אקליפטוס-שבולים': 'אקליפטוס', 'סיתוונית': 'סיתונית'}
# street names of the booklet that GovMap writes in another way
GST = {'נגה': 'נוגה', 'יובל/ניר': 'ניר', 'אחדות א': 'אחדות', 'אחדות ב': 'אחדות', 'קק"ל': 'קרן קיימת', 'סמטת פדויים': 'פדויים', 'גלעין': 'הגלעין'}
# the GovMap point of these is not near the booklet's address (Rotem alley 9), and the two disagree with each other: the street is used
GST_ONLY = {'אפרסק', 'פרחים'}
used_bk = set()


def place(b, q, how, apx, gps):
    """The point of a kindergarten that is in the booklet. A GovMap point of the same name stays, unless the registry point is all there is
    or the two are in different parts of town; then the address decides."""
    st, hn = split_addr(b['a'])
    g = geocode((GST.get(st, st) + ' ' + hn))
    if b['n'] in GST_ONLY:
        return g[:2], 'street', 3
    if how == 'govmap' or (how == 'registry' and not apx and math.dist(q, g[:2]) < 400):
        return q, how, apx
    near = [p for p in gps if math.dist(p, g[:2]) < 160]
    if near:
        return min(near, key=lambda p: math.dist(p, g[:2])), 'govmap by address', None
    if g[2] < 3:
        return g[:2], 'address', g[2] or None
    return (q, how, 3) if math.dist(q, g[:2]) < 250 else (g[:2], 'street', 3)


gan_how, used_gp, gan_log = collections.Counter(), set(), []
for r in sorted(load('mosdot.json'), key=lambda r: r['SHEM_MOSAD']):
    if r['TEUR_TAT_SUG_MISGERET'] != 'גן ילדים':
        continue
    nm = clean(r['SHEM_MOSAD']); k = gn(nm)
    nm = {'סיגלית- חבד': 'סיגלית, חב״ד', 'פרדס חנה נטע 5': 'פרדס חנה, נטע 5', 'אקליפטוס-שבולים': 'אקליפטוס שבולים'}.get(nm, nm)
    lon, lat = TO84.transform(float(r['X']), float(r['Y']))
    x, y = P(lat, lon)
    c = sorted((math.dist(q, (x, y)), q) for q in GP.get(k, []))
    how, apx = 'registry', 3 if r['RAMAT_DIYUK_MIKUM'] == 'בינונית' or 'חסר' in r['TEUR_SIBAT_STATUS'] else 2
    if c and c[0][0] < (900 if apx == 3 else 450):
        (x, y), how, apx = c[0][1], 'govmap', None
    elif 'גבוהה מאוד' == r['RAMAT_DIYUK_MIKUM']:
        apx = None if not c else 3
    if c:
        used_gp.add(k)
    b = BK.get(gn(BKN.get(nm.replace(', חב״ד', '- חבד').replace('אקליפטוס שבולים', 'אקליפטוס-שבולים'), nm))) if 'שאיננו' not in r['TEUR_MAMAD'] else None
    if b:
        used_bk.add(gn(b['n']))
        assert ('מיוחד' == r['TEUR_SUG_CHINUCH']) == (b['st'] == 'ח') or print('special education differs:', nm, b['st'], r['TEUR_SUG_CHINUCH']) is None
        assert b['st'] == 'ח' or ('דתי' in r['TEUR_PIKOH1']) == (b['st'] == 'ד') or print('stream differs:', nm, b['st'], r['TEUR_PIKOH1']) is None
        (x, y), how, apx = place(b, (x, y), how, apx, GP.get(k, []))
        nm = b['n']
    gan_how[how, apx] += 1
    gan_log.append((nm, how, apx, round(c[0][0]) if c else None))
    x, y = spread(x, y)
    sp = r['TEUR_SUG_CHINUCH'] == 'מיוחד'
    add({'c': 'gan', 'x': x, 'y': y, 'n': nm if nm.startswith('גן ') else 'גן ' + nm, 'a': re.sub(r'(?<=אחדות [אב]) ', '׳ ', b['a']) if b else near_addr(x, y) if not apx else '',
         'age': b and b['age'], 'ph': b and b['ph'],
         'meg': ('חינוך מיוחד, ' if sp else '') + r['TEUR_PIKOH1'] + (', ' + b['x'] if b and b['x'] else '') + ('. מוכר שאינו רשמי' if 'שאיננו' in r['TEUR_MAMAD'] else ''),
         'num': str(r['SEMEL_MOSAD']), 'src': 'e2', 'sp': 1 if sp else None, 'approx': apx})
assert used_bk == set(BK), set(BK) - used_bk
print('GovMap kindergartens the registry does not have (not shown):', {k: v for k, v in GP.items() if k not in used_gp})

# daycares: Education Ministry (code 78006), by address
# When the house number is not in GovMap, the point is the ministry registry's
REGP = {str(r['SEMEL_MOSAD']): (P(*TO84.transform(float(r['X']), float(r['Y']))[::-1]),
                                None if r['RAMAT_DIYUK_MIKUM'] == 'גבוהה מאוד' else 2 if 'הקרוב' in r['TEUR_SIBAT_STATUS'] else 3)
        for r in load('mosdot.json') if r['TEUR_TAT_SUG_MISGERET'] == 'מעון יום'}
dc_approx, dc_far = [], []
for m in sorted(load('meonot.json'), key=lambda m: m['semeL_MISGERET_IRGUNIT']):
    sem = str(m['semeL_MISGERET_IRGUNIT'])
    a = (clean(m['rechoV_MISGERET']) + ' ' + str(m['mispaR_BAIT'] or '')).strip()
    g = geocode(a)
    if sem in REGP:
        q, ax = REGP[sem]
        if g and not g[2] and math.dist(q, g[:2]) > 200:
            dc_far.append((sem, a, round(math.dist(q, g[:2]))))
        if not g or g[2]:
            g = (*q, ax or 0, 'registry')
    if not g:
        print('NO POINT', sem, m['sheM_MISGERET_IRGUNIT'], a); continue
    p = {'c': 'daycare', 'n': DN.get(sem) or clean(m['sheM_MISGERET_IRGUNIT']), 'a': a, 'st': clean(m['teuR_STATUS_RISHUY']),
         'ph': phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON'])) if m.get('telephonE_MAON') else '', 'own': clean(m['sheM_BAALUT']),
         'sem': sem, 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e', 'approx': g[2] or None}
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if 'צו הפסקה' in (m.get('teuR_SHLAV_TIPUL') or ''):
        p['warn'] = 1
    if g[2]:
        dc_approx.append((p['n'], a, g[2], g[3]))
    p['x'], p['y'] = spread(g[0], g[1])
    add(p)

# tipat halav: Health Ministry, and stations of nearby towns up to 1.5 km (out:1, oc)
DAYS = 'אבגדהוש'
for t in load('tipot.json'):
    if t.get('close'):
        continue
    x, y = P(t['yCordinate'], t['xCordinate'])
    ins = inside(x, y)
    if not ins and dist_to_boundary(x, y) > 1500:
        continue
    hrs = []
    for o in t.get('openingTimes') or []:
        iv = ', '.join(w['intervalOfTime'] for w in o.get('workingHours') or [] if w.get('intervalOfTime'))
        if iv and 1 <= o['dayNumber'] <= 7:
            hrs.append(DAYS[o['dayNumber'] - 1] + ' ' + iv)
    ad = (clean(t['streetName']).strip(' ,') + ' ' + clean(str(t.get('buildingNum') or ''))).strip()
    print('tipa', t['stationName'], ad, '|', t.get('addressComments'), 'inside' if ins else t['cityName'], (x, y), 'by address', geocode(ad) if ins else '')
    p = {'c': 'tipa', 'x': x, 'y': y, 'n': clean(t['stationName']), 'a': ad, 'own': clean(t['ownerShip']), 'ph': clean(t.get('phone1')),
         'st': clean(t.get('status')), 'h': ' | '.join(hrs), 'src': 'm'}
    if ins:
        add(p)
    else:
        pts.append({**{k: v for k, v in {**p, 'out': 1, 'oc': clean(t['cityName'])}.items() if v not in (None, '')}, 'city': 'r'})

# playgrounds: GovMap ("מגרש משחקים"), then OpenStreetMap
play_pts, g_pts = [], []


def add_place(c, lst, x, y, n, t, src, gap):
    if any(math.dist((x, y), q) < gap for q in lst):
        return
    if add({'c': c, 'x': round(x), 'y': round(y), 'n': n, 't': t, 'src': src}):
        lst.append((x, y))


EL = [(e.get('tags') or {}, ctr(e)) for e in POI_EL if ctr(e)]
OPLAY = [(clean(t.get('name:he') or t.get('name')), q) for t, q in EL if t.get('leisure') == 'playground']
for v in GM:
    if v['n'] == 'מגרש משחקים':
        nm = next((n for n, q in OPLAY if n and math.dist(q, v['xy']) < 40), '')
        add_place('play', play_pts, *v['xy'], nm or 'גן שעשועים', '', 'v', 50)
for n, q in OPLAY:
    add_place('play', play_pts, *q, n or 'גן שעשועים', '', 'o', 50)

# gardens: named first; dog parks and community gardens; then unnamed parks and GovMap gardens
for t, (x, y) in sorted([q for q in EL if q[0].get('leisure') in ('park', 'garden', 'dog_park')], key=lambda q: not q[0].get('name')):
    nm = clean(t.get('name:he') or t.get('name'))
    if 'Bar Garden' in nm or t['leisure'] == 'garden' and not nm:
        continue   # Bar Garden is a business
    dog = t['leisure'] == 'dog_park'
    com = 'קהילתי' in nm
    add_place('garden', g_pts, x, y, nm if re.search('[א-ת]', nm) else 'גינת כלבים' if dog else 'גינה ציבורית',
              'גינת כלבים' if dog else 'גינה קהילתית' if com else 'גינה ציבורית', 'o', 15 if dog or com else 40)
for v in GM:
    if v['n'] in ('גן ציבורי', 'פארק זוהר', 'גן - הגיבורים'):
        add_place('garden', g_pts, *v['xy'], 'גינה ציבורית' if v['n'] == 'גן ציבורי' else v['n'].replace('גן - ', 'גן '), 'גינה ציבורית', 'v', 60)


# community: the council site (libraries, early childhood centre), points from GovMap
def gmp(n):
    return next(v['xy'] for v in GM if v['n'] == n and v['k'] in ('poi', 'institutes'))


LIB = 'ספרייה, עם שעות סיפור לילדים'
for n, a, ph, t, h, src, xy in [
        ('המרכז לגיל הרך', 'ההדרים 106', '04-6371153', 'מרכז לגיל הרך: מפגשי הורים וילדים, הרצאות וטיפולים בהתפתחות הילד', 'א׳-ה׳ 08:00-16:00, ב׳-ד׳ עד 18:00', 'g', None),
        ('הספרייה המרכזית, במבנה המתנ"ס', 'הבוטנים 54', '04-8833565', LIB, 'ספריית ילדים: א׳, ג׳, ה׳ 14:00-18:45, ב׳, ד׳ 09:00-14:00', 'g', None),
        ('ספריית נווה פרדסים', 'העסיס 1', '04-8833565', LIB, 'א׳, ג׳, ה׳ 13:30-18:45, ב׳ 09:00-14:00, ו׳ 08:00-12:00', 'g', None),
        ('ספריית כרכור', 'המייסדים 67', '04-8833565', LIB, 'א׳, ג׳, ה׳ 13:30-18:45, ו׳ 08:30-12:30', 'g', None),
        ('מרכז קהילתי אור', '', '', 'מרכז קהילתי', '', 'v', gmp('מרכז קהילתי - אור')),
        ('מרכז קהילתי צמרת', '', '', 'מרכז קהילתי', '', 'v', gmp('מרכז קהילתי - צמרת')),
        ('מרכז קהילתי פיס', '', '', 'מרכז קהילתי', '', 'v', gmp('מרכז קהילתי פיס')),
        ('מרכז להתפתחות הילד', '', '', 'מרכז להתפתחות הילד', '', 'v', gmp('מרכז להתפתחות הילד'))]:
    g = xy or geocode(a)
    print('comm', n, a, g)
    x, y = spread(g[0], g[1])
    add({'c': 'comm', 'x': x, 'y': y, 'n': n, 'a': a, 'ph': ph, 't': t, 'h': h, 'src': src, 'approx': None if xy else g[2] or None})

# shelters: the council map. Types are from the council's list (62 numbered rows, the same order as the map)
UP = {1, 2, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 26, 28, 32, 33, 35, 38, 40, 42, 43, 46, 47, 49, 50, 52, 55, 56, 57, 58, 59, 60, 61}
SCH = {'מתנ"ס': 'הבוטנים', 'שדות': 'הנחלה 34', 'ביה"ס ממלכתי כרכור': 'המייסדים 73', 'ביה"ס מורשה': 'שבזי 17', 'בי"ס אלונים': 'דרך הבנים', 'ביה"ס ישורון': 'הבוטנים 72', 'מרחבים': 'פדויים 3',
       'נועם': 'גאולה 10', 'ביה"ס ע"ש רבין': 'ברקת 9', 'אורט חקלאי': 'דרך פיק"א', 'ביה"ס שבילים': 'החורש 36', 'מעיינות': 'צליל 8', 'רימון יסודי': 'היוגב 1', 'שרת': 'גאולה 10'}
ACC = {'שדות', 'ביה"ס ע"ש רבין', 'מעיינות'}
i = 0
for fo, n, d, la, lo in load('shelters.json'):
    x, y = spread(*P(la, lo))
    if fo == 'רשימת מקלטים':
        i += 1
        a = d if len(d) > len(n) else n
        for u, w in (("רח' ", ''), ("סמ' ", 'סמטת '), ("שד' ", 'שדרות '), ("שכו' ", 'שכונת '), (r"ב?בית מס' ", 'בית '), ("מס' ", ''), (r'\.$', ''), (r'\((כניסה [^)]*)\)', r', \1'), (' ,', ',')):
            a = re.sub(u, w, a)
        a = {41: 'הקנאים, ליד רחוב הנחל, צמוד לגן לילך', 51: 'שבזי, בית ספר מורשה', 52: 'דרך הבנים פינת הנדיב, שער אחורי בשביל התלמיד, בית ספר אלונים',
             3: 'יחזקאל 5, בין מבנים 86-87, שכונת הדר/גאולה', 23: 'שב"ל 10, רחוב אחווה, כ־30 מ׳ מבית 550', 19: 'שב"ל 6, רחוב התקומה, צמוד לבית 575', 40: 'שלום, בין בית 10 לבית 14',
             46: 'ההגנה, בין בית 27 לבית 29', 56: 'דביר, מול בתים 1-2. אפשר להיכנס גם מסמטת פדויים, ליד בית ספר מרחבים'}.get(i, a)
        add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מקלט ' + str(i), 'a': a.strip(), 'lv': 'מעל הקרקע' if i in UP else 'תת קרקעי', 't': 'מקלט ציבורי', 'src': 'g'})
    else:
        e = clean(re.sub('[\u200e\u200f]', '', d.split('תיאור:')[-1])) if 'תיאור:' in d else ''
        nm = n.replace('ביה"ס', 'בית ספר').replace('בי"ס', 'בית ספר')
        nm = nm if nm.startswith(('בית', 'מתנ')) else ('' if n == 'אורט חקלאי' else 'בית ספר ') + nm
        add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מקלט ב' + nm.replace('בית ספר', 'בית הספר', 1), 'a': SCH[n] + (', ' + e if e else ''), 't': 'מקלט במוסד חינוך, פתוח לציבור לפי המועצה' + ('. נגיש' if n in ACC else ''), 'src': 'g'})
assert i == 62


# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('gans', dict(gan_how), [q for q in gan_log if q[2] or q[1] == 'registry' or (q[3] or 0) > 250])
print('daycares approx', dc_approx, 'address vs registry', dc_far)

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
        'pts': pts, 'zones': [], 'labels': labels}
os.makedirs(OUT, exist_ok=True)
json.dump(data, open(os.path.join(OUT, 'data.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
json.dump({'j': j, 'e': e_out}, open(os.path.join(OUT, 'walk.json'), 'w'), separators=(',', ':'))
c = collections.Counter(p['c'] for p in pts)
print('points', dict(c))
print('by src', dict(collections.Counter((p['c'], p['src']) for p in pts)))
print('roads', len(roads), 'green', len(green), 'labels', len(labels))
print('walk nodes', len(keep), 'of', len(JX), 'edges', len(e_out))
print('sizes', len(json.dumps(data, ensure_ascii=False, separators=(',', ':'))), len(json.dumps({'j': j, 'e': e_out}, separators=(',', ':'))))
