"""Build the Binyamina-Giv'at Ada data and walk blocks from raw sources.
Usage: python3 tools/binyamina_build.py RAW_DIR OUT_DIR   (needs pyproj)
Sources, collected on 31.12.2026:
- ganim.tsv: the council kindergarten list for 2026/27 (bin-ada.co.il, "חינוך הגיל הרך"): name, address, phone. Ages and the stream come
  from the council registration booklet for 2027/28 (uploads/n/1798127094.7990.pdf). Where the two give another address, the card says so.
- reg_only.tsv: kindergartens of the Education Ministry registry (data.gov.il, mosdot_edu) that the council list does not name.
- shelters.tsv: the public shelters on the council page /329/ (street and number). Shelters inside schools are not on the map.
- govmap.json: GovMap address search, [kind, text, lat, lon]. The two towns share street names, so a street is told apart by its
  longitude, and a Giv'at Ada street whose name also exists in Binyamina is written "<name> (גבעת עדה)".
- bnd.json (relation 1392847), hw.json, gr.json, poi.json, addr.json: Overpass (maps.mail.ru mirror), bbox 32.490,34.905,32.560,35.045.
- meonot.json (Education Ministry daycares, code 13524, manager names removed) and tipot.json (Health Ministry, stations around).
The municipal GIS (gis-net, y_baron) is not reachable from the cloud and was not used.
Names of staff and of daycare contact people are not in the files and must not be added.
Writes data.json and walk.json to OUT_DIR. The raw files are archived in the project files (נתונים)."""
import json, math, sys, re, collections, os, difflib
from pyproj import Transformer

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 32.5205, 34.9660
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


# ---------- boundary: OpenStreetMap relation, its ways joined into one ring ----------
B = next(e for e in ov('bnd.json') if e['id'] == 1392847)
segs = [[(p['lat'], p['lon']) for p in m['geometry']] for m in B['members'] if m['type'] == 'way' and m['role'] == 'outer']
ring = segs.pop(0)
while segs:
    k = next(i for i, g in enumerate(segs) if ring[-1] in (g[0], g[-1]))
    g = segs.pop(k)
    ring += (g if g[0] == ring[-1] else g[::-1])[1:]
assert ring[0] == ring[-1]
RING = [Pf(*p) for p in ring[:-1]]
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

G_LON = 34.97   # Binyamina is west of it, Giv'at Ada east
town_of = lambda lon: 'G' if lon > G_LON else 'B'
GMAP = json.load(open(os.path.join(RAW, 'govmap.json'), encoding='utf-8'))
TAIL = re.compile(r"\s*(?:בנימינה|בינימינה|גבעת[\s-]*עדה|BINYAMINA.*|ג[-.\s]*עדה|[\s*-])+$")
PT = {}
for k, t, la, lo in GMAP:
    if k in ('poi', 'institutes'):
        PT.setdefault(TAIL.sub('', t), []).append((la, lo))

# ---------- neighbourhoods: GovMap ----------
hoods = []
for k, t, la, lo in GMAP:
    if k == 'neighborhood':
        n = re.sub(r'\s*\((?:בנימינה|גבעת ה?עדה)\)', '', TAIL.sub('', re.sub(r'\) .*$', ')', t)))
        n = {'המושבה': 'המושבה, גבעת עדה' if lo > G_LON else 'המושבה, בנימינה', 'יעקב': 'גבעת יעקב', 'כרמי': 'כרמי בנימינה', 'גני': 'גני בנימינה',
             'נחלת': 'נחלת בנימינה', 'הרחבה': 'ההרחבה, גבעת עדה'}.get(n, n)
        x, y = P(la, lo)
        if inside(x, y) and all(h[1:] != [x, y] for h in hoods):
            hoods.append([n, x, y])
print('hoods', [h[0] for h in hoods])

# ---------- street names ----------
niqqud = lambda t: re.sub('[\u0591-\u05c7]', '', t)
FIX = {'גבורים': 'הגיבורים', 'אכר': 'האיכר', 'איכר': 'האיכר', 'המעין': 'המעיין', 'המרוה': 'המרווה', 'הככר': 'הכיכר', 'הרדוף': 'ההרדוף', 'ההרדופים': 'ההרדוף', 'הריאשונים': 'הראשונים',
       'נילי': 'דרך ניל"י', 'ניל"י': 'דרך ניל"י', 'פיק"א': 'דרך פיק"א', 'רקפת ג"ע': 'הרקפת', 'העצמאות': 'דרך העצמאות', 'עצמאות': 'דרך העצמאות', 'המסילה': 'דרך המסילה',
       'הדס': 'ההדס', 'הגנה': 'ההגנה', 'גדנע': 'הגדנ"ע', 'גדנ"ע': 'הגדנ"ע', 'חי': 'ח"י', 'חלב': 'שביל החלב', 'קרן-היסוד': 'קרן היסוד', 'חרות': 'החרות', 'הבורג\'': 'הבורג', 'הבורג׳': 'הבורג', 'גבעת הפועל': '',
       'שיבולת': 'השיבולת', 'התאנה (גבעת עדה)': 'עץ התאנה', 'המיסדים': 'המייסדים', 'סיגלית': 'הסיגלית', 'סגלית': 'הסיגלית', 'ימי': ''}
NOT_ST = re.compile(r'\d|כביש|צומת|נתיב|מחלף')
skey = lambda n: re.sub('^ה', '', n.replace('"', '').replace("'", '').replace('-', ' '))


def street_name(t):
    t = niqqud(clean(t)).replace("''", '"').replace('״', '"').replace('׳', "'")
    return FIX.get(t, t)


# canonical spelling of every street in each town: the spelling with ה when both exist
RAWA = collections.defaultdict(dict)
for k, t, la, lo in GMAP:
    m = re.match(r'^(.*?)\s+(\d+)\s*([א-ת]?)(?=\s|$)', t) if k == 'address' else None
    x, y = P(la, lo)
    if m and (inside(x, y) or dist_to_boundary(x, y) < 60):
        st = street_name(TAIL.sub('', m.group(1)))
        if st:
            RAWA[town_of(lo), st].setdefault(m.group(2) + m.group(3), (x, y))
CANON = {}
for t, st in RAWA:
    c = CANON.get((t, skey(st)))
    if c is None or (st[0] == 'ה' and c[0] != 'ה'):
        CANON[t, skey(st)] = st
BOTH = {k for t, k in CANON if t == 'B'}
label = lambda t, n: n + ' (גבעת עדה)' if t == 'G' and skey(n) in BOTH else n


def canon(t, n):
    return label(t, CANON.get((t, skey(n)), n))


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
        nm = street_name(tg.get('name:he') or tg.get('name') or '')
        if nm and re.search('[\u0590-\u05ff]', nm) and not re.search(r'\d', nm):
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


# ---------- address index: GovMap house numbers, OpenStreetMap for the rest ----------
def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


addr = collections.defaultdict(dict)
streets = {}
for (t, st), v in RAWA.items():
    for h, q in v.items():
        addr[canon(t, st)].setdefault(h, q)
GN_ = sum(len(v) for v in addr.values())
osm_new = collections.Counter()
for e in ov('addr.json'):
    t = e.get('tags') or {}
    st, hn = clean(t.get('addr:street')), clean(t.get('addr:housenumber')).split('-')[0].replace(' ', '')
    c = e.get('center') or ({'lat': e['lat'], 'lon': e['lon']} if 'lat' in e else None)
    if not st or not c or not re.fullmatch(r'\d+[א-ת]?', hn) or not re.search('[א-ת]', st):
        continue
    x, y = P(c['lat'], c['lon'])
    n = canon(town_of(c['lon']), street_name(st))
    if n and inside(x, y) and hn not in addr.get(n, {}):
        near = [math.dist(q, (x, y)) for q in addr.get(n, {}).values()]
        if not near or min(near) < 150:
            addr[n][hn] = (x, y); osm_new[n] += 1
print('GovMap numbers', GN_, 'from OSM', sum(osm_new.values()), dict(osm_new))
have = {(t, skey(n)) for t, n in RAWA}
for k, t, la, lo in GMAP:
    if k == 'street':
        n, x, y = street_name(TAIL.sub('', t)), *P(la, lo)
        if n and re.search('[א-ת]', n) and 'בנימינה' not in n and (town_of(lo), skey(n)) not in have and inside(x, y):
            have.add((town_of(lo), skey(n))); streets[label(town_of(lo), n)] = [x, y]
for e in O['hw']:
    nm = street_name(e['tg'].get('name:he') or e['tg'].get('name'))
    if not nm or NOT_ST.search(nm) or not re.search('[א-ת]', nm) or len(e['g']) < 2 or e['tg'].get('highway') not in RC or RC[e['tg']['highway']] < 2:
        continue
    q = e['g'][len(e['g']) // 2]
    t, (x, y) = town_of(q[1]), P(*q)
    if (t, skey(nm)) not in have and inside(x, y):
        have.add((t, skey(nm))); streets[label(t, nm)] = [x, y]
streets = {k: v for k, v in streets.items() if k not in addr}
print('streets without numbers', list(streets))
addr_out = {st: [[h, x, y] for h, (x, y) in sorted(v.items(), key=lambda kv: numkey(kv[0]))] for st, v in addr.items() if v}


def geocode(a, town):
    """(x, y, approx, street) or None. approx 2 = nearby house number, 3 = street midpoint."""
    m = re.match(r'^(.*?)\s+(\d+)\s*([א-ת]?)$', clean(a))
    st, hn = (m.group(1), m.group(2) + m.group(3)) if m else (clean(a), '')
    s2 = canon(town, street_name(st))
    if s2 not in addr:
        s2 = next((s for s in (canon(town, street_name(re.sub('^סמטת ', '', st))),) if s in addr or s in streets), s2)
    if s2 in addr:
        v = addr[s2]
        b = re.sub('[א-ת]$', '', hn)
        for h in (hn, b, b + 'א', b + 'ב'):
            if h and h in v:
                return v[h] + (0, s2)
        nums = [(numkey(h)[0], h) for h in v]
        if hn:
            n = numkey(hn)[0]
            t = min([t for t in nums if t[0] % 2 == n % 2] or nums, key=lambda t: abs(t[0] - n))
            return v[t[1]] + (2 if abs(t[0] - n) <= 6 else 3, s2)
        return v[sorted(nums)[len(nums) // 2][1]] + (3, s2)
    if s2 in streets:
        return tuple(streets[s2]) + (3, s2)
    print('NOT FOUND', a, town, s2)
    return None


full = lambda a, town: a + (', גבעת עדה' if town == 'G' else ', בנימינה') if a else ''
# ---------- points ----------
pts = []


def add(p):
    x, y = p['x'], p['y']
    if not p.get('noLoc') and not p.get('out') and not inside(x, y):
        print('outside, dropped:', p['c'], p['n'], p.get('a'))
        return False
    p['city'] = 'r'
    if not p.get('noLoc') and not p.get('out'):
        p['hood'] = 'גבעת עדה' if x > (G_LON - LON0) * CO else 'בנימינה'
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


# kindergartens: the council list. The point is GovMap's point of the same kindergarten when it is near the address
TO84 = Transformer.from_crs(2039, 4326, always_xy=True)
ITM = lambda x, y: P(*TO84.transform(float(x), float(y))[::-1])
for line in open(os.path.join(RAW, 'ganim.tsv'), encoding='utf-8'):
    line = line.rstrip('\n')
    if not line or line.startswith('#'):
        continue
    n, a, town, ph, ages, stream, sp, sem, gp, note = line.split('|')
    g = geocode(a, town)
    x, y, apx = g[0], g[1], g[2] or None
    if gp:
        q = P(*PT[gp][0])
        d = math.dist(q, (x, y))
        print('gan', n, a, 'address approx', apx, 'GovMap point at', round(d), 'm')
        if d < (250 if apx else 120):
            (x, y), apx = q, None
    else:
        print('gan', n, a, 'by address', g)
    x, y = spread(x, y)
    meg = ('חינוך מיוחד, ' if sp else '') + stream
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + n, 'a': full(a, town), 'meg': '. '.join(t for t in (meg, note) if t), 'age': ages, 'ph': ph,
         'num': sem, 'src': 'g', 'sp': 1 if sp else None, 'approx': apx})
for line in open(os.path.join(RAW, 'reg_only.tsv'), encoding='utf-8'):
    line = line.rstrip('\n')
    if not line or line.startswith('#'):
        continue
    n, sem, meg, ix, iy, a, ph, apx = line.split('|')
    x, y = spread(*ITM(ix, iy))
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + n, 'a': full(a, 'B'), 'meg': meg, 'ph': ph, 'num': sem, 'src': 'e2', 'approx': int(apx) if apx else None})

# daycares: Education Ministry (code 13524)
M = json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8'))
DN = {'50435': 'מעון נורית, נעמ״ת', '50427': 'מעון דרור, נעמ״ת', '94797': 'משפחה במרכז'}
DA = {'50435': 'שכונת גבעת חן 9'}
DG = {'50435': (P(*PT['גן ילדים נעמת'][0]), None)}   # GovMap has this daycare; the ministry address is the neighbourhood name
DT = {'50427': 'G'}   # היסמין 47: the council booklet writes that it is in Giv'at Ada
for m in sorted(M, key=lambda m: m['semeL_MISGERET_IRGUNIT']):
    sem = str(m['semeL_MISGERET_IRGUNIT'])
    a = DA.get(sem) or (street_name(m['rechoV_MISGERET']) + ' ' + str(m['mispaR_BAIT'] or '')).strip()
    town = DT.get(sem, 'B')
    if sem in DG:
        (x, y), apx = DG[sem]
    else:
        g = geocode(a, town)
        x, y, apx = g[0], g[1], g[2] or None
    x, y = spread(x, y)
    p = {'c': 'daycare', 'x': x, 'y': y, 'n': DN.get(sem) or clean(m['sheM_MISGERET_IRGUNIT']).strip(' -'), 'a': full(a, town), 'st': clean(m['teuR_STATUS_RISHUY']),
         'ph': phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON'])) if m.get('telephonE_MAON') else '', 'own': clean(m['sheM_BAALUT']),
         'sem': sem, 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e', 'approx': apx}
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if 'צו הפסקה' in (m.get('teuR_SHLAV_TIPUL') or ''):
        p['warn'] = 1
    print('daycare', p['n'], p['a'], apx)
    add(p)

# tipat halav: Health Ministry. Stations up to 1.5 km outside the boundary are shown too (out:1, oc)
DAYS = 'אבגדהוש'
T = json.load(open(os.path.join(RAW, 'tipot.json'), encoding='utf-8'))
T = T if isinstance(T, list) else next(v for v in T.values() if isinstance(v, list))
for t in T:
    if not t.get('yCordinate') or not t.get('xCordinate') or t.get('close'):
        continue
    x, y = P(t['yCordinate'], t['xCordinate'])
    cn = clean(t['cityName'])
    ins = inside(x, y)
    if not ins and dist_to_boundary(x, y) > 1500:
        continue
    hrs = []
    for o in t.get('openingTimes') or []:
        iv = ', '.join(w['intervalOfTime'] for w in o.get('workingHours') or [] if w.get('intervalOfTime'))
        if iv and 1 <= o['dayNumber'] <= 7:
            hrs.append(DAYS[o['dayNumber'] - 1] + ' ' + iv)
    ad = (clean(t['streetName']) + ' ' + clean(str(t.get('buildingNum') or ''))).strip()
    if clean(t.get('addressComments')):
        ad += ', ' + clean(t['addressComments'])
    ad = re.sub(r'^שד(?= )', 'שדרות', re.sub(r'^(שד הדקלים) צור יגאל$', r'\1', ad.strip(' ,'))).replace('כוכב יאיר - צור יגאל - ', '')
    p = {'c': 'tipa', 'x': x, 'y': y, 'n': clean(t['stationName']), 'a': ad,
         'own': clean(t['ownerShip']), 'ph': clean(t.get('phone1')), 'st': clean(t.get('status')), 'h': ' | '.join(hrs), 'src': 'm'}
    if t['code'] == '5120000090':   # the remark of the ministry's own station finder
        assert 'אור עקיבא' in t['remarks']
        p['st'] = 'פעיל. לפי הערה של משרד הבריאות, מ־1.2.2022 תחנת בנימינה מקבלת באור עקיבא, הכרמל 10. התקשרו לפני שמגיעים'
    if any(q['c'] == 'tipa' and q['n'] == p['n'] and math.dist((q['x'], q['y']), (x, y)) < 30 for q in pts):
        continue
    if not ins:
        p['out'] = 1; p['oc'] = cn
        pts.append({**{k: v for k, v in p.items() if v not in (None, '')}, 'city': 'r'})
    elif not inside(x, y):
        pts.append({**{k: v for k, v in p.items() if v not in (None, '')}, 'city': 'r'})
    else:
        add(p)

# playgrounds: OpenStreetMap, then GovMap for the rest. chk: an OpenStreetMap playground that GovMap also has
def ctr(e):
    c = e if 'lat' in e else e.get('center')
    return P(c['lat'], c['lon']) if c else None


POI = [(e.get('tags') or {}, ctr(e)) for e in ov('poi.json') if ctr(e)]
GPLAY = [P(*q) for n in ('מגרש משחקים', 'גן משחקים') for q in PT.get(n, [])]
GPARK = [P(*q) for q in PT.get('גן ציבורי', [])]
play_pts = []


def add_play(x, y, n, src, gap, chk=None):
    if inside(x, y) and all(math.dist((x, y), q) >= gap for q in play_pts):
        if add({'c': 'play', 'x': x, 'y': y, 'n': n or 'גן שעשועים', 'src': src, 'chk': chk}):
            play_pts.append((x, y))


for t, (x, y) in POI:
    if t.get('leisure') == 'playground' and t.get('access') not in ('private', 'no'):
        nm = niqqud(clean(t.get('name:he') or t.get('name')))
        add_play(x, y, nm if re.search('[א-ת]', nm) else '', 'o', 25, 1 if any(math.dist((x, y), q) < 40 for q in GPLAY) else None)
for q in GPLAY:
    add_play(*q, '', 'v', 60)

# gardens: OpenStreetMap parks, then GovMap for the rest
g_pts = []


def add_garden(x, y, n, t, src, gap, chk=None):
    if inside(x, y) and all(math.dist((x, y), q) >= gap for q in g_pts):
        if add({'c': 'garden', 'x': x, 'y': y, 'n': n, 't': t, 'src': src, 'chk': chk}):
            g_pts.append((x, y))


for t, (x, y) in sorted((q for q in POI if q[0].get('leisure') in ('park', 'garden', 'dog_park')), key=lambda q: not q[0].get('name')):
    nm = niqqud(clean(t.get('name:he') or t.get('name')))
    if (t['leisure'] == 'garden' and not nm) or t.get('access') in ('private', 'no'):
        continue
    dog = t['leisure'] == 'dog_park'
    nm = nm if re.search('[א-ת]', nm) and nm != 'גן שעשועים' else 'גינת כלבים' if dog else 'גינה ציבורית'
    add_garden(x, y, nm, 'גינת כלבים' if dog else 'טיילת' if nm.startswith('טיילת') else 'פארק' if nm.startswith('פארק') else 'גינה ציבורית', 'o', 40,
               1 if any(math.dist((x, y), q) < 40 for q in GPARK) else None)
for q in GPARK:
    add_garden(*q, 'גינה ציבורית', 'גינה ציבורית', 'v', 60)

# community: hours and phones from the council site (31.12.2026), points from GovMap
for n, a, ph, t, h, gp, src in [
        ('מתנ"ס בנימינה-גבעת עדה', 'בנימינה', '04-6288391', 'מתנ"ס: חוגים, צהרונים ופעילות לילדים', '', 'מתנ"ס', 'g'),
        ('ספריית בנימינה', 'בנימינה', '04-6380061', 'ספרייה', 'א׳, ה׳ 08:30-12:30, 15:30-18:30 | ג׳, ד׳ 08:30-18:30 | ו׳ 08:30-12:00', 'ספריה ע"ש ארון ולאה טיכו', 'g'),
        ('ספריית גבעת עדה', 'בית הראשונים, גבעת עדה', '04-6288058', 'ספרייה', 'א׳ 12:30-18:00 | ג׳ 09:00-18:00 | ה׳ 09:00-14:00, 16:00-18:00 | ו׳ 08:30-12:30', 'ספרייה ציבורית בית הראשונים', 'g'),
        ('מרכז פיס קהילתי, גבעת עדה', 'גבעת עדה', '', 'מרכז קהילתי', '', 'מרכז פיס קהילתי', 'v')]:
    x, y = spread(*P(*PT[gp][0]))
    add({'c': 'comm', 'x': x, 'y': y, 'n': n, 'a': a, 'ph': ph, 't': t, 'h': h, 'src': src})

# shelters: the council list. A GovMap or OpenStreetMap shelter near the address gives the exact point
SH = [P(*q) for n in PT if n.startswith('מקלט') for q in PT[n]] + [xy for t, xy in POI if t.get('amenity') == 'shelter' and t.get('shelter_type') not in ('public_transport', 'picnic_shelter', 'gazebo')]
used = []
for line in open(os.path.join(RAW, 'shelters.tsv'), encoding='utf-8'):
    line = line.rstrip('\n')
    if not line or line.startswith('#'):
        continue
    town, a = line.split('|')
    g = geocode(a, town)
    x, y, apx = g[0], g[1], g[2] or None
    c = sorted((round(math.dist(q, (x, y))), q) for q in SH if q not in used)[:1]
    if c and c[0][0] < (120 if apx else 70):
        x, y = c[0][1]; apx = None; used += [q for q in SH if math.dist(q, (x, y)) < 20]
    print('shelter', a, town, 'approx', g[2], 'nearest mapped', c[0][0] if c else '', '->', apx)
    add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מקלט ציבורי', 'a': full(a, town), 't': 'מקלט ציבורי', 'src': 'g', 'approx': apx})
print('mapped shelters not matched', [q for q in SH if q not in used and inside(*q)])

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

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
print('addresses', len(addr_out), sum(map(len, addr_out.values())), 'streets', len(streets))
