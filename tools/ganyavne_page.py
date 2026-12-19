"""Create gan-yavne/index.html from the Rosh HaAyin page (shared code), with Gan Yavne's three JSON blocks and fixed strings.
Usage: python3 tools/ganyavne_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
import json, re, sys, urllib.parse, os

SRC = 'rosh-haayin/index.html'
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
tipa_out = cnt('tipa', out=1)
play_o = cnt('play', src='o')
shel = cnt('shelter')
shel_m = sum(1 for p in D['pts'] if p['c'] == 'shelter' and p['t'].startswith('מקלט'))
shel_bad = sum(1 for p in D['pts'] if p['c'] == 'shelter' and 'לא כשיר' in p['t'])
gar = cnt('garden')
gan_mmd = cnt('gan', meg='ממלכתי דתי')

INFO = f'''
  <p>הפורטל מרכז לתושבי גן יבנה עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים ביישוב.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_reg} גני ילדים של המועצה, ממלכתיים וממלכתיים דתיים (מהם {gan_mmd} ממלכתיים דתיים), עם גילאי כל גן, ו־{gan_sp} גנים לחינוך מיוחד וגני תקשורת. לפי רשימת הגנים באתר המועצה.</li>
   <li>מעונות יום ומשפחתונים בפיקוח משרד החינוך.</li>
   <li>המתנ"ס.</li>
   <li>טיפות חלב: {tipa - tipa_out} תחנות ביישוב, של כללית, מכבי ומאוחדת, ו־{tipa_out} סמוכה מחוץ ליישוב, לפי משרד הבריאות.</li>
   <li>גינות ציבוריות ופארקים.</li>
   <li>גני שעשועים.</li>
   <li>מקלטים ציבוריים ({shel_m}) ומיגוניות ({shel - shel_m}), לפי מערכת המפות של המועצה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>רוב הגנים בגן יבנה דו־גיליים: גילאי 3 עד 4 או גילאי 4 עד 5. הגילאים בפורטל לפי השנתון ברשימת הגנים באתר המועצה. הרישום לגנים לפי מיפוי הרחובות של המועצה, ולא לפי סדר ההרשמה.</li>
   <li>המיקום של רוב הגנים לפי מבנה הגן במערכת המפות של המועצה. כמה גנים נמצאים באותו מבנה, ולכן הסימונים שלהם צמודים. {gan_apx} גנים ממוקמים לפי מספר בית סמוך או לפי הרחוב, וזה מצוין בכרטיס. ביניהם שמונת הגנים ברחוב אמא אדמה 3, שממוקמים לפי הרחוב כי מספר הבית עוד לא מופיע במפות.</li>
   <li>ברשימת משרד החינוך אין מיקום למעונות, רק כתובת. המיקום במפה נקבע לפי מספרי הבתים של המועצה ו־OpenStreetMap. {dc_approx} מעונות ממוקמים לפי מספר בית סמוך או לפי הרחוב, וזה מצוין בכרטיס.</li>
   <li>"בתהליך רישוי" פירושו שהמעון עדיין לא קיבל רישיון בתוקף. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>המקלטים והמיגוניות לפי מערכת המפות של המועצה. {shel_bad} מקלטים מסומנים שם "לא כשיר", וזה מצוין בכרטיס. חלק מהמקלטים משמשים מועדון, בית כנסת או תנועת נוער. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני המועצה.</li>
   <li>הגינות וגני השעשועים מגיעים מ־OpenStreetMap. ייתכן שחסרים מקומות, בעיקר גני שעשועים בתוך גינות.</li>
   <li>תורים לטיפת חלב: מוקד משרד הבריאות ‎*5400.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות. <a href="/privacy/">מדיניות הפרטיות המלאה</a></p>
  <h3>מקורות המידע</h3>
  <p class="note">המועצה המקומית גן יבנה: רשימת גני הילדים באתר המועצה (שם, שנתון, טלפון וכתובת), ומערכת המפות של המועצה (גבול המועצה, מבני הגנים, מקלטים ומיגוניות ומספרי בתים). משרד החינוך (מעונות יום בפיקוח: {dc_e}, מהם {dc_rec} מוכרים לסבסוד), משרד הבריאות (טיפות חלב) ו־OpenStreetMap (מפת הרקע, {gar} גינות, {play_o} גני שעשועים, המתנ"ס ומספרי בתים משלימים; © תורמי OpenStreetMap, ברישיון ODbL). הנתונים נאספו ב־19 בדצמבר 2026. מפת אזורי הרישום של המועצה אינה במערכת המפות, ולכן אין בפורטל אזורי רישום.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'גן יבנה', 'lat0': 31.787, 'lon0': 34.708,
    'src': {'g': 'המועצה המקומית גן יבנה, מאתר המועצה ומערכת המפות', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'gykids1', 'theme': 'pp-theme', 'intro': 'gykids-intro'},
    'code': 'GYV1', 'main': 'r', 'names': {'r': 'גן יבנה'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בגן יבנה',
    'introSrc': 'המידע מגיע מהמועצה המקומית גן יבנה, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'אגף החינוך ומחלקת גני ילדים', 'rows': [
            ['טלפון', {'tel': '08-8545642'}],
            ['מחלקת גני ילדים', {'tel': '08-8545651'}],
            ['מענה טלפוני', 'א׳-ה׳ 10:00-12:00 ו־14:00-16:00'],
            ['קבלת קהל', 'א׳ 08:30-12:30 ו־16:00-18:00, ב׳-ה׳ 08:30-12:30'],
            ['מידע', {'href': 'https://www.ganyavne.muni.il/departments/edu/kindergardens/', 'label': 'גני הילדים, באתר המועצה'}],
            ['רישום', {'href': 'https://www.ganyavne.muni.il/Departments/Edu/kindergartens_schools_registration/kindergarten_registration/', 'label': 'רישום לגנים, באתר המועצה'}]]},
        {'t': 'חינוך מיוחד והשירות הפסיכולוגי', 'rows': [
            ['טלפון', {'tel': '08-8574312'}],
            ['מידע', {'href': 'https://www.ganyavne.muni.il/departments/edu/special_edu/', 'label': 'חינוך מיוחד, באתר המועצה'}]]},
        {'t': 'המועצה ומוקד 106', 'rows': [
            ['מוקד', {'tel': '106'}],
            ['מחוץ ליישוב', {'tel': '08-8573706'}],
            ['המועצה', {'tel': '08-8545600'}],
            ['פנייה למוקד', {'href': 'https://www.ganyavne.muni.il/sservice/mokednew/', 'label': 'מוקד 106, באתר המועצה'}]]}],
        'notes': ['הפרטים נלקחו מאתר המועצה ב־19.12.2026. הרישום לגנים לפי מיפוי רחובות, לא לפי סדר ההרשמה. מועדי הרישום של המועצה לשנת תשפ״ח עוד לא פורסמו באתר המועצה (רישום תשפ״ז היה 19.1.2026 עד 9.2.2026). לפי משרד החינוך, הרישום הארצי לתשפ״ח מתקיים מ־10.1.2027 עד 29.1.2027. בדקו באתר המועצה לפני הרישום.']},
    'info': INFO, 'slug': 'gan-yavne', 'site': 'https://parentsportal.org.il/gan-yavne/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('ראש העין', 'גן יבנה').replace('/rosh-haayin/', '/gan-yavne/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('בראש העין', 'בגן יבנה')
rep('מפת העיר', 'מפת היישוב')
rep('ראש העין', 'גן יבנה')
rep('/rosh-haayin/', '/gan-yavne/')
rep('למשל שבזי 10', 'למשל הרצל 40', 1)
assert 'ראש העין' not in head and 'rosh-haayin' not in head, [m.start() for m in re.finditer('rosh-haayin|ראש העין', head)]
os.makedirs('gan-yavne', exist_ok=True)
open('gan-yavne/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
