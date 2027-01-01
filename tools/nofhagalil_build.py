"""Build the Nof HaGalil data and walk blocks from raw sources.
Usage: python3 tools/nofhagalil_build.py RAW_DIR OUT_DIR   (needs pyproj, numpy, scipy and shapely)
Sources, collected on 1.1.2027:
- gis_*.json: public layers of the municipal ArcGIS Online map (services1.arcgis.com/aNzvrLxjvQddMgHb), reachable from the cloud:
  addresses (2026), neighbourhoods, kindergartens and daycares (2025), playgrounds (2024), parks (2021), dog parks (2025), shelters,
  community centres (2023). The kindergarten layer names staff and the neighbourhood layer names supervisors: both were removed
  from the files and must not be added. The shelter layer names tenants: not used.
- ganim.tsv: the municipal registration booklet for 2027-28 (nof-hagalil.muni.il/uploads/n/1798465066.7050.pdf, pages 12 and 13).
  Page 12 is a picture and was read by eye. The registration streets of the same page are in STREETS below.
- registry.json: the Education Ministry registry (data.gov.il, code 1061), kindergartens and daycares.
- meonot.json (Education Ministry daycares, code 10611) and tipot_all.json (Health Ministry stations).
- hw.json, gr.json, bnd.json: OpenStreetMap, bbox 32.665,35.27,32.765,35.385. Boundary: relation 1383760.
Names of staff are not in the files and must not be added.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib
from pyproj import Transformer

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 32.7120, 35.3240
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


# ---------- boundary: OSM relation, all the parts and the hole (even-odd) ----------
def rings(rel):
    segs = [[(p['lat'], p['lon']) for p in m['geometry']] for m in rel['members'] if m['type'] == 'way' and m.get('geometry')]
    out = []
    while segs:
        r = segs.pop(0)
        while r[0] != r[-1]:
            i = next(i for i, s in enumerate(segs) if r[-1] in (s[0], s[-1]))
            s = segs.pop(i)
            r += s[1:] if s[0] == r[-1] else s[::-1][1:]
        out.append(r)
    return out


BR = [[Pf(*p) for p in r[:-1]] for r in rings(next(e for e in ov('bnd.json') if e['id'] == 1383760))]
BR.sort(key=len, reverse=True)
inside = lambda x, y: sum(pip(x, y, r) for r in BR) % 2 == 1
bx = [p[0] for r in BR for p in r]; by = [p[1] for r in BR for p in r]
BB = (min(bx) - 600, min(by) - 600, max(bx) + 600, max(by) + 600)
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
gis = lambda n: [f for f in json.load(open(os.path.join(RAW, 'gis_%s.json' % n), encoding='utf-8')) if f.get('geometry')]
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


# ---------- neighbourhoods: municipal polygons ----------
HN = {'רמת גולדה מאיר': 'הר יונה, רמת גולדה מאיר', 'הר יונה ג': 'הר יונה ג׳'}
NOH = re.compile('תעשי|תע"ש|מסחרי|עלמין|שפרינצק|מול תבור')
HP, IND, hoods = [], [], []
for f in gis('hoods'):
    n = re.sub('^שכונת ', '', clean(f['attributes']['name']))
    rs = [[P(b, a) for a, b in r] for r in f['geometry']['rings']]
    if NOH.search(n):
        IND.append(rs); continue
    HP.append((HN.get(n, n), rs))
    x, y = centroid(max(rs, key=len)[:-1])
    hoods.append([HN.get(n, n), round(x), round(y)])
hood_at = lambda x, y: next((n for n, rs in HP if sum(pip(x, y, r) for r in rs) % 2), None)
in_ind = lambda x, y: any(sum(pip(x, y, r) for r in rs) % 2 for rs in IND)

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


# ---------- address index: the municipal address layer ----------
FIX = {'החמניות': 'חמניות', 'סמ גומא': 'סמטת הגומא', 'הרב אהרן ליב שטימן': 'הרב שטיינמן', 'הרב שטינמן': 'הרב שטיינמן', 'קדושת אהרון': 'קדושת אהרן', 
       'שושנים': 'השושנים', 'שדרות השושנים': 'השושנים', 'חבצלת': 'החבצלת', 'שקמה': 'השקמה', 'חצב': 'החצב', 'דרך החטיבה': 'דרך החטיבות', 'החטיבות': 'דרך החטיבות', 'תבור': 'מנחם אריאב', 'אריאב': 'מנחם אריאב',
       'גלבוע': 'מנחם אריאב', 'הגליל': 'דרך הגליל', 'המוכתר מוהאנה': 'המוכתר מוהנא', 'סיתונית': 'סיתוונית', 'שטיינמאן': 'הרב שטיינמן', 'שטיינמן': 'הרב שטיינמן', 'הגיבעה': 'הגבעה',
       'אלונים': 'האלונים', 'תאנה': 'התאנה', 'גפן': 'הגפן', 'הרב אהרן ליב שטימ': 'הרב שטיינמן'}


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
for f in gis('addr'):
    at = f['attributes']
    a = clean(at['street'])
    if not a or a in ('<Null>', 'לא ידוע') or not at['num']:
        continue
    L_ = at['let'] if re.fullmatch('[א-ת]', at['let'] or '') else ''
    x, y = P(f['geometry']['y'], f['geometry']['x'])
    if inside(x, y) or dist_to_boundary(x, y) < 60:
        addr[FIX.get(a, a)].setdefault(str(at['num']) + L_, (x, y))
for e in O['hw']:
    nm = clean(e['tg'].get('name:he') or e['tg'].get('name'))
    nm = FIX.get(nm, nm)
    if not nm or not re.search('[א-ת]', nm) or re.search('^(כביש|כיכר|שביל|טיילת|ואדי|דרך גבעת|דרך חיץ|מערת|ירידה|א[לב]? |אום |ואדי|כרם|סאפוריה|איכסל|רואוס|מרג|טיילת|קריית|קרית|מגרש|גינת|דרך נוף|חיפה|רח׳)', nm) or nm in addr or nm in streets or len(e['g']) < 2 or key(nm) in {key(k) for k in addr}:
        continue
    q = [Pf(a, b) for a, b in e['g']]
    x, y = q[len(q) // 2]
    if inside(x, y):
        streets[nm] = [round(x), round(y)]
AK = [key(k) for k in addr]
drop = [k for k in streets if difflib.get_close_matches(key(k), AK, n=1, cutoff=0.86)]
print('street spellings dropped:', drop, 'kept:', [k for k in streets if k not in drop])
streets = {k.replace("'דרך נופית 'יער", 'דרך נופית יער'): v for k, v in streets.items() if k not in drop}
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

# ---------- kindergartens ----------
TO84 = Transformer.from_crs(2039, 4326, always_xy=True)
ITM = lambda x, y: P(*TO84.transform(float(x), float(y))[::-1])
GP = collections.defaultdict(list)     # the municipal map, by name
for f in gis('gan'):
    at = f['attributes']
    GP[re.sub(r'["״]', '', clean(at['Remarks']))].append((P(f['geometry']['y'], f['geometry']['x']), clean(at['STREET_N']) + ' ' + clean(at['build_new']).strip("'"), at))
GN = {'גן חמניות': 'גן החמניות', 'גן שקמה': 'גן שיקמה', 'גן צבר': 'גנון צבר', 'גנון ניצן': '', 'גן צלף': '', 'גנון עליה': 'גנון עליה', 'גן הר יונה 03': ''}
BELZ, HAREDI = P(32.72915, 35.34883), P(32.72918, 35.34702)     # the two clusters of the municipal map
ZN = {'bg': 'שכונת בן גוריון, לפי רשימת הרחובות', 'sh': 'שכונת שלום, לפי רשימת הרחובות', 'sp': 'שכונת ספיר, לפי רשימת הרחובות', 'zv': 'שכונת זאב, לפי רשימת הרחובות',
      'no': 'שכונה צפונית, לפי רשימת הרחובות', 'hy': 'הר יונה, לפי רשימת הרחובות', 'd0': 'אוכלוסייה דתית מכל העיר, חוץ מהר יונה', 'd1': 'אוכלוסייה דתית מהשכונה הדרומית ומהצפונית',
      'd2': 'אוכלוסייה דתית, זרם תורני', 'd3': 'אוכלוסייה דתית מהר יונה', 'a1': 'החברה הערבית, שכונה דרומית', 'a2': 'החברה הערבית, שכונה צפונית ודרומית. קדימות לתושבי הכרמים',
      'a3': 'החברה הערבית, הר יונה', 'sl': 'רק לנרשמים למסגרת של״מ', 'h': 'לא משויך לאזור בחוברת הרישום'}
SLM = 'מסגרת של״מ עד 17:00, גם בחופשות ועד אמצע אוגוסט. כ־800 ש״ח לחודש, לפי חוברת הרישום. נפתחת רק כשיש מספיק נרשמים'
LISTED, KS = set(), []
d_ = lambda a, b: round(math.dist(a[:2], b[:2])) if a and b else None
for n, sem, a, ph, age, meg, grp, note in rows('ganim.tsv'):
    r = REGI.get(sem)
    LISTED.add(sem)
    gm = GP.get(re.sub(r'["״]', '', GN.get(n, n)) or None)
    mp = BELZ if 'בעלזא' in meg else HAREDI if a.endswith('מבעלזא 13') else gm[0][0] if gm else None
    g, q = geocode(a), ITM(r['X'], r['Y']) if r else None
    # the municipal point when it is near the booklet's address, then the address
    if mp and (not g or g[2] or math.dist(mp, g[:2]) < 130):
        xy, apx, how = mp, 0, 'map'
    else:
        xy, apx, how = g[:2], g[2], 'address'
    print('gan', n, a, how, apx, 'map-address', d_(mp, g), 'registry', d_(xy, q), '' if r else 'NOT IN REGISTRY')
    sp = note == 'sp'
    if r and sp != (r['TEUR_SUG_CHINUCH'] == 'מיוחד'):
        print('  special education differs', n)
    x, y = spread(round(xy[0]), round(xy[1]))
    add({'c': 'gan', 'x': x, 'y': y, 'n': n, 'a': a, 'num': sem, 'ph': ph, 'age': '' if sp else age, 'src': 'g', 'sp': 1 if sp else None, 'zn': ZN[grp],
         'meg': ('חינוך מיוחד, ' if sp else '') + meg, 'aft': SLM if note == 'slm' else None, 'approx': apx or None, 'hood': hood_at(x, y)})
# special education: not in the booklet. Registry, with the address and phone of the municipal map when the two agree
SPG = {'524041': 'גן לבנה', '500439': 'גן נורית', '409383': 'גן סוניה', '236992': 'גן ציבעוני', '627539': 'גן אלון', '653683': 'גן לוטם', '762351': 'גן סחלב', '762377': 'גן יסמין', '617597': 'גן דקל'}     # the map's גן רקפת is a regular kindergarten at another address
for sem, r in sorted(REGI.items()):
    if r['TEUR_TAT_SUG_MISGERET'] != 'גן ילדים' or sem in LISTED:
        continue
    n = 'גן ' + re.sub(r'^גן (טיפולי |מיוחד )?', '', clean(r['SHEM_MOSAD']))
    q = ITM(r['X'], r['Y'])
    gm = GP.get(SPG.get(sem))
    good = 'גבוהה' in r['RAMAT_DIYUK_MIKUM'] and 'מרכז רחוב' not in r['TEUR_STATUS_GEOCODE']
    ok = gm and (d_(gm[0][0], q) < 250 or not good)
    print('special', n, sem, r['TEUR_PIKOH1'], r['TEUR_SUG_CHINUCH'], 'map', gm and gm[0][1], d_(gm[0][0], q) if gm else None, r['TEUR_STATUS_GEOCODE'], 'near', sorted((round(math.dist(q, xy)), st, h) for st, v in addr.items() for h, xy in v.items())[:2])
    xy = gm[0][0] if ok else q
    x, y = spread(*xy)
    add({'c': 'gan', 'x': x, 'y': y, 'n': n, 'a': FIX.get(gm[0][1], gm[0][1]) if ok else '', 'ph': phone(gm[0][2]['phone_1']) if ok else '', 'num': sem, 'src': 'e2', 'sp': 1 if r['TEUR_SUG_CHINUCH'] == 'מיוחד' else None,
         'meg': ('חינוך מיוחד, ' if r['TEUR_SUG_CHINUCH'] == 'מיוחד' else '') + r['TEUR_PIKOH1'] + ('. גן טיפולי' if 'טיפולי' in r['SHEM_MOSAD'] else ''), 'zn': 'לא מופיע בחוברת הרישום של העירייה', 'approx': None if ok or good else 3, 'hood': hood_at(x, y)})

# ---------- daycares: Education Ministry (code 10611), then the ones that only the municipal map has ----------
DC = {'50666': ('מעון יום רותם/מורן', 'רותם, מורן'), '72827': ('מעון הקטנטנים שלנו', 'הר יונה, מלב אל לב'), '10403': ('משפחתון חיבוקי', 'חיבוקי'), '10667': ('משפחתון חיפושית', 'חיפושית'),
      '50559': ('מעון שושנים (טליס)', 'טליס, שושנים'), '97287': ('מעון אהבתיה', 'מעון אהבתיה'), '72371': ('מעון זורח', 'מעון פונפונים'), '67629': ('מעון עופרים', 'עופרים'),
      '97972': ('משפחתון כוכבים', 'פעוטון הכוכבים'), '50567': ('מעון תירוש (ראסל)', 'ראסל, תירוש'), '67686': ('מעון רבקה', 'רבקה')}
for m in sorted(json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8')), key=lambda m: str(m['semeL_MISGERET_IRGUNIT'])):
    sem = str(m['semeL_MISGERET_IRGUNIT'])
    nm_, n = DC[sem]
    st_ = clean(m['rechoV_MISGERET'])
    a = FIX.get(st_, st_) + ' ' + str(m['mispaR_BAIT'])
    g, mp, r = geocode(a), GP[nm_][0], REGI.get(sem)
    q = ITM(r['X'], r['Y']) if r else None
    # where the two disagree by more than 130 m the ministry's address wins: its list is the newer one
    xy, apx = (g[:2], g[2]) if g and math.dist(g[:2], mp[0]) > 130 else (mp[0], 0)
    print('daycare', n, a, 'map address', mp[1], 'map-address', d_(mp[0], g), g and g[2], 'registry', d_(xy, q))
    x, y = spread(round(xy[0]), round(xy[1]))
    add({'c': 'daycare', 'x': x, 'y': y, 'n': n, 'a': a, 'sem': sem, 'src': 'e', 'approx': apx or None, 't': 'מעון יום בפיקוח משרד החינוך', 'st': clean(m['teuR_STATUS_RISHUY']), 'own': clean(m['sheM_BAALUT']),
         'ph': phone(str(m.get('kidomeT_TELEPHONE') or '') + str(m['telephonE_MAON'] or '')), 'rec': 1 if m.get('semeL_MAON_KLKALA_MEHASAVA') else None,
         'warn': 1 if 'צו הפסקה' in (m.get('teuR_SHLAV_TIPUL') or '') else None, 'hood': hood_at(x, y)})
for nm_, n, t in [('מעון יום שיקומי', 'מעון יום שיקומי', 'מעון יום שיקומי, אגף הרווחה ומשרד הבריאות'), ('מעון תכלת מרדכי', 'מעון תכלת מרדכי', ''), ('מעון גאולה', 'מעון גאולה', '')]:
    xy, a, at = GP[nm_][0]
    x, y = spread(*xy)
    add({'c': 'daycare', 'x': x, 'y': y, 'n': n, 'a': a, 'src': 'g', 't': (t + '. ' if t else '') + 'לפי מפת העירייה מ־2025, לא ברשימת המעונות שבפיקוח משרד החינוך', 'ph': phone(at['phone_1']), 'hood': hood_at(x, y)})

# ---------- tipat halav: Health Ministry ----------
DAYS = 'אבגדהוש'
TSKIP = {'טיפת חלב ריינה ג\''}     # its remark says that the service is given at station A
TALL = json.load(open(os.path.join(RAW, 'tipot_all.json'), encoding='utf-8'))
TXY = collections.Counter((t.get('xCordinate'), t.get('yCordinate')) for t in TALL)
for t in TALL:
    town = t['cityName'] == 'נוף הגליל'
    if t.get('close') or not t.get('yCordinate') or clean(t['stationName']) in TSKIP:
        continue
    x, y = P(t['yCordinate'], t['xCordinate'])
    if not town and dist_to_boundary(x, y) > 1200:
        continue
    ad = (clean(t['streetName']).strip(' ,') + ' ' + clean(str(t.get('buildingNum') or ''))).strip()
    if not town and not ad and TXY[(t['xCordinate'], t['yCordinate'])] > 2:
        print('station without an address or a point of its own, left out:', t['cityName'], t['stationName']); continue
    if town:
        g = geocode(ad)
        print('tipa', t['stationName'], ad, 'address', g, 'ministry point', (x, y), d_(g, (x, y)))
        if g and not g[2]:
            x, y = map(round, g[:2])
    hrs = []
    for o in t.get('openingTimes') or []:
        iv = ', '.join(w['intervalOfTime'] for w in o.get('workingHours') or [] if w.get('intervalOfTime'))
        if iv and 1 <= o['dayNumber'] <= 7:
            hrs.append(DAYS[o['dayNumber'] - 1] + '׳ ' + iv)
    x, y = spread(x, y)
    p = {'c': 'tipa', 'x': x, 'y': y, 'n': clean(t['stationName']), 'a': ad, 'own': clean(t['ownerShip']), 'ph': clean(t.get('phone1')), 'st': clean(t.get('status')), 'h': ' | '.join(hrs), 'src': 'm', 'hood': hood_at(x, y) if town else None}
    if not town:
        p['out'] = 1; p['oc'] = clean(t['cityName'])
    add(p)

# ---------- playgrounds and gardens: the municipal map, then OpenStreetMap ----------
play_pts, g_pts = [], []
slash = lambda n: re.sub(r'\s*[\\/]\s*', ', ', clean(n))
ACC = [P(f['geometry']['y'], f['geometry']['x']) for f in gis('playacc')]


def add_place(c, lst, x, y, n, t, src, gap, **kw):
    if any(math.dist((x, y), q) < gap for q in lst):
        return
    if add({'c': c, 'x': round(x), 'y': round(y), 'n': n, 't': t, 'src': src, 'hood': hood_at(x, y), **kw}):
        lst.append((x, y)); return 1


used = set()
for f in gis('play'):
    at = f['attributes']
    x, y = P(f['geometry']['y'], f['geometry']['x'])
    acc = min(ACC, key=lambda q: math.dist(q, (x, y)))
    acc = math.dist(acc, (x, y)) < 60
    hn = clean(at['house'])
    st_ = {'הורדים': 'ורדים', 'השיקמה': 'השקמה'}.get(clean(at['street']), clean(at['street']))
    a = '' if '/' in st_ else st_ + (' ' + hn if hn and hn != '98' else '')
    nm_ = slash(at['name']).replace('השיקמה', 'השקמה')
    nm_ = nm_ if nm_.startswith(('פארק', 'הפארק')) else 'גן שעשועים ' + nm_
    nm_ = {'הפארק העירוני-נופארק': 'נופארק, הפארק העירוני', 'גן שעשועים דרך אריאל שרון': 'גן שעשועים ' + a}.get(nm_, nm_)
    if nm_ in used:
        nm_ = 'גן שעשועים ' + (a or slash(st_))
    used.add(nm_)
    add_place('play', play_pts, x, y, nm_, 'מונגש, לפי מפת העירייה מ־2020' if acc else '', 'g', 5, a=a)
print('accessible playgrounds matched', sum(p.get('t', '').startswith('מונגש') for p in pts if p['c'] == 'play'), 'of', len(ACC), [round(min(math.dist(q, p) for p in play_pts)) for q in ACC])
heb = lambda n: n if re.search('[א-ת]', n) else ''
G = [(t, clean(t.get('name:he') or t.get('name')), ctr(e)) for e in POI_EL for t in [e.get('tags') or {}] if ctr(e)]
G.sort(key=lambda q: not q[1])
for t, n, (x, y) in G:
    if t.get('leisure') == 'playground':
        add_place('play', play_pts, x, y, heb(n) or 'גן שעשועים', '', 'o', 45)
PN = {'נופארק-פארק החלומות של נוף הגליל': 'נופארק', 'פארק משחקים עירוני-בן גוריון': 'פארק משחקים עירוני, בן גוריון', 'פארק כלבים הר יונה': 'גינת כלבים הר יונה', 'פארק כלבים מליבו': 'גינת כלבים מליבו', 'פארק כלבים פארק הזיתים': 'גינת כלבים פארק הזיתים'}
for f in gis('park'):
    at = f['attributes']
    n = clean(at['name'])
    add_place('garden', g_pts, *P(f['geometry']['y'], f['geometry']['x']), PN.get(n, n).replace(' - ', ', '), 'פארק עירוני: מתקני משחק, מדשאות, פינת חי ואגם נוי' if 'נופארק' in n else clean(at['type']), 'g', 5)
for f in gis('dog'):
    add_place('garden', g_pts, *P(f['geometry']['y'], f['geometry']['x']), 'גינת כלבים', 'גינת כלבים', 'g', 90)
for t, n, (x, y) in G:
    if t.get('leisure') in ('park', 'garden', 'dog_park') and (heb(n) or t['leisure'] != 'garden'):
        dog = t['leisure'] == 'dog_park'
        add_place('garden', g_pts, x, y, heb(n) or ('גינת כלבים' if dog else 'גינה ציבורית'), 'גינת כלבים' if dog else 'פארק' if n.startswith('פארק') else 'גינה ציבורית', 'o', 60)

# ---------- community: the municipal map and the municipal page of the community centres ----------
CM = {clean(f['attributes']['name']): f for f in gis('comm')}
WEB = 'https://www.nof-hagalil.muni.il/%D7%A8%D7%A9%D7%AA-%D7%94%D7%9E%D7%A8%D7%9B%D7%96%D7%99%D7%9D-%D7%94%D7%A7%D7%94%D7%99%D7%9C%D7%AA%D7%99%D7%99%D7%9D/'
inst = {clean(f['attributes']['name']): [P(b, a) for a, b in f['geometry']['rings'][0]] for f in gis('inst')}
for k, n, t, chug in [
        ('בית לגדול טוב', 'בית לגדול טוב, בגנו', 'מרכז קהילתי לגיל הרך ולמשפחות צעירות', 'מלידה עד כיתה ב׳ עם ההורים: שעות סיפור, ספורט מותאם, יצירה, בישול ומשחקייה'),
        ("ג'ימבורי-מרכז קהילתי גרין", 'מרכז קהילתי גרין, בית חלומותי', 'מרכז קהילתי ומרכז לגיל הרך', 'ג׳ימבורי, יצירה, בישול ושעות סיפור. חוגים ובית ספר למוזיקה ולמחול'),
        ('ספריית גרין', 'ספריית גרין', 'ספרייה עירונית: עברית, ערבית ורוסית', ''),
        ("ספרייה עירונית ברקוביץ'", 'ספרייה עירונית ברקוביץ׳', 'ספרייה עירונית', ''),
        ('מרכז קהילתי -כרמים', 'מרכז קהילתי כרמים', 'מרכז קהילתי לחברה הערבית', 'התעמלות לאימהות ולתינוקות, הרצאות להורים צעירים, שעת סיפור וחוגים לילדים'),
        ('מרכז קהילתי-גורדון', 'מרכז קהילתי גורדון', 'מרכז קהילתי', 'חוגים לילדים: אומנות, אומנויות לחימה וספורט')]:
    f = CM[k]; at = f['attributes']
    x, y = spread(*P(f['geometry']['y'], f['geometry']['x']))
    h = {'א-ה, 8:00-17:00': 'א׳-ה׳ 8:00-17:00', 'א-ה, 14:00-18:00': 'א׳-ה׳ 14:00-18:00'}.get(clean(at['open_hours']), '')
    add({'c': 'comm', 'x': x, 'y': y, 'n': n, 'a': clean(at['street']) + ' ' + clean(at['house']), 'ph': clean(at['phone']), 't': t, 'chug': chug, 'h': h, 'web': WEB, 'src': 'g', 'hood': hood_at(x, y)})
x, y = map(round, centroid(inst['מרכז קהילתי יקניטון'][:-1]))
add({'c': 'comm', 'x': x, 'y': y, 'n': 'מרכז קהילתי יקינטון', 'ph': '04-6467468', 't': 'מרכז קהילתי לספורט ופנאי. הטלפון הוא של הרשת', 'chug': 'אומנויות לחימה לילדים', 'web': WEB, 'src': 'g', 'hood': hood_at(x, y)})
for la, lo, n, a, ph, t in [
        (32.73129, 35.32914, 'תוכנית משפחות, אגף הרווחה', '', '04-6478935', 'פעילות העשרה להורים ולילדים בגיל הרך שאינם במעון, עם מלווה התפתחותית'),
        (32.73141, 35.32906, 'נתיבים להורות, אגף הרווחה', 'כליל החורש 16', '04-6478935', 'ליווי והדרכת הורים, וטיפול רגשי להורה ולילד'),
        (32.70255, 35.32192, 'מכון להתפתחות הילד, מכבי', 'מעלה יצחק 14', '', 'אבחון, טיפול והדרכת הורים, מלידה עד גיל 9')]:
    x, y = spread(*P(la, lo))
    add({'c': 'comm', 'x': x, 'y': y, 'n': n, 'a': a, 'ph': ph, 't': t, 'src': 'g', 'hood': hood_at(x, y)})

# ---------- shelters: the municipal map, 59 ----------
for f in sorted(gis('shel'), key=lambda f: f['attributes']['num']):
    at = f['attributes']
    a = re.sub(r"^רח' ", '', clean(at['addr'])).replace(' ל94', ' ל־94')
    a = re.sub(r'(?<= )ל ?(?=\d)', 'ל־', a)
    lev = clean(at['lev']).split(',')[0]
    x, y = spread(*P(f['geometry']['y'], f['geometry']['x']))
    add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מקלט %d' % at['num'], 'a': a, 't': 'מקלט ציבורי' + (', לפי מפת העירייה מ־2023 חסום ואין גישה' if 'חסום' in clean(at['lev']) else ''), 'lv': lev, 'src': 'g', 'hood': hood_at(x, y)})

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets), list(streets))

# ---------- registration zones ----------
# State (r): the street list of the booklet, by house. Derech HaEmek is today's Derech Ariel Sharon (the school at HaEmek 28 stands at Ariel
# Sharon 28) and Tavor is today's Menachem Ariav (the municipal address layer and the shelter list give both names). Derech HaEmek 12-26 and
# 15-25 are the two sides of one road, so they are read as even and odd. Religious (d) and Arab society (a): the booklet divides them only
# into Har Yona and the rest of the city. A zone is the union of the Voronoi cells of its houses, cut 90 m from them.
import numpy as np
from scipy.spatial import Voronoi
from shapely.geometry import Polygon, Point
from shapely.ops import unary_union

ALL = (0, 10 ** 6, '')
STREETS = {
    'שושנים וסביון': 'עולש|הדר|עירית|סביון|השושנים|הדסים|אורה|החבצלת|צבעוני|ציפורן|דרך החטיבות:12-18|דרך אריאל שרון:12-26e',
    'מורן': 'דרך אריאל שרון:15-25o|השקמה|החצב|חרוד|המורד|יזרעאל:17-9999',
    'הדר': 'תירוש|יזרעאל:1-11|שקד|חרוב|ערבה|ברוש|תמר|ארז|דולב|גנות|לולב|התאנה|מעלה יצחק|האלונים|ורדים|אדמון|דרך הגליל',
    'הדס': 'מרגנית|גלעד|דגנית|חיננית|ירדן|ניצנית',
    'חמניות': 'אגוז|מגידו|איריס|נטופה|שומרון|נרקיסים|חרמון|רימון|הגבעה|גולן|כרמל|אורנים|הצבר|מנחם אריאב|כסולות|עצמון|מירון|כלניות|ציפורי|ארבל|רקפת|לוטם|הגיא|נוף תבור|חמניות|סיוון|הפסגות|סיתוונית|יסמין|יודפת|משעול דבורה|נורית',
    'רימון': 'אשוח|דליה|אלומה|אלמוג|סיגלית|יערה|קורנית|כרכום|כוכבית|הצלף|הגומא|סמטת הגומא|סייפן'}
RULE = collections.defaultdict(list)
for z, L_ in STREETS.items():
    for q in L_.split('|'):
        m = re.match(r'(.*?)(?::(\d+)-(\d+)([eo]?))?$', q)
        assert m.group(1) in addr_out or m.group(1) in streets, q
        RULE[m.group(1)].append((z,) + ((int(m.group(2)), int(m.group(3)), m.group(4)) if m.group(2) else ALL))


def zone_of(kd, st_, n, x, y):
    if in_ind(x, y):
        return None
    if kd == 'r':
        return next((z for z, lo, hi, pr in RULE[st_] if lo <= n <= hi and (not pr or n % 2 == (pr == 'o'))), None)
    hy = y > P(32.7200, LON0)[1]
    return {'d': ('צבר, שקמה, מרגנית, ניצנית ושקד, ובזרם התורני ארבל, ארז ואורן', 'ברוש'), 'a': ('כרמים ועליה', 'ניצן וצלף')}[kd][hy]


uniq = {(x, y): (st_, numkey(h)[0]) for st_, v in reversed(list(addr_out.items())) for h, x, y in v}
S = list(uniq)
town = unary_union([Polygon(q).buffer(0) for q in BR if Polygon(q).area > 1e4][:1] + [Polygon(q).buffer(0) for q in BR[1:] if not Polygon(BR[0]).contains(Polygon(q).representative_point())])
vor = Voronoi(np.array(S + [(sx * 20000, sy * 20000) for sx in (-1, 1) for sy in (-1, 1)], dtype=float))
zones = []
for kd in 'rda':
    cells, none = collections.defaultdict(list), collections.Counter()
    for i, xy in enumerate(S):
        z = zone_of(kd, *uniq[xy], *xy)
        reg = vor.regions[vor.point_region[i]]
        if not z:
            none[uniq[xy][0]] += 1
        elif reg and -1 not in reg:
            cells[z].append(Polygon([vor.vertices[k] for k in reg]).intersection(Point(xy).buffer(90)))
    print('kind', kd, 'houses with no zone', dict(none))
    for z, cl in sorted(cells.items()):
        g = unary_union(cl).buffer(1).buffer(-1).intersection(town).simplify(1)
        polys = [q for q in getattr(g, 'geoms', [g]) if q.area > 20]
        zones.append({'n': 'אזור רישום ' + z, 'city': 'r', 'k': kd, 'r': [enc(list(q.coords)[:-1]) for p in polys for q in [p.exterior] + list(p.interiors)]})
        print('  ', kd, z, len(cl), 'houses', len(polys), 'parts')


def dec(a):
    o = [(a[0], a[1])]
    for i in range(2, len(a), 2):
        o.append((o[-1][0] + a[i], o[-1][1] + a[i + 1]))
    return o


ZD = [(z['k'], z['n'][11:], [dec(r) for r in z['r']]) for z in zones]
zat = lambda x, y, kd: next((n for k, n, rs in ZD if k == kd and sum(pip(x, y, r) for r in rs) % 2), None)
bad = [(kd, q, zat(*xy, kd)) for xy, q in uniq.items() for kd in 'rda' if zat(*xy, kd) != zone_of(kd, *q, *xy)]
print('houses whose zone on the map differs from the table', len(bad), 'of', len(uniq) * 3, bad[:12])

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
