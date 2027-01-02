"""Create beer-sheva/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with Beer Sheva's
three JSON blocks and fixed strings.
Usage: python3 tools/beersheva_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, reg_dates_patch.py, city_text_patch.py, rishum_pages.py, make_share_images.py beer-sheva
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
gan_mu, gan_reg = cnt('gan', src='g'), cnt('gan', src='e2')
gan_off = sum(1 for p in gans if 'לא מופיע' in p['meg'])
dc, dc_rec = cnt('daycare'), cnt('daycare', rec=1)
moved = sum(1 for p in gans if 'במקום אחר' in p['meg'])
appr = sum(1 for p in gans if p.get('approx'))
play_all, play_o = cnt('play'), cnt('play', src='o')
shade = sum(1 for p in D['pts'] if p['c'] == 'play' and 'יש הצללה' in p.get('t', ''))
gard_all, gard_o = cnt('garden'), cnt('garden', src='o')
shel, tipa = cnt('shelter'), cnt('tipa')
nums = sum(len(v) for v in D['addr'].values())

SITE = 'https://www.beer-sheva.muni.il/Residents/Education/KdamYesodi/'
REGPAGE = SITE + 'pages/rishum.aspx'
ONLINE = 'https://www.cityedu.co.il/v2/CityEdu.aspx?CustomerID=390000&PageID=26001&group=1'
GANPAGE = SITE + 'Pages/GanimList.aspx'
SEQ = 'https://www.govmap.gov.il/br7edu'
EARLY = SITE + 'GilRach/Pages/EarlyChildhoodCenter.aspx'
INFO = f'''
  <p>הפורטל מרכז לתושבי באר שבע עם ילדים מלידה ועד גיל 5 את המקומות הרלוונטיים בעיר. חלק מהנתונים חסרים או משוערים, והם מפורטים כאן תחת "מה חסר".</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_all} גני ילדים, מהם {gan_sp} גני חינוך מיוחד, עם הזרם, ולגנים שברשימת העירייה גם כתובת, קבוצת גיל וטלפון אם פורסם.</li>
   <li>{dc} מעונות יום ומשפחתונים בפיקוח משרד החינוך, מהם {dc_rec} מוכרים לסבסוד.</li>
   <li>{tipa} טיפות חלב של משרד הבריאות, כללית ומכבי.</li>
   <li>מרכזים קהילתיים, הספרייה העירונית והמרכז לגיל הרך.</li>
   <li>{play_all} גני שעשועים, רובם עם פירוט המתקנים. ב־{shade} מהם יש הצללה לפי העירייה. ועוד {gard_all} גינות ופארקים, עם ציון של גינות כלבים.</li>
   <li>{shel} מקלטים ציבוריים עם מספר המקלט, לפי נתוני העירייה.</li>
  </ul>
  <p>אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>אזורי הרישום לא מוצגים במפה. העירייה מפרסמת טבלאות לפי בית ספר ולא לפי רחוב. את רצף הגנים לפי כתובת בודקים <a href="{SEQ}" rel="noreferrer">במפת הרישום של העירייה ב־GovMap</a>.</li>
   <li>רשימת הגנים של העירייה היא לתשפ״ז. השיבוץ לתשפ״ח יפורסם בתחילת יוני.</li>
   <li>{gan_reg} גנים מופיעים במאגר משרד החינוך ולא ברשימת העירייה, רובם גני חינוך מיוחד וגנים מוכרים. הם מוצגים בלי כתובת ובלי גיל. {gan_off} מהם גנים רשמיים רגילים: לפני רישום בדקו מול העירייה שהם פעילים.</li>
   <li>{moved} גנים, רובם של חינוך מיוחד, רשומים במאגר המשרד במקום אחד ובנתוני העירייה במקום אחר. הם מוצגים לפי המשרד, עם הערה בכרטיס.</li>
   <li>המיקום של {appr} גנים משוער, והדבר מצוין בכרטיס.</li>
   <li>12 גנים שהעירייה כתבה שנסגרו לקראת תשפ״ז לא מוצגים: לביא, ענן, נוי, ריף, פילפלון, ניצני חומש, ידיד, נוגה, תאיר, נרקיס, טווס וזית. לחלק מהשמות האלה יש גם גן חינוך מיוחד, והוא מוצג.</li>
   <li>בנתוני העירייה מופיעים עוד גנים שאינם ברשימה ובמאגר, למשל צבעוני המדבר, קונכיה ולילך. הם לא מוצגים, כי לא ברור אם הם פעילים.</li>
   <li>למקלטים ולגני השעשועים אין כתובת בנתוני העירייה. "ליד" פירושו הכתובת הקרובה ביותר לנקודה.</li>
   <li>התחנה הניידת של טיפת חלב, טרם דרום, לא מוצגת כי אין לה כתובת. טלפון: <a href="tel:1700504121" dir="ltr">1700-504-121</a>.</li>
   <li>שעות הפתיחה של הספרייה העירונית שונות בין המקורות, ולכן לא מוצגות. לחלק מהמרכזים הקהילתיים לא מצאנו טלפון או שעות.</li>
   <li>במאגר משרד החינוך רשומים עוד 16 מעונות שלא מופיעים ברשימת המעונות שבפיקוח, ולכן לא מוצגים.</li>
  </ul>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הרישום לגנים לתשפ״ח: 10.1.2027 עד 29.1.2027, <a href="{ONLINE}" rel="noreferrer">באתר הרישום</a>. צריך את מספר הנכס שבחשבון הארנונה. הודעות השיבוץ יישלחו בתחילת יוני.</li>
   <li>גן חובה מיועד לילידי 2022, טרום חובה לילידי 2023 וטרום טרום חובה לילידי 2024. ברשימת העירייה "טרום" כולל את שתי הקבוצות הצעירות, ולכן הגנים האלה מסומנים לגיל 3 ו־4. ילידי 2025 לא נרשמים השנה.</li>
   <li>לגנים מוכרים שאינם רשמיים, כולל גנים חרדיים, נרשמים גם ישירות מול הגן.</li>
   <li>צהרון ניצנים מופעל על ידי חברת כיוונים. ההרשמה אליו נפרדת, והוא נפתח רק אם נרשמו לפחות 22 ילדים.</li>
   <li>למרכז לגיל הרך, ברחוב אליהו הנביא 5, מגיעים בהפניה של השירותים החברתיים.</li>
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
  <p class="note">עיריית באר שבע: רשימת הגנים לתשפ״ז ודף השינויים ({gan_mu} גנים), ומאגרי המידע הפתוחים ב־data.gov.il שעודכנו ב־27.12.2026: מיקומי הגנים, {play_all - play_o} גני שעשועים, {gard_all - gard_o} גינות כלבים, {shel} מקלטים ו־{nums:,} מספרי בתים. חברת כיוונים: מרכזים קהילתיים. משרד החינוך: מאגר מוסדות החינוך ב־data.gov.il ({gan_reg} גנים ומספרי הגנים), ומעונות יום בפיקוח ({dc}, מהם {dc_rec} מוכרים לסבסוד). משרד הבריאות: טיפות חלב. OpenStreetMap: מפת הרקע, {play_o} גני שעשועים ו־{gard_o} גינות; © תורמי OpenStreetMap, ברישיון ODbL. הנתונים נאספו ב־2.1.2027.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'באר שבע', 'lat0': 31.2520, 'lon0': 34.7915,
    'src': {'g': 'עיריית באר שבע', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'e2': 'משרד החינוך, מאגר מוסדות החינוך',
            'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'brskids1', 'theme': 'pp-theme', 'intro': 'brskids-intro'},
    'code': 'BRS1', 'main': 'r', 'names': {'r': 'באר שבע'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בבאר שבע',
    'introSrc': 'המידע מגיע מעיריית באר שבע, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מדור רישום, אגף החינוך', 'rows': [
            ['טלפון', {'tel': '074-7880603'}],
            ['שעות מענה', 'א׳-ה׳ 08:00-16:00 | ו׳ 08:00-12:00'],
            ['קבלת קהל', 'בתיאום מראש'],
            ['דוא״ל', {'href': 'mailto:rishum-h@br7.org.il', 'label': 'rishum-h@br7.org.il'}],
            ['רישום מקוון', {'href': ONLINE, 'label': 'מערכת הרישום לגנים'}],
            ['מידע', {'href': REGPAGE, 'label': 'רישום לגני ילדים, באתר העירייה'}],
            ['רצף גנים', {'href': SEQ, 'label': 'מפת הרישום לפי כתובת, ב־GovMap'}],
            ['רשימת הגנים', {'href': GANPAGE, 'label': 'גני ילדים, באתר העירייה'}]]},
        {'t': 'המרכז לגיל הרך', 'rows': [
            ['טלפון', {'tel': '08-6206301'}],
            ['כתובת', 'אליהו הנביא 5'],
            ['מידע', {'href': EARLY, 'label': 'המרכז לגיל הרך, באתר העירייה'}]]},
        {'t': 'כיוונים, צהרונים ומרכזים קהילתיים', 'rows': [
            ['אתר', {'href': 'https://www.kivunim7.co.il/', 'label': 'חברת כיוונים'}],
            ['כתובת', 'מוקד רישום ושירות לקוחות, הדסה 56']]},
        {'t': 'מוקד עירוני', 'rows': [['טלפון', {'tel': '106'}]]}],
        'notes': ['']},
    'info': INFO, 'slug': 'beer-sheva', 'site': 'https://parentsportal.org.il/beer-sheva/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'באר שבע').replace('/kiryat-malakhi/', '/beer-sheva/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'באר שבע')
rep('/kiryat-malakhi/', '/beer-sheva/')
rep('למשל ויצמן 20', 'למשל ביאליק 9', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'מלאכי' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'kiryat-malakhi' not in head
os.makedirs('beer-sheva', exist_ok=True)
open('beer-sheva/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
