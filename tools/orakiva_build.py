"""Build the Or Akiva data and walk blocks from raw sources.
Usage: python3 tools/orakiva_build.py RAW_DIR OUT_DIR   (needs pyproj)
Sources, collected on 31.12.2026:
- gis_*.json: public layers of the municipal ArcGIS Online map (services9.arcgis.com/kStxd97qYN1pEumt), reachable from the cloud:
  kindergartens, house numbers, shelters and protected bins, playgrounds and fitness sites, dog parks, neighbourhoods, boundary.
  Names and phones of staff and shelter keepers were removed from the raw files and must not be added. The shelters shared by
  residential buildings, the CCTV and the emergency squad layers are not for the public page and were not used.
- reg.json: Education Ministry registry (data.gov.il, mosdot_edu, code 1020): stream, special education, codes.
- govmap.json: GovMap address search. hw.json, gr.json, poi.json: Overpass, bbox 32.468,34.885,32.542,34.955.
- www.orakiva.muni.il (read in a browser, blocked from the cloud): kindergarten list with phones, contacts. www.matnasoa.org.il:
  community centre and library details.
- meonot.json (Education Ministry daycares, code 10207) and tipot_all.json (Health Ministry stations).
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib
from pyproj import Transformer

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 32.5030, 34.9210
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


def gis(name):
    return json.load(open(os.path.join(RAW, 'gis_' + name + '.json'), encoding='utf-8'))['features']


# ---------- boundary: the municipal jurisdiction layer, two polygons (the city, and an area east of road 4) ----------
BR = [[Pf(p[1], p[0]) for p in r] for r in gis('גבול_שיפוט_1')[0]['geometry']['rings']]
BR = sorted(([p for i, p in enumerate(r) if i < len(r) - 1 or p != r[0]] for r in BR), key=len, reverse=True)
inside = lambda x, y: any(pip(x, y, r) for r in BR)
bx = [p[0] for p in BR[0]]; by = [p[1] for p in BR[0]]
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


boundary = [enc(dp(r + [r[0]], 1.0)[:-1]) for r in BR]

# ---------- neighbourhoods: municipal polygons ----------
GM = list(json.load(open(os.path.join(RAW, 'govmap.json'), encoding='utf-8')).values())
for v in GM:
    v['n'] = re.sub(r'\s*אור עקיבא\s*$', '', clean(v['t']))
POI_EL = ov('poi.json')


def ctr(e):
    if 'lat' in e:
        return P(e['lat'], e['lon'])
    c = e.get('center')
    return P(c['lat'], c['lon']) if c else None


def centroid(r):
    a = cx = cy = 0
    for (x1, y1), (x2, y2) in zip(r, r[1:] + r[:1]):
        w = x1 * y2 - x2 * y1
        a += w; cx += (x1 + x2) * w; cy += (y1 + y2) * w
    return (cx / (3 * a), cy / (3 * a)) if abs(a) > 1e-6 else r[0]


HP, hoods = [], []
for f in gis('Shuna_0'):
    n = clean(f['attributes']['SHN_Name']).replace('המרכז הותיק', 'המרכז הוותיק')
    r = [Pf(p[1], p[0]) for p in f['geometry']['rings'][0]]
    if 'תעשי' in n or 'בתכנון' in n:
        continue
    HP.append((n, r))
    x, y = centroid(r)
    hoods.append([n, round(x), round(y)])


def hood_at(x, y):
    return next((n for n, r in HP if pip(x, y, r)), '')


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


# ---------- address index: municipal house numbers, and GovMap for numbers the municipality does not have ----------
def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


# one spelling for each street: the municipal layer writes many of them family name first
SAME = """יהודה אטלס=אטלס יהודה|איילות השדה=אילות השדה|דוד אלעזר=אלעזר דוד|האר"י=הארי|הורד=הוורד|חיים הזז=הזז חיים|כרם=הכרם|הרב יוסף מלול=הרב מלול יוסף
השקמים=השיקמים|יחיאל ויסנברג=ויסנברג יחיאל|חגווי הסלע=חגוי הסלע|י"ל פרץ=י.ל.פרץ=י.ל. פרץ|יאנוש קורצ'אק=יאנוש קורצאק=ינוש קורצ'ק|עליזה יאנסן=יאנסן עליזה
אהרון מגד=מגד אהרון|יגאל מוסינזון=מוסינזון יגאל=מוסינזון|סטנלי מאיר=מאיר סטנלי|חואטו סייג=סמטת חואטו סייג=סייג חוואטו=סמ חואטו סייג|מנחם ציוני=ציוני מנחם
שדרות המלך דוד=שד המלך דוד=המלך דוד|שדרות הנשיא ויצמן=שד הנשיא וייצמן=הנשיא ויצמן=הנשיא וייצמן=שדרות הנשיא וייצמן|שדרות ירושלים=שד ירושלים=ירושלים=שד' ירושלים
שדרות שידלובסקי=שד שידלובסקי=שידלובסקי|שלמה דרדשתי=שלמה דרדשי=דרדשתי|אברהם שפירא=שפירא אברהם|אלי כהן=כהן אלי|העלייה=העליה|ספינת אגוז=ספינת האגוז
מיכאל גלפנשטיין=גלפנשטיין מיכאל|יהודה זך=זך יהודה|הפלמ"ח=פלמ"ח|ז'בוטינסקי=זבוטינסקי|שכונת שז"ר=שז"ר"""
FIX = {b: g.split('=')[0] for g in re.split(r'[|\n]', SAME) for b in g.split('=')[1:]}


def wnorm(w):
    w = w.replace('"', '').replace("'", '')
    return w[1:] if len(w) > 3 and w[0] == 'ה' else w


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'הרב', 'דרך', 'משעול', 'כיכר', 'סמטת'}


def key(s):
    ws = [w for w in re.split(r'[\s\-]+', clean(s).replace('״', '"').replace('׳', "'")) if w]
    return ' '.join(sorted(wnorm(w) for w in ws if w.replace("'", '') not in STOP)) or s


addr = collections.defaultdict(dict)
streets = {}
for f in gis('כתובות_2024_39'):
    st, hn = clean(f['attributes']['StreetName']), clean(f['attributes']['HouseNo'])
    st = FIX.get(st, st)
    m = re.match(r'(\d+)(?:/+\d*)?([א-ת]?)$', hn)
    if st == 'מנחם' or not st or not m:   # one point with half a street name
        continue
    x, y = P(f['geometry']['y'], f['geometry']['x'])
    if inside(x, y) or dist_to_boundary(x, y) < 60:
        addr[st].setdefault(m.group(1) + m.group(2), (x, y))
print('municipal index', len(addr), sum(map(len, addr.values())))
gm_new, gm_diff, gm_st = 0, [], set()
for v in GM:
    if v['k'] != 'address':
        continue
    m = re.match(r'^(.*?)\s+(\d+)\s*([א-ת]?)$', v['n'])
    if not m or not re.search('[א-ת]{2}', m.group(1)):
        continue
    x, y = P(v['lat'], v['lon'])
    st = FIX.get(m.group(1), m.group(1)); h = m.group(2) + m.group(3)
    if not inside(x, y):
        continue
    if h in addr.get(st, {}):
        gm_diff.append((round(math.dist(addr[st][h], (x, y))), st, h))
    else:
        if st not in addr:
            gm_st.add(st)
        addr[st][h] = (x, y); gm_new += 1
# the municipal point of 46 belongs to another block; GovMap's is between 44 and 48
addr['שדרות המלך דוד']['46'] = next(P(v['lat'], v['lon']) for v in GM if v['n'] in ('שדרות המלך דוד 46', 'המלך דוד 46'))
gm_diff.sort()
print('GovMap: numbers added', gm_new, 'streets added', sorted(gm_st), 'shared numbers', len(gm_diff), 'median m', gm_diff[len(gm_diff) // 2][0], 'over 100 m', [q for q in gm_diff if q[0] > 100][-25:])
AKS = {key(k) for k in addr}
for e in O['hw']:
    nm = clean(e['tg'].get('name:he') or e['tg'].get('name'))
    nm = FIX.get(nm, nm)
    if not nm or not re.search('[א-ת]', nm) or nm in addr or nm in streets or len(e['g']) < 2 or key(nm) in AKS:
        continue
    q = [Pf(a, b) for a, b in e['g']]
    x, y = q[len(q) // 2]
    if inside(x, y):
        streets[nm] = [round(x), round(y)]
drop = [k for k in streets if difflib.get_close_matches(key(k), list(AKS), n=1, cutoff=0.86)]
print('street spellings dropped:', drop, 'kept:', [k for k in streets if k not in drop])
streets = {k: v for k, v in streets.items() if k not in drop}
addr_out = {st: [[h, x, y] for h, (x, y) in sorted(v.items(), key=lambda kv: numkey(kv[0]))] for st, v in addr.items()}
SK = {key(n): n for n in list(streets) + list(addr_out)}


def split_addr(a):
    a = clean(a).replace('״', '"').replace('׳', "'")
    m = re.match(r'^(.*?)\s*(\d+)\s*([א-ת](?=\s|$|/))?', a)
    if not m or not m.group(1):
        return a, ''
    return m.group(1).strip(' ,'), m.group(2) + (m.group(3) or '')


def geocode(a):
    """(x, y, approx, street) or None. approx 2 = nearby house number, 3 = street midpoint."""
    st, hn = split_addr(a)
    st = FIX.get(st, st)
    s2 = st if st in addr or st in streets else SK.get(key(st))
    if not s2:
        m = difflib.get_close_matches(key(st), list(SK), n=1, cutoff=0.84)
        if m:
            s2 = SK[m[0]]; print('street fuzzy:', st, '->', s2)
    if s2 in addr:
        v = addr[s2]
        b = re.sub('[א-ת]$', '', hn)
        for h in (hn, b, b + 'א'):
            if h and h in v:
                return v[h] + (0, s2)
        nums = [(numkey(h)[0], h) for h in v]
        if hn:
            n = numkey(hn)[0]
            t = min([t for t in nums if t[0] % 2 == n % 2] or nums, key=lambda t: abs(t[0] - n))
            if abs(t[0] - n) > 6:
                t = min(nums, key=lambda t: abs(t[0] - n))
            return v[t[1]] + (2 if abs(t[0] - n) <= 6 else 3, s2)
        cx = sum(q[0] for q in v.values()) / len(v); cy = sum(q[1] for q in v.values()) / len(v)
        return min(v.values(), key=lambda q: math.dist(q, (cx, cy))) + (3, s2)
    if s2:
        return tuple(streets[s2]) + (3, s2)
    return None


# ---------- points ----------
pts = []


def add(p):
    x, y = p['x'], p['y']
    if not p.get('noLoc') and not p.get('out') and not inside(x, y):
        if p['c'] not in ('play', 'garden'):
            print('outside, dropped:', p['c'], p['n'], p.get('a'))
        return False
    p['city'] = 'r'
    if not p.get('noLoc'):
        p['hood'] = hood_at(x, y)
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


TO84 = Transformer.from_crs(2039, 4326, always_xy=True)
ITM = lambda x, y: P(*TO84.transform(x, y)[::-1])
REG = [r for r in json.load(open(os.path.join(RAW, 'reg.json'), encoding='utf-8'))['result']['records'] if r['SHEM_RASHUT'] == 'אור עקיבא']
RK = {str(r['SEMEL_MOSAD']): r for r in REG if r['TEUR_TAT_SUG_MISGERET'] == 'גן ילדים'}

# kindergartens: the municipal layer, with stream and special education from the ministry registry
RS = {'מיתר': '654400', 'שקד': '639443', 'צוקית': '793430', 'חופית': '793380', 'אנקור': '793372', 'שקנאי': '793448'}   # code missing or mistyped on the map
GA = {'צליל': 'שכונת גני אור', 'נרקיסים': 'שכונת נווה אלון', 'פעמון': 'שכונת בן גוריון', 'זמר': 'שכונת שז"ר', 'מבט': 'שכונת קנדי', 'רון': 'שכונת קנדי',
      'מיתר': 'ליד בית הספר חנה סנש'}
AGE = {'חובה': '5', 'טרום טרום חובה': '3,4', 'טרום': '3,4'}   # 'משולב' has no age: nothing is shown
# phones from the kindergarten list on the municipal website, newer than the map
PH = {'צוקית': '04-8685166', 'שקנאי': '04-8387194', 'אנקור': '04-8343875', 'חופית': '04-8378643', 'נחליאלי': '04-6248470', 'יסעור': '04-6602343', 'רון': '04-8426744',
      'אגמית': '04-8373318', 'פעמון': '04-6263986', 'ברכת עמרם': '04-8268124', 'אור שלום': '04-6262002', 'אור שמח': '04-8267710', 'מיתר': '04-6261658'}
seen, only_map, ph_seen = set(), [], set()
for f in gis('גני_ילדים_0'):
    t = f['attributes']
    n = clean(t['ShemGan']); sem = RS.get(n) or clean(t['SEMELGAN'])
    r = RK.get(sem); seen.add(sem)
    a = GA.get(n) or clean(t['Address'])
    st, hn = split_addr(a)
    a = (FIX.get(st, st) + ' ' + hn).strip()
    stage = clean(t['ShlavHinuch'])
    sp = bool(r and r['TEUR_SUG_CHINUCH'] == 'מיוחד')
    stream = r['TEUR_PIKOH1'] if r else clean(t['ZeremHinuch'])
    if not r:   # only on the old map: neither in the registry nor in the list on the municipal website
        only_map.append(n)
        continue
    meg = ', '.join(q for q in ['חינוך מיוחד' if sp else '', stream] if q)
    x, y = P(f['geometry']['y'], f['geometry']['x'])
    x, y = spread(x, y)
    ph = PH.get(n) or phone(t.get('PhoneNumber')); ph_seen.add(n)
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + {'קט גן': 'האלון (קט גן)', 'הקסום': 'הגן הקסום'}.get(n, n), 'a': a, 'ph': ph, 'meg': meg,
         'age': None if sp else AGE.get(stage), 'num': sem, 'src': 'g', 'sp': 1 if sp else None})
    pts[-1]['n'] = pts[-1]['n'].replace('גן הגן', 'הגן')
for sem, r in RK.items():
    if sem in seen:
        continue
    x, y = spread(*ITM(r['X'], r['Y']))
    print('registry only', sem, r['SHEM_MOSAD'])
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + clean(r['SHEM_MOSAD']), 'a': 'אבן גבירול' if sem == '793455' else '', 'meg': ('חינוך מיוחד, ' if r['TEUR_SUG_CHINUCH'] == 'מיוחד' else '') + r['TEUR_PIKOH1'],
         'num': sem, 'src': 'e2', 'sp': 1 if r['TEUR_SUG_CHINUCH'] == 'מיוחד' else None, 'approx': 2})
print('on the map, not in the registry, not shown:', only_map)
assert set(PH) <= ph_seen, set(PH) - ph_seen

# daycares: Education Ministry (code 10207), placed by address, else by the ministry registry point
M = [m for m in json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8'))['list'] if m['codE_YISHUV_MISGERET'] == 10207]
RD = {str(r['SEMEL_MOSAD']): ITM(r['X'], r['Y']) for r in REG if r['TEUR_TAT_SUG_MISGERET'] == 'מעון יום'}
print('registry daycares that the supervised list does not have:', sorted(set(RD) - {str(m['semeL_MISGERET_IRGUNIT']) for m in M}))
DN = {'53777': 'מעון אורות (יסמין), נעמת', '10756': 'גן המלאך דניאל', '50153': 'מעון דובדבן', '50443': 'מעון הילל (הפריחה), נעמת', '54163': 'מעון ויצו אורות הירוקה',
      '10142': 'מעון ליבי אור ים', '11485': 'מעון ליבי כרם אור', '72413': 'מעון מעלות', '68718': 'מעון נאות מרגלית'}
for m in sorted(M, key=lambda m: m['semeL_MISGERET_IRGUNIT']):
    sem = str(m['semeL_MISGERET_IRGUNIT'])
    st = clean(m['rechoV_MISGERET'])
    a = (FIX.get(st, st) + ' ' + str(m['mispaR_BAIT'] or '')).strip()
    g = geocode(a); q = RD.get(sem)
    print('daycare', sem, a, g, 'registry point', round(math.dist(q, g[:2])) if q and g else q)
    if q and (not g or g[2]):
        g = q + (2, '')
    p = {'c': 'daycare', 'n': DN.get(sem) or clean(m['sheM_MISGERET_IRGUNIT']), 'a': a, 'st': clean(m['teuR_STATUS_RISHUY']),
         'ph': phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON'])) if m.get('telephonE_MAON') else '', 'own': clean(m['sheM_BAALUT']),
         'sem': sem, 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e', 'approx': g[2] or None}
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if 'צו הפסקה' in (m.get('teuR_SHLAV_TIPUL') or ''):
        p['warn'] = 1
    p['x'], p['y'] = spread(g[0], g[1])
    add(p)

# tipat halav: Health Ministry. Stations of nearby towns, up to 1.5 km, are shown too (out:1, oc)
DAYS = 'אבגדהוש'
T = json.load(open(os.path.join(RAW, 'tipot_all.json'), encoding='utf-8'))
T = T if isinstance(T, list) else next(v for v in T.values() if isinstance(v, list))
for t in T:
    if clean(t['cityName']) == 'אור עקיבא' and 'אלה' in t['stationName']:   # no point at the ministry; the municipal map has the site
        t['yCordinate'], t['xCordinate'] = 32.51744, 34.91729
    if not t.get('yCordinate') or not t.get('xCordinate') or t.get('close'):
        continue
    x, y = P(t['yCordinate'], t['xCordinate'])
    if inside(x, y):
        g = geocode(t['streetName'] + ' ' + str(t['buildingNum']))
        print('tipa', t['streetName'], t['buildingNum'], 'point to address', g and round(math.dist((x, y), g[:2])))
    cn = clean(t['cityName'])
    ins = inside(x, y)
    if not ins and dist_to_boundary(x, y) > 1500:
        continue
    hrs = []
    for o in t.get('openingTimes') or []:
        iv = ', '.join(w['intervalOfTime'] for w in o.get('workingHours') or [] if w.get('intervalOfTime'))
        if iv and 1 <= o['dayNumber'] <= 7:
            hrs.append(DAYS[o['dayNumber'] - 1] + ' ' + iv)
    sn = clean(t['streetName']).strip(' ,')
    ad = (sn + ' ' + clean(str(t.get('buildingNum') or ''))).strip()
    if clean(t.get('addressComments')):
        ad += ', ' + clean(t['addressComments'])
    ad = ad.strip(' ,')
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

# playgrounds: municipal play sites that are not in a kindergarten or a school, then OpenStreetMap and GovMap for the rest
FIT, KG, clus = [], [(p['x'], p['y']) for p in pts if p['c'] == 'gan'], []
PN = {'לבונה מערב': 'גן שעשועים לבונה', 'לבונה מזרח מתחם 1': 'פארק הנחל', 'לבונה מזרח מתחם 2': 'פארק הנחל', 'מור 5': 'פארק הנחל, מתחם מור', 'פארק כרמל מתחם פעוטות': 'פארק הכרמל', 'מתחם כרמל': 'פארק הכרמל',
      'הר הצופים': 'פארק גן היובל, הר הצופים', 'חיים הזז': 'גן שעשועים חיים הזז', 'חרמון': 'גן שעשועים החרמון', 'פארק יוסי מילר': 'גן יוסי מילר', 'שזר 820': 'גן שעשועים שז"ר', 'טיילת ג׳ויינט': "טיילת ג'וינט",
      'יורי שטרן': 'גן שעשועים יורי שטרן', 'נוף ים ד צפוני': 'גן שעשועים נוף ים צפוני', 'נוף ים ג': 'גן שעשועים נוף ים צפוני', 'נוף ים ב': 'גן שעשועים נוף ים דרומי', "שצ\"פ נוף ים א'": 'גן שעשועים נוף ים דרומי',
      'O Park דרומי': 'או פארק', 'O Park צפוני': 'או פארק', 'O Park מרכזי': 'או פארק', 'פארק שידלובסקי': 'גן שעשועים שידלובסקי', 'גן דוד': 'גן דוד', 'שצ"פ נרקיס': 'גן שעשועים הנרקיס', "יעקב פרג'ון": "גן יעקב פרג'ון",
      'טיילת רבין קטן': 'טיילת רבין, גן קטן', 'טיילת רבין גדול': 'טיילת רבין, גן גדול', 'גן השלום': 'גן השלום', 'פארק ביאליק צפוני': 'פארק ביאליק', 'הר סיני': 'גן שעשועים הר סיני', 'פארק הקסטל': 'פארק הקסטל',
      "כיכר מילובביץ": "גן שעשועים יהודה הלוי", 'בן גוריון': 'גן שעשועים בן גוריון', 'אורנים': 'גן שעשועים אורנים', 'גני אור': 'גן שעשועים גני אור', 'מירלמן': 'גן שעשועים בית מירלמן', 'הרב קוק': 'גן שעשועים הרב קוק',
      'אגף רווחה': 'גן שעשועים הגיבורים', 'אקליפטוס ליד הקניון': 'פארק האקליפטוס', 'איגום צפוני מערב': 'גן שעשועים שדרות המלך דוד', 'איגום צפוני מזרח': 'גן שעשועים לפעוטות, שדרות המלך דוד', 'חנה סנש': 'פארק המדע',
      'פארק המדע': 'פארק המדע', 'שצפ חנה סנש': 'פארק המדע', 'שי יוסף': 'גן שי יוסף', 'הבנים': 'גן הבנים'}
JB = {'פארק גן היובל': None}   # two sites with one name
for f in gis('מתקני_משחק_וכושר_חדש_1'):
    t = f['attributes']; xy = P(f['geometry']['y'], f['geometry']['x'])
    if t['MitkanType'] == 'כושר':
        FIT.append(xy); continue
    if t['ShatzapType'] != 'שצ"פ עירוני':
        continue
    raw = clean(t['ShazapName'])
    n = ('פארק גן היובל, הר נבו' if 'נבו' in t['SitenamePrctical'] else 'פארק גן היובל, הר שלמה') if raw in JB else PN[raw] if raw else ''
    k = next((k for k in clus if n and k['n'] == n and math.dist(k['p'][0], xy) < 90), None)
    if k:
        k['p'].append(xy); k['sh'] |= t['Shade'] == 'יש'
    else:
        clus.append({'n': n, 'p': [xy], 'sh': t['Shade'] == 'יש', 'a': clean(t['כתובת_אתר'])})
play_pts = []


def add_play(x, y, n, src, gap, **kw):
    if any(math.dist((x, y), q) < gap for q in play_pts):
        return
    if add({'c': 'play', 'x': round(x), 'y': round(y), 'n': n or 'גן שעשועים', 'src': src, **kw}):
        play_pts.append((x, y))


for k in clus:
    add_play(sum(q[0] for q in k['p']) / len(k['p']), sum(q[1] for q in k['p']) / len(k['p']), k['n'], 'g', 1)
MUNI_PLAY = [q for k in clus for q in k['p']]
POI = [{'t': e['tags'], 'xy': ctr(e)} for e in POI_EL if ctr(e)]
for src, L in (('o', [e['xy'] for e in POI if e['t'].get('leisure') == 'playground']), ('v', [P(v['lat'], v['lon']) for v in GM if v['n'] == 'מגרש משחקים'])):
    for xy in L:
        if any(math.dist(xy, q) < 60 for q in MUNI_PLAY) or any(math.dist(xy, q) < 25 for q in FIT) or any(math.dist(xy, q) < 30 for q in KG):
            continue
        add_play(*xy, '', src, 60)
        print('extra playground', src, xy)

# gardens: municipal dog parks, then OpenStreetMap parks (named first) and GovMap
g_pts = []


def add_garden(x, y, n, t, src, gap):
    if any(math.dist((x, y), q) < gap for q in g_pts):
        return
    if add({'c': 'garden', 'x': round(x), 'y': round(y), 'n': n, 't': t, 'src': src}):
        g_pts.append((x, y))


for f in gis('גינת_כלבים_0'):
    print('dog park', f['attributes'])
    n = clean(f['attributes']['GinaName'])
    add_garden(*P(f['geometry']['y'], f['geometry']['x']), n if 'כלבים' in n else 'גינת כלבים' + (', ' + n if n else ''), 'גינת כלבים', 'g', 1)
raw_g = [(e['t'], e['xy']) for e in POI if e['t'].get('leisure') in ('park', 'garden', 'dog_park')]
for t, (x, y) in sorted(raw_g, key=lambda q: not q[0].get('name')):
    nm = clean(t.get('name:he') or t.get('name'))
    if t['leisure'] == 'garden' and not nm:
        continue
    dog = t['leisure'] == 'dog_park'
    nm = nm if re.search('[א-ת]', nm) else 'גינת כלבים' if dog else 'גינה ציבורית'
    add_garden(x, y, nm, 'גינת כלבים' if dog else 'טיילת' if nm.startswith('טיילת') else 'פארק' if nm.startswith('פארק') else 'גינה ציבורית', 'o', 40)
for v in GM:
    if v['n'] in ('גן ציבורי', 'פארק ציבורי', 'פארק האיקליפטוס'):
        add_garden(*P(v['lat'], v['lon']), 'גינה ציבורית', 'גינה ציבורית', 'v', 60)

# community
gmp = lambda n: P(*next((v['lat'], v['lon']) for v in GM if v['n'] == n))
osm = lambda n: next(e['xy'] for e in POI if clean(e['t'].get('name')) == n)
COMM = [
    {'n': 'מתנ"ס אור עקיבא', 'gm': 'מתנ"ס', 't': 'מתנ"ס', 'a': 'רוטשילד 1', 'ph': '04-6361340', 'web': 'https://www.matnasoa.org.il/', 'src': 'g',
     'h': 'א׳, ג׳ 08:30-13:00, 16:00-19:00 | ב׳, ד׳ 08:30-13:00, 17:00-20:00 | ה׳ 08:30-16:00', 'chug': 'חוגים לילדים וצהרונים לגני הילדים, בהרשמה באתר המתנ"ס'},
    {'n': 'הספרייה העירונית ע"ש קרן קיסריה', 'gm': 'ספריה עירונית ע"ש קרן קיסריה', 't': 'ספרייה', 'ph': '04-6260357', 'web': 'https://www.matnasoa.org.il/', 'src': 'g',
     'h': 'א׳, ב׳, ג׳, ה׳ 08:00-11:45, 15:00-18:45 | ד׳, ו׳ 08:00-11:45',
     'chug': 'מתחם משחק להורים ולילדים מלידה עד גיל 3, מועדון יולדות ומשחק הורה וילד אחר הצהריים. בתשלום ובהרשמה מראש באתר המתנ"ס'},
    {'n': 'המרכז לגיל הרך', 'at': (32.51744, 34.91729), 't': 'מרכז לגיל הרך, טיפולים התפתחותיים מלידה עד גיל 6', 'a': 'הכרמל 10', 'ph': '073-2170555',
     'web': 'https://www.orakiva.muni.il/%D7%94%D7%92%D7%99%D7%9C-%D7%94%D7%A8%D7%9A/', 'src': 'g'},
    {'n': 'מרכז קהילתי פיס', 'gm': 'מרכז קהילתי פיס', 't': 'מרכז קהילתי', 'src': 'v'},
    {'n': 'מרכז רפפורט למוזיקה', 'osm': 'מרכז רפפורט למוסיקה', 't': 'מרכז מוזיקה', 'ph': '04-6703991', 'src': 'g'},
    {'n': 'מרכז מדעים ואמנויות', 'osm': 'מרכז מדעים ואמנויות', 't': 'מרכז מדעים ואמנויות', 'src': 'o'}]
for c in COMM:
    xy = P(*c['at']) if c.get('at') else gmp(c['gm']) if c.get('gm') else osm(c['osm']) if c.get('osm') else geocode(c['a'])[:2]
    x, y = spread(*xy)
    add({'c': 'comm', 'x': x, 'y': y, 'n': c['n'], 'a': c.get('a', ''), 'ph': c.get('ph', ''), 't': c['t'], 'h': c.get('h', ''), 'chug': c.get('chug', ''), 'web': c.get('web', ''), 'src': c['src']})

# shelters and protected bins: the municipal public layer
SA = {'3': 'בן גוריון, פינת סטנלי מאיר', '8': 'ביאליק, פינת חכם מנחם', '2': 'הרב חי טייב, פינת שדרות הנשיא ויצמן', '6': 'גן המייסדים, בלפור', '10': 'העצמאות, פינת סמטת חואטו סייג', '9': 'הנביאים 1',
      '4': 'הרצל, פינת בלפור, מאחורי בניינים 195 ו־196', '5': 'איחוד העם, ליד 644ב', '14': 'ניל"י', '13': 'ניל"י', '15': 'ניל"י', '16': 'ניל"י', '21': 'הנרקיס, מזרח', '22': 'הנרקיס, מערב', '20': 'האירוס, דרום',
      '19': 'האירוס, צפון', '18': 'התאנה, פינת היסמין והלילך', '23': 'היסמין', '17': 'הורד', '11': "ז'בוטינסקי, פינת הרב קוק", '7': 'שלמה דרדשתי, פינת חכם מנחם', '12': 'הגן הציבורי חללי דקר', '1': 'יחיאל ויסנברג, מאחורי בניין 662'}
for f in gis('2מקלט_ציבורי_26'):
    t = f['attributes']; x, y = P(f['geometry']['y'], f['geometry']['x'])
    if t['שירות'] == 'מיגונית':
        a = clean(t['כתובת'])
        a = {'חנית עירייה': 'חניית העירייה', 'חניון אגמי': 'חניון אגמי'}.get(a, a) if not (a == 'חנית עירייה' and y < -1000) else ''   # the label is repeated on a point 1.8 km away
        add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מיגונית', 'a': a, 't': 'מיגונית, לפי העירייה', 'src': 'g'})
    else:
        num = str(int(re.search(r'\d+', t['MisparMiklat']).group()))
        add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מקלט ' + num, 'a': SA[num], 'lv': {'עילי': 'מעל הקרקע'}.get(clean(t['SugMiklat']), ''),
             't': 'מקלט ציבורי' + ('. לפי העירייה, פתוח תמיד' if 'פתוח תמיד' in (t['Comments'] or '') else ''), 'src': 'g'})

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('tipa', [(p['n'], p['a'], p.get('oc')) for p in pts if p['c'] == 'tipa'])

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
