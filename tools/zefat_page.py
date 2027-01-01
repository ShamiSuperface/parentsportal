"""Create zefat/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with Safed's
three JSON blocks and fixed strings.
Usage: python3 tools/zefat_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, reg_dates_patch.py, city_text_patch.py, rishum_pages.py, make_share_images.py zefat
and sync_cities.py."""
import json, re, sys, urllib.parse, os

SRC = 'kiryat-malakhi/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
gans = [p for p in D['pts'] if p['c'] == 'gan']
gan_all, gan_sp = len(gans), sum(1 for p in gans if p.get('sp'))
gan_city = sum(1 for p in gans if p['src'] == 'g')
dc, dc_rec = cnt('daycare'), cnt('daycare', rec=1)
play_o, play_v = cnt('play', src='o'), cnt('play', src='v')
gard_o, gard_v = cnt('garden', src='o'), cnt('garden', src='v')
shel, tipa = cnt('shelter'), sum(1 for p in D['pts'] if p['c'] == 'tipa' and not p.get('out'))
assert cnt('tipa') == tipa + 1
nums = sum(len(v) for v in D['addr'].values())

SITE = 'https://www.zefat.muni.il/'
REGN = SITE + 'units/education/rishumganiim/'
ACC = SITE + 'accessible-gardens/'
BOOK = 'https://www.calameo.com/read/00628572452496afcfd5f'
MATNAS = 'https://matnas-zefat.co.il/'
INFO = f'''
  <p>הפורטל מרכז לתושבי צפת עם ילדים מלידה ועד גיל 5 את המקומות הרלוונטיים בעיר. חלק מהנתונים חסרים או משוערים, והם מפורטים כאן תחת "מה חסר".</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_all} גני ילדים: {gan_city} מרשימת העירייה לשנת תשפ״ז, עם גילים וזרם, ועוד {gan_all - gan_city} ממאגר משרד החינוך, מהם {gan_sp} גני חינוך מיוחד.</li>
   <li>{dc} מעונות יום בפיקוח משרד החינוך.</li>
   <li>המרכז לגיל הרך, מרכזים קהילתיים ושני סניפי ספרייה.</li>
   <li>{tipa} טיפות חלב בעיר ואחת סמוכה, במירון. לקביעת תור: <span dir="ltr">*5400</span>.</li>
   <li>גני שעשועים, גינות ופארקים.</li>
   <li>{shel} מקלטים ציבוריים, לפי העירייה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>העירייה לא מפרסמת כתובות וטלפונים של הגנים, רק שכונה. המיקום נקבע לפי GovMap, ועדת הבחירות המרכזית ומשרד החינוך, ובמקרים של סתירה העדפנו את הנקודה שבשכונה הנכונה. מיקום משוער מצוין בכרטיס.</li>
   <li>{gan_all - gan_city} גנים רשומים במשרד החינוך אבל לא מופיעים ברשימת העירייה. רובם חרדיים מוכרים שאינם רשמיים, והיתר בעיקר גני חינוך מיוחד. להם לא מוצג גיל.</li>
   <li>עשרת גני "ללמוד וללמד" וגן התקשורת שלהם מוצגים יחד בנקודה משוערת אחת, כי במאגר אין להם מיקום מדויק.</li>
   <li>העירייה משבצת לפי אזור מגורים וגיל, אבל לא מצאנו מפה או טבלה של אזורי הרישום לגנים, ולכן לא מוצג אזור לפי כתובת.</li>
   <li>גני השעשועים והגינות לקוחים ממפות כלליות. ייתכן שחסרים מקומות, ולרובם אין שם. העירייה מפרסמת רשימה של <a href="{ACC}" rel="noreferrer">גני שעשועים נגישים</a>, לפי רחוב.</li>
   <li>רשימת המקלטים היא קובץ מ־2022. שלושה מקלטים לא מוצגים כי לא מצאנו את מיקומם: העיר העתיקה 1 (כיכר המגינים), כנען 9 (קיבוץ גלויות, ליד בית 49) ודרום 27 (בית ספר מפתן). בשעת חירום בדקו מול העירייה, במוקד 106.</li>
   <li>בחלק מהרחובות אין ב־GovMap מספרי בתים, בעיקר בעיר העתיקה, בנווה אורנים ובעכברה. חיפוש כתובת שם מוביל לאמצע הרחוב.</li>
   <li>שמות השכונות במפה הם נקודות ציון, בלי גבולות.</li>
   <li>לא מצאנו לוח חופשות עירוני. הלוח המוצג הוא של משרד החינוך.</li>
  </ul>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הגילים והזרם בכרטיס הגן הם לפי <a href="{BOOK}" rel="noreferrer">חוברת הגיל הרך של העירייה לתשפ״ז</a>. הרשימה לתשפ״ח יכולה להשתנות.</li>
   <li>הרישום הוא בקשה לשיבוץ, ואין בו עדיפות למי שנרשם ראשון. בשנה שעברה אפשר היה לערער פעם אחת, בדואר אלקטרוני למחלקה.</li>
   <li>בחלק מגני חב״ד יש קבוצות נפרדות לבנים ולבנות. זה מצוין בכרטיס.</li>
   <li>צהרוני ניצנים פועלים עד 16:00, ולפי העירייה עד 30.6.2027. הרישום אליהם נפרד מהרישום לגן.</li>
   <li>במרכז לגיל הרך ובמתנ״ס בלום יש בית פתוח להורים ולפעוטות מלידה עד גיל 3.</li>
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
  <p class="note">עיריית צפת: רשימת הגנים לתשפ״ז, מקלטים ופרטי קשר, מאתר העירייה ומחוברת הגיל הרך. החברה למרכזים קהילתיים והספרייה העירונית: פעילות, טלפונים ושעות. משרד החינוך: מעונות יום בפיקוח ({dc}, מהם {dc_rec} מוכרים לסבסוד) ומאגר מוסדות החינוך ב־data.gov.il. משרד הבריאות: טיפות חלב. ועדת הבחירות המרכזית: מיקומי גנים ששימשו קלפיות. GovMap, המרכז למיפוי ישראל: {nums:,} מספרי בתים, {play_v} גני שעשועים, {gard_v} גינות, מיקומי מקלטים וגנים ושמות השכונות. OpenStreetMap: מפת הרקע, {play_o} גני שעשועים ו־{gard_o} גינות ופארקים; © תורמי OpenStreetMap, ברישיון ODbL. הנתונים נאספו ב־1.1.2027.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'צפת', 'lat0': 32.9650, 'lon0': 35.5000,
    'src': {'g': 'עיריית צפת והחברה למרכזים קהילתיים', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'e2': 'משרד החינוך, מאגר מוסדות החינוך', 'v': 'GovMap, המרכז למיפוי ישראל',
            'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'zftkids1', 'theme': 'pp-theme', 'intro': 'zftkids-intro'},
    'code': 'ZFT1', 'main': 'r', 'names': {'r': 'צפת'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בצפת',
    'introSrc': 'המידע מגיע מעיריית צפת, ממשרדי הממשלה, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'רישום לגני ילדים, המחלקה לגיל הרך', 'rows': [
            ['טלפון ו־WhatsApp', {'tel': '04-6927424'}],
            ['טלפון נוסף', {'tel': '04-6927525'}],
            ['שעות', 'א׳-ה׳ 8:00-16:00'],
            ['כתובת', 'ירושלים 50'],
            ['רישום מקוון', {'href': 'https://edu.onecity.co.il/edu-registration-site/intro', 'label': 'מערכת הרישום'}],
            ['מידע לנרשמים', {'href': REGN, 'label': 'רישום לגני הילדים, באתר העירייה'}]]},
        {'t': 'חינוך מיוחד', 'rows': [
            ['המחלקה בעירייה', {'tel': '04-6927418'}],
            ['מתי״א', {'tel': '04-6927223'}],
            ['שירות פסיכולוגי', {'tel': '04-6660929'}]]},
        {'t': 'צהרונים, ניצנים', 'rows': [
            ['טלפון', {'tel': '04-6869612'}],
            ['אתר', {'href': MATNAS, 'label': 'החברה למרכזים קהילתיים'}]]},
        {'t': 'המרכז לגיל הרך', 'rows': [
            ['טלפון', {'tel': '04-8818484'}],
            ['כתובת', 'זלמן שז״ר 1, שכונת כנען']]},
        {'t': 'מוקד עירוני', 'rows': [
            ['טלפון', {'tel': '106'}],
            ['טלפון נוסף', {'tel': '1-800-800-106'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ומאתר החברה למרכזים קהילתיים ב־1.1.2027.']},
    'info': INFO, 'slug': 'zefat', 'site': 'https://parentsportal.org.il/zefat/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'צפת').replace('/kiryat-malakhi/', '/zefat/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'צפת')
rep('/kiryat-malakhi/', '/zefat/')
rep('למשל ויצמן 20', 'למשל ירושלים 44', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'מלאכי' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'kiryat-malakhi' not in head
os.makedirs('zefat', exist_ok=True)
open('zefat/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
