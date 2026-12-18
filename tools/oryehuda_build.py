"""Build the Or Yehuda data and walk blocks from raw sources.
Usage: python3 tools/oryehuda_build.py RAW_DIR OUT_DIR
Sources, collected on 18.12.2026:
- gis.json: the municipal open GIS on ArcGIS Online (services9.arcgis.com/hbenXjlkf0Ux02Ih, owner TamarOrYe), by key:
  gan (מוסדות_ציבור/2, 97 kindergartens: name, type, stream, address, neighbourhood; the teacher name field was not collected),
  daycare (מוסדות_ציבור/0, 23 daycares and family daycares; the manager and e-mail fields were not collected),
  ganj (gani_yeladim_JOINED_TABEL, not used), addr (מפת_עיר/0, 3,300 address points with street codes),
  green (מפת_עיר/5, 116 public gardens, 45 of them planned), hood (מפת_עיר/6, 17 neighbourhoods),
  streets (מפת_עיר/2, street segments with names), bnd2 (מיפוי_עיר/0, the municipal boundary).
  Or Yehuda is not in gis-net. No shelter or playground layers were found.
- osm.json from OpenStreetMap through Overpass: hw, gr, poi, sh (shelters), bnd (the city boundary relation, not used), adr.
  bbox 32.000,34.825,32.065,34.905.
- meonot.json (Education Ministry daycares, city code 24000) and tipot.json (Health Ministry tipat halav stations, whole country).
- Municipal web pages (oryehuda.muni.il): registration page, "נפגשים" daycares page. Hard coded in the page script.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib

RAW, OUT = sys.argv[1], sys.argv[2]
G = json.load(open(os.path.join(RAW, 'gis.json'), encoding='utf-8'))
O = json.load(open(os.path.join(RAW, 'osm.json'), encoding='utf-8'))
LAT0, LON0 = 32.0295, 34.8605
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


# ---------- boundary (municipal GIS, מיפוי_עיר/0, jurisdiction order 8968) ----------
BR = [r for f in G['bnd2'] for r in grings(f)]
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

# ---------- neighbourhoods (GIS מפת_עיר/6). Planned neighbourhoods are left out ----------
HOODS = []
for f in G['hood']:
    n = clean(f['attributes']['name']).replace("''", '"')
    if not n or 'בתכנון' in n or not f.get('geometry'):
        continue
    HOODS.append((n, grings(f)))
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


# municipal gardens (existing ones) are drawn as green areas too
for f in G['green']:
    if clean(f['attributes'].get('status')) == 'בתכנון' or not f.get('geometry'):
        continue
    for r in grings(f):
        s = dp(r, 1.5)
        if len(s) >= 3:
            green.append([0] + enc(s))


# ---------- address index: municipal address points (מפת_עיר/0), OSM addresses, street segments ----------
def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


def norm_st(s):
    s = clean(s).replace('״', '"').replace('׳', "'").replace("''", '"')
    return re.sub(r'^(רח\'|רחוב)\s+', '', s)


addr = collections.defaultdict(dict)
streets = {}
CODE = {}  # municipal street code -> name (the Education Ministry uses the same codes)
gis_n = 0
for f in G['addr']:
    a = f['attributes']
    st = norm_st(a.get('street_nam') or '')
    if not st or not f.get('geometry'):
        continue
    if a.get('street_cod'):
        CODE.setdefault(a['street_cod'], st)
    hn = str(a.get('bld_num') or '').strip()
    ent = clean(a.get('ENTRENCE'))
    if not re.fullmatch(r'\d{1,4}', hn) or hn == '0':
        continue
    x, y = gpt(f)
    if not inside(x, y):
        continue
    hk = hn + (ent if re.fullmatch(r'[א-ת]', ent) else '')
    addr[st].setdefault(hk, (x, y)); gis_n += 1
    addr[st].setdefault(hn, (x, y))
osm_n = 0
for e in O['adr']['elements']:
    tg = e.get('tags') or {}
    st, hn = norm_st(tg.get('addr:street', '')), clean(tg.get('addr:housenumber', ''))
    c = ecenter(e)
    if not st or not c or not re.fullmatch(r'\d{1,4}[א-ת]?', hn):
        continue
    x, y = P(*c)
    if not inside(x, y) or hn in addr[st]:
        continue
    addr[st][hn] = (x, y); osm_n += 1
addr = {k: v for k, v in addr.items() if v and not re.search(r'\d', k)}
# streets without house numbers: midpoints of the longest municipal street segment
for f in sorted(G['streets'], key=lambda f: -(f['attributes'].get('Shape__Length') or 0)):
    nm = norm_st(f['attributes'].get('street_nam') or '')
    if not nm or nm in streets or not f.get('geometry') or re.search(r'\d', nm):
        continue
    pts_ = [Pf(y, x) for x, y in f['geometry']['paths'][0]]
    mid = pts_[len(pts_) // 2]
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



# kindergartens: GIS מוסדות_ציבור/2. No age data (the layer has no age field); two "בבנייה" records and one empty record are left out
gan_build = 0
for f in G['gan']:
    a = f['attributes']
    nm = clean(a.get('kinders_ש'))
    if not f.get('geometry') or not nm or nm == 'בבנייה' or not a.get('kinders_ס'):
        gan_build += 1
        continue
    x, y = gpt(f)
    kind = clean(a['kinders_ס'])
    sp = kind in ('חינוך מיוחד', 'תקשורתי')
    meg = clean(a.get('kinders__1'))
    if sp:
        meg += ', חינוך מיוחד' + (' (גן תקשורתי)' if kind == 'תקשורתי' else '')
    p = {'c': 'gan', 'x': x, 'y': y, 'n': nm if nm.startswith('גן') else 'גן ' + nm, 'a': norm_st(clean(a.get('adress'))),
         'meg': meg, 'hood': clean(a.get('kinders__7')).replace("''", '"'), 'src': 'g'}
    if sp:
        p['sp'] = 1
    add(p)


# daycares: Education Ministry (code 24000), located by street code and house number in the municipal address layer.
# The municipal daycare layer (מוסדות_ציבור/0) is matched by the subsidy code in its name, then by address, then by phone.
def geocode_code(code, hn, a):
    st = CODE.get(code)
    if st and st in addr:
        v = addr[st]
        if hn in v:
            return v[hn] + (0, st)
        nums = [(numkey(h)[0], h) for h in v if numkey(h)[0] < 10 ** 6]
        if hn and nums:
            n = numkey(hn)[0]
            same = [t for t in nums if t[0] % 2 == n % 2] or nums
            t = min(same, key=lambda t: abs(t[0] - n))
            return v[t[1]] + (2 if abs(t[0] - n) <= 6 else 3, st)
    return geocode(a)


akey = lambda a: re.sub(r'\s+', ' ', re.sub(r'^(שד|שדרות|סימטת|סמטת)\s+', '', norm_st(a))).strip()
MUNI = []
for f in G['daycare']:
    a = f['attributes']
    nm = clean(a.get('name'))
    if not nm:
        continue
    m = re.match(r'^(\d{4})\s+(.*)$', nm)
    code, nm = (m.group(1), m.group(2)) if m else ('', nm)
    priv = bool(re.search(r'\s*-?\s*פרטי$', nm))
    nm = re.sub(r'\s*-?\s*פרטי$', '', nm).strip()
    MUNI.append({'code': code, 'n': nm, 'a': norm_st(clean(a.get('adres'))), 'ph': phone(clean(a.get('telephon'))), 'priv': priv,
                 'xy': gpt(f) if f.get('geometry') else None, 'used': False})
M = json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8'))
no_loc_dc, dc_approx, dc_match = [], [], []
for m in M:
    st = clean(m['rechoV_MISGERET']); hn = str(m['mispaR_BAIT'] or '').strip()
    if hn == '0':
        hn = ''
    a = (st + ' ' + hn).strip()
    g = geocode_code(m.get('codE_RECHOV_MISGERET'), hn, a)
    ph = ''
    if m.get('telephonE_MAON'):
        ph = phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON']))
    kl = str(m.get('semeL_MAON_KLKALA_MEHASAVA') or '')
    mu = next((u for u in MUNI if not u['used'] and u['code'] and u['code'] == kl), None) \
        or next((u for u in MUNI if not u['used'] and akey(u['a']) == akey(a) and akey(u['n'])[:3] == akey(clean(m['sheM_MISGERET_IRGUNIT']))[:3]), None) \
        or next((u for u in MUNI if not u['used'] and akey(u['a']) == akey(a)), None) \
        or next((u for u in MUNI if not u['used'] and u['ph'] and u['ph'] == ph), None)
    a_show = (g[3] + ' ' + hn).strip() if g and not g[2] else a
    if mu:
        mu['used'] = True
        dc_match.append((clean(m['sheM_MISGERET_IRGUNIT']), a, mu['n'], mu['a']))
        if akey(mu['a']) != akey(a):
            a_show += ' (לפי העירייה: ' + mu['a'] + ')'
        n1, n2 = akey(clean(m['sheM_MISGERET_IRGUNIT'])), akey(mu['n'])
        if n1[:3] != n2[:3] and n1 not in n2 and n2 not in n1:
            a_show += ' (בנתוני העירייה בשם "' + mu['n'] + '")'
    p = {'c': 'daycare', 'n': clean(m['sheM_MISGERET_IRGUNIT']).strip(' -"').replace('  ', ' '), 'a': a_show,
         'st': clean(m['teuR_STATUS_RISHUY']), 'ph': ph or (mu and mu['ph']), 'own': clean(m['sheM_BAALUT']),
         'sem': str(m['semeL_MISGERET_IRGUNIT']), 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e'}
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if m.get('teuR_SHLAV_TIPUL') and 'צו הפסקה' in m['teuR_SHLAV_TIPUL']:
        p['warn'] = 1
    if g:
        p['x'], p['y'] = g[0], g[1]
        if g[2]:
            p['approx'] = g[2]; dc_approx.append((p['n'], a, g[2], g[3]))
    elif mu and mu['xy']:
        p['x'], p['y'] = mu['xy']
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
    t = 'מעון או משפחתון' + (' פרטי' if u['priv'] else '') + ', לפי מפת העירייה. לא מופיע ברשימת משרד החינוך'
    if add({'c': 'daycare', 'x': x, 'y': y, 'n': u['n'], 'a': u['a'], 'ph': u['ph'], 'st': 'לא צוין במקור', 't': t, 'src': 'g'}):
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
    ins = inside(x, y) or cn == 'אור יהודה'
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

# gardens: municipal gardens (מפת_עיר/5, without the planned ones), then OSM parks and named gardens more than 60 m away
g_pts = []
gis_gardens = osm_gardens = 0
for f in G['green']:
    a = f['attributes']
    if clean(a.get('status')) == 'בתכנון' or not f.get('geometry'):
        continue
    rr = grings(f)
    x, y = centroid(max(rr, key=len))
    nm = clean(a.get('name')).replace("''", '"')
    if nm in ('', '0') or not re.search('[֐-׿]', nm):
        nm = ''
    t = 'פארק' if nm.startswith('פארק') else 'גינה ציבורית'
    if add({'c': 'garden', 'x': round(x), 'y': round(y), 'n': nm or 'גינה ציבורית', 't': t + ', לפי העירייה', 'src': 'g'}):
        g_pts.append((x, y)); gis_gardens += 1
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

# community centres, libraries and culture: OSM (Hebrew names only)
c_pts = []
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

# shelters: OSM only. Bus-stop and gazebo shelters are not protected spaces
for e in O['sh']['elements']:
    tg = e.get('tags') or {}
    is_sh = (tg.get('amenity') == 'shelter' and tg.get('shelter_type') in (None, 'bomb_shelter')) or tg.get('building') == 'bunker'
    if not is_sh or tg.get('building') == 'house':
        continue
    c = ecenter(e)
    if not c:
        continue
    x, y = P(*c)
    nm = clean(tg.get('name:he') or tg.get('name'))
    if nm and not re.search('[֐-׿]', nm):
        nm = ''
    if 'איחוד הצלה' in nm:
        continue
    add({'c': 'shelter', 'x': x, 'y': y, 'n': nm or 'מקלט', 't': ('מיגונית' if 'מיגונית' in nm else 'מקלט') + ', לפי OpenStreetMap', 'src': 'o'})

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: gis', gis_n, 'osm', osm_n, 'streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('gan skipped (empty or under construction)', gan_build)
print('daycare matches', dc_match)
print('daycare muni only', muni_only)
print('daycare rec', sum(1 for p in pts if p.get('rec')), 'approx', dc_approx, 'noLoc', no_loc_dc)
print('tipa', [(p['n'], p.get('oc')) for p in pts if p['c'] == 'tipa'])
print('play osm', osm_play, 'gardens gis', gis_gardens, 'osm', osm_gardens, 'hoods', [h[0] for h in hoods])
print('comm', [(p['n'], p['src']) for p in pts if p['c'] == 'comm'])
print('shelters', [(p['n']) for p in pts if p['c'] == 'shelter'])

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
