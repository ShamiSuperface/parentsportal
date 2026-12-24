"""Create beer-yaakov/index.html from the Rosh HaAyin page (shared code), with Be'er Ya'akov's three JSON blocks and fixed strings.
Usage: python3 tools/beeryaakov_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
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
play_o = cnt('play', src='o')
play_g = cnt('play', src='g')
dc_g = cnt('daycare', src='g')
gard_g = cnt('garden', src='g')
gard_o = cnt('garden', src='o')
tipa_in = sum(1 for p in D['pts'] if p['c'] == 'tipa' and not p.get('out'))
sh_apx = sum(1 for p in D['pts'] if p['c'] == 'shelter' and p.get('approx'))
shel = cnt('shelter')

INFO = f'''
  <p>הפורטל מרכז לתושבי באר יעקב עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_reg} גני ילדים עירוניים, ממלכתיים, ממלכתיים דתיים וממלכתיים חרדיים, עם גילאי כל גן, ו־{gan_sp} גנים לחינוך מיוחד. לפי רשימת גני הילדים לתשפ״ז באתר העירייה.</li>
   <li>מעונות יום ומשפחתונים בפיקוח משרד החינוך ({dc_e}), ועוד {dc_g} מעונות ופעוטונים שמופיעים רק במפת העירייה.</li>
   <li>המרכז לגיל הרך, מתנ״סים ומרכזי תרבות.</li>
   <li>טיפות חלב: {tipa_in} בעיר לפי משרד הבריאות, ועוד תחנות סמוכות מחוץ לעיר.</li>
   <li>גינות ציבוריות ופארקים: {gard_g} לפי מפת העירייה ו־{gard_o} מ־OpenStreetMap.</li>
   <li>גני שעשועים: {play_o} מ־OpenStreetMap, ועוד {play_g} גינות שבהן יש מתקני משחק לפי מפת העירייה.</li>
   <li>מקלטים, מיגוניות ומרחבים מוגנים ציבוריים ({shel}).</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>רוב הגנים בבאר יעקב דו־גיליים: טרום טרום חובה וטרום חובה (גילאי 3 עד 4), או טרום חובה וחובה (גילאי 4 עד 5). הגילאים בפורטל לפי רשימת הגנים של העירייה לתשפ״ז, והשיבוץ לגן נקבע אחרי הרישום.</li>
   <li>הגנים מקובצים במתחמים, וכמה גנים נמצאים באותו מבנה, ולכן הסימונים שלהם צמודים. המיקום של כל גן לפי מפת העירייה (GIS), לפי סמל המוסד או השם. {gan_apx} גנים ממוקמים לפי הכתובת בלבד, וזה מצוין בכרטיס. אין בגנים מספרי טלפון, כי הם לא מופיעים ברשימת העירייה.</li>
   <li>ברשימת משרד החינוך אין מיקום למעונות, רק כתובת. המיקום במפה לפי נקודת המעון במפת העירייה, וכשאין כזו לפי הכתובת. {dc_approx} מעונות ממוקמים לפי מספר בית סמוך או לפי הרחוב, וזה מצוין בכרטיס.</li>
   <li>המעונות שמופיעים רק במפת העירייה נאספו ממפה שעודכנה באוקטובר 2024, וייתכן שחלקם כבר לא פעילים או פועלים בשם אחר. לפני רישום בדקו מחיר, זמינות מקום וסטטוס רישוי עדכני.</li>
   <li>המקלטים הציבוריים, עם הקיבולת, לפי מפת העירייה. המיגוניות והמרחבים המוגנים הפתוחים לפי רשימת העירייה ממאי 2026, שבה יש רק רחוב ותיאור מקום. {sh_apx} מהם ממוקמים לפי הרחוב או מספר בית סמוך, וזה מצוין בכרטיס. שלוש מיגוניות לא מסומנות במפה, כי אין להן כתובת ברשימה: בבית הקברות, בחניה של בית החולים שמואל הרופא ובמנהלת צריפין. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
   <li>גני השעשועים מגיעים מ־OpenStreetMap. ייתכן שחסרים מקומות, בעיקר בשכונות החדשות.</li>
   <li>תורים לטיפת חלב: מוקד משרד הבריאות ‎*5400.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">עיריית באר יעקב: רשימת גני הילדים לתשפ״ז, רשימת המקלטים והמיגוניות, ופרטי הקשר של אגף החינוך מאתר העירייה. מפת העירייה (GIS): מיקום הגנים והמעונות, מקלטים ציבוריים, גינות ציבוריות, מבני ציבור, שכונות, גבול השיפוט ואיתור כתובות. משרד החינוך (מעונות יום בפיקוח: {dc_e}, מהם {dc_rec} מוכרים לסבסוד), משרד הבריאות (טיפות חלב) ו־OpenStreetMap (מפת הרקע, גינות נוספות ו־{play_o} גני שעשועים; © תורמי OpenStreetMap, ברישיון ODbL). הנתונים נאספו ב־19 בדצמבר 2026. אין בפורטל אזורי רישום, כי העירייה לא מפרסמת אותם.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'באר יעקב', 'lat0': 31.9375, 'lon0': 34.835,
    'src': {'g': 'עיריית באר יעקב, מאתר העירייה ומפת העירייה', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'beykids1', 'theme': 'pp-theme', 'intro': 'beykids-intro'},
    'code': 'BYK1', 'main': 'r', 'names': {'r': 'באר יעקב'}, 'multi': False,
    'zoneKind': {'r': 'מתחם גנים'},
    'inCity': 'בבאר יעקב',
    'introSrc': 'המידע מגיע מעיריית באר יעקב, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מחלקת גני ילדים, אגף החינוך', 'rows': [
            ['טלפון', {'tel': '08-9785497'}],
            ['מידע', {'href': 'https://www.b-y.org.il/גני-ילדים/', 'label': 'גני ילדים, באתר העירייה'}],
            ['רישום', {'href': 'https://www.b-y.org.il/הרישום-השיבוץ-וערר-לגנים-תשפ-א-2020-21/', 'label': 'רישום ושיבוץ לגנים, באתר העירייה'}]]},
        {'t': 'מזכירות אגף החינוך', 'rows': [
            ['טלפון', {'tel': '08-9785412'}],
            ['בעלי תפקידים', {'href': 'https://www.b-y.org.il/צור-קשר-עם-מחלקת-החינוך/', 'label': 'יצירת קשר עם אגף החינוך'}]]},
        {'t': 'מחלקת חינוך מיוחד', 'rows': [
            ['טלפון', {'tel': '08-9785309'}]]},
        {'t': 'המרכז לגיל הרך', 'rows': [
            ['מידע', {'href': 'https://www.b-y.org.il/duplicated-1732539332/', 'label': 'המרכז לגיל הרך, באתר העירייה'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ב־19.12.2026 (עמוד בעלי תפקידים באגף החינוך). מועדי הרישום של העירייה לגני הילדים לשנת תשפ״ח עוד לא פורסמו באתר העירייה. לפי משרד החינוך, הרישום הארצי לתשפ״ח מתקיים מ־10.1.2027 עד 29.1.2027. בדקו באתר העירייה לפני הרישום.']},
    'info': INFO, 'slug': 'beer-yaakov', 'site': 'https://parentsportal.org.il/beer-yaakov/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('ראש העין', 'באר יעקב').replace('/rosh-haayin/', '/beer-yaakov/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('בראש העין', 'בבאר יעקב')
rep('ראש העין', 'באר יעקב')
rep('/rosh-haayin/', '/beer-yaakov/')
rep('למשל שבזי 10', 'למשל הרב קוק 10', 1)
assert 'ראש העין' not in head and 'rosh-haayin' not in head, [m.start() for m in re.finditer('rosh-haayin|ראש העין', head)]
os.makedirs('beer-yaakov', exist_ok=True)
open('beer-yaakov/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
