"""Create netivot/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with Netivot's
three JSON blocks and fixed strings.
Usage: python3 tools/netivot_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, reg_dates_patch.py, city_text_patch.py, rishum_pages.py, make_share_images.py netivot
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
gan_mu = cnt('gan', src='mu')
gan_e = gan_all - gan_mu
gan_apx = sum(1 for p in gans if p.get('approx'))
dc, dc_rec = cnt('daycare'), cnt('daycare', rec=1)
play_all, play_g, play_v, play_o = cnt('play'), cnt('play', src='g'), cnt('play', src='v'), cnt('play', src='o')
gard_o = cnt('garden', src='o')
mig = cnt('shelter', n='מיגונית')
shel = cnt('shelter') - mig
acc = cnt('shelter', acc=1)
nums = sum(len(v) for v in D['addr'].values())
SITE = 'https://www.netivot.muni.il/'
Q = lambda p: SITE + urllib.parse.quote(p) + '/'
REGPAGE, GANPAGE, DCPAGE = Q('רישום-לגני-ילדים'), Q('רשימת-גנים-ומידע-בסיסי'), Q('רשימת-מעונות')
INFO = f"""
  <p>הפורטל מרכז לתושבי נתיבות עם ילדים מלידה ועד גיל 5 את המקומות הרלוונטיים בעיר. חלק מהנתונים חסרים או משוערים, והם מפורטים כאן תחת "מה חסר".</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_all} גני ילדים: {gan_mu} גנים עירוניים עם כתובת וגיל, ועוד {gan_e} גני חינוך מיוחד וגנים חרדיים לפי מאגר משרד החינוך. בסך הכול {gan_sp} גני חינוך מיוחד.</li>
   <li>{dc} מעונות יום בפיקוח משרד החינוך, מהם {dc_rec} מוכרים לסבסוד.</li>
   <li>{cnt('tipa')} טיפות חלב.</li>
   <li>המרכז לגיל הרך עולם הילד, ספרייה, מתנ״ס, מרכז לילד ולמשפחה והיכלי תרבות.</li>
   <li>{play_all} גני שעשועים, וגם גינות ופארקים.</li>
   <li>{shel} מקלטים ציבוריים ו־{mig} מיגוניות ברחוב, לפי מפות העירייה.</li>
  </ul>
  <p>אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>ל־{gan_e} הגנים שאינם ברשימת העירייה, כלומר גני החינוך המיוחד והגנים החרדיים המוכרים, לא פורסמו כתובת, גיל וטלפון. מאגר משרד החינוך נותן להם נקודה בלבד. "ליד" בכרטיס הוא מספר הבית הקרוב לנקודה, לפי חישוב שלנו.</li>
   <li>ל־{gan_apx} גנים המיקום משוער לפי הרחוב, וזה מצוין בכרטיס. בגנים חרדיים כמה גנים של אותה רשת רשומים באותה נקודה. לפני הגעה בררו ברשת או בעירייה.</li>
   <li>העירייה לא פרסמה טלפונים של גנים. אפשר לברר במחלקת הגנים, <span dir="ltr">08-9938730</span>.</li>
   <li>לגנים העירוניים לתשפ״ח עוד לא פורסמה רשימה. הכתובות והגילים הם מהרשימה שבאתר העירייה ב־2.1.2027.</li>
   <li>במאגר משרד החינוך רשומים גם שני גנים בשם "ממח חבד". הכתובת שלהם לא ידועה. ייתכן שאלה שני גני טרום החובה הממלכתיים החרדיים שברשימת העירייה, ולכן הם לא מוצגים בנפרד.</li>
   <li>לא מצאנו אזורי רישום באתר העירייה. לוח החופשות המוצג הוא של משרד החינוך.</li>
   <li>במאגר משרד החינוך רשומים עוד חמישה מעונות ומשפחתונים שלא מופיעים ברשימת המעונות שבפיקוח, ולכן לא מוצגים.</li>
   <li>למעון רינת חנניה שתי כתובות: הרב יורם אברג׳ל 5 לפי משרד החינוך, וורדימון לפי העירייה. מוצגת הכתובת של משרד החינוך. גם למעונות יהודית ונאות מרים המיקום משוער. לפני הגעה בדקו בטלפון.</li>
   <li>מיקום טיפות החלב הוא לפי מפת העירייה, ובמשרד החינוך ובמשרד הבריאות פורסם רק רחוב. במפת העירייה מסומנות עוד שתי טיפות חלב, בבדולח 2 ובשדרות ירושלים 207. הן לא ברשימת משרד הבריאות, ולכן לא מוצגות.</li>
   <li>{gard_o} גינות ופארקים לקוחים מ־OpenStreetMap ולא אומתו מול העירייה.</li>
   <li>כתובת המיגוניות היא ברוב המקרים מספר הבית הקרוב, לפי חישוב שלנו. מיגוניות שמסומנות במפת העירייה "לא מוצב" לא מוצגות. {acc} מקלטים מסומנים כנגישים לפי רשימת העירייה. בשעת חירום בדקו במוקד העירוני, 106.</li>
   <li>למתנ״ס, למשכן פיס, לקונסרבטוריון ולמרכז לילד ולמשפחה לא נמצאו טלפון ושעות באתר העירייה.</li>
  </ul>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הרישום לגני הילדים לתשפ״ח: 10.1.2027 עד 28.1.2027. באתר העירייה יש שגיאה במועד: שנת הפתיחה כתובה 2026 והסיום 2027. לפי התאריך העברי, א׳ בשבט עד כ׳ בשבט תשפ״ז, הכוונה לינואר 2027. מומלץ לוודא מול מחלקת הגנים.</li>
   <li>לגנים מוכרים שאינם רשמיים נרשמים ישירות אצל הגוף שמפעיל את הגן, ולא בעירייה.</li>
   <li>לפי העירייה, השיבוץ מתפרסם ביוני, ואפשר לערער בתוך שבוע.</li>
   <li>גני טרום חובה פועלים עד 14:00, ואפשר להוסיף צהרון בתשלום עד 16:00. גני חובה פועלים עד 16:00.</li>
   <li>בעולם הילד, הרב צבאן 31, פועל ג׳ימבורי לילדים עד גיל 9, 15 ₪ לילד. לבירור: <span dir="ltr">073-2903676</span>.</li>
   <li>לפני רישום למעון בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">עיריית נתיבות: רשימת גני הילדים, טלפונים של מעונות, מועד הרישום ונגישות המקלטים מאתר העירייה, ומהמפות הפתוחות שלה מבני הגנים, {nums:,} מספרי בתים (עם השלמה מ־GovMap), {play_g} גני שעשועים, שטחים ציבוריים, מבני ציבור, מקלטים ומיגוניות, גבול העיר והשכונות. משרד החינוך: מאגר מוסדות החינוך ב־data.gov.il, ומעונות יום בפיקוח ({dc}, מהם {dc_rec} מוכרים לסבסוד). משרד הבריאות: טיפות חלב. GovMap, המרכז למיפוי ישראל: {play_v} גני שעשועים וגינות נוספות. OpenStreetMap: רשת הרחובות, גינות ופארקים; © תורמי OpenStreetMap, ברישיון ODbL. הנתונים נאספו ב־2.1.2027.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>"""

CITY = {
    'full': 'נתיבות', 'lat0': 31.4215, 'lon0': 34.5830,
    'src': {'g': 'עיריית נתיבות, מפות ואתר העירייה', 'm': 'משרד הבריאות, מאתר טיפות החלב. המיקום לפי מפת העירייה', 'o': 'OpenStreetMap',
            'mu': 'עיריית נתיבות, רשימת הגנים ומפת המבנים', 'e2': 'משרד החינוך, מאגר מוסדות החינוך',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'v': 'GovMap, המרכז למיפוי ישראל',
            'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'ntvkids1', 'theme': 'pp-theme', 'intro': 'ntvkids-intro'},
    'code': 'NTV1', 'main': 'r', 'names': {'r': 'נתיבות'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בנתיבות',
    'introSrc': 'המידע מגיע מעיריית נתיבות, ממשרדי הממשלה, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מחלקת גני ילדים בעירייה', 'rows': [
            ['טלפון', {'tel': '08-9938730'}],
            ['טלפון נוסף', {'tel': '08-6259901'}],
            ['מענה בתקופת הרישום', '09:00-12:00'],
            ['כתובת', 'מתחם קל אוטו, קומה 2'],
            ['רישום', {'href': REGPAGE, 'label': 'רישום לגני ילדים, באתר העירייה'}],
            ['רשימת הגנים', {'href': GANPAGE, 'label': 'גני הילדים, באתר העירייה'}]]},
        {'t': 'מעונות היום של העירייה', 'rows': [
            ['טלפון', {'tel': '073-3733517'}],
            ['רשימת המעונות', {'href': DCPAGE, 'label': 'מעונות יום, באתר העירייה'}]]},
        {'t': 'עולם הילד, המרכז לגיל הרך', 'rows': [
            ['טלפון', {'tel': '073-2903676'}],
            ['כתובת', 'הרב צבאן 31']]},
        {'t': 'טיפת חלב', 'rows': [
            ['נתיבות ב׳', {'tel': '08-9932833'}],
            ['נתיבות ג׳', {'tel': '08-9931213'}]]},
        {'t': 'מוקד עירוני', 'rows': [['טלפון', {'tel': '106'}], ['מטלפון אחר', {'tel': '08-6229783'}]]}],
        'notes': ['']},
    'info': INFO, 'slug': 'netivot', 'site': 'https://parentsportal.org.il/netivot/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'נתיבות').replace('/kiryat-malakhi/', '/netivot/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'נתיבות')
rep('/kiryat-malakhi/', '/netivot/')
rep('למשל ויצמן 20', 'למשל הכותל 20', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'מלאכי' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'kiryat-malakhi' not in head
os.makedirs('netivot', exist_ok=True)
open('netivot/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
