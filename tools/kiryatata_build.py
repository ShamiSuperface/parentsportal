"""Build the Kiryat Ata data and walk blocks from raw sources.
Usage: python3 tools/kiryatata_build.py RAW_DIR OUT_DIR   (needs pyproj)
Sources, collected on 31.12.2026:
- site.txt: the business and places directory of the municipal website (www.kiryat-ata.org.il, blocked from the cloud, read in
  a browser): 93 kindergartens (stage, address, phone) and 78 playgrounds, gardens and dog parks. Its coordinates are mostly a
  default or a street centre, so places are put by address. ACC below: points of the municipal "accessible sites" list, 2024.
- shelters.tsv: municipal shelter list matched to the municipal shelter map.
- reg.json: Education Ministry registry (data.gov.il, code 6800): stream, special education, codes, recognised kindergartens.
- gm.json: GovMap address search. hw.json, gr.json, adm.json: OpenStreetMap, bbox 32.70,34.92,32.90,35.17. ring.json: city boundary.
- meonot.json (Education Ministry daycares, code 68007), tipot.json (Health Ministry stations), www.matnasata.org.il (community centres).
Names of staff, daycare managers and private owners must not be added. Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib
from pyproj import Transformer

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 32.8060, 35.1100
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


# ---------- boundary: OpenStreetMap relation 1387454, the city and one small detached area ----------
BR = [[Pf(la, lo) for lo, la in r] for r in json.load(open(os.path.join(RAW, 'ring.json'), encoding='utf-8'))]
BR = sorted(([p for i, p in enumerate(r) if i < len(r) - 1 or p != r[0]] for r in BR), key=len, reverse=True)
inside = lambda x, y: any(pip(x, y, r) for r in BR)
bx = [p[0] for p in BR[0]]; by = [p[1] for p in BR[0]]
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


boundary = [enc(dp(r + [r[0]], 1.0)[:-1]) for r in BR]

# ---------- neighbourhoods: OpenStreetMap and GovMap points, labels only ----------
GM = list(json.load(open(os.path.join(RAW, 'gm.json'), encoding='utf-8')).values())
GM = [v for v in GM if clean(v['t']).endswith('קריית אתא')]
for v in GM:
    v['n'] = re.sub(r'(\s*קרית אתא)?\s*קריית אתא\s*$', '', clean(v['t']))
HN = {'גבעת אלונים': 'גבעת אלונים', 'קריית נחום': 'קריית נחום', 'קריית בנימין': 'קריית בנימין', 'בית וגן': 'בית וגן', 'גבעת הרקפות': 'גבעת הרקפות',
      'גבעת טל': 'גבעת טל', 'גבעת רם': 'גבעת רם', 'נווה חן': 'נווה חן'}
hoods = []
for e in ov('adm.json'):
    n = clean((e.get('tags') or {}).get('name:he') or (e.get('tags') or {}).get('name'))
    q = e if 'lat' in e else e.get('center') or (e.get('geometry') and {k: sum(p[k] for p in e['geometry']) / len(e['geometry']) for k in ('lat', 'lon')})
    if n in HN and q and n not in [h[0] for h in hoods] and inside(*P(q['lat'], q['lon'])):
        hoods.append([n, *P(q['lat'], q['lon'])])
for v in GM:
    if v['k'] == 'neighborhood' and v['n'] == 'אברמסקי':
        hoods.append([v['n'], *P(v['lat'], v['lon'])])
hoods.append(['בן גוריון', *P(32.81435, 35.11235)])   # the kindergartens and the club of the neighbourhood, Sde Boker st.
assert len(hoods) == 10, hoods
hood_at = lambda x, y: ''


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


# ---------- address index: GovMap ----------
def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


# one spelling for each street: GovMap, OpenStreetMap, the municipality and the ministries write many of them differently
SAME = """שדרות בורוכוב=בורוכוב=שד בורוכוב|שדרות יוספטל=יוספטל|שדרות הציונות=הציונות=שד הציונות=שד' הציונות|שדרות כצנלסון=כצנלסון=כצנסלון|שדרות המגינים=המגינים|הנרייטה סולד=הנרייטה סאלד
יצחק בן צבי=בן צבי|הרב אלשייך=אלשייך|הרב בר אילן=בר אילן|הרב הרצוג=הרצוג|הרב מיימון=מימון|הרב מינץ=מינץ|הרב עוזיאל=עוזיאל|הרב שלום סלח=שלום סלח=סלח שלום|הרב דוידאשווילי=דוידאשווילי=דוידיאשוילי
בעל שם טוב=בעל שם-טוב=בעש"ט=הבעש"ט|אליעזר בן יהודה=בן יהודה|אנילביץ'=אנילביץ=מרדכי אנילביץ'|אנרי מאטיס=אנרי מטיס=הנרי מטיס|דוד רמז=רמז|דייגו וולסקיז=וולסקיז|הוותיקים=הותיקים|ויצמן=וויצמן
וינגייט=ווינגייט|וינסנט ואן גוך=ואן גוך=וינסנט ון גוך|וסילי קנדינסקי=קנדינסקי|כינרת=כנרת|י"ל פרץ=פרץ=י.ל. פרץ=י.ל פרץ|יוסף שפרינצק=שפרינצק|יחיא צלאח=יחייא צאלח=יחיא צאלח|מורדי הגטאות=מורדי הגיטאות
המלאכה=מלאכה|מארק שאגאל=שאגאל=מרק שאגאל=מארק שאגל|משה הס=הס|משה מרזוק=מרזוק|נתן שפריצר=נתן שפיצר|סמטת ניל"י=ניל"י|סמטת עצמון=עצמון|סמטת אביב=אביב|סמטת יאיר=יאיר|סמטת גלעדי=הגלעדי
פאול קלה=קלה|פבלו פיקאסו=פבלו פיקסו=פיקאסו|פול סזאן=סזאן|פייר אוגוסט רנואר=רנואר|פרנסיסקו גויה=גויה=פרנסיסקו דה גויה|ש"י עגנון=ש.י. עגנון|הראשונים=ראשונים|התעשייה=התעשיה|אדוארד מאנה=מאנה|אוגוסט רודן=רודן
הרב יוסף משאש=יוסף משאש=הרב משאש|עובדיה=עובדי'ה|הכלניות=כלניות|היערה=יערה|המ"ג=מ"ג|טולוז לוטרק=לוטרק|ז'ורז' סרה=סרה|ביכורים=בכורים|אסף שמחוני=שמחוני אסף|המייסדים=המיסדים|צבי הרר=הרר צבי|זלמן שניאור=שניאור זלמן
דוד רזיאל=רזיאל דוד|משה שרת=שרת משה|אברהם דגה=אדגר דגה|שמואל יבניאלי=יבניאלי=יבניא'לי שמואל|הרב קוק=קוק|העבודה=עבודה|קיבוץ גלויות=קבוץ גלויות|הארי השואג=ארי השואג|בית"ר=ביתר|הצנחנים=צנחנים|אלברט איינשטיין=אינשטיין=איינשטיין"""
FIX = {b: g.split('=')[0] for g in re.split(r'[|\n]', SAME) for b in g.split('=')[1:]}
FIX['אדגר דגה'] = 'אדגר דגה'


def wnorm(w):
    w = w.replace('"', '').replace("'", '')
    return w[1:] if len(w) > 3 and w[0] == 'ה' else w


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'הרב', 'דרך', 'משעול', 'כיכר', 'סמטת'}


def key(s):
    ws = [w for w in re.split(r'[\s\-]+', clean(s).replace('״', '"').replace('׳', "'")) if w]
    return ' '.join(sorted(wnorm(w) for w in ws if w.replace("'", '') not in STOP)) or s


addr = collections.defaultdict(dict)
streets = {}
for v in GM:
    if v['k'] != 'address':
        continue
    m = re.match(r'^(.*?)\s+(\d+)\s*([א-ת]?)$', v['n'])
    if not m or not re.search('[א-ת]{2}', m.group(1)):
        continue
    x, y = P(v['lat'], v['lon'])
    if inside(x, y) or dist_to_boundary(x, y) < 400:   # the OpenStreetMap line cuts through built streets in the west
        addr[FIX.get(m.group(1), m.group(1))].setdefault(m.group(2) + m.group(3), (x, y))
# a number far from the rest of its street is a GovMap mistake
OSMW = collections.defaultdict(list)
for e in O['hw']:
    nm = clean(e['tg'].get('name:he') or e['tg'].get('name'))
    if nm:
        OSMW[FIX.get(nm, nm)] += [Pf(a, b) for a, b in e['g']]
for st, v in list(addr.items()):
    if st not in OSMW:
        continue
    far = {h: round(min(math.dist(q, w) for w in OSMW[st])) for h, q in v.items()}
    far = {h: d for h, d in far.items() if d > 200}
    if far:
        print('far from the street:', st, len(v), far)
print('GovMap index', len(addr), sum(map(len, addr.values())))
NOT_ST = {'מטרונית קו כחול', 'כביש חוצה ישראל', 'פארק שעשועים קרית אתא', 'נתיבי המפרץ', 'עוקף קריות', '500'}
AKS = {key(k) for k in addr}
for e in O['hw']:
    nm = clean(e['tg'].get('name:he') or e['tg'].get('name'))
    nm = FIX.get(nm, nm)
    if not nm or nm in NOT_ST or not re.search('[א-ת]', nm) or nm in addr or nm in streets or len(e['g']) < 2 or key(nm) in AKS:
        continue
    q = [Pf(a, b) for a, b in e['g']]
    x, y = q[len(q) // 2]
    if inside(x, y):
        streets[nm] = [round(x), round(y)]
drop = [k for k in streets if difflib.get_close_matches(key(k), list(AKS), n=1, cutoff=0.86)]
print('street spellings dropped:', drop, 'kept:', [k for k in streets if k not in drop])
streets = {k: v for k, v in streets.items() if k not in drop}
addr_out = {st: [[h, x, y] for h, (x, y) in sorted(v.items(), key=lambda kv: numkey(kv[0]))] for st, v in addr.items()}
SK = {key(n): n for n in list(streets) + list(addr_out)}


def split_addr(a):
    a = clean(a).replace('״', '"').replace('׳', "'")
    m = re.match(r'^(.*?)\s*(\d+)\s*([א-ת](?=\s|$|/))?', a)
    if not m or not m.group(1):
        return a, ''
    return m.group(1).strip(' ,'), m.group(2) + (m.group(3) or '')


def geocode(a):
    """(x, y, approx, street) or None. approx 2 = nearby house number, 3 = street midpoint."""
    st, hn = split_addr(a)
    st = FIX.get(st, st)
    s2 = st if st in addr or st in streets else SK.get(key(st))
    if not s2:
        m = difflib.get_close_matches(key(st), list(SK), n=1, cutoff=0.84)
        if m:
            s2 = SK[m[0]]; print('street fuzzy:', st, '->', s2)
    if s2 in addr:
        v = addr[s2]
        b = re.sub('[א-ת]$', '', hn)
        for h in (hn, b, b + 'א'):
            if h and h in v:
                return v[h] + (0, s2)
        nums = [(numkey(h)[0], h) for h in v]
        if hn:
            n = numkey(hn)[0]
            t = min([t for t in nums if t[0] % 2 == n % 2] or nums, key=lambda t: abs(t[0] - n))
            if abs(t[0] - n) > 6:
                t = min(nums, key=lambda t: abs(t[0] - n))
            return v[t[1]] + (2 if abs(t[0] - n) <= 6 else 3, s2)
        cx = sum(q[0] for q in v.values()) / len(v); cy = sum(q[1] for q in v.values()) / len(v)
        return min(v.values(), key=lambda q: math.dist(q, (cx, cy))) + (3, s2)
    if s2:
        return tuple(streets[s2]) + (3, s2)
    return None


# ---------- points ----------
pts = []


def add(p):
    x, y = p['x'], p['y']
    if not p.get('noLoc') and not p.get('out') and not inside(x, y):
        print('outside the line', p['c'], p['n'], round(dist_to_boundary(x, y)))
    if not p.get('noLoc') and not p.get('out') and not inside(x, y) and dist_to_boundary(x, y) > 400:
        if p['c'] not in ('play', 'garden'):
            print('outside, dropped:', p['c'], p['n'], p.get('a'))
        return False
    p['city'] = 'r'
    if not p.get('noLoc'):
        p['hood'] = hood_at(x, y)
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


TO84 = Transformer.from_crs(2039, 4326, always_xy=True)
ITM = lambda x, y: P(*TO84.transform(float(x), float(y))[::-1])
REG = json.load(open(os.path.join(RAW, 'reg.json'), encoding='utf-8'))['result']['records']
REG = [r for r in REG if r['ISV_SHEM_ISHUV'] == 'קרית אתא']


def near_addr(x, y, lim=60):
    """The registry has no addresses: the nearest house number is shown as "near"."""
    d, st, h = min((math.dist((x, y), q), st, h) for st, v in addr.items() for h, q in v.items())
    return f'סמוך ל{st} {h}' if d <= lim and re.match('שדרות|סמטת', st) else f'סמוך לרחוב {st} {h}' if d <= lim else ''


SITE = [[clean(c) for c in l.split('|')] for l in open(os.path.join(RAW, 'site.txt'), encoding='utf-8') if l.count('|') > 6]


def gn(s):
    s = re.sub(r'["\'׳״`]', '', clean(s))
    s = re.sub(r'\s*-?\s*חמד.*$', '', s).replace('-', ' ')
    s = re.sub(r'\s+', ' ', re.sub(r'^גן ', '', s))
    return {'גן ענבל': 'ענבל', 'האומנים א': 'אומנויות א', 'האומנים ב': 'אומנויות ב', 'ציפורן': 'צפורן', 'אלונים': 'גבעת אלונים'}.get(s, s)


# kindergartens: the municipal list, joined by name to the registry (stream, special education, code)
RK = {gn(r['SHEM_MOSAD']) + ('#' if i else ''): r for r in REG if r['TEUR_TAT_SUG_MISGERET'] == 'גן ילדים' for i in [0]}
KA = {'גן ענבל': 'קלאוזנר, פינת יצחק בן צבי, קריית בנימין', 'הנדיב': 'קלאוזנר 3, פינת לילינבלום, קריית בנימין', 'בנימין': 'קלאוזנר 3, פינת לילינבלום, קריית בנימין', 'רימון': 'קלאוזנר 5, פינת לילינבלום, קריית בנימין',
      'סלעית': 'חטיבה צעירה, גבעת אלונים', 'שלדג': 'חטיבה צעירה, גבעת אלונים', 'שחף': 'חטיבה צעירה, גבעת אלונים', 'אשל': 'חטיבה צעירה, גבעת טל', 'אמירים': 'חטיבה צעירה, גבעת רם',
      'אגוז': 'חטיבה צעירה, גבעת רם', 'אלמוגן': 'האלה, גבעת רם', 'אלה': 'האלה, גבעת רם', 'תל חי': 'הארי השואג', 'זית': "הרצל 32א, מעלה החרמון", 'יונת השלום': 'האסיף 2, נווה חן', 'גפן': 'הרב עוזיאל 32א, גבעת הרקפות'}
STAGE = {'חובה': '5', 'טרום חובה': '3,4'}
used, conf = set(), []
# points checked by hand, where the address has no house number and the registry points of one building disagree
AT = {'סלעית 34': ((32.81376, 35.13703), None), 'וינסנט ואן גוך 56': ((32.80165, 35.13872), None), "ברדיצ'בסקי 33": ((32.81235, 35.10355), 2), 'חטיבה צעירה, גבעת אלונים': ((32.81532, 35.13927), 2),
      'חטיבה צעירה, גבעת רם': ((32.80060, 35.13429), 2)}
for r0 in SITE:
    if r0[0] != 'kindergartens':
        continue
    n, cat, a, ph = r0[2], r0[3], r0[4], r0[7]
    r = RK.get(gn(n))
    if not r:
        print('kindergarten not in the registry:', n, cat, a)
    else:
        used.add(gn(n))
    a = KA.get(n) or re.sub(r',?\s*(קרית אתא|ג\.אלונים)$', '', a)
    a = re.sub(r"(?<=\d) (?=[א-ת]'?$)", '', a.strip()).rstrip("'")
    st, hn = split_addr(a)
    if n not in KA:
        fs = FIX.get(st, st); fs = fs if fs in addr or fs in streets else SK.get(key(fs), fs)
        a = fs + (' ' + hn if hn else '')
    g = geocode(a) if n not in KA or hn else None
    q = ITM(r['X'], r['Y']) if r else None
    d = round(math.dist(q, g[:2])) if q and g else None
    apx = g and g[2]
    xy = g[:2] if g else q
    if q and (not g or g[2] or d < 60):   # the registry point is the building
        xy = q; apx = None if not g or d < 250 else 2
    if a in AT:
        xy, apx = P(*AT[a][0]), AT[a][1]
    elif d is None or d > 150:
        conf.append((n, a, g and g[2], d, r and r['RAMAT_DIYUK_MIKUM']))
    sp = 'מיוחד' in cat or bool(r and r['TEUR_SUG_CHINUCH'] == 'מיוחד')
    dati = 'ממ"ד' in cat
    if r and dati != ('דתי' in r['TEUR_PIKOH1']) and 'מיוחד' not in cat:
        print('stream differs', n, cat, r['TEUR_PIKOH1'])
    if r and ('מיוחד' in cat) != (r['TEUR_SUG_CHINUCH'] == 'מיוחד'):
        print('special education differs', n, cat, r['TEUR_SUG_CHINUCH'])
    stream = r['TEUR_PIKOH1'] if r else 'ממלכתי דתי' if dati else 'ממלכתי'
    ph = re.sub(r'\D', '', ph); ph = phone('04' + ph if len(ph) == 7 else ph)
    if not ph:
        print('no phone', n, r0[7])
    nm = re.sub(r"\s*-\s*חמ\"ד חב\"ד", ' - חב"ד', n)
    nm = {'קנרית': 'קנרית'}.get(nm, nm)
    x, y = spread(*xy)
    add({'c': 'gan', 'x': x, 'y': y, 'n': nm if nm.startswith('גן ') else 'גן ' + nm, 'a': a, 'ph': ph, 'meg': ('חינוך מיוחד, ' if sp else '') + stream,
         'age': None if sp else STAGE.get(cat.replace(' ממ"ד', '')), 'num': r and str(r['SEMEL_MOSAD']), 'src': 'g', 'sp': 1 if sp else None, 'approx': apx or None})
print('address and registry point over 150 m apart:', *conf, sep='\n  ')
RN = {'01 -תלמוד תורה': 'תלמוד תורה 01', '20 -תלמוד תורה': 'תלמוד תורה 20', 'אגוי 08 קרית אתא': 'אגוי 08', 'גן ראשית ק. אתא 1': 'גן ראשית', 'ק.אתא 50': 'קריית אתא 50', 'מרכז גני ילדים': 'מרכז גני ילדים 1',
      'תורה בתפארתה': 'תורה בתפארתה 1', 'תורה בתפארתה"': 'תורה בתפארתה 2', }
SITE_N = {gn(r0[2]) for r0 in SITE if r0[0] == 'kindergartens'}
for r in REG:
    if r['TEUR_TAT_SUG_MISGERET'] != 'גן ילדים' or gn(r['SHEM_MOSAD']) in SITE_N:
        continue
    x, y = ITM(r['X'], r['Y'])
    n = clean(r['SHEM_MOSAD']); n = RN.get(n, n).replace('קרית אתא', 'קריית אתא')
    sp = r['TEUR_SUG_CHINUCH'] == 'מיוחד'
    ok = 'גבוהה' in (r['RAMAT_DIYUK_MIKUM'] or '')
    a = near_addr(x, y) if ok else ''
    x, y = spread(x, y)
    add({'c': 'gan', 'x': x, 'y': y, 'n': n if n.startswith('גן ') else 'גן ' + n if 'תלמוד' not in n and 'מרכז' not in n and 'גני' not in n else n, 'a': a,
         'meg': ('חינוך מיוחד, ' if sp else '') + r['TEUR_PIKOH1'] + ('. מוכר שאינו רשמי' if 'שאיננו' in r['TEUR_MAMAD'] else ''),
         'num': str(r['SEMEL_MOSAD']), 'src': 'e2', 'sp': 1 if sp else None, 'approx': None if ok else 2})
    print('registry only', pts[-1]['n'], a, r['RAMAT_DIYUK_MIKUM'], r['TEUR_MAMAD'])

# daycares: Education Ministry (code 68007), placed by address, else by the ministry registry point
M = [m for m in json.load(open(os.path.join(RAW, 'meonot.json'), encoding='utf-8'))['list'] if m['codE_YISHUV_MISGERET'] == 68007]
RD = {str(r['SEMEL_MOSAD']): ITM(r['X'], r['Y']) for r in REG if r['TEUR_TAT_SUG_MISGERET'] == 'מעון יום'}
print('registry daycares that the supervised list does not have:', sorted(set(RD) - {str(m['semeL_MISGERET_IRGUNIT']) for m in M}))
DN = {'80655': 'פעוטון מיכל', '88948': 'גן הגוזלים', '75689': 'גן אילנה שלום', '74096': 'גן איריס בן הרוש', '52233': 'מעון חנקין', '52357': 'מעון הציונות', '50187': 'מעון גבעת טל, רשת דובדבן',
      '50195': 'מעון גבעת רם, רשת דובדבן', '51268': 'מעון ויצו הרקפות', '50757': 'מעון פשוש, נעמת', '69153': 'מעון שמחה, נאות מרגלית', '75424': 'גן גחליליות', '54684': 'מעון צלילי מיתר'}
for m in sorted(M, key=lambda m: m['semeL_MISGERET_IRGUNIT']):
    sem = str(m['semeL_MISGERET_IRGUNIT'])
    st = clean(m['rechoV_MISGERET'])
    a = (FIX.get(st, st) + ' ' + str(m['mispaR_BAIT'] or '')).strip()
    g = geocode(a); q = RD.get(sem)
    print('daycare', sem, a, g, 'registry point', round(math.dist(q, g[:2])) if q and g else q)
    if q and (not g or g[2]):
        g = q + (None if g and math.dist(q, g[:2]) < 60 else 2, '')
    p = {'c': 'daycare', 'n': DN.get(sem) or clean(m['sheM_MISGERET_IRGUNIT']), 'a': a, 'st': clean(m['teuR_STATUS_RISHUY']),
         'ph': phone(str(m.get('kidomeT_TELEPHONE') or '') + '-' + str(m['telephonE_MAON'])) if m.get('telephonE_MAON') else '', 'own': clean(m['sheM_BAALUT']),
         'sem': sem, 't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e', 'approx': g[2] or None}
    if m.get('semeL_MAON_KLKALA_MEHASAVA'):
        p['rec'] = 1
    if 'צו הפסקה' in (m.get('teuR_SHLAV_TIPUL') or ''):
        p['warn'] = 1
    p['x'], p['y'] = spread(g[0], g[1])
    add(p)

# tipat halav: Health Ministry. Stations of nearby towns, up to 1.5 km, are shown too (out:1, oc)
DAYS = 'אבגדהוש'
T = json.load(open(os.path.join(RAW, 'tipot.json'), encoding='utf-8'))
T = T if isinstance(T, list) else next(v for v in T.values() if isinstance(v, list))
for t in T:
    if not t.get('yCordinate') or not t.get('xCordinate') or t.get('close'):
        continue
    x, y = P(t['yCordinate'], t['xCordinate'])
    if inside(x, y):
        g = geocode(t['streetName'] + ' ' + str(t['buildingNum']))
        print('tipa', t['streetName'], t['buildingNum'], 'point to address', g and round(math.dist((x, y), g[:2])))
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
    ad = (sn + ' ' + clean(str(t.get('buildingNum') or ''))).strip()
    if clean(t.get('addressComments')):
        ad += ', ' + clean(t['addressComments'])
    ad = ad.strip(' ,')
    ad = {'קבוץ גלויות, קבוץ גלויות': 'קיבוץ גלויות'}.get(ad, ad)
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

# playgrounds, gardens and dog parks: the municipal list, by the municipal accessible-sites point, else by address, then OpenStreetMap
ACC = {'גן משחקים יחיא צאלח': (208358, 743681), 'גן משחקים התמרים': (209829, 744695), 'גן משחקים השקדים': (209590, 744844), 'גן משחקים כצנלסון': (210230, 745125), 'גן משחקים שכונת בן גוריון צפון': (210705, 746678),
       'גן משחקים פלמ"ח': (211733, 746135), 'גן משחקים פארק אברהם': (212159, 746131), 'גן משחקים הנרייטה סולד עליון': (211254, 746477), 'גן משחקים דוידיאשוילי': (211204, 745917),
       'גן משחקים פיקאסו': (213394, 745489), 'גן משחקים אלונים': (213304, 746669), 'גן משחקים שמואל ומשה': (208922, 745065), 'גן משחקים שיבת ציון': (209005, 745882), 'גן משחקים נווה חן': (208344, 745546),
       'גן משחקים מורדי הגטאות': (209721, 745500), 'גן משחקים לילינבלום': (209301, 745426), 'גן משחקים תבור': (210950, 745596), 'גן משחקים סוקולוב': (210297, 746201), 'גן משחקים בית וגן': (210034, 744935),
       'גן משחקים אברמסקי': (209820, 746096), 'גן משחקים יצחק שדה': (211937, 746457), 'גן משחקים חנקין/מולר': (210716, 746239), 'גן משחקים וויצמן': (211211, 746928), 'גן משחקים אברהם טביב 2': (211503, 746134),
       'גן משחקים אסף שמחוני': (211285, 746032), 'גן משחקים פארק הספורט': (211667, 746683), 'גן משחקים ארי השואג': (212279, 746467), 'גן משחקים אלמוגן': (212906, 744859), 'גן משחקים צבי הרר 3': (213194, 744864),
       'פארק האמנים בגבעת טל': (213236, 745681), 'גן ציבורי הנרי מטיס': (213529, 745095), 'טיילת דרך מנחם בגין': (211145, 747154)}
OSMG = {e['id']: e for e in ov('gr.json')}


def osm_c(i):
    g = OSMG[i]['geometry']
    return P(sum(p['lat'] for p in g) / len(g), sum(p['lon'] for p in g) / len(g))


# dog parks: the municipal names, at the OpenStreetMap polygon of the same park
DOG = {'גן הציונות': 1557337519, 'פארק הספורט': 1557337517, "פארק ג'קאמוטי": 1557337515, 'טיילת נופית גבעת אלונים': 1583903605, 'גן האורן פינת שחרור כלבים': 1557337520, 'גן לילינבלום פינת שחרור כלבים': 1557337521,
       'גן הרב מינץ - פינת שחרור כלבים': 1557337516}
SKIP = {'גן משחקים כצנלסון': 1}   # the same playground is listed twice
PNM = {'גן משחקים הנרייטה סולד עליון': 'גן שעשועים הנרייטה סולד, עליון', 'גן משחקים הנרייטה סולד תחתון': 'גן שעשועים הנרייטה סולד, תחתון', 'גן משחקים יחיא צאלח': 'גן שעשועים יחיא צלאח', 'גן משחקים וויצמן': 'גן שעשועים ויצמן',
       'גן משחקים ארי השואג': 'גן שעשועים הארי השואג', 'גן משחקים דוידיאשוילי': 'גן שעשועים הרב דוידאשווילי', 'גן משחקים י.ל פרץ': 'גן שעשועים י"ל פרץ', 'גן משחקים שמואל ומשה': 'גן שעשועים שמואל ומשה, גן נעמן',
       'גן משחקים צבר - ברכה פולד': 'גן שעשועים צבר, ברכה פולד'}
AD = {'גן משחקים התמרים': 'התמרים 3'}
play_pts, g_pts, seen_n, no_place = [], [], collections.Counter(), []
for r0 in SITE:
    if r0[0] != 'gardens':
        continue
    n, cat, a, la, lo = r0[2], r0[3], r0[4], r0[5], r0[6]
    k = 'dog' if 'כלבים' in cat else 'play' if cat == 'גני משחקים' else 'garden'
    seen_n[n, k] += 1
    if seen_n[n, k] > 1 or 'מגרש כדורגל' in n:
        print('skipped', n, a); continue
    a = re.sub(r"\s*(,\s*)?(קרית אתא|גבעת הרקפות|גבעת רם|בית וגן)$", '', a).strip()
    a = re.sub(r'^ישדה', 'שדה', a)
    a = {'מכבים': 'המכבים', 'נופית גבעת אלונים': 'טיילת נופית, גבעת אלונים', 'קרירבין לכל אורכו ת אתא': 'יצחק רבין', 'זבולון לכל אורכו': 'זבולון', 'בורוכוב לכל אורכו': 'שדרות בורוכוב', "שד' הציונות 1+11+17": 'שדרות הציונות 11',
         'רחוב נתן שפירצר 1': 'נתן שפריצר 1', 'אלברטו ג\'קמוטי': "אלברטו ג'קומטי", 'מנחם בגין': 'דרך מנחם בגין', 'פארק הרצל': 'הרצל'}.get(a, a)
    st, hn = split_addr(a)
    fs = FIX.get(st, st); fs = fs if fs in addr or fs in streets else SK.get(key(fs), fs)
    if fs in addr or fs in streets:
        a = fs + (' ' + hn if hn else '')
    how, apx = 'address', None
    if k == 'dog':
        xy, how = osm_c(DOG[n]), 'osm'
    elif n in ACC:
        xy, how, apx = ITM(*ACC[n]), 'acc', 2 if n == 'גן משחקים צבי הרר 3' else None
    elif n == 'פארק הרצל':
        xy, how = osm_c(150644667), 'osm'
    else:
        g = geocode(a) if fs in addr or fs in streets else None
        if g and g[2] != 3:
            xy, apx = g[:2], g[2] or None
        elif la != '32.8115853' and la != '0' and inside(*P(float(la), float(lo))):
            xy, how, apx = P(float(la), float(lo)), 'site', 3
        elif g:
            xy, apx = g[:2], 3
        else:
            no_place.append(n); continue
        if k == 'garden' and cat in ('טיילות', 'שדרות'):
            apx = 3
    nm = PNM.get(n) or n.replace('גן משחקים', 'גן שעשועים')
    if k == 'dog':
        nm = 'גינת כלבים, ' + {'גן האורן פינת שחרור כלבים': 'גן האורן', 'גן לילינבלום פינת שחרור כלבים': 'גן לילינבלום', 'גן הרב מינץ - פינת שחרור כלבים': 'גן הרב מינץ', 'גן הציונות': 'גן הציונות', "פארק ג'קאמוטי": "פארק ג'קומטי",
                               'טיילת נופית גבעת אלונים': 'טיילת גבעת אלונים'}.get(n, n)
    nm = {'טיילת שצ"פ ט"ו': 'טיילת האשל', 'גן ציבורי הנרי מטיס': 'גן אנרי מאטיס', 'פארק מארק שאגאל': 'פארק מארק שאגאל', 'טיילת כביש 781/גלעם': 'טיילת כביש 781'}.get(n, nm)
    x, y = spread(*xy)
    print('green', k, how, apx, nm, '|', a, (x, y))
    p = {'c': 'play' if k == 'play' else 'garden', 'x': x, 'y': y, 'n': nm, 'a': a, 'src': 'g', 'approx': apx}
    if k != 'play':
        p['t'] = 'גינת כלבים' if k == 'dog' else {'טיילות': 'טיילת', 'שדרות': 'שדרה', 'פארקים': 'פארק'}.get(cat, 'גינה ציבורית')
    if add(p):
        (play_pts if k == 'play' else g_pts).append((x, y))
for n, a, q in (('גן שעשועים יצחק שדה, פינת הרב הרצוג', 'הרב יוסף משאש', (212291, 746338)),):
    x, y = ITM(*q)
    add({'c': 'play', 'x': x, 'y': y, 'n': n, 'a': a, 'src': 'g'}); play_pts.append((x, y))
for n, t, q in (('גינת כלבים, פארק אברהם', 'גינת כלבים', (212159, 746131)), ('גן עליזה בגין', 'גינה ציבורית', (211243, 746609))):
    x, y = spread(*ITM(*q))
    add({'c': 'garden', 'x': x, 'y': y, 'n': n, 't': t, 'src': 'g'}); g_pts.append((x, y))
print('municipal places without a location, not shown:', no_place)
for e in OSMG.values():
    t = e.get('tags') or {}
    k = t.get('leisure')
    if k not in ('playground', 'park', 'garden', 'dog_park') or not e.get('geometry') or not inside(*osm_c(e['id'])):
        continue
    x, y = osm_c(e['id'])
    nm = clean(t.get('name:he') or t.get('name'))
    if k == 'garden' and not nm:
        continue
    if k == 'playground':
        near = min(math.dist((x, y), q) for q in play_pts)
        if near > 60:
            add({'c': 'play', 'x': x, 'y': y, 'n': 'גן שעשועים', 'src': 'o'}); play_pts.append((x, y)); print('extra playground', near)
    elif not any(math.dist((x, y), q) < 40 for q in g_pts) and k != 'dog_park' and nm != 'גן אברמסקי':
        if add({'c': 'garden', 'x': x, 'y': y, 'n': nm or 'גינה ציבורית', 't': 'גינה ציבורית', 'src': 'o'}):
            g_pts.append((x, y))

# community: www.matnasata.org.il and the municipal website
MW = 'https://www.matnasata.org.il/'
GW = 'https://www.kiryat-ata.org.il/' + 'גיל-רך-ומרכז-מהוט/'
COMM = [
    {'n': 'המתנ"ס העירוני', 'osm': 508013928, 't': 'מתנ"ס', 'a': 'פלמ"ח 11', 'ph': '04-8456712', 'h': 'א׳-ה׳ 08:00-19:00', 'chug': 'חוגים לילדים, וצהרוני גני הילדים בטלפון 073-3236844. הרשמה באתר המתנ"ס', 'web': MW},
    {'n': 'מתנ"ס קריית בנימין', 't': 'מתנ"ס', 'a': 'קיבוץ גלויות 15', 'ph': '04-8437608', 'h': 'ב׳, ד׳ 15:00-20:00', 'web': MW},
    {'n': 'בית גלזר', 't': 'מתנ"ס', 'a': "ז'בוטינסקי 26", 'ph': '04-8446633', 'h': 'א׳-ה׳ 08:30-12:30, 16:00-20:00', 'web': MW},
    {'n': 'מתנ"ס גבעת רם', 't': 'מתנ"ס', 'a': 'האלה 6', 'ph': '04-8480983', 'h': 'א׳-ה׳ 08:30-12:00, 14:00-19:00', 'web': MW},
    {'n': 'מתנ"ס נווה חן', 't': 'מתנ"ס', 'a': 'האסיף 2', 'ph': '04-8438371', 'h': 'א׳ 08:00-12:00 | ב׳, ד׳ 08:00-12:00, 16:00-20:00 | ה׳ 16:00-20:00', 'web': MW},
    {'n': 'מועדון בן גוריון', 't': 'מתנ"ס', 'a': 'שדה בוקר 35', 'ph': '04-8437077', 'h': 'א׳-ה׳ 08:00-13:00, 15:00-18:30', 'web': MW},
    {'n': 'מרכז המוזיקה', 't': 'מרכז מוזיקה', 'a': 'דוד רמז 11', 'ph': '04-8450117', 'h': 'א׳-ה׳ 14:00-20:00', 'web': MW},
    {'n': 'הספרייה העירונית', 'osm': 220401937, 't': 'ספרייה', 'a': 'דוד רמז 14', 'ph': '077-4050792', 'h': 'א׳-ה׳ 09:00-11:45, 15:00-18:45', 'web': MW},
    {'n': 'יד לבנים', 't': 'מרכז קהילתי', 'a': 'שדרות בורוכוב 43', 'ph': '04-8436715', 'h': 'א׳-ה׳ 08:00-13:00', 'web': MW},
    {'n': 'מהו"ט, המרכז לגיל הרך', 't': 'מרכז לגיל הרך, מלידה עד גיל 6', 'a': 'המכבים 3', 'ph': '04-9129876', 'web': GW},
    {'n': 'מהו"ט, סניף נווה חן', 't': 'מרכז לגיל הרך, מלידה עד גיל 6', 'a': 'האסיף 2', 'ph': '04-9129876', 'web': GW}]
import urllib.parse
for c in COMM:
    g = geocode(c['a'])
    xy = osm_c(c['osm']) if c.get('osm') else g[:2]
    print('comm', c['n'], g, c.get('osm') and round(math.dist(xy, g[:2])))
    x, y = spread(*xy)
    add({'c': 'comm', 'x': x, 'y': y, 'n': c['n'], 'a': c['a'], 'ph': c['ph'], 't': c['t'], 'h': c.get('h', ''), 'chug': c.get('chug', ''), 'web': urllib.parse.quote(c['web'], safe=':/'), 'src': 'g',
         'approx': None if c.get('osm') else g[2] or None})

# shelters and protected bins: municipal list and map
SH = {'139': (None, 'רופין 7'), '154': (None, 'יחיא צלאח'), '159': (None, 'אלבז')}
BINP = {'הרמב"ם 1, ליד תאגיד המים': 'רמב"ם 1', 'משה שרת, גן המשחקים נחל נעמן': (208922, 745065), 'אלעד, סניף הצופים בגבעת רם': None, 'גן המשחקים פיקאסו, גבעת טל': (213394, 745489)}
for l in open(os.path.join(RAW, 'shelters.tsv'), encoding='utf-8'):
    if l.startswith('#') or not l.strip():
        continue
    num, a, lv, la, lo = l.rstrip('\n').split('|')[:5]
    apx = None
    if la:
        xy = P(float(la), float(lo))
        st, hn = split_addr(a)
        g = geocode(st + ' ' + hn) if hn else None
        if g and not g[2] and math.dist(xy, g[:2]) > 250:
            print('shelter far from its address', num, a, round(math.dist(xy, g[:2])))
    elif num == 'bin':
        q = BINP[a]
        if q is None:
            print('no location', a); continue
        xy = ITM(*q) if isinstance(q, tuple) else geocode(q)[:2]
        apx = 2
    else:
        g = geocode(SH[num][1]); xy = g[:2]; apx = g[2] or 2
    x, y = spread(*xy)
    if num == 'bin':
        add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מיגונית', 'a': a, 't': 'מיגונית, לפי העירייה', 'src': 'g', 'approx': apx})
    else:
        add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מקלט' + (' ' + num if num != 'map' else ''), 'a': a, 'lv': {'על': 'מעל הקרקע', 'תת': 'תת קרקעי'}.get(lv, ''), 't': 'מקלט ציבורי', 'src': 'g', 'approx': apx})

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('tipa', [(p['n'], p['a'], p.get('oc')) for p in pts if p['c'] == 'tipa'])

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
