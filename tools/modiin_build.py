"""Build the Modi'in-Maccabim-Re'ut data and walk blocks from raw sources.
Usage: python3 tools/modiin_build.py RAW_DIR OUT_DIR
Sources, collected on 4.12.2026:
- gis.json: the municipal GIS (v5.gis-net.co.il/v5/modiin, service Modiin/Modiin_maindata_public on arcgis005), by layer id:
  1 city boundary, 3 neighbourhoods (18 polygons), 4 house numbers (9,820 points with street code), 5 streets (full names),
  10 public building plots (type and short names), 11 green areas (polygons). The GIS has no kindergarten, daycare,
  playground or shelter layers.
- muni.json: municipal web pages: kindergarten list for 2026-2027 (page 349_244, by neighbourhood, with stream, age and phone),
  special education kindergartens (742_1039), daycare list by neighbourhood (522_504; the operator column holds personal
  names and is not used), contact and registration pages.
- osm1.json (hw: highways, poi: points of interest) and osm2.json (gr: green areas) from OpenStreetMap through Overpass
  (maps.mail.ru mirror), bbox 31.855,34.94,31.945,35.075.
- meonot.json (Education Ministry daycares, city code 13516) and tipot.json (Health Ministry tipat halav stations, whole country).
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib

RAW, OUT = sys.argv[1], sys.argv[2]
G = json.load(open(os.path.join(RAW, 'gis.json'), encoding='utf-8'))
O = json.load(open(os.path.join(RAW, 'osm1.json'), encoding='utf-8'))
O.update(json.load(open(os.path.join(RAW, 'osm2.json'), encoding='utf-8')))
MU = json.load(open(os.path.join(RAW, 'muni.json'), encoding='utf-8'))
LAT0, LON0 = 31.8955, 35.0
CO = math.cos(math.radians(LAT0)) * 111320
P = lambda lat, lon: (round((lon - LON0) * CO), round((lat - LAT0) * 110540))
Pf = lambda lat, lon: ((lon - LON0) * CO, (lat - LAT0) * 110540)


def merc(x, y):
    return (2 * math.atan(math.exp(y / 6378137)) - math.pi / 2) * 180 / math.pi, x / 6378137 * 180 / math.pi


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
    s = s.replace('​', '').replace('\xa0', ' ').replace('‎', '').replace('‏', '')
    return re.sub(r'\s+', ' ', s.replace('\r', ' ').replace('\n', ' ')).strip()


def stitch(members):
    segs = [[(p['lat'], p['lon']) for p in m['geometry']] for m in members
            if m.get('type') == 'way' and m.get('role') in ('outer', '') and m.get('geometry')]
    rings = []
    while segs:
        r = segs.pop(0)
        changed = True
        while r[0] != r[-1] and changed:
            changed = False
            for i, s in enumerate(segs):
                if s[0] == r[-1]: r = r + s[1:]
                elif s[-1] == r[-1]: r = r + s[::-1][1:]
                elif s[-1] == r[0]: r = s + r[1:]
                elif s[0] == r[0]: r = s[::-1] + r[1:]
                else: continue
                segs.pop(i); changed = True; break
        rings.append(r)
    return rings


def ecenter(e):
    if 'lat' in e:
        return e['lat'], e['lon']
    if 'center' in e:
        return e['center']['lat'], e['center']['lon']
    g = e.get('geometry') or [q for m in e.get('members', []) for q in (m.get('geometry') or [])]
    g = [q for q in g if q]
    return (sum(q['lat'] for q in g) / len(g), sum(q['lon'] for q in g) / len(g)) if g else None


def grings(f):  # esri polygon (lon/lat) to metric rings
    return [[Pf(y, x) for x, y in r] for r in f['geometry']['rings']]


def centroid(best):
    a = cx = cy = 0
    for (x1, y1), (x2, y2) in zip(best, best[1:] + best[:1]):
        f = x1 * y2 - x2 * y1
        a += f; cx += (x1 + x2) * f; cy += (y1 + y2) * f
    if abs(a) < 1e-6:
        return sum(p[0] for p in best) / len(best), sum(p[1] for p in best) / len(best)
    x, y = cx / (3 * a), cy / (3 * a)
    if not pip(x, y, best):
        x, y = sum(p[0] for p in best) / len(best), sum(p[1] for p in best) / len(best)
    return x, y


# ---------- boundary (GIS layer 1) ----------
BR = [r for f in G['1'] for r in grings(f)]
inside = lambda x, y: any(pip(x, y, r) for r in BR)
bx = [p[0] for r in BR for p in r]; by = [p[1] for r in BR for p in r]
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


boundary = [enc(dp(r, 1.5)) for r in BR]

# ---------- neighbourhoods (GIS layer 3). The planned area "גבעת שר" is left out ----------
HOODS = []
for f in G['3']:
    n = clean(f['attributes']['Name'])
    if not n or 'תכנון' in n:
        continue
    rr = grings(f)
    HOODS.append((n, rr))
hoods = []
for n, rr in HOODS:
    cx, cy = centroid(max(rr, key=len))
    hoods.append([n, round(cx), round(cy)])


def hood_at(x, y):
    for n, rr in HOODS:
        if any(pip(x, y, r) for r in rr):
            return n
    return ''


# ---------- OSM roads ----------
RC = {'motorway': 0, 'trunk': 0, 'motorway_link': 0, 'trunk_link': 0, 'primary': 1, 'primary_link': 1,
      'secondary': 2, 'secondary_link': 2, 'tertiary': 3, 'tertiary_link': 3,
      'residential': 4, 'unclassified': 4, 'living_street': 4, 'road': 4,
      'service': 5, 'pedestrian': 5}
WALK = set(RC) - {'motorway', 'motorway_link', 'trunk_link'} | {'footway', 'path', 'steps', 'cycleway', 'track', 'corridor'}
roads, labels_src, walk_ways = [], [], []
for e in O['hw']['elements']:
    tg = e.get('tags') or {}
    h = tg.get('highway')
    g = [(q['lat'], q['lon']) for q in (e.get('geometry') or []) if q]
    if len(g) < 2:
        continue
    pts = [Pf(a, b) for a, b in g]
    if not any(inbb(x, y) for x, y in pts):
        continue
    if h in RC and tg.get('area') != 'yes':
        roads.append([RC[h]] + enc(dp(pts, 1.5)))
        nm = clean(tg.get('name:he') or tg.get('name'))
        if nm and re.search('[֐-׿]', nm):
            labels_src.append((nm, RC[h], pts))
    if h in WALK and tg.get('area') != 'yes' and tg.get('access') not in ('private', 'no') and tg.get('foot') not in ('no', 'private'):
        walk_ways.append(pts)

LCLS = {0: 0, 1: 1, 2: 1, 3: 2, 4: 3, 5: 3}
labels, placed = [], collections.defaultdict(list)
for nm, rc, pts in sorted(labels_src, key=lambda t: (t[1], -sum(math.dist(a, b) for a, b in zip(t[2], t[2][1:])))):
    L = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
    if L < 70:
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
    if any(math.dist((x, y), q) < 260 for q in placed[nm]):
        continue
    placed[nm].append((x, y))
    labels.append([nm, round(x), round(y), round(ang, 2), LCLS[rc]])

# ---------- OSM green ----------
GT = {'park': 0, 'garden': 0, 'grass': 0, 'meadow': 0, 'village_green': 0, 'recreation_ground': 0, 'dog_park': 0, 'playground': 0,
      'water': 1, 'pitch': 2, 'forest': 3, 'wood': 3, 'scrub': 3, 'cemetery': 3, 'orchard': 3}
green, osm_pt = [], []
for e in O['gr']['elements']:
    tg = e.get('tags') or {}
    c = ecenter(e)
    if c:
        osm_pt.append((tg, c))
    rings = []
    if e['type'] == 'way' and e.get('geometry'):
        rings = [[Pf(q['lat'], q['lon']) for q in e['geometry'] if q]]
    elif e['type'] == 'relation':
        rings = [[Pf(a, b) for a, b in r] for r in stitch(e.get('members', []))]
    k = tg.get('leisure') or tg.get('landuse') or tg.get('natural') or ('water' if tg.get('water') else None)
    if k not in GT:
        continue
    for r in rings:
        if len(r) < 3 or not any(inbb(x, y) for x, y in r):
            continue
        s = dp(r, 1.5)
        if len(s) >= 3:
            green.append([GT[k]] + enc(s))

# GIS green areas (layer 11) maintained by the municipality join the background map. Planned areas are left out.
for f in G['11']:
    if clean(f['attributes'].get('GreenSta_1')) not in ('בתחזוקת העירייה', ''):
        continue
    for r in grings(f):
        if len(r) >= 3 and any(inbb(x, y) for x, y in r):
            s = dp(r, 1.5)
            if len(s) >= 3:
                green.append([0] + enc(s))

# ---------- address index (GIS layer 4 house numbers; full street names from layer 5) ----------
def disp(nm):  # Maccabim-Re'ut streets carry the suffix מ"ר in the GIS
    nm = clean(nm)
    m = re.match(r'^(.*?)\s+מ"ר?$', nm)
    return m.group(1) + ' (מכבים-רעות)' if m else nm


FULL = {}
for f in G['5']:
    a = f['attributes']
    nm = clean(a.get('STREETNA_1')) or clean(a.get('RoadOutLab'))
    if nm and a.get('StreetCode'):
        FULL.setdefault(a['StreetCode'], disp(nm))
# 31.12.2026: layers 4 and 5 use different codes for about 40 streets (code 442 is עמק האלה in layer 4 and in the Education
# Ministry list, but מבצע חורב in layer 5). A house number keeps the name of its own layer; layer 5 only completes a cut name.
WHOLE = {}
for f in G['5']:
    a = f['attributes']
    nm = clean(a.get('RoadOutLab')) or clean(a.get('STREETNA_1'))
    if clean(a.get('StreetName')) and nm not in ('', '0'):
        WHOLE.setdefault(clean(a['StreetName']), disp(nm))


def own_name(a):
    n, full = clean(a['StreetName']), FULL.get(a['StreetCode'])
    if not n or full and full.startswith(re.sub(r'\s+מ"ר?$', '', n)):
        return full if full != '0' else ''
    return WHOLE.get(n) or disp(n)


addr = collections.defaultdict(dict)
bycode = {}
for f in G['4']:
    a = f['attributes']
    st = own_name(a)
    hn = clean(a['LABEL'])
    if not st or not re.fullmatch(r'\d{1,4}[א-ת]?', hn) or not f.get('geometry'):
        continue
    x, y = P(f['geometry']['y'], f['geometry']['x'])
    addr[st].setdefault(hn, (x, y))
    bycode.setdefault((a['StreetCode'], hn), (x, y, st))


def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


addr_out = {st: [[h, x, y] for h, (x, y) in sorted(v.items(), key=lambda kv: numkey(kv[0]))] for st, v in addr.items()}
streets = {}
for f in sorted(G['5'], key=lambda f: -len(f['geometry']['paths'][0]) if f.get('geometry') else 0):
    a = f['attributes']
    nm = FULL.get(a.get('StreetCode')) or disp(a.get('StreetName'))
    if not nm or nm in addr_out or nm in streets or not f.get('geometry'):
        continue
    pts_ = [Pf(y, x) for x, y in f['geometry']['paths'][0]]
    inn = [p for p in pts_ if inside(*p)]
    if inn:
        mid = inn[len(inn) // 2]
        streets[nm] = [round(mid[0]), round(mid[1])]


def wnorm(w):
    w = w.replace('"', '').replace("'", '').replace('״', '').replace('׳', '')
    if len(w) > 3 and w[0] == 'ה':
        w = w[1:]
    return {'אימנו': 'אמנו', 'מלכי': 'מלאכי', 'יהלם': 'יהלום', 'דויד': 'דוד', 'ככר': 'כיכר'}.get(w, w)


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'דרך', 'רא"ל', 'ראל', 'רס"ן', 'סאל', 'אלוף', 'הרב', 'דר', 'כיכר', 'ככר', 'מכבים', 'רעות', 'מודיעין', 'מ"ר', 'ד"ר', 'מכבים-רעות'}


def key(s):
    s = re.sub(r'\([^)]*\)', ' ', s)
    ws = [w for w in re.split(r'[\s\-]+', clean(s).replace('״', '"').replace('׳', "'")) if w]
    ws = [w for w in ws if w.replace("'", '').replace('"', '') not in {q.replace('"', '') for q in STOP} and w not in STOP]
    return ' '.join(wnorm(w) for w in ws)


SK = collections.defaultdict(list)
for nm in set(addr) | set(streets):
    for v in {nm, nm.replace('(', '').replace(')', ''), re.sub(r'\S+\s+\(([^)]*)\)', r'\1', nm)}:
        if nm not in SK[key(v)]:
            SK[key(v)].append(nm)
ALIAS = {'בר לב': 'חיים בר לב', 'חיים בר לב': 'חיים בר לב'}


def best_street(st):
    k = key(st)
    if k in SK:
        return sorted(SK[k], key=lambda n: (n not in addr, n))[0]
    k2 = k.replace(' ', '')
    for kk, v in SK.items():
        if kk.replace(' ', '') == k2:
            return v[0]
    ks = set(k.split())
    for kk, v in SK.items():
        if ks and set(kk.split()) == ks:
            return v[0]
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


def mrows(pid):
    for t in MU[pid]['tables']:
        hdr = [c['t'] for c in t['rows'][0]]
        for r in t['rows'][1:]:
            cells = [c['t'] for c in r]
            d = {}
            for h, c in zip(hdr, cells):
                d[h] = clean(c[len(h):] if c.startswith(h) else c)
            d['_head'] = clean(t['head'])
            yield d


def phone(s):
    s = re.sub(r'[^\d-]', '', s or '')
    d = s.replace('-', '')
    if re.fullmatch(r'0[23489]\d{7}', d):
        return d[:2] + '-' + d[2:]
    if re.fullmatch(r'0[57]\d{8}', d):
        return d[:3] + '-' + d[3:]
    return ''


MEG = {"ממ'": 'ממלכתי', 'ממ"ד': 'ממלכתי דתי', "ממ'ד": 'ממלכתי דתי', "ממ''ד": 'ממלכתי דתי'}
AGE = {'3': '3', '4': '4', '5': '5', '3+4': '3,4', '4+5': '4,5', '3+4+5': '3,4,5'}


def gan_name(n):
    n = clean(n)
    if re.match(r'^(גן|חט"צ|חט״צ|יחד|יזמ"ה|דמוקרטוש)', n):
        return n if not n.startswith('חט') else n.replace('חט"צ', 'חטיבה צעירה')
    return 'גן ' + n


# kindergartens: municipal list for 2026-2027 (regular, by neighbourhood) and the special education list. Located by address.
gan_approx, gan_noloc = [], []
LOC_FIX = {'ניצן מבוא רעות': 'ניצן'}  # Mevo Re'ut is a place name, the street is ניצן
GAN_GROUPS = []
for d in mrows('349_244'):
    GAN_GROUPS.append((d, False))
for d in mrows('742_1039'):
    GAN_GROUPS.append((d, True))
# GIS layer 10 plots list kindergarten names (for example "אורן|יעלים"). A kindergarten whose house number is missing
# in the address layer moves to the plot that names it, when that plot is within 700 m of the address estimate.
PLOTS = []
for f in G['10']:
    a = f['attributes']
    if not f.get('geometry') or not re.search(r'גן|ג"י|גנ"י|חט"צ|בי"ס|בית ספר', a['ZiburTypeD'] + a['ZiburNameM']):
        continue
    toks = {clean(t) for t in re.split(r'[|,:]', a['ZiburNameM'].replace('ג"י', ',').replace('גנ"י', ',')) if clean(t)}
    toks |= {clean(w) for t in list(toks) for w in t.split()}
    PLOTS.append((toks, centroid(max(grings(f), key=len))))
plot_fix = []


def plot_for(n, x, y):
    base = re.sub(r'^(חט"צ|יחד\s*-\s*)\s*', '', clean(n))
    c = [xy for toks, xy in PLOTS if base in toks and math.dist(xy, (x, y)) < 700]
    return min(c, key=lambda xy: math.dist(xy, (x, y))) if c else None


for d, sp in GAN_GROUPS:
    n, a = d['שם הגן'], d['כתובת הגן']
    a = a.replace("''", '"')
    g = geocode(LOC_FIX.get(a, a))
    meg = MEG.get(d['זרם'], d['זרם'])
    p = {'c': 'gan', 'n': gan_name(n), 'a': a, 'meg': meg + (', חינוך מיוחד' + (' (גן תקשורת)' if 'תקשורת' in d['_head'] else '') if sp else ''),
         'age': AGE.get(d.get('גיל / שנתון', '').replace(' ', '')), 'ph': phone(d.get('טלפון')), 'src': 'g'}
    notes = []
    if d['_head'] == 'גנים על-אזוריים':
        notes.append('גן על־אזורי, אפשר להירשם מכל העיר')
    if notes:
        p['t'] = '. '.join(notes)
    if sp:
        p['sp'] = 1
    if not g:
        gan_noloc.append((n, a)); p.update(x=0, y=0, noLoc=1)
    else:
        p['x'], p['y'] = g[0], g[1]
        if g[2] == 3:
            q = plot_for(n, g[0], g[1])
            if q:
                p['x'], p['y'] = round(q[0]), round(q[1]); plot_fix.append(n); g = (p['x'], p['y'], 0, g[3])
        if g[2]:
            p['approx'] = g[2]; gan_approx.append((n, a, g[2], g[3]))
    add(p)

# daycares: Education Ministry (code 13516), located by street code and house number against GIS layer 4.
M = json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8'))
no_loc_dc, dc_approx = [], []
min_by_addr = collections.defaultdict(list)
for m in M:
    st = clean(m['rechoV_MISGERET']); hn = str(m['mispaR_BAIT'] or '').strip()
    a = (st + ' ' + hn).strip()
    g = bycode.get((m.get('codE_RECHOV_MISGERET'), hn))
    if g:
        g = (g[0], g[1], 0, g[2])
    else:
        g = geocode(a)
    ph = ''
    if m.get('telephonE_MAON'):
        ph = phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON']))
    p = {'c': 'daycare', 'n': clean(m['sheM_MISGERET_IRGUNIT']).strip(' -'), 'a': (g[3] + ' ' + hn) if g and not g[2] else a,
         'st': clean(m['teuR_STATUS_RISHUY']), 'ph': ph, 'own': clean(m['sheM_BAALUT']),
         'sem': str(m['semeL_MISGERET_IRGUNIT']), 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e'}
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if m.get('teuR_SHLAV_TIPUL') and 'צו הפסקה' in m['teuR_SHLAV_TIPUL']:
        p['warn'] = 1
    if g:
        p['x'], p['y'] = g[0], g[1]
        if g[2]:
            p['approx'] = g[2]; dc_approx.append(p['n'])
        min_by_addr[(g[3], numkey(hn)[0])].append(p['n'])
    else:
        p['x'], p['y'], p['noLoc'] = 0, 0, 1
        no_loc_dc.append(p['n'])
    add(p)


def nkey(n):
    n = re.sub(r'^(מעון|גן|פעוטון|משפחתון)\s+', '', clean(n))
    return re.sub(r'["\'\s\-–]', '', n)


min_names = {nkey(m['sheM_MISGERET_IRGUNIT']) for m in M}
# the municipal daycare list (522_504): framework name, phone and address. The operator column is a personal name: not used.
muni_dc, muni_dup = [], []
for d in mrows('522_504'):
    n = d['שם המסגרת']
    a = d['כתובת']
    ph = phone(d.get("מס' הטלפון") or d.get("מס' הטל'"))
    g = geocode(a)
    k = nkey(n)
    hit = k in min_names or any(k and (k in q or q in k) and min(len(k), len(q)) >= 3 for q in min_names)
    if not hit and g:
        same = min_by_addr.get((g[3], numkey(split_addr(a)[1] or 'x')[0]), [])
        if same:
            hit = True
    if hit:
        muni_dup.append(n); continue
    kind = 'משפחתון' if 'משפחתון' in n else 'מעון יום'
    p = {'c': 'daycare', 'n': n, 'a': a, 'ph': ph, 't': kind + ', לפי רשימת העירייה (אינו ברשימת משרד החינוך)', 'src': 'g'}
    if any(q['c'] == 'daycare' and q['src'] == 'g' and q['n'] == n and q.get('a') == a for q in pts):
        continue
    if g:
        p['x'], p['y'] = g[0], g[1]
        if g[2]:
            p['approx'] = g[2]
    else:
        p['x'], p['y'], p['noLoc'] = 0, 0, 1; no_loc_dc.append(n)
    add(p)
    muni_dc.append(n)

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
    ins = inside(x, y) or cn == 'מודיעין-מכבים-רעות'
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

# gardens: OSM parks (all) and named gardens; playgrounds: OSM.
g_pts, play_pts = [], []
osm_gardens = osm_play = 0
for e in O['poi']['elements']:
    tg = e['tags']
    if tg.get('leisure') not in ('park', 'garden'):
        continue
    nm = clean(tg.get('name:he') or tg.get('name'))
    if nm and not re.search('[֐-׿]', nm):
        nm = ''
    if tg['leisure'] == 'garden' and not nm:
        continue
    c = ecenter(e)
    if not c:
        continue
    x, y = P(*c)
    if any(math.dist((x, y), q) < 40 for q in g_pts):
        continue
    if add({'c': 'garden', 'x': x, 'y': y, 'n': nm or 'גינה ציבורית', 't': 'פארק' if nm.startswith('פארק') else 'גינה ציבורית', 'src': 'o'}):
        g_pts.append((x, y)); osm_gardens += 1
for e in O['poi']['elements']:
    tg = e['tags']
    if tg.get('leisure') != 'playground':
        continue
    c = ecenter(e)
    if not c:
        continue
    x, y = P(*c)
    if any(math.dist((x, y), q) < 25 for q in play_pts):
        continue
    nm = clean(tg.get('name:he') or tg.get('name'))
    if nm and not re.search('[֐-׿]', nm):
        nm = ''
    if add({'c': 'play', 'x': x, 'y': y, 'n': nm or 'גן שעשועים', 'src': 'o'}):
        play_pts.append((x, y)); osm_play += 1

# community centres: GIS layer 10 plots named מתנ"ס or היכל התרבות, then OSM community centres and libraries (Hebrew names)
c_pts = []
for f in G['10']:
    a = f['attributes']
    nm = clean(a['ZiburNameM'])
    if not re.search(r'מתנ"ס|היכל התרבות', nm) or not f.get('geometry'):
        continue
    x, y = centroid(max(grings(f), key=len))
    h = hood_at(x, y)
    if 'היכל התרבות' in nm:
        n2, t = 'היכל התרבות', 'מרכז תרבות'
    else:
        n2, t = 'מתנ"ס' + (' ' + h if h else ''), 'מתנ"ס, לפי נתוני העירייה'
    if any(math.dist((x, y), q) < 80 for q in c_pts):
        continue
    if add({'c': 'comm', 'x': round(x), 'y': round(y), 'n': n2, 't': t, 'src': 'g'}):
        c_pts.append((x, y))
for e in O['poi']['elements']:
    tg = e['tags']
    if tg.get('amenity') not in ('community_centre', 'library', 'arts_centre'):
        continue
    nm = clean(tg.get('name:he') or tg.get('name'))
    if not nm or not re.search('[֐-׿]', nm):
        continue
    x, y = P(*ecenter(e))
    if any(math.dist((x, y), q) < 80 for q in c_pts):
        continue
    t = 'ספרייה' if tg['amenity'] == 'library' else 'מתנ"ס' if 'מתנ' in nm else 'מרכז קהילתי'
    if add({'c': 'comm', 'x': x, 'y': y, 'n': nm, 't': t, 'src': 'o'}):
        c_pts.append((x, y))

# shelters: none. The municipal GIS has no shelter layer and OSM marks no public shelters in the city (only picnic shelters).

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('gan approx', gan_approx)
print('gan noLoc', gan_noloc, 'moved to GIS plot', plot_fix)
print('daycare rec', sum(1 for p in pts if p.get('rec')), 'approx', dc_approx, 'noLoc', no_loc_dc)
print('muni daycares added', len(muni_dc), muni_dc)
print('muni daycares matched to ministry', len(muni_dup), muni_dup)
print('tipa', [(p['n'], p.get('oc')) for p in pts if p['c'] == 'tipa'])
print('gardens osm', osm_gardens, 'play osm', osm_play, 'hoods', [h[0] for h in hoods])
print('comm', [(p['n'], p['src']) for p in pts if p['c'] == 'comm'])

# ---------- walking network ----------
Q = 2.5
key = lambda p: (round(p[0] / Q), round(p[1] / Q))
cnt = collections.Counter()
ways = []
for w in walk_ways:
    if not any(inbb(x, y) for x, y in w):
        continue
    ks = [key(p) for p in w]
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
print('gan approx', gan_approx)
print('daycare rec', sum(1 for p in pts if p.get('rec')), 'approx', dc_approx, 'noLoc', no_loc_dc)
print('tipa', [(p['n'], p.get('oc')) for p in pts if p['c'] == 'tipa'])
print('gardens osm', osm_gardens, 'play osm', osm_play, 'hoods', [h[0] for h in hoods])
print('roads', len(roads), 'green', len(green), 'labels', len(labels), 'streets idx', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('walk nodes', len(keep), 'of', len(JX), 'edges', len(e_out))
print('sizes', len(json.dumps(data, ensure_ascii=False, separators=(',', ':'))), len(json.dumps({'j': j, 'e': e_out}, separators=(',', ':'))))
