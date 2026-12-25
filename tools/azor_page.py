"""Create azor/index.html from the Mazkeret Batya page (shared code, with every patch so far), with Azor's three JSON
blocks and fixed strings. The name of the town is also the Hebrew word for "area", so running text says "מועצת אזור".
Usage: python3 tools/azor_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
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
  <p>הפורטל מרכז לתושבי מועצת אזור עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים ביישוב.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_reg} גני ילדים של המועצה ו־{gan_sp} גנים לחינוך מיוחד, לפי רשימת מוסדות החינוך באתר המועצה.</li>
   <li>מעונות יום בפיקוח משרד החינוך ({dc_e}).</li>
   <li>המתנ"ס, הספרייה הציבורית והשירות הפסיכולוגי החינוכי.</li>
   <li>טיפת חלב: תחנה אחת ביישוב, לפי משרד הבריאות.</li>
   <li>גינות ציבוריות, פארקים וגינת כלבים.</li>
   <li>גני שעשועים ({cnt('play')}).</li>
   <li>מקלטים ציבוריים ({shel}), לפי המפה של המועצה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>המועצה מסווגת כל גן כ"חובה", "טט"ח" או "חינוך מיוחד", ולא מפרסמת גילאים. לכן אין בפורטל סינון לפי גיל. בררו מול מחלקת החינוך לאיזה גן שייכים בני 4. הרשימה גם לא מציינת לאיזו שנת לימודים היא שייכת.</li>
   <li>{gan_apx} גנים (זבוטינסקי 9) ממוקמים לפי מספר בית סמוך, וזה מצוין בכרטיס. כמה גנים נמצאים באותו מבנה, ולכן הסימונים שלהם צמודים.</li>
   <li>ברשימת משרד החינוך אין מיקום למעונות, רק כתובת. {dc_approx} מעונות ממוקמים לפי מספר בית סמוך, וזה מצוין בכרטיס.</li>
   <li>המתנ"ס מפעיל פעוטון קהילתי, אבל הכתובת שלו לא מפורסמת, ולכן הוא מופיע רק בכרטיס המתנ"ס.</li>
   <li>המקלט בקפלן 3 מסומן במפת המועצה כמיועד להריסה. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני המועצה.</li>
   <li>המיקום של פארק מנהיגות ושל גן התותח משוער, לפי הרחוב, וזה מצוין בכרטיס.</li>
   <li>רוב גני השעשועים וחלק מהגינות מגיעים מ־OpenStreetMap. ייתכן שחסרים מקומות.</li>
   <li>חיפוש הכתובת מבוסס על GovMap. ברחובות בלי מספרי בתים הפורטל מציע את הרחוב.</li>
   <li>תורים לטיפת חלב: מוקד משרד הבריאות ‎*5400.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות. <a href="/privacy/">מדיניות הפרטיות המלאה</a></p>
  <h3>מקורות המידע</h3>
  <p class="note">המועצה המקומית אזור: רשימת מוסדות החינוך, רשימת הגנים המונגשים ופרטי הקשר מאתר המועצה, והמקלטים והגינות מהמפה הציבורית של המועצה. משרד החינוך (מעונות יום בפיקוח: {dc_e}, מהם {dc_rec} מוכרים לסבסוד), משרד הבריאות (טיפת חלב), GovMap (מספרי בתים ומיקום גנים) ו־OpenStreetMap (מפת הרקע, גבול היישוב, {cnt('garden', src='o')} גינות ו־{play_o} גני שעשועים; © תורמי OpenStreetMap, ברישיון ODbL). הנתונים נאספו ב־24 וב־25 בדצמבר 2026. לא נמצאה מפה של אזורי רישום, ולכן אין אותם בפורטל.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'מועצת אזור', 'lat0': 32.0236, 'lon0': 34.8068,
    'src': {'g': 'המועצה המקומית אזור, מאתר המועצה ומהמפה שלה', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'azrkids1', 'theme': 'pp-theme', 'intro': 'azrkids-intro'},
    'code': 'AZR1', 'main': 'r', 'names': {'r': 'אזור'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'במועצת אזור',
    'introSrc': 'המידע מגיע מהמועצה המקומית אזור, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'אגף החינוך', 'rows': [
            ['טלפון', {'tel': '03-6534520'}],
            ['גני ילדים', {'tel': '03-6534521'}],
            ['שעות', 'א׳-ה׳ 08:00-15:00'],
            ['מידע', {'href': 'https://www.azor.muni.il/אגף-חינוך/', 'label': 'אגף החינוך, באתר המועצה'}],
            ['רישום', {'href': 'https://edu.onecity.co.il/edu-registration-site/intro?customerId=405650', 'label': 'רישום מקוון לגני ילדים ולכיתה א׳'}]]},
        {'t': 'המתנ"ס: צהרונים, חוגים וגיל הרך', 'rows': [
            ['טלפון', {'tel': '03-5507101'}],
            ['כתובת', 'יצחק שדה 17'],
            ['אתר', {'href': 'https://www.mka.org.il/', 'label': 'אתר המתנ"ס'}]]},
        {'t': 'מוקד המועצה', 'rows': [
            ['טלפון', {'tel': '107'}],
            ['WhatsApp', {'href': 'https://wa.me/972585577107', 'label': 'הודעה למועצה'}]]}],
        'notes': ['הפרטים נלקחו מאתר המועצה ומאתר המתנ"ס ב־24.12.2026 וב־25.12.2026. לא נמצאו מועדי רישום לתשפ״ח באתר המועצה. לפי משרד החינוך, הרישום הארצי לגני הילדים: 10.1.2027 עד 29.1.2027. הרישום לצהרונים נפרד, באתר המתנ"ס.']},
    'info': INFO, 'slug': 'azor', 'site': 'https://parentsportal.org.il/azor/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('מזכרת בתיה', 'מועצת אזור').replace('/mazkeret-batya/', '/azor/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('מזכרת בתיה', 'מועצת אזור')
rep('מפת המושבה', 'מפת היישוב')
rep('/mazkeret-batya/', '/azor/')
rep('למשל רוטשילד 10', 'למשל הרצל 10', 1)
rep('גני ילדים ומעונות יום, עם סינון לפי גיל', 'גני ילדים ומעונות יום, עם מרחק הליכה מהבית', 1)  # no ages in the council list
assert 'מזכרת' not in head and 'mazkeret' not in head
os.makedirs('azor', exist_ok=True)
open('azor/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
