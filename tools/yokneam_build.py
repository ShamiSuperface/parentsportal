"""Build the Yokneam Illit data and walk blocks from raw sources.
Usage: python3 tools/yokneam_build.py RAW_DIR OUT_DIR   (needs pyproj)
Sources, collected on 1.1.2027:
- ganim.txt: the municipal booklet "kindergartens by registration area" for the school year 2027-28 (area, name, address, stream, ages, ministry code
  matched from the registry). The booklet also names the teachers: never copy them.
- shelters.txt: the municipal list of public shelters 2026, placed by the municipal map (v5.gis-net.co.il/v5/Yokneam).
- hoods.txt: neighbourhood polygons of the same map. Both sites were read in a browser (www.yoqneam.org.il is closed to the cloud).
- reg.json: Education Ministry registry (data.gov.il, mosdot_edu). meonot.json: Education Ministry daycares, code 2402 (2410 is the moshava next door).
- tipot_all.json: Health Ministry stations.
- govmap.json: GovMap address search (it spells the city with an extra vav). hw.json, gr.json, ring.json: OpenStreetMap.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib
from pyproj import Transformer

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 32.6490, 35.0950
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


rows = lambda name: [ln.rstrip('\n').split('|') for ln in open(os.path.join(RAW, name), encoding='utf-8') if ln.strip()]


# ---------- boundary: OpenStreetMap relation 1391621 ----------
def join_ring(rel):
    segs = [[(p['lat'], p['lon']) for p in m['geometry']] for m in rel['members'] if m['type'] == 'way' and m['role'] == 'outer']
    rings = []
    while segs:
        r = segs.pop(0)
        while r[0] != r[-1]:
            for i, g in enumerate(segs):
                if g[0] == r[-1]:
                    r += segs.pop(i)[1:]; break
                if g[-1] == r[-1]:
                    r += segs.pop(i)[::-1][1:]; break
            else:
                raise SystemExit('open boundary ring')
        rings.append(r[:-1])
    return rings


BR = [[Pf(a, b) for a, b in r] for r in join_ring(json.load(open(os.path.join(RAW, 'ring.json'), encoding='utf-8')))]
BR.sort(key=len, reverse=True)
inside = lambda x, y: any(pip(x, y, r) for r in BR)
bx = [p[0] for p in BR[0]]; by = [p[1] for p in BR[0]]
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


boundary = [enc(dp(r + [r[0]], 1.0)[:-1]) for r in BR]

# ---------- neighbourhoods: municipal polygons ----------
GM = list(json.load(open(os.path.join(RAW, 'govmap.json'), encoding='utf-8')).values())
for v in GM:
    v['n'] = re.sub(r'\s*יו?קנעם[ -]עילית\s*$', '', clean(v['t']))
POI_EL = ov('gr.json')


def ctr(e):
    if 'lat' in e:
        return P(e['lat'], e['lon'])
    g = e.get('geometry')
    return P(sum(p['lat'] for p in g) / len(g), sum(p['lon'] for p in g) / len(g)) if g else None


def centroid(r):
    a = cx = cy = 0
    for (x1, y1), (x2, y2) in zip(r, r[1:] + r[:1]):
        w = x1 * y2 - x2 * y1
        a += w; cx += (x1 + x2) * w; cy += (y1 + y2) * w
    return (cx / (3 * a), cy / (3 * a)) if abs(a) > 1e-6 else r[0]


HP, hoods = [], []
for n, ring in rows('hoods.txt'):
    r = [Pf(32.6 + int(b) / 1e5, 35 + int(a) / 1e5) for a, b in (p.split(',') for p in ring.split())]
    HP.append((n, r))
    x, y = centroid(r)
    hoods.append([n, round(x), round(y)])


def hood_at(x, y):
    return next((n for n, r in HP if pip(x, y, r)), '')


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

NOT_ST = set()
labels_src = [q for q in labels_src if q[0] not in NOT_ST]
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


# ---------- address index: GovMap ----------
def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


# one spelling for each street
SAME = """שדרות יצחק רבין=יצחק רבין=שדרות רבין"""
FIX = {b: g.split('=')[0] for g in re.split(r'[|\n]', SAME) for b in g.split('=')[1:]}


def wnorm(w):
    w = w.replace('"', '').replace("'", '')
    return w[1:] if len(w) > 3 and w[0] == 'ה' else w


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'הרב', 'דרך', 'משעול', 'כיכר', 'סמטת'}


def key(s):
    ws = [w for w in re.split(r'[\s\-]+', clean(s).replace('״', '"').replace('׳', "'")) if w]
    return ' '.join(sorted(wnorm(w) for w in ws if w.replace("'", '') not in STOP)) or s


addr = collections.defaultdict(dict)
streets = {}
for v in GM:
    if v['k'] != 'address':
        continue
    m = re.match(r'^(.*?)\s+(\d+)\s*([א-ת]?)$', v['n'])
    if not m or not re.search('[א-ת]{2}', m.group(1)):
        continue
    x, y = P(v['lat'], v['lon'])
    st = FIX.get(m.group(1), m.group(1)); h = m.group(2) + m.group(3)
    if not inside(x, y):
        continue
    if h in addr[st] and math.dist(addr[st][h], (x, y)) > 60:
        print('two points for one address', st, h, round(math.dist(addr[st][h], (x, y))))
    addr[st].setdefault(h, (x, y))
addr = {k: v for k, v in addr.items() if v}
AKS = {key(k) for k in addr}
for e in O['hw']:
    nm = clean(e['tg'].get('name:he') or e['tg'].get('name'))
    nm = FIX.get(nm, nm)
    if nm in NOT_ST:
        continue
    if not nm or not re.search('[א-ת]', nm) or nm in addr or nm in streets or len(e['g']) < 2 or key(nm) in AKS:
        continue
    q = [Pf(a, b) for a, b in e['g']]
    x, y = q[len(q) // 2]
    if inside(x, y):
        streets[nm] = [round(x), round(y)]
drop = [k for k in streets if difflib.get_close_matches(key(k), list(AKS), n=1, cutoff=0.86)]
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


TO84 = Transformer.from_crs(2039, 4326, always_xy=True)
ITM = lambda x, y: P(*TO84.transform(x, y)[::-1])
REG = [r for r in json.load(open(os.path.join(RAW, 'reg.json'), encoding='utf-8'))['result']['records'] if r['ISV_SHEM_ISHUV'] == 'יקנעם עילית']
RK = {str(r['SEMEL_MOSAD']): r for r in REG if r['TEUR_TAT_SUG_MISGERET'] == 'גן ילדים'}

# kindergartens: the municipal booklet. Placed by address; GovMap's own kindergarten point where it is the same building
AREA = {'1': '1, שכונה ותיקה', '2': '2, מרכז היישוב', '3': '3, גבעת יערה', '4': '4, גבעת אלונים', '5': '5, גבעה ירוקה', '6': '6, שער הגיא'}
MEG = {'m': 'ממלכתי', 'd': 'ממלכתי דתי', 'h': 'ממלכתי חרדי (חב"ד)'}
AT = {'מרגנית 10': (32.65943, 35.10988), 'האלונים 15': (32.65017, 35.09876), 'ירדן 51': (32.64313, 35.08695), 'ירדן 64': (32.64293, 35.08637), 'יער אודם 17': (32.63734, 35.08900),
      'חרמון 89': (32.63725, 35.09029), 'חורשת טל 1': (32.63655, 35.08541), 'שדרות רבין 13': (32.64061, 35.08858), 'התבור 57': (32.64391, 35.09536),
      'גלבוע 12': (32.64534, 35.09885), 'עמק השלום 94': (32.64501, 35.10061), 'אקליפטוס 7': (32.63753, 35.08163), 'הגיא 53': (32.63985, 35.08092), 'הגיא 36': (32.64124, 35.08144)}
seen = set()
GX = collections.defaultdict(list)
for ar, n, a, m, age, sem in rows('ganim.txt'):
    r = RK.get(sem); seen.add(sem)
    assert r or not sem, (n, sem)
    q = ITM(r['X'], r['Y']) if r else None
    g = geocode(a)
    xy = P(*AT[a]) if a in AT else g[:2]
    print('gan', n, a, 'to registry point', q and round(math.dist(xy, q)), 'to address', g and (round(math.dist(xy, g[:2])), g[2:]), 'hood', hood_at(*xy))
    GX[ar].append(xy)
    x, y = spread(round(xy[0]), round(xy[1]))
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + n, 'a': a, 'age': age, 'meg': MEG[m], 'num': sem, 'src': 'g', 'zn': AREA[ar], 'approx': None if a in AT else g[2] or None})
# special education and one more: only in the ministry registry. Addresses: the ministry's institution cards (2023), by code
RA = {'187336': ('צאלים 53', (32.64984, 35.09575)), '508572': ('צאלים 53', (32.64984, 35.09575)), '236711': ('האלונים 15', (32.65017, 35.09876)), '248898': ('האלונים 15', (32.65017, 35.09876)),
      '465989': ('סביון 1', (32.64927, 35.09211)), '575126': ('סביון 1', (32.64927, 35.09211)), '619361': ('דליות 15', None), '634360': ('חרמון 56', None),
      '665406': ('', (32.64390, 35.09537)), '778290': ('', None), '546531': ('הנוריות 15', None)}
for sem, r in RK.items():
    if sem in seen or sem in ('628495', '623884'):   # the two Chabad ones are in the booklet
        continue
    a, at = RA[sem]; q = ITM(r['X'], r['Y'])
    g = geocode(a) if a else None
    xy = P(*at) if at else g[:2] if g and g[2] in (0, 2) else q
    print('registry only', sem, r['SHEM_MOSAD'], a, 'to registry point', round(math.dist(q, xy)), 'to address', g and (round(math.dist(xy, g[:2])), g[2:]), 'hood', hood_at(*xy))
    sp = r['TEUR_SUG_CHINUCH'] == 'מיוחד'
    x, y = spread(round(xy[0]), round(xy[1]))
    nm = re.sub(r'^(גן )?(מיוחד |טיפולי )?', '', clean(r['SHEM_MOSAD'])).replace('02 -', '')
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + nm, 'a': a, 'meg': ('חינוך מיוחד, ' if sp else '') + r['TEUR_PIKOH1'], 'num': sem, 'src': 'e2', 'sp': 1 if sp else None,
         'approx': None if at and a else 2 if g and g[2] in (0, 2) else 3})

DN = {'50419': 'מעון נעמ"ת אלונים', '53744': 'מעון ויצו יקנעם', '10489': 'מעון חב"ד', '37317': 'מעון ארגמן', '68155': 'מעון ניצנים', '68221': 'מעון עמק השלום', '68684': 'מעון שער הגיא'}
# daycares: Education Ministry (code 2402), placed by address, else by the ministry registry point
M = [m for m in json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8'))['list'] if m['codE_YISHUV_MISGERET'] == 2402]
RD = {str(r['SEMEL_MOSAD']): ITM(r['X'], r['Y']) for r in REG if r['TEUR_TAT_SUG_MISGERET'] == 'מעון יום'}
print('registry daycares that the supervised list does not have:', sorted(set(RD) - {str(m['semeL_MISGERET_IRGUNIT']) for m in M}))
for m in sorted(M, key=lambda m: m['semeL_MISGERET_IRGUNIT']):
    sem = str(m['semeL_MISGERET_IRGUNIT'])
    st = clean(m['rechoV_MISGERET'])
    a = (FIX.get(st, st) + ' ' + str(m['mispaR_BAIT'] or '')).strip()
    g = geocode(a); q = RD.get(sem)
    print('daycare', sem, clean(m['sheM_MISGERET_IRGUNIT']), '|', clean(m['sheM_BAALUT']), '|', a, g, 'registry point', round(math.dist(q, g[:2])) if q and g else q)
    if q and (not g or g[2] == 3):
        g = q + (2, '')
    p = {'c': 'daycare', 'n': DN.get(sem) or clean(m['sheM_MISGERET_IRGUNIT']), 'a': a, 'st': clean(m['teuR_STATUS_RISHUY']),
         'ph': phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON'])) if m.get('telephonE_MAON') else '', 'own': clean(m['sheM_BAALUT']),
         'sem': sem, 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e', 'approx': g[2] or None}
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if 'צו הפסקה' in (m.get('teuR_SHLAV_TIPUL') or ''):
        p['warn'] = 1
    p['x'], p['y'] = spread(g[0], g[1])
    add(p)

# tipat halav: Health Ministry. Stations of nearby towns, up to 1.5 km, are shown too (out:1, oc)
DAYS = 'אבגדהוש'
T = json.load(open(os.path.join(RAW, 'tipot_all.json'), encoding='utf-8'))
T = T if isinstance(T, list) else next(v for v in T.values() if isinstance(v, list))
for t in T:
    if not t.get('yCordinate') or not t.get('xCordinate') or t.get('close') or clean(t.get('status')) == 'סגור':
        continue
    x, y = P(t['yCordinate'], t['xCordinate'])
    if inside(x, y):
        g = geocode(t['streetName'] + ' ' + str(t['buildingNum']))
        print('tipa', t['streetName'], t['buildingNum'], (t['yCordinate'], t['xCordinate']), 'point to address', g and (round(math.dist((x, y), g[:2])), g[2:]))
        if g and g[2] == 0:   # the exact house number is known: better than the ministry point, which is rounded
            x, y = g[:2]
    cn = clean(t['cityName'])
    ins = inside(x, y)
    if not ins and dist_to_boundary(x, y) > 1500:
        continue
    hrs = []
    for o in t.get('openingTimes') or []:
        iv = ', '.join(w['intervalOfTime'] for w in o.get('workingHours') or [] if w.get('intervalOfTime'))
        if iv and 1 <= o['dayNumber'] <= 7:
            hrs.append(DAYS[o['dayNumber'] - 1] + ' ' + iv)
    sn = re.sub(r'^שד ', 'שדרות ', clean(t['streetName']).strip(' ,'))
    ad = (sn + ' ' + clean(str(t.get('buildingNum') or ''))).strip()
    if clean(t.get('addressComments')):
        ad += ', ' + clean(t['addressComments'])
    ad = ad.strip(' ,')
    p = {'c': 'tipa', 'x': x, 'y': y, 'n': clean(t['stationName']) + {'שדרות יצחק רבין 9': ', מכבי', 'ההרדופים 20': ', לאומית'}.get(ad, ''), 'a': ad,
         'own': clean(t['ownerShip']), 'ph': clean(t.get('phone1')), 'st': clean(t.get('status')), 'h': ' | '.join(hrs), 'src': 'm'}
    if any(q['c'] == 'tipa' and q['n'] == p['n'] and math.dist((q['x'], q['y']), (x, y)) < 30 for q in pts):
        continue
    if not ins:
        p['out'] = 1; p['oc'] = cn
        pts.append({**{k: v for k, v in p.items() if v not in (None, '')}, 'city': 'r'})
    elif not inside(x, y):
        pts.append({**{k: v for k, v in p.items() if v not in (None, '')}, 'city': 'r'})
    else:
        add(p)

# playgrounds: GovMap (the municipality has no list of them), then OpenStreetMap
POI = [{'t': e.get('tags') or {}, 'xy': ctr(e)} for e in POI_EL if ctr(e)]
KG = [(p['x'], p['y']) for p in pts if p['c'] in ('gan', 'daycare')]
play_pts = []


def add_play(x, y, n, src, gap, **kw):
    if any(math.dist((x, y), q) < gap for q in play_pts) or any(math.dist((x, y), q) < 30 for q in KG):
        return
    if add({'c': 'play', 'x': round(x), 'y': round(y), 'n': n or 'גן שעשועים', 'src': src, **kw}):
        play_pts.append((x, y))


add_play(*P(32.64610, 35.09356), 'גן השעשועים בפארק סיטי', 'v', 1)
for v in GM:
    if v['n'] == 'מגרש משחקים':
        add_play(*P(v['lat'], v['lon']), '', 'v', 60)
for e in POI:
    if e['t'].get('leisure') == 'playground' and e['t'].get('access') not in ('private', 'no'):
        nm = clean(e['t'].get('name:he') or e['t'].get('name'))
        add_play(*e['xy'], nm if re.search('[א-ת]', nm) else '', 'o', 60)

# gardens: the parks page of the municipality, then OpenStreetMap (named first) and GovMap
g_pts = []


def add_garden(x, y, n, t, src, gap, **kw):
    if any(math.dist((x, y), q) < gap for q in g_pts):
        return
    if add({'c': 'garden', 'x': round(x), 'y': round(y), 'n': n, 't': t, 'src': src, **kw}):
        g_pts.append((x, y))


PW = 'https://www.yoqneam.org.il/%D7%A4%D7%90%D7%A8%D7%A7%D7%99%D7%9D-%D7%A2%D7%99%D7%A8%D7%95%D7%A0%D7%99%D7%99%D7%9D/'
PARKS = [
    ('פארק נחל קרת', (32.65159, 35.10587), 'פארק עם בריכות נוי', '', 'חורף (עד 1.4.2027): א׳-ה׳ 09:00-17:00 | ו׳ וערבי חג 09:00-13:00 | שבת 09:00-17:00 | קיץ: א׳-ה׳ 09:00-19:00 | ו׳ 10:00-16:00 | שבת 09:00-19:00'),
    ('פלא פארק', (32.64000, 35.07950), 'פארק', '', 'חורף (עד 1.4.2027): א׳-ה׳ 08:00-19:00 | ו׳ 08:00-15:00 | שבת 08:00-19:00 | קיץ: א׳-ה׳ 08:00-20:00 | ו׳ 08:00-18:00 | שבת 08:00-20:00'),
    ('פארק סיטי', (32.64610, 35.09356), 'פארק', '', ''),
    ('פארק גנדי', (32.65906, 35.10503), 'פארק', 'התמר', ''),
    ('פארק הבנים', (32.64418, 35.09138), 'פארק', 'שדרות רבין, ליד כיכר אלונים', ''),
    ('פארק רבין', (32.6496, 35.0989), 'פארק', 'הגישה מהאלונים, ליד בית ספר ארזים', '')]
for n, at, t, a, h in PARKS:
    add_garden(*P(*at), n, t, 'g', 1, a=a, h=h, web=PW)
SKIP = {'גן הבנים', 'פארק יצחק רבין', 'פארק גנדי', 'פארק נחל קרת'}   # in the municipal list above
raw_g = [(e['t'], e['xy']) for e in POI if e['t'].get('leisure') in ('park', 'garden', 'dog_park')]
for t, (x, y) in sorted(raw_g, key=lambda q: not q[0].get('name')):
    nm = clean(t.get('name:he') or t.get('name'))
    dog = t['leisure'] == 'dog_park'
    if nm in SKIP or 'Pele' in nm or t['leisure'] == 'garden' and not nm:
        continue
    nm = nm if re.search('[א-ת]', nm) else 'גינת כלבים' if dog else 'גינה ציבורית'
    add_garden(x, y, nm, 'גינת כלבים' if dog else 'פארק' if nm.startswith('פארק') else 'גינה ציבורית', 'o', 40)
for v in GM:
    if v['n'] in ('גן ציבורי', 'פארק ציבורי', 'פארק הנוריות'):
        add_garden(*P(v['lat'], v['lon']), v['n'] if 'נוריות' in v['n'] else 'גינה ציבורית', 'גינה ציבורית', 'v', 60)

# community
MT = 'https://www.matnas-y.co.il/'
W = 'https://www.yoqneam.org.il/'
COMM = [
    {'n': 'צעדים, המרכז העירוני לגיל הרך', 'at': (32.64527, 35.09868), 't': 'מרכז לגיל הרך, מלידה עד 6', 'a': 'גלבוע 12', 'ph': '04-6119355', 'src': 'g',
     'web': W + '%D7%A6%D7%A2%D7%93%D7%99%D7%9D-%D7%9E%D7%A8%D7%9B%D7%96-%D7%A2%D7%99%D7%A8%D7%95%D7%A0%D7%99-%D7%9C%D7%92%D7%99%D7%9C-%D7%94%D7%A8%D7%9A/',
     'chug': 'מפגשי אימהות ותינוקות עד 9 חודשים, עיסוי תינוקות, קליניקת הנקה, ריתמוזיקה מזחילה עד 3, גן עם אימא לגילי 1-4, מוזיקה, תנועה ואמנות תחושתית. ההרשמה מראש'},
    {'n': 'מתנ"ס אלונים', 'at': (32.64477, 35.09304), 't': 'מתנ"ס', 'a': 'האלונים 45', 'ph': '04-9893986', 'web': MT, 'src': 'g'},
    {'n': 'הספרייה העירונית', 'at': (32.64459, 35.09293), 't': 'ספרייה', 'a': 'האלונים 45', 'ph': '04-9935766', 'src': 'g', 'h': 'א׳-ד׳ 08:30-12:30, 15:00-18:45 | ה׳ 15:00-18:45'},
    {'n': 'מרכז קהילתי יפה נוף', 't': 'מרכז קהילתי', 'a': 'יפה נוף 12', 'web': MT, 'src': 'g'},
    {'n': 'בית הקהילה', 'at': (32.64801, 35.09571), 't': 'מרכז קהילתי', 'a': 'האלונים 33', 'web': MT, 'src': 'g'},
    {'n': 'היכל התרבות', 'at': (32.6518, 35.1032), 't': 'היכל תרבות, הצגות ואירועים', 'a': 'האלונים 11', 'ph': '04-9893401', 'web': MT, 'src': 'g'},
    {'n': 'היחידה להתפתחות הילד', 't': 'התפתחות הילד, מטעם המתנ"ס', 'a': 'היקינטון', 'ph': '04-9894228', 'web': MT, 'src': 'g'}]
for c in COMM:
    g = geocode(c['a'])
    xy = P(*c['at']) if c.get('at') else g[:2]
    print('comm', c['n'], 'to address', g and (round(math.dist(xy, g[:2])), g[2:]))
    x, y = spread(round(xy[0]), round(xy[1]))
    add({'c': 'comm', 'x': x, 'y': y, 'n': c['n'], 'a': c['a'], 'ph': c.get('ph', ''), 't': c['t'], 'h': c.get('h', ''), 'chug': c.get('chug', ''), 'web': c.get('web', ''), 'src': c['src'],
         'approx': None if c.get('at') else g[2] or None})

# shelters: the public list of 2026. The map also has shelters that the list leaves out (26, 38 and the city hall): not shown
for num, a, d, at in rows('shelters.txt'):
    xy = P(*map(float, at.split(',')[::-1])) if at else geocode(a)[:2]
    add({'c': 'shelter', 'x': round(xy[0]), 'y': round(xy[1]), 'n': 'מקלט ' + num, 'a': a, 't': 'מקלט ציבורי. ' + d, 'src': 'g', 'approx': None if at else geocode(a)[2] or None})

# registration areas: the booklet names them by neighbourhood only. Shown where the municipal map has a neighbourhood of that name,
# or where all five kindergartens of the area stand inside one neighbourhood polygon (5). Areas 1 and 2 have no clear polygon: not drawn
ZH = {'3': 'גבעת יערה', '4': 'גבעת אלונים', '5': 'גבעת הכלניות', '6': 'שער הגיא'}
zones = []
for k, h in ZH.items():
    ring = next(r for n, r in HP if n == h)
    zones.append({'n': 'אזור רישום ' + AREA[k], 'city': 'r', 'r': [enc(ring[:-1])]})
    print('zone', k, h, 'kindergartens inside', sum(pip(*q, ring) for q in GX[k]), 'of', len(GX[k]))

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('tipa', [(p['n'], p['a'], p.get('oc')) for p in pts if p['c'] == 'tipa'])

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
