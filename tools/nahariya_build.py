"""Build the Nahariya data and walk blocks from raw sources.
Usage: python3 tools/nahariya_build.py RAW_DIR OUT_DIR   (needs pyproj)
Sources, collected on 1.1.2027:
- ags_*.json: public layers of the municipal ArcGIS Online map (services-eu1.arcgis.com/zvR5BCrANP2zVRTW), reachable from the cloud:
  house numbers, neighbourhoods, boundary (2023), kindergartens (2025, only for the position), shelters by number, named parks.
  The kindergarten layer also holds names and private phones of staff. They were not downloaded and must not be added.
- ganim.tsv (the kindergarten pages, by area), shelters.tsv (/913/), migun.tsv (/1001/), gl.txt (public gardens with play equipment):
  the municipal site www.nahariya.muni.il, which is closed to the cloud and was read in a browser.
- reg.json: Education Ministry registry (data.gov.il, code 9100). meonot.json (daycares, code 91009), tipot_all.json (Health Ministry).
- govmap.json: GovMap address search. hw.json, gr.json: OpenStreetMap (Overpass), bbox 32.96,35.06,33.05,35.14.
Writes data.json and walk.json to OUT_DIR."""

import json, math, sys, re, collections, os, difflib
from pyproj import Transformer

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 33.0080, 35.0980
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


TO84 = Transformer.from_crs(2039, 4326, always_xy=True)
ITM = lambda x, y: P(*TO84.transform(float(x), float(y))[::-1])
ags = lambda n: json.load(open(os.path.join(RAW, 'ags_%s.json' % n), encoding='utf-8'))

# ---------- boundary: the municipal jurisdiction, without the small detached areas in the east where nobody lives ----------
BR = [[Pf(q[1], q[0]) for q in r[:-1]] for f in ags('border') for r in f['geometry']['rings'] if max(q[0] for q in r) < 35.13]
BR.sort(key=len, reverse=True)
inside = lambda x, y: sum(pip(x, y, r) for r in BR) % 2 == 1
bx = [p[0] for r in BR for p in r]; by = [p[1] for r in BR for p in r]
BB = (min(bx) - 1300, min(by) - 1300, max(bx) + 1300, max(by) + 1300)
inbb = lambda x, y: BB[0] <= x <= BB[2] and BB[1] <= y <= BB[3]


def dist_to_boundary(x, y):
    best = 1e18
    for (x1, y1), (x2, y2) in ((a, b) for r in BR for a, b in zip(r, r[1:] + r[:1])):
        vx, vy = x2 - x1, y2 - y1
        l2 = vx * vx + vy * vy or 1
        t = max(0, min(1, ((x - x1) * vx + (y - y1) * vy) / l2))
        best = min(best, math.hypot(x - x1 - t * vx, y - y1 - t * vy))
    return best


boundary = [enc(dp(r + [r[0]], 1.0)[:-1]) for r in BR]

def rows(name):
    return [l.rstrip('\n').split('|') for l in open(os.path.join(RAW, name), encoding='utf-8') if l.strip() and l[0] != '#']


# ---------- sources ----------
REGI = {str(r['SEMEL_MOSAD']): r for r in json.load(open(os.path.join(RAW, 'reg.json'), encoding='utf-8'))}
GM = list(json.load(open(os.path.join(RAW, 'govmap.json'), encoding='utf-8')).values())
for v in GM:
    v['n'] = re.sub(r'\s*(נהרייה|נהריה)\s*$', '', clean(v['t'])).strip()
POI_EL = ov('gr.json')

def ctr(e):
    if 'lat' in e:
        return P(e['lat'], e['lon'])
    if e.get('geometry'):
        r = [P(p['lat'], p['lon']) for p in e['geometry']]
        return tuple(round(q) for q in (centroid(r[:-1]) if r[0] == r[-1] and len(r) > 3 else r[0]))
    b = e.get('bounds')
    return P((b['minlat'] + b['maxlat']) / 2, (b['minlon'] + b['maxlon']) / 2) if b else None


def centroid(r):
    a = cx = cy = 0
    for (x1, y1), (x2, y2) in zip(r, r[1:] + r[:1]):
        w = x1 * y2 - x2 * y1
        a += w; cx += (x1 + x2) * w; cy += (y1 + y2) * w
    return (cx / (3 * a), cy / (3 * a)) if abs(a) > 1e-6 else r[0]


# ---------- neighbourhoods: municipal polygons ----------
HOOD = {'עיר צפון': 'צפון העיר', 'עיר דרום': 'דרום העיר', 'אריק שרון': 'אריאל שרון', 'נהריה ירוקה': 'נהריה הירוקה', 'סם בוימל': 'בוימל-אכזיב', 'עין שרה - מנחם בגין': 'עין שרה ומנחם בגין'}
HP, hoods = [], []
for f in sorted(ags('skhunot'), key=lambda f: len(f['geometry']['rings'][0])):
    n = clean(f['attributes']['name'])
    r = max(([Pf(q[1], q[0]) for q in r] for r in f['geometry']['rings']), key=len)
    HP.append((HOOD.get(n, n), r))
    x, y = centroid(r[:-1])
    if not pip(x, y, r):
        x, y = min(r, key=lambda q: math.dist(q, (x, y)))
    hoods.append([HOOD.get(n, n), round(x), round(y)])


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


# ---------- address index: GovMap house numbers ----------
def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)

# one spelling for each street. GovMap repeats each house under several spellings of its street: spellings whose houses
# stand on the same points are one street
BY = collections.defaultdict(dict)
for v in GM:
    m = re.match(r'^(.*?)\s+(\d+)\s*([א-ת]?)$', v['n']) if v['k'] == 'address' else None
    if m and re.search('[א-ת]{2}', m.group(1)):
        x, y = P(v['lat'], v['lon'])
        if inside(x, y) or dist_to_boundary(x, y) < 60:
            BY[m.group(1)].setdefault(m.group(2) + m.group(3), (x, y))
RENAME = {'נהריה': '', 'מלון תפוז': '', "שד' ששת הימים": 'שדרות ששת הימים', 'סמ ביל"ו': 'סמטת ביל"ו', 'שדרת שז"ר': 'שדרות שז"ר', 'יעקב אביר': 'אביר יעקב', 'בר-יהודה': 'דרך בר יהודה', 'הסיתונית': 'הסתוונית',
          'דוד בן-גאון': 'דוד בן גאון', 'שדרות בן-צבי': 'שדרות בן צבי', 'איריס': 'האיריס', 'שקד': 'השקד', 'שפרינצק': "שפרינצק", 'מקס שטינמץ': 'שטיינמץ', 'גרינבוים': 'גרינבאום', 'דרך שלמה': '', 'אנילביץ': "אנילביץ'"}
AG = collections.defaultdict(dict)
for f in ags('addr'):
    a = f['attributes']
    n = RENAME.get(clean(a['street_name']), clean(a['street_name'])).replace('\u05f4', '"')
    h = clean(a['building_number']).replace(' ', '')
    if n and re.fullmatch(r'\d+[א-ת]?', h) and a['lat']:
        x, y = P(a['lat'], a['long'])
        if inside(x, y) or dist_to_boundary(x, y) < 60:
            AG[n].setdefault(h, (x, y))
CANON = set(AG)
FIX = {**{k: v for k, v in RENAME.items() if v}, 'העליה': 'העלייה', 'הגעתון': 'שדרות הגעתון', 'געתון': 'שדרות הגעתון', 'אשכול': 'שדרות אשכול', 'לוי אשכול': 'שדרות אשכול', 'בן צבי': 'שדרות בן צבי', 'שזר': 'שדרות שז"ר', 'שז"ר': 'שדרות שז"ר',
       'זלמן שז"ר': 'שדרות שז"ר', 'זלמן שזר': 'שדרות שז"ר', 'שדרות זלמן שז"ר': 'שדרות שז"ר', 'העצמאות': 'דרך העצמאות', 'יחיעם': 'דרך יחיעם', 'השיירה': 'דרך השיירה', 'סטרומה': 'דרך סטרומה', 'סולד': 'סאלד', 'וייצמן': 'ויצמן',
       'הזיתים': 'הזיתים', 'דרך הזיתים': 'הזיתים', 'עקיבא': 'רבי עקיבא', 'בן גאון': 'דוד בן גאון', 'אביר יעקוב': 'אביר יעקב', 'ק. גלויות': 'קיבוץ גלויות', 'קיבוץ': 'קיבוץ גלויות', 'שטיינמיץ': 'שטיינמץ', 'גריבאום': 'גרינבאום',
       'ורה': 'שדרות ורה', 'ורה ויזמן': 'שדרות ורה', 'ורד': 'הוורד', 'הורד': 'הוורד', 'איסי-לה-מולינו': 'איסי לה מולינו', 'איסי לה מולנו': 'איסי לה מולינו', 'המיסדים': 'המייסדים', 'המיסדיים': 'המייסדים', 'אפריים שריר': 'אפרים שריר',
       'שי עגנון': 'עגנון', 'ש"י עגנון': 'עגנון', 'דוד המלך': 'המלך דוד', 'מלחמת יוה"כ': 'מלחמת יום הכיפורים', 'יום הכיפורים': 'מלחמת יום הכיפורים', 'אלרוזורוב': 'ארלוזורוב', 'אלרוזרוב': 'ארלוזורוב', 'ארלזורוב': 'ארלוזורוב',
       'הגדוד העיברי': 'הגדוד העברי', 'יהודה המרדכי': 'יהודה המכבי', 'טרמפלדור': 'טרומפלדור', 'לאו בק': 'ליאו בק', 'בורכוב': 'בורוכוב', 'קרן קיימת לישראל': 'קק"ל', 'שביל יהונתן': 'שביל יונתן', 'רמבם': 'רמב"ם', 'דוד רמז': 'רמז',
       'שאשא': "פרופ' שאול שאשא", "פרופ' שאשא": "פרופ' שאול שאשא", 'מעגן': 'המעגן', 'יצחק שמיר': '', 'וויסבורג': 'וייסבורג', 'שטריכמן': 'שטריכמן', 'עזריאל רייצ\'ק': "רייצ'יק", 'לבון': 'פנחס לבון', 'משה סנה': 'משה סנה', 'סירקין': 'נחמן סירקין',
       'דבורנית': 'הדבורנית', 'יוסף לוי2': 'יוסף לוי', 'לוי יוסף': 'יוסף לוי', "ז'בוטנסקי": "ז'בוטינסקי", 'ההגנה44': 'ההגנה', 'רוטברג מאיר': 'מאיר רוטברג', 'החלוץ30': 'החלוץ', 'בר יהודה': 'דרך בר יהודה', 'אל"י כהן': 'אלי כהן', 'תרומה': '', 'ימבור': 'יוסף ימבור', 'הס': 'משה הס', 'שריר': 'אפרים שריר', 'נחניאלי': 'נחליאלי', 'יקינטון': 'יקינתון'}
FIX = {k: v for k, v in FIX.items() if v and k != v}
for n in AG:
    for h, q in AG[n].items():
        BY[n].setdefault(h, q)
for a in sorted(BY, key=lambda a: a not in CANON):
    if a in CANON or a in FIX:
        continue
    best = (0, '')
    for c in BY:
        t = FIX.get(c, c)
        if t not in CANON or c == a:
            continue
        com = [h for h in BY[a] if h in BY[c]]
        s = sum(1 for h in com if math.dist(BY[a][h], BY[c][h]) < 12)
        if s and s >= .5 * len(com):
            best = max(best, (s, t))
    if best[0]:
        FIX[a] = best[1]
    else:
        print('street spelling on its own:', a, len(BY[a]))


def wnorm(w):
    w = w.replace('"', '').replace("'", '').replace('וו', 'ו').replace('יי', 'י')
    return w[1:] if len(w) > 3 and w[0] == 'ה' else w


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'הרב', 'דרך', 'משעול', 'כיכר', 'שדרת'}


def key(s):
    ws = [w for w in re.split(r'[\s\-]+', clean(s).replace('״', '"').replace('׳', "'")) if w]
    return ' '.join(sorted(wnorm(w) for w in ws if w.replace("'", '') not in STOP)) or s


addr = collections.defaultdict(dict)
streets = {}
for a, v in sorted(BY.items(), key=lambda t: t[0] not in CANON):
    for h, q in v.items():
        addr[FIX.get(a, a)].setdefault(h, q)
for e in O['hw']:
    nm = clean(e['tg'].get('name:he') or e['tg'].get('name'))
    nm = FIX.get(nm, nm)
    if not nm or not re.search('[א-ת]', nm) or re.search('^(כביש|כיכר|שביל|טיילת|ואדי|דרך גבעת|דרך חיץ|מערת|ירידה)', nm) or nm in addr or nm in streets or len(e['g']) < 2 or key(nm) in {key(k) for k in addr}:
        continue
    q = [Pf(a, b) for a, b in e['g']]
    x, y = q[len(q) // 2]
    if inside(x, y):
        streets[nm] = [round(x), round(y)]
AK = [key(k) for k in addr]
drop = [k for k in streets if difflib.get_close_matches(key(k), AK, n=1, cutoff=0.86)]
print('street spellings dropped:', drop, 'kept:', [k for k in streets if k not in drop])
drop += ['יצחק גרינבוים', 'מקס שטיינמץ', 'שדרות הנשיא בן צבי', 'שדרות קיי', 'שדרות ורדה וויצמן', 'נחום סוקולוב', 'ח.מ שפירא', 'יהונתן', 'השונית', 'הס', 'ימבור', 'נחניאלי', 'הרב נמירובר', 'חביבה רייך', 'יקינטון', 'הטיילת', 'עדעד', 'הימייה']   # other spellings of streets that are in the index, and places that are not streets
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
    if not p.get('out'):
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


STREAM = lambda r: r['TEUR_PIKOH1'] + ('. מוכר שאינו רשמי' if 'מוכר' in r['TEUR_MAMAD'] else '')

def inter(a, b):
    """Meeting point of two streets in OpenStreetMap, or None."""
    def pts_of(n):
        st = FIX.get(split_addr(n)[0], split_addr(n)[0]); k = key(st)
        return [Pf(*q) for e in O['hw'] for nm in [clean(e['tg'].get('name:he') or e['tg'].get('name'))] if nm and key(FIX.get(nm, nm)) == k for q in e['g']]
    A, B = pts_of(a), pts_of(b)
    d, p = min(((math.dist(u, v), u) for u in A for v in B), default=(1e9, None))
    return (round(p[0]), round(p[1])) if d < 25 else None


# kindergartens: the municipal list. The point is the exact house number. Without one: the exact point that the ministry has for
# the same address, when it is near the closest house. Records of the ministry are sometimes of an older place, up to 2 km away
ALIAS = {'פעמונית': '197210', 'קנרית': '268045', 'השלום': '409953', 'רימון': '500371', 'האור': '574707'}
NOT_NOTE = {'', 'ממלכתי', 'ממלכתי דתי', 'חינוך מיוחד'}
GL, LISTED, far = [], set(), []
for n, stage, kind, ph, a, area in rows('ganim.tsv'):
    k = re.sub(r"[\"'״ -]", '', n)
    sem = ALIAS.get(n) or next((s for s, r in REGI.items() if r['TEUR_TAT_SUG_MISGERET'] == 'גן ילדים' and re.sub(r"[\"'״ -]", '', re.sub('^(גן |טיפולי |מיוחד )+', '', clean(r['SHEM_MOSAD']))) == k), None)
    LISTED.add(sem)
    a = re.sub(r'\s*נהריה$', '', a); st, hn = split_addr(a)
    g = geocode(a)
    st = g[3] if g else FIX.get(st, st)
    r = REGI.get(sem)
    GL.append([n, stage, kind.replace('ממלכתי-דתי', 'ממלכתי דתי'), phone(ph), (st + ' ' + hn).strip(), area, sem, r, g])
AT = {'הר תבור 9': '814525', "פרופ' שאול שאשא 2": '775908', 'השקד 24': '815142'}
best = {}
for n, stage, kind, ph, a, area, sem, r, g in GL:
    if g and not g[2]:
        best[a] = (g[0], g[1], 0)
    elif a in AT:
        best[a] = ITM(REGI[AT[a]]['X'], REGI[AT[a]]['Y']) + (0,)
    elif r and g and 'גבוהה' in r['RAMAT_DIYUK_MIKUM']:
        q = ITM(r['X'], r['Y'])
        if math.dist(q, g[:2]) < 130 and (a not in best or best[a][2] or math.dist(q, g[:2]) < best[a][3]):
            best[a] = q + (0, math.dist(q, g[:2]))
    best.setdefault(a, (g[0], g[1], g[2], 1e9) if g else None)
for n, stage, kind, ph, a, area, sem, r, g in GL:
    b = best[a]
    if b[2]:
        print('kindergarten by a nearby house:', n, a, b)
    if r and math.dist(ITM(r['X'], r['Y']), b[:2]) > 150:
        far.append((n, a, round(math.dist(ITM(r['X'], r['Y']), b[:2]))))
    sp = 'מיוחד' in stage + kind or kind in ('תקשורת', 'עיכוב התפתחותי', 'שפתי התפתחותי')
    if r and sp != (r['TEUR_SUG_CHINUCH'] == 'מיוחד'):
        print('special education differs:', n, stage, kind, r['TEUR_SUG_CHINUCH']); sp = True
    reg = STREAM(r) if r else ''
    stream = kind if kind in ('ממלכתי', 'ממלכתי דתי') and not sp else reg or 'ממלכתי'
    if 'ממ"ד' in stage:
        stream = 'ממלכתי דתי'
    if not r:
        print('no registry record:', n, a, kind)
    elif stream.split('.')[0] != reg.split('.')[0]:
        print('stream: municipality', stream, 'registry', reg, n)
    note = {'תקשורת': 'גן תקשורת', 'עיכוב התפתחותי': 'גן לעיכוב התפתחותי', 'שפתי התפתחותי': 'גן שפתי התפתחותי', 'תורני': 'תורני', 'ממלכתי תורני': 'תורני'}.get(kind, 'גן תקשורת' if 'תקשורת' in stage else 'לבנים' if 'בנים' in stage else '')
    age = '' if sp else '3,4' if 'טרום' in stage else '5' if 'חובה' in stage else '3,4,5' if 'רב גילאי' in stage else ''
    x, y = spread(*b[:2])
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + {'קנרית': 'כנרית', 'חבד הגאולה': 'חב"ד הגאולה'}.get(n, n), 'a': a, 'ph': ph, 'num': sem, 'src': 'g', 'sp': 1 if sp else None, 'age': age, 'approx': b[2] or None,
         'meg': ('חינוך מיוחד, ' if sp else '') + stream + ('. ' + note if note else '')})
for sem, r in sorted(REGI.items()):
    if r['TEUR_TAT_SUG_MISGERET'] == 'גן ילדים' and sem not in LISTED:
        x, y = spread(*ITM(r['X'], r['Y']))
        sp = r['TEUR_SUG_CHINUCH'] == 'מיוחד'
        n = {'268037': 'שלדג', '785477': 'מג"י', '729913': 'מפרשים', '797084': 'מפרשים', '548206': 'מעלות מאיר 1', '548214': 'מעלות מאיר 2'}.get(sem) or re.sub('^גן ', '', clean(r['SHEM_MOSAD']))
        add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + n, 'num': sem, 'src': 'e2', 'sp': 1 if sp else None, 'meg': ('חינוך מיוחד, ' if sp else '') + STREAM(r) + '. לא ברשימת הגנים שבאתר העירייה',
             'approx': None if 'גבוהה' in r['RAMAT_DIYUK_MIKUM'] else 3})
print('kindergartens far from the ministry point', far)

# daycares: Education Ministry (code 91009)
DN = {'51375': 'אמונה נהריה', '55129': 'נעמת נהריה הירוקה, יקינטון', '69161': 'נעמת פעמונית', '51136': 'ויצו קיבוץ גלויות', '54304': 'ויצו שקד', '54023': 'נאות מרגלית, יבנה', '10445': 'נאות מרגלית, אריאל שרון',
      '25460': 'נאות מרגלית, יוסף שהרי', '55269': 'נאות מרגלית, שורשים', '12250': 'האקדמיה לקטני קטנים, הסייפן', '11697': 'האקדמיה לקטני קטנים, דרך השלום'}
dc_far = []
for m in sorted(json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8')), key=lambda m: str(m['semeL_MISGERET_IRGUNIT'])):
    if m['codE_YISHUV_MISGERET'] != 91009:
        continue
    sem = str(m['semeL_MISGERET_IRGUNIT'])
    st, hn = clean(m['rechoV_MISGERET']), clean(m['mispaR_BAIT'])
    st = {'הסיפן': 'הסייפן', 'שד אשכול': 'שדרות אשכול'}.get(st, st)
    g = geocode(st + ' ' + hn)
    r = REGI.get(sem)
    q = ITM(r['X'], r['Y']) if r else None
    a = ((g[3] if g else st) + ' ' + hn).strip()
    apx = g[2] if g else 3
    if g and q and math.dist(q, g[:2]) > 120:
        dc_far.append((clean(m['sheM_MISGERET_IRGUNIT']), a, apx, round(math.dist(q, g[:2]))))
    if (not g or g[2]) and q and (not g or math.dist(q, g[:2]) < 700):
        g = q; apx = 0 if 'גבוהה' in r['RAMAT_DIYUK_MIKUM'] else 3
    if not g:
        print('NO POINT', clean(m['sheM_MISGERET_IRGUNIT']), a); continue
    if apx:
        print('daycare approx', clean(m['sheM_MISGERET_IRGUNIT']), a, apx)
    x, y = spread(round(g[0]), round(g[1]))
    add({'c': 'daycare', 'x': x, 'y': y, 'n': DN.get(sem) or clean(m['sheM_MISGERET_IRGUNIT']), 'a': a, 'sem': sem, 'src': 'e', 'approx': apx or None, 't': 'מעון יום בפיקוח משרד החינוך',
         'st': clean(m['teuR_STATUS_RISHUY']), 'own': clean(m['sheM_BAALUT']), 'ph': phone(str(m.get('kidomeT_TELEPHONE') or '') + str(m['telephonE_MAON'] or '')),
         'rec': 1 if m.get('semeL_MAON_KLKALA_MEHASAVA') else None, 'warn': 1 if 'צו הפסקה' in (m.get('teuR_SHLAV_TIPUL') or '') else None})
print('registry point far from the daycare address', dc_far)
print('registry daycares not in the ministry list', [(s, clean(r['SHEM_MOSAD'])) for s, r in REGI.items() if r['TEUR_TAT_SUG_MISGERET'] != 'גן ילדים' and not any(p.get('sem') == s for p in pts)])

# tipat halav: Health Ministry
DAYS = 'אבגדהוש'
for t in json.load(open(os.path.join(RAW, 'tipot_all.json'), encoding='utf-8')):
    town = t['cityName'] == 'נהריה'
    ad = (clean(t.get('streetName')).strip(' ,') + ' ' + clean(t.get('buildingNum'))).strip()
    if town:
        g = geocode(ad); print('tipa', ad, g, P(t['yCordinate'], t['xCordinate']))
        x, y = g[:2]
    else:
        x, y = P(t['yCordinate'], t['xCordinate'])
        if dist_to_boundary(x, y) > 1500:
            continue
    hrs = []
    for o in t.get('openingTimes') or []:
        iv = ', '.join(w['intervalOfTime'] for w in o.get('workingHours') or [] if w.get('intervalOfTime'))
        if iv and 1 <= o['dayNumber'] <= 7:
            hrs.append(DAYS[o['dayNumber'] - 1] + ' ' + iv)
    p = {'c': 'tipa', 'x': round(x), 'y': round(y), 'n': clean(t['stationName']), 'a': ad, 'own': clean(t['ownerShip']), 'ph': clean(t.get('phone1')), 'st': clean(t.get('status')), 'h': ' | '.join(hrs), 'src': 'm'}
    if not town:
        p['out'] = 1; p['oc'] = clean(t['cityName'])
        if 'סגורה' in p['st']:
            p.pop('h')
    add(p)

# playgrounds: OpenStreetMap, GovMap, and the municipal list of public gardens with a checked playground, which gives names and access
play_pts, g_pts = [], []


def add_place(c, lst, x, y, n, t, src, gap, **kw):
    if any(math.dist((x, y), q) < gap for q in lst):
        return
    if add({'c': c, 'x': round(x), 'y': round(y), 'n': n, 't': t, 'src': src, **kw}):
        lst.append((x, y))


heb = lambda n: n if re.search('[א-ת]', n) else ''
G = [(t, clean(t.get('name:he') or t.get('name')), ctr(e), e) for e in POI_EL for t in [e.get('tags') or {}] if ctr(e)]
G.sort(key=lambda q: not q[1])
for t, n, (x, y), e in G:
    if t.get('leisure') == 'playground':
        add_place('play', play_pts, x, y, heb(n) or 'גן שעשועים', '', 'o', 12)
for v in GM:
    if v['k'] == 'poi' and v['n'] == 'מגרש משחקים':
        add_place('play', play_pts, *P(v['lat'], v['lon']), 'גן שעשועים', '', 'v', 60)
named, lost = 0, []
T = [c.strip() for c in open(os.path.join(RAW, 'gl.txt'), encoding='utf-8').read().split('|')]
ML = []
for i, c in enumerate(T):
    if re.fullmatch(r'\d{1,2}', c) and i + 6 < len(T) and re.search('ציבורי|פארק', T[i + 1]) and T[i + 5] == 'קיים':
        ML.append((T[i + 1].replace('”', '"'), T[i + 2].replace('’', "'").replace('”', '"'), T[i + 6] == 'מונגש'))
print('municipal playgrounds', len(ML))
for n, a, acc in ML:
    n = 'גן ' + n if n.startswith('ציבורי') else n
    a = re.sub(r"^רח(וב|')\s*", '', a)
    opp = 'מול' in a
    a2 = re.sub(r'\s*מול\s*', ' ', a).strip()
    g = geocode(a2) if re.search(r'\d', a2) else None
    if g and g[2] == 3:
        g = None
    if not g:
        lost.append((n, a)); continue
    a2 = ('מול ' if opp else '') + g[3] + ' ' + re.search(r'\d+', a2).group(0)
    near = sorted((math.dist((p['x'], p['y']), g[:2]), i) for i, p in enumerate(pts) if p['c'] == 'play' and p['n'] == 'גן שעשועים')
    n2 = n.replace('גן ציבורי גן', 'גן').replace('גן ציבורי פארק', 'פארק').replace('גן ציבורי קיבוץ גלוית', 'גן ציבורי קיבוץ גלויות').replace('שטיינמיץ', 'שטיינמץ').replace('גרינבוים', 'גרינבאום').replace('דרך הזיתים', 'הזיתים').replace('גן ציבורי הגנה', 'גן ציבורי ההגנה, ליד מגרש הכדורסל').replace('העליה', 'העלייה')
    if near and near[0][0] < 90:
        p = pts[near[0][1]]; named += 1
        p.update({'n': n2, 'a': a2, 'src': 'g'})
    else:
        p = add({'c': 'play', 'x': round(g[0]), 'y': round(g[1]), 'n': n2, 'a': a2, 'src': 'g', 'approx': 2 if g[2] or opp else None})
        play_pts.append(g[:2])
    if acc and p:
        p['acc'] = 1
print('playgrounds named by the municipality', named, 'without a house number', lost)

# gardens: named parks of the municipal gardening survey (one point each, at the piece nearest the centre), then OpenStreetMap and GovMap
GN = {'גן נחמיה + גלעד אוסישקין – הגבורה והזכרון': 'גן נחמיה וגלעד אוסישקין', 'אלי כהן- מסריק פארק צפון': 'פארק אלי כהן ומסריק', 'גן בוטני': 'הגן הבוטני והזואולוגי', 'פארק יוספטל – קופ"ח': 'פארק יוספטל', 'פארק ששת הימים / ליבנה': 'פארק ששת הימים',
      'פארק הגלגיליות – המשפחה': 'פארק הגלגיליות', 'טיילת שפרינצק  - פארק בן גוריון': 'טיילת שפרינצק ופארק בן גוריון', 'טיילת העלייה – ז\'בוטינסקי לים': "טיילת העלייה, מז'בוטינסקי לים", 'טיילת מובל סער - כביש 4 עד הים': 'טיילת מובל סער, מכביש 4 עד הים',
      "פארק סילבר – ניו ג'רסי": 'פארק סילבר', 'פארק אריק שרון': 'פארק אריאל שרון', 'פארק מיכה רייסר (פארק רמז)': 'פארק מיכה רייסר (פארק רמז)', 'אמפי געתון': '', 'כיכר אקולוגית/המזרקה': '', 'חוף גלי גליל – קאנטרי': '', 'פארק יבנה/הגדוד': 'פארק יבנה'}
PK = collections.defaultdict(list)
for f in ags('gardens2'):
    b = f['attributes']
    n = clean(b['public_Ins']); ty = clean(b['public_typ'])
    if 'הניצחון' in ty:
        n = 'פארק הניצחון'
    elif ty not in ('', 'פארק') or not n:
        continue
    n = {re.sub(r'\s+', ' ', k): v for k, v in GN.items()}.get(n, n)
    if re.match('פארק|גן |הגן|גינת|טיילת|חורשת', n) and b['X']:
        PK[n].append((*ITM(b['X'], b['Y']), b['SHAPE_Area']))
for n, v in PK.items():
    w = sum(q[2] for q in v)
    c = (sum(q[0] * q[2] for q in v) / w, sum(q[1] * q[2] for q in v) / w)
    x, y, _ = min(v, key=lambda q: math.dist(q[:2], c))
    ty = 'טיילת' if n.startswith('טיילת') else 'פארק' if n.startswith('פארק') else 'גינה ציבורית'
    far_out = max(math.dist(q[:2], c) for q in v)
    print('park', n, x, y, 'pieces', len(v), 'reach', round(far_out))
    kw = {'a': 'דוד בן גאון 8', 'ph': '04-6402338'} if n.startswith('הגן הבוטני') else {}   # municipal site
    add_place('garden', g_pts, x, y, n, ty, 'g', 0, **kw)
pk_all = [(q[0], q[1]) for v in PK.values() for q in v]
for t, n, (x, y), e in G:
    if t.get('leisure') in ('park', 'garden', 'dog_park') and (heb(n) or t['leisure'] != 'garden'):
        dog = t['leisure'] == 'dog_park'
        if heb(n) and any(p['n'] == n or n == 'הגן הבוטני' for p in pts if p['c'] == 'garden'):
            continue
        ring = [Pf(q['lat'], q['lon']) for q in e.get('geometry') or []]
        if not dog and not heb(n) and (any(math.dist(q, (x, y)) < 40 for q in pk_all) or len(ring) > 3 and any(pip(*q, ring) for q in pk_all)):
            continue   # part of a named park
        add_place('garden', g_pts, x, y, heb(n) or ('גינת כלבים' if dog else 'גינה ציבורית'), 'גינת כלבים' if dog else 'פארק' if n.startswith('פארק') else 'גינה ציבורית', 'o', 40)
for v in GM:
    if v['k'] == 'poi' and re.match('גן ציבורי|פארק כלבים', v['n']):
        q = P(v['lat'], v['lon'])
        dog = 'כלבים' in v['n']
        if any(math.dist(q, r) < 40 for r in pk_all):
            continue
        add_place('garden', g_pts, *q, 'גינת כלבים' if dog else 'גינה ציבורית', 'גינת כלבים' if dog else 'גינה ציבורית', 'v', 40)

# community: the municipal site, the community centres site and GovMap points
GP = lambda lat, lon: P(lat, lon) + (0, '')
MKN = 'https://www.mkn.org.il/'
for n, a, ph, t, h, web, g in [
        ('המרכז לגיל הרך', 'דרך השלום 10', '04-9879345', 'מרכז עירוני לגיל הרך: סדנאות והרצאות להורים, ליווי בהיריון ובחופשת לידה, ופעילויות משותפות להורים ולילדים', '', 'https://www.nahariya.muni.il/1099/', None),
        ('מידעטק, הספרייה העירונית', 'דרך העצמאות, פינת הר תבור', '04-9855000', 'ספרייה. את שעות הפתיחה לא מצאנו, כדאי להתקשר לפני שמגיעים', '', '', GP(33.00793, 35.09689)),
        ('מתנ"ס נהריה, המשרד הראשי', 'דרך העצמאות 1', '073-3326960', 'רשת המרכזים הקהילתיים: חוגים, צהרונים וקייטנות', '', MKN, None),
        ('מרכז קהילתי אלון', 'ההגנה 22', '', 'מרכז קהילתי של רשת המתנ"סים', '', MKN, None),
        ('מרכז קהילתי שבי צפון', 'השקד 17', '', 'מרכז קהילתי של רשת המתנ"סים', '', MKN, None),
        ('מועדון קהילתי יצחק שמיר', 'יוסף שהרי 6', '', 'מועדון קהילתי של רשת המתנ"סים', '', MKN, None),
        ('מתנ"ס בן גוריון', '', '', 'מרכז קהילתי', '', '', GP(33.00368, 35.10431)),
        ('מרכז קהילתי ע"ש בוימל', '', '', 'מרכז קהילתי', '', '', GP(32.99761, 35.10184)),
        ('מרכז קהילתי תקוותנו', '', '', 'מרכז קהילתי', '', '', GP(33.00482, 35.09432)),
        ('מרכז קהילתי נווה יצחק רבין', '', '', 'מרכז קהילתי', '', '', GP(33.00588, 35.10889)),
        ('מרכז קהילתי ע"ש אילזה ומיכאל כץ', '', '', 'מרכז קהילתי', '', '', GP(33.01541, 35.09812))]:
    src = 'g' if a else 'v'
    g = g or geocode(a)
    print('comm', n, a, g)
    x, y = spread(round(g[0]), round(g[1]))
    add({'c': 'comm', 'x': x, 'y': y, 'n': n, 'a': a, 'ph': ph, 't': t, 'h': h, 'web': web, 'src': src, 'approx': g[2] or None})

# shelters: the municipal list; the point is the municipal map's, by shelter number. The map repeats a shelter for each entrance
MK = collections.defaultdict(set)
for f in ags('miklat'):
    b = f['attributes']; MK[str(b['shelternum'])].add(ITM(b['X'], b['Y']))
AS = {'374': 'רמב"ם 15'}
sh_lost = []
for num, a, typ, rova, dual in rows('shelters.tsv'):
    a = clean(a).replace('״', '"').replace('׳', "'").replace('ההגנה44', 'ההגנה 44').replace('אלרוזורוב', 'ארלוזורוב').replace('אלרוזרוב', 'ארלוזורוב').replace('ארלזורוב', 'ארלוזורוב')
    v = MK.get(num)
    apx = None
    if v:
        x, y = (round(sum(q[i] for q in v) / len(v)) for i in (0, 1))
    else:
        g = geocode(AS.get(num) or re.sub(r'\(.*', '', re.sub(r"^.*?רח'\s*|^.*?שד'\s*", '', a)))
        if not g or g[2] == 3:
            m = re.search(r'ביאליק', a)
            sh_lost.append((num, a)); continue
        x, y = g[:2]; apx = 2 if g[2] or num == '374' else None
    x, y = spread(x, y)
    name = 'מקלט ' + num if num else 'מקלט ב' + re.sub(r'^בי"ס', 'בית ספר', a.split(' - ')[0].split('- ')[0]).strip()
    a = re.sub(r"^רח(וב|')\s*", '', a if num else re.split(r'\s*-\s+', a, maxsplit=1)[1])
    add({'c': 'shelter', 'x': x, 'y': y, 'n': name, 'a': a, 'acc': 1 if 'מונגש' in typ else None,
         't': 'מקלט ' + ('עילי' if 'עילי' in typ else 'תת קרקעי'), 'src': 'g', 'approx': apx})
print('shelters without a point', sh_lost)
# protected bins (miguniot): the municipal list gives only a description, so only those with a house number or a street corner are shown
mg_lost = []
for r in rows('migun.tsv'):
    num, f = r[0], [clean(q).replace('״', '"').replace('׳', "'") for q in r[1:3]]
    # the challenge park has its own point in GovMap. Shazar and HaShaked meet twice, so a corner there says nothing
    hit = (*P(32.99146, 35.08347), None, f[1], f[0]) if 'הפארק האתגרי' in f[0] else None
    for i in (() if hit or 'פינת שז"ר' in f[1] else (1, 0)):
        opp = f[i].startswith('מול')
        c = re.sub(r"^מול\s+", '', f[i]); c = re.sub(r"^(רח['\"]|רחוב)\s*", '', c)
        if re.search(r"^(שכ|כביש|חני|תחנ|יחידה)|^בצומת", c):
            continue
        g = geocode(c) if re.search(r'\d', c) else None
        if g and g[2] in (0, 2):
            hit = (g[0], g[1], 2 if g[2] or opp else None, f[i], f[1 - i]); break
        m = re.match(r"(?:רח' |רחוב )?(.+?) (?:פינת|בצומת מול) (?:רח' |רחוב )?(.+)$", f[i])
        q = inter(m.group(1), m.group(2)) if m else None
        if q:
            print('bin at a corner', num, f, q)
            hit = (*q, None, f[i], f[1 - i]); break
    if not hit:
        mg_lost.append((num, *f)); continue
    x, y = spread(hit[0], hit[1])
    a = re.sub(r"^(רח['\"]|רחוב)\s*", '', hit[3])
    d = re.sub(r"^(רח['\"]|רחוב)\s*", '', hit[4])
    add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מיגונית ' + num, 'a': a, 't': 'מיגונית' + ('. ' + d if d != a and not d.startswith('לוחמי') else ''), 'src': 'g', 'approx': hit[2]})
print('bins not shown', len(mg_lost), mg_lost)

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets), list(streets))
zones = []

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
