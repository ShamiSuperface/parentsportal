"""Create karmiel/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with Karmiel's
three JSON blocks and fixed strings.
Usage: python3 tools/karmiel_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, reg_dates_patch.py, city_text_patch.py, rishum_pages.py, make_share_images.py karmiel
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
gard_g, gard_o, gard_v = cnt('garden', src='g'), cnt('garden', src='o'), cnt('garden', src='v')
gan_reg = sum(1 for p in gans if p['src'] == 'e2')
tipa_in, tipa_out = sum(1 for p in D['pts'] if p['c'] == 'tipa' and not p.get('out')), cnt('tipa', out=1)
S = collections.Counter(re.sub(r' \d+$', '', p['n']) for p in D['pts'] if p['c'] == 'shelter')
shel, cover, bins = S['מקלט ציבורי'], S['מחסה'], S['מיגונית']
assert shel + cover + bins == cnt('shelter') and tipa_in == 6 and gan_reg == 15
nums = sum(len(v) for v in D['addr'].values())

EDU = 'https://www.karmiel.muni.il/residents/education/'
LIST = EDU + '%D7%A8%D7%A9%D7%99%D7%9E%D7%AA-%D7%92%D7%A0%D7%99%D7%9D/'
REGN = EDU + '%D7%A8%D7%99%D7%A9%D7%95%D7%9D-%D7%9C%D7%92%D7%A0%D7%99%D7%9D/'
DAYC = EDU + '%D7%9E%D7%A2%D7%95%D7%A0%D7%95%D7%AA-2/'
MATNAS = 'https://www.m-karmiel.co.il/'
INFO = f'''
  <p>הפורטל מרכז לתושבי כרמיאל עם ילדים מלידה ועד גיל 5 את המקומות הרלוונטיים בעיר. חלק מהנתונים חסרים או משוערים, והם מפורטים כאן תחת "מה חסר".</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_all} גני ילדים, מהם {gan_sp} גני חינוך מיוחד, עם הזרם של כל גן: ממלכתי, ממלכתי דתי או חרדי.</li>
   <li>{dc} מעונות יום ומשפחתונים בפיקוח משרד החינוך.</li>
   <li>{tipa_in} תחנות טיפת חלב בעיר, ועוד {tipa_out} ביישובים סמוכים.</li>
   <li>מתנ״סים, ספרייה עירונית, מרכז מוזיקה ומרכז אמנויות.</li>
   <li>גני שעשועים, גינות, פארקים וגינות כלבים.</li>
   <li>{shel} מקלטים ציבוריים, {cover} מחסות ו־{bins} מיגוניות, לפי העירייה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>העירייה לא מפרסמת טלפונים של הגנים. לבירורים: רישום לגנים, 04-9085644.</li>
   <li>רשימת הגנים באתר העירייה לא מציינת לאיזו שנת לימודים היא שייכת.</li>
   <li>{gan_reg} גנים, רובם גנים חרדיים של רשתות, רשומים כפעילים במשרד החינוך ולא מופיעים ברשימת העירייה. הם מוצגים בלי כתובת ובלי גיל, במיקום של משרד החינוך.</li>
   <li>ארבעה גני חינוך מיוחד (אלה, מירון, שתילים ואילנות) מופיעים רק ברשימת החינוך המיוחד של העירייה. ודאו מול העירייה שהם פעילים. בגני החינוך המיוחד לא מוצג גיל.</li>
   <li>הכתובת של הגנים דולב ויחיעם שונה בין שתי רשימות באתר העירייה. מוצגת הכתובת שברשימת הגנים, והשנייה כתובה בכרטיס.</li>
   <li>מיקום הגן על המפה הוא לפי הכתובת באתר העירייה, גם כשבמשרד החינוך רשום מיקום אחר. מיקום משוער מצוין בכרטיס.</li>
   <li>העירייה משבצת גם לפי אזורי רישום, אבל לא מצאנו מפה או טבלה שלהם, ולכן לא מוצג אזור לפי כתובת.</li>
   <li>גני השעשועים נקבעו לפי סקר מתקנים עירוני מ־2022: מתקנים סמוכים קובצו לגן שעשועים אחד. אין להם שמות, וייתכנו שינויים מאז.</li>
   <li>שבעה מקלטים מרשימת העירייה לא מוצגים, כי הכתובת שלהם כללית: שישה בכפר הילדים ואחד ברחוב מור שבאזור התעשייה. מקלטים משותפים בבניינים פרטיים לא מוצגים. בשעת חירום בדקו מול העירייה, במוקד 106.</li>
   <li>לא מצאנו לוח חופשות עירוני. הלוח המוצג הוא של משרד החינוך.</li>
  </ul>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הגיל בכרטיס הגן הוא לפי השלב ברשימת העירייה: טרום חובה לגילי 3 ו־4, וחובה לגיל 5.</li>
   <li>הרישום מקוון ומיועד לתושבי העיר, ונדרשת הסכמה של שני ההורים. בשיבוץ יש עדיפות לילד שממשיך באותו גן ולקרבה לבית. אפשר לערער בתוך 10 ימים מפרסום השיבוץ.</li>
   <li>צהרוני הגנים הם של רשת המתנ״סים, לגילי 3 ו־4, בשעות 14:00 עד 17:00. הרישום והתשלום נפרדים מהרישום לגן, מול המתנ״ס.</li>
   <li>לפעוטות: "גן עם אמא" במתנ״ס רבין בימים א׳ ו־ד׳, ו"בית פתוח" בכיפלי אביב ביום ד׳, שניהם בין 10:00 ל־12:00 ובתשלום. בדקו מול המתנ״ס לפני שמגיעים.</li>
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
  <p class="note">עיריית כרמיאל: רשימות הגנים, המקלטים והמיגוניות ופרטי קשר מאתר העירייה, ומהמפה העירונית {nums:,} מספרי בתים, השכונות, מבני חינוך, {play_g} גני שעשועים ו־{gard_g} פארקים ומצפורים. רשת המתנ״סים: פעילות, שעות וצהרונים. משרד החינוך: מעונות יום בפיקוח ({dc}, מהם {dc_rec} מוכרים לסבסוד) ומאגר מוסדות החינוך ב־data.gov.il, לזרם ולחלק מהגנים. משרד הבריאות: טיפות חלב. GovMap, המרכז למיפוי ישראל: {gard_v} גינות וגן שעשועים אחד. OpenStreetMap: מפת הרקע, {play_o} גני שעשועים ו־{gard_o} גינות ופארקים; © תורמי OpenStreetMap, ברישיון ODbL. הנתונים נאספו ב־1.1.2027.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'כרמיאל', 'lat0': 32.912, 'lon0': 35.295,
    'src': {'g': 'עיריית כרמיאל, מאתר העירייה, מהמפה העירונית ומאתר רשת המתנ״סים', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'e2': 'משרד החינוך, מאגר מוסדות החינוך', 'v': 'GovMap, המרכז למיפוי ישראל',
            'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'krmkids1', 'theme': 'pp-theme', 'intro': 'krmkids-intro'},
    'code': 'KRM1', 'main': 'r', 'names': {'r': 'כרמיאל'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בכרמיאל',
    'introSrc': 'המידע מגיע מעיריית כרמיאל, ממשרדי הממשלה, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'רישום לגני ילדים', 'rows': [
            ['טלפון', {'tel': '04-9085644'}],
            ['שעות', 'א׳ 8:30-13:00 | ב׳-ה׳ 8:30-15:00'],
            ['רישום מקוון', {'href': REGN, 'label': 'רישום לגנים, באתר העירייה'}],
            ['רשימת הגנים', {'href': LIST, 'label': 'רשימת הגנים, באתר העירייה'}]]},
        {'t': 'המחלקה לגיל הרך', 'rows': [
            ['משרד', {'tel': '04-9085523'}],
            ['לידה עד 6', {'tel': '04-9085642'}],
            ['לידה עד 3', {'tel': '04-9085720'}],
            ['מעונות יום', {'href': DAYC, 'label': 'מעונות יום, באתר העירייה'}]]},
        {'t': 'נגישות במוסדות החינוך', 'rows': [['טלפון', {'tel': '04-9085697'}]]},
        {'t': 'צהרונים, רשת המתנ״סים', 'rows': [
            ['טלפון', {'tel': '1-700-708-858'}],
            ['כתובת', 'חטיבת יפתח 200'],
            ['אתר', {'href': MATNAS, 'label': 'רשת המתנ״סים כרמיאל'}]]},
        {'t': 'מוקד עירוני', 'rows': [['טלפון', {'tel': '106'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ומאתר רשת המתנ״סים ב־1.1.2027.']},
    'info': INFO, 'slug': 'karmiel', 'site': 'https://parentsportal.org.il/karmiel/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'כרמיאל').replace('/kiryat-malakhi/', '/karmiel/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'כרמיאל')
rep('/kiryat-malakhi/', '/karmiel/')
rep('למשל ויצמן 20', 'למשל מורד הגיא 20', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'מלאכי' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'kiryat-malakhi' not in head
os.makedirs('karmiel', exist_ok=True)
open('karmiel/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
