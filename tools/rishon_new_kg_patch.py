"""Rishon LeZion: add kindergartens that appear in the municipal lists for תשפ״ז but not on the municipal map (GIS).
Approved by the user on 16.12.2026. Changes only the data and city JSON blocks of rishon-lezion/index.html.
Rows: the list rows that tools/kg_ages_patch.py could not match (5.12.2026, raw data in the project files:
נתונים/גילאי-גנים-ראשון-לציון-ראש-העין-05.12.2026.tar.gz). No staff names are kept.
Location: the house number in the city's address index (approx 4, shown as an estimated location on the card);
when the number is missing, the nearest number with the same parity, then the street midpoint.
Skipped, to avoid a second point for the same kindergarten: a row with no name or address, and a row whose number
already belongs to a kindergarten at the same address (probably renamed for תשפ״ז; listed in the project memory).
Idempotent. Run from the repository root, after tools/kg_ages_patch.py when the city is rebuilt:
    python3 tools/rishon_new_kg_patch.py
"""
import json, math, re, sys

PATH = 'rishon-lezion/index.html'
SRC_KEY = 'k'
SRC_NAME = 'רשימות הגנים לתשפ״ז באתר העירייה'
MEG = {'m': 'ממלכתי', 'r': 'חינוך ממלכתי דתי', 'k': 'מוכר לא רשמי', 'h': 'חרדי / חב"ד'}
ROWS = [
    ('m', '664', '4,5', False, 'אורנית', 'הרמטכ"לים 4'),
    ('m', '671', '4,5', False, 'אלון', 'הלוחמות 12'),
    ('m', '256', '3', True, 'בית על העץ', 'התירוש 6'),
    ('m', '774', '4,5', False, 'גן', ''),
    ('m', '165', '3,4', False, 'דוכיפת', 'אברבנאל 41'),
    ('m', '659', '3,4', False, 'דולב', 'הבה"דים 1'),
    ('m', '779', '3', False, 'דפנה (גן חברתי)', 'הרמטכ"לים 8'),
    ('m', '683', '5', False, 'חטיבה צעירה מישור הנוף', 'יהושע גיבשטיין 31'),
    ('m', '684', '5', False, 'חטיבה צעירה מישור הנוף', 'יהושע גיבשטיין 31'),
    ('m', '', '5', False, 'חטיבה צעירה נווה עו"ז', 'מרים 2'),
    ('m', '689', '5', False, 'חטיבה צעירה פרס נובל', 'מעגל השלום 2 (בי"ס פרס נובל)'),
    ('m', '778', '4,5', False, 'חיפושית', 'סמילנסקי 34'),
    ('m', '663', '3,4', False, 'חמנייה', 'אלי יבלון 12'),
    ('m', '675', '4,5', False, 'חרוב פלאים (גן חברתי)', 'אבא הלל סילבר 23'),
    ('m', '715', '4,5', False, 'יסמין', 'חיה רוזנטל 4'),
    ('m', '706', '3,4', False, 'מרגנית', 'אלי יבלון 12'),
    ('m', '704', '4,5', False, 'נופר', 'אלי יבלון 12'),
    ('m', '772', '4,5', False, 'נרקיס', 'אלי יבלון 19'),
    ('m', '665', '3,4', False, 'סיגליות', 'הבה"דים 1'),
    ('m', '668', '4,5', False, 'סיתוונית', 'אלי יבלון 12'),
    ('m', '641', '3,4', False, 'סמדר', 'הצבר 54'),
    ('m', '653', '3,4', False, 'עט המתנה', 'מרים בן פורת 2'),
    ('m', '646', '3,4', False, 'פיקוס', 'אלי יבלון 8'),
    ('m', '655', '3,4', False, 'פעמונית', 'הרמטכ"לים 4'),
    ('m', '666', '4,5', False, 'פרג', 'הבה"דים 1'),
    ('m', '51', '3,4', False, 'ריח של שוקולד', 'גן יבנה 3'),
    ('m', '771', '3,4', False, 'רקפת', 'אלי יבלון 19'),
    ('m', '660', '4,5', False, 'שיזף', 'הבה"דים 1'),
    ('m', '647', '4,5', False, 'שיטה', 'אלי יבלון 8'),
    ('m', '716', '3,4', False, 'תלתן', 'חיה רוזנטל 4'),
    ('r', '702', '4,5', False, 'אתרוג', 'הרמטכ"לים 4'),
    ('r', '631', '3,4', False, 'בצל אילן פורח (גן חברתי)', 'אבא הלל סילבר 23'),
    ('r', '633', '3,4', False, 'גפן', 'הצבר 9'),
    ('r', '703', '3', False, 'הדס', 'הרמטכ"לים 4'),
    ('r', '674', '5', False, 'חלום עליכם (גן חברתי)', 'אבא הלל סילבר 23'),
    ('r', '429', '4,5', False, 'כחול ולבן', 'ויניק 39'),
    ('r', '428', '3,4', False, 'סוכת שלום', 'ויניק 39'),
    ('r', '23', '3,4', False, 'פרפר נחמד', 'ביל"ו 2'),
    ('r', '438', '3', False, 'שיר המעלות', 'אפרים קישון 14'),
    ('k', '505', '3,4,5', False, 'חדר ראשון בנים', 'יהודה הלוי 8'),
    ('k', '364', '3', False, 'מגן אברהם בנים', 'ארנון ומשה 7'),
    ('k', '277', '4', False, 'מגן אברהם בנים', 'אלתרמן 1'),
    ('k', '504', '3,4,5', False, 'מעיין', 'תורה ועבודה 30 ראשון לציון'),
    ('h', '170', '4,5', False, 'בני מנחם חב"ד בנים (בוגרים)', 'מורדי הגטאות 58'),
    ('h', '80', '3,4', False, 'בני מנחם חב"ד בנים (צעירים)', 'מורדי הגטאות 58'),
]

OLD_NOTE = 'גילאי הגנים: רשימות הגנים באתר העירייה, נאספו ב־5 בדצמבר 2026.'
NEW_NOTE = OLD_NOTE + (' גנים שמופיעים ברשימות ולא במפת העירייה (בעיקר בנוריות ובנרקיסים) נוספו לפי הכתובת שברשימה,'
                       ' ובכרטיס שלהם כתוב שהמיקום משוער.')

def load(path):
    s = open(path, encoding='utf-8').read()
    out = {}
    for k in ('data', 'city'):
        m = re.search(r'(<script id="%s" type="application/json">)(.*?)(</script>)' % k, s, re.S)
        if not m:
            sys.exit('block %s not found' % k)
        out[k] = json.loads(m.group(2).replace('<\\/', '</'))
    return s, out

def save(path, s, B):
    for k in ('city', 'data'):
        sep = (',', ':') if k == 'data' else (', ', ': ')
        m = re.search(r'(<script id="%s" type="application/json">)(.*?)(</script>)' % k, s, re.S)
        s = s[:m.start(2)] + json.dumps(B[k], ensure_ascii=False, separators=sep).replace('</', '<\\/') + s[m.end(2):]
    open(path, 'w', encoding='utf-8').write(s)

def toks(s):
    s = re.sub(r'[()"\'״׳\-]', ' ', s)
    return sorted(re.sub(r'[יו]', '', w) for w in s.split() if w)

def split_addr(a):
    a = re.sub(r'\(.*?\)|ראשון לציון', '', a).strip()
    m = re.match(r'(.*?)\s*(\d+)\s*$', a)
    return (m.group(1).strip(), m.group(2)) if m else (a, '')

def norm(s):
    return re.sub(r'[\s"\'״׳\-יו]', '', s or '')

s, B = load(PATH)
data, city = B['data'], B['city']
pts, A = data['pts'], data['addr']
keys = {k: toks(k) for k in A}

def street_key(st):
    t = toks(st)
    exact = [k for k, v in keys.items() if v == t]
    if len(exact) == 1:
        return exact[0]
    sub = [k for k, v in keys.items() if set(t) <= set(v)]
    return sub[0] if len(sub) == 1 else None

HOW = {}

def locate(a):
    st, no = split_addr(a)
    k = street_key(st)
    if not k:
        return None
    e = A[k]
    hit = [x for x in e if x[0] == no]
    if hit:
        HOW[a] = 'exact'
        return hit[0][1], hit[0][2]
    if no.isdigit():
        same = [x for x in e if x[0].isdigit() and int(x[0]) % 2 == int(no) % 2]
        if same:
            x = min(same, key=lambda x: abs(int(x[0]) - int(no)))
            if abs(int(x[0]) - int(no)) <= 6:
                HOW[a] = 'near ' + x[0]
                return x[1], x[2]
    HOW[a] = 'street ' + k
    xs = [x[1] for x in e]; ys = [x[2] for x in e]
    return round(sum(xs) / len(xs)), round(sum(ys) / len(ys))

def nearest_hood(x, y):
    best = min((math.hypot(p['x'] - x, p['y'] - y), p['hood']) for p in pts if p.get('hood') and p.get('city') == 'r')
    return best[1] if best[0] < 400 else None

gans = [p for p in pts if p['c'] == 'gan']
added, skipped, noloc = [], [], []
for sec, num, age, new, n, a in ROWS:
    if not n or not a:
        skipped.append((num, n, a, 'אין שם או כתובת')); continue
    name = n if n.startswith('גן ') or n.startswith('חטיבה') else 'גן ' + n
    if any(p['n'] == name and p.get('num') == num and p.get('src') == SRC_KEY for p in gans):
        continue  # already added
    same = [p for p in gans if num and p.get('num') == num and split_addr(p.get('a', ''))[1] == split_addr(a)[1]
            and norm(split_addr(p.get('a', ''))[0]) == norm(split_addr(a)[0])]
    if same:
        skipped.append((num, n, a, 'באותה כתובת כבר יש גן עם אותו מספר: ' + same[0]['n'])); continue
    loc = locate(a)
    if not loc:
        noloc.append((num, n, a)); continue
    x, y = loc
    p = {'c': 'gan', 'x': x, 'y': y, 'n': name, 'num': num, 'a': re.sub(r'\s*ראשון לציון\s*$', '', a), 'meg': MEG[sec],
         'age': age, 'approx': 4, 'src': SRC_KEY}
    h = nearest_hood(x, y)
    if h:
        p['hood'] = h
    p['city'] = 'r'
    pts.append(p); gans.append(p); added.append(name)

city['src'][SRC_KEY] = SRC_NAME
if NEW_NOTE not in city['info']:
    if OLD_NOTE not in city['info']:
        sys.exit('sources anchor not found')
    city['info'] = city['info'].replace(OLD_NOTE, NEW_NOTE)
save(PATH, s, B)
print('added', len(added), 'gans now', sum(1 for p in pts if p['c'] == 'gan'))
print('skipped', len(skipped)); [print('  ', *r) for r in skipped]
print('no location', noloc)
print({k: v for k, v in HOW.items() if v != 'exact'})
