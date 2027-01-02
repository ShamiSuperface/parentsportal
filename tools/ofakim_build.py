"""Build the Ofakim data and walk blocks from raw sources.
Usage: python3 tools/ofakim_build.py RAW_DIR OUT_DIR   (needs pyproj)
Sources, collected on 2.1.2027:
- gis/*.json: the municipality's public layers on ArcGIS Online, open to the cloud server:
  services-eu1.arcgis.com/KQ1xZutWh0kD8nmL (kindergartens for 2026-27 updated 15.10.2026, addresses, shelters, parks, neighbourhoods, boundary).
- ganim_web.tsv, playgrounds.tsv: the municipal site, www.ofaqim.muni.il (recognised kindergartens, accessible parks). Not open to the
  cloud server, read in a browser. The site's own list of public kindergartens is older than the map, so the map wins.
- registry.json: the Education Ministry registry (data.gov.il, mosdot_edu, code 31). meonot.json: daycares (code 315, staff names removed).
- tipot_all.json: Health Ministry stations. govmap.json: GovMap search. hw.json, gr.json, bnd.json: OpenStreetMap, bbox 31.262,34.565,31.350,34.705.
Names of staff are not in the files and must not be added. The site names many recognised kindergartens after their teacher:
the registry's name is shown instead.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib
from pyproj import Transformer

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 31.3100, 34.6270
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
    return [(f['attributes'], f['geometry']) for f in json.load(open(os.path.join(RAW, 'gis', name + '.json'), encoding='utf-8'))['f'] if f.get('geometry')]


# ---------- boundary: the municipality's area of jurisdiction ----------
BR = [[Pf(y, x) for x, y in r[:-1]] for _, g in gis('bnd') for r in g['rings']]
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
    v['n'] = re.sub(r'\s*אופקים\s*$', '', clean(v['t']))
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


# neighbourhoods: municipal areas
HR = [(clean(a['Name']), [[Pf(q[1], q[0]) for q in r] for r in g['rings']]) for a, g in gis('hoods')]
hoods = [[n] + [round(q) for q in centroid(max(rs, key=len)[:-1])] for n, rs in HR]


def hood_at(x, y):
    return next((n for n, rs in HR if 'פארק תעש' not in n and sum(pip(x, y, r) for r in rs) % 2), None)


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


# ---------- address index: municipal house numbers, April 2026 ----------
def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


# the municipality writes these names in two ways
RENAME = {'אבו חצירא': 'אבוחצירא', 'קהילות בן יעקב': 'קהילות יעקב', 'השלוח': 'השילוח'}
addr, raw_addr = collections.defaultdict(dict), collections.defaultdict(dict)
for a, g in gis('addr'):
    st = clean(a['Street_Name'])
    if not st or st == 'חסר שם' or not a['House_Num']:
        continue
    st = RENAME.get(st, st)
    x, y = P(g['y'], g['x'])
    if not inside(x, y):
        continue
    raw_addr[st].setdefault(str(a['House_Num']), (x, y))
    addr[st].setdefault(str(a['House_Num']) + clean(a['entrance']), (x, y))
streets = {}


def wnorm(w):
    w = w.replace('"', '').replace("'", '')
    return w[1:] if len(w) > 3 and w[0] == 'ה' else w


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'הרב', 'דרך', 'משעול', 'כיכר', 'נתיב'}


def key(s):
    ws = [w for w in re.split(r'[\s\-]+', clean(s).replace('״', '"').replace('׳', "'")) if w]
    return ' '.join(sorted(wnorm(w) for w in ws if w.replace("'", '') not in STOP)) or s


SKA = {key(k) for k in addr}
for e in O['hw']:
    nm = clean(e['tg'].get('name:he') or e['tg'].get('name'))
    if not nm or not re.search('[א-ת]', nm) or re.search('^(כביש|כיכר|שביל|טיילת|נחל$|גשר|סינגל)', nm) or nm in addr or nm in streets or len(e['g']) < 2 or key(nm) in SKA:
        continue
    q = [Pf(a, b) for a, b in e['g']]
    x, y = q[len(q) // 2]
    if inside(x, y):
        streets[nm] = [round(x), round(y)]
drop = [k for k in streets if difflib.get_close_matches(key(k), SKA, n=1, cutoff=0.8)]
print('OSM street spellings dropped:', drop, 'kept:', [k for k in streets if k not in drop])
drop += ['גולומב', 'פינטו', 'אלנקווה', 'קהילת מטרו-ווסט']   # shorter names of streets that are in the index
streets = {k: v for k, v in streets.items() if k not in drop}
addr_out = {st: [[h, x, y] for h, (x, y) in sorted(v.items(), key=lambda kv: numkey(kv[0]))] for st, v in sorted(addr.items())}
SK = {key(n): n for n in list(streets) + list(addr_out)}


def split_addr(a):
    a = clean(a).replace('״', '"').replace('׳', "'")
    m = re.match(r'^(.*?)\s*(\d+)\s*([א-ת](?=\s|$|/))?', a)
    if not m or not m.group(1):
        return a, ''
    return m.group(1).strip(' ,'), m.group(2) + (m.group(3) or '')


ALIAS = {'גולומב': 'אליהו גולומב', 'שרת': 'משה שרת', 'יונתן': 'יהונתן', 'צידקיהו': 'צדקיהו', 'הרצל': "שד' הרצל", 'שד הרצל': "שד' הרצל", 'הרב אלעזר אבוחציר': 'הרב אלעזר אבוחצירה',
         'הרב אלנקווה רפאל': 'הרב רפאל אלנקווה', 'אודם': 'האודם', 'קרית ספר': 'קרית ספר', 'עוזיאל': 'הרב עוזיאל'}


def geocode(a):
    """(x, y, approx, street) or None. approx 2 = nearby house number, 3 = street midpoint."""
    st, hn = split_addr(a)
    st = ALIAS.get(st, st)
    s2 = st if st in addr or st in streets else SK.get(key(st))
    if not s2:
        m = difflib.get_close_matches(key(st), list(SK), n=1, cutoff=0.86)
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
    p['hood'] = hood_at(x, y) if not p.get('out') else None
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

HIGH = lambda r: r['RAMAT_DIYUK_MIKUM'] == 'גבוהה מאוד'
STAGE = {'חובה': '5', 'טרום': '3,4', 'טטח': '3', 'רב': '3,4,5', '': ''}
WORD = {'חובה': 'גן חובה', 'טרום': 'טרום חובה', 'טטח': 'טרום טרום חובה', 'רב': 'רב גילאי', '': ''}
GQ = {}   # the municipal map's point for each kindergarten
# ---------- kindergartens 1: the municipality's map for 2026-27 ----------
far = []
for a, g in gis('gan27'):
    sem, kind = str(a['סמל_ה']), clean(a['מגמה'])
    nm = re.sub(r'\s*(חנ"מ|\(תורני\)|תורני)$', '', clean(a['שם_הג']))
    nm = {'ציבעוני': 'צבעוני'}.get(nm, nm)
    r = REGI.get(sem)
    if r and key(clean(r['SHEM_MOSAD'])) != key(nm):
        print('name: map', nm, 'registry', r['SHEM_MOSAD'])
    sp = (r and r['TEUR_SUG_CHINUCH'] == 'מיוחד') or any(w in kind for w in ('תקשורת', 'עיכוב', 'חנ"מ'))
    stage = '' if sp else 'טרום' if 'טרום' in kind else 'חובה' if 'חובה' in kind else ''
    stream = r['TEUR_PIKOH1'] if r else 'ממלכתי דתי' if 'ממ"ד' in kind else ''
    meg = [('חינוך מיוחד' + (', תקשורת' if 'תקשורת' in kind else ', עיכוב שפתי או התפתחותי' if 'עיכוב' in kind else '')) if sp else '', stream, 'חב"ד' if 'חב"ד' in kind else 'תורני' if 'תורני' in a['שם_הג'] else '',
           'גן לבנים' if 'בנים' in kind else 'גן לבנות' if 'בנות' in kind else '', WORD[stage]]
    ad = re.sub(r"\s*(רמת שקד|ר'שקד|מ' ?הגפן|שפירא|אפיקי נחל)$", '', clean(a['כתובת'])).replace('יונתן', 'יהונתן').replace('צידקיהו', 'צדקיהו')
    q = P(g['y'], g['x'])
    ge = geocode(ad)
    d = [round(math.dist(q, ge[:2])) if ge else None, round(math.dist(q, ITM(r['X'], r['Y']))) if r else None, ge and ge[2]]
    if max(d[0] or 0, d[1] or 0) > 150 or not ge:
        far.append((nm, ad, *d, a['כתוב_1']))
    apx = 3 if clean(a['כתוב_1']) == 'נדרש בדיקת מיקום' and (d[0] is None or d[0] > 120) else None
    x, y = spread(*q)
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + nm, 'a': ad, 'num': sem, 'sp': 1 if sp else None, 'meg': ', '.join(m for m in meg if m), 'age': STAGE[stage], 'ph': phone(a['טלפון']) if clean(a['טלפון']) not in ('083710822',) else '', 'src': 'g', 'approx': apx})
print('map point far (name, address, to address, to registry, geocode quality, note):')
for f in far:
    print('   ', f)
done = {p['num'] for p in pts}

# ---------- kindergartens 2: recognised ones, the registry with the municipal site's details ----------
WEB = {r[0]: r[1:] for r in rows('ganim_web.tsv')}
RN = {'16089': 'גן אגו"י', '28357': 'גן אגו"י, רחבת האר"י', '165381': 'גן אגו"י ב׳', '767210': 'גן הרצוג חדש', '658260': 'גן מכינה א׳', '657478': 'גן שרת'}
far = []
for sem, r in sorted(REGI.items()):
    if r['TEUR_TAT_SUG_MISGERET'] != 'גן ילדים' or sem in done:
        continue
    net, ad, ph, stage, who = WEB.pop(sem, ('', '', '', '', ''))
    ad = ad.replace(' 1462', '')   # not a house number
    n = clean(r['SHEM_MOSAD'])
    q = ITM(r['X'], r['Y'])
    sp = r['TEUR_SUG_CHINUCH'] == 'מיוחד'
    ge = geocode(ad) if re.search(r'\d', ad) else None
    d = round(math.dist(q, ge[:2])) if ge else None
    if d and d > 120:
        far.append((n, ad, d, ge[2], r['RAMAT_DIYUK_MIKUM']))
    apx = None
    if r['RAMAT_DIYUK_MIKUM'] != 'גבוהה מאוד' and ge and not ge[2] and d > 120:   # the address wins over a point of lower accuracy
        q = ge[:2]
    elif r['RAMAT_DIYUK_MIKUM'] == 'בינונית':
        apx = 3
    x, y = spread(round(q[0]), round(q[1]))
    add({'c': 'gan', 'x': x, 'y': y, 'n': RN.get(sem) or (n if n.startswith('גן ') else 'גן ' + n), 'a': ad, 'num': sem, 'sp': 1 if sp else None,
         'meg': ', '.join(m for m in ['חינוך מיוחד' if sp else '', 'חרדי', 'מוכר שאינו רשמי', ('רשת ' + net) if net else '', {'בנים': 'גן לבנים', 'בנות': 'גן לבנות', 'בנים ובנות': 'בנים ובנות'}.get(who, ''), WORD[stage] if not sp else ''] if m),
         'age': STAGE[stage], 'ph': phone(ph), 'src': 'mu' if net else 'e2', 'approx': apx})
print('recognised, registry point far from the address:', far)
print('on the municipal list only:', list(WEB))

# ---------- daycares: Education Ministry (code 315) ----------
dc_approx, dc_far = [], []
DN = {'85696': 'ישיבה בייבי', '64766': 'אמונה אופקים', '67272': 'חב"ד אופקים', '94391': 'אינדיגו', '10685': 'בון בון', '79152': 'הגן של יהל', '65102': 'על"ה בנגב', '67314': 'הגפן', '64816': 'אפיקי חסד, האודם', '65540': 'אפיקי חסד, קהילות יעקב', '12172': 'ליבי, אפיקי נחל', '12001': 'קטנטנים ורד', '48322': 'קטנטנים'}
for m in sorted(json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8')), key=lambda m: str(m['semeL_MISGERET_IRGUNIT'])):
    sem = str(m['semeL_MISGERET_IRGUNIT'])
    num = int(m['mispaR_BAIT'] or 0)
    st = clean(m['rechoV_MISGERET'])
    st = ALIAS.get(st, st)
    a = (st + (' %d' % num if 0 < num < 1000 else '')).strip()
    g = geocode(a)
    r = REGI.get(sem)
    q = ITM(r['X'], r['Y']) if r else None
    apx = g[2] if g else 3
    if g and q and math.dist(q, g[:2]) > 120:
        dc_far.append((sem, clean(m['sheM_MISGERET_IRGUNIT']), a, apx, round(math.dist(q, g[:2])), r['RAMAT_DIYUK_MIKUM']))
    if (not g or g[2]) and q:
        g = q; apx = 0 if HIGH(r) else 3
    if not g:
        print('NO POINT', clean(m['sheM_MISGERET_IRGUNIT']), a); continue
    if len(g) > 3:
        a = a.replace(split_addr(a)[0], g[3], 1)
    p = {'c': 'daycare', 'n': DN.get(sem) or clean(m['sheM_MISGERET_IRGUNIT']), 'a': a, 'sem': sem, 'src': 'e', 'approx': apx or None, 't': 'מעון יום בפיקוח משרד החינוך',
         'st': clean(m['teuR_STATUS_RISHUY']), 'own': clean(m['sheM_BAALUT']).replace('הבית הקיבוצי/ אדוה עמר', 'הבית הקיבוצי'),
         'ph': phone(str(m.get('kidomeT_TELEPHONE') or '') + str(m['telephonE_MAON'] or '')), 'rec': 1 if m.get('semeL_MAON_KLKALA_MEHASAVA') else None,
         'warn': 1 if 'צו הפסקה' in (m.get('teuR_SHLAV_TIPUL') or '') else None}
    if apx:
        dc_approx.append((p['n'], a, apx))
    p['x'], p['y'] = spread(round(g[0]), round(g[1]))
    add(p)
print('daycares approx', dc_approx, 'registry point far from the address', dc_far)
print('registry daycares not in the ministry list', [(s, clean(r['SHEM_MOSAD'])) for s, r in REGI.items() if r['TEUR_TAT_SUG_MISGERET'] == 'מעון יום' and not any(p.get('sem') == s for p in pts)])

# ---------- tipat halav: Health Ministry ----------
DAYS = 'אבגדהוש'
for t in json.load(open(os.path.join(RAW, 'tipot_all.json'), encoding='utf-8')):
    if t['cityName'] != 'אופקים' or t.get('close') or t.get('status') != 'פעיל':
        continue
    x, y = P(t['yCordinate'], t['xCordinate'])
    g = geocode('משה שרת 7')
    print('tipat halav: ministry point to the address', round(math.dist((x, y), g[:2])), g)
    hrs = [DAYS[o['dayNumber'] - 1] + ' ' + ', '.join(w['intervalOfTime'] for w in o['workingHours']) for o in t['openingTimes'] if o.get('workingHours')]
    add({'c': 'tipa', 'x': g[0], 'y': g[1], 'n': clean(t['stationName']), 'a': 'משה שרת 7, מרכז נטע', 'own': clean(t['ownerShip']), 'ph': clean(t['phone1']), 'st': clean(t['status']), 'h': ' | '.join(hrs), 'src': 'm', 'approx': g[2] or None})

# playgrounds and gardens: OpenStreetMap and GovMap, and then the municipality's table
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
for a, g in gis('parks'):
    q, n = P(g['y'], g['x']), clean(a['NAME'])
    n = n if n.startswith(('גן', 'פארק')) else 'גן ' + n
    near = sorted((p for p in pts if p['c'] == 'garden'), key=lambda p: math.dist(q, (p['x'], p['y'])))
    if near and math.dist(q, (near[0]['x'], near[0]['y'])) < 90:
        print('park', n, 'names', near[0]['n'], round(math.dist(q, (near[0]['x'], near[0]['y']))))
        near[0].update(n=n, chk=1)
    else:
        print('park added', n, near and round(math.dist(q, (near[0]['x'], near[0]['y']))))
        add_place('garden', g_pts, *q, n, 'פארק' if n.startswith('פארק') else 'גינה ציבורית', 'g', 0)
for v in GM:
    if v['k'] == 'poi' and v['n'] in ('גן ציבורי', 'פארק עירוני', 'פארק - אפיקים'):
        add_place('garden', g_pts, *P(v['lat'], v['lon']), 'פארק אפיקים' if 'אפיקים' in v['n'] else 'גינה ציבורית', 'פארק' if 'אפיקים' in v['n'] else 'גינה ציבורית', 'v', 90)

# names and equipment from the municipality's accessibility page. The point of each row was checked against its address: an existing
# playground next to it, the municipal park or the municipal garden areas of that name, or the address itself
GARD = collections.defaultdict(list)
for a, g in gis('gard'):
    if str(a['Sivug_Mikum']) == '1' and a['GardenName']:
        r = [Pf(q[1], q[0]) for q in g['rings'][0][:-1]]
        GARD[clean(a['GardenName'])].append((a['Shape__Area'] or 1, centroid(r)))


def gard(n):
    v = GARD[n]; w = sum(k for k, _ in v)
    q = (sum(k * c[0] for k, c in v) / w, sum(k * c[1] for k, c in v) / w)
    return q + (max(math.dist(q, c) for _, c in v),)


AT = {'גן יאיר': (-943, 861), 'קיבוץ גלויות': (-1083, 609), 'חטיבת עציוני': (-1686, -176), 'האורן': (-1379, -87), 'פארק הידידות': (-1168, -243), 'דקל': (-1255, -587),
      'אשחר': (-1347, -978), 'הרב עובדיה יוסף': (-702, -1048), 'שוהם': (-374, -23), 'האודם': (-304, -102), 'חפץ חיים': (-211, -292), 'שמואל הרואה': (-53, -975),
      'ירושלים': (26, -1184), 'ישעיהו': (-242, -814), 'יהדות דרום אפריקה': (-395, 522)}
AREA = {'ביל"ו': 'רחוב ביל"ו', 'שמשון': 'רחוב שמשון', 'בן איש חי': 'רחוב בן איש חי', 'בית וגן': 'דרך בית וגן'}
plays = [p for p in pts if p['c'] == 'play']
notplaced = []
for n, ad, pl, sport, fit in rows('playgrounds.tsv'):
    if pl != '1':
        continue
    t = ' ו'.join(['לפי העירייה: מתקני משחק'] + (['מגרש ספורט'] if sport == '1' else []) + (['מכשירי כושר'] if fit == '1' else []))
    nm = 'גן שעשועים ' + re.sub('^גן ', '', n)
    d = dict(n=nm, a=ad, t=t)
    if n in AT:
        p = min(plays, key=lambda p: math.dist(AT[n], (p['x'], p['y'])))
        assert math.dist(AT[n], (p['x'], p['y'])) < 3, n
        p.update(d); p['chk'] = 1
    else:
        g, src = geocode(ad), None
        if n in AREA:
            q = gard(AREA[n]); print('playground from garden areas', n, [round(k) for k in q], 'from the address', g and round(math.dist(q[:2], g[:2])), g and g[2])
            q, apx = q[:2], 3
        elif n in ('גן יוני', 'צדקיהו', 'מבצע חירם'):
            b = {'גן יוני': 'גן יוני', 'צדקיהו': 'גן יהושפט'}.get(n)
            p = next(p for p in pts if p['c'] == 'garden' and (p['n'] == b if b else math.dist((p['x'], p['y']), g[:2]) < 40))
            q, apx = (p['x'] + 6, p['y']), None
        elif n == 'צאלון':
            q, apx = g[:2], 3
        else:
            notplaced.append(n); continue
        near = min(math.dist(q, (p['x'], p['y'])) for p in plays)
        print('   playground added', n, 'nearest other', round(near))
        add({'c': 'play', 'x': round(q[0]), 'y': round(q[1]), **d, 'src': 'mu', 'approx': apx})
print('playgrounds', sum(p['c'] == 'play' for p in pts), 'municipal rows without a point', notplaced)

# ---------- community ----------
OK = 'https://www.ofektivi.org.il/'
for n, a, ph, t, h, web, q in [
        ('אופקטיבי, מתנ"ס אופקים', 'השקד 6', '08-9926604', 'מתנ"ס: חוגים, תרבות, צהרונים ומעונות יום', 'מוקד רישום: א׳, ג׳, ד׳ 08:30-19:00 | ב׳, ה׳ 08:30-17:00', OK, None),
        ('הספרייה העירונית', 'השקד, ליד המתנ"ס', '08-9924287', 'ספרייה עם ספריית ילדים, מנוי ללא עלות', 'א׳, ג׳, ה׳ 09:00-12:00, 16:00-18:45 | ב׳, ד׳ 16:00-18:45', OK + 'ספרייה-עירונית-ומרכז-למידה/', 'ספריה עירונית'),
        ('המרכז לגיל הרך', 'אליהו גולומב 11א', '08-9923725', 'מרכז לגיל הרך, לידה עד 9 ומשפחותיהם: משחקייה, סדנאות והדרכת הורים', '', '', None),
        ('מרכז נטע, יחידה התפתחותית', 'משה שרת 7', '08-9923725', 'התפתחות הילד, לידה עד 9, במימון קופות החולים: ריפוי בעיסוק, קלינאות תקשורת, פיזיותרפיה וטיפול רגשי', '', '', None),
        ('מרכז משפחות', 'אבוחצירא 27', '', 'מרכז פעילות לילד ולמשפחה', '', '', None)]:
    g = geocode(a) if not q else next(P(g['y'], g['x']) + (0, '') for a_, g in gis('inst') if clean(a_['USG_SP_NAM']) == q)
    print('community', n, a, g)
    x, y = spread(round(g[0]), round(g[1]))
    add({'c': 'comm', 'x': x, 'y': y, 'n': n, 'a': a, 'ph': ph, 't': t, 'h': h, 'web': web, 'src': 'mu', 'approx': g[2] or None, 'dev': 1 if 'התפתח' in t or 'לגיל הרך' in n else None, 'ages': 'לידה עד 9' if 'לידה עד 9' in t else None})
for v in GM:
    if v['k'] == 'poi' and v['n'] in ('מרכז קהילתי פיס', 'מרכז קהילתי - עמנואל רובין', 'מועדון פיס לילד ולמשפחה'):
        if math.dist(P(v['lat'], v['lon']), (-737, 371)) < 15:
            continue   # the same building as המרכז לגיל הרך
        add({'c': 'comm', 'x': P(v['lat'], v['lon'])[0], 'y': P(v['lat'], v['lon'])[1], 'n': v['n'].replace(' - ', ' '), 't': 'מרכז קהילתי', 'src': 'v'})
for e in ov('bnd.json'):
    if (e.get('tags') or {}).get('name') == 'הבית של שימי':
        x, y = ctr(e)
        add({'c': 'comm', 'x': x, 'y': y, 'n': 'הבית של שימי', 't': 'מרכז קהילתי למשפחות', 'src': 'o', 'chk': 1})

# ---------- shelters: the municipal map, with the two lists on the municipal site ----------
BAD = {'17': 'פסול', '80': 'לא שמיש', '82': 'לא שמיש', '83': 'לא שמיש', '84': 'לא שמיש'}
SITE = set('18 19 21 22 26 29 31 35 38 41 43 47 48 50 63 68 75 76 77 79 81 86'.split()) | set('1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 20 23 27 32 33 36 37 37א 42 47 49 51 52 53 54 55 56 57 58 59 60 61 64 66 67 69 70 71 72 73 74'.split())
AD = {'28': 'השקד 6', '37א': "שד' הרצל", '63': 'שכונת הרי"ף, ליד הגנים', '64': 'שכונת הרי"ף, רחוב אצ"ל', '61': 'שכונת הרי"ף, רחוב ההגנה', '68': 'שכונת הרי"ף, רחוב טרומפלדור', '65': 'שכונת הרי"ף, רחבת הלח"י',
      '52': 'אלישע, פינת אליהו התשבי', '47': 'טיילת הרי"ף', '75': 'השוק העירוני הישן', '50': 'הרמב"ם', '49': 'הרמב"ם', '81': 'נחושתן', '86': "ז'בוטינסקי", '48': "שד' הרצל 24", '66': 'שמשון 3, ליד המקווה', '60': 'אסא', '22': 'קיבוץ גלויות', '31': 'קיבוץ גלויות', '76': 'הפלדה 8'}
seen = {}
for a, g in gis('miklut'):
    no = {'371': '37א'}.get(str(a['ShelterNo']), str(a['ShelterNo']))
    q = P(g['y'], g['x'])
    if no in BAD:
        print('shelter not shown', no, BAD[no]); continue
    if no in seen:
        print('same number twice', no, round(math.dist(q, seen[no])), 'm apart'); continue
    seen[no] = q
    x, y = spread(*q)
    add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מקלט ציבורי ' + no, 'a': AD.get(no) or re.sub('^אבוחצירה', 'אבוחצירא', clean(a['Address'])),
         't': ('מקלט דו שימושי' if any('דו שימושי' in str(v) for v in a.values()) else 'מקלט ציבורי') + {'עליון': ', עילי', 'תחתון': ', תת קרקעי'}.get(a['Uperlower'], ''), 'src': 'g'})
print('on the site lists, not on the map', SITE - set(seen), 'on the map only', set(seen) - SITE)
gmsh = [(v['n'], P(v['lat'], v['lon'])) for v in GM if v['k'] == 'poi' and re.match('מקלט ציבורי', v['n'])]
SH = [(p['x'], p['y']) for p in pts if p['c'] == 'shelter']
print('GovMap shelters over 80 m from the municipal ones', [(n, q, round(min(math.dist(q, s) for s in SH))) for n, q in gmsh if min(math.dist(q, s) for s in SH) > 80])
mg = []
for v in GM:
    if v['k'] == 'poi' and v['n'] == 'מיגונית':
        q = P(v['lat'], v['lon'])
        if all(math.dist(q, m) > 8 for m in mg) and add({'c': 'shelter', 'x': q[0], 'y': q[1], 'n': 'מיגונית', 't': 'מיגונית', 'src': 'v'}):
            mg.append(q)
print('protected bins', len(mg))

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
