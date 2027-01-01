"""Build the Safed data and walk blocks from raw sources.
Usage: python3 tools/zefat_build.py RAW_DIR OUT_DIR   (needs pyproj)
Sources, collected on 1.1.2027:
- ganim.tsv: the municipal list of kindergartens for 2026-27 (the early childhood booklet, calameo.com/read/00628572452496afcfd5f, page 7):
  area, stream, ages. The booklet has no addresses, so each row also holds the point that was chosen for it: GovMap, the election
  committee's list of polling places, or the Education Ministry registry. 3 in the last column marks an approximate point.
- shelters.tsv: the municipal list of shelters (PDF from 2022). The names of the quarter managers were not copied.
- registry.json: the Education Ministry registry (data.gov.il, mosdot_edu, code 8000). meonot.json: daycares (code 80002).
- tipot_all.json: Health Ministry stations. govmap.json: GovMap address search.
- hw.json, gr.json, bnd.json: OpenStreetMap, bbox 32.915,35.445,33.005,35.555. Boundary: relation 1379335.
Names of staff are not in the files and must not be added.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib
from pyproj import Transformer

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 32.9650, 35.5000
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


# ---------- boundary: OSM relation, all the parts ----------
def rings(rel):
    segs = [[(p['lat'], p['lon']) for p in m['geometry']] for m in rel['members'] if m['type'] == 'way' and m.get('role') != 'inner' and m.get('geometry')]
    out = []
    while segs:
        r = segs.pop(0)
        while r[0] != r[-1]:
            i = next(i for i, s in enumerate(segs) if r[-1] in (s[0], s[-1]))
            s = segs.pop(i)
            r += s[1:] if s[0] == r[-1] else s[::-1][1:]
        out.append(r)
    return out


BR = [[Pf(*p) for p in r[:-1]] for r in rings(next(e for e in ov('bnd.json') if e['id'] == 1379335))]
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
REGI = {str(r['SEMEL_MOSAD']): r for r in json.load(open(os.path.join(RAW, 'registry.json'), encoding='utf-8'))}
GM = list(json.load(open(os.path.join(RAW, 'govmap.json'), encoding='utf-8')).values())
for v in GM:
    v['n'] = re.sub(r'\s*צפת$', '', clean(v['t']))
    if v['k'] in ('poi', 'institutes'):
        v['n'] = re.sub(r'\s*צפת(?= \d+$)', '', v['n'])
    v['n'] = {'מגיני': 'מגיני צפת'}.get(v['n'], v['n'])
POI_EL = ov('gr.json') + [e for e in ov('bnd.json') if (e.get('tags') or {}).get('leisure')]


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


# neighbourhood names on the map: GovMap gives one point for each, not an area, so places do not get a neighbourhood
hoods, hseen = [], set()
for v in GM:
    if v['k'] == 'neighborhood' and v['n'] not in hseen and 'תעשייה' not in v['n'] and 'עסקים' not in v['n']:
        x, y = P(v['lat'], v['lon'])
        if inside(x, y):
            hseen.add(v['n']); hoods.append([v['n'], round(x), round(y)])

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
CANON = list(BY)
FIX = {'שכונת קריית שרה': 'קריית שרה', 'חיים ויצמן': 'ויצמן', "יאנוש קורצ'אק": "קורצ'אק", "מרדכי אנילביץ'": 'אנילביץ', "ז'בוטינסקי": "זאב ז'בוטינסקי", 'אלקבץ': 'שלמה אלקבץ', 'רביצקי': 'קולונל רביצקי',
       'הסומסום': 'השומשום', 'השוקולד': 'דרך השוקולד', 'נווה מנחם בגין': 'מנחם בגין', 'גיורא יוספטל': 'יוספטל', "אליהו פרומנצ'קו": "פרומצ'נקו", 'הנשרים': 'נשרים', 'סמטת אבריטש': 'אבריטש', 'מעלות הרמ"ק': 'מעלה הרמ"ק',
       'הרמב"ם': 'דרך הרמב"ם', 'שמעון בר יוחאי': 'בר יוחאי', "הרבי מילובביץ'": 'הרבי מליובאוויטש', 'סמטת סוניה זק"ש': 'סוניה זק"ש', "ישראל נג'ארה": "נג'ארה", 'סמטת המשיח': 'המשיח', 'רדב"ז': 'רידב"ז', 'החסידים': 'דרך החסידים', 'הנרייטה סולד': 'הנרייטה סאלד',
       'י"ט': 'סמטה י"ט', 'כ"ד': "רח' כד", 'כ"ח': "רח' כח", 'כ"ג': "רח' כג", 'ט"ו': "רח' טו", "ט'": "רח' ט", 'סמטת הרימונים': 'סמטת רימונים', 'זגני': 'זגגי', "ב'": "סמטה ב'", 'פרומנצ\'קו': "פרומצ'נקו", 'רמז דוד': 'דוד רמז', 'הרב קפלן שמחה': 'הרב שמחה קפלן', 'הרב חורי חיים': 'הרב חיים חורי', 'הנץ': 'נץ', 'קרית חב"ד': 'הרב לוי ביסטריצקי'}
for a in BY:
    for c in BY:
        com = [h for h in BY[a] if h in BY[c]]
        if a < c and sum(math.dist(BY[a][h], BY[c][h]) < 3 for h in com) > 1:
            print('same houses under two street names:', a, c)


def wnorm(w):
    w = w.replace('"', '').replace("'", '')
    return w[1:] if len(w) > 3 and w[0] == 'ה' else w


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'הרב', 'דרך', 'משעול', 'כיכר'}


def key(s):
    ws = [w for w in re.split(r'[\s\-]+', clean(s).replace('״', '"').replace('׳', "'")) if w]
    return ' '.join(sorted(wnorm(w) for w in ws if w.replace("'", '') not in STOP)) or s


addr = collections.defaultdict(dict)
streets = {}
for a, v in sorted(BY.items(), key=lambda t: t[0] not in CANON):
    for h, q in v.items():
        addr[FIX.get(a, a)].setdefault(h, q)
for v in GM:   # streets that GovMap has without house numbers
    nm = FIX.get(v['n'], v['n'])
    if v['k'] == 'street' and nm and nm not in addr and nm not in streets and not re.search('כנען$|^רפאל$|נווה אורנים|^דרך עכברה', nm):
        x, y = P(v['lat'], v['lon'])
        if inside(x, y):
            streets[nm] = [round(x), round(y)]
for e in O['hw']:
    nm = clean(e['tg'].get('name:he') or e['tg'].get('name'))
    nm = FIX.get(nm, nm)
    if not nm or not re.search('[א-ת]', nm) or re.search('^(כביש|כיכר|שביל|טיילת|ואדי|דרך גבעת|דרך חיץ|מערת|ירידה|מעבר|גשר|סמטת צפת|אריה מזר$|מרום כנען)', nm) or nm in addr or nm in streets or len(e['g']) < 2 or key(nm) in {key(k) for k in addr}:
        continue
    q = [Pf(a, b) for a, b in e['g']]
    x, y = q[len(q) // 2]
    if inside(x, y):
        streets[nm] = [round(x), round(y)]
AK = [key(k) for k in addr]
drop = [k for k in streets if k not in {v['n'] for v in GM if v['k'] == 'street'} and difflib.get_close_matches(key(k), AK, n=1, cutoff=0.86)]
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
ITM = lambda x, y: P(*TO84.transform(float(x), float(y))[::-1])
STREAM = lambda r: r['TEUR_PIKOH1'] + ('. מוכר שאינו רשמי' if 'מוכר' in r['TEUR_MAMAD'] else '')

# kindergartens: the municipal list
LISTED, far = set(), []
LL = lambda t: P(*map(float, t.split(',')))
for n, a, note, age, sem, ll, apx in rows('ganim.tsv'):
    r = REGI.get(sem)
    LISTED.add(sem)
    q = ITM(r['X'], r['Y']) if r else None
    g = LL(ll) if ll else q
    if q and math.dist(q, g) > 120 and 'גבוהה' in r['RAMAT_DIYUK_MIKUM'] and not apx:
        far.append((n, round(math.dist(q, g))))
    x, y = spread(*g)
    st = STREAM(r) if r else 'ממלכתי דתי' if n in ('גולן', 'מרגלית', 'חטיבה צעירה ביר"ב') else 'ממלכתי'
    st += ' ערבי' if r and r['TEUR_MIGZAR'] == 'ערבי' else ''
    add({'c': 'gan', 'x': x, 'y': y, 'n': n if n.startswith(('חטיבה', 'מכינה')) else 'גן ' + n, 'a': a, 'num': sem, 'src': 'g',
         'age': age, 'approx': int(apx or 0) or None, 'meg': st + ('. ' + note if note else '')})
print('registry point far from the chosen point', far)
# the registry has more kindergartens: special education, and recognized Haredi ones that the municipality does not list
GMP = {'451534': '32.98611,35.50982', '422196': '32.98638,35.50846', '502898': '32.9661,35.50048,3', '194399': '32.96394,35.4884', '903633': '32.95975,35.51204',
       '558296': '32.96303,35.49137,3', '566596': '32.96303,35.49137,3', '792192': '32.96303,35.49137,3'}
RN = {'542779': 'אגו"י 1', '543694': 'אגו"י 2', '543702': 'מגן אבות 1', '543710': 'מגן אבות 2', '543728': 'מגן אבות 3', '558296': 'הרבצת תורה 1', '566596': 'הרבצת תורה 3',
      '559278': 'דרך חכמה 2', '564310': 'בת שבע 1', '564336': 'בת שבע 3', '564369': 'אריה צבי 1', '564377': 'אריה צבי 2', '786152': 'כלל חסידי לעלוב 3', '786145': 'כלל חסידי לעלוב',
      '316': '', '556290': 'אלקבץ', '556308': 'מכינה א׳ אלקבץ', '556316': 'מכינה ב׳ אלקבץ', '502898': 'תאנה, חינוך מיוחד', '503847': 'ניצן, חינוך מיוחד', '168484': 'צה"ל', '178913': 'צה"ל',
      '451534': 'השקד, טיפולי', '422196': 'קשת, טיפולי', '502856': 'חצב, טיפולי', '636001': 'גפן, חינוך מיוחד', '628487': 'תקשורת, חינוך מיוחד'}
for sem, r in sorted(REGI.items()):
    if r['TEUR_TAT_SUG_MISGERET'] not in ('גן ילדים', 'גן רפואי') or sem in LISTED:
        continue
    apx = None if 'גבוהה' in r['RAMAT_DIYUK_MIKUM'] else 3
    g = ITM(r['X'], r['Y'])
    if sem in GMP:
        t = GMP[sem].split(',')
        g, apx = LL(','.join(t[:2])), int(t[2]) if t[2:] else None
    elif r['SHEM_MOSAD'].startswith('ללמוד'):   # one rough point for all of them in the registry. GovMap has one of them
        g, apx = P(32.96568, 35.50411), 3
    sp = r['TEUR_SUG_CHINUCH'] == 'מיוחד'
    x, y = spread(*g)
    n = RN.get(sem) or re.sub(r'\s+צפת(?=\s|$)', '', re.sub('^(גן|גני) ', '', clean(r['SHEM_MOSAD'])))
    n = {'': 'צפת'}.get(n, n)
    add({'c': 'gan', 'x': x, 'y': y, 'n': n if n.startswith('מכינה') else 'גן ' + n, 'num': sem, 'src': 'e2', 'sp': 1 if sp else None, 'approx': apx,
         'meg': ('חינוך מיוחד, ' if sp else '') + STREAM(r) + '. לא ברשימת הגנים שבחוברת העירייה'})

# daycares: Education Ministry (code 80002)
dc_approx, dc_far = [], []
DN = {'11812': 'ניצני האר"י', '52266': 'מעונות יום חב"ד', '90936': 'מעון תפארת חב"ד', '50831': 'יתד התשובה', '54072': 'סחלב, מנחם בגין', '51680': 'הדס, יפה נוף', '69245': 'צפת לך'}
DA = {'52266': 'קריית חב"ד 221', '90936': 'קריית חב"ד 221', '50922': 'גני הדר 52', '54072': 'מצפה האגם'}
for m in sorted(json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8')), key=lambda m: str(m['semeL_MISGERET_IRGUNIT'])):
    sem = str(m['semeL_MISGERET_IRGUNIT'])
    st = clean(m['rechoV_MISGERET'])
    a = DA.get(sem) or (FIX.get(st, st) + ' ' + str(m['mispaR_BAIT'] or '')).strip()
    g = geocode(a) if sem not in DA else None
    r = REGI.get(sem)
    q = ITM(r['X'], r['Y']) if r else None
    apx = g[2] if g else 3
    if g and q and math.dist(q, g[:2]) > 120:
        dc_far.append((clean(m['sheM_MISGERET_IRGUNIT']), a, apx, round(math.dist(q, g[:2])), r['RAMAT_DIYUK_MIKUM']))
    if (not g or g[2]) and q:
        g = q; apx = 0 if 'גבוהה' in r['RAMAT_DIYUK_MIKUM'] and sem != '11812' else 3   # 11812: the registry and the address are 460 m apart
    if not g:
        print('NO POINT', clean(m['sheM_MISGERET_IRGUNIT']), a); continue
    p = {'c': 'daycare', 'n': DN.get(sem) or clean(m['sheM_MISGERET_IRGUNIT']), 'a': a, 'sem': sem, 'src': 'e', 'approx': apx or None, 't': 'מעון יום בפיקוח משרד החינוך',
         'st': clean(m['teuR_STATUS_RISHUY']), 'own': clean(m['sheM_BAALUT']),
         'ph': phone(str(m.get('kidomeT_TELEPHONE') or '') + str(m['telephonE_MAON'] or '')), 'rec': 1 if m.get('semeL_MAON_KLKALA_MEHASAVA') else None,
         'warn': 1 if 'צו הפסקה' in (m.get('teuR_SHLAV_TIPUL') or '') else None}
    if apx:
        dc_approx.append((p['n'], a, apx))
    p['x'], p['y'] = spread(round(g[0]), round(g[1]))
    add(p)
print('daycares approx', dc_approx, 'registry point far from the address', dc_far)
print('registry daycares not in the ministry list', [(s, clean(r['SHEM_MOSAD'])) for s, r in REGI.items() if r['TEUR_TAT_SUG_MISGERET'] == 'מעון יום' and not any(p.get('sem') == s for p in pts)])

# tipat halav: Health Ministry. GovMap has better points for two of the stations
DAYS = 'אבגדהוש'
TP = {"דרום א'": (32.95653, 35.49939, "אנילביץ'"), "דרום ב'": (32.95848, 35.49522, 'הרצל, ליד מעון נעמ"ת'), 'כנען': (None, None, 'השבעה 323, שכונת כנען')}
for t in json.load(open(os.path.join(RAW, 'tipot_all.json'), encoding='utf-8')):
    town = t['cityName'] == 'צפת'
    ad = (clean(t['streetName']).strip(' ,') + ' ' + clean(str(t.get('buildingNum') or ''))).strip()
    x, y = P(t['yCordinate'], t['xCordinate'])
    if town:
        la, lo, ad = next(v for k, v in TP.items() if k in t['stationName'])
        x, y = P(la, lo) if la else (x, y)
        print('tipa', t['stationName'], ad, geocode(ad), (x, y))
    elif t.get('close') or dist_to_boundary(x, y) > 1500 or 'לתושבי ראש פינה בלבד' in (t.get('remarks') or ''):
        continue
    hrs = []
    for o in t.get('openingTimes') or []:
        iv = ', '.join(w['intervalOfTime'] for w in o.get('workingHours') or [] if w.get('intervalOfTime'))
        if iv and 1 <= o['dayNumber'] <= 7:
            hrs.append(DAYS[o['dayNumber'] - 1] + ' ' + iv)
    p = {'c': 'tipa', 'x': round(x), 'y': round(y), 'n': clean(t['stationName']), 'a': ad, 'own': clean(t['ownerShip']), 'ph': clean(t.get('phone1')), 'st': clean(t.get('status')), 'h': ' | '.join(hrs), 'src': 'm'}
    if not town:
        p['out'] = 1; p['oc'] = clean(t['cityName'])
    add(p)

# playgrounds and gardens: OpenStreetMap and GovMap. The municipality publishes only the names of the accessible playgrounds
play_pts, g_pts = [], []


def add_place(c, lst, x, y, n, t, src, gap):
    if any(math.dist((x, y), q) < gap for q in lst):
        return
    if add({'c': c, 'x': round(x), 'y': round(y), 'n': n, 't': t, 'src': src}):
        lst.append((x, y))


heb = lambda n: n if re.search('[א-ת]', n) else ''
G = [(t, clean(t.get('name:he') or t.get('name')), ctr(e)) for e in POI_EL for t in [e.get('tags') or {}] if ctr(e)]
G.sort(key=lambda q: not q[1])
for t, n, (x, y) in G:
    if t.get('leisure') == 'playground':
        add_place('play', play_pts, x, y, heb(n) or 'גן שעשועים', '', 'o', 12)
for v in GM:
    if v['k'] == 'poi' and v['n'] == 'מגרש משחקים':
        add_place('play', play_pts, *P(v['lat'], v['lon']), 'גן שעשועים', '', 'v', 60)
for t, n, (x, y) in G:
    if t.get('leisure') in ('park', 'garden', 'dog_park') and (heb(n) or t['leisure'] != 'garden'):
        dog = t['leisure'] == 'dog_park'
        n = heb(n) if n != 'גן שעשועים' else ''
        add_place('garden', g_pts, x, y, n or ('גינת כלבים' if dog else 'גינה ציבורית'), 'גינת כלבים' if dog else 'פארק' if n.startswith('פארק') else 'גינה ציבורית', 'o', 40)
for v in GM:
    if v['k'] == 'poi' and (re.match(r'(גן|פארק) (?!ילדים|אירועים|חובה)', v['n']) or v['n'].startswith(('גן - ', 'גינה ציבורי'))):
        n = re.sub(r'^גן - ', 'גן ', v['n'])
        n = 'גינה ציבורית' if n in ('גן ציבורי', 'גן גן ציבורי', 'גן ציבורי שכונתי', 'פארק ציבורי', 'גינה ציבורי') else n
        q = P(v['lat'], v['lon'])
        near = [p for p in pts if p['c'] == 'garden' and p['n'] == 'גינה ציבורית' and math.dist(q, (p['x'], p['y'])) < 60]
        if near and n != 'גינה ציבורית' and not any(p['n'] == n for p in pts):   # GovMap has the name of a garden that OpenStreetMap drew without one
            min(near, key=lambda p: math.dist(q, (p['x'], p['y'])))['n'] = n
            print('named by GovMap:', n); continue
        add_place('garden', g_pts, *P(v['lat'], v['lon']), n, 'פארק' if n.startswith('פארק') else 'גינה ציבורית', 'v', 40)

# community: the municipal company for community centres, and the library site
MAT = 'https://matnas-zefat.co.il/'
for n, a, ph, t, h, web, ll in [
        ('המרכז לגיל הרך', 'זלמן שז"ר 1, שכונת כנען', '04-8818484', 'מרכז לגיל הרך: בית פתוח להורים ולפעוטות מלידה עד גיל 3, ומשחקייה משפחתית', 'א׳-ה׳ 8:00-20:00 | בית פתוח: ב׳, ד׳ 9:00-12:30 | משחקייה: ב׳, ד׳ 16:00-18:00', MAT, '32.9659,35.50429'),
        ('מתנ"ס בלום', 'הרצל 15', '04-6869614', 'מרכז קהילתי: חוגים, ובית פתוח להורים ולפעוטות מלידה עד גיל 3', 'א׳-ה׳ 8:00-20:00 | בית פתוח: א׳, ג׳ 9:00-12:30', MAT, '32.95812,35.49717'),
        ('מתנ"ס ארזים', 'שכונת רמת רזים', '04-6869611', 'מרכז קהילתי: חוגים', 'א׳-ה׳ 8:00-20:00', MAT, '32.96284,35.51246'),
        ('מתנ"ס נוף כנרת', 'נוף הבשן 29', '04-6869618', "מרכז קהילתי: חוגים וג'ימבורי", 'א׳-ה׳ 9:00-20:00', MAT, '32.94721,35.53184'),
        ('מרכז החדשנות, תפוח פיס', "ז'בוטינסקי 2", '04-6869611', 'מרכז קהילתי', 'א׳-ה׳ 16:30-18:30', MAT, '32.96754,35.49793'),
        ('מתנ"ס סקטר', 'שכונת כנען', '', 'מרכז קהילתי', '', MAT, '32.96595,35.50414'),
        ('הספרייה העירונית, סניף בלום', 'הרצל 15', '04-6869613', 'ספרייה', 'א׳, ב׳ 15:00-18:45 | ג׳, ד׳ 10:00-13:45 | ה׳ 13:00-18:45', 'https://tzfat.agronplus.org/', '32.95802,35.49694'),
        ('הספרייה העירונית, בית יגאל אלון', 'הפלמ"ח 100', '04-6674167', 'ספרייה', 'א׳-ה׳ 10:00-13:45 | ב׳, ג׳, ה׳ גם 15:00-18:45', 'https://tzfat.agronplus.org/', ''),
        ('מרכז קהילתי וולפסון', '', '', 'מרכז קהילתי', '', '', '32.96471,35.49642')]:
    g = LL(ll) + (0,) if ll else geocode(a)
    gg = geocode(a) if a else None
    print('community', n, g[:3], gg, round(math.dist(g[:2], gg[:2])) if gg else '')
    x, y = spread(round(g[0]), round(g[1]))
    add({'c': 'comm', 'x': x, 'y': y, 'n': n, 'a': a, 'ph': ph, 't': t, 'h': h, 'web': web, 'src': 'g' if web else 'v', 'approx': g[2] or None})

# shelters: the municipal list by quarter and number. GovMap has most of them under the same numbers
QN = {'עתיקה': 'העיר העתיקה', 'כנען': 'כנען', 'בגין': 'מנחם בגין', 'מליבו': 'מליבו', 'איביקור': 'איביקור', 'דרום': 'דרום', 'תעשייה': 'אזור התעשייה'}
GS = {}
for v in GM:
    m = re.match(r'מקלט ציבורי (איביקור|דרום|כנען|מליבו|העיר העתיקה)?\s*(?:מספר )?(\d+|יא|[א-י])$', v['n'])
    if m:
        quarter = m.group(1) or ('מנחם בגין' if v['lon'] > 35.506 else '')
        GS[(quarter, m.group(2))] = P(v['lat'], v['lon'])
for quarter, num, a, loc, note in rows('shelters.tsv'):
    nm = QN[quarter]
    g = geocode(loc or a) if not re.match(r'\d+\.', loc) else LL(loc) + (3 if quarter == 'תעשייה' or nm == 'מליבו' or 'יוספטל' in a else 0, '')
    k = GS.get((nm, num))
    if k and g and math.dist(k, g[:2]) > 90:
        print('shelter', nm, num, a, 'GovMap is', round(math.dist(k, g[:2])), 'm from the address, approx', g[2])
    if k:
        g = k + (0, '')
    if not g:
        print('NO POINT, shelter', nm, num, a); continue
    if g[2]:
        print('shelter approx', nm, num, a, g[2])
    x, y = spread(round(g[0]), round(g[1]))
    add({'c': 'shelter', 'x': x, 'y': y, 'n': f'מקלט ציבורי {num}, {nm}', 'a': a, 't': 'מקלט, לפי העירייה' + ('. נמצא במוסד חינוך, וייתכן שאינו פתוח לציבור בכל שעה' if note else ''), 'src': 'g', 'approx': g[2] or None})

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
