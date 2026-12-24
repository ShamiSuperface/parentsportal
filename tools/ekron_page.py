"""Create kiryat-ekron/index.html from the Gedera page (shared code), with Kiryat Ekron's three JSON blocks and fixed strings.
Usage: python3 tools/ekron_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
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
tipa_out = cnt('tipa', out=1)
tipa_in = cnt('tipa') - tipa_out
tipa_txt = ('תחנה אחת ביישוב' if tipa_in == 1 else f'{tipa_in} תחנות ביישוב') + (f', ו־{tipa_out} תחנות סמוכות מחוץ ליישוב' if tipa_out > 1 else ', ותחנה סמוכה מחוץ ליישוב' if tipa_out else '')
gan_noinfo = 'בגן אחד' if sum(1 for p in D['pts'] if p['c'] == 'gan' and not p.get('meg')) == 1 else 'בכמה גנים'
dc_apx_txt = f' {dc_approx} מעונות ממוקמים לפי מספר בית סמוך או לפי הרחוב, וזה מצוין בכרטיס.' if dc_approx else ''
play_o = cnt('play', src='o')
shel = cnt('shelter')

INFO = f'''
  <p>הפורטל מרכז לתושבי קריית עקרון עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים ביישוב.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_reg} גני ילדים של המועצה, ממלכתיים וממלכתיים דתיים (חמ"ד), ו־{gan_sp} גנים לחינוך מיוחד. לפי רשימת גני הילדים ומפת מיקום הגנים באתר המועצה.</li>
   <li>מעונות יום ומשפחתונים בפיקוח משרד החינוך ({dc_e}).</li>
   <li>המתנ"ס והמרכז לגיל הרך של המועצה.</li>
   <li>טיפות חלב: {tipa_txt}, לפי משרד הבריאות.</li>
   <li>גינות ציבוריות ופארקים.</li>
   <li>גני שעשועים.</li>
   <li>מקלטים ציבוריים ({shel}), לפי מפת המקלטים של המועצה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הגילאים לפי "רמת הגיל" ברשימת המועצה: טרום טרום חובה (גיל 3), וגני טרום חובה וחובה משולבים (גיל 4 עד 5). {gan_noinfo} ברשימה אין זרם ורמת גיל, ולכן הוא מוצג בלי גיל.</li>
   <li>המיקום של כל גן לפי מפת מיקום הגנים של המועצה. כמה גנים נמצאים באותו מבנה, ולכן הסימונים שלהם צמודים.</li>
   <li>ברשימת משרד החינוך אין מיקום למעונות, רק כתובת. המיקום במפה נקבע לפי חיפוש הכתובות של GovMap.{dc_apx_txt}</li>
   <li>"בתהליך רישוי" פירושו שהמעון עדיין לא קיבל רישיון בתוקף. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>המקלטים לפי מפת המקלטים הציבוריים באתר המועצה. מקלטים בבניינים משותפים, שהמועצה מפרטת ברשימה נפרדת, לא מסומנים. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני המועצה.</li>
   <li>המיקום של המרכז לגיל הרך משוער, לפי הרחוב בלבד (הלבונה), כי באתר המועצה אין מספר בית.</li>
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
  <p class="note">אתר המועצה המקומית קריית עקרון: רשימת גני הילדים, מפת מיקום הגנים, מפת המקלטים הציבוריים, ופרטי הקשר של אגף החינוך. משרד החינוך (מעונות יום בפיקוח: {dc_e}, מהם {dc_rec} מוכרים לסבסוד), משרד הבריאות (טיפות חלב), GovMap (איתור כתובות) ו־OpenStreetMap (גבול המועצה ומפת הרקע, גינות ו־{play_o} גני שעשועים; © תורמי OpenStreetMap, ברישיון ODbL). הנתונים נאספו ב־19 בדצמבר 2026. למועצה אין מערכת מפות ציבורית עם אזורי רישום, ולכן אין בפורטל אזורי רישום.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'קריית עקרון', 'lat0': 31.8615, 'lon0': 34.8235,
    'src': {'g': 'המועצה המקומית קריית עקרון, מאתר המועצה', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'ekkids1', 'theme': 'pp-theme', 'intro': 'ekkids-intro'},
    'code': 'EKR1', 'main': 'r', 'names': {'r': 'קריית עקרון'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בקריית עקרון',
    'introSrc': 'המידע מגיע מהמועצה המקומית קריית עקרון, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'אגף החינוך', 'rows': [
            ['טלפון', {'tel': '08-6228860'}],
            ['קבלת קהל', 'א׳-ה׳ 08:30-12:30, ד׳ גם 16:00-17:30'],
            ['כתובת', 'רחוב משה ליבי'],
            ['מידע', {'href': 'https://www.kiryat-ekron.muni.il/מחלקת-החינוך/', 'label': 'אגף החינוך, באתר המועצה'}],
            ['גני הילדים', {'href': 'https://www.kiryat-ekron.muni.il/רשימת-גני-ילדים', 'label': 'רשימת גני הילדים, באתר המועצה'}],
            ['רישום', {'href': 'https://education.metropolinet.co.il/#/home?muniCode=469&appId=1', 'label': 'רישום מקוון למוסדות החינוך'}]]},
        {'t': 'המועצה המקומית', 'rows': [
            ['טלפון', {'tel': '08-6228870'}],
            ['כתובת', 'הרצל 44'],
            ['שעות', 'א׳-ד׳ 08:00-16:00, ה׳ 08:00-14:00. קבלת קהל ד׳ 16:00-18:00'],
            ['מוקד', {'tel': '106'}]]},
        {'t': 'מתנ"ס', 'rows': [
            ['אתר', {'href': 'https://www.shavshevet.org.il/', 'label': 'אתר המתנ"ס'}]]}],
        'notes': ['הפרטים נלקחו מאתר המועצה ב־19.12.2026. בעמוד הרישום של המועצה מופיע גם הטלפון 08-6118291 של אגף החינוך. הרישום לגני הילדים לתשפ״ז התקיים מ־19.1.2026 עד 8.2.2026, מקוון. מועדי הרישום של המועצה לתשפ״ח עוד לא פורסמו באתר המועצה. לפי משרד החינוך, הרישום הארצי לתשפ״ח מתקיים מ־10.1.2027 עד 29.1.2027. בדקו באתר המועצה לפני הרישום.']},
    'info': INFO, 'slug': 'kiryat-ekron', 'site': 'https://parentsportal.org.il/kiryat-ekron/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('גדרה', 'קריית עקרון').replace('/gedera/', '/kiryat-ekron/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('בגדרה', 'בקריית עקרון')
rep('מפת המושבה', 'מפת היישוב')
rep('גדרה', 'קריית עקרון')
rep('/gedera/', '/kiryat-ekron/')
rep('למשל ויצמן 20', 'למשל הרצל 20', 1)
assert 'גדרה' not in head and 'gedera' not in head and 'מושבה' not in head, [m.start() for m in re.finditer('gedera|גדרה|מושבה', head)]
os.makedirs('kiryat-ekron', exist_ok=True)
open('kiryat-ekron/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
