"""Build the Herzliya data and walk blocks from raw sources.
Usage: python3 tools/herzliya_build.py RAW_DIR OUT_DIR
Sources, collected on 24.12.2026:
- ganim.tsv: municipal kindergartens for the 2026-27 school year, from https://edu.herzliya.muni.il/רשימת-גנים-עירוניים/
  and the afternoon-care page of the same site. Columns: zone numbers (or ח ultra-orthodox state, י lottery, ד state-religious,
  מ special education), name, address, age, afternoon-care operator. Staff names were not collected.
- muni.json: the municipality's public ArcGIS Online services (owner sigalit_peled,
  https://services3.arcgis.com/9qGhZGtb39XMVQyR/arcgis/rest/services). Keys: zones (kindergarten registration zones, the map linked
  from the municipal registration page), gans (Layers_agol/3: location and phone of kindergartens and daycares), nums (house
  numbers), shel (shelters 2025), dogs, commg, gardens, cult, hoods, nature. Names of staff and free remarks were not kept.
- osm.json parts from OpenStreetMap through Overpass (maps.mail.ru): bnd, hw, gr, poi, adr. bbox 32.135,34.775,32.205,34.875.
- meonot.json (Education Ministry daycares, city code 64006) and tipot.json (Health Ministry tipat halav stations).
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib

RAW, OUT = sys.argv[1], sys.argv[2]
O = {k: json.load(open(os.path.join(RAW, k + '.json'), encoding='utf-8')) for k in ('bnd', 'hw', 'gr', 'poi', 'adr')}
O['bnd']['elements'] = [e for e in O['bnd']['elements'] if e['id'] == 1382820]
G = json.load(open(os.path.join(RAW, 'muni.json'), encoding='utf-8'))
LAT0, LON0 = 32.1665, 34.8335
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

# ---------- neighbourhoods (municipal label points) ----------
hoods = []
for f in G['hoods']:
    nm = clean(f['Text'])
    if nm not in ('מרינה', 'בינתחומי'):
        hoods.append(['הרצליה ב\'' if nm == 'הרצליה ב' else nm, *P(f['_g']['y'], f['_g']['x'])])

# ---------- registration zones (municipal map, numbered 1 to 18) ----------
ZN = {'1': 'גן רשל', '2': 'אלון', '3': 'בן צבי', '4': 'ברנדיס', '5': 'ברנר', '6': 'נוה עמל', '7': 'הנדיב', '8': 'יד התשעה', '9': 'ויצמן',
      '10': 'יוחנני', '11': 'לב טוב', '12': 'פיתוח ונוף ים', '13': 'שזר', '14': 'אלתרמן', '15': 'בית ספר ירוק (שם זמני)',
      '16': 'גליל ים 304', '17': 'גליל ים 406', '18': 'גליל ים 408'}
zones, ZR = [], {}
for f in sorted(G['zones'], key=lambda f: int(f['A1'])):
    rr = [[Pf(y, x) for x, y in r] for r in f['_g']['rings']]
    ZR[f['A1']] = rr
    zones.append({'n': 'אזור רישום ' + ZN[f['A1']], 'city': 'r', 'r': [enc(dp(r, 1.5)) for r in rr]})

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


# ---------- address index: municipal house numbers, then OSM addresses and OSM street names ----------
addr = collections.defaultdict(dict)
streets = {}
gis_n = 0
for f in G['nums']:
    # a few street names repeat twice in the field, on two lines
    st = norm_st(str(f['street_nam'] or '').split('\r')[0]).replace('בר-כוכבא', 'בר כוכבא')
    hn = clean(f['BLDG_NUM']).replace(' ', '')
    if not f.get('_g') or not re.search('[א-ת]', st) or not re.fullmatch(r'\d{1,4}[א-ת]?', hn) or hn == '0':
        continue
    x, y = P(f['_g']['y'], f['_g']['x'])
    if inside(x, y) and hn not in addr[st]:
        addr[st][hn] = (x, y); gis_n += 1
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


# one name per street: the municipal table writes family names first ("גולדברג לאה") and has a few spellings of the same street,
# so every spelling with the same words is merged under the OpenStreetMap name, or else under the spelling with most numbers
osm_len = collections.Counter()
for nm, rc, pl in labels_src:
    if not re.search(r'\d', nm) and any(inside(*q) for q in pl):
        osm_len[norm_st(nm)] += len(pl)
best = {}
for nm, n in osm_len.most_common():
    best.setdefault(key(nm), nm)
merged = collections.defaultdict(dict)
for st in sorted(addr, key=lambda k: -len(addr[k])):
    canon = best.setdefault(key(st), st)
    for hn, xy in addr[st].items():
        merged[canon].setdefault(hn, xy)
addr = dict(merged)
addr_out = {st: [[h, x, y] for h, (x, y) in sorted(v.items(), key=lambda kv: numkey(kv[0]))] for st, v in addr.items()}
streets = {k: v for k, v in streets.items() if best.get(key(k), k) == k and k not in addr_out}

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
    a = re.sub(r'^(\d+)\s+(.+)$', r'\2 \1', a)  # "5 הרצוג"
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




def phone_any(s):
    d = re.sub(r'\D', '', str(s or ''))
    if len(d) == 9 and d[0] == '5':
        d = '0' + d
    if len(d) == 8 and d[0] in '2389':
        d = '0' + d
    return phone(d)


# kindergartens: municipal list
KIND = {'ח': ('ממלכתי חרדי', 'על אזורי'), 'י': ('ממלכתי, גן ייחודי', 'על אזורי, שיבוץ בהגרלה'), 'ד': ('ממלכתי דתי', 'על אזורי'), 'מ': ('חינוך מיוחד', '')}
AFT = {'מ': 'מרכזים קהילתיים הרצליה', 'ה': 'האומץ להיות', 'א': 'אפטר סקול', 'אמ': 'אפטר סקול ומרכזים קהילתיים הרצליה', '': ''}
def gname(s):
    s = re.sub(r'\(.*?\)|מונטסורי|-.*', ' ', clean(s).replace('י.ל.', ''))
    return re.sub(r'[^א-ת ]', '', s).strip()


def muni_phone(v):
    """The municipal table has seven-digit numbers without an area code. Only 95xxxxx (Herzliya landlines) are certain."""
    d = re.sub(r'\D', '', str(v or ''))
    return '09-' + d if re.fullmatch(r'95\d{5}', d) else ''


GM = collections.defaultdict(list)
for f in G['gans']:
    if f['type'] in ('רגיל', 'מיוחד', '1') and f.get('_g') and 'מתנ' not in f['name']:
        GM[gname(f['name'])].append(f)
ALIAS = {'גאולת ישראל': 'גאולת ישראל', 'תהילת ישראל': 'חביבה', 'שירת ישראל': 'רבקי'}
gan_noloc, gan_approx, gan_zone = [], [], []
for ln in open(os.path.join(RAW, 'ganim.tsv'), encoding='utf-8'):
    z, nm, a, age, op = ln.rstrip('\n').split('\t')
    zs = z.split(',') if z not in KIND else []
    meg, zn = KIND.get(z) or ('ממלכתי', ', '.join(ZN[i] for i in zs))
    c = GM.get(gname(nm)) or GM.get(ALIAS.get(gname(nm), '')) or []
    u = c.pop(0) if c else None
    g = geocode(a) if a else None
    p = {'c': 'gan', 'x': 0, 'y': 0, 'n': 'גן ' + nm, 'a': a or (clean(u['address']) if u else ''), 'meg': meg,
         'age': {'4-5': '4,5', '3-4': '3,4'}.get(age, age), 'aft': AFT[op], 'zn': zn, 'src': 'k'}
    if z == 'מ':
        p['sp'] = 1
    if u:
        p['x'], p['y'] = P(u['_g']['y'], u['_g']['x'])
        p['ph'] = muni_phone(u['phone'])
        same = split_addr(clean(u['address'])) == split_addr(a)
        if g and not g[2] and math.dist(g[:2], (p['x'], p['y'])) > (200 if same else 120):
            # the list is the current school year; when the older map point is elsewhere, the listed address wins
            print('gan moved to the listed address:', nm, a, '| map:', clean(u['address']), round(math.dist(g[:2], (p['x'], p['y']))))
            p['x'], p['y'] = g[0], g[1]
    elif g:
        p['x'], p['y'] = g[0], g[1]
        if g[2]:
            p['approx'] = g[2]; gan_approx.append((nm, a, g[2], g[3]))
    else:
        p['noLoc'] = 1; gan_noloc.append((nm, a))
    if not u:
        print('gan not on the municipal map:', nm, a, g)
    if zs and not any(pip(p['x'], p['y'], r) for i in zs for r in ZR[i]):
        gan_zone.append((nm, a, zn, [ZN[i] for i, rr in ZR.items() if any(pip(p['x'], p['y'], r) for r in rr)]))
    p['hood'] = ''
    add(p)
# kindergartens only on the municipal map: not in the 2026-27 list, kept and marked in the card
gan_map_only = []
for f in [f for v in GM.values() for f in v] + [f for f in G['gans'] if f['type'] == 'פרטי' and f['mosad']]:
    nm = clean(f['name']).replace('עמותת ', '')
    sp = f['type'] == 'מיוחד' or nm == 'עינב'
    kind = 'חינוך מיוחד' if sp else 'פרטי' if f['type'] == 'פרטי' else 'ממלכתי'
    p = {'c': 'gan', 'n': nm if nm.startswith('גן') else 'גן ' + nm, 'a': clean(f['address']).replace(' ,', ','), 'ph': muni_phone(f['phone']),
         'meg': kind + (', לפי מפת העירייה' if sp else ' (רק במפת העירייה, לא ברשימת הגנים לתשפ״ז)'), 'src': 'g'}
    p['x'], p['y'] = P(f['_g']['y'], f['_g']['x'])
    if sp:
        p['sp'] = 1
    if add(p):
        gan_map_only.append((nm, p['meg'][:12]))

# daycares: Education Ministry (code 64006), located by address
M = json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8'))
MUNI = []
for f in G['gans']:
    if f['type'] in ('מעון יום', 'פרטי', 'לברור') and f['name'] and (not f['mosad'] or f['type'] == 'מעון יום') and f.get('_g'):
        MUNI.append({'n': clean(f['name']), 'a': re.sub(r'^(\d+)\s+(.+)$', r'\2 \1', norm_st(clean(f['address']))), 'ph': phone_any(f['phone']), 'xy': P(f['_g']['y'], f['_g']['x']), 'used': 0})
no_loc_dc, dc_approx, dc_match = [], [], []
REC = []
STOPN = {'גן', 'הגן', 'של', 'מעון', 'פעוטון', 'משפחתון', 'המשפחתון', 'הרצליה', 'בעמ', 'חבד', 'עמותת', 'ויצו', 'נעמת'}
nw = lambda n: {w for w in re.sub(r'[^א-ת ]', '', n.replace('-', ' ')).split() if w not in STOPN}
hnum = lambda a: re.sub(r'\D.*', '', split_addr(a)[1])
_ak = {}


def akey(a):
    if a not in _ak:
        _ak[a] = (key(best_street(split_addr(a)[0]) or split_addr(a)[0]), hnum(a))
    return _ak[a]


for m in M:
    st = clean(m['rechoV_MISGERET']); hn = str(m['mispaR_BAIT'] or '').strip()
    if hn == '0':
        hn = ''
    a = (st + ' ' + hn).strip()
    ph = phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON'])) if m.get('telephonE_MAON') else ''
    REC.append({'m': m, 'a': a, 'hn': hn, 'ph': ph, 'n': re.sub(r'^עמותת\s+', '', clean(m['sheM_MISGERET_IRGUNIT']).replace('"', '')).strip(' -').replace('  ', ' ')})
TESTS = [lambda r, u: akey(r['a']) == akey(u['a']) and nw(r['n']) & nw(u['n']), lambda r, u: akey(r['a']) == akey(u['a']),
         lambda r, u: bool(r['ph']) and r['ph'] == u['ph'], lambda r, u: nw(r['n']) == nw(u['n']) and nw(r['n'])]
for r in REC:
    r['mu'] = None
for t in TESTS:
    for r in REC:
        if not r['mu']:
            u = next((u for u in MUNI if not u['used'] and t(r, u)), None)
            if u:
                u['used'] = 1; r['mu'] = u; dc_match.append((r['n'], r['a'], u['n'], u['a']))
# a second municipal row for a daycare that is already matched (same address, or the same daycare and phone) is not a new place
for u in MUNI:
    if not u['used'] and any(akey(r['a']) == akey(u['a']) or (r['mu'] and nw(r['n']) == nw(u['n']) and akey(r['a'])[0] == akey(u['a'])[0]) for r in REC):
        u['used'] = 1; print('second municipal row, same address:', u['n'], u['a'])
for r in REC:
    m, a, hn, ph, n0 = r['m'], r['a'], r['hn'], r['ph'], r['n']
    g = geocode(a)
    a_show = (g[3] + ' ' + hn).strip() if g and not g[2] else a
    if r['mu'] and akey(r['mu']['a']) != akey(a):
        a_show += ' (לפי העירייה: ' + r['mu']['a'] + ')'
    p = {'c': 'daycare', 'n': n0, 'a': a_show,
         'st': clean(m['teuR_STATUS_RISHUY']), 'ph': ph, 'own': clean(m['sheM_BAALUT']),
         'sem': str(m['semeL_MISGERET_IRGUNIT']), 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e'}
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if m.get('teuR_SHLAV_TIPUL') and 'צו הפסקה' in m['teuR_SHLAV_TIPUL']:
        p['warn'] = 1
    if g and not g[2]:
        p['x'], p['y'] = g[0], g[1]
    elif r['mu']:
        p['x'], p['y'] = r['mu']['xy']
    elif g:
        p['x'], p['y'] = g[0], g[1]
        p['approx'] = g[2]; dc_approx.append((p['n'], a, g[2], g[3]))
    else:
        p['x'], p['y'], p['noLoc'] = 0, 0, 1
        no_loc_dc.append((p['n'], a))
    add(p)
muni_only = []
for u in MUNI:
    if not u['used'] and add({'c': 'daycare', 'x': u['xy'][0], 'y': u['xy'][1], 'n': u['n'], 'a': u['a'], 'ph': u['ph'], 'st': 'לא צוין במקור',
                              't': 'מסגרת לגיל הרך לפי מפת העירייה. לא נמצאה ברשימת משרד החינוך', 'src': 'g'}):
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
    ins = inside(x, y) or cn == 'הרצליה'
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
    if add({'c': 'play',  'x': x, 'y': y, 'n': nm or 'גן שעשועים', 'src': 'o'}):
        play_pts.append((x, y)); osm_play += 1

# gardens: municipal gardens and parks (GIS 119), dog parks (82), community gardens (100), then OSM parks and named gardens more than 60 m away
g_pts = []
gis_gardens = gis_dog = gis_commg = osm_gardens = 0
NOT_GARDEN = re.compile('משכן|חוף|מדרחוב|אפולוניה|ספורטק|בית ראשונים|יד לבנים|מתנס|גינת כלבים')
PLAYN = [P(f['_g']['y'], f['_g']['x']) for f in G['nature'] if (f['מתקני_משחק'] or '').startswith('יש')]
for f in G['gardens']:
    nm = clean(f['Text'])
    x, y = P(f['_g']['y'], f['_g']['x'])
    if NOT_GARDEN.search(nm) or any(math.dist((x, y), (q['x'], q['y'])) < 60 and q['n'] == nm for q in pts if q['c'] == 'garden'):
        continue
    t = ('פארק' if nm.startswith('פארק') else 'חורשה' if nm.startswith('חורשת') else 'גינה ציבורית') + ', לפי העירייה'
    if any(math.dist((x, y), q) < 60 for q in PLAYN):
        t += '. לפי סקר הטבע העירוני יש במקום מתקני משחק'
    if add({'c': 'garden', 'x': x, 'y': y, 'n': nm, 't': t, 'src': 'g'}):
        g_pts.append((x, y)); gis_gardens += 1
for f in G['dogs']:
    x, y = P(f['_g']['y'], f['_g']['x'])
    if add({'c': 'garden', 'x': x, 'y': y, 'n': 'גינת כלבים, ' + clean(f['Text']).replace('-גינת כלבים', ''), 't': 'גינת כלבים, לפי העירייה', 'src': 'g'}):
        gis_dog += 1
for f in G['commg']:
    x, y = centroid([Pf(b, a) for a, b in max(f['_g']['rings'], key=len)])
    x, y = round(x), round(y)
    nm = clean(f['שם_גינה'])
    if 'גינ' not in nm and 'יער' not in nm and 'חווה' not in nm:
        nm = 'גינה קהילתית ' + nm
    if add({'c': 'garden', 'x': x, 'y': y, 'n': nm, 't': 'גינה קהילתית, לפי העירייה', 'src': 'g'}):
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
# community centres, libraries, museums and culture centres on the municipal map (Layers_agol/5). Phones of the community centres
# come from https://www.herzliya-matnasim.org.il/ (24.12.2026), because the ones on the map are older.
COMM = {'אשכול פיס זאב': ('מרכז קהילתי אשכול פיס זאב', '09-9569607'), 'מתנ"ס נוף ים': ('מרכז קהילתי נוף ים', '09-9738120'),
        'מרכז קהילתי נחלת עדה': (None, '09-9738103'), 'מרכז קהילתי יבור': (None, '09-9738116'),
        'מרכז קהילתי בית פוסטר/נווה עמל': ('מרכז קהילתי נווה עמל (בית פוסטר)', '09-9708201'), 'מרכז קהילתי יד התשעה': ('מרכז קהילתי ליה (יד התשעה)', '09-9708220'),
        'מרכז קהילתי נבון': (None, ''), 'מתנ"ס לאה גולדברג': (None, ''), 'נינא': ('מרכז קהילתי נינא (נווה ישראל ואמירים)', '09-9707900'),
        'נינא ספריה': ('ספריית נינא', ''), 'ספריה הרצליה ב': ("ספריית הרצליה ב'", None), 'ספריה ראשית עירונית': ('הספרייה העירונית הראשית', None),
        'ספרית יד התשעה': ('ספריית יד התשעה', ''), 'מרכז אגדה': (None, None), 'מוזיאון יד לבנים': ('מוזיאון הרצליה ויד לבנים', None),
        'מוזיאון בית ראשונים': (None, None), 'קונסרבטוריון עירוני': (None, None), 'מרכז דידה': (None, None), 'בית קינן': (None, None),
        'מרכז תאו-תרבות אומנות ותוכן': ('מרכז תאו, תרבות אומנות ותוכן', ''), 'מרכז מטאור': (None, '')}
for f in G['cult']:
    nm = clean(f['name'])
    if nm not in COMM or not f.get('_g'):
        continue
    n2, ph = COMM[nm]
    n2 = n2 or nm
    x, y = P(f['_g']['y'], f['_g']['x'])
    t = 'ספרייה' if 'ספרי' in n2 else 'מוזיאון' if 'מוזיאון' in n2 else 'מרכז קהילתי' if 'קהילתי' in n2 or 'מתנ"ס' in n2 else 'מרכז תרבות'
    q = {'c': 'comm', 'x': x, 'y': y, 'n': n2, 'a': norm_st(clean(f['address'])), 'ph': phone(str(f['tel'] or '').split('/')[0]) if ph is None else ph,
         't': t + ', לפי העירייה', 'src': 'g'}
    if add(q):
        c_pts.append((x, y)); comm_g += 1
for e in O['poi']['elements']:
    tg = e['tags']
    if tg.get('amenity') not in ('community_centre', 'library', 'arts_centre'):
        continue
    nm = clean(tg.get('name:he') or tg.get('name'))
    if not nm or not re.search('[֐-׿]', nm) or re.search('נינא|צופי|נוער|מחנות|קשיש|עיוור|שבט|קליטה', nm):
        continue
    x, y = P(*ecenter(e))
    t = 'ספרייה' if tg['amenity'] == 'library' else 'מתנ"ס' if 'מתנ' in nm else 'מרכז קהילתי'
    add_comm({'c': 'comm', 'x': x, 'y': y, 'n': nm, 't': t + ', לפי OpenStreetMap', 'src': 'o'})

# shelters: municipal layer, 2025
USE = {'מרחב ציבורי': 'מקלט ציבורי', 'מוסד חינוכי': 'מקלט במוסד חינוכי', 'נגיש': 'מקלט ציבורי', 'מיגונית': 'מיגונית'}
for f in G['shel']:
    x, y = P(f['_g']['y'], f['_g']['x'])
    k = f['סוג']; loc = clean(f['תיאור']).replace('"יד שרה"', 'יד שרה').replace('מיגוניתבגינה', 'מיגונית בגינה')
    num = f['מקלט']
    add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מיגונית' if k == 'מיגונית' else 'מקלט ציבורי' + (' ' + str(num) if num else ''), 'a': norm_st(clean(f['כתובת'])),
         't': USE[k] + (', ' + loc if loc and loc != 'מיגונית' else '') + ', לפי העירייה', 'acc': 1 if f['negishot'] else '', 'src': 'g'})

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: gis', gis_n, 'osm', osm_n, 'streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('gan approx', gan_approx, 'noloc', gan_noloc)
print('gan zone mismatch', gan_zone)
print('gan map only', len(gan_map_only), gan_map_only)
print('daycare matched', len(dc_match), [m for m in dc_match if akey(m[1]) != akey(m[3])])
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
