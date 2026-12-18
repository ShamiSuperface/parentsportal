"""Create shoham/index.html from the Rosh HaAyin page (shared code), with Shoham's three JSON blocks and fixed strings.
Usage: python3 tools/shoham_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
import json, re, sys, urllib.parse, os

SRC = 'rosh-haayin/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
out_tipa = sorted({p['oc'] for p in D['pts'] if p['c'] == 'tipa' and p.get('out')})
in_tipa = sum(1 for p in D['pts'] if p['c'] == 'tipa' and not p.get('out'))
gan_sp = cnt('gan', sp=1)
gan_reg = cnt('gan') - gan_sp
gan_ph = sum(1 for p in D['pts'] if p['c'] == 'gan' and p.get('ph'))
dc_e = cnt('daycare', src='e')
dc_rec = cnt('daycare', rec=1)
dc_approx = sum(1 for p in D['pts'] if p['c'] == 'daycare' and p.get('approx'))
play_o = cnt('play', src='o')
gan_adi = [p['n'] for p in D['pts'] if p['c'] == 'gan' and p.get('a') == 'רחבת עדי']
assert not any(p['c'] == 'gan' and p.get('noLoc') for p in D['pts'])
gan_approx = sum(1 for p in D['pts'] if p['c'] == 'gan' and p.get('approx'))
nums = sum(len(v) for v in D['addr'].values())
shel = cnt('shelter')


def heb_list(xs):
    return xs[0] if len(xs) == 1 else ', '.join(xs[:-1]) + ' ו' + xs[-1]


tipa_line = f'טיפות חלב: {in_tipa} תחנות בעיר' + (f', וגם תחנות סמוכות ב{heb_list(out_tipa)}.' if out_tipa else ', לפי משרד הבריאות.')

INFO = f'''
  <p>הפורטל מרכז לתושבי שוהם עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים ביישוב.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>גני ילדים של המועצה, לפי רשימת הגנים באתר המועצה: {gan_reg} גנים רגילים ו־{gan_sp} גני חינוך מיוחד.</li>
   <li>מעונות יום ומשפחתונים בפיקוח משרד החינוך.</li>
   <li>מרכזים קהילתיים, המתנ״ס ומרכז לגיל הרך.</li>
   <li>{tipa_line}</li>
   <li>גינות ציבוריות ופארקים.</li>
   <li>גני שעשועים.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>למועצה אין מערכת מפות פתוחה. רשימת הגנים באתר המועצה כוללת שם, כתובת וטלפון, בלי מיקום. המיקום במפה נקבע לפי OpenStreetMap: גן שממופה שם בשמו, כיתת גן בבית ספר לפי בית הספר, ושאר הגנים לפי הכתובת. {gan_approx} גנים (כולל רחבת עדי) ממוקמים לפי מספר בית סמוך או לפי אמצע הרחוב, וזה מצוין בכרטיס.</li>
   <li>רחבת עדי לא מופיעה במפות הפתוחות. ארבעת הגנים שם ({heb_list(gan_adi)}) ממוקמים לפי מדריך העסקים של דפי זהב (גן בלוט, ליד תרשיש 70), והמיקום משוער.</li>
   <li>גילאים: גני טרום טרום חובה וטרום חובה מופיעים בסינון לגיל 3 ולגיל 4, וגני חובה לגיל 5. בגנים המשלבים, הדמוקרטיים והאנתרופוסופיים לא צוין באתר המועצה שלב הגיל, ולכן הם לא מופיעים בסינון לפי גיל.</li>
   <li>ברשימת משרד החינוך אין מיקום למעונות, רק כתובת. המיקום נקבע לפי מעון באותו שם ב־OpenStreetMap, או לפי הכתובת. {dc_approx} מעונות ממוקמים לפי מספר בית סמוך או לפי הרחוב.</li>
   <li>חיפוש כתובת: ב־OpenStreetMap ממופים כרגע רק {nums} מספרי בתים בשוהם. ברוב הרחובות הבית ממוקם באמצע הרחוב והמרחקים משוערים. אפשר לסמן את הבית על המפה במקום זה.</li>
   <li>"בתהליך רישוי" פירושו שהמעון עדיין לא קיבל רישיון בתוקף. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>מקלטים: למועצה אין רשימה פתוחה של מקלטים ציבוריים, וברוב הבתים בשוהם יש מרחב מוגן. במפה מופיעים רק {shel} מקלטים שממופים ב־OpenStreetMap. בשעת חירום פעלו לפי הנחיות פיקוד העורף והמועצה.</li>
   <li>הגינות, הפארקים וגני השעשועים מגיעים מ־OpenStreetMap. ייתכן שחסרים מקומות.</li>
   <li>תורים לטיפת חלב: כללית ‎*2700, מכבי ‎*3555.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">אתר המועצה המקומית שוהם: רשימת גני הילדים, רשימת מעונות היום וגילאי הרישום. משרד החינוך (מעונות יום בפיקוח: {dc_e}, מהם {dc_rec} מוכרים לסבסוד), משרד הבריאות (טיפות חלב) ו־OpenStreetMap (גבול היישוב ומפת הרקע, מיקום גנים ומעונות, מספרי בתים, גינות, {play_o} גני שעשועים, מרכזים קהילתיים ומקלטים; © תורמי OpenStreetMap, ברישיון ODbL). הנתונים נאספו ב־18 בדצמבר 2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'שוהם', 'lat0': 32.0025, 'lon0': 34.9495,
    'src': {'g': 'המועצה המקומית שוהם, מאתר המועצה', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'shkids1', 'theme': 'pp-theme', 'intro': 'shkids-intro'},
    'code': 'SHM1', 'main': 'r', 'names': {'r': 'שוהם'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בשוהם',
    'introSrc': 'המידע מגיע מהמועצה המקומית שוהם, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'המועצה המקומית שוהם', 'rows': [
            ['טלפון', {'tel': '03-9723000'}],
            ['מוקד', {'tel': '106'}],
            ['כתובת', 'האודם 63, שוהם']]},
        {'t': 'רישום לגני המועצה', 'rows': [
            ['רישום', 'מקוון, דרך אתר המועצה'],
            ['גילאי רישום לתשפ״ח', {'href': 'https://www.shoham.muni.il/duplicated-1736424601/', 'label': 'גילאי הרישום, באתר המועצה'}],
            ['רשימת הגנים', {'href': 'https://www.shoham.muni.il/1262', 'label': 'גני הילדים בשהם, באתר המועצה'}],
            ['מידע', {'href': 'https://www.shoham.muni.il/duplicated-1736332743/', 'label': 'רישום לגני מועצה, באתר המועצה'}]]},
        {'t': 'מעונות יום (היחידה לגילאי לידה עד 3)', 'rows': [
            ['מידע', {'href': 'https://www.shoham.muni.il/61/', 'label': 'מעונות היום בשהם, באתר המועצה'}]]}],
        'notes': ['הפרטים נלקחו מאתר המועצה ב־18.12.2026. באתר המועצה לא פורסמו טלפון ושעות מענה ייעודיים למחלקת החינוך, ולכן מוצג המספר הכללי של המועצה. מועדי הרישום הארציים לתשפ״ח מופיעים בלוח הרישום.']},
    'info': INFO, 'slug': 'shoham', 'site': 'https://parentsportal.org.il/shoham/'}


def block(s, bid, content):
    pat = re.compile(r'(<script id="%s" type="application/json">)(.*?)(</script>)' % bid, re.S)
    assert len(pat.findall(s)) == 1, bid
    return pat.sub(lambda m: m.group(1) + content.replace('</', '<\\/') + m.group(3), s)


s = block(s, 'data', data)
s = block(s, 'walk', walk)
s = block(s, 'city', json.dumps(CITY, ensure_ascii=False))

# fixed strings: only in the head and the static HTML before the main script
cut = s.index('<script id="data"')
head, rest = s[:cut], s[cut:]
fab = re.search(r'id="shareFab" class="fab" href="([^"]+)"', head).group(1)
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('ראש העין', 'שוהם').replace('/rosh-haayin/', '/shoham/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('גינות ומקלטים בראש העין', 'גינות ומרכזי קהילה בשוהם')
rep('ראש העין', 'שוהם')
rep('/rosh-haayin/', '/shoham/')
rep('למשל שבזי 10', 'למשל ספיר 12', 1)
assert 'ראש העין' not in head and 'rosh-haayin' not in head, [m.start() for m in re.finditer('rosh-haayin|ראש העין', head)]
os.makedirs('shoham', exist_ok=True)
open('shoham/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
