"""Build the Even Yehuda data and walk blocks from raw sources.
Usage: python3 tools/evenyehuda_build.py RAW_DIR OUT_DIR   (needs numpy, scipy and shapely)
Sources, collected on 24.12.2026:
- gis.json: the council ArcGIS Online (owner Evenyehuda), services-eu1.arcgis.com/y7UVIOEVCKcRLh4T, service רקע_אבן_יהודה:
  addr (layer 15, house numbers), streets (layer 14), bnd (layer 18, council boundary). Read directly from the cloud.
- ganim.txt: the council registration booklet for תשפ״ז (ages from page 12, clusters from page 11). clusters.txt: the
  streets of each kindergarten cluster, page 11.
- shelters.txt: the council Google My Maps of public shelters (mid 1XAob6helkTNJisr15_X_OyeYlh3aOws).
- hw.json, gr.json, poi.json, addr.json: Overpass (highways, green areas, places, house numbers), bbox 32.235,34.855,32.305,34.93.
- meonot.json (Education Ministry daycares; Even Yehuda is code 1826) and tipot.json (Health Ministry).
Kindergarten points: GovMap places by name, where the council address or its shelter map agrees with them (GAN_LL).
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 32.2695, 34.8845
CO = math.cos(math.radians(LAT0)) * 111320
P = lambda lat, lon: (round((lon - LON0) * CO), round((lat - LAT0) * 110540))
Pf = lambda lat, lon: ((lon - LON0) * CO, (lat - LAT0) * 110540)
GIS = json.load(open(os.path.join(RAW, 'gis.json'), encoding='utf-8'))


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


# ---------- boundary: council GIS ----------
RING = [Pf(la, lo) for lo, la in GIS['bnd'][0]['geometry']['rings'][0]]
if RING[0] == RING[-1]:
    RING = RING[:-1]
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
POI_EL = ov('poi.json')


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


# ---------- address index: council GIS house numbers, OpenStreetMap for the rest ----------
def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


# spelling of the council layer -> the spelling on the street signs, in the council booklet and in OpenStreetMap
GV_FIX = {'המיסדים': 'המייסדים', 'קבוץ גלויות': 'קיבוץ גלויות', 'אילת השחר': 'איילת השחר', 'האיזמרגד': 'האזמרגד',
          'העדעד': 'עדעד', 'רקפות': 'הרקפות', 'חבצלת': 'חבצלת השרון', 'זוויתן': 'זויתן', 'השיקמה': 'השקמה'}


addr = collections.defaultdict(dict)
streets = {}
for f in GIS['addr']:
    nm = clean(f['attributes']['StrName'])
    nm = GV_FIX.get(nm, nm)
    h = clean(f['attributes']['Entery'])
    if not nm or not re.fullmatch(r'\d{1,3}[א-ת]?', h):
        continue
    addr[nm].setdefault(h, P(f['geometry']['y'], f['geometry']['x']))
for f in GIS['streets']:
    nm = clean(f['attributes']['Name'])
    nm = GV_FIX.get(nm, nm)
    if not nm or nm in addr or nm in streets:
        continue
    q = [Pf(la, lo) for lo, la in max(f['geometry']['paths'], key=len)]
    x, y = q[len(q) // 2]
    if inside(x, y):
        streets[nm] = [round(x), round(y)]
OSM_ADDR = {}
for e in ov('addr.json'):
    t = e.get('tags') or {}
    st, hn = clean(t.get('addr:street')), clean(t.get('addr:housenumber'))
    c = e.get('center') or ({'lat': e['lat'], 'lon': e['lon']} if 'lat' in e else None)
    if not st or not hn or not c or not re.fullmatch(r'\d+[א-ת]?', hn):
        continue
    st = GV_FIX.get(st, st)
    x, y = P(c['lat'], c['lon'])
    if st not in addr and inside(x, y):
        OSM_ADDR.setdefault(st, {}).setdefault(hn, (x, y))
for st, v in OSM_ADDR.items():
    addr[st] = v
for e in O['hw']:
    nm = clean(e['tg'].get('name:he') or e['tg'].get('name'))
    if not nm or nm in addr or nm in streets or len(e['g']) < 2:
        continue
    q = [Pf(a, b) for a, b in e['g']]
    x, y = q[len(q) // 2]
    if inside(x, y):
        streets[nm] = [round(x), round(y)]
addr = {k: v for k, v in addr.items() if v}
addr_out = {st: [[h, x, y] for h, (x, y) in sorted(v.items(), key=lambda kv: numkey(kv[0]))] for st, v in addr.items()}
streets = {k: v for k, v in streets.items() if k not in addr_out}


def wnorm(w):
    w = w.replace('"', '').replace("'", '')
    if len(w) > 3 and w[0] == 'ה':
        w = w[1:]
    return {'צרפתי': 'צרפת', 'יקינתון': 'יקינטון'}.get(w, w)


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'שדרת', 'סמטת', 'סמ', 'סימטת', 'ד"ר', 'הרב', 'רב'}


def key(s):
    s = re.sub(r'\([^)]*\)', ' ', s)
    ws = [w for w in re.split(r'[\s\-]+', clean(s).replace('״', '"').replace('׳', "'")) if w]
    ws = [w for w in ws if w.replace("'", '') not in STOP]
    return ' '.join(sorted(wnorm(w) for w in ws))


SK = collections.defaultdict(list)
for nm in set(addr_out) | set(streets):
    if nm not in SK[key(nm)]:
        SK[key(nm)].append(nm)


def best_street(st):
    k = key(st)
    if k in SK:
        return sorted(SK[k], key=lambda n: (n not in addr_out, -len(addr_out.get(n, [])), n))[0]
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


def corner(a, b):
    """Closest pair of address points of two streets: their midpoint."""
    sa, sb = best_street(a), best_street(b)
    A, B = list(addr.get(sa, {}).values()), list(addr.get(sb, {}).values())
    if not A or not B:
        return None
    p, q = min(((p, q) for p in A for q in B), key=lambda t: math.dist(*t))
    return (round((p[0] + q[0]) / 2), round((p[1] + q[1]) / 2))


# ---------- points ----------
pts = []


def add(p):
    x, y = p['x'], p['y']
    if not p.get('noLoc') and not p.get('out') and not inside(x, y):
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


# kindergartens: the council registration booklet. All are in shared compounds, so the points are spread.
GAN_LL = {'ההדרים 120': (32.26977, 34.89152), 'השרון 50': (32.26660, 34.88352), 'השלום 3': (32.26305, 34.88660), 'האלה 21': (32.27815, 34.89201),
          'האלון 31': (32.27544, 34.88900), 'השרון 67': (32.26649, 34.87835), 'עופרית 3': (32.26620, 34.89123), 'דודאים 8': (32.26875, 34.87836),
          'מרבד הקסמים 39': (32.28067, 34.88531), 'ותיקים 30': (32.26121, 34.88784), 'המחתרת 56': (32.27699, 34.88262)}
CL_GANS = collections.defaultdict(list)
GANS = [l.strip().split('|') for l in open(os.path.join(RAW, 'ganim.txt'), encoding='utf-8') if l.strip() and l[0] != '#']
for n, a, ages, stream, cl in sorted(GANS):
    CL_GANS[cl].append(n)
CL_NAME = {k: ', '.join(v[:-1]) + ' ו' + v[-1] for k, v in CL_GANS.items()}
for n, a, ages, stream, cl in GANS:
    x, y = spread(*P(*GAN_LL[a]))
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + n, 'a': a, 'meg': stream, 'age': ages, 'sp': 1 if cl == 'sp' else None,
         'zn': 'כל רחובות היישוב' if cl in ('all', 'sp') else CL_NAME[cl], 'src': 'g'})

# daycares: Education Ministry (code 1826), located by address against the address index
M = json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8'))
M = M['list'] if isinstance(M, dict) else M
M = [m for m in M if m.get('codE_YISHUV_MISGERET') == 1826]
no_loc_dc, dc_approx = [], []
for m in M:
    st = clean(m['rechoV_MISGERET']); hn = str(m['mispaR_BAIT'] or '').strip()
    if hn in ('0', 'None'):
        hn = ''
    a = (st + ' ' + hn).strip()
    g = geocode(a)
    ph = ''
    if m.get('telephonE_MAON'):
        ph = phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON']))
    nm = re.sub(r'\s+', ' ', clean(m['sheM_MISGERET_IRGUNIT']).strip(' -"'))
    # a private person's name is not shown, and the WIZO daycare is listed under the town's name
    nm = {'מצר מורן -הבית של אמא': 'הבית של אמא', 'אבן יהודה': 'מעון ויצו אבן יהודה'}.get(nm, nm)
    if st.startswith('שכ'):
        a = 'כפר הנוער הדסים'
        g = P(32.28596, 34.88498) + (3, a)  # GovMap: the youth village
    elif nm.startswith('מעון ויצו'):
        g = P(32.27108, 34.88452) + (0, a)  # GovMap: מעון יום ויצ"ו
    p = {'c': 'daycare', 'n': nm, 'a': a, 'st': clean(m['teuR_STATUS_RISHUY']), 'ph': ph, 'own': clean(m['sheM_BAALUT']),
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

# tipat halav: Health Ministry, in the town plus stations within 1.2 km outside it (out:1, oc)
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
    ins = inside(x, y) or cn == 'אבן יהודה'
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

# OSM places
POI = []
for e in POI_EL:
    t = e.get('tags') or {}
    xy = ctr(e)
    if not xy or not inside(*xy):
        continue
    k = t.get('leisure') if t.get('leisure') in ('playground', 'park', 'garden') else t.get('amenity')
    POI.append({'k': k, 'n': clean(t.get('name:he') or t.get('name')), 'xy': xy})

# names from the council lists (gardens and accessibility pages, planning programme 2026) for places that OpenStreetMap maps
# without a name: only where one OSM place lies on the street the council names. (name, lat, lon, street)
GNAMES = [('גן ברונר', 32.26077, 34.88964, 'ההדרים'), ('גינת ברקן', 32.26755, 34.88182, 'ברקן'), ('גינת אגמון', 32.26535, 34.88363, 'אגמון'),
          ('גן בכר', 32.26973, 34.88632, 'המייסדים'), ('גן הדודאים', 32.26858, 34.87890, 'דודאים'), ('גן עופרית', 32.26658, 34.89046, 'ההדרים'),
          ('גן גליץ דגן', 32.27026, 34.89356, 'דגן'), ('גן האורן', 32.27538, 34.88855, 'האורן'), ('גן הבנים', 32.28180, 34.87980, 'הבנים'),
          ('גינת כליל החורש', 32.27612, 34.88484, 'כליל החורש'), ('גינת הזית', 32.27681, 34.89145, 'הזית'), ('גן מכבי', 32.27455, 34.89380, 'מכבי'),
          ('גן אבן ספיר', 32.27146, 34.89054, 'השיטה'), ('גן הרימונים', 32.27274, 34.88728, 'הרימונים'), ('גינת שבזי', 32.27995, 34.88212, 'שבזי'),
          ('גינת יערה', 32.27253, 34.87618, 'יערה')]
GN = [(n, P(la, lo), st) for n, la, lo, st in GNAMES]


def council_name(x, y):
    d, n, st = min((math.dist(p, (x, y)), n, st) for n, p, st in GN)
    return (n, st) if d < 48 else ('', '')


play_pts, used_names = [], set()
for e in POI:
    if e['k'] != 'playground':
        continue
    x, y = e['xy']
    if any(math.dist((x, y), q) < 40 for q in play_pts):
        continue
    cn, st = council_name(x, y)
    nm = e['n'] if re.search('[\u0590-\u05ff]', e['n']) else ''
    if add({'c': 'play', 'x': x, 'y': y, 'n': ('גן שעשועים, ' + cn) if cn else nm or 'גן שעשועים', 'a': st, 'src': 'o'}):
        play_pts.append((x, y)); used_names.add(cn)

g_pts = []
for e in POI:
    if e['k'] not in ('park', 'garden'):
        continue
    nm = e['n'] if re.search('[\u0590-\u05ff]', e['n']) else ''
    if e['k'] == 'garden' and not nm:
        continue
    x, y = e['xy']
    if any(math.dist((x, y), q) < 40 for q in g_pts):
        continue
    cn, st = council_name(x, y)
    if cn and any(p['c'] == 'garden' and p['n'] == cn for p in pts):
        cn = st = ''
    if add({'c': 'garden', 'x': x, 'y': y, 'n': cn or nm or 'גינה ציבורית', 'a': st, 't': 'גינה ציבורית', 'src': 'o'}):
        g_pts.append((x, y)); used_names.add(cn)
print('council garden names not used', [n for n, _, _ in GN if n not in used_names])
# the two dog parks: named on the council page, located in OpenStreetMap
for n, la, lo in (('גינת כלבים, גינת הברקן', 32.26728, 34.88175), ('גינת כלבים, חורשת וינקלר', 32.26492, 34.88975)):
    x, y = P(la, lo)
    add({'c': 'garden', 'x': x, 'y': y, 'n': n, 't': 'גינת כלבים', 'src': 'o'})

# community centre and library: the council and community centre sites, placed by the council house numbers
x, y = geocode('שבזי 1')[:2]
add({'c': 'comm', 'x': x, 'y': y, 'n': 'המרכז הקהילתי אבן יהודה', 'a': 'שבזי 1', 'ph': '09-8910070', 'h': 'א׳-ה׳ 08:00-19:00',
     't': 'מרכז קהילתי',
     'chug': 'ג׳ימבורי מגיל לידה במרכז הגיל הרך "בייבי אבניו", בהרשמה מראש. את המיקום והשעות בררו במרכז', 'web': 'https://www.evenyehuda.org.il/', 'src': 'g'})
x, y = geocode('המייסדים 70')[:2]
add({'c': 'comm', 'x': x, 'y': y, 'n': 'הספרייה הציבורית', 'a': 'המייסדים 70', 'ph': '09-8999788', 't': 'ספרייה, עם שעות סיפור לילדים',
     'h': 'א׳, ה׳ 15:00-19:00 | ג׳ 15:00-20:00 | ב׳, ו׳ 08:30-13:00', 'web': 'https://www.even-yehuda.muni.il/community/library/', 'src': 'g'})

# shelters: the council map
sh_n = 0
for l in open(os.path.join(RAW, 'shelters.txt'), encoding='utf-8'):
    if l[0] not in 'smp' or l[1] != '|':
        continue
    k, a, lo, la, note = l.rstrip('\n').split('|')
    x, y = P(float(la), float(lo))
    t = {'s': 'מקלט ציבורי', 'm': 'מיגונית', 'p': 'מחסה ציבורי מונגש'}[k]
    if note == '2':
        t = 'שתי מיגוניות'
    if note.startswith('a'):
        t += ', נגיש לאנשים עם מוגבלות בראייה'
    if ',' in note:
        t += ', ' + note.split(',')[1]
    nm = {'s': 'מקלט ', 'm': 'מיגונית ', 'p': ''}[k] + a
    if add({'c': 'shelter', 'x': x, 'y': y, 'n': nm.replace('מחסה ציבורי, ', ''), 'a': a if k != 'p' else 'המייסדים, מרכז קרסו', 't': t, 'src': 'g'}):
        sh_n += 1

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('gans', sum(1 for p in pts if p['c'] == 'gan'))
print('daycare rec', sum(1 for p in pts if p.get('rec')), 'approx', dc_approx, 'noLoc', no_loc_dc)
print('tipa', [(p['n'], p.get('oc')) for p in pts if p['c'] == 'tipa'])
print('comm', [(p['n'], p['src']) for p in pts if p['c'] == 'comm'])
print('shelters', sh_n)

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

# ---------- registration clusters: the council publishes street lists, no map ----------
# Every address point gets the cluster of its street; a cluster is the union of the Voronoi cells of its addresses.
import numpy as np
from scipy.spatial import Voronoi
from shapely.geometry import Polygon, Point
from shapely.ops import unary_union
CL_FIX = {'סמ\' הורדים': 'הורדים', 'מעלה ארגמן': 'מעלה הארגמן', 'סמ\' ניצנים': 'סמטת הניצנים', 'סמ\' גומא': 'סמטת הגומא'}
RULES = {}
for l in open(os.path.join(RAW, 'clusters.txt'), encoding='utf-8'):
    z, r = l.strip().split('|')
    for t in r.split(', '):
        m = re.match(r'(.*?) (\d+)-(\d+)$', t)
        st, lo, hi = (m.group(1), int(m.group(2)), int(m.group(3))) if m else (t, 0, 10 ** 6)
        st = CL_FIX.get(st, re.sub("^סמ' ", 'סמטת ', st))
        RULES.setdefault(GV_FIX.get(st, st), []).append((z, lo, hi))


def zone_of(st, n):
    return next((z for z, lo, hi in RULES.get(st, []) if lo <= n <= hi), None)


S, L, seen = [], [], set()
for st, v in addr_out.items():
    for h, x, y in v:
        if (x, y) not in seen:
            seen.add((x, y)); S.append((x, y)); L.append(zone_of(st, numkey(h)[0]))
for st, (x, y) in streets.items():
    if st in RULES and len(RULES[st]) == 1 and (x, y) not in seen:
        seen.add((x, y)); S.append((x, y)); L.append(RULES[st][0][0])
print('addresses per cluster', collections.Counter(L))
print('streets in no cluster', sorted(st for st in addr_out if st not in RULES))
print('listed streets without a location', sorted(st for st in RULES if st not in addr_out and st not in streets))
# the built-up area only: cells are cut 150 m from the addresses, so open land gets no cluster
town = Polygon(RING).buffer(0)
far = [(sx * 20000, sy * 20000) for sx in (-1, 1) for sy in (-1, 1)]
vor = Voronoi(np.array(S + far, dtype=float))
cells = collections.defaultdict(list)
for i, z in enumerate(L):
    reg = vor.regions[vor.point_region[i]]
    if z and reg and -1 not in reg:
        cells[z].append(Polygon([vor.vertices[k] for k in reg]).intersection(Point(S[i]).buffer(150)))
zones = []
for z in '123':
    g = unary_union(cells[z]).buffer(6).buffer(-6).intersection(town).simplify(4)
    polys = sorted((q for q in getattr(g, 'geoms', [g]) if q.area > 2000), key=lambda q: -q.area)
    zones.append({'n': 'אזור רישום ' + CL_NAME[z], 'city': 'r', 'r': [enc(list(r.coords)[:-1]) for q in polys for r in [q.exterior] + [i for i in q.interiors if Polygon(i).area > 2000]]})
    print('cluster', z, CL_NAME[z], len(polys), 'parts', round(sum(q.area for q in polys) / 1e4, 1), 'ha',
          'gans outside', [p['n'] for p in pts if p['c'] == 'gan' and p.get('zn') == CL_NAME[z] and not g.contains(Point(p['x'], p['y']))])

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
