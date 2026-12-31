"""Data (all cities), 31.12.2026: the stream and special education mark of kindergartens whose municipal source does not state them.
Source: the institutions registry of the Education Ministry, data.gov.il, resource 2055063b-93e8-4d6a-b2c5-c253d18c0cf6 (read live).
A kindergarten is matched by its institution code, or by its name together with a registry point up to 250 m away, or by a name that is
unique in the city on both sides and up to 1.5 km away (the registry points of some kindergartens are old). When two registry rows with
different streams fit, nothing is filled. A municipal statement is never replaced: the stream is only added before it.
On the kindergartens whose stream was already known the match agreed in about 99% of the cases.
Needs: pip install pyproj. Idempotent. Run from the repository root, after a refresh or a new city:
  python3 tools/kg_registry_patch.py [saved registry json]   then tools/sync_cities.py"""
import json, math, re, sys, urllib.parse, urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pyproj import Transformer

RES = '2055063b-93e8-4d6a-b2c5-c253d18c0cf6'
NAMES = {'ramat-gan': ['רמת גן', 'גבעתיים'], 'yehud': ['יהוד נווה אפרים'], 'tel-aviv': ['תל אביב'], 'modiin': ['מודיעין'],
         'kadima-zoran': ['קדימה'], 'kochav-yair': ['כוכב יאיר'],
         'petah-tikva': ['פתח תקוה', 'פתח תקווה'], 'kiryat-ono': ['קרית אונו'], 'kiryat-ekron': ['קרית עקרון'], 'kiryat-gat': ['קרית גת'],
         'kiryat-malakhi': ['קרית מלאכי']}
# same kindergarten under a differently written name: (city, portal name) -> registry name
SAME = {('holon', 'גן חט"צ שער האריות א'): 'שער האריות א', ('holon', 'גן חט"צ שער האריות ב'): 'שער האריות ב',
        ('holon', 'גן חט"צ ניצנים א'): "ניצנים_א'", ('holon', 'גן חט"צ ניצנים ב'): "ניצנים ב'", ('holon', 'גן מ. ארבל DDP'): 'ארבל',
        ('holon', 'בית יוסף בנים'): '01 -בית יוסף', ('holon', 'בית יוסף בנות'): '02 -בית יוסף', ('holon', 'גן עבריטף'): 'עברי טף',
        ('holon', 'גן תורני אורות'): 'אורות', ('holon', 'גן תורני חזון'): 'חזון', ('holon', 'גן תורני כיסופים'): 'כיסופים',
        ('holon', 'גן תורני צופית'): 'צופית', ('holon', 'גן מירון בנות'): 'מירון', ('hod-hasharon', 'גן דולב'): 'דולב ממלכתי',
        ('yehud', 'גן אלה (חטיבה צעירה)'): 'אלה חטצ', ('savyon', 'גן שלווה'): 'השלווה', ('savyon', 'גן שיקמה'): 'שקמה',
        ('savyon', 'גן ורדים'): 'גן הורדים'}
STOP = {'גן', 'גני', 'ילדים', 'חנמ', 'חמ', 'מח', 'מ', 'ח', 'חט', 'טט', 'ט', 'ממד', 'ממ', 'תקשורת', 'חולון'}
DIFF = []
T = Transformer.from_crs(2039, 4326, always_xy=True)


def block(s, i):
    return json.loads(re.search(r'<script id="%s"[^>]*>(.*?)</script>' % i, s, re.S)[1])


def fetch(names):
    out = {}
    for n in names:
        o = 0
        while True:
            q = urllib.parse.urlencode({'resource_id': RES, 'limit': 1000, 'offset': o, 'q': n})
            r = json.load(urllib.request.urlopen('https://data.gov.il/api/3/action/datastore_search?' + q, timeout=60))['result']['records']
            out.update({a['SEMEL_MOSAD']: a for a in r if a['TEUR_TAT_SUG_MISGERET'] == 'גן ילדים' and a['TEUR_STATUS'] == 'פעיל'
                        and (a['SHEM_RASHUT'] or '').replace('-', ' ').startswith(n.replace('-', ' '))})
            o += 1000
            if len(r) < 1000:
                break
    return list(out.values())


def norm(n):
    n = re.sub(r'\([^)]*\)', ' ', n)
    n = re.sub('["׳״\'`]', '', n)
    n = re.sub(r'[-–_.,/\d]', ' ', n)
    return ' '.join(re.sub('יי', 'י', re.sub('וו', 'ו', w)) for w in n.split() if w not in STOP)


def stream_of(m):  # as streamOf in the pages
    return ('a' if 'ערבי' in m else 'h' if re.search('חרדי|אגודת ישראל', m) else 'd' if re.search(r'ממלכתי[ \-־]דתי|ממ["״]ד|^דתי', m)
            else 'm' if 'ממלכתי' in m else 'c' if re.search('חב["״]ד', m) else 't' if 'תורני' in m else '')


def kind(a):
    p = a['TEUR_PIKOH1']
    if a['TEUR_MIGZAR'] != 'יהודי' and p == 'ממלכתי':
        p = 'ממלכתי ערבי'
    return p, a['TEUR_SUG_CHINUCH'] == 'מיוחד', a['TEUR_MAMAD'] != 'רשמי'


def about(slug, h, done, sp):
    if slug == 'kfar-yona':
        h = h.replace('ייתכן שחלקם גנים לחינוך מיוחד, או גנים שלא ייפתחו. לא מצאנו לכך מקור, ולכן זה מצוין בכרטיס בלי גיל.',
                      f'{sp} מהם רשומים כגני חינוך מיוחד במאגר מוסדות החינוך של משרד החינוך. כל ה־19 מוצגים בלי גיל, וזה מצוין בכרטיס.')
    n = 'לגן אחד' if done == 1 else f'ל־{done} גנים'
    x = '' if not sp or done == 1 else ', ואחד מהם סומן כגן חינוך מיוחד,' if sp == 1 else f', ו־{sp} מהם סומנו כגני חינוך מיוחד,'
    line = f' הזרם {n} הושלם{x} לפי מאגר מוסדות החינוך של משרד החינוך (data.gov.il), {date.today():%-d.%-m.%Y}.'
    i = h.index('</p>', h.index('מקורות המידע'))
    return h[:i] + line + h[i:]


def match(slug, p, by, pn, sem):
    if str(p.get('sem') or '') in sem:
        return sem[str(p['sem'])]
    if (slug, p['n']) in SAME:
        c = [a for a in sem.values() if a['SHEM_MOSAD'] == SAME[slug, p['n']]]
        return c[0] if len({kind(a) for a in c}) == 1 else None
    k = norm(p['n'])
    if not k:
        return None
    c = [a for a in by.get(k, []) if a['p'] and (not p.get('sp') or kind(a)[1])]
    d = lambda a: math.dist(a['p'], (p['x'], p['y']))
    near = [a for a in c if d(a) <= 250]
    if near:
        return min(near, key=d) if len({kind(a) for a in near}) == 1 else None
    return c[0] if len(by.get(k, [])) == 1 and c and pn[k] == 1 and d(c[0]) <= 1500 else None


def main():
    cities = json.load(open('cities.json', encoding='utf-8'))
    if len(sys.argv) > 1:
        reg = json.load(open(sys.argv[1], encoding='utf-8'))
    else:
        with ThreadPoolExecutor(4) as e:
            reg = dict(zip([c['slug'] for c in cities], e.map(lambda c: fetch(NAMES.get(c['slug'], [c['name']])), cities)))
        json.dump(reg, open('/tmp/kg_registry.json', 'w', encoding='utf-8'), ensure_ascii=False)
    for c in cities:
        slug = c['slug']
        f = f'{slug}/index.html'
        s = open(f, encoding='utf-8').read()
        D, C = block(s, 'data'), block(s, 'city')
        by, sem = defaultdict(list), {}
        for a in reg[slug]:
            a['p'] = None
            if a['X']:
                lo, la = T.transform(a['X'], a['Y'])
                a['p'] = ((lo - C['lon0']) * math.cos(math.radians(C['lat0'])) * 111320, (la - C['lat0']) * 110540)
            n = a['SHEM_MOSAD']
            if slug == 'tel-aviv':  # the registry puts the number of the kindergarten, in Hebrew letters, before its name
                n = re.sub(r'^\s*[א-ת]{1,4}\s*-|^\s*[א-ת]{1,3}\s+(?=\S)', ' ', n)
            by[norm(n)].append(a)
            sem[str(a['SEMEL_MOSAD'])] = a
        gans = [p for p in D['pts'] if p['c'] == 'gan']
        pn = Counter(norm(p['n']) for p in gans)
        done = sp = left = 0
        agree = Counter()
        for p in gans:
            m = p.get('meg') or ''
            if stream_of(m):
                a = match(slug, p, by, pn, sem)
                if a:
                    if stream_of(m) != stream_of(kind(a)[0]):
                        DIFF.append((slug, p['n'], m, kind(a)[0], a['SHEM_MOSAD']))
                    agree[stream_of(m) == stream_of(kind(a)[0])] += 1
                continue
            if re.search('פרטי|דמוקרטי|ייחודי|משלב|עצמאי', m):
                continue
            a = match(slug, p, by, pn, sem)
            if not a:
                left += 1
                continue
            st, special, rec = kind(a)
            t = [st]
            if special and 'חינוך מיוחד' not in m:
                t.append('חינוך מיוחד')
            if rec and 'מוכר' not in m:
                t.append('מוכר שאינו רשמי')
            if m and m != 'חמ':
                t.append(m)
            p['meg'] = ', '.join(t)
            if special and not p.get('sp'):
                p['sp'] = 1
                sp += 1
            done += 1
        print(slug, len(reg[slug]), 'filled', done, 'special', sp, 'left', left, 'agree', agree[True], 'differ', agree[False])
        if done:
            j = json.dumps(D, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
            C['info'] = about(slug, C['info'], done, sp)
            jc = json.dumps(C, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
            s = re.sub(r'(<script id="city"[^>]*>).*?(</script>)', lambda x: x[1] + jc + x[2], s, count=1, flags=re.S)
            s = re.sub(r'(<script id="data"[^>]*>).*?(</script>)', lambda x: x[1] + j + x[2], s, count=1, flags=re.S)
            open(f, 'w', encoding='utf-8').write(s)

    json.dump(DIFF, open('/tmp/kg_registry_differ.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=0)  # for a manual look only


if __name__ == '__main__':
    main()
