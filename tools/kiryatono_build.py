"""Build the Kiryat Ono data and walk blocks from raw sources.
Usage: python3 tools/kiryatono_build.py RAW_DIR OUT_DIR
Kiryat Ono has no open GIS layers for kindergartens, daycares, gardens or shelters (its Taldor GIS, mg1.gis-net.co.il/kOnoGis,
has only addresses, boundaries, planning and recycling layers, behind a session token). Sources, collected on 3.12.2026:
- osm.json: OpenStreetMap through Overpass (maps.mail.ru mirror; overpass-api.de refused), bbox 32.033,34.825,32.082,34.887:
  city boundary (relation 1382894), roads, green areas, points of interest, addresses.
- ganim.tsv: kindergarten list from the municipal registration booklet for 2026-2027 (heyzine flipbook linked from the
  municipal site; the list reflects 2025-2026). Columns: school cluster, stream, name, address, phone. No teacher names.
- parks.kml: the municipal Google My Maps "גינות ופארקים" linked from the municipal site (name, address, features, point).
- pages.json: municipal web pages (daycare list of the early childhood department, playground list, contact details).
- govmap_geo.tsv: GovMap address search for the facility addresses (EPSG:3857). Column 2: 0 exact, 2 nearby house number,
  3 street midpoint (GovMap had no house numbers for that street).
- meonot.json (Education Ministry daycares, code 26203) and tipot.json (Health Ministry tipat halav stations).
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os

RAW, OUT = sys.argv[1], sys.argv[2]
O = json.load(open(os.path.join(RAW, 'osm_parsed.json'), encoding='utf-8'))
LAT0, LON0 = 32.0605, 34.8565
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


# ---------- boundary (OSM relation קריית אונו, admin_level 8) ----------
BREL = [e for e in O['bound']['elements'] if e['tags'].get('name') == 'קריית אונו'][0]
BR = [[Pf(a, b) for a, b in r] for r in stitch(BREL['members'])]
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

# ---------- neighbourhood labels: OSM place nodes inside the city (no municipal neighbourhood layer is open) ----------
hoods = []
for e in O['poi']['elements']:
    t = e['tags']
    if t.get('place') in ('neighbourhood', 'suburb', 'quarter') and re.search('[֐-׿]', t.get('name', '')):
        c = ecenter(e)
        x, y = P(*c)
        if inside(x, y):
            hoods.append([clean(t.get('name:he') or t['name']), x, y])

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

# ---------- address index: OSM addresses in the city, plus the GovMap results for facility addresses ----------
def norm(s):
    s = clean(s).replace('״', '"').replace('׳', "'").replace('`', "'")
    s = re.sub(r'^(שד\'?|שדרות|רח\'?|רחוב|דרך)\s+', '', s)
    return s


addr = collections.defaultdict(dict)
for e in O['addr']['elements']:
    t = e['tags']
    st, hn = clean(t.get('addr:street')), clean(t.get('addr:housenumber'))
    c = ecenter(e)
    if not st or not hn or not c or not re.fullmatch(r'\d{1,3}[א-ת]?', hn):
        continue
    x, y = P(*c)
    if inside(x, y):
        addr[st].setdefault(hn, (x, y))
street_names = {nm for nm, rc, pts in labels_src if any(inside(*p) for p in pts)}
ALIAS = {'רבין יצחק': 'יצחק רבין', 'שטרן יאיר': 'יאיר שטרן', 'בלינסון': 'בילינסון', 'קורצ\'ק': 'יאנוש קורצ\'ק',
         'קרן קימת': 'קרן קיימת לישראל', 'שד קרן קימת': 'קרן קיימת לישראל'}
GEO = {}
for l in open(os.path.join(RAW, 'govmap_geo.tsv'), encoding='utf-8'):
    a, ap, c = l.rstrip('\n').split('\t')
    x, y = P(*merc(*map(float, c.split(','))))
    GEO[a] = (x, y, int(ap))


def split_addr(a):
    m = re.match(r'^(.*?)\s+(\d+[א-ת]?)\s*$', clean(a))
    return (m.group(1), m.group(2)) if m else (clean(a), '')


def best_street(st):
    st = ALIAS.get(norm(st), norm(st))
    for cand in sorted(street_names | set(addr)):
        if norm(cand) == st or norm(cand).replace('"', '') == st.replace('"', ''):
            return cand
    w = set(st.split())
    for cand in sorted(street_names | set(addr)):
        if w and w <= set(norm(cand).split()):
            return cand
    return None


for a, (x, y, ap) in GEO.items():  # exact GovMap results also join the address index
    st, hn = split_addr(a)
    s2 = best_street(st)
    if ap == 0 and s2 and hn and inside(x, y):
        addr[s2].setdefault(hn, (x, y))


def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


addr_out = {st: [[h, x, y] for h, (x, y) in sorted(v.items(), key=lambda kv: numkey(kv[0]))] for st, v in addr.items()}
streets = {}
for nm, rc, pts in sorted(labels_src, key=lambda t: -len(t[2])):
    if nm in addr_out or nm in streets:
        continue
    inn = [p for p in pts if inside(*p)]
    if inn:
        mid = inn[len(inn) // 2]
        streets[nm] = [round(mid[0]), round(mid[1])]


def geocode(a):
    """(x, y, approx) or None. approx 2 = nearby house number, 3 = street midpoint."""
    a = clean(a)
    if a in GEO:
        return GEO[a]
    st, hn = split_addr(a)
    s2 = best_street(st)
    if s2 and s2 in addr:
        v = addr[s2]
        if hn in v:
            return v[hn] + (0,)
        nums = [(numkey(h)[0], h) for h in v if numkey(h)[0] < 10 ** 6]
        if hn and nums:
            n = numkey(hn)[0]
            same = [t for t in nums if t[0] % 2 == n % 2] or nums
            t = min(same, key=lambda t: abs(t[0] - n))
            return v[t[1]] + (2 if abs(t[0] - n) <= 6 else 3,)
    if s2 and s2 in streets:
        return tuple(streets[s2]) + (3,)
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


# kindergartens: municipal registration booklet (74 kindergartens, list of 2025-2026). Located by address.
SP = {'עיכוב התפתחותי': 'חינוך מיוחד, גן לעיכוב התפתחותי', 'תקשורתי': 'חינוך מיוחד, גן תקשורתי'}
gan_approx = []
for l in open(os.path.join(RAW, 'ganim.tsv'), encoding='utf-8'):
    cl, meg, n, a, ph = l.rstrip('\n').split('\t')
    g = geocode(a)
    if not g:
        print('kindergarten not located:', n, a); continue
    p = {'c': 'gan', 'x': g[0], 'y': g[1], 'n': 'גן ' + n, 'a': a, 'meg': SP.get(meg, meg), 'ph': ph if re.fullmatch(r'0\d-\d{7}', ph) and ph != '03-0000000' else '',
         'src': 'g'}
    if meg in SP:
        p['sp'] = 1
    if g[2]:
        gan_approx.append((n, a, g[2]))
    add(p)

# daycares: Education Ministry (code 26203), located by address; then daycares only on the municipal list.
M = json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8'))
LOC_FIX = {'שטרן יאיר 2': "יאנוש קורצ'ק 29"}  # the municipal list puts ויצו "שטרן" at Korczak 29; GovMap has no Stern 2
no_loc_dc, dc_approx = [], []
for m in M:
    st = clean(m['rechoV_MISGERET']); hn = str(m['mispaR_BAIT'] or '').strip()
    a = (st + ' ' + hn).strip()
    g = geocode(LOC_FIX.get(a, a))
    ph = ''
    if m.get('telephonE_MAON'):
        ph = (str(m.get('kidomeT_TELEPHONE') or '').strip() + '-' + str(m['telephonE_MAON'])).strip('-')
    p = {'c': 'daycare', 'n': clean(m['sheM_MISGERET_IRGUNIT']).strip(' -'), 'a': a,
         'st': clean(m['teuR_STATUS_RISHUY']), 'ph': ph, 'own': clean(m['sheM_BAALUT']),
         'sem': str(m['semeL_MISGERET_IRGUNIT']), 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e'}
    if a in LOC_FIX:
        p['a'] = a + ' (לפי העירייה: ' + LOC_FIX[a] + ')'
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if m.get('teuR_SHLAV_TIPUL') and 'צו הפסקה' in m['teuR_SHLAV_TIPUL']:
        p['warn'] = 1
    if g:
        p['x'], p['y'] = g[0], g[1]
        if g[2]:
            p['approx'] = g[2]; dc_approx.append(p['n'])
    else:
        p['x'], p['y'], p['noLoc'] = 0, 0, 1
        no_loc_dc.append(p['n'])
    add(p)
# on the municipal list (early childhood department page) but not in the ministry list. No manager names.
MUNI_DC = [('בסר קידס', 'הנשיא 14', '054-5423974'), ('גן מעון טף', 'וולך 18', '052-8240077'), ('גן פיסטוק', 'ירמיהו 4', '052-8285295'),
           ('מעון קוביות', 'ההדר 2', ''), ('בדרך שלנו', '', '053-5311090')]
for n, a, ph in MUNI_DC:
    p = {'c': 'daycare', 'n': n, 'a': a, 'ph': ph, 't': 'מעון יום, לפי רשימת העירייה', 'src': 'g'}
    g = geocode(a) if a else None
    if g:
        p['x'], p['y'] = g[0], g[1]
        if g[2]:
            p['approx'] = g[2]
    else:
        p['x'], p['y'], p['noLoc'] = 0, 0, 1; no_loc_dc.append(n)
    add(p)

# tipat halav: Health Ministry, in the city plus stations within 1.2 km outside it (out:1, oc)
DAYS = 'אבגדהוש'
T = json.load(open(os.path.join(RAW, 'tipot.json'), encoding='utf-8'))
for t in T:
    if not t.get('yCordinate') or not t.get('xCordinate') or t.get('close'):
        continue
    x, y = P(t['yCordinate'], t['xCordinate'])
    cn = clean(t['cityName'])
    if not inbb(x, y):
        continue
    ins = inside(x, y) or cn == 'קרית אונו'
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
        continue  # the same station listed twice
    if not ins:
        p['out'] = 1; p['oc'] = cn
        pts.append({**{k: v for k, v in p.items() if v not in (None, '')}, 'city': 'r'})
    elif not inside(x, y):
        pts.append({**{k: v for k, v in p.items() if v not in (None, '')}, 'city': 'r'})
    else:
        add(p)

# gardens: the municipal "גינות ופארקים" map. Planned gardens and the fitness corner at the sheltered housing are left out.
kml = open(os.path.join(RAW, 'parks.kml'), encoding='utf-8').read()
FEAT = {'מתקני משחקים': 'מתקני משחקים', 'הצללה': 'הצללה', 'נגישות': 'נגישות', 'מתקני כושר': 'מתקני כושר', 'גינת כלבים': 'גינת כלבים'}
g_pts, play_pts, comm_extra = [], [], []
for pm in re.findall(r'<Placemark>(.*?)</Placemark>', kml, re.S):
    nm = clean(re.sub(r'<!\[CDATA\[|\]\]>', '', re.search(r'<name>(.*?)</name>', pm, re.S).group(1)))
    d = re.search(r'<description>(.*?)</description>', pm, re.S)
    d = clean(re.sub(r'<!\[CDATA\[|\]\]>|<[^>]+>', ' ', d.group(1))) if d else ''
    lon, lat = map(float, re.search(r'<coordinates>\s*([\d.]+),([\d.]+)', pm).groups())
    x, y = P(lat, lon)
    if nm == 'גינה בתכנון' or nm.startswith('בית דיור מוגן'):
        continue
    if nm.startswith('קריית התרבות'):
        comm_extra.append((nm, x, y)); continue
    feats = [v for k, v in FEAT.items() if '*' + k in d.replace('* ', '*')]
    a = clean(re.sub(r'\*.*$', '', d)).replace(', קריית אונו', '').replace(' קריית אונו', '').strip(' ,')
    a = re.sub(r"^רח'\s*", '', a)
    t = 'פארק' if nm.startswith('פארק') else 'חורשה' if nm.startswith('חורשת') else 'גינה ציבורית'
    n2 = nm if nm != 'גינה' else 'גינה ציבורית'
    q = add({'c': 'garden', 'x': x, 'y': y, 'n': n2, 'a': a, 't': t + (': ' + ', '.join(feats) if feats else ''), 'src': 'g'})
    if q:
        g_pts.append((x, y))
        if 'מתקני משחקים' in feats:
            pq = add({'c': 'play', 'x': x, 'y': y, 'n': 'גן שעשועים, ' + n2, 'a': a, 'src': 'g'})
            if pq:
                play_pts.append((x, y))
osm_gardens = 0
for tg, c in osm_pt:
    if tg.get('leisure') not in ('park', 'garden'):
        continue
    nm = clean(tg.get('name:he') or tg.get('name'))
    if not nm or not re.search('[֐-׿]', nm):
        continue
    x, y = P(*c)
    if any(math.dist((x, y), q) < 80 for q in g_pts) or not inside(x, y):
        continue
    if add({'c': 'garden', 'x': x, 'y': y, 'n': nm, 't': 'פארק' if tg['leisure'] == 'park' else 'גינה', 'src': 'o'}):
        g_pts.append((x, y)); osm_gardens += 1

# playgrounds: municipal map gardens with play equipment (above), then OSM playgrounds not within 60 m of one
osm_play = 0
for tg, c in osm_pt:
    if tg.get('leisure') != 'playground':
        continue
    x, y = P(*c)
    if any(math.dist((x, y), q) < 60 for q in play_pts) or not inside(x, y):
        continue
    nm = clean(tg.get('name:he') or tg.get('name'))
    if nm and not re.search('[֐-׿]', nm):
        nm = ''
    if add({'c': 'play', 'x': x, 'y': y, 'n': nm or 'גן שעשועים', 'src': 'o'}):
        play_pts.append((x, y)); osm_play += 1

# community centres: OSM (Hebrew names only) and the culture centre from the municipal map
c_pts = []
for nm, x, y in comm_extra:
    if add({'c': 'comm', 'x': x, 'y': y, 'n': 'קריית התרבות', 't': 'מרכז תרבות וקהילה', 'src': 'g'}):
        c_pts.append((x, y))
for e in O['poi']['elements']:
    tg = e['tags']
    if tg.get('amenity') != 'community_centre':
        continue
    x, y = P(*ecenter(e))
    nm = clean(tg.get('name:he') or tg.get('name'))
    if not nm or not re.search('[֐-׿]', nm) or any(math.dist((x, y), q) < 80 for q in c_pts) or not inside(x, y):
        continue
    if add({'c': 'comm', 'x': x, 'y': y, 'n': nm, 't': 'מתנ"ס' if 'מתנ' in nm else 'מרכז קהילתי', 'src': 'o'}):
        c_pts.append((x, y))

# shelters: OSM only (the municipal shelter map is an image). Bus-stop and gazebo shelters are not protected spaces.
for e in O['poi']['elements']:
    tg = e['tags']
    is_sh = (tg.get('amenity') == 'shelter' and tg.get('shelter_type') in (None, 'bomb_shelter')) or tg.get('building') == 'bunker'
    if not is_sh:
        continue
    x, y = P(*ecenter(e))
    nm = clean(tg.get('name:he') or tg.get('name'))
    nm = re.sub(r'קקל$', 'קק"ל', nm)
    add({'c': 'shelter', 'x': x, 'y': y, 'n': nm or 'מקלט', 't': 'מקלט, לפי OpenStreetMap', 'src': 'o'})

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
        'pts': pts, 'zones': [], 'labels': labels}
os.makedirs(OUT, exist_ok=True)
json.dump(data, open(os.path.join(OUT, 'data.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
json.dump({'j': j, 'e': e_out}, open(os.path.join(OUT, 'walk.json'), 'w'), separators=(',', ':'))
c = collections.Counter(p['c'] for p in pts)
print('points', dict(c))
print('by src', dict(collections.Counter((p['c'], p['src']) for p in pts)))
print('gan approx', gan_approx)
print('daycare rec', sum(1 for p in pts if p.get('rec')), 'approx', dc_approx, 'noLoc', no_loc_dc)
print('tipa', [(p['n'], p.get('oc')) for p in pts if p['c'] == 'tipa'])
print('gardens osm', osm_gardens, 'play osm', osm_play, 'hoods', [h[0] for h in hoods])
print('roads', len(roads), 'green', len(green), 'labels', len(labels), 'streets idx', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('walk nodes', len(keep), 'of', len(JX), 'edges', len(e_out))
print('sizes', len(json.dumps(data, ensure_ascii=False, separators=(',', ':'))), len(json.dumps({'j': j, 'e': e_out}, separators=(',', ':'))))
