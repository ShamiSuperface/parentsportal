"""Create or-akiva/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with Or Akiva's
three JSON blocks and fixed strings.
Usage: python3 tools/orakiva_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, reg_dates_patch.py, city_text_patch.py, rishum_pages.py, make_share_images.py or-akiva
and sync_cities.py."""
import json, re, sys, urllib.parse, os

SRC = 'kiryat-malakhi/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
gans = [p for p in D['pts'] if p['c'] == 'gan']
gan_all, gan_sp = len(gans), sum(1 for p in gans if p.get('sp'))
gan_noage = sum(1 for p in gans if not p.get('age') and not p.get('sp'))
dc, dc_rec = cnt('daycare'), cnt('daycare', rec=1)
dc_ap = sum(1 for p in D['pts'] if p['c'] == 'daycare' and p.get('approx'))
assert sum(1 for p in D['pts'] if p['c'] == 'tipa' and not p.get('out')) == 2 and cnt('tipa') == 4
play_g, play_v = cnt('play', src='g'), cnt('play', src='v')
assert play_g + play_v == cnt('play')
gard_g, gard_o, gard_v = (cnt('garden', src=k) for k in 'gov')
bins = sum(1 for p in D['pts'] if p['c'] == 'shelter' and 'מיגונית' in p['n'])
shel = cnt('shelter') - bins
assert (shel, bins) == (23, 6)
nums = sum(len(v) for v in D['addr'].values())

SITE = 'https://www.orakiva.muni.il/'
q = lambda p: SITE + urllib.parse.quote(p) + '/'
MATNAS = 'https://www.matnasoa.org.il/'
INFO = f'''
  <p>הפורטל מרכז לתושבי אור עקיבא עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר. חלק מהנתונים חסרים או משוערים, והם מפורטים כאן תחת "מה חסר".</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_all} גני ילדים, מהם {gan_sp} גני חינוך מיוחד, עם הזרם של כל גן: ממלכתי, ממלכתי דתי או חרדי.</li>
   <li>{dc} מעונות יום ומשפחתונים בפיקוח משרד החינוך.</li>
   <li>מתנ״ס, ספרייה עירונית, המרכז לגיל הרך ומרכזים קהילתיים.</li>
   <li>2 טיפות חלב בעיר, ועוד שתיים סמוכות: בג׳סר א־זרקא ובבנימינה.</li>
   <li>גני שעשועים, גינות, פארקים ו־{gard_g} גינות כלבים.</li>
   <li>{shel} מקלטים ציבוריים ו־{bins} מיגוניות, לפי העירייה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>ל־{gan_noage} גנים לא מוצג גיל, כי במפת העירייה הם רשומים כגנים משולבים או בלי שלב. גם בגני החינוך המיוחד לא מוצג גיל.</li>
   <li>ברוב הגנים העירייה מפרסמת רחוב או שכונה בלי מספר בית. המיקום על המפה הוא לפי העירייה. גן כינור לא מופיע במפה שלה, והמיקום שלו משוער לפי משרד החינוך.</li>
   <li>לגנים ארז, עורבני וכינור לא מצאנו טלפון. פנו למחלקת גני ילדים, 04-6108821.</li>
   <li>ארבעה גנים (רימון, רותם, האלון ושחף) מופיעים רק במפת העירייה, ולא ברשימה שבאתר שלה או במאגר משרד החינוך. ייתכן שנסגרו או ששמם השתנה, ולכן הם לא מוצגים.</li>
   <li>לחלק מהגנים בשכונת אור ים הזרם באתר העירייה שונה מהזרם במאגר משרד החינוך (פלמינגו, כנרית ושלדג). מוצג הזרם של משרד החינוך. לפני רישום בדקו מול העירייה.</li>
   <li>{dc_ap} מעונות ממוקמים במקום משוער, וזה מצוין בכרטיס.</li>
   <li>במאגר משרד החינוך רשומים עוד חמישה מעונות שלא מופיעים ברשימת המעונות שבפיקוח, ולכן הם לא מוצגים.</li>
   <li>לא מצאנו מפה או רשימה של אזורי הרישום, ולכן לא מוצג אזור לפי כתובת.</li>
   <li>לא מצאנו לוח חופשות עירוני. הלוח המוצג הוא של משרד החינוך.</li>
   <li>המקלטים המשותפים בבנייני מגורים לא מוצגים, כי הם לא מיועדים לכלל הציבור.</li>
  </ul>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הגיל בכרטיס הגן הוא לפי השלב במפת העירייה: טרום חובה לגילי 3 עד 4, וחובה לגיל 5. ההרכב יכול להשתנות משנה לשנה.</li>
   <li>צהרוני הגנים הם של המתנ״ס. לפי הלוח שלו לתשפ״ז, ב־13 עד 15.4.2027 הצהרון פועל במתכונת קייטנה, ומי שרשום לצהרון נשאר בה עד 16:00. בפורים ובחול המועד פסח אין צהרון.</li>
   <li>המרכז לגיל הרך, הכרמל 10, נותן טיפולים התפתחותיים מלידה עד גיל 6: ריפוי בעיסוק, פיזיותרפיה, קלינאות תקשורת וטיפול רגשי. לפי העירייה הוא מוכר על ידי משרד הבריאות.</li>
   <li>בספרייה העירונית יש מתחם משחק להורים ולילדים, בתשלום ובהרשמה מראש. הימים משתנים, ולכן בדקו באתר המתנ״ס.</li>
   <li>"בתהליך רישוי" פירושו שהמעון עדיין לא קיבל רישיון בתוקף. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">עיריית אור עקיבא: מהמפה המקוונת, מיקום הגנים, {play_g} גני שעשועים, {gard_g} גינות כלבים, מקלטים, מיגוניות, שכונות, גבול העיר ומספרי בתים; מאתר העירייה, רשימת הגנים, טלפונים ופרטי קשר. מתנ״ס אור עקיבא: שעות, חוגים וצהרונים. משרד החינוך: מעונות יום בפיקוח ({dc}, מהם {dc_rec} מוכרים לסבסוד) ומאגר מוסדות החינוך ב־data.gov.il, לזרם ולחינוך מיוחד. משרד הבריאות: טיפות חלב. GovMap, המרכז למיפוי ישראל: השלמה של מספרי בתים ({nums:,} בסך הכול), {gard_v} גינות, גן שעשועים אחד ומיקום של מרכזים קהילתיים. OpenStreetMap: מפת הרקע ו־{gard_o} גינות ופארקים; © תורמי OpenStreetMap, ברישיון ODbL. הנתונים נאספו ב־31.12.2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''
assert play_v == 1

CITY = {
    'full': 'אור עקיבא', 'lat0': 32.5030, 'lon0': 34.9210,
    'src': {'g': 'עיריית אור עקיבא, ממפת העירייה, מאתר העירייה ומאתר המתנ״ס', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'e2': 'משרד החינוך, מאגר מוסדות החינוך', 'v': 'GovMap, המרכז למיפוי ישראל',
            'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'oakkids1', 'theme': 'pp-theme', 'intro': 'oakkids-intro'},
    'code': 'OAK1', 'main': 'r', 'names': {'r': 'אור עקיבא'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'באור עקיבא',
    'introSrc': 'המידע מגיע מעיריית אור עקיבא, ממשרדי הממשלה, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מחלקת גני ילדים, אגף החינוך', 'rows': [
            ['טלפון', {'tel': '04-6108821'}],
            ['טלפון נוסף', {'tel': '073-2170500'}],
            ['כתובת', 'שדרות הנשיא ויצמן 25'],
            ['גני ילדים', {'href': q('גני-ילדים'), 'label': 'עמוד גני הילדים, באתר העירייה'}],
            ['רשימת הגנים', {'href': SITE + '224', 'label': 'רשימת גני הילדים, באתר העירייה'}]]},
        {'t': 'המרכז לגיל הרך', 'rows': [
            ['טלפון', {'tel': '073-2170555'}],
            ['כתובת', 'הכרמל 10'],
            ['מידע', {'href': q('הגיל-הרך'), 'label': 'הגיל הרך, באתר העירייה'}]]},
        {'t': 'שירות פסיכולוגי חינוכי', 'rows': [
            ['טלפון', {'tel': '073-2170520'}],
            ['כתובת', 'הגלבוע 2']]},
        {'t': 'המרכז לילד ולמשפחה', 'rows': [
            ['טלפון', {'tel': '077-4200481'}],
            ['כתובת', 'בלפור 12']]},
        {'t': 'מתנ״ס אור עקיבא, צהרונים וחוגים', 'rows': [
            ['טלפון', {'tel': '04-6361340'}],
            ['כתובת', 'רוטשילד 1'],
            ['אתר', {'href': MATNAS, 'label': 'צהרונים, חוגים ולוח חופשות'}]]},
        {'t': 'מוקד עירוני', 'rows': [
            ['טלפון', {'tel': '04-6108847'}],
            ['קיצור', {'ltr': '*2106'}],
            ['מרכזיית העירייה', {'tel': '04-6108800'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ומאתר המתנ״ס ב־31.12.2026.']},
    'info': INFO, 'slug': 'or-akiva', 'site': 'https://parentsportal.org.il/or-akiva/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'אור עקיבא').replace('/kiryat-malakhi/', '/or-akiva/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'אור עקיבא')
rep('/kiryat-malakhi/', '/or-akiva/')
rep('למשל ויצמן 20', 'למשל הרצל 24', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'מלאכי' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'kiryat-malakhi' not in head
os.makedirs('or-akiva', exist_ok=True)
open('or-akiva/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
