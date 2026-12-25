"""Build the Kadima-Zoran data and walk blocks from raw sources.
Usage: python3 tools/kadimazoran_build.py RAW_DIR OUT_DIR   (needs shapely and scipy)
Sources, collected on 24.12.2026:
- ring.json: the boundary of Kadima-Zoran, OSM relation 1395617, [[lat, lon]].
- hw.json, gr.json: Overpass (maps.mail.ru mirror) answers in JSON (out geom), highways and green areas in bbox
  32.245,34.875,32.325,34.965. poi.json, addr.json: named elements, leisure, amenity, place and house numbers in bbox
  32.262,34.89,32.312,34.95 (out center).
- gis_addr.txt: the address layer (2) of the Sharonim planning committee GIS (https://v5.gis-net.co.il/v5/Sharonim, linked
  from the council page /gis/), SETL_CODE=195: street|number|letter|lat|lon.
- govmap.json: GovMap address search (www.govmap.gov.il/api/search-service/autocomplete): a addresses, s street midpoints
  (metres around LAT0, LON0), p named places "type|name|lat|lon".
- gans.tsv: the council list of kindergartens for registration to 2027-28 (page 3676, updated 22.12.2026): name, symbol,
  stage, birth years, stream, address, zone. No staff names. The phone column on the page is damaged ("9E+06").
- zones.txt: text of the council PDF "מיפוי אזורי מגורים לצורך רישום" (1.1.2026): street, from, to, side, zone.
- play.txt: the council list "מתקני משחק" (page 10983, updated 19.2.2026): number|z or k|name|address.
- shelters.txt: council pages 1439 (12 public shelters), 12578 (6 mobile shelters), 12624 (extra protected spaces):
  address|name|kind|place|note. Kind: gm a GovMap point, os an OSM point, ad an address, ap an estimated point.
- meonot.json (Education Ministry daycares, code 13508) and tipot.json (Health Ministry).
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib
import numpy as np
from scipy.spatial import Voronoi
from shapely.geometry import Polygon, MultiPoint
from shapely.ops import unary_union

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 32.282, 34.922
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

# ---------- neighbourhoods: OSM place nodes ----------
POI_EL = ov('poi.json')


def ctr(e):
    if 'lat' in e:
        return P(e['lat'], e['lon'])
    c = e.get('center')
    return P(c['lat'], c['lon']) if c else None


hoods = []
PARTS = ('קדימה', 'צורן')  # the two parts of the town are mapped as villages, not as neighbourhoods
for e in POI_EL:
    t = e.get('tags') or {}
    if t.get('name') in PARTS and t.get('place') == 'village' or t.get('place') in ('neighbourhood', 'suburb', 'quarter') and t.get('name'):
        x, y = ctr(e)
        if inside(x, y) and all(math.dist((x, y), q[1:]) >= 160 and q[0] != clean(t['name']) for q in hoods):
            hoods.append([clean(t.get('name:he') or t['name']), x, y])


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




# ---------- address index: the planning committee GIS, streets without numbers from GovMap ----------
def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


# GIS spelling -> the spelling of the council street list
FIX = {'לב השרון': 'דרך לב השרון', 'בן צבי': 'שדרות יצחק בן צבי', 'יצחק רבין': 'שדרות יצחק רבין', 'שלמה': 'מעלה שלמה',
       'הברון': 'סמטת הברון', 'בגין מנחם': 'מנחם בגין', 'טהון יהושע': 'יהושע טהון', 'כהן אלי': 'אלי כהן',
       'כהן יעקב': 'יעקב כהן', 'וסרמן סופיה': 'סופיה וסרמן', 'ההדס': 'סמטת ההדס'}
addr = collections.defaultdict(dict)
streets = {}
for line in open(os.path.join(RAW, 'gis_addr.txt'), encoding='utf-8'):
    st, n, let, la, lo = line.rstrip('\n').split('|')
    x, y = P(float(la), float(lo))
    if n == '0' or (not inside(x, y) and dist_to_boundary(x, y) > 60):
        continue
    st = clean(st)
    addr[FIX.get(st, st)].setdefault(n + let, (x, y))


def wnorm(w):
    w = w.replace('"', '').replace("'", '')
    if len(w) > 3 and w[0] == 'ה':
        w = w[1:]
    return {'קורצאק': 'קורצק', 'סתוונית': 'סיתונית', 'סתונית': 'סיתונית', 'מיימון': 'מימון', 'וייצמן': 'ויצמן', 'יהושוע': 'יהושע', 'ווסרמן': 'וסרמן',
            'כינרת': 'כנרת', 'שיקמים': 'שקמים', 'אבקסיס': 'אביקסיס'}.get(w, w)


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'שדרת', 'סמטת', 'סמ', 'סימטת', 'ד"ר', 'הרב', 'רב', 'יצחק', 'יאנוש', 'צורן', 'קדימה', 'אברהם'}


def key(s):
    s = re.sub(r'\([^)]*\)', ' ', s).replace("''", '"').replace('בין צבי', 'בן צבי')
    ws = [w for w in re.split(r'[\s\-]+', clean(s).replace('״', '"').replace('׳', "'")) if w]
    ws = [w for w in ws if w.replace("'", '') not in STOP]
    return ' '.join(sorted(wnorm(w) for w in ws))


# registration zones: rules by street, (from, to, side, zone)
RULES = collections.defaultdict(list)
ZSTREETS = {}
for line in open(os.path.join(RAW, 'zones.txt'), encoding='utf-8'):
    c = [clean(v) for v in line.strip().split('¦')]
    if len(c) < 6 or c[0] == 'שם רחוב':
        continue
    town, num = c[-2:]; side, hi, lo = c[-3], int(c[-4]), int(c[-5])
    nm = ' '.join(c[:-5])
    assert town in ('קדימה', 'צורן') and num in '123' and side in ('הכל', 'זוגי', 'אי זוגי'), c
    full = re.sub(r'^(סימטת|סמ)\s', 'סמטת ', re.sub(r'^שד\s', 'שדרות ', clean(nm.replace('צורן', ''))))
    full = {'שדרות בן צבי': 'שדרות יצחק בן צבי', 'בגין מנחם': 'מנחם בגין', 'טהון יהושע': 'יהושע טהון', 'כהן אלי': 'אלי כהן',
            'כהן יעקב': 'יעקב כהן', 'וסרמן סופיה': 'סופיה וסרמן'}.get(full, full)
    RULES[full].append((lo, hi, side, town + ' ' + num))
    ZSTREETS[key(full) + ('*' if full.startswith('סמטת') else '')] = full

# streets of the council list that have no number in the GIS: numbers or midpoint from GovMap
GM = json.load(open(os.path.join(RAW, 'govmap.json'), encoding='utf-8'))
for nm, full in ((k, v) for k, v in ZSTREETS.items() if v not in addr):
    for st, v in GM['a'].items():
        if clean(st) == full:
            for n, (x, y) in v.items():
                if inside(x, y):
                    addr[full].setdefault(n, (x, y))
    if full not in addr:
        for st, (x, y) in GM['s'].items():
            if clean(re.sub(r'קדימה[ -]צורן', '', st)) == full and inside(x, y):
                streets.setdefault(full, [x, y])
have = {key(k) for k in list(addr) + list(streets)}
for e in O['hw']:
    nm = clean(e['tg'].get('name:he') or e['tg'].get('name'))
    if not nm or not re.search('[\u0590-\u05ff]', nm) or key(nm) in have or len(e['g']) < 2 or re.match('כביש|מעקף|כיכר|נחל', nm) or nm == 'לב השרון':
        continue
    q = [Pf(a, b) for a, b in e['g']]
    x, y = q[len(q) // 2]
    if inside(x, y):
        streets.setdefault(nm, [round(x), round(y)])
addr = {k: v for k, v in addr.items() if v}
addr_out = {st: [[h, x, y] for h, (x, y) in sorted(v.items(), key=lambda kv: numkey(kv[0]))] for st, v in addr.items()}
streets = {k: v for k, v in streets.items() if k not in addr_out}
print('zone streets without a place on the map:', [v for v in ZSTREETS.values() if v not in addr and v not in streets])
print('streets outside the zone list:', [k for k in list(addr) + list(streets) if k not in RULES])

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




# named GovMap places
def gm(name, i=0):
    m = [p.split('|') for p in GM['p'] if p.split('|')[1:2] == [name + ' קדימה-צורן']]
    return P(float(m[i][2]), float(m[i][3]))


# kindergartens: the council list. The point is the kindergarten building in GovMap when it stands at the listed address
# (up to 130 m), otherwise the address itself.
POINT = {
    '124834': gm('גן ילדים אופירה'), '308163': gm('גן ילדים - גפן'), '903385': gm('גן ילדים - גן צבעוני'),
    '903377': gm('גן ילדים - גן צבעוני'), '458125': gm('גן ילדים תות'), '308221': gm('גן ילדים תות'),
    '308247': gm('גן ילדים אלון 1'), '158824': gm('גן ילדים אלון 2'), '629832': gm('גן ילדים - רקפת'),
    '629824': gm('גן ילדים - רקפת'), '114694': gm('גן ילדים - חרצית'), '205203': gm('גן ילדים נרקיס'),
    '355776': gm('גן ילדים נרקיס'), '808824': gm('גן ילדים סביון'), '776625': gm('גן ילדים סביון'),
    '523647': gm('גן ילדים אירוס'), '534677': gm('גן ילדים יערה'), '815639': gm('גן ילדים ניצנית'),
    '628313': gm('גן ילדים ניצנית'), '157008': gm('גן ילדים גלים חטצ'), '133611': gm('גן ילדים דולפין חטצ'),
    '196857': gm('גן ילדים שיטה'), '534651': gm('גן ילדים שיטה'), '183145': gm('גן ילדים רמון חטצ'),
    '523712': gm('גן ילדים שיטה')}
POINT['266510'] = P(32.28734, 34.93988)  # GovMap "גן ילדים אלון" at the Lev Ran school (the name also exists in Kadima)
STREAM = {'חינוך ממלכתי': 'ממלכתי', 'חינוך ממלכתי דתי': 'ממלכתי דתי', 'חינוך מיוחד': 'חינוך מיוחד',
          'חינוך ממלכתי חרדי בנות': 'ממלכתי חרדי, בנות', 'חינוך ממלכתי חרדי בנים': 'ממלכתי חרדי, בנים',
          'חינוך ממלכתי חרדי בנות – בנים': 'ממלכתי חרדי, בנות ובנים'}
SPK = {'628313': 'עיכוב התפתחותי', '355776': 'עיכוב התפתחותי', '308163': 'תקשורת', '266510': 'תקשורת', '776625': 'תקשורת'}
YAGE = {'2022': '5', '2023-2024': '3,4', '2024-2023': '3,4', '2024': '3', '2022-2023': '4,5', '2022-2024': '3,4,5'}
STAGE = {'5': 'חובה', '3,4': 'טרום טרום חובה וטרום חובה', '3': 'טרום טרום חובה', '4,5': 'טרום חובה וחובה', '3,4,5': 'רב גילאי, 3 עד 5'}
HATZ = {'157008', '133611', '196857', '534651', '183145', '523712'}
gan_apx = []
for line in open(os.path.join(RAW, 'gans.tsv'), encoding='utf-8'):
    n, sem, lvl, yrs, stream, a, zone = [clean(v) for v in line.rstrip('\n').split('\t')]
    full, a = a, re.sub(r', (קדימה|צורן)(?=$| )', '', a)
    a0 = clean(re.sub(r'\(.*', '', a))
    incl = 'גן מכיל' in n
    n = clean(n.replace('– גן מכיל', ''))
    g = geocode(a0)
    assert g, a0
    apx = None
    if sem in POINT:
        x, y = POINT[sem]
        d = math.dist((x, y), g[:2])
        if d > 80:
            print('gan point', n, a, round(d), 'm from the address')
        # שושנת העמקים has no number 1 in the GIS: the four kindergartens stand in one compound off the street;
        # גלים and דולפין are in the Nitzanei HaSharon school (the 2026-27 booklet), far from the GIS point of הורדים 34
        assert d < 150 or a.startswith('שושנת העמקים') or sem in ('157008', '133611'), n
    else:
        x, y, apx, _ = g; apx = apx or None; gan_apx.append((n, a, g))
    x, y = spread(x, y)
    meg = STREAM[stream]; age = None
    if stream == 'חינוך מיוחד':
        meg += (', ' + SPK[sem]) if sem in SPK else ''
    else:
        # גן אלה: the list says "ט. חובה – חובה" with birth year 2022 only; the 2026-27 booklet says the same stage
        age = '4,5' if sem == '308189' else YAGE[yrs]
        meg += ', ' + STAGE[age] + (', גן מכיל' if incl else '') + (', חטיבה צעירה בבית ספר' if sem in HATZ else '')
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + n, 'a': a, 'meg': meg, 'age': age, 'sem': sem, 'zn': zone.replace('הישוב', 'היישוב'), 'src': 'g',
         'sp': 1 if stream == 'חינוך מיוחד' else None, 'approx': apx})
# in the council booklet for 2026-27, not in the list for 2027-28
x, y = spread(*gm('גן ילדים רותם'))
add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן רותם', 'a': 'שושנת העמקים 1', 'meg': 'ממלכתי, טרום טרום חובה וטרום חובה. מופיע בחוברת הרישום לתשפ״ז ולא ברשימת הגנים לתשפ״ח',
     'age': '3,4', 'zn': 'צורן 2', 'src': 'g'})

# daycares: Education Ministry (code 13508), located by address against the address index
M = json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8'))
no_loc_dc, dc_approx = [], []
for m in M:
    st = clean(clean(m['rechoV_MISGERET']).replace('צורן', '')); hn = str(m['mispaR_BAIT'] or '').strip()
    st = {'שד בן צבי': 'שדרות בן צבי', 'טהון יהושע': 'יהושע טהון', 'בגין מנחם': 'מנחם בגין'}.get(st, st)
    a = (st + ' ' + ('' if hn == '0' else hn)).strip()
    g = geocode(a)
    ph = phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON'])) if m.get('telephonE_MAON') else ''
    p = {'c': 'daycare', 'n': clean(m['sheM_MISGERET_IRGUNIT']).strip(' -"'), 'a': a, 'st': clean(m['teuR_STATUS_RISHUY']), 'ph': ph,
         'own': clean(m['sheM_BAALUT']), 'sem': str(m['semeL_MISGERET_IRGUNIT']), 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e'}
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if m.get('teuR_SHLAV_TIPUL') and 'צו הפסקה' in m['teuR_SHLAV_TIPUL']:
        p['warn'] = 1
    at = {'57752': gm('מעון יום נעמת'), '55285': gm('מעון יום נעמת'), '55913': gm('גן ילדים ויצ"ו')}.get(p['sem'])
    if at and g and math.dist(at, g[:2]) < 60:
        g = at + (0, '')
    if g:
        p['x'], p['y'] = spread(g[0], g[1])
        if g[2]:
            p['approx'] = g[2]; dc_approx.append((p['n'], a, g[2], g[3]))
    else:
        p['x'], p['y'], p['noLoc'] = 0, 0, 1
        no_loc_dc.append((p['n'], a))
    add(p)
# only in the council list of daycares (September 2024), not in the Education Ministry list
for n, a, ph, at in [('מעון אמונה ענבל הטלי', 'האלונים', '09-8919526', gm('מעון יום אמונה')),
                     ('פעוטון פעמונים', 'חולות גאולים 5', '073-7588297', None),
                     ('תמילולה', 'מ"ג 52', '052-2426769', gm('גן ילדים - גן תמילולה')),
                     ('גן שרונה', 'אחד העם 9', '09-8991753', None)]:
    g = at + (0, '') if at else geocode(a)
    x, y = spread(g[0], g[1])
    add({'c': 'daycare', 'x': x, 'y': y, 'n': n, 'a': a, 'ph': ph, 'approx': g[2] or None, 'src': 'g', 'st': 'לא צוין במקור',
         't': 'מעון או פעוטון ברשימת המועצה מספטמבר 2024. לא נמצא ברשימת משרד החינוך'})

# tipat halav: Health Ministry, in the town plus stations within 1.2 km outside it (out:1, oc)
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
    ins = inside(x, y) or cn in ('קדימה-צורן', 'קדימה צורן')
    if not ins and dist_to_boundary(x, y) > 1200:
        continue
    hrs = []
    for o in t.get('openingTimes') or []:
        iv = ', '.join(w['intervalOfTime'] for w in o.get('workingHours') or [] if w.get('intervalOfTime'))
        if iv and 1 <= o['dayNumber'] <= 7:
            hrs.append(DAYS[o['dayNumber'] - 1] + ' ' + iv)
    ad = (clean(t['streetName']) + ' ' + clean(str(t.get('buildingNum') or ''))).strip().replace('  ', ' ')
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
    if not xy:
        continue
    k = t.get('leisure') if t.get('leisure') in ('playground', 'park', 'garden', 'dog_park') else t.get('amenity')
    POI.append({'k': k, 'n': clean(t.get('name:he') or t.get('name')), 'xy': xy})

# playgrounds: the council list, each at the OSM playground of the same name or address (checked one by one); some house
# numbers on the council page are damaged ("3921", "1012"). Fitness-only sites ("כושר") are left out.
PLAY = {'10': (1968, 446), '11': (2082, 809), '12': (2312, 296), '13': (1925, 984), '14': (1800, 686), '15': (2014, 688), '16': (1801, 573),
        '17': (2012, 574), '2': (2174, 650), '37': (2307, 568), '3': (2392, 806), '4': (2419, 572), '5': (2637, 578), '6': (2417, 687),
        '7': (2638, 677), '41': (1392, 1321), '42': (1398, 1352), '43': (1385, 1376), '44': (1407, 1390), '45': (1371, 1354),
        '18': (-787, -1376), '19': (-1244, 110), '20': (-496, -1405), '21': (-509, -1449), '22': (-1320, -841), '23': (-1135, -959),
        '25': (-1019, -880), '26': (-648, -837), '27': (-646, -978), '30': (-1582, 168), '31': (-1508, 4), '32': (-1351, -460),
        '33': (-834, -8), '34': (-610, 331), '35': (-233, -1390), '36': (-1197, -474), '39': (-916, -1510), '40': (-1226, -759)}
APX = {'1': 'החרוב', '28': 'מ"ג', '38': 'דרך לב השרון 39', '53': 'ההדסים'}  # by street only
osm_play = [e['xy'] for e in POI if e['k'] == 'playground']
play_pts = []
for line in open(os.path.join(RAW, 'play.txt'), encoding='utf-8'):
    num, side, nm, a = line.strip().split('|')
    if nm.startswith('כושר'):
        continue
    a = re.sub(r' \d{3,}$', '', a)
    if num in PLAY:
        x, y = PLAY[num]; apx = None
    else:
        g = geocode(APX.get(num, a))
        x, y = spread(g[0], g[1]); apx = 3 if num in APX else g[2] or None
        q = min(osm_play, key=lambda t: math.dist(t, (x, y)))
        print('playground by address', num, nm, a, (x, y), apx, 'nearest OSM', q, round(math.dist(q, (x, y))))
    if num == '1':
        a = 'החרוב'
    n2 = nm if re.match('פארק|מול', nm) else nm
    if add({'c': 'play', 'x': x, 'y': y, 'n': ('גן שעשועים ' + n2) if not n2.startswith('פארק') else n2, 'a': a, 'approx': apx, 'src': 'g'}):
        play_pts.append((x, y))
for e in POI:
    if e['k'] != 'playground':
        continue
    x, y = e['xy']
    if not inside(x, y) or any(math.dist((x, y), q) < 45 for q in play_pts):
        continue
    nm = e['n'] if re.search('[\u0590-\u05ff]', e['n']) else ''
    if add({'c': 'play', 'x': x, 'y': y, 'n': nm or 'גן שעשועים', 'src': 'o'}):
        play_pts.append((x, y))

g_pts = []
for e in sorted(POI, key=lambda e: not re.search('[\u0590-\u05ff]', e['n'])):
    if e['k'] not in ('park', 'garden', 'dog_park'):
        continue
    nm = e['n'] if re.search('[\u0590-\u05ff]', e['n']) else ''
    if e['k'] == 'garden' and not nm:
        continue
    x, y = e['xy']
    if not inside(x, y) or any(math.dist((x, y), q) < 40 for q in g_pts):
        continue
    dog = e['k'] == 'dog_park'
    if add({'c': 'garden', 'x': x, 'y': y, 'n': nm or ('גינת כלבים' if dog else 'גינה ציבורית'),
            't': 'גינת כלבים' if dog else 'פארק' if nm.startswith('פארק') else 'גינה ציבורית', 'src': 'o'}):
        g_pts.append((x, y))

# community centre: the two branches (OpenStreetMap) and the Pais community centre (GovMap)
for n, a, (x, y), src in [('מתנ"ס קדימה-צורן', 'שדרות יצחק בן צבי 61, קדימה', P(32.27508, 34.91161), 'o'),
                          ('מתנ"ס קדימה-צורן, סניף צורן', '', P(32.28815, 34.9392), 'o'),
                          ('מרכז פיס קהילתי', '', gm('מרכז פיס קהילתי'), 'gm')]:
    add({'c': 'comm', 'x': x, 'y': y, 'n': n, 'a': a, 't': 'מרכז קהילתי', 'web': 'https://www.matnas-kz.co.il/' if 'מתנ' in n else None, 'src': src})

# shelters: council pages
sh_n = 0
for line in open(os.path.join(RAW, 'shelters.txt'), encoding='utf-8'):
    if '|' not in line:
        continue
    a, nm, kind, at, note = line.rstrip('\n').split('|')
    if kind == 'ad':
        g = geocode(at); x, y, apx = g[0], g[1], g[2] or None
    else:
        x, y = P(*map(float, at.split(','))); apx = 3 if kind == 'ap' else None
    x, y = spread(x, y)
    t = 'מקלט ציבורי' if nm.startswith('מקלט ציבורי') else 'מיגונית' if nm == 'מיגונית' else 'מרחב מוגן נוסף, לפי המועצה'
    if add({'c': 'shelter', 'x': x, 'y': y, 'n': nm, 'a': a + (', ' + note if note else ''), 't': t, 'approx': apx, 'src': 'g'}):
        sh_n += 1

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

# ---------- registration zones: Voronoi cells of the addresses of each zone, up to 150 m from an address ----------
def zone_of(st, n):
    for lo, hi, side, z in RULES.get(st, []):
        if n is None:
            return z if len({r[3] for r in RULES[st]}) == 1 else None
        if lo <= n <= hi and (side == 'הכל' or (side == 'זוגי') == (n % 2 == 0)):
            return z
    return None


site = {}
for st, v in addr.items():
    for h, p in v.items():
        site.setdefault(p, zone_of(st, numkey(h)[0]))
for st, p in streets.items():
    site.setdefault(tuple(p), zone_of(st, None))
S = list(site); far = [(-9e4, -9e4), (-9e4, 9e4), (9e4, -9e4), (9e4, 9e4)]
vor = Voronoi(np.array(S + far, dtype=float))
cells = collections.defaultdict(list)
for i, p in enumerate(S):
    reg = vor.regions[vor.point_region[i]]
    if site[p] and reg and -1 not in reg:
        cells[site[p]].append(Polygon([vor.vertices[k] for k in reg]).intersection(MultiPoint([p]).buffer(150, 8)))
city_poly = Polygon(RING).buffer(0)
zones = []
for z in ('קדימה 1', 'קדימה 2', 'קדימה 3', 'צורן 1', 'צורן 2'):
    g = unary_union(cells[z]).buffer(6).buffer(-6).intersection(city_poly).simplify(3)
    polys = [q for q in getattr(g, 'geoms', [g]) if q.area > 2000]
    zones.append({'n': 'אזור רישום ' + z, 'city': 'r', 'r': [enc(list(q.exterior.coords)[:-1]) for q in sorted(polys, key=lambda q: -q.area)]})
    print('zone', z, len(polys), 'parts', round(sum(q.area for q in polys) / 1e4, 1), 'ha')
print('addresses by zone', collections.Counter(site.values()))

print('address index: streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('gans', sum(1 for p in pts if p['c'] == 'gan'), 'by address', gan_apx)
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
