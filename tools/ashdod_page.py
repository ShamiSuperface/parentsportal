"""Create ashdod/index.html from the Kiryat Ono page (shared code), with Ashdod's three JSON blocks and fixed strings.
Usage: python3 tools/ashdod_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
import json, re, sys, urllib.parse, os

SRC = 'kiryat-ono/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
in_tipa = sum(1 for p in D['pts'] if p['c'] == 'tipa' and not p.get('out'))
gan_sp = cnt('gan', sp=1)
gan_w, gan_g = cnt('gan', src='w'), cnt('gan', src='g')
out_tipa = cnt('tipa', out=1)
dc_e, dc_w, dc_rec = cnt('daycare', src='e'), cnt('daycare', src='w'), cnt('daycare', rec=1)
ap = lambda c: sum(1 for p in D['pts'] if p['c'] == c and p.get('approx'))
gard_g, gard_o = cnt('garden', src='g'), cnt('garden', src='o')
play_o = cnt('play')
comm_g, comm_o = cnt('comm', src='g'), cnt('comm', src='o')
shel = cnt('shelter')
mig = cnt('shelter', n='מיגונית')
nums = sum(len(v) for v in D['addr'].values())
EDU = 'https://www.ashdod.muni.il/he-il/אתר-העיר/חינוך/רישום-למוסדות-חינוך/רישום-לשנת-הלימודים-תשפ-ח/רישום-לגני-הילדים/'
ZMAP = 'https://www.ashdod.muni.il/media/16511754/whatsapp-image-2023-12-19-at-15-31-28-2.jpeg'
q = lambda u: urllib.parse.quote(u, safe=':/')

INFO = f'''
  <p>הפורטל מרכז לתושבי אשדוד עם ילדים מלידה ועד גיל 5 את המקומות הרלוונטיים בעיר.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>גני ילדים: {gan_w} גנים מרשימת העירייה, ועוד {gan_g} שמופיעים רק במפת העירייה. {gan_sp} מהגנים הם גני חינוך מיוחד. אפשר לסנן לפי גיל.</li>
   <li>מעונות יום ומשפחתונים: {dc_e} בפיקוח משרד החינוך, ועוד {dc_w} שמופיעים רק ברשימת העירייה.</li>
   <li>מתנ"סים, מרכזי אמנויות, מוזיאון וספריות.</li>
   <li>טיפות חלב: {in_tipa} תחנות בעיר, לפי משרד הבריאות, ועוד תחנה בבני דרום במרחק של עד 1.2 ק״מ מגבול העיר, מסומנת "מחוץ לעיר".</li>
   <li>גני שעשועים, גינות ופארקים, כולל גינות כלבים וגינות קהילתיות.</li>
   <li>{shel} מקלטים ציבוריים ומיגוניות, לפי העירייה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הגילים בגנים הם לפי הגדרת העירייה: גן טרום חובה לגילי 3 ו־4, וגן חובה לגיל 5. לגנים של החינוך המיוחד לא תמיד צוין גיל.</li>
   <li>לפי העירייה, בשיבוץ לגן יש קדימות לילדים שגרים באותו רובע. לכן הרובע מופיע בכרטיס. מפת אזורי הרישום שפורסמה באתר העירייה היא תמונה משנת 2023, ולא ציירנו לפיה גבולות: <a href="{ZMAP}" rel="noreferrer">מפת הגנים הממלכתיים</a>. השיבוץ הסופי נקבע בעירייה.</li>
   <li>{gan_g} הגנים שמופיעים רק במפת העירייה מסומנים בכרטיס. ייתכן שחלקם נסגרו או שינו שם. שמות נוספים במפה, שנמצאים צמוד לגן מהרשימה, נראים כשמות קודמים ולא נוספו.</li>
   <li>ברשימת משרד החינוך אין מיקום למעונות, רק כתובת. המיקום במפה נקבע לפי מספרי הבתים של העירייה. {ap('daycare')} מעונות ו־{ap('gan')} גנים ממוקמים בקירוב לפי הרחוב, וזה מצוין בכרטיס.</li>
   <li>{dc_w} המסגרות שמופיעות רק ברשימת העירייה לא נמצאו ברשימת משרד החינוך. לפני רישום בדקו רישיון, מחיר וזמינות מקום.</li>
   <li>בנתוני העירייה אין גני שעשועים, והם מוצגים לפי OpenStreetMap. לכן הרשימה חלקית.</li>
   <li>ארבעה מקלטים שהעירייה מציינת כפסולים לא מוצגים. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
   <li>תורים לטיפת חלב: מוקד משרד הבריאות ‎*5400.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">אתר עיריית אשדוד: רשימת גני הילדים ({gan_w}), רשימת מעונות הגיל הרך ({dc_w} רק שם), גינות כלבים ופרטי הרישום. מערכת ה־GIS של העירייה (gis-net): מיקום הגנים ו־{gan_g} גנים נוספים, גינות ופארקים ({gard_g}), מוסדות תרבות ({comm_g}), מקלטים ({shel}, מהם {mig} מיגוניות), רובעים ומספרי בתים ({nums} בסך הכול, עם השלמות מ־OpenStreetMap). משרד החינוך (מעונות יום בפיקוח: {dc_e}, מהם {dc_rec} מוכרים לסבסוד), משרד הבריאות (טיפות חלב) ו־OpenStreetMap (גבול העיר ומפת הרקע, {play_o} גני שעשועים, {gard_o} גינות ו־{comm_o} מוסדות תרבות; © תורמי OpenStreetMap, ברישיון ODbL). כל הנתונים נאספו ב־24 בדצמבר 2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'אשדוד', 'lat0': 31.79, 'lon0': 34.65,
    'src': {'g': 'עיריית אשדוד, מה־GIS העירוני', 'w': 'עיריית אשדוד, אתר העירייה', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'ashkids1', 'theme': 'pp-theme', 'intro': 'ashkids-intro'},
    'code': 'ASD1', 'main': 'r', 'names': {'r': 'אשדוד'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'באשדוד',
    'introSrc': 'המידע מגיע מעיריית אשדוד, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מרכז הרישום, עיריית אשדוד', 'rows': [
            ['טלפון', {'tel': '08-9568282'}],
            ['דוא"ל', {'href': 'mailto:rishum@ashdod.muni.il', 'label': 'rishum@ashdod.muni.il'}],
            ['כתובת', 'הקליטה 4, מרכז השירות לתושב, קומה 2'],
            ['קבלת קהל', 'א׳, ב׳, ג׳, ה׳ 8:30-13:00'],
            ['רישום מקוון', {'href': 'https://education.metropolinet.co.il/#/home?muniCode=70', 'label': 'מערכת הרישום של אשדוד'}],
            ['מידע', {'href': q(EDU), 'label': 'רישום לגני הילדים לתשפ״ח, באתר העירייה'}]]},
        {'t': 'גיל הרך, עיריית אשדוד', 'rows': [
            ['אגף גני הילדים', {'tel': '08-8545387'}],
            ['לידה עד גיל 3', {'tel': '08-8673340'}],
            ['משפחתונים', {'tel': '08-8545377'}]]}],
        'notes': ['באשדוד הרישום לגני הילדים לתשפ״ח נפתח ביום ראשון, 10.1.2027, בשעה 8:00. לפי העירייה, למי שנרשם אחרי 31.1.2027 לא מובטח מקום. הפרטים נלקחו מאתר העירייה (נבדק 24.12.2026).']},
    'info': INFO, 'slug': 'ashdod', 'site': 'https://parentsportal.org.il/ashdod/'}


def block(s, bid, content):
    pat = re.compile(r'(<script id="%s" type="application/json">)(.*?)(</script>)' % bid, re.S)
    assert len(pat.findall(s)) == 1, bid
    return pat.sub(lambda m: m.group(1) + content.replace('</', '<\\/') + m.group(3), s)


s = block(s, 'data', data)
s = block(s, 'walk', walk)
s = block(s, 'city', json.dumps(CITY, ensure_ascii=False))

cut = s.index('<script id="data"')
head, rest = s[:cut], s[cut:]
fab = re.search(r'id="shareFab" class="fab" href="([^"]+)"', head).group(1)
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית אונו', 'אשדוד').replace('/kiryat-ono/', '/ashdod/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('גני ילדים ומעונות יום, עם אזור הרישום שלכם', 'גני ילדים ומעונות יום, ומה הכי קרוב לבית', 1)
rep('בקריית אונו', 'באשדוד')
rep('קריית אונו', 'אשדוד')
rep('/kiryat-ono/', '/ashdod/')
rep('למשל הזמיר 12', 'למשל הציונות 47', 1)
assert 'קריית אונו' not in head and 'kiryat-ono' not in head, [m.start() for m in re.finditer('kiryat-ono|קריית אונו', head)]
os.makedirs('ashdod', exist_ok=True)
open('ashdod/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
