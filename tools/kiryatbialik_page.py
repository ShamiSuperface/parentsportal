"""Create kiryat-bialik/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with Kiryat Bialik's
three JSON blocks and fixed strings.
Usage: python3 tools/kiryatbialik_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, reg_dates_patch.py, city_text_patch.py, rishum_pages.py, make_share_images.py kiryat-bialik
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
assert sum(1 for p in D['pts'] if p['c'] == 'tipa' and not p.get('out')) == 1 and cnt('tipa') == 5
play_g, play_o, play_v = (cnt('play', src=k) for k in 'gov')
gard_g, gard_o, gard_v = (cnt('garden', src=k) for k in 'gov')
bins = sum(1 for p in D['pts'] if p['c'] == 'shelter' and 'מיגוני' in p['n'])
shel = cnt('shelter') - bins
assert (shel, bins) == (21, 9)   # two of the nine places have two bins
gan_m, gan_priv = cnt('gan', src='g'), sum(1 for p in gans if 'מוכר' in p.get('zn', ''))
nums = sum(len(v) for v in D['addr'].values())

SITE = 'https://qbialik.org.il/'
q = lambda p: SITE + urllib.parse.quote(p) + '/'
MATNAS = 'https://www.mqb.org.il/'
KG = q('אגפים-ומחלקות/אגף-חינוך/רשימת-גני-ילדים-תשפו')
REGP = q('אגפים-ומחלקות/אגף-חינוך/רישום-למוסדות-חינוך-גני-ילדים')
INFO = f'''
  <p>הפורטל מרכז לתושבי קריית ביאליק עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר. חלק מהנתונים חסרים או משוערים, והם מפורטים כאן תחת "מה חסר".</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_all} גני ילדים, מהם {gan_sp} גני חינוך מיוחד, עם גיל, זרם, טלפון ואזור.</li>
   <li>{dc} מעונות יום בפיקוח משרד החינוך.</li>
   <li>7 מרכזים קהילתיים והספרייה העירונית.</li>
   <li>טיפת חלב אחת בעיר, ועוד ארבע סמוכות: בקריית מוצקין, בקריית אתא, בקריית חיים ובקריית ים.</li>
   <li>גני שעשועים, גינות, פארקים וגינות כלבים.</li>
   <li>{shel} מקלטים ציבוריים, ומיגוניות ב־{bins} מקומות, לפי העירייה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>לא מצאנו מפה של אזורי הרישום לפי כתובת. האזור בכרטיס הגן הוא האזור שבו הגן מופיע ברשימת העירייה. לאיזה גן הכתובת שלכם שייכת, בדקו מול מחלקת הגיל הרך.</li>
   <li>גן הזית: באתר העירייה הוא מופיע באלונים 6 עם הטלפון של גן אלונים ב׳. במפת העירייה ובמאגר משרד החינוך הוא בהזית 4, וכך הוא מוצג. בדקו מול העירייה.</li>
   <li>לגנים סול, שופר וקלרינט העירייה לא פרסמה טלפון. פנו למחלקת הגיל הרך, 04-8780822.</li>
   <li>הגנים דקל ואופרה מופיעים במאגר משרד החינוך ולא ברשימת העירייה. הם מוצגים בלי גיל, והמיקום שלהם משוער.</li>
   <li>{gan_priv} גנים מוכרים שאינם רשמיים מוצגים לפי מאגר משרד החינוך, בלי גיל וטלפון.</li>
   <li>בגני החינוך המיוחד לא מוצג גיל, כי העירייה לא פרסמה אותו.</li>
   <li>במאגר משרד החינוך רשומים עוד שלושה מעונות שלא מופיעים ברשימת המעונות שבפיקוח, ולכן הם לא מוצגים.</li>
   <li>למקלטים אין מידע על נגישות. מקלטים בבתי ספר נפתחים רק בשעת חירום, ולכן הם לא מוצגים.</li>
   <li>לא מצאנו לוח חופשות עירוני לגנים. הלוח המוצג הוא של משרד החינוך.</li>
   <li>לרחובות חיננית, חוגלה ושדרות רבין אין לנו מספרי בתים, ולכן הכתובת בהם ממוקמת באמצע הרחוב.</li>
  </ul>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הרישום לתשפ״ח נעשה באינטרנט בלבד, לילידי 2022 עד 2024. לפי העירייה צריך להירשם מחדש בכל שנה, גם מי שכבר בגן.</li>
   <li>השיבוץ הוא לפי אזור הרישום, ואחריו המרחק מהבית, שנה שנייה באותו גן ואחים. אפשר לערער בתוך 7 ימים מההודעה על השיבוץ.</li>
   <li>הגיל בכרטיס הגן הוא לפי רשימת העירייה לתשפ״ז: טרום חובה לגילי 3 עד 4, וחובה לגיל 5. ההרכב יכול להשתנות משנה לשנה.</li>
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
  <p class="note">עיריית קריית ביאליק: מאתר העירייה, רשימת {gan_m} הגנים לתשפ״ז, טלפונים, מקלטים, מיגוניות, מרכזים קהילתיים ופרטי קשר; מהמפות המקוונות, מיקום הגנים, {play_g} גני שעשועים, {gard_g} גינות כלבים, שכונות, גבול העיר והשלמת מספרי בתים. רשת המתנ״סים: שעות. משרד החינוך: מעונות יום בפיקוח ({dc}, מהם {dc_rec} מוכרים לסבסוד) ומאגר מוסדות החינוך ב־data.gov.il, לזרם, למספר הגן ולגנים שאינם ברשימת העירייה. משרד הבריאות: טיפות חלב. GovMap, המרכז למיפוי ישראל: מספרי בתים ({nums:,} בסך הכול), {play_v} גני שעשועים ו־{gard_v} גינות. OpenStreetMap: מפת הרקע, {play_o} גני שעשועים ו־{gard_o} גינות ופארקים; © תורמי OpenStreetMap, ברישיון ODbL. הנתונים נאספו ב־31.12.2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'קריית ביאליק', 'lat0': 32.8420, 'lon0': 35.0920,
    'src': {'g': 'עיריית קריית ביאליק, מאתר העירייה ומהמפות המקוונות שלה', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'e2': 'משרד החינוך, מאגר מוסדות החינוך', 'v': 'GovMap, המרכז למיפוי ישראל',
            'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'kbkids1', 'theme': 'pp-theme', 'intro': 'kbkids-intro'},
    'code': 'KBK1', 'main': 'r', 'names': {'r': 'קריית ביאליק'}, 'multi': False,
    'zoneKind': {'r': 'אזור'},
    'inCity': 'בקריית ביאליק',
    'introSrc': 'המידע מגיע מעיריית קריית ביאליק, ממשרדי הממשלה, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מחלקת הגיל הרך, אגף החינוך', 'rows': [
            ['טלפון', {'tel': '04-8780822'}],
            ['טלפון נוסף', {'tel': '04-8780807'}],
            ['קבלת קהל', 'א׳ עד ה׳ 08:00-13:00, ד׳ 16:00-18:00'],
            ['כתובת', 'שדרות ירושלים 16'],
            ['רישום לגנים', {'href': REGP, 'label': 'רישום לגני ילדים, באתר העירייה'}],
            ['רשימת הגנים', {'href': KG, 'label': 'רשימת גני הילדים, באתר העירייה'}]]},
        {'t': 'מעונות יום, מדור גיל ינקות', 'rows': [
            ['טלפון', {'tel': '04-8781714'}]]},
        {'t': 'אלרגיות והנגשות בגנים', 'rows': [
            ['טלפון', {'tel': '04-8781718'}],
            ['טלפון נוסף', {'tel': '04-8781719'}]]},
        {'t': 'שירות פסיכולוגי חינוכי', 'rows': [
            ['טלפון', {'tel': '04-8705257'}],
            ['כתובת', 'השקדים 5']]},
        {'t': 'רשת המתנ״סים, חוגים וצהרונים', 'rows': [
            ['טלפון', {'tel': '04-9128341'}],
            ['כתובת', 'דפנה 56'],
            ['אתר', {'href': MATNAS, 'label': 'אתר רשת המתנ״סים'}]]},
        {'t': 'מוקד עירוני', 'rows': [
            ['טלפון', {'tel': '04-8780888'}],
            ['קיצור', {'ltr': '108'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ומאתר רשת המתנ״סים ב־31.12.2026.']},
    'info': INFO, 'slug': 'kiryat-bialik', 'site': 'https://parentsportal.org.il/kiryat-bialik/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'קריית ביאליק').replace('/kiryat-malakhi/', '/kiryat-bialik/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'קריית ביאליק')
rep('/kiryat-malakhi/', '/kiryat-bialik/')
rep('למשל ויצמן 20', 'למשל קרן היסוד 20', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'מלאכי' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'kiryat-malakhi' not in head
os.makedirs('kiryat-bialik', exist_ok=True)
open('kiryat-bialik/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
