"""Build the Nesher data and walk blocks from raw sources.
Usage: python3 tools/nesher_build.py RAW_DIR OUT_DIR   (needs pyproj)
Sources, collected on 31.12.2026:
- gis.txt: points from the municipal map (up.intertown.co.il/nsr/public, WFS layers nsr_general: kindergarden23, Playgrounds, dogs_park,
  miklatzipori, Neighborhood), read in a browser. The map also holds staff names and keys of shelters: never copy them.
- ganim.txt: kindergarten list from www.nesher.muni.il (name, ministry code, address, phone). The page also names school principals: not copied.
- reg.json: Education Ministry registry (data.gov.il, mosdot_edu, city code 2500): stream, special education, codes, points.
- meonot.json (Education Ministry daycares, code 25007) and tipot_all.json (Health Ministry stations).
- govmap.json: GovMap address search. hw.json, gr.json, ring.json: OpenStreetMap, one shared download for the Haifa area.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib
from pyproj import Transformer

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 32.7690, 35.0390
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


SEC = collections.defaultdict(list)
for ln in open(os.path.join(RAW, 'gis.txt'), encoding='utf-8'):
    ln = ln.rstrip('\n')
    if ln.startswith('#'):
        cur = ln[1:]
    elif ln:
        SEC[cur].append(ln)
gis = lambda k: [ln.split('|')[:-1] + [Pf(*map(float, ln.split('|')[-1].split(',')[::-1]))] for ln in SEC[k]]


# ---------- boundary: OpenStreetMap relation 1387889 ----------
def join_ring(rel):
    segs = [[(p['lat'], p['lon']) for p in m['geometry']] for m in rel['members'] if m['type'] == 'way' and m['role'] == 'outer']
    rings = []
    while segs:
        r = segs.pop(0)
        while r[0] != r[-1]:
            for i, g in enumerate(segs):
                if g[0] == r[-1]:
                    r += segs.pop(i)[1:]; break
                if g[-1] == r[-1]:
                    r += segs.pop(i)[::-1][1:]; break
            else:
                raise SystemExit('open boundary ring')
        rings.append(r[:-1])
    return rings


BR = [[Pf(a, b) for a, b in r] for r in join_ring(json.load(open(os.path.join(RAW, 'ring.json'), encoding='utf-8')))]
BR.sort(key=len, reverse=True)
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
    v['n'] = re.sub(r'\s*נשר\s*$', '', clean(v['t']))
POI_EL = ov('gr.json')


def ctr(e):
    if 'lat' in e:
        return P(e['lat'], e['lon'])
    g = e.get('geometry')
    return P(sum(p['lat'] for p in g) / len(g), sum(p['lon'] for p in g) / len(g)) if g else None


def centroid(r):
    a = cx = cy = 0
    for (x1, y1), (x2, y2) in zip(r, r[1:] + r[:1]):
        w = x1 * y2 - x2 * y1
        a += w; cx += (x1 + x2) * w; cy += (y1 + y2) * w
    return (cx / (3 * a), cy / (3 * a)) if abs(a) > 1e-6 else r[0]


HP, hoods = [], []
for ln in SEC['hood']:
    n = re.match(r'[^\d-]+', ln).group().strip()
    r = [Pf(32.7 + int(b) / 1e5, 35 + int(a) / 1e5) for a, b in re.findall(r'(-?\d+),(-?\d+)', ln)]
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

NOT_ST = {'קו 300', 'מטרונית', 'מעבר ברמן', 'הקצר'}   # bus lines and short links, not streets
labels_src = [q for q in labels_src if q[0] not in NOT_ST]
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


# ---------- address index: GovMap ----------
def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


# one spelling for each street
SAME = """הוורדים=הורדים=ורדים|הוותיקים=הותיקים=ותיקים|אורח חיים=אורח החיים|אברהם פרץ=פרץ|המצפה=מצפה|נתיב הנובל=נתיב נתיב הנובל=הנובל|קיבוץ גלויות=קבוץ גלויות
הרב מרדכי בר מוחא=בר מוחא=הרב בר מוחא=מרדכי בר מוחא|העלייה=העליה|התעשייה=התעשיה|דרך בר יהודה=בר יהודה"""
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
    if h in addr[st] and math.dist(addr[st][h], (x, y)) > 60:
        print('two points for one address', st, h, round(math.dist(addr[st][h], (x, y))))
    addr[st].setdefault(h, (x, y))
addr = {k: v for k, v in addr.items() if v}
AKS = {key(k) for k in addr}
for e in O['hw']:
    nm = clean(e['tg'].get('name:he') or e['tg'].get('name'))
    nm = FIX.get(nm, nm)
    if nm in NOT_ST:
        continue
    if not nm or not re.search('[א-ת]', nm) or nm in addr or nm in streets or len(e['g']) < 2 or key(nm) in AKS:
        continue
    q = [Pf(a, b) for a, b in e['g']]
    x, y = q[len(q) // 2]
    if inside(x, y):
        streets[nm] = [round(x), round(y)]
drop = [k for k in streets if difflib.get_close_matches(key(k), list(AKS), n=1, cutoff=0.86)]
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
REG = [r for r in json.load(open(os.path.join(RAW, 'reg.json'), encoding='utf-8'))['result']['records'] if r['ISV_SHEM_ISHUV'] == 'נשר']
RK = {str(r['SEMEL_MOSAD']): r for r in REG if r['TEUR_TAT_SUG_MISGERET'] == 'גן ילדים'}

# kindergartens: the list on the municipal website, placed by the municipal map; where the address changed since the map, by the ministry point
KP = {r[0]: r[1] for r in gis('gan')}
seen = set()
for ln in open(os.path.join(RAW, 'ganim.txt'), encoding='utf-8'):
    n, sem, a, ph = ln.rstrip('\n').split('|')
    r = RK.get(sem); seen.add(sem)
    q = ITM(r['X'], r['Y']) if r else None
    g = geocode(a)
    xy = KP.get(n) or q
    print('gan', n, a, 'registry' if r else 'NOT IN REGISTRY', 'to registry point', q and round(math.dist(xy, q)), 'to address', g and (round(math.dist(xy, g[:2])), g[2]))
    sp = bool(r and r['TEUR_SUG_CHINUCH'] == 'מיוחד')
    x, y = spread(round(xy[0]), round(xy[1]))
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + n, 'a': a, 'ph': ph, 'meg': ', '.join(q for q in ['חינוך מיוחד' if sp else '', r['TEUR_PIKOH1'] if r else 'ממלכתי'] if q),
         'num': sem, 'src': 'g', 'sp': 1 if sp else None})
for sem, r in RK.items():
    if sem in seen:
        continue
    print('registry only', sem, r['SHEM_MOSAD'])
    x, y = spread(*ITM(r['X'], r['Y']))
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + clean(r['SHEM_MOSAD']), 'a': {'814574': 'התאנה 7'}[sem], 'meg': ('חינוך מיוחד, ' if r['TEUR_SUG_CHINUCH'] == 'מיוחד' else '') + r['TEUR_PIKOH1'],
         'num': sem, 'src': 'e2', 'sp': 1 if r['TEUR_SUG_CHINUCH'] == 'מיוחד' else None})

# daycares: Education Ministry (code 25007), placed by address, else by the ministry registry point
M = [m for m in json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8'))['list'] if m['codE_YISHUV_MISGERET'] == 25007]
RD = {str(r['SEMEL_MOSAD']): ITM(r['X'], r['Y']) for r in REG if r['TEUR_TAT_SUG_MISGERET'] == 'מעון יום'}
print('registry daycares that the supervised list does not have:', sorted(set(RD) - {str(m['semeL_MISGERET_IRGUNIT']) for m in M}))
DN = {'52670': 'מעון ויצו האלון', '55897': 'מעון לוטם', '51318': 'מעון אמונה', '54387': 'מעון ויצו התאנה', '98590': 'גן פילפילון', '88401': 'גן שמחת ילדים', '87288': 'גן דבורה תינוקיית דבש',
      '12269': 'תינוקיית דבש', '86983': 'גן תלתן צעיר', '85233': 'גן תלתן'}
MP = {'85233': (32.77614, 35.03583), '95174': (32.77857, 35.03750)}   # house numbers GovMap lacks: the municipal map has the daycare itself
DP = {'55897': '04-6119353', '51318': '04-8215841'}   # from the municipal website
for m in sorted(M, key=lambda m: m['semeL_MISGERET_IRGUNIT']):
    sem = str(m['semeL_MISGERET_IRGUNIT'])
    st = clean(m['rechoV_MISGERET'])
    a = (FIX.get(st, st) + ' ' + str(m['mispaR_BAIT'] or '')).strip()
    g = geocode(a); q = RD.get(sem)
    print('daycare', sem, a, g, 'registry point', round(math.dist(q, g[:2])) if q and g else q)
    if sem in MP:
        g = P(*MP[sem]) + (0, '')
    if q and (not g or g[2]):
        g = q + (2, '')
    p = {'c': 'daycare', 'n': DN.get(sem) or clean(m['sheM_MISGERET_IRGUNIT']), 'a': a, 'st': clean(m['teuR_STATUS_RISHUY']),
         'ph': phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON'])) if m.get('telephonE_MAON') else '', 'own': clean(m['sheM_BAALUT']),
         'sem': sem, 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e', 'approx': g[2] or None}
    p['ph'] = DP.get(sem) or p['ph']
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
    if not t.get('yCordinate') or not t.get('xCordinate') or t.get('close') or clean(t.get('status')) == 'סגור':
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

# playgrounds: the municipal map, then OpenStreetMap and GovMap for the rest
POI = [{'t': e.get('tags') or {}, 'xy': ctr(e)} for e in POI_EL if ctr(e)]
KG = [(p['x'], p['y']) for p in pts if p['c'] == 'gan']
play_pts = []


def add_play(x, y, n, src, gap, **kw):
    if any(math.dist((x, y), q) < gap for q in play_pts):
        return
    if add({'c': 'play', 'x': round(x), 'y': round(y), 'n': n or 'גן שעשועים', 'src': src, **kw}):
        play_pts.append((x, y))
        if src != 'g':
            print('extra playground', src, n, (round(x), round(y)))


for n, a, (x, y) in gis('play'):
    add_play(x, y, n, 'g', 1, a=a)
NEAR = [e['xy'] for e in POI if e['t'].get('leisure') == 'playground']
VP = [P(v['lat'], v['lon']) for v in GM if v['n'] == 'מגרש משחקים']
for src, L in (('o', NEAR), ('v', VP)):
    for xy in L:
        if not any(math.dist(xy, q) < 30 for q in KG):
            add_play(*xy, next((clean(e['t'].get('name')) for e in POI if src == 'o' and e['xy'] == xy and e['t'].get('leisure') == 'playground'), ''), src, 60)

# gardens: municipal dog parks, then OpenStreetMap parks (named first) and GovMap
g_pts = []


def add_garden(x, y, n, t, src, gap, **kw):
    if any(math.dist((x, y), q) < gap for q in g_pts):
        return
    if add({'c': 'garden', 'x': round(x), 'y': round(y), 'n': n, 't': t, 'src': src, **kw}):
        g_pts.append((x, y))


for n, a, (x, y) in gis('dog'):
    add_garden(x, y, n, 'גינת כלבים', 'g', 1, a=a, h='פתוחה בכל שעות היממה')
HEB = {'Duchifat Park': 'פארק דוכיפת'}
raw_g = [(e['t'], e['xy']) for e in POI if e['t'].get('leisure') in ('park', 'garden', 'dog_park')]
for t, (x, y) in sorted(raw_g, key=lambda q: not q[0].get('name')):
    nm = clean(t.get('name:he') or t.get('name')); nm = HEB.get(nm, nm)
    dog = t['leisure'] == 'dog_park'
    if t['leisure'] == 'garden' and not nm or dog and any(math.dist((x, y), q) < 60 for q in g_pts):
        continue
    nm = nm if re.search('[א-ת]', nm) else 'גינת כלבים' if dog else 'גינה ציבורית'
    add_garden(x, y, nm, 'גינת כלבים' if dog else 'פארק' if nm.startswith(('פארק', 'ספורטק')) else 'גינה ציבורית', 'o', 40)
for v in GM:
    if v['n'] in ('גן ציבורי', 'פארק ציבורי', 'פארק עירוני'):
        add_garden(*P(v['lat'], v['lon']), 'גינה ציבורית', 'גינה ציבורית', 'v', 60)

# community
W = 'https://www.matnasnesher.org.il/'
COMM = [
    {'n': 'היכל התרבות נשר', 'at': (32.76994, 35.04686), 't': 'היכל תרבות, הצגות ואירועים', 'a': 'דרך השלום 26', 'ph': '04-8105510', 'web': W, 'src': 'g'},
    {'n': 'המשכלה, הספרייה העירונית', 'at': (32.76994, 35.04686), 't': 'ספרייה ומרכז למידה', 'a': 'דרך השלום 26', 'ph': '04-8105510', 'web': W + '19/', 'src': 'g',
     'h': 'השאלת ספרים: א׳, ב׳, ד׳ 14:00-18:45 | ג׳ 09:00-18:45'},
    {'n': 'לנדודס, משחקיית בית לנדאו', 'at': (32.76379, 35.04819), 't': 'משחקייה קהילתית לגיל הרך', 'a': 'אורח חיים 1', 'ph': '04-8105510', 'web': W, 'src': 'g',
     'chug': "ג'ימבורי לגיל הרך, משחקי קופסה, קוביות ויצירה. מופעלת בהתנדבות על ידי הורים, ושעות הפתיחה מתעדכנות בקבוצת WhatsApp של המשחקייה"},
    {'n': 'מרכז קהילתי אדמס', 'at': (32.77034, 35.04217), 't': 'מרכז קהילתי', 'a': 'החצב 28', 'ph': '04-8105510', 'web': W, 'src': 'g', 'chug': 'ספורט, הגנה עצמית, כלבנות והעשרה לילדים ולנוער'},
    {'n': 'מתנ"ס האלון', 't': 'מתנ"ס', 'a': 'האלון 21', 'ph': '04-8105510', 'web': W, 'src': 'g'},
    {'n': 'מתנ"ס בן דור', 'at': (32.77545, 35.03437), 't': 'מתנ"ס', 'a': 'דרך הטכניון 6', 'ph': '04-8105510', 'web': W, 'src': 'g'},
    {'n': 'מתנ"ס הוורדים', 'at': (32.76949, 35.03852), 't': 'מתנ"ס', 'a': 'הוורדים 21', 'ph': '04-8105510', 'web': W, 'src': 'g'},
    {'n': 'מתנ"ס התאנה', 'at': (32.76782, 35.01609), 't': 'מתנ"ס', 'a': 'התאנה 7', 'ph': '04-8105510', 'web': W, 'src': 'g'},
    {'n': 'מרכז המוזיקה', 'at': (32.76641, 35.04683), 't': 'מרכז מוזיקה ומחול', 'a': 'קרן היסוד', 'ph': '04-8105510', 'web': W + '398/', 'src': 'g'},
    {'n': 'מרכז קהילתי פיס', 'at': (32.77462, 35.03998), 't': 'מרכז קהילתי', 'src': 'v'}]
for c in COMM:
    g = geocode(c['a']) if c.get('a') else None
    xy = P(*c['at']) if c.get('at') else g[:2]   # the municipal map puts one building 500 m from its own address: the address wins
    print('comm', c['n'], 'to address', g and (round(math.dist(xy, g[:2])), g[2]))
    x, y = spread(*xy)
    add({'c': 'comm', 'x': x, 'y': y, 'n': c['n'], 'a': c.get('a', ''), 'ph': c.get('ph', ''), 't': c['t'], 'h': c.get('h', ''), 'chug': c.get('chug', ''), 'web': c.get('web', ''), 'src': c['src'], 'approx': None if c.get('at') else 2})

# shelters: the list on the municipal website, placed by the municipal map
for num, a, acc, (x, y) in gis('shelter'):
    add({'c': 'shelter', 'x': round(x), 'y': round(y), 'n': 'מקלט ' + num if num else 'מקלט ההשכלה', 'a': a, 't': 'מקלט ציבורי' + (', נגיש לפי העירייה' if acc else ''), 'src': 'g'})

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
