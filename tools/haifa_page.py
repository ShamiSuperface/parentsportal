"""Create haifa/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with Haifa's
three JSON blocks and fixed strings.
Usage: python3 tools/haifa_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, holiday_sector_patch.py, reg_dates_patch.py, city_text_patch.py, rishum_pages.py,
make_share_images.py haifa, sync_cities.py and big_pages.py."""
import json, re, sys, urllib.parse, os

SRC = 'kiryat-malakhi/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
of = lambda c: [p for p in D['pts'] if p['c'] == c]
gans = of('gan')
priv = sum('מוכר שאינו רשמי' in p['meg'] for p in gans)
city_g = len(gans) - priv
sp = sum(1 for p in gans if p.get('sp') and 'מוכר שאינו רשמי' not in p['meg'])
arab = sum(p['meg'].startswith('ממלכתי ערבי') for p in gans)
arab_p = sum(p['meg'].startswith('ממלכתי ערבי') and 'מוכר שאינו רשמי' in p['meg'] for p in gans)
noph = sum(1 for p in gans if not p.get('ph'))
noage = sum(1 for p in gans if not p.get('age'))
notlisted = sum('לא מופיע ברשימת הגנים' in p.get('zn', '') for p in gans)
dc, dc_rec = cnt('daycare'), cnt('daycare', rec=1)
dc_ap = sum(1 for p in of('daycare') if p.get('approx'))
tin, tout = sum(1 for p in of('tipa') if not p.get('out')), cnt('tipa', out=1)
play_g, play_o, gard_g, gard_o = cnt('play', src='g'), cnt('play', src='o'), cnt('garden', src='g'), cnt('garden', src='o')
dogs = sum(p['n'].startswith('גינת כלבים') for p in of('garden'))
libs = sum('ספרי' in p['n'] for p in of('comm'))
S = of('shelter')
sh_pub = sum(p['t'].startswith('מקלט ציבורי') for p in S)
sh_bin = sum(p['t'].startswith('מיגונית') for p in S)
sh_car = sum('חניון תת־קרקעי' in p['t'] for p in S)
sh_tr = sum(p['t'].startswith('תחנת כרמלית') for p in S)
sh_sch = len(S) - sh_pub - sh_bin - sh_car - sh_tr
nums = sum(len(v) for v in D['addr'].values())
zc = {k: sum(z['k'] == k and ' או ' not in z['n'] for z in D['zones']) for k in 'rda'}

SITE = 'https://www.haifa.muni.il/'
KREG = SITE + 'education/kinder-gardens/kindergarten-registration/'
LIST = SITE + 'education/kinder-gardens/list/'
AFT = SITE + 'education/kinder-gardens/afternoon-gardens/'
ZMAP = 'https://experience.arcgis.com/experience/6ce579bc97db4e8e8b8591c32990349d'
SAFE = SITE + 'operation/security-and-emergency/safe-place/'
INFO = f'''
  <p>הפורטל מרכז לתושבי חיפה עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר. חלק מהנתונים חסרים או משוערים, והם מפורטים כאן תחת "מה חסר".</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{city_g} גנים עירוניים, מהם {sp} של חינוך מיוחד, ועוד {priv} גנים מוכרים שאינם רשמיים. בכל כרטיס מצוינים הזרם והגיל, אם פורסם.</li>
   <li>{arab} מהגנים שייכים לחינוך הערבי, מהם {arab_p} מוכרים שאינם רשמיים.</li>
   <li>אזור הרישום לפי הכתובת שלכם: ממלכתי, ממלכתי־דתי וממלכתי ערבי.</li>
   <li>{dc} מעונות יום ומשפחתונים בפיקוח משרד החינוך.</li>
   <li>{len(of('comm')) - libs} מרכזים קהילתיים ו־{libs} ספריות.</li>
   <li>{tin} טיפות חלב בעיר, ועוד {tout} תחנות בערים שכנות במרחק של עד 1.2 ק״מ מגבול העיר, מסומנות "מחוץ לעיר".</li>
   <li>גני שעשועים, גינות, חורשות, פארקים ו־{dogs} גינות כלבים.</li>
   <li>{sh_pub} מקלטים ציבוריים, {sh_bin} מיגוניות, {sh_sch} מקלטים בבתי ספר ובמוסדות, {sh_car} חניונים ו־{sh_tr} תחנות כרמלית שמשמשים מחסה.</li>
  </ul>
  <p>במעונות היום מסומנים {dc_rec} מעונות שמוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>ל־{noage} גנים לא מצאנו גיל, ול־{noph} גנים לא מצאנו טלפון. בגנים עירוניים אפשר לפנות למחלקת גני הילדים, 04-8356052.</li>
   <li>{notlisted} גנים עירוניים רשומים במשרד החינוך ובמפת העירייה, אבל לא ברשימת הגנים שלה לתשפ״ז ולא במפת אזורי הרישום. זה מצוין בכרטיס.</li>
   <li>15 גנים מופיעים רק במפת העירייה, ולא ברשימה שלה או במאגר משרד החינוך. ייתכן שנסגרו או שהוחלפו, ולכן הם לא מוצגים.</li>
   <li>במאגר משרד החינוך רשומים עוד 21 מעונות שלא מופיעים ברשימת המעונות שבפיקוח, ולכן הם לא מוצגים. {dc_ap} מעונות ממוקמים במקום משוער, וזה מצוין בכרטיס.</li>
   <li>העירייה עוד לא פרסמה מפעילים, מחירים ודרך רישום לצהרונים לתשפ״ז. בעמוד שלה כתוב שהמידע יעודכן.</li>
   <li>לא מצאנו רשימה עירונית של משחקיות. פעילות להורים עם ילדים עד גיל 3 מצוינת בכרטיסים של בית אבא חושי, בית נגלר וחורב 14. הימים והשעות לא מופיעים באתר העירייה.</li>
  </ul>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>אזורי הרישום נבנו מ<a href="{ZMAP}" rel="noreferrer">מפת אזורי הרישום של העירייה</a>, שמשייכת כל כתובת לבית ספר ולגנים שלו. גבול האזור במפה כאן משוער, ובכתובת שעל הגבול בדקו במפת העירייה.</li>
   <li>גנים מסוימים שייכים לכמה אזורים. גנים "על־אזוריים" פתוחים לכל העיר לפי קריטריונים, ולחלקם יש הגרלה.</li>
   <li>לגן מוכר שאינו רשמי מקבלים קודם טופס "נספח ד׳" מהגן, ומצרפים אותו לרישום בעירייה.</li>
   <li>הגיל בגנים העירוניים הוא לפי מפת אזורי הרישום ורשימת הגנים. ההרכב יכול להשתנות לפי הרישום.</li>
   <li>לפי העירייה, הגנים פועלים בימים א׳ עד ה׳ 07:30-14:00 וביום ו׳ 07:30-12:45. גני תקשורת פועלים עד 16:30 בימים א׳ עד ה׳. גנים של החברה הערבית פועלים בימים ב׳ עד ו׳, ובכבאביר בימים א׳ עד ה׳.</li>
   <li>"בתהליך רישוי" פירושו שהמעון עדיין לא קיבל רישיון בתוקף. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>רוב המקלטים בבתי הספר ובחניונים אינם נגישים. כשהעירייה פרסמה מספר מדרגות או דרך הגעה, זה כתוב בכרטיס. בשעת חירום פעלו לפי הנחיות פיקוד העורף ו<a href="{SAFE}" rel="noreferrer">רשימת המקלטים באתר העירייה</a>.</li>
  </ul>
  <h3>לוח החופשות</h3>
  <p>בעיר יש גנים ומעונות של החברה היהודית ושל החברה הערבית, והחופשות בהם שונות. לכן ב"מתי נרשמים ומתי יש חופש?" יש שני לוחות, לפי משרד החינוך. כדאי לוודא את הימים מול הגן או המעון.</p>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">עיריית חיפה: מהמפה העירונית (gisserver.haifa.muni.il), גנים, אזורי הרישום, {play_g} גני שעשועים, {gard_g} גינות וגינות כלבים, ספריות, מקלטים, שכונות, גבול העיר וכתובות ({nums:,} מספרי בתים); מאתר העירייה, רשימת הגנים לתשפ״ז, מפת המקלטים, המרכזים הקהילתיים ופרטי הקשר. משרד החינוך: מעונות יום בפיקוח ({dc}) ומאגר מוסדות החינוך ב־data.gov.il, לזרם ולחינוך מיוחד. משרד הבריאות: טיפות חלב. OpenStreetMap: מפת הרקע, {gard_o} גינות ו־{play_o} גני שעשועים; © תורמי OpenStreetMap, ברישיון ODbL. הנתונים נאספו ב־31.12.2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''
assert notlisted == 3

CITY = {
    'full': 'חיפה', 'lat0': 32.80, 'lon0': 35.00,
    'src': {'g': 'עיריית חיפה, מהמפה העירונית ומאתר העירייה', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'i': 'משרד החינוך, מאגר מוסדות החינוך', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'haikids1', 'theme': 'pp-theme', 'intro': 'haikids-intro'},
    'code': 'HAI1', 'main': 'r', 'names': {'r': 'חיפה'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום', 'd': 'אזור רישום, ממלכתי־דתי', 'a': 'אזור רישום, ממלכתי ערבי'},
    'zoneLabel': {'r': 'ממלכתי', 'd': 'ממלכתי־דתי', 'a': 'ממלכתי ערבי'},
    'inCity': 'בחיפה',
    'introSrc': 'המידע מגיע מעיריית חיפה, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'רישום לגני ילדים', 'rows': [
            ['טלפון', {'tel': '1-700-50-7002'}],
            ['שלוחה', '1'],
            ['WhatsApp', {'ltr': '04-8357002'}],
            ['קבלת קהל', 'הרב מרקוס 9'],
            ['בתקופת הרישום', 'א׳-ה׳ 08:00-12:00, ובימים ב׳, ד׳ גם 16:00-18:00'],
            ['רישום מקוון', {'href': 'https://www.cityedu.co.il/v2/CityEdu.aspx?CustomerID=140000&PageID=25001', 'label': 'מערכת הרישום של העירייה'}],
            ['מידע לנרשמים', {'href': KREG, 'label': 'רישום ושיבוץ לגני ילדים, באתר העירייה'}],
            ['אזורי רישום', {'href': ZMAP, 'label': 'מפת אזורי הרישום של העירייה'}]]},
        {'t': 'מחלקת גני ילדים', 'rows': [
            ['טלפון', {'tel': '04-8356052'}],
            ['רשימת הגנים', {'href': LIST, 'label': 'רשימת גני הילדים, באתר העירייה'}]]},
        {'t': 'צהרוני גני הילדים', 'rows': [
            ['מתנ״ס נווה יוסף', {'tel': '1-700-55-22-75'}],
            ['כתובת', 'הרב משאש 1'],
            ['מידע', {'href': AFT, 'label': 'צהרוני גני הילדים, באתר העירייה'}]]},
        {'t': 'עיריית חיפה', 'rows': [
            ['מרכזייה', {'tel': '04-8356356'}],
            ['גיל הרך, לידה עד שלוש', {'href': SITE + 'culture/young/early-childhood/', 'label': 'הגיל הרך, באתר העירייה'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ב־31.12.2026.']},
    'info': INFO, 'slug': 'haifa', 'site': 'https://parentsportal.org.il/haifa/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'חיפה').replace('/kiryat-malakhi/', '/haifa/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'חיפה')
rep('/kiryat-malakhi/', '/haifa/')
rep('למשל ויצמן 20', 'למשל שדרות מוריה 50', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'מלאכי' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'kiryat-malakhi' not in head
os.makedirs('haifa', exist_ok=True)
open('haifa/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
