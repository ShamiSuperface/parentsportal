"""Create mazkeret-batya/index.html from the Gedera page (shared code, with every patch so far), with Mazkeret Batya's
three JSON blocks and fixed strings.
Usage: python3 tools/mazkeretbatya_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
import json, re, sys, urllib.parse, os

SRC = 'gedera/index.html'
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

gan_new = sum(1 for p in D['pts'] if p['c'] == 'gan' and not p.get('age') and not p.get('sp'))
gan_noaddr = sum(1 for p in D['pts'] if p['c'] == 'gan' and not p.get('a'))
garden_g = cnt('garden', src='g')
INFO = f'''
  <p>הפורטל מרכז לתושבי מזכרת בתיה עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים במושבה.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_reg} גני ילדים: ממלכתיים, ממלכתיים דתיים, גני קשת, גן ברוח החינוך הדמוקרטי וגני חב"ד, ו־{gan_sp} גנים לחינוך מיוחד. לפי מערכת המפות של המועצה, עם הגילאים מרשימת הגנים לרישום לתשפ״ח.</li>
   <li>מעונות יום ומשפחתונים בפיקוח משרד החינוך.</li>
   <li>המרכז הקהילתי מפגשים והספרייה הציבורית.</li>
   <li>טיפת חלב של משרד הבריאות, ברחוב רקפת.</li>
   <li>גינות ציבוריות וגינות כלבים.</li>
   <li>גני שעשועים.</li>
   <li>מקלטים ציבוריים ומיגוניות ({shel}), לפי מערכת המפות של המועצה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הגילאים בפורטל לפי רשימת הגנים הנפתחים לרישום לתשפ״ח באתר המועצה: גן לגיל 3 (טרום טרום חובה), או גן לגילאי 4 ו־5 (טרום חובה וחובה). לפי המועצה, הרכב הגילאים בכל גן עשוי להשתנות לפי נתוני הרישום, והכתובות לפי שיבוצי תשפ״ז.</li>
   <li>{gan_new} גנים מופיעים במערכת המפות של המועצה אבל לא ברשימת הגנים לרישום לתשפ״ח, וזה מצוין בכרטיס שלהם. בדקו מול מחלקת גני הילדים.</li>
   <li>גני קשת וגן דפנה (ברוח החינוך הדמוקרטי) הם על־אזוריים: המרחק מהבית לא משמש לשיבוץ. בגני קשת יש תוכנית נוספת בתשלום חודשי.</li>
   <li>המיקום של כל גן לפי מערכת המפות של המועצה. כמה גנים נמצאים באותו מבנה, ולכן הסימונים שלהם צמודים. {'לשני גנים' if gan_noaddr == 2 else 'ל־' + str(gan_noaddr) + ' גנים'} אין כתובת במקור.</li>
   <li>ברשימת משרד החינוך אין מיקום למעונות, רק כתובת. המיקום במפה נקבע לפי מספרי הבתים במערכת המפות של המועצה. {'מעון אחד ממוקם' if dc_approx == 1 else str(dc_approx) + ' מעונות ממוקמים'} לפי הרחוב, וזה מצוין בכרטיס. מעון אחד, שהכתובת שלו לא נמצאה, מופיע רק ברשימה.</li>
   <li>"בתהליך רישוי" פירושו שהמעון עדיין לא קיבל רישיון בתוקף. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>לפי המועצה, בעת התרעה יש עד 90 שניות להיכנס למרחב מוגן. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני המועצה.</li>
   <li>חלק מגני השעשועים והגינות מגיעים מ־OpenStreetMap. ייתכן שחסרים מקומות.</li>
   <li>חיפוש הכתובת מבוסס על מספרי הבתים של המועצה. ברחובות חדשים חלק מהמספרים חסרים, ואז הפורטל מציע את מספר הבית הקרוב או את הרחוב.</li>
   <li>תורים לטיפת חלב: מוקד משרד הבריאות ‎*5400.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">המועצה המקומית מזכרת בתיה: מערכת המפות של המועצה (גבול המועצה, גני ילדים, {garden_g} גינות ציבוריות וגינות כלבים, מקלטים ומיגוניות, המרכז הקהילתי ומספרי בתים), רשימת הגנים הנפתחים לרישום לתשפ״ח, הנחיות הרישום ופרטי הקשר באתר המועצה. משרד החינוך (מעונות יום בפיקוח: {dc_e}, מהם {dc_rec} מוכרים לסבסוד), משרד הבריאות (טיפות חלב) ו־OpenStreetMap (מפת הרקע, {play_o} גני שעשועים, גינות נוספות והספרייה; © תורמי OpenStreetMap, ברישיון ODbL). הנתונים נאספו ב־19 בדצמבר 2026. במערכת המפות של המועצה אין אזורי רישום, ולכן אין אותם בפורטל.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'מזכרת בתיה', 'lat0': 31.8405, 'lon0': 34.8445,
    'src': {'g': 'המועצה המקומית מזכרת בתיה, ממערכת המפות ומאתר המועצה', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'mbkids1', 'theme': 'pp-theme', 'intro': 'mbkids-intro'},
    'code': 'MZB1', 'main': 'r', 'names': {'r': 'מזכרת בתיה'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'במזכרת בתיה',
    'introSrc': 'המידע מגיע מהמועצה המקומית מזכרת בתיה, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מדור גני ילדים, אגף החינוך', 'rows': [
            ['טלפון', {'tel': '08-9371142'}],
            ['כתובת', 'רוטשילד 37'],
            ['קבלת קהל', 'א׳-ה׳ 08:30-12:00'],
            ['רישום ושיבוץ', {'href': 'https://mazkeret-batya.muni.il/9252-2/', 'label': 'רישום לגני הילדים, באתר המועצה'}]]},
        {'t': 'אגף החינוך', 'rows': [
            ['טלפון', {'tel': '08-9371140'}],
            ['כתובת', 'רוטשילד 37'],
            ['מידע', {'href': 'https://mazkeret-batya.muni.il/שירותים-לתושב/חינוך/', 'label': 'חינוך, באתר המועצה'}]]},
        {'t': 'מחלקת הגיל הרך, מרכז קהילתי מפגשים', 'rows': [
            ['טלפון', {'tel': '08-9371003'}]]},
        {'t': 'מוקד יישובי 107', 'rows': [
            ['טלפון', {'tel': '08-9371107'}],
            ['WhatsApp', {'tel': '050-4007254'}]]}],
        'notes': ['הפרטים נלקחו מאתר המועצה ב־19.12.2026. הרישום לגני הילדים לשנת תשפ״ח: 10.1.2027 עד 31.1.2027, מקוון באתר המועצה ולפי כתובת המגורים בתעודת הזהות. הודעת השיבוץ תפורסם ב־19.5.2027. מקור: הנחיות לרישום מקוון באתר המועצה.']},
    'info': INFO, 'slug': 'mazkeret-batya', 'site': 'https://parentsportal.org.il/mazkeret-batya/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('גדרה', 'מזכרת בתיה').replace('/gedera/', '/mazkeret-batya/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('בגדרה', 'במזכרת בתיה')
rep('גדרה', 'מזכרת בתיה')
rep('/gedera/', '/mazkeret-batya/')
rep('למשל ויצמן 20', 'למשל רוטשילד 10', 1)
assert 'גדרה' not in head and 'gedera' not in head
os.makedirs('mazkeret-batya', exist_ok=True)
open('mazkeret-batya/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
