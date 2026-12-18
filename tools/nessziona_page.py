"""Create ness-ziona/index.html from the Rosh HaAyin page (shared code), with Ness Ziona's three JSON blocks and fixed strings.
Usage: python3 tools/nessziona_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
import json, re, sys, urllib.parse, os

SRC = 'rosh-haayin/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
out_tipa = sorted({p['oc'] for p in D['pts'] if p['c'] == 'tipa' and p.get('out')})
in_tipa = sum(1 for p in D['pts'] if p['c'] == 'tipa' and not p.get('out'))
gan_sp = cnt('gan', sp=1)
gan_reg = cnt('gan') - gan_sp
gan_ph = sum(1 for p in D['pts'] if p['c'] == 'gan' and p.get('ph'))
dc_e = cnt('daycare', src='e')
dc_rec = cnt('daycare', rec=1)
dc_approx = sum(1 for p in D['pts'] if p['c'] == 'daycare' and p.get('approx'))
play_g, play_o = cnt('play', src='g'), cnt('play', src='o')
shel = cnt('shelter')


def heb_list(xs):
    return xs[0] if len(xs) == 1 else ', '.join(xs[:-1]) + ' ו' + xs[-1]


tipa_line = 'טיפות חלב: ' + ('תחנה אחת בעיר' if in_tipa == 1 else f'{in_tipa} תחנות בעיר') + (f', וגם תחנה סמוכה ב{heb_list(out_tipa)}.' if len(out_tipa) == 1 else f', וגם תחנות סמוכות ב{heb_list(out_tipa)}.' if out_tipa else ', לפי משרד הבריאות.')
shel_g, shel_o = cnt('shelter', src='g'), cnt('shelter', src='o')
gard_o = cnt('garden', src='o')
nums = sum(len(v) for v in D['addr'].values())
REG = 'https://www.nzc.org.il/1442/'
KG = 'https://www.nzc.org.il/' + urllib.parse.quote('גני-ילדים-כתובות-וצוותי-חינוך-תשפ-ה') + '/'
EDUREG = 'https://www.edu-reg.co.il/login?cid=7009763&sys=0&sub=1'

INFO = f"""
  <p>הפורטל מרכז לתושבי נס ציונה עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>גני ילדים עירוניים לשנת תשפ״ז, לפי רשימת הגנים באתר העירייה: {gan_reg} גנים רגילים ו־{gan_sp} גני חינוך מיוחד, עם הגילאים וטלפון הגן.</li>
   <li>מעונות יום ומשפחתונים בפיקוח משרד החינוך.</li>
   <li>מרכזים קהילתיים, ספרייה ומוסדות תרבות.</li>
   <li>{tipa_line}</li>
   <li>גינות ציבוריות ופארקים.</li>
   <li>גני שעשועים.</li>
   <li>מקלטים ציבוריים ({shel_g}), לפי מערכת ה־GIS הפתוחה של העירייה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>רוב הגנים בעיר דו־גיליים (3-4 או 4-5). הגילאים בפורטל הם של שנת תשפ״ז, לפי רשימת העירייה, וההרכב בשנה הבאה נקבע בשיבוץ. השיבוץ נעשה במחלקת הרישום לפי הכתובת ושנת הלידה.</li>
   <li>מיקום הגנים לפי מפת מבני הגנים ב־GIS של העירייה. כמה גנים נמצאים באותו מתחם, ולכן הסימונים שלהם צמודים.</li>
   <li>ברשימת הגנים של העירייה הטלפונים בלי קידומת. הוספנו את הקידומת 08, הקידומת של העיר.</li>
   <li>לעירייה אין מפת אזורי רישום פתוחה.</li>
   <li>ברשימת משרד החינוך אין מיקום למעונות, רק כתובת. המיקום במפה נקבע לפי שכבת הכתובות של העירייה. {dc_approx} מעונות ממוקמים לפי מספר בית סמוך, וזה מצוין בכרטיס. "בתהליך רישוי" פירושו שהמעון עדיין לא קיבל רישיון בתוקף. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>המקלטים לפי רשימת המקלטים הציבוריים של העירייה ({shel_g}), ועוד {shel_o} מ־OpenStreetMap. רוב הבניינים בעיר עם ממ״ד או מקלט פרטי, שלא מופיעים כאן. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
   <li>במערכת ה־GIS של העירייה אין גינות וגני שעשועים. הגינות וגני השעשועים ({play_o}) מגיעים מ־OpenStreetMap, וייתכן שחסרים מקומות.</li>
   <li>תורים לטיפת חלב: מוקד משרד הבריאות ‎*5400.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">אתר עיריית נס ציונה: רשימת גני הילדים לתשפ״ז, פרטי קשר ומועדי רישום. מערכת ה־GIS הפתוחה של העירייה (ArcGIS Online): מיקום מבני הגנים, מקלטים ציבוריים, גבול העיר וכתובות ({nums} מספרי בתים). משרד החינוך (מעונות יום בפיקוח: {dc_e}, מהם {dc_rec} מוכרים לסבסוד), משרד הבריאות (טיפות חלב) ו־OpenStreetMap (מפת הרקע, שמות השכונות, {gard_o} גינות, גני שעשועים, מרכזים קהילתיים ו־{shel_o} מקלטים; © תורמי OpenStreetMap, ברישיון ODbL). הנתונים נאספו ב־18 בדצמבר 2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>"""

CITY = {
    'full': 'נס ציונה', 'lat0': 31.9295, 'lon0': 34.8015,
    'src': {'g': 'עיריית נס ציונה, מאתר העירייה וה־GIS העירוני', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'nzkids1', 'theme': 'pp-theme', 'intro': 'nzkids-intro'},
    'code': 'NSZ1', 'main': 'r', 'names': {'r': 'נס ציונה'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בנס ציונה',
    'introSrc': 'המידע מגיע מעיריית נס ציונה, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'רישום לגני ילדים, אגף החינוך, עיריית נס ציונה', 'rows': [
            ['מחלקת רישום', {'tel': '08-9306001'}],
            ['רישום לתשפ״ח', '10.1.2027 עד 31.1.2027, מקוון באתר הרישום של העירייה'],
            ['רישום מקוון', {'href': EDUREG, 'label': 'מערכת הרישום לגני הילדים'}],
            ['מידע', {'href': REG, 'label': 'רישום לגני ילדים לשנת תשפ״ח, באתר העירייה'}]]},
        {'t': 'מחלקת גני ילדים', 'rows': [
            ['טלפון', {'tel': '08-9306004'}],
            ['חינוך מיוחד וזכאות', {'tel': '08-9306020'}],
            ['רשימת הגנים', {'href': KG, 'label': 'גני ילדים וכתובות, באתר העירייה'}]]},
        {'t': 'המוקד העירוני', 'rows': [
            ['טלפון', {'tel': '106'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ומחוברת הרישום לתשפ״ז, ב־18.12.2026. לפי אתר העירייה, הרישום לגני הילדים העירוניים לשנת תשפ״ח מתקיים בין 10.1.2027 ל־31.1.2027, באופן מקוון.']},
    'info': INFO, 'slug': 'ness-ziona', 'site': 'https://parentsportal.org.il/ness-ziona/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('ראש העין', 'נס ציונה').replace('/rosh-haayin/', '/ness-ziona/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('בראש העין', 'בנס ציונה')
rep('ראש העין', 'נס ציונה')
rep('/rosh-haayin/', '/ness-ziona/')
rep('למשל שבזי 10', 'למשל הבנים 39', 1)
assert 'ראש העין' not in head and 'rosh-haayin' not in head, [m.start() for m in re.finditer('rosh-haayin|ראש העין', head)]
os.makedirs('ness-ziona', exist_ok=True)
open('ness-ziona/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
