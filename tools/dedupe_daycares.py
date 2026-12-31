"""Merge confirmed duplicate daycares in Rishon LeZion, Petah Tikva and Kiryat Ono (5.12.2026).
Changes only the data and city JSON blocks. Idempotent: a merge that was already applied is skipped.
Run from the repository root after any rebuild of these cities (the build scripts do not know about these merges):
    python3 tools/dedupe_daycares.py
Rule: no place is deleted. Two records of the same place become one record that keeps the details of both.
Uncertain cases are left as they are and listed in the project memory file."""
import json, re, sys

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

def text_replace(city, old, new):
    t = json.dumps(city, ensure_ascii=False)
    if new in t:
        return city
    if t.count(old) != 1:
        sys.exit('anchor not found once: ' + old)
    return json.loads(t.replace(old, new))

log = []

# ---- Rishon LeZion ----
path = 'rishon-lezion/index.html'
s, B = load(path)
pts = B['data'][1]['pts']
# 1. "רמת רליהו" (municipal layer 46, ש"י עגנון 14) is the ministry's "רמת אליהו" (symbol 59006, "עגנון ש"י 2714").
#    The ministry house number does not exist; the municipal address and point are kept.
if find(pts, c='daycare', n='רמת רליהו', src='g'):
    e = one(pts, c='daycare', sem='59006')
    g = one(pts, c='daycare', n='רמת רליהו', src='g')
    e['x'], e['y'] = g['x'], g['y']
    e['a'] = 'ש"י עגנון 14 (במשרד החינוך: עגנון ש"י 2714)'
    e['hood'] = g.get('hood') or e.get('hood')
    e.pop('approx', None)
    pts.remove(g)
    log.append('rishon: רמת רליהו -> רמת אליהו 59006')
# 2. "מעון ענת בע"מ" at הכובש 27 (municipal only) appears in the ministry list of 3.12.2026 as symbol 11960, same address.
g = find(pts, c='daycare', n='מעון ענת בע"מ', a='הכובש 27', src='g')
if g:
    g = g[0]
    g.update({'sem': '11960', 'ph': '054-5343226', 'own': 'חוויות בטבע',
              't': 'מעון יום בפיקוח משרד החינוך', 'src': 'e'})
    if not g.get('st'):
        g['st'] = 'רישיון בתוקף'
    log.append('rishon: מעון ענת הכובש 27 + 11960')
B['data'] = (None, B['data'][1])
save(path, s, B)

# ---- Petah Tikva ----
path = 'petah-tikva/index.html'
s, B = load(path)
pts = B['data'][1]['pts']
# 3. "אור בלב", קיבוץ גלויות 31, twice in the municipal private daycares layer (same name, address and phone).
#    One point is at the address (Kiryat Eliezer Peri); the other is 3.6 km away in Neve Oz, next to דגניה 25.
ob = find(pts, c='daycare', n='אור בלב', src='g')
if len(ob) == 2:
    keep = min(ob, key=lambda p: abs(p['x'] - 1123) + abs(p['y'] + 728))  # קבוץ גלויות 31 in the address index
    drop = [p for p in ob if p is not keep][0]
    keep['ph'] = '050-2654684'
    pts.remove(drop)
    B['city'] = (None, text_replace(B['city'][1], '27 מעונות מופיעים רק בנתוני העירייה', '26 מעונות מופיעים רק בנתוני העירייה'))
    log.append('petah-tikva: אור בלב x2 -> 1')
B['data'] = (None, B['data'][1])
save(path, s, B)

# ---- Kiryat Ono ----
path = 'kiryat-ono/index.html'
s, B = load(path)
pts = B['data'][1]['pts']
# 4. "בדרך שלנו" (municipal list, no address) has the phone of the ministry's "המשפחתון של סיון ועמית" (17491, ברכה 3).
g = find(pts, c='daycare', n='בדרך שלנו', src='g')
if g:
    e = one(pts, c='daycare', sem='17491')
    e['n'] = 'המשפחתון של סיון ועמית (בדרך שלנו)'
    pts.remove(g[0])
    B['city'] = (None, text_replace(B['city'][1], '5 מעונות מופיעים רק ברשימת המעונות באתר העירייה', '4 מעונות מופיעים רק ברשימת המעונות באתר העירייה'))
    log.append('kiryat-ono: בדרך שלנו -> 17491')
# 5. Same daycare, different house number in the municipal list: both addresses are shown, the point stays.
for sem, a, muni in (('87114', 'ירמיהו 19', 'ירמיהו 13'), ('94862', 'בילינסון 16', 'בילינסון 19')):
    e = one(pts, c='daycare', sem=sem)
    if e['a'] == a:
        e['a'] = a + ' (לפי העירייה: ' + muni + ')'
        log.append('kiryat-ono: address ' + sem)
B['data'] = (None, B['data'][1])
save(path, s, B)


# ---- Modiin (31.12.2026, approved by the owner) ----
path = 'modiin/index.html'
s, B = load(path)
pts = B['data'][1]['pts']
# "מעון ניוטן הנביאים" (municipal list) is the ministry's "ניוטון הנביאים" (symbol 11582): same phone, address and point.
if find(pts, c='daycare', n='מעון ניוטן הנביאים', src='g'):
    e = one(pts, c='daycare', sem='11582')
    g = one(pts, c='daycare', n='מעון ניוטן הנביאים', src='g')
    if e['ph'] != g['ph'] or e['a'] != g['a']:
        sys.exit('Modiin: the two Newton records no longer match')
    pts.remove(g)
    B['city'] = (B['city'][0], text_replace(B['city'][1], '8 מסגרות מופיעות רק ברשימת המעונות', '7 מסגרות מופיעות רק ברשימת המעונות'))
    save(path, s, B)
    log.append('Modiin: ניוטון הנביאים')

print('\n'.join(log) or 'nothing to do')
