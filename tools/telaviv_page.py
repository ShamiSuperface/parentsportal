"""Create tel-aviv/index.html from the Kiryat Ono page (shared code), with Tel Aviv-Yafo's three JSON blocks and fixed strings.
Usage: python3 tools/telaviv_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
import json, re, sys, urllib.parse, os

SRC = 'kiryat-ono/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
in_tipa = sum(1 for p in D['pts'] if p['c'] == 'tipa' and not p.get('out'))
out_tipa = cnt('tipa', out=1)
gan_sp = cnt('gan', sp=1)
gan_reg = cnt('gan') - gan_sp
gan_zn = sum(1 for p in D['pts'] if p['c'] == 'gan' and p.get('zn'))
dc_e, dc_g = cnt('daycare', src='e'), cnt('daycare', src='g')
dc_rec = cnt('daycare', rec=1)
dc_approx = sum(1 for p in D['pts'] if p['c'] == 'daycare' and p.get('approx'))
dc_no = sum(1 for p in D['pts'] if p['c'] == 'daycare' and p.get('noLoc'))
gard_g, gard_o = cnt('garden', src='g'), cnt('garden', src='o')
play_g, play_o = cnt('play', src='g'), cnt('play', src='o')
comm = cnt('comm')
rooms = sum(1 for p in D['pts'] if p['c'] == 'comm' and p.get('chug'))
shel = cnt('shelter')
nums = sum(len(v) for v in D['addr'].values())
REG = 'https://www.tel-aviv.gov.il/Residents/Education/Pages/KRegistration.aspx'
LIST = 'https://www.tel-aviv.gov.il/Residents/Education/Pages/KindergartenList.aspx'

INFO = f'''
  <p>הפורטל מרכז לתושבי תל אביב-יפו עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>כיתות גן עירוניות לשנת תשפ״ז: {gan_reg} רגילות ו־{gan_sp} של חינוך מיוחד, עם גיל, זרם ומפעיל הצהרון.</li>
   <li>אזור הרישום לפי הכתובת שלכם: ממלכתי, ממלכתי־דתי וממלכתי ערבי.</li>
   <li>מעונות יום ומשפחתונים: {dc_e} בפיקוח משרד החינוך, ועוד {dc_g} שמופיעים רק בנתוני העירייה.</li>
   <li>מרכזים קהילתיים, ספריות, מרכזי הורים וילדים ו־{rooms} משחקיות, עם גיל, ימי פעילות ומחיר כניסה.</li>
   <li>טיפות חלב: {in_tipa} תחנות בעיר, ועוד {out_tipa} תחנות בערים שכנות במרחק של עד 1.2 ק״מ מגבול העיר, מסומנות "מחוץ לעיר".</li>
   <li>גני שעשועים, עם ציון מתקנים לפעוטות. גינות, חורשות ופארקים, כולל גינות כלבים וגינות קהילתיות.</li>
   <li>מקלטים ציבוריים, מיגוניות וחניונים שמשמשים מחסה, עם הוראות הגעה כשהעירייה פרסמה אותן.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>משנת תשפ״ו אזורי הרישום לגנים הם אזורי הרישום של בתי הספר היסודיים, ובוחרים מבין הגנים שמזינים את בית הספר שלכם. יש כתובות שמשויכות לשני בתי ספר, והן מסומנות "אזור רישום משותף". השיוך הקובע הוא של העירייה.</li>
   <li>ב־{gan_zn} כיתות גן אזור הרישום בכרטיס נלקח מ<a href="{LIST}" rel="noopener noreferrer">רשימת הגנים של העירייה</a>. בשאר הכיתות הוא לפי המיקום במפה.</li>
   <li>כל כיתת גן מופיעה בנפרד, ולכן באשכול גנים יש כמה סימונים באותה כתובת. לפי העירייה, מיקום הגנים והרכב הגילים עשויים להשתנות לפי נתוני הרישום.</li>
   <li>ברשימת משרד החינוך אין מיקום למעונות, רק כתובת. המיקום במפה נקבע לפי נתוני העירייה ומספרי הבתים. {dc_approx} מעונות ממוקמים בערך, ול־{dc_no} לא נמצא מיקום. זה מצוין בכרטיס.</li>
   <li>משפחתונים שמופיעים רק בנתוני העירייה רשומים שם בשם המטפלת, ולכן הם מוצגים לפי הרחוב בלבד.</li>
   <li>מתקני משחק בחצרות של בתי ספר לא מוצגים, כי לא ידוע מתי הן פתוחות לציבור. גם פסי ירק, חורשות זמניות וגינות קטנות מ־150 מ״ר לא מוצגים.</li>
   <li>חניונים שמשמשים מחסה פתוחים לפעמים רק בחלק מהשעות. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
  </ul>
  <h3>לוח החופשות</h3>
  <p>בעיר יש גנים ומעונות של החברה היהודית ושל החברה הערבית, והחופשות בהם שונות. לכן ב"מתי נרשמים ומתי יש חופש?" יש שני לוחות, לפי משרד החינוך. כדאי לוודא את הימים מול הגן או המעון.</p>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">מערכת ה־GIS של עיריית תל אביב-יפו (gisn.tel-aviv.gov.il): גני ילדים, מעונות מוכרים ({dc_g} מהם רק שם), אזורי הרישום, גני שעשועים ({play_g}), גינות, חורשות ופארקים ({gard_g}), מוסדות קהילה, ספריות ומשחקיות ({comm}), מקלטים ומחסות ({shel}), שכונות, גבול העיר וכתובות ({nums} מספרי בתים). אתר העירייה: רשימת הגנים והצהרונים לתשפ״ז ופרטי הקשר. משרד החינוך (מעונות יום בפיקוח: {dc_e}. בסך הכול {dc_rec} מעונות מסומנים כמוכרים לסבסוד, לפי המשרד או העירייה), משרד הבריאות (טיפות חלב) ו־OpenStreetMap (מפת הרקע, {gard_o} גינות ו־{play_o} גני שעשועים נוספים; © תורמי OpenStreetMap, ברישיון ODbL). הנתונים נאספו ב־24 וב־25 בדצמבר 2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'תל אביב-יפו', 'lat0': 32.08, 'lon0': 34.79,
    'src': {'g': 'עיריית תל אביב-יפו, מה־GIS העירוני', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'tlvkids1', 'theme': 'pp-theme', 'intro': 'tlvkids-intro'},
    'code': 'TLV1', 'main': 'r', 'names': {'r': 'תל אביב-יפו'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום', 'd': 'אזור רישום, ממלכתי־דתי', 'a': 'אזור רישום, ממלכתי ערבי'},
    'zoneLabel': {'r': 'ממלכתי', 'd': 'ממלכתי־דתי', 'a': 'ממלכתי ערבי'},
    'inCity': 'בתל אביב-יפו',
    'introSrc': 'המידע מגיע מעיריית תל אביב-יפו, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מרכז שירות חינוך, עיריית תל אביב-יפו', 'rows': [
            ['טלפון', {'tel': '03-7244700'}],
            ['מענה טלפוני וקבלת קהל', 'א׳-ה׳ 08:00-15:00'],
            ['כתובת', 'אבן גבירול 69, בניין העירייה, קומת הכניסה'],
            ['רישום ושיבוץ לגנים', {'href': REG, 'label': 'עמוד הרישום, באתר העירייה'}],
            ['גנים וצהרונים בתשפ״ז', {'href': LIST, 'label': 'רשימת הגנים, באתר העירייה'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ב־25.12.2026. מועדי הרישום של העירייה לתשפ״ח עוד לא פורסמו שם, ולכן מוצג המועד הארצי. הרישום לתשפ״ז היה בין 19 בינואר ל־9 בפברואר 2026.']},
    'info': INFO, 'slug': 'tel-aviv', 'site': 'https://parentsportal.org.il/tel-aviv/'}


def block(s, bid, content):
    pat = re.compile(r'(<script id="%s" type="application/json">)(.*?)(</script>)' % bid, re.S)
    assert len(pat.findall(s)) == 1, bid
    return pat.sub(lambda m: m.group(1) + content.replace('</', '<\\/') + m.group(3), s)


s = block(s, 'data', data)
s = block(s, 'walk', walk)
s = block(s, 'city', json.dumps(CITY, ensure_ascii=False))

cut = s.index('<script id="data"')
head, rest = s[:cut], s[cut:]
fab = re.search(r'id="shareFab" class="fab" href="([^"]+)"', head).group(1)
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית אונו', 'תל אביב-יפו').replace('/kiryat-ono/', '/tel-aviv/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('בקריית אונו', 'בתל אביב-יפו')
rep('קריית אונו', 'תל אביב-יפו')
rep('/kiryat-ono/', '/tel-aviv/')
rep('למשל הזמיר 12', 'למשל דיזנגוף 100', 1)
assert 'קריית אונו' not in head and 'kiryat-ono' not in head, [m.start() for m in re.finditer('kiryat-ono|קריית אונו', head)]
os.makedirs('tel-aviv', exist_ok=True)
open('tel-aviv/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
