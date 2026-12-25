"""Build the Ashdod data and walk blocks from raw sources.
Usage: python3 tools/ashdod_build.py RAW_DIR OUT_DIR
Sources, collected on 24.12.2026:
- gis.json: the municipal GIS in gis-net (https://v5.gis-net.co.il/v5/ashdod, service Ashdod/ashdod_main_Data on arcgis005),
  read from a browser tab on the app. Coordinates are metres around 31.79, 34.65, the same origin as the portal.
  kg (layer 5, 234 kindergartens: type, name, code, quarter, stage, stream, address, phone), cult (10, community and culture),
  welf (12, only daycare buildings are used), cg (26, community gardens), park (31, 402 garden and park polygons: name, area in
  dunams, centre), sh (52, public shelters and small shelters, without the key holders), q (67, quarters), ad (24, addresses: per
  street, number, dx, dy triples, coordinates as running deltas). health and bnd are kept in the raw file and not used.
- muni.json from the municipal website: kl, the kindergarten list by quarter (name, stage, stream, address, phone), and dc, the
  0-3 frameworks list (name, landline, address; the managers' names and mobile numbers were not collected).
- osm.json from OpenStreetMap through Overpass: bnd (relation 1380013), hw (tiled), gr, poi, adr. bbox 31.735,34.590,31.888,34.725.
- meonot.json (Education Ministry daycares, whole country; Ashdod is code 703) and tipot.json (Health Ministry).
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib

RAW, OUT = sys.argv[1], sys.argv[2]
G = json.load(open(os.path.join(RAW, 'gis.json'), encoding='utf-8'))
W = json.load(open(os.path.join(RAW, 'muni.json'), encoding='utf-8'))
O = json.load(open(os.path.join(RAW, 'osm.json'), encoding='utf-8'))
LAT0, LON0 = 31.79, 34.65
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

# ---------- quarters: municipal polygons (GIS 67). Unnamed polygons take the OSM quarter name inside them ----------
def qname(n):
    n = clean(n)
    return {'סיטי': 'רובע הסיטי', 'מרינה': 'רובע המרינה', 'קריית התרבות ע"ש צבי צילקר': 'קריית התרבות'}.get(n, n + "'" if re.fullmatch(r'רובע [א-ת]', n) else n)


osm_q = [(qname(e['tags'].get('name:he') or e['tags'].get('name')), P(*ecenter(e))) for e in O['poi']['elements'] if e['tags'].get('place') and ecenter(e)]
HP, hoods = [], []
for n0, rings in G['q']:
    r = max(rings, key=len)
    nm = qname(n0) if n0 else next((n for n, (x, y) in osm_q if pip(x, y, r)), '')
    if not nm or any(h[0] == nm for h in HP):
        continue
    HP.append((nm, r))
    x, y = centroid(r)
    hoods.append([nm, round(x), round(y)])
hood_at = lambda x, y: next((n for n, r in HP if pip(x, y, r)), '')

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


# ---------- address index: municipal addresses (GIS layer 24), OSM addresses, OSM street names ----------
def skey(s):
    """same words in any order: the municipal layer writes the family name first and has spelling doubles"""
    ws = [w for w in re.split(r'[\s\-]+', re.sub(r"[\"'״׳.]", '', s)) if w and w not in ('שד', 'שדרות', 'רחוב', 'רח')]
    return ' '.join(sorted(ws))


FIX = {'המלך דןד': 'דוד המלך', "ז'בוטיסנקי": "ז'בוטינסקי", 'שד בן גויון': 'שד בן גוריון', 'ד בן גוריון': 'שד בן גוריון', 'חתיבת הנגב': 'חטיבת הנגב',
       "ג'ו עמר ג'ו עמר": "ג'ו עמר", 'מקווה ישראל': 'מקוה ישראל', 'סיוון': 'סיון', 'אהוד מנור': 'אהוד מנור'}
osm_names = {}
for nm, rc, pl in labels_src:
    if inside(*pl[len(pl) // 2]):
        osm_names.setdefault(skey(norm_st(nm)), norm_st(nm))
groups = collections.defaultdict(lambda: collections.defaultdict(dict))
for st0, row in G['ad'].items():
    st = norm_st(st0)
    st = FIX.get(st, st)
    x = y = 0
    if not st or st == 'null' or re.search(r'\d', st):
        continue
    for i in range(0, len(row), 3):
        h, dx, dy = row[i:i + 3]
        x += dx; y += dy
        hn = clean(h)
        # 0 and numbers from 1000 up are technical points of the municipality, not house numbers
        if not re.fullmatch(r'\d{1,3}[א-ת]?', hn) or hn == '0' or not inside(x, y):
            continue
        groups[skey(st)][st].setdefault(hn, (x, y))
addr = collections.defaultdict(dict)
gis_n = 0
for k, names in groups.items():
    nm = osm_names.get(k) or max(names, key=lambda n: len(names[n]))
    for n, v in sorted(names.items(), key=lambda t: -len(t[1])):
        for h, xy in v.items():
            if h not in addr[nm]:
                addr[nm][h] = xy; gis_n += 1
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
    """Ashdod landlines are written without the 08 prefix."""
    d = re.sub(r'\D', '', str(s or ''))
    return phone('08' + d if len(d) == 7 else d)


# kindergartens: the list on the municipal website is the current one. The GIS (layer 5) gives the point and code when the name matches
# and the point is near the listed address. GIS kindergartens with another name next to a listed one are older names and are not added.
nk0 = lambda s: re.sub(r"[\s'\"\-״׳()]|מדעי$", '', re.sub(r'^(גן ילדים|גן ילגים|גן ילדדים|גו ילדים|גן)\s+', '', clean(s))).replace('חבד', '')
MEG = {'ממלכתי-דתי': 'ממלכתי דתי', 'מממלכתי דתי': 'ממלכתי דתי', 'תורני': 'תורני (גני יש"י)', 'ממלכתי חרדי': 'ממלכתי חרדי (חב"ד)'}
SPK = {'מעוכבי התפתחות': 'עיכוב התפתחותי', 'לקויי שמיעה': 'לקות שמיעה'}
QN = {'רובע-א': "רובע א'"}
GK = [{'n': clean(k[1]), 'k': nk0(k[1]), 'sem': k[2], 'q': k[3], 'stage': clean(k[4]), 'meg': clean(k[5]), 'a': clean(k[6]), 'ph': k[7], 'xy': (k[8], k[9])} for k in G['kg']]
SPELL = {'רטשילד': 'רוטשילד', 'בינימין': 'בנימין', 'מיכשוולי': 'מיכשוילי', 'מיכשווילי': 'מיכשוילי', 'מיכלשוילי': 'מיכשוילי', 'יהואיש': 'יהואש', 'רודובסקי': 'רוזובסקי', 'אפרסק': 'האפרסק'}


def nabbr(a):
    a = nabbr0(a)
    for x, y in SPELL.items():
        a = re.sub(r'(?<![א-ת])%s(?![א-ת])' % x, y, a)
    return re.sub(r'^דוד אלקיים', 'רבי דוד אלקיים', re.sub(r'^בנימין', 'שבט בנימין', a))


nabbr0 = lambda a: re.sub(r'\(.*?\)|,.*$', '', re.sub(r'^(רחוב|חוב|רח\')\s+', '', clean(a))).replace('מ.הד', 'מבוא הד').strip()
sakey = lambda a: (key(split_addr(nabbr(a))[0]).replace('יו', 'ו'), split_addr(nabbr(a))[1])
listed, kg_loc, used = [], collections.Counter(), set()
for quarter, rows in W['kl'].items():
    for n, stage, meg, a0, ph in rows:
        a = nabbr(a0)
        g = geocode(a)
        exact = g and not g[2]
        same = [k for k in GK if k['k'] == nk0(n)]
        cand = [k for k in same if sakey(k['a']) == sakey(a) or (g and math.dist(k['xy'], g[:2]) < 180)]
        p = {'c': 'gan', 'n': 'גן ' + n.replace("א'1", "א' 1"), 'a': re.sub(r'\s+', ' ', re.sub(r'^(רחוב|חוב)\s+', '', clean(a0))), 'ph': ph8(ph), 'src': 'w'}
        if stage == 'חינוך מיוחד' or meg in ('הפרעות בתקשורת',):
            p['sp'] = 1
            p['meg'] = 'חינוך מיוחד: ' + SPK.get(meg, meg)
        else:
            p['meg'] = MEG.get(meg, meg)
        # the municipality: a pre-compulsory class takes ages 4 and 3, a compulsory class age 5 (and 4 when there is room)
        p['age'] = {'חובה': '5', 'טרום חובה': '3,4'}.get(stage, '')
        if cand:
            k = min(cand, key=lambda k: math.dist(k['xy'], g[:2]) if g else 0)
            used.add(id(k)); p['x'], p['y'] = k['xy']; p['num'] = str(k['sem'] or ''); p['ph'] = p['ph'] or ph8(k['ph']); kg_loc['gis name'] += 1
        else:
            near = [k for k in GK if k['a'] and sakey(k['a']) == sakey(a) and sakey(a)[1] and (not exact or math.dist(k['xy'], g[:2]) < 300)]
            if near:
                p['x'], p['y'] = near[0]['xy']; kg_loc['gis same address'] += 1
            elif g:
                p['x'], p['y'] = g[0], g[1]; kg_loc['address %d' % g[2]] += 1
                if g[2]:
                    p['approx'] = g[2]; print('kg approx', n, a0, g)
            else:
                print('KG NO LOCATION', quarter, n, a0); p['x'], p['y'], p['noLoc'] = 0, 0, 1
        p['hood'] = hood_at(p['x'], p['y']) if not p.get('noLoc') else ''
        q = add(p)
        if q:
            listed.append(q)
# several classes in one building share the same address point: spread them a few metres so each can be tapped
seen = collections.Counter()
for q in listed:
    k = (q['x'], q['y']); i = seen[k]; seen[k] += 1
    if i:
        q['x'] += round(9 * math.cos(i * 2.4)); q['y'] += round(9 * math.sin(i * 2.4))
old_names, gis_only, sems = [], [], set()
for k in GK:
    if k['sem'] and k['sem'] in sems:
        continue  # the same code twice in the layer
    if id(k) in used or any(nk0(q['n']) == k['k'] for q in listed):
        continue
    if not k['a'] or not k['stage']:
        old_names.append((k['n'], 'בלי נתונים')); continue
    if any(math.dist((q['x'], q['y']), k['xy']) < 80 for q in listed):
        old_names.append((k['n'], k['a'])); continue
    if 'לשעבר' in k['n']:
        continue
    sp = k['stage'] == 'טיפולי'
    nm = re.sub(r'^(גן ילדים|גן ילדדים|גו ילדים|גן)\s+', '', k['n'])
    q = add({'c': 'gan', 'x': k['xy'][0], 'y': k['xy'][1], 'n': 'גן ' + nm, 'a': nabbr(k['a']), 'ph': ph8(k['ph']), 'num': str(k['sem'] or ''),
             'age': '' if sp else '5' if 'חובה' in k['stage'] else '3,4', 'sp': 1 if sp else None,
             'meg': 'חינוך מיוחד' if sp else {'מ"מ': 'ממלכתי', 'ממ"ד': 'ממלכתי דתי'}.get(k['meg'], k['meg']),
             't': 'מופיע רק במפת העירייה, ולא ברשימת הגנים באתר העירייה', 'hood': hood_at(*k['xy']), 'src': 'g'})
    if q:
        gis_only.append((q['n'], q['a'])); sems.add(k['sem'])
print('kg listed', len(listed), dict(kg_loc), 'gis only', gis_only)
print('older names / no data, not added', len(old_names), old_names)

# daycares: Education Ministry (code 703), located by address in the municipal index. The municipal website list of 0-3 frameworks is
# matched by address, name and phone; the ones that are only there are added with an unknown licence status.
M = json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8'))
M = M['list'] if isinstance(M, dict) else M
M = [m for m in M if m.get('codE_YISHUV_MISGERET') == 703]
nk = lambda n: key(re.sub(r'(מעונות|מעון|פעוטון|משפחתון|אשדוד|נעמת|נעמ"ת|ויצו|ויצ"ו|אמונה|עמותת|רובע|-|")', ' ', n))
nin = lambda p, q: len(p) > 2 and len(q) > 2 and (p in q or q in p)
daddr = lambda a: re.sub(r"\s+(רובע\s+.*|סיטי|[א-ת]{1,2}'?)$", '', re.sub(r'/\d+', '', nabbr(a))).strip()
MU = []
for n, ph, a in W['dc']:
    d = re.sub(r'\D', '', ph)
    MU.append({'n': re.sub(r'\s+', ' ', n).strip(' -').replace('שבילהחלב', 'שביל החלב').replace('אירה גן מאיה', 'גן מאיה'), 'a': daddr(re.sub(r'(\D)0\s*(\d{2})\b', r'\1\2', re.sub(r'([א-ת])(\d)', r'\1 \2', a))),
               'ph': ph8(ph) if d.startswith('08') or len(d) == 7 else '', 'used': False})
REC = []
for m in M:
    st = clean(m['rechoV_MISGERET']); hn = str(m['mispaR_BAIT'] or '').strip()
    a = (st + ' ' + ('' if hn == '0' else hn)).strip()
    ph = phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON'])) if m.get('telephonE_MAON') else ''
    REC.append({'m': m, 'a': a, 'hn': '' if hn == '0' else hn, 'ph': ph, 'n': clean(clean(m['sheM_MISGERET_IRGUNIT']).replace('"', '')).strip(' -'), 'mu': None})
def dgeo(a):
    g = geocode(a)
    return g[:2] if g and g[2] in (0, 2) else None
near = lambda r, u, d: bool(dgeo(r['a']) and dgeo(u['a'])) and math.dist(dgeo(r['a']), dgeo(u['a'])) < d
TESTS = [lambda r, u: sakey(u['a']) == sakey(r['a']) and nin(nk(u['n']), nk(r['n'])), lambda r, u: bool(u['ph']) and u['ph'] == r['ph'],
         lambda r, u: nin(nk(u['n']), nk(r['n'])) and near(r, u, 400), lambda r, u: sakey(u['a']) == sakey(r['a']) and bool(sakey(r['a'])[1])]
for test in TESTS:
    for r in REC:
        if not r['mu']:
            u = next((u for u in MU if not u['used'] and test(r, u)), None)
            if u:
                u['used'] = True; r['mu'] = u
DB = [(clean(b[1]), (b[4], b[5])) for b in G['welf'] if b[0] == 'מעון יום']
no_loc_dc, dc_approx = [], []
for r in REC:
    m, a, mu = r['m'], r['a'], r['mu']
    g = geocode(a)
    if mu and (not g or g[2] not in (0, 2)) and geocode(mu['a']):
        g = geocode(mu['a'])
    a_show = (g[3] + ' ' + r['hn']).strip() if g and not g[2] and sakey(g[3])[0] == sakey(a)[0] else a
    if mu:
        same_st = split_addr(mu['a'])[1] == split_addr(a)[1] and (nin(sakey(mu['a'])[0], sakey(a)[0]))
        if sakey(mu['a']) != sakey(a) and not same_st and split_addr(mu['a'])[1] and not (geocode(mu['a']) and geocode(a) and geocode(mu['a'])[:2] == geocode(a)[:2]):
            a_show += ' (לפי אתר העירייה: ' + mu['a'] + ')'
        # only a really different name is shown, not a spelling variant
        L = lambda t: re.sub('[^א-ת]', '', nabbr(t))
        if not nin(nk(r['n']), nk(mu['n'])) and not nin(L(r['n']), L(mu['n'])) and difflib.SequenceMatcher(None, L(r['n']), L(mu['n'])).ratio() < 0.6:
            a_show += ' (באתר העירייה בשם "' + mu['n'] + '")'
        print('dc match', r['n'], '|', a, '=>', mu['n'], '|', mu['a'])
    p = {'c': 'daycare', 'n': r['n'], 'a': a_show, 'st': clean(m['teuR_STATUS_RISHUY']), 'ph': r['ph'] or (mu and mu['ph']), 'own': clean(m['sheM_BAALUT']),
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
        p['x'], p['y'], p['noLoc'] = 0, 0, 1; no_loc_dc.append((p['n'], a))
    # a municipal daycare building within 60 m is a better point than the house number
    if g and not p.get('noLoc'):
        b = min(DB, key=lambda b: math.dist(b[1], g[:2]))
        if math.dist(b[1], g[:2]) < 60:
            p['x'], p['y'] = b[1]
        p['hood'] = hood_at(p['x'], p['y'])
    p['n'] = re.sub(r'(מקום בלב) .*$', r'\1', p['n'])  # the ministry adds a private name here, the municipal list does not
    # the ministry calls some daycares only by quarter: use the fuller municipal name, or add the operator
    if re.match(r'(רובע|שכונה)', p['n']):
        ORG = 'אמילי' if 'אמילי' in p['own'] else 'ויצו' if 'ויצו' in p['own'] else 'אמונה' if 'אמונה' in p['own'] else ''
        p['n'] = ('מעון ' + ORG + ' ' + p['n']).replace('  ', ' ')
        p['a'] = re.sub(r' \(באתר העירייה בשם.*$', '', p['a'])
    add(p)
muni_only = []
for u in MU:
    if u['used']:
        continue
    g = geocode(u['a'])
    p = {'c': 'daycare', 'n': u['n'], 'a': u['a'], 'ph': u['ph'], 'st': 'לא צוין במקור', 'src': 'w',
         't': 'מסגרת לגיל הרך, לפי רשימת המעונות באתר העירייה. לא נמצאה ברשימת משרד החינוך'}
    if g:
        p['x'], p['y'], p['hood'] = g[0], g[1], hood_at(g[0], g[1])
        if g[2]:
            p['approx'] = g[2]
    else:
        p['x'], p['y'], p['noLoc'] = 0, 0, 1
    add(p); muni_only.append((u['n'], u['a'], g and g[2:]))
print('muni only daycares', len(muni_only), muni_only)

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
    ins = inside(x, y) or cn == 'אשדוד'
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

# playgrounds: OSM only (the municipal GIS has none)
play_pts = []
for e in O['poi']['elements']:
    tg = e['tags']
    c = ecenter(e)
    if tg.get('leisure') != 'playground' or not c or tg.get('access') in ('private', 'no'):
        continue
    x, y = P(*c)
    if not inside(x, y) or any(math.dist((x, y), q) < 25 for q in play_pts):
        continue
    nm = clean(tg.get('name:he') or tg.get('name'))
    if nm and not re.search('[֐-׿]', nm):
        nm = ''
    if add({'c': 'play', 'x': x, 'y': y, 'n': nm or 'גן שעשועים', 'hood': hood_at(x, y), 'src': 'o'}):
        play_pts.append((x, y))

# gardens: municipal garden polygons (GIS 31). Traffic corners, passages, shelter yards and similar plots are not places to visit and are
# left out; polygons with the same name within 250 m are one garden (the largest). Dog parks: OSM points and the municipal website list.
DOGS = {'גן אלישבע', 'גן הלוחמים', 'גן אברהם', 'גן הסייפן', 'גן גולדה', 'גן ספרא', 'גן אבנר גרעין', 'גן עתיקות רובע י'}
GOOD = re.compile(r'^(גן|גני|גינת|גינה|פארק|טיילת|חורשת)\s')
BAD = re.compile(r'פינת|משולש|פטיש|תחנת דלק|כניסה לעיר|בית המזגן|בית הצומת|ליד |מקלט|ביה"כ')
GD, left_out = [], []
for nm0, area, x, y in sorted(G['park'], key=lambda t: -(t[1] or 0)):
    nm = clean(nm0).strip("' ")
    nm = re.sub(r'המלך מז$', 'המלך מזרח', re.sub(r'^\d+\s+(?=גן)', '', nm)).replace('המלך צפו', 'המלך צפון').replace('המלך מזר', 'המלך מזרח').replace('פרק בן', 'פארק בן').replace('מישמר', 'משמר').replace('גן נוה', 'גן נווה')
    if not GOOD.match(nm) or BAD.search(nm) or (area or 0) < 0.3:
        left_out.append(nm); continue
    if any(g['n'] == nm and math.dist((g['x'], g['y']), (x, y)) < 250 for g in GD):
        continue
    GD.append({'n': nm, 'x': x, 'y': y, 'dog': nm in DOGS, 'cg': False, 'ar': area})
extra = []
for e in O['poi']['elements']:
    if e['tags'].get('leisure') != 'dog_park' or not ecenter(e):
        continue
    x, y = P(*ecenter(e))
    near_g = [g for g in GD if math.dist((g['x'], g['y']), (x, y)) < 90]
    if not inside(x, y):
        continue
    if near_g:
        min(near_g, key=lambda g: math.dist((g['x'], g['y']), (x, y)))['dog'] = True
    else:
        extra.append({'c': 'garden', 'x': x, 'y': y, 'n': 'גינת כלבים', 't': 'גינת כלבים', 'src': 'o'})
for st, yeud, x, y in G['cg']:
    near_g = [g for g in GD if math.dist((g['x'], g['y']), (x, y)) < 80]
    if near_g:
        min(near_g, key=lambda g: math.dist((g['x'], g['y']), (x, y)))['cg'] = True
    else:
        extra.append({'c': 'garden', 'x': x, 'y': y, 'n': 'גינה קהילתית', 't': 'גינה קהילתית, לפי העירייה', 'src': 'g'})
g_pts = []
for g in GD:
    w = [s for s, f in (('גינת כלבים', g['dog']), ('גינה קהילתית', g['cg'])) if f]
    kind = 'פארק' if g['n'].startswith('פארק') else 'טיילת' if g['n'].startswith('טיילת') else 'גינה ציבורית'
    if add({'c': 'garden', 'x': g['x'], 'y': g['y'], 'n': g['n'], 't': kind + (', עם ' + ' ו'.join(w) if w else ''), 'hood': hood_at(g['x'], g['y']), 'src': 'g'}):
        g_pts.append((g['x'], g['y'], max(60, math.sqrt((g['ar'] or 1) * 1000 / math.pi) + 25)))
for q in extra:
    q['hood'] = hood_at(q['x'], q['y'])
    if add(q):
        g_pts.append((q['x'], q['y'], 60))
for e in O['poi']['elements']:
    tg = e['tags']
    c = ecenter(e)
    if tg.get('leisure') not in ('park', 'garden') or not c or tg.get('access') in ('private', 'no'):
        continue
    nm = clean(tg.get('name:he') or tg.get('name'))
    if nm and not re.search('[֐-׿]', nm):
        nm = ''
    if re.match('מעבר|כיכר', nm) or (tg['leisure'] == 'garden' and not nm):
        continue
    x, y = P(*c)
    if not inside(x, y) or any(math.dist((x, y), q[:2]) < q[2] for q in g_pts):
        continue
    if add({'c': 'garden', 'x': x, 'y': y, 'n': nm or 'גינה ציבורית', 't': 'פארק' if nm.startswith('פארק') else 'גינה ציבורית', 'hood': hood_at(x, y), 'src': 'o'}):
        g_pts.append((x, y, 60))
print('playgrounds in the bbox', sum(1 for e in O['poi']['elements'] if e['tags'].get('leisure') == 'playground'), 'inside the city', sum(1 for e in O['poi']['elements'] if e['tags'].get('leisure') == 'playground' and ecenter(e) and inside(*P(*ecenter(e)))))
print('garden plots left out', len(left_out))

# community centres and culture: municipal institutions (GIS 10), then OSM centres and libraries more than 120 m away
CT = {'מתנ"ס': 'מתנ"ס', 'מרכזי אומנות': 'מרכז אמנויות', 'מוזיאון': 'מוזיאון', 'ספריה': 'ספרייה'}
CN = {'משכן לאומניות הבמה': 'המשכן לאמנויות הבמה', 'ספריה העירונית': 'הספרייה העירונית', 'תקוותינו': 'תקוותנו', 'בית לברון - שלוחה': 'בית לברון, שלוחה', "מתנ\"ס ט": "רובע ט'", 'י"ב': 'רובע י"ב',
      'הסדנא העירונית לפיסול': 'הסדנה העירונית לפיסול'}
c_pts = []
for ty, nm0, a0, full_n, ph, x, y in G['cult']:
    ty, nm = clean(ty), clean(nm0)
    if ty not in CT or nm == 'בית יד לבנים':
        continue
    nm = CN.get(nm, nm)
    if ty == 'מתנ"ס':
        nm = 'מתנ"ס ' + nm
    if any(q[2] == nm for q in c_pts):
        continue
    a = nabbr(a0)
    if add({'c': 'comm', 'x': x, 'y': y, 'n': nm, 'a': '' if a.endswith(' 0') else a, 't': CT[ty] + ', לפי העירייה', 'hood': hood_at(x, y), 'src': 'g'}):
        c_pts.append((x, y, nm))
for e in O['poi']['elements']:
    tg = e['tags']
    c = ecenter(e)
    nm = clean(tg.get('name:he') or tg.get('name'))
    if tg.get('amenity') not in ('community_centre', 'library', 'arts_centre') or not c or not re.search('[֐-׿]', nm) or re.search('גמלאי|מועדון לחבר|בי"ס|פיס קהילתי', nm):
        continue
    x, y = P(*c)
    if not inside(x, y):
        continue
    words = lambda n: set(re.findall('[א-ת\"]{2,}', n)) - {'מתנ"ס', 'מרכז', 'קהילתי', 'רובע'}
    if any(math.dist((x, y), q[:2]) < 120 or (words(nm) & words(q[2]) and math.dist((x, y), q[:2]) < 500) for q in c_pts):
        continue
    nm = nm.replace('מתנ"ס ט"ו', 'מתנ"ס רובע ט"ו').replace('ספריית חברא הספרייה', 'ספריית חברא, הספרייה')
    t = 'ספרייה' if tg['amenity'] == 'library' else 'מרכז אמנויות' if tg['amenity'] == 'arts_centre' else 'מתנ"ס' if 'מתנ' in nm else 'מרכז קהילתי'
    if add({'c': 'comm', 'x': x, 'y': y, 'n': nm, 't': t + ', לפי OpenStreetMap', 'hood': hood_at(x, y), 'src': 'o'}):
        c_pts.append((x, y, nm))

# public shelters: GIS 52. type 1 shelters, type 2 small street shelters. Shelters the municipality marks as unfit are left out.
unfit = []
for ty, num, nm0, rova, st, hn, loc, use, x, y in G['sh']:
    if 'פסול' in clean(use):
        unfit.append((num, nm0)); continue
    a = (norm_st(str(st or '')) + ' ' + str(hn or '')).strip()
    if ty == 2:
        p = {'n': 'מיגונית', 't': 'מיגונית ברחוב, לפי העירייה'}
    else:
        p = {'n': 'מקלט %s, %s' % (num, re.sub(r'^מקלט\s+', '', clean(nm0))), 't': 'מקלט ציבורי, לפי העירייה'}
    add({'c': 'shelter', 'x': x, 'y': y, 'a': a, 'hood': hood_at(x, y), 'src': 'g', **p})
print('unfit shelters', unfit)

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
