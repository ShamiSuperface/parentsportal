"""Ganei Tikva: registration zones (task 101).
The municipality publishes street lists per school zone (https://www.ganeytikva.org.il/1423/, 18.12.2026), no map.
Each house number in the address index gets the zone its street rule gives; numbers no rule covers stay without a zone.
Zones are the union of the Voronoi cells of their addresses, clipped to the city boundary. Gans get zn from their meg field,
so the card shows the published zone, not the zone the gan happens to sit in.
Usage: python3 tools/ganeitikva_zones.py   (repository root; needs shapely and scipy; safe to run again)"""
import re, json
import numpy as np
from scipy.spatial import Voronoi
from shapely.geometry import Polygon, MultiPolygon, Point
from shapely.ops import unary_union

F = 'ganei-tikva/index.html'
ALL = None
# (zone, street, parity: None/'e'/'o', lo, hi)
RULES = {
 'רביבים': ['רב און', 'הגולן', 'החרמון', 'הגלעד', 'הרמה', 'התבור', 'המצפה', 'עין גנים', 'עין חנוך', 'בקעת הירדן', 'עין שמש', 'סמטת השרון',
            ('הגליל', 'e', 72, 88), ('הגליל', 'o', 77, 91), ('הרי יהודה', 'o', 47, 79), ('הרי יהודה', 'e', 44, 76)],
 'יובלים': ['דרך הבשמים', 'סמטת יובלים', 'הברוש', ('דרך התקווה', 'o', 1, 9), ('דרך הים', 'e', 2, 14), ('דרך הים', 'o', 3, 5)],
 'אילות': ['דרך המלך', 'דרך האגמים', 'הנשיא טרומן', 'דרך העמק', 'דרך ההדרים', ('דרך התקווה', 'e', 2, 8), ('דרך התקווה', 'o', 11, 15),
           ('דרך הים', 'e', 16, 26), ('דרך הים', 'o', 7, 19), ('דרך אילות', 'e', 2, 16), ('דרך אילות', 'o', 1, 5)],
 'גנים': ['ים המלח', 'סמטת כנרת', 'הנגב', 'דגניה', 'הגפן', 'עין גדי', 'הערבה', 'גבעון', 'מרחביה', 'קדושי השואה', 'דביר', 'הר סיני', 'עמק זבולון',
          'הנחל', 'בית שאן', 'סמטת הלבונה', 'יודפת', 'העמקים', 'קישון', 'הפסגה', 'סמטת קדש', 'בארי', 'הכרמל', 'האורנים', 'הדקל', 'הרימון',
          'צאלון', 'תל חי', 'זאב', 'הרי ירושלים', 'הר נבו', 'עמק יזרעאל', 'האקליפטוס',
          ('הרי יהודה', 'o', 1, 45), ('הרי יהודה', 'e', 2, 42), ('הגליל', 'e', 2, 64), ('הגליל', 'o', 3, 73)],
 'אמירים': ['דרך המשי', ('דרך התקווה', 'o', 25, 29), ('דרך הים', 'e', 28, 32), ('דרך הים', 'o', 21, 23), ('דרך אילות', 'o', 7, 15)]  # source says 7-15 without parity; even 2-16 is already אילות, so odd is assumed,
}

def zone_of(street, num):
    hits = set()
    for z, rules in RULES.items():
        for r in rules:
            if isinstance(r, str):
                if r == street: hits.add(z)
            else:
                st, par, lo, hi = r
                if st != street or num is None: continue
                if par == 'e' and num % 2: continue
                if par == 'o' and not num % 2: continue
                if lo <= num <= hi: hits.add(z)
    assert len(hits) <= 1, (street, num, hits)
    return hits.pop() if hits else None

def dec(a):
    o = [[a[0], a[1]]]
    for i in range(2, len(a), 2):
        o.append([o[-1][0] + a[i], o[-1][1] + a[i + 1]])
    return o

def enc(ring):
    pts = [(round(x), round(y)) for x, y in ring]
    out = [pts[0][0], pts[0][1]]
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        if (ax, ay) != (bx, by): out += [bx - ax, by - ay]
    return out

s = open(F, encoding='utf-8').read()
m = re.search(r'(<script id="data" type="application/json">)(.*?)(</script>)', s, re.S)
D = json.loads(m.group(2))
city = unary_union([Polygon(dec(r)).buffer(0) for r in D['boundary']])

sites, lab = [], []
for st, lst in D['addr'].items():
    for h in lst:
        n = re.match(r'\d+', str(h[0]))
        sites.append((h[1], h[2])); lab.append(zone_of(st, int(n.group()) if n else None))
for st, (x, y) in D['streets'].items():
    sites.append((x, y)); lab.append(zone_of(st, None))
# dedupe identical points (keep the first label)
seen, S, L = set(), [], []
for p, z in zip(sites, lab):
    if p in seen: continue
    seen.add(p); S.append(p); L.append(z)
from collections import Counter
print('addresses per zone', Counter(L))
minx, miny, maxx, maxy = city.bounds
pad = 5000
far = [(minx - pad, miny - pad), (minx - pad, maxy + pad), (maxx + pad, miny - pad), (maxx + pad, maxy + pad)]
vor = Voronoi(np.array(S + far, dtype=float))
cells = {}
for i, z in enumerate(L):
    reg = vor.regions[vor.point_region[i]]
    if not reg or -1 in reg: continue
    cells.setdefault(z, []).append(Polygon([vor.vertices[j] for j in reg]))
zones = []
for z in RULES:
    g = unary_union(cells.get(z, [])).buffer(6).buffer(-6).intersection(city).simplify(4)
    polys = [g] if isinstance(g, Polygon) else [q for q in getattr(g, 'geoms', []) if isinstance(q, Polygon)]
    polys = [q for q in polys if q.area > 2000]
    rings = [enc(list(q.exterior.coords)[:-1]) for q in sorted(polys, key=lambda q: -q.area)]
    print(z, len(rings), 'parts', round(sum(q.area for q in polys) / 1e4, 1), 'ha')
    zones.append({'n': 'אזור רישום ' + z, 'city': 'r', 'r': rings})
D['zones'] = zones

# gans: the published zone as a field (zn), shown in the card instead of the zone under the gan
for p in D['pts']:
    if p['c'] != 'gan': continue
    meg = p.get('meg', '')
    mz = re.search(r'אזור רישום (\S+)', meg)
    if mz: p['zn'] = mz.group(1)
    elif 'על־אזורי' in meg: p['zn'] = 'על־אזורי'
    elif 'לכל העיר' in meg: p['zn'] = 'לכל העיר'
    p['meg'] = re.sub(r', (אזור רישום \S+|על־אזורי|לכל העיר)$', '', meg)
print('gans with zn', sum(1 for p in D['pts'] if p.get('zn')))
# check: is each zone gan inside its own zone polygon?
out = 0
for p in D['pts']:
    if p['c'] == 'gan' and p.get('zn') in RULES:
        poly = unary_union([Polygon(dec(r)) for r in next(z for z in zones if z['n'].endswith(p['zn']))['r']])
        if not poly.contains(Point(p['x'], p['y'])): out += 1
print('zone gans sitting outside their own zone', out)
ZTXT_OLD = 'בכרטיס של כל גן מופיע אזור הרישום שלו. גני ממלכתי דתי'
ZTXT_NEW = ('בכרטיס של כל גן מופיע אזור הרישום שלו לפי רשימת העירייה, גם כשהגן עצמו נמצא באזור אחר. '
            'כשמזינים כתובת, המפה מסמנת את אזור הרישום שלה. המפה שורטטה לפי רשימות הרחובות ומספרי הבתים, ולכן היא משוערת. '
            'כמה כתובות לא מופיעות ברשימת העירייה (למשל שדרות התקווה, הגליל 1 ו־92), ולהן לא מוצג אזור. גני ממלכתי דתי')
m2 = re.search(r'(<script id="city" type="application/json">)(.*?)(</script>)', s, re.S)
C = json.loads(m2.group(2))
if ZTXT_OLD in C['info'] and 'המפה שורטטה' not in C['info']:
    C['info'] = C['info'].replace(ZTXT_OLD, ZTXT_NEW)
s = s[:m2.start(2)] + json.dumps(C, ensure_ascii=False, separators=(',', ':')) + s[m2.end(2):]
m = re.search(r'(<script id="data" type="application/json">)(.*?)(</script>)', s, re.S)
js = json.dumps(D, ensure_ascii=False, separators=(',', ':'))
s = s[:m.start(2)] + js + s[m.end(2):]
open(F, 'w', encoding='utf-8').write(s)
