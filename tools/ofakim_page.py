"""Create ofakim/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with Ofakim's
three JSON blocks and fixed strings.
Usage: python3 tools/ofakim_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, reg_dates_patch.py, city_text_patch.py, rishum_pages.py, make_share_images.py ofakim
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
gan_g, gan_mu, gan_e2 = cnt('gan', src='g'), cnt('gan', src='mu'), cnt('gan', src='e2')
gan_noph = sum(1 for p in gans if not p.get('ph'))
dc, dc_rec, dc_apx = cnt('daycare'), cnt('daycare', rec=1), cnt('daycare', approx=3)
play_all, play_o, play_v = cnt('play'), cnt('play', src='o'), cnt('play', src='v')
play_apx = cnt('play', approx=3)
play_named = sum(1 for p in D['pts'] if p['c'] == 'play' and 'לפי העירייה' in p.get('t', ''))
gard, gard_o, gard_g, gard_v = cnt('garden'), cnt('garden', src='o'), cnt('garden', src='g'), cnt('garden', src='v')
miguniyot = cnt('shelter', src='v')
shel = cnt('shelter') - miguniyot
comm, comm_v = cnt('comm'), cnt('comm', src='v')
assert cnt('tipa') == 1
nums = sum(len(v) for v in D['addr'].values())

SITE = 'https://www.ofaqim.muni.il/'
OK = 'https://www.ofektivi.org.il/'
INFO = f"""
  <p>הפורטל מרכז לתושבי אופקים עם ילדים מלידה ועד גיל 5 את המקומות הרלוונטיים בעיר. מה שלא הצלחנו לאמת מפורט כאן תחת "מה חסר".</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_all} גני ילדים, מהם {gan_sp} של חינוך מיוחד: {gan_g} גנים ממפת הגנים של העירייה לתשפ״ז, ו־{gan_mu + gan_e2} גנים חרדיים מוכרים שאינם רשמיים.</li>
   <li>{dc} מעונות יום בפיקוח משרד החינוך, מהם {dc_rec} מוכרים לסבסוד.</li>
   <li>טיפת חלב של משרד הבריאות, במרכז נטע.</li>
   <li>המרכז לגיל הרך, היחידה להתפתחות הילד במרכז נטע, המתנ״ס, הספרייה העירונית ומרכזים קהילתיים.</li>
   <li>{play_all} גני שעשועים, ו־{gard} גינות ופארקים.</li>
   <li>{shel} מקלטים ציבוריים ו־{miguniyot} מיגוניות.</li>
  </ul>
  <p>אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>רשימת הגנים באתר העירייה ישנה ממפת הגנים לתשפ״ז, והכתובות בשתיהן לא תמיד זהות. מוצגת הכתובת שבמפה. גן הרדוף, ברחוב ירושלים 37, מופיע רק ברשימה הישנה ולכן לא מוצג.</li>
   <li>גן פטל וגן מעיין מופיעים במפת העירייה, אבל לא במאגר משרד החינוך. הזרם של גן פטל לא ידוע.</li>
   <li>לשלושה גנים יש שם שונה במאגר משרד החינוך: גן מרגלית (גבעונית), גן אירוס (איריס) וגן רותם (דקל). מוצג השם של העירייה.</li>
   <li>המיקום של גן חצב משוער. העירייה סימנה במפה שגם המיקום של גן כרכום וגן נרקיס דורש בדיקה.</li>
   <li>ל־{gan_noph} גנים אין טלפון. לחלק מהגנים המוכרים פורסם רק מספר נייד, והוא לא מוצג. אותו טלפון פורסם לגן האלה ולגן אקליפטוס, וייתכן שאחד מהם שגוי.</li>
   <li>הגנים המוכרים מוצגים בשם שבמאגר משרד החינוך, למשל "גן אופקים 46", ולכן כדאי לוודא את השם בטלפון. ל־{gan_e2} מהם אין כתובת, גיל וטלפון. שלושה גנים מוכרים שמופיעים באתר העירייה אינם במאגר, ולכן לא מוצגים.</li>
   <li>חלוקת אזורי הרישום לא מוצגת: במפת העירייה רשימות הגנים של האזורים לא מעודכנות. לפני הרישום בררו בעירייה לאיזה גן הכתובת שלכם שייכת. לוח החופשות המוצג הוא של משרד החינוך.</li>
   <li>ל־{dc_apx} מעונות המיקום משוער, לפי הרחוב. משפחתונים, ומעונות שאינם ברשימה של משרד החינוך, לא מוצגים.</li>
   <li>במפת העירייה ובעמוד הנגישות מופיעה עוד תחנת טיפת חלב, בחפץ חיים 22. היא לא ברשימת משרד הבריאות, ולכן לא מוצגת. כדאי לברר בטלפון של התחנה במרכז נטע.</li>
   <li>המשחקייה מוצגת במרכז לגיל הרך, בגולומב 11א. לא אימתנו שהיא פועלת באותו מבנה, ולכן התקשרו לפני הגעה.</li>
   <li>ל־{play_named} גני שעשועים במפה יש פרטים מרשימת העירייה, ול־{play_apx} מהם המיקום משוער. ארבעה ברשימה לא מוצגים במפה כי לא נמצא להם מיקום: המרכז המסחרי, רזיאל, קיוויתי והאצטדיון העירוני.</li>
   <li>{play_all - play_named} גני שעשועים אחרים מופיעים רק במפות כלליות, ולא ידוע אם כולם פתוחים.</li>
   <li>{comm_v} מרכזים קהילתיים מופיעים רק במפה הממשלתית. לא אימתנו שהם פעילים.</li>
   <li>חמישה מקלטים לא מוצגים כי העירייה סימנה אותם כפסולים או כלא שמישים: 17, 80, 82, 83 ו־84. למקלט 87, ברחוב בצלאל, לא נמצא מיקום.</li>
   <li>12 מקלטים מופיעים במפת העירייה ולא ברשימות שבאתר שלה: 24, 25, 28, 30, 34, 39, 40, 44, 45, 62, 65 ו־85. המספר 36 מופיע במפה בשתי נקודות סמוכות, ואחת מהן מוצגת. המיגוניות לקוחות מהמפה הממשלתית, בלי כתובת.</li>
  </ul>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>גני חב״ד והגנים התורניים של העירייה מיועדים לילדים מכל העיר, ולא לפי אזור מגורים.</li>
   <li>גן לבנים, גן לבנות וגיל הילדים כתובים בכרטיס של כל גן שפורסם לו המידע.</li>
   <li>מקלט "דו שימושי" משמש בשגרה גם לפעילות אחרת.</li>
   <li>לפני רישום למעון בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה, ובדקו במוקד העירוני, 106, איזה מקלט פתוח.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">עיריית אופקים: {gan_g} גני ילדים ממפת הגנים לתשפ״ז (עודכנה ב־15.10.2026), {shel} מקלטים, {gard_g} גינות ומספרי הבתים ממפות העירייה, ופרטי {gan_mu} גנים מוכרים, גני השעשועים ופרטי הקשר מאתר העירייה. אופקטיבי, רשת המתנ״סים: המתנ״ס, הספרייה והמרכז לגיל הרך. משרד החינוך: מאגר מוסדות החינוך ב־data.gov.il, ומעונות יום בפיקוח ({dc}, מהם {dc_rec} מוכרים לסבסוד). משרד הבריאות: טיפת חלב. GovMap, המרכז למיפוי ישראל: {play_v} גני שעשועים, {gard_v} גינות, {comm_v} מרכזים קהילתיים ו־{miguniyot} מיגוניות. OpenStreetMap: מפת הרקע, {play_o} גני שעשועים ו־{gard_o} גינות ופארקים; © תורמי OpenStreetMap, ברישיון ODbL. אינדקס הכתובות כולל {nums:,} מספרי בתים. הנתונים נאספו ב־2.1.2027.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>"""

CITY = {
    'full': 'אופקים', 'lat0': 31.3100, 'lon0': 34.6270,
    'src': {'g': 'עיריית אופקים, מהמפה העירונית', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'mu': 'עיריית אופקים ואופקטיבי, מהאתרים שלהם',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'e2': 'משרד החינוך, מאגר מוסדות החינוך', 'v': 'GovMap, המרכז למיפוי ישראל',
            'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'ofkkids1', 'theme': 'pp-theme', 'intro': 'ofkkids-intro'},
    'code': 'OFK1', 'main': 'r', 'names': {'r': 'אופקים'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'באופקים',
    'introSrc': 'המידע מגיע מעיריית אופקים, ממשרדי הממשלה, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מינהל החינוך בעירייה', 'rows': [
            ['קו פתוח', {'tel': '08-9928503'}],
            ['חינוך מיוחד', {'tel': '08-9928107'}],
            ['לידה עד שלוש', {'tel': '073-3699756'}],
            ['שירות פסיכולוגי', {'tel': '08-9960572'}],
            ['כתובת', 'קיבוץ גלויות 3'],
            ['מידע', {'href': SITE + 'גני-ילדים/', 'label': 'גני ילדים, באתר העירייה'}]]},
        {'t': 'המרכז לגיל הרך ומרכז נטע', 'rows': [
            ['טלפון', {'tel': '08-9923725'}],
            ['המרכז לגיל הרך', 'אליהו גולומב 11א'],
            ['התפתחות הילד', 'מרכז נטע, משה שרת 7']]},
        {'t': 'אופקטיבי, מתנ״ס אופקים', 'rows': [
            ['טלפון', {'tel': '08-9926604'}],
            ['מוקד רישום', 'א׳, ג׳, ד׳ 08:30-19:00. ב׳, ה׳ 08:30-17:00'],
            ['כתובת', 'השקד 6'],
            ['אתר', {'href': OK, 'label': 'אתר אופקטיבי'}]]},
        {'t': 'הספרייה העירונית', 'rows': [
            ['טלפון', {'tel': '08-9924287'}],
            ['שעות', 'א׳, ג׳, ה׳ 09:00-12:00, 16:00-18:45. ב׳, ד׳ 16:00-18:45']]},
        {'t': 'מוקד עירוני', 'rows': [
            ['טלפון', {'tel': '106'}]]}],
        'notes': ['']},
    'info': INFO, 'slug': 'ofakim', 'site': 'https://parentsportal.org.il/ofakim/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'אופקים').replace('/kiryat-malakhi/', '/ofakim/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'אופקים')
rep('/kiryat-malakhi/', '/ofakim/')
rep('למשל ויצמן 20', 'למשל השקד 6', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'מלאכי' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'kiryat-malakhi' not in head
os.makedirs('ofakim', exist_ok=True)
open('ofakim/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
