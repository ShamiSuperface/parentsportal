"""Build the Ramat HaSharon data and walk blocks from raw sources.
Usage: python3 tools/ramathasharon_build.py RAW_DIR OUT_DIR
Sources, collected on 24.12.2026:
- muni_gans.txt: the municipal kindergarten list for 2026/27 (59: district | name | address | ages, sp = special education),
  https://ramat-hasharon.muni.il/wp-content/uploads/2026/08/יעוד-גנים-תשפז.pdf. Ages from the designation: טט"ח 3, ט.חובה 4, חובה 5.
- gis_points.txt, gis_shel.txt: the municipal GIS, https://gis.ramat-hasharon.muni.il/arcgis/rest/services (it answers only a browser in Israel).
  Coordinates are already metric, around LAT0, LON0. Sections: #gan RH_Education/6 (name|code|type|address|phone|day|x,y), #zones RH_Education/10
  (name|x y,dx dy,...), #gard, #comg, #dog, #lib, #mat, #cult (public gardens, community gardens, dog parks, libraries, community centres,
  culture), #shel RH_Emergency/0 (number|level|address|area in sq m, 0 = unknown|status|x,y; the areas match the municipal event shelters page). Fields with names of people were not collected.
- govmap.json: house numbers from GovMap, [["street number city", "POINT(x y)"]], EPSG:3857.
- muni_play.txt: public playgrounds from the municipal list of sites with approved play equipment (site numbers | name | address |
  OSM park of the same name). Parts of one park at one address are one place.
- bnd, hw, gr, poi, adr, pl .json from OpenStreetMap through Overpass (maps.mail.ru): boundary relation 1382821, bbox 32.110,34.805,32.170,34.885.
- meonot.json (Education Ministry daycares, city code 26500) and tipot.json (Health Ministry tipat halav stations).
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib

RAW, OUT = sys.argv[1], sys.argv[2]
L_ = lambda f: json.load(open(os.path.join(RAW, f), encoding='utf-8'))
O = {k: L_(k + '.json') for k in ('bnd', 'hw', 'gr', 'poi', 'adr', 'pl')}
ROWS = lambda f: [[c.strip() for c in l.split('|')] for l in open(os.path.join(RAW, f), encoding='utf-8') if l.strip()]
LAT0, LON0 = 32.1395, 34.8405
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

# ---------- neighbourhoods: OSM place names (points only, so no neighbourhood is written on the cards) ----------
hoods = []
for e in O['pl']['elements']:
    tg = e.get('tags') or {}
    if tg.get('place') not in ('suburb', 'neighbourhood') or not ecenter(e) or not re.search('[֐-׿]', tg.get('name', '')):
        continue
    x, y = P(*ecenter(e))
    if inside(x, y) and not any(h[0] == clean(tg['name']) for h in hoods):
        hoods.append([clean(tg['name']), x, y])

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


# ---------- address index: GovMap house numbers, then OSM addresses, then OSM street names ----------
addr = collections.defaultdict(dict)
streets = {}
osm_n = gov_n = 0
for o, pt in L_('govmap.json'):
    m = re.fullmatch(r'(.+?) (\d{1,4}[א-ת]?) רמת השרון', clean(o))
    if not m:
        continue
    x, y = P(*merc(*map(float, re.findall(r'-?[\d.]+', pt))))
    st = norm_st(m.group(1))
    if inside(x, y) and m.group(2) not in addr[st]:
        addr[st][m.group(2)] = (x, y); gov_n += 1
# GovMap lists some streets twice, with and without a title (ויצמן, שדרות ויצמן): the longer name stays
for a in sorted(addr, key=len):
    if addr[a] and any(b != a and b.endswith(' ' + a) and addr[a].items() <= addr[b].items() for b in addr):
        gov_n -= len(addr[a]); del addr[a]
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
    return {'נעמי': 'נעומי', 'קרית': 'קריית', 'דויד': 'דוד', 'ככר': 'כיכר', 'קבוץ': 'קיבוץ', 'גרטוד': 'גרטרוד', 'וייצמן': 'ויצמן', 'צהל': 'צהל'}.get(w, w)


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
    if st in addr or st in streets:
        return st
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




# OSM features with a name, for locating places by name
OSM_NAMED = []
for e in O['poi']['elements']:
    tg = e['tags']
    c, nm = ecenter(e), clean(tg.get('name:he') or tg.get('name'))
    if c and nm and inside(*P(*c)):
        OSM_NAMED.append((tg.get('amenity') or tg.get('leisure'), nm, P(*c)))


def osm_named(n, kinds):
    hits = [xy for kd, nm, xy in OSM_NAMED if kd in kinds and nm == n]
    return hits[0] if len(hits) == 1 else None


# municipal GIS sections
GIS, sec = collections.defaultdict(list), ''
for f in ('gis_points.txt', 'gis_shel.txt'):
    for l in open(os.path.join(RAW, f), encoding='utf-8'):
        l = l.rstrip('\n')
        if l.startswith('#'):
            sec = l[1:]
        elif l:
            GIS[sec].append([clean(c).replace("''", '"') for c in l.split('|')])
xy_ = lambda s: tuple(int(v) for v in s.split(','))
zones = []
for n, r in GIS['zones']:
    if n:
        zones.append({'n': 'אזור רישום ' + n, 'city': 'r', 'r': [[int(v) for v in re.split('[ ,]', r)]]})

# kindergartens: the municipal list (names, addresses, ages), with position, phone and length of day from the GIS. Without a GIS row: located by an OSM kindergarten of the same name, else by address
gan_how = collections.defaultdict(list)
gname = lambda s: re.sub(r'\s*\(.*', '', re.sub(r'^גן ', '', re.sub(r'^חט"צ ק\.יערים-', '', s))).replace('-חב"ד', '').replace(' חמד', '').replace(' ממ"ד', '').replace(' - חנ"מ', '').replace(' ח"מ', '').strip()
GG = {}
for r in GIS['gan']:
    if 'לא פעיל' in r[0] or 'רווחה' in r[5] or 'העשרה' in r[0]:
        continue
    assert gname(r[0]) not in GG, r
    GG[gname(r[0])] = r
DAY = lambda t: 'יום לימודים ארוך' if t.startswith('יול') else 'יום לימודים קצר' if t == 'קצר' else 'יום לימודים קצר וארוך' if 'ארוך' in t else ''


_ph = lambda r: re.sub(r'\D', '', r[4].split('/')[0])[-7:]
PH_N = collections.Counter(_ph(r) for r in GIS['gan'])


def gan_phone(r):  # a number listed for four kindergartens or more is not the number of one of them
    d = _ph(r)
    return '03-' + d if len(d) == 7 and PH_N[d] < 4 else ''


for hood, nm, a, age in ROWS('muni_gans.txt'):
    n = 'גן ' + nm
    r = GG.pop(gname(nm), None)
    p = {'c': 'gan', 'n': n, 'a': a, 'meg': 'ממלכתי דתי' if 'חמ"ד' in nm else 'חינוך מיוחד' if age == 'sp' else 'ממלכתי',
         'age': '' if age == 'sp' else age, 'hood': hood, 'src': 'g'}
    if age == 'sp':
        p['sp'] = 1
    if r:
        p['x'], p['y'] = xy_(r[6]); p['ph'] = gan_phone(r); p['aft'] = DAY(r[5]); how = 'gis'
        g = geocode(a)
        if g and not g[2] and math.dist(g[:2], xy_(r[6])) > 300:  # moved: the municipal list for 2026/27 is newer than the map
            p['x'], p['y'] = g[:2]; how = 'moved'
            print('gan far from its address:', n, a, r[3], round(math.dist(g[:2], xy_(r[6]))))
    else:
        g = geocode(a); how = 'addr%d' % g[2] if g else 'none'
        p['x'], p['y'] = g[:2] if g else (0, 0)
        if not g:
            p['noLoc'] = 1
        elif g[2]:
            p['approx'] = g[2]
    gan_how[how].append((n, a))
    add(p)
# kindergartens that are in the GIS and not in the municipal list for 2026/27: shown with a note, never dropped
for k, r in GG.items():
    sp = 'מיוחד' in r[2] or 'שיקומי' in r[0]
    ch = 'חרדי' in r[0] or 'חרידי' in r[0] or 'חרדי' in r[2]
    n = r[0].replace('חרידי', 'חרדי')
    p = {'c': 'gan', 'n': n, 'a': r[3].replace('אורבוך', 'הרב אוורבוך'), 'meg': 'חינוך מיוחד' if sp else 'חרדי' if ch else 'ממלכתי', 'ph': gan_phone(r), 'aft': DAY(r[5]),
         'age': '3' if r[2] == 'טרום טרום חובה' else '', 'src': 'g'}
    p['meg'] += ' (מופיע במפת העירייה ולא ברשימת הגנים לתשפ״ז, כדאי לברר בעירייה)'
    if sp:
        p['sp'] = 1
    p['x'], p['y'] = xy_(r[6])
    gan_how['gis only'].append((n, r[3])); add(p)

# daycares: Education Ministry (code 26500), located by address
no_loc_dc, dc_approx = [], []
KFAR = next(P(*ecenter(e)) for e in O['pl']['elements'] if e.get('tags', {}).get('name') == 'הכפר הירוק' and 'lat' in e)
for m in json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8')):
    st = re.sub(r'^שכ\s+', '', clean(m['rechoV_MISGERET'])); hn = str(m['mispaR_BAIT'] or '').strip()
    if hn == '0':
        hn = ''
    a = (st + ' ' + hn).strip()
    n = re.sub(r'\s+בע"?\'*"?מ?$', '', clean(m['sheM_MISGERET_IRGUNIT']).replace("''", '"')).strip(' -')
    p = {'c': 'daycare', 'n': n, 'a': a, 'st': clean(m['teuR_STATUS_RISHUY']),
         'ph': phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON'])) if m.get('telephonE_MAON') else '',
         'own': clean(m['sheM_BAALUT']), 'sem': str(m['semeL_MISGERET_IRGUNIT']), 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e'}
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if m.get('teuR_SHLAV_TIPUL') and 'צו הפסקה' in m['teuR_SHLAV_TIPUL']:
        p['warn'] = 1
    if st == 'הכפר הירוק':  # a youth village without streets
        g = (osm_named('בית ספר קינג סולומון', ('school',)) if 'קינג' in n else KFAR) + (3, st)
    else:
        g = geocode(a)
    if g:
        p['x'], p['y'] = g[:2]
        if g[2]:
            p['approx'] = g[2]; dc_approx.append((n, a, g[2], g[3]))
    else:
        p['x'], p['y'], p['noLoc'] = 0, 0, 1; no_loc_dc.append((n, a))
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
    ins = inside(x, y) or cn == 'רמת השרון'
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

# playgrounds: the municipal list, moved to the OSM playground or park of the same place when one is found, then OSM playgrounds
# more than 60 m from any municipal one
osm_xy = lambda *kinds: [P(*ecenter(e)) for e in O['poi']['elements'] if e['tags'].get('leisure') in kinds and ecenter(e)]
OPLAY = [q for q in osm_xy('playground') if inside(*q)]
play_pts, play_how = [], collections.defaultdict(list)
gard_key = lambda s: re.sub(r'^(גן|גינת|חורשת|פארק) (ע"ש )?', '', s).replace("'", '').replace('"', '').replace('יהושע ', '').replace(' אלחנן', '').lstrip('ה')
GARD = collections.defaultdict(list)
for n, q in GIS['gard']:
    if n:
        GARD[gard_key(n)].append(xy_(q))
for num, n, a, park in ROWS('muni_play.txt'):
    ap = 0
    m = re.fullmatch(r'(32\.\d+),(34\.\d+)', a)
    q = P(float(m.group(1)), float(m.group(2))) if m else None
    how = 'coords'
    if not q:
        g = geocode(a)
        q, ap, how = (g[:2], g[2], 'addr%d' % g[2]) if g else (None, 0, 'none')
        pk = osm_named(park, ('park', 'garden', 'playground')) if park else None
        if pk and (ap or not q):
            q, ap, how = pk, 0, 'park'
        gq = GARD.get(gard_key(n)) or []
        if len(gq) == 1 and (ap or not q or math.dist(gq[0], q) < 150):
            q, ap, how = gq[0], 0, 'gis'
        if q:
            near = min((o for o in OPLAY if o not in play_pts), key=lambda o: math.dist(o, q), default=None)
            if near and math.dist(near, q) < (60 if not ap else 120):
                q, ap, how = near, 0, how + '+osm'
    play_how[how].append((n, a))
    p = {'c': 'play', 'n': n, 'a': '' if m else a, 'src': 'g'}
    if q:
        p['x'], p['y'] = q
        if ap:
            p['approx'] = ap
    else:
        p['x'], p['y'], p['noLoc'] = 0, 0, 1
    if add(p) and q:
        play_pts.append(q)
osm_play = 0
for q in OPLAY:
    if any(math.dist(q, o) < 60 for o in play_pts):
        continue
    if add({'c': 'play', 'x': q[0], 'y': q[1], 'n': 'גן שעשועים', 'src': 'o'}):
        play_pts.append(q); osm_play += 1

# gardens: municipal public gardens, community gardens and dog parks, then OSM parks, named gardens and dog parks farther than 60 m
g_pts, d_pts = [], []
for n, q in GIS['gard']:
    x, y = xy_(q)
    n = n.replace('זבוטנסקי', "ז'בוטינסקי") or 'גינה ציבורית'
    if add({'c': 'garden', 'x': x, 'y': y, 'n': n, 't': ('פארק' if n.startswith('פארק') else 'חורשה' if re.match('חורשת|יער', n) else 'גינה ציבורית') + ', לפי העירייה', 'src': 'g'}):
        g_pts.append((x, y))
for n, q in GIS['comg']:
    x, y = xy_(q)
    n = 'גינה קהילתית ' + {'אלכסנ': 'אלכסנדרוני', 'נווה רסק': 'נווה רסקו'}.get(re.sub(r'^גינה קהיל\S* ', '', n), re.sub(r'^גינה קהיל\S* ', '', n))
    add({'c': 'garden', 'x': x, 'y': y, 'n': n, 't': 'גינה קהילתית, לפי העירייה', 'src': 'g'})
for n, _, q in GIS['dog']:
    x, y = xy_(q)
    add({'c': 'garden', 'x': x, 'y': y, 'n': 'גינת כלבים ' + n.replace("רח' ", '').replace(' מול תברואה', ''), 't': 'גינת כלבים, לפי העירייה', 'src': 'g'}); d_pts.append((x, y))
for e in O['poi']['elements']:
    tg = e['tags']; k = tg.get('leisure'); c = ecenter(e)
    if k not in ('park', 'garden', 'dog_park') or not c:
        continue
    nm = clean(tg.get('name:he') or tg.get('name'))
    if not re.search('[\u0590-\u05ff]', nm):
        nm = ''
    if k == 'garden' and not nm:
        continue
    x, y = P(*c)
    if k == 'dog_park':
        if all(math.dist((x, y), q) > 100 for q in d_pts):
            add({'c': 'garden', 'x': x, 'y': y, 'n': 'גינת כלבים', 't': 'גינת כלבים', 'src': 'o'})
        continue
    if any(math.dist((x, y), q) < 60 for q in g_pts) or (nm and gard_key(nm) in GARD and min(math.dist((x, y), q) for q in GARD[gard_key(nm)]) < 300):
        continue
    if add({'c': 'garden', 'x': x, 'y': y, 'n': nm or 'גינה ציבורית', 't': 'פארק' if nm.startswith('פארק') else 'גינה ציבורית', 'src': 'o'}):
        g_pts.append((x, y))

# community centres, libraries and culture: the municipal GIS. Library phones and addresses from the municipal site
for n, a, ph, q in GIS['mat']:
    if 'תנועת' in n:
        continue
    x, y = xy_(q)
    n = {'הקתדרה': 'הקתדרה, מרכז קהילתי'}.get(n, n.split(' - ')[0]).replace('מתנ"ס קריית', 'מרכז קהילתי קריית')
    add({'c': 'comm', 'x': x, 'y': y, 'n': n, 'a': a.replace('הסיפן', 'הסייפן'), 'ph': '03-' + ph if ph else '', 't': 'מרכז קהילתי, לפי העירייה', 'src': 'g'})
LIB = {'ספריית דעת': ('ספריית דעת', 'יגאל אלון 4', '03-5404488'), 'יד לבנים-היכל תרבות': ('הספרייה המרכזית', 'המחתרת 2', '03-5408003'),
       'ספריית דורון': ('ספריית דורון', 'הבאר 1', '03-5489327'), 'ספריית גולן': ('ספריית גולן', 'הבנים 46', '')}
for k, _, q in GIS['lib']:
    n, a, ph = LIB[k]
    x, y = xy_(q)
    add({'c': 'comm', 'x': x, 'y': y, 'n': n, 'a': a, 'ph': ph, 't': 'ספרייה עירונית, לפי העירייה', 'src': 'g'})
CULT = {'מוזיאון גיאולוגי': ('מוזיאון', '03-5497185'), 'קונסרבטוריון': ('מוזיקה', '03-5407580'), 'מרכז אורנה': ('מוזיקה ומחול', '03-5403348'), 'הגלריה העירונית': ('גלריה', '')}
for n, a, _, _, q in GIS['cult']:
    k = next((k for k in CULT if n.startswith(k)), None)
    if not k:
        continue
    x, y = xy_(q)
    n = {'מוזיאון גיאולוגי': 'המוזיאון הגיאולוגי', 'מרכז אורנה': 'מרכז אורנה ליבר, מוזיקה ומחול', 'הגלריה העירונית': 'הגלריה העירונית לאמנות עכשווית'}.get(k, n)
    add({'c': 'comm', 'x': x, 'y': y, 'n': n, 'a': a.replace('הפלמח', 'הפלמ"ח').replace('וייצמן', 'שדרות ויצמן'), 'ph': CULT[k][1], 't': 'תרבות, ' + CULT[k][0] + ', לפי העירייה', 'src': 'g'})

# shelters: the municipal GIS. The status there is about daily use, so only shelters used by tenants get a remark
s_seen = set()
for num, lv, a, cap, st, q in GIS['shel']:
    x, y = xy_(q)
    por = st == 'מבנה יביל'
    t = ('מבנה מיגון יביל' if por else 'מקלט ציבורי') + (', שטח ' + cap + ' מ״ר' if cap != '0' else '')
    if 'דיירים' in st:
        t += ', בשימוש דיירים ולכן ייתכן שאינו פתוח לציבור'
    a = a.replace(',', ', ').replace('  ', ' ').replace('הצערים', 'הצעירים').replace(' -19-21', ' 19-21').replace('אושיסקין', 'אוסישקין').replace('(בתוך', ' (בתוך').replace('הילל', 'הלל').replace('יהושוע', 'יהושע').replace('תרפד', 'תרפ"ד').replace('זבוטינסקי', "ז'בוטינסקי").replace('שצפ', 'השצ"פ').replace('הסנטטי', 'הסינתטי').replace('סמ ', "סמ' ").replace('הדיור מוגן', 'הדיור המוגן').replace('מוסיקה', 'מוזיקה')
    add({'c': 'shelter', 'x': x, 'y': y, 'n': ('מבנה מיגון ' if por else 'מקלט ציבורי ') + num, 'a': a, 't': t + ', לפי העירייה', 'lv': 'תת קרקעי' if lv == 'תחתי' else 'עילי', 'src': 'g'})
    s_seen.add((x, y))
osm_s = 0
for e in O['poi']['elements']:
    tg = e['tags']; c = ecenter(e)
    if 'bomb_shelter' not in (tg.get('shelter_type'), tg.get('bunker_type')) or not c:
        continue
    x, y = P(*c)
    if inside(x, y) and all(math.dist((x, y), q) > 60 for q in s_seen):
        add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מקלט ציבורי', 't': 'מקלט ציבורי, לפי OpenStreetMap', 'src': 'o'}); osm_s += 1


# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: govmap', gov_n, 'osm', osm_n, 'streets', len(addr_out), 'streets w/o nums', len(streets))
print('gan', {k: (len(v), v) for k, v in gan_how.items()})
print('daycare approx', dc_approx, 'noLoc', no_loc_dc)
print('tipa', [(p['n'], p.get('oc')) for p in pts if p['c'] == 'tipa'])
print('play', {k: (len(v), v) for k, v in play_how.items()}, 'osm', osm_play)
print('comm', [(p['n'], p['src'], p.get('approx')) for p in pts if p['c'] == 'comm'], 'hoods', [h[0] for h in hoods])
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
        'pts': pts, 'zones': zones, 'labels': labels}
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
