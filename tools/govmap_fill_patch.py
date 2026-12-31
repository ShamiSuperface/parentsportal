"""Data gaps filled from GovMap (המרכז למיפוי ישראל), all cities, 31.12.2026. On top of the built pages.
Run from the repository root, also after a data refresh:   python3 tools/govmap_fill_patch.py FILL.json
then tools/osm_unverified_patch.py and tools/sync_cities.py. Idempotent.

FILL.json (kept with the raw data in the project files, נתונים/השלמת-נתונים-GovMap-31.12.2026.tar.gz, with build.py that makes it):
{slug: {
  play:    [[x, y, city]]           playgrounds ("מגרש משחקים" in GovMap) farther than 60 m from every known playground. Points within
                                    30 m of a kindergarten (its own yard) or 35 m of a sports pitch or gym in OpenStreetMap are left out.
  shelter: [[x, y, name]]           public shelters, only in Or Yehuda, where the city publishes no list.
  chk:     [[x, y]]                 OpenStreetMap playgrounds that GovMap also has (within 40 m): the "לא אומת" line is dropped.
  addr:    {street: [[num, x, y]]}  house numbers that the address index lacks.
  replace: [street]                 streets whose numbers were in the wrong place: the index is replaced, not extended.
  move:    [[c, x, y, name, x2, y2, how, metres]]   kindergartens and daycares that were at an estimated point.
}}"""
import json, math, re, sys

FILL = json.load(open(sys.argv[1], encoding='utf-8'))
CITIES = [c['slug'] for c in json.load(open('cities.json', encoding='utf-8'))]
MARK = 'השלמה מ־GovMap, המרכז למיפוי ישראל, ב־31.12.2026: '
SRC = 'GovMap, המרכז למיפוי ישראל'


def block(s, i):
    return re.search(r'(<script id="%s" type="application/json">)(.*?)(</script>)' % i, s, re.S)


def numkey(h):
    m = re.match(r'(\d+)(.*)', h)
    return (int(m[1]), m[2]) if m else (10 ** 6, h)


def info_text(slug, t, had, play, nums, total, shelters, moved, P):
    """The About tab: the sentence with the counts, and the sentences that the new data made wrong."""
    plays = 'גן שעשועים אחד' if play == 1 else f'{play} גני שעשועים'
    parts = ([plays] if play else []) + ([f'{nums:,} מספרי בתים'] if nums else []) + \
            ([f'{shelters} מקלטים ציבוריים'] if shelters else []) + ([f'מיקום מדויק ל־{moved} גנים ומעונות'] if moved > 1 else ['מיקום מדויק למקום אחד'] if moved else [])
    if not parts:
        return t
    line = MARK + (parts[0] if len(parts) == 1 else ', '.join(parts[:-1]) + ' ו' + ('־' if parts[-1][0].isdigit() else '') + parts[-1]) + '.'
    if MARK in t:   # a second run on the same page
        return t
    i = t.index('</p>', t.rindex('ODbL'))
    t = t[:i].rstrip() + ' ' + line + t[i:]
    if play:
        for a, b in [
            (r'(גני השעשועים מגיעים מ־OpenStreetMap) בלבד, כי', r'\1 ומ־GovMap, כי'),
            (r'(גני שעשועים[^.<]{0,25}מוצגים לפי OpenStreetMap)(?: בלבד)?(?=[.,])', r'\1 ו־GovMap'),
            (r'(גני השעשועים מוצגים לפי OpenStreetMap)(?: בלבד)?(?=[.,])', r'\1 ו־GovMap'),
            (r'((?:הגינות|הגינות, הפארקים) וגני השעשועים(?: \(\d+\))? מגיעים מ־OpenStreetMap)(?=[.,])', r'\1, וחלק מגני השעשועים מ־GovMap'),
            (r'(?<!הגינות ו)(?<!הפארקים ו)(גני השעשועים(?: והגינות)? מגיעים מ־OpenStreetMap)(?=[.,])', r'\1, וחלק מגני השעשועים מ־GovMap'),
        ]:
            t = re.sub(a, b, t)
    for a in EDITS.get(slug, []):
        if t.count(a[0]) != 1:
            sys.exit(f'{slug}: text not found once: {a[0]}')
        t = t.replace(a[0], a[1].format(play=play, all=had + play, total=f'{total:,}', shelters=shelters))
    # "17 מעונות ו־11 גנים ממוקמים בקירוב": the number of places that are still at an estimated point
    left = lambda k: sum(1 for p in P if p['c'] == k and p.get('approx'))
    def recount(m):
        return re.sub(r'(?<![\d.])\d+ (מעונות|גנים|גני שעשועים)', lambda q: f"{left({'מעונות': 'daycare', 'גנים': 'gan', 'גני שעשועים': 'play'}[q[1]])} {q[1]}", m[0])
    if moved:
        t = re.sub(r'(?:ו־)?\d+ (?:מעונות|גנים)(?: \(כולל רחבת עדי\))?(?: ו־\d+ (?:גנים|מעונות|גני שעשועים))? ממוקמים [^.<]*', recount, t)
        t = re.sub(r'ל־\d+ גנים אין בנתונים מספר בית מדויק', recount, t)
    if nums:
        t = re.sub(r'\d[\d,]* בסך הכול, עם השלמות מ־OpenStreetMap(?! ו)', f'{total:,} בסך הכול, עם השלמות מ־OpenStreetMap ומ־GovMap', t)
    return t


# city: sentences that name a count or a gap that no longer holds
EDITS = {
    'or-yehuda': [('לא מצאנו מקור פתוח למקלטים הציבוריים בעיר. במפה מופיעים רק מקלטים שסומנו ב־OpenStreetMap (1).', 'לא מצאנו רשימה עירונית של המקלטים הציבוריים. במפה {shelters} מקלטים מ־GovMap ואחד מ־OpenStreetMap, וייתכן שחלקם אינם פעילים או שחסרים אחרים.'),
                  ('11 גני השעשועים במפה מגיעים מ־OpenStreetMap, וייתכן שחסרים רבים.', 'גני השעשועים במפה ({all}) מגיעים מ־OpenStreetMap ומ־GovMap, וייתכן שחסרים מקומות.')],
    'shoham': [('ב־OpenStreetMap ממופים כרגע רק 90 מספרי בתים בשוהם. ברוב הרחובות הבית ממוקם באמצע הרחוב והמרחקים משוערים. אפשר לסמן את הבית על המפה במקום זה.', 'במפה {total} מספרי בתים, רובם מ־GovMap. ברחוב בלי מספרי בתים הבית ממוקם באמצע הרחוב, ואפשר לסמן אותו על המפה במקום זה.')],
    'tel-aviv': [('2 מעונות ממוקמים בערך', 'מעון אחד ממוקם בערך')],
    'yavne': [(', ו־2 מעונות ממוקמים לפי מספר בית סמוך או לפי הרחוב, וזה מצוין בכרטיס', '')],
    'kfar-saba': [(', ו־1 מעונות ממוקמים לפי הרחוב, וזה מצוין בכרטיס', '')],
    'kfar-yona': [('2 מעונות ממוקמים במקום משוער', 'מעון אחד ממוקם במקום משוער')],
    'raanana': [('חלק ממספרי הבתים חסרים באינדקס הכתובות.', 'ייתכן שחסרים מספרי בתים בודדים.'), ('3 מעונות ממוקמים לפי מספר בית סמוך או לפי הרחוב, ול־1 אין', 'מעון אחד ממוקם לפי מספר בית סמוך או לפי הרחוב, ולאחד אין')],
    'pardesia': [('גני שעשועים (7).', 'גני שעשועים ({all}).')],
    'kadima-zoran': [('גני שעשועים (55), רובם', 'גני שעשועים ({all}), רובם')],
    'beer-yaakov': [('גני שעשועים: 38 מ־OpenStreetMap, ועוד 12', 'גני שעשועים: 38 מ־OpenStreetMap, {play} מ־GovMap, ועוד 12')],
    'ramat-hasharon': [('ועוד 6 מ־OpenStreetMap.', '6 מ־OpenStreetMap ועוד {play} מ־GovMap.')],
}
for slug in CITIES:
    f, d = f'{slug}/index.html', FILL.get(slug)
    if not d:
        continue
    s = open(f, encoding='utf-8').read()
    m = block(s, 'data'); D = json.loads(m[2])
    c = block(s, 'city'); C = json.loads(c[2])
    P = D['pts']
    old_play = [p for p in P if p['c'] == 'play']
    near = lambda x, y, S, r: any(math.dist((x, y), (p['x'], p['y'])) < r for p in S)
    moved = 0
    for k, x, y, n, x2, y2, how, _ in d['move']:
        for p in P:
            if p['c'] == k and p['n'] == n and (p['x'], p['y']) == (x, y):
                p['x'], p['y'] = x2, y2
                p.pop('approx', None)
                moved += 1
                break
    play = 0
    for x, y, city in d['play']:
        if near(x, y, old_play, 60):
            continue
        q = {'c': 'play', 'x': x, 'y': y, 'n': 'גן שעשועים', 'src': 'v', 'city': city}
        P.append(q); old_play.append(q); play += 1
    sh = 0
    for x, y, n in d.get('shelter', []):
        if near(x, y, [p for p in P if p['c'] == 'shelter'], 25):
            continue
        P.append({'c': 'shelter', 'x': x, 'y': y, 'n': n, 'src': 'v', 'city': 'r'}); sh += 1
    for x, y in d['chk']:
        for p in P:
            if p['c'] == 'play' and p.get('src') == 'o' and math.dist((x, y), (p['x'], p['y'])) <= 5:
                p['chk'] = 1
    nums = 0
    for st in d.get('replace', []):
        if D['addr'].get(st) != sorted(d['addr'][st], key=lambda a: numkey(a[0])):
            D['addr'][st] = []
    for st, L in d['addr'].items():
        have = {a[0] for a in D['addr'].get(st, [])}
        new = [a for a in L if a[0] not in have]
        nums += len(new)
        if new:
            D['addr'][st] = sorted(D['addr'].get(st, []) + new, key=lambda a: numkey(a[0]))
    total = sum(map(len, D['addr'].values()))
    if any(p.get('src') == 'v' for p in P):
        C['src'].setdefault('v', SRC)
    if play or nums or sh or moved:
        C['info'] = info_text(slug, C['info'], len(old_play) - play, play, nums, total, sh, moved, P)
    s = s.replace(m[2], json.dumps(D, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/'))
    s = s.replace(c[2], json.dumps(C, ensure_ascii=False, separators=None if '": ' in c[2][:40] else (',', ':')).replace('</', '<\\/')) if json.loads(c[2]) != C else s
    open(f, 'w', encoding='utf-8').write(s)
    print(f'{slug}: play +{play}, addr +{nums} ({total}), shelter +{sh}, moved {moved}, chk {sum(1 for p in P if p.get("chk") and p["c"] == "play")}')
