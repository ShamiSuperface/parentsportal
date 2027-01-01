"""Create maalot-tarshiha/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with Ma'alot-Tarshiha's
three JSON blocks and fixed strings.
Usage: python3 tools/maalot_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, reg_dates_patch.py, city_text_patch.py, rishum_pages.py, make_share_images.py maalot-tarshiha
and sync_cities.py."""
import collections, json, re, sys, urllib.parse, os

SRC = 'kiryat-malakhi/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
gans = [p for p in D['pts'] if p['c'] == 'gan']
gan_all, gan_sp = len(gans), sum(1 for p in gans if p.get('sp'))
gan_noage = sum(1 for p in gans if not p.get('age') and not p.get('sp'))
arab = sum(1 for p in gans if 'ערבי' in p.get('meg', ''))
only = [p['n'][3:] for p in gans if p['src'] == 'e2']
dc, dc_rec = cnt('daycare'), cnt('daycare', rec=1)
play_o, play_v = cnt('play', src='o'), cnt('play', src='v')
gard_o, gard_v = cnt('garden', src='o'), cnt('garden', src='v')
sh_g, sh_v = cnt('shelter', src='g'), cnt('shelter', src='v')
tipa = sum(1 for p in D['pts'] if p['c'] == 'tipa' and not p.get('out'))
tipa_out = cnt('tipa') - tipa
nums = sum(len(v) for v in D['addr'].values())
NOPT = 12   # municipal shelters without a point, printed by the build script
assert sorted(only) == sorted(['תמר', 'רקפת', 'אורן', 'כלנית', 'ציפורן'])

SITE = 'https://www.maltar.org.il/'
Q = lambda s: SITE + urllib.parse.quote(s) + '/'
LIST, REGN, DEPT, CENT = Q('מוסדות-והחינוך-בעיר'), SITE + 'duplicated-1704121823/', Q('מחלקת-הגיל-הרך'), Q('המרכז-לגיל-הרך')
SYS = 'https://education.metropolinet.co.il/#home?muniCode=1063&appId=1'
MAT = 'https://www.matnas-mal-tar.org.il/'
INFO = f'''
  <p>הפורטל מרכז לתושבי מעלות ותרשיחא עם ילדים מלידה ועד גיל 5 את המקומות הרלוונטיים בעיר. חלק מהנתונים חסרים או משוערים, והם מפורטים כאן תחת "מה חסר".</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_all} גני ילדים, מהם {gan_sp} גני חינוך מיוחד, עם הזרם של כל גן. {arab} גנים שייכים לחינוך הערבי, בתרשיחא.</li>
   <li>{dc} מעונות יום בפיקוח משרד החינוך, במעלות ובתרשיחא.</li>
   <li>{tipa} טיפות חלב בעיר, ועוד {tipa_out} תחנות סמוכות במעיליא, במעונה ובכפר ורדים. תחנה שסגורה זמנית מסומנת בכרטיס.</li>
   <li>מתנ״סים, המרכז לגיל הרך ושני סניפים של הספרייה העירונית.</li>
   <li>גני שעשועים, גינות ופארקים.</li>
   <li>{sh_g + sh_v} מקלטים ציבוריים: {sh_g} מרשימת העירייה ועוד {sh_v} ממפת GovMap.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>שני לוחות חופשות</h3>
  <p>במעלות פועלים גנים של החינוך העברי ובתרשיחא גנים של החינוך הערבי, וימי החופשה שלהם שונים. בלוח החופשות בוחרים את הלוח המתאים. לא מצאנו לוח עירוני עדכני, ולכן שני הלוחות הם של משרד החינוך.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>רשימת הגנים באתר העירייה לא מציינת שנה, ולכן ייתכנו בה שינויים. לפני רישום בדקו מול מחלקת הגיל הרך, 04-9578837.</li>
   <li>{len(only)} גנים רשומים כפעילים במשרד החינוך, אבל לא מופיעים ברשימת העירייה, והדבר מצוין בכרטיס: {", ".join(only)}.</li>
   <li>ל־{gan_noage} גנים לא מוצג גיל, כי הוא לא כתוב במקור או שכתוב רק "דו גילאי". גם בגני החינוך המיוחד לא מוצג גיל.</li>
   <li>העירייה משבצת לפי אזורי רישום, אבל לא מצאנו מפה או טבלה שלהם, ולכן לא מוצג אזור לפי כתובת.</li>
   <li>ברוב הגנים בתרשיחא העירייה מפרסמת רחוב בלי מספר בית. המיקום נלקח ממפת GovMap, וכשהמקורות סותרים הוא מסומן כמשוער. לגן וולדורף לא פורסם רחוב, והנקודה שלו היא במרכז תרשיחא.</li>
   <li>במעון ניצנים משרד החינוך רושם את הכתובת שדרות הנשיא הרצוג 5, ובאתר המתנ״ס כתוב מספר 84. בדקו מול המעון, 04-8664841.</li>
   <li>העירייה לא מפרסמת רשימה של גני שעשועים. המקומות לקוחים ממפות כלליות, ולרובם אין שם.</li>
   <li>רשימת המקלטים של העירייה היא מ־2021. {NOPT} מקלטים ממנה לא מוצגים, כי אין להם כתובת מדויקת, ובהם מקלטים באזור התעשייה ובתרשיחא. המקלטים בבתי הספר לא מוצגים. בשעת חירום בדקו מול המוקד העירוני, 106.</li>
   <li>שמות השכונות במפה הם נקודות ציון, בלי גבולות.</li>
  </ul>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הגיל בכרטיס הגן הוא לפי השלב ברשימת העירייה: טרום חובה לגילי 3 ו־4, וחובה לגיל 5.</li>
   <li>לפי העירייה, במעלות הגנים פועלים בימים א׳ עד ו׳, ובתרשיחא בימים ב׳ עד ו׳. טרום חובה עד 14:00 וחובה עד 16:00. ביום ו׳ במעלות מסיימים ב־12:00 בגני החובה וב־12:45 בטרום חובה.</li>
   <li>צהרון "ניצנים" בגני טרום חובה פועל מ־14:00 עד 16:00, ונפתח עם 22 נרשמים לפחות. את הבקשה מציינים כבר בטופס הרישום לגן.</li>
   <li>כשיש יותר מ־35 נרשמים לגן, השיבוץ הוא לפי תאריך ושעת הרישום. מי שנרשמים אחרי המועד משובצים על בסיס מקום פנוי.</li>
   <li>המרכז לגיל הרך בהארזים 1 מפעיל קו ייעוץ טלפוני להורים וטיפולים לילדים עד גיל 6, גם בהסדר דרך קופות החולים.</li>
   <li>שעות מעון ניצנים לפי המתנ״ס: א׳ עד ה׳ 7:00 עד 16:00, ו׳ 7:00 עד 13:00.</li>
   <li>לפני רישום למעון בדקו מחיר, זמינות מקום וסטטוס רישוי עדכני.</li>
   <li>בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">עיריית מעלות-תרשיחא: רשימות הגנים, טלפונים, פרטי קשר ורשימת המקלטים, מאתר העירייה. המרכז הקהילתי מעלות תרשיחא והספרייה העירונית: מתנ״סים, ספריות ושעות. משרד החינוך: מעונות יום בפיקוח ({dc}, מהם {dc_rec} מוכרים לסבסוד) ומאגר מוסדות החינוך ב־data.gov.il, לזרם ולחלק מהמיקומים. משרד הבריאות: טיפות חלב. GovMap, המרכז למיפוי ישראל: {nums:,} מספרי בתים, {play_v} גני שעשועים, {gard_v} גינות, {sh_v} מקלטים ושמות השכונות. OpenStreetMap: מפת הרקע, {play_o} גני שעשועים ו־{gard_o} גינות ופארקים; © תורמי OpenStreetMap, ברישיון ODbL. הנתונים נאספו ב־1.1.2027.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'מעלות-תרשיחא', 'lat0': 33.0150, 'lon0': 35.2780,
    'src': {'g': 'עיריית מעלות-תרשיחא והמרכז הקהילתי, מהאתרים שלהם', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'e2': 'משרד החינוך, מאגר מוסדות החינוך', 'v': 'GovMap, המרכז למיפוי ישראל',
            'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'mltkids1', 'theme': 'pp-theme', 'intro': 'mltkids-intro'},
    'code': 'MLT1', 'main': 'r', 'names': {'r': 'מעלות-תרשיחא'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'במעלות-תרשיחא',
    'introSrc': 'המידע מגיע מעיריית מעלות-תרשיחא, ממשרדי הממשלה, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'רישום לגני ילדים, מחלקת הגיל הרך', 'rows': [
            ['טלפון', {'tel': '04-9578837'}],
            ['טלפון נוסף', {'tel': '04-9578805'}],
            ['אגף החינוך', {'tel': '04-9578939'}],
            ['רישום מקוון', {'href': SYS, 'label': 'מערכת הרישום'}],
            ['הנחיות הרישום', {'href': REGN, 'label': 'רישום לגנים, באתר העירייה'}],
            ['שעות הגנים', {'href': DEPT, 'label': 'מחלקת הגיל הרך, באתר העירייה'}],
            ['רשימת הגנים', {'href': LIST, 'label': 'מוסדות החינוך, באתר העירייה'}]]},
        {'t': 'המרכז לגיל הרך, לידה עד 6', 'rows': [
            ['טלפון', {'tel': '04-6851800'}],
            ['כתובת', 'הארזים 1'],
            ['פרטים', {'href': CENT, 'label': 'המרכז לגיל הרך, באתר העירייה'}]]},
        {'t': 'המרכז הקהילתי מעלות תרשיחא', 'rows': [
            ['מתנ״ס גרס', {'tel': '04-8185832'}],
            ['מתנ״ס לדור ודור', {'tel': '04-6078421'}],
            ['אתר', {'href': MAT, 'label': 'חוגים, אירועים ומעונות'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ומאתר המרכז הקהילתי ב־1.1.2027.']},
    'info': INFO, 'slug': 'maalot-tarshiha', 'site': 'https://parentsportal.org.il/maalot-tarshiha/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'מעלות-תרשיחא').replace('/kiryat-malakhi/', '/maalot-tarshiha/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'מעלות-תרשיחא')
rep('/kiryat-malakhi/', '/maalot-tarshiha/')
rep('למשל ויצמן 20', 'למשל בן גוריון 4', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'מלאכי' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'kiryat-malakhi' not in head
os.makedirs('maalot-tarshiha', exist_ok=True)
open('maalot-tarshiha/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
