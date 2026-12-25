"""Build the Azor (the local council, not the word "area") data and walk blocks from raw sources.
Usage: python3 tools/azor_build.py RAW_DIR OUT_DIR
Sources, collected on 24-25.12.2026:
- ganim.tsv: the council page https://www.azor.muni.il/רשימת-מוסדות-חינוך/ (21 kindergartens: name, type, address, phone;
  staff names not collected). The page gives no ages and no school year.
- gis.json: the council's public map https://up.intertown.co.il/azr/public/ (Intertown UP), read in the browser: public
  shelters (12), public gardens (8, centroids) and the points of public buildings used here.
- govmap.json: GovMap address search (autocomplete, 829 queries, read with Playwright): id -> text, kind, lat, lon.
- bnd.json, hw.json, gr.json, poi.json, addr.json: Overpass (maps.mail.ru mirror): boundary relation 1382459, highways and
  green areas in bbox 32.000,34.775,32.045,34.835 (out geom), places and house numbers in 32.012,34.790,32.036,34.822.
- meonot.json (Education Ministry daycares; Azor is code 5652) and tipot.json (Health Ministry, stations around).
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 32.0236, 34.8068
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


# ---------- boundary: OpenStreetMap ----------
segs = [[(p['lat'], p['lon']) for p in m['geometry']] for m in ov('bnd.json')[0]['members'] if m['role'] == 'outer']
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
POI_EL = ov('poi.json')


def ctr(e):
    if 'lat' in e:
        return P(e['lat'], e['lon'])
    c = e.get('center')
    return P(c['lat'], c['lon']) if c else None


hoods = []
for e in POI_EL:
    t = e.get('tags') or {}
    if t.get('place') in ('neighbourhood', 'suburb', 'quarter') and t.get('name') and t['name'] != 'שיכון שבענה':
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
GV_FIX = {'שדרות בן גוריון': 'בן גוריון', 'העלייה השניה': 'העלייה השנייה', "שדרות דוד ז'זק": "שדרות דוד ז'ז'ק", "דוד ז'ז'ק": "שדרות דוד ז'ז'ק",
          'שוחט מניה': 'מניה שוחט', 'צדוק': 'צדוק עורקבי', "אנילביץ'": 'אנילביץ', 'דרך השבעה': 'השבעה'}
NOT_STREETS = {'הנתיב המהיר', 'גשר היובל', 'נתיב תחבורה תיבורית', 'כביש ירושלים תל אביב'}
addr = collections.defaultdict(dict)
streets = {}
for v in json.load(open(os.path.join(RAW, 'govmap.json'), encoding='utf-8')).values():
    if v['k'] not in ('address', 'street') or not re.search(r'אזור\s*$', v['t']):
        continue
    t = re.sub(r'\s*אזור\s*$', '', clean(v['t']))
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
for e in ov('addr.json'):
    t = e.get('tags') or {}
    st, hn = clean(t.get('addr:street')), clean(t.get('addr:housenumber'))
    c = e.get('center') or ({'lat': e['lat'], 'lon': e['lon']} if 'lat' in e else None)
    hn = hn.split('-')[0]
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
    nm = GV_FIX.get(nm, nm)
    if not nm or nm in addr or nm in streets or nm in NOT_STREETS or len(e['g']) < 2:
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
    return w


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


# kindergartens: the council list. The point is the named point of the same kindergarten in GovMap when it is within 150 m
# of the listed address, or 250 m when that house number is missing (GovMap keeps some old locations), otherwise the address.
GIS = json.load(open(os.path.join(RAW, 'gis.json'), encoding='utf-8'))
KG_PT = {}
for v in json.load(open(os.path.join(RAW, 'govmap.json'), encoding='utf-8')).values():
    m = re.match(r'^גן ילדים (?:- )?(\S+) אזור$', clean(v['t']))
    if m:
        KG_PT.setdefault(m.group(1), []).append(P(v['lat'], v['lon']))
SITE = {k: P(*ll) for k, ll in GIS['sites'].items()}  # addresses that GovMap has no house number for
KIND = {'חובה': 'גן חובה', 'טט"ח': 'טרום טרום חובה (טט"ח)', 'חינוך מיוחד': 'חינוך מיוחד'}
gan_log = []
for line in open(os.path.join(RAW, 'ganim.tsv'), encoding='utf-8'):
    line = line.rstrip('\n')
    if not line or line.startswith('#'):
        continue
    n, kind, a, ph = line.split('|')
    g = SITE[a] + (0, a) if a in SITE else geocode(a)
    near = [q for q in KG_PT.get(n, []) if math.dist(q, g[:2]) < (250 if g[2] else 150)]
    x, y, apx = (*near[0], None) if near else (g[0], g[1], g[2] or None)
    gan_log.append((n, a, 'named' if near else 'address', apx))
    x, y = spread(x, y)
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + n, 'a': a, 'meg': KIND[kind], 'ph': phone('03' + ph) if ph else '', 'src': 'g',
         'sp': 1 if kind == 'חינוך מיוחד' else None, 'approx': apx})
print(*gan_log, sep='\n')

# daycares: Education Ministry (code 5652), located by address against the address index
M = json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8'))
M = M['list'] if isinstance(M, dict) else M
M = [m for m in M if m.get('codE_YISHUV_MISGERET') == 5652]
no_loc_dc, dc_approx = [], []
for m in M:
    st = clean(m['rechoV_MISGERET']); hn = str(m['mispaR_BAIT'] or '').strip()
    if hn in ('0', 'None'):
        hn = ''
    st = {'שרת משה': 'משה שרת', 'סנש חנה': 'חנה סנש', 'העליה השניה': 'העלייה השנייה'}.get(st, st)
    a = (st + ' ' + hn).strip()
    g = geocode(a)
    ph = ''
    if m.get('telephonE_MAON'):
        ph = phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON']))
    nm = clean(m['sheM_MISGERET_IRGUNIT']).strip(' -"').replace('  ', ' ')
    p = {'c': 'daycare', 'n': nm, 'a': a, 'st': clean(m['teuR_STATUS_RISHUY']), 'ph': ph, 'own': clean(m['sheM_BAALUT']),
         'sem': str(m['semeL_MISGERET_IRGUNIT']), 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e'}
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if m.get('teuR_SHLAV_TIPUL') and 'צו הפסקה' in m['teuR_SHLAV_TIPUL']:
        p['warn'] = 1
    # two names are cut in the ministry list
    p['n'] = {'גן מתנות קטנות - לתת באהבה אזו': 'גן מתנות קטנות', 'גן מתנות קטנות תינוקייה - לתת': 'גן מתנות קטנות, תינוקייה',
              'ויצו - אזור': 'מעון ויצו אזור', 'בני מלאכים- ממלכת הילדים': 'בני מלאכים, ממלכת הילדים'}.get(nm, nm)
    if g:
        p['x'], p['y'] = spread(g[0], g[1])
        if g[2]:
            p['approx'] = g[2]; dc_approx.append((p['n'], a, g[2], g[3]))
    else:
        p['x'], p['y'], p['noLoc'] = 0, 0, 1
        no_loc_dc.append((p['n'], a))
    add(p)

# tipat halav: Health Ministry. One station in Azor, and stations up to 1.2 km away (out:1, oc)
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
    ad = (clean(t['streetName']).replace('שרת משה', 'משה שרת') + ' ' + clean(str(t.get('buildingNum') or ''))).strip()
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

ACC = 'ברשימת הגנים המונגשים של המועצה'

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

# "גן שעשועים מערבי" of the council map
for n, a, ll in GIS['play']:
    x, y = P(*ll)
    if not any(math.dist((x, y), q) < 40 for q in play_pts) and add({'c': 'play', 'x': x, 'y': y, 'n': n, 'a': a, 't': ACC, 'src': 'g'}):
        play_pts.append((x, y))

# gardens: the council map and the council list of accessible gardens (https://www.azor.muni.il/156/), then OpenStreetMap
g_pts = [P(*ll) for _, _, ll in GIS['play']]
for n, a, t, ll, r_, apx in GIS['gardens']:
    x, y = P(*ll)
    if add({'c': 'garden', 'x': x, 'y': y, 'n': n, 'a': a, 't': t, 'src': 'g', 'approx': apx}):
        g_pts.append((x, y, r_))
for e in POI_EL:
    t = e.get('tags') or {}
    if t.get('leisure') not in ('park', 'garden', 'dog_park') or not ctr(e):
        continue
    x, y = ctr(e)
    dog = t['leisure'] == 'dog_park'
    if t['leisure'] == 'garden' and not t.get('name'):
        continue
    if not dog and any(math.dist((x, y), q[:2]) < (q[2] if len(q) > 2 else 40) for q in g_pts):
        continue
    nm = clean(t.get('name'))
    nm = ('גינת ' + nm if nm == 'האיכרים' else nm) or ('גינת כלבים' if dog else 'גינה ציבורית')
    if add({'c': 'garden', 'x': x, 'y': y, 'n': nm, 't': 'גינת כלבים' if dog else 'גינה ציבורית', 'src': 'o'}):
        g_pts.append((x, y))

# community: the council and community centre sites, points from the council map
for q in GIS['comm']:
    x, y = spread(*P(*q.pop('ll')))
    add({'c': 'comm', 'x': x, 'y': y, **q, 'src': 'g'})

# shelters: the council map
sh_n = 0
for a, t, ll in GIS['shelters']:
    x, y = P(*ll)
    sh_n += bool(add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מקלט ציבורי', 'a': a, 't': t, 'src': 'g'}))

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
