"""Fill data gaps found after the first builds (5.12.2026), on top of the built pages.

Run from the repository root, after any rebuild of Kiryat Ono or Modi'in (and after tools/dedupe_daycares.py):
    python3 tools/shelters_addr_patch.py RAW

RAW holds:
- ko_govmap.txt: GovMap address search (www.govmap.gov.il/api/search-service/autocomplete), one query per street
  "<street> קרית אונו", then the same with the digits 1-9 for long streets. One line per GovMap street name:
  "name|n,x,y n,dx,dy ...", metres around the Kiryat Ono centre (32.0605, 34.8565), the first point absolute and the
  rest as deltas. n is a house number, or * for the street midpoint.
- modiin_shelters.txt: municipal GIS of Modi'in-Maccabim-Re'ut, layer GeoShelter102023
  (https://webgis.modiin.muni.il/arcgis/rest/services/GeoShelter102023/FeatureServer/0, outSR 4326).
  "number|place|neighbourhood|type|lat|lon", type 1 = מקלט, 2 = מחסה ציבורי.

Kiryat Ono shelters: the list on the municipal page "מקלטים ציבוריים בעיר"
(https://www.kiryatono.muni.il/מקלטים-ציבוריים-בעיר/, read 5.12.2026), copied below. The page has addresses only,
so each shelter is placed by house number in the address index, by a nearby house number, or at the street midpoint,
and the card says which. Places are never deleted: an OpenStreetMap shelter within 60 m of a municipal one is enriched
with the municipal details instead of being duplicated.
"""
import json, math, os, re, sys

RAW = sys.argv[1]
LAT_MOD, LON_MOD = None, None


def read_page(slug):
    return open(os.path.join(slug, 'index.html'), encoding='utf-8').read()


def get_block(s, bid):
    m = re.search(r'<script id="%s" type="application/json">(.*?)</script>' % bid, s, re.S)
    return json.loads(m.group(1).replace('<\\/', '</'))


def put_block(s, bid, obj):
    content = json.dumps(obj, ensure_ascii=False, separators=(',', ':')) if bid == 'data' else json.dumps(obj, ensure_ascii=False)
    pat = re.compile(r'(<script id="%s" type="application/json">)(.*?)(</script>)' % bid, re.S)
    assert len(pat.findall(s)) == 1, bid
    return pat.sub(lambda m: m.group(1) + content.replace('</', '<\\/') + m.group(3), s)


def sub_once(text, old, new):
    if new in text:
        return text
    assert text.count(old) == 1, old[:60]
    return text.replace(old, new)


def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m.group(1)), m.group(2)) if m else (10 ** 6, h)


def norm(s):
    s = s.replace('״', '"').replace('׳', "'").replace('-', ' ').replace('.', ' ')
    s = re.sub(r'^(שדרות|שד\'|רחוב|רח\')\s+', '', s.strip())
    return re.sub(r'\s+', ' ', s.replace('"', '').replace("'", '')).strip()


# ---------------------------------------------------------------- Kiryat Ono
s = read_page('kiryat-ono')
d = get_block(s, 'data')
city = get_block(s, 'city')

gv = {}
for line in open(os.path.join(RAW, 'ko_govmap.txt'), encoding='utf-8').read().split('\n'):
    name, rest = line.split('|', 1)
    pts, px, py = [], 0, 0
    for i, tok in enumerate(rest.split(' ')):
        n, x, y = tok.split(',')
        x, y = int(x), int(y)
        if i:
            x, y = px + x, py + y
        px, py = x, y
        pts.append((n, x, y))
    gv[name] = pts

existing = set(d['addr']) | set(d['streets'])
by_norm = {}
for k in existing:
    by_norm.setdefault(norm(k), k)
# GovMap names that norm() cannot tie to the portal's spelling (checked by hand on the map, 5.12.2026)
ALIAS = {'איילון עמק': 'איילון', 'אילון עמק': 'איילון', 'אילון': 'איילון', 'עמק ורדים': 'עמק הורדים',
         'אמיל זולה': 'אמיל זולא', 'זולה אמיל': 'אמיל זולא', 'הר חרמון': 'הר החרמון', 'הר כרמל': 'הר הכרמל',
         'יגאל האלון': 'יגאל אלון', 'אלון': 'יגאל אלון', 'אהרונסון': 'אהרון אהרונסון', 'אצל': 'אצ"ל',
         'ארלזרוב': 'ארלוזורוב', 'גורדון': 'א.ד. גורדון', 'ביטחון': 'הבטחון', 'בילינסון': 'בלינסון',
         'הציבעוני': 'הצבעוני', 'השקמה': 'השיקמה', 'השלוש': 'השלושה', 'וינגיט': 'וינגייט', 'הלחי': 'לח"י',
         'מלצט': "מלצ'ט", 'מייסדים': 'המייסדים', 'מעגל': 'המעגל', 'פרדס': 'הפרדס', 'פינקס': 'פנקס',
         'קורצאק': "יאנוש קורצ'ק", 'שטרניחובסקי': 'טשרניחובסקי', 'צבא ההגנה לישראל': 'צה"ל', 'הגנה': 'ההגנה',
         'הדר': 'ההדר', 'סנה': 'משה סנה', 'סנש': 'חנה סנש', 'שוחט': 'מניה שוחט', 'שדה': 'יצחק שדה',
         'ברלב': 'חיים ברלב', 'הולצברג': 'שמחה הולצברג', 'לוין': 'מיכאל לוין', 'וולך': 'מיכאל וולך',
         'גאון': 'סעדיה גאון', 'עגנון': 'ש"י עגנון', 'הלוי': 'יהודה הלוי', 'יהודית': 'שדרות יהודית',
         'היהודית': 'שדרות יהודית', 'האיריס': 'איריס', 'אורן': 'האורן', 'י\'ם': 'ירושלים',
         'דבורה': 'דוד דבורה', 'הרימון': 'רימון', 'הרצפלד': 'אברהם הרצפלד', 'טוב': 'משה אהרן טוב', 'איתן': 'רפאל איתן', 'ברכה': 'ברכה פולד', 'יצחק': None, 'המודיעין': 'מודיעין', 'הס': 'משה הס',
         'בזל': 'סמטת בזל', 'נורדאו': 'שדרות נורדאו', 'המצדה': 'מצדה', 'עמק אלה': 'עמק האלה', 'אלה עמק': 'עמק האלה',
         'ירדן עמק': 'עמק הירדן', 'הרמה': 'רמה', 'קק"ל': 'שדרות קק"ל', 'הנביאים': 'שדרות הנביאים', 'מגינים': 'המגנים'}


def target(name):
    if name in ALIAS:
        return ALIAS[name]
    if name in existing:
        return name
    return by_norm.get(norm(name), name)


mid = {}
added, new_streets, skipped = 0, [], []
for name, pts in gv.items():
    t = target(name)
    if t is None:
        skipped.append(name)
        continue
    for n, x, y in pts:
        if n == '*':
            mid.setdefault(t, (x, y))
            continue
        cur = d['addr'].setdefault(t, [])
        if any(h == n for h, _, _ in cur):
            continue
        cur.append([n, x, y])
        added += 1
    if t not in existing:
        new_streets.append((name, t))
for k in list(d['addr']):
    if not d['addr'][k]:
        del d['addr'][k]
    else:
        d['addr'][k].sort(key=lambda r: numkey(r[0]))
for k in list(d['streets']):
    if k in d['addr']:
        del d['streets'][k]
for t, xy in mid.items():
    if t not in d['addr'] and t not in d['streets']:
        d['streets'][t] = list(xy)
print('kiryat-ono address index: added', added, 'numbers; streets with numbers', len(d['addr']),
      'numbers', sum(len(v) for v in d['addr'].values()), 'streets w/o numbers', len(d['streets']))
print('  new street names:', new_streets)
print('  skipped:', skipped)


def geocode(street, num=None):
    """(x, y, approx): approx None = exact house number, 2 = nearby number with the same parity, 3 = street midpoint."""
    st = target(street)
    rows = d['addr'].get(st, [])
    if num is not None:
        for h, x, y in rows:
            if h == str(num):
                return x, y, None
        same = [(abs(numkey(h)[0] - num), x, y) for h, x, y in rows if numkey(h)[0] % 2 == num % 2 and numkey(h)[0] < 10 ** 6]
        if same:
            dd, x, y = min(same)
            if dd <= 6:
                return x, y, 2
    if st in mid:
        return mid[st][0], mid[st][1], 3
    if st in d['streets']:
        return d['streets'][st][0], d['streets'][st][1], 3
    if rows:
        xs = sorted(r[1] for r in rows)
        ys = sorted(r[2] for r in rows)
        return xs[len(xs) // 2], ys[len(ys) // 2], 3
    raise SystemExit('no location for %s %s' % (street, num))


# (name, address shown, street, number or None, note)
KO = [
    ('מקלט ציבורי HUB ONO', "תנועת המרי 2א'", 'תנועת המרי', 2, ''),
    ('מקלט ציבורי', 'שדרות קק"ל 31', 'שדרות קק"ל', 31, ''),
    ('מקלט ציבורי', 'סוקולוב 8', 'סוקולוב', 8, ''),
    ('מקלט ציבורי', 'ש"י עגנון 17', 'ש"י עגנון', 17, ''),
    ('מקלט ציבורי', 'יהואש', 'יהואש', None, ''),
    ('מקלט ציבורי', 'שלמה המלך 28', 'שלמה המלך', 28, ''),
    ('2 מקלטים ציבוריים בגינת אחאב', 'אחאב 2', 'אחאב', 2, 'שני מקלטים בגינת אחאב, לפי העירייה'),
    ('מקלט ציבורי', 'רש"י 8', 'רש"י', 8, ''),
    ('מקלט ציבורי', 'שדרות יהודית 8', 'שדרות יהודית', 8, ''),
    ('מקלט ציבורי', 'הרימון', 'רימון', None, ''),
    ('מקלט ציבורי', 'המעפילים', 'המעפילים', None, ''),
    ('מקלט ציבורי', 'ישעיהו 3', 'ישעיהו', 3, ''),
    ('מקלט ציבורי, רחבת דרכטן', 'הנשיא 57', 'הנשיא', 57, ''),
    ('מקלט ציבורי', 'פנקס, בצמוד למגרש הכדורגל', 'פנקס', None, ''),
    ('מקלטים ציבוריים', 'שטרן 1, 2, 4, 5, 6', 'יאיר שטרן', 1, 'מקלטים ליד הבתים שטרן 1, 2, 4, 5 ו־6, לפי העירייה'),
    ('מקלט, בית ספר ניר', 'יהודה המכבי 8', 'יהודה המכבי', 8, ''),
    ('מקלט, בית ספר שילה', 'פנקס 38', 'פנקס', 38, ''),
    ('מקלט, בית ספר שרת', 'ההדר 10', 'ההדר', 10, ''),
    ('מקלט, חטיבת בן צבי', 'הזמיר 1', 'הזמיר', 1, ''),
    ('מקלט, בית הספר הדמוקרטי', 'וינגייט 22', 'וינגייט', 22, ''),
    ('מקלט, אביגדור ורשה', 'נחל גמלא 10', 'נחל גמלא', 10, ''),
    ('מקלט, תיכון קציר', 'הזמיר 1', 'הזמיר', 1, ''),
    ('מקלט, בית ספר בראשית', 'החבצלת 1', 'החבצלת', 1, ''),
    ('מקלט, בית ספר רונה רמון', 'שולמית אלוני 3', 'שולמית אלוני', 3, ''),
    ('מקלט, בית ספר יעקב כהן', 'יצחק רבין 11', 'יצחק רבין', 11, ''),
    ('מקלט, בית ספר גולדה מאיר', 'נאווה סמל', 'נאווה סמל', None, ''),
    ('מקלט, בית ספר רימונים', 'בר יהודה 22', 'בר יהודה', 22, ''),
    ('מקלט, בית ספר עלומים', 'הפרדס 6', 'הפרדס', 6, ''),
    ('מקלט, חטיבת פרס', 'בר יהודה 1', 'בר יהודה', 1, ''),
    ('מקלט, חטיבת שז"ר', 'נהר הירדן 6', 'נהר הירדן', 6, ''),
]
# Protected spaces (מיגוניות), placed at the park they serve.
MIG = [('פארק רייספלד', 'בחניית הפארק'), ('פארק מכבית', ''), ('פארק צה"ל', 'לכיוון רחוב הזית'),
       ('ספורטק קריית אונו', 'בחנייה')]


def place(p):
    """Add p, or enrich an OpenStreetMap shelter within 60 m (never delete)."""
    for q in d['pts']:
        if q['c'] == 'shelter' and q.get('src') == 'o' and math.hypot(q['x'] - p['x'], q['y'] - p['y']) < 60:
            # Same shelter: keep the mapped OpenStreetMap position, which is better than an address guess.
            q.update({k: v for k, v in p.items() if k not in ('x', 'y', 'approx')})
            q.pop('approx', None)
            q['t'] += '. המיקום לפי OpenStreetMap'
            return 'merged'
    d['pts'].append(p)
    return 'added'


res = {}
done = any(q['c'] == 'shelter' and q.get('src') == 'g' for q in d['pts'])
for n, a, st, num, note in ([] if done else KO):
    x, y, ap = geocode(st, num)
    p = {'c': 'shelter', 'x': x, 'y': y, 'n': n, 'a': a,
         't': note or ('מקלט ציבורי במוסד חינוך, לפי העירייה' if n.startswith('מקלט, ') else 'מקלט ציבורי, לפי העירייה'),
         'src': 'g', 'city': 'r'}
    if ap:
        p['approx'] = ap
    r = place(p)
    res[r] = res.get(r, 0) + 1
gardens = {q['n']: q for q in d['pts'] if q['c'] == 'garden'}
for park, where in ([] if done else MIG):
    g = gardens[park]
    p = {'c': 'shelter', 'x': g['x'], 'y': g['y'], 'n': 'מיגונית, ' + park, 'a': (park + (', ' + where if where else '')),
         't': 'מיגונית, לפי העירייה. לפי פיקוד העורף מיגונית איננה מרחב מוגן תקני', 'lv': 'מיגונית', 'src': 'g', 'city': 'r'}
    r = place(p)
    res[r] = res.get(r, 0) + 1
print('kiryat-ono shelters:', res, 'total shelters', sum(1 for q in d['pts'] if q['c'] == 'shelter'),
      'approx', sum(1 for q in d['pts'] if q['c'] == 'shelter' and q.get('approx')))

info = city['info']
info = sub_once(info, '<li>מקלטים, רק אלה שמופיעים ב־OpenStreetMap.</li>',
                '<li>מקלטים ציבוריים ומיגוניות, לפי רשימת העירייה.</li>')
old = re.search(r'<li>לפי אתר העירייה יש בעיר 15 מקלטים ציבוריים.*?</li>', info)
if old:
    info = info.replace(old.group(0), '<li>המקלטים והמיגוניות לפי רשימת העירייה: 16 מקלטים ציבוריים, 15 מקלטים במוסדות חינוך ו־5 מיגוניות. ברשימה יש רק כתובות, ולכן חלק מהמקלטים ממוקמים לפי מספר בית סמוך או לפי הרחוב, וזה מצוין בכרטיס. המיגונית בפארק אביבה ורשה לא מוצגת, כי לא נמצא לה מיקום. 4 מקלטים נוספים מגיעים מ־OpenStreetMap. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>')
info = sub_once(info, '<li>חיפוש כתובת: לחלק מהרחובות אין בפורטל מספרי בתים, ואז הבית ממוקם באמצע הרחוב והמרחקים משוערים. אפשר לסמן את הבית על המפה במקום זה.</li>',
                '<li>חיפוש כתובת: מספרי הבתים מגיעים מחיפוש הכתובות של GovMap. לרחובות שאין להם מספרים, הבית ממוקם באמצע הרחוב והמרחקים משוערים. אפשר לסמן את הבית על המפה במקום זה.</li>')
info = sub_once(info, 'מפת הגינות והפארקים ופרטי הקשר.', 'מפת הגינות והפארקים, רשימת המקלטים והמיגוניות ופרטי הקשר.')
info = sub_once(info, 'GovMap (מיקום לפי כתובת לגנים ולמעונות)', 'GovMap (מספרי בתים, ומיקום לפי כתובת לגנים, למעונות ולמקלטים)')
info = sub_once(info, 'למערכת ה־GIS של העירייה אין מידע פתוח על גנים, מעונות, גינות או מקלטים. הנתונים נאספו ב־3 בדצמבר 2026.',
                'למערכת ה־GIS של העירייה אין מידע פתוח על גנים, מעונות, גינות או מקלטים. הנתונים נאספו ב־3 בדצמבר 2026, והמקלטים ומספרי הבתים ב־5 בדצמבר 2026.')
city['info'] = info
s = put_block(s, 'data', d)
s = put_block(s, 'city', city)
open('kiryat-ono/index.html', 'w', encoding='utf-8').write(s)

# ---------------------------------------------------------------- Modi'in-Maccabim-Re'ut
s = read_page('modiin')
d = get_block(s, 'data')
city = get_block(s, 'city')
LAT0, LON0 = city['lat0'], city['lon0']
CO = math.cos(math.radians(LAT0)) * 111320
HOOD = {'מכבים': 'מכבים', 'רעות': 'רעות', 'מע"ר': 'מרכז העיר'}
added = 0
for line in open(os.path.join(RAW, 'modiin_shelters.txt'), encoding='utf-8').read().strip().split('\n'):
    num, place_, hood, typ, lat, lon = line.split('|')
    x, y = round((float(lon) - LON0) * CO), round((float(lat) - LAT0) * 110540)
    kind = 'מקלט ציבורי' if typ == '1' else 'מחסה ציבורי'
    p = {'c': 'shelter', 'x': x, 'y': y, 'n': '%s %s' % (kind, num), 'a': place_.replace(' – ', ', ').replace('"איגלו"', '(איגלו)'),
         't': '%s, %s, לפי העירייה' % (kind, HOOD[hood]), 'src': 'g', 'city': 'r'}
    if any(q['c'] == 'shelter' and q.get('n') == p['n'] for q in d['pts']):
        continue
    d['pts'].append(p)
    added += 1
print('modiin shelters added', added, 'total', sum(1 for q in d['pts'] if q['c'] == 'shelter'))
info = city['info']
info = sub_once(info, '<li>גני שעשועים.</li>\n  </ul>', '<li>גני שעשועים.</li>\n   <li>מקלטים ציבוריים ומחסות במכבים, ברעות ובמרכז העיר, לפי העירייה.</li>\n  </ul>')
old = re.search(r'<li>מקלטים: לא נמצא מקור פתוח.*?</li>', info)
if old:
    info = info.replace(old.group(0), '<li>המקלטים לפי מפת המקלטים של העירייה: 39 מקלטים ציבוריים במכבים וברעות ו־3 מחסות ציבוריים במרכז העיר. בשאר השכונות לא פורסמו מקלטים ציבוריים, כי רוב הבתים בנויים עם ממ״ד. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה, מוקד 106.</li>')
info = sub_once(info, 'מגרשי מבני ציבור ושטחים ירוקים.', 'מגרשי מבני ציבור, שטחים ירוקים ומפת המקלטים.')
info = sub_once(info, 'הנתונים נאספו ב־4 בדצמבר 2026.</p>', 'הנתונים נאספו ב־4 בדצמבר 2026, והמקלטים ב־5 בדצמבר 2026.</p>')
city['info'] = info
s = put_block(s, 'data', d)
s = put_block(s, 'city', city)
open('modiin/index.html', 'w', encoding='utf-8').write(s)
