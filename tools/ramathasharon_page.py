"""Create ramat-hasharon/index.html from the Kiryat Ono page (shared code), with Ramat HaSharon's three JSON blocks and fixed strings.
Usage: python3 tools/ramathasharon_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
import json, re, sys, urllib.parse, os

SRC = 'kiryat-ono/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
in_tipa = sum(1 for p in D['pts'] if p['c'] == 'tipa' and not p.get('out'))
gan_sp = cnt('gan', sp=1)
gan_reg = cnt('gan') - gan_sp
gan_noage = sum(1 for p in D['pts'] if p['c'] == 'gan' and not p.get('age'))
dc_e, dc_g = cnt('daycare', src='e'), cnt('daycare', src='g')
dc_rec = cnt('daycare', rec=1)
dc_approx = sum(1 for p in D['pts'] if p['c'] == 'daycare' and p.get('approx'))
gard_g, gard_o = cnt('garden', src='g'), cnt('garden', src='o')
play_g, play_o = cnt('play', src='g'), cnt('play', src='o')
comm_g, comm_o = cnt('comm', src='g'), cnt('comm', src='o')
shel = cnt('shelter')
nums = sum(len(v) for v in D['addr'].values())
MUNI = 'https://ramat-hasharon.muni.il/'
REG = MUNI + '?p=135543'
GANS = MUNI + 'wp-content/uploads/2026/08/%D7%99%D7%A2%D7%95%D7%93-%D7%92%D7%A0%D7%99%D7%9D-%D7%AA%D7%A9%D7%A4%D7%96.pdf'
out_tipa = cnt('tipa') - in_tipa
gan_approx = sum(1 for p in D['pts'] if p['c'] == 'gan' and (p.get('approx') or p.get('noLoc')))
gan_dati = cnt('gan', meg='ממלכתי דתי')
gan_only = sum(1 for p in D['pts'] if p['c'] == 'gan' and 'ולא ברשימת הגנים' in p['meg'])
gan_noph = sum(1 for p in D['pts'] if p['c'] == 'gan' and not p.get('ph'))
gan_reg, gan_sp = (sum(1 for p in D['pts'] if p['c'] == 'gan' and 'ולא ברשימת הגנים' not in p['meg'] and bool(p.get('sp')) == b) for b in (False, True))
zones = len(D['zones'])
play_approx = sum(1 for p in D['pts'] if p['c'] == 'play' and p.get('approx'))
shel_p = sum(1 for p in D['pts'] if p['c'] == 'shelter' and p['n'].startswith('מבנה מיגון'))
shel_m = shel - shel_p
dog = sum(1 for p in D['pts'] if p['c'] == 'garden' and p['n'].startswith('גינת כלבים'))
shel_g, shel_o = cnt('shelter', src='g'), cnt('shelter', src='o')

INFO = f"""
  <p>הפורטל מרכז לתושבי רמת השרון עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>גני ילדים עירוניים, לפי רשימת הגנים של העירייה לתשפ״ז: {gan_reg} גנים רגילים (מהם {gan_dati} ממלכתיים דתיים) ו־{gan_sp} גני חינוך מיוחד.</li>
   <li>מעונות יום בפיקוח משרד החינוך: {dc_e}.</li>
   <li>טיפות חלב: {in_tipa} תחנות בעיר, ועוד {out_tipa} תחנות סמוכות בתל אביב, לפי משרד הבריאות.</li>
   <li>גני שעשועים: {play_g} מרשימת מתקני המשחק של העירייה, ועוד {play_o} מ־OpenStreetMap.</li>
   <li>גינות ציבוריות, פארקים וגינות כלבים ({dog}).</li>
   <li>מרכזים קהילתיים, ספריות ומוסדות תרבות: {comm_g}.</li>
   <li>מקלטים ציבוריים ומבני מיגון: {shel}.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הגיל של כל גן נקבע לפי ייעוד הגן ברשימת העירייה לתשפ״ז: טרום טרום חובה (3), טרום חובה (4) וחובה (5). הייעוד יכול להשתנות משנה לשנה. לגני החינוך המיוחד אין גיל ברשימה.</li>
   <li>{gan_only} גנים ומסגרות מופיעים במפת העירייה ולא ברשימת הגנים לתשפ״ז (למשל גנים חרדיים). זה מצוין בכרטיס, וכדאי לברר בעירייה שהם פעילים.</li>
   <li>הטלפון ואורך יום הלימודים של כל גן מגיעים ממפת העירייה. ל־{gan_noph} גנים אין במפה מספר ישיר, ולכן אין טלפון בכרטיס. לשאלות פונים למחלקת קדם יסודי וגיל הרך.</li>
   <li>אזורי הרישום לגנים ({zones}) לפי מפת העירייה. כשמזינים כתובת, המפה מסמנת את אזור הרישום שלה. בכרטיס הגן מופיע האזור שבו הגן נמצא. במפה לא כתוב לאיזו שנה היא מעודכנת, ולכן בודקים את האזור מול העירייה לפני הרישום.</li>
   <li>ברשימת משרד החינוך אין מיקום למעונות, רק כתובת. המיקום נקבע לפי מספרי הבתים של GovMap. {dc_approx} מעונות ממוקמים לפי מספר בית סמוך או לפי הרחוב, רובם בכפר הירוק, וזה מצוין בכרטיס.</li>
   <li>המיקום של גני השעשועים נקבע לפי הכתובת ברשימת העירייה ולפי מפת הגינות. {play_approx} מהם ממוקמים לפי הרחוב, וזה מצוין בכרטיס.</li>
   <li>המקלטים לפי מפת העירייה מ־14.6.2026: {shel_m} מקלטים ציבוריים ו־{shel_p} מבני מיגון יבילים. חלק מהמקלטים נמצאים בבתי ספר או משמשים את העירייה ביום־יום. לשלושה שבשימוש דיירים נוספה הערה בכרטיס. במפה אין מידע על נגישות.</li>
   <li>לפני רישום למעון בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
   <li>תורים לטיפת חלב: מוקד משרד הבריאות ‎*5400.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">עיריית רמת השרון: רשימת ייעוד הגנים לתשפ״ז, רשימת מתקני המשחק, רשימת הספריות, פרטי קשר ומועדי רישום מאתר העירייה. ממפת ה־GIS של העירייה: מיקום וטלפון של הגנים, אזורי רישום, גינות ציבוריות, גינות קהילתיות וגינות כלבים ({gard_g}), מרכזים קהילתיים, ספריות ומוסדות תרבות ({comm_g}) ומקלטים ({shel}). משרד החינוך (מעונות יום בפיקוח: {dc_e}, מהם {dc_rec} מוכרים לסבסוד), משרד הבריאות (טיפות חלב), GovMap (מספרי בתים) ו־OpenStreetMap (גבול העיר ומפת הרקע, {play_o} גני שעשועים ו־{gard_o} גינות נוספות; © תורמי OpenStreetMap, ברישיון ODbL). הנתונים נאספו ב־24 בדצמבר 2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>"""

CITY = {
    'full': 'רמת השרון', 'lat0': 32.1395, 'lon0': 34.8405,
    'src': {'g': 'עיריית רמת השרון', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'rshkids1', 'theme': 'pp-theme', 'intro': 'rshkids-intro'},
    'code': 'RSH1', 'main': 'r', 'names': {'r': 'רמת השרון'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'ברמת השרון',
    'introSrc': 'המידע מגיע מעיריית רמת השרון, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'רישום לגני ילדים, מחלקת קדם יסודי וגיל הרך', 'rows': [
            ['טלפון', {'tel': '03-7602444'}],
            ['מענה טלפוני', 'ימים א׳ עד ה׳, 8:30 עד 12:30'],
            ['קבלת קהל', 'יום ג׳, 16:00 עד 18:00, או בבוקר בתיאום מראש. יעל מן 1'],
            ['WhatsApp של מינהל החינוך', {'tel': '052-2385714'}],
            ['רישום לשנת הלימודים תשפ״ח', '10 בינואר 2027 בשעה 14:00 עד 30 בינואר 2027 בחצות'],
            ['מידע', {'href': REG, 'label': 'הודעת הרישום באתר העירייה'}],
            ['רשימת הגנים', {'href': GANS, 'label': 'ייעוד הגנים לתשפ״ז, באתר העירייה'}]]},
        {'t': 'מדור גילאי לידה עד שלוש', 'rows': [['טלפון', {'tel': '03-7602158'}]]},
        {'t': 'מוקד עירוני', 'rows': [['טלפון', {'tel': '106'}]]}],
        'notes': ['מועדי הרישום ופרטי הקשר נלקחו מאתר העירייה (נבדק 24.12.2026). יש להירשם מחדש בכל שנה, גם לילדים שכבר נמצאים בגן עירוני.']},
    'info': INFO, 'slug': 'ramat-hasharon', 'site': 'https://parentsportal.org.il/ramat-hasharon/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית אונו', 'רמת השרון').replace('/kiryat-ono/', '/ramat-hasharon/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('בקריית אונו', 'ברמת השרון')
rep('קריית אונו', 'רמת השרון')
rep('/kiryat-ono/', '/ramat-hasharon/')
rep('למשל הזמיר 12', 'למשל סוקולוב 50', 1)
assert 'קריית אונו' not in head and 'kiryat-ono' not in head, [m.start() for m in re.finditer('kiryat-ono|קריית אונו', head)]
os.makedirs('ramat-hasharon', exist_ok=True)
open('ramat-hasharon/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
