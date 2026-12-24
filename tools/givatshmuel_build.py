"""Build the Givat Shmuel data and walk blocks from raw sources.
Usage: python3 tools/givatshmuel_build.py RAW_DIR OUT_DIR
Sources, collected on 19.12.2026:
- ring.json: the boundary of Givat Shmuel, OSM relation 1382837 (ref:IL:cbs 681), [[lat, lon]].
- hw.json, gr.json, poi.json, addr.json: Overpass (maps.mail.ru mirror) answers in JSON: highways and green areas in bbox
  32.05,34.825,32.105,34.885 (out geom), parks, gardens, playgrounds, community centres, libraries and neighbourhood
  names in bbox 32.055,34.83,32.1,34.875 (out center), and house numbers in bbox 32.06,34.83,32.095,34.875.
- gis_hn.txt, gis_edu.txt: the municipal GIS (gis-net, service g_shmuel/G_shmuel_maindata_public on arcgis006), read in the
  GIS app tab: layer 16 house numbers and layer 1 education institutions (kindergartens, daycares, schools).
- The kindergarten list of the registration booklet for תשפ"ז and the public shelters page of the municipality, copied below.
- meonot.json (Education Ministry daycares, whole country; Givat Shmuel is code 6817) and tipot.json (Health Ministry).
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 32.078, 34.8517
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
RING = [Pf(a, b) for a, b in json.load(open(os.path.join(RAW, 'ring.json')))]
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


# ---------- address index: the municipal GIS house numbers ----------
def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


# gis_hn.txt: lines "street|n,x,y n,dx,dy ...", metres around (32.078, 34.8517), from layer 16 (מספרי בית).
# The building entrances of הנשיא and לוחמי הגטאות are numbered "1כ1" (building 1, entrance 1); the building number is kept.
GV_FIX = {'דרר המלך': 'דרך המלך', 'דיין משה': 'משה דיין', 'מודעי יצחק': 'יצחק מודעי', 'פיקסלר צבי': 'צבי פיקסלר',
          'סנש חנה': 'חנה סנש', 'לנדאו חיים': 'חיים לנדאו', 'אלעזר דוד': 'דוד אלעזר', 'שפינדל יונה': 'יונה שפינדל',
          'קרפל ליפא': 'ליפא קרפל', 'הללס שלמה': 'שלמה הללס', 'עגנון ש"י': 'ש"י עגנון', 'ליפקין שחק אמנון': 'אמנון ליפקין שחק'}
addr = collections.defaultdict(dict)
streets = {}
for line in open(os.path.join(RAW, 'gis_hn.txt'), encoding='utf-8'):
    line = line.rstrip('\n')
    if '|' not in line:
        continue
    nm, rest = line.split('|', 1)
    nm = GV_FIX.get(clean(nm), clean(nm))
    px = py = None
    for tok in rest.split():
        n, a, b = tok.split(',')
        a, b = int(a), int(b)
        x, y = (a, b) if px is None else (px + a, py + b)
        px, py = x, y
        if not nm or n == '0':
            continue
        n = re.sub(r'כ.*$', '', n)
        if not inside(x, y) and dist_to_boundary(x, y) > 60:
            continue
        addr[nm].setdefault(n, (x, y))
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


# ---------- municipal GIS: education institutions (layer 1, מוסדות חינוך) ----------
# gis_edu.txt: name|address|letter|stage|education type|phone|shelter|institution type|lat,lon. Schools and youth clubs
# are not used. The kindergarten teacher names are not in this layer.
EDU = []
for line in open(os.path.join(RAW, 'gis_edu.txt'), encoding='utf-8'):
    f = line.rstrip('\n').split('|')
    if len(f) < 9 or not f[8]:
        continue
    la, lo = map(float, f[8].split(','))
    x, y = P(la, lo)
    EDU.append({'n': clean(f[0]), 'a': clean(f[1]), 'stage': clean(f[3]), 'h': clean(f[4]), 'ph': clean(f[5]), 'sug': clean(f[7]), 'x': x, 'y': y, 'i': len(EDU)})
nn = lambda s: clean(s).replace('פאקן', 'פקאן').replace('"', '').replace("'", '')

# kindergartens: the municipal list in the registration booklet for תשפ"ז (מידעון רישום, January 2026,
# https://www.givat-shmuel.muni.il/uploads/n/1769526310.3897.pdf), with neighbourhood, name, institution code and stream.
# Five kindergartens of the young divisions of two schools have no address in the list: the school address is used.
GANLIST = [
    ('רמת הדקלים', 'דקלים', '204917', 'ממ"ד', 'הזיתים 82'), ('רמת הדקלים', 'הפרחים', '205013', 'ממ"ד', 'הזיתים 82'),
    ('רמת הדקלים', 'לוטוס', '175570', 'ממ"ד', 'הזיתים 80'), ('רמת הדקלים', 'רתם', '147652', 'ממ"ד', 'הזיתים 80'),
    ('רמת הדקלים', 'תות', '451898', 'ממ"ד', 'הזיתים 80'), ('רמת הדקלים', 'מנגו', '370937', 'ממ"ד', 'הזיתים 80'),
    ('רמת הדקלים', 'אתרוג', '762187', 'ממ"ד', 'הגפן 13'), ('רמת הדקלים', 'אירוסים', '182808', 'ממ"ד', 'הרימון 3'),
    ('רמת הדקלים', 'יערה', '182790', 'ממלכתי', 'הרימון 3'),
    ('מרכז', 'דובדבן', '523548', 'ממ"ד', 'הנשיא 12'), ('מרכז', 'תאנים', '204941', 'ממ"ד', "סמטת רבקה 1"),
    ('מרכז', 'אור', '121335', 'ממלכתי', 'העבודה 1'), ('מרכז', 'קרן', '204818', 'ממלכתי', 'העבודה 1'),
    ('מרכז', 'גפנים', '204784', 'ממ"ד', 'הציונות 6א'), ('מרכז', 'חבצלת', '316513', 'ממ"ד', 'הציונות 6'),
    ('מרכז', 'תפוז', '334946', 'ממ"ד', 'הציונות 4'), ('מרכז', 'חרוב', '316521', 'ממלכתי', 'הציונות 4'),
    ('מרכז', 'תלתן', '635060', 'ממלכתי, מונטסורי', 'לוי אשכול 3'),
    ('רמת הדר', 'שושנים', '204735', 'ממ"ד', 'לוי אשכול 15'), ('רמת הדר', 'ברושים', '248005', 'ממ"ד', 'לוי אשכול 15'),
    ('רמת הדר', 'אננס', '650531', 'ממ"ד', 'יצחק שמיר 26'), ('רמת הדר', 'סיגלית', '182758', 'ממ"ד', 'פיקסלר 4'),
    ('רמת הדר', 'לילך', '628149', 'ממ"ד', 'פיקסלר 4'), ('רמת הדר', 'פטל', '161224', 'ממ"ד', 'יצחק שמיר 26'),
    ('רמת הדר', 'נרקיס', '196568', 'ממ"ד', 'משה דיין 3'), ('רמת הדר', 'סחלב', '195743', 'ממ"ד', 'משה דיין 3'),
    ('רמת הדר', 'סביון', '161240', 'ממ"ד', 'משה דיין 3'),
    ('כנפי רוח', 'סברס', '762195', 'ממ"ד', 'יצחק שמיר 26'), ('כנפי רוח', 'אגס', '650580', 'ממ"ד', 'יצחק שמיר 2'),
    ('כנפי רוח', 'תפוח', '650564', 'ממ"ד', 'יצחק שמיר 4'), ('כנפי רוח', 'קיווי', '791772', 'ממ"ד', 'יצחק שמיר 30'),
    ('כנפי רוח', 'אפרסמון', '762179', 'ממ"ד', 'יצחק שמיר 26'),
    ('רמת אילן', 'ניצנים', '196576', 'ממלכתי', 'קרן היסוד 13'), ('רמת אילן', 'שיבולים', '531640', 'ממלכתי', 'אלונים 3'),
    ('רמת אילן', 'אורנים', '419424', 'ממלכתי', 'רחבת אילן 6'), ('רמת אילן', 'רימונים', '204768', 'ממלכתי', 'רחבת אילן 16'),
    ('רמת הדקלים', 'אשל', '222828', 'ממ"ד, חטיבה צעירה בבית הספר מורשת מנחם', 'עוזי חיטמן 5'),
    ('רמת הדקלים', 'תדהר', '222836', 'ממ"ד, חטיבה צעירה בבית הספר מורשת מנחם', 'עוזי חיטמן 5'),
    ('רמת הדקלים', 'שיטה', '222810', 'ממ"ד, חטיבה צעירה בבית הספר מורשת מנחם', 'עוזי חיטמן 5'),
    ('רמת הדקלים', 'אלה', '334953', 'ממ"ד, חטיבה צעירה בבית הספר מורשת מנחם', 'עוזי חיטמן 5'),
    ('רמת הדר', 'ארז', '119461', 'ממ"ד, חטיבה צעירה בבית הספר מורשת זבולון', 'ביאליק 59'),
    ('רמת הדר', 'הדר', '809103', 'ממ"ד, חטיבה צעירה בבית הספר מורשת זבולון', 'ביאליק 59'),
    ('רמת הדר', 'שקד', '809095', 'ממ"ד, חטיבה צעירה בבית הספר מורשת זבולון', 'ביאליק 59'),
    ('רמת הדר', 'פקאן', '462945', 'ממ"ד, חטיבה צעירה בבית הספר מורשת זבולון', 'ביאליק 59'),
]
A_FIX = {'פיקסלר': 'צבי פיקסלר', 'משה דיין': 'משה דיין', 'סמטת רבקה': 'סמטת רבקה'}
STREAM = lambda s: s.replace('ממ"ד', 'ממלכתי דתי')
used_edu = set()
gan_gis = gan_approx = 0


def gis_pick(name, near, kinds=None):
    cand = [e for e in EDU if nn(e['n']) == nn(name) and e['i'] not in used_edu and (kinds is None or e['sug'] in kinds or not e['sug'])]
    if near:
        cand = [e for e in cand if math.dist((e['x'], e['y']), near) < 300]
        cand.sort(key=lambda e: math.dist((e['x'], e['y']), near))
    return cand[0] if cand else None


for hood, n, sem, stream, a in GANLIST:
    st, hn = split_addr(a)
    g = geocode((A_FIX.get(st, st) + ' ' + hn).strip())
    e = gis_pick(n, g[:2] if g else None, ('גנים ממ"ד', 'גנים ממלכתי', 'חטיבות צעירות', 'מועדניות'))
    if e:
        used_edu.add(e['i'])
        for o in EDU:  # the same kindergarten listed twice in the layer (two building corners)
            if nn(o['n']) == nn(n) and math.dist((o['x'], o['y']), (e['x'], e['y'])) < 60:
                used_edu.add(o['i'])
        x, y, apx = e['x'], e['y'], 0
        gan_gis += 1
    elif g:
        x, y, apx = g[0], g[1], g[2]
    else:
        print('kindergarten not located', n, a); continue
    x, y = spread(x, y)
    gan_approx += bool(apx)
    ph = phone(e['ph']) if e else ''
    if not ph:
        o = next((o for o in EDU if nn(o['n']) == nn(n) and phone(o['ph'])), None)
        ph = phone(o['ph']) if o else ''
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + n, 'a': a.replace('פיקסלר', 'צבי פיקסלר'), 'meg': STREAM(stream), 'ph': ph, 'sem': sem,
         'src': 'g', 'approx': apx or None})

# special education kindergartens: the municipal GIS layer (the booklet lists only regular kindergartens)
SP_KIND = lambda st: 'גן תקשורתי' if 'P.D.D' in st else 'גן שפה' if 'שפתי' in st else 'חינוך מיוחד'
sp_n = 0
for e in EDU:
    if e['i'] in used_edu or not (e['h'] == 'חנ"מ' or e['stage'] == 'P.D.D' or 'שפתי' in e['stage']):
        continue
    used_edu.update(o['i'] for o in EDU if nn(o['n']) == nn(e['n']) and math.dist((o['x'], o['y']), (e['x'], e['y'])) < 60)
    x, y = spread(e['x'], e['y'])
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + e['n'], 'a': e['a'].replace('פיקסלר', 'צבי פיקסלר').replace("סמ' ", 'סמטת '), 'meg': 'חינוך מיוחד, ' + SP_KIND(e['stage']),
         'ph': phone(e['ph']), 'sp': 1, 'src': 'g'})
    sp_n += 1

# kindergartens that are in the GIS layer but not in the booklet list. Shown with a note, not removed.
# ערבה (code 161224) became פטל in the booklet, and דקל at הזיתים 80 matches no name in it, so both are left out as
# probable old names. The three יצחק שמיר 24 rows and "גן תות" repeat kindergartens of the list.
GIS_ONLY = {'חצב': 'ממלכתי, חטיבה צעירה בבית הספר אלון', 'רקפת': 'ממלכתי, חטיבה צעירה בבית הספר אלון', 'צבעוני': 'ממלכתי', 'שסק': ''}
for e in EDU:
    if e['n'] in GIS_ONLY and e['i'] not in used_edu:
        used_edu.update(o['i'] for o in EDU if o['n'] == e['n'])
        x, y = spread(e['x'], e['y'])
        meg = (GIS_ONLY[e['n']] + '. ' if GIS_ONLY[e['n']] else '') + 'מופיע במפת העירייה ולא ברשימת הגנים לתשפ״ז'
        add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + e['n'], 'a': e['a'].replace('העבודה1', 'העבודה 1'), 'meg': meg, 'ph': phone(e['ph']), 'src': 'g'})

# daycares: Education Ministry (code 6817). Located by the municipal GIS daycare point with the same address or name,
# otherwise by the house-number index.
DC_GIS = [e for e in EDU if e['sug'] == 'מעון' or e['n'] in ('בית החלומות שלי', 'הנסיך הקטן 2', 'גן צוף 2', 'בית חבד', 'פיצקאלאך 1', 'מעון ורד', 'מעון ילדודס', 'גן אמונה')]
dc_used = set()
words = lambda s: {w for w in re.split(r'[\s\-"\'()]+', nn(s)) if len(w) > 1} - {'גן', 'מעון', 'מעונות', 'גני', 'סניף', 'בעמ', 'משפחתון', 'פעוטון'}


def akey(a):
    st, hn = split_addr(a)
    return (key(GV_FIX.get(st, st)), re.sub('[א-ת]$', '', hn))


M = json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8'))
M = M['list'] if isinstance(M, dict) else M
M = [m for m in M if m.get('codE_YISHUV_MISGERET') == 6817]
no_loc_dc, dc_approx = [], []
ST_FIX = {'שכ פרדס רוזנבלום': 'פרדס רוזנבלום', 'מודעי יצחק': 'יצחק מודעי', 'שמר נעמי': 'נעמי שמר'}
for m in M:
    st = clean(m['rechoV_MISGERET']); hn = str(m['mispaR_BAIT'] or '').strip()
    st = ST_FIX.get(st, st)
    if hn == '0':
        hn = ''
    a = (st + ' ' + hn).strip()
    nm = clean(m['sheM_MISGERET_IRGUNIT']).strip(' -"').replace('  ', ' ')
    nm = re.sub(r'\s*\((מס|ס)$', '', nm).strip()
    # match: same address and a shared name word, else same address alone when only one point is there, else name
    ak = akey(a)
    cands = [e for e in DC_GIS if e['i'] not in dc_used and akey(e['a']) == ak]
    pick = next((e for e in cands if words(e['n']) & words(nm)), None) or (cands[0] if len(cands) == 1 else None)
    if not pick:
        pick = next((e for e in DC_GIS if e['i'] not in dc_used and words(e['n']) & words(nm) and akey(e['a'])[0] == ak[0]), None)
    if not pick and nm.startswith('בית חב'):
        pick = next((e for e in DC_GIS if e['n'] == 'בית חבד'), None)
    ph = ''
    if m.get('telephonE_MAON'):
        ph = phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON']))
    p = {'c': 'daycare', 'n': nm, 'a': a or 'גבעת שמואל', 'st': clean(m['teuR_STATUS_RISHUY']), 'ph': ph, 'own': clean(m['sheM_BAALUT']),
         'sem': str(m['semeL_MISGERET_IRGUNIT']), 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e'}
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if m.get('teuR_SHLAV_TIPUL') and 'צו הפסקה' in m['teuR_SHLAV_TIPUL']:
        p['warn'] = 1
    if pick:
        dc_used.add(pick['i'])
        p['x'], p['y'] = spread(pick['x'], pick['y'])
        if not p['ph']:
            p['ph'] = phone(pick['ph'].split()[0]) if pick['ph'] else ''
    else:
        g = geocode(a) if hn else None
        if g:
            p['x'], p['y'] = spread(g[0], g[1])
            if g[2]:
                p['approx'] = g[2]; dc_approx.append((nm, a, g[2], g[3]))
        else:
            p['x'], p['y'], p['noLoc'] = 0, 0, 1
            no_loc_dc.append((nm, a))
    add(p)
# daycares only in the municipal GIS layer. A GIS point with the phone of a ministry daycare is the same daycare under
# another address or name: when the ministry daycare was placed only by the street, it moves to the GIS point.
digits = lambda s: re.sub(r'\D', '', s or '')
dc_g, dc_moved = [], []
for e in DC_GIS:
    if e['i'] in dc_used or e['n'] in ('גן תות',):
        continue
    eph = {digits(t) for t in e['ph'].split()} - {''}
    twin = next((q for q in pts if q['c'] == 'daycare' and q['src'] == 'e' and digits(q.get('ph')) in eph), None)
    if not twin:  # same street, the ministry daycare placed only by the street midpoint, and a phone that differs by one digit
        twin = next((q for q in pts if q['c'] == 'daycare' and q['src'] == 'e' and q.get('approx') == 3
                     and akey(q['a'])[0] == akey(e['a'].replace('רוזנבלום8', 'רוזנבלום 8'))[0]
                     and any(len(t) == len(digits(q.get('ph'))) and sum(a != b for a, b in zip(t, digits(q.get('ph')))) == 1 for t in eph)), None)
    if twin:
        if twin.get('approx') or twin.get('noLoc'):
            twin['x'], twin['y'] = spread(e['x'], e['y'])
            twin.pop('approx', None); twin.pop('noLoc', None)
            dc_moved.append((twin['n'], e['a']))
        continue
    x, y = spread(e['x'], e['y'])
    nm = e['n'] if re.match(r'^(גן|מעון|משפחתון|פעוטון|בית)', e['n']) else 'מעון ' + e['n']
    add({'c': 'daycare', 'x': x, 'y': y, 'n': nm, 'a': re.sub(r'(\D)(\d)', r'\1 \2', e['a']).replace('  ', ' ') if e['a'] else 'גבעת שמואל', 'ph': phone(e['ph'].split()[0]) if e['ph'] else '',
         't': 'מעון יום, לפי מפת העירייה', 'src': 'g'})
    dc_g.append(nm)
print('daycares only in GIS', dc_g, 'moved to the GIS point', dc_moved)
# tipat halav: Health Ministry, in the town plus stations within 800 m outside it (out:1, oc). The town is small and
# surrounded by Bnei Brak, Ramat Gan and Petah Tikva, so the radius is smaller than in the other cities.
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
    ins = inside(x, y) or cn == 'גבעת שמואל'
    if not ins and dist_to_boundary(x, y) > 800:
        continue
    hrs = []
    for o in t.get('openingTimes') or []:
        iv = ', '.join(w['intervalOfTime'] for w in o.get('workingHours') or [] if w.get('intervalOfTime'))
        if iv and 1 <= o['dayNumber'] <= 7:
            hrs.append(DAYS[o['dayNumber'] - 1] + ' ' + iv)
    ad = (clean(t['streetName']) + ' ' + clean(str(t.get('buildingNum') or ''))).strip().replace('שד בגין מנחם', 'שדרות מנחם בגין')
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

# community centres, culture centre and library: OpenStreetMap (named, in Hebrew). A sports hall tagged as arts centre is skipped.
c_pts = []
for e in POI:
    if e['k'] not in ('community_centre', 'library', 'arts_centre'):
        continue
    nm = e['n']
    if not nm or not re.search('[\u0590-\u05ff]', nm) or nm.startswith('אולם הספורט'):
        continue
    x, y = e['xy']
    if any(math.dist((x, y), q[:2]) < 25 and q[2] == nm for q in c_pts):
        continue
    t = 'ספרייה' if e['k'] == 'library' else 'מרכז תרבות' if e['k'] == 'arts_centre' else 'מרכז קהילתי'
    x, y = spread(x, y)
    if add({'c': 'comm', 'x': x, 'y': y, 'n': nm, 't': t, 'src': 'o'}):
        c_pts.append((x, y, nm))

# shelters: the municipal list of public shelters (https://www.givat-shmuel.muni.il/רשימת-מקלטים-בעיר/, read 19.12.2026,
# no update date on the page): new number, shelter number, name, address, size in square metres.
SH = [
    ('101', 'שלוחת המתנ"ס', 'הנשיא 4', 100), ('102', 'מדרש שמואל', 'הנשיא 8', 128), ('103', 'בית מדרש', 'הנשיא 12', 100),
    ('104', 'בית אל', 'הנשיא 13', 100), ('105', 'בי"כ צרפתים', 'הנשיא 17', 120), ('106', 'מרכז התחלות', 'הנשיא 18', 120),
    ('107', 'קידום נוער', 'הזיתים פינת בארי', 100), ('108', 'יד לבנים', 'שדרות הגבורים', 70), ('109', 'גן גולני', 'הרצל 4', 150),
    ('110', 'שופרסל', 'בן גוריון 18', 150), ('111', 'בויטק הגבעה', 'העבודה 1', 100)]
SH_ADDR = {'הנשיא 4': 'הנשיא 4-1', 'הנשיא 8': 'הנשיא 8-5', 'הנשיא 12': 'הנשיא 12-9', 'הנשיא 13': 'הנשיא 13-14'}
sh_n, sh_none = 0, []
for num, n, a, size in SH:
    g = corner('הזיתים', 'בארי') + (2, '') if 'פינת' in a else geocode(a)
    if not g:
        sh_none.append(n); continue
    x, y = spread(g[0], g[1])
    if add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מקלט ציבורי ' + num + ', ' + n, 'a': SH_ADDR.get(a, a), 't': 'מקלט ציבורי, ' + str(size) + ' מ"ר',
            'src': 'g', 'approx': g[2] or None}):
        sh_n += 1

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('gans', sum(1 for p in pts if p['c'] == 'gan'), 'by GIS', gan_gis, 'special', sp_n, 'approx', gan_approx)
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
