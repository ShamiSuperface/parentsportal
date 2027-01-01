"""Create tiberias/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with the Tiberias
three JSON blocks and fixed strings.
Usage: python3 tools/tiberias_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, reg_dates_patch.py, city_text_patch.py, rishum_pages.py, make_share_images.py tiberias
and sync_cities.py."""
import collections, html, json, re, sys, urllib.parse, os

SRC = 'kiryat-malakhi/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
gans = [p for p in D['pts'] if p['c'] == 'gan']
gan_all, gan_sp = len(gans), sum(1 for p in gans if p.get('sp'))
gan_noaddr = sum(1 for p in gans if not p.get('a'))
gan_num = sum(1 for p in gans if re.search(r'\d', p.get('a', '')))
gan_str = gan_all - gan_noaddr - gan_num
gan_apx = sum(1 for p in gans if p.get('approx'))
dc, dc_rec = cnt('daycare'), cnt('daycare', rec=1)
play_o, play_v, play_g, play_no = cnt('play', src='o'), cnt('play', src='v'), cnt('play', src='g'), cnt('play', noLoc=1)
gard_o, gard_v = cnt('garden', src='o'), cnt('garden', src='v')
shel, shel_no = cnt('shelter'), cnt('shelter', noLoc=1)
assert cnt('tipa') == 5
# the shared code shows a place without a point as a remote service, first in every list. Wrong for shelters and playgrounds,
# so those go to a folded list in the About tab
off = [p for p in D['pts'] if p.get('noLoc') and p['c'] != 'biz']
D['pts'] = [p for p in D['pts'] if p not in off]
data = json.dumps(D, ensure_ascii=False, separators=(',', ':'))
OFF = lambda c: ''.join('<li>%s</li>' % html.escape(', '.join(x for x in (p['n'], p.get('a')) if x), quote=False) for p in off if p['c'] == c)
nums = sum(len(v) for v in D['addr'].values())

SITE = 'https://www.tiberias.muni.il/'
EDU = SITE + 'council_services/toshav/edu/'
SOS = SITE + 'council_services/toshav/sos/'
REGN = 'https://edu.onecity.co.il/edu-registration-site/intro?customerId=367000'
HUGIM = 'https://www.hugim.org.il/'
INFO = f"""
  <p>הפורטל מרכז לתושבי טבריה עם ילדים מלידה ועד גיל 5 את המקומות הרלוונטיים בעיר. חלק מהנתונים חסרים או משוערים, והם מפורטים כאן תחת "מה חסר".</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_all} גני ילדים, מהם {gan_sp} גני חינוך מיוחד, עם הזרם של כל גן: ממלכתי, ממלכתי דתי או חרדי.</li>
   <li>{dc} מעונות יום ומשפחתונים בפיקוח משרד החינוך.</li>
   <li>חמש טיפות חלב. לקביעת תור: <span dir="ltr">*5400</span>.</li>
   <li>המרכז לגיל הרך, מתנ״סים והספרייה העירונית.</li>
   <li>גני שעשועים, גינות ופארקים.</li>
   <li>{shel - shel_no} מקלטים על המפה, לפי רשימת העירייה, ועוד {shel_no} ברשימה כאן, בלי מיקום על המפה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>לגנים לא מוצגים גיל וטלפון, כי העירייה ומשרד החינוך לא מפרסמים אותם. אפשר לברר במחלקת גני הילדים, 04-6739561.</li>
   <li>רשימת הגנים היא של משרד החינוך. כתובת מלאה מוצגת ל־{gan_num} גנים, לפי רשימה של העירייה מאוגוסט 2020, וייתכן שחלקה השתנה. ל־{gan_str} גנים מוצג רק שם הרחוב, ול־{gan_noaddr} גנים אין כתובת. אלה נקבעו לפי המיקום במאגר המשרד.</li>
   <li>המיקום של {gan_apx} גנים על המפה משוער, והדבר מצוין בכרטיס שלהם.</li>
   <li>העירייה משבצת לפי כתובת המגורים, אבל לא מצאנו מפה או טבלה של אזורי רישום, ולכן לא מוצג אזור לפי כתובת.</li>
   <li>ל־{shel_no} מקלטים לא מצאנו מיקום ודאי, ולכן הם לא על המפה. הם מופיעים ברשימה למטה, עם הכתובת שהעירייה פרסמה. בשעת חירום בדקו מול העירייה, במוקד 106.</li>
   <li>רוב גני השעשועים והגינות לקוחים ממפות כלליות. ייתכן שחסרים מקומות, ולחלקם אין שם. {play_no} גני שעשועים שהעירייה מזכירה מופיעים ברשימה למטה.</li>
   <li>המיקום של טיפת חלב תחנה ז׳ משוער, לפי השכונה.</li>
   <li>שמות השכונות במפה הם נקודות ציון, בלי גבולות.</li>
   <li>לא מצאנו לוח חופשות עירוני. הלוח המוצג הוא של משרד החינוך.</li>
  </ul>
  <details><summary>{shel_no} מקלטים בלי מיקום על המפה</summary><ul>{OFF('shelter')}</ul></details>
  <details><summary>{play_no} גני שעשועים בלי מיקום על המפה</summary><ul>{OFF('play')}</ul></details>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>צריך להירשם לגן עירוני בכל שנה מחדש. הרישום הוא בקשה ולא שיבוץ, והשיבוץ תלוי בכתובת המגורים, בתאריך הלידה ובשיקולי המערכת.</li>
   <li>לגני יום לימודים ארוך בתשלום ולחינוך מיוחד אי אפשר להירשם במערכת המקוונת. פונים למחלקה.</li>
   <li>"מוכר שאינו רשמי" פירושו גן שמפעיל גוף פרטי או עמותה בפיקוח משרד החינוך. הרישום אליו נעשה בדרך כלל ישירות מול הגן.</li>
   <li>צהרוני הגנים הם של רשת המתנ״סים, והרישום אליהם נפרד מהרישום לגן.</li>
   <li>"בתהליך רישוי" פירושו שהמעון עדיין לא קיבל רישיון בתוקף. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>זמן ההתגוננות בטבריה היה 60 שניות לפי פרסום של העירייה מספטמבר 2024. בשעת חירום פעלו לפי ההנחיות העדכניות של פיקוד העורף.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">משרד החינוך: מאגר מוסדות החינוך ב־data.gov.il, לרשימת הגנים, לזרם ולמיקום, ומעונות יום בפיקוח ({dc}, מהם {dc_rec} מוכרים לסבסוד). עיריית טבריה: כתובות גנים מרשימה מ־2020, {shel} מקלטים, {play_g} גני שעשועים, הספרייה, המתנ״סים ופרטי הקשר, מאתר העירייה. משרד הבריאות: טיפות חלב. GovMap, המרכז למיפוי ישראל: {nums:,} מספרי בתים, {play_v} גני שעשועים, {gard_v} גינות, מיקומי גנים ומקלטים ושמות השכונות. OpenStreetMap: מפת הרקע, {play_o} גני שעשועים ו־{gard_o} גינות ופארקים; © תורמי OpenStreetMap, ברישיון ODbL. הנתונים נאספו ב־1.1.2027.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>"""

CITY = {
    'full': 'טבריה', 'lat0': 32.7870, 'lon0': 35.5200,
    'src': {'g': 'עיריית טבריה, מאתר העירייה', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'e2': 'משרד החינוך, מאגר מוסדות החינוך', 'v': 'GovMap, המרכז למיפוי ישראל',
            'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'tibkids1', 'theme': 'pp-theme', 'intro': 'tibkids-intro'},
    'code': 'TIB1', 'main': 'r', 'names': {'r': 'טבריה'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בטבריה',
    'introSrc': 'המידע מגיע מעיריית טבריה, ממשרדי הממשלה, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'רישום לגני ילדים, מחלקת גני ילדים', 'rows': [
            ['טלפון', {'tel': '04-6739561'}],
            ['טלפון נוסף', {'tel': '04-6739675'}],
            ['טלפון נוסף', {'tel': '04-6739641'}],
            ['מענה טלפוני', 'א׳, ה׳ 9:00-12:00'],
            ['קבלת קהל', 'ב׳, ד׳ 9:00-12:00 | ג׳ סגור'],
            ['כתובת', 'בניין השל״ה, יוחנן בן זכאי 18, קומה 4'],
            ['רישום מקוון', {'href': REGN, 'label': 'מערכת הרישום'}],
            ['אתר', {'href': EDU, 'label': 'אגף החינוך, באתר העירייה'}]]},
        {'t': 'גילי לידה עד 3', 'rows': [['טלפון', {'tel': '04-6739652'}]]},
        {'t': 'חינוך מיוחד', 'rows': [['טלפון', {'tel': '04-6739676'}]]},
        {'t': 'שירות פסיכולוגי חינוכי', 'rows': [['טלפון', {'tel': '04-6739571'}]]},
        {'t': 'צהרונים', 'rows': [
            ['רשת המתנ״סים', {'tel': '04-6731825'}],
            ['אתר', {'href': HUGIM, 'label': 'רשת המתנ״סים טבריה'}]]},
        {'t': 'מוקד עירוני', 'rows': [
            ['טלפון', {'tel': '106'}],
            ['ווטסאפ', {'href': 'https://wa.me/972506117106', 'label': '050-6117106'}],
            ['שעת חירום', {'href': SOS, 'label': 'מידע לשעת חירום, באתר העירייה'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ב־1.1.2027.']},
    'info': INFO, 'slug': 'tiberias', 'site': 'https://parentsportal.org.il/tiberias/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'טבריה').replace('/kiryat-malakhi/', '/tiberias/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'טבריה')
rep('/kiryat-malakhi/', '/tiberias/')
rep('למשל ויצמן 20', 'למשל אלחדיף 15', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'מלאכי' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'kiryat-malakhi' not in head
os.makedirs('tiberias', exist_ok=True)
open('tiberias/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
