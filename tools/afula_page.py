"""Create afula/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with Afula's
three JSON blocks and fixed strings.
Usage: python3 tools/afula_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, reg_dates_patch.py, city_text_patch.py, rishum_pages.py, make_share_images.py afula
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
play_g, play_o, play_v = cnt('play', src='g'), cnt('play', src='o'), cnt('play', src='v')
gard_g, gard_o = cnt('garden', src='g'), cnt('garden', src='o')
shel, tipa = cnt('shelter'), sum(1 for p in D['pts'] if p['c'] == 'tipa' and not p.get('out'))
new_kg, dc_g = cnt('gan', src='e2'), cnt('daycare', src='g')
assert tipa == 4 and new_kg == 10 and dc_g == 3
nums = sum(len(v) for v in D['addr'].values())

SITE = 'https://afula.muni.il/'
KG, DCL = SITE + 'he/100/', SITE + 'he/800/'
ONLINE = 'https://education.metropolinet.co.il/#/home?muniCode=7700&appId=1'
INFO = f'''
  <p>הפורטל מרכז לתושבי עפולה עם ילדים מלידה ועד גיל 5 את המקומות הרלוונטיים בעיר. חלק מהנתונים חסרים או משוערים, והם מפורטים כאן תחת "מה חסר".</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_all} גני ילדים, מהם {gan_sp} גני חינוך מיוחד, עם הזרם של כל גן: ממלכתי, ממלכתי דתי או חרדי.</li>
   <li>{dc} מעונות יום, פעוטונים ומשפחתונים.</li>
   <li>{tipa} תחנות טיפת חלב בעיר ותחנות ביישובים הסמוכים. לקביעת תור: <span dir="ltr">*5400</span>.</li>
   <li>שלושה מרכזים קהילתיים, הספרייה העירונית ומרכזים נוספים.</li>
   <li>גני שעשועים, גינות, פארקים וגינות כלבים.</li>
   <li>{shel} מקלטים ציבוריים, לפי רשימת העירייה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>מועדי הרישום לתשפ״ח לא פורסמו באתר העירייה עד 1.1.2027. המועד המוצג הוא המועד הארצי של משרד החינוך.</li>
   <li>רשימת הגנים באתר העירייה היא לשנת תשפ״ו. ייתכנו שינויים לשנת הלימודים הבאה.</li>
   <li>ל־{gan_noage} גנים לא מוצג גיל, כי ברשימת העירייה לא כתוב שלב או שהם לא מופיעים בה. גם בגני החינוך המיוחד לא מוצג גיל.</li>
   <li>{new_kg} גנים רשומים כפעילים במשרד החינוך, אבל לא מופיעים ברשימת העירייה. הם מסומנים בכרטיס. לפני רישום בדקו מול מזכירות הגנים, 04-6487708.</li>
   <li>לגנים רבים יש פער בין הכתובת ברשימת העירייה למיקום במשרד החינוך. הכתובת המוצגת היא של העירייה. מיקום משוער מצוין בכרטיס.</li>
   <li>טלפונים של הגנים לא מפורסמים ברשימת העירייה, ולכן לא מוצגים.</li>
   <li>לא מצאנו אזורי רישום לגנים, ולכן לא מוצג אזור לפי כתובת.</li>
   <li>{dc_g} מעונות מופיעים רק ברשימת העירייה, ולא בחיפוש המעונות של משרד החינוך. בדקו איתם את מצב הרישוי.</li>
   <li>רשימת המקלטים היא מיולי 2024. ייתכן שחלקם משמשים היום לפעילות אחרת. מקלט אחד, 300 ברחוב תבור, לא מוצג כי לא נמצא לו מיקום. בשעת חירום בדקו מול העירייה, במוקד 106.</li>
   <li>לחלק מגני השעשועים אין שם, כי הם מופיעים רק במפות כלליות.</li>
   <li>שמות השכונות במפה הם נקודות ציון, בלי גבולות.</li>
   <li>לא מצאנו לוח חופשות עירוני. הלוח המוצג הוא של משרד החינוך.</li>
  </ul>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הגיל בכרטיס הגן הוא לפי השלב ברשימת העירייה: טרום חובה לגילי 3 ו־4, חובה לגיל 5, ותלת גילאי לגילי 3 עד 5.</li>
   <li>ברשתות שיש להן כמה גנים באותה כתובת, סמל המוסד בכרטיס מבדיל בין הגנים.</li>
   <li>בגני "מוכר שאינו רשמי" ההרשמה היא מול הרשת או הגן. בררו איתם את המועד והתנאים.</li>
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
  <p class="note">עיריית עפולה: רשימת הגנים, המעונות, גני השעשועים, המקלטים ופרטי קשר, מאתר העירייה. המפה העירונית: {nums:,} מספרי בתים, מיקום המקלטים וסקר הגינון של 2026. משרד החינוך: מעונות יום בפיקוח ({dc - dc_g}, מהם {dc_rec} מוכרים לסבסוד) ומאגר מוסדות החינוך ב־data.gov.il, לזרם ולחלק מהמיקומים. משרד הבריאות: טיפות חלב. GovMap, המרכז למיפוי ישראל: {play_v} גני שעשועים ומיקום של אחרים. OpenStreetMap: מפת הרקע, {play_o} גני שעשועים ומקומות נוספים; © תורמי OpenStreetMap, ברישיון ODbL. הכתובות של המרכזים הקהילתיים ואשכול פיס נלקחו ממדריך עסקים. הנתונים נאספו ב־1.1.2027.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'עפולה', 'lat0': 32.61, 'lon0': 35.305,
    'src': {'g': 'עיריית עפולה, מאתר העירייה ומהמפה העירונית', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'e2': 'משרד החינוך, מאגר מוסדות החינוך', 'v': 'GovMap, המרכז למיפוי ישראל',
            'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'afukids1', 'theme': 'pp-theme', 'intro': 'afukids-intro'},
    'code': 'AFU1', 'main': 'r', 'names': {'r': 'עפולה'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בעפולה',
    'introSrc': 'המידע מגיע מעיריית עפולה, ממשרדי הממשלה, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מחלקת גני ילדים', 'rows': [
            ['מזכירות', {'tel': '04-6487708'}],
            ['מזכירות הגנים', {'tel': '04-6520394'}],
            ['שיבוץ', {'tel': '04-6520383'}],
            ['שעות', 'א׳, ד׳ 15:30-18:30 | ב׳ 8:30-10:30'],
            ['כתובת', 'גיורא יוספטל 26'],
            ['רישום מקוון', {'href': ONLINE, 'label': 'מערכת הרישום'}],
            ['רשימת הגנים', {'href': KG, 'label': 'גני ילדים, באתר העירייה'}]]},
        {'t': 'מחלקת הגיל הרך', 'rows': [
            ['טלפון', {'tel': '04-6484290'}],
            ['שעות', 'א׳ 16:00-18:00'],
            ['מעונות', {'href': DCL, 'label': 'רשימת המעונות, באתר העירייה'}]]},
        {'t': 'צהרונים, חברת קשת', 'rows': [
            ['טלפון', {'tel': '04-6520401'}],
            ['כתובת', 'ארלוזורוב 32, קומה 2']]},
        {'t': 'שחקים, המרכזים הקהילתיים', 'rows': [
            ['טלפון', {'tel': '04-6591005'}],
            ['כתובת', 'קפלן 6'],
            ['אתר', {'href': SITE + 'he/159/', 'label': 'שחקים, באתר העירייה'}]]},
        {'t': 'מוקד עירוני', 'rows': [
            ['טלפון', {'tel': '106'}],
            ['העירייה', {'tel': '04-6520333'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ב־1.1.2027.']},
    'info': INFO, 'slug': 'afula', 'site': 'https://parentsportal.org.il/afula/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'עפולה').replace('/kiryat-malakhi/', '/afula/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'עפולה')
rep('/kiryat-malakhi/', '/afula/')
rep('למשל ויצמן 20', 'למשל ארלוזורוב 9', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'מלאכי' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'kiryat-malakhi' not in head
os.makedirs('afula', exist_ok=True)
open('afula/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
