"""Build the Be'er Ya'akov data and walk blocks from raw sources.
Usage: python3 tools/beeryaakov_build.py RAW_DIR OUT_DIR
Sources, collected on 19.12.2026:
- gis.txt: the municipal GIS (UP by Intertown, https://up.intertown.co.il/byk/public/, GeoServer WFS at
  layers.intertown.co.il/opengis/wfs, read from a browser tab on the app), in metres around (31.9375, 34.835).
  Sections: #B jurisdiction (gvul_shiput, two polygons, delta coded), #K kindergartens (kindergarten_202410:
  semel|name|street|number|stream|compound|type|floor|x,y), #M daycares (meonot_202410: name|address|code|x,y; the
  ownership field holds private names and was not collected), #S shelters (miklatim: name|place|capacity|near|x,y),
  #G public gardens (public_gardens: name|street|play|fitness|area|centroid), #P public buildings (mivney_tzibur),
  #R sports grounds, #H neighbourhoods (schunot, centroids), #A addresses (byk_address_new_, 1,873 points:
  "street|n,x,y n,dx,dy ..."), #T street midpoints (byk_streets).
- ganim.txt: the municipality page "רשימת גני הילדים בבאר-יעקב" for תשפ"ז
  (https://www.b-y.org.il/רשימת-גני-הילדים-בבאר-יעקב/, read 19.12.2026): no., compound (only on the first row of
  each compound), name, stream, stage, semel, address. No staff names on the page.
- shelters.txt: the municipality PDF "מקלטים ומיגוניות" (https://www.b-y.org.il/uploads/n/1779012943.4936.pdf,
  created 17.5.2026): type|street|location.
- hw.json, gr.json, poi.json, addr.json: Overpass (maps.mail.ru mirror): highways and green areas in bbox
  31.905,34.795,31.99,34.885 (out geom), and parks, gardens, playgrounds, community centres, libraries, place names
  and house numbers in bbox 31.92,34.81,31.975,34.87 (out center).
- meonot.json (Education Ministry daycares, whole country; Be'er Ya'akov is code 25304) and tipot.json (Health
  Ministry).
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 31.9375, 34.835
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


# ---------- municipal GIS file ----------
GIS = collections.defaultdict(list)
sec = None
for line in open(os.path.join(RAW, 'gis.txt'), encoding='utf-8'):
    line = line.rstrip('\n')
    if line.startswith('#'):
        sec = line[1:]; continue
    if line:
        GIS[sec].append(line)


def xy(s):
    a, b = s.split(',')
    return int(a), int(b)


# ---------- boundary: the municipal jurisdiction, two polygons (the town and a small separate area) ----------
RINGS = []
for line in GIS['B']:
    t = line.split()
    x, y = xy(t[0]); r = [(x, y)]
    for d in t[1:]:
        a, b = xy(d); x += a; y += b; r.append((x, y))
    if r[0] == r[-1]:
        r = r[:-1]
    RINGS.append(r)
inside = lambda x, y: any(pip(x, y, r) for r in RINGS)
bx = [p[0] for r in RINGS for p in r]; by = [p[1] for r in RINGS for p in r]
BB = (min(bx) - 1300, min(by) - 1300, max(bx) + 1300, max(by) + 1300)
inbb = lambda x, y: BB[0] <= x <= BB[2] and BB[1] <= y <= BB[3]


def dist_to_boundary(x, y):
    best = 1e18
    for R in RINGS:
        for (x1, y1), (x2, y2) in zip(R, R[1:] + R[:1]):
            vx, vy = x2 - x1, y2 - y1
            l2 = vx * vx + vy * vy or 1
            t = max(0, min(1, ((x - x1) * vx + (y - y1) * vy) / l2))
            best = min(best, math.hypot(x - x1 - t * vx, y - y1 - t * vy))
    return best


boundary = [enc(dp(r + [r[0]], 1.0)[:-1]) for r in sorted(RINGS, key=len, reverse=True)]
POI_EL = ov('poi.json')


def ctr(e):
    if 'lat' in e:
        return P(e['lat'], e['lon'])
    c = e.get('center')
    return P(c['lat'], c['lon']) if c else None


# neighbourhoods: the municipal layer (centroids). "מרכז לבריאות הנפש" is the hospital grounds, not a neighbourhood.
HOOD_FIX = {'לכטנשטיין': 'ליכטנשטיין', 'פארק המושב': 'פארק המושבה', 'נוה דורון': 'נווה דורון', 'אזור תעשיה': 'אזור התעשייה'}
hoods = []
for line in GIS['H']:
    n, c = line.split('|')
    if n in ('מרכז לבריאות הנפש',):
        continue
    x, y = xy(c)
    hoods.append([HOOD_FIX.get(n, n), x, y])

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


# ---------- address index: the municipal GIS, then OpenStreetMap ----------
def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


addr = collections.defaultdict(dict)
streets = {}
for line in GIS['A']:
    nm, rest = line.split('|', 1)
    nm = clean(nm)
    px = py = None
    for tok in rest.split():
        n, a, b = tok.split(',')
        a, b = int(a), int(b)
        x, y = (a, b) if px is None else (px + a, py + b)
        px, py = x, y
        if n in ('0', 'None', ''):
            continue
        addr[nm].setdefault(n, (x, y))
OSM_ADDR = {}
for e in ov('addr.json'):
    t = e.get('tags') or {}
    st, hn = clean(t.get('addr:street')), clean(t.get('addr:housenumber'))
    c = e.get('center') or ({'lat': e['lat'], 'lon': e['lon']} if 'lat' in e else None)
    if not st or not hn or not c or not re.fullmatch(r'\d+[א-ת]?', hn):
        continue
    x, y = P(c['lat'], c['lon'])
    if inside(x, y):
        OSM_ADDR.setdefault(st, {}).setdefault(hn, (x, y))
osm_added = 0
for st, v in OSM_ADDR.items():
    if st not in addr:
        addr[st] = v; osm_added += len(v)
for line in GIS['T']:
    nm, c = line.split('|')
    nm = clean(nm)
    if nm and nm not in addr and nm not in streets:
        x, y = xy(c)
        if inside(x, y) or dist_to_boundary(x, y) < 60:
            streets[nm] = [x, y]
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


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'שדרת', 'סמטת', 'סמ', 'סימטת', 'ד"ר', 'הרב', 'רב', 'רבי'}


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


def nname(s):
    s = clean(s).replace('״', '"').replace('׳', "'")
    s = re.sub(r'^(גן|מעון|פעוטון)\s+', '', s)
    return s.replace('נחנאלי', 'נחליאלי').replace('פלמנגו', 'פלמינגו').replace('אילון', 'איילון').replace('נוגה', 'נגה')


# kindergartens: the municipality list for תשפ"ז, located by the municipal GIS point of the same institution code
# (semel), else of the same name in the same compound, else by address.
GK = []
for line in GIS['K']:
    f = line.split('|')
    GK.append({'sem': f[0], 'n': nname(f[1]), 'st': f[2], 'hn': f[3], 'sug': f[6], 'xy': xy(f[8])})
STREAM = {'מ"מ': 'ממלכתי', 'ממלכתי': 'ממלכתי', 'ממ"ד': 'ממלכתי דתי', 'ממ"ח': 'ממלכתי חרדי', 'חב"ד': 'ממלכתי דתי, חב"ד',
          'ממ"ד- חב"ד': 'ממלכתי דתי, חב"ד'}


def stage_age(s):
    s = re.sub(r'\s+', '', s)
    if s in ('טרוםחובה+טרוםטרום',):
        return '3,4', 'טרום טרום חובה וטרום חובה'
    if s == 'טרוםחובה+חובה':
        return '4,5', 'טרום חובה וחובה'
    if s == 'טרוםטרוםחובה':
        return '3', 'טרום טרום חובה'
    if s == 'חובה':
        return '5', 'חובה'
    raise ValueError(s)


gan_by = collections.Counter()
compound = ''
for line in open(os.path.join(RAW, 'ganim.txt'), encoding='utf-8'):
    f = [clean(c) for c in line.rstrip('\n').split('\t')]
    if len(f) == 7:
        compound = f[1]; f = [f[0]] + f[2:]
    _, n, stream, stage, sem, a = f
    a = re.sub(r'(\D)(\d)', r'\1 \2', a).replace('  ', ' ')
    sp = stage.startswith('חנ"מ')
    g = [k for k in GK if k['sem'] == sem]
    how = 'sem'
    if not g:
        g = [k for k in GK if k['n'] == nname(n) and math.dist(k['xy'], (geocode(a) or (0, 0))[:2]) < 150]
        how = 'name'
    if g:
        x, y = g[0]['xy']; apx = 0; sug = g[0]['sug']
    else:
        r = geocode(a)
        if not r:
            print('kindergarten not located', n, a); continue
        x, y, apx, _ = r; how = 'addr'; sug = ''
    gan_by[how] += 1
    x, y = spread(x, y)
    if sp:
        meg = 'חינוך מיוחד' + ({'תקשורת': ', גן תקשורת', 'עיכוב התפתחותי': ', גן לעיכוב התפתחותי'}.get(sug, ''))
        age = None; st_t = None
    else:
        age, st_t = stage_age(stage)
        meg = STREAM[stream]
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + n, 'a': a, 'meg': meg, 'age': age, 'sem': sem, 'zn': compound,
         'src': 'g', 'sp': 1 if sp else None, 'approx': apx or None})

# daycares: Education Ministry (code 25304). Located at the municipal GIS daycare point when the address or the name
# matches, else by address. Municipal daycare points with no ministry match are added from the GIS (src g).
GM = []
for line in GIS['M']:
    f = line.split('|')
    if not f[3]:
        continue
    GM.append({'n': clean(f[0]), 'a': clean(f[1]), 'xy': xy(f[3]), 'used': False})


def akey(a):
    st, hn = split_addr(a)
    return (key(st), hn)


M = json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8'))
M = M['list'] if isinstance(M, dict) else M
M = [m for m in M if m.get('codE_YISHUV_MISGERET') == 25304]
A_FIX = {'שד ניל"י': 'נילי', 'נוה רמז': 'נווה רמז'}
no_loc_dc, dc_approx, dc_gis = [], [], 0
for m in M:
    st = clean(m['rechoV_MISGERET']); hn = str(m['mispaR_BAIT'] or '').strip()
    st = A_FIX.get(st, st)
    if hn == '0':
        hn = ''
    a = (st + ' ' + hn).strip()
    nm = clean(m['sheM_MISGERET_IRGUNIT']).strip(' -"').replace("''", '"').replace('  ', ' ')
    ph = ''
    if m.get('telephonE_MAON'):
        ph = phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON']))
    p = {'c': 'daycare', 'n': nm, 'a': a, 'st': clean(m['teuR_STATUS_RISHUY']), 'ph': ph, 'own': clean(m['sheM_BAALUT']),
         'sem': str(m['semeL_MISGERET_IRGUNIT']), 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e'}
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if m.get('teuR_SHLAV_TIPUL') and 'צו הפסקה' in m['teuR_SHLAV_TIPUL']:
        p['warn'] = 1
    hit = [g for g in GM if not g['used'] and akey(g['a']) == akey(a)]
    if not hit:
        w = set(nname(nm).replace('"', '').split()) - {'סניף', 'באר', 'יעקב', 'בע', 'מ', '-'}
        hit = [g for g in GM if not g['used'] and w & set(nname(g['n']).replace('"', '').split()) and
               math.dist(g['xy'], (geocode(a) or (99999, 99999))[:2]) < 120]
    if hit:
        hit[0]['used'] = True; dc_gis += 1
        p['x'], p['y'] = spread(*hit[0]['xy'])
    else:
        g = geocode(a)
        if g:
            p['x'], p['y'] = spread(g[0], g[1])
            if g[2]:
                p['approx'] = g[2]; dc_approx.append((nm, a, g[2], g[3]))
        else:
            p['x'], p['y'], p['noLoc'] = 0, 0, 1
            no_loc_dc.append((nm, a))
    add(p)
gis_only = []
seen = []
# two municipal points are the same daycare as a ministry one nearby under another spelling (חלמוטף = בית חלומוטף
# של מיכלי, a second point of גן איריתי); they are not added again
SAME = {'חלמוטף': 'חלומוטף', 'גן איריתי': 'איריתי'}
for g in GM:
    if g['used']:
        continue
    if g['n'] in SAME and any(q['c'] == 'daycare' and SAME[g['n']] in q['n'] and math.dist((q['x'], q['y']), g['xy']) < 80 for q in pts):
        print('same daycare, not added again:', g['n'], g['a']); continue
    k = nname(g['n']).replace('גזלים', 'גוזלים')
    if any(k == s and math.dist(g['xy'], q) < 30 for s, q in seen):
        continue
    seen.append((k, g['xy']))
    x, y = spread(*g['xy'])
    if add({'c': 'daycare', 'x': x, 'y': y, 'n': g['n'], 'a': g['a'], 't': 'מעון או פעוטון במפת העירייה. לא נמצא ברשימת משרד החינוך',
            'src': 'g'}):
        gis_only.append(g['n'])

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
    ins = inside(x, y) or cn == 'באר יעקב'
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

# gardens: the municipal layer of public gardens (centroids), then OpenStreetMap parks that are not near one
g_pts = []
for line in GIS['G']:
    n, st, play, fit, area, c = line.split('|')
    x, y = xy(c)
    n = n.replace('גן ציבורי ', 'גן ').replace('גן חתני', 'גן חתני')
    if n == 'חתני פרס ישראל':
        n = 'פארק חתני פרס ישראל'
    eq = [w for w, v in (('מתקני משחק', play), ('מתקני כושר', fit)) if v in ('יש', 'כן')]
    t = ('פארק' if n.startswith('פארק') else 'גינה ציבורית') + (', עם ' + ' ו'.join(eq) if eq else '')
    if add({'c': 'garden', 'x': x, 'y': y, 'n': n, 'a': st.replace('/', ' / '), 't': t, 'src': 'g', 'pl': 1 if play == 'יש' else None}):
        g_pts.append((x, y))
POI = []
for e in POI_EL:
    t = e.get('tags') or {}
    c = ctr(e)
    if not c:
        continue
    k = t.get('leisure') if t.get('leisure') in ('playground', 'park', 'garden') else t.get('amenity')
    POI.append({'k': k, 'n': clean(t.get('name:he') or t.get('name')), 'xy': c})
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

# playgrounds: OpenStreetMap, plus the municipal gardens marked with play equipment that have no playground nearby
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
play_g = 0
for p in [q for q in pts if q['c'] == 'garden' and q.get('pl')]:
    p.pop('pl')
    if any(math.dist((p['x'], p['y']), q) < 90 for q in play_pts):
        continue
    x, y = p['x'] + 6, p['y'] - 6
    if add({'c': 'play', 'x': x, 'y': y, 'n': 'מתקני משחק, ' + p['n'], 'a': p.get('a'), 't': 'מתקני משחק בגינה ציבורית, לפי מפת העירייה', 'src': 'g'}):
        play_pts.append((x, y)); play_g += 1
for p in pts:
    p.pop('pl', None)

# community places: the municipal public buildings layer, the early childhood centre (kindergarten layer) and
# OpenStreetMap libraries and community centres
c_pts = []
COMM = {'מתנ"ס לב הבאר': ('מתנ"ס לב הבאר', 'מרכז קהילתי'), 'מתנ"ס': ('מתנ"ס צמרות', 'מרכז קהילתי'),
        'מרכז קהילתי עולי אתיופיה': ('מרכז קהילתי עולי אתיופיה', 'מרכז קהילתי'),
        'המשכן לאמנויות הבמה': ('המשכן לאמנויות הבמה', 'מרכז תרבות'), 'בית העם': ('בית העם', 'מרכז תרבות')}
for line in GIS['P']:
    n, st, hn, fl, c = line.split('|')
    if n not in COMM:
        continue
    x, y = xy(c)
    nm, t = COMM[n]
    if add({'c': 'comm', 'x': x, 'y': y, 'n': nm, 'a': (st + ' ' + hn).strip(), 't': t, 'src': 'g'}):
        c_pts.append((x, y))
for line in GIS['K']:
    f = line.split('|')
    if f[1] == 'מרכז גיל הרך':
        x, y = xy(f[8])
        add({'c': 'comm', 'x': x, 'y': y, 'n': 'המרכז לגיל הרך', 't': 'המרכז העירוני לגיל הרך', 'src': 'g',
             'web': 'https://www.b-y.org.il/duplicated-1732539332/'})
        c_pts.append((x, y))
for e in POI:
    if e['k'] not in ('community_centre', 'library', 'arts_centre'):
        continue
    nm = e['n']
    if not nm or not re.search('[\u0590-\u05ff]', nm):
        continue
    x, y = e['xy']
    if any(math.dist((x, y), q) < 80 for q in c_pts):
        continue
    if add({'c': 'comm', 'x': x, 'y': y, 'n': nm, 't': 'ספרייה' if e['k'] == 'library' else 'מרכז קהילתי', 'src': 'o'}):
        c_pts.append((x, y))

# shelters: the municipal GIS public shelters (with capacity), and from the municipality PDF the protected spaces
# (miguniot) and the open protected spaces, placed by address. The PDF's public shelters are the same as the GIS ones.
sh_n, sh_none = 0, []
for line in GIS['S']:
    n, place, cap, near, c = line.split('|')
    x, y = spread(*xy(c))
    t = 'מקלט ציבורי' + (', קיבולת ' + cap + ' איש' if cap and cap != '0' else '') + (', ליד הרחובות ' + near if near else '')
    nm = n if n.startswith('מקלט') else 'מקלט ' + n
    if add({'c': 'shelter', 'x': x, 'y': y, 'n': nm, 'a': place.replace('זבוטינסקי', "ז'בוטינסקי").replace('ברב קוק', 'ברחוב הרב קוק,'), 't': t, 'src': 'g'}):
        sh_n += 1
SH_NAMED = {'בית הקברות': None, 'בית החולים שמואל הרופא': None, 'צה"ל': 'צה"ל'}
for line in open(os.path.join(RAW, 'shelters.txt'), encoding='utf-8'):
    if line.startswith('#') or not line.strip():
        continue
    typ, st, loc = [clean(c) for c in line.rstrip('\n').split('|')]
    if typ == 'מקלט':
        continue
    q = re.sub(r'(מרכז מסחרי|מושב|תלמי מנשה|מול)\s*', ' ', st)
    q = re.sub(r'\s+', ' ', q).strip()
    corner_q = re.match(r'(.+?) פינת (.+)', q)
    g = None
    if corner_q:
        c2 = corner(corner_q.group(1), corner_q.group(2))
        g = c2 + (0, '') if c2 else None
    if not g and q:
        g = geocode(corner_q.group(1) if corner_q else q)
    if not g:
        sh_none.append(st + ' / ' + loc); continue
    x, y = spread(g[0], g[1])
    if typ == 'מיגונית':
        n, a, t = 'מיגונית', st, 'מיגונית. ' + loc
    else:
        n, a, t = loc, st, 'מרחב מוגן פתוח לציבור'
    if add({'c': 'shelter', 'x': x, 'y': y, 'n': n, 'a': a, 't': t, 'src': 'g', 'approx': g[2] or None}):
        sh_n += 1

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets), 'osm nums', osm_added)
print('gans', sum(1 for p in pts if p['c'] == 'gan'), dict(gan_by))
print('daycare rec', sum(1 for p in pts if p.get('rec')), 'at GIS point', dc_gis, 'approx', dc_approx, 'noLoc', no_loc_dc, 'GIS only', gis_only)
print('tipa', [(p['n'], p.get('oc')) for p in pts if p['c'] == 'tipa'])
print('comm', [(p['n'], p['src']) for p in pts if p['c'] == 'comm'])
print('shelters', sh_n, 'not located', sh_none, [(p['n'], p['a'], p.get('approx')) for p in pts if p['c'] == 'shelter' and p.get('approx')])
print('play from GIS gardens', play_g)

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
