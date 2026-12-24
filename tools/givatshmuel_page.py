"""Create givat-shmuel/index.html from the Rosh HaAyin page (shared code), with Givat Shmuel's three JSON blocks and fixed strings.
Usage: python3 tools/givatshmuel_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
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
shel = cnt('shelter')
dc_g = cnt('daycare', src='g')
gan_extra = sum(1 for p in D['pts'] if p['c'] == 'gan' and 'לא ברשימת' in p.get('meg', ''))
tipa_in = sum(1 for p in D['pts'] if p['c'] == 'tipa' and not p.get('out'))

INFO = f'''
  <p>הפורטל מרכז לתושבי גבעת שמואל עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_reg} גני ילדים עירוניים, ממלכתיים וממלכתיים דתיים, ו־{gan_sp} גנים לחינוך מיוחד. לפי רשימת הגנים בחוברת הרישום של העירייה לתשפ״ז ולפי מפת העירייה.</li>
   <li>מעונות יום ומשפחתונים בפיקוח משרד החינוך, ועוד {dc_g} מעונות שמופיעים רק במפת העירייה.</li>
   <li>המתנ״ס ושלוחותיו, מרכז התרבות והספרייה העירונית.</li>
   <li>טיפות חלב: {tipa_in} תחנות בעיר, של משרד הבריאות ושל מכבי, ותחנות סמוכות בבני ברק ובפתח תקווה, לפי משרד הבריאות.</li>
   <li>גינות ציבוריות ופארקים.</li>
   <li>גני שעשועים.</li>
   <li>מקלטים ציבוריים ({shel}), לפי רשימת העירייה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>אין בפורטל סינון לפי גיל. שלב הגיל של כל גן (טרום טרום חובה, טרום חובה או חובה) משתנה משנה לשנה, ובמפת העירייה ובחוברת הרישום הוא לא תואם. בגבעת שמואל לא בוחרים גן: השיבוץ נעשה לפי אזור הרישום, וההודעה נשלחת בחודש יוני.</li>
   <li>מיקום הגנים לפי מפת העירייה. {gan_apx} גנים שלא מופיעים בה ממוקמים לפי הכתובת בחוברת, וזה מצוין בכרטיס. {gan_extra} גנים מופיעים במפת העירייה ולא בחוברת לתשפ״ז, ומסומנים כך בכרטיס.</li>
   <li>ברשימת משרד החינוך אין מיקום למעונות, רק כתובת. המיקום נקבע לפי מפת העירייה, ואם המעון לא מופיע בה, לפי מספרי הבתים של העירייה. {dc_approx} מעונות ממוקמים לפי מספר בית סמוך או לפי הרחוב, וזה מצוין בכרטיס.</li>
   <li>"בתהליך רישוי" פירושו שהמעון עדיין לא קיבל רישיון בתוקף. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>המקלטים לפי רשימת המקלטים הציבוריים באתר העירייה. ברשימה יש שמות, כתובות וגודל, בלי תאריך עדכון. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
   <li>הגינות וגני השעשועים מגיעים מ־OpenStreetMap. במפת העירייה אין גינות וגני שעשועים, ולכן ייתכן שחסרים מקומות, בעיקר גני שעשועים בתוך גינות.</li>
   <li>תורים לטיפת חלב: מוקד משרד הבריאות ‎*5400.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">עיריית גבעת שמואל: מפת העירייה (מוסדות חינוך ומספרי בתים), רשימת גני הילדים בחוברת הרישום לתשפ״ז, רשימת המקלטים הציבוריים ופרטי הקשר של אגף החינוך. משרד החינוך (מעונות יום בפיקוח: {dc_e}, מהם {dc_rec} מוכרים לסבסוד), משרד הבריאות (טיפות חלב) ו־OpenStreetMap (גבול העיר ומפת הרקע, גינות, {play_o} גני שעשועים, המתנ״ס, מרכז התרבות והספרייה; © תורמי OpenStreetMap, ברישיון ODbL). הנתונים נאספו ב־19 בדצמבר 2026. במפת העירייה אין אזורי רישום לגנים, ולכן אין אותם בפורטל.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'גבעת שמואל', 'lat0': 32.078, 'lon0': 34.8517,
    'src': {'g': 'עיריית גבעת שמואל, ממפת העירייה ומאתר העירייה', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'gskids1', 'theme': 'pp-theme', 'intro': 'gskids-intro'},
    'code': 'GSH1', 'main': 'r', 'names': {'r': 'גבעת שמואל'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בגבעת שמואל',
    'introSrc': 'המידע מגיע מעיריית גבעת שמואל, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מחלקת גני ילדים, אגף החינוך', 'rows': [
            ['טלפון', {'tel': '03-5310558'}],
            ['מזכירות המחלקה', {'tel': '03-5319299'}],
            ['מידע', {'href': 'https://www.givat-shmuel.muni.il/קדם-יסודי/', 'label': 'מחלקת גני ילדים, באתר העירייה'}],
            ['רישום', {'href': 'https://www.givat-shmuel.muni.il/duplicated-1639498404/', 'label': 'רישום לגני הילדים, באתר העירייה'}]]},
        {'t': 'מדור לידה עד 3', 'rows': [
            ['טלפון', {'tel': '03-5319233'}],
            ['מידע', {'href': 'https://www.givat-shmuel.muni.il/מדור-לידה-עד-3/', 'label': 'מדור לידה עד 3, באתר העירייה'}]]},
        {'t': 'מחלקת חינוך מיוחד', 'rows': [
            ['טלפון', {'tel': '03-5319290'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ומחוברת הרישום לתשפ״ז ב־19.12.2026. רישום לגני הילדים מתבצע באתר העירייה, כל שנה מחדש. הרישום לתשפ״ז היה מ־19.1.2026 עד 8.2.2026. מועדי הרישום של העירייה לתשפ״ח עוד לא פורסמו. לפי משרד החינוך, הרישום הארצי לתשפ״ח מתקיים מ־10.1.2027 עד 29.1.2027. רישום לצהרונים דרך המתנ״ס, אחרי קבלת השיבוץ.']},
    'info': INFO, 'slug': 'givat-shmuel', 'site': 'https://parentsportal.org.il/givat-shmuel/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('ראש העין', 'גבעת שמואל').replace('/rosh-haayin/', '/givat-shmuel/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('בראש העין', 'בגבעת שמואל')
rep('ראש העין', 'גבעת שמואל')
rep('/rosh-haayin/', '/givat-shmuel/')
rep('למשל שבזי 10', 'למשל הזיתים 20', 1)
# no age data in Givat Shmuel, so the first feature line does not promise an age filter (as in Yehud)
rep('גני ילדים ומעונות יום, עם סינון לפי גיל', 'גני ילדים ומעונות יום, עם מרחק הליכה מהבית', 1)
assert 'ראש העין' not in head and 'rosh-haayin' not in head, [m.start() for m in re.finditer('rosh-haayin|ראש העין', head)]
os.makedirs('givat-shmuel', exist_ok=True)
open('givat-shmuel/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
