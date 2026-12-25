"""Build the Tel Aviv-Yafo data and walk blocks from raw sources.
Usage: python3 tools/telaviv_build.py RAW_DIR OUT_DIR
Sources, collected on 24.12.2026 (project files: נתונים/תל-אביב-יפו-GIS-OSM-24.12.2026.tar.gz):
- gis.json: the municipal GIS, https://gisn.tel-aviv.gov.il/arcgis/rest/services/IView2/MapServer, by layer id:
  460 kindergartens תשפ"ז, 624 recognised daycares, 551 green areas (polygons), 696 playgrounds, 961 community gardens,
  586 dog parks, 820 early-childhood play rooms (משחקיות), 553 community institutions, 745 culture, 886 parent-child centres,
  592 shelters, 511 neighbourhoods, 890 city boundary, 793/791/792 registration zones of the state, state-religious and Arab
  elementary schools. Since תשפ"ו kindergarten registration follows the school zones
  (https://www.tel-aviv.gov.il/Residents/Education/Pages/KRegistration.aspx). Staff names and emails were removed from the raw files.
- addr.json: layer 527, addresses [street, number, entrance, lon, lat]. school_labels.json: layer 987, the school of every address
  (used only to decide which zone comes first where two zones overlap).
- osm.json: OpenStreetMap through Overpass (hw, gr, poi). bbox 32.020,34.725,32.155,34.860.
- kg_list.json: the official kindergarten list of the city site (KindergartenList.aspx): ages, registration area, after-school operator.
- meonot.json (Education Ministry daycares, city code 50005) and tipot.json (Health Ministry stations, whole country).
Page weight: this is the largest city, so roads, green areas and the walking network are kept only up to MARGIN metres outside
the boundary, and house entrances are merged into their house number.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib

RAW, OUT = sys.argv[1], sys.argv[2]
RD = lambda f: json.load(open(os.path.join(RAW, f), encoding='utf-8'))
G, O = RD('gis.json'), RD('osm.json')
LAT0, LON0 = 32.08, 34.79
MARGIN = 500
CO = math.cos(math.radians(LAT0)) * 111320
P = lambda lat, lon: (round((lon - LON0) * CO), round((lat - LAT0) * 110540))
Pf = lambda lat, lon: ((lon - LON0) * CO, (lat - LAT0) * 110540)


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


def grings(g):  # esri polygon (lon/lat) to metric rings
    return [[Pf(p[1], p[0]) for p in r] for r in g['rings']]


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




# ---------- boundary (municipal, layer 890) ----------
BR = [dp(r, 3) for r in grings(G['890'][0]['g']) if len(r) > 10]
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

# ---------- neighbourhoods (layer 511; the source stores some names with the punctuation reversed) ----------
HFIX = {"'נאות אפקה ב": "נאות אפקה ב'", "'נאות אפקה א": "נאות אפקה א'", "(יפו ד' (גבעת התמרים": "יפו ד' (גבעת התמרים)", "'תכנית ל": "תכנית ל'",
        "'רמת אביב ג": "רמת אביב ג'", 'יפו העתיקה,נמל יפו': 'יפו העתיקה, נמל יפו', 'לבנה,ידידיה': 'לבנה, ידידיה'}
HP = []
for f in G['511']:
    nm = clean(f['a']['shem_shchuna'])
    HP.append((HFIX.get(nm, nm), grings(f['g'])))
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
for e in O['hw']['elements']:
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
for e in O['gr']['elements']:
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



def abc(s):
    """Municipal street names put the title or type last ("רוטשילד-שדרות", "שור משה פרופ'"). Titles move to the front."""
    s = norm_st(s)
    m = re.match(r"^(.*?)\s*-\s*(שדרות|דרך|כיכר|ככר|סמטה|סמטת|גשר|שביל|רחבת|מעלה)$", s)
    return m.group(2) + ' ' + m.group(1) if m else s


# ---------- address index: municipal addresses (layer 527) and OSM street names ----------
addr = collections.defaultdict(dict)
streets = {}
AD = RD('addr.json')
SCHOOL_XY = {}
for st0, h, kn, lon, lat in sorted(AD, key=lambda r: (r[0] or '', r[1] or 0, r[2])):
    st = abc(st0 or '')
    if not st or not h or re.match(r'\d', st) or st == 'גבול עירוני':
        continue
    x, y = P(lat, lon)
    if not inside(x, y) and dist_to_boundary(x, y) > 60:
        continue
    row = addr[st]
    if str(h) not in row:
        row[str(h)] = (x, y)
    elif re.fullmatch('[א-ת]', kn) and math.dist(row[str(h)], (x, y)) > 40:
        row[str(h) + kn] = (x, y)   # a lettered building away from the main one keeps its own entry
addr = {k: v for k, v in addr.items() if v}


def wnorm(w):
    w = w.replace('"', '').replace("'", '').replace('״', '').replace('׳', '')
    if len(w) > 3 and w[0] == 'ה':
        w = w[1:]
    return {'דויד': 'דוד', 'ככר': 'כיכר', 'קבוץ': 'קיבוץ', 'וייצמן': 'ויצמן', 'צהל': 'צהל'}.get(w, w)


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'דרך', 'הרב', 'דר', 'כיכר', 'ככר', 'סמטת', 'סימטת', 'פרופ', "פרופ'", 'הנביא', 'הנביאה'}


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
ALIAS = {'שיינקין': 'שינקין מנחם', 'סמטה פלונית': 'פלונית', 'גורדון י ל': 'יהודה ליב גורדון', 'אידלסון אברהם': 'אידלסון'}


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
    if len(d) == 9 and d[0] == '5':
        d = '0' + d
    if len(d) == 8 and d[0] in '2389':
        d = '0' + d
    return phone(d)


# ---------- registration zones: state (r), state-religious (d) and Arab (a) elementary schools ----------
from shapely.geometry import Polygon, Point
from shapely import STRtree


def poly(rs):   # even-odd, the way the page reads the rings
    g = Polygon(rs[0]).buffer(0)
    for r in rs[1:]:
        g = g.symmetric_difference(Polygon(r).buffer(0))
    return g


def rings_of(g):
    out = []
    for q in (g.geoms if hasattr(g, 'geoms') else [g]):
        if q.geom_type == 'Polygon' and q.area > 1500:
            out += [list(q.exterior.coords)] + [list(i.coords) for i in q.interiors]
    return out


# Where two zones of the same kind overlap, the municipal address list (layer 987) says whether the address belongs to both
# schools ("ביאליק,השכונתי שפירא") or to one of them. The page shows the first zone of each kind, so a shared area becomes a zone
# of its own that comes first, and in the other overlaps the zone named by the address list comes first.
SL = RD('school_labels.json')
SP = [Point(*Pf(r[5], r[4])) for r in SL]
ST = STRtree(SP)
zones = []
for lid, k, col in (('793', 'r', 1), ('791', 'd', 2), ('792', 'a', 3)):
    Z = [(clean(f['a']['Shem_Moasad']), poly(grings(f['g']))) for f in G[lid]]
    joint, first = [], []
    for i, (na, ga) in enumerate(Z):
        for nb, gb in Z[:i]:
            o = ga.intersection(gb)
            if o.area < 2000:
                continue
            c = collections.Counter()
            for j in ST.query(o, predicate='contains'):
                parts = {re.sub(r'\s*\(.*$', '', clean(v)) for v in (SL[j][col] or '').split(',')} - {''}
                c['both' if {re.sub(r'\s*\(.*$', '', na), re.sub(r'\s*\(.*$', '', nb)} <= parts else na if na in parts else nb if nb in parts else 'other'] += 1
            top = c.most_common(1)[0][0] if c else None
            print('zone overlap', k, na, '/', nb, round(o.area), dict(c))
            if top == 'both':
                joint.append(('אזור רישום משותף, בתי הספר ' + na + ' ו' + ('־' if not re.match('[א-ת]', nb) else '') + nb, o))
            elif top in (na, nb):
                first.append((top, na if top == nb else nb))
    names = [n for n, _ in Z]
    for w, l in first:
        if names.index(w) > names.index(l):
            names.insert(names.index(l), names.pop(names.index(w)))
    zones += [{'n': n, 'city': 'r', 'k': k, 'r': [enc(dp(r, 2.5)) for r in rings_of(g)]} for n, g in joint]
    zones += [{'n': 'אזור רישום בית הספר ' + n, 'city': 'r', 'k': k, 'r': [enc(dp(r, 2.5)) for r in rings_of(dict(Z)[n])]} for n in names]

# ---------- points ----------
pts = []
LL = lambda f: P(f['g']['y'], f['g']['x'])


def add(p):
    x, y = p['x'], p['y']
    if not p.get('noLoc') and not p.get('out') and not inside(x, y) and not (p.get('src') == 'g' and dist_to_boundary(x, y) < 250):
        print('outside, dropped:', p['c'], p['n'], p.get('a'))
        return False
    p['city'] = 'r'
    if not p.get('noLoc') and not p.get('out'):
        p['hood'] = hood_at(x, y)
    q = {k: v for k, v in p.items() if v not in (None, '', [])}
    pts.append(q)
    return q


def st_addr(st, h, kn=''):
    h = clean(h)
    kn = kn if re.fullmatch('[א-ת]', clean(kn)) else ''
    return (abc(st or '') + (' ' + h if h not in ('', '0') else '') + clean(kn)).strip()


# kindergartens: layer 460, one record per class. Staff names and staff phones are not used.
# Ages come from the teur_* fields: they agree with the official kindergarten list on the city site (kg_list.json, 434 of 435
# classes); the numeric fields describe the licence and not the class. The list also gives the registration area and the
# afternoon care operator (https://www.tel-aviv.gov.il/Residents/Education/Pages/KindergartenList.aspx).
AGE = {'ט.ט.חובה': 3, 'ט.חובה': 4, 'חובה': 5}
letters = lambda s: re.sub(r'[^א-ת0-9]', '', s or '')
KL = collections.defaultdict(list)
for r in RD('kg_list.json'):
    KL[letters(r['שם הגן'])].append(r)
listed = 0
STREAM = {'ממלכתי': 'ממלכתי', 'ממ"ד': 'ממלכתי דתי', 'חרדי': 'חרדי', 'ערבי': 'ממלכתי ערבי'}
AFT = {'': None, 'דו לשוני': None}
skipped = []
for f in G['460']:
    a = f['a']
    if a.get('t_shlav_chinuch') != 'גנים':      # a youth programme and a boarding school
        skipped.append(a['shem_mosad']); continue
    nm = clean(a.get('shem_kitat_gan') or a['shem_mosad'])
    letter = clean(a.get('shem_mosad_m'))
    lo, hi = AGE.get(a.get('teur_me_kita')), AGE.get(a.get('teur_ad_kita'))
    adr = st_addr(a.get('shem_rechov'), a.get('ms_bait'), a.get('knisa') or '')
    note = clean(a.get('heara'))
    if note and note not in ('טסט', 'מ"מ ערבי'):
        adr += ' (הערת העירייה: ' + note.rstrip('.') + ')'
    sp = a.get('t_sug_chinuch') == 'מיוחד'
    ph = phone_any(a.get('telefon_kitat_gan'))
    x, y = LL(f)
    p = {'c': 'gan', 'x': x, 'y': y, 'n': nm if nm.startswith(('גן ', 'הגן ', 'גני ', 'בית ')) else 'גן ' + nm, 'a': adr,
         'num': letter if letter != nm else '', 'meg': 'חינוך מיוחד' if sp else STREAM.get(clean(a.get('t_zerem')), ''),
         'age': ','.join(str(v) for v in range(lo, hi + 1)) if lo and hi else '', 'ph': '' if ph.startswith('05') else ph,
         'aft': AFT.get(clean(a.get('zaharon')), clean(a.get('zaharon'))), 'src': 'g'}
    L = [] if sp else [r for r in KL[letters(a.get('shem_kitat_gan'))] if letters(r['רחוב']) == letters(a.get('shem_rechov')) or letters(r['מספר בית']) == str(a.get('ms_bait'))]
    if len(L) == 1:
        r = L[0]; listed += 1
        p['age'] = r['הרכב גילים'].replace('+', ',') or p['age']
        z = re.sub(r'\s*,\s*', ', ', r['מרחב'])
        p['zn'] = 'כלל עירוני (גן ייחודי)' if z == 'ייחודי' else z.replace('חסן ערפה', 'חסן ערפה')
        if r['מפעיל'] and r['מפעיל'] != 'טרם פורסם':
            p['aft'] = r['מפעיל']
        if r['סוג הגן הייחודי']:
            p['meg'] += ', ' + r['סוג הגן הייחודי']
    if sp:
        p['sp'] = 1
        if a.get('t_migzar') == 'ערבי':
            p['meg'] = 'חינוך מיוחד, ממלכתי ערבי'
    add(p)

# daycares: Education Ministry, matched with the municipal layer 624 by the licence symbol, then by address and name.
nk = lambda n: key(re.sub(r'(מעונות|מעון|פעוטון|משפחתון|תל אביב|יפו|נעמת|נעמ"ת|ויצו|ויצ"ו|עמותת|אמונה|-|")', ' ', n))
nin = lambda p, q: bool(p) and bool(q) and (p in q or q in p)
MU = [{'t': clean(f['a'].get('type')), 'n': clean(f['a'].get('name')), 'a': clean(f['a'].get('address')), 'ph': phone_any(f['a'].get('phone_number')),
       'sem': str(f['a'].get('semel') or ''), 'mmd': clean(f['a'].get('mmd')), 'xy': LL(f), 'used': 0} for f in G['624']]
M = RD('meonot.json')
SEM = {u['sem']: u for u in MU if u['sem']}
no_loc_dc, dc_approx, by = [], [], collections.Counter()
REC = []
for m in M:
    hn = str(m['mispaR_BAIT'] or '').strip()
    a = (clean(m['rechoV_MISGERET']) + ' ' + ('' if hn == '0' else hn)).strip()
    n = re.sub(r'^עמותת\s+', '', re.sub(r'\s*בע"מ\s*$', '', clean(m['sheM_MISGERET_IRGUNIT']))).replace('"', '').strip(' -')
    u = SEM.get(str(m['semeL_MISGERET_IRGUNIT']))
    REC.append([m, a, hn, n, u])
    if u:
        u['used'] = 1; by['symbol'] += 1
for r in REC:
    if r[4]:
        continue
    gg = geocode(r[1])
    u = next((u for u in MU if not u['used'] and 'משפחתון' not in u['t'] and
              ((key(split_addr(u['a'])[0]) == key(split_addr(r[1])[0]) and split_addr(u['a'])[1] == split_addr(r[1])[1]) or
               (len(nk(u['n'])) > 2 and nin(nk(u['n']), nk(r[3])) and gg and math.dist(gg[:2], u['xy']) < 250))), None)
    if u:
        u['used'] = 1; r[4] = u; by['address/name'] += 1; print('daycare matched without symbol:', r[3], '|', r[1], '|', u['n'], '|', u['a'])
MMD = {'קיים': 'יש ממ"ד', 'לא קיים': 'אין ממ"ד', 'חלקי': 'ממ"ד חלקי', 'קיים מקלט בבניין': 'יש מקלט בבניין'}
for m, a, hn, n, u in REC:
    g = geocode(a)
    a_show = (g[3] + ' ' + hn).strip() if g and not g[2] else a
    if u and key(split_addr(u['a'])[0]) != key(split_addr(a)[0]):
        a_show += ' (לפי העירייה: ' + u['a'] + ')'
    p = {'c': 'daycare', 'n': n, 'a': a_show, 'st': clean(m['teuR_STATUS_RISHUY']), 'own': clean(m['sheM_BAALUT']),
         'ph': (phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON'])) if m.get('telephonE_MAON') else '') or (u and u['ph']),
         'sem': str(m['semeL_MISGERET_IRGUNIT']), 't': 'מעון יום בפיקוח משרד החינוך' + (', ' + MMD[u['mmd']] if u and u['mmd'] in MMD else ''), 'src': 'e'}
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if m.get('teuR_SHLAV_TIPUL') and 'צו הפסקה' in m['teuR_SHLAV_TIPUL']:
        p['warn'] = 1
    if u:
        p['x'], p['y'] = u['xy']
    elif g:
        p['x'], p['y'] = g[0], g[1]
        if g[2]:
            p['approx'] = g[2]; dc_approx.append((n, a, g[2], g[3]))
    else:
        p['x'], p['y'], p['noLoc'] = 0, 0, 1
        no_loc_dc.append((n, a))
    add(p)
# municipal records that are not in the ministry list. Family daycares are listed there under the caregiver's private name,
# so they are shown by street only.
muni_only = []
for u in MU:
    if u['used']:
        continue
    fam = 'משפחתון' in u['t']
    st, hn = split_addr(u['a'])
    q = {'c': 'daycare', 'x': u['xy'][0], 'y': u['xy'][1], 'n': 'משפחתון ברחוב ' + abc(st) if fam else u['n'], 'a': u['a'], 'ph': '' if fam else u['ph'],
         'st': 'לא צוין במקור', 't': ('משפחתון מוכר' if fam else u['t']) + ', לפי העירייה. לא מופיע ברשימת משרד החינוך', 'src': 'g'}
    if 'מסובסד' in u['t']:
        q['rec'] = 1
    if add(q):
        muni_only.append((q['n'], q['a'], u['t']))

# tipat halav: Health Ministry, in the city plus stations within 1.2 km outside it (out:1, oc)
DAYS = 'אבגדהוש'
for t in RD('tipot.json'):
    if not t.get('yCordinate') or not t.get('xCordinate') or t.get('close'):
        continue
    x, y = P(t['yCordinate'], t['xCordinate'])
    cn = clean(t['cityName'])
    ins = inside(x, y) or cn == 'תל אביב - יפו'
    if not ins and dist_to_boundary(x, y) > 1200:
        continue
    hrs = []
    for o in t.get('openingTimes') or []:
        iv = ', '.join(w['intervalOfTime'] for w in o.get('workingHours') or [] if w.get('intervalOfTime'))
        if iv and 1 <= o['dayNumber'] <= 7:
            hrs.append(DAYS[o['dayNumber'] - 1] + ' ' + iv)
    p = {'c': 'tipa', 'x': x, 'y': y, 'n': clean(t['stationName']), 'a': (clean(t['streetName']) + ' ' + clean(str(t.get('buildingNum') or ''))).strip(),
         'own': clean(t['ownerShip']), 'ph': clean(t.get('phone1')), 'st': clean(t.get('status')), 'h': ' | '.join(hrs), 'src': 'm'}
    if any(q['c'] == 'tipa' and q['n'] == p['n'] and math.dist((q['x'], q['y']), (x, y)) < 30 for q in pts):
        continue
    if not ins:
        p['out'] = 1; p['oc'] = cn
    add(p)
print('tipa, municipal stations without a ministry station within 150 m:', [f['a'].get('shem_thana') for f in G['561']
      if not any(q['c'] == 'tipa' and math.dist((q['x'], q['y']), LL(f)) < 150 for q in pts)])

# playgrounds: layer 696 without school yards; then OSM playgrounds more than 60 m away
play_pts = []
nice = lambda s: re.sub(r'\s+\d+\s+\d+$', '', clean(s).replace('`', "'")).strip(' -')
school_play = 0
for f in G['696']:
    a = f['a']
    if a.get('shem_sug_atar') in ('בית ספר', 'גינון במוסד עירוני', 'פינת כלבים'):
        school_play += 1; continue
    x, y = LL(f)
    nm = nice(a.get('shem_atar'))
    eq = clean(a.get('misc'))
    eq = eq.rsplit(',', 1)[0] if len(eq) >= 145 and ',' in eq else eq
    t = 'גן שעשועים, לפי העירייה' + ('. יש מתקנים לפעוטות' if a.get('toddlers_code') == 1 else '') + ('. מונגש' if a.get('negishut') == 1 else '') + ('. מתקנים: ' + eq if eq else '')
    if add({'c': 'play', 'x': x, 'y': y, 'n': 'גן שעשועים ' + nm if nm else 'גן שעשועים', 'a': clean(a.get('address')), 't': t, 'src': 'g'}):
        play_pts.append((x, y))
for e in O['poi']['elements']:
    tg = e['tags']
    c = ecenter(e)
    if tg.get('leisure') != 'playground' or not c or tg.get('access') in ('private', 'no'):
        continue
    x, y = P(*c)
    if not inside(x, y) or any(math.dist((x, y), q) < 60 for q in play_pts):
        continue
    nm = clean(tg.get('name:he') or tg.get('name'))
    if add({'c': 'play', 'x': x, 'y': y, 'n': nm if re.search('[֐-׿]', nm) else 'גן שעשועים', 'src': 'o'}):
        play_pts.append((x, y))

# gardens: layer 551, polygons joined by site; one point on the largest polygon, and more points in very large parks.
# Green strips, temporary groves, beaches and sites under 150 sq m are left out. Dog parks and community gardens mark the garden
# they are in (80 m) or stand alone. Then OSM parks and named gardens more than 80 m away.
area = lambda r: abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(r, r[1:] + r[:1]))) / 2
SITE = collections.defaultdict(list)
for f in G['551']:
    a = f['a']
    if a.get('sug_gan') in ('1', '3', '4', '10', '13') and f.get('g') and f['g'].get('rings'):
        r = max(grings(f['g']), key=area)
        SITE[(a.get('ms_shefa'), nice(a.get('shem_gan')))].append((area(r), centroid(r), clean(a.get('shem_gan_tazuga'))))
GD = []
for (_, nm), v in SITE.items():
    v.sort(key=lambda t: -t[0])
    if sum(t[0] for t in v) < 150:
        continue
    nm = re.sub(r'\s*-\s*מבוא$', '', nm)
    kind = v[0][2]
    n = nm if nm.startswith(('גן', 'גינ', 'פארק', 'חורש', 'שדר', 'כיכר', 'ככר', 'טיילת')) else ('חורשת ' if kind.startswith('חורשה') else 'גן ') + nm if nm else 'גינה ציבורית'
    here = []
    for s, (x, y), _k in v:
        if here and (s < 10000 or any(math.dist((x, y), h) < 500 for h in here)):
            continue
        here.append((x, y))
        GD.append({'n': n, 'x': round(x), 'y': round(y), 'k': 'פארק' if n.startswith('פארק') else 'חורשה' if n.startswith('חורש') else 'גינה ציבורית', 'f': []})
extra = []
for lid, lab in (('586', 'גינת כלבים'), ('961', 'גינה קהילתית')):
    for f in G[lid]:
        x, y = LL(f)
        near = [g for g in GD if math.dist((g['x'], g['y']), (x, y)) < 80]
        if near:
            g = min(near, key=lambda g: math.dist((g['x'], g['y']), (x, y)))
            if lab not in g['f']:
                g['f'].append(lab)
        else:
            nm = clean(f['a'].get('shem_gina'))
            extra.append({'c': 'garden', 'x': x, 'y': y, 'n': lab + (' ' + nm if nm and lab not in nm else ''), 'a': clean(f['a'].get('Full_Address')),
                          't': lab + ', לפי העירייה', 'h': clean(f['a'].get('shaot')), 'src': 'g'})
g_pts = []
for g in GD:
    if add({'c': 'garden', 'x': g['x'], 'y': g['y'], 'n': g['n'], 't': g['k'] + (', עם ' + ' ו'.join(g['f']) if g['f'] else ''), 'src': 'g'}):
        g_pts.append((g['x'], g['y']))
for q in extra:
    if add(q):
        g_pts.append((q['x'], q['y']))
for e in O['poi']['elements']:
    tg = e['tags']
    c = ecenter(e)
    if tg.get('leisure') not in ('park', 'garden') or not c or tg.get('access') in ('private', 'no'):
        continue
    nm = clean(tg.get('name:he') or tg.get('name'))
    nm = nm if re.search('[֐-׿]', nm) else ''
    if not nm:      # the municipal list is full, so only named OSM places are added
        continue
    x, y = P(*c)
    if not inside(x, y) or any(math.dist((x, y), q) < 80 for q in g_pts):
        continue
    if add({'c': 'garden', 'x': x, 'y': y, 'n': nm, 't': 'פארק' if nm.startswith('פארק') else 'גינה ציבורית', 'src': 'o'}):
        g_pts.append((x, y))

# community: layer 553 (without senior centres and sports centres), play rooms (820) joined by distance and shown in the
# "חוגים לגיל הרך" line, parent-child centres (886), and libraries (745)
one = lambda s: re.sub(r'\s*\|\s*', '; ', clean(s)).strip(' ;')
CM = []
for f in G['553']:
    a = f['a']
    if a.get('for_senior_citizens') or 'ותיקים' in a.get('t_sug_rashi', '') or a.get('t_sug_rashi') == 'מרכז ספורט':
        continue
    nm = {"'קאנטרי ל": "קאנטרי ל'", 'מונטי +שרונה': 'מונטי ושרונה'}.get(clean(a['shem']), clean(a['shem']))
    ty = clean(a['t_sug_rashi'])
    if ty not in nm and re.match(r'^(מרכז|בית|המרכז|קאנטרי|תיאטרון|מוזיאון|תא|אודיטוריום|סלון|בריכת|הבריכה|אמפי|ארלוזורוב)', nm) is None:
        nm = ty + ' ' + nm
    x, y = LL(f)
    w = clean(a.get('website')).replace('http://', 'https://')
    CM.append({'c': 'comm', 'x': x, 'y': y, 'n': nm, 'a': clean(a.get('Full_Address')), 't': ty + ', לפי העירייה', 'web': w if w.startswith('https://') else '', 'src': 'g'})
alone = 0
for f in G['820']:
    a = f['a']
    x, y = LL(f)
    ag = clean(a.get('age')).replace('  ', ' ')
    txt = 'משחקייה' + (', ' + ag if ag else '') + '. ' + one(a.get('opertive_days'))
    fee = one(a.get('admission_fee'))
    txt = txt.rstrip('. ') + ('. כניסה: ' + re.sub(r'^מחיר:\s*', '', fee) if fee else '')
    near = [q for q in CM if not q.get('chug') and math.dist((q['x'], q['y']), (x, y)) < 120]
    if near:
        min(near, key=lambda q: math.dist((q['x'], q['y']), (x, y)))['chug'] = txt
    else:
        alone += 1
        CM.append({'c': 'comm', 'x': x, 'y': y, 'n': 'משחקייה, ' + clean(a['premises_name']), 'a': clean(a.get('Full_Address')), 't': 'משחקייה, לפי העירייה', 'chug': txt, 'src': 'g'})
for f in G['886']:
    a = f['a']
    x, y = LL(f)
    CM.append({'c': 'comm', 'x': x, 'y': y, 'n': clean(a['name_program']), 'a': clean(a['adress']), 't': clean(a.get('short_descriptionh')) or clean(a['sug_program']),
               'h': clean(a.get('Opening_days_hours')), 'ph': phone_any(a.get('telefon')), 'src': 'g'})
for f in G['745']:
    a = f['a']
    if 'ספרייה' not in clean(a.get('SUG')):
        continue
    x, y = LL(f)
    near = [q for q in CM if math.dist((q['x'], q['y']), (x, y)) < 60]
    if near:
        if 'ספרייה' not in near[0]['t']:
            near[0]['t'] = near[0]['t'].replace(', לפי העירייה', ' וספרייה, לפי העירייה')
        continue
    nm = clean(a['NAME'])
    w = clean(a.get('INTERNET_PAGE'))
    CM.append({'c': 'comm', 'x': x, 'y': y, 'n': nm if 'ספרי' in nm else 'ספרייה, ' + nm, 'a': clean(a.get('KTOVET')), 't': 'ספרייה, לפי העירייה', 'ph': phone_any(re.sub('[^0-9]', '', clean(a.get('PHONE')))), 'web': w if w.startswith('https://') and len(w) < 90 else '', 'src': 'g'})
for q in CM:
    add(q)

# shelters: layer 592
AUTO = re.compile('אוטומטי')
for f in G['592']:
    a = f['a']
    x, y = LL(f)
    nm, ty = clean(a.get('shem')), clean(a.get('t_sug'))
    ty = {'אחר': 'מרחב מוגן לציבור', 'מקלט ציבורי במוסדות חינוך': 'מקלט ציבורי במוסד חינוך'}.get(ty, ty)
    op = clean(re.sub(r'טלפון[^0-9]*0\d[\d-]+', '', a.get('opening_times') or '')).replace('"', '')
    op = 'פתוח 24 שעות' if re.fullmatch(r'24|24/7|24 שעות( ביממה| פתוח)?', op) else op
    note = clean(a.get('hearot'))
    if not ty.startswith('מקלט ציבורי') and ty != 'מיגונית':
        # private car parks and buildings: the notes hold the surveyors' own remarks, so only access sentences are kept
        note = '. '.join(q.strip(' ,-') for q in re.split(r'[.!]\s*', note)
                         if re.search('כניסה|להיכנס|להכנס|להגיע|סגור|לא ניתן|אין אפשרות|מפלס|להולכי רגל|פתוח', q)
                         and not re.search('שילוט|שלט|עודכן|מוסר|אחראית|אשת|טלפון|בתיאום|ידאג|לא מוכן|מתחם', q)
                         and q.strip() not in op)
        if 'לא ניתן לפתוח 24' in note:
            note = 'לא פתוח 24 שעות'
        if nm == "צ'ק פוינט":
            op, note = '', 'הכניסה לרכבים בלבד, ואין כניסה להולכי רגל לפי הערת העירייה'
    note = re.sub(r'0\d-?\d{7}', '', note).strip(' .')
    t = '. '.join(v.rstrip('. ') for v in (ty, op, note) if v.strip('. '))
    nm = 'חניון ועד הבית' if nm.startswith('ועד הבית') else nm
    n = 'מקלט ' + nm if re.fullmatch(r'\d+[א-ת]?', nm) else nm or ty
    q = {'c': 'shelter', 'x': x, 'y': y, 'n': n, 'a': re.sub(r'\s+', ' ', clean(a.get('Full_Address'))), 't': t, 'src': 'g'}
    if 'נגיש' in ty:
        q['acc'] = 1
    add(q)

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('gan in the official list', listed, 'gan skipped', skipped, 'school yard playgrounds left out', school_play, 'play rooms alone', alone)
print('daycare matches', dict(by), 'muni only', muni_only)
print('daycare rec', sum(1 for p in pts if p.get('rec')), 'approx', dc_approx, 'noLoc', no_loc_dc)
print('tipa', [(p['n'], p.get('oc')) for p in pts if p['c'] == 'tipa'])
print('comm', [(p['n'], p['t'][:30], bool(p.get('chug'))) for p in pts if p['c'] == 'comm'])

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
