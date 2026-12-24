"""Build the Mazkeret Batya data and walk blocks from raw sources.
Usage: python3 tools/mazkeretbatya_build.py RAW_DIR OUT_DIR
Sources, collected on 19.12.2026:
- gis.json: the council GIS (gis-net, app https://v5.gis-net.co.il/v5/mazkeret_batya, service
  M_Batya/M_Batya_maindata_public on arcgis005), read in Chrome and moved in compressed chunks. Metres around
  (31.8545, 34.8455): b boundary (layer 1, delta ring), hn house numbers (layer 2, per "street#code": number delta, dx, dy,
  and an entry letter after the triple when there is one), k kindergartens (layer 17), h health (14), d council departments
  (16), g public gardens, dog parks and fitness corners (21), s public shelters and protected spaces (31).
- ganim.txt: the council "רשימת הגנים הנפתחים לרישום" for תשפ״ח (PDF linked from https://mazkeret-batya.muni.il/מידע/,
  read 19.12.2026). Lines "name|street number|ages|stream". The table marks birth years 2022, 2023, 2024: one mark at
  2024 is age 3, marks at 2022 and 2023 are ages 4 and 5.
- hw.json, gr.json, poi.json, addr.json: Overpass (maps.mail.ru mirror): highways and green areas in bbox
  31.81,34.815,31.87,34.875 (out geom), parks, gardens, playgrounds, community centres, libraries, neighbourhoods and
  house numbers in bbox 31.818,34.825,31.862,34.864 (out center).
- meonot.json (Education Ministry daycares; Mazkeret Batya is code 281) and tipot.json (Health Ministry).
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 31.8405, 34.8445
CO = math.cos(math.radians(LAT0)) * 111320
P = lambda lat, lon: (round((lon - LON0) * CO), round((lat - LAT0) * 110540))
Pf = lambda lat, lon: ((lon - LON0) * CO, (lat - LAT0) * 110540)
# the GIS file is in metres around another centre
G_LAT0, G_LON0 = 31.8545, 34.8455
G_CO = math.cos(math.radians(G_LAT0)) * 111320
GLL = lambda x, y: (G_LAT0 + y / 110540, G_LON0 + x / G_CO)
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
RING = []
x = y = 0
r = GIS['b'][0]
for i in range(0, len(r), 2):
    x += r[i]; y += r[i + 1]
    RING.append(Pf(*GLL(x, y)))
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


GV_FIX = {"שד' אליהו": 'שדרות אליהו', 'שד אליהו': 'שדרות אליהו', 'של אליהו': 'שדרות אליהו', "שד' בגין מנחם": 'שדרות מנחם בגין',
          'שד ויצמן': 'שדרות ויצמן', 'סמ הבאר': 'סמטת הבאר', 'וויסברג שלמה': 'שלמה ויסברג', 'לויטה אהרון זליג': 'אהרון זליג לויטה', 'הנשאי שז"ר': 'הנשיא שז"ר'}


def wkey(s):
    ws = [w for w in re.split(r'[\s\-]+', clean(s).replace('״', '"').replace('׳', "'").replace('"', '').replace("'", '')) if w]
    ws = [w for w in ws if w not in ('רחוב', 'רח', 'שד', 'שדרות', 'סמטת', 'סמ', 'הרב', 'דר')]
    return ' '.join(sorted(ws))


# the GIS writes many names surname first ("אלון יגאל"); the OpenStreetMap spelling of the same street is used instead
OSMN = {}
for e in O['hw']:
    nm = clean(e['tg'].get('name:he') or e['tg'].get('name'))
    if nm and re.search('[\u0590-\u05ff]', nm):
        OSMN.setdefault(wkey(nm), nm)
addr = collections.defaultdict(dict)
streets = {}
RENAMED = []
for k, toks in GIS['hn']:
    nm = clean(k.split('#')[0])
    nm = GV_FIX.get(nm, nm)
    if wkey(nm) in OSMN and OSMN[wkey(nm)] != nm:
        RENAMED.append((nm, OSMN[wkey(nm)]))
        nm = OSMN[wkey(nm)]
    n = x = y = 0
    i = 0
    while i < len(toks):
        if isinstance(toks[i], str):
            i += 1; continue
        n += toks[i]; x += toks[i + 1]; y += toks[i + 2]; i += 3
        xy = P(*GLL(x, y))
        if n > 0:
            addr[nm].setdefault(str(n), xy)
        if i < len(toks) and isinstance(toks[i], str):
            e = clean(toks[i])
            if e and e != '0' and n > 0 and re.fullmatch('[א-ת]', e):
                addr[nm].setdefault(str(n) + e, xy)
            i += 1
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
print('GIS street names replaced by the OSM spelling:', RENAMED)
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


# kindergartens: the council GIS (layer 17: name, stream, institution code, phone), with the ages and addresses of the
# council registration list for תשפ״ח. The GIS point is the location. A list kindergarten missing from the GIS is placed
# by its address.
LIST = {}
for line in open(os.path.join(RAW, 'ganim.txt'), encoding='utf-8'):
    line = line.strip()
    if not line or line.startswith('#'):
        continue
    n, a, ages, stream = line.split('|')
    LIST[n] = (a, ages, stream)


def near_addr(x, y, lim=90):
    best = None
    for st, v in addr.items():
        for h, q in v.items():
            d = math.dist(q, (x, y))
            if d < lim and (best is None or d < best[0]):
                best = (d, st, h)
    return (('ליד ' if best[0] > 30 else '') + best[1] + ' ' + best[2]) if best else ''


STREAM = {'ממלכתי': 'ממלכתי', 'ממלכתי דתי': 'ממלכתי דתי', 'חבד- חרדי': 'חב"ד', 'חב"ד חרידי': 'חב"ד', 'קשת': 'קשת'}
SPEC = {'תקשורת': 'חינוך מיוחד, גן תקשורתי', 'גן תקשורת': 'חינוך מיוחד, גן תקשורתי', 'חינוך מיוחד': 'חינוך מיוחד'}
KESHET = 'קשת: ממלכתי, משלב דתיים וחילונים, על־אזורי'
DEMO = 'ממלכתי, ברוח החינוך הדמוקרטי, על־אזורי'
seen_list = set()
gan_approx = 0
for gx, gy, at in GIS['k']:
    nm0 = clean(at.get('Name'))
    base = re.sub(r'^גן\s+', '', nm0)
    base = re.sub(r'\s*\(.*\)', '', base).replace('- חב"ד', '').replace('-חב"ד', '').strip()
    kind = clean(at.get('Kindergart'))
    x, y = spread(*P(*GLL(gx, gy)))
    ph = phone(clean(at.get('Remarks')).replace('טלפון:', ''))
    sp = kind in SPEC
    lst = LIST.get(base)
    if lst:
        seen_list.add(base)
    if sp:
        meg = SPEC[kind]
    elif kind == 'קשת':
        meg = KESHET
    elif lst and lst[2] == 'דמוקרטי':
        meg = DEMO
    else:
        meg = STREAM.get(kind, kind)
    if not sp and not lst:
        meg += '. לא מופיע ברשימת הגנים הנפתחים לרישום לתשפ״ח'
    a = lst[0] if lst else near_addr(x, y)
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + base, 'a': a, 'meg': meg, 'age': lst[1] if lst else None, 'ph': ph,
         'num': str(at.get('Instit_sym') or '') or None, 'src': 'g', 'sp': 1 if sp else None})
for base, (a, ages, stream) in LIST.items():
    if base in seen_list:
        continue
    g = geocode(a)
    if not g:
        print('list kindergarten not located', base, a); continue
    x, y = spread(g[0], g[1])
    meg = {'חב"ד': 'חב"ד', 'ממלכתי דתי': 'ממלכתי דתי', 'דמוקרטי': DEMO, 'קשת': KESHET}.get(stream, stream)
    gan_approx += bool(g[2])
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + base, 'a': a, 'meg': meg, 'age': ages, 'src': 'g', 'approx': g[2] or None})
    print('list kindergarten placed by address:', base, a, g[2])

# daycares: Education Ministry (code 281), located by address against the address index
M = json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8'))
M = M['list'] if isinstance(M, dict) else M
M = [m for m in M if m.get('codE_YISHUV_MISGERET') == 281]
no_loc_dc, dc_approx = [], []
for m in M:
    st = clean(m['rechoV_MISGERET']); hn = str(m['mispaR_BAIT'] or '').strip()
    if hn in ('0', 'None'):
        hn = ''
    st = {'שד מוטה גור': 'מוטה גור'}.get(st, st)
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
    ins = inside(x, y) or cn == 'מזכרת בתיה'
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

# gardens: the council GIS (public gardens and dog parks; fitness corners are inside gardens and are not added),
# then OpenStreetMap parks and named gardens further than 60 m from them
g_pts = []
for gx, gy, at in GIS['g']:
    tp, nm = clean(at.get('type')), clean(at.get('name'))
    if tp == 'מתקני כושר' or nm.startswith('מתקני כושר'):
        continue
    x, y = P(*GLL(gx, gy))
    st, hn = clean(at.get('street_nam')), str(at.get('house_num') or '0')
    st = GV_FIX.get(st, st)
    a = st + (' ' + hn if hn not in ('0', '') else '')
    t = 'גינת כלבים' if tp == 'גינות כלבים' else 'גינה ציבורית'
    if add({'c': 'garden', 'x': x, 'y': y, 'n': nm, 'a': a, 't': t, 'src': 'g'}):
        g_pts.append((x, y))
for e in POI:
    if e['k'] not in ('park', 'garden'):
        continue
    nm = e['n'] if re.search('[\u0590-\u05ff]', e['n']) else ''
    if e['k'] == 'garden' and not nm:
        continue
    x, y = e['xy']
    if any(math.dist((x, y), q) < 60 for q in g_pts):
        continue
    if add({'c': 'garden', 'x': x, 'y': y, 'n': nm or 'גינה ציבורית', 't': 'פארק' if nm.startswith('פארק') else 'גינה ציבורית', 'src': 'o'}):
        g_pts.append((x, y))

# community centres and libraries: the council GIS (layer 16, the community centre "מפגשים"), then OpenStreetMap
c_pts = []
for gx, gy, at in GIS['d']:
    if clean(at.get('Name')) == 'מתנ"ס':
        x, y = P(*GLL(gx, gy))
        if add({'c': 'comm', 'x': x, 'y': y, 'n': 'מרכז קהילתי מפגשים', 'a': 'שדרות אליהו 2', 'ph': '08-9371000',
                't': 'מרכז קהילתי', 'h': 'א׳, ג׳, ה׳ 08:30-13:00, 16:00-19:00 | ב׳, ד׳ 08:30-19:00', 'src': 'g'}):
            c_pts.append((x, y))
for e in POI:
    if e['k'] not in ('community_centre', 'library', 'arts_centre'):
        continue
    nm = e['n']
    if not nm or not re.search('[\u0590-\u05ff]', nm):
        continue
    x, y = e['xy']
    if any(math.dist((x, y), q) < 80 for q in c_pts):
        print('comm duplicate skipped', nm); continue
    t = 'ספרייה' if e['k'] == 'library' else 'מרכז קהילתי'
    p = {'c': 'comm', 'x': x, 'y': y, 'n': nm, 't': t, 'src': 'o'}
    if e['k'] == 'library':
        p.update({'n': 'הספרייה הציבורית', 'a': 'קרן היסוד 6', 'ph': '08-9348826',
                  'h': 'א׳-ה׳ 16:00-18:30 | ג׳ גם 09:00-12:00 | ו׳ 09:00-11:00'})
    if add(p):
        c_pts.append((x, y))

# shelters: the council GIS (layer 31): public shelters and protected spaces (מיגוניות)
sh_n, sh_none = 0, []
for gx, gy, at in GIS['s']:
    nm, tp = clean(at.get('name')), clean(at.get('type'))
    if not nm or nm == '0':
        continue
    st, hn = clean(at.get('street_nam')), str(at.get('house_num') or '0')
    st = GV_FIX.get(st, st)
    a = st + (' ' + hn if hn not in ('0', '') else '')
    x, y = spread(*P(*GLL(gx, gy)))
    t = {'תת קרקעי': 'מקלט ציבורי, תת קרקעי', 'מקלט עילי': 'מקלט ציבורי, עילי', 'מיגונית': 'מיגונית'}.get(tp, tp)
    nm = nm.replace('מיגנית', 'מיגונית').replace('הנשאי', 'הנשיא')
    if add({'c': 'shelter', 'x': x, 'y': y, 'n': nm, 'a': a, 't': t, 'src': 'g'}):
        sh_n += 1

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('gans', sum(1 for p in pts if p['c'] == 'gan'), 'by address', gan_approx)
print('daycare rec', sum(1 for p in pts if p.get('rec')), 'approx', dc_approx, 'noLoc', no_loc_dc)
print('tipa', [(p['n'], p.get('oc')) for p in pts if p['c'] == 'tipa'])
print('comm', [(p['n'], p['src']) for p in pts if p['c'] == 'comm'])
print('shelters', sh_n, 'not located', sh_none, [(p['n'], p.get('approx')) for p in pts if p['c'] == 'shelter' and p.get('approx')])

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
