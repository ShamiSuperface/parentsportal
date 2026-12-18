"""Create ganei-tikva/index.html from the Rosh HaAyin page (shared code), with Ganei Tikva's three JSON blocks and fixed strings.
Usage: python3 tools/ganeitikva_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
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


tipa_line = 'טיפות חלב: ' + ('תחנה אחת בעיר' if in_tipa == 1 else f'{in_tipa} תחנות בעיר') + (f', וגם תחנות סמוכות ב{heb_list(out_tipa)}.' if out_tipa else ', לפי משרד הבריאות.')

INFO = f'''
  <p>הפורטל מרכז לתושבי גני תקווה עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_reg} גני ילדים עירוניים לשנת תשפ״ז, לפי רשימת אזורי הרישום באתר העירייה, עם גילאי כל גן.</li>
   <li>מעונות יום ומשפחתונים בפיקוח משרד החינוך.</li>
   <li>מרכזים קהילתיים, ספרייה ומוסדות תרבות.</li>
   <li>{tipa_line}</li>
   <li>גינות ציבוריות ופארקים.</li>
   <li>גני שעשועים.</li>
   <li>מרחבים מוגנים ציבוריים ({shel}), לפי רשימת העירייה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>רוב הגנים בעיר דו־גיליים, וההרכב הגילאי של כל גן נקבע בסוף תקופת הרישום. הגילאים בפורטל הם של שנת תשפ״ז, לפי אתר העירייה.</li>
   <li>הרישום לגנים לפי אזורי רישום, שנקבעים לפי רשימת רחובות לכל בית ספר. בכרטיס של כל גן מופיע אזור הרישום שלו. גני ממלכתי דתי והגנים ברוח החינוך המונטסורי פתוחים לכמה אזורים. את רשימת הרחובות המלאה תמצאו באתר העירייה.</li>
   <li>המיקום של כל גן נקבע לפי הכתובת ברשימת העירייה ולפי GovMap. כמה גנים נמצאים באותו מתחם, ולכן הסימונים שלהם צמודים.</li>
   <li>ברשימת משרד החינוך אין מיקום למעונות, רק כתובת. המיקום במפה נקבע לפי חיפוש הכתובות של GovMap. {dc_approx} מעונות ממוקמים לפי מספר בית סמוך, וזה מצוין בכרטיס.</li>
   <li>"בתהליך רישוי" פירושו שהמעון עדיין לא קיבל רישיון בתוקף. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>המרחבים המוגנים לפי רשימת העירייה מ־23.3.2026. ברשימה יש רק כתובות, ולכן חלק מהמרחבים ממוקמים לפי הרחוב או הפינה, וזה מצוין בכרטיס. המרחבים במרכזי המסחר (צים אורבן, המרכז המסחרי בהרי יהודה) לא מסומנים במפה, כי אין להם כתובת ברשימה. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
   <li>הגינות וגני השעשועים מגיעים מ־OpenStreetMap. ייתכן שחסרים מקומות, בעיקר גני שעשועים בתוך גינות.</li>
   <li>תורים לטיפת חלב: מוקד משרד הבריאות ‎*5400.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">אתר עיריית גני תקווה: רשימת גני הילדים ואזורי הרישום לתשפ״ז, רשימת המרחבים המוגנים, רשימת המעונות, פרטי קשר ומועדי רישום. משרד החינוך (מעונות יום בפיקוח: {dc_e}, מהם {dc_rec} מוכרים לסבסוד), משרד הבריאות (טיפות חלב), GovMap (איתור כתובות, מיקום גנים ומרכזים קהילתיים) ו־OpenStreetMap (גבול העיר ומפת הרקע, גינות, {play_o} גני שעשועים וספרייה; © תורמי OpenStreetMap, ברישיון ODbL). הנתונים נאספו ב־18 בדצמבר 2026. מפת הרקע מ־3 בדצמבר 2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'גני תקווה', 'lat0': 32.0632, 'lon0': 34.8755,
    'src': {'g': 'עיריית גני תקווה, מאתר העירייה', 'gm': 'GovMap, מערכת המפות הממשלתית', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'gtkids1', 'theme': 'pp-theme', 'intro': 'gtkids-intro'},
    'code': 'GTK1', 'main': 'r', 'names': {'r': 'גני תקווה'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בגני תקווה',
    'introSrc': 'המידע מגיע מעיריית גני תקווה, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'אגף החינוך והנוער, עיריית גני תקווה', 'rows': [
            ['טלפון', {'tel': '073-3611111'}],
            ['שלוחה', '4 (חינוך)'],
            ['כתובת', 'הקישון 20'],
            ['מידע', {'href': 'https://www.ganeytikva.org.il/108/', 'label': 'גני הילדים, באתר העירייה'}]]},
        {'t': 'רישום לגני ילדים', 'rows': [
            ['רישום לתשפ״ח', '10.1.2027 עד 29.1.2027, מקוון באתר הרישום של העירייה'],
            ['מידע', {'href': 'https://www.ganeytikva.org.il/315/', 'label': 'רישום לגני הילדים, באתר העירייה'}],
            ['אזורי רישום', {'href': 'https://www.ganeytikva.org.il/1423/', 'label': 'רשימת הרחובות לכל אזור'}]]},
        {'t': 'מדור הגיל הרך, לידה עד שלוש (מעונות יום)', 'rows': [
            ['טלפון', {'tel': '073-3611210'}],
            ['מידע', {'href': 'https://www.ganeytikva.org.il/850/', 'label': 'גיל הרך לידה עד שלוש, באתר העירייה'}]]},
        {'t': 'המוקד העירוני 106', 'rows': [
            ['טלפון', {'tel': '*3358'}],
            ['וואטסאפ', {'ltr': '050-4880111'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ב־18.12.2026. לפי אתר העירייה, הרישום לגני הילדים לשנת תשפ״ח מתקיים בין 10.1.2027 ל־29.1.2027, באופן מקוון. ילדים בגילאי 3 עד 5 שכבר לומדים בגן צריכים להירשם מחדש בכל שנה. הודעת השיבוץ תפורסם במהלך יולי 2027.']},
    'info': INFO, 'slug': 'ganei-tikva', 'site': 'https://parentsportal.org.il/ganei-tikva/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('ראש העין', 'גני תקווה').replace('/rosh-haayin/', '/ganei-tikva/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('בראש העין', 'בגני תקווה')
rep('ראש העין', 'גני תקווה')
rep('/rosh-haayin/', '/ganei-tikva/')
rep('למשל שבזי 10', 'למשל הגליל 22', 1)
assert 'ראש העין' not in head and 'rosh-haayin' not in head, [m.start() for m in re.finditer('rosh-haayin|ראש העין', head)]
os.makedirs('ganei-tikva', exist_ok=True)
open('ganei-tikva/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
