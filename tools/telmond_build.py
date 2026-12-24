"""Build the Tel Mond data and walk blocks from raw sources.
Usage: python3 tools/telmond_build.py RAW_DIR OUT_DIR
Sources, collected on 24.12.2026:
- council.json, from the council site (tel-mond.muni.il, blocked from the cloud, read in the built-in browser):
  gan: the 28 kindergartens in the registration booklet for 2026-27 (https://online.flipbuilder.com/ShiluvimCR/pqoc/,
  page 13: name, street, ages, stream or special education kind, registration cluster from pages 11-12). The booklet has
  no house numbers and no phones. shelters: the 21 public shelters (https://tel-mond.muni.il/רשימת-מקלטים-בישוב/:
  name, number, address, and the point in the page's map link). Staff names were not collected.
- govmap.json: GovMap search (www.govmap.gov.il/api/search-service/autocomplete, through a cloud browser): [text, type,
  lat, lon] for house numbers, street midpoints and places in Tel Mond (kindergarten points included).
- bnd.json (OSM relation 1395620), hw.json, gr.json, poi.json, addr.json: Overpass (maps.mail.ru mirror),
  bbox 32.215,34.875,32.295,34.965.
- meonot.json (Education Ministry daycares, whole country; Tel Mond is code 1545) and tipot.json (Health Ministry).
Six kindergartens that GovMap does not have (MAP_PT below) were read from the council's town map of 2023
(https://tel-mond.muni.il/uploads/n/1761575052.5631.pdf), fitted to 13 known points with an error of up to 30 m.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 32.253, 34.917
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


# ---------- boundary ----------
def rings():
    """Outer rings of the OSM boundary relation, joined from its member ways."""
    rel = ov('bnd.json')[0]
    ws = [[(p['lat'], p['lon']) for p in m['geometry']] for m in rel['members'] if m['type'] == 'way' and m['role'] == 'outer']
    out = []
    while ws:
        r = ws.pop(0)
        while r[0] != r[-1]:
            for i, w in enumerate(ws):
                if w[0] == r[-1]:
                    r = r + w[1:]
                elif w[-1] == r[-1]:
                    r = r + w[::-1][1:]
                else:
                    continue
                ws.pop(i)
                break
            else:
                raise SystemExit('open boundary ring')
        out.append(r)
    return sorted(out, key=len, reverse=True)


R_ALL = rings()
print('boundary rings', [len(r) for r in R_ALL])
RING = [Pf(a, b) for a, b in R_ALL[0]]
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


# ---------- address index: GovMap ----------
def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


GV_FIX = {}
addr = collections.defaultdict(dict)
streets = {}
# GovMap drops or changes a few street names; the map labels use the OpenStreetMap spelling
GM_ST = {'דולב': 'הדולב', 'זית': 'הזית', 'דרור': 'הדרור', 'שוהם': 'השוהם', 'אורנית': 'האורנית', 'ברקת': 'הברקת',
         'מוריה': 'משעול המוריה', 'הוורד': 'הורד', 'החירות': 'החרות', 'הבשור': 'בשור', 'הירמוך': 'ירמוך',
         'זוויתן': 'זויתן', 'הסלעית': 'סלעית', 'דרך הלורד': 'הלורד'}
GM_POI = {}
for t, ty, la, lo in json.load(open(os.path.join(RAW, 'govmap.json'), encoding='utf-8')):
    t = re.sub(r'\s*תל מונד$', '', clean(t))
    x, y = P(la, lo)
    m = re.fullmatch(r'(.+?) (\d+[א-ת]?)', t)
    if ty == 'address' and m and inside(x, y):
        addr[GM_ST.get(m.group(1), m.group(1))].setdefault(m.group(2), (x, y))
    elif ty == 'poi':
        GM_POI[t] = (x, y)
OSM_ADDR = {}
# OpenStreetMap fills streets that GovMap does not return: house numbers (addr.json) and street midpoints (hw.json)
for e in ov('addr.json'):
    t = e.get('tags') or {}
    st, hn = clean(t.get('addr:street')), clean(t.get('addr:housenumber'))
    c = e.get('center') or ({'lat': e['lat'], 'lon': e['lon']} if 'lat' in e else None)
    if not st or not hn or not c or not re.fullmatch(r'\d+[א-ת]?', hn):
        continue
    st = GV_FIX.get(st, st)
    x, y = P(c['lat'], c['lon'])
    if inside(x, y):
        OSM_ADDR.setdefault(st, {}).setdefault(hn, (x, y))
# OSM numbers fill numbers that the GIS does not have (the GIS house numbers layer is sparse)
for st, v in OSM_ADDR.items():
    for hn, xy in v.items():
        addr[st].setdefault(hn, xy)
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


# kindergartens: the council's registration booklet, at the GovMap point of the same name. Six are not in GovMap and
# were read from the council's town map; the three at יער בית קשת 53 are newer than that map (nearby house numbers).
COUNCIL = json.load(open(os.path.join(RAW, 'council.json'), encoding='utf-8'))
MAP_PT = {'הדקל': (191, 127), 'הברוש': (208, 132), 'התפוז': (-491, -130), 'הפרדס': (-491, -130), 'הדולב': (52, 725),
          'הרקפת': (-47, 415)}
# the booklet and the town map place this kindergarten on different streets; both are shown
GAN_ADDR = {'הדולב': 'הרימון (לפי חוברת הרישום), האלון (לפי מפת היישוב)'}
gan_approx = 0
for n, a, age, kind, zn in COUNCIL['gan']:
    g = GM_POI.get('גן ילדים ' + n) or GM_POI.get('גן ילדים ' + re.sub('^ה', '', n))
    apx = None
    if n in MAP_PT:
        g, apx = MAP_PT[n], 3
    elif not g:
        x, y, apx, _ = geocode(a)
        g = (x, y)
        print('kindergarten by address:', n, a, apx)
    x, y = spread(*g)
    gan_approx += bool(apx)
    sp = not age
    meg = ('חינוך מיוחד, ' + kind) if sp else 'ממלכתי דתי' if kind == 'd' else 'ממלכתי'
    aft = 'לפי חוברת הרישום לתשפ״ז אין צהרון בגן הזה' if n == 'הזית' else \
        None if n == 'הרקפת' else 'של המתנ"ס, בגן או בגן סמוך במתחם, לפי מספר הנרשמים'
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + n, 'a': GAN_ADDR.get(n, a), 'meg': meg, 'age': age or None, 'zn': zn,
         'aft': aft, 'src': 'g', 'sp': 1 if sp else None, 'approx': apx})

# daycares: Education Ministry (code 1545), located by address against the GIS address index
M = json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8'))
M = M['list'] if isinstance(M, dict) else M
M = [m for m in M if m.get('codE_YISHUV_MISGERET') == 1545]
no_loc_dc, dc_approx = [], []
# one ministry name is only the town name; the council lists the other as מעון חב"ד
DC_NAME = {'תל מונד': 'מעון ויצו תל מונד', 'המרכז לעינייני חינוך': 'מעון חב"ד (המרכז לענייני חינוך)'}
for m in M:
    st = clean(m['rechoV_MISGERET']); hn = str(m['mispaR_BAIT'] or '').strip()
    if hn == '0':
        hn = ''
    a = (st + ' ' + hn).strip()
    g = geocode(a)
    ph = ''
    if m.get('telephonE_MAON'):
        ph = phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON']))
    nm = clean(m['sheM_MISGERET_IRGUNIT']).strip(' -"').replace('  ', ' ')
    nm = DC_NAME.get(nm, nm)
    p = {'c': 'daycare', 'n': nm, 'a': a,
         'st': clean(m['teuR_STATUS_RISHUY']), 'ph': ph, 'own': clean(m['sheM_BAALUT']),
         'sem': str(m['semeL_MISGERET_IRGUNIT']), 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e'}
    if p['sem'] == '55921':  # GovMap has this daycare's own point
        g = GM_POI['מעון יום ויצו'] + (0, '')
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
    ins = inside(x, y) or cn == 'תל מונד'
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
    if add({'c': 'garden', 'x': x, 'y': y, 'n': nm or 'גינה ציבורית', 't': 'פארק' if nm.startswith('פארק') else 'גינה ציבורית', 'src': 'o'}):
        g_pts.append((x, y))

# community centres and libraries: OpenStreetMap (named, in Hebrew). The child development centre (אשר 11, listed by
# the council as a protected space) is added as a community place with the development label, like the other cities.
c_pts = []
for e in POI:
    if e['k'] not in ('community_centre', 'library', 'arts_centre'):
        continue
    nm = e['n']
    if not nm or not re.search('[\u0590-\u05ff]', nm):
        continue
    x, y = e['xy']
    if any(math.dist((x, y), q) < 80 for q in c_pts):
        continue
    t = 'ספרייה' if e['k'] == 'library' else 'מרכז קהילתי'
    if add({'c': 'comm', 'x': x, 'y': y, 'n': nm, 't': t, 'src': 'o'}):
        c_pts.append((x, y))
# the public library: on the council's town map, unnamed in OpenStreetMap (building way 944364932)
add({'c': 'comm', **dict(zip('xy', P(32.25601, 34.9206))), 'n': 'הספרייה הציבורית תל מונד', 't': 'ספרייה', 'ph': '09-7967505', 'src': 'g'})
for p in pts:
    if p['c'] == 'comm' and p['n'].startswith('מתנ"ס'):
        p.update(a='הדקל 29', ph='09-7777600', chug='https://telmond.smarticket.co.il/גיל_הרך')

# shelters: the council list. Number 15 carries the map link of number 14, and 19 has only a short link: both by address
sh_n = 0
for n, num, a, la, lo in COUNCIL['shelters']:
    apx = None
    if la:
        x, y = P(la, lo)
    else:
        x, y, apx, _ = geocode(a)
    if add({'c': 'shelter', 'x': x, 'y': y, 'n': f'מקלט {num}, {n}', 'a': a, 't': 'מקלט ציבורי', 'src': 'g', 'approx': apx or None}):
        sh_n += 1

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('gans', sum(1 for p in pts if p['c'] == 'gan'), 'approx', gan_approx)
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
