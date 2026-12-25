"""Build the Kiryat Malakhi data and walk blocks from raw sources.
Usage: python3 tools/kiryatmalakhi_build.py RAW_DIR OUT_DIR   (needs pyproj)
Sources, collected on 25.12.2026:
- muni.json: the public layers of the municipal ArcGIS Online map (services3.arcgis.com/XBDMqmX1PKcVQCKG): house numbers,
  neighbourhoods, shelters, protected bins, gardening polygons (type 'גינת משחקים' = playground), dog parks, daycares, schools,
  boundary. The kindergarten and playground layers of that map ask for a token and were not used.
- ganim.tsv: the municipal kindergarten lists at www.k-m.org.il. reg_only.tsv: kindergartens that only the Education Ministry
  registry has (data.gov.il, mosdot_edu, code 1034). Registry 749804 (Yeshurun, same address and network) was not added:
  it looks like 133181 of the municipal list.
- shelters.tsv: the municipal shelter list at www.k-m.org.il. The point is the map's, by address; the numbers are the list's.
- govmap.json: GovMap address search. hw.json, gr.json, poi.json: Overpass, bbox 31.700,34.705,31.765,34.785.
- meonot_all.json (Education Ministry daycares, code 10348) and tipot_all.json (Health Ministry stations).
Names of staff, shelter keepers and family daycare owners are not in the files and must not be added.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib
from pyproj import Transformer

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 31.7310, 34.7450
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


# ---------- boundary: the municipal jurisdiction polygon (the industrial exclave near Timorim is not part of it) ----------
RING = [Pf(b, a) for a, b in json.load(open(os.path.join(RAW, 'muni.json'), encoding='utf-8'))['shiput'][0][0]]
if RING[0] == RING[-1]:
    RING.pop()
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

# ---------- neighbourhoods: municipal polygons ----------
W = json.load(open(os.path.join(RAW, 'muni.json'), encoding='utf-8'))
GM = list(json.load(open(os.path.join(RAW, 'govmap.json'), encoding='utf-8')).values())
for v in GM:
    v['n'] = re.sub(r'\s*קריית מלאכי\s*$', '', clean(v['t']))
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


HP = []
hoods = []
for n, rings in W['hoods']:
    n = clean(n)
    if not n or n == 'אזו"ת תימורים':
        continue
    r = [Pf(b, a) for a, b in rings[0]]
    HP.append((n, r))
    x, y = centroid(r)
    if n != 'אזור התעשייה':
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


# ---------- address index: municipal house numbers, GovMap only for streets the municipality does not have ----------
def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


# one spelling for each street: the municipal layers and lists use several
SAME = """שדרות בן גוריון=בן גוריון=שד בן גוריון=שד' בן גוריון=שדרות דוד בן גוריון|שדרות ירושלים=ירושלים=שד ירושלים=שד' ירושלים|שדרות קק"ל=קק"ל=שד' קק"ל=קק''ל
הרב לוי יצחק שניאורסון=הרב יצחק שניאורסון=לוי יצחק שניאורסון|הרבנית חנה שניאורסון=הרבנית חנה שנאורסו=הרבנית חנה שנאורסון|הרימון=רימון
התמר=תמר|החיטה=חיטה|השעורה=שעורה|הזית=זית|הגולן=גולן|הרב פינטו חיים=הרב חיים פינטו=הרב פינטו=פינטו חיים|צבי צור=צור צבי|ריאל מלמיסון=מלמיסון ריאל=מלמסון
הרבי מלובביץ'=הרבי מלובביץ|סאן דייגו=סאן דיאגו=סן דייגו|הרמב"ם=רמב"ם|הרב יורם אברג'ל=הרב יורם אברג'יל|העמל=עמל|שליו=שלו|הרב אבו חצירא=הרב יעקב אבוחצירא|יעקב דורי=דורי יעקב
יקותיאל אדם=אדם יקותיאל|יקינטון=משעול יקינטון|הרדוף=משעול הרדוף|יגאל הורביץ=דרך יגאל הורוביץ=דרך יגאל הורביץ=הורביץ יגאל=יגאל הורוביץ
שדרות קרן הידידות=קרן הידידות|שדרות רוטשילד=רוטשילד|שדרות אריק שרון=אריק שרון|משה שרת=שרת משה|כיכר הבעל שם טוב=ככר הבעל שם טוב
אברהם סוויסה=סוויסה אברהם|אליהו בן אהרון=בן אהרון אליהו|חיים הרצוג=הרצוג חיים|חנה סנש=סנש חנה|יגאל אלון=אלון יגאל|יגאל ידין=ידין יגאל
יונתן נתניהו=נתניהו יונתן|יצחק שדה=שדה יצחק|יצחק בן צבי=בן צבי יצחק|לוי אשכול=אשכול לוי|מנחם בגין=בגין מנחם|משה דיין=דיין משה
פנחס ספיר=ספיר פנחס|חיים לסקוב=לסקוב חיים|אריה דולצ'ין=דולצ'ין אריה|אריה צימוקי=צימוקי אריה|אלי כהן=כהן אלי|דב גרונר=גרונר דב
דוד אלעזר=אלעזר דוד|דוד רזיאל=רזיאל דוד|רבקה ומרדכי גובר=גובר רבקה ומרדכי=רבקה גובר|חלוצי התעשייה=חלוצי התעשיה|הרב ניסים יצחק=הרב ניסים=הרב יצחק ניסים"""
FIX = {b: g.split('=')[0] for g in re.split(r'[|\n]', SAME) for b in g.split('=')[1:]}


def wnorm(w):
    w = w.replace('"', '').replace("'", '')
    return w[1:] if len(w) > 3 and w[0] == 'ה' else w


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'הרב', 'דרך', 'משעול', 'כיכר'}


def key(s):
    ws = [w for w in re.split(r'[\s\-]+', clean(s).replace('״', '"').replace('׳', "'")) if w]
    return ' '.join(sorted(wnorm(w) for w in ws if w.replace("'", '') not in STOP)) or s


addr = collections.defaultdict(dict)
streets = {}
for st, hn, la, lo in W['addr']:
    st, hn = clean(st), clean(hn)
    st = FIX.get(st, st)
    m = re.match(r'(\d+)(?:/\d*)?([א-ת]?)$', hn)
    x, y = P(la, lo)
    if st and m and (inside(x, y) or dist_to_boundary(x, y) < 60):
        addr[st].setdefault(m.group(1) + m.group(2), (x, y))
MK = {key(k) for k in addr}
GA = collections.defaultdict(dict)
for v in GM:
    if v['k'] != 'address':
        continue
    m = re.match(r'^(.*?)\s+(\d+)\s*([א-ת]?)$', v['n'])
    x, y = P(v['lat'], v['lon'])
    if m and inside(x, y) and re.search('[א-ת]{2}', m.group(1)):
        st = FIX.get(m.group(1), m.group(1))
        GA[st].setdefault(m.group(2) + m.group(3), (x, y))
gm_only = []
for st, v in GA.items():
    if key(st) not in MK and not difflib.get_close_matches(key(st), list(MK), n=1, cutoff=0.8):
        addr[st] = v; gm_only.append((st, len(v)))
print('streets from GovMap only:', gm_only)
for e in O['hw']:
    nm = clean(e['tg'].get('name:he') or e['tg'].get('name'))
    nm = FIX.get(nm, nm)
    if not nm or not re.search('[א-ת]', nm) or nm in addr or nm in streets or len(e['g']) < 2 or key(nm) in {key(k) for k in addr}:
        continue
    q = [Pf(a, b) for a, b in e['g']]
    x, y = q[len(q) // 2]
    if inside(x, y):
        streets[nm] = [round(x), round(y)]
AK = [key(k) for k in addr]
drop = [k for k in streets if difflib.get_close_matches(key(k), AK, n=1, cutoff=0.86)]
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


# kindergartens: the municipal lists. Placed by address; when the house number is not in the municipal address layer,
# a GovMap point with the same kindergarten name near the street is used if there is one
TO84 = Transformer.from_crs(2039, 4326, always_xy=True)
GP = {}
for v in GM:
    m = re.match(r'גן (?:ילדים )?(?:- )?(?:גן )?(?:חבד )?(.+)$', v['n'])
    if v['k'] in ('poi', 'institutes') and m:
        GP.setdefault(m.group(1), P(v['lat'], v['lon']))
# sites without a usable number in the address layer: (point, approx)
ITM = lambda x, y: P(*TO84.transform(x, y)[::-1])
SITE = {'הרימון 15': (GP['חיטה'], None),   # the GovMap point of חיטה and of שיטה, 6 m apart
        'הרב אלישע וישליצקי': (ITM(175190, 626172), 2)}   # the registry has three kindergartens at one compound on this street
SITE_N = {'אמנון': (next(centroid([Pf(b, a) for a, b in g[0]]) for t, n, g in W['gard'] if n and clean(n) == 'גן אמנון'), 2),   # the garden around it
          'דובדבן': (geocode('משה שרת 9')[:2], 2)}   # next to ארז and שושן, by the street only
gan_how, gan_far, gan_approx = collections.Counter(), [], []
for line in open(os.path.join(RAW, 'ganim.tsv'), encoding='utf-8'):
    line = line.rstrip('\n')
    if not line or line.startswith('#'):
        continue
    n, a, stage, stream, sem, sp, note = line.split('|')
    g = geocode(a)
    x, y, apx, how = g[0], g[1], g[2] or None, 'address'
    if n in SITE_N or a in SITE:
        (x, y), apx = SITE_N.get(n) or SITE[a]
        x, y, how = round(x), round(y), 'site'
    q = GP.get(n)
    if q and not apx and math.dist(q, (x, y)) > 150:
        gan_far.append((n, a, round(math.dist(q, (x, y)))))
    if q and apx and math.dist(q, (x, y)) < 400:
        x, y, apx, how = *q, None, 'govmap'
    gan_how[how, apx] += 1
    if apx:
        gan_approx.append((n, a, apx))
    x, y = spread(x, y)
    meg = ('חינוך מיוחד, ' if sp else '') + {'תורני': 'ממלכתי דתי, תורני'}.get(stream, stream) + ('. ' + sp if sp else '') + ('. ' + note if note else '')
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + n, 'a': a, 'meg': meg,
         'age': {'חובה': '4,5', 'טרום': '3,4', 'צעירה': '5', 'מכינה': '5', 'מעורב': '3,4,5'}[stage] if not n.startswith('מעלות, חובה') else '4,5',
         'num': sem, 'src': 'g', 'sp': 1 if sp else None, 'approx': apx})
reg_only = []
for line in open(os.path.join(RAW, 'reg_only.tsv'), encoding='utf-8'):
    line = line.rstrip('\n')
    if not line or line.startswith('#'):
        continue
    f = line.split('|')
    n, sem, stream, recog, sp = f[:5]
    if len(f) > 8 or not f[5]:
        g = geocode(f[-1]); x, y, a, apx = g[0], g[1], f[-1], g[2] or None
    else:
        lon, lat = TO84.transform(float(f[5]), float(f[6]))
        (x, y), a, apx = P(lat, lon), '', None if f[7] else 3
    x, y = spread(x, y)
    reg_only.append(n)
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + n, 'a': a, 'meg': ('חינוך מיוחד, ' if sp else '') + stream + ('. מוכר שאינו רשמי' if recog else ''),
         'num': sem, 'src': 'e2', 'sp': 1 if sp else None, 'approx': apx})

# daycares: Education Ministry (code 10348); the municipal booklet corrects missing addresses
M = json.load(open(os.path.join(RAW, 'meonot_all.json'), encoding='utf-8'))
MD = {n: P(la, lo) for n, a, la, lo in W['dc']}
DN = {'61465': 'מעון דקל, נשי חירות', '62794': 'מעון דרכי אליהו', '24687': 'מעון הגפן, מרכז נריה', '63032': 'מעון חמה, כיכר הבעל שם טוב', '63024': 'מעון חמה, שדרות ירושלים',
      '61432': 'מעון ויצו, מפעלי פקר', '10922': 'מעון מרכז נריה, כרמי הנדיב', '29017': 'מעון נאות הכפר', '62133': 'מעון נעמת נרקיס',
      '10886': 'מעון נתיבי עציון, מרכז נריה', '63834': 'מעון צלילי מיתר', '10210': 'קט גן חמה', '64352': 'מעון קרן אורה', '76919': 'מעון שפרה נחמה',
      '11125': 'משפחתון טוב לי'}
DA = {'10922': 'החיטה 1', '10210': 'שדרות ירושלים 34'}   # from the municipal map and booklet
DG = {'10922': 'נריה - כרמי הנדיב, נחמה', '63834': 'צלילי מיתר', '88468': 'הגן הקסום', '24687': 'נריה - כרמי הנדיב, שירלי'}   # municipal map points
dc_approx, dc_diff = [], []
for m in sorted(M, key=lambda m: m['semeL_MISGERET_IRGUNIT']):
    sem = str(m['semeL_MISGERET_IRGUNIT'])
    st = clean(m['rechoV_MISGERET'])
    a = DA.get(sem) or (FIX.get(st, st) + ' ' + str(m['mispaR_BAIT'] or '')).strip()
    g = geocode(a)
    if sem in DG:
        q = next(v for k, v in MD.items() if clean(k) == DG[sem])
        if g and not g[2]:
            dc_diff.append((sem, a, round(math.dist(q, g[:2]))))
        else:
            g = q + (0, '')
    p = {'c': 'daycare', 'n': DN.get(sem) or clean(m['sheM_MISGERET_IRGUNIT']), 'a': a, 'st': clean(m['teuR_STATUS_RISHUY']),
         'ph': phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON'])) if m.get('telephonE_MAON') else '', 'own': clean(m['sheM_BAALUT']),
         'sem': sem, 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e', 'approx': g[2] or None}
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if 'צו הפסקה' in (m.get('teuR_SHLAV_TIPUL') or ''):
        p['warn'] = 1
    if g[2]:
        dc_approx.append((p['n'], a, g[2]))
    p['x'], p['y'] = spread(g[0], g[1])
    add(p)
g = geocode('הכרמל 18')   # in the municipal booklet and in the ministry registry, not in the ministry daycare list
add({'c': 'daycare', 'n': 'משפחתון חיבוקידס', 'a': 'הכרמל 18', 'x': g[0], 'y': g[1], 'sem': '96560', 't': 'מסגרת פרטית לגיל לידה עד 3, לפי העירייה', 'src': 'g', 'approx': g[2] or None})

# tipat halav: Health Ministry. Stations of nearby towns, up to 1.5 km, are shown too (out:1, oc)
DAYS = 'אבגדהוש'
T = json.load(open(os.path.join(RAW, 'tipot_all.json'), encoding='utf-8'))
T = T if isinstance(T, list) else next(v for v in T.values() if isinstance(v, list))
for t in T:
    if not t.get('yCordinate') or not t.get('xCordinate') or t.get('close'):
        continue
    x, y = P(t['yCordinate'], t['xCordinate'])
    if inside(x, y):
        print('tipa', t['streetName'], t['buildingNum'], 'point to address', [round(math.dist((x, y), geocode(q)[:2])) for q in (t['streetName'] + ' ' + str(t['buildingNum']), 'מנחם בגין 1')])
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

# playgrounds: the municipal gardening polygons of type 'גינת משחקים', then OpenStreetMap and GovMap for the rest
clus = []   # polygons up to 45 m apart are one playground
for ty, n, rings in W['gard']:
    if ty != 'גינת משחקים':
        continue
    c = centroid([Pf(b, a) for a, b in rings[0]])
    k = next((k for k in clus if any(math.dist(c, q) < 45 for q in k['p'])), None)
    if not k:
        k = {'p': [], 'n': set()}; clus.append(k)
    k['p'].append(c)
    if n:
        k['n'].add(clean(n))
PNAME = {'קק"ל לצרכים': 'גן קק"ל לילדים עם צרכים מיוחדים', 'קקל לצרכים': 'גן קק"ל לילדים עם צרכים מיוחדים', 'כרמי הנדיב': 'גן שעשועים כרמי הנדיב', 'פרס': 'גן שעשועים שמעון פרס',
         'ורדים': 'גן שעשועים הורדים', 'השושנים': 'גן שעשועים השושנים', 'פינטו': 'גן שעשועים פינטו', 'גולן': 'גן שעשועים הגולן', 'לב הפארק': 'גן שעשועים לב הפארק',
         'המשטרה': 'גן שעשועים מול המשטרה', 'שפפים': 'גן שעשועים שפפים', 'אמנון': 'גן שעשועים אמנון'}
play_pts = []


def add_play(x, y, n, src, gap):
    if any(math.dist((x, y), q) < gap for q in play_pts):
        return
    if add({'c': 'play', 'x': round(x), 'y': round(y), 'n': n or 'גן שעשועים', 'src': src}):
        play_pts.append((x, y))


for k in clus:
    c = (sum(q[0] for q in k['p']) / len(k['p']), sum(q[1] for q in k['p']) / len(k['p']))
    nm = next((v for w, v in PNAME.items() for n in k['n'] if w in n), '')
    print('muni playground', nm, k['n'], len(k['p']))
    add_play(*c, nm, 'g', 1)
for e in POI:
    if e['k'] == 'playground':
        add_play(*e['xy'], e['n'] if re.search('[א-ת]', e['n']) else '', 'o', 50)
SPORT = [P(31.73316, 34.73965), P(31.73332, 34.73978)]   # GovMap points that are fitness equipment on the municipal sports layer
for v in GM:
    if v['n'] == 'מגרש משחקים' and P(v['lat'], v['lon']) not in SPORT:
        add_play(*P(v['lat'], v['lon']), '', 'v', 60)

# gardens: named municipal gardens and promenades, dog parks, then OpenStreetMap parks that are not next to them
g_pts = []


def add_garden(x, y, n, t, src, gap):
    if any(math.dist((x, y), q) < gap for q in g_pts):
        return
    if add({'c': 'garden', 'x': round(x), 'y': round(y), 'n': n, 't': t, 'src': src}):
        g_pts.append((x, y))


for n, la, lo in W['dogs']:
    if 'בהקמה' not in n:
        add_garden(*P(la, lo), 'גינת כלבים, ' + clean(n), 'גינת כלבים', 'g', 1)
GN = {'פארק מרכזי': 'הפארק המרכזי', 'פארק מרכזי - פינטו': 'הפארק המרכזי, אזור פינטו', 'פארק מרכזי - יקינטון': 'הפארק המרכזי, אזור יקינטון', 'טיילת כביש 3': 'טיילת כביש 3',
      'טיילת סביונים': 'טיילת הסביונים', 'טיילת המחנה': 'טיילת המחנה', 'גינת האבות': 'גינת האבות', 'טיילת רבין': 'טיילת רבין', 'לב הפארק': 'לב הפארק',
      'גינה קהילתית גובר': 'גינה קהילתית גובר', 'טיילת אבו חצירא': 'טיילת אבו חצירא', 'טיילת השוק החדשה': 'טיילת השוק', 'טיילת פינטו - סביונים': 'טיילת פינטו והסביונים'}
GG = collections.defaultdict(list)
for ty, n, rings in W['gard']:
    n = re.sub(r'\s+', ' ', clean(n))
    if n in GN:
        r = [Pf(b, a) for a, b in rings[0]]
        A2 = abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(r, r[1:] + r[:1]))) / 2
        GG[n].append((centroid(r), A2))
for n, v in GG.items():   # the polygon nearest to the weighted centre, so that the point is on the ground of the garden
    s = sum(w for _, w in v)
    c = (sum(p[0] * w for p, w in v) / s, sum(p[1] * w for p, w in v) / s)
    p = min((p for p, _ in v), key=lambda p: math.dist(p, c))
    add_garden(*p, GN[n], 'טיילת' if n.startswith('טיילת') else 'גינה קהילתית' if 'קהילתית' in n else 'פארק' if 'ארק' in n else 'גינה ציבורית', 'g', 1)
raw_g = [(t, ctr(e)) for e in POI_EL for t in [e.get('tags') or {}] if t.get('leisure') in ('park', 'garden', 'dog_park') and ctr(e)]
for t, (x, y) in sorted(raw_g, key=lambda q: not q[0].get('name')):
    nm = clean(t.get('name:he') or t.get('name'))
    if t['leisure'] == 'garden' and not nm:
        continue
    dog = t['leisure'] == 'dog_park'
    nm = nm if re.search('[א-ת]', nm) and nm != 'גן שעשועים' else 'גינת כלבים' if dog else 'גינה ציבורית'
    add_garden(x, y, nm, 'גינת כלבים' if dog else 'פארק' if nm.startswith('פארק') else 'גינה ציבורית', 'o', 40)
for v in GM:
    if v['n'] == 'גן ציבורי':
        add_garden(*P(v['lat'], v['lon']), 'גינה ציבורית', 'גינה ציבורית', 'v', 60)

# community: the municipal pages; the point of the clubs is GovMap's
def gmp(n):
    return P(*next((v['lat'], v['lon']) for v in GM if v['n'] == n))


for n, a, ph, t, h, src, xy in [
        ('מתנ"ס קריית מלאכי', 'שדרות בן גוריון 38', '08-8581335', 'מתנ"ס: חוגים, אולם מופעים והצגות ילדים', 'א׳-ה׳ 08:00-18:30', 'g', None),
        ('הספרייה העירונית', 'שדרות בן גוריון 38', '08-8581331', 'ספרייה, עם הצגות ופעילות לילדים', '', 'g', None),
        ('מועדון פיס לילד ולמשפחה', '', '', 'מועדון קהילתי', '', 'v', gmp('מועדון פיס לילד ולמשפחה')),
        ('מרכז קהילתי מקום בלב נריה', '', '', 'מרכז קהילתי', '', 'v', gmp('מרכז קהילתי - מקום בלב נריה')),
        ('מרכז קהילתי תורני, מרכז נריה', '', '', 'מרכז קהילתי', '', 'v', gmp('מרכז קהילתי - תורני מרכז נריה'))]:
    g = xy or geocode(a)
    if not xy:
        print('comm', n, g)
    x, y = spread(g[0], g[1])
    add({'c': 'comm', 'x': x, 'y': y, 'n': n, 'a': a, 'ph': ph, 't': t, 'h': h, 'src': src, 'approx': None if xy else g[2] or None})

# shelters: the municipal list, at the municipal map point with the same address
SM = [(clean(a), P(la, lo)) for a, la, lo in W['shel']]
used, sh_how = set(), collections.Counter()
for line in open(os.path.join(RAW, 'shelters.tsv'), encoding='utf-8'):
    line = line.rstrip('\n')
    if not line or line.startswith('#'):
        continue
    num, a, up, bad = line.split('|')
    c = [i for i, (b, q) in enumerate(SM) if b == a and i not in used]
    if num == '4':   # the list repeats number 1's address; the map has a second one nearby, at 29
        c = [i for i, (b, q) in enumerate(SM) if b == 'לוי אשכול 29']
    g = geocode(a.split('/')[0].replace('עמל - ', ''))
    if c:
        used.add(c[0]); (x, y), apx = SM[c[0]][1], None
        if g and not g[2] and math.dist(g[:2], (x, y)) > 120:
            print('shelter: map point far from its address', num, a, round(math.dist(g[:2], (x, y))))
    else:
        x, y, apx = g[0], g[1], g[2] or None
        print('shelter by address', num, a, g)
    sh_how['map' if c else 'address', apx] += 1
    add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מקלט ' + num + (', לא שמיש' if bad else ''), 'a': a.replace('סאן דיאגו', 'סאן דייגו').replace('עמל - חרושת 8', 'העמל, פינת החרושת 8'),
         'lv': 'מעל הקרקע' if up else 'תת קרקעי', 't': 'לא שמיש, לפי רשימת העירייה' if bad else 'מקלט ציבורי', 'src': 'g', 'approx': apx})
print('map shelters that the list does not have:', [b for i, (b, q) in enumerate(SM) if i not in used])
BIN = []


def add_bin(x, y, a, apx=None):
    if any(math.dist((x, y), q) < 32 for q in BIN):
        return print('bin repeated, skipped', a)
    BIN.append((x, y))
    add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מיגונית', 'a': a, 't': 'מיגונית, לפי העירייה', 'src': 'g', 'approx': apx})


BA = [('ליד משפחת.*', ''), (r'\(ליד מכולת.*?\)', ''), (r'\(מיגונית פעמון\)', ''), (r'\(\d\)', ''), ("^רח' ", ''), ('^רח ', ''), ("^שד' ", 'שדרות '), ('זבוטינסקי', "ז'בוטינסקי"),
      ('הרמב"מ', 'הרמב"ם'), ("ליד בית מס' ", ''), ("מול בית מס' ", ''), ("מס' ", ''), ('איצטדיון', 'האצטדיון'), (r'^גן עתידי ליד חצב.*', 'ליד גן חצב'), (r'\s*\((.*?)\)', r', \1')]
for a, la, lo in sorted(W['mig'], key=lambda t: -len(t[0])):
    a = clean(a)
    for r, b in BA:
        a = re.sub(r, b, a).strip(' ,')
    add_bin(*P(la, lo), a)
for a in ('סאן דייגו 24', 'שדרות בן גוריון 74', 'יוסף בורג'):   # on the municipal list only
    g = geocode(a)
    add_bin(g[0], g[1], a + {'סאן דייגו 24': ', בחנייה', 'שדרות בן גוריון 74': ', ליד הגן הנגיש', 'יוסף בורג': ', מול בית מורשת קהילת אתיופיה'}[a], g[2] or None)

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('gans', sum(1 for p in pts if p['c'] == 'gan'), dict(gan_how), 'approx', gan_approx)
print('GovMap point far from the address', gan_far)
print('daycares approx', dc_approx, 'map vs address', dc_diff)
print('tipa', [(p['n'], p['a'], p.get('oc'), p['hood'] if 'hood' in p else '') for p in pts if p['c'] == 'tipa'])
print('shelters', dict(sh_how))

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
