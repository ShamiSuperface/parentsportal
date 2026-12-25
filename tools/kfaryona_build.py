"""Build the Kfar Yona data and walk blocks from raw sources.
Usage: python3 tools/kfaryona_build.py RAW_DIR OUT_DIR   (needs numpy, scipy and shapely)
Sources, collected on 24-25.12.2026:
- gis.json: the municipal ArcGIS Online (org 2wOxeFVDLd1CVcYN), services8.arcgis.com. mivne (MivneTsibur_Point_תצוגה, public
  buildings and kindergartens), mik (מקלטים/1), play (CleaningProg_Shefa_MitkaneyMishak/0), house (Reka_HouseNum/0),
  house2 (מספרי_בתים_תצוגה/65), streets (the street code domain). services8 is not open from the cloud: read in the in-app browser.
- The municipal registration booklet for תשפ״ח (https://heyzine.com/flip-book/ce0b82c2e6.html, pages 10-13): kindergartens by zone,
  age and afternoon care, and the streets of each zone. Typed below (ZONES, RULES).
- bnd.json (OSM relation 1383392), hw.json, gr.json, poi.json: Overpass, bbox 32.29,34.89,32.355,34.965.
- meo.json (Education Ministry daycares; Kfar Yona is code 1685) and tipa.json (Health Ministry).
- GovMap: the point of גן אייל.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 32.3165, 34.9345
CO = math.cos(math.radians(LAT0)) * 111320
P = lambda lat, lon: (round((lon - LON0) * CO), round((lat - LAT0) * 110540))
Pf = lambda lat, lon: ((lon - LON0) * CO, (lat - LAT0) * 110540)
GIS = json.load(open(os.path.join(RAW, 'gis.json'), encoding='utf-8'))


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


# ---------- boundary: OpenStreetMap (Interior Ministry jurisdiction) ----------
def stitch(ways):
    ways = [list(w) for w in ways]
    ring = ways.pop(0)
    while ways:
        for i, w in enumerate(ways):
            if w[0] == ring[-1]:
                ring += w[1:]; ways.pop(i); break
            if w[-1] == ring[-1]:
                ring += w[::-1][1:]; ways.pop(i); break
        else:
            raise SystemExit('boundary does not close')
    assert ring[0] == ring[-1]
    return ring


REL = ov('bnd.json')[0]
assert all(m.get('role') != 'inner' for m in REL['members'])
RING = [Pf(la, lo) for la, lo in stitch([[(p['lat'], p['lon']) for p in m['geometry']] for m in REL['members'] if m['type'] == 'way'])][:-1]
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

# ---------- neighbourhoods: OSM place nodes ----------
POI_EL = ov('poi.json')


def ctr(e):
    if 'lat' in e:
        return P(e['lat'], e['lon'])
    c = e.get('center')
    return P(c['lat'], c['lon']) if c else None


hoods = []  # filled from the address index, below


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


# ---------- address index: council GIS house numbers, OpenStreetMap for the rest ----------
def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


GV_FIX = {}


addr = collections.defaultdict(dict)
streets = {}
SC = GIS['streets']
SIGN = {'גבורי ישראל': 'גיבורי ישראל', 'ככר בר כוכבא': 'כיכר בר כוכבא', 'שד מנחם בגין': 'שדרות מנחם בגין', 'שד רבין': 'שדרות רבין',
        'שד הדקלים': 'שדרות הדקלים', 'שד פישר מוריס': 'שדרות מוריס פישר', 'סמ נורית': 'סמטת הנורית', 'סמ דן': 'סמטת דן', 'שהם': 'שוהם'}
sname = lambda code: SIGN.get(SC.get(str(code), ''), SC.get(str(code), ''))
for nm, h, let, code, lo, la in GIS['house']:
    nm = clean(nm) or SC.get(str(code), '')
    nm = SIGN.get(nm, nm)
    if not nm or not h:
        continue
    x, y = P(la, lo)
    if inside(x, y):
        addr[nm].setdefault(str(h) + clean(let), (x, y))
OSM_ADDR = {}
for e in []:  # OpenStreetMap house numbers are not needed here
    t = e.get('tags') or {}
    st, hn = clean(t.get('addr:street')), clean(t.get('addr:housenumber'))
    c = e.get('center') or ({'lat': e['lat'], 'lon': e['lon']} if 'lat' in e else None)
    if not st or not hn or not c or not re.fullmatch(r'\d+[א-ת]?', hn):
        continue
    st = GV_FIX.get(st, st)
    x, y = P(c['lat'], c['lon'])
    if st not in addr and inside(x, y):
        OSM_ADDR.setdefault(st, {}).setdefault(hn, (x, y))
for st, v in OSM_ADDR.items():
    addr[st] = v
for e in O['hw']:
    nm = clean(e['tg'].get('name:he') or e['tg'].get('name'))
    if not nm or nm in addr or nm in streets or len(e['g']) < 2:
        continue
    q = [Pf(a, b) for a, b in e['g']]
    x, y = q[len(q) // 2]
    if inside(x, y):
        streets[nm] = [round(x), round(y)]
addr = {k: v for k, v in addr.items() if v}
addr_out = {st: [[h, x, y] for h, (x, y) in sorted(v.items(), key=lambda kv: numkey(kv[0]))] for st, v in addr.items()}
streets = {k: v for k, v in streets.items() if k not in addr_out}


def wnorm(w):
    w = w.replace('"', '').replace("'", '')
    if len(w) > 3 and w[0] == 'ה':
        w = w[1:]
    return {'זויתן': 'זוויתן', 'לוי': 'לוי'}.get(w, w)


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'שדרת', 'סמטת', 'סמ', 'סימטת', 'ד"ר', 'הרב', 'רב'}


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


same_addr = collections.defaultdict(int)


def spread(x, y):
    """Places that share a point are spread 5 m apart so each can be tapped."""
    k = same_addr[(x, y)]; same_addr[(x, y)] += 1
    if k:
        return round(x + 5 * math.cos(k * 2.1)), round(y + 5 * math.sin(k * 2.1))
    return x, y


# ---------- registration zones and kindergartens: the municipal booklet for תשפ״ח ----------
# zone: (label, kindergartens for ages 4-5, for ages 3-4, with planned afternoon care)
ZONES = {
    'derech': ('דרך', 'לחן ענבל קשת שיר', 'הרמוניה מיתר סול פעמון', 'מיתר ענבל הרמוניה שיר סול פעמון קשת'),
    'hadar': ('הדר', 'חרצית שמואל', 'גיל ירדן רקפת', 'חרצית גיל ירדן'),
    'sharona': ('שרונה', 'החוסן הידידות ההתחדשות העוצמה הרעות השמחה האלה דובדבן חיננית', 'האחווה האחדות המשאלות האור האושר השפע פטל תות התאנה', '*'),
    'rimon': ('רימון', 'השרון יקינטון מושיק', 'גיל ירדן יובל', 'גיל ירדן יקינטון השרון יובל מושיק'),
    'amal': ('עמל', 'חלמיש מור נעים', 'אבנר בר סיגלון', 'חלמיש אבנר בר מור')}
CITYWIDE = {'שלמה': ('4,5', 'ממלכתי דתי'), 'אייל': ('4,5', 'ממלכתי דתי'), 'גרשון': ('3,4', 'ממלכתי דתי'), 'לוי': ('3,4', 'ממלכתי דתי'),
            'מיכל חיים': ('4,5', 'חב״ד'), 'אלמוגן': ('4,5', 'חב״ד'), 'גד': ('3,4', 'חב״ד'), 'דבוניא': ('3,4', 'חב״ד, ממלכתי חרדי')}
DATI = {'חיננית', 'התאנה'}
BOOK = {}
for z, (lab, a45, a34, aft) in ZONES.items():
    for ages, lst in (('4,5', a45), ('3,4', a34)):
        for g in lst.split():
            b = BOOK.setdefault(g, {'age': ages, 'z': [], 'meg': 'ממלכתי דתי' if g in DATI else 'ממלכתי'})
            b['z'].append(lab)
            if aft == '*' or g in aft.split():
                b['aft'] = 1
for g, (ages, meg) in CITYWIDE.items():
    BOOK[g] = {'age': ages, 'z': [], 'meg': meg}


def near_addr(x, y, st=None, lim=40):
    """The nearest house number, on the given street when there is one."""
    best = min(((math.dist((x, y), q), s0, h) for s0, v in addr.items() if not st or s0 == st for h, q in v.items()), default=None)
    if best and best[0] <= lim:
        return best[1] + ' ' + best[2]
    return st or ''


def unspread(l):
    return [(clean(n), sname(c), *P(la, lo)) for _, n, c, lo, la in l]


MV = unspread(GIS['mivne'])
AFT = 'מתוכנן לתשפ״ח, של המרכז הקהילתי. נפתח ממינימום 20 ילדים'
AFT_S = 'מתוכנן לתשפ״ח במתחם הגנים, של המרכז הקהילתי. נפתח ממינימום 20 ילדים'
seen_g = set()
GAN_PTS = [(re.sub('^(גן ילדים )+', '', n), st, x, y) for n, st, x, y in MV if n.startswith('גן ילדים')]
GAN_PTS.append(('אייל', 'הברוש', *P(32.31338, 34.93423)))  # GovMap gives the point of גן לוי; 13 m aside so both markers show
for g, st, x, y in GAN_PTS:
    b = BOOK.get(g)
    seen_g.add(g)
    p = {'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + g, 'a': near_addr(x, y, st or None), 'src': 'g'}
    if b:
        p.update(age=b['age'], meg=b['meg'], zn=', '.join(b['z']) or 'כל העיר')
        if b.get('aft'):
            p['aft'] = AFT_S if b['z'] == ['שרונה'] else AFT
    else:
        p['zn'] = 'לא מופיע ברשימת הרישום לתשפ״ח. לבירור: אגף החינוך'
    add(p)
print('booklet kindergartens without a location:', sorted(set(BOOK) - seen_g))
print('kindergartens not in the booklet:', sorted(g for g in seen_g if g not in BOOK))

# daycares: Education Ministry (code 1685), located by address, or by the municipal public buildings
DC_PT = {'כפר יונה': (32.316251, 34.934455), 'פשוש - גולני': (32.314199, 34.921826), 'פשוש - יקינטון': (32.312018, 34.939981),
         'פשוש - נחל זויתן': (32.312090, 34.929288), 'פשוש יפה נוף': (32.320428, 34.938849)}
M = json.load(open(os.path.join(RAW, 'meo.json'), encoding='utf-8'))
M = M['list'] if isinstance(M, dict) else M
M = [m for m in M if m.get('codE_YISHUV_MISGERET') == 1685]
no_loc_dc, dc_approx = [], []
for m in M:
    st = clean(m['rechoV_MISGERET']); hn = str(m['mispaR_BAIT'] or '').strip()
    if hn in ('0', 'None'):
        hn = ''
    a = (st + ' ' + hn).strip()
    nm = re.sub(r'\s+', ' ', clean(m['sheM_MISGERET_IRGUNIT']).strip(' -"'))
    g = P(*DC_PT[nm]) + (0, st) if nm in DC_PT else geocode(a)
    ph = ''
    if m.get('telephonE_MAON'):
        ph = phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON']))
    p = {'c': 'daycare', 'n': {'כפר יונה': 'מעון ויצו כפר יונה', 'השובבים של קרן בע"מ': 'השובבים של קרן'}.get(nm, nm), 'a': a,
         'st': clean(m['teuR_STATUS_RISHUY']), 'ph': ph, 'own': clean(m['sheM_BAALUT']),
         'sem': str(m['semeL_MISGERET_IRGUNIT']), 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e'}
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if m.get('teuR_SHLAV_TIPUL') and 'צו הפסקה' in m['teuR_SHLAV_TIPUL']:
        p['warn'] = 1
    if g:
        p['x'], p['y'] = spread(g[0], g[1])
        if g[2]:
            p['approx'] = g[2]
        dc_approx.append((p['n'], a, g[2], g[3]))
    else:
        p['x'], p['y'], p['noLoc'] = 0, 0, 1
        no_loc_dc.append((p['n'], a))
    add(p)

# tipat halav: Health Ministry, in the town plus stations within 1.2 km outside it (out:1, oc)
DAYS = 'אבגדהוש'
T = json.load(open(os.path.join(RAW, 'tipa.json'), encoding='utf-8'))
T = T if isinstance(T, list) else next(v for v in T.values() if isinstance(v, list))
for t in T:
    if not t.get('yCordinate') or not t.get('xCordinate') or t.get('close'):
        continue
    x, y = P(t['yCordinate'], t['xCordinate'])
    cn = clean(t['cityName'])
    if not inbb(x, y):
        continue
    ins = inside(x, y) or cn == 'כפר יונה'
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
for e in POI_EL:
    t = e.get('tags') or {}
    xy = ctr(e)
    if not xy or not inside(*xy):
        continue
    k = t.get('leisure') if t.get('leisure') in ('playground', 'park', 'garden') else t.get('amenity')
    POI.append({'k': k, 'n': clean(t.get('name:he') or t.get('name')), 'xy': xy})

# playgrounds and gardens: the municipal play-equipment points. Fitness, skate and petanque sites go with the gardens.
SPORT = {'מיתקני כושר': 'מתקני כושר, פארק הספורטק', 'יחזקאל מתקני כושר': 'מתקני כושר, גינת יחזקאל', 'אלונים צפוני- כושר': 'מתקני כושר, גבעת אלונים',
         'מיתקני כושר יפה נוף': 'מתקני כושר, יפה נוף', 'פאמפטרק- אופניים': 'פאמפטרק, מסלול אופניים', 'סקטפארק': 'סקייטפארק', 'פטאנק': 'מגרשי פטאנק'}
PN = {'מתחם פעוטות': 'הספורטק, מתחם פעוטות', 'ספורטק בוגרים': 'הספורטק, מתחם לילדים גדולים', 'נחל חרוד\\ נחל תנינים': 'נחל חרוד ונחל תנינים',
      'ההדרים\\מנחם בגין': 'ההדרים ומנחם בגין', 'שרונה-מתחם פעוטות ונדנדות': 'פארק שרונה, פעוטות ונדנדות', 'שרונה -מיתחם אקסטרים': 'פארק שרונה, מתחם אקסטרים',
      'מתחם סוס חבל': 'פארק שרונה, נדנדת סוס חבל', '610': '610, אהבת אדם', 'ברזאני מדע': 'פארק ברזאני, מתקני מדע'}
gs_pts, play_pts = [], []
for a, lo, la in GIS['play']:
    x, y = P(la, lo)
    n = clean(a['ShemGan'])
    ex = []
    if clean(a['Hatslala']).startswith('כן'):
        ex.append('הצללה בחודשי הקיץ' if 'קיץ' in a['Hatslala'] else 'יש הצללה')
    if a['MitkanNagish_Domain'] == 1:
        ex.append('מתקן נגיש')
    if n in SPORT:
        add({'c': 'garden', 'x': x, 'y': y, 'n': SPORT[n], 'a': sname(a['StreetName']), 't': 'ספורט ופנאי בחוץ' + ''.join(', ' + e for e in ex), 'src': 'g'})
        gs_pts.append((x, y))
        continue
    if a['Birziya_NegishaDomain'] == 1:
        ex.append('ברזייה נגישה')
    eq = clean(a['ShmotMitkanim'])
    if 'נדנד' in eq:
        ex.insert(0, 'נדנדות')
    n = PN.get(n, re.sub('^גן ציבורי (רחוב )?', '', n))
    add({'c': 'play', 'x': x, 'y': y, 'n': 'גן שעשועים ' + n, 'a': sname(a['StreetName']), 't': ', '.join(ex), 'src': 'g'})
    play_pts.append((x, y, n))
osm_play = 0
for e in POI:
    if e['k'] == 'playground' and all(math.dist(e['xy'], q[:2]) >= 60 for q in play_pts):
        x, y = e['xy']
        nm = e['n'] if re.search('[\u0590-\u05ff]', e['n']) and 'כנסת' not in e['n'] else ''
        if add({'c': 'play', 'x': x, 'y': y, 'n': nm or 'גן שעשועים', 'src': 'o'}):
            play_pts.append((x, y, '')); osm_play += 1

DOGS = [('פארק גינות הדר', 'כניסה משדרות מנחם בגין או מארגמן', 32.3109012, 34.9382602), ('גינת ברזאני', 'כניסה מרמב"ם או מהרקפת', 32.3173911, 34.943033),
        ('יפה נוף', 'שושנה דמארי', 32.3214591, 34.939199), ('נחל הבשור', 'נחל בשור', 32.3110566, 34.9236106),
        ('גבעת אלונים', 'חרמון', 32.3256852, 34.9233799)]
for n, a, la, lo in DOGS:
    x, y = P(la, lo)
    add({'c': 'garden', 'x': x, 'y': y, 'n': 'גינת כלבים, ' + n, 'a': a, 't': 'גינת כלבים', 'src': 'g'})
x, y = P(32.3125362, 34.9507566)
add({'c': 'garden', 'x': x, 'y': y, 'n': 'גינת כלבים', 'a': near_addr(x, y, None, 120), 't': 'גינת כלבים', 'src': 'o'})

g_pts = []
for e in sorted((e for e in POI if e['k'] in ('park', 'garden')), key=lambda e: not e['n']):
    nm = e['n'] if re.search('[\u0590-\u05ff]', e['n']) else ''
    if e['k'] == 'garden' and not nm:
        continue
    x, y = e['xy']
    if any(math.dist((x, y), q) < 40 for q in g_pts):
        continue
    if nm == 'גן שעשועים':
        nm = ''
    if not nm:
        d, q = min((math.dist((x, y), q[:2]), q[2]) for q in play_pts)
        q = re.sub('( גדול| קטן|, .*)$', '', q).replace('גינות הדר', 'פארק גינות הדר')
        if d < 60 and q and not any(p['c'] == 'garden' and p['n'] == 'גינת ' + q for p in pts):
            nm = q if q.startswith('פארק') else 'גינת ' + q
            nm = {'גינת הספורטק': 'פארק הספורטק', 'גינת 610': 'גינת 610, אהבת אדם'}.get(nm, nm)
    if any(p['c'] == 'garden' and p['n'] == nm for p in pts):
        nm = ''
    if add({'c': 'garden', 'x': x, 'y': y, 'n': nm or 'גינה ציבורית', 't': 'גינה ציבורית', 'src': 'o'}):
        g_pts.append((x, y))
print('osm playgrounds added', osm_play, 'gardens', len(g_pts))

# community places: municipal public buildings, details from the municipal site
MVD = {n: (st, x, y) for n, st, x, y in MV}
for n, src_n, a, t, ph, h, web in [
        ('המרכז הקהילתי כפר יונה', 'מרכז קהילתי', '', 'מרכז קהילתי, מפעיל גם את צהרוני הגנים', '', '', 'https://www.mky.org.il/'),
        ('הספרייה העירונית', 'ספריה ציבורית', '', 'ספרייה', '09-8971134', 'א׳, ב׳, ג׳, ה׳ 08:30-18:45 | ו׳ 08:30-12:00 | ד׳ סגור', ''),
        ('היכל התרבות', 'היכל תרבות', '', 'היכל תרבות', '', '', ''),
        ('מרכז הורות', 'תחנה לטיפול משפחתי ומרכז הורות', '', 'קבוצות, סדנאות והרצאות להורים, של העירייה', '09-8971154', '', '')]:
    st, x, y = MVD[src_n]
    add({'c': 'comm', 'x': x, 'y': y, 'n': n, 'a': near_addr(x, y, st or None, 60), 't': t, 'ph': ph, 'h': h, 'web': web, 'src': 'g'})

# shelters: the municipal layer, updated 23.12.2026
sh_n = 0
for a, lo, la in GIS['mik']:
    x, y = P(la, lo)
    n, cm, no = clean(a['name']), clean(a['Comments']), clean(a['Miklat_No'])
    st = sname(a['STREETNAME']) if a['STREETNAME'] else ''
    lv = {'עילי': 'מעל הקרקע', 'תת קרקעי': 'תת קרקעי', 'תת-קרקעי': 'תת קרקעי', 'דו מפלסי': 'דו מפלסי'}.get(clean(a['MivneMiklat']), '')
    if no:
        inn = 'הגישה' in cm
        p = {'n': 'מקלט ' + no, 'a': cm.replace(' הגישה מתוך בית הספר בלבד', '').replace('שדרות פישר מוריס', 'שדרות מוריס פישר'), 'lv': lv,
             't': 'מקלט ציבורי' + (' דו־תכליתי' if 'תכליתי' in clean(a['MiklatUse']) else '') + (', הגישה מתוך בית הספר בלבד' if inn else '')}
    elif 'משמונה בערב' in n:
        p = {'n': 'מקלט ברחוב ' + st, 'a': st, 't': 'מקלט ציבורי, פתוח מ־20:00 עד הבוקר בלבד'}
    elif 'בזק' in n:
        p = {'n': 'מקלט בבניין בזק', 'a': st + ', צמוד לדואר', 't': 'מקלט ציבורי'}
    elif 'מיגונית' in n:
        p = {'n': 'מיגונית, ' + st, 'a': st + (', בחניה ליד מגרשי הספורט' if 'מגרשי' in cm else ''), 't': 'מיגונית'}
    else:
        p = {'n': 'מקלט או מיגונית', 'a': near_addr(x, y, None, 80), 't': 'הסוג לא צוין במפת העירייה'}
    if add({'c': 'shelter', 'x': x, 'y': y, 'src': 'g', **p}):
        sh_n += 1

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('gans', sum(1 for p in pts if p['c'] == 'gan'))
print('daycare rec', sum(1 for p in pts if p.get('rec')), 'approx', dc_approx, 'noLoc', no_loc_dc)
print('tipa', [(p['n'], p.get('oc')) for p in pts if p['c'] == 'tipa'])
print('comm', [(p['n'], p['src']) for p in pts if p['c'] == 'comm'])
print('shelters', sh_n)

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

# OpenStreetMap street names that are another spelling of a street in the address index are dropped
AK = {key(k) for k in addr_out}
drop = [k for k in streets if key(k) in AK or difflib.get_close_matches(key(k), list(AK), n=1, cutoff=0.86)]
print('street spellings dropped:', drop)
streets = {k: v for k, v in streets.items() if k not in drop}

# ---------- registration clusters: the council publishes street lists, no map ----------
# Every address point gets the cluster of its street; a cluster is the union of the Voronoi cells of its addresses.
import numpy as np
from scipy.spatial import Voronoi
from shapely.geometry import Polygon, Point
from shapely.ops import unary_union
# the street lists of the booklet, pages 10-13. "street lo-hi", with "e" or "o" for even or odd numbers only
RAW_RULES = {
    'derech': 'אהוד מנור, חנה רובינא, נעמי שמר, דוד בן גוריון, שושנה דמארי, שייקה אופיר',
    'hadar': 'אח"י אילת, אילות, אלי כהן, אלפסי, אשוח, האתרוג, בזלת, הברוש 0-12, ברקת 2-2, גזית, הדודאים, דן 0-29, דפנה, האיריס, הארזים, הגליל, ההגנה, '
             'ההדרים, הורדים, הזית, הירדן, הל"ה, הלוטם, המרגנית, הנגב, סמטת הנורית, הנרקיס, העמק, הרב קוק, הרצל, השושנים, השרון, החבצלת, החצב, החרצית, '
             'טופז 2-4e, היסמין, הכלנית, מוצקין, מורן, נחל געתון, נחל מישר, נחל שורק, הסביון, עולי הגרדום, הפקאן, צאלון, הצבר, צור, הרימון, רמב"ם, '
             'הרקפת, שדרות מנחם בגין, שוהם, השומרון, שיזף, השקד, שרת 0-31, תורמוס, התמר',
    'sharona': 'אהבת אדם 2-24e, אהבת אדם 1-77o, אריאל שרון, האהבה, האומץ, האור, האושר 5-999, ההודיה, הידידות 71-81, המשאלות, העוצמה, הרוגע, השמחה, השפע',
    'rimon': 'אודם, איזמרגד, ארגמן, ברקת 4-999, גרניט, חושן, טופז 6-999, יקינטון, ספיר, צבעוני, אהבת אדם 26-52e, אהבת אדם 88-92e, אהבת אדם 79-91o, '
             'האושר 1-3, האחדות, האחווה, החוסן, הידידות 0-70, הפריחה, הרעות, השלווה',
    'amal': 'אגוז, אלמוגן, אשל, כיכר בר כוכבא, גבעתי, גולני, גיבורי ישראל, הגפן, דולב, הדקל, האלה, האלון, ההדס, הירקון, המייסדים, העליה, הרדוף, השיטה, '
            'ויצמן, החרוב, יהודה הלוי, יחזקאל, הירמוך, יפתח, נחל בשור, נחל גלים, נחל דליות, נחל דלתון, נחל זוויתן, נחל חרוד, נחל כזיב, נחל משושים, נחל נקרות, '
            'נחל ערוגות, נחל פולג, נחל צין, נחל קישון, נחל קמה, נחל רודד, נחל שגיא, נחל שובל, נחל תנינים, סוקולוב, סיגלון, הערבה, פלמ"ח, צלף, צנחנים, רותם, '
            'שדרות מוריס פישר, שדרות רבין, שקמה, שרת 32-999, התאנה, ארבל, בנטל, הבשן, הגולן, גילה, הגלעד, האורן, הגלבוע, חרמון, כנען, הכרמל, מוריה, מירון, '
            'נבו, העצמאות, רבי אלימלך, שדרות הדקלים, תבור'}
RULES = {}
for z, r in RAW_RULES.items():
    for t in r.split(', '):
        m = re.match(r'(.*?) (\d+)-(\d+)([eo]?)$', t)
        st, lo, hi, par0 = (m.group(1), int(m.group(2)), int(m.group(3)), m.group(4)) if m else (t, 0, 10 ** 6, '')
        assert st in addr_out or st in streets or st in map(sname, SC), st
        RULES.setdefault(st, []).append((z, lo, hi, par0))


def zone_of(st, n):
    return next((z for z, lo, hi, q in RULES.get(st, []) if lo <= n <= hi and (not q or n % 2 == (q == 'o'))), None)


S, L, seen = [], [], set()
for st, v in addr_out.items():
    for h, x, y in v:
        if (x, y) not in seen:
            seen.add((x, y)); S.append((x, y)); L.append(zone_of(st, numkey(h)[0]))
for st, (x, y) in streets.items():
    if st in RULES and len(RULES[st]) == 1 and (x, y) not in seen:
        seen.add((x, y)); S.append((x, y)); L.append(RULES[st][0][0])
print('addresses per cluster', collections.Counter(L))
print('streets in no cluster', sorted(st for st in addr_out if st not in RULES))
print('listed streets without a location', sorted(st for st in RULES if st not in addr_out and st not in streets))
# the built-up area only: cells are cut 150 m from the addresses, so open land gets no cluster
town = Polygon(RING).buffer(0)
far = [(sx * 20000, sy * 20000) for sx in (-1, 1) for sy in (-1, 1)]
vor = Voronoi(np.array(S + far, dtype=float))
cells = collections.defaultdict(list)
for i, z in enumerate(L):
    reg = vor.regions[vor.point_region[i]]
    if z and reg and -1 not in reg:
        cells[z].append(Polygon([vor.vertices[k] for k in reg]).intersection(Point(S[i]).buffer(150)))
zones = []
for z in ZONES:
    g = unary_union(cells[z]).buffer(6).buffer(-6).intersection(town).simplify(4)
    polys = sorted((q for q in getattr(g, 'geoms', [g]) if q.area > 2000), key=lambda q: -q.area)
    zones.append({'n': 'אזור רישום ' + ZONES[z][0], 'city': 'r', 'r': [enc(list(r.coords)[:-1]) for q in polys for r in [q.exterior] + [i for i in q.interiors if Polygon(i).area > 2000]]})
    print('zone', z, len(polys), 'parts', round(sum(q.area for q in polys) / 1e4, 1), 'ha',
          'gans outside', [p['n'] for p in pts if p['c'] == 'gan' and ZONES[z][0] in p.get('zn', '').split(', ') and not g.contains(Point(p['x'], p['y']))])

# neighbourhood labels: the middle of the addresses of the streets that the booklet lists under each neighbourhood
for n, sts in (('יפה נוף', ['אהוד מנור', 'חנה רובינא', 'נעמי שמר', 'שושנה דמארי', 'שייקה אופיר']),
               ('שרונה', ['אהבת אדם', 'האושר', 'האחווה', 'המשאלות', 'השמחה', 'האור', 'הידידות']),
               ('גבעת אלונים', ['ארבל', 'בנטל', 'הבשן', 'הגולן', 'הכרמל', 'מירון', 'תבור', 'חרמון'])):
    q = [p for st in sts for p in addr.get(st, {}).values()]
    hoods.append([n, round(sum(p[0] for p in q) / len(q)), round(sum(p[1] for p in q) / len(q))])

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
