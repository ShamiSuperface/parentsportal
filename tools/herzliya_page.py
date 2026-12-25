"""Create herzliya/index.html from the Kiryat Ono page (shared code), with Herzliya's three JSON blocks and fixed strings.
Usage: python3 tools/herzliya_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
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
LIST = 'https://edu.herzliya.muni.il/%D7%A8%D7%A9%D7%99%D7%9E%D7%AA-%D7%92%D7%A0%D7%99%D7%9D-%D7%A2%D7%99%D7%A8%D7%95%D7%A0%D7%99%D7%99%D7%9D/'
REG = 'https://edu.herzliya.muni.il/%D7%9E%D7%99%D7%93%D7%A2%D7%95%D7%9F-%D7%A8%D7%99%D7%A9%D7%95%D7%9D-%D7%9C%D7%92%D7%9F-%D7%A9%D7%A0%D7%94-%D7%9C-%D7%AA%D7%A9%D7%A4-%D7%95-%D7%AA%D7%A9%D7%A4-%D7%96/'
ZMAP = 'https://experience.arcgis.com/experience/fbdd4851f2dc45aebf052c267b09a035'
AFTER = 'https://edu.herzliya.muni.il/%D7%99%D7%95%D7%9C-%D7%90-%D7%95%D7%A6%D7%94%D7%A8%D7%95%D7%A0%D7%99%D7%9D/'
out_tipa = cnt('tipa') - in_tipa
gan_list, gan_map = cnt('gan', src='k'), cnt('gan', src='g')
gan_map_reg = sum(1 for p in D['pts'] if p['c'] == 'gan' and p['src'] == 'g' and not p.get('sp'))
aft = sum(1 for p in D['pts'] if p['c'] == 'gan' and p.get('aft'))
dog = sum(1 for p in D['pts'] if p['c'] == 'garden' and p['n'].startswith('גינת כלבים'))
migun = sum(1 for p in D['pts'] if p['c'] == 'shelter' and p['n'].startswith('מיגונית'))
school = sum(1 for p in D['pts'] if p['c'] == 'shelter' and p['t'].startswith('מקלט במוסד'))

dc_approx_txt = 'מעון אחד ממוקם לפי מספר בית סמוך, וזה מצוין בכרטיס.' if dc_approx == 1 else f'{dc_approx} מעונות ממוקמים לפי מספר בית סמוך או לפי הרחוב, וזה מצוין בכרטיס.'
INFO = f"""
  <p>הפורטל מרכז לתושבי הרצליה עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>גני ילדים: {gan_list} גנים מרשימות העירייה לשנת תשפ״ז, עם גיל, זרם, אזור רישום ומפעיל הצהרון, ועוד {gan_map} גנים שמופיעים רק במפת העירייה. בסך הכול {gan_reg} גנים רגילים ו־{gan_sp} גני חינוך מיוחד.</li>
   <li>{len(D['zones'])} אזורי רישום לגני הילדים, לפי המפה של העירייה.</li>
   <li>מעונות יום ומשפחתונים: {dc_e} בפיקוח משרד החינוך, ועוד {dc_g} שמופיעים רק במפת העירייה.</li>
   <li>מרכזים קהילתיים, ספריות, מוזיאונים ומרכזי תרבות.</li>
   <li>טיפות חלב: {in_tipa} תחנות בעיר, ועוד {out_tipa} תחנות סמוכות ברעננה וברמת השרון, לפי משרד הבריאות.</li>
   <li>גני שעשועים, גינות ציבוריות, פארקים, גינות כלבים ({dog}) וגינות קהילתיות.</li>
   <li>מקלטים ציבוריים ומיגוניות ({migun}), לפי העירייה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הגיל בכל גן הוא לשנת תשפ״ז, לפי <a href="{LIST}" rel="noopener noreferrer">רשימת הגנים של העירייה</a>. הוא עשוי להשתנות בתשפ״ח. ל־{gan_noage} גנים אין גיל בנתונים, והם מופיעים בלי גיל.</li>
   <li>אזור הרישום של הכתובת מוצג לפי <a href="{ZMAP}" rel="noopener noreferrer">מפת האזורים של העירייה</a>, שמסומנת בנתונים כמפת תשפ״ה. האזור בכרטיס הגן הוא לפי רשימת הגנים לתשפ״ז. חלק מהגנים משרתים אזור אחר מזה שבו הם נמצאים. לאזור 15 במפה אין גנים ברשימה, והגנים שבתוכו רשומים באזור לב טוב. לפני הרישום בדקו את האזור באתר העירייה.</li>
   <li>גנים ממלכתיים־דתיים, ממלכתיים־חרדיים וייחודיים הם על אזוריים. השיבוץ לגנים הייחודיים נעשה בהגרלה.</li>
   <li>מפעיל הצהרון מופיע ב־{aft} גנים, לפי <a href="{AFTER}" rel="noopener noreferrer">עמוד הצהרונים של העירייה</a>.</li>
   <li>{gan_map_reg} גנים רגילים מופיעים במפת העירייה ולא ברשימת הגנים לתשפ״ז, וזה מצוין בכרטיס. ייתכן שנסגרו או ששמם השתנה.</li>
   <li>ברשימת משרד החינוך אין מיקום למעונות, רק כתובת. המיקום במפה נקבע לפי מספרי הבתים של העירייה. {dc_approx_txt}</li>
   <li>{dc_g} המסגרות שמופיעות רק במפת העירייה לא נמצאו ברשימת משרד החינוך. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>טלפון מוצג רק בגנים שהמספר שלהם בנתוני העירייה ודאי. כשאין מספר בכרטיס, פנו לאגף לחינוך הגיל הרך.</li>
   <li>גני השעשועים מוצגים לפי OpenStreetMap בלבד, כי לא נמצאה רשימה עירונית. ייתכן שחסרים גנים.</li>
   <li>{school} מהמקלטים נמצאים במוסדות חינוך. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
   <li>תורים לטיפת חלב: מוקד משרד הבריאות ‎*5400.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות. <a href="/privacy/">מדיניות הפרטיות המלאה</a></p>
  <h3>מקורות המידע</h3>
  <p class="note">אתר מינהל החינוך של עיריית הרצליה: רשימת הגנים העירוניים לתשפ״ז, הצהרונים ופרטי הרישום. שירותי המפות הפתוחים של העירייה: מיקום הגנים, אזורי רישום ({len(D['zones'])}), מעונות ({dc_g} מהם רק שם), גינות, גינות כלבים וגינות קהילתיות ({gard_g}), מוסדות קהילה ותרבות ({comm_g}), מקלטים ומיגוניות ({shel}), שכונות ומספרי בתים ({nums} בסך הכול, עם השלמות מ־OpenStreetMap). רשת המרכזים הקהילתיים הרצליה: טלפונים של המרכזים. משרד החינוך (מעונות יום בפיקוח: {dc_e}, מהם {dc_rec} מוכרים לסבסוד), משרד הבריאות (טיפות חלב) ו־OpenStreetMap (גבול העיר ומפת הרקע, {play_o} גני שעשועים, {gard_o} גינות ו־{comm_o} מוסדות קהילה נוספים; © תורמי OpenStreetMap, ברישיון ODbL). הנתונים נאספו ב־24 בדצמבר 2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>"""

CITY = {
    'full': 'הרצליה', 'lat0': 32.1665, 'lon0': 34.8335,
    'src': {'g': 'עיריית הרצליה, משירותי המפות של העירייה', 'k': 'עיריית הרצליה, רשימות הגנים לתשפ״ז', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'hzkids1', 'theme': 'pp-theme', 'intro': 'hzkids-intro'},
    'code': 'HRZ1', 'main': 'r', 'names': {'r': 'הרצליה'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בהרצליה',
    'introSrc': 'המידע מגיע מעיריית הרצליה, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'רישום לגני ילדים, האגף לחינוך הגיל הרך', 'rows': [
            ['רישום לתשפ״ח', '10.1.2027 עד 31.1.2027, מקוון בלבד'],
            ['מידע ורישום', {'href': REG, 'label': 'אתר הרישום והשיבוץ, עיריית הרצליה'}],
            ['אזורי רישום', {'href': ZMAP, 'label': 'מפת האזורים של העירייה'}],
            ['פנייה', {'href': 'https://edu.herzliya.muni.il/265/', 'label': 'טופס פנייה לאגף הגיל הרך'}],
            ['כתובת', 'בן גוריון 22, קבלת קהל בתיאום מראש'],
            ['מוקד עירוני', {'tel': '106'}]]},
        {'t': 'היחידה ללידה עד שלוש (מעונות יום)', 'rows': [['טלפון', {'tel': '09-9656112'}]]},
        {'t': 'חינוך מיוחד', 'rows': [['טלפון', {'tel': '09-9705151'}], ['כתובת', 'בן גוריון 22']]},
        {'t': 'צהרונים בגני הילדים', 'rows': [
            ['מרכזים קהילתיים הרצליה', {'tel': '09-9678087'}],
            ['אפטר סקול', {'tel': '03-5477332'}],
            ['האומץ להיות', {'href': 'https://omets.org/', 'label': 'omets.org'}],
            ['מידע', {'href': AFTER, 'label': 'צהרונים, באתר העירייה'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ב־24.12.2026. טלפון ישיר לרישום לגנים לא מופיע באתר, ולכן מוצגים טופס הפנייה והמוקד העירוני.']},
    'info': INFO, 'slug': 'herzliya', 'site': 'https://parentsportal.org.il/herzliya/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית אונו', 'הרצליה').replace('/kiryat-ono/', '/herzliya/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('בקריית אונו', 'בהרצליה')
rep('קריית אונו', 'הרצליה')
rep('/kiryat-ono/', '/herzliya/')
rep('למשל הזמיר 12', 'למשל סוקולוב 40', 1)
assert 'קריית אונו' not in head and 'kiryat-ono' not in head, [m.start() for m in re.finditer('kiryat-ono|קריית אונו', head)]
os.makedirs('herzliya', exist_ok=True)
open('herzliya/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
