"""Build the Zichron Yaakov data and walk blocks from raw sources.
Usage: python3 tools/zichronyaakov_build.py RAW_DIR OUT_DIR   (needs pyproj, numpy, scipy and shapely)
Sources, collected on 31.12.2026:
- muni_map.txt: the markers of the council's interactive map (zy1882.co.il/map): kindergartens, playgrounds, dog parks,
  shelters and protected bins. ganim.tsv: the kindergarten lists of the council site. zones.txt: the council's table of
  registration areas (zy1882.co.il/120), street by street. The site refuses the cloud server, so it was read in a browser.
- registry.json: the Education Ministry registry (data.gov.il, mosdot_edu, code 9300), kindergartens and daycares.
- govmap.json: GovMap address search. ring.json: OSM relation 1392828. hw.json, gr.json, poi.json: Overpass, bbox 32.512,34.912,32.618,35.019.
- meonot_all.json (Education Ministry daycares, code 93005) and tipot_all.json (Health Ministry stations).
Names of staff are not in the files and must not be added.
Writes data.json and walk.json to OUT_DIR."""
import json, math, sys, re, collections, os, difflib
from pyproj import Transformer

RAW, OUT = sys.argv[1], sys.argv[2]
LAT0, LON0 = 32.5680, 34.9560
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


# ---------- boundary: OSM relation, the town and three small parts west of it ----------
BR = [[Pf(*p) for p in r[:-1]] for r in json.load(open(os.path.join(RAW, 'ring.json')))]
BR.sort(key=len, reverse=True)
inside = lambda x, y: sum(pip(x, y, r) for r in BR) % 2 == 1
bx = [p[0] for r in BR for p in r]; by = [p[1] for r in BR for p in r]
BB = (min(bx) - 1300, min(by) - 1300, max(bx) + 1300, max(by) + 1300)
inbb = lambda x, y: BB[0] <= x <= BB[2] and BB[1] <= y <= BB[3]


def dist_to_boundary(x, y):
    best = 1e18
    for (x1, y1), (x2, y2) in ((a, b) for r in BR for a, b in zip(r, r[1:] + r[:1])):
        vx, vy = x2 - x1, y2 - y1
        l2 = vx * vx + vy * vy or 1
        t = max(0, min(1, ((x - x1) * vx + (y - y1) * vy) / l2))
        best = min(best, math.hypot(x - x1 - t * vx, y - y1 - t * vy))
    return best


boundary = [enc(dp(r + [r[0]], 1.0)[:-1]) for r in BR]

def rows(name):
    return [l.rstrip('\n').split('|') for l in open(os.path.join(RAW, name), encoding='utf-8') if l.strip() and l[0] != '#']


# ---------- sources ----------
MAP = [(c, P(float(la), float(lo)), clean(t), clean(n)) for c, la, lo, t, n in rows('muni_map.txt')]
REGI = {str(r['SEMEL_MOSAD']): r for r in json.load(open(os.path.join(RAW, 'registry.json'), encoding='utf-8'))}
GM = list(json.load(open(os.path.join(RAW, 'govmap.json'), encoding='utf-8')).values())
for v in GM:
    v['n'] = re.sub(r'\s*זי?כרון[ -]יעקב\s*$', '', clean(v['t']))
POI_EL = ov('poi.json')


def ctr(e):
    if 'lat' in e:
        return P(e['lat'], e['lon'])
    c = e.get('center')
    return P(c['lat'], c['lon']) if c else None


def centroid(r):
    a = cx = cy = 0
    for (x1, y1), (x2, y2) in zip(r, r[1:] + r[:1]):
        w = x1 * y2 - x2 * y1
        a += w; cx += (x1 + x2) * w; cy += (y1 + y2) * w
    return (cx / (3 * a), cy / (3 * a)) if abs(a) > 1e-6 else r[0]


hoods = []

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


# ---------- address index: municipal house numbers, GovMap only for streets the municipality does not have ----------
def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


# one spelling for each street: GovMap, OpenStreetMap, the ministries and the council use several
SAME = """שדרות בן גוריון=בן גוריון=שדרות דוד בן גוריון|סמטת הבאר=הבאר|הנרקיס=סמטת הנרקיס|השיטה=דרך השיטה|מעלה הכרמל=הכרמל|משעול הגן=הגן|סטרומה=סמטת סטרומה
סמטת נוף ים=נוף ים=סמ' נוף ים|דרך פינלס=פינלס|שדרות ניל"י=ניל"י=שדרות נילי=שד ניל"י=נילי|דרך שרה=שרה|מעלה הראשונים=הראשונים=מעלה ראשונים|האלה=סמטת האלה
סמטת יעבץ=יעבץ|דרך הגרנות=הגרנות|אליהו בית צורי=בית צורי אליהו|הארזים=ארזים|הגורן=גורן|היסמין=יסמין|המייש=המיש=מייש|המסיק=מסיק|זוהר=הזוהר|הבוסתן=בוסתן
רוקח=הרוקח|אצ"ל=האצ"ל|דרך אהרון=אהרון|הכינור=כינור|העמל=עמל|כ"ט בנובמבר=כט' בנובמבר|השיקמה=השקמה|החצב=חצב|התקומה=תקומה|קיבוץ גלויות=קבוץ גלויות
אליהו חכים=חכים אליהו|היקב=דרך היקב|המרגע=מרגוע|גרניט=הגרניט|סמטת השואבה=השואבה|שיבולת=השיבולת|העליה=העלייה|צה"ל=צבא ההגנה לישראל|תמר=התמר"""
FIX = {b: g.split('=')[0] for g in re.split(r'[|\n]', SAME) for b in g.split('=')[1:]}


def wnorm(w):
    w = w.replace('"', '').replace("'", '')
    return w[1:] if len(w) > 3 and w[0] == 'ה' else w


STOP = {'רחוב', 'רח', 'שד', 'שדרות', 'הרב', 'דרך', 'משעול', 'כיכר'}


def key(s):
    ws = [w for w in re.split(r'[\s\-]+', clean(s).replace('״', '"').replace('׳', "'")) if w]
    return ' '.join(sorted(wnorm(w) for w in ws if w.replace("'", '') not in STOP)) or s


addr = collections.defaultdict(dict)
streets = {}
for v in GM:
    if v['k'] != 'address':
        continue
    m = re.match(r'^(.*?)\s+(\d+)\s*([א-ת]?)$', v['n'])
    x, y = P(v['lat'], v['lon'])
    if m and re.search('[א-ת]{2}', m.group(1)) and (inside(x, y) or dist_to_boundary(x, y) < 60):
        addr[FIX.get(m.group(1), m.group(1))].setdefault(m.group(2) + m.group(3), (x, y))
for e in O['hw']:
    nm = clean(e['tg'].get('name:he') or e['tg'].get('name'))
    nm = FIX.get(nm, nm)
    if not nm or not re.search('[א-ת]', nm) or re.search('^(אהוד \\d|כביש|כיכר|שביל|טיילת|ואדי)', nm) or nm in addr or nm in streets or len(e['g']) < 2 or key(nm) in {key(k) for k in addr}:
        continue
    q = [Pf(a, b) for a, b in e['g']]
    x, y = q[len(q) // 2]
    if inside(x, y):
        streets[nm] = [round(x), round(y)]
AK = [key(k) for k in addr]
drop = [k for k in streets if difflib.get_close_matches(key(k), AK, n=1, cutoff=0.86)]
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
        if p['c'] not in ('play', 'garden'):
            print('outside, dropped:', p['c'], p['n'], p.get('a'))
        return False
    p['city'] = 'r'
    if not p.get('noLoc'):
        p['hood'] = 'חלומות זכרון' if p['n'] == 'סקייט פארק' else hood_at(x, y)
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
CHABAD = 'חב"ד'

# registration zones: the council's table. Two streets are listed under two neighbourhoods and get no zone
ZONES = {'nili': 'מעפילים וענבר (חובה: זמארין וראשונים)', 'shmura': 'ענבר (חובה: זמארין וראשונים)', 'sharet': 'הזית (חובה: זמארין וראשונים)',
         'horesh': 'רקפת וסביון (חובה: נרקיס, חרצית ולוטם)', 'halomot': 'רקפת, סביון, דרור ועפרוני (חובה: נרקיס, חרצית ולוטם)', 'hita': 'השיטה (חובה: תמר ושקד)'}
ZGAN = {'nili': 'מעפילים ענבר זמארין ראשונים', 'shmura': 'ענבר זמארין ראשונים', 'sharet': 'הזית זמארין ראשונים', 'horesh': 'רקפת סביון נרקיס חרצית לוטם',
        'halomot': 'רקפת סביון דרור עפרוני נרקיס חרצית לוטם', 'hita': 'השיטה תמר,_בית_ספר_החיטה שקד,_בית_ספר_החיטה'}
RULES, HZ, not_found = collections.defaultdict(list), [], []
for h, z, sts in rows('zones.txt'):
    HZ.append((h, z))
    for t in sts.split(', '):
        m = re.match(r'(.*?) (\d+)-(\d+)$', t)
        st, lo, hi = (m.group(1), int(m.group(2)), int(m.group(3))) if m else (t, 0, 10 ** 6)
        st = FIX.get(st, st)
        st = st if st in addr_out or st in streets else SK.get(key(st), st)
        if st not in addr_out and st not in streets:
            not_found.append(t)
        RULES[st].append((h, z, lo, hi))
RULES['סמטת תרמ"ב'] = RULES['תרמ"ב']
print('zone streets without a location', not_found)


def rule(st, n):
    """(neighbourhood, zone) of a house, or None when the table has no answer or two answers."""
    r = [(h, z) for h, z, lo, hi in RULES.get(st, []) if lo <= n <= hi]
    return r[0] if len(r) == 1 else None


print('streets in no zone', sorted(st for st in list(addr_out) + list(streets) if st not in RULES))
HA = [(x, y, rule(st, numkey(h)[0])) for st, v in addr_out.items() for h, x, y in v] + \
     [(x, y, rule(st, 0)) for st, (x, y) in streets.items() if len(RULES.get(st, [])) == 1]
print('addresses by zone', collections.Counter(r and r[1] for _, _, r in HA))
for h, _ in HZ:
    q = [(x, y) for x, y, r in HA if r and r[0] == h]
    if q:
        c = sorted(a for a, _ in q)[len(q) // 2], sorted(b for _, b in q)[len(q) // 2]
        hoods.append([h, *c])
    else:
        print('no point for neighbourhood', h)


def hood_at(x, y):
    q = min((t for t in HA if t[2]), key=lambda t: math.dist(t[:2], (x, y)))
    return q[2][0] if math.dist(q[:2], (x, y)) < 150 else ''


# kindergartens: the council's lists, at the council's map points
MK = {t: q for c, q, t, _ in MAP if c == '8'}
for n, mt, a, age, stream, sem, sp, note in rows('ganim.tsv'):
    x, y = spread(*MK.pop(mt))
    zn = [h for h, z in HZ if n.replace(' ', '_') in ZGAN[z].split()] if stream == 'ממלכתי' and not sp else []
    if sem and sem in REGI:
        d = math.dist(ITM(REGI[sem]['X'], REGI[sem]['Y']), (x, y))
        if d > 150:
            print('registry point far from the map', n, round(d))
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + n, 'a': a, 'age': age, 'num': sem, 'src': 'g', 'sp': 1 if sp else None,
         'meg': ('חינוך מיוחד, ' if sp else '') + stream + ('. ' + sp if sp else ''), 'zn': ', '.join(zn)})
print('map kindergartens that the lists do not have', list(MK))
x, y = MK['אלונים']
add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן אלונים', 'a': 'אלונים', 'meg': 'מופיע במפת המועצה, אבל לא ברשימות הגנים שלה', 'src': 'g'})
LISTED = {r[5] for r in rows('ganim.tsv')} | {'104448'}   # 104448, "גפן", is the second class of the HaHita school, listed by the council as שקד
RN = {'545681': 'מפי עוללים 10', '545699': 'מפי עוללים 20', '456210': 'ניצנים בוגרים', '143610': 'מפי עוללים'}
for sem, r in sorted(REGI.items()):
    if r['TEUR_TAT_SUG_MISGERET'] != 'גן ילדים' or sem in LISTED:
        continue
    x, y = spread(*ITM(r['X'], r['Y']))
    sp = r['TEUR_SUG_CHINUCH'] == 'מיוחד'
    add({'c': 'gan', 'x': x, 'y': y, 'n': 'גן ' + (RN.get(sem) or re.sub('^גן ', '', clean(r['SHEM_MOSAD']))), 'num': sem, 'src': 'e2', 'sp': 1 if sp else None,
         'meg': ('חינוך מיוחד, ' if sp else '') + r['TEUR_PIKOH1'] + ('. מוכר שאינו רשמי' if 'מוכר' in r['TEUR_MAMAD'] else ''),
         'approx': None if 'גבוהה' in r['RAMAT_DIYUK_MIKUM'] else 3})

# a kindergarten outside the council's zone table must not show the zone it happens to stand in
for p in pts:
    if p['c'] == 'gan' and not p.get('zn'):
        p['zn'] = ('לא לפי אזור. גן מוכר שאינו רשמי, לבירור ישירות בגן' if 'מוכר שאינו רשמי' in p['meg']
                   else 'לא לפי אזור. השיבוץ בוועדת אפיון וזכאות' if p.get('sp')
                   else 'לא מופיע בטבלת האזורים של המועצה. לבירור: מחלקת החינוך')

# daycares: Education Ministry (code 93005), and two that only the council's list has
dc_approx, dc_far = [], []
M = json.load(open(os.path.join(RAW, 'meonot_all.json'), encoding='utf-8'))
DN = {'53801': 'מעון יסמין', '50393': 'מעון פועה', '94334': 'ניצנים, מרכז חינוכי', '95166': 'פעוטון ' + CHABAD + ' בוגרים', '98970': 'מעון שלווה'}
DP = {'10285': '052-6524686'}   # the ministry has 04-1111111; this one is the council's
DL = [(str(m['semeL_MISGERET_IRGUNIT']), DN.get(str(m['semeL_MISGERET_IRGUNIT'])) or clean(m['sheM_MISGERET_IRGUNIT']), clean(m['rechoV_MISGERET']), m['mispaR_BAIT'], m) for m in M]
DL += [('10101', 'החברים של איתי', 'אף על פי כן', 16, {'ph': '050-4488862'}), ('10302', 'גן פטל', 'הנשיא', 42, {'ph': '052-6524686'})]
for sem, n, st, no, m in sorted(DL, key=lambda t: t[0]):
    a = (FIX.get(st, st) + ' ' + str(no or '')).strip()
    g = geocode(a)
    r = REGI.get(sem)
    q = ITM(r['X'], r['Y']) if r else None
    apx = g[2] if g else 3
    if g and q and math.dist(q, g[:2]) > 120:
        dc_far.append((n, a, apx, round(math.dist(q, g[:2])), r['RAMAT_DIYUK_MIKUM']))
    if (not g or g[2]) and q:
        g = q + (0, ''); apx = 0 if 'גבוהה' in r['RAMAT_DIYUK_MIKUM'] else 3
    muni = 'ph' in m
    p = {'c': 'daycare', 'n': n, 'a': a, 'sem': sem, 'src': 'g' if muni else 'e', 'approx': apx or None,
         't': 'מעון יום, לפי רשימת המועצה' if muni else 'מעון יום בפיקוח משרד החינוך'}
    if muni:
        p['ph'] = m['ph']
    else:
        p['st'] = clean(m['teuR_STATUS_RISHUY']); p['own'] = clean(m['sheM_BAALUT'])
        p['ph'] = DP.get(sem) or phone(str(m.get('kidomeT_TELEPHONE') or '') + str(m['telephonE_MAON'] or ''))
        if m.get('semeL_MAON_KLKALA_MEHASAVA'):
            p['rec'] = 1
        if 'צו הפסקה' in (m.get('teuR_SHLAV_TIPUL') or ''):
            p['warn'] = 1
    if apx:
        dc_approx.append((n, a, apx))
    p['x'], p['y'] = spread(g[0], g[1])
    add(p)

# tipat halav: Health Ministry. Stations of nearby towns, up to 1.5 km, are shown too (out:1, oc)
DAYS = 'אבגדהוש'
T = json.load(open(os.path.join(RAW, 'tipot_all.json'), encoding='utf-8'))
T = T if isinstance(T, list) else next(v for v in T.values() if isinstance(v, list))
for t in T:
    if not t.get('yCordinate') or not t.get('xCordinate') or t.get('close'):
        continue
    x, y = P(t['yCordinate'], t['xCordinate'])
    if inside(x, y):
        q = geocode(t['streetName'] + ' ' + str(t['buildingNum'])); print('tipa', t['streetName'], t['buildingNum'], 'point to address', q and round(math.dist((x, y), q[:2])), q and q[2])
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

# playgrounds: the council's map, then OpenStreetMap and GovMap for the rest
PNAME = {'תמר': 'גן משחקים הגורן', 'החצב': 'גן משחקים החצב', 'סתוונית/ כרכום': 'גן משחקים סתוונית, כרכום', 'חנה סנש - גן לזכר קורבנות הטרור': 'גן משחקים חנה סנש',
         'סקייט פארק': 'סקייט פארק', 'גן טיול': 'גן טיול', 'פעוטות': 'גן טיול, מתחם לפעוטות', 'חלומות זכרון מרכזי': 'גן משחקים חלומות זכרון, מרכזי',
         'חלומות זכרון קטן': 'גן משחקים חלומות זכרון, קטן', 'גן ציבורי ענבים - שטח נדנדות': 'נדנדות, גן ציבורי ענבים', 'הזית/דורות - כולל מתקנים': 'גן משחקים הזית, דורות',
         'קרניאל מתחם תחתון': 'גן קרניאל, מתחם תחתון', 'קרניאל מתחם עליון': 'גן קרניאל, מתחם עליון', 'גן אורבך': 'גן אורבך', 'גן משחקים': ''}
PADDR = {'סקייט פארק': 'חסידה', 'יהודה': 'רמז', 'קרניאל מתחם תחתון': 'החרוב', 'קרניאל מתחם עליון': 'החרוב', 'אף על פי כן': 'אף על פי כן 15', 'חנה סנש - גן לזכר קורבנות הטרור': 'חנה סנש',
         'מסילת ישרים': 'אליהו בית צורי', 'תמר': 'העליה 1', 'החצב': 'החצב', 'סתוונית/ כרכום': 'הסתוונית', 'יסמין': 'היסמין 30', 'לאה': 'עציון, פינת קרן היסוד',
         'יצחק שדה': 'יצחק שדה 15, משעול מתניה', 'גן טיול': 'הנדיב', 'פעוטות': 'הנדיב, פינת הרצל', 'גן אורבך': 'השזיף', 'חלומות זכרון מרכזי': 'חוחית 17', 'חלומות זכרון קטן': 'חוחית 7'}
play_pts = []


def add_play(x, y, n, src, gap, a=''):
    if any(math.dist((x, y), q) < gap for q in play_pts):
        return
    if add({'c': 'play', 'x': round(x), 'y': round(y), 'n': n or 'גן שעשועים', 'a': a, 'src': src}):
        play_pts.append((x, y))


for c, q, t, _ in MAP:
    if c == '4' and not t.startswith('מתקני כושר'):   # fitness equipment is not a playground
        nm = PNAME.get(t)
        nm = nm if nm is not None else 'גן משחקים ' + re.sub('^(שצ"פ|גן ציבורי) ', '', t)
        add_play(*q, nm, 'g', 12, PADDR.get(t, {P(32.566442, 34.959931): 'אליהו גולומב', P(32.558791, 34.963401): 'מלכי ישראל'}.get(q, '')))
for e in POI:
    if e['k'] == 'playground':
        add_play(*e['xy'], e['n'] if re.search('[א-ת]', e['n']) else '', 'o', 50)
for v in GM:
    if v['n'] == 'מגרש משחקים':
        add_play(*P(v['lat'], v['lon']), '', 'v', 60)

# gardens: named municipal gardens and promenades, dog parks, then OpenStreetMap parks that are not next to them
g_pts = []


def add_garden(x, y, n, t, src, gap):
    if any(math.dist((x, y), q) < gap for q in g_pts):
        return
    if add({'c': 'garden', 'x': round(x), 'y': round(y), 'n': n, 't': t, 'src': src}):
        g_pts.append((x, y))


for c, q, t, _ in MAP:
    if c == '2':
        add_garden(*q, 'גינת כלבים, ' + {'חלומות': 'חלומות זכרון'}.get(t, t), 'גינת כלבים', 'g', 1)
GV = {re.sub('^גן - ', '', v['n']): v for v in GM if v['k'] == 'poi' and v['n'].startswith('גן - ') and 'סקייט' not in v['n']}
add_garden(*P(GV['חורשת השזיף']['lat'], GV['חורשת השזיף']['lon']), 'חורשת השזיף, גינה קהילתית', 'גינה קהילתית', 'g', 1)
raw_g = [(t, ctr(e)) for e in POI_EL for t in [e.get('tags') or {}] if t.get('leisure') in ('park', 'garden', 'dog_park') and ctr(e)]
for t, (x, y) in sorted(raw_g, key=lambda q: not q[0].get('name')):
    nm = clean(t.get('name:he') or t.get('name'))
    if t['leisure'] == 'garden' and not nm:
        continue
    dog = t['leisure'] == 'dog_park'
    nm = nm if re.search('[א-ת]', nm) and nm != 'גן שעשועים' else 'גינת כלבים' if dog else 'גינה ציבורית'
    add_garden(x, y, nm, 'גינת כלבים' if dog else 'פארק' if nm.startswith('פארק') else 'גינה ציבורית', 'o', 40)
for v in GM:
    if v['k'] == 'poi' and v['n'].startswith('גן - ') and 'סקייט' not in v['n']:
        add_garden(*P(v['lat'], v['lon']), 'גן ' + v['n'][5:] if 'חורשת' not in v['n'] else v['n'][5:], 'גינה ציבורית', 'v', 40)

# community: the council's map and the community centre site; the other points are GovMap's
def gmp(n):
    return P(*next((v['lat'], v['lon']) for v in GM if v['n'] == n))


M7 = {t: q for c, q, t, _ in MAP if c == '7'}
for n, a, ph, t, h, src, xy in [
        ('מתנ"ס זמארין', 'שירה 5', '04-6297000', 'מתנ"ס: חוגים, הגיל הרך ותרבות', 'א׳, ב׳, ה׳ 08:30-13:00, 16:00-18:30 | ג׳ 08:30-16:00', 'g', M7['מתנ"ס זמארין']),
        ('הספרייה הציבורית', 'הדגן 4', '', 'ספרייה', 'א׳-ב׳ 09:00-19:00 | ד׳-ה׳ 08:30-12:30, 16:00-19:00 | ו׳ 08:30-12:00', 'g', M7['הספרייה הציבורית']),
        ('מרכז פיס קהילתי', '', '', 'מרכז קהילתי', '', 'v', gmp('מרכז פיס קהילתי')),
        ('היכל התרבות', '', '', 'היכל תרבות', '', 'v', gmp('היכל התרבות - זכרון יעקוב'))]:
    add({'c': 'comm', 'x': xy[0], 'y': xy[1], 'n': n, 'a': a, 'ph': ph, 't': t, 'h': h, 'src': src})

# shelters and protected bins: the council's map
for c, (x, y), t, note in MAP:
    if c == '5':
        off = 'לא בשימוש' in note
        use = {'נותן מענה ממיגון לגני ילדים': 'משמש את גני הילדים שלידו'}.get(note) or ('' if off else note.replace('דו תכליתי: ', 'דו תכליתי, משמש גם: ').replace('הפועל - אומנויות', 'אומנויות'))
        add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מקלט ציבורי' + (', לא בשימוש' if off else ''), 'a': t.replace(' פינת', ', פינת'), 'lv': 'תת קרקעי' if 'תת קרקע' in note else '',
             't': 'לא בשימוש, לפי המועצה' if off else use, 'src': 'g'})
    elif c == '6':
        add({'c': 'shelter', 'x': x, 'y': y, 'n': 'מיגונית', 'a': t, 't': 'מיגונית, לפי המועצה', 'src': 'g'})
for v in GM:
    if v['n'] == 'מקלט ציבורי':
        print('GovMap shelter, metres to the nearest of the council', round(min(math.dist(P(v['lat'], v['lon']), q) for c, q, _, _ in MAP if c == '5')))

# business: remote service, same as the other cities
pts.append({'c': 'biz', 'x': 0, 'y': 0, 'noLoc': 1, 'n': 'שירי אוסטרובסקי, יועצת שינה לתינוקות', 't': 'ייעוץ שינה לתינוקות: ליווי אישי, מפגש יחיד והרצאות',
            'a': 'ייעוץ טלפוני או בזום', 'ph': '050-7919871', 'web': 'https://www.shiri-sleep.co.il/', 'src': 'b',
            'gr': {'r': '5.0', 'n': 7, 'd': '13.11.2026', 'u': 'https://www.google.com/maps?cid=2806561564369078982'}, 'city': 'r'})

print('address index: streets', len(addr_out), 'nums', sum(len(v) for v in addr_out.values()), 'streets w/o nums', len(streets))
print('daycares approx', dc_approx, 'registry point far from the address', dc_far)
print('tipa', [(p['n'], p['a'], p.get('oc'), p['hood'] if 'hood' in p else '') for p in pts if p['c'] == 'tipa'])

# ---------- zone polygons ----------
# Every address point gets the zone of its street and number; a zone is the union of the Voronoi cells of its addresses,
# cut 120 m from them, so open land gets no zone.
import numpy as np
from scipy.spatial import Voronoi
from shapely.geometry import Polygon, Point
from shapely.ops import unary_union
S, L, seen = [], [], set()
for x, y, r in HA:
    if (x, y) not in seen:
        seen.add((x, y)); S.append((x, y)); L.append(r and r[1])
town = unary_union([Polygon(r).buffer(0) for r in BR])
vor = Voronoi(np.array(S + [(sx * 20000, sy * 20000) for sx in (-1, 1) for sy in (-1, 1)], dtype=float))
cells = collections.defaultdict(list)
for i, z in enumerate(L):
    reg = vor.regions[vor.point_region[i]]
    if z and reg and -1 not in reg:
        cells[z].append(Polygon([vor.vertices[k] for k in reg]).intersection(Point(S[i]).buffer(120)))
zones = []
for z, lab in ZONES.items():
    g = unary_union(cells[z]).buffer(6).buffer(-6).intersection(town).simplify(4)
    polys = sorted((q for q in getattr(g, 'geoms', [g]) if q.area > 2000), key=lambda q: -q.area)
    zones.append({'n': 'אזור רישום ' + lab, 'city': 'r', 'r': [enc(list(r.coords)[:-1]) for q in polys for r in [q.exterior] + [i for i in q.interiors if Polygon(i).area > 2000]]})
    print('zone', z, len(polys), 'parts', round(sum(q.area for q in polys) / 1e4, 1), 'ha')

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
        'pts': pts, 'zones': zones, 'labels': labels}
os.makedirs(OUT, exist_ok=True)
json.dump(data, open(os.path.join(OUT, 'data.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
json.dump({'j': j, 'e': e_out}, open(os.path.join(OUT, 'walk.json'), 'w'), separators=(',', ':'))
c = collections.Counter(p['c'] for p in pts)
print('points', dict(c))
print('by src', dict(collections.Counter((p['c'], p['src']) for p in pts)))
print('roads', len(roads), 'green', len(green), 'labels', len(labels))
print('walk nodes', len(keep), 'of', len(JX), 'edges', len(e_out))
print('sizes', len(json.dumps(data, ensure_ascii=False, separators=(',', ':'))), len(json.dumps({'j': j, 'e': e_out}, separators=(',', ':'))))
