"""Create savyon/index.html from the Mazkeret Batya page (shared code, with every patch so far), with Savyon's
three JSON blocks and fixed strings.
Usage: python3 tools/savyon_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
import json, re, sys, urllib.parse, os

SRC = 'mazkeret-batya/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
dc_e = cnt('daycare', src='e')
tipa = cnt('tipa')
shel = cnt('shelter')

INFO = f'''
  <p>הפורטל מרכז לתושבי סביון עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים ביישוב.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{cnt('gan')} גני הילדים של המועצה, עם גיל, כתובת וטלפון.</li>
   <li>מעונות יום בפיקוח משרד החינוך ({dc_e}).</li>
   <li>מרכז עלומים לגיל הרך, ספריית יד לבנים והמרכז הקהילתי.</li>
   <li>תחנות טיפת החלב הקרובות, ביהוד, בקריית אונו, בגני תקווה ובאור יהודה.</li>
   <li>גינות ציבוריות וגינות כלבים.</li>
   <li>גני שעשועים ({cnt('play')}).</li>
   <li>מרחבים מוגנים ומיגוניות ({shel}), לפי הרשימות באתר המועצה.</li>
  </ul>
  <p>אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>טיפת חלב: ברשימת משרד הבריאות אין תחנה פעילה בסביון, ולכן מוצגות התחנות הקרובות, עד 1.3 ק"מ מגבול היישוב. בירור שיוך ותורים: מוקד משרד הבריאות ‎*5400.</li>
   <li>עמוד הגנים באתר המועצה לא מציין לאיזו שנה הגילאים שייכים. ההרכב עשוי להשתנות משנה לשנה, ולכן בררו מול מחלקת החינוך. גן ורדים ממוקם לפי מספר בית סמוך.</li>
   <li>אף מעון בסביון לא מסומן ברשימת משרד החינוך כמוכר לסבסוד. מעון אחד רשום במשרד על שם אדם פרטי, ולכן הוא מוצג לפי הרחוב.</li>
   <li>חלק מהמרחבים המוגנים פתוחים רק בשעות הפעילות של המקום, וזה מצוין בכרטיס. מיקום שלוש מיגוניות משוער. המועצה מפרסמת גם <a href="https://savyon.muni.il/articles/item/745/" rel="noreferrer">רשימה של 14 מסתורי בטון</a>, שנותנים הגנה חלקית בלבד ומיועדים למי שלא מספיק להגיע למרחב מוגן. הם לא מוצגים במפה. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני המועצה.</li>
   <li>הגינות מגיעות מ־OpenStreetMap, וגני השעשועים מ־OpenStreetMap ומ־GovMap. ייתכן שחסרים מקומות, וחלק משמות הגינות תורגמו מאנגלית.</li>
   <li>חיפוש הכתובת מבוסס על GovMap. ברחובות בלי מספרי בתים הפורטל מציע את הרחוב.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">המועצה המקומית סביון: גני הילדים, מרכז עלומים, הספרייה, המרחבים המוגנים, המיגוניות ופרטי הקשר, מאתר המועצה. משרד החינוך ({dc_e} מעונות יום בפיקוח), משרד הבריאות ({tipa} תחנות טיפת חלב), GovMap (מספרי בתים, מיקום גנים וגני שעשועים) ו־OpenStreetMap (מפת הרקע, גבול היישוב, גינות וגני שעשועים; © תורמי OpenStreetMap, ברישיון ODbL). הנתונים נאספו ב־25 בדצמבר 2026. לא נמצאה מפה של אזורי רישום, ולכן אין אותם בפורטל.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'סביון', 'lat0': 32.0465, 'lon0': 34.8790,
    'src': {'g': 'המועצה המקומית סביון, מאתר המועצה. מיקום: GovMap', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'v': 'GovMap', 'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'svykids1', 'theme': 'pp-theme', 'intro': 'svykids-intro'},
    'code': 'SVY1', 'main': 'r', 'names': {'r': 'סביון'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בסביון',
    'introSrc': 'המידע מגיע מהמועצה המקומית סביון, ממשרדי הממשלה, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מחלקת החינוך', 'rows': [
            ['טלפון', {'tel': '03-7370926'}],
            ['כתובת', 'השקמה 8'],
            ['קבלת קהל', 'בתיאום מראש'],
            ['רישום', {'href': 'https://www.savyon.muni.il/רישום-למערכת-החינוך-תשפג/', 'label': 'רישום למערכת החינוך, באתר המועצה'}]]},
        {'t': 'מרכז עלומים לגיל הרך ויחידת לידה עד 3', 'rows': [
            ['טלפון', {'tel': '03-5351267'}],
            ['נייד', {'tel': '052-8736777'}],
            ['כתובת', 'עלומים 8'],
            ['אתר', {'href': 'https://alumim.smarticket.co.il/', 'label': 'פעילויות וחוגים'}]]},
        {'t': 'צהרונים (עמותת אופק)', 'rows': [
            ['טלפון', {'tel': '03-6120201'}],
            ['רישום', {'href': 'http://www.ofek4kids.co.il', 'label': 'אתר אופק'}]]},
        {'t': 'שירות פסיכולוגי חינוכי', 'rows': [
            ['טלפון', {'tel': '03-7370912'}],
            ['שעות', 'א׳-ה׳ 09:00-14:00']]}],
        'notes': ['הפרטים נלקחו מאתר המועצה ב־25.12.2026. באתר המועצה מופיעים רק מועדי הרישום לתשפ״ז (19.1.2026 עד 8.2.2026), ומועדי תשפ״ח עוד לא פורסמו בו. לפי משרד החינוך, הרישום הארצי לגני הילדים: 10.1.2027 עד 29.1.2027.']},
    'info': INFO, 'slug': 'savyon', 'site': 'https://parentsportal.org.il/savyon/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('מזכרת בתיה', 'סביון').replace('/mazkeret-batya/', '/savyon/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('מזכרת בתיה', 'סביון')
rep('מפת המושבה', 'מפת היישוב')
rep('/mazkeret-batya/', '/savyon/')
rep('למשל רוטשילד 10', 'למשל השקמה 14', 1)
assert 'מזכרת' not in head and 'mazkeret' not in head
os.makedirs('savyon', exist_ok=True)
open('savyon/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
