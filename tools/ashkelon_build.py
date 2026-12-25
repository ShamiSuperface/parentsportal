"""Build the Ashkelon data and walk blocks from raw sources.
Usage: python3 tools/ashkelon_build.py RAW_DIR OUT_DIR
Sources, collected on 25.12.2026:
- muni.json, from the municipal website (https://ashkelon.muni.gov.il), staff names and private mobile numbers were not collected:
  reg (state kindergartens for 5787, PDF of 11.10.2026), sp (special education, PDF of 17.12.2026), muk (recognised non-official
  kindergartens, PDF of 4.11.2026), shelters (the current public shelter list; num is the municipal shelter number, matched by hand to
  the map layer), comm (community centres, from https://reshetashkelon.org.il).
- gis.json, from the municipal ArcGIS Online account (services2.arcgis.com/5gNmRQS5QY72VLq4): k26 (kindergartens 2026: name, address),
  kn and k17 (older kindergarten layers, used by code), gar (garden areas by garden name, 2017), sh (public shelters 2021, without the key
  holders), play (playground equipment by garden name). Every row ends with lon, lat.
- govmap.json: adr (house numbers by street), st (street points) and poi, from the search of https://www.govmap.gov.il.
- osm.json from OpenStreetMap through Overpass: bnd (relation 1376782), hw, gr, poi, adr. bbox 31.605,34.478,31.732,34.630.
- meonot.json (Education Ministry daycares, Ashkelon is code 71001, without the managers' names) and tipot.json (Health Ministry).
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib

RAW, OUT = sys.argv[1], sys.argv[2]
G = json.load(open(os.path.join(RAW, 'gis.json'), encoding='utf-8'))
W = json.load(open(os.path.join(RAW, 'muni.json'), encoding='utf-8'))
V = json.load(open(os.path.join(RAW, 'govmap.json'), encoding='utf-8'))
O = json.load(open(os.path.join(RAW, 'osm.json'), encoding='utf-8'))
LAT0, LON0 = 31.67, 34.57
CO = math.cos(math.radians(LAT0)) * 111320
P = lambda lat, lon: (round((lon - LON0) * CO), round((lat - LAT0) * 110540))
Pf = lambda lat, lon: ((lon - LON0) * CO, (lat - LAT0) * 110540)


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

# ---------- neighbourhoods: OSM points. A place gets the nearest one, up to 700 m ----------
HN = {'רמת בן גוריון / שמשון': 'רמת בן גוריון', "שיקמים / שמשון ב'": 'שיקמים', "נווה אלונים / שמשון ג'": 'נווה אלונים', 'אזור התעשיה הקלה': 'אזור התעשייה הקלה',
      'אזור התעשיה הדרומי': 'אזור התעשייה הדרומי', 'אזור התעשיה הצפוני': 'אזור התעשייה הצפוני'}
# sub-quarters named after the Gush Katif settlements sit inside the Herzog quarter
SMALL = {'מורג', 'גדיד', 'פריחת הניסנית', 'עין הבדולח', 'שירת הים', 'נצר חזני', 'נוף ים', 'רפיח ים', 'גן אור'}
hoods = []
for e in O['poi']['elements']:
    tg = e['tags']
    nm = clean(tg.get('name:he') or tg.get('name'))
    if tg.get('place') in ('neighbourhood', 'suburb', 'proposed') and ecenter(e) and nm not in SMALL and inside(*P(*ecenter(e))):
        hoods.append([HN.get(nm, nm), *P(*ecenter(e))])


def hood_at(x, y):
    h = min(hoods, key=lambda h: math.dist((x, y), h[1:]))
    return h[0] if math.dist((x, y), h[1:]) < 700 else ''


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


# ---------- address index: GovMap addresses, OSM addresses, street names ----------
def skey(s):
    """same words in any order: the municipal layer writes the family name first and has spelling doubles"""
    ws = [w for w in re.split(r'[\s\-]+', re.sub(r"[\"'״׳.]", '', s)) if w and w not in ('שד', 'שדרות', 'רחוב', 'רח')]
    return ' '.join(sorted(ws))


osm_names = {}
for nm, rc, pl in labels_src:
    if inside(*pl[len(pl) // 2]):
        osm_names.setdefault(skey(norm_st(nm)), norm_st(nm))
addr = collections.defaultdict(dict)
gis_n = 0
for st0, row in V['adr'].items():
    st = norm_st(st0)
    if not st or re.search(r'\d', st):
        continue
    nm = osm_names.get(skey(st), st)
    for hn, lon, lat in row:
        x, y = P(lat, lon)
        if inside(x, y) and hn not in addr[nm]:
            addr[nm][hn] = (x, y); gis_n += 1
by_key = {skey(n): n for n in addr}
streets, osm_n = {}, 0
for e in O['adr']['elements']:
    tg = e.get('tags') or {}
    st, hn = norm_st(tg.get('addr:street', '')), clean(tg.get('addr:housenumber', '')).replace("'", '')
    c = ecenter(e)
    if not st or not c or not re.search('[א-ת]', st) or not re.fullmatch(r'\d{1,3}[א-ת]?', hn):
        continue
    x, y = P(*c)
    st = by_key.get(skey(st), st)
    if not inside(x, y) or hn in addr.get(st, {}):
        continue
    addr[st][hn] = (x, y); osm_n += 1
    by_key.setdefault(skey(st), st)
addr = {k: v for k, v in addr.items() if v and not re.search(r'\d', k)}
for nm, rc, pl in sorted(labels_src, key=lambda t: -sum(math.dist(a, b) for a, b in zip(t[2], t[2][1:]))):
    nm = norm_st(nm)
    if nm in streets or re.search(r'\d', nm) or skey(nm) in by_key:
        continue
    mid = pl[len(pl) // 2]
    if inside(*mid):
        streets[nm] = [round(mid[0]), round(mid[1])]
for nm0, (lon, lat) in V['st'].items():
    nm = norm_st(nm0)
    if nm not in streets and not re.search(r'\d', nm) and skey(nm) not in by_key and skey(nm) not in {skey(q) for q in streets} and inside(*P(lat, lon)):
        streets[nm] = list(P(lat, lon))
addr_out = {st: [[h, x, y] for h, (x, y) in sorted(v.items(), key=lambda kv: numkey(kv[0]))] for st, v in addr.items()}
streets = {k: v for k, v in streets.items() if k not in addr_out}


def wnorm(w):
    w = w.replace('"', '').replace("'", '').replace('״', '').replace('׳', '')
    if len(w) > 3 and w[0] == 'ה':
        w = w[1:]
    return {'דויד': 'דוד', 'ככר': 'כיכר', 'קבוץ': 'קיבוץ', 'וייצמן': 'ויצמן', 'צהל': 'צהל'}.get(w, w)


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


def add(p):
    x, y = p['x'], p['y']
    if not p.get('noLoc') and not p.get('out') and not inside(x, y):
        # municipal places just outside the OSM boundary line are kept (the two boundaries differ by a few metres)
        if p.get('src') == 'g' and dist_to_boundary(x, y) < 250:
            print('outside the OSM boundary, kept:', p['c'], p['n'], p.get('a'), round(dist_to_boundary(x, y)))
        else:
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




def ph8(s):
    """Ashkelon landlines are written without the 08 prefix."""
    d = re.sub(r'\D', '', str(s or ''))
    return phone('08' + d if len(d) == 7 else d)


# ---------- kindergartens ----------
def nabbr(a):
    a = clean(a).replace('כלפון הכהן', 'משה כלפון הכהן').replace('משה משה', 'משה')
    for x, y in ST_FIX:
        a = re.sub(x, y, a)
    return re.sub(r"^(רחוב|רח')\s+", '', re.sub(r'\(.*?\)|,.*$', '', a)).strip()


# street spellings that differ between the municipal lists and the address index
ST_FIX = [(r"^א\.דה רוטשילד", 'אדמונד דה רוטשילד'), (r'^חיבי אהרון', 'אהרון חייבי'), (r"^שד '?עופר", 'עופר אברהם'), (r"^שד' (עופר|אברהם עופר)", 'עופר אברהם'),
          (r'^הרב משה כהן כלפון', 'הרב משה כלפון הכהן'), (r"^אלעיזר מילרוד 5ג'", 'אליעזר מילרוד 5'), (r'^(בוטרשוילי|בוטראשוילי)', 'אהרון בוטראשווילי'),
          (r'^זבוטינסקי', "ז'בוטינסקי"), (r'^סמילנסקי', 'סמולנסקין'), (r'^הרב ספו ', 'הרב ספרו '), (r'^סמטת בילו', 'ביל"ו'), (r"^רח' ", ''),
          (r'^דיזראלי', 'דיזרעאלי'), (r'^רחוב המור', 'מור'), (r'^אחיאשר', 'אריה אחישר'), (r'^קאפח', 'אהרון קאפח'), (r'^זונאבנד', 'יחזקאל זונאבנד'), (r'^(סמטת )?הפורצים', 'גדוד הפורצים'), (r'^נוה שלום', 'נווה שלום'), (r'^ד?דזרעאלי', 'דיזרעאלי'), (r'^הרדוף', 'ההרדוף'), (r'^דוב ברייר', 'דב ברייר'), (r'^שפייה', 'שפיה'), (r'^הרב נורוק', 'הרב מרדכי נורוק'), (r'^אגודת ישראל –בנים', 'אגודת ישראל'), (r'^החוחית', 'חסידה'), (r'^(ש |שד )?רמת אשכול', 'רמת אשכול')]
nk0 = lambda s: re.sub(r"[\s'\"\-״׳()–,]", '', re.sub(r'\([^)]*\)|תורני|חמ"ד|ממ"ד|מאוחד|-\s*(בנים|בנות)', '', clean(s))).replace('הריצ', 'הרייצ')
base = lambda s: re.sub(r"\s+[אבגדה]'?$|\s*\d+$", '', re.sub(r"\([^)]*\)|תורני|חמ\"ד|ממ\"ד|-\s*(בנים|בנות)", '', clean(s))).strip()
K26 = [{'n': clean(k[0]), 'a': clean(k[1]), 'xy': P(k[3], k[2]), 'used': False} for k in G['k26'] if k[2]]
BYSEM = collections.defaultdict(list)
for k in G['kn']:
    if k[6] and k[-1]:
        BYSEM[str(k[6])].append(P(k[-1], k[-2]))
for k in G['k17']:
    if k[0] and k[-1]:
        BYSEM[str(k[0])].append(P(k[-1], k[-2]))
HOOD = {'נוה הדרים': 'נווה הדרים', 'סיטי': 'הסיטי', 'עיר היין דרום': 'עיר היין', 'עיר היין צפון': 'עיר היין', 'עיר היין צפון/דרום': 'עיר היין', 'פארק אלון': 'גבעת ציון',
        'שמשון': 'שמשון', 'חב"ד': '', 'ממלכתי חרדי': '', 'שיכונים': ''}
kg_loc, listed = collections.Counter(), []


sadr = lambda a: (key(split_addr(nabbr(a))[0]), split_addr(nabbr(a))[1])


def place_kg(n, a0, sem):
    """(x, y, approx): the house number, moved to the municipal point of the same kindergarten when that is within 150 m"""
    g = geocode(nabbr(a0))
    same = [k for k in K26 if base(k['n']) == base(n)]
    gp = [k['xy'] for k in same] + BYSEM.get(sem, [])
    if g and not g[2]:
        near = [q for q in gp if math.dist(q, g[:2]) < 150]
        kg_loc['address + municipal point' if near else 'address'] += 1
        return (min(near, key=lambda q: math.dist(q, g[:2])) if near else g[:2]) + (0,)
    # the house number is not in the index: a municipal point with the same street, or near the nearest number
    st = [k['xy'] for k in same if sadr(k['a'])[0] == sadr(a0)[0]]
    here = [k['xy'] for k in K26 if sadr(k['a']) == sadr(a0) and split_addr(a0)[1]]
    near = st or here or [q for q in gp if g and math.dist(q, g[:2]) < 400]
    if near:
        kg_loc['municipal point'] += 1
        return near[0] + (0,)
    if g:
        kg_loc['approx %d' % g[2]] += 1
        print('kg approx', n, a0, g)
        return (g[0], g[1], g[2])
    print('KG NO LOCATION', n, a0, gp[:2])
    kg_loc['none'] += 1
    return None


def add_kg(p, hood, n, a0, sem):
    q = place_kg(n, a0, sem)
    if q:
        p['x'], p['y'] = q[:2]
        if q[2]:
            p['approx'] = q[2]
        p['hood'] = hood or hood_at(*q[:2])
    else:
        p['x'], p['y'], p['noLoc'], p['hood'] = 0, 0, 1, hood
    q = add(p)
    if q:
        listed.append(q)


sems = set()
show_a = lambda a: re.sub(r"^שד (?='?[א-ת])", "שד' ", re.sub(r"^רח(וב|')\s+", '', re.sub(r"^שד '?עופר", "שד' עופר", re.sub(r"^סמטת בילו", 'סמטת ביל"ו', re.sub(r'^עין כפיר', 'עין הכפיר', clean(a))))))
for k in W['reg']:
    nm = clean(re.sub(r'\(מאוחד\)', '', k['n'])).replace('הרייץ', 'הריי"צ')
    p = {'c': 'gan', 'n': 'גן ' + re.sub(r'\s*-\s*(?=בנים|בנות)', ', ', nm), 'a': show_a(k['a']), 'ph': ph8(k['ph']), 'num': k['sem'], 'src': 'w',
         'age': {'רב גילאי': '3,4,5'}.get(k['age'], k['age']),
         'meg': 'ממלכתי דתי (חב"ד)' if k['hood'] == 'חב"ד' else {'ממלכתי-דתי': 'ממלכתי דתי', 'ממ"ח': 'ממלכתי חרדי'}.get(k['meg'], k['meg'])}
    if 'מאוחד' in k['n']:
        p['t'] = 'גן מאוחד: משלב ילדים בחינוך מיוחד, לפי העירייה'
    sems.add(k['sem'])
    add_kg(p, HOOD.get(k['hood'], k['hood']), k['n'], k['a'], k['sem'])
SPT = {'תקשורת': 'תקשורת', 'עיכוב': 'עיכוב התפתחותי', 'מש"ה': 'מוגבלות שכלית התפתחותית', 'C.P': 'שיתוק מוחין'}
for k in W['sp']:
    if k['sem'] in sems:
        print('sp twice', k); continue
    sems.add(k['sem'])
    nm = re.sub(r'^גן\s+', '', re.sub(r'\(\s*', ' (', k['n']))
    add_kg({'c': 'gan', 'n': 'גן ' + nm, 'a': show_a(k['a']), 'ph': phone(k['ph']), 'num': k['sem'], 'src': 'w', 'sp': 1, 'meg': 'חינוך מיוחד: ' + SPT[k['ty']]}, '', nm, k['a'], k['sem'])


def muk_age(s):
    if 'רב' in s:
        return '3,4,5'
    s = re.sub(r'\s|\.', '', s).replace('טרם', 'טרום').replace('טרוםחובה', 'טחובה').replace('-חדש', '')
    o = set()
    for w in s.split('+'):
        o.add('3' if w in ('טט', 'טטחובה') else '4' if w == 'טחובה' else '5' if w == 'חובה' else w)
    assert o <= {'3', '4', '5'}, s
    return ','.join(sorted(o))


for k in W['muk']:
    if k['sem'] in sems:
        continue  # the state ultra-orthodox kindergartens are in both lists
    sems.add(k['sem'])
    nm = re.sub(r'\s*-\s*', ', ', k['n']).replace('הישבות', 'הישיבות').replace('מעין', 'מעיין')
    org = k['org'].replace(' -פרטי', '')
    add_kg({'c': 'gan', 'n': 'גן ' + nm, 'a': show_a(k['a']).replace('זבוטינסקי', "ז'בוטינסקי"), 'ph': phone(k['ph']), 'num': k['sem'], 'src': 'w', 'age': muk_age(k['age']),
            'meg': 'מוכר שאינו רשמי', 't': 'לפי העירייה, גן של ' + org}, HOOD.get(k['hood'], k['hood']), k['n'], k['a'], k['sem'])
# several classes in one building share the same point: spread them a few metres so each can be tapped
seen = collections.Counter()
for q in listed:
    if q.get('noLoc'):
        continue
    k = (q['x'], q['y']); i = seen[k]; seen[k] += 1
    if i:
        q['x'] += round(9 * math.cos(i * 2.4)); q['y'] += round(9 * math.sin(i * 2.4))
# kindergartens that are only in the 2026 municipal map
gis_only, not_added = [], []
OLD = re.compile(r'חכ"ל|^נשיא הרצוג \d|^שיכון עובדים|^אפר[יו]דר \d|^גבעת ציון \d|^ברנע|^גן הורדים \d|לשעבר|שעבר|^מעון')
for k in K26:
    if not k['n'] or OLD.search(k['n']) or any(base(q['n'][3:]) == base(k['n']) and math.dist((q['x'], q['y']), k['xy']) < 500 for q in listed) \
            or any(math.dist((q['x'], q['y']), k['xy']) < 70 for q in listed):
        not_added.append((k['n'], k['a'])); continue
    if any(g[0] == base(k['n']) and math.dist(g[1], k['xy']) < 120 for g in gis_only):
        continue
    a = re.sub(r'\s+(\d{4,}|0)$', '', k['a'])
    if add({'c': 'gan', 'x': k['xy'][0], 'y': k['xy'][1], 'n': 'גן ' + re.sub(r'\s*–\s*', ', ', re.sub(r'^גן\s+|^ה(?=גן )', '', k['n'])).strip(), 'a': a,
            't': 'מופיע רק במפת העירייה, ולא ברשימות הגנים באתר העירייה', 'hood': hood_at(*k['xy']), 'src': 'g'}):
        gis_only.append((base(k['n']), k['xy'], a))
print('kg listed', len(listed), dict(kg_loc))
print('gis only', len(gis_only), [(g[0], g[2]) for g in gis_only])
print('in the map only, not added', len(not_added), sorted(set(not_added)))

# ---------- daycares: Education Ministry (code 71001), located by address ----------
M = json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8'))
M = [m for m in M['list'] if m.get('codE_YISHUV_MISGERET') == 71001]
no_loc_dc, dc_approx = [], []
for m in M:
    st = re.sub(r'^סמ\s+', "סמ' ", re.sub(r'^(שד|ש)\s+(?=\S)', "שד' ", clean(m['rechoV_MISGERET']))); hn = str(m['mispaR_BAIT'] or '').strip()
    a = (st + ' ' + ('' if hn == '0' else hn)).strip()
    ph = phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON'])) if m.get('telephonE_MAON') else ''
    p = {'c': 'daycare', 'n': clean(clean(m['sheM_MISGERET_IRGUNIT']).replace('"', '')).strip(' -'), 'a': a, 'st': clean(m['teuR_STATUS_RISHUY']), 'ph': ph, 'own': clean(m['sheM_BAALUT']),
         'sem': str(m['semeL_MISGERET_IRGUNIT']), 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e'}
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if m.get('teuR_SHLAV_TIPUL') and 'צו הפסקה' in m['teuR_SHLAV_TIPUL']:
        p['warn'] = 1
    g = geocode(re.sub(r"^(שד'|סמ')\s+", '', nabbr(a)))
    if not g and st.endswith('רמת אשכול') and 'אמונה' in p['own']:
        g = (*P(31.66507, 34.59182), 2, 'רמת אשכול')  # the Emunah daycare building in the municipal public-buildings layer
    if g:
        p['x'], p['y'], p['hood'] = g[0], g[1], hood_at(g[0], g[1])
        if key(g[3]) != key(split_addr(re.sub(r"^(שד'|סמ')\s+", '', a))[0]):
            print('dc street', a, '->', g[3])
        if g[2]:
            p['approx'] = g[2]; dc_approx.append((p['n'], a, g[2], g[3]))
    else:
        p['x'], p['y'], p['noLoc'] = 0, 0, 1; no_loc_dc.append((p['n'], a))
    # the ministry calls these only by quarter: add the operator
    ORG = 'ויצו' if 'ויצו' in p['own'] else 'אמונה' if 'אמונה' in p['own'] else 'נעמת' if 'נעמ' in p['own'] else ''
    if ORG and ORG not in p['n']:
        p['n'] = 'מעון ' + ORG + ' ' + p['n']
    elif 'החברה העירונית' in p['own'] and not p['n'].startswith('מעון'):
        p['n'] = 'מעון ' + p['n']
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
    ins = inside(x, y) or cn == 'אשקלון'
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

# ---------- playgrounds: municipal playground equipment, grouped by garden name, then OSM ----------
EQ = {'נענוע קפיץ': 'נדנדות קפיץ', 'נדנדה': 'נדנדות', 'משולב': 'מתקן משולב', 'מגלשה': 'מגלשה', 'כרוסלה': 'קרוסלה', 'משפך סל': 'משפך סל', 'אחר': ''}


def gname(n):
    n = clean(n).replace("''", '"').replace('רמבם', 'רמב"ם').replace('חידא', 'חיד"א').replace('מתנס', 'מתנ"ס').replace('רוגזין', 'רוגוזין').replace('יהושוע', 'יהושע').replace('כושר כושר', 'כושר')
    n = re.sub(r'ב\.כ$', 'בר כוכבא', re.sub(r"מגרש מס' ", 'מגרש ', n))
    if n == 'מתחם כלבים עופר אברהם':
        return 'גינת הכלבים עופר אברהם'
    n = re.sub(r'^מבנן (\d+) (.*)$', r'\2 (מבנן \1)', n)
    n = re.sub(r'^חורשה ', 'חורשת ', re.sub(r'^כושר ', 'גן כושר ', n))
    return n if re.match(r'(גן|גני|גינת|פארק|מגרש|חורשה|חורשת)\s', n) else 'גינת ' + n


def clusters(rows, d):
    out = []
    for r in rows:
        hit = [c for c in out if any(math.dist(r[1], q[1]) < d for q in c)]
        new = [r] + [q for c in hit for q in c]
        out = [c for c in out if c not in hit] + [new]
    return out


play_pts, fit = [], []
grp = collections.defaultdict(list)
for n, kind, lon, lat in G['play']:
    grp[gname(n)].append((kind, P(lat, lon)))
for nm, rows in grp.items():
    if 'כלבים' in nm:
        continue
    for r in clusters(rows, 150):
        eq = [q for q in r if q[0] != 'מתקן כושר']
        real = [q for q in eq if q[0] != 'אחר']
        fx = [q for q in r if q[0] == 'מתקן כושר']
        if fx:
            fit.append((sum(q[1][0] for q in fx) / len(fx), sum(q[1][1] for q in fx) / len(fx), nm))
        if not real:
            continue
        x, y = round(sum(q[1][0] for q in eq) / len(eq)), round(sum(q[1][1] for q in eq) / len(eq))
        w = [EQ[k] for k in EQ if EQ[k] and any(q[0] == k for q in eq)]
        if add({'c': 'play', 'x': x, 'y': y, 'n': nm, 't': 'גן שעשועים, לפי העירייה: ' + ', '.join(w), 'hood': hood_at(x, y), 'src': 'g'}):
            play_pts.append((x, y))
muni_play = len(play_pts)
for e in O['poi']['elements']:
    tg = e['tags']
    c = ecenter(e)
    if tg.get('leisure') != 'playground' or not c or tg.get('access') in ('private', 'no'):
        continue
    x, y = P(*c)
    if not inside(x, y) or any(math.dist((x, y), q) < (70 if i < muni_play else 25) for i, q in enumerate(play_pts)):
        continue
    nm = clean(tg.get('name:he') or tg.get('name'))
    if add({'c': 'play', 'x': x, 'y': y, 'n': nm if re.search('[א-ת]', nm) else 'גן שעשועים', 'hood': hood_at(x, y), 'src': 'o'}):
        play_pts.append((x, y))

# ---------- gardens: municipal garden areas by name. Roadside strips, squares, passages, building plots and institutions are left out ----------
BADG = re.compile(r'^(כיכר|אי תנועה|מדרכה|שול |מעבר|חניה|שצ|שביל|מבנן|ערוגת|מתנס|אזור תעשיה|מדשאה)|^(ב|לוגיסטיקה|מרינה|בית העם|היכל התרבות|יד לבנים|הספריה|החוף הנפרד|הכנסיה הביזאנטית|בית אלקה|עזרא|נווה אילן|אשכולי פז|אחווה|וולדנברג|מגרש .*|יונה|מלאכי|עמוס|מכובדים|בית עלי|בית הילדים)$')
grp = collections.defaultdict(list)
for n, ty, h, area, lon, lat in G['gar']:
    if clean(n) and lon and not BADG.search(clean(n)):
        grp[gname(n)].append((area or 0, P(lat, lon)))
g_pts, small = [], []
dogs = [P(*ecenter(e)) for e in O['poi']['elements'] if e['tags'].get('leisure') == 'dog_park' and ecenter(e)]
dogs = [q for q in dogs if inside(*q)]
dog_done = set()
for nm, rows in sorted(grp.items(), key=lambda t: -sum(r[0] for r in t[1])):
    for r in clusters(rows, 200):
        ar = sum(q[0] for q in r)
        if ar < 400:
            small.append(nm); continue
        x, y = round(sum(q[1][0] * max(q[0], 1) for q in r) / sum(max(q[0], 1) for q in r)), round(sum(q[1][1] * max(q[0], 1) for q in r) / sum(max(q[0], 1) for q in r))
        rad = max(60, math.sqrt(ar / math.pi) + 25)
        w = []
        if any(math.dist((x, y), q[:2]) < rad for q in fit):
            w.append('מתקני כושר')
        for i, q in enumerate(dogs):
            if i not in dog_done and math.dist((x, y), q) < 90:
                w.append('גינת כלבים'); dog_done.add(i); break
        kind = 'גינת כלבים' if 'כלבים' in nm else 'פארק' if nm.startswith('פארק') else 'חורשה' if nm.startswith('חורש') else 'גינה ציבורית'
        if kind == 'גינת כלבים':
            w = []
            dog_done |= {i for i, q in enumerate(dogs) if math.dist((x, y), q) < 120}
        if any(math.dist((x, y), q[:2]) < 30 for q in g_pts):
            continue
        if add({'c': 'garden', 'x': x, 'y': y, 'n': nm, 't': kind + ', לפי העירייה' + (', עם ' + ' ו'.join(w) if w else ''), 'hood': hood_at(x, y), 'src': 'g'}):
            g_pts.append((x, y, rad))
print('small gardens left out', len(small), small)
for i, (x, y) in enumerate(dogs):
    if i not in dog_done and add({'c': 'garden', 'x': x, 'y': y, 'n': 'גינת כלבים', 't': 'גינת כלבים, לפי OpenStreetMap', 'hood': hood_at(x, y), 'src': 'o'}):
        g_pts.append((x, y, 50))
for e in O['poi']['elements']:
    tg = e['tags']
    c = ecenter(e)
    nm = clean(tg.get('name:he') or tg.get('name'))
    # unnamed OSM green patches are too many and too small to be useful: only named ones are added
    if tg.get('leisure') not in ('park', 'garden') or not c or tg.get('access') in ('private', 'no') or not re.search('[א-ת]', nm) or re.match('מעבר|כיכר', nm):
        continue
    x, y = P(*c)
    if not inside(x, y) or any(math.dist((x, y), q[:2]) < q[2] for q in g_pts):
        continue
    if add({'c': 'garden', 'x': x, 'y': y, 'n': nm, 't': ('פארק' if nm.startswith('פארק') else 'גינה ציבורית') + ', לפי OpenStreetMap', 'hood': hood_at(x, y), 'src': 'o'}):
        g_pts.append((x, y, 60))
print('gardens', [(p['n'], p['src'], p.get('t')) for p in pts if p['c'] == 'garden'])

# ---------- community centres (the municipal network), library, museum, culture hall and conservatory ----------
OC = [(clean(e['tags'].get('name:he') or e['tags'].get('name')), P(*ecenter(e))) for e in O['poi']['elements'] if e['tags'].get('amenity') in ('community_centre', 'library', 'theatre', 'arts_centre') and ecenter(e)]
OC += [(n, P(q[1], q[0])) for n, q in V['poi'].items() if re.search('קהילתי|מתנ|ווסק|חאן|ספרייה', n)]
CW = {'אלוני ציון': 'אלוני ציון', 'הרצוג': 'הרצוג', 'וולדנברג': 'וולדנברג', 'בית ווסק': 'ווסק'}
for n, a, ph in W['comm']:
    g = geocode(nabbr(a))
    hit = [q for m, q in OC if CW.get(n, n) in m and inside(*q)]
    if g and not g[2]:
        hit = [q for q in hit if math.dist(q, g[:2]) < 200]
        x, y = hit[0] if hit else g[:2]
        apx = 0
    elif hit:
        x, y = hit[0]; apx = 0
    else:
        x, y, apx = (g[0], g[1], g[2]) if g else (0, 0, None)
    print('comm', n, a, 'geocode', g, 'points', hit)
    add({'c': 'comm', 'x': x, 'y': y, 'n': n if n.startswith('המרכז') or n.startswith('בית') else 'מרכז קהילתי ' + n, 'a': a, 'ph': ph, 'approx': apx or None, 'noLoc': 1 if apx is None else None,
         't': 'מרכז קהילתי של רשת אשקלון', 'hood': hood_at(x, y) if apx is not None else '', 'src': 'n'})
for n, t, pat, a, ph in (('הספרייה העירונית אשקלון', 'ספרייה, לפי OpenStreetMap', 'ספריה עירונית|ספרייה עירונית', '', ''), ('היכל התרבות אשקלון', 'היכל תרבות, לפי OpenStreetMap', 'היכל התרבות', '', '')):
    q = next((q for m, q in OC if re.search(pat, m) and inside(*q)), None)
    if q:
        add({'c': 'comm', 'x': q[0], 'y': q[1], 'n': n, 't': t, 'a': a, 'hood': hood_at(*q), 'src': 'o'})
    print(n, q)
q = next(q for m, q in OC if 'מוזיאון חאן' in m)
add({'c': 'comm', 'x': q[0], 'y': q[1], 'n': 'מוזיאון חאן אשקלון', 't': 'מוזיאון', 'hood': hood_at(*q), 'src': 'v'})
g = geocode('הסוכנות היהודית 3')
if g:
    add({'c': 'comm', 'x': g[0], 'y': g[1], 'n': 'הקונסרבטוריון העירוני', 'a': 'הסוכנות היהודית 3', 'ph': '08-6762650', 't': 'מרכז מוזיקה של החברה העירונית', 'approx': g[2] or None, 'hood': hood_at(g[0], g[1]), 'src': 'n'})

# ---------- public shelters: the current list on the municipal website, located by the shelter number in the municipal map ----------
SH = {r[0]: r for r in G['sh']}
far = []
for s in W['shelters']:
    # two shelters where the address in the list and the map point of that number are far apart: the current list wins
    odd = s['num'] in (201, 204)
    r = None if odd else SH.get(s['num'])
    g = geocode(nabbr(s['q'])) if s['q'] and split_addr(s['q'])[1] else None
    nm = clean(re.sub(r'\s*-\s*', ', ', re.sub(r"^הבעל שם טוב 307$", 'הבעל שם טוב', s['n']))).replace("'בית יחזקאל'", 'בית יחזקאל').replace('ככר', 'כיכר').replace(',,', ',')
    p = {'c': 'shelter', 'n': 'מקלט' + (' %s' % s['num'] if s['num'] and not odd else '') + ', ' + nm, 't': 'מקלט ציבורי, לפי העירייה', 'src': 'w'}
    if r and r[4]:
        p['x'], p['y'] = P(r[5], r[4])
        if g and not g[2] and math.dist(g[:2], (p['x'], p['y'])) > 150:
            far.append((s['num'], s['n'], s['q'], round(math.dist(g[:2], (p['x'], p['y'])))))
    else:
        g = g or geocode(s['n'])
        if odd:
            p['t'] += '. המיקום לפי הכתובת ברשימה. במפת העירייה המיקום שונה, כדאי לוודא במקום'
        print('shelter without a map point', s, g)
        if g:
            p['x'], p['y'] = g[:2]; p['approx'] = g[2] or None
        else:
            p['x'], p['y'], p['noLoc'] = 0, 0, 1
    p['hood'] = hood_at(p['x'], p['y']) if not p.get('noLoc') else ''
    add(p)
print('shelters far from the listed address', far)
print('in the 2021 map and not in the current list', [(r[0], r[1]) for r in G['sh'] if r[0] not in {s['num'] for s in W['shelters']}])

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: gis', gis_n, 'osm', osm_n)
print('daycare rec', sum(1 for p in pts if p.get('rec')), 'approx', dc_approx, 'noLoc', no_loc_dc)
print('tipa', [(p['n'], p.get('oc')) for p in pts if p['c'] == 'tipa'])
print('comm', [(p['n'], p.get('a'), p['src']) for p in pts if p['c'] == 'comm'])
print('hoods', [h[0] for h in hoods])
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
print('roads', len(roads), 'green', len(green), 'labels', len(labels), 'streets idx', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('walk nodes', len(keep), 'of', len(JX), 'edges', len(e_out))
print('sizes', len(json.dumps(data, ensure_ascii=False, separators=(',', ':'))), len(json.dumps({'j': j, 'e': e_out}, separators=(',', ':'))))
