"""Rishon LeZion: add and rename daycares from the updated daycare list received on 5.12.2026 (116 rows).
Approved by the user on 14.12.2026. Changes only the data and city JSON blocks of rishon-lezion/index.html.
Idempotent: a record that was already added or renamed is skipped.
Run from the repository root, after tools/dedupe_daycares.py when the city is rebuilt:
    python3 tools/rishon_daycare_list_patch.py
Rules: no place is deleted, no staff names are copied. Records in the portal that are missing from the list stay as they are.
Two daycares with an Education Ministry code (12017, 11667) take their details from the ministry (checked 14.12.2026)."""
import json, math, re, sys

# helpers copied from tools/dedupe_daycares.py (importing it would run its merges)
def load(path):
    s = open(path, encoding='utf-8').read()
    out = {}
    for k in ('data', 'city'):
        m = re.search(r'(<script id="%s" type="application/json">)(.*?)(</script>)' % k, s, re.S)
        if not m:
            sys.exit('block %s not found in %s' % (k, path))
        out[k] = (m, json.loads(m.group(2).replace('<\\/', '</')))
    return s, out

def dump(o, k):  # each block keeps the formatting the build scripts gave it
    sep = (',', ':') if k == 'data' else (', ', ': ')
    return json.dumps(o, ensure_ascii=False, separators=sep).replace('</', '<\\/')

def save(path, s, blocks):
    for k in ('city', 'data'):  # data last is fine: each replacement is located again by its own anchor
        m = re.search(r'(<script id="%s" type="application/json">)(.*?)(</script>)' % k, s, re.S)
        s = s[:m.start(2)] + dump(blocks[k][1], k) + s[m.end(2):]
    open(path, 'w', encoding='utf-8').write(s)

def find(pts, **kw):
    r = [p for p in pts if all(p.get(k) == v for k, v in kw.items())]
    return r

def one(pts, **kw):
    r = find(pts, **kw)
    if len(r) != 1:
        sys.exit('expected one record for %r, found %d' % (kw, len(r)))
    return r[0]


PATH = 'rishon-lezion/index.html'
SRC_KEY = 'l'
SRC_NAME = 'רשימת המעונות העדכנית בעיר, התקבלה ב־5 בדצמבר 2026'
T_LIST = 'מעון יום, לפי רשימת המעונות העדכנית'
ST_NONE = 'לא צוין במקור'  # the list has no licence status; an empty badge looked broken
T_MIN = 'מעון יום בפיקוח משרד החינוך'

# street key in the address index, house number, then the point fields
ADD = [
    ('הורד', '27', {'n': 'קידסלי נרקיסים', 'a': 'הורד 27', 'st': 'רישיון בתוקף', 'ph': '052-4681124',
                     'own': 'ילדות בטבע (ע"ר)', 'sem': '12017', 't': T_MIN, 'src': 'e'}),
    ('הגליל', '35', {'n': 'ילדי ועולמי', 'a': 'הגליל 35', 'st': 'רישיון בתוקף', 'ph': '050-7858483',
                      'own': 'ילדי ועולמי', 'sem': '11667', 't': T_MIN, 'src': 'e'}),
    ('חיה רוזנטל - חביליו', '4', {'n': 'נוריות אנגלית', 'a': 'חיה רוזנטל-חביליו 4'}),
    ('הרב מינץ (בנימין)', '14', {'n': 'הרב מינץ', 'a': 'הרב מינץ 14'}),
    ('חיים חפר', '8', {'n': "גמצ'יק", 'a': 'חיים חפר 8'}),
    ('רוטשילד', '26', {'n': 'צוציכייף', 'a': 'רוטשילד 26'}),
    ('האלמוגים', '22', {'n': 'עולם הילדים', 'a': 'האלמוגים 22'}),
    ('עזרא', '55', {'n': 'בייבי הדסה', 'a': 'עזרא 55'}),
]
# (lookup, new name)
RENAME = [
    ({'sem': '73742'}, 'ילדות מאושרת'),
    ({'c': 'daycare', 'a': 'השקמה 5', 'src': 'g'}, 'הקטנטנים של יעל'),
    ({'c': 'daycare', 'a': 'העסיס 9', 'src': 'g'}, 'גן ועוד (העסיס)'),
]
OLD_NOTE = 'גילאי הגנים: רשימות הגנים באתר העירייה, נאספו ב־5 בדצמבר 2026.'
NEW_NOTE = OLD_NOTE + (' מעונות היום: נוספו ועודכנו לפי רשימת המעונות העדכנית בעיר, שהתקבלה ב־5 בדצמבר 2026.'
                       ' מעונות שמופיעים רק בה מסומנים "לפי רשימת המעונות העדכנית", ולגביהם כתוב "לא צוין במקור" בשדה הרישוי.')

s, B = load(PATH)
data, city = B['data'][1], B['city'][1]
pts = data['pts']

city['src'][SRC_KEY] = SRC_NAME
if NEW_NOTE not in city['info']:
    if OLD_NOTE not in city['info']:
        sys.exit('sources anchor not found')
    city['info'] = city['info'].replace(OLD_NOTE, NEW_NOTE)

def nearest_hood(x, y):
    best = None
    for p in pts:
        if p.get('hood') and p.get('city') == 'r':
            d = math.hypot(p['x'] - x, p['y'] - y)
            if best is None or d < best[0]:
                best = (d, p['hood'])
    return best[1] if best and best[0] < 400 else None

added = 0
for street, num, f in ADD:
    if any(p['c'] == 'daycare' and p['n'] == f['n'] and p['a'] == f['a'] for p in pts):
        continue
    hit = [e for e in data['addr'].get(street, []) if e[0] == num]
    if len(hit) != 1:
        sys.exit('address not found: %s %s' % (street, num))
    x, y = hit[0][1], hit[0][2]
    p = {'c': 'daycare', 'x': x, 'y': y, **f}
    p.setdefault('t', T_LIST)
    p.setdefault('src', SRC_KEY)
    p.setdefault('st', ST_NONE)
    h = nearest_hood(x, y)
    if h:
        p['hood'] = h
    p['city'] = 'r'
    pts.append(p)
    added += 1

renamed = 0
for kw, name in RENAME:
    p = one(pts, **kw)
    if p['n'] != name:
        p['n'] = name
        renamed += 1

save(PATH, s, B)
print('added', added, 'renamed', renamed, 'daycares', sum(1 for p in pts if p['c'] == 'daycare'))
