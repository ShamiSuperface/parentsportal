"""Create kiryat-tivon/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with Kiryat Tivon's
three JSON blocks and fixed strings.
Usage: python3 tools/kiryattivon_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, reg_dates_patch.py, city_text_patch.py, rishum_pages.py, make_share_images.py kiryat-tivon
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
dc, dc_rec = cnt('daycare'), cnt('daycare', rec=1)
rec = [p for p in gans if 'מוכר' in p['meg']]
play_all, play_g, play_o, play_v = cnt('play'), cnt('play', src='g'), cnt('play', src='o'), cnt('play', src='v')
gard, gard_v = cnt('garden'), cnt('garden', src='v')
S = [p for p in D['pts'] if p['c'] == 'shelter']
bins = sum(1 for p in S if p['n'] == 'מיגונית')
shel = len(S) - bins
shel_map = sum(1 for p in S if p['n'] == 'מקלט')
comm = cnt('comm')
assert (gan_all, gan_sp, len(rec), dc, dc_rec) == (27, 2, 5, 14, 1)   # the About text spells these out
assert cnt('tipa') - cnt('tipa', out=1) == 1 and cnt('tipa', out=1) == 3
assert sum(1 for p in D['pts'] if p['c'] == 'daycare' and p.get('approx')) == 2 and (shel, shel_map) == (45, 5)
nums = sum(len(v) for v in D['addr'].values())

SITE = 'https://www.ktv.org.il/'
q = lambda p: SITE + urllib.parse.quote(p) + '/'
REGPAGE = q('רישום-לגני-ילדים-בקרית-טבעון')
ZONES = q('רשימת-גנים-בתי-ספר-רחובות')
SHELTERS = q('רשימת-המקלטים-בקרית-טבעון')
REGSYS = 'https://www.cityedu.co.il/v2/CityEdu.aspx'
MATNAS = 'https://www.matnastiv.co.il/'
INFO = f'''
  <p>הפורטל מרכז לתושבי קריית טבעון עם ילדים מלידה ועד גיל 5 את המקומות הרלוונטיים ביישוב. חלק מהנתונים חסרים או משוערים, והם מפורטים כאן תחת "מה חסר".</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_all} גני ילדים: 22 גנים של המועצה, מהם 2 גני חינוך מיוחד, עם כתובת, גיל וטלפון לפי רשימת תשפ״ז, ועוד 5 גנים מוכרים שאינם רשמיים.</li>
   <li>אזור הרישום לפי כתובת, בנפרד לגן צעיר ולגן בוגר, לפי טבלת הרחובות של המועצה.</li>
   <li>{dc} מעונות יום ומשפחתונים בפיקוח משרד החינוך. אחד מהם, מעון עילאי, מוכר לסבסוד.</li>
   <li>טיפת חלב ברחוב החורש 1, ועוד 3 ביישובים סמוכים: בסמת טבעון, אלונים ושדה יעקב.</li>
   <li>מתנ״ס, משחקיית ענפים לגיל הרך, מרכזים קהילתיים, ספרייה וקונסרבטוריון.</li>
   <li>{play_all} גני שעשועים, ו־{gard} גינות ופארקים.</li>
   <li>{shel} מקלטים ו־{bins} מיגוניות, לפי המועצה.</li>
  </ul>
  <p>אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>5 הגנים המוכרים שאינם רשמיים (אורים, אלרועי, האלה, לילך ושקד) מופיעים במאגר משרד החינוך ולא ברשימת הגנים של המועצה. לכן אין להם כתובת, גיל או טלפון. לפי המועצה, הרישום לגני שקד נעשה דרך האתר שלה, ובעודף ביקוש נערכת הגרלה. לא מצאנו רשימה שקובעת אילו מהגנים נכללים.</li>
   <li>אזורי הרישום הם לפי הטבלה הנוכחית של המועצה, ולפי המועצה הם יכולים להשתנות בכל שנה. הגבולות על המפה חושבו מרשימת הרחובות ולכן הם משוערים. הקובע הוא השיבוץ של המועצה.</li>
   <li>שכונת צל אורנים מופיעה בטבלה בלי פירוט רחובות, ושייכנו אליה את הרחובות לפי המפה. רחוב יפה נוף וכמה דרכים וסמטאות לא מופיעים בטבלה, ולכן לא מוצג להם אזור.</li>
   <li>המעון חומד של הרשת הקהילתית מופיע במפת המועצה, וגנון אפרת (החורש 17) ברשימת המועצה. שניהם לא מופיעים ברשימת המעונות שבפיקוח של משרד החינוך, ולכן לא מוצגים. כך גם גן גומות, שרשום רק במאגר המשרד.</li>
   <li>הילדים של אורית מוצג בהרצל 36, לפי משרד החינוך. ברשימת המועצה הכתובת היא אלונים 43. לפני הגעה בדקו בטלפון.</li>
   <li>ל־2 מעונות, גן דנה וקן הגוזלים, המיקום משוער, וזה מצוין בכרטיס.</li>
   <li>{shel_map} מקלטים מופיעים במפת המועצה ולא ברשימת המקלטים שלה ממרץ 2026, וזה מצוין בכרטיס. בשעת חירום בדקו במוקד המועצה, 106.</li>
   <li>לגני השעשועים אין שם או כתובת. {play_g} מהם מופיעים במפת המועצה, והשאר רק ב־OpenStreetMap או ב־GovMap.</li>
   <li>לא מצאנו לוח חופשות של המועצה. הלוח המוצג הוא של משרד החינוך.</li>
   <li>שמות השכונות במפה הם נקודות ציון, בלי גבולות.</li>
  </ul>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הרישום לתשפ״ח מתקיים מ־10.1.2027 עד 23.1.2027, מקוון בלבד. הוא מסתיים לפני המועד הארצי, 29.1.2027.</li>
   <li>צריך להירשם מחדש גם ילד שממשיך באותו גן. תושבים חדשים צריכים לעדכן כתובת באגף החינוך לפחות שבוע לפני פתיחת הרישום.</li>
   <li>הודעות השיבוץ יישלחו מ־26.5.2027. אפשר להגיש ערעור עד 2.6.2027.</li>
   <li>בתשפ״ז הגנים הצעירים הם לגילי 3 עד 4 והבוגרים לגילי 4 עד 5. הגנים ברוש וחרוב הם לגיל 5 בלבד. חב״ד ויבנה, הגנים הממלכתיים דתיים, הם לגילי 3 עד 5 ומקבלים מכל היישוב.</li>
   <li>גן תמר וגן מורן פועלים ברוח חינוך יער. מי שגר באזור שלהם ולא מעוניין בכך יכול להירשם לגן הקרוב.</li>
   <li>הגנים פועלים 7:30 עד 14:00. הצהרון בגנים פועל עד 17:00, גם בחופשות, וההרשמה אליו נפרדת, בערך במאי.</li>
   <li>"בתהליך רישוי" פירושו שהמעון עדיין לא קיבל רישיון בתוקף. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>בתחום לידה עד שלוש של המועצה יש ייעוץ להורים, "דלת פתוחה": 5 פגישות, 120 ש״ח לפגישה.</li>
   <li>בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני המועצה.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">מועצה מקומית קריית טבעון: מאתר המועצה, רשימת הגנים לתשפ״ז, טבלת הגנים לפי רחובות, פרטי הרישום ורשימת המקלטים (31.3.2026); מהמפה המקוונת, מיקום הגנים, המקלטים, המיגוניות ו־{play_g} גני שעשועים. משרד החינוך: מאגר מוסדות החינוך ב־data.gov.il, לזרם, לסמל ול־5 הגנים המוכרים, ומעונות יום בפיקוח ({dc}). משרד הבריאות: טיפות חלב. הרשת הקהילתית קריית טבעון והספרייה הציבורית: מרכזים קהילתיים, משחקייה, טלפונים ושעות. GovMap, המרכז למיפוי ישראל: {nums:,} מספרי בתים, {play_v} גני שעשועים ושמות השכונות. OpenStreetMap: מפת הרקע, {play_o} גני שעשועים ו־{gard - gard_v} גינות ופארקים; © תורמי OpenStreetMap, ברישיון ODbL. הנתונים נאספו ב־1.1.2027.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'קריית טבעון', 'lat0': 32.7130, 'lon0': 35.1230,
    'src': {'g': 'מועצה מקומית קריית טבעון, מאתר המועצה, מהמפה שלה ומאתר הרשת הקהילתית', 'ge': 'משרד החינוך, מאגר מוסדות החינוך. המיקום לפי המפה של המועצה',
            'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap', 'e': 'משרד החינוך, איתור מעונות יום בפיקוח',
            'e2': 'משרד החינוך, מאגר מוסדות החינוך', 'v': 'GovMap, המרכז למיפוי ישראל', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'ktvkids1', 'theme': 'pp-theme', 'intro': 'ktvkids-intro'},
    'code': 'KTV1', 'main': 'r', 'names': {'r': 'קריית טבעון'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום', 't': 'אזור רישום, גן צעיר', 'h': 'אזור רישום, גן בוגר'},
    'zoneLabel': {'t': 'גן צעיר', 'h': 'גן בוגר'},
    'inCity': 'בקריית טבעון',
    'introSrc': 'המידע מגיע ממועצת קריית טבעון, ממשרדי הממשלה, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'רישום לגנים, אגף החינוך', 'rows': [
            ['טלפון', {'tel': '04-9539208'}],
            ['תמיכה ברישום', {'tel': '079-6948084'}],
            ['שעות התמיכה', 'בתקופת הרישום בלבד: א׳-ה׳ 08:00-20:00 | ו׳ 08:00-13:00'],
            ['דואר אלקטרוני', {'href': 'mailto:ganim@kiryat-tivon.muni.il', 'label': 'ganim@kiryat-tivon.muni.il'}],
            ['רישום מקוון', {'href': REGSYS, 'label': 'מערכת הרישום של המועצה'}],
            ['מידע', {'href': REGPAGE, 'label': 'רישום לגני ילדים, באתר המועצה'}],
            ['אזורי רישום', {'href': ZONES, 'label': 'גנים לפי רחובות, באתר המועצה'}]]},
        {'t': 'תחום לידה עד שלוש', 'rows': [['טלפון', {'tel': '04-9539273'}]]},
        {'t': 'השירות הפסיכולוגי החינוכי', 'rows': [['טלפון', {'tel': '04-9537181'}]]},
        {'t': 'הרשת הקהילתית, מתנ״ס', 'rows': [
            ['טלפון', {'tel': '04-9038100'}],
            ['שעות', 'א׳-ד׳ 08:00-13:00, 16:00-18:00 | ה׳ 08:00-14:00'],
            ['כתובת', 'דגניות 12'],
            ['אתר', {'href': MATNAS, 'label': 'הרשת הקהילתית קריית טבעון'}]]},
        {'t': 'מוקד המועצה', 'rows': [
            ['טלפון', {'tel': '106'}],
            ['מקלטים', {'href': SHELTERS, 'label': 'רשימת המקלטים, באתר המועצה'}]]}],
        'notes': ['']},
    'info': INFO, 'slug': 'kiryat-tivon', 'site': 'https://parentsportal.org.il/kiryat-tivon/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'קריית טבעון').replace('/kiryat-malakhi/', '/kiryat-tivon/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'קריית טבעון')
rep('/kiryat-malakhi/', '/kiryat-tivon/')
rep('למשל ויצמן 20', 'למשל אלונים 20', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'מלאכי' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'kiryat-malakhi' not in head
os.makedirs('kiryat-tivon', exist_ok=True)
open('kiryat-tivon/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
