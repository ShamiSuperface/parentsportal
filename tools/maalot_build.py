"""Build the Ma'alot-Tarshiha data and walk blocks from raw sources.
Usage: python3 tools/maalot_build.py RAW_DIR OUT_DIR   (needs pyproj)
Sources, collected on 1.1.2027:
- ganim.tsv: the kindergarten lists of Ma'alot and of Tarshiha on the municipal site (maltar.org.il, "מוסדות החינוך בעיר"): age step, stream,
  address, phone. The last column, the ministry's code, was matched here. The site is not open to the cloud server and was read in a browser.
- shelters.tsv: the municipal list of public shelters (PDF from 4.2021 on the same site).
- registry.json: the Education Ministry registry (data.gov.il, town code 1063), without schools.
- govmap.json: GovMap address search. hw.json, gr.json, bnd.json: OpenStreetMap, bbox 32.975,35.225,33.045,35.32. Boundary: relation 1404529.
- meonot.json (Education Ministry daycares, code 10637) and tipot_all.json (Health Ministry stations).
- Community centres and libraries: matnas-mal-tar.org.il and mt.agronplus.org, typed in below.
Names of staff are not in the files and must not be added.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib
from pyproj import Transformer

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 33.0150, 35.2780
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


BR = [[Pf(*p) for p in r[:-1]] for r in rings(next(e for e in ov('bnd.json') if e['id'] == 1404529))]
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
    v['n'] = re.sub(r'\s*מעלות-תרשיחא\s*$', '', clean(v['t']))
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
            hseen.add(v['n']); hoods.append([v['n'].strip("'"), round(x), round(y)])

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
FIX = {'הבנים': 'מעלה הבנים', 'ירושלים': 'שדרות ירושלים', 'המעפילים': 'שדרות מ"ג המעפילים', 'אחוות עמים': 'אחוות העמים', 'בכור אביב': 'בכור האביב', 'יקינטון': 'יקינתון', 'טופח': 'טפח',
       'אל מותנבי': 'אל-מותנבי', 'תופיק אל חכים': 'תאופיק אל-חכים', "ג'ובראן ח'ליל ג'ובראן": "ח'ליל ג'ובראן", "מעלה אל מג'אהד": "מעלה אל-מג'אהד", 'אליא אבו מאדי': 'איליא אבו מאדי', 'שביל אל חרירי': 'אלחרירי',
       'אלוף עוזי נרקיס': 'עוזי נרקיס', 'רב אלוף חיים לסקוב': 'רא"ל חיים לסקוב', 'קרן קיימת לישראל': 'קק"ל', 'קהילת יהודי צרפת': 'קהילת יהדות צרפת', "שד' הגליל": 'שדרות הגליל', "שד' תפן": 'שדרות תפן', 'סיגליות': 'הסיגליות'}


def wnorm(w):
    w = w.replace('"', '').replace("'", '')
    return w[1:] if len(w) > 3 and w[0] == 'ה' else w


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'הרב', 'כיכר'}


def key(s):
    ws = [w for w in re.split(r'[\s\-]+', clean(s).replace('״', '"').replace('׳', "'")) if w]
    return ' '.join(sorted(wnorm(w) for w in ws if w.replace("'", '') not in STOP)) or s


addr = collections.defaultdict(dict)
streets = {}
for a, v in sorted(BY.items()):
    for h, q in v.items():
        addr[FIX.get(a, a)].setdefault(h, q)
# The two towns share street names (Narkis, Yasmin, Tamar). A street in Tarshiha whose name is also in Ma'alot gets "(תרשיחא)"
TAR = lambda x, y: x < -700 and y < 0
for st in list(addr):
    t = {h: q for h, q in addr[st].items() if TAR(*q)}
    if t and len(t) < len(addr[st]):
        addr[st] = {h: q for h, q in addr[st].items() if h not in t}
        addr[st + ' (תרשיחא)'] = t
        print('split between the towns:', st, len(addr[st]), len(t))


def known(nm, x, y):
    """The name is already in the index: near this point, or in the same town (a long street)."""
    k = key(nm)
    if any(TAR(*q) == TAR(x, y) for a in (nm, nm + ' (תרשיחא)') for q in [*addr.get(a, {}).values(), *([streets[a]] if a in streets else [])]):
        return True
    return any(key(a.replace(' (תרשיחא)', '')) == k and min(math.dist(q, (x, y)) for q in v.values()) < 300 for a, v in addr.items()) or \
        any(key(a.replace(' (תרשיחא)', '')) == k and math.dist(q, (x, y)) < 500 for a, q in streets.items())


def street(nm, x, y):
    if known(nm, x, y) or not inside(x, y):
        return
    if nm in addr or nm in streets:
        nm += ' (תרשיחא)' if TAR(x, y) else ' (מעלות)'
        print('same name in the other town:', nm)
    streets.setdefault(nm, [round(x), round(y)])


for e in O['hw']:
    nm = clean(e['tg'].get('name:he') or e['tg'].get('name')).replace('רח׳ ', '')
    nm = FIX.get(nm, nm)
    if not nm or not re.search('[א-ת]', nm) or re.search('^(כביש|כיכר|עוקף|מעקף|נחל |הוואדי|שביל המדרגות)', nm) or len(e['g']) < 2:
        continue
    q = [Pf(a, b) for a, b in e['g']]
    street(nm, *q[len(q) // 2])
for v in GM:
    if v['k'] == 'street':
        street(FIX.get(v['n'], v['n']), *P(v['lat'], v['lon']))
AK = [key(k) for k in addr]
# GovMap's short forms of streets that are in the index with their full name
drop = ['ההר', 'המסגד', 'הפרח', 'א-סוסן', 'המסגדים', 'הגיא', 'הדליה', 'אסיף', 'רימונים', 'תעשייה', 'השקמה']
print('street names close to another:', [(k, difflib.get_close_matches(key(k), AK, n=1, cutoff=0.86)) for k in streets if difflib.get_close_matches(key(k), AK, n=1, cutoff=0.86)])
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

# kindergartens: the municipal list, with a point decided for each place on 1.1.2027
ST = {'m': 'ממלכתי', 'd': 'ממלכתי דתי', 'a': 'ממלכתי ערבי', 'h': 'חרדי', 'hm': 'ממלכתי חרדי', 'o': 'זרם לא צוין'}
# (x, y) in metres on the map, approx (2 = nearby, 3 = estimated). Without an entry the point is the house number in GovMap.
# - sharon/levi eshkol/herzl, zarfat, tidhar 5, tarshiha: GovMap's own points of the kindergartens, which fit the street in the municipal list.
# - keren hayesod 25 and harakefet 1: the house number; GovMap and the ministry put these kindergartens 150 to 340 m away.
# - parpar and malakhim: GovMap has them the other way round. Each shares a phone and a street with a neighbour in the municipal list.
# - paamonim, shoshanim: GovMap's point is 290 m from hashlosha street, which has no house number in the list.
AT = {'חכמת שלמה': (-636, 1378, 2), 'חצב': (-636, 1378, None), 'דקל': (815, 495, None), 'לילך': (817, 502, None), 'יצהר 3, בנות': (243, 260, None), 'יצהר 4, בנות': (243, 260, 2),
      'יצהר 1, בנים': (417, 192, None), 'יצהר 2, בנים': (417, 192, None), 'שקד': (820, 0, None), 'רותם': (820, 0, None), 'איריס': (687, -522, 2), 'דרור': (687, -522, 2),
      'סביון': (985, 170, 3), 'צמרת': (985, 170, 3), 'דורון': (1017, -460, 3), 'אילנות': (1017, -460, 3),
      **{k: (211, 251, 3) for k in ('תלמוד תורה, בנים', 'תלמוד תורה, בנות', 'תלמוד תורה, בנות, טרום חובה')}, 'וולדורף': (-1044, -757, 3),
      'פרפר': (-992, -733, 3), 'פרחים': (-992, -733, None), 'מלאכים': (-1324, -949, 3), 'בולבול': (-1324, -949, None), 'ורדים': (-1606, -1228, None),
      'פעמונים': (-1364, -1175, 3), 'שושנים': (-1364, -1175, 3), 'יסמין': (-1005, -287, None)}
LISTED = set()
for n, ph, a, age, st, note, sp, sem in rows('ganim.tsv'):
    r = REGI.get(sem)
    LISTED.add(sem)
    g = AT[n][:2] if n in AT else geocode(a)
    apx = AT[n][2] if n in AT else g[2]
    q = ITM(r['X'], r['Y']) if r else None
    if q and (apx or math.dist(q, g[:2]) > 120):
        print('GAN', n, '|', a, '| approx', apx, '| ministry distance', round(math.dist(q, g[:2])), r['RAMAT_DIYUK_MIKUM'])
    if r and bool(sp) != (r['TEUR_SUG_CHINUCH'] == 'מיוחד'):
        print('special education differs:', n, r['TEUR_SUG_CHINUCH'])
    if r and st != 'h' and ST[st] != r['TEUR_PIKOH1'] + (' ערבי' if r['TEUR_MIGZAR'] == 'ערבי' else ''):
        print('stream differs:', n, ST[st], r['TEUR_PIKOH1'], r['TEUR_MIGZAR'])
    x, y = spread(round(g[0]), round(g[1]))
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + n, 'a': a, 'ph': ph, 'num': sem, 'src': 'g', 'sp': 1 if sp else None, 'age': age, 'approx': apx or None,
         'meg': ST[st] + (', חינוך מיוחד' if sp else '') + (': ' + note if note and sp else ', ' + note if note else '')})
# registered in the ministry as active, not in the municipal list. zipporen: GovMap's own point, since the ministry has one point for all of Tarshiha
ONLY = {'654376': ('תמר', None, None), '768937': ('רקפת', None, None), '778761': ('אורן', None, None), '778753': ('כלנית', None, None), '509182': ('ציפורן', None, (-1005, -287))}
for sem, r in sorted(REGI.items()):
    if r['TEUR_TAT_SUG_MISGERET'] == 'גן ילדים' and sem not in LISTED:
        n, apx, q = ONLY[sem]
        sp = r['TEUR_SUG_CHINUCH'] == 'מיוחד'
        x, y = spread(*map(round, q or ITM(r['X'], r['Y'])))
        add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + n, 'a': 'תרשיחא' if r['TEUR_MIGZAR'] == 'ערבי' else '', 'num': sem, 'src': 'e2', 'sp': 1 if sp else None, 'approx': apx,
             'meg': r['TEUR_PIKOH1'] + (' ערבי' if r['TEUR_MIGZAR'] == 'ערבי' else '') + (', חינוך מיוחד' if sp else '') + ' (רק במאגר משרד החינוך, לא ברשימת העירייה)'})

# daycares: Education Ministry (code 10637)
dc_approx, dc_far = [], []
DN = {'51045': 'מעון שכונת סביונים', '50179': 'דובדבן מעלות', '72348': 'אורנים', '67926': 'השמש', '54932': 'התקווה', '68163': 'סוא רבינא'}
# own points: see AT. 68163: the ministry writes only "תרשיחא 1"
DAT = {'68163': ('e', 3), '67926': ('e', None), '68478': ('e', None), '89151': ('e', None)}
DA = {'68163': 'תרשיחא, הרחוב לא פורסם', '67926': 'מעלה הברוש 1, תרשיחא', '54932': 'הכנסיות 1, תרשיחא', '68478': 'שדרות הנשיא הרצוג 5', '89151': 'שדרות ירושלים 18', '50179': 'זלמן שז"ר 3'}
for m in sorted(json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8')), key=lambda m: str(m['semeL_MISGERET_IRGUNIT'])):
    if m['codE_YISHUV_MISGERET'] != 10637:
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
    if sem in DAT:
        g, apx = (q, DAT[sem][1]) if DAT[sem][0] == 'e' else DAT[sem]
    elif (not g or g[2]) and q:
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
print('daycares approx', dc_approx, 'registry point far from the address', dc_far)
print('registry daycares not in the ministry list', [(s, clean(r['SHEM_MOSAD'])) for s, r in REGI.items() if r['TEUR_TAT_SUG_MISGERET'] != 'גן ילדים' and not any(p.get('sem') == s for p in pts)])

# tipat halav: Health Ministry
DAYS = 'אבגדהוש'
for t in json.load(open(os.path.join(RAW, 'tipot_all.json'), encoding='utf-8')):
    if not t['yCordinate']:
        continue
    town = t['cityName'] == 'מעלות-תרשיחא'
    ad = (clean(t['streetName']).strip(' ,') + ' ' + clean(str(t.get('buildingNum') or ''))).strip() if t.get('streetName') else clean(t.get('addressComments'))
    q = P(t['yCordinate'], t['xCordinate'])
    if not town and dist_to_boundary(*q) > 1500:
        continue
    g = geocode(ad) if town else None
    if town:
        print('TIPA', t['stationName'], ad, 'approx', g and g[2], 'ministry distance', g and round(math.dist(q, g[:2])))
    x, y = g[:2] if g and not g[2] else q
    hrs = []
    for o in t.get('openingTimes') or []:
        iv = ', '.join(w['intervalOfTime'] + (' (' + clean(w['comments']) + ')' if clean(w.get('comments')) else '') for w in o.get('workingHours') or [] if w.get('intervalOfTime'))
        if iv and 1 <= o['dayNumber'] <= 7:
            hrs.append(DAYS[o['dayNumber'] - 1] + '׳ ' + iv)
    p = {'c': 'tipa', 'x': round(x), 'y': round(y), 'n': clean(t['stationName']), 'a': ad, 'own': clean(t['ownerShip']), 'ph': clean(t.get('phone1')), 'st': clean(t.get('status')), 'h': ' | '.join(hrs), 'src': 'm'}
    if not town:
        p['out'] = 1; p['oc'] = clean(t['cityName'])
    add(p)

# playgrounds and gardens: OpenStreetMap and GovMap. The municipality publishes no list. The Bahai gardens are a visitors' site and not listed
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
for v in GM:
    if v['n'] == 'פארק למשחקים לנכים':
        add_place('play', play_pts, *P(v['lat'], v['lon']), 'גן שעשועים נגיש', '', 'v', 12)
for t, n, (x, y) in G:
    n = {'יקינטון': 'פארק יקינתון'}.get(n, n)
    if t.get('leisure') in ('park', 'garden', 'dog_park') and (heb(n) or t['leisure'] != 'garden'):
        dog = t['leisure'] == 'dog_park'
        n = heb(n) if n != 'גן שעשועים' else ''
        add_place('garden', g_pts, x, y, n or ('גינת כלבים' if dog else 'גינה ציבורית'), 'גינת כלבים' if dog else 'פארק' if n.startswith('פארק') else 'גינה ציבורית', 'o', 40)
for v in GM:
    if v['k'] == 'poi' and re.match(r'(גן|פארק) (?!ילדים|אירועים|חובה|תעשייה|למשחקים|-)', v['n']) or v['n'].startswith('גן - ') or v['n'] in ('גן ציבורי', 'גינה ציבורית'):
        n = re.sub(r'^(גן - |גן ציבורי שכונתי - )', '', v['n'])
        n = n if re.match('גן|פארק|גינ', n) else 'גן ' + n
        n = 'גינה ציבורית' if n in ('גן ציבורי', 'גן ציבורי שכונתי', 'פארק ציבורי', 'פארק עירוני') else n
        q = P(v['lat'], v['lon'])
        near = [p for p in pts if p['c'] == 'garden' and p['n'] == 'גינה ציבורית' and math.dist(q, (p['x'], p['y'])) < 60]
        if near and n != 'גינה ציבורית' and not any(p['n'] == n for p in pts):   # GovMap has the name of a garden that OpenStreetMap drew without one
            min(near, key=lambda p: math.dist(q, (p['x'], p['y'])))['n'] = n
            print('named by GovMap:', n); continue
        add_place('garden', g_pts, *P(v['lat'], v['lon']), n, 'פארק' if n.startswith('פארק') else 'גינה ציבורית', 'v', 40)

# community: the community centres' site, the library's site and the municipal page of the early-childhood centre
M = 'https://www.matnas-mal-tar.org.il/'
for n, a, ph, t, h, web, g in [
        ('מתנ"ס גרס', 'מעלה הבנים 2', '04-8185832', 'מרכז קהילתי: חוגים ואירועים', '', M, (477, -13, 0)),
        ('מתנ"ס לדור ודור', '', '04-6078421', 'מרכז קהילתי', '', M, (659, 463, 0)),
        ('מתנ"ס סביונים', '', '04-6470197', 'מרכז קהילתי', '', M, (78, 894, 0)),
        ('מתנ"ס עתיד תרשיחא', 'כיכר הזיתים, תרשיחא', '', 'מרכז קהילתי', '', M, (-1029, -761, 0)),
        ('המרכז לגיל הרך', 'הארזים 1', '04-6851800', 'מרכז לגיל הרך, לידה עד 6: טיפולים והדרכה, קו ייעוץ טלפוני להורים, עיסוי תינוקות, הכנה ללידה ומפגשים להורים ולילדים', '',
         'https://www.maltar.org.il/%D7%94%D7%9E%D7%A8%D7%9B%D7%96-%D7%9C%D7%92%D7%99%D7%9C-%D7%94%D7%A8%D7%9A/', None),
        ('הספרייה העירונית, מעלות', 'הארזים 2', '04-9979687', 'ספרייה עירונית, ובה שעות סיפור לגיל הרך', 'א׳, ה׳ 14:00-18:00 | ב׳, ד׳ 09:00-12:00', 'https://mt.agronplus.org/', (457, -50, 0)),
        ('הספרייה העירונית, תרשיחא', 'מתנ"ס עתיד תרשיחא, כיכר הזיתים', '04-9974528', 'ספרייה עירונית, רוב הספרים בערבית', 'ב׳-ה׳ 08:00-12:00, 15:00-18:00 | ו׳ 08:00-13:30', M + 'page.php?type=matClass&id=3807', (-1029, -761, 0))]:
    g = g or geocode(a)
    print('COMM', n, a, g)
    x, y = spread(round(g[0]), round(g[1]))
    add({'c': 'comm', 'x': x, 'y': y, 'n': n, 'a': a, 'ph': ph, 't': t, 'h': h, 'web': web, 'src': 'g', 'approx': g[2] or None})

# shelters: the municipal list. The point is GovMap's numbered shelter when it is within 100 m of the address, otherwise the house number.
# SP: decided by hand where the number appears twice in GovMap or the list has no house number. hasigaliyot (61 to 71): GovMap's numbers
# are shifted by one or more along the street, so the addresses are used. 19: GovMap's point is 212 m from the address
SP = {1: (594, -237), 3: (768, -269), 8: (743, 75), 16: (338, -6), 20: (289, 158), 21: (614, -154), 26: (936, 429), 28: (858, 613), 50: (-852, -230), 56: (1095, -153)}
GS, GU = collections.defaultdict(list), []
for v in GM:
    if 'מקלט' in v['n']:
        m = re.search(r' (\d+)$', v['n'])
        q = tuple(map(round, P(v['lat'], v['lon'])))
        GS[int(m.group(1))].append(q) if m else GU.append((v['n'], q))
SH, NOPT = [], []
for num, a, d in rows('shelters.tsv'):
    num = int(num)
    g = geocode(a) if re.search(r'\d', a) else None
    near = [q for q in GS[num] if g and (g[2] or math.dist(q, g[:2]) < 100)]
    q = SP.get(num) or ((g[:2] if g and not g[2] else None) if 61 <= num <= 71 or num == 19 else near[0] if near else g[:2] if g and not g[2] else None)
    if not q:
        NOPT.append((num, a, d, GS[num])); continue
    SH.append(tuple(map(round, q)))
    x, y = spread(*map(round, q))
    add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מקלט ציבורי ' + str(num), 'a': a, 't': d or 'מקלט ציבורי, לפי רשימת העירייה', 'src': 'g'})
print('municipal shelters without a point', NOPT)
for n, q in sorted(set(GU)):   # GovMap's shelters that have no number: most of Tarshiha is here
    if min(math.dist(q, w) for w in SH) < 45:
        continue
    SH.append(q)
    t = 'בית הספר היסודי תרשיחא' if 'תרשיחא' in n else 'בית ספר הראשונים' if 'הראשונים' in n else ''
    x, y = spread(*q)
    add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מקלט ציבורי', 't': t, 'src': 'v'})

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
