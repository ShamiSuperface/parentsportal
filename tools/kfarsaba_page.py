"""Create kfar-saba/index.html from the Kiryat Ono page (shared code), with Kfar Saba's three JSON blocks and fixed strings.
Usage: python3 tools/kfarsaba_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
import json, re, sys, urllib.parse, os

SRC = 'kiryat-ono/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
in_tipa = sum(1 for p in D['pts'] if p['c'] == 'tipa' and not p.get('out'))
gan_sp = cnt('gan', sp=1)
gan_reg = cnt('gan') - gan_sp
gan_priv = cnt('gan', meg='פרטי')
gan_reg = gan_reg - gan_priv
out_tipa = cnt('tipa', out=1)
dc_e, dc_g = cnt('daycare', src='e'), cnt('daycare', src='g')
dc_rec = cnt('daycare', rec=1)
dc_approx = sum(1 for p in D['pts'] if p['c'] == 'daycare' and p.get('approx'))
gard_g, gard_o = cnt('garden', src='g'), cnt('garden', src='o')
play_g, play_o = cnt('play', src='g'), cnt('play', src='o')
comm_g, comm_o = cnt('comm', src='g'), cnt('comm', src='o')
shel = cnt('shelter')
nums = sum(len(v) for v in D['addr'].values())
REG = 'https://kfar-saba.muni.il/uploads/n/1767256005.4711.pdf'

INFO = f'''
  <p>הפורטל מרכז לתושבי כפר סבא עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>גני ילדים, לפי מערכת ה־GIS של העירייה: {gan_reg} גנים רשמיים (ממלכתיים, ממלכתיים דתיים, חב"ד וייחודיים), {gan_sp} גני חינוך מיוחד ו־{gan_priv} גנים פרטיים.</li>
   <li>מעונות יום ומשפחתונים: {dc_e} בפיקוח משרד החינוך, ועוד {dc_g} שמופיעים רק במפת העירייה.</li>
   <li>מוסדות תרבות של העירייה, הספרייה העירונית ומרכזים קהילתיים.</li>
   <li>טיפות חלב: {in_tipa} תחנות בעיר, לפי משרד הבריאות, ועוד {out_tipa} תחנות בהוד השרון במרחק של עד 1.2 ק״מ מגבול העיר, מסומנות "מחוץ לעיר".</li>
   <li>גני שעשועים, עם גילים, הצללה ומתקנים לפי העירייה. גינות ופארקים, כולל גינות כלבים וגינות קהילתיות.</li>
   <li>מקלטים ציבוריים, לפי העירייה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>בנתוני העירייה אין גיל לגני הילדים, ולכן אין סינון לפי גיל. השיבוץ לגן נעשה באגף החינוך לפי הכתובת ושנת הלידה.</li>
   <li>לעירייה אין מפת אזורי רישום פתוחה לגני הילדים.</li>
   <li>ברשימת משרד החינוך אין מיקום למעונות, רק כתובת. המיקום במפה נקבע לפי מספרי הבתים של העירייה, ו־{dc_approx} מעונות ממוקמים לפי הרחוב, וזה מצוין בכרטיס. כשהכתובת או השם במפת העירייה שונים מרשימת משרד החינוך, שניהם מופיעים בכרטיס.</li>
   <li>{dc_g} המסגרות שמופיעות רק במפת העירייה לא נמצאו ברשימת משרד החינוך. חלקן פרטיות ולא בפיקוח. גם הגנים הפרטיים מופיעים רק במפת העירייה. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>מקלט אחד שהעירייה מציינת שנאטם לא מוצג. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
   <li>לטיפות החלב אין נתונים עירוניים, והן מוצגות לפי משרד הבריאות בלבד. תורים: מוקד משרד הבריאות ‎*5400.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">מערכת ה־GIS של עיריית כפר סבא (gis-net): גני ילדים ומסגרות פרטיות לגיל הרך ({dc_g} מעונות ומשפחתונים רק שם), גני שעשועים ({play_g}), גינות ציבוריות, גינות כלבים וגינות קהילתיות ({gard_g}), מוסדות תרבות ({comm_g}), מקלטים ציבוריים ({shel}) ומספרי בתים ({nums} בסך הכול, עם השלמות מ־OpenStreetMap). אתר העירייה: פרטי הקשר של מחלקת הרישום. משרד החינוך (מעונות יום בפיקוח: {dc_e}, מהם {dc_rec} מוכרים לסבסוד), משרד הבריאות (טיפות חלב) ו־OpenStreetMap (גבול העיר ומפת הרקע, {gard_o} גינות, {play_o} גני שעשועים נוספים ו־{comm_o} מרכזים קהילתיים; © תורמי OpenStreetMap, ברישיון ODbL). נתוני העירייה ומשרדי הממשלה נאספו ב־19 בדצמבר 2026, ומפת OpenStreetMap ב־24 בדצמבר 2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'כפר סבא', 'lat0': 32.178, 'lon0': 34.907,
    'src': {'g': 'עיריית כפר סבא, מה־GIS העירוני', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'kskids1', 'theme': 'pp-theme', 'intro': 'kskids-intro'},
    'code': 'KFS1', 'main': 'r', 'names': {'r': 'כפר סבא'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בכפר סבא',
    'introSrc': 'המידע מגיע מעיריית כפר סבא, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מחלקת רישום, אגף החינוך, עיריית כפר סבא', 'rows': [
            ['טלפון', {'tel': '09-7649284'}],
            ['מרכז שירות לחינוך', {'tel': '09-7649244'}],
            ['WhatsApp', {'href': 'https://wa.me/972504765985', 'label': '050-4765985'}],
            ['מענה טלפוני בתקופת הרישום', 'א׳, ב׳, ה׳, ו׳ 8:30-15:00. ד׳ 8:30-13:00 ו־16:00-18:00'],
            ['קבלת קהל', 'בתיאום תור מקוון באתר העירייה'],
            ['מידע', {'href': REG, 'label': 'חוברת הרישום לכיתות א׳, באתר העירייה'}]]}],
        'notes': ['הפרטים נלקחו מחוברת הרישום של העירייה (נבדק 19.12.2026). מועדי הרישום של העירייה לגני הילדים לתשפ״ח עוד לא נמצאו, ולכן מוצג המועד הארצי.']},
    'info': INFO, 'slug': 'kfar-saba', 'site': 'https://parentsportal.org.il/kfar-saba/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית אונו', 'כפר סבא').replace('/kiryat-ono/', '/kfar-saba/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('גני ילדים ומעונות יום, עם אזור הרישום שלכם', 'גני ילדים ומעונות יום, ומה הכי קרוב לבית', 1)
rep('בקריית אונו', 'בכפר סבא')
rep('קריית אונו', 'כפר סבא')
rep('/kiryat-ono/', '/kfar-saba/')
rep('למשל הזמיר 12', 'למשל ויצמן 40', 1)
assert 'קריית אונו' not in head and 'kiryat-ono' not in head, [m.start() for m in re.finditer('kiryat-ono|קריית אונו', head)]
os.makedirs('kfar-saba', exist_ok=True)
open('kfar-saba/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
