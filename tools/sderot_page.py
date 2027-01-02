"""Create sderot/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with Sderot's
three JSON blocks and fixed strings.
Usage: python3 tools/sderot_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, reg_dates_patch.py, city_text_patch.py, rishum_pages.py, make_share_images.py sderot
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
gan_mu, gan_reg = cnt('gan', src='eu'), cnt('gan', src='e2')
gan_apx = sum(1 for p in gans if p.get('approx') and p['src'] == 'eu')
dc, dc_rec = cnt('daycare'), cnt('daycare', rec=1)
play_all, play_o = cnt('play'), cnt('play', src='o')
gard_all, gard_o = cnt('garden'), cnt('garden', src='o')
mig = [p for p in D['pts'] if p['c'] == 'shelter' and p['n'] == 'מיגונית']
mig_ok = sum(1 for p in mig if 'סומנה תקינה' in p['t'])
mik, mik_o = cnt('shelter') - len(mig), cnt('shelter', src='o')
tipa = cnt('tipa')
nums = sum(len(v) for v in D['addr'].values())

SITE = 'https://sderot.muni.gov.il/he/'
GANPAGE = SITE + 'education/schools-and-kindergartens/kindergartens'
REGPAGE = SITE + 'education/school-registration/' + urllib.parse.quote('רישום-לגנים-סקיצה')
BOOK = 'https://www.calameo.com/books/007325545c99fe2e34cf9'
SHELTERMAP = 'https://www.govmap.gov.il/?b=0&lay=233295,217429&z=9&c=162056.05,603580.65'
INFO = f'''
  <p>הפורטל מרכז לתושבי שדרות עם ילדים מלידה ועד גיל 5 את המקומות הרלוונטיים בעיר. חלק מהנתונים חסרים או משוערים, והם מפורטים כאן תחת "מה חסר".</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_all} גני ילדים, מהם {gan_sp} גני חינוך מיוחד, עם הכתובת, הגיל והזרם: ממלכתי, ממלכתי דתי או חרדי.</li>
   <li>{dc} מעונות יום ומשפחתונים בפיקוח משרד החינוך, מהם {dc_rec} מוכרים לסבסוד.</li>
   <li>{tipa} טיפות חלב של משרד הבריאות.</li>
   <li>הבית הפתוח לגיל הרך, משחקייה עירונית, מוזיאון לגיל 2 עד 6, מתנ״ס, ספרייה ומרכז חוסן.</li>
   <li>{play_all} גני שעשועים ועוד {gard_all} גינות ופארקים, עם ציון של גינות כלבים.</li>
   <li>{mik} מקלטים ציבוריים ו־{len(mig)} מיגוניות.</li>
  </ul>
  <p>אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>רשימת הגנים היא של שנת תשפ״ו, כפי שהעירייה פרסמה אותה בחוברת הרישום לתשפ״ז. רשימה חדשה יותר לא מצאנו, וגנים יכולים לעבור מקום או גיל. בדקו מול אגף החינוך לפני הרישום.</li>
   <li>{gan_reg} גנים מופיעים במאגר משרד החינוך ולא ברשימת העירייה, ולכן הם מוצגים בלי כתובת ובלי גיל.</li>
   <li>המיקום של {gan_apx} גנים ברשימת העירייה משוער, כי מספר הבית לא מופיע במפות. זה מצוין בכרטיס.</li>
   <li>לגני הילדים אין טלפון מפורסם.</li>
   <li>לפי העירייה הרישום לגנים הוא לפי אזורים, אבל לא מצאנו מפה או רשימה של האזורים. לוח החופשות המוצג הוא של משרד החינוך.</li>
   <li>המיגוניות הן ממפת העירייה מיולי 2025. {mig_ok} מהן סומנו בה תקינות, ול־{len(mig) - mig_ok} אין סימון כזה. 26 מיגוניות שסומנו לא תקינות לא מוצגות. הכתובת ליד כל מיגונית היא הבית הקרוב אליה, לפי חישוב שלנו. ב־GovMap מופיעות עוד מיגוניות שאינן במפת העירייה, והן לא מוצגות.</li>
   <li>לא מצאנו רשימה כתובה של המקלטים הציבוריים. המקלטים שבפורטל הם מ־GovMap ומ־OpenStreetMap, ולא ידוע אם הם פתוחים. בדקו גם ב<a href="{SHELTERMAP.replace('&', '&amp;')}" rel="noopener noreferrer">מפת המקלטים שהעירייה מפנה אליה</a>.</li>
   <li>העירייה לא מפרסמת רשימה של גני שעשועים, ולכן אין מידע על מתקנים, הצללה או נגישות.</li>
   <li>עמוד הבית הפתוח לגיל הרך באתר העירייה בלי תאריך עדכון. התקשרו לפני הגעה.</li>
   <li>במאגר משרד החינוך רשומים עוד מעון ומשפחתון. הם לא מופיעים ברשימת המעונות שבפיקוח, ולכן לא מוצגים.</li>
  </ul>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הרישום לגנים לתשפ״ח: 10.1.2027 עד 4.2.2027, מקוון. המועד מופיע בעמוד באתר העירייה שכותרתו "סקיצה", ולכן בדקו אותו שוב לפני הרישום.</li>
   <li>צריך להירשם מחדש בכל שנה, גם ילד שכבר לומד בגן.</li>
   <li>גן חובה מיועד לילידי 2022, טרום חובה לילידי 2023 וטרום טרום חובה לילידי 2024. בשדרות גן "טרום חובה" קולט את גילאי 3 ו־4 יחד.</li>
   <li>"רישיון בתוקף" הוא הסטטוס של משרד החינוך. לפני רישום למעון בדקו מחיר וזמינות מקום.</li>
   <li>בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">עיריית שדרות: חוברת הרישום ורשימת הגנים ({gan_mu} גנים), פרטי מעונות ומקומות בקהילה, ומפות העירייה ב־ArcGIS Online: {len(mig)} מיגוניות וגבולות השכונות. מתנ״ס שדרות: שלוחות ומוזיאון. משרד החינוך: מאגר מוסדות החינוך ב־data.gov.il (מספרי הגנים ועוד {gan_reg} גנים), ומעונות יום בפיקוח ({dc}, מהם {dc_rec} מוכרים לסבסוד). משרד הבריאות: טיפות חלב. GovMap, המרכז למיפוי ישראל: {nums:,} מספרי בתים, {mik - mik_o} מקלטים, {play_all - play_o} גני שעשועים ו־{gard_all - gard_o} גינות. OpenStreetMap: מפת הרקע, {play_o} גני שעשועים, {gard_o} גינות ו־{mik_o} מקלטים; © תורמי OpenStreetMap, ברישיון ODbL. הנתונים נאספו ב־2.1.2027.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'שדרות', 'lat0': 31.5265, 'lon0': 34.5970,
    'src': {'g': 'עיריית שדרות', 'eu': 'עיריית שדרות, ומשרד החינוך, מאגר מוסדות החינוך', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'e2': 'משרד החינוך, מאגר מוסדות החינוך', 'v': 'GovMap, המרכז למיפוי ישראל',
            'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'sdrkids1', 'theme': 'pp-theme', 'intro': 'sdrkids-intro'},
    'code': 'SDR1', 'main': 'r', 'names': {'r': 'שדרות'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בשדרות',
    'introSrc': 'המידע מגיע מעיריית שדרות, ממשרדי הממשלה, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'אגף החינוך', 'rows': [
            ['טלפון', {'tel': '08-6620356'}],
            ['כתובת', 'בר לב 6'],
            ['רישום מקוון', {'href': 'https://education.my-epr.co.il/intro/1710/1', 'label': 'מערכת הרישום לגני ילדים'}],
            ['מידע', {'href': GANPAGE, 'label': 'גני ילדים, באתר העירייה'}],
            ['חוברת', {'href': BOOK, 'label': 'מידעון הרישום לתשפ״ז, עם רשימת הגנים'}]]},
        {'t': 'הבית הפתוח לגיל הרך', 'rows': [
            ['טלפון', {'tel': '08-6899110'}],
            ['שעות', 'מזכירות: א׳-ה׳ 08:30-13:00'],
            ['כתובת', 'אהבת ציון 16']]},
        {'t': 'מתנ״ס שדרות', 'rows': [
            ['טלפון', {'tel': '08-6611555'}],
            ['מוקד המעונות', {'tel': '*8072'}],
            ['כתובת', 'בר לב 4'],
            ['אתר', {'href': 'https://matnas-sderot.org.il/', 'label': 'מתנ״ס שדרות'}]]},
        {'t': 'מרכז חוסן', 'rows': [['טלפון', {'tel': '08-6611150'}], ['כתובת', 'הרצל 68']]},
        {'t': 'מוקד עירוני', 'rows': [['מוקד', {'tel': '*8516'}], ['העירייה', {'tel': '08-6620222'}],
            ['WhatsApp', {'href': 'https://wa.me/972505555540', 'label': '050-5555540'}]]}],
        'notes': ['']},
    'info': INFO, 'slug': 'sderot', 'site': 'https://parentsportal.org.il/sderot/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'שדרות').replace('/kiryat-malakhi/', '/sderot/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'שדרות')
rep('/kiryat-malakhi/', '/sderot/')
rep('למשל ויצמן 20', 'למשל הרצל 12', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'מלאכי' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'kiryat-malakhi' not in head
os.makedirs('sderot', exist_ok=True)
open('sderot/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
