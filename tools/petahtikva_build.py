"""Build the Petah Tikva data and walk blocks from raw sources.
Usage: python3 tools/petahtikva_build.py RAW_DIR OUT_DIR
RAW_DIR holds all.json (Petah Tikva municipal ArcGIS Online open layers + OSM, collected in the browser on 3.12.2026;
OSM bbox 32.042,34.832,32.139,34.943), meonot.json (Education Ministry) and tipot.json (Health Ministry).
GIS: https://services9.arcgis.com/tfeLX7LFVABzD11G/arcgis/rest/services (public services of the municipality).
No staff names are collected: principal, manager and e-mail fields were not requested from the layers.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os

RAW, OUT = sys.argv[1], sys.argv[2]
A = json.load(open(os.path.join(RAW, 'all.json'), encoding='utf-8'))
DM = {k: v['dm'] for k, v in A['meta'].items()}
LAT0, LON0 = 32.0906, 34.8875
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


def area(r):
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(r, r[1:] + r[:1]))) / 2


def centroid(rings):
    best = max(rings, key=len)
    a = cx = cy = 0
    for (x1, y1), (x2, y2) in zip(best, best[1:] + best[:1]):
        f = x1 * y2 - x2 * y1
        a += f; cx += (x1 + x2) * f; cy += (y1 + y2) * f
    if abs(a) < 1e-6:
        return sum(p[0] for p in best) / len(best), sum(p[1] for p in best) / len(best)
    x, y = cx / (3 * a), cy / (3 * a)
    if not pip(x, y, best):  # concave shape: use the vertex mean of the ring, or a vertex
        x, y = sum(p[0] for p in best) / len(best), sum(p[1] for p in best) / len(best)
    return x, y


def grings(f):  # esri polygon (lon/lat) to metric rings
    return [[Pf(y, x) for x, y in r] for r in f['g']['rings']]


def gpt(f):
    return P(f['g']['y'], f['g']['x'])


def clean(s):
    s = str(s if s is not None else '')
    s = s.replace('​', '').replace('\xa0', ' ').replace('‎', '').replace('‏', '').replace('``', '"')
    return re.sub(r'\s+', ' ', s.replace('\r', ' ').replace('\n', ' ')).strip()


# ---------- boundary (Jurisdic layer 2) ----------
BR = [r for f in A['bound']['f'] for r in grings(f)]
inside = lambda x, y: any(pip(x, y, r) for r in BR)
bx = [p[0] for r in BR for p in r]; by = [p[1] for r in BR for p in r]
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


boundary = [enc(dp(r + [r[0]], 1.5)) for r in BR]

# ---------- neighbourhoods (layer שכונות 0) ----------
HOODS = []
for f in A['hoods']['f']:
    n = clean(f['a']['Neighborhood'])
    if n and f.get('g'):
        HOODS.append((n, grings(f)))


def hood_at(x, y):
    for n, rr in HOODS:
        if any(pip(x, y, r) for r in rr):
            return n
    return None


hoods = []
for n, rr in HOODS:
    cx, cy = centroid(rr)
    hoods.append([n, round(cx), round(cy)])

# ---------- registration areas (layer חינוך 85, "מרחבי רישום", 10 polygons) ----------
zones = []
for f in A['zones']['f']:
    n = clean(f['a']['EDUZoneName'])
    if not n or not f.get('g'):
        continue
    rings = [enc(dp(r, 1.5)) for r in grings(f)]
    same = [z for z in zones if z['n'] == 'מרחב ' + n]
    if same:  # the same area split into two polygons
        same[0]['r'] += rings
        continue
    zones.append({'n': 'מרחב ' + n, 'city': 'r', 'r': rings})

# ---------- OSM roads ----------
RC = {'motorway': 0, 'trunk': 0, 'motorway_link': 0, 'trunk_link': 0, 'primary': 1, 'primary_link': 1,
      'secondary': 2, 'secondary_link': 2, 'tertiary': 3, 'tertiary_link': 3,
      'residential': 4, 'unclassified': 4, 'living_street': 4, 'road': 4,
      'service': 5, 'pedestrian': 5}
WALK = set(RC) - {'motorway', 'motorway_link', 'trunk_link'} | {'footway', 'path', 'steps', 'cycleway', 'track', 'corridor'}
roads, labels_src, walk_ways = [], [], []
for e in A['hw']:
    tg = e['tg'] or {}
    h = tg.get('highway')
    g = [p for p in (e.get('g') or []) if p]
    if len(g) < 2:
        continue
    pts = [Pf(a, b) for a, b in g]
    if not any(inbb(x, y) for x, y in pts):
        continue
    if h in RC and tg.get('area') != 'yes':
        roads.append([RC[h]] + enc(dp(pts, 1.5)))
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
    if any(math.dist((x, y), q) < 260 for q in placed[nm]):
        continue
    placed[nm].append((x, y))
    labels.append([nm, round(x), round(y), round(ang, 2), LCLS[rc]])

# ---------- OSM green ----------
GT = {'park': 0, 'garden': 0, 'grass': 0, 'meadow': 0, 'village_green': 0, 'recreation_ground': 0, 'dog_park': 0, 'playground': 0,
      'water': 1, 'pitch': 2, 'forest': 3, 'wood': 3, 'scrub': 3, 'cemetery': 3}
green = []
osm_pt = []  # (tags, (lat, lon)) for points of interest


def ring_center(g):
    g = [p for p in g if p]
    return (sum(p[0] for p in g) / len(g), sum(p[1] for p in g) / len(g)) if g else None


for e in A['gr']:
    tg = e['tg'] or {}
    if e['t'] == 'n' and e.get('c'):
        osm_pt.append((tg, (e['c']['lat'], e['c']['lon'])))
        continue
    rings = []
    if e['t'] == 'w' and e.get('g'):
        rings = [[Pf(a, b) for a, b in [p for p in e['g'] if p]]]
        c = ring_center(e['g'])
    elif e['t'] == 'r':
        outer = [[p for p in m['g'] if p] for m in e.get('m', []) if m['r'] == 'outer' and m.get('g')]
        rings = [[Pf(a, b) for a, b in r] for r in outer]
        c = ring_center([p for r in outer for p in r]) if outer else None
    else:
        c = None
    if c:
        osm_pt.append((tg, c))
    k = tg.get('leisure') or tg.get('landuse') or tg.get('natural') or ('water' if tg.get('water') else None)
    if k not in GT:
        continue
    for r in rings:
        if len(r) < 3 or not any(inbb(x, y) for x, y in r):
            continue
        s = dp(r, 1.5)
        if len(s) >= 3:
            green.append([GT[k]] + enc(s))
# municipal open spaces (gardens, parks, groves) also go on the base map
for f in A['green']['f']:
    if f.get('g') and f['a'].get('GardenKind') in (10, 13, 14, 23):
        for r in grings(f):
            s = dp(r, 1.5)
            if len(s) >= 3:
                green.append([0] + enc(s))

# ---------- address index (GIS Addresses layer 1) ----------
addr = collections.defaultdict(dict)
bycode = {}
SC = {int(k): clean(v) for k, v in DM['kg'].get('StreetCode', {}).items()}
for f in A['addr']['f']:
    a = f['a']
    st = clean(a['STREET_NAM']) or SC.get(a.get('StreetCode') or 0, '')
    num = a.get('HouseNum')
    if not st or not num or num >= 999 or not f.get('g'):
        continue
    ent = clean(a.get('Entrance'))
    x, y = gpt(f)
    hn = str(num)
    addr[st].setdefault(hn, (x, y))  # first entrance wins for the plain number
    if ent and re.fullmatch('[א-ת]', ent):
        addr[st].setdefault(hn + ent, (x, y))
    bycode.setdefault((int(a['StreetCode'] or 0), hn), (x, y, st))


def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


addr_out = {st: [[h, x, y] for h, (x, y) in sorted(v.items(), key=lambda kv: numkey(kv[0]))] for st, v in addr.items()}
streets = {}
for nm, rc, pts in labels_src:
    if nm in addr_out or nm in streets:
        continue
    mid = pts[len(pts) // 2]
    if inside(*mid):
        streets[nm] = [round(mid[0]), round(mid[1])]


def norm(s):
    s = clean(s).replace('״', '"').replace("׳", "'").replace('`', "'")
    s = re.sub(r'^(שד\'?|שדרות|רח\'?|רחוב|דרך)\s+', '', s)
    return s


NORM = collections.defaultdict(list)
for st in addr_out:
    NORM[norm(st)].append(st)
    NORM[norm(st).replace('"', '').replace("'", '')].append(st)


def geocode(street, num, code=None):
    """Returns (x, y, approx) or None. approx 2 = nearest number with the same parity, 3 = street midpoint."""
    num = str(num or '').strip()
    if code is not None and (code, num) in bycode:
        x, y, _ = bycode[(code, num)]
        return x, y, 0
    cands = NORM.get(norm(street)) or NORM.get(norm(street).replace('"', '').replace("'", ''))
    if not cands:
        w = set(norm(street).split())
        cands = [s for s in addr_out if w and w <= set(norm(s).split())]
    if not cands and code is not None:
        cands = sorted({st for (c, _), (_, _, st) in bycode.items() if c == code})
    for st in cands:
        v = addr[st]
        if num in v:
            return v[num] + (0,)
    for st in cands:
        nums = [(numkey(h)[0], h) for h in addr[st] if numkey(h)[0] < 10 ** 6]
        if num.isdigit() and nums:
            n = int(num)
            same = [t for t in nums if t[0] % 2 == n % 2] or nums
            t = min(same, key=lambda t: abs(t[0] - n))
            if abs(t[0] - n) <= 6:
                return addr[st][t[1]] + (2,)
    for st in cands:  # the house number is missing from the address layer: nearest number on the street
        nums = [(numkey(h)[0], h) for h in addr[st] if numkey(h)[0] < 10 ** 6]
        if num.isdigit() and nums:
            t = min(nums, key=lambda t: abs(t[0] - int(num)))
            return addr[st][t[1]] + (3,)
    if street in streets:
        return tuple(streets[street]) + (3,)
    return None


def split_addr(a):
    m = re.match(r'^(.*?)\s+(\d+[א-ת]?)(?:\s*-\s*\d+)?\s*$', clean(a))
    return (m.group(1), m.group(2)) if m else (clean(a), '')


# ---------- points ----------
pts = []


def add(p):
    x, y = p['x'], p['y']
    if not p.get('noLoc') and not p.get('out') and not inside(x, y):
        return False
    if not p.get('noLoc') and not p.get('out'):
        h = hood_at(x, y)
        if h and 'hood' not in p:
            p['hood'] = h
    p['city'] = 'r'
    q = {k: v for k, v in p.items() if v not in (None, '', [])}
    pts.append(q)
    return q


# kindergartens: GIS layer חינוך 160 (name, address, sector, age group). No principal names or e-mails.
# Name codes: a trailing ' ד' / ' מ' repeats the sector (ממלכתי דתי / ממלכתי) and is dropped; a leading class number
# ('02 - גן חוי') is kept in brackets, because several classes share one building.
AGE = {3: '3', 4: '4', 5: '5', 34: '3,4', 35: '3,5', 45: '4,5'}
SECT = {1: 'ממלכתי', 2: 'ממלכתי דתי', 3: 'חרדי', 4: 'מוכר שאינו רשמי'}
for f in A['kg']['f']:
    a = f['a']
    if not f.get('g'):
        continue
    x, y = gpt(f)
    raw = clean(a['InstituteName'])
    m = re.match(r'^(\d{2})\s*-\s*(.*)$', raw)
    num, base = (m.group(1), m.group(2)) if m else ('', raw)
    base = re.sub(r'\s+[דמ](?=\s*(-|$))', '', base)
    base = re.sub(r'\s*-\s*', ' - ', base).strip(' -')
    n = base if re.match(r'^(גן|גני|מכינה)\b', base) else 'גן ' + base
    if num:
        n += ' (%s)' % num
    p = {'c': 'gan', 'x': x, 'y': y, 'n': n, 'a': clean(a['FullAddress']), 'meg': SECT.get(a.get('EDU_Sector')),
         'age': AGE.get(a.get('EDU_age_group')), 'num': str(a['SEMEL_MISGERET']) if a.get('SEMEL_MISGERET') else '', 'src': 'g'}
    add(p)
print('kindergartens', sum(1 for p in pts if p['c'] == 'gan'), 'with age', sum(1 for p in pts if p['c'] == 'gan' and p.get('age')))

# daycares: Education Ministry first (located by street code against the address layer), then municipal layers not matched:
# מעונות 40 (daycares under the ministry symbol, mostly networks) and 37 (private daycares). No manager names.
M = [m for m in json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8'))['list'] if m['codE_YISHUV_MISGERET'] == 79004]
no_loc_dc, e_pts = [], []
for m in M:
    st = clean(m['rechoV_MISGERET']); hn = str(m['mispaR_BAIT'] or '').strip()
    if hn in ('0', 'None'):
        hn = ''
    g = geocode(st, hn, m.get('codE_RECHOV_MISGERET'))
    ph = ''
    if m.get('telephonE_MAON'):
        ph = (str(m.get('kidomeT_TELEPHONE') or '').strip() + '-' + str(m['telephonE_MAON'])).strip('-')
    p = {'c': 'daycare', 'n': clean(m['sheM_MISGERET_IRGUNIT']).strip(' -'), 'a': (st + ' ' + hn).strip(),
         'st': clean(m['teuR_STATUS_RISHUY']), 'ph': ph, 'own': clean(m['sheM_BAALUT']),
         'sem': str(m['semeL_MISGERET_IRGUNIT']), 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e'}
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if m.get('teuR_SHLAV_TIPUL') and 'צו הפסקה' in m['teuR_SHLAV_TIPUL']:
        p['warn'] = 1
    if g:
        p['x'], p['y'] = g[0], g[1]
        if g[2]:
            p['approx'] = g[2]
    else:
        p['x'], p['y'], p['noLoc'] = 0, 0, 1
        no_loc_dc.append(p['n'] + ' | ' + p['a'])
    q = add(p)
    if q:
        e_pts.append(q)

STOP = {'מעון', 'גן', 'נעמת', 'נעמ"ת', 'אמונה', 'ויצו', 'מקפת', 'של', 'פעוטון', 'משפחתון', 'תמ"ת', 'הגן'}
toks = lambda t: {w for w in re.split(r'[\s\-/,"]+', clean(t).replace('״', '"')) if len(w) >= 3 and w not in STOP}
nn = lambda s: re.sub(r'^(מעון|פעוטון|גן|משפחתון)\s+', '', clean(s).replace('"', '').replace('״', '').replace('.', '').replace('-', ' '))
gis_only_dc, matched_dc = 0, 0
for key, nf, af, phf in (('dc40', 'F_שם_המעון', 'כתובת', 'F_טלפון'), ('dc37', 'שם_המעון', 'כתובת', 'טלפון_ליצירת_קשר')):
    for f in A[key]['f']:
        a = f['a']
        if not f.get('g'):
            continue
        x, y = gpt(f)
        n = clean(a[nf]).strip('" ')
        ad = clean(a[af])
        sa = split_addr(ad)
        same_addr = [p for p in e_pts if norm(split_addr(p['a'])[0]) == norm(sa[0]) and split_addr(p['a'])[1] == sa[1]]
        near = [p for p in e_pts if not p.get('noLoc') and math.dist((p['x'], p['y']), (x, y)) < 40]
        tk = toks(n)
        named = [p for p in e_pts if not p.get('noLoc') and (math.dist((p['x'], p['y']), (x, y)) < 300 or p.get('approx'))
                 and (nn(p['n']) == nn(n) or (tk and tk & (toks(p['n']) | toks(p.get('own', '')))))]
        for q in named:  # the ministry address was only approximated: the municipal point is more precise
            if q.get('approx') and math.dist((q['x'], q['y']), (x, y)) > 40:
                q['x'], q['y'] = x, y; del q['approx']
                q['hood'] = hood_at(x, y) or q.get('hood')
        for p in [q for q in e_pts if q.get('noLoc') and tk & (toks(q['n']) | toks(q.get('own', '')))
                  and set(norm(split_addr(q['a'])[0]).split()) & set(norm(sa[0]).split())]:
            del p['noLoc']; p['x'], p['y'] = x, y; p['approx'] = 3  # ministry record without a located address: municipal location
            no_loc_dc[:] = [r for r in no_loc_dc if not r.startswith(p['n'] + ' |')]
            same_addr.append(p)
        # same name anywhere in the city: one daycare. When the ministry address was only approximated, take the municipal point.
        for q in [q for q in e_pts if nn(q['n']) == nn(n) and q not in named]:
            if q.get('approx') == 3 and set(norm(split_addr(q['a'])[0]).split()) & set(norm(sa[0]).replace('.', ' ').split()):
                q['x'], q['y'] = x, y; del q['approx']
                q['hood'] = hood_at(x, y) or q.get('hood')
            named.append(q)
        if same_addr or near or named:
            matched_dc += 1
            continue
        ph = clean(a.get(phf))
        if not re.fullmatch(r'0\d{1,2}-?\d{7}', ph.replace(' ', '')):
            ph = ''
        lab = 'מעון יום, לפי נתוני העירייה' if key == 'dc40' else 'מעון יום פרטי, לפי נתוני העירייה'
        if add({'c': 'daycare', 'x': x, 'y': y, 'n': n, 'a': ad, 't': lab, 'ph': ph, 'src': 'g'}):
            gis_only_dc += 1

# tipat halav: Health Ministry, in the city plus nearby stations outside it (out:1, oc)
DAYS = 'אבגדהוש'
T = json.load(open(os.path.join(RAW, 'tipot.json'), encoding='utf-8'))
for t in T:
    if not t.get('yCordinate') or not t.get('xCordinate') or t.get('close'):
        continue
    x, y = P(t['yCordinate'], t['xCordinate'])
    cn = clean(t['cityName'])
    if not inbb(x, y):
        continue
    ins = inside(x, y) or cn == 'פתח תקווה'
    if not ins and (dist_to_boundary(x, y) > 1200):
        continue
    hrs = []
    for o in t.get('openingTimes') or []:
        iv = ', '.join(w['intervalOfTime'] for w in o.get('workingHours') or [] if w.get('intervalOfTime'))
        if iv and 1 <= o['dayNumber'] <= 7:
            hrs.append(DAYS[o['dayNumber'] - 1] + ' ' + iv)
    p = {'c': 'tipa', 'x': x, 'y': y, 'n': clean(t['stationName']), 'a': (clean(t['streetName']) + ' ' + clean(str(t.get('buildingNum') or ''))).strip(),
         'own': clean(t['ownerShip']), 'ph': clean(t.get('phone1')), 'st': clean(t.get('status')), 'h': ' | '.join(hrs), 'src': 'm'}
    if not ins:
        p['out'] = 1; p['oc'] = cn
        pts.append({**{k: v for k, v in p.items() if v not in (None, '')}, 'city': 'r'})
    elif not inside(x, y):
        pts.append({**{k: v for k, v in p.items() if v not in (None, '')}, 'city': 'r', 'hood': hood_at(x, y)})
    else:
        add(p)

# gardens: named OSM parks and gardens first, then municipal open spaces (שטחים פתוחים 0: גינה, פארק, חורשה)
# of at least 400 m2 that are not within 80 m of a garden already added. The municipal layer has no names.
g_gardens = []
for tg, c in osm_pt:
    if tg.get('leisure') not in ('park', 'garden'):
        continue
    nm = clean(tg.get('name:he') or tg.get('name'))
    if not nm or not re.search('[֐-׿]', nm):
        continue
    x, y = P(*c)
    if any(math.dist((x, y), q) < 80 for q in g_gardens):
        continue
    if add({'c': 'garden', 'x': x, 'y': y, 'n': nm, 't': 'פארק' if tg['leisure'] == 'park' else 'גינה', 'src': 'o'}):
        g_gardens.append((x, y))
osm_gardens = len(g_gardens)
GK = {10: 'גינה ציבורית', 13: 'פארק', 14: 'חורשה'}
for f in sorted(A['green']['f'], key=lambda f: -max((area(r) for r in grings(f)), default=0) if f.get('g') else 0):
    k = f['a'].get('GardenKind')
    if k not in GK or not f.get('g'):
        continue
    rr = grings(f)
    if max(area(r) for r in rr) < 400:
        continue
    x, y = centroid(rr)
    if any(math.dist((x, y), q) < 80 for q in g_gardens):
        continue
    if add({'c': 'garden', 'x': round(x), 'y': round(y), 'n': GK[k] if k != 10 else 'גינה ציבורית', 't': GK[k], 'src': 'g'}):
        g_gardens.append((x, y))

# playgrounds: municipal layer גני שעשועים 0 (201), then OSM playgrounds not within 60 m of one
p_pts = []
for f in A['play']['f']:
    a = f['a']
    if not f.get('g'):
        continue
    x, y = gpt(f)
    nm = clean(a.get('שם_הגן'))
    q = add({'c': 'play', 'x': x, 'y': y, 'n': ('גן שעשועים ' + nm) if nm else 'גן שעשועים', 'a': clean(a.get('כתובת')), 'src': 'g'})
    if q:
        p_pts.append((x, y))
osm_play = 0
for tg, c in osm_pt:
    if tg.get('leisure') != 'playground':
        continue
    x, y = P(*c)
    if any(math.dist((x, y), q) < 60 for q in p_pts):
        continue
    nm = clean(tg.get('name:he') or tg.get('name'))
    if nm and not re.search('[֐-׿]', nm):
        nm = ''
    if add({'c': 'play', 'x': x, 'y': y, 'n': nm or 'גן שעשועים', 'src': 'o'}):
        p_pts.append((x, y)); osm_play += 1

# community: municipal community services layer 2, type 12 (מתנ"ס / מרכז קהילתי); then OSM community centres not within 80 m
c_pts = []
for f in A['comm']['f']:
    a = f['a']
    if a.get('ServiceType') != 12 or not f.get('g'):
        continue
    x, y = gpt(f)
    nm = clean(a['Name'])
    st = SC.get(a.get('StreetCode') or 0, '')
    ad = (st + ' ' + str(a.get('HouseNum') or '')).strip() if st else ''
    if not re.match(r'^(מתנ|מרכז|בית|מועדון|אשכול|אולם)', nm):
        nm = 'מתנ"ס ' + nm
    if nm in ('מרכז קהילתי', 'מתנ"ס פיס') and ad:
        nm += ', ' + ad
    ph = clean(a.get('Phone'))
    if not re.fullmatch(r'0\d{1,2}-?\d{7}', ph):
        ph = ''
    q = add({'c': 'comm', 'x': x, 'y': y, 'n': nm, 'a': ad, 't': 'מתנ"ס או מרכז קהילתי', 'ph': ph, 'src': 'g'})
    if q:
        c_pts.append((x, y))
for tg, c in osm_pt:
    if tg.get('amenity') != 'community_centre':
        continue
    x, y = P(*c)
    nm = clean(tg.get('name:he') or tg.get('name')).replace(' – ', ', ').replace(' - ', ', ')
    if not nm or not re.search('[֐-׿]', nm) or any(math.dist((x, y), q) < 80 for q in c_pts):
        continue
    if add({'c': 'comm', 'x': x, 'y': y, 'n': nm, 't': 'מתנ"ס' if 'מתנ' in nm else 'מרכז קהילתי', 'src': 'o'}):
        c_pts.append((x, y))

# shelters: מרחבים 0 (public shelters and street shelters), מקלטים ומחסות 179 (protected spaces in public buildings),
# מחסות 4 (underground car parks)
MER = DM['mer'].get('MERHAV', {}); SUG = DM['mer'].get('SUG', {})
for f in A['mer']['f']:
    a = f['a']
    if not f.get('g'):
        continue
    x, y = gpt(f)
    kind = MER.get(str(a.get('MERHAV')), '')
    t = 'מיגונית' if kind == 'מיגוניות' else 'מקלט ציבורי'
    lv = SUG.get(str(a.get('SUG')), '')
    pn = clean(a.get('PlaceName'))
    add({'c': 'shelter', 'x': x, 'y': y, 'n': t if not pn else t + ', ' + pn, 'a': clean(a.get('Address')),
         't': t + ', לפי העירייה', 'lv': lv, 'acc': 1 if a.get('Accessable') == 1 else None, 'src': 'g'})
for f in A['mos']['f']:
    a = f['a']
    if not f.get('g'):
        continue
    x, y = gpt(f)
    pn = clean(a.get('PlaceName'))
    add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מרחב מוגן' + (', ' + pn if pn else ''), 'a': clean(a.get('Address')),
         't': 'מרחב מוגן במבנה ציבור, לפי העירייה', 'lv': SUG.get(str(a.get('SUG')), ''), 'acc': 1 if a.get('Accessable') == 1 else None, 'src': 'g'})
for f in A['mah']['f']:
    a = f['a']
    pn = clean(a.get('PlaceName'))
    if not f.get('g') or not pn:
        continue
    x, y = gpt(f)
    add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מחסה, ' + pn, 'a': clean(a.get('Address')), 't': 'מחסה בחניון תת־קרקעי, לפי העירייה',
         'acc': 1 if a.get('Accessable') == 1 else None, 'src': 'g'})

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
print('daycare rec', sum(1 for p in pts if p.get('rec')), 'approx', collections.Counter(p.get('approx') for p in pts if p['c'] == 'daycare'),
      'noLoc', no_loc_dc, 'gis matched', matched_dc, 'gis-only', gis_only_dc)
print('tipa', [(p['n'], p.get('oc')) for p in pts if p['c'] == 'tipa'])
print('gardens osm', osm_gardens, 'play osm', osm_play, 'zones', [z['n'] for z in zones])
print('roads', len(roads), 'green', len(green), 'labels', len(labels), 'streets idx', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('walk nodes', len(keep), 'of', len(JX), 'edges', len(e_out))
print('sizes', len(json.dumps(data, ensure_ascii=False, separators=(',', ':'))), len(json.dumps({'j': j, 'e': e_out}, separators=(',', ':'))))
