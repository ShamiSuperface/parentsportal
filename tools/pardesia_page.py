"""Create pardesia/index.html from the Mazkeret Batya page (shared code, with every patch so far), with Pardesia's
three JSON blocks and fixed strings.
Usage: python3 tools/pardesia_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
import json, re, sys, urllib.parse, os

SRC = 'mazkeret-batya/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
gan_sp = cnt('gan', sp=1)
gan_reg = cnt('gan') - gan_sp
gan_apx = sum(1 for p in D['pts'] if p['c'] == 'gan' and p.get('approx'))
dc_e = cnt('daycare', src='e')
dc_rec = cnt('daycare', rec=1)
dc_approx = sum(1 for p in D['pts'] if p['c'] == 'daycare' and p.get('approx'))
tipa = cnt('tipa')
play_o = cnt('play', src='o')
shel = cnt('shelter')

INFO = f'''
  <p>הפורטל מרכז לתושבי פרדסיה עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים ביישוב.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_reg} גני ילדים: ממלכתיים, ממלכתיים דתיים וגני חובה בבתי הספר תפוז ורימון, ו־{gan_sp} גנים לחינוך מיוחד. לפי אתר המועצה ומאגר מוסדות החינוך של משרד החינוך.</li>
   <li>מעונות יום בפיקוח משרד החינוך ({dc_e}).</li>
   <li>המרכז הקהילתי, הספרייה והמרכז הטיפולי של המועצה.</li>
   <li>תחנות טיפת החלב הקרובות, בכפר יונה, בנתניה ובצורן.</li>
   <li>גינות ציבוריות וגינות כלבים.</li>
   <li>גני שעשועים ({play_o}).</li>
   <li>מקלטים ציבוריים ומיגוניות ({shel}), לפי הרשימה באתר המועצה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>טיפת חלב: ברשימת משרד הבריאות אין תחנה פעילה בפרדסיה, ולכן מוצגות התחנות הקרובות, עד 3.5 ק"מ מגבול היישוב. בירור שיוך ותורים: מוקד משרד הבריאות ‎*5400.</li>
   <li>לפי אתר המועצה, גני הילדים ביישוב הם לטרום טרום חובה ולטרום חובה (גילאי 3 ו־4), וגן חובה פועל בחטיבות הצעירות של בתי הספר תפוז ורימון. המועצה לא מפרסמת גיל לכל גן בנפרד, ולכן בררו מולה את ההרכב בפועל.</li>
   <li>רשימת הגנים באתר המועצה לא מציינת לאיזו שנה היא שייכת. גן דובדבן מופיע בה, אבל לפי פרוטוקול המועצה מ־12.8.2025 הוא נסגר ובמבנה נפתח גן תקשורתי, ולכן מוצג במקומו גן הדר. גן תמר מופיע אצל המועצה ולא במאגר משרד החינוך, וזה מצוין בכרטיס שלו.</li>
   <li>{gan_apx} גנים ממוקמים לפי מספר בית סמוך או לפי הרחוב, וזה מצוין בכרטיס. כמה גנים נמצאים באותו מבנה, ולכן הסימונים שלהם צמודים.</li>
   <li>ברשימת משרד החינוך אין מיקום למעונות, רק כתובת. {'מעון אחד ממוקם' if dc_approx == 1 else str(dc_approx) + ' מעונות ממוקמים'} לפי מספר בית סמוך, וזה מצוין בכרטיס.</li>
   <li>מיקום המיגוניות משוער, לפי התיאור ברשימת המועצה. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני המועצה.</li>
   <li>גני השעשועים והגינות מגיעים מ־OpenStreetMap, ושמות הגינות מאתר המועצה. ייתכן שחסרים מקומות.</li>
   <li>חיפוש הכתובת מבוסס על GovMap. ברחובות בלי מספרי בתים הפורטל מציע את הרחוב.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">המועצה המקומית פרדסיה: רשימת גני הילדים, מסגרות החינוך המיוחד, רשימת המקלטים והמיגוניות, רשימת הגינות ופרטי הקשר, מאתר המועצה. משרד החינוך (מעונות יום בפיקוח: {dc_e}, מהם {dc_rec} מוכר לסבסוד, ומאגר מוסדות החינוך מ־5.10.2026), משרד הבריאות ({tipa} תחנות טיפת חלב), GovMap (מספרי בתים ומיקום גנים ומקלטים) ו־OpenStreetMap (מפת הרקע, גבול היישוב, גינות וגני שעשועים; © תורמי OpenStreetMap, ברישיון ODbL). הנתונים נאספו ב־24 בדצמבר 2026. לא נמצאה מפה של אזורי רישום, ולכן אין אותם בפורטל.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'פרדסיה', 'lat0': 32.3078, 'lon0': 34.9095,
    'src': {'g': 'המועצה המקומית פרדסיה, מאתר המועצה. מיקום: GovMap ומשרד החינוך', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'prdkids1', 'theme': 'pp-theme', 'intro': 'prdkids-intro'},
    'code': 'PRD1', 'main': 'r', 'names': {'r': 'פרדסיה'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בפרדסיה',
    'introSrc': 'המידע מגיע מהמועצה המקומית פרדסיה, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'אגף חינוך ונוער', 'rows': [
            ['טלפון', {'tel': '09-8945551'}],
            ['שלוחה', '2'],
            ['כתובת', 'שלום שבזי 1'],
            ['קבלת קהל במועצה', 'א׳, ב׳, ד׳, ה׳ 08:30-14:00 | ג׳ 08:30-12:00, 16:00-18:30'],
            ['רישום', {'href': 'https://www.pardesia.muni.il/רישום-למוסדות-חינוך-לשנת-הלימודים-תשפ-ב/', 'label': 'רישום למוסדות חינוך, באתר המועצה'}]]},
        {'t': 'המרכז הקהילתי: צהרונים וחוגים', 'rows': [
            ['טלפון', {'tel': '09-9767676'}],
            ['כתובת', 'דרך האחווה 1'],
            ['קבלת קהל', 'א׳-ה׳ 10:00-13:00, 16:00-19:00'],
            ['אתר', {'href': 'https://www.matnaspardesia.org.il/', 'label': 'אתר המרכז הקהילתי'}]]},
        {'t': 'מוקד 108', 'rows': [
            ['מהנייד', {'tel': '09-8946399'}],
            ['מטלפון קווי', '108']]}],
        'notes': ['הפרטים נלקחו מאתר המועצה ומאתר המרכז הקהילתי ב־24.12.2026. המועצה עוד לא פרסמה מועדי רישום לתשפ״ח. לפי משרד החינוך, הרישום הארצי לגני הילדים: 10.1.2027 עד 29.1.2027. הרישום בפרדסיה מקוון, והרישום לצהרונים נפרד, באתר המרכז הקהילתי.']},
    'info': INFO, 'slug': 'pardesia', 'site': 'https://parentsportal.org.il/pardesia/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('מזכרת בתיה', 'פרדסיה').replace('/mazkeret-batya/', '/pardesia/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('מזכרת בתיה', 'פרדסיה')
rep('מפת המושבה', 'מפת היישוב')
rep('/mazkeret-batya/', '/pardesia/')
rep('למשל רוטשילד 10', 'למשל שלום שבזי 10', 1)
assert 'מזכרת' not in head and 'mazkeret' not in head
os.makedirs('pardesia', exist_ok=True)
open('pardesia/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
