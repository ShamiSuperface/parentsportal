"""Build the Afula data and walk blocks from raw sources.
Usage: python3 tools/afula_build.py RAW_DIR OUT_DIR   (needs pyproj)
Sources, collected on 1.1.2027:
- adr.txt, gis.txt: the municipal Intertown map (up.intertown.co.il/afl/public, WFS), read in a browser because the map server is closed to
  the cloud server. adr.txt: house numbers. gis.txt: shelter points by number, the 2026 gardening survey (gardens and their play or sport
  surfaces), named complexes and the middle of each neighbourhood. The shelters layer has names and phones of contacts: never copied.
- ganim.tsv: the municipal kindergarten list 2025-26. shelters.tsv: the municipal shelter list, July 2024. plays.tsv: the municipal
  playground lists (afula.muni.il/he/135/, /he/614/).
- registry.json: the Education Ministry registry (data.gov.il, mosdot_edu, code 7700), kindergartens and daycares.
- meonot.json (Education Ministry daycares, code 77008) and tipot_all.json (Health Ministry stations).
- govmap.json: GovMap search. hw.json, gr.json, bnd.json: OpenStreetMap, bbox 32.56,35.225,32.66,35.39. Boundary: relation 1380226.
Names of staff are not in the files and must not be added.
Writes data.json and walk.json to OUT_DIR."""

import json, math, sys, re, collections, os, difflib
from pyproj import Transformer

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 32.6100, 35.3050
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


BR = [[Pf(*p) for p in r[:-1]] for r in rings(next(e for e in ov('bnd.json') if e['id'] == 1380226))]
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
    v['n'] = re.sub(r'\s*עפולה\s*$', '', clean(v['t']))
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


# the municipal map
SEC = collections.defaultdict(list)
for l in open(os.path.join(RAW, 'gis.txt'), encoding='utf-8'):
    l = l.rstrip('\n')
    if l.startswith('#'):
        cur = l[1:]
    elif l:
        SEC[cur].append(l.split('|'))
LL = lambda t: P(*map(float, t.split(',')))
# neighbourhood names: the middle of the trees and gardens that the municipal survey writes under each name. No borders, so places do not get one
hoods = [[n, *map(round, LL(q))] for n, k, q in SEC['HOOD'] if 'תעשיה' not in n]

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


# the municipal address layer: one line for each street, steps of 1e-5 degrees from the point before
BY = {}
la, lo = 3260000, 3530000
for l in open(os.path.join(RAW, 'adr.txt'), encoding='utf-8'):
    st, v = l.rstrip('\n').split('=', 1)
    st = clean(st).replace("''", '"').replace('הנרייטה סאלד', 'הנרייטה סולד')   # the spelling of the municipal lists and OpenStreetMap
    for t in v.split(':', 1)[1].split(';'):
        h, a, b = t.split(',')
        la += int(a); lo += int(b)
        x, y = P(la / 1e5, lo / 1e5)
        if inside(x, y) or dist_to_boundary(x, y) < 60:
            BY.setdefault(st, {}).setdefault(h, (x, y))
print('streets', len(BY), 'house numbers', sum(map(len, BY.values())))
CANON = list(BY)
FIX = {'ארלוזורוב': 'שדרות ארלוזורוב', 'מנחם בגין': 'שדרות מנחם בגין', 'קק"ל': 'קרן קיימת לישראל', 'אוסישקין': 'מנחם אוסישקין', 'סולד הנריטה': 'הנרייטה סולד', 'הנרייטה סאלד': 'הנרייטה סולד',
       'האורנים': 'אורנים', 'האופק': 'אופק', 'חריש': 'החריש', 'קטיף': 'הקטיף', 'קציר': 'הקציר', 'ורדה': 'ורדה לרנר', 'שדה יצחק': 'יצחק שדה', 'המלכה אסתר': 'אסתר המלכה',
       'קנמון יעקב': 'יעקב קינמון', 'וולך יונה': 'יונה וולך', 'גולומב אליהו': 'אליהו גולומב', 'ירקוני יפה': 'יפה ירקוני', 'הרב קירשטיין אשר': 'הרב קירשטיין', 'שד רובע יזרעאל': 'שדרות רובע יזרעאל'}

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
streets = {k: v for k, v in streets.items() if k not in drop and k not in ('שרת', 'גולומב', 'מנחם אושיסקין', 'כצלנסון', 'גודרון', 'ביאליק', 'טשרניחובסקי', 'תחנה מרכזית', 'רבי יעקב אבן צור', 'קריית הממשלה', 'צבא ההגנה לישראל')}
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

# kindergartens: the municipal list. The point is the house number in the municipal map, or the ministry's when the list has no number
AT = {'125757': (32.61762, 35.32660), '502252': (32.61762, 35.32660)}   # the list has only the street: the building in the municipal map
AGE = {'H': '5', 'T': '3,4', 'M': '3,4,5'}
LISTED, far = set(), []
for n, a, age, strm, sem, note, sp in rows('ganim.tsv'):
    r = REGI.get(sem)
    LISTED.add(sem)
    a = FIX.get(a, a) if a else ''
    g = geocode(a) if a else None
    q = ITM(r['X'], r['Y']) if r else None
    apx = g[2] if g else 3
    if g and q and math.dist(q, g[:2]) > 150:
        far.append((n, a, apx, round(math.dist(q, g[:2])), r['RAMAT_DIYUK_MIKUM']))
    if sem in AT:
        g, apx = P(*AT[sem]) + (0,), 3
    elif (not g or g[2] == 3) and q and not (g and math.dist(q, g[:2]) > 900):   # the registry is often of an older place, so the point stays marked as approximate
        g, apx = q + (0,), 3
    sp = bool(sp)
    if r and sp != (r['TEUR_SUG_CHINUCH'] == 'מיוחד'):
        print('special education differs:', n, sem, strm, r['TEUR_SUG_CHINUCH'])
    if r and not sp and strm in ('ממלכתי', 'ממלכתי דתי') and r['TEUR_PIKOH1'] != strm:
        print('stream differs:', n, sem, strm, r['TEUR_PIKOH1'])
    if not r:
        print('no registry record:', n, a, g)
    nonof = strm == 'מוכר שאינו רשמי'
    base = STREAM(r) if r else strm
    if nonof:   # several kindergartens of one network: the street tells them apart
        nm = n + (', ' + split_addr(a)[0] if a and ',' not in n else '')
        m = 'חינוך מיוחד, ' + base if sp else base
    elif sp:
        nm, m = n, 'חינוך מיוחד, ' + base + '. ' + strm
    else:
        nm = n
        m = ('ממלכתי חרדי' if strm == 'ממלכתי חרדי' else base) + ('. חב"ד' if strm == 'חב"ד' else '') + ('. ' + note if note else '')
    x, y = spread(round(g[0]), round(g[1]))
    add({'c': 'gan', 'x': x, 'y': y, 'n': nm if nm.startswith(('גן', 'יובלים')) or nonof else 'גן ' + nm, 'a': a, 'num': sem, 'src': 'g', 'sp': 1 if sp else None,
         'age': '' if sp else AGE.get(age, ''), 'approx': apx or None, 'meg': m})
for sem, r in sorted(REGI.items()):
    if r['TEUR_TAT_SUG_MISGERET'] == 'גן ילדים' and sem not in LISTED:
        x, y = spread(*ITM(r['X'], r['Y']))
        n = {'798322': 'גן בנות א׳ 2, עפולה עילית', '798454': 'גן בנים א׳ 2, עפולה עילית'}.get(sem) or 'גן ' + re.sub('^גן ', '', clean(r['SHEM_MOSAD']))
        add({'c': 'gan', 'x': x, 'y': y, 'n': n, 'num': sem, 'src': 'e2', 'sp': 1 if r['TEUR_SUG_CHINUCH'] == 'מיוחד' else None,
             'meg': ('חינוך מיוחד, ' if r['TEUR_SUG_CHINUCH'] == 'מיוחד' else '') + STREAM(r) + '. לא ברשימת הגנים שבאתר העירייה', 'approx': None if 'גבוהה' in r['RAMAT_DIYUK_MIKUM'] else 3})
print('kindergartens far from the ministry point', far)

# daycares: Education Ministry (code 77008)
dc_approx, dc_far = [], []
DN = {'50690': 'נעמ"ת קינמון', '50682': 'תפארת, כרכום', '50674': 'רחל, נוף יזרעאל', '11831': 'צעד ראשון', '69138': "ויז'ניץ, נאות מרגלית", '20271': 'יובלים כורש, בוגרים', '69286': 'יובלים קציר, תינוקות ופעוטות',
      '12264': 'דרך הטף, דרך אמת', '68874': 'נאות מרגלית, ארבע האמהות', '10968': 'נאות מרגלית', '51821': 'מעלות מיכל', '51128': 'ויצ"ו עפולה עילית', '69302': 'אמונה, האירוסים', '55251': 'אמונה, רובע יזרעאל', '68668': 'עילאי', '92080': 'גילבי'}
DA = {}
for m in sorted(json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8')), key=lambda m: str(m['semeL_MISGERET_IRGUNIT'])):
    if m['codE_YISHUV_MISGERET'] != 77008:
        continue
    sem = str(m['semeL_MISGERET_IRGUNIT'])
    st = re.sub(r'^(רח|רחוב|שכ)\s+', '', clean(m['rechoV_MISGERET'])).strip()
    a = DA.get(sem) or (FIX.get(st, st) + ' ' + str(m['mispaR_BAIT'] or '')).strip()
    g = geocode(a)
    r = REGI.get(sem)
    q = ITM(r['X'], r['Y']) if r else None
    apx = g[2] if g else 3
    if g and q and math.dist(q, g[:2]) > 120:
        dc_far.append((clean(m['sheM_MISGERET_IRGUNIT']), a, apx, round(math.dist(q, g[:2])), r['RAMAT_DIYUK_MIKUM']))
    if (not g or g[2]) and q:
        g = q; apx = 0 if 'גבוהה' in r['RAMAT_DIYUK_MIKUM'] else 3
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
# private daycares in the municipal list of supervised daycares (afula.muni.il/he/800/) that the ministry search does not have
for n, a, ph in [('גן גוון', 'ירושלים 22', '054-3515826'), ('ממלכת הטף', 'כלנית 3', '054-4850865'), ('קסם של פעוטון', 'עלייה 15', '050-9802473')]:
    g = geocode(a)
    x, y = spread(round(g[0]), round(g[1]))
    add({'c': 'daycare', 'x': x, 'y': y, 'n': n, 'a': a, 'ph': ph, 'src': 'g', 't': 'מעון פרטי ברשימת העירייה. לא נמצא בחיפוש המעונות של משרד החינוך', 'approx': g[2] or None})
print('daycares approx', dc_approx, 'registry point far from the address', dc_far)
print('registry daycares not in the ministry list', [(s, clean(r['SHEM_MOSAD'])) for s, r in REGI.items() if r['TEUR_TAT_SUG_MISGERET'] != 'גן ילדים' and not any(p.get('sem') == s for p in pts)])

# tipat halav: Health Ministry
DAYS = 'אבגדהוש'
TA = {'5120000310': '', '5120000309': 'וולפסון 22', '5120000311': 'יצחק שדה 1', '5120000009': 'ספיר 10'}
TN = {'5120000310': 'טיפת חלב דרוקר, גבעת המורה', '5120000311': 'טיפת חלב עפולה עילית א\'', '5120000009': 'טיפת חלב תחנת הפארק'}
for t in json.load(open(os.path.join(RAW, 'tipot_all.json'), encoding='utf-8')):
    town = t['code'] in TA
    if not t.get('yCordinate'):
        continue
    ad = (clean(t['streetName']).strip(' ,') + ' ' + clean(str(t.get('buildingNum') or ''))).strip()
    x, y = P(t['yCordinate'], t['xCordinate'])
    if town:
        ad = TA[t['code']]
        if ad:
            g = geocode(ad)
            print('tipa', ad, g, 'from the ministry point', round(math.dist(g[:2], (x, y))))
            x, y = spread(*map(round, g[:2]))
    elif dist_to_boundary(x, y) > 1500 or t.get('close'):
        continue
    by = {}
    for o in t.get('openingTimes') or []:
        iv = ', '.join(w['intervalOfTime'] for w in o.get('workingHours') or [] if w.get('intervalOfTime'))
        if iv and 1 <= o['dayNumber'] <= 7:
            by.setdefault(iv, []).append(o['dayNumber'] - 1)
    hrs = [(DAYS[d[0]] + '׳-' + DAYS[d[-1]] + '׳' if len(d) > 2 and d[-1] - d[0] == len(d) - 1 else ', '.join(DAYS[k] + '׳' for k in d)) + ' ' + iv for iv, d in by.items()]
    p = {'c': 'tipa', 'x': round(x), 'y': round(y), 'n': TN.get(t['code']) or clean(t['stationName']), 'a': ad, 'own': clean(t['ownerShip']), 'ph': clean(t.get('phone1')), 'st': clean(t.get('status')), 'h': ' | '.join(hrs), 'src': 'm',
         'approx': None if ad else 3}
    if not town:
        p['out'] = 1; p['oc'] = clean(t['cityName']); print('tipa out', p['n'], p['oc'])
    add(p)

# playgrounds: the municipal list first, each at the nearest drawn playground to its address. Then OpenStreetMap, GovMap and the play surfaces of the survey
heb = lambda n: n if re.search('[א-ת]', n) else ''
play_pts, g_pts = [], []


def add_place(c, lst, x, y, n, t, src, gap, **kw):
    if any(math.dist((x, y), q) < gap for q in lst):
        return
    if add({'c': c, 'x': round(x), 'y': round(y), 'n': n, 't': t, 'src': src, **kw}):
        lst.append((x, y))


G = [(t, clean(t.get('name:he') or t.get('name')), ctr(e)) for e in {(e['type'], e['id']): e for e in POI_EL}.values() for t in [e.get('tags') or {}] if ctr(e)]
G.sort(key=lambda q: not q[1])
OSMP = [q for t, n, q in G if t.get('leisure') == 'playground']
GMP = [P(v['lat'], v['lon']) for v in GM if v['n'] == 'מגרש משחקים']
GAR = [(n, LL(c), [(LL(q.split(':')[0]), int(q.split(':')[1])) for q in pl.split(';') if q], int(m)) for n, _, _, _, m, c, pl in SEC['GARD']]
SURF = [q for _, _, pl, _ in GAR for q, m in pl]
SNAP = {'גן נסיס': 'גן נסיס', 'גן השכונה': 'גן השכונה (הצופים)', 'גן גאולים': 'גן גאולים', 'גן שלי דדון': 'גן קירשטיין', 'גן קינמון': 'גן קינמון', 'גן ש"י עגנון': 'גן ש"י עגנון', 'גן וולפסון': 'גן וולפסון', 'גן לוטם': 'גן לוטם', 'גן אליהו סויסה': 'גן סויסה',
        'גן סביון': 'גן סביון', 'גן מצדה': 'מצדה', 'גן חצב תחתון': 'חצב פינת האירוסים', 'גן ברני': 'גן ברנולי', 'גן דבורה הנביאה': 'גן בדבורה הנביאה', 'גן שבעת המינים': 'גן שבעת המינים', 'גן ביאליק': 'שצ"פ בביאליק', 'גן האלה': 'גן האלה',
        'גן אח"י אילת': 'גן אח"י אילת', 'גן תרשיש': 'שצ"פ בין תרשיש ללשם'}
PARK = {'הפארק העירוני, מתחם גדולים': (32.61659, 35.31008), 'הפארק העירוני, מתחם קטנים': (32.61614, 35.31025)}   # two playgrounds drawn in the park. Which is which is not known, so the name does not say
used = set()
for n, a, acc in rows('plays.tsv'):
    g = geocode(a)
    gar = next((q for q in GAR if q[0] == SNAP.get(n)), None)
    if n in PARK:
        q, apx, how = P(*PARK[n]), 0, 'park'
    else:
        cand = sorted(((math.dist(q, gar[1] if gar else g[:2]), k, q) for k, S_ in enumerate((OSMP, GMP, SURF)) for q in S_ if q not in used), key=lambda t: (t[0] > 70, t[1] if t[0] <= 70 else t[0]))
        d, k, q = cand[0]
        if d <= (160 if gar else 90 if k < 2 else 60):
            apx, how = 0, ('osm', 'govmap', 'survey')[k] + ' %d' % d
        elif gar:
            q, apx, how = gar[1], 0, 'garden'
        else:
            q, apx, how = g[:2], g[2] or 2, 'address'
    used.add(q)
    print('play', n, a, g and g[2], how, 'from the address', round(math.dist(q, g[:2])))
    park = n in PARK
    if add({'c': 'play', 'x': round(q[0]), 'y': round(q[1]), 'n': 'גן שעשועים, הפארק העירוני' if park else n, 'a': a, 't': ('אחד משני מתחמים בפארק: לגדולים ולקטנים' if park else 'גן שעשועים עירוני') + (', נגיש לפי העירייה' if acc else ''), 'src': 'g', 'approx': apx or None}):
        play_pts.append(q)
for q in OSMP:
    add_place('play', play_pts, *q, 'גן שעשועים', '', 'o', 25)
for q in GMP:
    add_place('play', play_pts, *q, 'גן שעשועים', '', 'v', 60)

# gardens: the municipal survey, the named ones and those with a play or sport surface. Then dog parks and OpenStreetMap
GN = {'אולפנא צביה': 'גינה ליד אולפנת צביה', 'מצדה': 'גינת מצדה', 'פשוש': 'גינת פשוש', 'חצב פינת האירוסים': 'גינת חצב פינת האירוסים', 'גן השכונה (הצופים)': 'גן השכונה', 'קטנטיקט חרצית': 'גינת חרצית', 'קונטיקט': 'גן קונטיקט', 'ספורטק': 'ספורטק עפולה עילית',
      'יעקב דורי': 'גינת יעקב דורי', 'אברהם יפה': 'גינת אברהם יפה', 'התעשיה פינת הרצל': 'גינת התעשייה פינת הרצל', 'סביב בית ספר בן צבי': 'גינה סביב בית ספר בן צבי', 'נחל טבת': 'נחל טבת', 'כניסה לבריגדה': 'גינת הבריגדה',
      'מתחת לפוזנק': 'גינה ליד בית פוזנק', 'ואדי סוקולוב- כצנלסון': 'גינה בין סוקולוב לכצנלסון', 'פארק עירוני': 'הפארק העירוני', 'שצ"פ בביאליק': 'גן ביאליק', 'גן רבי נחמן מברסלב פינת פרדה יזדאו אקלון': 'גינת הרבי נחמן מברסלב',
      'שצ"פ שמיר פינת אקלום צפוני': 'גינת יצחק שמיר פינת אקלום, צפון', 'שצ"פ בשמיר פינת אקלום מערבי': 'גינת יצחק שמיר פינת אקלום, מערב', 'שצ"פ מאחורי קינמון 12': 'גינה ליד קינמון 12', 'גן קירשטיין': 'גן שלי דדון', 'גן בבני ישראל 7': 'גינת בני ישראל', 'גן בדבורה הנביאה': 'גן דבורה הנביאה'}
NB = {'לב העמק', 'מרכז העיר', 'עפולה דרום'}
for n, c, pl, m in GAR:
    if not pl and not re.match('(גן|פארק|נחל|קונטיקט|קטנטיקט|אברהם יפה)', n):
        continue
    nm = GN.get(n) or re.sub('^שצ"פ (ב(?!ין))?', 'גינה ', n)
    nm = re.sub(r'^גינה (?=בין|ליד|מאחורי)', 'גינה ', nm); nm = re.sub(r'^גינה (?!בין|ליד|מאחורי|סביב)', 'גינת ', nm)
    add_place('garden', g_pts, *c, nm, 'פארק' if nm.startswith(('פארק', 'הפארק')) else 'גינה ציבורית', 'g', 10)
for n, a, q in [('גינת כלבים, גן אח"י אילת', '', (32.62987, 35.3250)), ('גינת כלבים, נוף יזרעאל', 'מאחורי אולם הספורט של בית ספר בן צבי', None), ('גינת כלבים, רובע יזרעאל', 'שדרות רובע יזרעאל פינת ספיר', None), ('גינת כלבים, פארק הרכבת', 'ליד בנק הבינלאומי', None)]:
    dogs = [q2 for t, _, q2 in G if t.get('leisure') == 'dog_park']
    q = {'א': P(32.62987, 35.3250), 'נ': P(32.61521, 35.33145), 'פ': P(32.61190, 35.28731)}.get(n.split(', ')[1].replace('גן ', '')[0])
    if q:
        q = min(dogs, key=lambda d: math.dist(d, q)); apx = None
    else:   # the corner: the two closest house numbers of the two streets
        q = min(((math.dist(u, v), u) for u in addr['שדרות רובע יזרעאל'].values() for v in addr['ספיר'].values()))[1]; apx = 2
    add({'c': 'garden', 'x': round(q[0]), 'y': round(q[1]), 'n': n, 'a': a, 't': 'גינת כלבים', 'src': 'g', 'approx': apx})
for t, n, (x, y) in G:
    if t.get('leisure') in ('park', 'garden') and heb(n) and not re.match('שדרת|כיכר|פארק הרכבת|גן ארועים', n):
        near = sorted((math.dist((x, y), (p['x'], p['y'])), p['n']) for p in pts if p['c'] == 'garden')[0]
        k = len(pts)
        add_place('garden', g_pts, x, y, heb(n), 'פארק' if n.startswith('פארק') else 'גינה ציבורית', 'o', 90)
        print('osm garden', n, 'near', round(near[0]), near[1], 'added' if len(pts) > k else '')
for n, _, c in SEC['POI']:
    if re.match('גן - (יש לבנים|אלי כהן|נווה יוסף)', n):
        add_place('garden', g_pts, *LL(c), {'גן - יש לבנים': 'גן יד לבנים'}.get(n, n.replace(' - ', ' ')), 'גינה ציבורית', 'g', 60)

# community: the municipal site. Addresses of the branches: business directories; points: GovMap, OpenStreetMap and the municipal map
for n, a, ph, t, h, web, q, src in [
        ('בית אשכול, מרכז קהילתי', 'קפלן 6', '04-6591005', 'מרכז קהילתי של רשת שחקים: חוגים ופעילות לילדים. כאן גם משרדי הרשת', '', 'https://afula.muni.il/he/159/', (32.63098, 35.32611), 'g'),
        ('בית פוזנק, מרכז קהילתי', 'עליית הנוער 12', '04-6591004', 'מרכז קהילתי של רשת שחקים', '', 'https://afula.muni.il/he/159/', (32.62253, 35.32884), 'g'),
        ('בית ויצ"ו גרוס, מרכז קהילתי', '', '04-6591005', 'מרכז קהילתי של רשת שחקים. הטלפון הוא של משרדי הרשת', '', 'https://afula.muni.il/he/159/', (32.61265, 35.29694), 'g'),
        ('אשכול פיס', 'אגס 4', '04-6404963', 'מרכז פיס לחינוך, למדע ולאמנויות', '', '', (32.61765, 35.28782), 'o'),
        ('הספרייה העירונית, כותר פיס', 'שדרות יצחק רבין 1', '04-6421820', 'ספרייה', 'א׳ 9:00-19:00 | ב׳, ד׳ 15:00-19:00 | ג׳ 9:00-13:00 | ה׳ 9:00-18:00 | ו׳ 9:00-12:00', '', (32.61356, 35.29568), 'g'),
        ('המרכז לילד ולמשפחה', '', '', 'מרכז להורים ולילדים, לפי OpenStreetMap', '', '', (32.61476, 35.29592), 'o')]:
    q = P(*q)
    g = geocode(a) if a else None
    print('comm', n, a, g and (g[2], round(math.dist(g[:2], q))))
    add({'c': 'comm', 'x': round(q[0]), 'y': round(q[1]), 'n': n, 'a': a, 'ph': ph, 't': t, 'h': h, 'web': web, 'src': src})

# shelters: the municipal list of July 2024, at the points of the municipal map by number
GS = {('307/א' if r[0] == '0' else r[0]): r for r in SEC['SHEL']}
for num, a, area in rows('shelters.tsv'):
    r = GS.get(num)
    q = LL(r[4]) if r and r[4] else None
    g = geocode(a) if re.search('[0-9]', a) else None
    apx = None
    if not q:
        g = g or (geocode(a) if num != '225' else None)
        if not g:
            g = {'300': None, '225': P(32.63740, 35.32635) + (3, '')}.get(num)   # the children's village in the municipal map
        if not g:
            print('SHELTER WITHOUT A POINT', num, a); continue
        q, apx = g[:2], g[2] or None
    elif g and math.dist(q, g[:2]) > 300:   # another building in the map: the list is newer
        print('shelter at the address, not at the map point', num, a, r[1]); q, apx = g[:2], g[2] or None
    elif g and math.dist(q, g[:2]) > 120:
        apx = 3
        print('shelter far from its address', num, a, r[1], round(math.dist(q, g[:2])))
    x, y = spread(round(q[0]), round(q[1]))
    add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מקלט ציבורי ' + num, 'a': a, 't': 'מקלט ציבורי, ' + area, 'src': 'g', 'approx': apx})
print('in the map only', [(k, r[1], r[3]) for k, r in GS.items() if k not in {x[0] for x in rows('shelters.tsv')}])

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
