"""Build the Kiryat Motzkin data and walk blocks from raw sources.
Usage: python3 tools/kiryatmotzkin_build.py RAW_DIR OUT_DIR   (needs pyproj)
Sources, collected on 31.12.2026:
- reg.json: the Education Ministry registry of institutions (data.gov.il, resource 2055063b-93e8-4d6a-b2c5-c253d18c0cf6), the list of kindergartens.
- muni_gans.tsv: kindergartens (name, stage, address) from the municipality's accessibility list of public buildings
  (www.kiryat-motzkin.muni.il, page "נגישות מוסדות", no date). The page "רשימת גני הילדים" was a 404 on the day of collection.
- parks.tsv: the municipal pages of the city parks: address and equipment. shelters.tsv: the municipal list of 26 public shelters.
  The municipal shelter map (ArcGIS Online) is switched off, so shelters are placed by address.
- aft.txt: kindergarten afternoon programmes of the community centre network (www.mozkin.org.il), school year 2027-28.
- govmap.json: GovMap address search. meonot_all.json (Education Ministry daycares, code 82008), tipot_all.json (Health Ministry stations).
- hw.json, gr.json, adm.json, ring.json: OpenStreetMap (Overpass), boundary relation 1387964.
Both websites block the cloud and were read in Chrome. Staff names are not in the files and must not be added.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib
from pyproj import Transformer

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 32.8405, 35.0820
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


# ---------- boundary: OpenStreetMap, relation 1387964 (a detached open field in the north is dropped) ----------
load = lambda f: json.load(open(os.path.join(RAW, f), encoding='utf-8'))
RING = [Pf(a, b) for a, b in max(load('ring.json'), key=len)]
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

# ---------- neighbourhoods: OpenStreetMap points ----------
TAIL = r'\s*קריית מוצקין\s*$'
GM = list(load('govmap.json').values())
for v in GM:
    v['n'] = re.sub(TAIL, '', clean(v['t']))
    v['xy'] = P(v['lat'], v['lon'])
POI_EL = [e for e in ov('gr.json') if e.get('tags')]


def ctr(e):
    if 'lat' in e:
        return P(e['lat'], e['lon'])
    g = e.get('geometry') or []
    if not g:
        return None
    la, lo = [p['lat'] for p in g], [p['lon'] for p in g]
    return P((min(la) + max(la)) / 2, (min(lo) + max(lo)) / 2)


hoods = [[clean(e['tags'].get('name:he') or e['tags']['name']), *P(e['lat'], e['lon'])] for e in ov('adm.json') if 'lat' in e and e['tags'].get('place') in ('suburb', 'neighbourhood')]
hoods = [h for h in hoods if inside(h[1], h[2])]
print('hoods', hoods)
hood_at = lambda x, y: ''   # points only, no polygons: a place is not assigned to a neighbourhood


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


def wnorm(w):
    w = w.replace('"', '').replace("'", '')
    return w[1:] if len(w) > 3 and w[0] == 'ה' else w


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'הרב', 'דרך', 'משעול', 'כיכר'}


def key(s):
    ws = [w for w in re.split(r'[\s\-]+', clean(s).replace('״', '"').replace('׳', "'")) if w]
    return ' '.join(sorted(wnorm(w) for w in ws if w.replace("'", '') not in STOP)) or s


addr = collections.defaultdict(dict)
streets = {}
RN = {'יוסף אלמוג': 'יוסף אלמוגי', 'קרן קיימת': 'קרן קיימת לישראל', 'בן גוריון': 'שדרות בן גוריון', 'שדרות בן גוריון': 'שדרות בן גוריון'}
# OpenStreetMap spellings of streets that GovMap has under another name, and names that are not streets
OSM_DUP = {'קרן קיימת', 'אילון הזבולני', 'שדרות גושן', 'שדרות דוד בן גוריון', 'פוגלמן', 'א.ד. גורדון', 'רמז', 'יצחק בן צבי', 'ציגל', 'ספיר', 'נתיב העליה', "דולצ'ין", 'שרת', 'חזני', 'הסופרים', 'הגפן', 'שביל מודיעין', 'מטרונית', 'עכו - חיפה', 'התל'}
for v in GM:
    if v['k'] != 'address':
        continue
    m = re.match(r'^(.*?)\s+(\d+)\s*([א-ת]?)$', v['n'])
    if m and re.search('[א-ת]{2}', m.group(1)) and (inside(*v['xy']) or dist_to_boundary(*v['xy']) < 60):
        addr[RN.get(m.group(1), m.group(1))].setdefault(m.group(2) + m.group(3), v['xy'])
# GovMap keeps some streets under two spellings: the one with more numbers is kept
byk = collections.defaultdict(list)
for st in addr:
    byk[key(st)].append(st)
FIX = {'נתיב הבנים': 'הבנים', 'נתיב העלייה': 'העלייה', 'שביל כלנית': 'כלנית', 'שביל רקפת': 'הרקפת', }
for k, v in byk.items():
    v.sort(key=lambda s: -len(addr[s]))
    for o in v[1:]:
        print('same street:', o, len(addr[o]), '->', v[0], len(addr[v[0]]))
        FIX[o] = v[0]
        for h, q in addr.pop(o).items():
            addr[v[0]].setdefault(h, q)
AK0 = {key(k) for k in addr}
for v in GM:
    if v['k'] == 'street' and v['n'] not in addr and key(v['n']) not in AK0 and re.search('[א-ת]{2}', v['n']) and not re.fullmatch(r"(רח\S*\s*)?[\d/א-ת]{1,3}", v['n']) and inside(*v['xy']):
        streets.setdefault(v['n'], list(v['xy']))
for e in O['hw']:
    nm = clean(e['tg'].get('name:he') or e['tg'].get('name'))
    if not nm or nm in OSM_DUP or not re.search('[א-ת]{2}', nm) or nm in addr or nm in streets or len(e['g']) < 2 or key(nm) in AK0 or key(nm) in {key(k) for k in streets}:
        continue
    x, y = P(*e['g'][len(e['g']) // 2])
    if inside(x, y):
        streets[nm] = [x, y]
AK = [key(k) for k in addr]
drop = [(k, difflib.get_close_matches(key(k), AK, n=1, cutoff=0.88)) for k in streets]
drop = {k: m for k, m in drop if m}
print('street spellings dropped:', drop)
print('streets without numbers:', [k for k in streets if k not in drop])
streets = {k: v for k, v in streets.items() if k not in drop}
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



# kindergartens: the ministry registry; address and stage from the municipal list
TO84 = Transformer.from_crs(2039, 4326, always_xy=True)
REG = [r for r in load('reg.json')['result']['records'] if r['SHEM_RASHUT'] == 'קרית מוצקין']
tsv = lambda f: [ln.split('\t') for ln in open(os.path.join(RAW, f), encoding='utf-8').read().split('\n') if ln.strip()]
MG = {n: (st, a) for n, st, a in tsv('muni_gans.tsv')}
AFT = set(open(os.path.join(RAW, 'aft.txt'), encoding='utf-8').read().strip().split('|'))
AFT_T = 'צהרון של רשת המתנ״סים: ברשימה לתשפ״ח, 1,040 ש״ח לחודש. לפרטים: 04-8306666'


def gn(s):
    s = re.sub(r'["׳״]', '', clean(s)).replace("א'", 'א').replace("ב'", 'ב')
    s = re.sub(r'^גן ילדים\s*-?\s*', '', s)
    s = re.sub(r'^גן ', '', s)
    s = re.sub(r'^(עש|ממד|ממלכתי) ', '', s)
    return {'רחל המשורר': 'רחל המשוררת', 'צביה לבוטקין': 'צביה ב', 'צבייה א': 'צביה א', 'סלי והנרי פירס': 'פירס א', 'נתניהו ב': 'נתניהו ב', 'קורצאק': "קורצ'ק", 'גבירצמן': 'דקל',
            'שטייר': 'ברק', 'בוקסר א': 'בוקסר', 'שקד': 'בית-שקד', 'ברושים': '-', 'ויצמן': '-', 'המכללה הצעירה לגיל הרך': 'המכללה לגיל הרך'}.get(s, s)


GP = collections.defaultdict(list)
for v in GM:
    if v['k'] in ('poi', 'institutes') and v['n'].startswith('גן ילדים') and v['xy'] not in GP[gn(v['n'])]:
        GP[gn(v['n'])].append(v['xy'])
SHOW = {'בית-רימון': 'רימון', 'בית-שקד': 'שקד', "קורצ'ק": "קורצ'אק", 'דקל': 'דקל (גבירצמן)', 'ברק': 'ברק (שטייר)', 'בוקסר': 'בוקסר א', 'ברוש': 'ברוש א', 'המשאלה': 'המשאלה (משאלה א)', 'הארי': 'האר״י'}
STAGE = {'צעירים': '3', 'טרום חובה': '4', 'חובה': '5'}
# the registry (newer) and the undated municipal list name two different places: the registry is used, without the list's address and age
REG_WINS = {'דרור'}
# the list and GovMap agree with each other, and the registry has the point of the kindergartens it was opened with
# (GovMap's point within 150 m of the list's address settles it)
list_wins = lambda g, gp: bool(g and g[2] in (0, 2) and any(math.dist(p, g[:2]) < 150 for p in gp))
seen, gan_log, conflict = set(), [], []
for r in sorted(REG, key=lambda r: r['SHEM_MOSAD']):
    if r['TEUR_TAT_SUG_MISGERET'] != 'גן ילדים':
        continue
    k = gn(r['SHEM_MOSAD'])
    q = P(*TO84.transform(float(r['X']), float(r['Y']))[::-1])
    nofix = 'לא נמצאה' in r['TEUR_SIBAT_STATUS']
    exact = r['TEUR_SIBAT_STATUS'] == 'לפי שכבת הדרכים'
    st, a = MG.get(k, ('', ''))
    g = geocode(a) if a else None
    gp = sorted(GP.get(k, []), key=lambda p: math.dist(p, q if not nofix else (g or p)[:2]))
    lw = k == 'ירושלים' or list_wins(g, gp)
    if g and (k in REG_WINS or not lw and exact and math.dist(q, g[:2]) > (450 if g[2] == 3 else 250)):
        conflict.append((k, a, round(math.dist(q, g[:2]))))
        st, a, g = '', '', None
    seen.add(k)
    if lw and math.dist(q, gp[-1]) > 250:
        gan_log.append((k, 'LIST+GOVMAP WINS', a, round(math.dist(q, gp[-1]))))
        q, exact = min(gp, key=lambda p: math.dist(p, g[:2])), False
    # the point: GovMap's point of the same name if it is near the registry or the address, then the registry, then the address
    ref = [p for p in ([q] if not nofix else []) + ([g[:2]] if g else [])]
    near = [p for p in gp if any(math.dist(p, z) < 220 for z in ref)]
    if near:
        xy, how, apx = near[0], 'govmap', None
    elif exact:
        xy, how, apx = q, 'registry', None
    elif g and g[2] < 3:
        xy, how, apx = g[:2], 'address', g[2] or None
    elif not nofix:
        xy, how, apx = q, 'registry', 3 if g is None or g[2] == 3 else 2
    elif gp:
        xy, how, apx = gp[0], 'govmap only', 3
    else:
        xy, how, apx = (g[:2] if g else q), 'street', 3
    gan_log.append((k, how, apx, a, r['TEUR_SIBAT_STATUS'][:14], round(math.dist(xy, q))))
    sp = r['TEUR_SUG_CHINUCH'] == 'מיוחד'
    ages = '' if sp or st == 'מיוחד' or not st else ','.join(sorted(STAGE[i.strip()] for i in st.split('+')))
    nm = SHOW.get(k, k)
    nm = re.sub(r' ([אב])$', r' \1׳', nm)
    nm = re.sub(r' ([אב])\)$', r' \1׳)', nm)
    x, y = spread(*xy)
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + nm, 'a': a, 'age': ages,
         'meg': ('חינוך מיוחד, ' if sp else '') + r['TEUR_PIKOH1'] + ('. מוכר שאינו רשמי' if 'שאיננו' in r['TEUR_MAMAD'] else ''),
         'num': str(r['SEMEL_MOSAD']), 'src': 'e2', 'sp': 1 if sp else None, 'approx': apx, 'aft': AFT_T if k in AFT else ''})
print('GANS'); [print('  ', q) for q in gan_log]
print('conflicts', conflict)
print('municipal list only (not shown):', sorted(set(MG) - seen), 'afternoon only:', sorted(AFT - seen), 'GovMap only:', sorted(set(GP) - seen))

# daycares: Education Ministry (code 82008), by address, else the ministry registry point
M = load('meonot_all.json')
M = M if isinstance(M, list) else next(v for v in M.values() if isinstance(v, list))
RD = {str(r['SEMEL_MOSAD']): P(*TO84.transform(float(r['X']), float(r['Y']))[::-1]) for r in REG if r['TEUR_TAT_SUG_MISGERET'] == 'מעון יום'}
DST = {'שביל הגפן': 'שביל הגפן', 'העליה': 'העלייה', 'דרך עכו': 'דרך עכו'}
DN = {'93633': 'מעון בראשית', '67694': 'מעון הברושים', '51086': 'מעון הרב קוק', '50609': 'מעון זיידן (אצבעונית)', '94581': 'מעון מגל', '54536': 'מעון נווה קסם', '51144': 'מעון נווה גנים',
      '68395': 'מעון צלילים', '51094': 'מעון קדיש לוז', '51433': 'מעון קריית מוצקין', '50591': 'מעון שיפמן (סנונית)'}
MM = [m for m in M if m['codE_YISHUV_MISGERET'] == 82008]
print('registry daycares not in the supervised list (not shown):', sorted((s, next(r['SHEM_MOSAD'] for r in REG if str(r['SEMEL_MOSAD']) == s)) for s in set(RD) - {str(m['semeL_MISGERET_IRGUNIT']) for m in MM}))
for m in sorted(MM, key=lambda m: m['semeL_MISGERET_IRGUNIT']):
    sem = str(m['semeL_MISGERET_IRGUNIT'])
    a = {'93633': 'מרדכי אנילביץ 7', '90506': 'אהרון 35', '67694': 'זלמן שז"ר 2', '94581': 'פנחס ספיר 9', '68395': 'אהוד מנור 6'}.get(sem) or (clean(m['rechoV_MISGERET']) + ' ' + str(m['mispaR_BAIT'] or '')).strip()
    g = geocode(a); q = RD.get(sem)
    print('daycare', sem, m['sheM_MISGERET_IRGUNIT'], a, g, 'registry', round(math.dist(q, g[:2])) if q and g else q)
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

# tipat halav: Health Ministry, and stations of nearby towns up to 1.5 km (out:1, oc)
DAYS = 'אבגדהוש'
T = load('tipot_all.json')
T = T if isinstance(T, list) else next(v for v in T.values() if isinstance(v, list))
for t in T:
    if t.get('close') or not t.get('yCordinate') or not t.get('xCordinate'):
        continue
    x, y = P(t['yCordinate'], t['xCordinate'])
    ins = inside(x, y)
    if not ins and dist_to_boundary(x, y) > 1500:
        continue
    hrs = []
    for o in t.get('openingTimes') or []:
        iv = ', '.join(w['intervalOfTime'] for w in o.get('workingHours') or [] if w.get('intervalOfTime'))
        if iv and 1 <= o['dayNumber'] <= 7:
            hrs.append(DAYS[o['dayNumber'] - 1] + ' ' + iv)
    ad = (clean(t['streetName']).strip(' ,') + ' ' + clean(str(t.get('buildingNum') or ''))).strip()
    print('tipa', t['stationName'], ad, '|', t.get('addressComments'), 'inside' if ins else t['cityName'], t.get('ownerShip'), t.get('status'), 'by address', geocode(ad) if ins else '', (x, y))
    p = {'c': 'tipa', 'x': x, 'y': y, 'n': clean(t['stationName']), 'a': ad, 'own': clean(t['ownerShip']), 'ph': clean(t.get('phone1')),
         'st': clean(t.get('status')), 'h': ' | '.join(hrs), 'src': 'm'}
    if ins:
        add(p)
    else:
        pts.append({**{k: v for k, v in {**p, 'out': 1, 'oc': clean(t['cityName']).replace('קרית', 'קריית')}.items() if v not in (None, '')}, 'city': 'r'})

# parks and playgrounds: the municipal parks first, with their equipment; then OpenStreetMap and GovMap
play_pts, g_pts = [], []


def add_place(c, lst, x, y, n, t, src, gap, **kw):
    if any(math.dist((x, y), q) < gap for q in lst):
        return False
    if add({'c': c, 'x': round(x), 'y': round(y), 'n': n, 't': t, 'src': src, **kw}):
        lst.append((x, y))
        return True


EL = [(e['tags'], ctr(e)) for e in POI_EL if ctr(e)]
OPLAY = [q for t, q in EL if t.get('leisure') == 'playground']
GPLAY = [v['xy'] for v in GM if v['n'] in ('מגרש משחקים', 'גן שעשועים')]
osm = lambda n: next(q for t, q in EL if n in (clean(t.get('name')), clean(t.get('name:he'))) and t.get('leisure') == 'park')
gmp = lambda n: next(v['xy'] for v in GM if v['n'] == n and v['k'] in ('poi', 'institutes'))
PK = {'פארק דורי': osm('פארק דורי'), 'פארק הגיבורים': osm('The Heroes Square'), 'פארק אריק איינשטיין': osm('פארק אריק איינשטיין'), 'פארק יגאל בשן': osm('פארק יגאל בשן'), 'פארק גולדה': osm('גן גולדה'),
      'פארק הוורדים': gmp('פארק הוורדים'), 'פארק גן העצמאות': osm('גן העצמאות'), 'פארק המסילה': gmp('פארק המסילה'), 'פארק הבנים': gmp('גן - גן הבנים'), 'פארק יהורם גאון': osm('פארק יהורם גאון'),
      'פארק שרון': P(32.835869, 35.084366)}   # the municipal page links to this point
EQ = {'משחקים': 'מתקני משחק', 'כלבים': 'גינת כלבים', 'כושר': 'מתקני כושר', 'קט רגל': 'מגרש קט רגל', 'כדורסל': 'מגרש כדורסל', "נינג'ה": "מתקן נינג'ה"}
parks = []
for n, a, eq in tsv('parks.tsv'):
    g = geocode(a)
    xy = PK.get(n) or g[:2]
    ap = None if n in PK else g[2] or None
    print('park', n, a, xy, 'approx', ap, 'address m', round(math.dist(xy, g[:2])) if g else None, 'playgrounds near', sorted(round(math.dist(xy, q)) for q in OPLAY + GPLAY)[:3])
    eq = [e for e in eq.split(',') if e]
    parks.append((n, a, eq, xy, ap))
    add_place('garden', g_pts, *xy, n, 'פארק' + (': ' + ', '.join(EQ[e] for e in eq) if eq else ''), 'g', 1, a={'צומת צבר': 'דרך עכו, צומת צבר'}.get(a, a), approx=ap)
for n, a, eq, xy, ap in parks:
    if 'משחקים' in eq:
        near = [q for q in OPLAY + GPLAY if math.dist(q, xy) < 110]
        q = min(near, key=lambda q: math.dist(q, xy)) if near else xy
        t = ', '.join(EQ[e] for e in eq if e in ('משחקים', "נינג'ה", 'כושר', 'קט רגל', 'כדורסל'))
        add_place('play', play_pts, *q, n, t, 'g', 1, a=a, approx=None if near else ap)
for src, L in (('v', GPLAY), ('o', OPLAY)):
    for q in L:
        near = min(parks, key=lambda p: math.dist(p[3], q))
        add_place('play', play_pts, *q, near[0] if math.dist(near[3], q) < 90 else 'גן שעשועים', '', src, 60)
for t, (x, y) in sorted([q for q in EL if q[0].get('leisure') in ('park', 'garden', 'dog_park')], key=lambda q: not q[0].get('name')):
    nm = clean(t.get('name:he') or t.get('name'))
    if t['leisure'] == 'garden' and not nm:
        continue
    dog = t['leisure'] == 'dog_park'
    if dog and any('כלבים' in p[2] and math.dist(p[3], (x, y)) < 130 for p in parks):
        continue   # listed with the park
    nm = nm.split(':')[0]
    add_place('garden', g_pts, x, y, nm if re.search('[א-ת]', nm) else 'גינת כלבים' if dog else 'גינה ציבורית', 'גינת כלבים' if dog else 'גינה ציבורית', 'o', 40 if dog else 70)
for v in GM:
    if v['n'] in ('גן ציבורי', 'גן ציבורי שכונתי', 'פארק המייסדים'):
        add_place('garden', g_pts, *v['xy'], 'גינה ציבורית' if v['n'].startswith('גן') else v['n'], 'גינה ציבורית', 'v', 70)
add_place('garden', g_pts, *gmp('חי פארק'), 'חי פארק', 'גן החיות העירוני, ליד האמפי פארק', 'g', 1, a='החשמונאים, ליד האמפי פארק')

# community: municipal pages and list of buildings; points from OpenStreetMap and GovMap
MAT = 'רשת המתנ״סים: חוגים לילדים ולהורים'
SITE = 'https://www.mozkin.org.il/'
osmc = lambda n: next(q for t, q in EL if clean(t.get('name')) == n and t.get('amenity'))
LIBP = osmc('ספרייה עירונית')
for n, a, ph, t, h, chug, web, xy in [
        ('מתנ"ס אלי כהן, מרכז רשת המתנ"סים', 'מורדי הגטאות 17', '04-8306666', MAT, 'מוקד השירות: 08:00-16:00', 'חוגים וצהרוני גנים, בהרשמה באתר הרשת', SITE, None),
        ('מתנ"ס אופירה נבון', 'יוסף אלמוגי 5', '04-8306666', MAT, '', '', SITE, gmp('מרכז קהילתי - קרית מוצקין')),
        ('מתנ"ס גושן', 'קרן קיימת לישראל, מול 16', '04-8306666', MAT, '', '', SITE, osmc('מרכז קהילתי משה גושן')),
        ('מתנ"ס בן גוריון', 'שדרות בן גוריון 76', '04-8306666', MAT, '', '', SITE, None),
        ('אשכול פיס', 'דקר 11', '04-8306666', MAT, '', '', SITE, osmc('אשכול פיס')),
        ('הספרייה העירונית', 'דקר, מול 2', '', 'ספרייה', 'השאלה: א׳, ג׳, ד׳, ה׳ 16:00-19:00 | ב׳ 09:00-12:00, 16:00-19:00', '', 'https://www.kiryat-motzkin.muni.il/230/', LIBP),
        ('משחכייף, בספרייה העירונית', 'דקר, מול 2', '', 'מרכז העשרה לגיל הרך, מגיל חצי שנה עד 6', 'א׳-ה׳ 16:00-19:00 | לתינוקות: ב׳, ג׳, ד׳ 09:00-12:00',
         'משחק, טיפוס וגלישה, שעת סיפור, תיאטרון בובות והפעלות לתינוקות', 'https://www.kiryat-motzkin.muni.il/230/', LIBP)]:
    g = xy or geocode(a)
    print('comm', n, a, g)
    x, y = spread(g[0], g[1])
    add({'c': 'comm', 'x': x, 'y': y, 'n': n, 'a': a, 'ph': ph, 't': t, 'h': h, 'chug': chug, 'web': web, 'src': 'g', 'approx': None if xy else g[2] or None})

# shelters: the municipal list, by address

for num, a, use in tsv('shelters.tsv'):
    g = geocode(a)
    print('shelter', num, a, g)
    x, y = spread(g[0], g[1])
    add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מקלט ' + num, 'a': a, 't': 'מקלט ציבורי' + ('. בשגרה: ' + use if use else ''), 'src': 'g', 'approx': g[2] or None})

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))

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
