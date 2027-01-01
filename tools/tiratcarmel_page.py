"""Create tirat-carmel/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with Tirat Carmel's
three JSON blocks and fixed strings.
Usage: python3 tools/tiratcarmel_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, reg_dates_patch.py, city_text_patch.py, rishum_pages.py, make_share_images.py tirat-carmel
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
S = collections.Counter(p['n'] for p in D['pts'] if p['c'] == 'shelter')
shel, cover, bins = S['מקלט ציבורי'], S['מחסה'], S['מיגונית']
assert shel + cover + bins == cnt('shelter') and cnt('tipa') == 1
nums = sum(len(v) for v in D['addr'].values())

SITE = 'https://www.tirat-carmel.muni.il/'
LIST = SITE + 'Departments/Pages/KidsGarden.aspx'
REGN = SITE + 'Lists/List1/CustomDispForm.aspx?ID=2081'
BOOK = 'https://risom2027.daydream.co.il/'
MATNAS = 'https://matnastc.co.il/'
PAOT = 'https://hapaotcenter.org.il/'
INFO = f'''
  <p>הפורטל מרכז לתושבי טירת כרמל עם ילדים מלידה ועד גיל 5 את המקומות הרלוונטיים בעיר. חלק מהנתונים חסרים או משוערים, והם מפורטים כאן תחת "מה חסר".</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_all} גני ילדים, מהם {gan_sp} גני חינוך מיוחד, עם הזרם של כל גן: ממלכתי, ממלכתי דתי או חרדי.</li>
   <li>{dc} מעונות יום ומשפחתונים בפיקוח משרד החינוך.</li>
   <li>מתנ״ס, ספרייה עירונית ומרכז הפעוט לגיל הרך.</li>
   <li>טיפת חלב אחת, ברחוב אלמוג. לקביעת תור: <span dir="ltr">*5400</span>.</li>
   <li>גני שעשועים, גינות, פארקים וגינת כלבים.</li>
   <li>{shel} מקלטים ציבוריים, {cover} מחסות ו־{bins} מיגוניות, לפי העירייה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>ל־{gan_noage} גנים לא מוצג גיל, כי ברשימת העירייה לא כתוב שלב או שהם לא מופיעים בה. גם בגני החינוך המיוחד לא מוצג גיל.</li>
   <li>שלושה גנים (נוף ים, חב״ד וגן נוסף בשם חבצלת) רשומים כפעילים במשרד החינוך, אבל לא מופיעים ברשימת העירייה. לפני רישום בדקו מול מזכירות הגנים, 04-8547028.</li>
   <li>רשימת הגנים באתר העירייה לא מציינת לאיזו שנת לימודים היא שייכת.</li>
   <li>גן שמיים רשום באתר העירייה בכתובת "הגנים 5", ולא מצאנו רחוב כזה בעיר. המיקום שלו על המפה הוא לפי משרד החינוך.</li>
   <li>לגנים מסוימים יש פער בין הכתובת באתר העירייה למיקום במשרד החינוך. הכתובת המוצגת היא של העירייה. מיקום משוער מצוין בכרטיס.</li>
   <li>העירייה משבצת לפי אזורי רישום, אבל לא מצאנו מפה או טבלה שלהם, ולכן לא מוצג אזור לפי כתובת.</li>
   <li>מפת העירייה לא פתוחה לציבור, ולכן גני השעשועים והגינות לקוחים ממפות כלליות. ייתכן שחסרים מקומות, ולרובם אין שם.</li>
   <li>רשימת המקלטים היא קובץ מ־2023. בשעת חירום בדקו מול העירייה, במוקד 106.</li>
   <li>שמות השכונות במפה הם נקודות ציון, בלי גבולות.</li>
   <li>לא מצאנו לוח חופשות עירוני. הלוח המוצג הוא של משרד החינוך.</li>
  </ul>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הגיל בכרטיס הגן הוא לפי השלב ברשימת העירייה: תת חובה לגילי 3 ו־4, וחובה לגיל 5.</li>
   <li>ברישום לגן בוחרים שני גנים וזרם. השיבוצים צפויים להתפרסם ביוני 2027, ובחינוך המיוחד ביולי. אפשר לערער בתוך 10 ימים.</li>
   <li>הרישום לצהרון נפרד מהרישום לגן, ונפתח אחריו. צהרוני הגנים הם של המתנ״ס, ולפי הלוח שלו ב־13 עד 15.4.2027 וב־18 עד 19.4.2027 הם פועלים במתכונת קייטנה.</li>
   <li>מרכז הפעוט מקיים מפגשי "זמן ביחד" להורים ולפעוטות, בתשלום ובהרשמה שבועית, ויש בו טיפולים מלידה עד גיל 6: ריפוי בעיסוק, פיזיותרפיה, קלינאות תקשורת וטיפול רגשי.</li>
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
  <p class="note">עיריית טירת כרמל: רשימת הגנים, טלפונים, מקלטים ופרטי קשר, מאתר העירייה ומחוברת הרישום. מתנ״ס טירת כרמל ומרכז הפעוט: פעילות, שעות וצהרונים. משרד החינוך: מעונות יום בפיקוח ({dc}, מהם {dc_rec} מוכרים לסבסוד) ומאגר מוסדות החינוך ב־data.gov.il, לזרם ולחלק מהמיקומים. משרד הבריאות: טיפת חלב. GovMap, המרכז למיפוי ישראל: {nums:,} מספרי בתים, {play_v} גני שעשועים, {gard_v} גינות ושמות השכונות. OpenStreetMap: מפת הרקע, {play_o} גני שעשועים ו־{gard_o} גינות ופארקים; © תורמי OpenStreetMap, ברישיון ODbL. הנתונים נאספו ב־31.12.2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'טירת כרמל', 'lat0': 32.7605, 'lon0': 34.9705,
    'src': {'g': 'עיריית טירת כרמל, מאתר העירייה ומאתרי המתנ״ס ומרכז הפעוט', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'e2': 'משרד החינוך, מאגר מוסדות החינוך', 'v': 'GovMap, המרכז למיפוי ישראל',
            'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'tckids1', 'theme': 'pp-theme', 'intro': 'tckids-intro'},
    'code': 'TIC1', 'main': 'r', 'names': {'r': 'טירת כרמל'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בטירת כרמל',
    'introSrc': 'המידע מגיע מעיריית טירת כרמל, ממשרדי הממשלה, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'רישום לגני ילדים, אגף החינוך', 'rows': [
            ['טלפון', {'tel': '04-8146763'}],
            ['שעות', 'א׳-ה׳ 8:30-12:30 | ב׳ גם 16:00-18:00'],
            ['כתובת', 'מוצקין 13'],
            ['רישום מקוון', {'href': 'https://www.cityedu.co.il/v2/CityEdu.aspx', 'label': 'מערכת הרישום'}],
            ['חוברת הרישום', {'href': BOOK, 'label': 'חוברת הרישום לתשפ״ח'}]]},
        {'t': 'מחלקת גני ילדים', 'rows': [
            ['טלפון', {'tel': '04-8547002'}],
            ['מזכירות הגנים', {'tel': '04-8547028'}],
            ['רשימת הגנים', {'href': LIST, 'label': 'רשימת גני הילדים, באתר העירייה'}]]},
        {'t': 'חינוך מיוחד', 'rows': [['טלפון', {'tel': '04-8146764'}]]},
        {'t': 'צהרונים', 'rows': [
            ['המתנ״ס', {'tel': '04-8149204'}],
            ['העירייה', {'tel': '04-8146762'}],
            ['אתר', {'href': MATNAS, 'label': 'מתנ״ס טירת כרמל'}]]},
        {'t': 'מרכז הפעוט', 'rows': [
            ['טלפון', {'tel': '04-8575216'}],
            ['כתובת', 'חצב 1'],
            ['אתר', {'href': PAOT, 'label': 'מפגשים וטיפולים לגיל הרך'}]]},
        {'t': 'מוקד עירוני', 'rows': [
            ['טלפון', {'tel': '106'}],
            ['טלפון נוסף', {'tel': '04-7794700'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה, מחוברת הרישום ומאתר המתנ״ס ב־31.12.2026.']},
    'info': INFO, 'slug': 'tirat-carmel', 'site': 'https://parentsportal.org.il/tirat-carmel/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'טירת כרמל').replace('/kiryat-malakhi/', '/tirat-carmel/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'טירת כרמל')
rep('/kiryat-malakhi/', '/tirat-carmel/')
rep('למשל ויצמן 20', 'למשל הרצל 24', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'מלאכי' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'kiryat-malakhi' not in head
os.makedirs('tirat-carmel', exist_ok=True)
open('tirat-carmel/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
