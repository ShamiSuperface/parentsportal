"""Create yokneam/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with Yokneam Illit's
three JSON blocks and fixed strings.
Usage: python3 tools/yokneam_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, reg_dates_patch.py, city_text_patch.py, rishum_pages.py, make_share_images.py yokneam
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
dc, dc_rec = cnt('daycare'), cnt('daycare', rec=1)
assert (gan_all, gan_sp, dc, dc_rec) == (44, 10, 10, 6), (gan_all, gan_sp, dc, dc_rec)
assert cnt('gan', src='g') == 33 and not any(p.get('ph') for p in gans)
assert cnt('tipa') == 5 and cnt('tipa', out=1) == 1
play_v, play_o = (cnt('play', src=k) for k in 'vo')
assert play_v + play_o == cnt('play')
gard_g, gard_o, gard_v = (cnt('garden', src=k) for k in 'gov')
shel = cnt('shelter')
nums = sum(len(v) for v in D['addr'].values())

SITE = 'https://www.yoqneam.org.il/'
q = lambda p: SITE + urllib.parse.quote(p) + '/'
MATNAS = 'https://www.matnas-y.co.il/'
REGISTER = 'https://yoqneam-edu-go.base44.app/'
BOOK = SITE + 'uploads/n/1796721553.9461.pdf'
INFO = f'''
  <p>הפורטל מרכז לתושבי יקנעם עילית עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר. חלק מהנתונים חסרים או משוערים, והם מפורטים כאן תחת "מה חסר".</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_all} גני ילדים. ל־33 מהם מוצגים גיל, זרם ואזור רישום, לפי חוברת האזורים של העירייה לתשפ״ח. {gan_sp} הם גני חינוך מיוחד.</li>
   <li>{dc} מעונות יום בפיקוח משרד החינוך.</li>
   <li>4 טיפות חלב בעיר, ועוד תחנה באליקים שסגורה זמנית.</li>
   <li>מרכז צעדים לגיל הרך, המתנ״ס, הספרייה העירונית ומרכזי קהילה.</li>
   <li>גני שעשועים, גינות ופארקים, עם שעות הפתיחה של פארק נחל קרת ופלא פארק.</li>
   <li>{shel} מקלטים ציבוריים, לפי רשימת העירייה ל־2026.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>אזורי הרישום</h3>
  <p>העירייה מחלקת את הגנים לשישה אזורים, לפי שם שכונה בלבד, בלי מפה ובלי רשימת רחובות. לכן האזור שמוצג לכתובת הוא הערכה לפי גבולות השכונות במפת העירייה:</p>
  <ul>
   <li>אזורים 3 (גבעת יערה), 4 (גבעת אלונים) ו־6 (שער הגיא): השם זהה לשם השכונה במפה.</li>
   <li>אזור 5 (גבעה ירוקה): מוצג בשכונת גבעת הכלניות, כי כל חמשת גני האזור נמצאים בה. השם במפה שונה, ולכן כדאי לוודא.</li>
   <li>אזורים 1 (שכונה ותיקה) ו־2 (מרכז היישוב) לא מסומנים במפה, כי לא ברור מה הגבולות שלהם. גם לרמת יקנעם, ורד העמקים, נוף לכרמל וגבעת השיטה לא מצאנו שיוך שפורסם.</li>
  </ul>
  <p>בכרטיס של כל גן מהחוברת מופיע האזור שלו. לפני הרישום ודאו את האזור במחלקת גני הילדים, 04-9596077. <a href="{BOOK}" rel="noopener noreferrer">חוברת אזורי הרישום לתשפ״ח, באתר העירייה</a>.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>העירייה לא מפרסמת טלפונים של הגנים. פנו למחלקת גני הילדים, 04-9596077.</li>
   <li>11 גנים מופיעים רק במאגר משרד החינוך ולא בחוברת העירייה: 10 גני חינוך מיוחד וגן נועם (חרדי). הכתובות שלהם מ־2023, ואין להם גיל ואזור רישום. לגנים סביון ופטל לא מצאנו כתובת, והמיקום שלהם משוער.</li>
   <li>משפחתון צליל, הגן של דנה ומעון צאלים מופיעים במאגר המוסדות, אבל לא ברשימת המעונות שבפיקוח, ולכן הם לא מוצגים.</li>
   <li>במפת העירייה יש מקלטים נוספים שלא נכללים ברשימת המקלטים הציבוריים ל־2026, למשל בהמלאכה 5 ובהאלונים 45. הם לא מוצגים.</li>
   <li>לא מצאנו לוח חופשות עירוני לגנים. הלוח המוצג הוא של משרד החינוך.</li>
   <li>אין רשימה עירונית של גני שעשועים. המיקומים הגיעו מ־GovMap ומ־OpenStreetMap, וייתכנו חסרים.</li>
  </ul>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>גם ילד שכבר לומד בגן עירוני צריך להירשם מחדש. ברוב הגנים הקדימות היא למי שלמד באותו גן או בגן הצמוד לו בתשפ״ז, ואחר כך לילדי האזור.</li>
   <li>חלק מהגנים הם על אזוריים ופתוחים לכל העיר: חבצלת, אופירה (ברוח מונטסורי), לוטם, רימון, גוונים וגני חב״ד.</li>
   <li>שעות הגנים: א׳-ה׳ 07:30-14:00, ו׳ 07:30-12:45.</li>
   <li>הרישום לצהרונים נפרד מהרישום לגן, ומתבצע דרך המתנ״ס. לפי העירייה הוא צפוי להיפתח בינואר 2027.</li>
   <li>כל המקלטים שברשימת העירייה נמצאים בשכונות הוותיקות ובמרכז העיר. בשכונות החדשות, כמו שער הגיא, לא מופיע ברשימה מקלט ציבורי.</li>
   <li>בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה. חלק מהמקלטים נפתחים מרחוק בזמן אמת.</li>
   <li>לפני רישום למעון בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">עיריית יקנעם עילית: מהאתר, חוברת אזורי הרישום, הרישום, המעונות, הפארקים, רשימת המקלטים ופרטי קשר; ממפת העיר, שכונות ומיקום המקלטים. מתנ״ס אלונים: מרכזי קהילה. משרד החינוך: מעונות יום בפיקוח ({dc}, מהם {dc_rec} מוכרים לסבסוד) ומאגר מוסדות החינוך ב־data.gov.il, לחינוך מיוחד. כתובות של גני החינוך המיוחד: allschool.co.il, נתוני משרד החינוך מ־2023. משרד הבריאות: טיפות חלב. GovMap, המרכז למיפוי ישראל: {nums:,} מספרי בתים, {play_v} גני שעשועים ו־{gard_v} גינות. OpenStreetMap: מפת הרקע, גבול העיר, {play_o} גני שעשועים ו־{gard_o} גינות ופארקים; © תורמי OpenStreetMap, ברישיון ODbL. הנתונים נאספו ב־1.1.2027.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'יקנעם עילית', 'lat0': 32.6490, 'lon0': 35.0950,
    'src': {'g': 'עיריית יקנעם עילית ומתנ״ס אלונים, ממפת העיר ומהאתרים', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'e2': 'משרד החינוך, מאגר מוסדות החינוך', 'v': 'GovMap, המרכז למיפוי ישראל',
            'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'yokkids1', 'theme': 'pp-theme', 'intro': 'yokkids-intro'},
    'code': 'YOK1', 'main': 'r', 'names': {'r': 'יקנעם עילית'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'ביקנעם עילית',
    'introSrc': 'המידע מגיע מעיריית יקנעם עילית, ממשרדי הממשלה, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מחלקת גני הילדים', 'rows': [
            ['בירור על הרישום', {'tel': '04-9596077'}],
            ['טלפון נוסף', {'tel': '04-9596078'}],
            ['רישום מקוון', {'href': REGISTER, 'label': 'מערכת הרישום של העירייה'}],
            ['אזורי רישום', {'href': BOOK, 'label': 'גני הילדים לפי אזורים לתשפ״ח'}],
            ['מידע', {'href': q('גני-הילדים-בעיר'), 'label': 'גני הילדים בעיר, באתר העירייה'}]]},
        {'t': 'לידה עד 3', 'rows': [
            ['מידע', {'href': q('מסגרות-חינוך-לידה-עד-3'), 'label': 'מסגרות חינוך, באתר העירייה'}]]},
        {'t': 'צעדים, המרכז העירוני לגיל הרך', 'rows': [
            ['טלפון', {'tel': '04-6119355'}],
            ['כתובת', 'גלבוע 12'],
            ['הרשמה לפעילויות', {'href': 'https://yoqneam-shop.milgam.co.il/' + urllib.parse.quote('מרכז-צעדים') + '/', 'label': 'לוח הפעילויות וכרטיסים'}]]},
        {'t': 'מתנ״ס אלונים, צהרונים וחוגים', 'rows': [
            ['טלפון', {'tel': '04-9893986'}],
            ['דואר אלקטרוני', {'href': 'mailto:yokneam@matnasim.org.il', 'label': 'yokneam@matnasim.org.il'}],
            ['אתר', {'href': MATNAS, 'label': 'מתנ״ס אלונים'}]]},
        {'t': 'טיפת חלב, כללית', 'rows': [
            ['הנוריות 2', {'tel': '04-9090300'}],
            ['עמק השלום 8', {'tel': '04-6656222'}]]},
        {'t': 'מוקד עירוני', 'rows': [
            ['טלפון', {'tel': '106'}],
            ['WhatsApp של העירייה', {'href': 'https://wa.me/972507007407', 'label': '050-7007407'}],
            ['העירייה', {'tel': '04-9596000'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ומאתר המתנ״ס ב־1.1.2027.']},
    'info': INFO, 'slug': 'yokneam', 'site': 'https://parentsportal.org.il/yokneam/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'יקנעם עילית').replace('/kiryat-malakhi/', '/yokneam/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'יקנעם עילית')
rep('/kiryat-malakhi/', '/yokneam/')
rep('למשל ויצמן 20', 'למשל האלונים 20', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'מלאכי' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'kiryat-malakhi' not in head
os.makedirs('yokneam', exist_ok=True)
open('yokneam/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
