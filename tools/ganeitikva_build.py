"""Build the Ganei Tikva data and walk blocks from raw sources.
Usage: python3 tools/ganeitikva_build.py RAW_DIR OUT_DIR
Sources, collected on 18.12.2026 (OpenStreetMap roads and green areas from the Petah Tikva collection of 3.12.2026):
- ring.json: the city boundary, OSM relation 1401193 (ref:IL:cbs 229, source Israel Ministry of Interior), [[lat, lon]].
- osm_area.json: OSM highways (hw) and green areas (gr) from the Petah Tikva collection (bbox 32.042,34.832,32.139,34.943),
  cut to the Ganei Tikva area. Format {'t', 'tg', 'g': [[lat, lon], ...]} or {'t', 'tg', 'c': {'lat', 'lon'}}.
- osm_poi.txt: OSM parks, gardens, playgrounds, libraries and community centres in bbox 32.053,34.864,32.073,34.887,
  through Overpass (maps.mail.ru mirror). "id|kind|name|lat|lon|playground|access|addr" separated by ';'.
- govmap.txt: GovMap address search (www.govmap.gov.il/api/search-service/autocomplete), one query per street
  "<street> גני תקווה", plus the digits 1-9 for long streets. One line per street: "name|n,x,y n,dx,dy ...", metres
  around (32.0632, 34.8755), the first point absolute and the rest as deltas. n is a house number, or * for the street midpoint.
- govmap_poi.txt: GovMap places (kindergartens, community centres, libraries, neighbourhoods): "type|name|x,y".
- ganim_1423.txt: the municipal page "אזורי רישום לבתי הספר וגני הילדות והילדים- תשפ"ז"
  (https://www.ganeytikva.org.il/1423/, read 18.12.2026): per school zone, the feeding streets and the kindergartens
  with name, address and ages.
- meonot.json (Education Ministry daycares, city code 2295) and tipot.json (Health Ministry tipat halav stations, whole country).
- Shelters: the municipal page "רשימת מקלטים בישוב" (https://www.ganeytikva.org.il/937/, updated 23.3.2026), copied below.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 32.0632, 34.8755
CO = math.cos(math.radians(LAT0)) * 111320
P = lambda lat, lon: (round((lon - LON0) * CO), round((lat - LAT0) * 110540))
Pf = lambda lat, lon: ((lon - LON0) * CO, (lat - LAT0) * 110540)
O = json.load(open(os.path.join(RAW, 'osm_area.json'), encoding='utf-8'))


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


# ---------- boundary ----------
RING = [Pf(a, b) for a, b in json.load(open(os.path.join(RAW, 'ring.json')))]
if RING[0] == RING[-1]:
    RING = RING[:-1]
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

# ---------- neighbourhoods: GovMap neighbourhood names (points). Planned areas are left out ----------
GP = []
for line in open(os.path.join(RAW, 'govmap_poi.txt'), encoding='utf-8'):
    line = line.strip()
    if not line:
        continue
    t, n, xy = line.split('|')
    x, y = map(int, xy.split(','))
    GP.append((t, clean(n), x, y))
hoods = [[n, x, y] for t, n, x, y in GP if t == 'neighborhood' and 'בתכנון' not in n and inside(x, y)]
# GovMap gives one point per neighbourhood; labels closer than 160 m overlap on the map, so the later one is left out
_h = []
for h in hoods:
    if all(math.dist(h[1:], q[1:]) >= 160 for q in _h):
        _h.append(h)
hoods = _h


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


# ---------- address index: GovMap ----------
def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


# GovMap spellings that differ from the street signs and the municipal lists
GV_FIX = {'העמק זבולון': 'עמק זבולון', 'העמק הזבולון': 'עמק זבולון', 'העמק יזרעאל': 'עמק יזרעאל', 'סמטת עמק יזרעאל': 'עמק יזרעאל',
          'שדרת התקוות': 'שדרות התקווה', 'סמטת כינרת': 'סמטת כנרת', 'העין הגנים': 'עין גנים', 'סמטת עין גנים': 'עין גנים',
          'הקישון': 'קישון', 'לבונה': 'סמטת הלבונה', 'תל-חי': 'תל חי', 'סמטת תל חי': 'תל חי', 'סמטת תבור': 'התבור',
          'שלמה רבאון': 'רב און', 'סמטת דביר': 'דביר', 'קינג': 'דרך המלך', 'שרון': 'סמטת השרון'}
addr = collections.defaultdict(dict)
streets = {}
for line in open(os.path.join(RAW, 'govmap.txt'), encoding='utf-8'):
    line = line.rstrip('\n')
    if '|' not in line:
        continue
    nm, rest = line.split('|', 1)
    nm = GV_FIX.get(clean(nm), clean(nm))
    px = py = None
    for tok in rest.split():
        n, a, b = tok.split(',')
        a, b = int(a), int(b)
        x, y = (a, b) if px is None else (px + a, py + b)
        px, py = x, y
        if not inside(x, y) and dist_to_boundary(x, y) > 60:
            continue
        if n == '*':
            streets.setdefault(nm, [x, y])
        else:
            addr[nm].setdefault(n, (x, y))
addr = {k: v for k, v in addr.items() if v}
addr_out = {st: [[h, x, y] for h, (x, y) in sorted(v.items(), key=lambda kv: numkey(kv[0]))] for st, v in addr.items()}
streets = {k: v for k, v in streets.items() if k not in addr_out}


def wnorm(w):
    w = w.replace('"', '').replace("'", '')
    if len(w) > 3 and w[0] == 'ה':
        w = w[1:]
    return {'כינרת': 'כנרת', 'התקוה': 'תקווה', 'תקוה': 'תקווה', 'תקוות': 'תקווה'}.get(w, w)


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'שדרת', 'דרך', 'סמטת', 'סמ', 'סימטת'}


def key(s):
    s = re.sub(r'\([^)]*\)', ' ', s)
    ws = [w for w in re.split(r'[\s\-]+', clean(s).replace('״', '"').replace('׳', "'")) if w]
    ws = [w for w in ws if w.replace("'", '') not in STOP]
    return ' '.join(sorted(wnorm(w) for w in ws))


SK = collections.defaultdict(list)
for nm in set(addr_out) | set(streets):
    if nm not in SK[key(nm)]:
        SK[key(nm)].append(nm)


def best_street(st):
    k = key(st)
    if k in SK:
        return sorted(SK[k], key=lambda n: (n not in addr_out, -len(addr_out.get(n, [])), n))[0]
    m = difflib.get_close_matches(k, list(SK), n=1, cutoff=0.84)
    if m:
        print('street fuzzy:', st, '->', SK[m[0]][0])
        return SK[m[0]][0]
    return None


def split_addr(a):
    a = clean(a).replace('״', '"').replace('׳', "'")
    m = re.match(r'^(.*?)\s*(\d+)\s*([א-ת](?=\s|$|/))?', a)
    if not m or not m.group(1):
        return a, ''
    return m.group(1).strip(' ,'), m.group(2) + (m.group(3) or '')


def geocode(a):
    """(x, y, approx, street) or None. approx 2 = nearby house number, 3 = street midpoint."""
    st, hn = split_addr(a)
    s2 = best_street(st)
    if s2 and s2 in addr:
        v = addr[s2]
        if hn in v:
            return v[hn] + (0, s2)
        if hn and re.sub('[א-ת]$', '', hn) in v:
            return v[re.sub('[א-ת]$', '', hn)] + (0, s2)
        nums = [(numkey(h)[0], h) for h in v if numkey(h)[0] < 10 ** 6]
        if hn and nums:
            n = numkey(hn)[0]
            same = [t for t in nums if t[0] % 2 == n % 2] or nums
            t = min(same, key=lambda t: abs(t[0] - n))
            return v[t[1]] + (2 if abs(t[0] - n) <= 6 else 3, s2)
        if nums:
            t = sorted(nums)[len(nums) // 2]
            return v[t[1]] + (3, s2)
    if s2 and s2 in streets:
        return tuple(streets[s2]) + (3, s2)
    return None


def corner(a, b):
    """Closest pair of address points of two streets: their midpoint."""
    sa, sb = best_street(a), best_street(b)
    A, B = list(addr.get(sa, {}).values()), list(addr.get(sb, {}).values())
    if not A or not B:
        return None
    p, q = min(((p, q) for p in A for q in B), key=lambda t: math.dist(*t))
    return (round((p[0] + q[0]) / 2), round((p[1] + q[1]) / 2))


# ---------- points ----------
pts = []


def add(p):
    x, y = p['x'], p['y']
    if not p.get('noLoc') and not p.get('out') and not inside(x, y):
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


# kindergartens: the municipal registration-zone page for תשפ"ז. Each kindergarten is placed by its address in the
# GovMap index; when GovMap has a kindergarten place with the same name within 250 m, that point is used instead.
# Kindergartens that share an address (a kindergarten complex) are spread 5 m apart so each can be tapped.
GAN_POI = [(re.sub(r'^גן ילדים\s*(-\s*)?(גן\s+)?', '', n).strip(), x, y) for t, n, x, y in GP if n.startswith('גן ילדים')]
gan_rows = []
for line in open(os.path.join(RAW, 'ganim_1423.txt'), encoding='utf-8'):
    num, zone, _streets, gans = [clean(x) for x in line.split('|')]
    ages = None
    for tok in re.split(r'(גילאי [\d\-]+)', gans):
        tok = tok.strip()
        if tok.startswith('גילאי'):
            ages = ','.join(tok.split()[1].split('-')); continue
        for m in re.finditer(r"([^\s\-][^\-]*?)\s*-\s*(?:ב?רח' )?(.+?\d+)(?=\s|$)", tok):
            gan_rows.append((zone, clean(m.group(1)), clean(m.group(2)), ages))
gan_poi_used = gan_approx = 0
same_addr = collections.defaultdict(int)
for zone, n, a, ages in gan_rows:
    a = re.sub(r'^האגמים', 'דרך האגמים', a)
    if 'מונטסורי' in zone:
        meg = 'ממלכתי, ברוח החינוך המונטסורי, על־אזורי'
    elif 'ממ"ד' in zone:
        meg = 'ממלכתי דתי, לכל העיר'
    else:
        meg = 'ממלכתי, אזור רישום ' + zone
    g = geocode(a)
    if not g:
        print('kindergarten not located', n, a); continue
    x, y, apx, st = g
    cand = [(px, py) for pn, px, py in GAN_POI if pn == n and math.dist((px, py), (x, y)) < 250]
    if cand:
        x, y = min(cand, key=lambda q: math.dist(q, (x, y))); apx = 0; gan_poi_used += 1
    else:
        k = same_addr[(x, y)]; same_addr[(x, y)] += 1
        if k:
            ang = k * 2.1
            x, y = round(x + 5 * math.cos(ang)), round(y + 5 * math.sin(ang))
    gan_approx += bool(apx)
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + n, 'a': a, 'meg': meg, 'age': ages, 'src': 'g', 'approx': apx or None})

# daycares: Education Ministry (code 2295), located by address against the GovMap address index.
M = json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8'))
no_loc_dc, dc_approx = [], []
# two ministry names are only the city name; the municipal list of daycares for תשפ"ז names them
# (https://www.ganeytikva.org.il/רשימת-מעונות-יום-וגנים-פרטיים/, read 18.12.2026)
DC_NAME = {'הנגב 11': 'ניוטון, סניף גני תקווה', 'המצפה 4': 'ויצו גני תקווה'}
for m in M:
    st = clean(m['rechoV_MISGERET']); hn = str(m['mispaR_BAIT'] or '').strip()
    if hn == '0':
        hn = ''
    a = (st + ' ' + hn).strip()
    g = geocode(a)
    ph = ''
    if m.get('telephonE_MAON'):
        ph = phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON']))
    nm = clean(m['sheM_MISGERET_IRGUNIT']).strip(' -"').replace('  ', ' ')
    nm = DC_NAME.get(a, nm)
    p = {'c': 'daycare', 'n': nm, 'a': a,
         'st': clean(m['teuR_STATUS_RISHUY']), 'ph': ph, 'own': clean(m['sheM_BAALUT']),
         'sem': str(m['semeL_MISGERET_IRGUNIT']), 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e'}
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if m.get('teuR_SHLAV_TIPUL') and 'צו הפסקה' in m['teuR_SHLAV_TIPUL']:
        p['warn'] = 1
    if g:
        p['x'], p['y'] = g[0], g[1]
        if g[2]:
            p['approx'] = g[2]; dc_approx.append((p['n'], a, g[2], g[3]))
    else:
        p['x'], p['y'], p['noLoc'] = 0, 0, 1
        no_loc_dc.append((p['n'], a))
    k = same_addr[(p['x'], p['y'])]; same_addr[(p['x'], p['y'])] += 1
    if k and not p.get('noLoc'):
        p['x'], p['y'] = round(p['x'] + 5 * math.cos(k * 2.1)), round(p['y'] + 5 * math.sin(k * 2.1))
    add(p)

# tipat halav: Health Ministry, in the city plus stations within 1.2 km outside it (out:1, oc)
DAYS = 'אבגדהוש'
T = json.load(open(os.path.join(RAW, 'tipot.json'), encoding='utf-8'))
T = T if isinstance(T, list) else next(v for v in T.values() if isinstance(v, list))
for t in T:
    if not t.get('yCordinate') or not t.get('xCordinate') or t.get('close'):
        continue
    x, y = P(t['yCordinate'], t['xCordinate'])
    cn = clean(t['cityName'])
    if not inbb(x, y):
        continue
    ins = inside(x, y) or cn in ('גני תקווה', 'גני תקוה')
    if not ins and dist_to_boundary(x, y) > 1200:
        continue
    hrs = []
    for o in t.get('openingTimes') or []:
        iv = ', '.join(w['intervalOfTime'] for w in o.get('workingHours') or [] if w.get('intervalOfTime'))
        if iv and 1 <= o['dayNumber'] <= 7:
            hrs.append(DAYS[o['dayNumber'] - 1] + ' ' + iv)
    ad = (clean(t['streetName']) + ' ' + clean(str(t.get('buildingNum') or ''))).strip()
    if clean(t.get('addressComments')):
        ad += ', ' + clean(t['addressComments'])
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
for rec in open(os.path.join(RAW, 'osm_poi.txt'), encoding='utf-8').read().strip().split(';'):
    f = rec.split('|')
    if len(f) < 5:
        continue
    POI.append({'id': f[0], 'k': f[1], 'n': clean(f[2]), 'xy': P(float(f[3]), float(f[4]))})

play_pts = []
for e in POI:
    if e['k'] != 'playground':
        continue
    x, y = e['xy']
    if any(math.dist((x, y), q) < 40 for q in play_pts):
        continue
    nm = e['n'] if re.search('[\u0590-\u05ff]', e['n']) else ''
    if add({'c': 'play', 'x': x, 'y': y, 'n': nm or 'גן שעשועים', 'src': 'o'}):
        play_pts.append((x, y))

g_pts = []
for e in POI:
    if e['k'] not in ('park', 'garden'):
        continue
    nm = e['n'] if re.search('[\u0590-\u05ff]', e['n']) else ''
    if e['k'] == 'garden' and not nm:
        continue
    x, y = e['xy']
    if any(math.dist((x, y), q) < 40 for q in g_pts):
        continue
    if add({'c': 'garden', 'x': x, 'y': y, 'n': nm or 'גינה ציבורית', 't': 'פארק' if nm.startswith('פארק') else 'גינה ציבורית', 'src': 'o'}):
        g_pts.append((x, y))

# community centres and libraries: GovMap places and OpenStreetMap (named, in Hebrew)
c_pts = []
COMM_GV = [('מרכז פיס קהילתי', 'מרכז קהילתי'), ('מרכז קהילתי - ני תקווה', 'מרכז קהילתי'), ('תיאטרון מרכז הבמה', 'מרכז תרבות')]
for gname, t in COMM_GV:
    hit = [(x, y) for tt, n, x, y in GP if n == gname]
    if not hit:
        print('community place not in GovMap', gname); continue
    x, y = hit[0]
    n = {'מרכז קהילתי - ני תקווה': 'מרכז קהילתי גני תקווה', 'תיאטרון מרכז הבמה': 'מרכז הבמה'}.get(gname, gname)
    if add({'c': 'comm', 'x': x, 'y': y, 'n': n, 't': t, 'src': 'gm'}):
        c_pts.append((x, y))
for e in POI:
    if e['k'] not in ('community_centre', 'library', 'arts_centre'):
        continue
    nm = e['n']
    if not nm or not re.search('[\u0590-\u05ff]', nm):
        continue
    x, y = e['xy']
    if any(math.dist((x, y), q) < 80 for q in c_pts):
        continue
    t = 'ספרייה' if e['k'] == 'library' else 'מרכז קהילתי'
    if add({'c': 'comm', 'x': x, 'y': y, 'n': nm, 't': t, 'src': 'o'}):
        c_pts.append((x, y))

# shelters: the municipal list of public protected spaces (updated 23.3.2026). Addresses only, so each is placed by
# address, corner or street; the card says how. The shopping-centre shelters (צים אורבן, מרכז מסחרי הרי יהודה) have no
# address on the page and are left out of the map; the About tab points to the municipal page.
SH = [
    ('ממ"ד קריית החינוך, מתחת לחטיבת הביניים', 'דרך הים 9', None, 'מרחב מוגן ציבורי. הכניסה מכיוון השדרה, מיד אחרי השער מימין. פתוח א׳-ה׳ 07:00-22:00, ו׳ 07:00-14:00, שבת סגור'),
    ('בית הספר אילות', 'דרך הים 9', None, 'מרחב מוגן בבית ספר, נפתח מרחוק בחירום. כניסה ראשית מדרך המלך ומכיוון מגרש המיני־פיץ׳'),
    ('בית הספר יובלים', 'דרך הים 3', None, 'מרחב מוגן בבית ספר, נפתח מרחוק בחירום. בדלת הראשית ובכניסה התחתונה לכיוון המגרשים'),
    ('בית הספר אמירים', 'דרך המשי 9', None, 'מרחב מוגן בבית ספר, נפתח מרחוק בחירום. בדלת הכניסה הראשית'),
    ('בית הספר בית יעקב', 'הגליל 31', 1, 'מרחב מוגן בבית ספר, נפתח מרחוק בחירום. ליד מרכז הספורט לידר, בדלת הכניסה הראשית'),
    ('מתחם קהילתי, גני הילדים ברוש והדר', 'הנגב 9', None, 'מרחב מוגן, נפתח אוטומטית בזמן אזעקה, 24/7'),
    ('בית הספר רביבים', 'התבור 10', None, 'מרחב מוגן ציבורי, פתוח 24/7'),
    ('בית הספר גנים', 'הגליל 22', None, 'מרחב מוגן ציבורי, פתוח 24/7'),
    ('בית הספר אריאל', 'הרי יהודה 28', 1, 'מרחב מוגן ציבורי, פתוח 24/7'),
    ('אגף החינוך', 'קישון 20', None, 'מרחב מוגן ציבורי, פתוח 24/7'),
    ('מקלט ליד אנדרטת הנופלים', 'עמק זבולון', None, 'מקלט ציבורי, פתוח 24/7'),
    ('מתחם קהילתי ברחוב הנגב (לשעבר הנוער העובד והלומד)', 'הנגב 9', None, 'מרחב מוגן ציבורי, פתוח 24/7'),
    ('גן מרגנית הישן', 'סמטת הלבונה', None, 'מרחב מוגן בגן ילדים. נפתח רק בתיאום מראש מול המוקד העירוני 106 (‎*3358‎ או וואטסאפ 050-4880111)'),
    ('מרחב מוגן, קאנטרי גלים הספורטן', 'הכרמל 1', None, 'מרחב מוגן תקני, פתוח 24/7'),
    ('מרחב מוגן, הערבה פינת הדקל', ('הערבה', 'הדקל'), None, 'מרחב מוגן תקני, פתוח 24/7'),
    ('מרחב מוגן, עין גדי מול משרדי תאגיד המים', 'עין גדי', None, 'מרחב מוגן תקני, פתוח 24/7'),
    ('מרחב מוגן, מרחביה מול בית 1', 'מרחביה 1', None, 'מרחב מוגן תקני, פתוח 24/7'),
    ('מרחב מוגן, שדרות התקווה ליד הכניסה לחטיבה', 'שדרות התקווה', None, 'מרחב מוגן תקני, פתוח 24/7'),
    ('מרחב מוגן, התבור ליד בית הספר רביבים', 'התבור 10', None, 'מרחב מוגן תקני, פתוח 24/7'),
    ('מרחב מוגן, מבנה הרווחה', 'הגליל 33', None, 'מרחב מוגן תקני, פתוח 24/7'),
    ('מרחב מוגן, הנגב פינת סמטת כנרת', ('הנגב', 'סמטת כנרת'), None, 'מרחב מוגן תקני, פתוח 24/7'),
    ('מרחב מוגן, רחוב עמק זבולון', 'עמק זבולון', None, 'מרחב מוגן תקני, פתוח 24/7'),
    ('מרחב מוגן, מרכז הבמה', 'הכרמל', None, 'מרחב מוגן במרכז המסחרי ברחוב הכרמל, בירידה דרך כניסה A'),
]
sh_n = 0
for n, a, acc, t in SH:
    if isinstance(a, tuple):
        c = corner(*a)
        g = c + (1, '') if c else None
        a = a[0] + ' פינת ' + a[1]
    elif n == 'מרחב מוגן, מרכז הבמה':
        hit = [(x, y) for tt, nn, x, y in GP if nn == 'תיאטרון מרכז הבמה']
        g = hit[0] + (0, '') if hit else geocode(a)
        a = 'הכרמל, מרכז הבמה'
    else:
        g = geocode(a)
    if not g:
        print('shelter not located', n, a); continue
    x, y, apx = g[0], g[1], g[2]
    k = same_addr[(x, y)]; same_addr[(x, y)] += 1
    if k:
        x, y = round(x + 5 * math.cos(k * 2.1)), round(y + 5 * math.sin(k * 2.1))
    if add({'c': 'shelter', 'x': x, 'y': y, 'n': n, 'a': a, 't': t, 'acc': acc, 'src': 'g', 'approx': apx or None}):
        sh_n += 1

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('gans', sum(1 for p in pts if p['c'] == 'gan'), 'by GovMap place', gan_poi_used, 'approx', gan_approx)
print('daycare rec', sum(1 for p in pts if p.get('rec')), 'approx', dc_approx, 'noLoc', no_loc_dc)
print('tipa', [(p['n'], p.get('oc')) for p in pts if p['c'] == 'tipa'])
print('comm', [(p['n'], p['src']) for p in pts if p['c'] == 'comm'])
print('shelters', sh_n, [(p['n'], p.get('approx')) for p in pts if p['c'] == 'shelter' and p.get('approx')])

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
