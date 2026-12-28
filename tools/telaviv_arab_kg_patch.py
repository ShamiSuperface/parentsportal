"""Tel Aviv-Yafo, 28.12.2026: kindergartens of Arab education that the municipal map layer lacks or labels wrongly.
- Ten recognised, unofficial classes in Yafo. Names and symbols: the Education Ministry's list of institutions (5.10.2026, read through
  babiesmall.co.il). Addresses and phones: the pages of the symbols at allschool.co.il (7.9.2023). Points: GovMap, and for Tabeetha the
  municipal address point. No source gives their ages. The phone listed for the Orthodox kindergarten is a Jerusalem number: left out.
- The kindergartens ידע and ירון: the map layer says ממלכתי, the city's kindergarten list and the ministry say Arab education.
Idempotent. Run from the repository root after every rebuild of Tel Aviv, then sync_cities.py: python3 tools/telaviv_arab_kg_patch.py"""
import json, re, sys

F = 'tel-aviv/index.html'
MEG = 'ממלכתי ערבי, מוכר שאינו רשמי'
ZN = 'לא חל. נרשמים ישירות במוסד'
#        name, symbol, address, phone, x, y, neighbourhood is taken from the nearest place
NEW = [
    ('גן פרר 1', '549592', 'יפת 23', '03-6821890', -3453, -3048),
    ('גן פרר 2', '563817', 'יפת 23', '03-6821890', -3453, -3048),
    ('גן פרר 3', '563825', 'יפת 23', '03-6821890', -3453, -3048),
    ('גן פרר 03', '563833', 'יפת 23', '03-6821890', -3453, -3048),
    ('גן פרר 04', '563841', 'יפת 23', '03-6821890', -3453, -3048),
    ('גן טרה סנטה 01', '550061', 'יפת 80', '03-6824828', -3553, -3712),
    ('גן טרה סנטה 02', '550079', 'יפת 80', '03-6824828', -3553, -3712),
    ('הגן האורתודוקסי 10', '563718', 'יפת 40', '', -3522, -3192),
    ('הגן האורתודוקסי 20', '563726', 'יפת 40', '', -3522, -3192),
    ('גן בית ספר טביטה', '239806', 'יפת 21', '03-6821581', -3422, -3000),
]
RELABEL = {('גן ידע', 'מעפילי סלואדור 11'), ('גן ירון', 'מעפילי סלואדור 11')}
ABOUT = ('   <li>10 כיתות גן ביפו שהן מוכרות ולא רשמיות: פרר, טרה סנטה, הגן האורתודוקסי וטביטה, ממאגר משרד החינוך. הגילאים לא פורסמו, '
         'ונרשמים ישירות במוסד. גנים לא רשמיים אחרים בעיר מופיעים רק בחלקם.</li>\n')
ANCHOR = '   <li>אזור הרישום לפי הכתובת שלכם: ממלכתי, ממלכתי־דתי וממלכתי ערבי.</li>\n'

def block(s, bid):
    m = re.search(r'<script id="%s" type="application/json">(.*?)</script>' % bid, s, re.S)
    return m[1], json.loads(m[1])

dump = lambda o: json.dumps(o, ensure_ascii=False, separators=(',', ':'))
s = open(F, encoding='utf-8').read()
raw, d = block(s, 'data')
new = raw

done = 0
for p in d['pts']:
    if p['c'] == 'gan' and (p['n'], p.get('a')) in RELABEL:
        done += 1
        if p['meg'] != 'ממלכתי ערבי':
            old = dump(p)
            if new.count(old) != 1:
                sys.exit(f'point found {new.count(old)} times: {p}')
            new = new.replace(old, dump({**p, 'meg': 'ממלכתי ערבי'}))
if done != len(RELABEL):
    sys.exit(f'{done} of {len(RELABEL)} kindergartens to relabel were found')

have = {p.get('num') for p in d['pts'] if p['c'] == 'gan'}
near = lambda x, y: min((p for p in d['pts'] if p.get('hood')), key=lambda p: (p['x'] - x) ** 2 + (p['y'] - y) ** 2)['hood']
add = []
for n, sem, a, ph, x, y in NEW:
    if sem not in have:
        p = {'c': 'gan', 'x': x, 'y': y, 'n': n, 'a': a, 'num': sem, 'meg': MEG, 'ph': ph, 'src': 'i', 'zn': ZN, 'city': 'r', 'hood': near(x, y)}
        add.append({k: v for k, v in p.items() if v})
if add:
    last = dump([p for p in json.loads(new)['pts'] if p['c'] == 'gan'][-1])
    if new.count(last) != 1:
        sys.exit('the last kindergarten is not unique in the text')
    new = new.replace(last, last + ',' + ','.join(map(dump, add)))
json.loads(new)
s = s.replace(raw, new)

raw, cfg = block(s, 'city')
if 'i' not in cfg['src']:
    e = '"e": "' + cfg['src']['e'] + '"'
    if raw.count(e) != 1:
        sys.exit('source list not found')
    s = s.replace(raw, raw.replace(e, e + ', "i": "משרד החינוך, מאגר מוסדות החינוך"'))
raw, cfg = block(s, 'city')
if ABOUT not in cfg['info']:
    q = lambda t: json.dumps(t, ensure_ascii=False)[1:-1].replace('</', '<\\/')
    if raw.count(q(ANCHOR)) != 1:
        sys.exit('anchor in the about text not found')
    s = s.replace(raw, raw.replace(q(ANCHOR), q(ABOUT + ANCHOR)))
block(s, 'city')
open(F, 'w', encoding='utf-8').write(s)
print('added', len(add), 'total kindergartens', sum(p['c'] == 'gan' for p in block(s, 'data')[1]['pts']))
