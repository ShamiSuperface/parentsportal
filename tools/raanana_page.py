"""Create raanana/index.html from the Kiryat Ono page (shared code), with Ra'anana's three JSON blocks and fixed strings.
Usage: python3 tools/raanana_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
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
REG = 'https://www.raanana.muni.il/education/registration/kindergarten-registration/'
out_tipa = cnt('tipa') - in_tipa
aft = sum(1 for p in D['pts'] if p['c'] == 'gan' and p.get('aft'))
dog = sum(1 for p in D['pts'] if p['c'] == 'garden' and p['n'].startswith('גינת כלבים'))
migun = sum(1 for p in D['pts'] if p['c'] == 'shelter' and p['n'].startswith('מיגונית'))
nolo = sum(1 for p in D['pts'] if p['c'] == 'daycare' and p.get('noLoc'))

INFO = f"""
  <p>הפורטל מרכז לתושבי רעננה עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>גני ילדים עירוניים, לפי מערכת ה־GIS של העירייה: {gan_reg} גנים רגילים ו־{gan_sp} גני חינוך מיוחד ותקשורת.</li>
   <li>מעונות יום ומשפחתונים: {dc_e} בפיקוח משרד החינוך, ועוד {dc_g} שמופיעים רק במפת העירייה.</li>
   <li>מרכזים קהילתיים, ספריות ומוסדות תרבות.</li>
   <li>טיפות חלב: {in_tipa} תחנות בעיר, ועוד {out_tipa} תחנות סמוכות בהוד השרון, בהרצליה ובכפר סבא, לפי משרד הבריאות.</li>
   <li>גני שעשועים, גינות ציבוריות, פארקים, גינות כלבים ({dog}) וגינות קהילתיות.</li>
   <li>מקלטים ציבוריים ומיגוניות ({migun}), לפי העירייה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הגיל של כל גן נקבע לפי טווח הגילים שבנתוני העירייה. ל־{gan_noage} גנים אין גיל בנתונים, והם מופיעים בלי גיל. השיבוץ לגן נעשה באגף החינוך לפי הכתובת ושנת הלידה.</li>
   <li>ב־{aft} גנים מצוין בנתוני העירייה יום לימודים ארוך (יול"א) עד 16:30, וזה מופיע בכרטיס הגן.</li>
   <li>לעירייה אין מפת אזורי רישום פתוחה לגני הילדים.</li>
   <li>ברשימת משרד החינוך אין מיקום למעונות, רק כתובת. המיקום במפה נקבע לפי מפת המעונות של העירייה ולפי מספרי הבתים. {dc_approx} מעונות ממוקמים לפי מספר בית סמוך או לפי הרחוב, ול־{nolo} אין מיקום במפה, וזה מצוין בכרטיס. כשהכתובת או השם במפת העירייה שונים מרשימת משרד החינוך, שניהם מופיעים בכרטיס.</li>
   <li>{dc_g} המעונות שמופיעים רק במפת העירייה לא נמצאו ברשימת משרד החינוך. ייתכן שמדובר בסניף נוסף של מעון שכן ברשימה. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>במערכת ה־GIS של העירייה אין גני שעשועים, והם מוצגים לפי OpenStreetMap בלבד. ייתכן שחסרים גנים.</li>
   <li>חלק ממספרי הבתים חסרים באינדקס הכתובות. כשמספר הבית לא נמצא, הפורטל בוחר את המספר הקרוב ביותר באותו צד של הרחוב.</li>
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
  <p class="note">מערכת ה־GIS של עיריית רעננה (gis-net): גני ילדים, גנים פרטיים לגילאי לידה עד 3 ({dc_g} מהם רק שם), גינות ציבוריות, פארקים, גינות כלבים וגינות קהילתיות ({gard_g}), מרכזים קהילתיים, ספריות ומבני ציבור ({comm_g}), מקלטים ומיגוניות ({shel}), שכונות ומספרי בתים ({nums} בסך הכול, עם השלמות מ־OpenStreetMap). משרד החינוך (מעונות יום בפיקוח: {dc_e}, מהם {dc_rec} מוכרים לסבסוד), משרד הבריאות (טיפות חלב) ו־OpenStreetMap (גבול העיר ומפת הרקע, {play_o} גני שעשועים, {gard_o} גינות ו־{comm_o} מרכזים קהילתיים נוספים; © תורמי OpenStreetMap, ברישיון ODbL). נתוני העירייה נאספו ב־19 בדצמבר 2026, ושאר הנתונים ב־24 בדצמבר 2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>"""

CITY = {
    'full': 'רעננה', 'lat0': 32.1895, 'lon0': 34.864,
    'src': {'g': 'עיריית רעננה, מה־GIS העירוני', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'rnkids1', 'theme': 'pp-theme', 'intro': 'rnkids-intro'},
    'code': 'RAN1', 'main': 'r', 'names': {'r': 'רעננה'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'ברעננה',
    'introSrc': 'המידע מגיע מעיריית רעננה, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'רישום לגני ילדים, אגף החינוך, עיריית רעננה', 'rows': [
            ['מוקד עירוני', {'tel': '107'}],
            ['רישום לשנת הלימודים תשפ״ח', 'נפתח ביום ראשון, 10 בינואר 2027'],
            ['רישום', 'מקוון, דרך מערכת הרישום שבאתר העירייה'],
            ['מידע', {'href': REG, 'label': 'רישום לגני ילדים, באתר העירייה'}]]}],
        'notes': ['מועד פתיחת הרישום נלקח מאתר העירייה (נבדק 24.12.2026). טלפון ישיר של מחלקת גני הילדים לא נמצא באתר, ולכן מוצג המוקד העירוני.']},
    'info': INFO, 'slug': 'raanana', 'site': 'https://parentsportal.org.il/raanana/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית אונו', 'רעננה').replace('/kiryat-ono/', '/raanana/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('גני ילדים ומעונות יום, עם אזור הרישום שלכם', 'גני ילדים ומעונות יום, ומה הכי קרוב לבית', 1)
rep('בקריית אונו', 'ברעננה')
rep('קריית אונו', 'רעננה')
rep('/kiryat-ono/', '/raanana/')
rep('למשל הזמיר 12', 'למשל אחוזה 100', 1)
assert 'קריית אונו' not in head and 'kiryat-ono' not in head, [m.start() for m in re.finditer('kiryat-ono|קריית אונו', head)]
os.makedirs('raanana', exist_ok=True)
open('raanana/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
