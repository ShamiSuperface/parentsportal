"""Create kfar-shmaryahu/index.html from the Mazkeret Batya page (shared code, with every patch so far), with Kfar Shmaryahu's
three JSON blocks and fixed strings.
Usage: python3 tools/kfarshmaryahu_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
import json, re, sys, urllib.parse, os

SRC = 'mazkeret-batya/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
gan_sp = cnt('gan', sp=1)
gan_reg = cnt('gan') - gan_sp
dc_e = cnt('daycare', src='e')
tipa = cnt('tipa')
play_o = cnt('play', src='o')

INFO = f'''
  <p>הפורטל מרכז לתושבי כפר שמריהו עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים ביישוב.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_reg} גני הילדים של המועצה: תאנה, גפן ורימון.</li>
   <li>מעונות יום בפיקוח משרד החינוך ({dc_e}).</li>
   <li>תחנות טיפת החלב הקרובות ({tipa}), בהרצליה וברעננה.</li>
   <li>גני שעשועים ({play_o}), גינות ציבוריות וגינת כלבים.</li>
   <li>מרכז וייל לתרבות ולקהילה, והספרייה.</li>
   <li>מקלט ציבורי אחד, לפי GovMap.</li>
  </ul>
  <p>אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>טיפת חלב: ברשימת משרד הבריאות אין תחנה פעילה בכפר שמריהו, ולכן מוצגות התחנות הקרובות, עד 3 ק"מ מגבול היישוב. בירור שיוך ותורים: מוקד משרד הבריאות ‎*5400.</li>
   <li>לפי אתר המועצה, גן תאנה הוא לטרום טרום חובה (גיל 3), גן גפן לטרום חובה (גיל 4) וגן רימון לחובה (גיל 5). האתר לא מציין לאיזו שנה זה נכון, ולכן בררו מול מחלקת החינוך את ההרכב בפועל.</li>
   <li>כתובת הגנים, האורנים 17, לקוחה מרשימת הדפיברילטורים של המועצה, שבה מופיע שם אשכול הגנים. באינדקסים מסחריים מופיעות כתובות אחרות ברחוב קרן היסוד. שלושת הגנים ומעון ניוטון מסומנים לפי הכתובת במפה העירונית, ולכן הסימונים שלהם צמודים.</li>
   <li>שני מעונות היום לא מסומנים ברשימת משרד החינוך כמוכרים לסבסוד.</li>
   <li>המועצה לא מפרסמת באתר רשימת מקלטים, ובמפת ה־GIS שהיא מקשרת אליה מופיעים רק מקלטים של הרצליה. ייתכן שיש מקלטים נוספים. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני המועצה.</li>
   <li>גני השעשועים והגינות מגיעים מ־OpenStreetMap. שני גני השעשועים, בהנוטע ובהנוטר, מופיעים גם באתר המועצה. גינת הכלבים ממוקמת לפי הרחוב.</li>
   <li>לא נמצא מידע על צהרונים בגנים, ולכן הוא לא מופיע בפורטל.</li>
   <li>חיפוש הכתובת מבוסס על GovMap ועל המפה העירונית. ברחובות בלי מספרי בתים הפורטל מציע את הרחוב.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">המועצה המקומית כפר שמריהו: גני הילדים, גינות המשחקים, גינת הכלבים, מרכז וייל ופרטי הקשר, מאתר המועצה. מפת ה־GIS של הרצליה, שהמועצה מקשרת אליה (מיקום הגנים והשלמת מספרי בתים). משרד החינוך ({dc_e} מעונות יום בפיקוח, וסמלי הגנים ממאגר מוסדות החינוך מ־5.10.2026), משרד הבריאות ({tipa} תחנות טיפת חלב), GovMap (מספרי בתים, המקלט ומיקום מרכז וייל) ו־OpenStreetMap (מפת הרקע, גבול היישוב, גינות וגני שעשועים; © תורמי OpenStreetMap, ברישיון ODbL). הנתונים נאספו ב־24 וב־25 בדצמבר 2026. לא נמצאה מפה של אזורי רישום, ולכן אין אותם בפורטל.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'כפר שמריהו', 'lat0': 32.186, 'lon0': 34.822,
    'src': {'g': 'המועצה המקומית כפר שמריהו, מאתר המועצה', 'gv': 'GovMap, המפה הממשלתית', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'kshmkids1', 'theme': 'pp-theme', 'intro': 'kshmkids-intro'},
    'code': 'KSH1', 'main': 'r', 'names': {'r': 'כפר שמריהו'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בכפר שמריהו',
    'introSrc': 'המידע מגיע מהמועצה המקומית כפר שמריהו, ממשרדי הממשלה, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מחלקת החינוך', 'rows': [
            ['טלפון', {'tel': '09-9506699'}],
            ['נייד המחלקה', {'tel': '054-7313406'}],
            ['שעות', 'א׳-ה׳ 08:00-16:00 | ערבי חג 08:00-12:00'],
            ['כתובת', 'בניין כלנית, הפרחים 47, רשפון'],
            ['אתר', {'href': 'https://kfar-shemaryahu.muni.il/125/', 'label': 'חינוך ונוער, באתר המועצה'}]]},
        {'t': 'מרכז כלנית: טיפולים לילדים', 'rows': [
            ['טלפון', {'tel': '050-8210440'}],
            ['שירותים', 'ריפוי בעיסוק, קלינאות תקשורת וטיפול רגשי'],
            ['כתובת', 'הפרחים 47, רשפון'],
            ['אתר', {'href': 'https://kfar-shemaryahu.muni.il/131/', 'label': 'מרכז כלנית, באתר המועצה'}]]},
        {'t': 'מרכז וייל והספרייה', 'rows': [
            ['טלפון', {'tel': '09-9569430'}],
            ['כתובת', 'הנוטע 4'],
            ['אירועים', {'href': 'https://weilcenter.smarticket.co.il/', 'label': 'לוח ההצגות והאירועים'}]]}],
        'notes': ['הפרטים נלקחו מאתר המועצה ב־24.12.2026. לא נמצאו באתר מועדי רישום לגנים לתשפ״ח. לפי חוברת הרישום של משרד החינוך, הרישום הארצי לגני הילדים מסתיים ב־29.1.2027. את אופן הרישום בכפר שמריהו בררו מול מחלקת החינוך.']},
    'info': INFO, 'slug': 'kfar-shmaryahu', 'site': 'https://parentsportal.org.il/kfar-shmaryahu/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('מזכרת בתיה', 'כפר שמריהו').replace('/mazkeret-batya/', '/kfar-shmaryahu/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('מזכרת בתיה', 'כפר שמריהו')
rep('מפת המושבה', 'מפת היישוב')
rep('/mazkeret-batya/', '/kfar-shmaryahu/')
rep('למשל רוטשילד 10', 'למשל דרך השדות 15', 1)
assert 'מזכרת' not in head and 'mazkeret' not in head
os.makedirs('kfar-shmaryahu', exist_ok=True)
open('kfar-shmaryahu/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
