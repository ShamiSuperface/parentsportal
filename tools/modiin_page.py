"""Create modiin/index.html from the Kiryat Ono page (shared code), with Modi'in-Maccabim-Re'ut's three JSON blocks and fixed strings.
Usage: python3 tools/modiin_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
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
dc_e = cnt('daycare', src='e')
dc_g = cnt('daycare', src='g')
dc_rec = cnt('daycare', rec=1)


def heb_list(xs):
    return xs[0] if len(xs) == 1 else ', '.join(xs[:-1]) + ' ו' + xs[-1]


tipa_line = f'טיפות חלב: {in_tipa} תחנות בעיר' + (f', וגם תחנות סמוכות ב{heb_list(out_tipa)}.' if out_tipa else ', לפי משרד הבריאות.')

INFO = f'''
  <p>הפורטל מרכז לתושבי מודיעין-מכבים-רעות עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>גני ילדים עירוניים, לפי רשימת הגנים של העירייה לשנת תשפ״ז: {gan_reg} גנים רגילים ו־{gan_sp} גני חינוך מיוחד.</li>
   <li>מעונות יום ומשפחתונים.</li>
   <li>מתנ״סים, מרכזי קהילה, ספריות והיכלי תרבות.</li>
   <li>{tipa_line}</li>
   <li>גינות ציבוריות ופארקים.</li>
   <li>גני שעשועים.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>רשימת הגנים לקוחה מאתר העירייה, לשנת הלימודים תשפ״ז. לכל גן מופיעים זרם, שנתון וטלפון, ולכן אפשר לסנן לפי גיל. גנים על־אזוריים מסומנים בכרטיס.</li>
   <li>ברשימת העירייה אין מיקום לגנים, רק כתובת. המיקום במפה נקבע לפי מספרי הבתים במערכת ה־GIS של העירייה. כשאין מספר בית תואם, הגן ממוקם במגרש הציבורי שנושא את שמו, או לפי מספר בית סמוך. כמה גנים באותה כתובת מוצגים באותה נקודה.</li>
   <li>לעירייה אין מפת אזורי רישום פתוחה. השיבוץ לגן נעשה במרכז הרישום והשיבוץ, לפי הכתובת.</li>
   <li>"בתהליך רישוי" פירושו שהמעון עדיין לא קיבל רישיון בתוקף. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>{dc_g} מסגרות מופיעות רק ברשימת המעונות באתר העירייה ולא ברשימת משרד החינוך. לגביהן אין בפורטל סטטוס רישוי.</li>
   <li>הגינות, הפארקים וגני השעשועים מגיעים מ־OpenStreetMap. ייתכן שחסרות גינות חדשות.</li>
   <li>מקלטים: לא נמצא מקור פתוח עם רשימת המקלטים הציבוריים בעיר, ולכן הם לא מוצגים בפורטל. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה, מוקד 106.</li>
   <li>תורים לטיפת חלב: מוקד משרד הבריאות ‎*5400.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">אתר עיריית מודיעין-מכבים-רעות: רשימת גני הילדים לשנת תשפ״ז, רשימת גני החינוך המיוחד, רשימת המעונות ופרטי הקשר. מערכת ה־GIS של העירייה: גבול העיר, שכונות, מספרי בתים, רחובות, מגרשי מבני ציבור ושטחים ירוקים. משרד החינוך (מעונות יום בפיקוח: {dc_e}, מהם {dc_rec} מוכרים לסבסוד), משרד הבריאות (טיפות חלב) ו־OpenStreetMap (מפת הרקע, גינות, גני שעשועים ומרכזים קהילתיים; © תורמי OpenStreetMap, ברישיון ODbL). הנתונים נאספו ב־4 בדצמבר 2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'מודיעין-מכבים-רעות', 'lat0': 31.8955, 'lon0': 35.0,
    'src': {'g': 'עיריית מודיעין-מכבים-רעות, מאתר העירייה ומה־GIS העירוני', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'mdkids1', 'theme': 'pp-theme', 'intro': 'mdkids-intro'},
    'code': 'MOD1', 'main': 'r', 'names': {'r': 'מודיעין-מכבים-רעות'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'במודיעין-מכבים-רעות',
    'introSrc': 'המידע מגיע מעיריית מודיעין-מכבים-רעות, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מחלקת גני ילדים, עיריית מודיעין-מכבים-רעות', 'rows': [
            ['טלפון', {'tel': '08-9726123'}],
            ['מענה טלפוני', 'א׳-ה׳ 10:00-13:00'],
            ['קבלת קהל', 'א׳ ו־ד׳ 08:30-10:30. בזמן קבלת הקהל אין מענה טלפוני'],
            ['רשימת הגנים', {'href': 'https://www.modiin.muni.il/ModiinWebSite/ArticlePage.aspx?PageID=349_244', 'label': 'רשימת גני הילדים לשנת תשפ״ז, באתר העירייה'}]]},
        {'t': 'מרכז רישום ושיבוץ גני ילדים ובתי ספר', 'rows': [
            ['טלפון', {'tel': '08-9726108'}],
            ['רישום לתשפ״ח', '10.1.2027 משעה 10:00 עד 31.1.2027 בחצות, באתר העירייה'],
            ['מידע', {'href': 'https://www.modiin.muni.il/ModiinWebSite/ChannelArticle.aspx?PageID=100_342', 'label': 'רישום תלמידים, באתר העירייה'}]]},
        {'t': 'מעונות יום', 'rows': [
            ['רשימה', {'href': 'https://www.modiin.muni.il/ModiinWebSite/ArticlePage.aspx?PageID=522_504', 'label': 'רשימת המעונות, באתר העירייה'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ב־4.12.2026. לפי אתר העירייה, הרישום לגנים לשנת תשפ״ח מקוון ומתקיים בין 10.1.2027 ל־31.1.2027. ילדים שכבר לומדים בגן חייבים להירשם מחדש. חוברות הרישום לתשפ״ח יפורסמו לפי העירייה במחצית דצמבר.']},
    'info': INFO, 'slug': 'modiin', 'site': 'https://parentsportal.org.il/modiin/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית אונו', 'מודיעין-מכבים-רעות').replace('/kiryat-ono/', '/modiin/')
txt = txt.replace('גינות ומקלטים', 'גינות ומרכזי קהילה')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('גינות ומקלטים בקריית אונו', 'גינות ומרכזי קהילה בקריית אונו')
rep('גינות ומקלטים">', 'גינות ומרכזי קהילה">', 2)
rep('מרכזים קהילתיים ומקלטים.</small>', 'ומרכזים קהילתיים.</small>', 1)
rep('גינות, ומרכזים קהילתיים.</small>', 'גינות ומרכזים קהילתיים.</small>', 1)
rep('מקלטים ציבוריים ומרחק הליכה לכל מקום', 'מרכזים קהילתיים ומרחק הליכה לכל מקום', 1)
rep('גני ילדים ומעונות יום, עם אזור הרישום שלכם', 'גני ילדים ומעונות יום, עם סינון לפי גיל', 1)
assert 'מקלט' not in head, head[head.index('מקלט') - 80:head.index('מקלט') + 20]
rep('בקריית אונו', 'במודיעין-מכבים-רעות', 3)
rep('קריית אונו', 'מודיעין-מכבים-רעות')
rep('/kiryat-ono/', '/modiin/')
rep('למשל הזמיר 12', 'למשל נחל צלמון 19', 1)
assert 'קריית אונו' not in head and 'kiryat-ono' not in head, [m.start() for m in re.finditer('kiryat-ono|קריית אונו', head)]
os.makedirs('modiin', exist_ok=True)
open('modiin/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
