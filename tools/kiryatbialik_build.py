"""Build the Kiryat Bialik data and walk blocks from raw sources.
Usage: python3 tools/kiryatbialik_build.py RAW_DIR OUT_DIR   (needs pyproj)
Sources, collected on 31.12.2026:
- qbialik.org.il (the municipal website, read in a browser, blocked from the cloud): gans.tsv (kindergartens of 2026-2027 by area, with
  type, address and phone), shelters.tsv, the list of protected bins, daycare list, community centres.
- gis_*.json: the municipal data on ArcGIS Online (services-eu1.arcgis.com/6Z57enkOpCuGEfyu): kindergarten points and codes, neighbourhoods,
  boundary, institutions. The service also exposes staff names, mobiles and emails: they were never saved and must not be added.
- plays.tsv, dogs.tsv: playgrounds and dog parks from the municipal GIS (v5.gis-net.co.il/v5/K_Biyaliq, layers 38 and 53).
- reg.json: Education Ministry registry (data.gov.il, mosdot_edu). meonot.json: supervised daycares, code 95000, without manager names.
- tipot_all.json: Health Ministry stations. govmap.json: GovMap address search.
- hw.json, gr.json: OpenStreetMap, clipped from the shared Haifa bay extract.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib
from pyproj import Transformer

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 32.8420, 35.0920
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


# ---------- boundary: the municipal jurisdiction polygon ----------
BR = [[Pf(p[1], p[0]) for p in r] for r in gis('14')[0]['geometry']['rings']]
BR = [[p for i, p in enumerate(r) if i < len(r) - 1 or p != r[0]] for r in BR]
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
    v['n'] = re.sub(r'\s*קריית ביאליק\s*$', '', clean(v['t']))
POI_EL = ov('gr.json')


def ctr(e):
    if 'lat' in e:
        return P(e['lat'], e['lon'])
    c, b = e.get('center'), e.get('bounds')
    return P(c['lat'], c['lon']) if c else P((b['minlat'] + b['maxlat']) / 2, (b['minlon'] + b['maxlon']) / 2) if b else None


def centroid(r):
    a = cx = cy = 0
    for (x1, y1), (x2, y2) in zip(r, r[1:] + r[:1]):
        w = x1 * y2 - x2 * y1
        a += w; cx += (x1 + x2) * w; cy += (y1 + y2) * w
    return (cx / (3 * a), cy / (3 * a)) if abs(a) > 1e-6 else r[0]


HP, hoods = [], []
for f in gis('1'):
    n = {'ביאליק הותיקה': 'ביאליק הוותיקה', 'קרית שמריהו': 'קריית שמריהו'}.get(clean(f['attributes']['name']), clean(f['attributes']['name']))
    r = [Pf(p[1], p[0]) for p in f['geometry']['rings'][0]]
    if 'תעשי' in n:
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
SAME = """שדרות ירושלים=ירושלים=שד ירושלים=שד' ירושלים|העלייה=העליה|הפלמ"ח=פלמ"ח=פלמח|קרן קיימת לישראל=קק"ל=קקל|חיים וייסבורג=חיים ויסבורג=ויסבורג חיים
הנרייטה סאלד=הנרייטה סולד=סאלד=הנרייטה סאלד|מרטין בובר=בובר|יקינטון=יקינתון|שדרות ויצמן=ויצמן=שדרות וייצמן=וייצמן|שדרות בן גוריון=בן גוריון=שדרות דוד בן גוריון|שדרות המייסדים=המייסדים|גיורא יוספטל=גיורא|יהודה בורלא=בורלא
שדרות הבנים=הבנים|סמטת הנרקיסים=שביל הנרקיסים|דרך עכו=עכו|שדרות הרצל=הרצל|נחום היימן=נחום הימן|לוחמי הגטאות=לוחמי הגיטאות|שדרות רבין=רבין=שד רבין=שד' רבין"""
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
for l in open(os.path.join(RAW, 'house_b36.txt'), encoding='utf-8'):   # two streets GovMap does not know, from the municipal house numbers
    st, v = l.strip().split(':')
    for q in v.split(','):
        h, a, b = q.split(' ')
        addr[st][h] = P(32.8 + int(b, 36) / 1e5, 35.05 + int(a, 36) / 1e5)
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
print('GovMap: streets', len(addr), 'numbers', gm_new, 'repeated', len(gm_diff))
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
streets = {k: v for k, v in streets.items() if k not in drop and k not in ('חיים', 'גשר הולכי רגל', 'מטרונית קו כחול', 'עלייה לחניון עילי לא מקורה', 'עכו - חיפה', 'עוקף קריות', 'שביל המרגנית')}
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
REG = [r for r in json.load(open(os.path.join(RAW, 'reg.json'), encoding='utf-8'))['result']['records'] if r['SHEM_RASHUT'] == 'קרית ביאליק']
RK = {str(r['SEMEL_MOSAD']): r for r in REG if r['TEUR_TAT_SUG_MISGERET'] == 'גן ילדים'}

# kindergartens: the municipal list of 2026-2027; the point and the code from the municipal data, stream and type from the registry
nk = lambda n: re.sub(r"[\"'\s]", '', re.sub(r'^(גן|גו)\s+', '', clean(n)))
nk2 = lambda n: re.sub('^ה', '', nk(n))
GG = {nk2(f['attributes']['F____']): f for f in gis('10')}
CODE = {'זמיר': '776690', 'מעיין': '776682', 'נופר': '650507', 'סול': '815357', 'קלרינט': '815365', 'לילך': '815381', 'הגפן': '', 'הדר': '', 'כלי קשת': ''}
TY = {'ט': ('3,4', 'ממלכתי', 0), 'ח': ('5', 'ממלכתי', 0), 'טד': ('3,4', 'ממלכתי דתי', 0), 'חד': ('5', 'ממלכתי דתי', 0), 'בנים': ('3,4,5', 'חרדי, בנים', 0), 'בנות': ('3,4,5', 'חרדי, בנות', 0),
      'חמ': (None, 'ממלכתי, חינוך מיוחד: התפתחותי', 1), 'ASD': (None, 'ממלכתי, חינוך מיוחד: תקשורת', 1)}
base = lambda a: re.sub(r'(?<=\d)[א-ת]$', '', a)
rows, area = [], ''
for l in open(os.path.join(RAW, 'gans.tsv'), encoding='utf-8'):
    l = l.rstrip('\n')
    if l.startswith('#'):
        area = {'קרית שמריהו': 'קריית שמריהו', 'דרום': 'ביאליק דרום'}.get(l[1:], l[1:]); continue
    n, t, a, ph = l.split('|')
    if n == 'הזית':   # the municipal page repeats the address and phone of "אלונים ב'"; the municipal data and the registry agree on this one
        a, ph = 'הזית 4', '8703093'
    rows.append([n, t, a, ph, area])
GP, sib = {}, {}
for n, t, a, ph, ar in rows:
    f = GG.get(nk2(n)); g = geocode(a)
    if f and f.get('geometry') and not isinstance(f['geometry']['x'], str):
        xy = P(f['geometry']['y'], f['geometry']['x'])
        d = round(math.dist(xy, g[:2])) if g else None
        if d is not None and d > 120:
            print('gan far from its address:', n, a, '| municipal data:', f['attributes']['F_____'], d, 'm, approx', g[2])
        if d is None or d <= 260 or g[2] == 3:
            GP[n] = xy; sib.setdefault(base(a), xy)
seen = set()
for n, t, a, ph, ar in rows:
    f = GG.get(nk2(n))
    sem = CODE[n] if n in CODE else clean(f['attributes']['F___'])
    r = RK.get(sem)
    age, meg, sp = TY[t]
    if sem:
        seen.add(sem)
        if not r:
            print('code not in the registry:', n, sem)
        elif (r['TEUR_SUG_CHINUCH'] == 'מיוחד') != bool(sp) or r['TEUR_PIKOH1'] not in meg or (nk2(r['SHEM_MOSAD']) != nk2(n)):
            print('registry differs:', n, sem, r['SHEM_MOSAD'], r['TEUR_PIKOH1'], r['TEUR_SUG_CHINUCH'])
    ap = None
    xy = GP.get(n) or sib.get(base(a))
    if not xy:
        g = geocode(a); xy, ap = g[:2], g[2] or None
        print('gan by address:', n, a, g)
    x, y = spread(*xy)
    add({'c': 'gan', 'x': x, 'y': y, 'n': n if n.startswith('ה') and n in ('הבוסתן',) else 'גן ' + n, 'a': a, 'ph': phone(ph if ph.startswith('0') or not ph else '04-' + ph), 'meg': meg,
         'age': age, 'num': sem, 'src': 'g', 'sp': sp or None, 'zn': ar, 'approx': ap})
REGA = {'239798': ('כוכב נולד', 'הגליל 26'), '792994': ('גן אחדות, חב"ד', ''), '425561': ('גן עדנה', ''), '647610': ('גן בית וגל', 'חרמון 9'), '815373': ('גן דקל', ''), '815340': ('גן אופרה', 'עפרה חזה')}
for sem, r in RK.items():
    if sem in seen:
        continue
    n, a = REGA[sem]
    priv = 'רשמי' != r['TEUR_MAMAD']
    sp = r['TEUR_SUG_CHINUCH'] == 'מיוחד'
    xy = sib['עפרה חזה 4'] if sem == '815340' else ITM(r['X'], r['Y'])
    x, y = spread(*xy)
    print('registry only', sem, r['SHEM_MOSAD'], r['TEUR_MAMAD'], r['TEUR_STATUS_GEOCODE'])
    add({'c': 'gan', 'x': x, 'y': y, 'n': n, 'a': a, 'meg': r['TEUR_PIKOH1'] + (', חינוך מיוחד' if sp else ''), 'num': sem, 'src': 'e2', 'sp': 1 if sp else None, 'approx': 3 if sem == '815340' else 2,
         'zn': 'לא לפי אזור. גן מוכר שאינו רשמי' if priv else 'לא מופיע ברשימת הגנים של העירייה. לבירור: מחלקת הגיל הרך'})

# daycares: Education Ministry (code 95000), placed by address, else by the ministry registry point
M = [m for m in json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8')) if m['codE_YISHUV_MISGERET'] == 95000]
RD = {str(r['SEMEL_MOSAD']): ITM(r['X'], r['Y']) for r in REG if r['TEUR_TAT_SUG_MISGERET'] == 'מעון יום'}
print('registry daycares that the supervised list does not have:', sorted(set(RD) - {str(m['semeL_MISGERET_IRGUNIT']) for m in M}))
DN = {'50476': 'מעון ערמונים, נעמת', '67843': 'מעון פסגות נאות מרגלית', '80309': 'בית וגל', '10241': 'בית וגל', '12367': 'גן של אהבה', '96495': 'הגן הקסום', '54940': 'מעון הרקפות, נאות מרגלית',
      '50468': 'מעון הפרפר', '88302': 'כוכב נולד, פעוטות ובוגרים', '12266': 'כוכב נולד, תינוקות', '68494': 'מעון חיה', '10703': 'מעון תווים', '68783': 'מעון נאות מרגלית', '78659': 'מעון עדנה', '83600': 'מעון עדנה',
      '50484': 'מעון שחפים, נעמת'}
for m in sorted(M, key=lambda m: m['semeL_MISGERET_IRGUNIT']):
    sem = str(m['semeL_MISGERET_IRGUNIT'])
    st = clean(m['rechoV_MISGERET'])
    a = {'10703': 'נתיב השירה 1', '12367': 'שביל הנרקיסים 1'}.get(sem) or (FIX.get(st, st) + ' ' + str(m['mispaR_BAIT'] or '')).strip()
    g = geocode(a); q = RD.get(sem)
    if sem == '50468':   # no house numbers on this boulevard; the municipal data has the building
        q = P(32.8410, 35.09384); g = None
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
    if clean(t.get('addressComments')) and clean(t['addressComments']) not in ad:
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

# playgrounds: the municipal list first, then OpenStreetMap and GovMap for the rest
KG = [(p['x'], p['y']) for p in pts if p['c'] == 'gan']
tsv = lambda f: [l.rstrip('\n').split('|') for l in open(os.path.join(RAW, f), encoding='utf-8') if l.strip()]
play_pts, g_pts = [], []


def add_play(x, y, n, src, gap, **kw):
    if any(math.dist((x, y), q) < gap for q in play_pts):
        return
    if add({'c': 'play', 'x': round(x), 'y': round(y), 'n': n or 'גן שעשועים', 'src': src, **kw}):
        play_pts.append((x, y))


for n, a, la, lo in tsv('plays.tsv'):
    add_play(*P(float(la), float(lo)), n, 'g', 1, a=a)
print('municipal playgrounds', len(play_pts))
POI = [{'t': e['tags'], 'xy': ctr(e)} for e in POI_EL if not e.get('rel') and ctr(e) and e.get('tags')]
for src, L in (('o', [(e['xy'], clean(e['t'].get('name:he') or e['t'].get('name'))) for e in POI if e['t'].get('leisure') == 'playground' and e['t'].get('access') not in ('private', 'no')]),
               ('v', [(P(v['lat'], v['lon']), '') for v in GM if v['n'] == 'מגרש משחקים'])):
    for xy, n in L:
        if any(math.dist(xy, q) < 30 for q in KG):
            continue
        add_play(*xy, n if re.search('[א-ת]', n) else '', src, 60)


# gardens: municipal dog parks, then OpenStreetMap parks (named first) and GovMap
def add_garden(x, y, n, t, src, gap):
    if any(math.dist((x, y), q) < gap for q in g_pts):
        return
    if add({'c': 'garden', 'x': round(x), 'y': round(y), 'n': n, 't': t, 'src': src}):
        g_pts.append((x, y))


for n, la, lo in tsv('dogs.tsv'):
    add_garden(*P(float(la), float(lo)), n, 'גינת כלבים', 'g', 1)
raw_g = [(e['t'], e['xy']) for e in POI if e['t'].get('leisure') in ('park', 'garden', 'dog_park')]
for t, (x, y) in sorted(raw_g, key=lambda q: not q[0].get('name')):
    nm = clean(t.get('name:he') or t.get('name'))
    if t['leisure'] == 'garden' and not nm or t.get('access') in ('private', 'no'):
        continue
    dog = t['leisure'] == 'dog_park'
    nm = nm if re.search('[א-ת]', nm) else 'גינת כלבים' if dog else 'גינה ציבורית'
    nm = {'סיגליות\\חצב': 'גינה ציבורית, סיגליות', 'מגרש משחקים \\ חיים': 'גינה ציבורית, חיים וייסבורג'}.get(nm, 'מתחם הספורטיון' if nm.startswith('מתחם ספורטיון') else nm)
    add_garden(x, y, nm, 'גינת כלבים' if dog else 'טיילת' if nm.startswith('טיילת') else 'פארק' if nm.startswith('פארק') else 'גינה ציבורית', 'o', 40)
print('GovMap other places', collections.Counter(v['n'] for v in GM if v['k'] not in ('address', 'street')).most_common(60))
for v in GM:
    if v['n'] in ('גן ציבורי', 'פארק ציבורי'):
        add_garden(*P(v['lat'], v['lon']), 'גינה ציבורית', 'גינה ציבורית', 'v', 60)

# community
MQ = 'https://www.mqb.org.il/'
COMM = [
    {'n': 'המרכז הרב תכליתי', 'at': (32.83477, 35.09152), 't': 'מרכז קהילתי, הנהלת רשת המתנ"סים', 'a': 'דפנה 56', 'ph': '04-9096261', 'h': 'א׳ עד ה׳ 08:30-19:00'},
    {'n': 'אשכול פיס', 'at': (32.83396, 35.09110), 't': 'מרכז קהילתי', 'a': 'דפנה 52', 'ph': '04-9128341'},
    {'n': 'מרכז קהילתי נאות אפק', 'at': (32.85282, 35.10434), 't': 'מרכז קהילתי', 'a': 'נעמי שמר 19', 'ph': '04-9096266', 'h': 'א׳ עד ה׳ 15:00-19:00'},
    {'n': 'מועדון עופרים', 'at': (32.81471, 35.07888), 't': 'מרכז קהילתי', 'a': 'ההגנה 12', 'ph': '04-9096294', 'h': 'א׳ עד ה׳ 09:00-13:00, 16:30-19:00'},
    {'n': 'מועדון דן', 'at': (32.83951, 35.08989), 't': 'מרכז קהילתי', 'a': 'דן 2', 'ph': '04-9096261', 'h': 'א׳ עד ה׳ 08:30-12:00, 14:00-19:00'},
    {'n': 'מרכז קהילתי גבעת הרקפות', 'at': (32.83500, 35.10205), 't': 'מרכז קהילתי', 'a': 'לוטם 6', 'ph': '04-9096273', 'h': 'א׳ עד ה׳ 15:30-19:00'},
    {'n': 'מרכז קהילתי צור שלום, בית לגדול טוב', 'at': None, 't': 'מרכז קהילתי', 'a': 'לוחמי הגטאות 2', 'ph': '04-9128341', 'h': 'א׳ עד ה׳ 08:30-19:00'},
    {'n': 'הספרייה העירונית', 'at': (32.82819, 35.08490), 't': 'ספרייה', 'a': 'אפרים 30', 'web': 'https://qbialik.org.il/'}]
for c in COMM:
    c['src'] = 'g'; c.setdefault('web', MQ)
    g = geocode(c['a']); print('comm', c['n'], g, c['at'] and g and round(math.dist(P(*c['at']), g[:2])))
for c in COMM:
    xy = P(*c['at']) if c.get('at') else geocode(c['a'])[:2]
    x, y = spread(*xy)
    add({'c': 'comm', 'x': x, 'y': y, 'n': c['n'], 'a': c.get('a', ''), 'ph': c.get('ph', ''), 't': c['t'], 'h': c.get('h', ''), 'chug': c.get('chug', ''), 'web': c.get('web', ''), 'src': c['src']})

# public shelters: the municipal list; protected bins: the public list on the municipal website, placed by address or by the kindergarten
for num, a, la, lo in tsv('shelters.tsv'):
    x, y = P(float(la), float(lo)); g = geocode(a)
    if g and math.dist((x, y), g[:2]) > 100:
        print('shelter far from its address', num, a, round(math.dist((x, y), g[:2])), g[2])
    add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מקלט ' + num, 'a': a, 't': 'מקלט ציבורי', 'src': 'g'})
add({'c': 'shelter', **dict(zip('xy', geocode('דפנה 43')[:2])), 'n': 'מקלט הבונים, קונסרבטוריון', 'a': 'דפנה 43', 't': 'מקלט ציבורי', 'src': 'g', 'approx': geocode('דפנה 43')[2] or None})
for n, a in (('אורט דפנה', 'דפנה 52'), ('בית ספר ביאליק', 'הנרייטה סאלד 24'), ('אורט ביאליק', 'ניר עם 3'), ('אורט אפק', 'דרור 6'), ('גן ניצנים', 'ניצנים 12'),
             ('גן העצמאות', 'אשר 2'), ('גן גלים', 'הפרטיזנים 7א'), ('גן צורים', 'חיים וייסבורג 93'), ('גן רקפות', 'הנרייטה סאלד 17')):
    g = (sib[base(a)] + (0,)) if n.startswith('גן ') else geocode(a)
    print('bin', n, a, g)
    x, y = spread(*g[:2])
    add({'c': 'shelter', 'x': x, 'y': y, 'n': ('2 מיגוניות, ליד ' if n in ('אורט דפנה', 'בית ספר ביאליק') else 'מיגונית, ליד ') + n, 'a': a, 't': 'מיגונית, לפי העירייה', 'src': 'g', 'approx': g[2] or None})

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
