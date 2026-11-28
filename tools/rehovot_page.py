"""Create rehovot/index.html from the Holon page (shared code), with Rehovot's three JSON blocks and fixed strings.
Usage: python3 tools/rehovot_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
import json, re, sys, urllib.parse, os

SRC = 'holon/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
no_age = sum(1 for p in D['pts'] if p['c'] == 'gan' and not p.get('age'))
school_sh = sum(1 for p in D['pts'] if p['c'] == 'shelter' and p.get('t', '').startswith('מקלט בבית ספר'))

INFO = f'''
  <p>הפורטל מרכז לתושבי רחובות עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>גני ילדים, ואזורי הרישום לגנים הממלכתיים ולגנים הממלכתיים־דתיים.</li>
   <li>מעונות יום.</li>
   <li>מתנ״סים ומרכזים קהילתיים.</li>
   <li>טיפות חלב, וגם תחנות סמוכות בנס ציונה ובקריית עקרון.</li>
   <li>גינות ציבוריות ופארקים.</li>
   <li>גני שעשועים.</li>
   <li>מקלטים עירוניים.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>"בתהליך רישוי" פירושו שהמעון עדיין לא קיבל רישיון בתוקף. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>הגיל של כל גן נקבע לפי שלב הגן בנתוני העירייה: טרום טרום חובה (גיל 3), טרום חובה (גיל 4) וחובה (גיל 5). ל־{no_age} גנים אין שלב בנתונים, והם לא מופיעים כשמסננים לפי גיל.</li>
   <li>לכל כתובת מוצגים שני אזורי רישום, לפי שתי המפות של העירייה: אזור רישום לגנים ממלכתיים ואזור רישום לגנים ממלכתיים־דתיים. השיבוץ עצמו נעשה במחלקת גני ילדים.</li>
   <li>לפי אתר העירייה, לגנים העל־אזוריים אפשר להירשם מכל העיר: גן חמניות (מונטסורי), גן השיטה (גן פתוח), הגן הדמוקרטי וגן הקיימות הקהילתי הדמוקרטי.</li>
   <li>גני השעשועים מגיעים מ־OpenStreetMap בלבד, כי בנתוני העירייה אין רשימה שלהם. ייתכן שחסרים גני שעשועים. אפשר להציע אותם בכפתור "הציעו מקום".</li>
   <li>בנתוני העירייה {cnt('shelter')} מקלטים, מהם {school_sh} בבתי ספר. פתיחת מקלטים ומצבם משתנים. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה. בבניינים רבים יש מרחב מוגן או מקלט בניין שלא מופיעים כאן.</li>
   <li>תורים לטיפת חלב: מוקד משרד הבריאות ‎*5400.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">מערכת ה־GIS של עיריית רחובות (גני ילדים, אזורי רישום לגנים, מעונות יום, גינות ציבוריות, מקלטים עירוניים, שכונות ומספרי בתים), אתר עיריית רחובות (פרטי מחלקת גני ילדים והגנים העל־אזוריים), משרד החינוך (מעונות יום בפיקוח), משרד הבריאות (טיפות חלב) ו־OpenStreetMap (גני שעשועים, מרכזים קהילתיים, גינות נוספות ומפת הרקע; © תורמי OpenStreetMap, ברישיון ODbL). הנתונים נאספו ב־28 בנובמבר 2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'רחובות', 'lat0': 31.8934, 'lon0': 34.8067,
    'src': {'g': 'GIS עיריית רחובות', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'rhvkids1', 'theme': 'pp-theme', 'intro': 'rhvkids-intro'},
    'code': 'RHV1', 'main': 'r', 'names': {'r': 'רחובות'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום לגנים ממלכתיים', 'd': 'אזור רישום לגנים ממלכתיים־דתיים'},
    'zoneLabel': {'r': 'ממלכתי', 'd': 'ממלכתי־דתי'},
    'inCity': 'ברחובות',
    'introSrc': 'המידע מגיע מעיריית רחובות וממשרדי הממשלה. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [{'t': 'מחלקת גני ילדים, עיריית רחובות', 'rows': [
        ['טלפון', {'tel': '08-9392656'}],
        ['כתובת', 'ביל״ו 2, קומה 3'],
        ['קבלת קהל', 'א׳-ה׳ 08:00-12:00, ג׳ גם 16:00-18:00'],
        ['גני ילדים ואזורי רישום', {'href': 'https://www.rehovot.muni.il/גני-ילדים/', 'label': 'עמוד גני הילדים, באתר העירייה'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ב־28.11.2026. מועדי הרישום לגנים לשנת תשפ״ח לא נמצאו באתר העירייה, ומומלץ לבדוק שם לפני הרישום.']},
    'info': INFO, 'slug': 'rehovot', 'site': 'https://parentsportal.org.il/rehovot/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('חולון', 'רחובות').replace('/holon/', '/rehovot/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('בחולון', 'ברחובות', 3)
rep('חולון', 'רחובות')
rep('/holon/', '/rehovot/')
rep('למשל סוקולוב 20', 'למשל הרצל 150', 1)
assert 'חולון' not in head and 'holon' not in head, [m.start() for m in re.finditer('holon|חולון', head)]
os.makedirs('rehovot', exist_ok=True)
open('rehovot/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
