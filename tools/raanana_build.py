"""Build the Ra'anana data and walk blocks from raw sources.
Usage: python3 tools/raanana_build.py RAW_DIR OUT_DIR
Sources, collected on 19.12.2026 and 24.12.2026:
- gis.json: the municipal GIS in gis-net (https://v5.gis-net.co.il/v5/raanana, service Raanana/Raanana_public_maindata on
  arcgis006), read from a browser tab on the app. Keys are layer ids: 47 public kindergartens (136: name, stream, ages,
  address, phone, gan number, long school day), 49 private kindergartens for ages 0-3 (57: name, licence, address, phone;
  manager name and e-mail were not collected), 40 public shelters (45), 43 protected spaces (12), 51 libraries (3),
  52 community centres (6), 69 public buildings (community, culture and daycare buildings only, polygon centroids),
  82 dog parks (18), 100 community gardens (9; contact names were not collected), 119 public gardens and parks (116,
  polygon centroids), 120 neighbourhoods (24, polygons). House numbers (layer 68, 11,177 points) are in hs (street names)
  and hr (per street: number delta, dx, dy triples). Coordinates are metres around 32.1895, 34.864, the portal origin.
- osm.json from OpenStreetMap through Overpass (maps.mail.ru): bnd (relation 1383630 "רעננה", admin_level 8), hw, gr,
  poi, adr. bbox 32.160,34.825,32.220,34.905.
- meonot.json (Education Ministry daycares, city code 87007) and tipot.json (Health Ministry tipat halav stations).
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib

RAW, OUT = sys.argv[1], sys.argv[2]
G = json.load(open(os.path.join(RAW, 'gis.json'), encoding='utf-8'))
O = json.load(open(os.path.join(RAW, 'osm.json'), encoding='utf-8'))
O['bnd']['elements'] = [e for e in O['bnd']['elements'] if e.get('tags', {}).get('name') == 'רעננה']
LAT0, LON0 = 32.1895, 34.864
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




def gpt(f):  # esri point already in lon/lat (outSR 4326)
    return P(f['geometry']['y'], f['geometry']['x'])


# ---------- boundary (OSM relation, Ministry of Interior source) ----------
BR = [[Pf(a, b) for a, b in r] for r in stitch(O['bnd']['elements'][0]['members'])]
BR = [r for r in BR if len(r) > 10]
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

# ---------- neighbourhoods (GIS 120) ----------
HOODS = []
for f in G['120']:
    n = clean(f.get('name')).replace("''", '"')
    # some polygons carry only a planning year ('2003', '2008'), not a neighbourhood name
    if not n or n.isdigit() or not isinstance(f.get('_g'), dict):
        continue
    HOODS.append((n, [[tuple(p) for p in r] for r in f['_g']['r'] if len(r) >= 3]))
hoods = []
for n, rr in HOODS:
    if not rr:
        continue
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


def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


def norm_st(s):
    s = clean(s).replace('״', '"').replace('׳', "'").replace("''", '"')
    return re.sub(r'^(רח\'|רחוב)\s+', '', s)



def norm_st(s):
    s = clean(s).replace('״', '"').replace('׳', "'").replace("''", '"')
    return re.sub(r'^(רח\'|רחוב)\s+', '', s)


# ---------- address index: municipal house numbers (GIS 68), OSM addresses, OSM street names ----------
addr = collections.defaultdict(dict)
streets = {}
gis_n = 0
for st0, row in zip(G['hs'], G['hr']):
    st = norm_st(st0)
    px = py = pn = 0
    for i in range(0, len(row), 3):
        d, dx, dy = row[i:i + 3]
        px += dx; py += dy
        if isinstance(d, int):
            pn += d; hn = str(pn)
        else:
            hn = clean(d)
        if not st or not re.fullmatch(r'\d{1,4}[א-ת]?', hn) or hn == '0' or not inside(px, py):
            continue
        if hn not in addr[st]:
            addr[st][hn] = (px, py); gis_n += 1
osm_n = 0
for e in O['adr']['elements']:
    tg = e.get('tags') or {}
    st, hn = norm_st(tg.get('addr:street', '')), clean(tg.get('addr:housenumber', '')).replace("'", '')
    c = ecenter(e)
    if not st or not c or not re.fullmatch(r'\d{1,4}[א-ת]?', hn):
        continue
    x, y = P(*c)
    if not inside(x, y) or hn in addr[st]:
        continue
    addr[st][hn] = (x, y); osm_n += 1
addr = {k: v for k, v in addr.items() if v and not re.search(r'\d', k)}
# streets without house numbers: midpoint of the longest named OSM way inside the city
for nm, rc, pl in sorted(labels_src, key=lambda t: -sum(math.dist(a, b) for a, b in zip(t[2], t[2][1:]))):
    nm = norm_st(nm)
    if nm in streets or re.search(r'\d', nm):
        continue
    mid = pl[len(pl) // 2]
    if inside(*mid):
        streets[nm] = [round(mid[0]), round(mid[1])]
addr_out = {st: [[h, x, y] for h, (x, y) in sorted(v.items(), key=lambda kv: numkey(kv[0]))] for st, v in addr.items()}
streets = {k: v for k, v in streets.items() if k not in addr_out}

def wnorm(w):
    w = w.replace('"', '').replace("'", '').replace('״', '').replace('׳', '')
    if len(w) > 3 and w[0] == 'ה':
        w = w[1:]
    return {'דויד': 'דוד', 'ככר': 'כיכר', 'קבוץ': 'קיבוץ', 'גרטוד': 'גרטרוד', 'וייצמן': 'ויצמן', 'צהל': 'צהל'}.get(w, w)


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'דרך', 'הרב', 'דר', 'כיכר', 'ככר', 'סמטת', 'סימטת', 'פרופ', "פרופ'", 'הנביא', 'הנביאה'}


def key(s):
    s = re.sub(r'\([^)]*\)', ' ', s)
    ws = [w for w in re.split(r'[\s\-]+', clean(s).replace('״', '"').replace('׳', "'")) if w]
    ws = [w for w in ws if w.replace("'", '').replace('"', '') not in {q.replace('"', '').replace("'", '') for q in STOP}]
    return ' '.join(sorted(wnorm(w) for w in ws))


SK = collections.defaultdict(list)
for nm in set(addr_out) | set(streets):
    if nm not in SK[key(nm)]:
        SK[key(nm)].append(nm)


def best_street(st):
    k = key(st)
    if k in SK:
        return sorted(SK[k], key=lambda n: (n not in addr_out, n))[0]
    k2 = k.replace(' ', '')
    for kk, v in SK.items():
        if kk.replace(' ', '') == k2:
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
DROPPED = collections.Counter()


def add(p):
    x, y = p['x'], p['y']
    if not p.get('noLoc') and not p.get('out') and not inside(x, y):
        # municipal places just outside the OSM boundary line are kept (the two boundaries differ by a few metres)
        if p.get('src') == 'g' and dist_to_boundary(x, y) < 250:
            print('outside the OSM boundary, kept:', p['c'], p['n'], p.get('a'), round(dist_to_boundary(x, y)))
        else:
            DROPPED[p['c'], p.get('src')] += 1
            if p.get('src') != 'o':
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




gx = lambda f: tuple(f['_g']) if isinstance(f.get('_g'), list) else None


def full(v):
    """GIS text fields are cut at about 30 characters. A cut address is dropped; a cut list is trimmed to its last full item."""
    v = clean(v)
    return '' if len(v) >= 27 or '--' in v else v


def items(v):
    v = clean(v)
    return v.rsplit(',', 1)[0].strip() if len(v) >= 27 and ',' in v else v



def phone_any(s):
    d = re.sub(r'\D', '', str(s or ''))
    if len(d) == 9 and d[0] == '5':
        d = '0' + d
    if len(d) == 8 and d[0] in '2389':
        d = '0' + d
    return phone(d)


# kindergartens: GIS 47. type1 gives the stream (ממלכתי, ממלכתי דתי, חינוך מיוחד), Age the age range
def ages(a):
    a = re.sub(r'\s+', '', str(a or ''))
    m = re.fullmatch(r'(\d)-(\d)', a)
    if m:
        lo, hi = int(m.group(1)), min(int(m.group(2)), 5)
        return ','.join(str(i) for i in range(lo, hi + 1))
    return a if re.fullmatch(r'[345]', a) else ''


gan_noage, gan_phone = [], collections.Counter()
for f in G['47']:
    nm = clean(f.get('Name')).replace("''", '"')
    if not nm or not gx(f):
        continue
    ty = clean(f.get('type1'))
    sp = 'מיוחד' in ty
    age = ages(f.get('Age'))
    x, y = gx(f)
    ph = phone_any(re.split(r'[,/]', str(f.get('phne') or ''))[0])
    gan_phone[ph] += 1
    p = {'c': 'gan', 'x': x, 'y': y, 'n': nm if nm.startswith('גן') else 'גן ' + nm, 'a': norm_st(clean(f.get('address'))),
         'meg': ty, 'age': age, 'ph': ph, 'num': clean(f.get('semel')),
         'aft': clean(f.get('youla')).replace('יום לימודים ארוך', 'יום לימודים ארוך עד').replace('עד עד', 'עד') if clean(f.get('youla')) else '',
         'hood': clean(f.get('shchuna')) or hood_at(x, y), 'src': 'g'}
    if sp:
        p['sp'] = 1
    if not age:
        gan_noage.append((nm, ty, f.get('Age')))
    add(p)
print('gan phones shared', [(k, v) for k, v in gan_phone.items() if v > 3])

# daycares: Education Ministry (code 87007), located by address in the municipal house numbers.
# The municipal layer of private kindergartens for ages 0-3 (GIS 49) is matched by licence number, address, name, phone.
akey = lambda a: key(norm_st(a))
MUNI = []
for f in G['49']:
    nm = clean(f.get('name'))
    if not nm:
        continue
    MUNI.append({'n': nm, 'a': norm_st(clean(f.get('adress'))), 'ph': phone_any(f.get('telephome')), 'lic': clean(f.get('License')),
                 'kids': f.get('number_kid'), 'xy': gx(f), 'used': False})
M = json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8'))
no_loc_dc, dc_approx, dc_match = [], [], []
nk = lambda n: key(re.sub(r'(מעונות|מעון|פעוטון|משפחתון|רעננה|נעמת|ויצו|עמותת|גן|-|")', ' ', n))
nin = lambda p, q: bool(p) and bool(q) and (p in q or q in p)
REC = []
for m in M:
    st = clean(m['rechoV_MISGERET']); hn = str(m['mispaR_BAIT'] or '').strip()
    if hn == '0':
        hn = ''
    a = (st + ' ' + hn).strip()
    ph = phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON'])) if m.get('telephonE_MAON') else ''
    REC.append({'m': m, 'a': a, 'hn': hn, 'ph': ph, 'n': re.sub(r'^עמותת\s+', '', clean(m['sheM_MISGERET_IRGUNIT']).replace('"', '')).strip(' -').replace('  ', ' '), 'mu': None})
# the municipal list repeats some licence numbers (11738 is on two daycares), so a licence match with the same address comes first
lic = lambda r, u: bool(u['lic']) and u['lic'] == str(r['m']['semeL_MISGERET_IRGUNIT'])
TESTS = [lambda r, u: lic(r, u) and akey(u['a']) == akey(r['a']),
         lambda r, u: lic(r, u) and nin(nk(u['n']), nk(r['n'])),
         lic,
         lambda r, u: akey(u['a']) == akey(r['a']) and nin(nk(u['n']), nk(r['n'])),
         lambda r, u: nin(nk(u['n']), nk(r['n'])) and len(nk(u['n'])) > 2,
         lambda r, u: akey(u['a']) == akey(r['a']),
         lambda r, u: bool(u['ph']) and u['ph'] == r['ph']]
for test in TESTS:
    for r in REC:
        if r['mu']:
            continue
        u = next((u for u in MUNI if not u['used'] and test(r, u)), None)
        if u:
            u['used'] = True; r['mu'] = u
for r in REC:
    m, a, hn, ph, n0, mu = r['m'], r['a'], r['hn'], r['ph'], r['n'], r['mu']
    g = geocode(a)
    a_show = (g[3] + ' ' + hn).strip() if g and not g[2] else a
    if mu:
        dc_match.append((n0, a, mu['n'], mu['a']))
        if mu['a'] and akey(mu['a']) != akey(a):
            a_show += ' (לפי העירייה: ' + mu['a'] + ')'
        if not nin(nk(n0), nk(mu['n'])):
            a_show += ' (בנתוני העירייה בשם "' + mu['n'] + '")'
    p = {'c': 'daycare', 'n': n0, 'a': a_show,
         'st': clean(m['teuR_STATUS_RISHUY']), 'ph': ph or (mu and mu['ph']), 'own': clean(m['sheM_BAALUT']),
         'sem': str(m['semeL_MISGERET_IRGUNIT']), 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e'}
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if m.get('teuR_SHLAV_TIPUL') and 'צו הפסקה' in m['teuR_SHLAV_TIPUL']:
        p['warn'] = 1
    if g and not g[2]:
        p['x'], p['y'] = g[0], g[1]
    elif mu and mu['xy']:
        p['x'], p['y'] = mu['xy']
    elif g:
        p['x'], p['y'] = g[0], g[1]
        p['approx'] = g[2]; dc_approx.append((p['n'], a, g[2], g[3]))
    else:
        p['x'], p['y'], p['noLoc'] = 0, 0, 1
        no_loc_dc.append((p['n'], a))
    add(p)
muni_only = []
for u in MUNI:
    if u['used']:
        continue
    if not u['xy']:
        no_loc_dc.append((u['n'], u['a'])); continue
    x, y = u['xy']
    t = 'גן פרטי לגילאי לידה עד 3, לפי מפת העירייה' + (' (רישיון ' + u['lic'] + ')' if u['lic'] else '') + '. לא נמצא ברשימת משרד החינוך'
    q = {'c': 'daycare', 'x': x, 'y': y, 'n': u['n'], 'a': u['a'], 'ph': u['ph'], 'st': 'לא צוין במקור', 't': t, 'src': 'g'}
    if add(q):
        muni_only.append((u['n'], u['a']))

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
    ins = inside(x, y) or cn == 'רעננה'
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

# playgrounds: OSM only (the municipal GIS has no playground layer)
play_pts = []
osm_play = 0
for e in O['poi']['elements']:
    tg = e['tags']
    if tg.get('leisure') != 'playground':
        continue
    c = ecenter(e)
    if not c:
        continue
    x, y = P(*c)
    if any(math.dist((x, y), q) < 40 for q in play_pts):
        continue
    nm = clean(tg.get('name:he') or tg.get('name'))
    if nm and not re.search('[֐-׿]', nm):
        nm = ''
    if add({'c': 'play', 'x': x, 'y': y, 'n': nm or 'גן שעשועים', 'src': 'o'}):
        play_pts.append((x, y)); osm_play += 1

# gardens: municipal gardens and parks (GIS 119), dog parks (82), community gardens (100), then OSM parks and named gardens more than 60 m away
g_pts = []
gis_gardens = gis_dog = gis_commg = osm_gardens = 0
for f in G['119']:
    if not gx(f):
        continue
    x, y = gx(f)
    nm = clean(f.get('Name'))
    kind = clean(f.get('remarks'))
    t = ('פארק' if kind == 'פארק' else 'אגם' if kind == 'אגם' else 'גינה ציבורית') + ', לפי העירייה'
    if add({'c': 'garden', 'x': x, 'y': y, 'n': nm or 'גינה ציבורית', 'a': norm_st(clean(f.get('address'))), 't': t, 'src': 'g'}):
        g_pts.append((x, y)); gis_gardens += 1
for f in G['82']:
    if not gx(f):
        continue
    x, y = gx(f)
    nm = clean(f.get('name'))
    if add({'c': 'garden', 'x': x, 'y': y, 'n': 'גינת כלבים' + (' ' + nm if nm else ''), 'a': norm_st(clean(f.get('address'))), 't': 'גינת כלבים, לפי העירייה', 'src': 'g'}):
        gis_dog += 1
for f in G['100']:
    if not gx(f):
        continue
    x, y = gx(f)
    nm = clean(f.get('name')).replace('-', ' ')
    if add({'c': 'garden', 'x': x, 'y': y, 'n': nm or 'גינה קהילתית', 'a': clean(f.get('location')), 't': 'גינה קהילתית, לפי העירייה', 'src': 'g'}):
        g_pts.append((x, y)); gis_commg += 1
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
    if any(math.dist((x, y), q) < 60 for q in g_pts):
        continue
    if add({'c': 'garden', 'x': x, 'y': y, 'n': nm or 'גינה ציבורית', 't': 'פארק' if nm.startswith('פארק') else 'גינה ציבורית', 'src': 'o'}):
        g_pts.append((x, y)); osm_gardens += 1

# community centres, libraries and culture: GIS 52 and 51, then public buildings (GIS 69, without daycares and youth
# departments), then OSM (Hebrew names only), each more than 80 m from the ones before
c_pts = []
comm_g = 0
def add_comm(q):
    global comm_g
    if any(math.dist((q['x'], q['y']), p) < 80 for p in c_pts):
        return
    if add(q):
        c_pts.append((q['x'], q['y']))
        if q['src'] == 'g':
            comm_g += 1
for f in G['52']:
    if gx(f):
        x, y = gx(f)
        tel = re.sub(r'\D', '', str(f.get('tal') or ''))
        add_comm({'c': 'comm', 'x': x, 'y': y, 'n': clean(f.get('name')), 'a': norm_st(clean(f.get('adress'))),
                  'ph': phone_any('09' + tel) if len(tel) == 7 else phone_any(tel), 't': 'מרכז קהילתי, לפי העירייה', 'src': 'g'})
for f in G['51']:
    if gx(f):
        x, y = gx(f)
        add_comm({'c': 'comm', 'x': x, 'y': y, 'n': clean(f.get('name')), 'a': norm_st(clean(f.get('adress'))), 't': 'ספרייה עירונית, לפי העירייה', 'src': 'g'})
for f in G['69']:
    nm = clean(f.get('string_'))
    if not gx(f) or re.search(r'מעון|נוער|ביטחון|ספורט|גני ילדים', nm) or nm in ('מרכז קהילתי',):
        continue
    x, y = gx(f)
    a = norm_st((clean(f.get('street')) + ' ' + clean(f.get('house_num'))).strip())
    add_comm({'c': 'comm', 'x': x, 'y': y, 'n': nm.replace('-', ' '), 'a': a, 't': ('ספרייה' if 'ספרי' in nm else 'מרכז קהילתי ותרבות') + ', לפי העירייה', 'src': 'g'})
for e in O['poi']['elements']:
    tg = e['tags']
    if tg.get('amenity') not in ('community_centre', 'library', 'arts_centre'):
        continue
    nm = clean(tg.get('name:he') or tg.get('name'))
    if not nm or not re.search('[֐-׿]', nm):
        continue
    x, y = P(*ecenter(e))
    t = 'ספרייה' if tg['amenity'] == 'library' else 'מתנ"ס' if 'מתנ' in nm else 'מרכז קהילתי'
    add_comm({'c': 'comm', 'x': x, 'y': y, 'n': nm, 't': t + ', לפי OpenStreetMap', 'src': 'o'})

# shelters: public shelters (GIS 40) and protected spaces (GIS 43)
for f in G['40']:
    if not gx(f):
        continue
    x, y = gx(f)
    ty = clean(f.get('type'))
    acc = clean(f.get('use'))
    rem = clean(f.get('remarks'))
    t = 'מקלט ציבורי' + (' ' + ty if ty else '') + (', ' + acc if acc else '') + (', שטח ' + str(f['M_Area']) + ' מ״ר' if f.get('M_Area') else '') + ', לפי העירייה'
    add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מקלט ציבורי' + (' ' + str(f['num']) if f.get('num') else ''), 'a': norm_st(clean(f.get('adress'))),
         't': t + ('. ' + rem if rem else ''), 'src': 'g'})
for f in G['43']:
    if not gx(f):
        continue
    x, y = gx(f)
    loc = clean(f.get('location'))
    n = f.get('amount')
    add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מיגונית', 'a': norm_st(clean(f.get('address'))),
         't': 'מיגונית' + (' (' + str(n) + ')' if n and n > 1 else '') + (', ' + loc if loc else '') + ', לפי העירייה', 'src': 'g'})


# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: gis', gis_n, 'osm', osm_n, 'streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('gan without age', gan_noage)
print('daycare matches', len(dc_match), dc_match)
print('daycare muni only', muni_only)
print('daycare rec', sum(1 for p in pts if p.get('rec')), 'approx', dc_approx, 'noLoc', no_loc_dc)
print('tipa', [(p['n'], p.get('oc')) for p in pts if p['c'] == 'tipa'])
print('play osm', osm_play, 'gardens gis', gis_gardens, 'dog', gis_dog, 'commg', gis_commg, 'osm', osm_gardens, 'hoods', [h[0] for h in hoods])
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
print('dropped outside', dict(DROPPED))
print('by src', dict(collections.Counter((p['c'], p['src']) for p in pts)))
print('roads', len(roads), 'green', len(green), 'labels', len(labels), 'streets idx', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('walk nodes', len(keep), 'of', len(JX), 'edges', len(e_out))
print('sizes', len(json.dumps(data, ensure_ascii=False, separators=(',', ':'))), len(json.dumps({'j': j, 'e': e_out}, separators=(',', ':'))))
