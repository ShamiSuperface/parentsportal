"""Create ashkelon/index.html from the Kiryat Ono page (shared code), with Ashkelon's three JSON blocks and fixed strings.
Usage: python3 tools/ashkelon_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
import json, re, sys, urllib.parse, os

SRC = 'kiryat-ono/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
in_tipa = sum(1 for p in D['pts'] if p['c'] == 'tipa' and not p.get('out'))
gan_sp, gan_w, gan_g = cnt('gan', sp=1), cnt('gan', src='w'), cnt('gan', src='g')
dc, dc_rec = cnt('daycare'), cnt('daycare', rec=1)
ap = lambda c: sum(1 for p in D['pts'] if p['c'] == c and p.get('approx'))
gard_g, gard_o, play_g, play_o = cnt('garden', src='g'), cnt('garden', src='o'), cnt('play', src='g'), cnt('play', src='o')
comm, shel = cnt('comm'), cnt('shelter')
nums = sum(len(v) for v in D['addr'].values())
q = lambda u: urllib.parse.quote(u, safe=':/')
EDU = q('https://ashkelon.muni.gov.il/he/שירותים-לתושב/חינוך/רישום-לגני-ילדים-ובתי-הספר/')
BOOK = q('https://ashkelon.muni.gov.il/media/s1hht20h/גני_ילדים_תשפ-ח.pdf')
SHEL = q('https://ashkelon.muni.gov.il/he/אתר-חירום/רשימת-מקלטים-בעיר/')

INFO = f'''
  <p>הפורטל מרכז לתושבי אשקלון עם ילדים מלידה ועד גיל 5 את המקומות הרלוונטיים בעיר.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>גני ילדים: {gan_w} גנים מרשימות העירייה לתשפ״ז, ועוד {gan_g} שמופיעים רק במפת העירייה. {gan_sp} מהגנים הם גני חינוך מיוחד. אפשר לסנן לפי גיל.</li>
   <li>מעונות יום ומשפחתונים: {dc} בפיקוח משרד החינוך, מהם {dc_rec} מוכרים לסבסוד.</li>
   <li>מרכזים קהילתיים, ספרייה, מוזיאון וקונסרבטוריון.</li>
   <li>טיפות חלב: {in_tipa} תחנות בעיר, לפי משרד הבריאות.</li>
   <li>גני שעשועים, גינות ופארקים, כולל גינות כלבים.</li>
   <li>{shel} מקלטים ציבוריים, לפי רשימת העירייה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>גילי הרישום בגנים הם לפי רשימת העירייה לתשפ״ז, והם יכולים להשתנות בתשפ״ח. בגנים המוכרים שאינם רשמיים תרגמנו את שם השלב לגיל: טרום טרום חובה הוא גיל 3, טרום חובה גיל 4 וחובה גיל 5. לגני החינוך המיוחד לא צוין גיל.</li>
   <li>לפי <a href="{BOOK}" rel="noreferrer">חוברת הרישום של העירייה</a>, העיר מחולקת לאשכולות רישום לפי מקום המגורים. לא מצאנו מפה או רשימת רחובות של האשכולות, ולכן הם לא מוצגים כאן. מערכת הרישום מציגה את הגנים שפתוחים לכתובת שלכם.</li>
   <li>{gan_g} הגנים שמופיעים רק במפת העירייה מסומנים בכרטיס. ייתכן שחלקם נסגרו, עברו או שינו שם.</li>
   <li>המיקום נקבע לפי מפת העירייה ולפי הכתובת. {ap('daycare')} מעונות ו־{ap('gan')} גנים ממוקמים בקירוב לפי הרחוב, וזה מצוין בכרטיס.</li>
   <li>גני השעשועים מוצגים לפי מתקני המשחק שהעירייה מיפתה, עם השלמות מ־OpenStreetMap. המיפוי העירוני של המתקנים והגינות אינו חדש, וייתכן שמתקנים הוחלפו או נוספו.</li>
   <li>המקלטים מוצגים לפי <a href="{SHEL}" rel="noreferrer">הרשימה באתר העירייה</a>. מקלטים שמופיעים רק במפה העירונית משנת 2021 לא הוצגו. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
   <li>תורים לטיפת חלב: מוקד משרד הבריאות ‎*5400.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">אתר עיריית אשקלון: רשימת הגנים הממלכתיים והממלכתיים דתיים (11.10.2026), רשימת גני החינוך המיוחד (17.12.2026), רשימת הגנים המוכרים שאינם רשמיים (4.11.2026), רשימת המקלטים ופרטי הרישום. מפות העירייה ב־ArcGIS Online: מיקום הגנים ו־{gan_g} גנים נוספים, מתקני משחק ({play_g} גני שעשועים), גינות ופארקים ({gard_g}) ומיקום המקלטים. רשת אשקלון והחברה העירונית: מרכזים קהילתיים וקונסרבטוריון. GovMap, המרכז למיפוי ישראל: מספרי בתים ({nums} בסך הכול, עם השלמות מ־OpenStreetMap) ומיקום המוזיאון. משרד החינוך (מעונות יום בפיקוח: {dc}), משרד הבריאות (טיפות חלב) ו־OpenStreetMap (גבול העיר, השכונות ומפת הרקע, {play_o} גני שעשועים, {gard_o} גינות, הספרייה והיכל התרבות; © תורמי OpenStreetMap, ברישיון ODbL). כל הנתונים נאספו ב־25 בדצמבר 2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'אשקלון', 'lat0': 31.67, 'lon0': 34.57,
    'src': {'g': 'עיריית אשקלון, ממפות העירייה', 'w': 'עיריית אשקלון, אתר העירייה', 'n': 'רשת אשקלון והחברה העירונית', 'v': 'GovMap, המרכז למיפוי ישראל',
            'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap', 'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'aklkids1', 'theme': 'pp-theme', 'intro': 'aklkids-intro'},
    'code': 'AKL1', 'main': 'r', 'names': {'r': 'אשקלון'}, 'multi': False,
    'zoneKind': {'r': 'אשכול רישום'},
    'inCity': 'באשקלון',
    'introSrc': 'המידע מגיע מעיריית אשקלון, ממשרדי הממשלה, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מחלקת הרישום, עיריית אשקלון', 'rows': [
            ['טלפון', {'tel': '08-6792339'}],
            ['דוא"ל', {'href': 'mailto:bkrishum@ashkelon.muni.il', 'label': 'bkrishum@ashkelon.muni.il'}],
            ['מענה טלפוני', 'א׳ עד ה׳ 9:00-12:30, לפי אתר העירייה'],
            ['רישום מקוון', {'href': 'https://www.edu-reg.co.il/login?cid=2520352&sys=0&sub=1&year=2027', 'label': 'מערכת הרישום של אשקלון'}],
            ['מידע', {'href': EDU, 'label': 'רישום לגנים ולבתי הספר, באתר העירייה'}],
            ['חוברת', {'href': BOOK, 'label': 'חוברת הרישום לגנים לתשפ״ח (PDF)'}]]},
        {'t': 'גיל הרך, אשקלון', 'rows': [
            ['המחלקה לקדם יסודי', {'tel': '08-6792580'}],
            ['המחלקה לחינוך מיוחד', {'tel': '08-6792316'}],
            ['מעונות החברה העירונית', {'tel': '08-9724491'}],
            ['מוקד עירוני', {'tel': '106'}]]}],
        'notes': ['באשקלון הרישום לגני הילדים לתשפ״ח נערך מ־10.1.2027 עד 30.1.2027, באינטרנט בלבד. גם ילדים שלומדים השנה בגן עירוני חייבים להירשם מחדש, ובוחרים שלושה גנים. לפי העירייה, השיבוצים יפורסמו ב־8.6.2027, וערעורים יוגשו מ־13.6.2027 עד 19.6.2027. בקשה להכרה בזכאות לחינוך מיוחד: עד 31.3.2027. הפרטים נלקחו מחוברת הרישום ומאתר העירייה (נבדק 25.12.2026).']},
    'info': INFO, 'slug': 'ashkelon', 'site': 'https://parentsportal.org.il/ashkelon/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית אונו', 'אשקלון').replace('/kiryat-ono/', '/ashkelon/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('גני ילדים ומעונות יום, עם אזור הרישום שלכם', 'גני ילדים ומעונות יום, ומה הכי קרוב לבית', 1)
rep('בקריית אונו', 'באשקלון')
rep('קריית אונו', 'אשקלון')
rep('/kiryat-ono/', '/ashkelon/')
rep('למשל הזמיר 12', 'למשל הר כנען 20', 1)
assert 'קריית אונו' not in head and 'kiryat-ono' not in head, [m.start() for m in re.finditer('kiryat-ono|קריית אונו', head)]
os.makedirs('ashkelon', exist_ok=True)
open('ashkelon/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
