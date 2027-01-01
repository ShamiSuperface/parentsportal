"""Build the Kiryat Yam data and walk blocks from raw sources.
Usage: python3 tools/kiryatyam_build.py RAW_DIR OUT_DIR   (needs pyproj, numpy, scipy and shapely)
Sources, collected on 31.12.2026:
- gis_*.json: public layers of the municipal ArcGIS Online map (services8.arcgis.com/0xryktpT5K9G0YMM), reachable from the cloud:
  house numbers, neighbourhoods, boundary, kindergartens (2025), playgrounds, fitness sites, shelters, protected bins, institutions.
  The daycare layer names contact persons and was not used. CCTV and building-hazard layers are not for the public page.
- ganim.tsv: the municipal kindergarten list for the 2026-27 year (t pre-compulsory, h compulsory, s special education).
- zones_raw.txt: the municipal table of registration streets for the same year (o odd, e even). Both from www.kiryat-yam.muni.il,
  which refuses the cloud and was read in a browser. "Hatzav" is in the table but not in the kindergarten list, and was left out.
- the shelter list of April 2026 (/203/), and the community centres' site www.matnasky.com.
- reg.json: Education Ministry registry (data.gov.il, code 9600). meonot_all.json (daycares, code 96008), tipot_all.json (Health Ministry).
- govmap.json: GovMap address search. hw.json, gr.json, poi.json: Overpass, cut to 32.82,35.04,32.875,35.105.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib
from pyproj import Transformer

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 32.8480, 35.0720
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
    s = s.replace('\ufffd', '"').replace('\u200b', '').replace('\xa0', ' ').replace('\u200e', '').replace('\u200f', '')
    return re.sub(r'\s+', ' ', s.replace('\r', ' ').replace('\n', ' ')).strip()


def gis(name):
    return json.load(open(os.path.join(RAW, 'gis_' + name + '.json'), encoding='utf-8'))['features']


# ---------- boundary: the municipal jurisdiction layer, two polygons (the city, and an area east of road 4) ----------
BR = [[Pf(p[1], p[0]) for p in r] for r in gis('bnd')[0]['geometry']['rings']]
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
    v['n'] = re.sub(r'\s*קריית ים\s*$', '', clean(v['t']))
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
HN = {"קריית-ים א": "קריית ים א׳", "קריית-ים ב": "קריית ים ב׳", "קריית-ים ג": "קריית ים ג׳", "קריית-ים ד": "קריית ים ד׳", 'סביוני ים': 'סביוני ים',
      'אלמוגים': 'אלמוגים', 'בנה ביתך': 'בנה ביתך', 'פסגות ים': 'פסגות ים', 'גלי ים': 'גלי ים'}
for f in sorted(gis('hood'), key=lambda f: f['attributes']['Shape__Area']):
    n = HN.get(clean(f['attributes']['Name']))
    if not n:
        continue
    rr = [Pf(p[1], p[0]) for p in f['geometry']['rings'][0]]
    HP.append((n, rr))
    x, y = centroid(rr)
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
SAME = """מרטין בובר=בובר מרטין|זלמן ארן=ארן זלמן|ישראל ברזילי=ברזילי ישראל|אליהו גולומב=גולומב אליהו|הרב יוסף משאש=הרב משאש יוסף|פנחס לבון=לבון פנחס
הרברט להמן=להמן הרברט|מרדכי נמיר=נמיר מרדכי|יעקב נמרי=נמרי יעקב|הנרייטה סולד=סולד הנריאטה=הנרייטה סאלד|רוברט סולד=סולד רוברט|חנה סנש=סנש חנה
פנחס ספיר=ספיר פנחס|יצחק שדה=שדה יצחק|זלמן שז"ר=שז"ר זלמן|משה שפירא=שפירא משה|משה שרת=שרת משה=שדרות משה שרת|ישראל ישעיהו=ישעיהו ישראל|דוד בוזגלו=בוזגלו דוד
כלנית=הכלנית|העלייה=העליה|קרן קיימת=קרן קימת|שקמים=שיקמים|מאיר בליטי=בליטי מאיר=נתיב מאיר=נתיב בליטי|יעקב אביר=אביר יעקב
שדרות יגאל אלון=שדרות אלון יגאל=שד אלון יגאל=יגאל אלון|שדרות ביאליק=שד ביאליק=ביאליק|שדרות בן צבי=שד בן צבי=בן צבי|שדרות ההסתדרות=שד ההסתדרות=ההסתדרות
שדרות הפלמ"ח=שד הפלמ"ח=הפלמ"ח|שדרות הרצל=שד הרצל=הרצל|שדרות ויצמן=שד ויצמן=ויצמן|שדרות ירושלים=שד ירושלים=ירושלים|כיכר לוי אשכול=ככר לוי אשכול|סמטת סביון=סמ סביון
יוספטל=גיורא יוספטל|דוד בוזגלו=הרב בוזגלו|קפלן=אליעזר קפלן|גורדון=א.ד. גורדון|שדרות בן צבי=יצחק בן-צבי|בר יהודה=ישראל בר יהודה|ישראל ברזילי=ברזילי|פרץ=י.ל. פרץ|עגנון=ש"י עגנון"""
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
for f in gis('addr'):
    t = f['attributes']
    st = clean(t['STR_FULNAM']); st = FIX.get(st, st)
    if not st or not t['HOUSE_NUM']:
        continue
    x, y = P(f['geometry']['y'], f['geometry']['x'])
    if inside(x, y) or dist_to_boundary(x, y) < 60:
        addr[st].setdefault(str(t['HOUSE_NUM']) + clean(t['ENTRY_LETR']), (x, y))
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
gm_diff.sort()
print('GovMap: numbers added', gm_new, 'streets added', sorted(gm_st), 'shared numbers', len(gm_diff), 'median m', gm_diff[len(gm_diff) // 2][0], 'over 100 m', [q for q in gm_diff if q[0] > 100][-25:])
# streets without house numbers: the GovMap street point, then OpenStreetMap
for v in GM:
    st = FIX.get(v['n'], v['n'])
    if v['k'] == 'street' and st not in addr and st not in streets and re.search('[א-ת]{2}', st):
        x, y = P(v['lat'], v['lon'])
        if inside(x, y):
            streets[st] = [round(x), round(y)]
streets['מאיר בליטי'] = list(P(32.85518, 35.07706))   # the municipal map's point of its kindergartens
AKS = {key(k) for k in list(addr) + list(streets)}
GMST = set(streets)
NOTST = {'שיכון צבא קבע', 'אליהו גולומב; המעפילים', 'יקינטון', 'בית ספר מפלסים', 'כיכר קרטיי111', 'מטרונית', 'עכו - חיפה', 'שדרות ורבורג', 'טיילת המטרונית', 'יוסף בוסל', 'סיגליות'}   # OpenStreetMap names that are not streets of the city
for e in O['hw']:
    nm = clean(e['tg'].get('name:he') or e['tg'].get('name'))
    nm = FIX.get(nm, nm)
    if not nm or not re.search('[א-ת]', nm) or nm in addr or nm in streets or nm in NOTST or len(e['g']) < 2 or key(nm) in AKS:
        continue
    q = [Pf(a, b) for a, b in e['g']]
    x, y = q[len(q) // 2]
    if inside(x, y):
        streets[nm] = [round(x), round(y)]
drop = [k for k in streets if k not in GMST and difflib.get_close_matches(key(k), list(AKS), n=1, cutoff=0.86)]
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
REG = [r for r in json.load(open(os.path.join(RAW, 'reg.json'), encoding='utf-8'))['result']['records'] if r['SHEM_RASHUT'] == 'קרית ים']
RK = {str(r['SEMEL_MOSAD']): r for r in REG if r['TEUR_TAT_SUG_MISGERET'] == 'גן ילדים'}

# registration streets of each kindergarten: (street, from, to, 'o' odd / 'e' even / '')
NOSTREET = {'מרכז קליטה', 'שיכון צבא קבע'}
RULES, ZTXT, no_loc = {}, {}, set()
for line in open(os.path.join(RAW, 'zones_raw.txt'), encoding='utf-8'):
    g, rest = line.strip().split('|')
    RULES[g], ZTXT[g] = [], []
    for t in rest.split(';'):
        m = re.match(r'(.*?) (\d+)-(\d+)(?: ([oe]))?$', t)
        st, lo, hi, par_ = (m.group(1), int(m.group(2)), int(m.group(3)), m.group(4) or '') if m else (t, 0, 10 ** 6, '')
        st = FIX.get(st, st)
        if st in NOSTREET:
            continue
        if st not in addr_out and st not in streets:
            s2 = SK.get(key(st))
            if s2:
                st = s2
            else:
                no_loc.add(st)
        RULES[g].append((st, lo, hi, par_))
        ZTXT[g].append(st + (f' {lo} עד {hi}' if m else '') + ({'o': ' (אי זוגי)', 'e': ' (זוגי)'}.get(par_, '')))
print('zone streets without a location', sorted(no_loc))

# kindergartens: the municipal list, placed by the municipal map when its point agrees with the listed address
GP = {str(f['attributes']['סמל_גן']): P(f['geometry']['y'], f['geometry']['x']) for f in gis('gan')}
LONG = set('אתרוג חרצית יסמין נורית ענבל דולב שונית גפן מרגנית נופר'.split())   # marked as a long school day in the list
AFT = set('אדווה אורון אלון אלמוג ברוש שיטה גל הרדוף אלה זית תאנה חבצלת חופית חמנית יקינטון נוגה נפטון נרקיס פנינים צבעוני ניצן צדף צדק ציפורן רימון שביט שבתאי שושן שיזף תורן תמר'.split()) | {'כוכב הים'}
AFTT = 'צהרון של רשת המתנ״סים, 14:00 עד 17:00, לפי רשימת תשפ״ז. נפתח רק כשיש מספיק נרשמים'
ALLZ = 'כל אזורי הרישום, בלי חלוקה לפי רחוב'
CITYW = set('אתרוג אדווה אגם זית תאנה גפן'.split())
GANS = [l.rstrip('\n').split('\t') for l in open(os.path.join(RAW, 'ganim.tsv'), encoding='utf-8')]
KIND = {g[1]: g[0] for g in GANS}
assert set(RULES) | CITYW | {'יסמין'} == {g[1] for g in GANS if g[0] != 's'}   # Yasmin is in the list and not in the table
seen = set()
CHAR = ITM(RK['526160']['X'], RK['526160']['Y'])
for kd, n, sem, a, tel in GANS:
    rr = RK[sem]; seen.add(sem)
    g = geocode(a); st, hn = split_addr(a)
    a = FIX.get(st, st) + ' ' + hn
    rp = ITM(rr['X'], rr['Y']); mp = GP.get(sem)
    d = lambda q: round(math.dist(q, g[:2])) if q and g else None
    rp = CHAR if n in ('זית', 'תאנה', 'גפן') else rp   # one compound, moved since the 2025 map
    xy, ap = (rp, 2) if rp is CHAR else (mp, None) if mp and g and d(mp) <= 90 else (rp, None) if g and d(rp) <= 110 else (g[:2], g[2] or None) if g else (rp, 2)
    print('gan', n, a, 'approx' if g and g[2] else '', 'map', d(mp), 'registry', d(rp), '->', 'map' if xy == mp else 'registry' if xy == rp else 'address')
    sp = kd == 's'
    assert sp == (rr['TEUR_SUG_CHINUCH'] == 'מיוחד'), n
    meg = ', '.join(q for q in ['חינוך מיוחד' if sp else '', rr['TEUR_PIKOH1'] + (' (חב״ד)' if n == 'פנינים' else ''), 'יום חינוך ארוך' if n in LONG else ''] if q)
    if sp:
        zn = 'לא לפי אזור. השיבוץ דרך ועדת זכאות ואפיון'
    elif n not in RULES and n not in CITYW:
        zn = 'לא מופיע בטבלת אזורי הרישום של העירייה. לבירור: מדור הגיל הרך'
    elif n in CITYW:
        zn = ALLZ
    else:
        zn = ', '.join(ZTXT[n]) if len(ZTXT[n]) <= 12 else f'{len(ZTXT[n])} רחובות, לפי טבלת העירייה. הזינו כתובת כדי לראות אילו גנים משויכים אליה'
    x, y = spread(*xy)
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + n, 'a': a, 'ph': phone(tel if tel.startswith('0') else '04' + tel if tel and tel[0] == '8' else ''), 'meg': meg,
         'age': None if sp else {'t': '3,4', 'h': '5'}[kd], 'num': sem, 'src': 'g', 'sp': 1 if sp else None, 'zn': zn, 'aft': AFTT if n in AFT and not sp else None, 'approx': ap})
for sem, rr in RK.items():   # recognised kindergartens, and one the list does not have
    if sem in seen:
        continue
    x, y = spread(*ITM(rr['X'], rr['Y']))
    sp = rr['TEUR_SUG_CHINUCH'] == 'מיוחד'
    print('registry only', sem, rr['SHEM_MOSAD'], rr['TEUR_MAMAD'])
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + clean(rr['SHEM_MOSAD']).replace('גן ', ''), 'meg': ('חינוך מיוחד, ' if sp else '') + rr['TEUR_PIKOH1'],
         'num': sem, 'src': 'e2', 'sp': 1 if sp else None, 'approx': 2,
         'zn': 'לא לפי אזור. גן מוכר שאינו רשמי, הרישום ישירות בגן' if 'מוכר' in rr['TEUR_MAMAD'] else 'לא מופיע ברשימת העירייה לתשפ״ז. לבירור: מדור הגיל הרך'})

# daycares: Education Ministry (code 96008), placed by address, else by the ministry registry point
M = [m for m in json.load(open(os.path.join(RAW, 'meonot_all.json'), encoding='utf-8'))['list'] if m['codE_YISHUV_MISGERET'] == 96008]
RD = {str(r['SEMEL_MOSAD']): ITM(r['X'], r['Y']) for r in REG if r['TEUR_TAT_SUG_MISGERET'] == 'מעון יום'}
print('registry daycares that the supervised list does not have:', sorted(set(RD) - {str(m['semeL_MISGERET_IRGUNIT']) for m in M}))
DN = {'50575': 'מעון אדלשטיין, גלי ים', '69096': 'מעון ארזים', '50310': 'מעון דובדבן', '76943': 'מעון חבצלת', '15024': 'מעון כלנית', '51292': 'מעון אמונה', '51029': 'מעון ויצו רפאל',
      '88278': 'בייבילנד', '10474': 'גן קנגורו', '81661': 'גן רחל דוד', '11264': 'גן כוכבים', '10742': 'גן קרמלקי', '12318': 'הגן של נועה', '10195': 'ילדי יעקב'}
for m in sorted(M, key=lambda m: m['semeL_MISGERET_IRGUNIT']):
    sem = str(m['semeL_MISGERET_IRGUNIT'])
    st = clean(m['rechoV_MISGERET'])
    a = (FIX.get(st, st) + ' ' + str(m['mispaR_BAIT'] or '')).strip()
    g = geocode(a); q = RD.get(sem)
    print('daycare', sem, a, g, 'registry point', round(math.dist(q, g[:2])) if q and g else q)
    if q and (not g or g[2]):   # the house number is missing: the registry point, exact when it stands by the nearest number
        g = q + (0 if g and math.dist(q, g[:2]) <= 110 else 2, '')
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
    if not t.get('yCordinate') or not t.get('xCordinate') or t.get('close'):
        continue
    x, y = P(t['yCordinate'], t['xCordinate'])
    if inside(x, y):
        g = geocode(t['streetName'] + ' ' + str(t['buildingNum']))
        pq = P({'אלון': 32.84221, 'שד ירושלים': 32.84895}[t['streetName']] - 7.6 / 110540, {'אלון': 35.06543, 'שד ירושלים': 35.07515}[t['streetName']] - 6.7 / CO)
        print('municipal map', round(math.dist((x, y), pq)), round(math.dist(pq, g[:2])))
        print('tipa', t['streetName'], t['buildingNum'], 'point to address', g and round(math.dist((x, y), g[:2])))
    cn = re.sub('^קרית ', 'קריית ', clean(t['cityName']))
    ins = inside(x, y)
    if not ins and dist_to_boundary(x, y) > 1500:
        continue
    hrs = []
    for o in t.get('openingTimes') or []:
        iv = ', '.join(w['intervalOfTime'] for w in o.get('workingHours') or [] if w.get('intervalOfTime'))
        if iv and 1 <= o['dayNumber'] <= 7:
            hrs.append(DAYS[o['dayNumber'] - 1] + ' ' + iv)
    sn = clean(t['streetName']).strip(' ,')
    sn = re.sub(r'^שד ', 'שדרות ', sn)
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
PN = {1: 'גן שעשועים שי עגנון', 4: 'גן שעשועים הרדוף', 5: 'גן שעשועים, טיילת חוף הים', 10: 'גן שעשועים תבור', 11: 'גן שעשועים לפעוטות, תבור', 15: 'גן שעשועים אגוזים', 16: 'גן שעשועים סביוני ים',
      17: 'גן שעשועים סביוני ים, קטן', 18: 'גן שעשועים סביוני ים, גדול', 20: 'גן שעשועים זלמן שז"ר, דרום', 21: 'גן שעשועים זלמן שז"ר, צפון', 22: 'גן שעשועים פסגות ים', 23: 'גן שעשועים אירוס', 24: 'גן שעשועים סביון',
      25: 'גן שעשועים ניצן', 26: 'גן אריה', 27: 'גן שעשועים שפרינצק', 28: 'גן שעשועים קוממיות', 29: 'גן שעשועים אמיה', 30: 'גן שעשועים אשר', 31: 'פארק טראמפ', 32: 'גן שעשועים האצטדיון',
      34: 'גן שעשועים גלי ים', 35: 'גן שעשועים גלי ים', 36: 'גן שעשועים גלי ים', 37: 'גן סולד'}
for f in gis('fit'):
    FIT.append(P(f['geometry']['y'], f['geometry']['x']))
for f in gis('play'):
    t = f['attributes']; xy = P(f['geometry']['y'], f['geometry']['x'])
    if 'ביה' in clean(t['שם_הגן']):   # inside a school yard
        continue
    n = PN[t['מספור']]
    k = next((k for k in clus if k['n'] == n), None)
    if k:
        k['p'].append(xy); k['sh'] |= bool(clean(t['הצללה']))
    else:
        clus.append({'n': n, 'p': [xy], 'sh': bool(clean(t['הצללה']))})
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


PUB = {f['attributes']['ID']: P(f['geometry']['y'] - 7.6 / 110540, f['geometry']['x'] - 6.7 / CO) for f in gis('pub')}   # this layer stands 7 m off the house numbers
for i, n in ((99, 'מדע פארק'), (141, 'גן דוד'), (105, 'פארק איינשטיין')):
    add_garden(*PUB[i], n, 'פארק' if 'פארק' in n else 'גינה ציבורית', 'g', 1)
raw_g = [(e['t'], e['xy']) for e in POI if e['t'].get('leisure') in ('park', 'garden', 'dog_park')]
for t, (x, y) in sorted(raw_g, key=lambda q: not q[0].get('name')):
    nm = clean(t.get('name:he') or t.get('name'))
    nm = {'park park metronit': 'פארק המטרונית', 'פארק הרוסי': 'הפארק הרוסי', 'גן סיפור': 'גן סיפור'}.get(nm, nm)
    if t['leisure'] == 'garden' and not nm:
        continue
    dog = t['leisure'] == 'dog_park'
    nm = nm if re.search('[א-ת]', nm) else 'גינת כלבים' if dog else 'גינה ציבורית'
    add_garden(x, y, nm, 'גינת כלבים' if dog else 'טיילת' if nm.startswith('טיילת') else 'פארק' if nm.startswith('פארק') else 'גינה ציבורית', 'o', 40)
for v in GM:
    if v['n'] in ('גן ציבורי', 'פארק ציבורי'):
        add_garden(*P(v['lat'], v['lon']), 'גינה ציבורית', 'גינה ציבורית', 'v', 60)

# community
gmp = lambda n: P(*next((v['lat'], v['lon']) for v in GM if v['n'] == n))
osm = lambda n: next(e['xy'] for e in POI if clean(e['t'].get('name')) == n)
COMM = [
    {'n': 'מרכז קהילתי מנדל', 'pub': 86, 't': 'מתנ"ס', 'a': 'משה שרת 16', 'ph': '04-8750678', 'web': 'https://www.matnasky.com/page.php?type=matClass&id=4137', 'src': 'g',
     'h': 'א׳, ג׳, ד׳ 08:00-12:30 | ב׳, ה׳ 08:00-12:30, 16:00-19:00', 'chug': 'חוגים לילדים וצהרונים לגני הילדים, בהרשמה באתר רשת המתנ״סים'},
    {'n': 'מרכז קהילתי דורות', 'pub': 85, 't': 'מרכז קהילתי', 'a': 'אשר 6', 'ph': '04-8753899', 'web': 'https://www.matnasky.com/page.php?type=matClass&id=1592', 'src': 'g',
     'h': 'א׳-ד׳ 16:30-19:00', 'chug': 'מרחב להורים ולילדים: ג׳ימבורי לקטנטנים, ספריית ילדים, משחקי קופסה ויצירה'},
    {'n': 'מרכז קהילתי תבור', 'pub': 87, 't': 'מרכז קהילתי', 'a': 'תבור 15', 'ph': '04-8755237', 'web': 'https://www.matnasky.com/page.php?type=matClass&id=1595', 'src': 'g'},
    {'n': 'הספרייה העירונית קריית ים', 'pub': 89, 't': 'ספרייה', 'a': 'משה שרת 20', 'ph': '04-8752774', 'web': 'https://kiryatyam.agronplus.org/', 'src': 'g',
     'h': 'א׳-ה׳ 08:00-17:45', 'chug': 'אירועים והצגות לילדים, בהרשמה מראש באתר הספרייה'}]
for c in COMM:
    xy = PUB[c['pub']] if c.get('pub') else gmp(c['gm']) if c.get('gm') else osm(c['osm']) if c.get('osm') else geocode(c['a'])[:2]
    x, y = spread(*xy)
    add({'c': 'comm', 'x': x, 'y': y, 'n': c['n'], 'a': c.get('a', ''), 'ph': c.get('ph', ''), 't': c['t'], 'h': c.get('h', ''), 'chug': c.get('chug', ''), 'web': c.get('web', ''), 'src': c['src']})

# shelters: the municipal list of April 2026, placed by the municipal map. Protected bins: the map
SH = [l.split('|') for l in """1|אחד העם 23, גן דוד|n|
2|ז'בוטינסקי 3, גן אריה|n|r
3|הרצל 73||r
4|צה"ל 19||
5|הרברט להמן 1, פינת הנרייטה סולד|n|
6|שפרינצק 10||
7|שמעון 10, פינת דוד בוזגלו||
8|יהודה 8||
9|הנרייטה סולד 19||
10|גן סולד, פינת פינסקר 1|n|r
11|הרברט להמן 15||r
12|פנקס 3||
13|גן סולד, פינת אשר 13||
14|אפרים 2||
15|הראשונים 6, כניסה מיוספטל||
16|ההסתדרות 6||
17|רמב"ם 11, פינת כצנלסון||
18|יצחק שדה 19, פינת כצנלסון||
19|הפלמ"ח 16א, פינת השופטים||r
20|הפלמ"ח 16א, פינת פינסקר||
21|הפלמ"ח 16א, פינת טרומפלדור||r
22|הפלמ"ח 26א, פינת המעפילים||r
23|הקוממיות 6|n|
24|הדס 6||
25|תמר 6||
26|מצדה, ליד בית הספר אמירים||r""".split('\n')]
SP = {re.search(r'\d+', f['attributes']['Name']).group(): P(f['geometry']['y'], f['geometry']['x']) for f in gis('shelter')}
for num, a, acc, rem in SH:
    x, y = SP[num]
    g = geocode(a.split(',')[0])
    print('shelter', num, a, 'point to address', g and round(math.dist((x, y), g[:2])), 'other layer', round(math.dist((x, y), PUB[115 + int(num)])) if num != '26' else '', 'other to address', round(math.dist(g[:2], PUB[115 + int(num)])) if g and num != '26' else '')
    add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מקלט ' + num, 'a': a, 'acc': 1 if acc else None, 't': 'מקלט ציבורי' + ('. לפי העירייה, נפתח מרחוק' if rem else ''), 'src': 'g'})
for f in gis('migun'):
    t = f['attributes']; x, y = P(f['geometry']['y'], f['geometry']['x'])
    st = clean(t['STR']); a = (FIX.get(st, st) + ' ' + clean(t['NUM'])).strip()
    add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מיגונית', 'a': a, 't': 'מיגונית, לפי העירייה', 'src': 'g'})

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

# ---------- registration zones ----------
# Every house gets the set of kindergartens whose street list has it, once for pre-compulsory (t) and once for compulsory (h).
# A zone is one such set: the union of the Voronoi cells of its houses, cut 90 m from them, so open land gets no zone.
import numpy as np
from scipy.spatial import Voronoi
from shapely.geometry import Polygon, Point
from shapely.ops import unary_union


def gset(st, n, kd):
    return tuple(sorted({g for g, rs in RULES.items() if KIND[g] == kd and g != 'פנינים' for s2, lo, hi, pr in rs
                         if s2 == st and lo <= n <= hi and (not pr or n % 2 == (pr == 'o'))}))


HA = [(x, y, st, numkey(h)[0]) for st, v in addr_out.items() for h, x, y in v] + [(x, y, st, 0) for st, (x, y) in streets.items()
      if not any(s2 == st and hi < 10 ** 6 for rs in RULES.values() for s2, lo, hi, pr in rs)]
uniq = {(x, y): (st, n) for x, y, st, n in reversed(HA)}
S = list(uniq)
town = unary_union([Polygon(q).buffer(0) for q in BR])
vor = Voronoi(np.array(S + [(sx * 20000, sy * 20000) for sx in (-1, 1) for sy in (-1, 1)], dtype=float))
zones = []
hv = lambda L: L[0] if len(L) == 1 else ', '.join(L[:-1]) + ' ו' + L[-1]
for kd in 'th':
    cells, none = collections.defaultdict(list), collections.Counter()
    for i, xy in enumerate(S):
        z = gset(*uniq[xy], kd)
        reg = vor.regions[vor.point_region[i]]
        if not z:
            none[uniq[xy][0]] += 1
        elif reg and -1 not in reg:
            cells[z].append(Polygon([vor.vertices[k] for k in reg]).intersection(Point(xy).buffer(90)))
    print('kind', kd, 'sets', len(cells), 'houses with no kindergarten', dict(none))
    for z, cl in sorted(cells.items()):
        g = unary_union(cl).buffer(1).buffer(-1).intersection(town).simplify(1)
        polys = [q for q in getattr(g, 'geoms', [g]) if q.area > 20]
        zones.append({'n': 'אזור רישום ' + hv(z), 'city': 'r', 'k': kd, 'r': [enc(list(q.coords)[:-1]) for p in polys for q in [p.exterior] + list(p.interiors)]})
        print(' ', kd, hv(z), len(cl), 'houses', len(polys), 'parts')


def zat(x, y, kd):
    for z in zones:
        if z['k'] == kd and sum(pip(x, y, dec(q)) for q in z['r']) % 2:
            return z['n']


def dec(a):
    o = [(a[0], a[1])]
    for i in range(2, len(a), 2):
        o.append((o[-1][0] + a[i], o[-1][1] + a[i + 1]))
    return o


bad = [(kd, st, n, zat(x, y, kd)) for (x, y), (st, n) in uniq.items() for kd in 'th' if zat(x, y, kd) != (('אזור רישום ' + hv(gset(st, n, kd))) if gset(st, n, kd) else None)]
print('houses whose zone on the map differs from the table', len(bad), 'of', len(uniq) * 2, bad[:20])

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
