"""Create petah-tikva/index.html from the Rehovot page (shared code), with Petah Tikva's three JSON blocks and fixed strings.
Usage: python3 tools/petahtikva_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
import json, re, sys, urllib.parse, os

SRC = 'rehovot/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
no_age = sum(1 for p in D['pts'] if p['c'] == 'gan' and not p.get('age'))
sh = lambda pre: sum(1 for p in D['pts'] if p['c'] == 'shelter' and p.get('t', '').startswith(pre))
play_g = cnt('play', src='g')
garden_g = cnt('garden', src='g')
dc_g = cnt('daycare', src='g')

INFO = f'''
  <p>הפורטל מרכז לתושבי פתח תקווה עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>גני ילדים, ומרחבי הרישום של העירייה.</li>
   <li>מעונות יום.</li>
   <li>מתנ״סים ומרכזים קהילתיים.</li>
   <li>טיפות חלב, וגם תחנות סמוכות בגבעת שמואל, בבני ברק, בגני תקווה, בנחלים ובעינת.</li>
   <li>גינות ציבוריות ופארקים.</li>
   <li>גני שעשועים.</li>
   <li>מקלטים ציבוריים, מיגוניות ומרחבים מוגנים במבני ציבור.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>"בתהליך רישוי" פירושו שהמעון עדיין לא קיבל רישיון בתוקף. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>{dc_g} מעונות מופיעים רק בנתוני העירייה ולא ברשימת משרד החינוך. לגביהם אין בפורטל סטטוס רישוי של משרד החינוך.</li>
   <li>הגיל של כל גן נקבע לפי קבוצת הגיל בנתוני העירייה: טרום טרום חובה (גיל 3), טרום חובה (גיל 4) וחובה (גיל 5). ל־{no_age} גנים אין קבוצת גיל בנתונים, והם לא מופיעים כשמסננים לפי גיל.</li>
   <li>לכל כתובת מוצג מרחב הרישום שלה, לפי מפת מרחבי הרישום של העירייה. השיבוץ לגן עצמו נעשה באגף גני ילדים, לפי הכתובת.</li>
   <li>הגינות מנתוני העירייה מופיעות בלי שם, כי בנתונים אין שמות לגינות. גינות עם שם מגיעות מ־OpenStreetMap.</li>
   <li>בנתוני העירייה {cnt('shelter')} מקומות מוגנים: {sh('מקלט ציבורי')} מקלטים ציבוריים, {sh('מיגונית')} מיגוניות, {sh('מרחב מוגן')} מרחבים מוגנים במבני ציבור ו־{sh('מחסה')} מחסות בחניונים. פתיחת מקלטים ומצבם משתנים. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה. בבניינים רבים יש מרחב מוגן או מקלט בניין שלא מופיעים כאן.</li>
   <li>תורים לטיפת חלב: מוקד משרד הבריאות ‎*5400.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">המידע הפתוח של עיריית פתח תקווה במערכת ה־GIS שלה (גני ילדים, מרחבי רישום, מעונות יום, גני שעשועים, שטחים פתוחים, מתנ״סים, מקלטים ומרחבים מוגנים, שכונות וכתובות), אתר עיריית פתח תקווה (פרטי אגף גני ילדים והאגף לחינוך הגיל הרך), משרד החינוך (מעונות יום בפיקוח), משרד הבריאות (טיפות חלב) ו־OpenStreetMap (שמות גינות ופארקים, גני שעשועים ומרכזים קהילתיים נוספים ומפת הרקע; © תורמי OpenStreetMap, ברישיון ODbL). הנתונים נאספו ב־3 בדצמבר 2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'פתח תקווה', 'lat0': 32.0906, 'lon0': 34.8875,
    'src': {'g': 'GIS עיריית פתח תקווה', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'ptkids1', 'theme': 'pp-theme', 'intro': 'ptkids-intro'},
    'code': 'PTK1', 'main': 'r', 'names': {'r': 'פתח תקווה'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בפתח תקווה',
    'introSrc': 'המידע מגיע מעיריית פתח תקווה וממשרדי הממשלה. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'אגף גני ילדים, עיריית פתח תקווה', 'rows': [
            ['טלפון רישום', {'tel': '03-9052393'}],
            ['טלפון רישום נוסף', {'tel': '03-9052692'}],
            ['כתובת', 'חיים עוזר 11'],
            ['קבלת קהל', 'א׳ וה׳ 08:00-12:30, ג׳ 08:00-12:00 ו־16:00-18:00'],
            ['מענה טלפוני', 'א׳ וה׳ 12:30-14:30, ב׳ וד׳ 08:00-13:00'],
            ['רישום ושיבוץ', {'href': 'https://www.petah-tikva.muni.il/education/kindergardens/registration', 'label': 'רישום ושיבוץ לגני ילדים, באתר העירייה'}]]},
        {'t': 'האגף לחינוך הגיל הרך (לידה עד 3), עיריית פתח תקווה', 'rows': [
            ['טלפון', {'tel': '03-7405527'}],
            ['כתובת', 'מבצע דקל 3'],
            ['דוא״ל', {'ltr': 'preschoolers@ptikva.org.il'}],
            ['מעונות וטיפות חלב', {'href': 'https://www.petah-tikva.muni.il/education/toddlers', 'label': 'עמוד הגיל הרך, באתר העירייה'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ב־3.12.2026. לפי האתר, הרישום לגנים לשנת תשפ״ז התקיים בין 19.1.2026 ל־8.2.2026. מועדי הרישום לשנת תשפ״ח עוד לא פורסמו שם, ומומלץ לבדוק באתר העירייה לפני הרישום.']},
    'info': INFO, 'slug': 'petah-tikva', 'site': 'https://parentsportal.org.il/petah-tikva/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('רחובות', 'פתח תקווה').replace('/rehovot/', '/petah-tikva/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('ברחובות', 'בפתח תקווה', 3)
rep('רחובות', 'פתח תקווה')
rep('/rehovot/', '/petah-tikva/')
rep('למשל הרצל 150', 'למשל רוטשילד 40', 1)
assert 'רחובות' not in head and 'rehovot' not in head, [m.start() for m in re.finditer('rehovot|רחובות', head)]
os.makedirs('petah-tikva', exist_ok=True)
open('petah-tikva/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
