"""Create yavne/index.html from the Kiryat Ono page (shared code), with Yavne's three JSON blocks and fixed strings.
Usage: python3 tools/yavne_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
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
gan_noage = sum(1 for p in D['pts'] if p['c'] == 'gan' and not p.get('age'))
dc_e, dc_g = cnt('daycare', src='e'), cnt('daycare', src='g')
dc_rec = cnt('daycare', rec=1)
dc_approx = sum(1 for p in D['pts'] if p['c'] == 'daycare' and p.get('approx'))
gard_g, gard_o = cnt('garden', src='g'), cnt('garden', src='o')
play_g, play_o = cnt('play', src='g'), cnt('play', src='o')
comm_g, comm_o = cnt('comm', src='g'), cnt('comm', src='o')
shel = cnt('shelter')
nums = sum(len(v) for v in D['addr'].values())
REG = 'https://yavne.muni.il/uploads/n/1767791724.9675.pdf'

INFO = f'''
  <p>הפורטל מרכז לתושבי יבנה עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>גני ילדים עירוניים, לפי מערכת ה־GIS של העירייה: {gan_reg} גנים רגילים ו־{gan_sp} גני חינוך מיוחד ותקשורת.</li>
   <li>מעונות יום ומשפחתונים: {dc_e} בפיקוח משרד החינוך, ועוד {dc_g} שמופיעים רק במפת העירייה.</li>
   <li>מתנ"סים, מרכזים קהילתיים, הספרייה העירונית ומוסדות תרבות.</li>
   <li>טיפות חלב: {in_tipa} תחנות בעיר, לפי משרד הבריאות. אין תחנה סמוכה מחוץ לעיר בטווח של 1.2 ק״מ.</li>
   <li>גני שעשועים, גינות ופארקים.</li>
   <li>מקלטים ציבוריים ומיגוניות, לפי העירייה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הגיל של כל גן נקבע לפי השלב שבנתוני העירייה: גן "חובה" מוצג לגיל 5, וגן "טרום" מוצג לגיל 3 ולגיל 4, כי הנתונים לא מפרידים בין טרום חובה לטרום טרום חובה. ל־{gan_noage} גנים אין שלב בנתונים, והם מופיעים בלי גיל. השיבוץ לגן נעשה באגף החינוך לפי הכתובת ושנת הלידה.</li>
   <li>לעירייה אין מפת אזורי רישום פתוחה לגני הילדים.</li>
   <li>ברשימת משרד החינוך אין מיקום למעונות, רק כתובת. המיקום במפה נקבע לפי מספרי הבתים של העירייה, ו־{dc_approx} מעונות ממוקמים לפי מספר בית סמוך או לפי הרחוב, וזה מצוין בכרטיס. כשהכתובת או השם במפת העירייה שונים מרשימת משרד החינוך, שניהם מופיעים בכרטיס.</li>
   <li>{dc_g} המעונות שמופיעים רק במפת העירייה לא נמצאו ברשימת משרד החינוך. חלקם פרטיים ולא בפיקוח, וחלקם אולי סניף נוסף של מעון שכן ברשימה. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>שני מקלטים בנתוני העירייה הגיעו בלי מיקום תקין, והם ממוקמים לפי הכתובת.</li>
   <li>בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
   <li>תורים לטיפת חלב: מוקד משרד הבריאות ‎*5400.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">מערכת ה־GIS של עיריית יבנה (gis-net): גני ילדים, מעונות יום ({dc_g} מהם רק שם), גני שעשועים ({play_g}), פארקים ({gard_g}), מתנ"סים ומוסדות תרבות ({comm_g}), מקלטים ומיגוניות ({shel}), שכונות ומספרי בתים ({nums} בסך הכול, עם השלמות מ־OpenStreetMap). אתר העירייה: פרטי הקשר של מחלקת גני הילדים. משרד החינוך (מעונות יום בפיקוח: {dc_e}, מהם {dc_rec} מוכרים לסבסוד), משרד הבריאות (טיפות חלב) ו־OpenStreetMap (גבול העיר ומפת הרקע, {gard_o} גינות, {play_o} גני שעשועים נוספים ו־{comm_o} מרכזים קהילתיים נוספים; © תורמי OpenStreetMap, ברישיון ODbL). הנתונים נאספו ב־18 בדצמבר 2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'יבנה', 'lat0': 31.875, 'lon0': 34.74,
    'src': {'g': 'עיריית יבנה, מה־GIS העירוני', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'yvkids1', 'theme': 'pp-theme', 'intro': 'yvkids-intro'},
    'code': 'YVN1', 'main': 'r', 'names': {'r': 'יבנה'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'ביבנה',
    'introSrc': 'המידע מגיע מעיריית יבנה, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מחלקת גני ילדים, אגף החינוך, עיריית יבנה', 'rows': [
            ['טלפון', {'tel': '08-9433402'}],
            ['מענה טלפוני', 'א׳-ה׳ 11:00-13:00'],
            ['קבלת קהל', 'א׳-ה׳ 8:30-11:00, ב׳ גם 16:00-18:00'],
            ['כתובת', 'חטיבת גבעתי פינת ז׳בוטינסקי'],
            ['דוא״ל', {'href': 'mailto:ganim@yavne.muni.il', 'label': 'ganim@yavne.muni.il'}],
            ['רישום', 'מקוון באתר העירייה'],
            ['מידע', {'href': REG, 'label': 'חוברת הרישום לגני הילדים תשפ״ז, באתר העירייה'}]]}],
        'notes': ['הפרטים נלקחו מחוברת הרישום של העירייה לשנת תשפ״ז (נבדק 18.12.2026). מועדי הרישום של העירייה לתשפ״ח עוד לא נמצאו. בשנה שעברה הרישום ביבנה התקיים במועד הארצי.']},
    'info': INFO, 'slug': 'yavne', 'site': 'https://parentsportal.org.il/yavne/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית אונו', 'יבנה').replace('/kiryat-ono/', '/yavne/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('גני ילדים ומעונות יום, עם אזור הרישום שלכם', 'גני ילדים ומעונות יום, ומה הכי קרוב לבית', 1)
rep('בקריית אונו', 'ביבנה')
rep('קריית אונו', 'יבנה')
rep('/kiryat-ono/', '/yavne/')
rep('למשל הזמיר 12', 'למשל שדרות דואני 9', 1)
assert 'קריית אונו' not in head and 'kiryat-ono' not in head, [m.start() for m in re.finditer('kiryat-ono|קריית אונו', head)]
os.makedirs('yavne', exist_ok=True)
open('yavne/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
