"""Build the Hadera data and walk blocks from raw sources.
Usage: python3 tools/hadera_build.py RAW_DIR OUT_DIR
Sources, collected on 25.12.2026:
- gis.json: the municipal GIS (v5.gis-net.co.il/v5/hadera, service Hadera/Hadera_Maindata_public), without staff names.
  Keys are layer ids: 3 city boundary, 5 neighbourhoods, 85 public shelters, 86 school shelters, 87 underground protected
  spaces, 91 kindergartens, 92 daycares, 95 play gardens, 167 leisure centres, 168 public gardens, 170 afternoon care.
  addr: [street, number, settlement, lat, lon]. _p is [lat, lon], _r is a list of rings.
- BOOK below: the kindergarten list of the municipal registration booklet for the 2026-27 school year (תשפ"ז),
  https://digitaler.cld.bz/hadera5, pages 9 to 17. It is the binding list. The GIS gives location and phone.
- hw / gr / adr / poi.json from OpenStreetMap through Overpass, bbox 32.375,34.855,32.495,34.985.
- meonot_all.json (Education Ministry daycares, whole country; Hadera is code 65003) and tipot.json (Health Ministry
  tipat halav stations, whole country).
- Accessible shelters and leisure centres with a protected space: two lists on www.hadera.muni.il, read on 25.12.2026.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib

RAW, OUT = sys.argv[1], sys.argv[2]
load = lambda f: json.load(open(os.path.join(RAW, f), encoding='utf-8'))
G = load('gis.json')
O = {k: load(k + '.json') for k in ('hw', 'gr', 'adr', 'poi')}
LAT0, LON0 = 32.436, 34.915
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


# ---------- boundary (municipal GIS) ----------
BR = [[Pf(*q) for q in r] for b in G['3'] for r in b['_r']]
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

# ---------- neighbourhoods (municipal polygons) ----------
HP = [(clean(h['Neighbourh']), max(([Pf(*q) for q in r] for r in h['_r']), key=len)) for h in G['5'] if h.get('_r')]
HP = [(n, r) for n, r in HP if not n.startswith("רח'")]
hoods = []
for n, r in HP:
    cx, cy = centroid(r)
    hoods.append([n, round(cx), round(cy)])


def hood_at(x, y):
    return next((n for n, r in HP if pip(x, y, r)), '')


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


# ---------- address index: municipal house numbers, OSM addresses, OSM street names ----------
addr = collections.defaultdict(dict)
streets = {}
gis_n = 0
SPOT = collections.defaultdict(list)
for st0, h, town, lat, lon in G['addr']:
    if town != 'Hadera':
        continue
    st, hn = norm_st(st0), clean(h).replace("'", '')
    px, py = P(lat, lon)
    if not st or not re.fullmatch(r'\d{1,4}[א-ת]?', hn) or hn == '0' or int(re.match(r'\d+', hn).group()) >= 900 or not inside(px, py):
        continue
    SPOT[st, hn].append((px, py))
for (st, hn), v in SPOT.items():
    # a number with several buildings gets the building nearest to their middle
    mx, my = sum(p[0] for p in v) / len(v), sum(p[1] for p in v) / len(v)
    addr[st][hn] = min(v, key=lambda p: math.dist(p, (mx, my))); gis_n += 1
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
    return {'דויד': 'דוד', 'ככר': 'כיכר', 'קבוץ': 'קיבוץ', 'גבורים': 'גיבורים', 'עליה': 'עלייה', 'שניה': 'שנייה', 'סולד': 'סאלד'}.get(w, w)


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
    # the ministry often writes only the family name ("סוקולוב" for "סוקולוב נחום"): accept a single street that adds words
    w = set(k.split())
    more = [kk for kk in SK if w and w < set(kk.split())]
    if len(more) == 1:
        return SK[more[0]][0]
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
    """Hadera landlines are written as 7 digits, without 04. When a new number is noted, it wins."""
    s = str(s or '')
    s = s.split('מספר חדש')[1] if 'מספר חדש' in s else s
    m = re.search(r'\d[\d-]{5,}\d', s)
    d = m.group().replace('-', '') if m else ''
    if len(d) == 7:
        d = '04' + d
    if len(d) == 9 and d[0] == '5':
        d = '0' + d
    return phone(d)


def addr_clean(a):
    a = re.sub(r'^השדרה\s+', '', norm_st(a).replace("''", '"').replace('(', '').replace(')', '').replace('ארלוזרוב', 'ארלוזורוב').replace('כושי ', ''))
    a = re.sub(r"\s*(שכ'|פינת|ג\"א|ב\"א|נ\.חיים|נוה חיים|נווה חיים|וייצמן|אולגה|נחליאל|סמט'|-).*$", '', a)
    return clean(a).strip(' ,')


# ---------- kindergartens ----------
# The booklet, page by page. A heading line is "# stream". Then "address: names". H = age 4-5 (חובה), T = age 3-4 (טרום חובה).
# "+" after a name = the booklet's extra description.
BOOK = '''
# ממלכתי
שמואלזון: H אורן
עין גב 2: H אלון | T אשל
פיק"א 3: H לילך
טרומפלדור: H מדעי | T רקפת
חטיבת הנחל 13: H אגוז | H חרצית | T אשכולית | T תפוז
ברמן 1: H דפנה | T סיתונית
הטייסים 19: H אביב
הטייסים 20: T שיזף
פינסקר 7: H סביון + מקדם הכלה
פינסקר 5: T דובדבן + מקדם הכלה
נעמי שמר 2: H חצב | T חבצלת
מלחמת ששת הימים 1: H גן חדש | T גן חדש
שד' הרצל, פינת גלוזאל: H זית
הלל יפה 10: H תאנה + מקדם הכלה
שד' הרצל 6: T ארז | T דקל
ז'בוטינסקי 5: T רותם + מקדם הכלה
זלמן שזר 5: H רימון אמ"י | T נירית
הר מירון 3: T דורון
לכיש 15: H תמנע | T צאלים
לכיש 3: H ברקן | H ציפורי | T שחק | T שיזפון
לכיש: H גן חדש | T גן חדש
שניר 10: H יעלים | T קשת
שניר 6: H לבנדר (קידרון) | T אילון | T מורן
חרמון: H סער | T צוקים
האפרסמון 1: H שיבולים | H אילנות | T אמירים | T אסיף
חורשת טל 12: H אפיק + מקדם הכלה | T פלג
נתיבות 7: H אודם + מכיל | H שניר + מכיל | T טורקיז + מכיל | T חושן
נחל פרת 2: T ספיר + מכיל | H לוטם | T נופר
ההגנה 25: H דרור | H שרקרק | T חסידה | T שלדג
השקמה 74: H גלבוע + מקדם הכלה
השקמה 40: T הדס
הפלג 12: H תבור | T גולן
ריחן 9: H חרמון
סלוצקין 10: T פשוש
שד' אלכסנדר 10: H ארבל + מקדם הכלה | T ארגמן + מקדם הכלה
חנה סנש 2: H גליל | T שומרון
יצחק רבין 11: T אתרוג
ההדר 7: H דמוקרטי + דמוקרטי
הצבעוני 17: H חוחית | T עפרוני
השיטה 26: H כרמים | T לבונה
מבצע חירם 2: T במבי
אהרונוביץ 18: H פטל | H שקמה
ההסתדרות: T ברקת | T תות
הדודאים: H חופים | H ימית | T מפרש | T שונית
דב לאוטמן 1: T כספיון | H קיימא קרן | T קיימא שמש
מבצע עזרא 2: H גבעול + דמוקרטי
שד' בן גוריון: H שקנאי
שיבת ציון: H טווס + מונטסורי | T סנונית + מונטסורי
מלכי ישראל 17: H נחליאלי + מקדם הכלה | T הרדוף
מצפה ים 15: H צדף | T לויתן
# ממלכתי דתי
יצחק כושי עפגין 7: H נרקיס | T פעמונית
סמ' הרצל 49: H עינב
סמ' הרצל 35: T גפן
אצ"ל 13: H צבעוני
יובל 8: T יובל
לבוצקין 53: H שבט + מדעים ויהדות, מקדם הכלה | T סיון + מדעים ויהדות
משמר הגבול 1: H ניסן + מדעים ויהדות | T תמוז + מדעים ויהדות
לכיש: H גן חדש | T גן חדש
שקצר 42: H זמיר + מקדם הכלה
שקצר 22: T ירדן
השקמה 40: H שחר | T חוגלה
חיפה, פינת הגושרים: T אורים
חנה סנש 4: H אדר + מדעים ויהדות | T תשרי + מדעים ויהדות
אופירה 7: H מירון | T צבר | T שיטה
האושר 3: H אלמוג + מקדם הכלה
ברוך בוארון: H עגור
קק"ל 41: H חמנית | T מוריה
הקונגרס 10: T לביא
המעפילים: H הראל + תורני | T צופית + תורני
מלכי ישראל 5: H גלעד + תורני | T נועם + תורני
# ממלכתי דתי, חב"ד
העלייה השנייה 8: H חב"ד ביטחון
ארלוזורוב 12: H חב"ד גאולה + בנות | T חב"ד אמונה + בנות
סמסונוב 5: T חב"ד אחדות + מעורב
הרב קוק 4: H חב"ד התעלות
יובל 5: T חב"ד פנימיות + בנים
# ממלכתי חרדי
הרש"ש 1: H בראשית + בנות | T אורה + בנות
פיק"א 3: T הדסה + בנות
יציאת אירופה 15: T אור נועם + בנים | H עזרא + בנים
# חינוך מיוחד: תקשורת
אוסישקין 44: S אדוה
היערה 9: S אדמונית
עליית הנוער 19: S אפרסמון
מצפה ים 13: S אופק
אהרונוביץ 16: S גל
מצפה ים 15: S דולפין
מבצע חירם 2: S חלילית
היסמין 11: S כוכב
הנצי"ב 10: S כינור | S פקאן
השושנים 4: S כליל חורש
גפנוביץ 11: S כרמל
משמר הגבול 1: S לחן | S סיגלון
הנבל: S סחלב
שמואלזון: S פרח
נעמי שמר 2: S ציפורן | S שביט
סגל 11: S שיר
הנבל 11: S שנהב
הנשיא 27: S שקד
# חינוך מיוחד: עיכוב התפתחותי
יצחק בן צבי 24: S אוריון | S יערה
יצחק בן צבי 16: S ברוש + חרדי
חניתה 2: S דגנית
סלוצקין 32: S הדר
חפציבה: S ורד
שבטי ישראל 25: S יונה | S כלנית
השיטה 26: S מור | S נוגה
משמר הגבול 1: S קינמון
שמואלזון: S שרון | S תור
הגדוד העברי 12: S לירי
# חרדי, מוכר שאינו רשמי
ישראל ישעיהו 23: H חפץ חיים + בנים | T חפץ חיים + בנים
יובל 5: T חב"ד מלכות + בנים | T חב"ד תפארת + בנות
עין גב 3: N כנסת יצחק
ארלוזורוב 30: H בני יששכר + בנים | T בני יששכר + בנים
האלון 45: H נר שמואל + בנים | T נר שמואל + בנים
האלון 47: H בית יעקב + בנות
היסמין 11: T בית יעקב + בנות
לוי אשכול 9: T בית יעקב + בנות
חטיבת הראל 11: T בית יעקב + בנות | H בית יעקב + בנות
הטייסים 20: H תהילה + בנות | T תהילה + בנות
היסמין 11: T תהילה + בנות
'''
AGE = {'H': '4,5', 'T': '3,4', 'S': '', 'N': ''}
ALIAS = {'חגלה': 'חוגלה', 'נגה': 'נוגה', 'שזפון': 'שיזפון', 'בטחון': 'ביטחון', 'קידרון': 'לבנדר', 'כליל החורש': 'כליל חורש'}
TWO = ('כליל', 'קיימא', 'חב"ד')


def gname(n):
    """The kindergarten's own name, without the stream, the shift or the mark of a changed name."""
    n = clean(n).replace('״', '"').replace('חנ"מ', '')
    if 'חב"ד' in n:
        r = re.sub(r'(חב"ד|מעורב|בנות|בנים|-)', ' ', n).split()
        return 'חב"ד ' + ALIAS.get(r[0], r[0]) if r else 'חב"ד'
    n = clean(re.split(r'\s*-\s*|\(', n)[0])
    n = clean(re.sub(r'\s(מ"מ|ממ"ד|מכיל|מקדם הכלה)$', '', n))
    return ALIAS.get(n, n)


GIS_GAN, gone = collections.OrderedDict(), []
for q in G['91']:
    nm = clean(q.get('gan_name'))
    if 'נסגר' in nm or 'מיקום ישן' in nm or not q.get('_p'):
        gone.append(nm); continue
    k = gname(nm)
    if k in GIS_GAN:
        continue
    GIS_GAN[k] = {'n': k, 'full': nm, 'sec': clean(q.get('sector')), 'a': addr_clean(q.get('address')), 'ph': phone_any(q.get('phone')), 'xy': P(*q['_p']), 'used': False}

# afternoon care: the municipal map lists the kindergartens that have it
AFT = set()
for q in G['170']:
    for w in re.split(r'\s+-\s+|\s*\+\s*', re.sub(r'\([^)]*\)', '', clean(q.get('Name'))).replace('צהרון', '')):
        if clean(w):
            AFT.add(gname(w))

book = []
stream = ''
for ln in BOOK.strip().split('\n'):
    if ln.startswith('#'):
        stream = ln[2:]; continue
    a, names = ln.split(': ', 1)
    for w in names.split(' | '):
        g, rest = w[0], w[2:]
        n, _, ex = rest.partition(' + ')
        book.append({'a': a, 'g': g, 'n': n, 'ex': ex, 'stream': stream})


akey = lambda a: (key(split_addr(addr_clean(a))[0]), split_addr(addr_clean(a))[1])


def sameplace(a, b):
    (s1, h1), (s2, h2) = split_addr(addr_clean(a)), split_addr(addr_clean(b))
    h1, h2 = h1.rstrip('אבגד'), h2.rstrip('אבגד')
    b1, b2 = best_street(s1), best_street(s2)
    s1, s2 = b1 or key(s1), b2 or key(s2)
    return s1 == s2 and (h1 == h2 or not h1 or not h2)


for b in book:
    u = GIS_GAN.get(ALIAS.get(b['n'], gname(b['n'])))
    if b['n'] == 'גן חדש' or 'שאינו' in b['stream'] or not u:
        continue
    u['used'] = True
    b['u'] = u
    if sameplace(b['a'], u['a']):
        b['xy'] = u['xy']
byplace = {}
for u in GIS_GAN.values():
    byplace.setdefault(akey(u['a']), u['xy'])
for b in book:
    if 'xy' in b:
        byplace[akey(b['a'])] = b['xy']
gan_geo, gan_bad = [], []
for b in book:
    p = {'c': 'gan', 'n': b['n'] if b['n'].startswith('גן ') else 'גן ' + b['n'], 'a': b['a'], 'age': AGE[b['g']], 'src': 'g',
         'meg': b['stream'] + (', ' + b['ex'] if b['ex'] else '')}
    if b['g'] == 'S':
        p['sp'] = 1
    if b.get('u'):
        p['ph'] = b['u']['ph']
        if b['g'] != 'S' and gname(b['n']) in AFT or b['n'] in ('מור', 'נוגה', 'קינמון'):
            p['aft'] = 'מופיע ברשימת הצהרונים במפת העירייה. לפרטים: פנאי העיר'
    if 'xy' not in b:
        b['xy'] = byplace.get(akey(b['a']))
        if not b['xy']:
            g = geocode(b['a'])
            if g:
                b['xy'] = g[:2]
                if g[2]:
                    p['approx'] = g[2]
            elif b.get('u') and akey(b['a'])[0] == akey(b['u']['a'])[0]:
                b['xy'] = b['u']['xy']  # the same street, a nearby number
                p['approx'] = 2
        gan_geo.append((b['n'], b['a'], b.get('u') and b['u']['a'], p.get('approx')))
    if not b['xy']:
        gan_bad.append((b['n'], b['a'])); p.update(x=0, y=0, noLoc=1)
    else:
        p['x'], p['y'] = b['xy']
        p['hood'] = hood_at(*b['xy'])
    add(p)
# kindergartens that appear only on the municipal map: kept, and marked
gis_only = []
for u in GIS_GAN.values():
    if u['used']:
        continue
    s = u['sec']
    sp = 'חנ' in s or 'PDD' in s
    st = 'חינוך מיוחד' if sp else 'ממלכתי חרדי' if 'ממ"ח' in s else 'ממלכתי דתי' if 'ממ"ד' in s or 'חב"ד' in u['n'] else 'ממלכתי'
    ag = '' if sp or 'רב גילאי' in s else '3,4' if s.startswith('ט') else '4,5'
    p = {'c': 'gan', 'x': u['xy'][0], 'y': u['xy'][1], 'n': 'גן ' + u['n'], 'a': u['a'], 'age': ag, 'ph': u['ph'], 'hood': hood_at(*u['xy']),
         'meg': st + ' (רק במפת העירייה, לא ברשימת הגנים לתשפ״ז)', 'src': 'g'}
    if sp:
        p['sp'] = 1
    if add(p):
        gis_only.append((u['n'], u['a'], s))

# ---------- daycares: Education Ministry (code 65003), joined with the municipal layer by code, then by phone and address ----------
M = load('meonot_all.json')
M = M['list'] if isinstance(M, dict) else M
M = [m for m in M if m.get('codE_YISHUV_MISGERET') == 65003]
nk = lambda n: key(re.sub(r'(מעונות|מעון|פעוטון|המשפחתון|משפחתון|הגן|גן|חדרה|אמונה|נעמת|נעמ"ת|ויצו|ויצ"ו| של |-|"|\d+)', ' ', n))
nin = lambda p, q: bool(p) and bool(q) and (p in q or q in p)
MUNI = [{'n': clean(re.sub(r'\(.*?\)|-?\s*(אדרת אליהו מעשה חושב|החברה למתנסים)', '', clean(q['gan_name']))).strip(' -'), 'code': str(q.get('semel') or ''),
         'a': re.sub(r'\s+(אולגה|קצה|אזור|ליד|ד\'|ב\'|ג\').*$', '', addr_clean(q.get('addr'))), 'ph': phone_any(q.get('phone')), 'xy': P(*q['_p']), 'used': False}
        for q in G['92'] if q.get('_p')]
REC = []
for m in M:
    st = clean(m['rechoV_MISGERET']); hn = str(m['mispaR_BAIT'] or '').strip()
    hn = '' if hn == '0' else hn
    ph = phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON'])) if m.get('telephonE_MAON') else ''
    REC.append({'m': m, 'a': (st + ' ' + hn).strip(), 'hn': hn, 'ph': ph, 'mu': None,
                'n': re.sub(r'\s+', ' ', clean(m['sheM_MISGERET_IRGUNIT']).replace('(ע"ר)', '').replace('"', '')).strip(' -')})
# codes that changed: the same daycare under a new code (municipal code, ministry code)
MOVED = {'94045': '12283', '88062': '11966'}
TESTS = [lambda r, u: bool(u['code']) and MOVED.get(u['code'], u['code']) == str(r['m']['semeL_MISGERET_IRGUNIT']),
         lambda r, u: bool(u['ph']) and u['ph'] == r['ph'],
         lambda r, u: akey(u['a']) == akey(r['a']) and nin(nk(u['n']), nk(r['n']))]
for test in TESTS:
    for r in REC:
        if r['mu']:
            continue
        u = next((u for u in MUNI if not u['used'] and test(r, u)), None)
        if u:
            u['used'] = True; r['mu'] = u
NAMEFIX = {'גו רינה': 'גן רינה', 'חדרה': 'מעון אמונה חדרה', 'סביון': 'מעון נעמ"ת סביון', 'יוספטל -סיגלון': 'מעון נעמ"ת סיגלון, יוספטל', 'שכונת משכנות פאר': 'מעון ויצו משכנות פאר',
           'החופש לבחור חינוך לגיל הרך בגי': 'החופש לבחור, חינוך לגיל הרך בגישה האנתרופוסופית'}
no_loc_dc, dc_approx, dc_match, dc_diff = [], [], [], []
for r in REC:
    m, a, hn, mu = r['m'], r['a'], r['hn'], r['mu']
    g = geocode(a)
    a_show = (g[3] + ' ' + hn).strip() if g and not g[2] else a
    p = {'c': 'daycare', 'n': NAMEFIX.get(r['n'], r['n']), 'st': clean(m['teuR_STATUS_RISHUY']), 'ph': r['ph'] or (mu and mu['ph']), 'own': clean(m['sheM_BAALUT']),
         'sem': str(m['semeL_MISGERET_IRGUNIT']), 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e'}
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if m.get('teuR_SHLAV_TIPUL') and 'צו הפסקה' in m['teuR_SHLAV_TIPUL']:
        p['warn'] = 1
    if mu:
        dc_match.append((r['n'], a, mu['n'], mu['a']))
        far = bool(g) and g[2] in (0, 2) and math.dist(g[:2], mu['xy']) > 150
        if not sameplace(mu['a'], a) and (far or not g):
            a_show += ' (לפי העירייה: ' + mu['a'] + ')'
            dc_diff.append((r['n'], a, mu['a'], round(math.dist(g[:2], mu['xy'])) if g else None))
    # the ministry's address, when it is an exact house number, wins; the municipal point is used when they agree or it is not found
    if g and not g[2] and not (mu and math.dist(g[:2], mu['xy']) <= 150):
        p['x'], p['y'] = g[0], g[1]
    elif mu:
        p['x'], p['y'] = mu['xy']
    elif g:
        p['x'], p['y'] = g[0], g[1]
        p['approx'] = g[2]; dc_approx.append((p['n'], a, g[2], g[3]))
    else:
        p['x'], p['y'], p['noLoc'] = 0, 0, 1
        no_loc_dc.append((p['n'], a))
    p['a'] = a_show
    if not p.get('noLoc'):
        p['hood'] = hood_at(p['x'], p['y'])
    add(p)
muni_only = []
for u in MUNI:
    if not u['used'] and add({'c': 'daycare', 'x': u['xy'][0], 'y': u['xy'][1], 'n': u['n'], 'a': u['a'], 'ph': u['ph'], 'hood': hood_at(*u['xy']), 'sem': u['code'],
                              'st': 'לא צוין במקור', 't': 'מסגרת לגיל הרך, לפי מפת העירייה. לא מופיעה ברשימת משרד החינוך', 'src': 'g'}):
        muni_only.append((u['n'], u['a'], u['code']))

# tipat halav: Health Ministry, in the city plus stations within 1.2 km outside it (out:1, oc)
DAYS = 'אבגדהוש'
T = load('tipot.json')
T = T if isinstance(T, list) else next(v for v in T.values() if isinstance(v, list))
for t in T:
    if not t.get('yCordinate') or not t.get('xCordinate') or t.get('close'):
        continue
    x, y = P(t['yCordinate'], t['xCordinate'])
    cn = clean(t['cityName'])
    if not inbb(x, y):
        continue
    ins = inside(x, y) or cn == 'חדרה'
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
    ad = ad.strip(' ,')
    if clean(t.get('phone1')) == '077-2101152':  # no house number at the ministry, and its point is 1.6 km from the street: the municipal point
        q = next(q for q in G['83'] if q.get('phone') == '077-2101152')
        x, y = P(*q['_p'])
        ad += ' (לפי העירייה: הפרדס 7)'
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


# ---------- playgrounds: municipal play gardens (95), then OSM playgrounds more than 40 m away ----------
play_pts = []
osm_play = gis_play = 0
for q in G['95']:
    x, y = P(*q['_p'])
    nm = clean(re.sub(r'\([^)]*\)', '', clean(q['site_name2'])))
    nm = {'אילנות': 'ניסנים', 'קפלן מתחם ימני ממרכז מסחרי': 'קפלן, ליד המרכז המסחרי', "קפלן נינג'ה חדש": "קפלן, מתחם נינג'ה", 'שצפ המשטרה': 'המשטרה', 'נהלל ישן חצובת T': 'נהלל, מתחם חצובות',
          '302 הבשמים': 'הבשמים'}.get(nm, re.sub(r'\s+(ישן|חדש)$', '', nm))
    nm = re.sub(r'^(אקו|עין הים|אופירה)( חדש)? (מתחם )?(.+)$', lambda m: {'אקו': 'אקו פארק'}.get(m[1], m[1]) + ', מתחם ' + m[4], nm)
    sf = clean(q.get('surface')).replace(',', ' ו')
    if add({'c': 'play', 'x': x, 'y': y, 'n': 'גן שעשועים ' + nm, 'a': clean(q.get('addr')).replace('בורכוב', 'בורוכוב').replace("ד'ר", 'ד"ר').replace('המלך8', 'המלך 8'),
            'hood': hood_at(x, y), 't': 'משטח ' + sf if sf else '', 'src': 'g'}):
        play_pts.append((x, y)); gis_play += 1
for e in O['poi']['elements']:
    tg = e['tags']
    c = ecenter(e)
    if tg.get('leisure') != 'playground' or not c:
        continue
    x, y = P(*c)
    if any(math.dist((x, y), q) < 40 for q in play_pts):
        continue
    nm = clean(tg.get('name:he') or tg.get('name'))
    nm = nm if re.search('[א-ת]', nm) else ''
    if add({'c': 'play', 'x': x, 'y': y, 'n': nm or 'גן שעשועים', 'hood': hood_at(x, y), 'src': 'o'}):
        play_pts.append((x, y)); osm_play += 1

# ---------- gardens: municipal public gardens (168), then OSM parks and named gardens more than 60 m away ----------
g_pts = []
gis_gardens = osm_gardens = 0
for q in G['168']:
    x, y = P(*q['_p'])
    nm = re.sub(r'\s*-?\s*חדרה$', '', clean(q.get('Name') or q.get('name') or next(v for v in q.values() if isinstance(v, str))))
    t = 'גינה קהילתית' if 'קהילתית' in nm else 'פארק' if 'פארק' in nm else 'גינה ציבורית'
    if add({'c': 'garden', 'x': x, 'y': y, 'n': nm, 'hood': hood_at(x, y), 't': t, 'src': 'g'}):
        g_pts.append((x, y, nm)); gis_gardens += 1
PARKHE = {'Moti Cohen Memorial': '', 'Netanel Garden': 'גן נתנאל', 'Founders Garden': 'גן המייסדים', 'Hertzel Blvd.': ''}
bare = lambda s: re.sub(r'(גן|גינת|פארק|אקו|-|"|\s|י$)', '', s)
for e in O['poi']['elements']:
    tg = e['tags']
    if tg.get('leisure') not in ('park', 'garden', 'dog_park'):
        continue
    nm = clean(tg.get('name:he') or tg.get('name'))
    nm = re.sub(r'^גן - ', 'גן ', nm) if re.search('[א-ת]', nm) else PARKHE.get(nm, '')
    dog = tg['leisure'] == 'dog_park'
    c = ecenter(e)
    if not c or (tg['leisure'] == 'garden' and not nm):
        continue
    x, y = P(*c)
    if any(math.dist((x, y), q[:2]) < (20 if dog else 60) or (nm and math.dist((x, y), q[:2]) < 250 and (bare(q[2]) in bare(nm) or bare(nm) in bare(q[2]))) for q in g_pts):
        continue
    if add({'c': 'garden', 'x': x, 'y': y, 'n': 'גינת כלבים' if dog else nm or 'גינה ציבורית', 'hood': hood_at(x, y),
            't': 'גינת כלבים' if dog else 'פארק' if nm.startswith('פארק') or 'אקו' in nm else 'גינה ציבורית', 'src': 'o'}):
        g_pts.append((x, y, nm)); osm_gardens += 1

# ---------- community centres: municipal leisure centres (167), the Giv'at Olga centre, then OSM centres and libraries ----------
SAFE = ', יש בו מרחב מוגן'
LEIS = {2: ('מרכז הפנאי בית אליעזר', 'שכונת בית אליעזר' + SAFE), 3: ('מרכז הפנאי אופקים', 'שכונת הפארק' + SAFE), 4: ('מרכז הפנאי אופקים, שלוחה', 'חוגים ופעילויות לילדים ומבוגרים'),
        5: ('מרכז הפנאי יוספטל', 'שכונת יוספטל' + SAFE), 6: ('מרכז הפנאי ביל"ו', 'שכונות האוצר, נווה עובד ונחליאל'), 7: ('מרכז הפנאי צפרירים', 'אולם ספורט והתעמלות'),
        8: ('מרכז הפנאי קלור', 'השכונות פאר, שמשון, ביאליק ושלמה' + SAFE), 9: ('מרכז הפנאי גני אלון', 'השכונות גני אלון, בית"ר וגזית' + SAFE),
        10: ('מרכז הפנאי רעים', 'השכונות נווה חיים, וייצמן, חפציבה ויצחק' + SAFE), 11: ('מרכז הפנאי רימונים', 'השכונות ניסן וברנדייס' + SAFE),
        12: ('מרכז הפנאי לאוכלוסייה הדתית והחרדית', '')}
c_pts = []
for i, q in enumerate(G['167'], 1):
    if i not in LEIS:
        continue  # offices, an aviation club and a young adults' centre
    x, y = P(*q['_p'])
    n, d = LEIS[i]
    if add({'c': 'comm', 'x': x, 'y': y, 'n': n, 'hood': hood_at(x, y), 't': 'מרכז פנאי עירוני' + (', ' + d if d else ''), 'web': 'https://www.pnay.org.il/', 'src': 'g'}):
        c_pts.append((x, y))
q = next(q for q in G['86'] if 'מתנ' in json.dumps(q, ensure_ascii=False))
x, y = P(*q['_p'])
add({'c': 'comm', 'x': x, 'y': y, 'n': 'מתנ"ס גבעת אולגה', 'a': 'הראשונים 2', 'hood': hood_at(x, y), 't': 'מתנ"ס, יש בו מרחב מוגן', 'web': 'https://www.matnas-golga.co.il/', 'src': 'g'})
c_pts.append((x, y))
NOTC = re.compile(r'גמלאי|קשיש|נוער|צעירים|ספורט|אולם')
for e in O['poi']['elements']:
    tg = e['tags']
    if tg.get('amenity') not in ('community_centre', 'library', 'arts_centre'):
        continue
    nm = clean(tg.get('name:he') or tg.get('name'))
    if not re.search('[א-ת]', nm):
        nm = 'ספרייה' if tg['amenity'] == 'library' else ''
    if not nm or NOTC.search(nm):
        continue
    x, y = P(*ecenter(e))
    lib = tg['amenity'] == 'library'
    if not lib and any(math.dist((x, y), q) < 110 for q in c_pts):
        continue
    t = 'ספרייה' if lib else 'מרכז אמנויות' if tg['amenity'] == 'arts_centre' else 'מרכז קהילתי'
    if add({'c': 'comm', 'x': x, 'y': y, 'n': nm, 'hood': hood_at(x, y), 't': t + ', לפי OpenStreetMap', 'src': 'o'}):
        c_pts.append((x, y))

# ---------- shelters: public (85), in schools (86), underground protected spaces (87) ----------
ACC = {11, 12, 14, 17, 43, 49, 51}  # the municipality's list of accessible shelters
for q in G['85']:
    x, y = P(*q['_p'])
    no = q.get('miklat_num')
    p = {'c': 'shelter', 'x': x, 'y': y, 'n': 'מקלט %s' % no, 'a': norm_st(q['Name']), 'hood': hood_at(x, y), 't': 'מקלט ציבורי',
         'lv': 'תת־קרקעי' if 'תת' in clean(q.get('PopupInfo')) else '', 'src': 'g'}
    if no and int(no) in ACC:
        p['acc'] = 1
    add(p)
for q in G['86']:
    x, y = P(*q['_p'])
    v = [clean(z) for z in q.values() if isinstance(z, str)]
    a = re.sub(r"\s*(ת\.ד\.|ת\.ד|שכ'|שכונת|שכ' ניסן|ג\. אולגה|בית אליעזר|גבעת אולגה|,?חדרה).*$", '', re.sub(r"^רח' ", '', v[1])) or 'שכונת יצחק'
    n = 'מתנ"ס גבעת אולגה' if 'מתנ' in v[0] else v[0] if v[0].startswith('תיכון') else 'בית ספר ' + v[0]
    p = {'c': 'shelter', 'x': x, 'y': y, 'n': 'מקלט ב' + n, 'a': {'חורשת ברנדס 38242': 'חורשת ברנדייס', 'מ. עזרא 7': 'מבצע עזרא 7', 'רחוב הגבורים 114': 'הגיבורים 114'}.get(a, a) if v[0] != 'מוריה' else 'עולי הגרדום 1', 'hood': hood_at(x, y),
         't': 'מקלט ב' + ('מתנ"ס' if 'מתנ' in v[0] else 'בית ספר') + ', לפי רשימת העירייה', 'src': 'g'}
    if v[0] == 'ארלוזורוב':
        p['acc'] = 1
    add(p)
for q in G['87']:
    x, y = P(*q['_p'])
    add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מחסה תת־קרקעי, ' + clean(q['name']), 'a': clean(q['address']) + (' (' + clean(q['note']) + ')' if clean(q.get('note')) else ''),
         'hood': hood_at(x, y), 'lv': 'תת־קרקעי', 't': 'מחסה תת־קרקעי בחניון או בקניון', 'src': 'g'})

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: gis', gis_n, 'osm', osm_n, 'streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('book', len(book), 'gis gans', len(GIS_GAN), 'closed', gone)
print('gan placed by address', *gan_geo, sep='\n  '); print('gan without place', gan_bad)
print('gis only', *gis_only, sep='\n  ')
print('daycare matches', len(dc_match)); print('address differs', *dc_diff, sep='\n  ')
print('muni only daycare', *muni_only, sep='\n  ')
print('daycare rec', sum(1 for p in pts if p.get('rec')), 'approx', dc_approx, 'noLoc', no_loc_dc)
print('aft', sum(1 for p in pts if p.get('aft')), 'unused', sorted(AFT - {gname(b['n']) for b in book}))
print('tipa', [(p['n'], p.get('oc')) for p in pts if p['c'] == 'tipa'])
print('play', gis_play, osm_play, 'gardens', gis_gardens, osm_gardens, [(p['n'], p['src']) for p in pts if p['c'] == 'garden'])
print('comm', [(p['n'], p['src']) for p in pts if p['c'] == 'comm'])
print('no hood', sum(1 for p in pts if not p.get('hood')))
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
