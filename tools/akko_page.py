"""Create akko/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with Akko's
three JSON blocks and fixed strings.
Usage: python3 tools/akko_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, reg_dates_patch.py, city_text_patch.py, rishum_pages.py, make_share_images.py akko
and sync_cities.py."""
import collections, json, re, sys, urllib.parse, os

SRC = 'kiryat-malakhi/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
gans = [p for p in D['pts'] if p['c'] == 'gan']
gan_all, gan_sp = len(gans), sum(1 for p in gans if p.get('sp'))
gan_noage = sum(1 for p in gans if not p.get('age') and not p.get('sp'))
dc, dc_rec = cnt('daycare'), cnt('daycare', rec=1)
play_o, play_v = cnt('play', src='o'), cnt('play', src='v')
gard_o, gard_v = cnt('garden', src='o'), cnt('garden', src='v')
S = collections.Counter(re.sub(r' \d+$', '', p['n']) for p in D['pts'] if p['c'] == 'shelter')
shel, school, cover, other = S['מקלט ציבורי'], S['מקלט בבית ספר'], S['מחסה'], S['מקלט במבנה ציבור']
assert shel + school + cover + other == cnt('shelter')
tipa = sum(1 for p in D['pts'] if p['c'] == 'tipa' and not p.get('out'))
arab = sum(1 for p in gans if 'ערבי' in p.get('meg', ''))
only = cnt('gan', src='e2')
assert cnt('tipa') - tipa == 1
nums = sum(len(v) for v in D['addr'].values())

SITE = 'https://www.akko.muni.il/he/'
LIST = SITE + 'מוסדות-חינוך/'
REGN = SITE + 'רישום-לגנים-תשפ-ה/'
YAM = SITE + 'duplicated-1798707094/'
SYS = 'https://education.metropolinet.co.il/#/home'
MAKO = 'https://www.mako.org.il/'
TZ = 'https://www.mako.org.il/page.php?type=matClass&id=4360&m=20'
INFO = f'''
  <p>הפורטל מרכז לתושבי עכו עם ילדים מלידה ועד גיל 5 את המקומות הרלוונטיים בעיר. חלק מהנתונים חסרים או משוערים, והם מפורטים כאן תחת "מה חסר".</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_all} גני ילדים, מהם {gan_sp} גני חינוך מיוחד, עם הזרם של כל גן: ממלכתי, ממלכתי דתי, ממלכתי ערבי או חרדי. {arab} גנים שייכים לחינוך הערבי.</li>
   <li>{dc} מעונות יום ומשפחתונים בפיקוח משרד החינוך.</li>
   <li>{tipa} טיפות חלב בעיר, ועוד תחנה אחת סמוכה בעין המפרץ.</li>
   <li>מרכזים קהילתיים, מרכזים לגיל הרך וספרייה עירונית.</li>
   <li>גני שעשועים, גינות, פארקים וגינות כלבים.</li>
   <li>{shel} מקלטים ציבוריים, {school} מקלטים בבתי ספר, {cover} מחסות בעיר העתיקה ו־{other} מקלטים במבני ציבור, לפי העירייה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>שני לוחות חופשות</h3>
  <p>בעכו יש גנים של החינוך העברי וגנים של החינוך הערבי, וימי החופשה שלהם שונים. בלוח החופשות בוחרים את הלוח המתאים. לא מצאנו לוח עירוני, ולכן שני הלוחות הם של משרד החינוך.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>{only} גנים רשומים כפעילים במשרד החינוך, אבל לא מופיעים ברשימת העירייה, והדבר מצוין בכרטיס. לפני רישום בדקו מול אגף החינוך, 04-9956040.</li>
   <li>ל־{gan_noage} גנים לא מוצג גיל, כי הוא לא כתוב במקור. גם בגני החינוך המיוחד לא מוצג גיל.</li>
   <li>העירייה משבצת לפי כתובת המגורים, אבל לא מצאנו מפה או טבלה של אזורי רישום, ולכן לא מוצג אזור לפי כתובת.</li>
   <li>לכמה גנים הכתובת ברשימת העירייה חלקית, למשל "העיר העתיקה", או רחוקה מהמיקום במשרד החינוך. הכתובת המוצגת היא של העירייה, ומיקום משוער מצוין בכרטיס.</li>
   <li>בגנים וברחובות של העיר העתיקה אין ברוב המקרים מספרי בתים במפות, ולכן המיקום שם משוער.</li>
   <li>העירייה לא מפרסמת רשימה של גני שעשועים. המקומות לקוחים ממפות כלליות, ולרובם אין שם.</li>
   <li>לספרייה העירונית לא פורסם רחוב, ולכן המיקום שלה משוער.</li>
   <li>בכמה מקלטים הכתובת במפת העירייה לא תואמת לנקודה. המיקום על המפה הוא של העירייה. בשעת חירום בדקו מול המוקד העירוני.</li>
   <li>שמות השכונות במפה הם נקודות ציון, בלי גבולות.</li>
  </ul>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הגיל בכרטיס הגן הוא לפי השלב ברשימת העירייה: טרום חובה לגילי 3 ו־4, וחובה לגיל 5.</li>
   <li>השיבוץ לפי הכתובת של משלמי הארנונה, והקדמת הרישום לא נותנת עדיפות. מי שנרשמים אחרי המועד מאבדים עדיפות. גן עם מעט נרשמים עלול לא להיפתח.</li>
   <li>לתושבי רמות ים יש טופס רישום נפרד, והקישור אליו בפרטי הקשר.</li>
   <li>צהרוני "ניצנים" של המרכזים הקהילתיים פועלים בתשפ״ז בימים א׳ עד ה׳ עד 16:00, עד 30.6.2027. המחיר בגנים 1,500 ש״ח לשנה, והקבוצה נפתחת עם 18 נרשמים לפחות.</li>
   <li>במעונות של רשת המרכזים הקהילתיים (עפרוני, חלומוטף, צעד ראשון, ברל׳ה וכרמים) הגילים הם 3 חודשים עד 3 שנים, והשעות 7:00 עד 16:00.</li>
   <li>"בתהליך רישוי" פירושו שהמעון עדיין לא קיבל רישיון בתוקף. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">עיריית עכו: רשימת הגנים, טלפונים ופרטי קשר, מאתר העירייה, והמקלטים מהמפה העירונית. החברה למרכזים קהילתיים בעכו: מרכזים, שעות, מעונות וצהרונים. משרד החינוך: מעונות יום בפיקוח ({dc}, מהם {dc_rec} מוכרים לסבסוד) ומאגר מוסדות החינוך ב־data.gov.il, לזרם ולחלק מהמיקומים. משרד הבריאות: טיפות חלב. GovMap, המרכז למיפוי ישראל: {nums:,} מספרי בתים, {play_v} גני שעשועים, {gard_v} גינות ושמות השכונות. OpenStreetMap: מפת הרקע, {play_o} גני שעשועים ו־{gard_o} גינות ופארקים; © תורמי OpenStreetMap, ברישיון ODbL. הנתונים נאספו ב־1.1.2027.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'עכו', 'lat0': 32.9280, 'lon0': 35.0820,
    'src': {'g': 'עיריית עכו, מאתר העירייה ומהמפה העירונית, ואתר המרכזים הקהילתיים', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'e2': 'משרד החינוך, מאגר מוסדות החינוך', 'v': 'GovMap, המרכז למיפוי ישראל',
            'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'akkkids1', 'theme': 'pp-theme', 'intro': 'akkkids-intro'},
    'code': 'AKK1', 'main': 'r', 'names': {'r': 'עכו'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בעכו',
    'introSrc': 'המידע מגיע מעיריית עכו, ממשרדי הממשלה, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'רישום לגני ילדים, אגף החינוך', 'rows': [
            ['טלפון', {'tel': '04-9956040'}],
            ['שעות', 'א׳-ה׳ 08:00-15:30 | קבלת קהל: ג׳ 16:00-18:00'],
            ['כתובת', 'ויצמן 35, קומה 1'],
            ['דואר אלקטרוני', {'ltr': 'ganim@akko.muni.il'}],
            ['רישום מקוון', {'href': SYS, 'label': 'מערכת הרישום'}],
            ['הנחיות הרישום', {'href': REGN, 'label': 'רישום לגנים, באתר העירייה'}],
            ['תושבי רמות ים', {'href': YAM, 'label': 'טופס רישום נפרד'}],
            ['רשימת הגנים', {'href': LIST, 'label': 'מוסדות החינוך, באתר העירייה'}]]},
        {'t': 'תמיכה טלפונית ברישום', 'rows': [
            ['טלפון', {'tel': '04-9956249'}],
            ['שעות', 'א׳-ה׳ 8:30-12:30 | א׳, ג׳ גם 16:00-18:00']]},
        {'t': 'היחידה לגיל הרך, לידה עד 3', 'rows': [['טלפון', {'tel': '04-9019873'}], ['כתובת', 'עפרוני 10']]},
        {'t': 'צהרונים, המרכזים הקהילתיים', 'rows': [
            ['בית העם', {'tel': '04-6753001'}],
            ['בית היימן', {'tel': '04-6753002'}],
            ['פרטים', {'href': TZ, 'label': 'צהרוני ניצנים לתשפ״ז'}]]},
        {'t': 'מעונות היום של המרכזים הקהילתיים', 'rows': [
            ['טלפון', {'tel': '04-6753125'}],
            ['אתר', {'href': MAKO, 'label': 'המרכזים הקהילתיים בעכו'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ומאתר המרכזים הקהילתיים ב־1.1.2027.']},
    'info': INFO, 'slug': 'akko', 'site': 'https://parentsportal.org.il/akko/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'עכו').replace('/kiryat-malakhi/', '/akko/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'עכו')
rep('/kiryat-malakhi/', '/akko/')
rep('למשל ויצמן 20', 'למשל הרצל 24', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'מלאכי' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'kiryat-malakhi' not in head
os.makedirs('akko', exist_ok=True)
open('akko/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
