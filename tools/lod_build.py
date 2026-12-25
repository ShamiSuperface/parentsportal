"""Build the Lod data and walk blocks from raw sources.
Usage: python3 tools/lod_build.py RAW_DIR OUT_DIR
Sources, collected on 25.12.2026 (staff names in the raw pages are not used, and are removed from the project archive):
- muni_pages.json: text of the municipality's pages. Used here: 256 (kindergartens: name, address, phone; no ages),
  766 (playgrounds and fitness gardens), 304 (library), 293 (child development unit).
- mosdot.json: the Education Ministry's list of institutions, https://data.gov.il/dataset/school (kindergartens and
  daycares of Lod with stream, sector, special education and coordinates in the Israeli grid).
- mass_shelters.json: the municipality's mass shelters map, https://www.lod.muni.il/he/581/ (29 places).
- govmap.json: GovMap address search (autocomplete, 2,500 queries, read with Playwright): id -> text, kind, lat, lon.
  Holds house numbers, named kindergartens and community centres, and the municipality's public shelters (53).
- osm_bound, osm_roads, osm_green, osm_poi, osm_addr.json: Overpass, bbox 31.915,34.85,31.985,34.94.
- meonot_all.json (Education Ministry daycares; Lod is code 70003) and tipot.json (Health Ministry stations).
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 31.951, 34.888
CO = math.cos(math.radians(LAT0)) * 111320
P = lambda lat, lon: (round((lon - LON0) * CO), round((lat - LAT0) * 110540))
Pf = lambda lat, lon: ((lon - LON0) * CO, (lat - LAT0) * 110540)


def ov(name):
    return json.load(open(os.path.join(RAW, name), encoding='utf-8'))['elements']


O = {'hw': [{'tg': e.get('tags') or {}, 'g': [[p['lat'], p['lon']] for p in e.get('geometry') or []]} for e in ov('osm_roads.json') if e['type'] == 'way'],
     'gr': [{'tg': e.get('tags') or {}, 'g': [[p['lat'], p['lon']] for p in e.get('geometry') or []]} for e in ov('osm_green.json') if e['type'] == 'way']}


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


# ---------- boundary: OpenStreetMap ----------
segs = [[(p['lat'], p['lon']) for p in m['geometry']] for m in ov('osm_bound.json')[0]['members'] if m['role'] == 'outer']
ring = segs.pop(0)
while segs:
    for i, g in enumerate(segs):
        if g[0] == ring[-1] or g[-1] == ring[-1]:
            ring += (g if g[0] == ring[-1] else g[::-1])[1:]
            segs.pop(i)
            break
    else:
        raise SystemExit('boundary is not closed')
assert ring[0] == ring[-1]
RING = [Pf(*p) for p in ring[:-1]]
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

# ---------- neighbourhoods: OSM place nodes ----------
POI_EL = ov('osm_poi.json')


def ctr(e):
    if 'lat' in e:
        return P(e['lat'], e['lon'])
    c = e.get('center')
    return P(c['lat'], c['lon']) if c else None


hoods = []
for e in POI_EL:
    t = e.get('tags') or {}
    if t.get('place') in ('neighbourhood', 'suburb', 'quarter') and t.get('name'):
        x, y = ctr(e)
        if inside(x, y) and all(math.dist((x, y), q[1:]) >= 160 for q in hoods):
            hoods.append([clean(t.get('name:he') or t['name']), x, y])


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


# ---------- address index: GovMap house numbers, OpenStreetMap for the rest ----------
def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


# one spelling per street, for GovMap and OpenStreetMap together
GV_FIX = {"סתונית": 'סיתוונית'}
NOT_STREETS = {'כביש ירושלים תל אביב', 'כביש מערב לוד', 'דרך לוד הירוקה'}
addr = collections.defaultdict(dict)
streets = {}
for v in json.load(open(os.path.join(RAW, 'govmap.json'), encoding='utf-8')).values():
    if v['k'] not in ('address', 'street') or not re.search(r'לוד\s*$', v['t']):
        continue
    t = re.sub(r'\s*לוד\s*$', '', clean(v['t']))
    x, y = P(v['lat'], v['lon'])
    if not inside(x, y) and dist_to_boundary(x, y) > 60:
        continue
    m = re.match(r'^(.*?)\s+(\d+)\s*([א-ת]?)$', t)
    if v['k'] == 'address' and m:
        st = GV_FIX.get(m.group(1), m.group(1))
        addr[st].setdefault(m.group(2) + m.group(3), (x, y))
    elif v['k'] == 'street':
        streets.setdefault(GV_FIX.get(t, t), [x, y])
OSM_ADDR = {}
for e in ov('osm_addr.json'):
    t = e.get('tags') or {}
    st, hn = clean(t.get('addr:street')), clean(t.get('addr:housenumber'))
    c = e.get('center') or ({'lat': e['lat'], 'lon': e['lon']} if 'lat' in e else None)
    hn = hn.split('-')[0]
    if t.get('addr:city') not in (None, 'לוד') or not st or not hn or not c or not re.fullmatch(r'\d+[א-ת]?', hn):
        continue
    st = GV_FIX.get(st, st)
    x, y = P(c['lat'], c['lon'])
    if st not in addr and inside(x, y):
        OSM_ADDR.setdefault(st, {}).setdefault(hn, (x, y))
for st, v in OSM_ADDR.items():
    addr[st] = v
for e in O['hw']:
    nm = clean(e['tg'].get('name:he') or e['tg'].get('name'))
    nm = GV_FIX.get(nm, nm)
    if not nm or nm in addr or nm in streets or nm in NOT_STREETS or len(e['g']) < 2:
        continue
    q = [Pf(a, b) for a, b in e['g']]
    x, y = q[len(q) // 2]
    if inside(x, y) and not nm.startswith('כיכר'):
        streets[nm] = [round(x), round(y)]
addr = {k: v for k, v in addr.items() if v}
addr_out = {st: [[h, x, y] for h, (x, y) in sorted(v.items(), key=lambda kv: numkey(kv[0]))] for st, v in addr.items()}
streets = {k: v for k, v in streets.items() if k not in addr_out}


def wnorm(w):
    w = w.replace('"', '').replace("'", '')
    if len(w) > 3 and w[0] == 'ה':
        w = w[1:]
    return w


STOP = {'א', 'ד', 'רחוב', 'רח', 'שד', 'שדרות', 'שדרת', 'סמטת', 'סמ', 'סימטת', 'ד"ר', 'הרב', 'רב'}


def key(s):
    s = re.sub(r'\([^)]*\)', ' ', s)
    ws = [w for w in re.split(r'[\s\-]+', clean(s).replace('״', '"').replace('׳', "'")) if w]
    ws = [w for w in ws if w.replace("'", '') not in STOP]
    return ' '.join(sorted(wnorm(w) for w in ws))


# an OpenStreetMap street that is another spelling of a GovMap street is dropped
GVK = {key(k) for k in addr_out if k not in OSM_ADDR}
dup = [k for k in OSM_ADDR if k in addr_out and key(k) in GVK]
print('address spellings dropped:', dup)
for k in dup:
    del addr_out[k]
SK = collections.defaultdict(list)
for nm in sorted(set(addr_out) | set(streets)):
    if nm not in SK[key(nm)]:
        SK[key(nm)].append(nm)


ALIAS, SEEN = {}, set()


def best_street(st):
    k = key(st)
    if k in SK:
        return sorted(SK[k], key=lambda n: (n not in addr_out, -len(addr_out.get(n, [])), n))[0]
    m = difflib.get_close_matches(k, list(SK), n=1, cutoff=0.84)
    if m:
        if st not in SEEN:
            SEEN.add(st); print('street fuzzy:', st, '->', SK[m[0]][0])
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
    s2 = ALIAS.get(st) or best_street(st)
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
            if abs(t[0] - n) > 6:  # the odd side of Jabotinsky starts at 29: a close number across the street is better
                t = min(nums, key=lambda t: abs(t[0] - n))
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
        if p['src'] != 'o':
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


GM = json.load(open(os.path.join(RAW, 'govmap.json'), encoding='utf-8'))


def itm(e, n):
    """Israeli grid (EPSG:2039) to WGS84: inverse transverse Mercator on GRS80, then the datum shift."""
    a, f = 6378137.0, 1 / 298.257222101
    e2 = f * (2 - f); ep = e2 / (1 - e2); k0 = 1.0000067
    la0, lo0 = math.radians(31.734393611111), math.radians(35.204516944444)

    def M(p):
        return a * ((1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256) * p - (3 * e2 / 8 + 3 * e2 ** 2 / 32 + 45 * e2 ** 3 / 1024) * math.sin(2 * p)
                    + (15 * e2 ** 2 / 256 + 45 * e2 ** 3 / 1024) * math.sin(4 * p) - 35 * e2 ** 3 / 3072 * math.sin(6 * p))
    m = M(la0) + (n - 626907.39) / k0
    mu = m / (a * (1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256))
    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))
    p1 = mu + (3 * e1 / 2 - 27 * e1 ** 3 / 32) * math.sin(2 * mu) + (21 * e1 ** 2 / 16) * math.sin(4 * mu) + 151 * e1 ** 3 / 96 * math.sin(6 * mu)
    c1, t1 = ep * math.cos(p1) ** 2, math.tan(p1) ** 2
    n1 = a / math.sqrt(1 - e2 * math.sin(p1) ** 2); r1 = a * (1 - e2) / (1 - e2 * math.sin(p1) ** 2) ** 1.5
    d = (e - 219529.584) / (n1 * k0)
    la = p1 - n1 * math.tan(p1) / r1 * (d * d / 2 - (5 + 3 * t1 + 10 * c1 - 4 * c1 * c1 - 9 * ep) * d ** 4 / 24)
    lo = lo0 + (d - (1 + 2 * t1 + c1) * d ** 3 / 6) / math.cos(p1)
    nu = a / math.sqrt(1 - e2 * math.sin(la) ** 2)
    X, Y, Z = nu * math.cos(la) * math.cos(lo) - 48, nu * math.cos(la) * math.sin(lo) + 55, nu * (1 - e2) * math.sin(la) + 52
    pr = math.hypot(X, Y); la = math.atan2(Z, pr * (1 - e2))
    for _ in range(5):
        nu = a / math.sqrt(1 - e2 * math.sin(la) ** 2)
        la = math.atan2(Z + e2 * nu * math.sin(la), pr)
    return math.degrees(la), math.degrees(math.atan2(Y, X))


HN = [(x, y, st + ' ' + h) for st, v in addr_out.items() for h, x, y in v]


def near_addr(x, y, r=40):
    """The closest house number, for places whose source gives a point and no address."""
    b = min(HN, key=lambda h: math.dist(h[:2], (x, y)))
    return 'ליד ' + b[2] if math.dist(b[:2], (x, y)) <= r else ''


def nkey(n):
    n = re.sub(r'\([^)]*\)', ' ', clean(n).replace('״', '"').replace('׳', "'"))
    n = re.sub(r'^גן ילדים|D\.D\.P|טפולי_|_ביס אל מנאר|ממ\'|ממד|חב"?ד|\bגן\b|\bבנות$', ' ', n)
    n = re.sub(r'["\'\-]', '', n).replace('וו', 'ו').replace('יי', 'י')
    return re.sub(r'\s+', ' ', n).strip()


# ---------- kindergartens ----------
# The municipal list is the base (name, address, phone). Stream, sector and special education come from the ministry's
# list, by name. The point is the listed address; when the house number is missing, the ministry's point.
MOS = json.load(open(os.path.join(RAW, 'mosdot.json'), encoding='utf-8'))
MOS = MOS if isinstance(MOS, list) else next(iter(MOS.values()))
MG = [m for m in MOS if m['TEUR_TAT_SUG_MISGERET'] == 'גן ילדים']
for m in MG:
    m['xy'] = P(*itm(m['X'], m['Y']))
    m['low'] = m['RAMAT_DIYUK_MIKUM'] in ('נמוכה', 'בינונית')
NAMEFIX = {'בושמת': 'בשמת', 'חיה מושקא': 'חיה מושקה', 'פנסאים': 'פנסאים', 'שינא': 'שינא', 'משכיל לדוד': 'משכיל דוד', 'לילך': 'לאה',
           'תלתן': 'תילתן', 'נווה': 'נוה', 'שנאור זלמן': 'שניאור זלמן', 'חיבה': 'חיבה', 'יביע אומר': 'יביע אמר'}
MK = collections.defaultdict(list)
for m in MG:
    MK[nkey(m['SHEM_MOSAD'])].append(m)
used = set()


def stream(m):
    s = m['TEUR_PIKOH1'] + (' ערבי' if m['TEUR_MIGZAR'] == 'ערבי' else '')
    return s + (', מוכר שאינו רשמי' if m['TEUR_MAMAD'] != 'רשמי' else '')


rows = re.findall(r'\n(גן [^|\n]+?) \|\n(.*?)\|\n(.*?)\|', json.load(open(os.path.join(RAW, 'muni_pages.json'), encoding='utf-8'))['256']['x'], re.S)
print('municipal kindergartens', len(rows))
nomatch, far = [], []
for n, a, ph in rows:
    n, a = clean(n), clean(a)
    k = nkey(n); k = NAMEFIX.get(k, k)
    c = [m for m in MK.get(nkey(k), []) if m['SEMEL_MOSAD'] not in used]
    g = geocode(re.sub(r"^(רח'|שד') ", '', a))
    if g:
        c.sort(key=lambda m: math.dist(m['xy'], g[:2]))
    m = c[0] if c else None
    if m:
        used.add(m['SEMEL_MOSAD'])
    else:
        nomatch.append(n)
    if g and g[2] == 0:
        x, y, apx = g[0], g[1], None
        if m and math.dist(m['xy'], (x, y)) > 250:
            far.append((n, a, round(math.dist(m['xy'], (x, y))), near_addr(*m['xy'])))
    elif m and not m['low'] and (not g or math.dist(m['xy'], g[:2]) < 400):
        x, y, apx = *m['xy'], None
    elif g:
        x, y, apx = g[0], g[1], g[2]
    elif m:
        x, y, apx = *m['xy'], 3
    else:
        print('no location:', n, a); x, y, apx = 0, 0, None
    noloc = 1 if (x, y) == (0, 0) else None
    if not noloc:
        x, y = spread(x, y)
    add({'c': 'gan', 'x': x, 'y': y, 'n': n, 'a': a, 'meg': stream(m) if m else '', 'ph': phone(re.sub(r'\D', '', ph)), 'src': 'g',
         'sp': 1 if m and m['TEUR_SUG_CHINUCH'] == 'מיוחד' else None, 'approx': apx, 'noLoc': noloc})
print('not in the ministry list:', nomatch)
print('municipal address far from the ministry point:', *far, sep='\n  ')
# kindergartens that only the ministry lists: mostly recognized unofficial ones. Same name, stream and point: one place
rest = collections.defaultdict(list)
for m in MG:
    if m['SEMEL_MOSAD'] not in used:
        rest[(clean(re.sub(r'^\d+ ?-', '', m['SHEM_MOSAD'])).strip(' ,'), stream(m), m['TEUR_SUG_CHINUCH'], m['xy'], m['low'])].append(m)
print('only in the ministry list', sum(map(len, rest.values())), 'as places', len(rest), [k[0] for k in rest if 'מוכר' not in k[1]])
FIX = {'חבד': 'חב"ד', 'מנחם ממד': 'מנחם', 'צבאות השם חבד': 'צבאות השם', "אלוורוד,אלח'לוד": "אלוורוד, אלח'לוד", 'מרכז גני ילדים - בני': 'מרכז גני ילדים, בנים',
       'מרכז גני ילדים - בנו': 'מרכז גני ילדים, בנות'}
for (n, meg, sug, (x, y), low), ms in rest.items():
    n = FIX.get(n, n)
    if len(ms) > 1:
        meg += ', %d כיתות גן' % len(ms)
    a = near_addr(x, y)
    x, y = spread(x, y)
    add({'c': 'gan', 'x': x, 'y': y, 'n': n if n.startswith('גן ') else 'גן ' + n, 'a': a, 'meg': meg, 'src': 'i',
         'sp': 1 if sug == 'מיוחד' else None, 'approx': 3 if low else None})

# ---------- daycares: Education Ministry, located by address, otherwise by the ministry's point ----------
M = json.load(open(os.path.join(RAW, 'meonot_all.json'), encoding='utf-8'))
M = M if isinstance(M, list) else next(v for v in M.values() if isinstance(v, list))
M = [m for m in M if m.get('codE_YISHUV_MISGERET') == 70003]
MD = {str(m['SEMEL_MOSAD']): P(*itm(m['X'], m['Y'])) for m in MOS if m['TEUR_TAT_SUG_MISGERET'] == 'מעון יום'}
ST = {'לובלין אהרון': 'אהרון לובלין', 'ארן זלמן': 'זלמן ארן', 'כהן אלי': 'אלי כהן', 'קוטנר אברהם': 'אברהם קוטנר', 'תאנה': 'התאנה', 'זית': 'הזית',
      'גורדון א ד': 'א"ד גורדון', 'אינשטיין': 'איינשטיין'}
no_loc_dc, dc_approx = [], []
for m in M:
    st = clean(m['rechoV_MISGERET']); hn = str(m['mispaR_BAIT'] or '').strip()
    if hn in ('0', 'None'):
        hn = ''
    a = (ST.get(st, st) + ' ' + hn).strip()
    g = geocode(a); q = MD.get(str(m['semeL_MISGERET_IRGUNIT']))
    if q and (not g or g[2]):
        g = (*q, 0, 'ministry')
    elif q and math.dist(q, g[:2]) > 250:
        print('daycare far:', m['sheM_MISGERET_IRGUNIT'], a, round(math.dist(q, g[:2])), near_addr(*q))
    ph = ''
    if m.get('telephonE_MAON'):
        ph = phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON']))
    nm = clean(m['sheM_MISGERET_IRGUNIT']).strip(' -"')
    p = {'c': 'daycare', 'n': {'מעון חיה לודד': 'מעון חיה, הצנחנים 3', 'רשבי': 'רשב"י', 'אנאל לוד': 'אנאל נופי בן שמן'}.get(nm, nm), 'a': a,
         'st': clean(m['teuR_STATUS_RISHUY']), 'ph': ph, 'own': clean(m['sheM_BAALUT']),
         'sem': str(m['semeL_MISGERET_IRGUNIT']), 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e'}
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if m.get('teuR_SHLAV_TIPUL') and 'צו הפסקה' in m['teuR_SHLAV_TIPUL']:
        p['warn'] = 1
    if g:
        p['x'], p['y'] = spread(g[0], g[1])
        if g[2]:
            p['approx'] = g[2]; dc_approx.append((p['n'], a, g[2], g[3]))
    else:
        p['x'], p['y'], p['noLoc'] = 0, 0, 1
        no_loc_dc.append((p['n'], a))
    add(p)

# tipat halav: Health Ministry. The stations in Lod, and stations up to 1.2 km away (out:1, oc)
DAYS = 'אבגדהוש'
T = json.load(open(os.path.join(RAW, 'tipot.json'), encoding='utf-8'))
T = T if isinstance(T, list) else next(v for v in T.values() if isinstance(v, list))
for t in T:
    if not t.get('yCordinate') or not t.get('xCordinate') or t.get('close'):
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
    ad = clean(t.get('addressComments')) if not clean(t['streetName']) else (clean(t['streetName']) + ' ' + clean(str(t.get('buildingNum') or ''))).strip()
    if clean(t['streetName']) and clean(t.get('addressComments')):
        ad += ', ' + clean(t['addressComments'])
    # the ministry's points in Lod are rough: use the address when its house number is known
    g = geocode(ad) if cn == 'לוד' else None
    if g and g[2] == 0:
        x, y = g[:2]
    print('tipa', cn, t['stationName'], ad, g and g[2], 'moved', round(math.dist(P(t['yCordinate'], t['xCordinate']), (x, y))))
    p = {'c': 'tipa', 'x': x, 'y': y, 'n': clean(t['stationName']), 'a': ad,
         'own': clean(t['ownerShip']), 'ph': clean(t.get('phone1')), 'st': clean(t.get('status')), 'h': ' | '.join(hrs), 'src': 'm'}
    if 'סגורה זמנית' in p['st']:
        d = re.search(r'מ-(\d+\.\d+)\.(\d\d)\b', t.get('remarks') or '')
        p['st'] = 'סגורה זמנית' + (' מ־%s.20%s' % d.groups() if d else '') + ', עד להודעה חדשה'; p.pop('h')
    if any(q['c'] == 'tipa' and q['n'] == p['n'] and math.dist((q['x'], q['y']), (x, y)) < 30 for q in pts):
        continue
    if not ins:
        p['out'] = 1; p['oc'] = cn
        pts.append({**{k: v for k, v in p.items() if v not in (None, '')}, 'city': 'r'})
    elif not inside(x, y):
        pts.append({**{k: v for k, v in p.items() if v not in (None, '')}, 'city': 'r'})
    else:
        add(p)

# OSM places
POI = []
for e in POI_EL:
    t = e.get('tags') or {}
    xy = ctr(e)
    if not xy:
        continue
    k = t.get('leisure') if t.get('leisure') in ('playground', 'park', 'garden') else t.get('amenity')
    POI.append({'k': k, 'n': clean(t.get('name:he') or t.get('name')), 'xy': xy})

play_pts = []
for e in POI:
    if e['k'] != 'playground':
        continue
    x, y = e['xy']
    if any(math.dist((x, y), q) < 40 for q in play_pts):
        continue
    nm = e['n'] if re.search('[\u0590-\u05ff]', e['n']) else ''
    if add({'c': 'play', 'x': x, 'y': y, 'n': nm or 'גן שעשועים', 'src': 'o'}):
        play_pts.append((x, y))

# playgrounds of the municipal list (page 766): by house number, or the point given there. Fitness gardens are left out.
# A place whose text has only a street is shown at the middle of the street, unless a playground is already marked nearby
PM = json.load(open(os.path.join(RAW, 'muni_pages.json'), encoding='utf-8'))['766']['x']
pm_skip = []
for it in re.split(r'\n\d+ \|\n(?=\d+\.\d+\.\d+ )', PM)[1:]:
    f = [clean(v) for v in it.split('|')]
    txt, kind = f[2], f[3]
    ad = next((v for v in f[4:] if v), '')
    if 'כושר' in kind or 'כושר' in txt:
        continue
    num = re.search(r'גן (\d+)', txt)[1]
    nm = re.sub(r'^(בשדרוג - )?גן \d+ ', '', txt)
    rh = re.search(r"(?:רחוב|רח['‘]?) (.+)$", nm)
    nm = re.sub(r"\s*,?(רחוב|רח['‘]) .*$", '', nm)
    nm = clean(re.sub(r'^(משחקים ציבורי|משחקים פארק|ציבורי משחקים|משחקים|ציבורי|שצפ|שצ"פ)\s*', '', nm)).strip(' (,')
    nm = {'92': 'משה', '27': 'דוד ברוך', '97': 'קהילות ישראל', '3': 'החלוץ', '124': '', '22': 'אברהם דיזרעאלי'}.get(num, nm)
    ll = re.match(r'(31\.\d+),(34\.\d+)$', ad)
    where = clean(re.sub(r'(^לוד |, לוד.*$)', '', ad)) if ad and not ll else (rh[1] if rh else '')
    g = (*P(float(ll[1]), float(ll[2])), 0, '') if ll else geocode(re.split(r' פינת | מול | ליד |/| מאחורי | פעוטות', where)[0]) if where else None
    if not g or not inside(g[0], g[1]):
        pm_skip.append((num, txt)); continue
    r_ = 60 if g[2] == 0 else 200
    hit = [p for p in pts if p['c'] == 'play' and math.dist((p['x'], p['y']), g[:2]) < r_]
    if hit:
        if g[2] == 0:
            h = min(hit, key=lambda p: math.dist((p['x'], p['y']), g[:2]))
            h.setdefault('a', where)
        continue
    add({'c': 'play', 'x': g[0], 'y': g[1], 'n': 'גן שעשועים' + (' ' + nm if nm and len(nm) < 34 else ''), 'a': where, 'src': 'g', 'approx': g[2] or None})
    play_pts.append((g[0], g[1]))
print('playground list, not placed:', *pm_skip, sep='\n  ')

# gardens: OpenStreetMap, and parks that only GovMap names
g_pts = []
for e in POI_EL:
    t = e.get('tags') or {}
    if t.get('leisure') not in ('park', 'garden', 'dog_park') or not ctr(e):
        continue
    x, y = ctr(e)
    dog = t['leisure'] == 'dog_park'
    if t['leisure'] == 'garden' and not t.get('name') or t.get('access') == 'private':
        continue
    if not dog and any(math.dist((x, y), q) < 40 for q in g_pts):
        continue
    nm = clean(t.get('name:he') or t.get('name'))
    if add({'c': 'garden', 'x': x, 'y': y, 'n': nm or ('גינת כלבים' if dog else 'גינה ציבורית'), 't': 'גינת כלבים' if dog else 'גינה ציבורית', 'src': 'o'}):
        g_pts.append((x, y))
PK = {'גלעד אסל': 'פארק אסל', 'משה': 'פארק משה', 'גנדי': 'פארק גנדי', 'רויטל': 'פארק רויטל', 'מקסים': 'פארק מקסים', 'סוניה': 'פארק סוניה', 'נווה אור': 'פארק נווה אור',
      'נחל גזר': 'פארק נחל גזר', 'רמת אליש': 'פארק רמת אלישיב', 'שקד': 'פארק שקד', 'גני אביב': 'פארק גני אביב'}
for v in GM.values():
    m = re.match(r'^פארק (?:- )?(.+) לוד$', clean(v['t']))
    if v['k'] in ('poi', 'institutes') and m and m[1] in PK:
        x, y = P(v['lat'], v['lon'])
        near = [p for p in pts if p['c'] == 'garden' and math.dist((p['x'], p['y']), (x, y)) < 70]
        if near:
            if near[0]['n'] == 'גינה ציבורית':
                near[0]['n'] = PK[m[1]]
        else:
            add({'c': 'garden', 'x': x, 'y': y, 'n': PK[m[1]], 't': 'גינה ציבורית', 'a': near_addr(x, y), 'src': 'gm'})

# community centres: names and phones from the municipality, points from GovMap
GP = {}
for v in GM.values():
    GP.setdefault(clean(v['t']), P(v['lat'], v['lon']))
CHUG = 'https://www.matnaslod.co.il/page.php?type=hugSearch&tab=hugim&view=cards&sort=name'
for n, k, ph in [('מתנ"ס גני יער', 'מתנ"ס - גני יער לוד', '0732085930'), ('מתנ"ס גני אביב', 'מתנ"ס - גני אביב לוד', '0732085920'),
                 ('מרכז קהילתי שיקגו', 'מתנ"ס - שיקגו לוד', '0732085940'), ('מתנ"ס הרכבת', 'מתנ"ס - הרכבת לוד', '089369506'),
                 ('מתנ"ס חב"ד', 'מתנ"ס - חב"ד לוד', '0732085960'), ('מתנ"ס ציפורי', 'מתנ"ס - ציפורי לוד', '086752990'),
                 ('מתנ"ס ספיר (המתנ"ס החרדי)', 'מרכז קהילתי - ספיר לוד', '0732085951'), ('מתנ"ס דנוור', 'מתנ"ס - דנוור לוד', '')]:
    x, y = GP[k]
    add({'c': 'comm', 'x': x, 'y': y, 'n': n, 't': 'מתנ"ס', 'a': near_addr(x, y, 80), 'ph': phone(ph), 'chug': CHUG, 'src': 'g'})
x, y, apx, _ = geocode('קפלן 2')
add({'c': 'comm', 'x': x, 'y': y, 'n': 'היכל התרבות ומשרדי רשת המתנ"סים תפוח', 't': 'מרכז תרבות', 'a': 'קפלן 2', 'ph': '073-2085900', 'chug': CHUG,
     'web': 'https://www.matnaslod.co.il/', 'src': 'g', 'approx': apx or None})
x, y, apx, _ = geocode('דוד המלך 23')
add({'c': 'comm', 'x': x, 'y': y, 'n': 'הספרייה הציבורית "לדורות"', 't': 'ספרייה', 'a': 'דוד המלך 23', 'src': 'g', 'approx': apx or None,
     'h': "א' 09:00-17:30, ב', ד', ה' 09:30-18:45, ג' 08:00-16:15"})
x, y, apx, _ = geocode('השייטת 2')
add({'c': 'comm', 'x': x, 'y': y, 'n': 'יחידה התפתחותית שח"ר', 'a': 'השייטת 2', 'dev': 1, 'ph': '08-9240884', 'ph2': '08-9206003', 'src': 'g', 'approx': apx or None})

# shelters: the municipality's public shelters in GovMap (number and neighbourhood), and its mass shelters map
sh_n = ms_n = 0
for v in GM.values():
    m = re.match(r'^מספר מקלט (\S+), שכונה (.+)$', clean(v['t']))
    if 'מקלטים ציבוריים' not in v['k'] or not m:
        continue
    x, y = P(v['lat'], v['lon'])
    sh_n += bool(add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מקלט ציבורי ' + m[1].replace('A', 'א').replace('B', 'ב'), 'a': near_addr(x, y, 60), 't': 'מקלט ציבורי',
                      'hood': m[2], 'src': 'gm'}))
MSH = json.load(open(os.path.join(RAW, 'mass_shelters.json'), encoding='utf-8'))['dest']
for k, (kind, a, hood) in (MSH.items() if isinstance(MSH, dict) else MSH):
    n, lon, lat = k.split('|')
    x, y = P(float(lat), float(lon))
    g = geocode(a) if re.search(r'\d$', a) else None
    apx = None
    if g and g[2] == 0 and math.dist(g[:2], (x, y)) > 300:
        print('mass shelter: address used instead of the map point', n, a, round(math.dist(g[:2], (x, y))), 'm')
        x, y = g[:2]
    ms_n += bool(add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מקלט המוני, ' + clean(n), 'a': a, 't': 'מקלט המוני, ' + kind, 'hood': hood, 'src': 'g'}))

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('gans', sum(1 for p in pts if p['c'] == 'gan'))
print('daycare rec', sum(1 for p in pts if p.get('rec')), 'approx', dc_approx, 'noLoc', no_loc_dc)
print('tipa', [(p['n'], p.get('oc')) for p in pts if p['c'] == 'tipa'])
print('comm', [(p['n'], p['src']) for p in pts if p['c'] == 'comm'])
print('shelters', sh_n, 'mass', ms_n)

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

# OpenStreetMap street names that are another spelling of a street in the address index are dropped
AK = {key(k) for k in addr_out}
drop = [k for k in streets if key(k) in AK or difflib.get_close_matches(key(k), list(AK), n=1, cutoff=0.86)]
print('street spellings dropped:', drop)
streets = {k: v for k, v in streets.items() if k not in drop}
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
