"""Build the Netanya data and walk blocks from raw sources.
Usage: python3 tools/netanya_build.py RAW_DIR OUT_DIR
Sources, collected on 24.12.2026:
- gis.json: the municipality's public ArcGIS Online services (services5.arcgis.com/ySpO9UsTrqoVbhLe, the maps "חינוך",
  "טיפול לגיל הרך" and "מיגון- מפת חירום נתניה" on netanya.maps.arcgis.com), trimmed to the themes used here and without
  staff names. sites: the municipal sites layer (atarim/1477), by theme id t: 50 kindergartens, 53 special education,
  51 independent and private, 63 daycares 0-3, 389 / 383 / 58 other daycares and rehabilitation daycares, 32 public gardens,
  341 main parks, 810 community gardens, 806 dog corners, 195 shelters, 25 / 160 community centres, 808 early-childhood
  centres, 24 / 23 culture, 26 libraries, 500 tipat halav (not used). mig: מיגוניות (1396), mah: protected parking
  floors (1383), hoods: neighbourhoods (46), hn: [street, number, lat, lon] from the building outlines (709),
  bnd: the 2024 city line (626), kg2025_missing: 16 kindergartens of the 2025 layer that the current one no longer has.
- osm.json from OpenStreetMap through Overpass: hw, gr, adr (tiled), poi. bbox 32.225,34.805,32.385,34.925.
- meonot.json (Education Ministry daycares, whole country; Netanya is code 74005) and tipot.json (Health Ministry
  tipat halav stations, whole country).
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib

RAW, OUT = sys.argv[1], sys.argv[2]
G = json.load(open(os.path.join(RAW, 'gis.json'), encoding='utf-8'))
O = json.load(open(os.path.join(RAW, 'osm.json'), encoding='utf-8'))
LAT0, LON0 = 32.305, 34.865
CO = math.cos(math.radians(LAT0)) * 111320
P = lambda lat, lon: (round((lon - LON0) * CO), round((lat - LAT0) * 110540))
Pf = lambda lat, lon: ((lon - LON0) * CO, (lat - LAT0) * 110540)


def merc(x, y):
    return (2 * math.atan(math.exp(y / 6378137)) - math.pi / 2) * 180 / math.pi, x / 6378137 * 180 / math.pi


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


def grings(f):  # esri polygon (lon/lat) to metric rings
    return [[Pf(y, x) for x, y in r] for r in f['geometry']['rings']]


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




def gpt(f):  # esri point already in lon/lat (outSR 4326)
    return P(f['geometry']['y'], f['geometry']['x'])


# ---------- boundary (the municipality's 2024 city line) ----------
BR = [[Pf(y, x) for x, y in r] for r in G['bnd']]
BR = [r for r in BR if len(r) > 10]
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


boundary = [enc(dp(r, 1.5)) for r in BR]

# ---------- neighbourhoods (municipal polygons) ----------
HP = [(clean(h['n']), max(([Pf(y, x) for x, y in r] for r in h['rings']), key=len)) for h in G['hoods']]
hoods = []
for n, r in HP:
    cx, cy = centroid(r)
    hoods.append([n, round(cx), round(cy)])


def hood_at(x, y):
    return next((n for n, r in HP if pip(x, y, r)), '')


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
      'water': 1, 'pitch': 2, 'forest': 3, 'wood': 3, 'scrub': 3, 'cemetery': 3, 'orchard': 3}
green, osm_pt = [], []
for e in O['gr']['elements']:
    tg = e.get('tags') or {}
    if e['type'] == 'relation' and e['id'] in (7155968, 7155974):
        continue  # two strips of open sea that would look like lakes on the map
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
        s = dp(r, 1.5)
        if len(s) >= 3:
            green.append([GT[k]] + enc(s))


def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


def norm_st(s):
    s = clean(s).replace('״', '"').replace('׳', "'").replace("''", '"')
    return re.sub(r'^(רח\'|רחוב)\s+', '', s)


# ---------- address index: municipal building outlines, OSM addresses, OSM street names ----------
addr = collections.defaultdict(dict)
streets = {}
gis_n = 0
SPOT = collections.defaultdict(list)
for st0, h, lat, lon in G['hn']:
    st, hn = norm_st(st0), clean(h).replace("'", '')
    px, py = P(lat, lon)
    if not st or not re.fullmatch(r'\d{1,4}[א-ת]?', hn) or hn == '0' or int(re.match(r'\d+', hn).group()) >= 900 or not inside(px, py):
        continue
    SPOT[st, hn].append((px, py))
for (st, hn), v in SPOT.items():
    # a number with several buildings gets the building nearest to their middle
    mx, my = sum(p[0] for p in v) / len(v), sum(p[1] for p in v) / len(v)
    addr[st][hn] = min(v, key=lambda p: math.dist(p, (mx, my))); gis_n += 1
osm_n = 0
for e in O['adr']['elements']:
    tg = e.get('tags') or {}
    st, hn = norm_st(tg.get('addr:street', '')), clean(tg.get('addr:housenumber', '')).replace("'", '')
    c = ecenter(e)
    if not st or not c or not re.fullmatch(r'\d{1,4}[א-ת]?', hn):
        continue
    x, y = P(*c)
    if not inside(x, y) or hn in addr[st]:
        continue
    addr[st][hn] = (x, y); osm_n += 1
addr = {k: v for k, v in addr.items() if v and not re.search(r'\d', k)}
# streets without house numbers: midpoint of the longest named OSM way inside the city
for nm, rc, pl in sorted(labels_src, key=lambda t: -sum(math.dist(a, b) for a, b in zip(t[2], t[2][1:]))):
    nm = norm_st(nm)
    if nm in streets or re.search(r'\d', nm):
        continue
    mid = pl[len(pl) // 2]
    if inside(*mid):
        streets[nm] = [round(mid[0]), round(mid[1])]
addr_out = {st: [[h, x, y] for h, (x, y) in sorted(v.items(), key=lambda kv: numkey(kv[0]))] for st, v in addr.items()}
streets = {k: v for k, v in streets.items() if k not in addr_out}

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


SK = collections.defaultdict(list)
for nm in set(addr_out) | set(streets):
    if nm not in SK[key(nm)]:
        SK[key(nm)].append(nm)


def best_street(st):
    k = key(st)
    if k in SK:
        return sorted(SK[k], key=lambda n: (n not in addr_out, n))[0]
    k2 = k.replace(' ', '')
    for kk, v in SK.items():
        if kk.replace(' ', '') == k2:
            return v[0]
    # the ministry often writes only the family name ("סוקולוב" for "סוקולוב נחום"): accept a single street that adds words
    w = set(k.split())
    more = [kk for kk in SK if w and w < set(kk.split())]
    if len(more) == 1:
        return SK[more[0]][0]
    m = difflib.get_close_matches(k, list(SK), n=1, cutoff=0.84)
    if m:
        print('street fuzzy:', st, '->', SK[m[0]][0])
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
    s2 = best_street(st)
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


# ---------- points ----------
pts = []


def add(p):
    x, y = p['x'], p['y']
    if not p.get('noLoc') and not p.get('out') and not inside(x, y):
        # municipal places just outside the OSM boundary line are kept (the two boundaries differ by a few metres)
        if p.get('src') == 'g' and dist_to_boundary(x, y) < 250:
            print('outside the OSM boundary, kept:', p['c'], p['n'], p.get('a'), round(dist_to_boundary(x, y)))
        else:
            if p.get('src') != 'o':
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




gx = lambda f: tuple(f['_g']) if isinstance(f.get('_g'), list) else None


def full(v):
    """GIS text fields are cut at about 30 characters. A cut address is dropped; a cut list is trimmed to its last full item."""
    v = clean(v)
    return '' if len(v) >= 27 or '--' in v else v


def items(v):
    v = clean(v)
    return v.rsplit(',', 1)[0].strip() if len(v) >= 27 and ',' in v else v



def phone_any(s):
    d = re.sub(r'\D', '', str(s or ''))
    if len(d) == 9 and d[0] == '5':
        d = '0' + d
    if len(d) == 8 and d[0] in '2389':
        d = '0' + d
    return phone(d)


SITES = collections.defaultdict(list)
for q in G['sites']:
    x, y = P(q['lat'], q['lon'])
    st, h = norm_st(q['st']), clean(q['h'])
    q.update(x=x, y=y, st=st, h='' if h in ('0', '999') else h, n=clean(q['n']).replace("''", '"'), d=clean(q['d']), hood=clean(q['hood']) or hood_at(x, y))
    q['a'] = (st + ' ' + q['h']).strip()
    SITES[q['t']].append(q)


def phone_nt(s):
    """Netanya landlines are often written as 7 digits, without 09."""
    d = re.sub(r'\D', '', str(s or ''))
    return phone('09' + d if len(d) == 7 else d)


# kindergartens: municipal sites 50 (regular), 53 (special education) and 51 (independent, recognized and private).
# The name ends with the municipal kindergarten number. The age group comes from the municipal description.
STREAM = {'ממלכתי': 'ממלכתי', 'ממלכתי דתי': 'ממלכתי דתי', 'חמ"ד': 'ממלכתי דתי', 'חרדי': 'חרדי',
          'ממלכתי חרדי': 'ממלכתי חרדי', 'ממלכתי חרדי- בנים': 'ממלכתי חרדי, בנים', 'ממלכתי חרדי- בנות': 'ממלכתי חרדי, בנות'}
PROT = {'ממ"ד': 'ממ"ד', 'יש מקלט צמוד': 'מקלט צמוד', 'ממ"ד ויש מקלט צמוד': 'ממ"ד ומקלט צמוד', 'ללא מיגון': 'ללא מיגון, לפי העירייה'}
DCW = re.compile(r'מעון|פעוטון|משפחתון')
gan_noage, gan_dup, seen_gan, private = [], [], set(), []
for q in SITES[50] + SITES[53] + SITES[51]:
    nm, num = q['n'], ''
    m = re.match(r'^(.*?)(?:\s*[-–]\s*(\d{1,6})|\s+(\d{3,6}))$', nm)
    if m and m.group(1):
        nm, num = m.group(1).strip(' -'), m.group(2) or m.group(3)
    nm = clean(re.sub(r'\s*-\s*', '-', nm) if nm.count('"') % 2 else nm)
    if q['t'] == 51 and (DCW.search(q['tt'] + ' ' + q['n']) or 'פרטי' in q['tt'] + q['d']):
        private.append(q); continue
    k = (num or nm, q['a'])
    if k in seen_gan:
        gan_dup.append((q['n'], q['a'])); continue
    seen_gan.add(k)
    d = q['d']
    if q['t'] == 51 and d not in STREAM:
        w = 'בנות' if 'בנות' in d else 'בנים' if 'בנים' in d else ''
        meg = 'מוכר שאינו רשמי' + (', ' + w if w else '') if 'לא רשמי' in q['tt'] else 'עצמאי'
    else:
        meg = STREAM.get(d, d)
    p = {'c': 'gan', 'x': q['x'], 'y': q['y'], 'n': nm if nm.startswith('גן ') else 'גן ' + nm, 'a': q['a'], 'meg': meg,
         'age': q['age'], 'ph': phone_nt(q['ph']), 'num': num, 'hood': q['hood'], 'prot': PROT.get(clean(q['pn']), ''), 'src': 'g'}
    if q['t'] == 53:
        p['sp'] = 1
    if not q['age']:
        gan_noage.append(q['n'])
    add(p)

# daycares: Education Ministry (code 74005). The municipal layer carries the ministry's code at the end of the name,
# so the two lists are joined by code, then by address and phone. The location is the municipal one.
M = json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8'))
M = M['list'] if isinstance(M, dict) else M
M = [m for m in M if m.get('codE_YISHUV_MISGERET') == 74005]
akey = lambda a: key(norm_st(a))
nk = lambda n: key(re.sub(r'(מעונות|מעון|פעוטון|משפחתון|גן|נתניה|אמונה|נעמת|נעמ"ת|ויצו|ויצ"ו|-|"|\d+)', ' ', n))
nin = lambda p, q: bool(p) and bool(q) and (p in q or q in p)
MUNI = [{'n': clean(re.sub(r'\s*-?\s*\d{3,6}\s*$', '', q['n'])), 'code': (re.findall(r'(\d{3,6})\s*$', q['n']) or [''])[0], 'a': q['a'],
         'ph': phone_nt(q['ph']), 'xy': (q['x'], q['y']), 'hood': q['hood'], 'q': q, 'used': False}
        for q in SITES[63] + SITES[389] + SITES[383] + SITES[58] + private]
REC = []
for m in M:
    st = clean(m['rechoV_MISGERET']); hn = str(m['mispaR_BAIT'] or '').strip()
    hn = '' if hn == '0' else hn
    ph = phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON'])) if m.get('telephonE_MAON') else ''
    REC.append({'m': m, 'a': (st + ' ' + hn).strip(), 'hn': hn, 'ph': ph, 'mu': None,
                'n': re.sub(r'\s+', ' ', clean(m['sheM_MISGERET_IRGUNIT']).replace('"', '')).strip(' -')})
TESTS = [lambda r, u: bool(u['code']) and u['code'] == str(r['m']['semeL_MISGERET_IRGUNIT']),
         lambda r, u: akey(u['a']) == akey(r['a']) and nin(nk(u['n']), nk(r['n'])),
         lambda r, u: bool(u['ph']) and u['ph'] == r['ph'] and nin(nk(u['n']), nk(r['n'])),
         lambda r, u: akey(u['a']) == akey(r['a']) and not u['code'] and u['q']['t'] != 58]
for test in TESTS:
    for r in REC:
        if r['mu']:
            continue
        u = next((u for u in MUNI if not u['used'] and test(r, u)), None)
        if u:
            u['used'] = True; r['mu'] = u
no_loc_dc, dc_approx, dc_match, dc_diff = [], [], [], []
for r in REC:
    m, a, hn, mu = r['m'], r['a'], r['hn'], r['mu']
    g = geocode(a)
    a_show = (g[3] + ' ' + hn).strip() if g and not g[2] else a
    p = {'c': 'daycare', 'n': r['n'], 'st': clean(m['teuR_STATUS_RISHUY']), 'ph': r['ph'] or (mu and mu['ph']), 'own': clean(m['sheM_BAALUT']),
         'sem': str(m['semeL_MISGERET_IRGUNIT']), 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e'}
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if m.get('teuR_SHLAV_TIPUL') and 'צו הפסקה' in m['teuR_SHLAV_TIPUL']:
        p['warn'] = 1
    if mu:
        dc_match.append((r['n'], a, mu['n'], mu['a']))
        far = bool(g) and g[2] in (0, 2) and math.dist(g[:2], mu['xy']) > 150
        same = best_street(split_addr(mu['a'])[0]) == best_street(split_addr(a)[0]) and split_addr(mu['a'])[1] == split_addr(a)[1]
        if akey(mu['a']) != akey(a) and not same and (far or not g):
            a_show += ' (לפי העירייה: ' + mu['a'] + ')'
            dc_diff.append((r['n'], a, mu['a'], round(math.dist(g[:2], mu['xy'])) if g else None))
    # the ministry's address, when it is an exact house number, wins; the municipal point is used when they agree or it is not found
    if g and not g[2] and not (mu and math.dist(g[:2], mu['xy']) <= 150):
        p['x'], p['y'] = g[0], g[1]
    elif mu:
        p['x'], p['y'] = mu['xy']
    elif g:
        p['x'], p['y'] = g[0], g[1]
        p['approx'] = g[2]; dc_approx.append((p['n'], a, g[2], g[3]))
    else:
        p['x'], p['y'], p['noLoc'] = 0, 0, 1
        no_loc_dc.append((p['n'], a))
    p['a'] = a_show
    if not p.get('noLoc'):
        p['hood'] = hood_at(p['x'], p['y'])
    add(p)
muni_only, mo_seen = [], []
for u in MUNI:
    if u['used']:
        continue
    q = u['q']; reh = 'שיקומי' in q['tt'] + q['d'] or 'שקומי' in q['d'] or 'פעוטות' in q['d']
    if any(math.dist(u['xy'], z['xy']) < 60 and (nin(nk(u['n']), nk(z['n'])) or (reh and z['reh'])) for z in mo_seen):
        continue
    mo_seen.append({'xy': u['xy'], 'n': u['n'], 'reh': reh})
    nm = u['n']
    t = ('מעון יום שיקומי לפעוטות, לפי מפת העירייה' if reh else 'מסגרת לגיל הרך, לפי מפת העירייה') + '. לא מופיעה ברשימת משרד החינוך'
    if add({'c': 'daycare', 'x': u['xy'][0], 'y': u['xy'][1], 'n': nm, 'a': u['a'], 'ph': u['ph'], 'hood': u['hood'],
            'st': 'לא צוין במקור', 't': t.replace('מופיעה', 'מופיע') if reh else t, 'src': 'g'}):
        muni_only.append((nm, u['a'], q['t'], u['code']))

# tipat halav: Health Ministry, in the city plus stations within 1.2 km outside it (out:1, oc)
DAYS = 'אבגדהוש'
T = json.load(open(os.path.join(RAW, 'tipot.json'), encoding='utf-8'))
T = T if isinstance(T, list) else next(v for v in T.values() if isinstance(v, list))
for t in T:
    if not t.get('yCordinate') or not t.get('xCordinate') or t.get('close'):
        continue
    x, y = P(t['yCordinate'], t['xCordinate'])
    cn = clean(t['cityName'])
    if not inbb(x, y):
        continue
    ins = inside(x, y) or cn == 'נתניה'
    if not ins and dist_to_boundary(x, y) > 1200:
        continue
    hrs = []
    for o in t.get('openingTimes') or []:
        iv = ', '.join(w['intervalOfTime'] for w in o.get('workingHours') or [] if w.get('intervalOfTime'))
        if iv and 1 <= o['dayNumber'] <= 7:
            hrs.append(DAYS[o['dayNumber'] - 1] + ' ' + iv)
    ad = (clean(t['streetName']) + ' ' + clean(str(t.get('buildingNum') or ''))).strip()
    if clean(t.get('addressComments')):
        ad += ', ' + clean(t['addressComments'])
    p = {'c': 'tipa', 'x': x, 'y': y, 'n': clean(t['stationName']), 'a': ad,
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

# playgrounds: OSM only, the municipality publishes no playground layer
play_pts = []
osm_play = 0
for e in O['poi']['elements']:
    tg = e['tags']
    if tg.get('leisure') != 'playground':
        continue
    c = ecenter(e)
    if not c:
        continue
    x, y = P(*c)
    if any(math.dist((x, y), q) < 20 for q in play_pts):
        continue
    nm = clean(tg.get('name:he') or tg.get('name'))
    if nm and not re.search('[֐-׿]', nm):
        nm = ''
    if add({'c': 'play', 'x': x, 'y': y, 'n': nm or 'גן שעשועים', 'src': 'o'}):
        play_pts.append((x, y)); osm_play += 1

# gardens: municipal public gardens (32) and main parks (341). Dog corners (806) and community gardens (810) are marked
# on the garden they sit in (within 60 m); the others become points of their own. Then OSM parks and named gardens.
GD = []
for q in SITES[341] + SITES[32]:
    if 'פרטית' in q['tt']:
        continue
    if any(math.dist((q['x'], q['y']), (g['x'], g['y'])) < 15 for g in GD):
        continue
    GD.append({'n': q['n'], 'a': q['a'], 'x': q['x'], 'y': q['y'], 'hood': q['hood'], 'dog': False, 'cg': '', 'main': q['t'] == 341})
extra = []
for q in SITES[806]:
    near = [g for g in GD if math.dist((g['x'], g['y']), (q['x'], q['y'])) < 60]
    if near:
        min(near, key=lambda g: math.dist((g['x'], g['y']), (q['x'], q['y'])))['dog'] = True
    else:
        extra.append({'c': 'garden', 'x': q['x'], 'y': q['y'], 'n': 'גינת כלבים', 'a': q['a'], 'hood': q['hood'], 't': 'גינת כלבים, לפי העירייה', 'src': 'g'})
for q in SITES[810]:
    if 'סגור' in q['tt'] + q['n']:
        continue
    near = [g for g in GD if math.dist((g['x'], g['y']), (q['x'], q['y'])) < 60]
    if near:
        min(near, key=lambda g: math.dist((g['x'], g['y']), (q['x'], q['y'])))['cg'] = '1'
    else:
        extra.append({'c': 'garden', 'x': q['x'], 'y': q['y'], 'n': 'גינה קהילתית ' + q['n'].replace('קהילתית ', ''), 'a': q['a'], 'hood': q['hood'],
                      't': 'גינה קהילתית, לפי העירייה', 'src': 'g'})
g_pts = []
gis_gardens = osm_gardens = 0
for g in GD:
    w = [s for s, f in (('גינת כלבים', g['dog']), ('גינה קהילתית', g['cg'])) if f]
    t = ('פארק' if g['main'] or g['n'].startswith('פארק') else 'גינה ציבורית') + (', עם ' + ' ו'.join(w) if w else '')
    if add({'c': 'garden', 'x': g['x'], 'y': g['y'], 'n': g['n'] or 'גינה ציבורית', 'a': g['a'], 'hood': g['hood'], 't': t, 'src': 'g'}):
        g_pts.append((g['x'], g['y'])); gis_gardens += 1
for q in extra:
    if add(q):
        g_pts.append((q['x'], q['y'])); gis_gardens += 1
for e in O['poi']['elements']:
    tg = e['tags']
    if tg.get('leisure') not in ('park', 'garden'):
        continue
    nm = clean(tg.get('name:he') or tg.get('name'))
    if nm and not re.search('[֐-׿]', nm):
        nm = ''
    if tg['leisure'] == 'garden' and not nm:
        continue
    c = ecenter(e)
    if not c:
        continue
    x, y = P(*c)
    if any(math.dist((x, y), q) < 60 for q in g_pts):
        continue
    if add({'c': 'garden', 'x': x, 'y': y, 'n': nm or 'גינה ציבורית', 't': 'פארק' if nm.startswith('פארק') else 'גינה ציבורית', 'src': 'o'}):
        g_pts.append((x, y)); osm_gardens += 1

# community centres: municipal early-childhood centres (808), community centres (25, 160), libraries (26), museums and
# culture (23, 24), then OSM community centres, libraries and arts centres with Hebrew names more than 80 m away
c_pts = []
# early-childhood centres: address and services from the centres' own pages on the municipal site
PMCU = 'https://www.netanya.muni.il/Residents/Education/Preschool/PMC/Pages/'
PMC = {'דרום': ('המרכז לגיל הרך ע"ש ויינברג', 'שד גולדה מאיר 6', 'WeinbergCenter.aspx'),
       'נאות שקד': ('המרכז לגיל הרך נאות שקד', 'שמורק 25', 'NeotShakedCenter.aspx'),
       'גיצבורג': ('המרכז לגיל הרך בית גינסבורג', 'אבא הלל סילבר 24', 'GinsburgCenter.aspx')}
NOTC = re.compile(r'למען החייל|אמפי|בימת|יד לבנים|לעיוורים|לעולה|עמותת|מרכז הדרכה לנוער|תזמורת')
for t0 in (808, 25, 160, 26, 24, 23):
    for q in SITES[t0]:
        if NOTC.search(q['n'] + q['tt']) or not q['n'] or 'אנדרטה' in q['tt']:
            continue
        nm = re.sub(r'\s*-\s*', ' - ', q['n']).strip()
        base = lambda s: re.sub(r'[^א-ת]', '', re.sub(r'(מתנ"ס|מרכז קהילתי|ספריית|ספרייה)', '', s))
        kind = {808: 'dev', 25: 'c', 160: 'c', 26: 'l'}.get(t0, 'x')
        if any(z[2] == kind and math.dist(z[:2], (q['x'], q['y'])) < 60 for z in c_pts):
            continue
        t = {808: 'מרכז עירוני לגיל הרך', 26: 'ספרייה', 24: 'תרבות והעשרה', 23: 'מוזיאון או גלריה'}.get(t0, 'מתנ"ס' if 'מתנ' in nm else 'מרכז קהילתי')
        ph = phone_nt(q['ph']) or (phone_nt(q['d']) if re.fullmatch(r'0\d-?\d{7}', q['d']) else '')
        more = {}
        if t0 == 808:
            nm, q['a'], u = next(v for k0, v in PMC.items() if k0 in q['n'])
            t = 'מרכז עירוני לגיל הרך: ריפוי בעיסוק, ריפוי בדיבור, פיזיותרפיה, טיפול פסיכולוגי ורגשי, סדנאות וקבוצות'
            more = {'dev': 1, 'ages': 'לידה עד 6', 'web': PMCU + u}
        if add({**more, 'c': 'comm', 'x': q['x'], 'y': q['y'], 'n': nm, 'a': q['a'], 'hood': q['hood'], 'ph': ph, 't': t + ', לפי העירייה', 'src': 'g'}):
            c_pts.append((q['x'], q['y'], kind))
for e in O['poi']['elements']:
    tg = e['tags']
    if tg.get('amenity') not in ('community_centre', 'library', 'arts_centre'):
        continue
    nm = clean(tg.get('name:he') or tg.get('name'))
    if not nm or not re.search('[֐-׿]', nm) or 'גמלאי' in nm:
        continue
    x, y = P(*ecenter(e))
    if any(math.dist((x, y), q[:2]) < 80 for q in c_pts):
        continue
    t = 'ספרייה' if tg['amenity'] == 'library' else 'מרכז אמנויות' if tg['amenity'] == 'arts_centre' else 'מתנ"ס' if 'מתנ' in nm else 'מרכז קהילתי'
    if add({'c': 'comm', 'x': x, 'y': y, 'n': nm, 't': t + ', לפי OpenStreetMap', 'src': 'o'}):
        c_pts.append((x, y, 'o'))

# public shelters (195), מיגוניות and the protected parking floors on the municipal emergency map
for q in SITES[195]:
    lv = 'תת־קרקעי' if 'תת' in clean(q.get('lv')) else 'עילי' if clean(q.get('lv')) else ''
    add({'c': 'shelter', 'x': q['x'], 'y': q['y'], 'n': re.sub(r"מקלט\s+ציבורי מס'\s*", 'מקלט ', q['n']), 'a': q['a'] + (', ' + clean(q.get('loc')) if clean(q.get('loc')) else ''),
         'hood': q['hood'], 'lv': lv, 't': 'מקלט ציבורי' + (', דו־תכליתי' if 'דו תכליתי' in clean(q['pn']) else ''), 'src': 'g'})
mig_pts = []
for q in G['mig']:
    x, y = P(q['lat'], q['lon'])
    if any(math.dist((x, y), z) < 8 for z in mig_pts):
        continue
    mig_pts.append((x, y))
    add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מיגונית ' + clean(q['n']), 'a': ', '.join(w for w in (clean(q['st']), clean(q['loc'])) if w and w not in clean(q['n'])),
         'hood': hood_at(x, y), 't': 'מיגונית', 'src': 'g'})
for q in G['mah']:
    x, y = P(q['lat'], q['lon'])
    lv = clean(q['lv'])
    fl = ' ו־'.join(re.findall(r'\d', lv))
    add({'c': 'shelter', 'x': x, 'y': y, 'n': 'חניון מוגן ' + clean(q['n']), 'a': (norm_st(q['st']) + ' ' + clean(q['h'])).strip(), 'hood': hood_at(x, y),
         'lv': ('קומה ' if len(re.findall(r'\d', lv)) == 1 else 'קומות ') + 'מינוס ' + fl if fl else '', 't': 'חניון תת־קרקעי לשעת חירום', 'src': 'g'})

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: gis', gis_n, 'osm', osm_n, 'streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('gan without age', len(gan_noage), gan_noage)
print('gan dup', gan_dup)
print('daycare matches', len(dc_match)); print('address differs', dc_diff)
print('muni only daycare', muni_only)
print('daycare rec', sum(1 for p in pts if p.get('rec')), 'approx', dc_approx, 'noLoc', no_loc_dc)
print('tipa', [(p['n'], p.get('oc')) for p in pts if p['c'] == 'tipa'])
print('play osm', osm_play, 'gardens gis', gis_gardens, 'osm', osm_gardens)
print('comm', [(p['n'], p['src']) for p in pts if p['c'] == 'comm'])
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
        'pts': pts, 'zones': [], 'labels': labels}
os.makedirs(OUT, exist_ok=True)
json.dump(data, open(os.path.join(OUT, 'data.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
json.dump({'j': j, 'e': e_out}, open(os.path.join(OUT, 'walk.json'), 'w'), separators=(',', ':'))
c = collections.Counter(p['c'] for p in pts)
print('points', dict(c))
print('by src', dict(collections.Counter((p['c'], p['src']) for p in pts)))
print('roads', len(roads), 'green', len(green), 'labels', len(labels), 'streets idx', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('walk nodes', len(keep), 'of', len(JX), 'edges', len(e_out))
print('sizes', len(json.dumps(data, ensure_ascii=False, separators=(',', ':'))), len(json.dumps({'j': j, 'e': e_out}, separators=(',', ':'))))
