#!/usr/bin/env python3
"""עמודי הרישום לגנים, לחיפוש בגוגל: /<עיר>/rishum/ לכל יישוב, ו־/rishum/ עם טבלת כל המועדים.

העמודים סטטיים וקלים: כל התוכן ב־HTML עצמו, בלי טעינת נתונים. הכול נלקח מעמוד העיר (הבלוקים city ו־data),
ולכן לא עורכים את העמודים ביד. מריצים מחדש אחרי reg_dates_patch.py, אחרי רענון נתונים ואחרי עיר חדשה,
ואחריו sync_cities.py (מפת האתר).

הרצה משורש המאגר: python3 tools/rishum_pages.py
"""
import collections, html, json, os, re

SITE = 'https://parentsportal.org.il'
KZ = 'https://www.kolzchut.org.il/he/%D7%A8%D7%99%D7%A9%D7%95%D7%9D_%D7%9C%D7%92%D7%9F_%D7%99%D7%9C%D7%93%D7%99%D7%9D'
NAT = '9.1.2027 עד 29.1.2027'
IN = {'ramat-gan': 'ברמת גן ובגבעתיים'}  # היתר לפי inCity
STREAMS = [('m', 'ממלכתי'), ('d', 'ממלכתי דתי'), ('a', 'ערבי'), ('h', 'חרדי'), ('c', 'חב״ד'), ('t', 'תורני')]
CARD = re.compile('רישום|גני|חינוך|קדם|גיל הרך')
e = html.escape


def stream(p):  # אותם כללים כמו streamOf בקוד המשותף (gan_stream_filter_patch.py)
    m = p.get('meg') or ''
    for pat, k in (('ערבי', 'a'), ('חרדי|אגודת ישראל', 'h'), ('ממלכתי[ \\-־]דתי|ממ["״]ד|^דתי', 'd'), ('ממלכתי', 'm'), ('חב["״]ד', 'c'), ('תורני', 't')):
        if re.search(pat, m):
            return k
    return ''


def block(s, bid):
    return json.loads(re.search(r'<script[^>]*id="%s"[^>]*>(.*?)</script>' % bid, s, re.S)[1])


def ext(href, label, cls='', official=False):
    return (f'<a href="{e(href)}" rel="noopener noreferrer"' + (f' class="{cls}"' if cls else '') + (' data-official' if official else '')
            + f'>{e(label)} <span aria-hidden="true">↗</span></a>')


def cell(v):
    if isinstance(v, str):
        return e(v)
    if v.get('tel'):
        return f'<a href="tel:{re.sub("[^0-9*+]", "", v["tel"])}" dir="ltr">{e(v["tel"])}</a>'
    if v.get('ltr'):
        return f'<span dir="ltr">{e(v["ltr"])}</span>'
    if v['href'].startswith('mailto:'):
        return f'<a href="{e(v["href"])}" dir="ltr">{e(v["label"])}</a>'
    return ext(v['href'], v['label'])


def span(t):
    """התאריך הראשון והאחרון בטקסט המועד, ל־data-from ו־data-to."""
    d = re.findall(r'(\d{1,2})\.(\d{1,2})\.(\d{4})', t)
    assert len(d) == 2, t
    return ['%s-%02d-%02d' % (y, int(m), int(a)) for a, m, y in d]


def count(n, one, many):
    return one if n == 1 else f'{n:,} {many}'


CSS = """:root{--paper:#f6f4ee;--surface:#fff;--ink:#1d2a24;--muted:#56645c;--line:#dcd8cc;--accent:#2f6f5e;--on:#fff}
:root[data-theme="dark"]{--paper:#0b0b0b;--surface:#161616;--ink:#ececec;--muted:#a8a8a8;--line:#2c2c2c;--accent:#6cc8a3;--on:#0b0b0b;color-scheme:dark}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;font-family:Rubik,system-ui,sans-serif;background:var(--paper);color:var(--ink);line-height:1.6;overflow-wrap:anywhere}
.w{max-width:760px;margin:0 auto;padding:14px 16px 40px}
a{color:var(--accent);text-underline-offset:3px}
:focus-visible{outline:3px solid var(--accent);outline-offset:3px;border-radius:4px}
.top{display:flex;justify-content:space-between;align-items:center;gap:12px}
.top a{font-weight:700;color:var(--ink);text-decoration:none;display:inline-flex;align-items:center;min-height:44px}
.theme{border:2px solid color-mix(in srgb,var(--ink) 30%,transparent);background:var(--surface);color:var(--ink);border-radius:999px;padding:4px 14px;min-height:44px;font:inherit;font-size:.85rem;font-weight:700;cursor:pointer}
nav.bc{font-size:.88rem;color:var(--muted);margin-top:6px}
nav.bc a{display:inline-block;padding:8px 0}
h1{font-size:clamp(1.65rem,7vw,2.4rem);line-height:1.15;font-weight:800;margin:6px 0 14px;text-wrap:balance}
h2{font-size:1.25rem;font-weight:800;margin:32px 0 8px;line-height:1.3}
h3{font-size:1rem;font-weight:700;margin:16px 0 4px}
p{margin:0 0 10px}
.box{background:var(--surface);border:2px solid var(--accent);border-radius:18px;padding:16px}
.box .d{font-size:1.3rem;font-weight:800;line-height:1.35;margin:0 0 4px}
.box .d small{display:block;font-size:.95rem;font-weight:500;color:var(--muted)}
.st{display:inline-block;background:var(--accent);color:var(--on);border-radius:999px;padding:2px 12px;font-size:.9rem;font-weight:700;margin:0 0 10px}
.note{color:var(--muted);font-size:.9rem}
.btns{display:grid;gap:10px;margin:14px 0 0}
.btn{display:flex;align-items:center;justify-content:center;gap:6px;min-height:50px;padding:8px 16px;border-radius:14px;border:2px solid var(--accent);font-weight:700;text-decoration:none;text-align:center}
.btn.on{background:var(--accent);color:var(--on)}
table{border-collapse:collapse;width:100%}
th,td{text-align:right;padding:10px 6px;border-bottom:1px solid var(--line);vertical-align:top;font-weight:400}
thead th,td b,th b{font-weight:700}
.nw{white-space:nowrap}
dl{margin:0;display:grid;grid-template-columns:minmax(6.5em,max-content) 1fr;gap:4px 14px}
dt{color:var(--muted);max-width:11em}
dd{margin:0}
dd a{display:inline-block;padding:4px 0}
ul{margin:0 0 10px;padding-inline-start:20px}
details{border-bottom:1px solid var(--line)}
summary{cursor:pointer;padding:12px 0;min-height:44px;font-weight:700}
details li{margin:0 0 8px}
details li span{display:block;color:var(--muted);font-size:.9rem}
.near{list-style:none;padding:0;display:flex;flex-wrap:wrap;gap:8px}
.near a{display:flex;align-items:center;min-height:44px;padding:4px 14px;border:1.5px solid var(--line);border-radius:999px;background:var(--surface);text-decoration:none;color:var(--ink)}
.copy{margin-top:32px;color:var(--muted);font-size:.85rem;text-align:center}
.copy a{color:inherit}
[hidden]{display:none!important}
@media (min-width:640px){.btns{grid-template-columns:1fr 1fr}}
"""
THEME = "<script>try{let t=matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light';const s=localStorage.getItem('pp-theme');if(s==='light'||s==='dark')t=s;document.documentElement.setAttribute('data-theme',t);}catch(e){}</script>"
# הספירה: אותו מנגנון כמו בעמודי הערים. כניסה היא visit עם cat=rishum, ומעבר לאתר הרשות הוא reg עם cat=official
JS = """<script>
const root=document.documentElement,tb=document.getElementById('theme');
const lab=()=>{tb.textContent=root.getAttribute('data-theme')==='dark'?'תצוגה בהירה':'תצוגה כהה'};lab();
tb.onclick=()=>{const t=root.getAttribute('data-theme')==='dark'?'light':'dark';root.setAttribute('data-theme',t);try{localStorage.setItem('pp-theme',t)}catch(e){}lab()};
const now=new Date(),day=s=>{const [y,m,d]=s.split('-').map(Number);return Math.round((new Date(y,m-1,d)-new Date(now.getFullYear(),now.getMonth(),now.getDate()))/864e5)};
document.querySelectorAll('[data-from]').forEach(x=>{const a=day(x.dataset.from),b=day(x.dataset.to);
  x.textContent=a>1?'נפתח בעוד '+a+' ימים':a===1?'נפתח מחר':a===0?'נפתח היום':b>1?'פתוח עכשיו, נשארו '+b+' ימים':b===1?'פתוח עכשיו, נסגר מחר':b===0?'היום האחרון לרישום':'תקופת הרישום הסתיימה';x.hidden=false});
try{const q=location.search;if(/[?&]notrack=1/.test(q))localStorage.setItem('pp-notrack','1');if(/[?&]notrack=0/.test(q))localStorage.removeItem('pp-notrack');}catch(e){}
function track(ev,cat){try{
  if(!/(^|\\.)parentsportal\\.org\\.il$/.test(location.hostname)||navigator.doNotTrack==='1')return;
  try{if(localStorage.getItem('pp-notrack')==='1')return;}catch(e){}
  let s=null;try{s=sessionStorage.getItem('pp-sid')}catch(e){}
  if(!s||!/^[a-z0-9]{8,16}$/.test(s)){s=(Math.random().toString(36).slice(2)+'00000000').slice(0,10);try{sessionStorage.setItem('pp-sid',s)}catch(e){}}
  const u=new URLSearchParams(location.search).get('utm_source'),h=document.referrer?new URL(document.referrer).hostname:'';
  fetch('https://wuhmhrwbuchckrugirvo.supabase.co/rest/v1/events',{method:'POST',keepalive:true,headers:{'apikey':'sb_publishable_tL910FnvCbiPD9MVIylx5A_gmX_eg5_','Content-Type':'application/json','Prefer':'return=minimal'},
    body:JSON.stringify({city:document.body.dataset.city,ev:ev,cat:cat,sid:s,dev:matchMedia('(max-width:760px)').matches?'m':'d',ref:u?u.slice(0,60):(h&&h!==location.hostname?h.slice(0,60):null)})}).catch(()=>{});
}catch(e){}}
track('visit','rishum');
document.querySelectorAll('[data-official]').forEach(a=>a.addEventListener('click',()=>track('reg','official')));
if('serviceWorker' in navigator&&location.protocol==='https:')addEventListener('load',()=>navigator.serviceWorker.register('/sw.js').catch(()=>{}));
</script>"""


def page(path, city, title, desc, img, crumbs, body):
    url = SITE + path
    ld = json.dumps({'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
        {'@type': 'ListItem', 'position': i + 1, 'name': n, 'item': SITE + h} for i, (n, h) in enumerate(crumbs)]}, ensure_ascii=False)
    bc = ' › '.join(f'<a href="{h}">{e(n)}</a>' for n, h in crumbs[:-1]) + f' › <span aria-current="page">{e(crumbs[-1][0])}</span>'
    out = f"""<!doctype html>
<html lang="he" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="website">
<meta property="og:locale" content="he_IL">
<meta property="og:site_name" content="פורטל הגיל הרך">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE}{img}">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#2f6f5e">
<link rel="manifest" href="/manifest.webmanifest">
<link rel="icon" href="/icons/icon-192.png">
<link rel="apple-touch-icon" href="/icons/apple-touch-icon.png">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Rubik:wght@400;500;700;800&display=swap" rel="stylesheet">
<style>
{CSS}</style>
{THEME}
<script type="application/ld+json">{ld}</script>
</head>
<body data-city="{city}">
<div class="w">
<header><div class="top"><a href="/">פורטל הגיל הרך</a><button type="button" class="theme" id="theme">תצוגה כהה</button></div>
<nav class="bc" aria-label="מיקום באתר">{bc}</nav></header>
<main>
{body}
</main>
<footer><p class="copy">הפורטל אינו אתר רשמי של הרשות המקומית. הרישום עצמו נעשה רק מול הרשות. <a href="/privacy/">מדיניות פרטיות</a></p>
<p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p></footer>
</div>
{JS}
</body>
</html>
"""
    os.makedirs('.' + path, exist_ok=True)
    open('.' + path + 'index.html', 'w', encoding='utf-8').write(out)
    return len(out.encode())


def gan_list(gans):
    def li(p):
        bits = [p.get('a') or 'כתובת לא צוינה במקור']
        if p.get('age'):
            a = p['age'].split(',')
            bits.append(('גיל ' if len(a) == 1 else 'גילאי ') + (a[0] if len(a) == 1 else a[0] + ' עד ' + a[-1]))
        if p.get('meg'):
            bits.append(p['meg'])
        return f'<li>{e(p.get("n") or "גן ילדים")}<span>{e(" · ".join(bits))}</span></li>'
    groups = collections.defaultdict(list)
    by = sum(1 for p in gans if p.get('hood')) * 2 > len(gans)
    for p in gans:
        groups[(p.get('hood') or 'שכונה לא צוינה') if by else 'רשימת הגנים'].append(p)
    if len(groups) == 1:
        by = False
    out = []
    for g in sorted(groups, key=lambda g: (g == 'שכונה לא צוינה', g)):
        L = sorted(groups[g], key=lambda p: p.get('n') or '')
        name = g if by else 'רשימת הגנים'
        out.append(f'<details><summary>{e(name)} ({len(L)})</summary><ul>{"".join(map(li, L))}</ul></details>')
    return ('<p>לחצו על שכונה כדי לראות את הגנים שבה.</p>' if by else '') + '\n'.join(out)


def city_page(c, cfg, data, cities):
    slug, name = c['slug'], c['name']
    inc = IN.get(slug, cfg['inCity'])
    R = cfg['reg']
    gans = [p for p in data['pts'] if p['c'] == 'gan']
    dcs = [p for p in data['pts'] if p['c'] == 'daycare']
    exp = R.get('exp')
    # מועדים
    b = [f'<h1>רישום לגני ילדים {e(inc)} לשנת תשפ״ח (2027-2028)</h1>', '<section class="box" aria-label="מועד הרישום">']
    for n, t in R['d']:
        f, to = span(t)
        b.append(f'<p class="d"><small>{e(n)}{", מועד צפוי" if exp else ""}</small>{e(t)}</p><span class="st" data-from="{f}" data-to="{to}" hidden></span>')
    if not R['d']:
        b.append(f'<p class="d">הרשות עוד לא פרסמה מועד לתשפ״ח</p><p>המועד הארצי, לפי משרד החינוך: {NAT}. ייתכן שהמועד {e(inc)} יהיה שונה.</p>')
    b += [f'<p>{e(x)}</p>' for x in R['x']]
    b.append(f'<p class="note">לפי אתר הרשות המקומית, נבדק ב־{R["c"]}. המועד יכול להשתנות, ולכן בדקו שם לפני הרישום.</p>')
    b.append('<div class="btns">' + ''.join(ext(h, t, 'btn on' if i == 0 else 'btn', True) for i, (t, h) in enumerate(R['l']))
             + f'<a class="btn" href="/{slug}/">אילו גנים קרובים לבית? למפה</a></div></section>')
    # מי נרשם
    b.append('<h2>מי נרשם השנה</h2><table><thead><tr><th scope="col">שנת לידה</th><th scope="col">גיל הגן בתשפ״ח</th></tr></thead><tbody>'
             '<tr><td><b>2024</b></td><td>טרום טרום חובה, גיל 3</td></tr><tr><td><b>2023</b></td><td>טרום חובה, גיל 4</td></tr>'
             f'<tr><td><b>2022</b></td><td>חובה, גיל 5</td></tr></tbody></table><p class="note">מקור: {ext(KZ, "רישום לגן ילדים, כל זכות")}. '
             'שם גם רשימת המסמכים והאפשרות לבקש פטור.</p>')
    # הגנים בעיר
    ages = {a: sum(1 for p in gans if a in (p.get('age') or '').split(',')) for a in '345'}
    known = sum(1 for p in gans if p.get('age'))
    st = collections.Counter(map(stream, gans))
    sp = sum(1 for p in gans if p.get('sp'))
    b.append(f'<h2>גני הילדים {e(inc)}</h2><p>במפת הפורטל {count(len(gans), "גן ילדים אחד", "גני ילדים")}.</p><ul>')
    if known * 2 > len(gans):
        b.append('<li>לפי גיל: ' + ', '.join(f'{count(ages[a], "גן אחד", "גנים")} לגיל {a}' for a in '345' if ages[a])
                 + '. גן דו־גילי נספר בכל גיל.' + (f' ב־{len(gans) - known} גנים הגיל לא צוין במקור.' if known < len(gans) else '') + '</li>')
    if (len(gans) - st['']) * 2 >= len(gans):
        b.append('<li>לפי זרם: ' + ', '.join(f'{n} {st[k]:,}' for k, n in STREAMS if st[k]) + (f', לא צוין {st[""]}' if st[''] else '') + '.</li>')
    if sp:
        b.append(f'<li>מהם {count(sp, "גן אחד", "גנים")} של חינוך מיוחד. על השיבוץ אליהם שאלו באגף החינוך.</li>')
    if data.get('zones'):
        b.append(f'<li>יש בפורטל מפת אזורי רישום, לפי המפה האחרונה שנמצאה. <a href="/{slug}/">הזינו כתובת</a> כדי לראות את האזור, ואמתו מול הרשות.</li>')
    b.append('</ul>' + gan_list(gans) + '<p class="note">הרשימה לפי הנתונים שבידי הפורטל לשנת תשפ״ז ואינה רשימה רשמית לתשפ״ח. גנים יכולים להשתנות משנה לשנה.</p>')
    # פרטי קשר
    cards = [k for k in cfg['contacts']['cards'] if CARD.search(k['t'])] or cfg['contacts']['cards'][:1]
    b.append('<h2>עם מי מדברים</h2>')
    for k in cards:
        rows = [r for r in k['rows'] if r[0] != 'רישום לתשפ״ח' and r[0] != 'רישום לשנת הלימודים תשפ״ח']
        if rows:
            b.append(f'<h3>{e(k["t"])}</h3><dl>' + ''.join(f'<dt>{e(r[0])}</dt><dd>{cell(r[1])}</dd>' for r in rows) + '</dl>')
    b.append('<p class="note" style="margin-top:12px">פרטי הקשר נלקחו מאתרי הרשות, ויכולים להשתנות.</p>')
    # מעונות
    if dcs:
        rec = sum(1 for p in dcs if p.get('rec'))
        b.append(f'<h2>לילדים עד גיל 3</h2><p>למעון יום ולמשפחתון נרשמים ישירות במעון, ואין מועד ארצי אחד. במפה {count(len(dcs), "מעון אחד", "מעונות ומשפחתונים")} {e(inc)}'
                 + (f', מהם {rec} מוכרים לסבסוד' if rec > 1 else ', ואחד מהם מוכר לסבסוד' if rec else '') + f'. <a href="/{slug}/">למעונות על המפה</a></p>')
    near = [o for o in cities if o['region'] == c['region'] and o is not c]
    b.append('<h2>מועדי הרישום ביישובים נוספים</h2><ul class="near">'
             + ''.join(f'<li><a href="/{o["slug"]}/rishum/">{e(o["name"])}</a></li>' for o in near) + '<li><a href="/rishum/">כל היישובים</a></li></ul>')
    title = f'רישום לגני ילדים {inc} תשפ״ח 2027-2028: ' + ('מועד צפוי ופרטים' if exp else 'מועדים ופרטים' if R['d'] else 'מה ידוע')
    when = ('; '.join((n + ': ' if len(R['d']) > 1 else '') + t for n, t in R['d']))
    desc = (f'הרישום לגני ילדים {inc} לתשפ״ח{", מועד צפוי" if exp else ""}: {when}. ' if when else f'עוד לא פורסם מועד רישום לגני ילדים {inc} לתשפ״ח. המועד הארצי: {NAT}. ') \
        + f'קישור לרישום, טלפונים, מי נרשם לפי שנת לידה ורשימת {"הגן" if len(gans) == 1 else str(len(gans)) + " גני הילדים"}.'
    return page(f'/{slug}/rishum/', slug, title, desc, f'/{slug}/share.jpg?v=3',
                [('דף הבית', '/'), ('מועדי רישום', '/rishum/'), (name, f'/{slug}/rishum/')], '\n'.join(b))


def hub(cities, cfgs):
    rows, none = [], []
    for c in sorted(cities, key=lambda c: c['name']):
        R = cfgs[c['slug']]['reg']
        a = f'<a href="/{c["slug"]}/rishum/">{e(c["name"])}</a>'
        if not R['d']:
            none.append(f'<li>{a}</li>'); continue
        t = '<br>'.join((e(n) + ': ' if len(R['d']) > 1 else '') + e(t) + (' (צפוי)' if R.get('exp') else '') for n, t in R['d'])
        rows.append(f'<tr><th scope="row"><b>{a}</b></th><td>{t}</td><td class="note nw">{".".join(R["c"].split(".")[:2])}</td></tr>')
    b = f"""<h1>מועדי הרישום לגני ילדים לתשפ״ח <span class="nw">(2027-2028)</span> לפי יישוב</h1>
<p>המועד הארצי, לפי משרד החינוך: {NAT}. ה־9.1 הוא שבת, ורוב הרשויות שפרסמו מועד פותחות ב־10.1. קובע המועד של הרשות שבה אתם גרים.</p>
<h2>פורסם מועד: {len(rows)} יישובים</h2>
<table><thead><tr><th scope="col">יישוב</th><th scope="col">מועד הרישום</th><th scope="col" class="nw">נבדק</th></tr></thead><tbody>
{chr(10).join(rows)}
</tbody></table>
<p class="note">לפי אתרי הרשויות, בתאריך הבדיקה שבטבלה. בעמוד של כל יישוב יש קישור למקור.</p>
"""
    if none:
        b += f'<h2>עוד לא פורסם מועד: {len(none)} יישובים</h2><ul class="near">{"".join(none)}</ul>\n'
    b += f"""<h2>מי נרשם השנה</h2>
<p>ילידי 2024 לטרום טרום חובה (גיל 3), ילידי 2023 לטרום חובה (גיל 4) וילידי 2022 לגן חובה (גיל 5). מקור: {ext(KZ, "רישום לגן ילדים, כל זכות")}.</p>
<p><a href="/">מפת הגנים והמעונות לפי עיר</a></p>"""
    return page('/rishum/', 'home', 'מועדי רישום לגני ילדים תשפ״ח 2027-2028 לפי עיר',
                f'טבלת מועדי הרישום לגני ילדים לשנת תשפ״ח ב־{len(cities)} יישובים, לפי אתרי הרשויות, עם קישור לרישום ורשימת הגנים בכל יישוב.',
                '/share.jpg?v=3', [('דף הבית', '/'), ('מועדי רישום', '/rishum/')], b)


if __name__ == '__main__':
    cities = json.load(open('cities.json', encoding='utf-8'))
    cfgs, sizes = {}, {}
    for c in cities:
        s = open(f'{c["slug"]}/index.html', encoding='utf-8').read()
        cfgs[c['slug']] = block(s, 'city')
        sizes[c['slug']] = city_page(c, cfgs[c['slug']], block(s, 'data'), cities)
    sizes['rishum'] = hub(cities, cfgs)
    big = max(sizes, key=sizes.get)
    print(f'{len(sizes)} עמודים. הגדול: {big}, {sizes[big] // 1024}KB')
