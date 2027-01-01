"""Build the Haifa data and walk blocks from raw sources.
Usage: python3 tools/haifa_build.py RAW_DIR OUT_DIR      (needs: pip install shapely scipy pyproj)
Sources, collected on 31.12.2026 (project files: נתונים/חיפה-GIS-OSM-עירייה-31.12.2026.tar.gz):
- gis.json: the municipal GIS, https://gisserver.haifa.muni.il/arcgiswebadaptor/rest/services/PublicSite/ (read in a browser):
  gan, comm, play, lib, dog, shazap (public gardens), gar (gardening sites), shel (shelters), hood, bnd. No staff names in it.
- az.json: A = the municipal addresses (Haifa_Stat_Public/0), "street|code|" -> flat deltas of number, letter, x, y (ITM).
  Z = the kindergarten registration layer (EzoreiRishum/2): one record for every address and stream, with the school of the zone
  and its kindergartens (codes, names, ages) -> flat deltas of x, y (ITM).
- kg_list.json: the official kindergarten list תשפ"ז-תשפ"ח (PDF on the city site): code, name, address, age group, type.
- sh.kml: the public shelter map that the city site links to (Google My Maps).
- reg.json: the Education Ministry institutions registry (data.gov.il). meonot.json: supervised daycares, city code 40006.
- tipot.json: Health Ministry stations, whole country.
- hw.json, gr.json, bnd.json: OpenStreetMap through Overpass.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib, html
from pyproj import Transformer

RAW, OUT = sys.argv[1], sys.argv[2]
RD = lambda f: json.load(open(os.path.join(RAW, f), encoding='utf-8'))
G, AZ = RD('gis.json'), RD('az.json')
LAT0, LON0 = 32.80, 35.00
MARGIN = 500
CO = math.cos(math.radians(LAT0)) * 111320
P = lambda lat, lon: (round((lon - LON0) * CO), round((lat - LAT0) * 110540))
Pf = lambda lat, lon: ((lon - LON0) * CO, (lat - LAT0) * 110540)
TO84 = Transformer.from_crs(2039, 4326, always_xy=True)


def ITM(xs, ys):
    lon, lat = TO84.transform(xs, ys)
    return [(round((a - LON0) * CO), round((b - LAT0) * 110540)) for a, b in zip(lon, lat)]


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
    s = s.replace('​', '').replace('\xa0', ' ').replace('‎', '').replace('‏', '')
    return re.sub(r'\s+', ' ', s.replace('\r', ' ').replace('\n', ' ')).strip()


def stitch(members):
    segs = [[(p['lat'], p['lon']) for p in m['geometry']] for m in members
            if m.get('type') == 'way' and m.get('role') in ('outer', '') and m.get('geometry')]
    rings = []
    while segs:
        r = segs.pop(0)
        changed = True
        while r[0] != r[-1] and changed:
            changed = False
            for i, s in enumerate(segs):
                if s[0] == r[-1]: r = r + s[1:]
                elif s[-1] == r[-1]: r = r + s[::-1][1:]
                elif s[-1] == r[0]: r = s + r[1:]
                elif s[0] == r[0]: r = s[::-1] + r[1:]
                else: continue
                segs.pop(i); changed = True; break
        rings.append(r)
    return rings


def ecenter(e):
    if 'lat' in e:
        return e['lat'], e['lon']
    if 'center' in e:
        return e['center']['lat'], e['center']['lon']
    g = e.get('geometry') or [q for m in e.get('members', []) for q in (m.get('geometry') or [])]
    g = [q for q in g if q]
    return (sum(q['lat'] for q in g) / len(g), sum(q['lon'] for q in g) / len(g)) if g else None


def grings(g):  # polygon (lon/lat) to metric rings
    return [[Pf(p[1], p[0]) for p in r] for r in g['r']]


def centroid(best):
    a = cx = cy = 0
    for (x1, y1), (x2, y2) in zip(best, best[1:] + best[:1]):
        f = x1 * y2 - x2 * y1
        a += f; cx += (x1 + x2) * f; cy += (y1 + y2) * f
    if abs(a) < 1e-6:
        return sum(p[0] for p in best) / len(best), sum(p[1] for p in best) / len(best)
    x, y = cx / (3 * a), cy / (3 * a)
    if not pip(x, y, best):
        x, y = sum(p[0] for p in best) / len(best), sum(p[1] for p in best) / len(best)
    return x, y




# ---------- boundary (municipal) ----------
BR = [dp(r, 3) for r in grings(G['bnd'][0][1]) if len(r) > 10]
inside = lambda x, y: sum(pip(x, y, r) for r in BR) % 2 == 1


def dist_to_boundary(x, y):
    best = 1e18
    for r in BR:
        for (x1, y1), (x2, y2) in zip(r, r[1:] + r[:1]):
            vx, vy = x2 - x1, y2 - y1
            l2 = vx * vx + vy * vy or 1
            t = max(0, min(1, ((x - x1) * vx + (y - y1) * vy) / l2))
            best = min(best, math.hypot(x - x1 - t * vx, y - y1 - t * vy))
    return best


# "near the city" is asked for hundreds of thousands of points, so it is answered once per 100 m cell
_cell = {}


def inbb(x, y):
    k = (int(x // 100), int(y // 100))
    if k not in _cell:
        cx, cy = k[0] * 100 + 50, k[1] * 100 + 50
        _cell[k] = inside(cx, cy) or dist_to_boundary(cx, cy) < MARGIN
    return _cell[k]


boundary = [enc(r) for r in BR]

# ---------- neighbourhoods ----------
HP = [(clean(a['SchName']).replace("רמת חביב (ר. הנשיא), רח' שונית", 'רמת הנשיא'), grings(g)) for a, g in G['hood']]
hoods = []
for nm, rs in HP:
    big = max(rs, key=lambda r: abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(r, r[1:] + r[:1]))))
    x, y = centroid(big)
    hoods.append([nm, round(x), round(y)])


def hood_at(x, y):
    for nm, rs in HP:
        if sum(pip(x, y, r) for r in rs) % 2:
            return nm
    return ''


# ---------- OSM roads ----------
RC = {'motorway': 0, 'trunk': 0, 'motorway_link': 0, 'trunk_link': 0, 'primary': 1, 'primary_link': 1,
      'secondary': 2, 'secondary_link': 2, 'tertiary': 3, 'tertiary_link': 3,
      'residential': 4, 'unclassified': 4, 'living_street': 4, 'road': 4,
      'service': 5, 'pedestrian': 5}
WALK = set(RC) - {'motorway', 'motorway_link', 'trunk_link'} | {'footway', 'path', 'steps', 'cycleway', 'track', 'corridor'}
roads, labels_src, walk_ways = [], [], []
for e in RD('hw.json')['elements']:
    tg = e.get('tags') or {}
    h = tg.get('highway')
    g = [(q['lat'], q['lon']) for q in (e.get('geometry') or []) if q]
    if len(g) < 2:
        continue
    pts = [Pf(a, b) for a, b in g]
    if not any(inbb(x, y) for x, y in pts):
        continue
    if h in RC and tg.get('area') != 'yes':
        # car park aisles and driveways are not drawn; they stay in the walking network
        if h != 'service':
            roads.append([RC[h]] + enc(dp(pts, 2)))
        nm = clean(tg.get('name:he') or tg.get('name'))
        if nm and re.search('[֐-׿]', nm):
            labels_src.append((nm, RC[h], pts))
    if h in WALK and tg.get('area') != 'yes' and tg.get('access') not in ('private', 'no') and tg.get('foot') not in ('no', 'private'):
        walk_ways.append(pts)

LCLS = {0: 0, 1: 1, 2: 1, 3: 2, 4: 3, 5: 3}
labels, placed = [], collections.defaultdict(list)
for nm, rc, pts in sorted(labels_src, key=lambda t: (t[1], -sum(math.dist(a, b) for a, b in zip(t[2], t[2][1:])))):
    L = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
    if L < 70:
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
    if any(math.dist((x, y), q) < 450 for q in placed[nm]):
        continue
    placed[nm].append((x, y))
    labels.append([nm, round(x), round(y), round(ang, 2), LCLS[rc]])

# ---------- OSM green ----------
GT = {'park': 0, 'garden': 0, 'grass': 0, 'meadow': 0, 'village_green': 0, 'recreation_ground': 0, 'dog_park': 0, 'playground': 0,
      'water': 1, 'pitch': 2, 'forest': 3, 'wood': 3, 'scrub': 3, 'cemetery': 3, 'orchard': 3}
green, osm_pt = [], []
GRN = {(e['type'], e['id']): e for f in ('gr.json', 'bnd.json') for e in RD(f)['elements']}
for e in GRN.values():
    tg = e.get('tags') or {}
    c = ecenter(e)
    if c:
        osm_pt.append((tg, c))
    rings = []
    if e['type'] == 'way' and e.get('geometry'):
        rings = [[Pf(q['lat'], q['lon']) for q in e['geometry'] if q]]
    elif e['type'] == 'relation':
        rings = [[Pf(a, b) for a, b in r] for r in stitch(e.get('members', []))]
    k = tg.get('leisure') or tg.get('landuse') or tg.get('natural') or ('water' if tg.get('water') else None)
    if k not in GT:
        continue
    for r in rings:
        if len(r) < 3 or not any(inbb(x, y) for x, y in r):
            continue
        s = dp(r, 3)
        if len(s) >= 3:
            green.append([GT[k]] + enc(s))


def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


def norm_st(s):
    s = clean(s).replace('״', '"').replace('׳', "'").replace("''", '"')
    return re.sub(r'^(רח\'|רחוב)\s+', '', s)



TITLE = r"(הרב|ד\"ר|דר'|פרופ'|רא\"ל|אלוף|גנרל|שדרות|דרך|השופט|הנביא)"


def abc(s):
    """Municipal street names put the title last ("רטנר יוחנן פרופ'"). Titles move to the front, notes in brackets go."""
    s = re.sub(r'\s*\([^)]*\)', '', norm_st(s)).strip()
    m = re.match(r'^(.+?)\s+' + TITLE + '$', s)
    return m.group(2) + ' ' + m.group(1) if m else s


# ---------- address index: municipal addresses and OSM street names ----------
addr = collections.defaultdict(dict)
streets = {}
for k0, v in sorted(AZ['A'].items()):
    st = abc(k0.split('|')[0])
    if not re.search('[א-ת]', st):
        continue
    n = x = y = 0
    L = []
    for i in range(0, len(v), 4):
        n += v[i]; x += v[i + 2]; y += v[i + 3]
        L.append((n, v[i + 1], x, y))
    M_ = ITM([q[2] for q in L], [q[3] for q in L])
    for (n, kn, _, _), xy in sorted(zip(L, M_), key=lambda q: (q[0][0], q[0][1])):
        if not n or (not inside(*xy) and dist_to_boundary(*xy) > 60):
            continue
        row = addr[st]
        if str(n) not in row:
            row[str(n)] = xy
        elif re.fullmatch('[א-ת]', kn) and math.dist(row[str(n)], xy) > 30:
            row.setdefault(str(n) + kn, xy)   # a lettered building away from the main one keeps its own entry
addr = {k: v for k, v in addr.items() if v}


def wnorm(w):
    w = w.replace('"', '').replace("'", '').replace('״', '').replace('׳', '')
    if len(w) > 3 and w[0] == 'ה':
        w = w[1:]
    return {'דויד': 'דוד', 'ככר': 'כיכר', 'קבוץ': 'קיבוץ', 'וייצמן': 'ויצמן', 'צהל': 'צהל'}.get(w, w)


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'דרך', 'הרב', 'דר', 'כיכר', 'ככר', 'סמטת', 'סימטת', 'פרופ', "פרופ'", 'גנרל', 'השופט', 'אלוף', 'ראל', 'הנביא', 'הנביאה'}


def key(s):
    s = re.sub(r'\([^)]*\)', ' ', s)
    ws = [w for w in re.split(r'[\s\-]+', clean(s).replace('״', '"').replace('׳', "'")) if w]
    ws = [w for w in ws if w.replace("'", '').replace('"', '') not in {q.replace('"', '').replace("'", '') for q in STOP}]
    return ' '.join(sorted(wnorm(w) for w in ws))


AK = {key(k) for k in addr}
# The municipality writes "family name first name" ("בגין מנחם"). Where OSM has the same words in another order, the OSM order is used.
OSMN = {}
for nm, rc, pl in labels_src:
    nm = norm_st(nm)
    if not re.search(r'\d', nm) and any(inside(*q) for q in (pl[0], pl[len(pl) // 2], pl[-1])):
        OSMN.setdefault(key(nm), nm)
byk = collections.Counter(key(k) for k in addr)
ren = {k: OSMN[key(k)] for k in addr if byk[key(k)] == 1 and key(k) in OSMN and OSMN[key(k)] != k and OSMN[key(k)] not in addr}
addr = {ren.get(k, k): v for k, v in addr.items()}
print('streets renamed to the OSM word order', len(ren), list(ren.items())[:12])
NEAR = collections.defaultdict(set)
for k, v in addr.items():
    for x, y in v.values():
        NEAR[(x // 60, y // 60)].add(k)


def same_street(nm, pl):
    """An OSM name that is a short or long form of a municipal street with houses along the same line."""
    w = set(key(nm).split())
    hit = collections.Counter()
    for x, y in pl[::max(1, len(pl) // 6)]:
        cx, cy = int(x // 60), int(y // 60)
        for k in set().union(*(NEAR.get((cx + i, cy + j), ()) for i in (-1, 0, 1) for j in (-1, 0, 1))):
            q = set(key(k).split())
            if w and q and (w <= q or q <= w or difflib.SequenceMatcher(None, key(nm), key(k)).ratio() > .8):
                hit[k] += 1
    return bool(hit)


# streets without house numbers: midpoint of the longest named OSM way inside the city
for nm, rc, pl in sorted(labels_src, key=lambda t: -sum(math.dist(a, b) for a, b in zip(t[2], t[2][1:]))):
    nm = norm_st(nm)
    if nm in streets or re.search(r'\d', nm) or key(nm) in AK or same_street(nm, pl):
        continue
    mid = pl[len(pl) // 2]
    if inside(*mid):
        streets[nm] = [round(mid[0]), round(mid[1])]
addr_out = {st: [[h, x, y] for h, (x, y) in sorted(v.items(), key=lambda kv: numkey(kv[0]))] for st, v in addr.items()}
streets = {k: v for k, v in streets.items() if k not in addr_out}


SK = collections.defaultdict(list)
for nm in set(addr_out) | set(streets):
    if nm not in SK[key(nm)]:
        SK[key(nm)].append(nm)


def best_street(st, hn=''):
    k = key(st)
    if k in SK:
        return sorted(SK[k], key=lambda n: (n not in addr_out, n))[0]
    k2 = k.replace(' ', '')
    for kk, v in SK.items():
        if kk.replace(' ', '') == k2:
            return v[0]
    w = set(k.split())
    longer = [n for kk, v in SK.items() for n in v if w and w <= set(kk.split()) and n in addr_out]
    if hn:
        longer = [n for n in longer if hn in addr[n]] or longer
    if len(longer) == 1:
        return longer[0]
    m = difflib.get_close_matches(k, list(SK), n=1, cutoff=0.84)
    if m:
        print('street fuzzy:', st, '->', SK[m[0]][0])
        return SK[m[0]][0]
    return None


# ministry spellings that the matching cannot resolve by itself
ALIAS = {}


def split_addr(a):
    a = clean(a).replace('״', '"').replace('׳', "'")
    m = re.match(r'^(.*?)\s*(\d+)\s*([א-ת](?=\s|$|/))?', a)
    if not m or not m.group(1):
        return a, ''
    return m.group(1).strip(' ,'), m.group(2) + (m.group(3) or '')


def geocode(a):
    """(x, y, approx, street) or None. approx 2 = nearby house number, 3 = street midpoint."""
    st, hn = split_addr(a)
    s2 = best_street(ALIAS.get(st, st), hn)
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
            return v[t[1]] + (2 if abs(t[0] - n) <= 6 else 3, s2)
        if nums:
            t = sorted(nums)[len(nums) // 2]
            return v[t[1]] + (3, s2)
    if s2 and s2 in streets:
        return tuple(streets[s2]) + (3, s2)
    return None


def phone(s):
    s = re.sub(r'[^\d-]', '', s or '')
    d = s.replace('-', '')
    if re.fullmatch(r'0[23489]\d{7}', d):
        return d[:2] + '-' + d[2:]
    if re.fullmatch(r'0[57]\d{8}', d):
        return d[:3] + '-' + d[3:]
    return ''


def phone_any(s):
    d = re.sub(r'\D', '', str(s or ''))
    if len(d) == 7:             # the municipal map drops the area code
        d = '04' + d
    if len(d) == 9 and d[0] == '5':
        d = '0' + d
    if len(d) == 8 and d[0] in '2389':
        d = '0' + d
    return phone(d)


# ---------- registration zones: state (r), state-religious (d) and Arab (a) ----------
# The municipality publishes a record per address and stream. The polygons are the Voronoi cells of the addresses, joined by school
# and cut to 300 m around the addresses.
import numpy as np
from scipy.spatial import Voronoi
from shapely.geometry import Polygon, Point, MultiPoint
from shapely.ops import unary_union
from shapely.strtree import STRtree

SAME = {'אהרן הרוא"ה בנים': 'אהרן הרא"ה'}   # the boys' and the girls' school have the same area and the same kindergartens
letters = lambda s: re.sub(r'[^א-ת0-9]', '', s or '')
ZP = collections.defaultdict(lambda: collections.defaultdict(set))   # stream -> point -> schools
ZG = collections.defaultdict(list)    # code -> [(stream, school)]
ZAGE = {}
CODE = {'10378': '103788', '576492': '576942'}   # codes that are cut or mistyped in the layer (by the kindergarten name)
OVER = set()                                    # kindergartens that the layer calls 'על אזורי'
KN = {r[0]: r[1] for r in RD('kg_list.json')}
for k0, v in AZ['Z'].items():
    meg, names, sems, _, school = [clean(q) for q in json.loads(k0)]
    k = {'ממלכתי': 'r', 'ממלכתי דתי': 'd', 'ממלכתי ערבי': 'a'}[meg]
    school = SAME.get(school, school)
    x = y = 0
    L = []
    for i in range(0, len(v), 2):
        x += v[i]; y += v[i + 1]
        L.append((x, y))
    for xy in ITM(*zip(*L)):
        ZP[k][xy].add(school)
    # "name ages \ name ages": the ages are matched to the code by the name in the official list
    NM = {}
    for q in names.split('\\'):
        m = re.match(r'^(.*?)\s*(\d)(?:\s*-\s*(\d))?\s*$', q.strip())
        if m and m.group(1):
            NM[letters(re.split(r'\s*[-(]', m.group(1))[0])] = ','.join(str(a) for a in range(int(m.group(2)), int(m.group(3) or m.group(2)) + 1))
    for sem in re.findall(r'\d{5,6}', sems):
        sem = CODE.get(sem, sem)
        if (k, school) not in ZG[sem]:
            ZG[sem].append((k, school))
        n = letters(KN.get(sem, ''))
        for q, a in NM.items():
            if q and n and (q == n or n.startswith(q) or q.startswith(n)):
                ZAGE[sem] = a
        if n and any('על אזורי' in q and letters(re.split(r'\s*[-(]|\s\d', q.strip())[0]) == n for q in names.split('\\')):
            OVER.add(sem)
CITYP = unary_union([Polygon(r).buffer(0) for r in BR])
zones, ZCHK = [], []
for k in 'rda':
    pt = ZP[k]
    two = collections.Counter(tuple(sorted(v)) for v in pt.values() if len(v) > 1)
    print('zone points', k, len(pt), 'with two schools', two)
    xy = [p for p in pt if inside(*p) or dist_to_boundary(*p) < 60]
    arr = np.array(xy + [(-40000, -40000), (40000, -40000), (40000, 40000), (-40000, 40000)], float)
    vor = Voronoi(arr)
    cells = collections.defaultdict(list)
    for i, p in enumerate(xy):
        reg = vor.regions[vor.point_region[i]]
        if -1 in reg or len(reg) < 3:
            continue
        c = Polygon(vor.vertices[reg])
        cells[' / '.join(sorted(pt[p]))].append((c, p))
    for sch, L in sorted(cells.items()):
        near = unary_union([Point(p).buffer(300, 6) for _, p in L])
        g = unary_union([c.buffer(.05) for c, _ in L]).intersection(near).intersection(CITYP).buffer(12, join_style=2).buffer(-12, join_style=2)
        parts = [q for q in (g.geoms if hasattr(g, 'geoms') else [g]) if q.geom_type == 'Polygon' and q.area > 6000]
        rs = []
        for q in parts:
            rs.append(enc(dp(list(q.exterior.coords), 4)))
            rs += [enc(dp(list(h.coords), 4)) for h in q.interiors if Polygon(h).area > 15000]
        rs = [r for r in rs if len(r) >= 8]
        if rs:
            zones.append({'n': 'אזור רישום ' + sch.replace(' / ', ' או '), 'city': 'r', 'k': k, 'r': rs})


def dec_(r):
    o, x, y = [], 0, 0
    for i in range(0, len(r), 2):
        x += r[i]; y += r[i + 1]; o.append((x, y))
    return o


ZD = [(z['k'], z['n'][11:], [dec_(r) for r in z['r']]) for z in zones]
zone_at = lambda x, y, k: next((n for kk, n, rs in ZD if kk == k and sum(pip(x, y, r) for r in rs) % 2), None)
for k in 'rda':
    S = [p for i, p in enumerate(sorted(ZP[k])) if i % 12 == 0 and inside(*p)]
    got = [(zone_at(*p, k), ' או '.join(sorted(ZP[k][p]))) for p in S]
    print('zone check', k, len(S), 'right', sum(a == b for a, b in got), 'none', sum(a is None for a, _ in got), 'wrong', sum(a is not None and a != b for a, b in got))
print('zones', len(zones), 'size', len(json.dumps(zones, ensure_ascii=False)))

# ---------- points ----------
pts = []
LL = lambda g: P(g[1], g[0])


def add(p):
    x, y = p['x'], p['y']
    if not p.get('noLoc') and not p.get('out') and not inside(x, y) and not (p.get('src') != 'o' and dist_to_boundary(x, y) < 250):
        print('outside, dropped:', p['c'], p['n'], p.get('a'))
        return False
    p['city'] = 'r'
    if not p.get('noLoc') and not p.get('out'):
        p['hood'] = hood_at(x, y)
    q = {k: v for k, v in p.items() if v not in (None, '', [])}
    pts.append(q)
    return q


same_pt = collections.Counter()


def spread(x, y):
    """Places that share a point are spread a few metres apart so each can be tapped."""
    k = same_pt[(x, y)]; same_pt[(x, y)] += 1
    if k:
        r = 5 + 4 * ((k - 1) // 6)
        return round(x + r * math.cos(k * 1.05)), round(y + r * math.sin(k * 1.05))
    return x, y


def fix(s):
    """Spacing that the PDF breaks around quotation marks, and municipal null values."""
    s = clean(s).replace('<Null>', '')
    s = re.sub(r"\s*(['\"])\s+(?=[א-ת])", r'\1', s) if re.search(r"\s['\"]\s", s) else s
    return re.sub(r'\(\s+', '(', re.sub(r'\s+\)', ')', re.sub(r'\s+-\s+', '-', s))).strip(' .,')


# kindergartens. The official list (263 rows), the registration layer (ages by class), the municipal map (points, phones,
# recognized kindergartens with ages) and the registry (stream, sector, status).
REG = [r for r in RD('reg.json')['result']['records'] if r['SHEM_RASHUT'] == 'חיפה']
RK = {str(r['SEMEL_MOSAD']): r for r in REG if r['TEUR_TAT_SUG_MISGERET'] == 'גן ילדים'}
RXY = dict(zip([str(r['SEMEL_MOSAD']) for r in REG], ITM([r['X'] or 0 for r in REG], [r['Y'] or 0 for r in REG])))
GK = {str(a['Inst_Semel']): (a, g) for a, g in G['gan']}
SPT = {'תקשורתי': 'תקשורת', 'מעוכבי התפתחות': 'עיכוב התפתחותי', 'כבדי שמיעה': 'כבדי שמיעה', 'רגשי התנהגותי': 'קשיים רגשיים והתנהגותיים'}
LAGE = {'טרום': '3,4', 'תלת גילאי': '3,4,5', 'חובה': '5', 'חובה - משולב': '5'}
# above-area kindergartens on the city's registration page: תור, גן שלנו, the two bilingual ones, גן משחק
ABOVE = {'448720', '171207', '765875', '792523', '576942'}
listed, far, agediff, nozone = set(), [], [], []


def gname(n):
    n = fix(n)
    n = re.sub(r'^0?\d{1,2}\s*-\s*', '', n)
    return n if re.match(r'(גן|הגן|גני|בית)\b', n) else 'גן ' + n


def place(sem, a):
    if sem in GK:
        x, y = LL(GK[sem][1])
        g = geocode(a)
        if g and not g[2] and math.dist(g[:2], (x, y)) > 300:
            # in all these cases the registry also puts the kindergarten away from the point on the map: the address wins
            far.append((sem, a, round(math.dist(g[:2], (x, y)))))
            return g[0], g[1], None
        return x, y, None
    g = geocode(a)
    q = RXY.get(sem)
    if g and not g[2]:
        return g[0], g[1], None
    if q and inside(*q):
        return q[0], q[1], 2
    return (g[0], g[1], g[2]) if g else (0, 0, None)


for sem, n, a, age, typ in RD('kg_list.json'):
    ga = GK.get(sem, ({}, 0))[0]
    if sem in listed:       # one code is printed twice in the list, on two kindergartens
        print('code twice in the official list:', sem, n, a); ga = {}; dup = True
    else:
        dup = False
    listed.add(sem)
    a2 = fix(ga.get('Address')) or fix(a)
    typ = clean(typ).replace('מ . ערבי', 'ערבי')
    arab = typ.startswith('ערבי')
    spk = next((v for q, v in SPT.items() if q in typ), None)
    base = 'ממלכתי ערבי' if arab else 'ממלכתי דתי' if 'דתי' in typ or RK.get(sem, {}).get('TEUR_PIKOH1') == 'ממלכתי דתי' else 'ממלכתי'
    x, y, ap = place('' if dup else sem, fix(a) if dup else a2)
    if dup:     # the municipal map still has the previous kindergarten of this address
        x, y = LL(GK['405506'][1])
        ap = None if a == 'קיסריה 4' else (geocode(fix(a)) or (0, 0, 2))[2] or None
    x, y = spread(x, y)
    ag = LAGE[clean(age)]
    if not spk and sem in ZAGE:
        if ZAGE[sem] != ag:
            agediff.append((sem, n, age, ZAGE[sem]))
        ag = ZAGE[sem]
    zn = None
    if spk:
        zn = 'לא לפי אזור, בהחלטה של ועדת זכאות ואפיון'
    elif sem in OVER or sem in ABOVE:
        zn = 'על־אזורי'
    elif ZG.get(sem):
        zn = ', '.join(s for _, s in ZG[sem])
    else:
        nozone.append((sem, n)); zn = 'לא מופיע במפת אזורי הרישום, לבירור במחלקת הגנים'
    ph = phone_any(ga.get('Inst_tel'))
    add({'c': 'gan', 'x': x, 'y': y, 'n': gname(n), 'a': a2, 'num': None if dup else sem, 'age': ag, 'meg': base + (', חינוך מיוחד: ' + spk if spk else ''),
         'ph': '' if ph.startswith('05') else ph, 'zn': zn, 'sp': 1 if spk else None, 'approx': ap, 'src': 'g'})
other = collections.Counter()
for sem, r in sorted(RK.items()):
    if sem in listed:
        continue
    ga = GK.get(sem, ({}, 0))[0]
    off = r['TEUR_MAMAD'] == 'רשמי'
    sp = r['TEUR_SUG_CHINUCH'] == 'מיוחד'
    base = 'ממלכתי ערבי' if r['TEUR_MIGZAR'] == 'ערבי' else r['TEUR_PIKOH1']
    n = clean(ga.get('Inst_Name')) or clean(r['SHEM_MOSAD'])
    if re.fullmatch(r'\d+', n):
        n = 'גן ילדים, סמל מוסד ' + sem
    ages = clean(ga.get('Inst_Ages'))
    # the map writes the same ages for every official kindergarten, so there they say nothing
    ag = '' if off else ','.join({'חובה': '5'}.get(q, q) for q in re.findall(r'[345]|חובה', ages))
    a = fix(ga.get('Address'))
    if ga:
        x, y, ap = place(sem, a)
    else:
        x, y = RXY[sem]
        ap = None if 'מספר בית' in r['TEUR_STATUS_GEOCODE'] else 2
    x, y = spread(x, y)
    ph = phone_any(ga.get('Inst_tel'))
    other[(off, bool(ga), base)] += 1
    add({'c': 'gan', 'x': x, 'y': y, 'n': gname(n), 'a': a, 'num': sem, 'age': ag, 'ph': '' if ph.startswith('05') else ph,
         'meg': base + (', חינוך מיוחד' if sp else '') + ('' if off else ', מוכר שאינו רשמי'),
         'zn': (', '.join(s for _, s in ZG[sem]) if ZG.get(sem) else 'לא מופיע ברשימת הגנים של העירייה לתשפ״ז, לבירור במחלקת הגנים') if off else 'לא לפי אזור. הרישום דרך הגן, ואחריו בעירייה',
         'sp': 1 if sp else None, 'approx': ap, 'src': 'g' if ga else 'i'})
print('kg listed', len(listed), 'other', dict(other))
print('kg only on the municipal map, not shown:', [(s, clean(GK[s][0]['Inst_Name']), clean(GK[s][0]['Address'])) for s in GK if s not in RK and s not in listed])
print('kg point far from address', far); print('ages: list against zone layer', len(agediff), agediff[:12]); print('state kg without zone', nozone)
print('zone codes not shown', [(s, ZG[s]) for s in ZG if s not in listed and s not in RK])

# daycares: Education Ministry (code 40006), by address, else by the registry point
RDC = {str(r['SEMEL_MOSAD']) for r in REG if r['TEUR_TAT_SUG_MISGERET'] == 'מעון יום'}
M = [m for m in RD('meonot.json')['list'] if m['codE_YISHUV_MISGERET'] == 40006]
print('registry daycares that the supervised list does not have', len(RDC - {str(m['semeL_MISGERET_IRGUNIT']) for m in M}))
for m in sorted(M, key=lambda m: m['semeL_MISGERET_IRGUNIT']):
    sem = str(m['semeL_MISGERET_IRGUNIT'])
    hn = str(m['mispaR_BAIT'] or '').strip()
    a = (clean(m['rechoV_MISGERET']) + ' ' + ('' if hn == '0' else hn)).strip()
    g = geocode(a); q = RXY.get(sem) if sem in RDC else None
    q = q if q and inside(*q) else None
    d = round(math.dist(g[:2], q)) if g and q else None
    if d is None or d > 250 or g[2]:
        print('daycare', sem, a, '->', g, 'registry', q, d)
    if q and (not g or g[2]):
        g = q + (2, '')
    n = re.sub(r'^עמותת\s+', '', re.sub(r'\s*בע"מ\s*$', '', clean(m['sheM_MISGERET_IRGUNIT']))).strip(' -')
    p = {'c': 'daycare', 'n': n, 'a': a, 'st': clean(m['teuR_STATUS_RISHUY']), 'own': clean(m['sheM_BAALUT']),
         'ph': phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON'])) if m.get('telephonE_MAON') else '',
         'sem': sem, 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e'}
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if 'צו הפסקה' in (m.get('teuR_SHLAV_TIPUL') or ''):
        p['warn'] = 1
    if g:
        p['x'], p['y'] = spread(g[0], g[1]); p['approx'] = g[2] or None
    else:
        p['x'], p['y'], p['noLoc'] = 0, 0, 1
    add(p)

# tipat halav: Health Ministry, in the city plus stations within 1.2 km outside it (out:1, oc)
DAYS = 'אבגדהוש'
for t in RD('tipot.json'):
    if not t.get('yCordinate') or not t.get('xCordinate') or t.get('close'):
        if clean(t['cityName']) == 'חיפה':
            print('tipa without a point or closed', t['stationName'], t['streetName'], t.get('close'))
        continue
    x, y = P(t['yCordinate'], t['xCordinate'])
    cn = clean(t['cityName'])
    ins = inside(x, y) or cn == 'חיפה'
    if not ins and (dist_to_boundary(x, y) > 1200 or clean(t.get('status')) == 'סגור'):
        continue
    hrs = []
    for o in t.get('openingTimes') or []:
        iv = ', '.join(w['intervalOfTime'] for w in o.get('workingHours') or [] if w.get('intervalOfTime'))
        if iv and 1 <= o['dayNumber'] <= 7:
            hrs.append(DAYS[o['dayNumber'] - 1] + ' ' + iv)
    ad = (clean(t['streetName']).strip(' ,') + ' ' + clean(str(t.get('buildingNum') or ''))).strip()
    p = {'c': 'tipa', 'x': x, 'y': y, 'n': clean(t['stationName']), 'a': ad, 'own': clean(t['ownerShip']), 'ph': '*5400' if clean(t.get('phone1')) == '5400' else clean(t.get('phone1')),
         'st': clean(t.get('status')), 'h': ' | '.join(hrs), 'src': 'm'}
    if any(q['c'] == 'tipa' and q['n'] == p['n'] and math.dist((q['x'], q['y']), (x, y)) < 30 for q in pts):
        continue
    if not ins:
        p['out'] = 1; p['oc'] = cn
    else:
        g = geocode(ad)
        if g and not g[2] and math.dist(g[:2], (x, y)) > 250:
            print('tipa far from its address', p['n'], ad, round(math.dist(g[:2], (x, y))))
    add(p)
print('municipal tipa without a ministry station within 200 m', [a for a, g in G['tipa'] if not any(q['c'] == 'tipa' and math.dist((q['x'], q['y']), LL(g)) < 200 for q in pts)])

# playgrounds: the municipal list, then OpenStreetMap playgrounds more than 60 m away
OSMP = [(e['tags'], Pf(*ecenter(e))) for e in GRN.values() if e.get('tags') and ecenter(e)]
OPL = [xy for t, xy in OSMP if t.get('leisure') == 'playground']
KG = [(p['x'], p['y']) for p in pts if p['c'] == 'gan']
play_pts = []
HEB = re.compile('[א-ת]')


def sname(n):
    """A municipal name that is a street, in the word order of the address index."""
    n = fix(n)
    if re.fullmatch(r'\d+', n):
        return 'גן שעשועים'
    return n if re.match(r'(גן|פארק|כיכר)\b', n) else 'גן שעשועים ' + (best_quiet(n) or n)


def best_quiet(n):
    k = key(abc(n))
    return sorted(SK[k], key=lambda q: (q not in addr_out, q))[0] if k in SK else None


for a, g in G['play']:
    x, y = LL(g)
    if any(math.dist((x, y), q) < 15 for q in play_pts):
        continue
    if add({'c': 'play', 'x': x, 'y': y, 'n': sname(a['NAME_']), 't': 'גן שעשועים, לפי העירייה', 'src': 'g'}):
        play_pts.append((x, y))


def gclean(n):
    n = fix(n)
    n = re.sub(r"^(?:ירד מאחזקה\s*-?\s*)?גן\s+\d+\s*", '', n).replace("''", '"')
    n = re.sub(r'(^|\s)(ציבורי(?: וכושר)?|שצ"?פ|מתחם.*|שטח.*|חיפה.*|\d+.*|ב\'$|מתם)(?=\s|$)', ' ', n)
    n = fix(n.replace('\\', '/')).strip(' -/')
    return re.split(' לשעבר | סוף הרחוב|/ ', n)[0].replace(' נגיש', '').replace('בית ספר-', 'ליד בית הספר ')


# the numbered public gardens: a playground where OpenStreetMap also has one next to it, otherwise a garden
SZ, gone = [], 0
for a, g in G['shazap']:
    raw = clean(a['AtarName']); xy = LL(g)
    if re.search('מאחזקה|באחזקה|בתחזוקה', raw):
        gone += 1; continue
    if any(math.dist(xy, q) < 90 for q in play_pts):
        continue
    n = gclean(raw)
    if any(math.dist(xy, q) < 60 for q in OPL) or 'נינג' in raw or 'נדנדות' in raw:
        if add({'c': 'play', 'x': xy[0], 'y': xy[1], 'n': 'גן שעשועים ' + n if not re.match(r'(גן|פארק)\b', n) else n, 't': 'גן שעשועים, לפי העירייה', 'src': 'g'}):
            play_pts.append(xy)
    else:
        SZ.append((n, xy))
print('public gardens the city no longer maintains, not shown', gone, '| gardens from the numbered list', [n for n, _ in SZ])
for t, (x, y) in OSMP:
    if t.get('leisure') != 'playground' or t.get('access') in ('private', 'no', 'customers') or not inside(x, y):
        continue
    if any(math.dist((x, y), q) < 60 for q in play_pts) or any(math.dist((x, y), q) < 30 for q in KG):
        continue
    nm = clean(t.get('name:he') or t.get('name'))
    if add({'c': 'play', 'x': round(x), 'y': round(y), 'n': nm if HEB.search(nm) else 'גן שעשועים', 'src': 'o'}):
        play_pts.append((x, y))

# gardens: named gardens, groves and promenades of the gardening layer, the numbered list, dog parks, then named OSM parks
g_pts = []


def add_garden(x, y, n, t, src, gap, a=''):
    if a and any(q.get('a') == a and q['c'] == 'garden' and math.dist((q['x'], q['y']), (x, y)) < 400 for q in pts):
        return
    if any(math.dist((x, y), q[:2]) < gap or (q[2] == n and n != 'גינה ציבורית' and math.dist((x, y), q[:2]) < 400) for q in g_pts):
        return
    if add({'c': 'garden', 'x': round(x), 'y': round(y), 'n': n, 'a': a, 't': t, 'src': src}):
        g_pts.append((x, y, n))


kind = lambda n: next((k for k in ('פארק', 'חורשה', 'טיילת', 'מצפור') if n.startswith(k[:4])), 'גינה ציבורית')
GN = []
for a, g in G['gar']:
    raw = fix(a['ShemObject'])
    if not re.match(r'(ה?גן|גינה|גינת|פארק|חורשה|חורשת|טיילת|מצפור)\b', raw) or re.match('גן (ילדים|משחק|חדש)|חורשה ב', raw) or 'בית הקברות' in raw or 'בי"ס' in raw:
        continue
    where = re.match(r"(?:גן|גינה)\s+((?:ב|ליד|מול|מאחורי|בין|על יד|מאחרי)(?:רח'|צומת|כניסה|\s).*)$", raw)
    if where:
        w = re.sub(r"^ברח'", "רחוב", where.group(1))
        GN.append((1, 'גינה ציבורית', LL(g), w)); continue
    n = re.split(r'\s*[+(]|\s*/\s*|\s+-\s*|-\s+|,', clean(a['ShemObject']))[0]
    n = re.sub(r'\s+(\d[\d\s,-]*|חדש.*|א\+ב)$', '', fix(n))
    n = re.sub(r"( רח'| ציבורי)(?= )", '', re.split(' ורחבת| אבא חושי-', n)[0])
    if 'ביכ"נ' in n or 'מתחת' in n:
        n = 'גינה ציבורית'
    if n in ('גן', 'חורשה', 'גינה', 'טיילת', 'מצפור'):
        continue
    GN.append((0, n, LL(g), ''))
for w, n, (x, y), a in sorted(GN, key=lambda q: (q[0], q[1])):
    add_garden(x, y, n, kind(n) + ', לפי העירייה', 'g', 50, a)
for n, (x, y) in SZ:
    n = n if re.match(r'(גן|פארק|חורשת|טיילת)\b', n) else 'גן ' + n if n else 'גינה ציבורית'
    add_garden(x, y, n, 'גינה ציבורית, לפי העירייה', 'g', 60)
for a, g in G['dog']:
    x, y = LL(g)
    add({'c': 'garden', 'x': x, 'y': y, 'n': 'גינת כלבים ' + fix(a['Name']).replace('.', ', '), 'a': fix(a['FullAddres']), 't': 'גינת כלבים, לפי העירייה', 'src': 'g'})
for t, (x, y) in OSMP:
    nm = clean(t.get('name:he') or t.get('name')).replace('\\', ', ')
    if t.get('leisure') not in ('park', 'garden') or t.get('access') in ('private', 'no') or not HEB.search(nm) or not inside(x, y):
        continue
    if re.search('ספורטיון|מגרש|^חוף|סיגליות|העיזים|שעשועים|טכניון', nm):
        continue
    add_garden(x, y, nm, kind(nm), 'o', 80)

# community centres: the list on the city site (https://www.haifa.muni.il/culture/community-centers/), then the libraries
CC = [l.split('|') for l in '''מרכז קהילתי נווה דוד|המלך יהושפט 6|04-8380816
מרכז קהילתי קריית שמואל|דב פרומר 15|04-6293316
מרכז קהילתי בית נגלר|יצחק בן-צבי 14|04-8724694
מרכז קהילתי בית היינה|הקונגרס 43א|04-8413735
מתנ"ס הדר|ירושלים 29|04-6662703
מתנ"ס הדר, שלוחת בית"ר|בית"ר 8|04-6662713
מתנ"ס הדר, שלוחת טבריה|טבריה 15|04-8507785
מרכז קהילתי עבאס|עבאס 56|04-8511778
מרכז קהילתי אחווה|קיסריה 20|04-8738779
מתנ"ס הדר, אתנחתא|השילוח 1|04-6662711
בית הקהילות|מסדה 6|04-6657667
מרכז קהילתי יודפת|יודפת 11|04-8485805
מרכז קהילתי בית אבא חושי|אבא הלל סילבר 71|04-8227850
מרכז קהילתי נווה שאנן|התיכון 39|04-8226517
מתנ"ס נווה יוסף|הרב משאש 1א|04-8129200
הבית הירוק|יוסף וינר 1|04-8677996
בית מגנצה|חטיבת כרמלי 42א|04-8129222
מרכז קהילתי חליסה|הירדן 23|04-8231191
מרכז קהילתי כבאביר|אלמהדי 12|054-8046544
מרכז קהילתי בית יד לבנים|הירקון 48|04-8254386
מרכז קהילתי בית מילר|שושנת הכרמל 6|04-8379653
מרכז קהילתי בית אל|בית אל 3|04-8596571
מרכז קהילתי פאני קפלן|הרותם 1|04-8599172
מרכז קהילתי קריית אליעזר|מאירהוף 8|04-8267437
מרכז קהילתי בת גלים|העלייה השנייה 45|04-8515196
מרכז קהילתי קלור עין הים|יאיר שטרן 20|04-8554392
בית לגדול טוב|בר רב האי דוד 15|04-8597918
מרכז רות|בודנהיימר 30|
מתנ"ס רמת אלון|זאב וילנאי 2|04-8325853
מתנ"ס רמת אשכול|ראול ולנברג 11|04-6806957
מתנ"ס רמת ספיר|גוט לוין 22א|04-8328505
מתנ"ס רמת בגין|סורוקה 35|04-6214192'''.split('\n')]
CMG = [(fix(a['Name']), re.sub(r"^רח'\s*(שד'\s*)?", '', fix(a.get('Address'))), LL(g)) for a, g in G['comm']]
CM = []
for n, a, ph in CC:
    g = geocode(a)
    st, hn = split_addr(a)
    u = next((q for q in CMG if re.sub(r'\D', '', split_addr(q[1])[1]) == re.sub(r'\D', '', hn) and set(key(split_addr(q[1])[0]).split()) & set(key(st).split())), None)
    if u and g and math.dist(u[2], g[:2]) > 120:
        print('community far', n, a, g, u)
    if u and (not g or g[2]):
        g = u[2] + (0, '')
    if not g:
        print('COMMUNITY WITHOUT A POINT', n, a); continue
    CM.append({'c': 'comm', 'x': g[0], 'y': g[1], 'n': n, 'a': a, 'ph': ph, 't': 'מתנ"ס' if n.startswith('מתנ"ס') else 'מרכז קהילתי', 'approx': g[2] or None, 'src': 'g',
               'web': 'https://www.haifa.muni.il/culture/community-centers/'})
    if n == 'מרכז רות':
        CM[-1]['t'] = 'מרכז קהילתי. לפי העירייה סגור לרגל עבודות הנגשה, נבדק ב־31.12.2026'
    if g[2]:
        print('community approx', n, a, g)
for a, g in G['lib']:
    n = clean(a['Name']); x, y = LL(g)
    h = re.sub(r"(^|\s)ימי\s+", ' ', clean(a['Hours'])).strip(' ,')
    if 'סגורה' in h:
        h = ''
    h = re.sub(r"([א-ו])'\s+(?=[א-ו]'|\d)", r"\1', ", h); h = re.sub(r"', (?=\d)", "' ", h); h = re.sub(r"(\d)\s+(?=[א-ו][', ])", r'\1 | ', h)
    q = {'c': 'comm', 'x': x, 'y': y, 'n': n if 'ספרי' in n else 'ספריית ' + n, 'a': re.sub(r"^רח'\s*|\s*בחיפה$", '', fix(a['FullAddres'])), 't': 'ספרייה, לפי העירייה',
         'h': h, 'ph': phone_any(a['Phone']) if a['Phone'] else '', 'src': 'g'}
    if 'אמל"י' in n:
        q['t'] = 'ספרייה. לפי העירייה סגורה לקהל בגלל מעבר למקום חדש'
    CM.append(q)
# free activities for parents with children up to 3 (https://www.haifa.muni.il/culture/young/parents/)
FREE = 'בחינם ובהרשמה מראש בעמוד הפייסבוק של המקום'
for n, t in (('מרכז קהילתי בית אבא חושי', '"זמן משוטף": סדנאות ומפגשים להורים עם ילדים עד גיל 3, ' + FREE),
             ('מרכז קהילתי בית נגלר', '"חיימוש": פעילויות להורים עם ילדים עד גיל 3 והרצאות להורים, ' + FREE)):
    next(q for q in CM if q['n'] == n)['chug'] = t
g = geocode('חורב 14')
assert not g[2]
CM.append({'c': 'comm', 'x': g[0], 'y': g[1], 'n': 'חורב 14, המקום להורים צעירים', 'a': 'חורב 14', 't': 'מתחם עירוני למשפחות צעירות, מהיריון ועד גיל 3',
           'chug': 'הרצאות, אירועים וסדנאות, ' + FREE, 'web': 'https://www.haifa.muni.il/culture/young/parents/', 'src': 'g'})
for q in CM:
    q['x'], q['y'] = spread(q['x'], q['y'])
    add(q)

# shelters. The public shelter map on the city site is the list of places; the municipal layer adds stairs, access and capacity.
KM = collections.defaultdict(list)
for f in re.split('<Folder>', open(os.path.join(RAW, 'sh.kml'), encoding='utf-8').read())[1:]:
    k = re.search('<name>(.*?)</name>', f)[1]
    for p in re.findall(r'<Placemark>(.*?)</Placemark>', f, re.S):
        tx = lambda t: clean(html.unescape(re.sub(r'<!\[CDATA\[|\]\]>|<br\s*/?>', ' ', (re.search(rf'<{t}>(.*?)</{t}>', p, re.S) or ['', ''])[1])))
        lon, lat = [float(v) for v in re.search(r'<coordinates>\s*([\d.,]+)', p)[1].split(',')[:2]]
        KM[k].append({'n': tx('name'), 'd': tx('description'), 'xy': P(lat, lon), 'u': 0})
SH = [(clean(a['Migun_Type']), fix(a['Migun_Name']), fix(a['Migun_FullAddress']), clean(a['Remarks']).replace('<Null>', ''), LL(g)) for a, g in G['shel']]


def rem(s):
    s = re.sub(r'טלפון[^0-9]*0\d[\d-]+|0\d-?\d{7}', '', s).replace('⬅', ', ').replace('״', '"').replace('–', '-').replace('שכבת י', 'כיתות י')
    s = re.sub(r'כמות כניסות: (\d)', lambda m: 'כניסה אחת' if m[1] == '1' else m[1] + ' כניסות', clean(s)).strip(' ,.')
    return s + ')' if s.count('(') > s.count(')') else s


num = lambda s: (re.search(r'\d+(?:\s?א(?=\'))?', s) or [''])[0].lstrip('0').replace(' ', '')
kn = {num(k['n']): k for k in KM['מקלטים']}
only_layer, moved = [], []
for ty, n, a, r, xy in SH:
    if ty == 'מקלט ציבורי':
        k = kn.get(n)
        if k:
            k['u'] = 1
            if math.dist(k['xy'], xy) > 80:
                moved.append((n, a, k['n'], round(math.dist(k['xy'], xy))))
        else:
            only_layer.append((n, a))
        r = rem(r) or (rem(k['d']) if k else '')
        r += '' if k else ('. ' if r else '') + 'לא מופיע במפת המקלטים שבאתר העירייה'
        add({'c': 'shelter', 'x': xy[0], 'y': xy[1], 'n': 'מקלט ' + n, 'a': a, 't': 'מקלט ציבורי' + ('. ' + r if r else ''), 'src': 'g'})
print('public shelters only in the layer', only_layer, '| only on the shelter map', [k['n'] for k in KM['מקלטים'] if not k['u']], '| apart', moved)
for k in KM['מקלטים']:
    if not k['u']:
        m = re.match(r'מקלט\s+(\S+)\s*-\s*(.*)', k['n'])
        add({'c': 'shelter', 'x': k['xy'][0], 'y': k['xy'][1], 'n': 'מקלט ' + m[1].lstrip('0') if m else k['n'], 'a': m[2] if m else '', 't': 'מקלט ציבורי' + ('. ' + rem(k['d']) if k['d'] else ''), 'src': 'g'})
LAY = {'חניונים': ('חניון תת-קרקעי',), 'בתי ספר': ('מקלט בית ספרי', 'בית ספר (מתקן קליטה)'), 'תחנות כרמלית': ('תחנת כרמלית',), 'מיגוניות': ('מיגונית',)}
TY = {'חניונים': 'חניון תת־קרקעי שמשמש מחסה', 'בתי ספר': 'מקלט בבית ספר', 'תחנות כרמלית': 'תחנת כרמלית שמשמשת מחסה', 'מיגוניות': 'מיגונית'}
sw = lambda s: set(re.findall('[א-ת"]{3,}', s)) - {'בית', 'ספר', 'חניון', 'תיכון', 'יסודי', 'מיגונית', 'כרמלית', 'הכרמלית', 'תחנת'}
nomatch = []
for f, tys in LAY.items():
    for k in KM[f]:
        C = [q for q in SH if q[0] in tys and math.dist(q[4], k['xy']) < 200]
        C.sort(key=lambda q: (-len(sw(q[1]) & sw(k['n'])), math.dist(q[4], k['xy'])))
        q = C[0] if C and (sw(C[0][1]) & sw(k['n']) or math.dist(C[0][4], k['xy']) < 70) else None
        if not q:
            nomatch.append((f, k['n'], k['d'][:40]))
        a = re.sub(r'\s*\((?:ה?כניסה|מ?קומה)[^)]*\)?', '', q[2] if q else k['d']).strip()
        m = None if q else re.match(r"^(.*?\d+(?:\s?[א-ת]')?)[\s,.]+(.{6,})$", a) if not a.startswith('2 כניסות') and '/' not in a else None
        if m:
            a = m[1]
        a = '' if len(a) > 70 else a
        fl = re.search(r'\((מ?קומה[^)]*)\)', k['d'])
        note = ['מקלט במוסד עירוני' if re.search('יד לבנים$|אגף החינוך', k['n']) else TY[f]]
        if m:
            note.append(m[2].strip(' .'))
        if fl:
            note.append('מקומה מינוס ' + re.search(r'\d', fl[1])[0])
        r = rem(q[3]) if q else ''
        if r and not r.startswith("מס' קומות"):
            note.append(r)
        nm = clean(k['n']).replace('–', '-')
        if 'סגור לשיפוצים' in nm:
            nm = nm.replace('סגור לשיפוצים -', '').strip(); note.insert(0, 'סגור לשיפוצים לפי העירייה, נבדק ב־31.12.2026')
        add({'c': 'shelter', 'x': k['xy'][0], 'y': k['xy'][1], 'n': nm if f != 'תחנות כרמלית' or 'תחנת' in nm else 'תחנת ' + nm, 'a': a if a != nm else '', 't': '. '.join(note), 'src': 'g'})
print('on the shelter map without details in the layer', nomatch)

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})


# ---------- walking network ----------
Q = 2.5
key = lambda p: (round(p[0] / Q), round(p[1] / Q))
cnt = collections.Counter()
ways = []
for w in walk_ways:
    if not any(inbb(x, y) for x, y in w):
        continue
    ks = [key(p) for p in w]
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
    mid = dp(seg, 2.5)[1:-1]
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
print('roads', len(roads), 'green', len(green), 'labels', len(labels), 'streets idx', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('walk nodes', len(keep), 'of', len(JX), 'edges', len(e_out))
print('sizes', len(json.dumps(data, ensure_ascii=False, separators=(',', ':'))), len(json.dumps({'j': j, 'e': e_out}, separators=(',', ':'))))
