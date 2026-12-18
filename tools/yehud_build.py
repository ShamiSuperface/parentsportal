"""Build the Yehud-Monosson data and walk blocks from raw sources.
Usage: python3 tools/yehud_build.py RAW_DIR OUT_DIR
Sources, collected on 18.12.2026:
- gis.json: the municipal GIS on gis-net (v5.gis-net.co.il/v5/yehud, service V5/yahud_maindata_public), collected in the
  browser from a tab on the GIS app and reduced to the fields below. Points are already in metres around LAT0/LON0
  (same projection as the portal). Layer ids: 19 kindergartens (kg: semel, name, address, phone; the staff name fields
  were not collected), 21 school registration zones (zones, not used: they are for schools), 85 neighbourhoods (hoods,
  centroids), 36 playgrounds (play), 48 public shelters Yehud (sh48), 49 public shelters Neve Monosson (sh49),
  50 private shelters (not used), 51 school shelters (not used), 52 kindergarten shelters (sh52, used only for the
  kindergarten level), 63 mobile shelters (sh63), 64 mass shelter (sh64), 2, 4, 5, 9 public buildings (b2, b4, b5, b9),
  34 gardening survey (gard: named gardens, grouped by name, centroid of their polygons), 81 house numbers (hn: street ->
  [[number, x, y]]), 84 municipal boundary (bnd: delta encoded rings).
- Overture Maps release 2026-12-16.0 (derived from OpenStreetMap, ODbL), read from the public S3 bucket for the bbox
  34.855,32.010,34.925,32.065: seg.parquet (transportation segments), lu.parquet (land use), ld.parquet (land),
  wt.parquet (water). Overpass was not reachable from the cloud workspace.
- meonot.json (Education Ministry daycares, city code 13573) and tipot.json (Health Ministry tipat halav stations, whole country).
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib
import pyarrow.parquet as pq
from shapely import wkb

RAW, OUT = sys.argv[1], sys.argv[2]
G = json.load(open(os.path.join(RAW, 'gis.json'), encoding='utf-8'))
LAT0, LON0 = 32.0335, 34.888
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






def undelta(r):
    out, x, y = [], 0, 0
    for i in range(0, len(r), 2):
        x += r[i]; y += r[i + 1]; out.append((x, y))
    return out


def ov_name(r):
    n = r.get('names') or {}
    for lang, v in n.get('common') or []:
        if lang == 'he' and v:
            return clean(v)
    v = clean(n.get('primary'))
    return v if re.search('[֐-׿]', v) else ''


def geoms(g):
    g = wkb.loads(g)
    if g.geom_type.startswith('Multi') or g.geom_type == 'GeometryCollection':
        return list(g.geoms)
    return [g]


# ---------- boundary (municipal GIS, layer 84) ----------
BR = [undelta(r) for f in G['bnd'] for r in f]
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

# ---------- neighbourhoods (GIS layer 85, centroids). The planned industrial park is left out ----------
hoods = [[clean(h['a']['name']).replace('–', '-'), h['p'][0], h['p'][1]] for h in G['hoods']
         if h.get('p') and 'בתכנון' not in h['a']['name']]

# ---------- roads and walking network (Overture transportation segments, from OSM) ----------
RC = {'motorway': 0, 'trunk': 0, 'primary': 1, 'secondary': 2, 'tertiary': 3,
      'residential': 4, 'unclassified': 4, 'living_street': 4, 'service': 5, 'pedestrian': 5}
WALK = (set(RC) - {'motorway'}) | {'footway', 'path', 'steps', 'cycleway', 'track'}
roads, labels_src, walk_ways = [], [], []
ov_streets = collections.defaultdict(list)
for r in pq.read_table(os.path.join(RAW, 'seg.parquet')).to_pylist():
    if r['subtype'] != 'road':
        continue
    h = r['class']
    for g in geoms(r['geometry']):
        pts = [Pf(lat, lon) for lon, lat in g.coords]
        if len(pts) < 2 or not any(inbb(x, y) for x, y in pts):
            continue
        nm = ov_name(r)
        if h in RC:
            roads.append([RC[h]] + enc(dp(pts, 1.5)))
            if nm:
                labels_src.append((nm, RC[h], pts))
                ov_streets[nm].append(pts)
        if h in WALK:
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

# ---------- green areas (Overture land use, land and water) ----------
GT = {'park': 0, 'garden': 0, 'grass': 0, 'meadow': 0, 'village_green': 0, 'recreation_ground': 0, 'dog_park': 0, 'playground': 0,
      'grassland': 0, 'pitch': 2, 'forest': 3, 'wood': 3, 'scrub': 3, 'cemetery': 3, 'orchard': 3}
green = []
LU = pq.read_table(os.path.join(RAW, 'lu.parquet')).to_pylist()
LD = pq.read_table(os.path.join(RAW, 'ld.parquet')).to_pylist()
WT = pq.read_table(os.path.join(RAW, 'wt.parquet')).to_pylist()
for rows, water in ((LU, False), (LD, False), (WT, True)):
    for r in rows:
        k = 1 if water else GT.get(r['class'])
        if k is None:
            continue
        for g in geoms(r['geometry']):
            if g.geom_type != 'Polygon':
                continue
            ring = [Pf(lat, lon) for lon, lat in g.exterior.coords]
            if len(ring) < 4 or not any(inbb(x, y) for x, y in ring):
                continue
            s = dp(ring[:-1], 1.5)
            if len(s) >= 3:
                green.append([k] + enc(s))


# ---------- address index: municipal house numbers (GIS layer 81), Overture street names without numbers ----------
def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


def norm_st(s):
    s = clean(s).replace('״', '"').replace('׳', "'").replace("''", '"')
    s = re.sub(r'^(רח\'|רחוב)\s+', '', s)
    return re.sub(r'\s+(נוה אפרים|נווה אפרים|נוה מונוסון|נווה מונוסון|נ"א|נ\.א\.?|מונוסון|ק\.סביונים)$', '', s).strip()


FIX = {'בר בר סימנטוב יעקב': 'בר סימנטוב יעקב', 'ארלוזרוב': 'ארלוזורוב', 'אבארבנל': 'אברבנאל', "ניסן טורצ'ין": 'טורצין ניסן',
       'משה חסיד': 'חסיד משה', 'האגוז': 'אגוז', 'האתרוג': 'אתרוג', 'קפלינסקי': 'קפלנסקי'}
addr = collections.defaultdict(dict)
for st, nums in G['hn'].items():
    st = FIX.get(norm_st(st), norm_st(st))
    if not st or re.search(r'\d', st):
        continue
    for h, x, y in nums:
        h = clean(str(h))
        if re.fullmatch(r'\d{1,4}[א-ת]?', h) and inside(x, y):
            addr[st].setdefault(h, (x, y))
addr = {k: v for k, v in addr.items() if v}
streets = {}
for nm, segs in ov_streets.items():
    n2 = FIX.get(norm_st(nm), norm_st(nm))
    if n2 in addr or n2 in streets:
        continue
    pts_ = max(segs, key=len)
    mid = pts_[len(pts_) // 2]
    if inside(*mid):
        streets[n2] = [round(mid[0]), round(mid[1])]
addr_out = {st: [[h, x, y] for h, (x, y) in sorted(v.items(), key=lambda kv: numkey(kv[0]))] for st, v in addr.items()}


def wnorm(w):
    w = w.replace('"', '').replace("'", '').replace('״', '').replace('׳', '')
    if len(w) > 3 and w[0] == 'ה':
        w = w[1:]
    return {'דויד': 'דוד', 'ככר': 'כיכר', 'שיטרית': 'שטרית', 'ארלוזורוב': 'ארלוזרוב', 'קפלינסקי': 'קפלנסקי', 'מצריים': 'מצרים'}.get(w, w)


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'דרך', 'הרב', 'דר', 'כיכר', 'ככר', 'פרופ', "פרופ'"}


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
    k = key(norm_st(st))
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
        if p.get('src') != 'o':
            print('outside, dropped:', p['c'], p['n'], p.get('a'))
        return False
    p['city'] = 'r'
    q = {k: v for k, v in p.items() if v not in (None, '', [])}
    pts.append(q)
    return q


def phone(s):
    d = re.sub(r'\D', '', s or '')
    if re.fullmatch(r'0[23489]\d{7}', d):
        return d[:2] + '-' + d[2:]
    if re.fullmatch(r'0[57]\d{8}', d):
        return d[:3] + '-' + d[3:]
    return ''


# kindergartens: GIS layer 19 (54). The layer has no age field. The level (טרום = pre-compulsory, ages 3 and 4;
# חובה = compulsory, age 5) is taken where the municipality states it: in the kindergarten name, in the gardening
# survey (layer 34, "גן גפן - טרום") or in the kindergarten shelters layer (52, GANTYPE). Otherwise no age.
def base(n):
    n = clean(n).replace('חט"צ', '').replace('גן ', '')
    n = re.sub(r'\s*-\s*(נ\.א|מונוסון|חינוך מיוחד)$', '', n)
    n = re.sub(r'\s*(טרום|חובה|ח\.מ\.?|חינוך מיוחד)(\s|$).*', '', n)
    return n.split('-')[0].strip()


LEVEL = {}
for g in G['gard']:
    m = re.match(r'^גן (.+?) - (טרום|חובה)$', clean(g[0]))
    if m:
        LEVEL[m.group(1).strip()] = m.group(2)
for r in G['sh52']:
    t = clean(r['a'].get('GANTYPE'))
    if t in ('טרום', 'חובה'):
        LEVEL.setdefault(clean(r['a'].get('GANNAME')), t)
LEVEL_AGE = {'טרום': '3,4', 'חובה': '5'}
kg_names, kg_age = set(), 0
for r in G['kg']:
    a, (x, y) = r['a'], r['p']
    raw = clean(a['name'])
    sp = bool(re.search(r'חינוך מיוחד|ח\.מ|תקשורתי', raw))
    b = base(raw) if 'תקשורתי' not in raw else 'תקשורתי'
    kg_names.add(b)
    lvl = 'טרום' if 'טרום' in raw else 'חובה' if re.search(r'(^|\s)חובה', raw) else LEVEL.get(b)
    n = 'גן ' + b + (' (חטיבה צעירה)' if 'חט"צ' in raw else '')
    if raw == 'גן תקשורתי חדש':
        n = 'גן תקשורתי חדש'
    meg = []
    if 'חב"ד' in raw:
        meg.append('חב"ד')
    if 'אגודת ישראל' in raw:
        n = 'גן ' + raw.replace('גן ', '').replace('-אגודת ישראל', '').strip(); meg.append('אגודת ישראל')
    if sp:
        meg.append('חינוך מיוחד' + (' (גן תקשורתי)' if 'תקשורתי' in raw else ''))
    elif lvl:
        meg.append({'טרום': 'טרום חובה (גיל 3 עד 4)', 'חובה': 'חובה (גיל 5)'}[lvl] + ', לפי העירייה')
    # the level is known for less than half of the kindergartens, so no age field: an age filter would hide the rest
    age = None
    kg_age += bool(lvl and not sp)
    p = {'c': 'gan', 'x': x, 'y': y, 'n': n, 'a': clean(a.get('adress')).replace('ק.סביונים', 'קריית סביונים').replace(' נ.א', ', נווה מונוסון').replace(' מונוסון', ', נווה מונוסון'),
         'meg': ', '.join(meg), 'age': age, 'ph': phone(a.get('phone')), 'sem': str(a['semel']) if a.get('semel') else '', 'src': 'g'}
    if sp:
        p['sp'] = 1
    add(p)

# daycares: Education Ministry (code 13573), located by address against the municipal house numbers.
M = json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8'))
no_loc_dc, dc_approx = [], []
for m in M:
    st = clean(m['rechoV_MISGERET']); hn = str(m['mispaR_BAIT'] or '').strip()
    if hn == '0':
        hn = ''
    a = (st + ' ' + hn).strip()
    g = geocode(a)
    ph = ''
    if m.get('telephonE_MAON'):
        ph = phone(str(m.get('kidomeT_TELEPHONE') or '') + str(m['telephonE_MAON']))
    p = {'c': 'daycare', 'n': clean(m['sheM_MISGERET_IRGUNIT']).strip(' -"').replace('  ', ' '), 'a': (g[3] + ' ' + hn).strip() if g and not g[2] else a,
         'st': clean(m['teuR_STATUS_RISHUY']), 'ph': ph, 'own': clean(m['sheM_BAALUT']),
         'sem': str(m['semeL_MISGERET_IRGUNIT']), 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e'}
    if 'נוה אפרים' in st:
        p['a'] = norm_st(st) + ' ' + hn + ', נווה מונוסון'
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
    ins = inside(x, y) or cn in ('יהוד', 'יהוד-מונוסון')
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

# playgrounds: GIS layer 36 (25, with age suitability, shade and accessibility), then OSM playgrounds more than 40 m away
play_pts = []
gis_play = osm_play = 0
for r in G['play']:
    a = r['a']
    if not r.get('p'):
        continue
    x, y = r['p']
    nm = clean(a.get('garden')) or ('גינת ' + clean(a.get('שם')) if a.get('שם') else '')
    ag = clean(a.get('age'))
    t = 'מתקני משחק ל' + ag.replace(' וילדים', ' ולילדים') if ag else 'מתקני משחק'
    extra = [w for w in (clean(a.get('shade')), 'מתקנים נגישים' if a.get('negisht') else '') if w]
    if 'אקסטר' in clean(a.get('mitkanim')) + clean(a.get('מתקן1')):
        extra.append('כולל מתקני אקסטרים')
    t += (', ' + ', '.join(extra) if extra else '') + ', לפי העירייה'
    if add({'c': 'play', 'x': x, 'y': y, 'n': nm or 'גן שעשועים', 'a': norm_st(clean(a.get('adress'))), 't': t, 'src': 'g'}):
        play_pts.append((x, y)); gis_play += 1
for r in LU:
    if r['class'] != 'playground':
        continue
    c = wkb.loads(r['geometry']).representative_point()
    x, y = P(c.y, c.x)
    if any(math.dist((x, y), q) < 40 for q in play_pts):
        continue
    if add({'c': 'play', 'x': x, 'y': y, 'n': ov_name(r) or 'גן שעשועים', 'src': 'o'}):
        play_pts.append((x, y)); osm_play += 1

# gardens: named public gardens from the municipal gardening survey (layer 34; kindergarten yards left out),
# then OSM parks (all) and named gardens more than 40 m away
g_pts = []
gis_gardens = osm_gardens = 0
for n, cnt_, x, y in G['gard']:
    n = clean(n)
    m = re.match(r'^גן (.+)$', n)
    if re.search(r'\d| - (טרום|חובה)|ח\.מ', n) or (m and (base(m.group(1)) in kg_names or m.group(1).split()[0] in kg_names)):
        continue
    if add({'c': 'garden', 'x': x, 'y': y, 'n': n, 't': 'חורשה' if n.startswith('חורש') else 'גינה ציבורית', 'src': 'g'}):
        g_pts.append((x, y)); gis_gardens += 1
for r in LU:
    if r['class'] not in ('park', 'garden'):
        continue
    nm = ov_name(r)
    if r['class'] == 'garden' and not nm:
        continue
    c = wkb.loads(r['geometry']).representative_point()
    x, y = P(c.y, c.x)
    if any(math.dist((x, y), q) < 40 for q in g_pts):
        continue
    if add({'c': 'garden', 'x': x, 'y': y, 'n': nm or 'גינה ציבורית', 't': 'פארק' if nm.startswith('פארק') else 'גינה ציבורית', 'src': 'o'}):
        g_pts.append((x, y)); osm_gardens += 1

# community centres, libraries and culture halls: municipal GIS (layers 5 and 9)
COMM = [('b5', 'מתנ"ס שטיינברג', 'מתנ"ס', 'קפלנסקי'), ('b9', 'מתנס אדלר+ספריה עירונית', 'מתנ"ס וספרייה עירונית', 'סעדיה חתוכה 41'),
        ('b5', 'בית תרבות מונוסון', 'בית תרבות', 'הפנינים 2, נווה מונוסון'), ('b5', 'ספריה קהילתית מונוסון', 'ספרייה', 'הפנינים 2, נווה מונוסון'),
        ('b5', 'היכל התרבות מופת', 'היכל תרבות', 'סעדיה חתוכה 25'), ('b5', 'מרכז למדעים ואמנויות', 'מרכז קהילתי', 'רם כהן')]
NAMES = {'מתנס אדלר+ספריה עירונית': 'מתנ"ס אדלר וספרייה עירונית', 'ספריה קהילתית מונוסון': 'ספרייה קהילתית מונוסון', 'היכל התרבות מופת': 'היכל התרבות מופת יהוד'}
for lay, n, t, a in COMM:
    r = next((r for r in G[lay] if clean(r['a'].get('name') or r['a'].get('descriptio')) == n and r.get('p')), None)
    if r:
        x, y, ap = r['p'][0], r['p'][1], None
    else:
        g = geocode(a)
        if not g:
            print('community centre not located', n); continue
        x, y, ap = g[0], g[1], g[2] or None
    add({'c': 'comm', 'x': x, 'y': y, 'n': NAMES.get(n, n), 'a': a, 't': t + ', לפי העירייה', 'src': 'g', 'approx': ap})

# shelters: GIS public shelters Yehud (48) and Neve Monosson (49), mobile shelters (63), mass shelter (64)
for lay in ('sh48', 'sh49'):
    for r in G[lay]:
        a = r['a']
        if not r.get('p'):
            continue
        x, y = r['p']
        loc = clean(a.get('location'))
        t = 'מקלט ציבורי' + (', ' + str(a['size']) + ' מ"ר' if a.get('size') else '') + (', ' + clean(a['STATUS']) if a.get('STATUS') else '') + ', לפי העירייה'
        add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מקלט ציבורי', 'a': loc + (', נווה מונוסון' if lay == 'sh49' else ''), 't': t, 'lv': '', 'src': 'g'})
for r in G['sh63']:
    a = r['a']
    x, y = r['p']
    add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מיגונית', 'a': clean(a.get('location')), 't': 'מיגונית, לפי העירייה', 'src': 'g'})
for r in G['sh64']:
    x, y = r['p']
    add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מחסה המוני', 'a': clean(r['a'].get('street')), 't': 'מחסה המוני, לפי העירייה', 'src': 'g'})

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('gan with level', kg_age, 'of', sum(1 for p in pts if p['c'] == 'gan'), 'levels', LEVEL)
print('daycare rec', sum(1 for p in pts if p.get('rec')), 'approx', dc_approx, 'noLoc', no_loc_dc)
print('tipa', [(p['n'], p.get('oc')) for p in pts if p['c'] == 'tipa'])
print('play gis', gis_play, 'osm', osm_play, 'gardens gis', gis_gardens, 'osm', osm_gardens, 'hoods', [h[0] for h in hoods])
print('comm', [(p['n'], p['src']) for p in pts if p['c'] == 'comm'])

Q = 2.5
wkey_ = lambda p: (round(p[0] / Q), round(p[1] / Q))
cnt = collections.Counter()
ways = []
for w in walk_ways:
    if not any(inbb(x, y) for x, y in w):
        continue
    ks = [wkey_(p) for p in w]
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
