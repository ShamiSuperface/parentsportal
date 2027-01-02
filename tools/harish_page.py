"""Create harish/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with Harish's
three JSON blocks and fixed strings.
Usage: python3 tools/harish_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, reg_dates_patch.py, city_text_patch.py, rishum_pages.py, make_share_images.py harish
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
play_all, play_o = cnt('play'), cnt('play', src='o')
tod = sum(1 for p in D['pts'] if p['c'] == 'play' and 'לפעוטות' in p.get('t', ''))
gard_all, gard_o = cnt('garden'), cnt('garden', src='o')
shel = cnt('shelter')
shel_open = sum(1 for p in D['pts'] if p['c'] == 'shelter' and 'פתוח תמיד' in p['t'])
tipa = cnt('tipa')
nums = sum(len(v) for v in D['addr'].values())

SITE = 'https://harish.muni.il/'
REGPAGE = SITE + 'edu/edu_registration/'
GANPAGE = SITE + 'edu/kindergardens/'
BOOK = 'https://digitaler.cld.bz/harish54'
INFO = f'''
  <p>הפורטל מרכז לתושבי חריש עם ילדים מלידה ועד גיל 5 את המקומות הרלוונטיים בעיר. חלק מהנתונים חסרים או משוערים, והם מפורטים כאן תחת "מה חסר".</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_all} גני ילדים, מהם {gan_sp} גני חינוך מיוחד, עם הזרם, ולגנים של העירייה גם כתובת וקבוצת הגיל לפי מפת הגנים לתשפ״ז.</li>
   <li>{dc} מעונות יום ומשפחתונים בפיקוח משרד החינוך, מהם {dc_rec} מוכרים לסבסוד.</li>
   <li>{tipa} טיפות חלב: כללית, מכבי, מאוחדת ולאומית.</li>
   <li>מרכזים קהילתיים וספרייה עירונית.</li>
   <li>{play_all} גני שעשועים, ב־{tod} מהם מתקן לפעוטות לפי העירייה, ועוד {gard_all} גינות ופארקים, עם ציון של גינות כלבים.</li>
   <li>{shel} מרחבים מוגנים ציבוריים, לפי מפת העירייה.</li>
  </ul>
  <p>אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>מפת הגנים של העירייה היא לשנת תשפ״ז. השיבוץ לתשפ״ח עדיין לא פורסם, וגנים יכולים לעבור מקום או גיל.</li>
   <li>{gan_reg} גנים מופיעים במאגר משרד החינוך ולא במפת העירייה, ולכן הם מוצגים בלי כתובת ובלי גיל. {gan_reg - gan_off} מהם גנים מוכרים שאינם רשמיים, שההרשמה אליהם היא לרוב מול הגן. {gan_off} הם גנים רשמיים: אשל, טופז, נאור ושני גני חזון שמעון. לפני רישום בדקו מול העירייה שהם פעילים.</li>
   <li>לגני הילדים אין טלפון מפורסם.</li>
   <li>העירייה לא מפרסמת מפה של אזורי רישום לגנים. לוח החופשות המוצג הוא של משרד החינוך.</li>
   <li>לא מצאנו רשימה של מקלטים ציבוריים בחריש. המרחבים המוגנים שבמפה נמצאים בעיקר בחנויות ובמבני ציבור. רק {shel_open} מהם מסומנים "פתוח תמיד", והשאר פתוחים רק כשהעסק או המבנה פתוח. ארבעה שהעירייה מסמנת כסגורים לא מוצגים. המפה עודכנה במאי 2026.</li>
   <li>לגבי מוסדות החינוך שבהם מרחב מוגן, במפת העירייה כתוב 08:00-20:00, ובהודעה שלה ממרץ 2026 כתוב 08:00-16:00. בשעת חירום בדקו במוקד העירוני, 106.</li>
   <li>לשני מרחבים מוגנים הכתובת בנתוני העירייה רחוקה מהנקודה במפה, ולכן הם מוצגים לפי הנקודה ובלי כתובת.</li>
   <li>טיפת חלב מאוחדת רשומה במשרד הבריאות בדרך ארץ 32. לפני הגעה בדקו בטלפון.</li>
   <li>במאגר משרד החינוך רשומים עוד מעונות, למשל גן באהבה ואולימפיק גן. הם לא מופיעים ברשימת המעונות שבפיקוח, ולכן לא מוצגים.</li>
   <li>לא מצאנו בחריש מרכז עירוני לגיל הרך או יחידה להתפתחות הילד.</li>
  </ul>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הרישום לגנים לתשפ״ח: 10.1.2027 בשעה 09:00 עד 29.1.2027 בחצות. רישום מאוחר: 1.4.2027 עד 30.4.2027. השיבוצים יפורסמו ב־20.6.2027, וערעורים יוגשו בין 24.6.2027 ל־30.6.2027, לפי חוברת הרישום של העירייה.</li>
   <li>צריך להירשם מחדש בכל שנה, גם ילד שכבר לומד בגן. השיבוץ לגן מונטסורי, תורני ודומיו הוא על בסיס מקום פנוי.</li>
   <li>גן חובה מיועד לילידי 2022, טרום חובה לילידי 2023 וטרום טרום חובה לילידי 2024. במפת העירייה "טרום חובה" כולל את שתי הקבוצות הצעירות, ולכן הגנים האלה מסומנים לגיל 3 ו־4.</li>
   <li>הגנים פועלים בימים א׳-ה׳ 07:30-14:00 וביום ו׳ 07:30-12:45.</li>
   <li>צהרון ניצנים: 556 ש״ח לחודש עד 16:00, או 688 ש״ח עד 17:00. הצהרון נפתח רק אם נרשמו מספיק ילדים, וההרשמה אליו נפרדת, בחודש יולי.</li>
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
  <p class="note">עיריית חריש: מפת מתחמי הגנים לתשפ״ז ({gan_mu} גנים), חוברת הרישום לתשפ״ח, מרכזים קהילתיים, ומפות העירייה ב־ArcGIS Online: {play_all - play_o} גני שעשועים, {gard_all - gard_o} גינות, {shel} מרחבים מוגנים, גבולות השכונות ומספרי בתים. משרד החינוך: מאגר מוסדות החינוך ב־data.gov.il ({gan_reg} גנים ומספרי הגנים), ומעונות יום בפיקוח ({dc}, מהם {dc_rec} מוכרים לסבסוד). משרד הבריאות: טיפות חלב. GovMap, המרכז למיפוי ישראל: השלמה של מספרי הבתים, {nums:,} בסך הכול. OpenStreetMap: מפת הרקע, {play_o} גני שעשועים ו־{gard_o} גינות; © תורמי OpenStreetMap, ברישיון ODbL. הנתונים נאספו ב־1.1.2027.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'חריש', 'lat0': 32.4625, 'lon0': 35.0485,
    'src': {'g': 'עיריית חריש', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'e2': 'משרד החינוך, מאגר מוסדות החינוך', 'v': 'GovMap, המרכז למיפוי ישראל',
            'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'hrskids1', 'theme': 'pp-theme', 'intro': 'hrskids-intro'},
    'code': 'HRS1', 'main': 'r', 'names': {'r': 'חריש'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בחריש',
    'introSrc': 'המידע מגיע מעיריית חריש, ממשרדי הממשלה, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'יחידת הרישום, אגף החינוך', 'rows': [
            ['טלפון', {'tel': '*6719'}],
            ['שלוחה', '2, בימים א׳, ג׳, ה׳ 08:30-12:30'],
            ['קבלת קהל', 'ב׳ 08:30-12:30 | ד׳ 13:00-15:00'],
            ['כתובת', 'גפן 76'],
            ['רישום מקוון', {'href': REGPAGE, 'label': 'רישום לגנים ולבתי הספר, באתר העירייה'}],
            ['חוברת', {'href': BOOK, 'label': 'חוברת הרישום לתשפ״ח'}],
            ['מידע', {'href': GANPAGE, 'label': 'גני ילדים, באתר העירייה'}]]},
        {'t': 'צהרונים, קיטו מרום', 'rows': [
            ['טלפון', {'tel': '09-8344840'}],
            ['WhatsApp', {'href': 'https://wa.me/972552677700', 'label': '055-2677700'}]]},
        {'t': 'השירות הפסיכולוגי', 'rows': [['טלפון', {'tel': '04-6186088'}]]},
        {'t': 'מרכז תרבות ופנאי שוהם', 'rows': [
            ['טלפון', {'tel': '04-6186352'}],
            ['שעות', 'קבלת קהל א׳-ד׳ 15:00-19:00 | מענה טלפוני א׳-ה׳ 10:30-13:00'],
            ['כתובת', 'שוהם 73']]},
        {'t': 'מוקד עירוני', 'rows': [['טלפון', {'tel': '106'}], ['העירייה', {'tel': '04-6186000'}]]}],
        'notes': ['']},
    'info': INFO, 'slug': 'harish', 'site': 'https://parentsportal.org.il/harish/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'חריש').replace('/kiryat-malakhi/', '/harish/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'חריש')
rep('/kiryat-malakhi/', '/harish/')
rep('למשל ויצמן 20', 'למשל גפן 12', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'מלאכי' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'kiryat-malakhi' not in head
os.makedirs('harish', exist_ok=True)
open('harish/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
