"""Create or-yehuda/index.html from the Kiryat Ono page (shared code), with Or Yehuda's three JSON blocks and fixed strings.
Usage: python3 tools/oryehuda_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
import json, re, sys, urllib.parse, os

SRC = 'kiryat-ono/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
out_tipa = sorted({p['oc'] for p in D['pts'] if p['c'] == 'tipa' and p.get('out')})
in_tipa = sum(1 for p in D['pts'] if p['c'] == 'tipa' and not p.get('out'))
gan_sp = cnt('gan', sp=1)
gan_reg = cnt('gan') - gan_sp
dc_e, dc_g = cnt('daycare', src='e'), cnt('daycare', src='g')
dc_rec = cnt('daycare', rec=1)
dc_approx = sum(1 for p in D['pts'] if p['c'] == 'daycare' and p.get('approx'))
gard_g, gard_o = cnt('garden', src='g'), cnt('garden', src='o')
play_o = cnt('play', src='o')
shel = cnt('shelter')
nums = sum(len(v) for v in D['addr'].values())


def heb_list(xs):
    return xs[0] if len(xs) == 1 else ', '.join(xs[:-1]) + ' ו' + xs[-1]


tipa_line = f'טיפות חלב: {in_tipa} תחנות בעיר' + (f', וגם תחנה סמוכה ב{heb_list(out_tipa)}.' if len(out_tipa) == 1 else f', וגם תחנות סמוכות ב{heb_list(out_tipa)}.' if out_tipa else ', לפי משרד הבריאות.')
REG = 'https://www.oryehuda.muni.il/' + urllib.parse.quote('רישום-לגנים-ולכיתות-א') + '/'
NEF = 'https://www.oryehuda.muni.il/' + urllib.parse.quote('הרשמה-למעונות-היום-של-חברת-נפגשים-לשנת-הלימודים-תשפ-ז-2027-2026') + '/'

INFO = f'''
  <p>הפורטל מרכז לתושבי אור יהודה עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>גני ילדים עירוניים, לפי מערכת ה־GIS הפתוחה של העירייה: {gan_reg} גנים רגילים ו־{gan_sp} גני חינוך מיוחד.</li>
   <li>מעונות יום ומשפחתונים: {dc_e} בפיקוח משרד החינוך, ועוד {dc_g} שמופיעים רק במפת העירייה.</li>
   <li>מרכזים קהילתיים, ספריות ומוסדות תרבות.</li>
   <li>{tipa_line}</li>
   <li>גינות ציבוריות ופארקים.</li>
   <li>גני שעשועים.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>בנתוני העירייה אין גיל לגני הילדים, ולכן אין בפורטל סינון לפי גיל. השיבוץ לגן נעשה באגף החינוך לפי הכתובת ושנת הלידה.</li>
   <li>לעירייה אין מפת אזורי רישום פתוחה.</li>
   <li>ברשימת משרד החינוך אין מיקום למעונות, רק כתובת. המיקום במפה נקבע לפי שכבת הכתובות של העירייה. {dc_approx} מעונות ממוקמים לפי מספר בית סמוך, וזה מצוין בכרטיס. כשהכתובת או השם במפת העירייה שונים מרשימת משרד החינוך, שניהם מופיעים בכרטיס.</li>
   <li>{dc_g} המעונות שמופיעים רק במפת העירייה לא נמצאו ברשימת משרד החינוך. ייתכן שהם פרטיים ולא בפיקוח, או שהרשימה של העירייה לא עודכנה. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>לא מצאנו מקור פתוח למקלטים הציבוריים בעיר. במפה מופיעים רק מקלטים שסומנו ב־OpenStreetMap ({shel}). בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
   <li>במערכת ה־GIS של העירייה אין גני שעשועים. {play_o} גני השעשועים במפה מגיעים מ־OpenStreetMap, וייתכן שחסרים רבים.</li>
   <li>גינות שהעירייה מסמנת "בתכנון", בעיקר בשכונות החדשות, לא נכללו.</li>
   <li>תורים לטיפת חלב: מוקד משרד הבריאות ‎*5400.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">מערכת ה־GIS הפתוחה של עיריית אור יהודה (ArcGIS Online): גני ילדים, מעונות יום ({dc_g} מהם רק שם), גינות ציבוריות ({gard_g}), שכונות, גבול העיר, רחובות וכתובות ({nums} מספרי בתים). אתר העירייה: פרטי קשר ומועדי רישום. משרד החינוך (מעונות יום בפיקוח: {dc_e}, מהם {dc_rec} מוכרים לסבסוד), משרד הבריאות (טיפות חלב) ו־OpenStreetMap (מפת הרקע, {gard_o} גינות נוספות, גני שעשועים, מרכזים קהילתיים ומקלטים; © תורמי OpenStreetMap, ברישיון ODbL). הנתונים נאספו ב־18 בדצמבר 2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'אור יהודה', 'lat0': 32.0295, 'lon0': 34.8605,
    'src': {'g': 'עיריית אור יהודה, מה־GIS העירוני', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'oykids1', 'theme': 'pp-theme', 'intro': 'oykids-intro'},
    'code': 'ORY1', 'main': 'r', 'names': {'r': 'אור יהודה'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'באור יהודה',
    'introSrc': 'המידע מגיע מעיריית אור יהודה, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'רישום לגני ילדים, אגף החינוך, עיריית אור יהודה', 'rows': [
            ['טלפון', {'tel': '073-3388295'}],
            ['טלפון נוסף', {'tel': '073-3388303'}],
            ['רישום לתשפ״ח', '10.1.2027 עד 31.1.2027, מקוון בלבד באתר העירייה'],
            ['מידע', {'href': REG, 'label': 'רישום לגנים ולבתי הספר, באתר העירייה'}]]},
        {'t': 'מעונות היום של "נפגשים"', 'rows': [
            ['מעונות', 'ללי (לשם 8), סביונים (תרשיש 18), ענבל (ניצן 18), רבין (ניצן 2)'],
            ['רישום', 'מקוון באתר משרד העבודה, לילדים שנולדו מ־1.1.2024. הרישום לתשפ״ז היה 15.2-8.3.2026'],
            ['מידע', {'href': NEF, 'label': 'הודעת העירייה על הרישום'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ב־18.12.2026. לפי אתר העירייה, הרישום לגני הילדים לשנת תשפ״ח מתקיים בין 10.1.2027 ל־31.1.2027, באופן מקוון בלבד, לכל ילד בנפרד.']},
    'info': INFO, 'slug': 'or-yehuda', 'site': 'https://parentsportal.org.il/or-yehuda/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית אונו', 'אור יהודה').replace('/kiryat-ono/', '/or-yehuda/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('גני ילדים ומעונות יום, עם אזור הרישום שלכם', 'גני ילדים ומעונות יום, ומה הכי קרוב לבית', 1)
rep('מקלטים ציבוריים ומרחק הליכה לכל מקום', 'מרכזים קהילתיים ומרחק הליכה לכל מקום', 1)
rep('גני שעשועים, גינות ומקלטים בקריית אונו', 'גני שעשועים וגינות באור יהודה')
head = head.replace('בקריית אונו', 'באור יהודה')
rep('מפת העיר עם גני ילדים, מעונות יום, טיפות חלב, גני שעשועים, גינות ומקלטים', 'מפת העיר עם גני ילדים, מעונות יום, טיפות חלב, גני שעשועים וגינות', 2)
rep('קריית אונו', 'אור יהודה')
rep('/kiryat-ono/', '/or-yehuda/')
rep('למשל הזמיר 12', 'למשל ארבל 3', 1)
assert 'קריית אונו' not in head and 'kiryat-ono' not in head, [m.start() for m in re.finditer('kiryat-ono|קריית אונו', head)]
os.makedirs('or-yehuda', exist_ok=True)
open('or-yehuda/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
