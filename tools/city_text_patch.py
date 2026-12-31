#!/usr/bin/env python3
"""טקסט מקומי קבוע בתוך כל עמוד עיר, כדי שגוגל יקרא אותו בלי להריץ את המפה, וכותרת עמוד לפי מה שמחפשים.

הטקסט הוא שורה מתקפלת בתחתית החלונית ("גני ילדים ומעונות ב<עיר>"), גלויה לכל גולש. הכול נבנה מהבלוקים city ו־data
שבעמוד, ולכן לא עורכים אותו ביד. מריצים אחרי רענון נתונים ואחרי עיר חדשה, ואחריו big_pages.py split.
בטוח להרצה חוזרת.

מה לא נכנס, בכוונה:
- רשימת הגנים המלאה: היא בעמוד /<עיר>/rishum/, וגוגל פוסל עמודים כמעט זהים. כאן יש סיכום לפי שכונה וקישור.
- שמות וכתובות של משפחתונים, וטלפונים של מעונות: אלה בתים פרטיים וטלפונים אישיים. הם נשארים בכרטיס שבמפה.
- מקומות שהגיעו רק מ־OpenStreetMap (לא אומתו מול הרשות): במפה בלבד.

הרצה משורש המאגר: python3 tools/city_text_patch.py
"""
import collections, html, json, re

IN = {'ramat-gan': 'ברמת גן ובגבעתיים'}  # כמו ב־rishum_pages.py
A, B = '<!--citytext-->', '<!--/citytext-->'
PANEL_END = '<div id="srlive" class="sr" aria-live="polite"></div>\n  </aside>'
CSS_A, CSS_B = '/* city text */', '/* /city text */'
CSS = """
.citytext{flex:none;border-top:1px solid var(--line);background:var(--surface);overflow-wrap:anywhere}
.citytext summary{cursor:pointer;font-weight:700;min-height:44px;padding:10px 16px}
.citytext summary h2,.citytext summary h3{display:inline;font:inherit;margin:0}
.citytext[open]{max-height:60%;overflow:auto}
.ctbody{padding:0 16px 16px}.ctbody p{margin:0 0 10px}
.ctbody details{border-top:1px solid var(--line)}.ctbody details summary{padding:10px 0}
.ctbody ul{margin:0 0 10px;padding-inline-start:20px}.ctbody li{margin:0 0 6px}
.ctbody li span{display:block;color:var(--muted);font-size:.9rem}
.ctbody h4{margin:12px 0 4px;font-size:.95rem}
.ctbody a{color:var(--accent);font-weight:700}
.ctbody table{border-collapse:collapse;width:100%;margin:0 0 10px;font-size:.92rem}
.ctbody th,.ctbody td{text-align:right;padding:8px 4px;border-bottom:1px solid var(--line);font-weight:400;vertical-align:top}
.ctbody thead th{font-weight:700}.ctbody th,.ctbody td{overflow-wrap:normal}
@media (max-width:820px){.citytext[open]{max-height:none;overflow:visible}.panelbody{padding-bottom:16px}.citytext{padding-bottom:72px}}
"""
e = html.escape


def block(s, bid):
    return json.loads(re.search(r'<script[^>]*id="%s"[^>]*>(.*?)</script>' % bid, s, re.S)[1])


def count(n, one, many):
    return one if n == 1 else f'{n:,} {many}'


def join(parts):
    return parts[0] if len(parts) == 1 else ', '.join(parts[:-1]) + ' ו־' + parts[-1] if parts[-1][0].isdigit() else ', '.join(parts[:-1]) + ' ו' + parts[-1]


def li(p, *bits):
    bits = [b for b in bits if b]
    return f'<li>{e(p["n"])}' + (f'<span>{e(" · ".join(bits))}</span>' if bits else '') + '</li>'


def by_hood(L, items):
    """רשימה לפי שכונה כשרוב המקומות משויכים, אחרת רשימה אחת לפי א״ב."""
    L = sorted(L, key=lambda p: p['n'])
    if len(L) < 25 or sum(1 for p in L if p.get('hood')) < .8 * len(L):
        return '<ul>' + ''.join(map(items, L)) + '</ul>'
    g = collections.defaultdict(list)
    for p in L:
        g[p.get('hood') or 'שכונה לא צוינה'].append(p)
    return ''.join(f'<h4>{e(h)}</h4><ul>{"".join(map(items, g[h]))}</ul>' for h in sorted(g, key=lambda h: (h == 'שכונה לא צוינה', h)))


def det(title, body):
    return f'<details><summary><h3>{e(title)}</h3></summary>{body}</details>\n'


def text(slug, cfg, data):
    inc = IN.get(slug, cfg['inCity'])
    k = collections.defaultdict(list)
    for p in data['pts']:
        k[p['c']].append(p)
    gans, dcs, comm = k['gan'], k['daycare'], k['comm']
    tipa = [p for p in k['tipa'] if not p.get('out')]
    near = [p for p in k['tipa'] if p.get('out')]
    head = [count(len(gans), 'גן ילדים אחד', 'גני ילדים')]
    if dcs: head.append(count(len(dcs), 'מעון אחד', 'מעונות ומשפחתונים'))
    if tipa: head.append(count(len(tipa), 'טיפת חלב אחת', 'טיפות חלב'))
    if k['play']: head.append(count(len(k['play']), 'גן שעשועים אחד', 'גני שעשועים'))
    if k['garden']: head.append(count(len(k['garden']), 'גינה אחת', 'גינות ופארקים'))
    if k['shelter']: head.append(count(len(k['shelter']), 'מקלט ציבורי אחד', 'מקלטים ומרחבים מוגנים'))
    o = [f'<p>במפת הפורטל {e(inc)}: {e(join(head))}. הזינו כתובת למעלה כדי לראות מה הכי קרוב לבית, ובמרחק כמה דקות הליכה.</p>\n']

    # גנים
    b = f'<p>במפה {count(len(gans), "גן ילדים אחד", "גני ילדים")} {e(inc)}, לגילאי 3 עד 6.'
    sp = sum(1 for p in gans if p.get('sp'))
    aft = sum(1 for p in gans if p.get('aft'))
    if sp: b += f' מהם {count(sp, "גן אחד", "גנים")} של חינוך מיוחד.'
    if aft: b += f' ב־{aft} גנים מצוין צהרון.' if aft > 1 else ' בגן אחד מצוין צהרון.'
    b += '</p>'
    cols = [(c, t) for c, t in (('gan', 'גנים'), ('daycare', 'מעונות'), ('play', 'גני שעשועים'))
            if k[c] and sum(1 for p in k[c] if p.get('hood')) >= .8 * len(k[c])]
    if cols and cols[0][0] == 'gan':
        n = {c: collections.Counter(p.get('hood') or 'שכונה לא צוינה' for p in k[c]) for c, _ in cols}
        hoods = sorted(set().union(*n.values()), key=lambda h: (h == 'שכונה לא צוינה', h))
        if len(hoods) > 1:
            b += ('<table><thead><tr><th scope="col">שכונה</th>' + ''.join(f'<th scope="col">{t}</th>' for _, t in cols) + '</tr></thead><tbody>'
                  + ''.join(f'<tr><th scope="row">{e(h)}</th>' + ''.join(f'<td>{n[c][h]}</td>' for c, _ in cols) + '</tr>' for h in hoods) + '</tbody></table>')
    b += f'<p><a href="/{slug}/rishum/">מועדי הרישום ורשימת כל הגנים {e(inc)}</a></p>'
    o.append(det(f'גני ילדים {inc}', b))

    # מעונות
    if dcs:
        fam = [p for p in dcs if 'משפחתון' in p['n'] + p['t']]
        osm = [p for p in dcs if p not in fam and p['src'] == 'o']
        L = [p for p in dcs if p not in fam and p not in osm]
        rec = sum(1 for p in dcs if p.get('rec'))
        b = f'<p>במפה {count(len(dcs), "מעון אחד", "מעונות ומשפחתונים")} לגילאי לידה עד 3'
        b += (f', מהם {rec} מוכרים לסבסוד' if rec > 1 else ', ואחד מהם מוכר לסבסוד' if rec else '') + '. נרשמים ישירות במעון. טלפון ומצב הרישוי מופיעים בכרטיס של כל מעון במפה.</p>'
        if L: b += by_hood(L, lambda p: li(p, p.get('a'), 'מוכר לסבסוד' if p.get('rec') else '', 'שימו לב: צו הפסקה מנהלי, לפי משרד החינוך' if p.get('warn') else ''))
        if fam or osm: b += f'<p>{count(len(fam) + len(osm), "מקום אחד נוסף, משפחתון או מקום שלא אומת מול הרשות, מופיע", "מקומות נוספים, משפחתונים או מקומות שלא אומתו מול הרשות, מופיעים")} רק במפה.</p>'
        o.append(det(f'מעונות יום {inc}', b))

    # טיפות חלב
    if k['tipa']:
        def t(p):
            ok = p['st'] == 'פעיל'
            return li(p, p.get('a'), p.get('oc') if p.get('out') else '', p['own'], p.get('ph'), (p.get('h') or '').replace(' | ', ', ') if ok else p['st'])
        b = '<ul>' + ''.join(map(t, tipa)) + '</ul>' if tipa else f'<p>ברשימת משרד הבריאות לא נמצאה טיפת חלב {e(inc)}.</p>'
        if near: b += '<h4>ביישובים סמוכים</h4><ul>' + ''.join(map(t, near)) + '</ul>'
        o.append(det(f'טיפות חלב {inc}: כתובות ושעות', b + '<p>לפי משרד הבריאות. השעות יכולות להשתנות, ולכן כדאי להתקשר לפני שמגיעים.</p>'))

    # מרכזים קהילתיים
    L = [p for p in comm if p['src'] != 'o']
    if L:
        o.append(det(f'מרכזים קהילתיים וספריות {inc}', by_hood(L, lambda p: li(p, p.get('a'), re.sub(r', לפי .*', '', p.get('t') or '')))))

    # גינות
    parks = sorted({p['n'] for p in k['garden'] + k['play'] if p['src'] != 'o' and re.match(r'(פארק|גן|גינת) \S', p['n']) and not re.search(r'^גן (שעשועים|ציבורי|משחקים)|כלבים', p['n'])},
                   key=lambda n: (not n.startswith('פארק'), n))
    b = '<p>' + e(join([count(len(k[c]), one, many) for c, one, many in (('play', 'גן שעשועים אחד', 'גני שעשועים'), ('garden', 'גינה אחת', 'גינות ופארקים')) if k[c]])) + f' {e(inc)} מסומנים במפה.'
    if parks: b += ' ' + ('ביניהם: ' if len(parks) > 1 else 'אחד מהם: ') + e(', '.join(parks[:30])) + '.'
    if k['play'] or k['garden']:
        o.append(det(f'גני שעשועים וגינות {inc}', b + '</p>'))
    return (f'{A}<details class="citytext" id="citytext"><summary><h2>גני ילדים ומעונות {e(inc)}</h2></summary><div class="ctbody">\n'
            + ''.join(o) + f'</div></details>{B}')


def patch(slug):
    f = f'{slug}/index.html'
    s = open(f, encoding='utf-8').read()
    cfg, data = block(s, 'city'), block(s, 'data')
    inc = IN.get(slug, cfg['inCity'])
    s = re.sub(re.escape(A) + '.*?' + re.escape(B) + '\n', '', s, flags=re.S)
    assert s.count(PANEL_END) == 1, f
    s = s.replace(PANEL_END, PANEL_END.replace('\n  </aside>', '\n' + text(slug, cfg, data) + '\n  </aside>'))
    s = re.sub(re.escape(CSS_A) + '.*?' + re.escape(CSS_B) + '\n', '', s, flags=re.S)
    assert s.count('</style>\n</head>') == 1, f
    s = s.replace('</style>\n</head>', CSS_A + CSS + CSS_B + '\n</style>\n</head>')
    s, k = re.subn(r'<title>.*?</title>', lambda m: f'<title>גני ילדים ומעונות {e(inc)}: מפה וכתובות | פורטל הגיל הרך</title>', s, count=1)
    assert k == 1, f
    open(f, 'w', encoding='utf-8').write(s)
    return len(text(slug, cfg, data).encode())


if __name__ == '__main__':
    for c in json.load(open('cities.json', encoding='utf-8')):
        print(c['slug'], patch(c['slug']) // 1024, 'KB')
