"""Create kiryat-ono/index.html from the Petah Tikva page (shared code), with Kiryat Ono's three JSON blocks and fixed strings.
Usage: python3 tools/kiryatono_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
import json, re, sys, urllib.parse, os

SRC = 'petah-tikva/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
out_tipa = sorted({p['oc'] for p in D['pts'] if p['c'] == 'tipa' and p.get('out')})
in_tipa = sum(1 for p in D['pts'] if p['c'] == 'tipa' and not p.get('out'))
gan_sp = cnt('gan', sp=1)
dc_g = cnt('daycare', src='g')


def heb_list(xs):
    return xs[0] if len(xs) == 1 else ', '.join(xs[:-1]) + ' ו' + xs[-1]


INFO = f'''
  <p>הפורטל מרכז לתושבי קריית אונו עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>גני ילדים עירוניים, לפי חוברת הרישום של העירייה.</li>
   <li>מעונות יום ומשפחתונים.</li>
   <li>מתנ״סים ומרכזי קהילה ותרבות.</li>
   <li>טיפות חלב: {in_tipa} תחנות בעיר, וגם תחנות סמוכות ב{heb_list(out_tipa)}.</li>
   <li>גינות ציבוריות, פארקים וחורשות.</li>
   <li>גני שעשועים.</li>
   <li>מקלטים, רק אלה שמופיעים ב־OpenStreetMap.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>רשימת הגנים לקוחה מחוברת הרישום של העירייה לשנת תשפ״ז, והיא משקפת את הגנים בשנת תשפ״ו. ייתכנו שינויים בשנה הבאה. לגנים אין בפורטל נתוני גיל, ולכן אין סינון לפי גיל. {gan_sp} גני חינוך מיוחד מסומנים בכרטיס.</li>
   <li>בחוברת אין מיקום לגנים, רק כתובת. המיקום במפה נקבע לפי הכתובת, ובחלק מהגנים לפי מספר בית סמוך או לפי הרחוב. כמה גנים באותה כתובת מוצגים באותה נקודה.</li>
   <li>לעירייה אין מפת אזורי רישום פתוחה. השיבוץ לגן נעשה במחלקת גני ילדים, לפי הכתובת.</li>
   <li>"בתהליך רישוי" פירושו שהמעון עדיין לא קיבל רישיון בתוקף. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>{dc_g} מעונות מופיעים רק ברשימת המעונות באתר העירייה ולא ברשימת משרד החינוך. לגביהם אין בפורטל סטטוס רישוי.</li>
   <li>הגינות והפארקים מגיעים ממפת הגינות של העירייה. גן שעשועים מסומן בכל גינה שיש בה מתקני משחקים לפי המפה.</li>
   <li>לפי אתר העירייה יש בעיר 15 מקלטים ציבוריים, אבל רשימה עם כתובות לא פורסמה. בפורטל מופיעים רק {cnt('shelter')} מקלטים שמסומנים ב־OpenStreetMap. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
   <li>חיפוש כתובת: לחלק מהרחובות אין בפורטל מספרי בתים, ואז הבית ממוקם באמצע הרחוב והמרחקים משוערים. אפשר לסמן את הבית על המפה במקום זה.</li>
   <li>תורים לטיפת חלב: מוקד משרד הבריאות ‎*5400.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">אתר עיריית קריית אונו: חוברת הרישום לגני הילדים לשנת תשפ״ז, רשימת המעונות של המחלקה לגיל הרך, מפת הגינות והפארקים ופרטי הקשר. משרד החינוך (מעונות יום בפיקוח), משרד הבריאות (טיפות חלב), GovMap (מיקום לפי כתובת לגנים ולמעונות) ו־OpenStreetMap (גבול העיר, מפת הרקע, כתובות, גינות וגני שעשועים נוספים, מרכזים קהילתיים ומקלטים; © תורמי OpenStreetMap, ברישיון ODbL). למערכת ה־GIS של העירייה אין מידע פתוח על גנים, מעונות, גינות או מקלטים. הנתונים נאספו ב־3 בדצמבר 2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'קריית אונו', 'lat0': 32.0605, 'lon0': 34.8565,
    'src': {'g': 'עיריית קריית אונו, מאתר העירייה', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'kokids1', 'theme': 'pp-theme', 'intro': 'kokids-intro'},
    'code': 'KON1', 'main': 'r', 'names': {'r': 'קריית אונו'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בקריית אונו',
    'introSrc': 'המידע מגיע מעיריית קריית אונו, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מחלקת גני ילדים, עיריית קריית אונו', 'rows': [
            ['טלפון', {'tel': '03-5300600'}],
            ['שלוחה', '3'],
            ['כתובת', 'בניין העירייה, יצחק רבין 41'],
            ['רישום לגנים', 'באתר העירייה בלבד, בתקופת הרישום'],
            ['מידע', {'href': 'https://www.kiryatono.muni.il/%D7%9E%D7%97%D7%9C%D7%A7%D7%AA-%D7%92%D7%A0%D7%99-%D7%99%D7%9C%D7%93%D7%99%D7%9D/', 'label': 'מחלקת גני ילדים, באתר העירייה'}]]},
        {'t': 'המחלקה לגיל הרך (לידה עד 3), עיריית קריית אונו', 'rows': [
            ['טלפון', {'tel': '03-5300600'}],
            ['מעונות יום', {'href': 'https://www.kiryatono.muni.il/baby/', 'label': 'רשימת המעונות, באתר העירייה'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ומחוברת הרישום ב־3.12.2026. לפי החוברת, הרישום לגנים לשנת תשפ״ז התקיים בין 19.1.2026 ל־8.2.2026, באתר העירייה בלבד. מועדי הרישום לשנת תשפ״ח לא נבדקו, ומומלץ לבדוק באתר העירייה לפני הרישום.']},
    'info': INFO, 'slug': 'kiryat-ono', 'site': 'https://parentsportal.org.il/kiryat-ono/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('פתח תקווה', 'קריית אונו').replace('/petah-tikva/', '/kiryat-ono/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('בפתח תקווה', 'בקריית אונו', 3)
rep('פתח תקווה', 'קריית אונו')
rep('/petah-tikva/', '/kiryat-ono/')
rep('למשל רוטשילד 40', 'למשל הזמיר 12', 1)
assert 'פתח תקווה' not in head and 'petah-tikva' not in head, [m.start() for m in re.finditer('petah-tikva|פתח תקווה', head)]
os.makedirs('kiryat-ono', exist_ok=True)
open('kiryat-ono/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
