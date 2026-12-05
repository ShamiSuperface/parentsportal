"""Kindergarten ages for Rishon LeZion and Rosh HaAyin (5.12.2026). Data blocks and city text only.

Usage: python3 tools/kg_ages_patch.py RAW_DIR
RAW_DIR (project files: נתונים/גילאי-גנים-ראשון-לציון-ראש-העין-05.12.2026.tar.gz):
  rishon-list.txt              all 292 rows of the municipal lists (ממלכתי, ממלכתי דתי, מוכש"ר, חרדי/חב"ד),
                               https://www.rishonlezion.muni.il/Residents/Education/Kindergardens/Pages/Citykindergartens*.aspx
                               format: section,gan number,ages[N new|A supra-zonal|Z new],first 3 letters of name ; ...
  rishon-unmatched-full.txt    full name and address for rows whose number does not match the GIS by name
  roshhaayin-torani.tsv        Torani kindergartens with ages, from the 2026-2027 registration booklet (pp. 19-20):
                               https://www.rosh-haayin.muni.il/uploads/n/1768226451.6916.pdf
No staff names are kept (the municipal tables list them; they were not copied).
Safe to run again: it only sets 'age' on matched kindergartens and replaces fixed sentences.
"""
import json, re, sys, collections
RAW = sys.argv[1]
AGE = {'3': '3', '34': '3,4', '45': '4,5', '4': '4', '5': '5', '345': '3,4,5', '5c': '5'}

def blk(s, bid):
    m = re.search(r'(<script id="%s" type="application/json">)(.*?)(</script>)' % bid, s, re.S)
    return m, json.loads(m.group(2).replace('<\\/', '</'))

def put(s, m, obj):
    txt = json.dumps(obj, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    return s[:m.start(2)] + txt + s[m.end(2):]

def core(n):
    n = re.sub(r'\([^)]*\)', '', n)
    n = re.sub(r'^גן\s+', '', n.strip())
    n = n.replace('ברוח המונטסורי', '').replace('ברוח  מונטסורי', '').replace('- ברוח המונטסורי', '')
    return re.sub(r'[\s"\'״׳\-יו]', '', n)

def street(a):
    a = re.sub(r'\(.*?\)|ראשון לציון', '', a or '')
    m = re.match(r'\s*(.*?)\s*(\d+)', a)
    return (re.sub(r'[\s"\'״׳\-יו]', '', m.group(1)), m.group(2)) if m else (re.sub(r'[\s"\'״׳\-יו]', '', a), '')

def stream(sec, meg):
    meg = meg or ''
    if sec == 'm': return meg == 'ממלכתי'
    if sec == 'r': return 'דתי' in meg
    if sec == 'k': return meg in ('', 'מוכר לא רשמי', 'ממלכתי שאינו רשמי')
    return 'חבד' in meg or 'חרדי' in meg

def rishon(pts, info):
    rows = []
    for r in open(RAW + '/rishon-list.txt', encoding='utf-8').read().strip().split(';'):
        sec, num, ag, nm = r.split(',', 3)
        rows.append({'sec': sec, 'num': num, 'age': AGE[re.sub(r'[NAZ]$', '', ag)], 'new': ag.endswith('N'), 'pre': nm.split('@')[0][:3],
                     'n': nm.split('@')[0], 'a': nm.split('@')[1] if '@' in nm else ''})
    full = {}
    for r in open(RAW + '/rishon-unmatched-full.txt', encoding='utf-8').read().strip().split(';'):
        k, n, a = r.split('|')
        full[k[1:]] = (n, a)
    for r in rows:
        if r['num'] in full: r['n'], r['a'] = full[r['num']]
    g = [p for p in pts if p['c'] == 'gan' and not p.get('sp')]
    used, res, how = set(), {}, collections.Counter()
    def take(r, p, why):
        used.add(id(p)); res[id(p)] = (p, r['age']); r['done'] = 1; how[why] += 1
        if why != 'A' and '-v' in sys.argv: print('  ', why, r['num'], r['n'], r['a'], '->', p.get('num'), p['n'], p.get('a'), r['age'])
    # A: same gan number and the name starts the same
    for r in rows:
        if not r['num']: continue
        m = [p for p in g if p.get('num') == r['num'] and id(p) not in used and (re.sub(r'^גן\s+', '', p['n']).startswith(r['pre']) or p['n'].startswith(r['pre']))]
        if not m: m = [p for p in g if id(p) not in used and re.match(r'גן %s\b' % r['num'], p['n']) and core(p['n']).endswith(core(r['n']))]
        if len(m) == 1: take(r, m[0], 'A')
    # B: same name (normalized), same street or same house number
    for r in rows:
        if r.get('done') or not r['a']: continue
        c, (st, no) = core(r['n']), street(r['a'])
        m = [p for p in g if id(p) not in used and len(c) > 2 and (core(p['n']) == c or (len(c) > 4 and (c in core(p['n']) or core(p['n']) in c)))
             and (street(p.get('a'))[0] == st or street(p.get('a'))[1] == no)]
        if len(m) == 1: take(r, m[0], 'B')
    # C: same number and same address, renamed; skipped when the name exists elsewhere or the row is a new kindergarten
    for r in rows:
        if r.get('done') or not r['num'] or r['new'] or not r['a']: continue
        c = core(r['n']).lstrip('ה')
        if any(core(p['n']).lstrip('ה') == c for p in g): continue
        m = [p for p in g if id(p) not in used and p.get('num') == r['num'] and street(p.get('a')) == street(r['a']) and stream(r['sec'], p.get('meg'))]
        if len(m) == 1: take(r, m[0], 'C')
    # D: young divisions (חטיבה צעירה, all age 5) at the same school address
    for r in rows:
        if r.get('done') or not r['n'].startswith('חטיבה צעירה') or not r['a']: continue
        for p in g:
            if id(p) not in used and 'חט"צ' in p['n'] and street(p.get('a')) == street(r['a']):
                take(r, p, 'D')
    for p, a in res.values(): p['age'] = a
    left = [r['n'] for r in rows if not r.get('done')]
    print('rishon matched', len(res), dict(how), 'list rows not matched', len(left))
    print('  ', ', '.join(left))
    old = 'בנתוני הגנים של העירייה אין גילאים לכל גן ואין אזורי רישום, ולכן הסינון לפי גיל לא מוצג. השיבוץ נעשה באגף גני ילדים לפי כתובת המגורים.'
    new = ('גילאי הגנים לקוחים מרשימות הגנים לתשפ״ז באתר העירייה, לפי מספר הגן, השם והכתובת. '
           'חלק מהגנים בעיר הם דו־גיליים (גילאי 3-4 או 4-5). ל־%d גנים לא נמצאה התאמה ודאית לרשימה, והם מוצגים בלי גיל ולא מופיעים בסינון לפי גיל. '
           'העירייה מציינת שהרשימה בתהליכי עדכון. אין אזורי רישום, והשיבוץ נעשה באגף גני ילדים לפי כתובת המגורים.') % sum(1 for p in g if not p.get('age'))
    info = re.sub(r'גילאי הגנים לקוחים מרשימות הגנים לתשפ״ז.*?לפי כתובת המגורים\.', lambda _: new, info) if old not in info else info.replace(old, new)
    src_old = 'הנתונים נאספו ב־14 בנובמבר 2026,'
    src_new = 'גילאי הגנים: רשימות הגנים באתר העירייה, נאספו ב־5 בדצמבר 2026. הנתונים נאספו ב־14 בנובמבר 2026,'
    if 'גילאי הגנים: רשימות' not in info: info = info.replace(src_old, src_new)
    return info

def rosh(pts, info):
    rows = [l.split('\t') for l in open(RAW + '/roshhaayin-torani.tsv', encoding='utf-8').read().strip().split('\n')]
    tor = [p for p in pts if p['c'] == 'gan' and not p.get('sp') and 'תורני' in (p.get('meg') or '')]
    n = 0
    for name, addr, age in rows:
        c = core(name)
        m = [p for p in tor if core(p['n'].split(' - ')[0]) == c]
        if name == 'דביר': continue  # second השלום point at the same address; both are 4-5
        for p in m: p['age'] = age; n += 1
    print('rosh-haayin torani set', n, 'of', len(tor))
    old = 'בנתוני העירייה הגנים מחולקים לגני חובה (גיל 5) ולגני טרום חובה, בלי הפרדה בין גיל 3 לגיל 4. לכן גני טרום חובה מופיעים בסינון גם לגיל 3 וגם לגיל 4. השיבוץ בפועל נעשה במחלקת החינוך הקדם יסודי.'
    new = ('לפי חוברת הרישום לתשפ״ז, גני הילדים בראש העין דו־גיליים. גני טרום חובה מיועדים לילדי גיל 4, וילדי גיל 3 משובצים בהם לפי מקום פנוי. '
           'לכן גני טרום חובה מופיעים בסינון גם לגיל 3 וגם לגיל 4. בגנים התורניים הגילאים לפי טבלת הגנים בחוברת. השיבוץ בפועל נעשה במחלקת החינוך הקדם יסודי.')
    info = info.replace(old, new)
    a = 'אתר העירייה: מרכזים קהילתיים, פרטי קשר ומועדי רישום.'
    b = 'אתר העירייה: מרכזים קהילתיים, פרטי קשר ומועדי רישום, וחוברת הרישום לגני הילדים לתשפ״ז (גילאי הגנים, נבדקה ב־5 בדצמבר 2026).'
    if b not in info: info = info.replace(a, b)
    return info

for slug, fn in (('rishon-lezion', rishon), ('rosh-haayin', rosh)):
    path = slug + '/index.html'
    s = open(path, encoding='utf-8').read()
    m, d = blk(s, 'data')
    mc, cfg = blk(s, 'city')
    cfg['info'] = fn(d['pts'], cfg['info'])
    s = put(s, mc, cfg)        # city block comes after data? handle order safely below
    m, _ = blk(s, 'data')
    s = put(s, m, d)
    open(path, 'w', encoding='utf-8').write(s)
