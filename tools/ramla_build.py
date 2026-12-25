"""Build the Ramla data and walk blocks from raw sources.
Usage: python3 tools/ramla_build.py RAW_DIR OUT_DIR   (needs pyproj)
Sources, collected on 25.12.2026. The municipal GIS (ramle.gis-net.co.il) asks for a user name and password and was not used.
- ganim.tsv: name|address|area|stage|stream|special type. The regular kindergartens are the list in the municipal
  registration booklet for תשפ"ז (pages 28-30), the special education ones are the list at www.ramle.org.il (תשפ"ה).
- inst.json: Education Ministry institutions (data.gov.il, mosdot_edu, code 8500): codes, streams, ITM points. Kindergartens
  that are only there (mostly recognised, not official) are added from it. Names of principals are not in the file.
- shelters.tsv: number|address|above ground|use, the municipal list at www.ramle.org.il/165/.
- govmap.json: GovMap address search (1,750 queries, read with Playwright): id -> text, kind, lat, lon.
- bnd.json, hw.json, gr.json, poi.json, adr.json: Overpass: boundary relation 1381458, bbox 31.895,34.825,31.960,34.905.
- meonot_all.json (Education Ministry daycares; Ramla is code 85001) and tipot_all.json (Health Ministry stations).
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib
from pyproj import Transformer

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 31.9275, 34.8650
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


# ---------- boundary: OpenStreetMap ----------
segs = [[(p['lat'], p['lon']) for p in m['geometry']] for m in ov('bnd.json')[0]['members'] if m['role'] == 'outer']
ring = segs.pop(0)
while segs:
    for i, g in enumerate(segs):
        if g[0] == ring[-1] or g[-1] == ring[-1]:
            ring += (g if g[0] == ring[-1] else g[::-1])[1:]
            segs.pop(i)
            break
    else:
        raise SystemExit('boundary is not closed')
assert ring[0] == ring[-1]
RING = [Pf(*p) for p in ring[:-1]]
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
for e in POI_EL:
    t = e.get('tags') or {}
    if t.get('place') in ('neighbourhood', 'suburb', 'quarter') and t.get('name'):
        x, y = ctr(e)
        if inside(x, y) and all(math.dist((x, y), q[1:]) >= 160 for q in hoods):
            hoods.append([clean(t.get('name:he') or t['name']), x, y])
GM = list(json.load(open(os.path.join(RAW, 'govmap.json'), encoding='utf-8')).values())
for v in GM:
    v['n'] = re.sub(r'\s*רמלה\s*$', '', clean(v['t']))
    if v['k'] == 'neighborhood':
        x, y = P(v['lat'], v['lon'])
        if inside(x, y) and all(math.dist((x, y), q[1:]) >= 250 and q[0] != v['n'] for q in hoods):
            hoods.append([v['n'], x, y])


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


# ---------- address index: GovMap house numbers, OpenStreetMap for the rest ----------
def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


# GovMap returns many streets under two or three spellings, often with the family name first. One spelling is kept.
SAME = """יוסי בנאי=בנאי יוסי|הרב אברהם הלל=אברהם=הלל אברהם|דודו דותן=דותן דודו|ציפור גן עדן=צפור גן עדן|הגלעד=גלעד
א.ס. לוי=לוי סלע אליהו=סלע לוי אליהו=לוי אליהו סלם|אבנר חזקיהו=חזקיהו אבנר|אריה בן אליעזר=בן אליעזר אריה
אהרון בן יוסף=בן-יוסף אהרון=בן יוסף אהרון|אבא אחימאיר=אחימאיר אבא|עוזי חיטמן=חיטמן עוזי|גיורא יוספטל=יוספטל=יוספטל גיורא
ישראל פרנקל=פרנקל ישראל|אפרים קישון=אפרים הקישון=קישון=קישון אפרים|בן צבי=בן צבי יצחק=בן-צבי יצחק=יצחק בן צבי
צה"ל=צבא ההגנה לישראל|הרב אפריאט=הרב שמעון יצחק אפריאט|הרמב"ם=הרב משה בן מימון
הרמ"א=הרב משה בן ישראל איסרלישׂ=הרבי משה בן ישראל איסרלישׂ=רב משה בן ישראל איסרלישׂ|שלום עליכם=השלום עליכם
יאיר שטרן=שטרן יאיר|דוד בן גוריון=בן גוריון=דוד בן-גוריון=בן גוריון ד.=בן-גוריון ד.=בן גוריון דוד=בן-גוריון דוד
ציון אשר=ציון|אליהו גולומב=גולומב אליהו=גולומב|יהודה שטיין=שטיין יהודה|הגפן=גפן|אבוחצירא=אבו חצירה=אבוחצירה ישראל
שלמה בן יוסף=בן יוסף שלמה|ברנר=ברנר יוסף חיים|בני אמדורסקי=אמדורסקי בני|האשל=אשל|האורן=אורן|חיים בן עטר=בן עטר חיים
דני מס=מס דני|החבצלת=חבצלת|מנשה צלח=צלח מנשה|עובדיה סומך=סומך עובדיה=סומך|שושנה דמארי=דמארי שושנה|חנוך לוין=לוין חנוך
מיכה רייסר=רייסר מיכה|שדרות ויצמן=וייצמן|הכרמל=כרמל|משה חיים שפירא=שפירא משה חיים=שפירא=שפירא משה
א.ד. גורדון=א.ד גורדון=גורדון א''ד=גורדון א ד=גורדון|אברהם טוינה=טוינה אברהם|הורדים=ורדים|חיים לנדאו=לנדאו חיים
שמחה הולצברג=הולצברג שמחה|יצחק שדה=שדה יצחק|מאיר אריאל=מאיר|שמשון הגיבור=שמשון הגבור|אל נור=א-נור|יוסי ידין=ידין יוסי
חיים בר לב=ברלב חיים|יונה וולך=וולך יונה|ישראל פוליאקוב=פוליאקוב ישראל|אמיל חביבי=חביבי אמיל|הרב מימון=הרב מיימון
השלום=שלום|התמר=תמר|דליה רביקוביץ=רביקוביץ דליה|אהוד מנור=מנור אהוד|אלי כהן=אלי הכהן=כהן|ניסים אלוני=אלוני ניסים
גרשון ש"ץ=ש"ץ גרשון|דוד אלעזר=אלעזר דוד|שפיק עדס=עדס שפיק|משה צדקה=צדקה משה|אהרון בוגנים=בוגנים אהרון|ד"ר סאלק=ד-ר סאלק
אברהם שפירא=שפירא אברהם|הדקל=דקל|אריה קרמר=קרמר אריה|האתרוג=אתרוג|הרב אריה לוין=הרב לוין אריה|יאנוש קורצ'אק=קורצ'אק
רש"י=רבי שלמה בן יצחק|נעמי שמר=שמר נעמי|דוד רזיאל=רזיאל=רזיאל דוד|אליהו הנביא=הנביא אליהו=נביא אליהו|משה דיין=דיין משה
מאיר בינט=בינט מאיר|דב הוז=הוז דב|יהודה הלוי=הלוי יהודה|יחזקאל וכיל=וכיל יחזקאל|שמואל תמיר=תמיר שמואל|סשה ארגוב=ארגוב סשה
אריק לביא=לביא אריק|גיבורי ישראל=גבורי ישראל|הח'ליפה סולימאן=הח'ליפה סלימאן|הרב פרנקל=פרנקל|חנה סנש=סנש חנה|משה שמש=שמש משה
יעקב דדון=דדון יעקב|הרב שלום עופרי=הרב עופרי שלום|מרדכי סעדיה=סעדיה מרדכי|הארון אלרשיד=הארון א-רשיד
הרב יחזקאל פתיה=הרב פתיה יחזקאל=פתיה יחזקאל|עפרה חזה=חזה עפרה|ברכה פולד=פולד ברכה|הרב ששון ישראל=ששון ישראל|גטו ורשה=הגטו ורשה
שלום איפרגן=איפרגן שלום=השלום איפרגן|נתן אלבז=אלבז נתן|אל זהרא=א-זהרא|אל זוהור=א-זוהור|אל סולטאן=א-סולטאן|אל בוסתן=אל הבוסתן=הבוסתן
בטה עזרא=עזרה בטה|יחזקאל לוי=לוי יחזקאל|הרב מרדכי שרעבי=הרב שרעבי מרדכי|התקווה=התקוה|נווה הדרים=נוה הדרים|מגן השלום=מגן שלום
אחד במאי=1 במאי|אחד העם=1 העם|טטראשווילי יצחק=חכם טטרואשווילי יצחק|אבא אחימאיר=אבא אחמיאיר|הרי הגולן=הרי גולן|הר הגלבוע=הר גלבוע
הר החרמון=הר חרמון|א.ס. לוי=א ס לוי|הרב חיים שפירא=א. שפירא|הרמ"א=רבי משה בן ישראל איסרלישׂ|הרמב"ם=רב משה בן מימון"""
GV_FIX = {b: g.split('=')[0] for g in re.split(r'[|\n]', SAME) for b in g.split('=')[1:]}
CODES = re.compile(r"^(רח'? |ש |שכ |שד |תיז$|תכ''ב$|תכ\"ב$|רחוב תכ|רמלה$|כיכר |ה 9$|העלייה 2$|עוקף רמלה$|סיקסק$)")   # street codes and neighbourhood stubs
def wnorm(w):
    w = w.replace('"', '').replace("'", '')
    if len(w) > 3 and w[0] == 'ה':
        w = w[1:]
    return w


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'שדרת', 'סמטת', 'סמ', 'סימטת', 'ד"ר', 'הרב', 'רב', 'יצחק'}


def key(s):
    s = re.sub(r'\([^)]*\)', ' ', s)
    ws = [w for w in re.split(r'[\s\-]+', clean(s).replace('״', '"').replace('׳', "'")) if w]
    ws = [w for w in ws if w.replace("'", '') not in STOP]
    return ' '.join(sorted(wnorm(w) for w in ws)) or s


addr = collections.defaultdict(dict)
streets = {}
for v in GM:
    if v['k'] not in ('address', 'street'):
        continue
    t = v['n']
    x, y = P(v['lat'], v['lon'])
    if CODES.search(t) or not inside(x, y) and dist_to_boundary(x, y) > 60:
        continue
    m = re.match(r'^(.*?)\s+(\d+)\s*([א-ת]?)$', t)
    if v['k'] == 'address' and m:
        st = GV_FIX.get(m.group(1), m.group(1))
        addr[st].setdefault(m.group(2) + m.group(3), (x, y))
    elif v['k'] == 'street':
        streets.setdefault(GV_FIX.get(t, t), [x, y])
OSM_ADDR = {}
for e in ov('adr.json'):
    t = e.get('tags') or {}
    st, hn = clean(t.get('addr:street')), clean(t.get('addr:housenumber'))
    c = e.get('center') or ({'lat': e['lat'], 'lon': e['lon']} if 'lat' in e else None)
    hn = hn.split('-')[0]
    if not st or not hn or not c or not re.fullmatch(r'\d+[א-ת]?', hn):
        continue
    st = GV_FIX.get(st, st)
    x, y = P(c['lat'], c['lon'])
    if st not in addr and inside(x, y):
        OSM_ADDR.setdefault(st, {}).setdefault(hn, (x, y))
GKEY = {key(k): k for k in addr}
for st, v in OSM_ADDR.items():   # another spelling of a GovMap street only adds numbers to it
    t = GKEY.get(key(st), st)
    for h, q in v.items():
        addr[t].setdefault(h, q)
addr['מוטה גור'] = addr['מרדכי גור']   # the municipality uses the short name
for e in O['hw']:
    nm = clean(e['tg'].get('name:he') or e['tg'].get('name'))
    nm = GV_FIX.get(nm, nm)
    if not nm or not re.search('[א-ת]', nm) or CODES.search(nm) or nm in addr or nm in streets or len(e['g']) < 2:
        continue
    q = [Pf(a, b) for a, b in e['g']]
    x, y = q[len(q) // 2]
    if inside(x, y):
        streets[nm] = [round(x), round(y)]
addr = {k: v for k, v in addr.items() if v}
addr_out = {st: [[h, x, y] for h, (x, y) in sorted(v.items(), key=lambda kv: numkey(kv[0]))] for st, v in addr.items()}
streets = {k: v for k, v in streets.items() if k not in addr_out}

# two neighbourhoods without street names in any source, so that their residents can still choose a place
for h in hoods:
    for n in {"ג'ואריש": ("ג'ואריש", "ג'וואריש"), 'גן חק"ל': ('גן חק"ל', 'גן חקל')}.get(h[0], ()):
        streets[n] = h[1:]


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
    st = {'אברהם הלל': 'הרב אברהם הלל', 'מוטה גור': 'מרדכי גור', 'סשא ארגוב': 'סשה ארגוב', 'עופרה חזה': 'עפרה חזה',
          'ביאליק חיים נחמן': 'ביאליק', 'שד הרצל': 'שדרות הרצל'}.get(st, GV_FIX.get(st, st))
    s2 = st if st in addr or st in streets else best_street(st)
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


LIBRARY = []

# ---------- points ----------
pts = []


def add(p):
    x, y = p['x'], p['y']
    if not p.get('noLoc') and not p.get('out') and not inside(x, y):
        if p['c'] not in ('play', 'garden'):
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


# kindergartens: the municipal lists. Placed by address; the Education Ministry point (matched by name) is used when the
# house number is not in the index, and a GovMap point of the same name in Jawarish and Gan Hakal, where there are no streets.
TO84 = Transformer.from_crs(2039, 4326, always_xy=True)
nk = lambda n: re.sub(r"[^א-ת0-9]", '', re.sub(r'\(.*?\)', '', n.replace('לימן', '')))
REG = {}
for r in json.load(open(os.path.join(RAW, 'inst.json'), encoding='utf-8')):
    if r['TEUR_TAT_SUG_MISGERET'] in ('גן ילדים', 'מעון יום') and r['X']:
        lon, lat = TO84.transform(r['X'], r['Y'])
        r['xy'] = P(lat, lon)
        r['hq'] = 'מספר בית' in r['TEUR_STATUS_GEOCODE']
        REG[str(r['SEMEL_MOSAD'])] = r
RG = [r for r in REG.values() if r['TEUR_TAT_SUG_MISGERET'] == 'גן ילדים']
ALIAS = {'הדרור': 'דרור', 'התאנה': 'תאנה', 'אלאמל': 'אל עמל', 'אופק': 'אופק טרום', "רג'ואן": 'רגואן', 'חנלה ושמלת השבת': 'חנהלה ושמלת השבת',
         'דודי שמחה': 'דודי שמחה חבד', 'תזמורת': 'תזמורות תקשורתי', 'לחן': 'לחן תקשורתי', 'עוגן': 'העוגן ממד טרום', 'הגפן': 'הגפן'}
AREA_PT = {q[0]: q[1:] for q in hoods}
used, gan_how, reg_far = set(), collections.Counter(), []
for line in open(os.path.join(RAW, 'ganim.tsv'), encoding='utf-8'):
    line = line.rstrip('\n')
    if not line or line.startswith('#'):
        continue
    n, a, area, stage, stream, sp = line.split('|')
    arab = 'ערבי' in stream
    want = nk(ALIAS.get(n, n))
    c = [r for r in RG if nk(r['SHEM_MOSAD']) == want and (r['TEUR_SUG_CHINUCH'] == 'מיוחד') == bool(sp) and r['SEMEL_MOSAD'] not in used]
    if not sp:
        c = [r for r in c if (r['TEUR_MIGZAR'] == 'ערבי') == arab]
    r = c[0] if len(c) == 1 else None
    if n == 'דלת קסמים' and 'לסקוב' in a:
        r = None   # two kindergartens with this name on the municipal list, one in the registry
    hood = a.startswith('שכונת')
    g = None if hood else geocode(a)
    if g and not g[2]:
        x, y, apx, how = g[0], g[1], None, 'address'
        if r and r['hq'] and math.dist((x, y), r['xy']) > 250:
            reg_far.append((n, a, r['SHEM_MOSAD'], round(math.dist((x, y), r['xy']))))
    else:
        gp = [P(v['lat'], v['lon']) for v in GM if v['n'] in ('גן ילדים ' + n, 'גן ילדים - ' + n)]
        if hood:
            gp = [q for q in gp if r and math.dist(q, r['xy']) < 700]
            gp = [] if len({*gp}) != 1 else gp
            if not r:   # not in the registry: the only GovMap point of that name near the neighbourhood
                gp = [P(v['lat'], v['lon']) for v in GM if v['n'] in ('גן ילדים ' + n, 'גן ילדים - ' + n)]
                gp = [q for q in gp if a.endswith("ג'וואריש") and math.dist(q, AREA_PT["ג'ואריש"]) < 700]
        else:
            gp = []
        if gp:
            x, y, apx, how = *gp[0], None, 'govmap'
        elif r and (r['hq'] or not g):
            x, y, apx, how = *r['xy'], (None if r['hq'] and not hood else 3), 'registry'
        elif g:
            x, y, apx, how = g[0], g[1], g[2], 'street'
        else:
            print('GAN WITHOUT A POINT', n, a)
            continue
    gan_how[how, apx] += 1
    x, y = spread(x, y)
    if r:
        used.add(r['SEMEL_MOSAD'])
    meg = 'חינוך מיוחד, ' + stream + '. ' + sp if sp else stream
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + re.sub('^גן ', '', n), 'a': a, 'meg': meg, 'age': {'חובה': '4,5', 'טרום': '3,4'}.get(stage, ''),
         'num': str(r['SEMEL_MOSAD']) if r else '', 'src': 'g', 'sp': 1 if sp else None, 'approx': apx})


def near_addr(x, y):
    b = min((math.dist((x, y), q), st, h) for st, v in addr.items() for h, q in v.items())
    return b[1] + ' ' + b[2] if b[0] <= 15 else ''


STREAM = {('יהודי', 'ממלכתי'): 'ממלכתי', ('יהודי', 'ממלכתי דתי'): 'ממלכתי דתי', ('יהודי', 'חרדי'): 'חרדי', ('ערבי', 'ממלכתי'): 'ממלכתי ערבי'}
RNAME = {'נזירות סנט גוזף - גן': "סנט ג'וזף", 'אורתודקסי רמלה': 'האורתודוקסי', 'אורתודוקסי': 'האורתודוקסי', 'גן אורתודוקסי 02': 'האורתודוקסי',
         'אגוי רמלה': 'אגוי', 'אור אמת רמלה': 'אור אמת', 'אור האמת רמלה': 'אור האמת', 'רמלה 02': 'רמלה 02', 'גן ילדים 1 טרה סנטה': 'טרה סנטה 1',
         'גן ילדים 2 טרה סנטה': 'טרה סנטה 2'}
reg_only = []
for r in RG:
    if r['SEMEL_MOSAD'] in used:
        continue
    n = clean(r['SHEM_MOSAD'])
    n = RNAME.get(n, re.sub(r'^\d+ ?- ?', '', n).replace('_', ' '))
    x, y = r['xy']
    if r['TEUR_MIGZAR'] == 'ערבי':
        n = n.replace('אלהודא', 'אלהודא')
    recog = r['TEUR_MAMAD'] != 'רשמי'
    spc = r['TEUR_SUG_CHINUCH'] == 'מיוחד'
    st = STREAM[r['TEUR_MIGZAR'], r['TEUR_PIKOH1']]
    if recog and r['TEUR_MIGZAR'] == 'ערבי':
        st = 'חברה ערבית'
    a = near_addr(x, y) if r['hq'] else ''
    x, y = spread(x, y)
    reg_only.append((n, r['SEMEL_MOSAD'], st, recog, spc, a))
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + n, 'a': a, 'meg': ('חינוך מיוחד, ' if spc else '') + st + ('. מוכר שאינו רשמי' if recog and not spc else ''),
         'num': str(r['SEMEL_MOSAD']), 'src': 'e2', 'sp': 1 if spc else None, 'approx': None if r['hq'] else 3})

# daycares: Education Ministry (code 85001), placed by address; the ministry registry point is used when the number is missing
M = json.load(open(os.path.join(RAW, 'meonot_all.json'), encoding='utf-8'))
M = M['list'] if isinstance(M, dict) else M
M = [m for m in M if m.get('codE_YISHUV_MISGERET') == 85001]
DN = {'58404': 'מעון אמונה', '57232': 'מעון שערי ציון', '79491': 'מעון כוכבים', '57349': 'מעון רקפת', '74948': 'מעון אלהודא',
      '50377': 'דובדבן, בן גוריון', '50229': 'דובדבן, וילנא', '50385': 'דובדבן, קריית האמנים', '59626': 'תדהר, גיבורי ישראל',
      '59642': 'חצב, בית פרידה', '99234': 'מעון אלהודא, גן חק"ל', '85126': 'צעד ראשון, חינוך וטיפול רגשי'}
no_loc_dc, dc_approx, dc_far = [], [], []
for m in M:
    sem = str(m['semeL_MISGERET_IRGUNIT'])
    st = clean(m['rechoV_MISGERET']); hn = str(m['mispaR_BAIT'] or '').strip()
    if hn in ('0', 'None'):
        hn = ''
    st = {'גן חקל': 'שכונת גן חק"ל', 'שד הרצל': 'שדרות הרצל'}.get(st, GV_FIX.get(st, st))
    a = (st + ' ' + hn).strip()
    g = None if st.startswith('שכונת') else geocode(a)
    r = REG.get(sem)
    if r and (not g or g[2]) and r['hq']:
        g = r['xy'] + (0, 'registry')
    elif r and r['hq'] and math.dist(g[:2], r['xy']) > 250:
        dc_far.append((m['sheM_MISGERET_IRGUNIT'], a, round(math.dist(g[:2], r['xy']))))
    if not g and r:
        g = r['xy'] + (3, 'registry street')
    if not g and 'גן חק' in a:
        g = tuple(GH) + (3, 'neighbourhood') if (GH := AREA_PT.get('גן חק"ל')) else None
    ph = ''
    if m.get('telephonE_MAON'):
        ph = phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON']))
    nm = DN.get(sem) or re.sub(r'\s+', ' ', clean(m['sheM_MISGERET_IRGUNIT']).strip(' -"').replace('- ', ', '))
    p = {'c': 'daycare', 'n': nm, 'a': a, 'st': clean(m['teuR_STATUS_RISHUY']), 'ph': ph, 'own': clean(m['sheM_BAALUT']),
         'sem': sem, 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e'}
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if m.get('teuR_SHLAV_TIPUL') and 'צו הפסקה' in m['teuR_SHLAV_TIPUL']:
        p['warn'] = 1
    if g:
        p['x'], p['y'] = spread(g[0], g[1])
        if g[2]:
            p['approx'] = g[2]; dc_approx.append((p['n'], a, g[2], g[3]))
    else:
        p['x'], p['y'], p['noLoc'] = 0, 0, 1
        no_loc_dc.append((p['n'], a))
    add(p)

# tipat halav: Health Ministry. Stations of nearby towns, up to 1.5 km, are shown too (out:1, oc)
DAYS = 'אבגדהוש'
T = json.load(open(os.path.join(RAW, 'tipot_all.json'), encoding='utf-8'))
T = T if isinstance(T, list) else next(v for v in T.values() if isinstance(v, list))
for t in T:
    if not t.get('yCordinate') or not t.get('xCordinate') or t.get('close'):
        continue
    x, y = P(t['yCordinate'], t['xCordinate'])
    if 'ואריש' in t['stationName']:   # the ministry's point is in the city centre; GovMap has the station in the neighbourhood
        x, y = P(31.923507, 34.846203)
    cn = clean(t['cityName'])
    ins = inside(x, y)
    if not ins and dist_to_boundary(x, y) > 1500:
        continue
    hrs = []
    for o in t.get('openingTimes') or []:
        iv = ', '.join(w['intervalOfTime'] for w in o.get('workingHours') or [] if w.get('intervalOfTime'))
        if iv and 1 <= o['dayNumber'] <= 7:
            hrs.append(DAYS[o['dayNumber'] - 1] + ' ' + iv)
    sn = clean(t['streetName']).strip(' ,')
    ad = (GV_FIX.get(sn, sn) + ' ' + clean(str(t.get('buildingNum') or ''))).strip()
    if clean(t.get('addressComments')):
        ad += ', ' + clean(t['addressComments'])
    ad = "שכונת ג'וואריש" if 'ואריש' in ad or 'ואריש' in t['stationName'] else ad.replace('8, חללי מינכן 8', 'חללי מינכן 8').strip(' ,')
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
    k = t.get('leisure') if t.get('leisure') in ('playground', 'park', 'garden') else t.get('amenity')
    POI.append({'k': k, 'n': clean(t.get('name:he') or t.get('name')), 'xy': xy})

play_pts = []
for e in POI:
    if e['k'] != 'playground':
        continue
    x, y = e['xy']
    if any(math.dist((x, y), q) < 40 for q in play_pts):
        continue
    nm = e['n'] if re.search('[\u0590-\u05ff]', e['n']) else ''
    if add({'c': 'play', 'x': x, 'y': y, 'n': nm or 'גן שעשועים', 'src': 'o'}):
        play_pts.append((x, y))
for v in GM:   # playgrounds that only GovMap has
    if v['n'] != 'מגרש משחקים':
        continue
    x, y = P(v['lat'], v['lon'])
    if any(math.dist((x, y), q) < 60 for q in play_pts):
        continue
    if add({'c': 'play', 'x': x, 'y': y, 'n': 'גן שעשועים', 'src': 'v'}):
        play_pts.append((x, y))

# gardens: OpenStreetMap parks and dog parks, then the GovMap parks that OpenStreetMap does not have
g_pts = []
raw_g = [(t, ctr(e)) for e in POI_EL for t in [e.get('tags') or {}] if t.get('leisure') in ('park', 'garden', 'dog_park') and ctr(e)]
for t, (x, y) in sorted(raw_g, key=lambda q: not q[0].get('name')):
    nm = clean(t.get('name:he') or t.get('name'))
    if t['leisure'] == 'garden' and not nm or any(math.dist((x, y), q) < 25 for q in g_pts):
        continue
    dog = t['leisure'] == 'dog_park'
    nm = nm if re.search('[א-ת]', nm) and nm != 'גן שעשועים' else 'גינת כלבים' if dog else 'גינה ציבורית'
    if add({'c': 'garden', 'x': x, 'y': y, 'n': nm, 't': 'גינת כלבים' if dog else 'פארק' if nm.startswith('פארק') else 'גינה ציבורית', 'src': 'o'}):
        g_pts.append((x, y))
for v in sorted(GM, key=lambda v: v['n']):
    if v['k'] == 'neighborhood' or not re.match(r'פארק ציבורי|גן ציבורי', v['n']):
        continue
    x, y = P(v['lat'], v['lon'])
    nm = re.sub(r'^פארק ציבורי (?=.)', 'פארק ', v['n']) if v['n'] not in ('פארק ציבורי', 'גן ציבורי', 'גן ציבורי שכונתי') else 'גינה ציבורית'
    near = [p for p in pts if p['c'] == 'garden' and math.dist((x, y), (p['x'], p['y'])) < 70]
    if near:
        q = min(near, key=lambda p: math.dist((x, y), (p['x'], p['y'])))
        if nm != 'גינה ציבורית' and q['n'] == 'גינה ציבורית':
            q['n'] = nm; q['t'] = 'פארק'
        continue
    add({'c': 'garden', 'x': x, 'y': y, 'n': nm, 't': 'פארק' if nm.startswith('פארק') else 'גינה ציבורית', 'src': 'v'})

# community: the municipal and community centre sites (25.12.2026); the point is GovMap's when it has the place
for n, a, ph, t, h, ll in [
        ('מתנ"ס היכל התרבות', 'שדרות ויצמן 9', '08-9232542', 'מתנ"ס, עם בריאוקיד, בית קפה להורים ולילדים', 'א׳-ה׳ 08:30-14:00, 15:30-19:00', (31.9286114, 34.8655137)),
        ('אשכול הפיס', 'הזית 6', '08-9202003', 'מרכז קהילתי', '', None),
        ("מתנ\"ס ג'רסי", 'משה שרת 7', '08-9295617', 'מתנ"ס', '', (31.934171, 34.854784)),
        ("מתנ\"ס טבג'ה", 'וילנא 5א', '08-9201962', 'מתנ"ס', '', (31.93278, 34.861219)),
        ('מתנ"ס נאות בגין (אופק)', 'יאיר שטרן 33', '08-9209830', 'מתנ"ס', '', (31.93626, 34.877938)),
        ('מתנ"ס קריית האומנים', 'עוזי חיטמן 31', '08-6709015', 'מתנ"ס', '', (31.917814, 34.868837)),
        ('מרכז קהילתי קלור', '', '', 'מרכז קהילתי', '', (31.922398, 34.85231)),
        ('המרכז לגיל הרך ע"ש אהרן בר', 'א.ס. לוי 13', '08-9201526', 'יחידה להתפתחות הילד, מלידה עד גיל 9',
         'א׳-ד׳ 08:00-13:00, 16:00-18:00 | ה׳ 08:00-16:00 | ו׳ 08:00-12:00', None)] + LIBRARY:
    p = {'c': 'comm', 'n': n, 'a': a, 'ph': ph, 't': t, 'h': h, 'src': 'g' if a or ph else 'v'}
    if ll:
        p['x'], p['y'] = P(*ll)
        g = geocode(a) if a else None
        if g and not g[2] and math.dist(g[:2], (p['x'], p['y'])) > 120:
            print('comm: address and point differ', n, round(math.dist(g[:2], (p['x'], p['y']))))
    elif a:
        g = geocode(a)
        p['x'], p['y'], p['approx'] = g[0], g[1], g[2]
        p['approx'] = p['approx'] or None
    else:
        p['x'], p['y'], p['noLoc'] = 0, 0, 1
    add(p)

# shelters: the municipal list. The point is GovMap's when it is close to the address, otherwise the address
SHG = collections.defaultdict(list)
for v in GM:
    m = re.search(r"מקלט (?:מספר |ציבורי |מסי |מס'? )?(\d+)$", v['n'])
    if m:
        SHG[m.group(1)].append(P(v['lat'], v['lon']))
sh_n, sh_none, sh_how = 0, [], collections.Counter()
for line in open(os.path.join(RAW, 'shelters.tsv'), encoding='utf-8'):
    line = line.rstrip('\n')
    if not line or line.startswith('#'):
        continue
    num, a, up, use = line.split('|')
    g = geocode(a.replace('רש"י, ', '')); gp = SHG.get(num)
    if gp:
        d = math.dist(gp[0], g[:2]) if g else 0
        if g and not g[2] and d > 200:
            print('shelter: GovMap point far from the address, address used', num, a, round(d))
            x, y, apx = g[0], g[1], None
        else:
            x, y, apx = *gp[0], None
    elif g:
        x, y, apx = g[0], g[1], g[2] or None
    else:
        sh_none.append((num, a)); x, y, apx = 0, 0, None
    sh_how['govmap' if gp else 'address', apx] += 1
    p = {'c': 'shelter', 'x': x, 'y': y, 'n': 'מקלט ' + num, 'a': a, 'lv': 'מעל הקרקע' if up else 'תת קרקעי',
         't': 'מקלט ציבורי' + (' דו־תכליתי' if use == 'ד' else '') + (', נגיש' if num in ('23', '24', '175', '131') else ''), 'src': 'g', 'approx': apx}
    if not x and not y:
        p['noLoc'] = 1
    sh_n += bool(add(p))

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('gans', sum(1 for p in pts if p['c'] == 'gan'), dict(gan_how), 'registry far from address', reg_far)
print('registry only', len(reg_only), reg_only)
print('daycares far', dc_far)
print('daycare rec', sum(1 for p in pts if p.get('rec')), 'approx', dc_approx, 'noLoc', no_loc_dc)
print('tipa', [(p['n'], p.get('oc')) for p in pts if p['c'] == 'tipa'])
print('comm', [(p['n'], p['src']) for p in pts if p['c'] == 'comm'])
print('shelters', sh_n, dict(sh_how), 'not located', sh_none, [(p['n'], p.get('approx')) for p in pts if p['c'] == 'shelter' and p.get('approx')])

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

# OpenStreetMap street names that are another spelling of a street in the address index are dropped
AK = {key(k) for k in addr_out}
drop = [k for k in streets if key(k) in AK or difflib.get_close_matches(key(k), list(AK), n=1, cutoff=0.86)]
print('street spellings dropped:', drop)
streets = {k: v for k, v in streets.items() if k not in drop}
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
