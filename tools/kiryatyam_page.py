"""Create kiryat-yam/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with Kiryat Yam's
three JSON blocks and fixed strings.
Usage: python3 tools/kiryatyam_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, reg_dates_patch.py, city_text_patch.py, rishum_pages.py, make_share_images.py kiryat-yam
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
gan_noph, gan_ap = sum(1 for p in gans if not p.get('ph')), sum(1 for p in gans if p.get('approx'))
gan_aft = sum(1 for p in gans if p.get('aft'))
dc, dc_rec = cnt('daycare'), cnt('daycare', rec=1)
assert sum(1 for p in D['pts'] if p['c'] == 'daycare' and p.get('approx')) == 1   # the About text says "one daycare"
assert sum(1 for p in D['pts'] if p['c'] == 'tipa' and not p.get('out')) == 2 and cnt('tipa') == 6
play_g, play_o, play_v = (cnt('play', src=k) for k in 'gov')
gard_g, gard_o = cnt('garden', src='g'), cnt('garden', src='o')
assert play_o == 1 and play_g + play_o + play_v == cnt('play') and gard_g + gard_o == cnt('garden')
assert cnt('gan', src='e2') == 5 and gan_noage == 4 and cnt('comm') == 4
bins = sum(1 for p in D['pts'] if p['c'] == 'shelter' and 'מיגונית' in p['n'])
shel = cnt('shelter') - bins
assert (shel, bins) == (26, 30)
nums = sum(len(v) for v in D['addr'].values())

SITE = 'https://www.kiryat-yam.muni.il/'
q = lambda p: SITE + urllib.parse.quote(p) + '/'
MATNAS = 'https://www.matnasky.com/'
INFO = f'''
  <p>הפורטל מרכז לתושבי קריית ים עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר. חלק מהנתונים חסרים או משוערים, והם מפורטים כאן תחת "מה חסר".</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_all} גני ילדים, מהם {gan_sp} גני חינוך מיוחד, עם הגיל והזרם לפי רשימת העירייה לתשפ״ז.</li>
   <li>אזור הרישום לפי כתובת, בנפרד לטרום חובה ולחובה, לפי טבלת הרחובות של העירייה.</li>
   <li>{dc} מעונות יום ומשפחתונים בפיקוח משרד החינוך.</li>
   <li>3 מרכזים קהילתיים והספרייה העירונית.</li>
   <li>2 טיפות חלב בעיר, ועוד 4 סמוכות: בקריית ביאליק, בקריית מוצקין ובחיפה.</li>
   <li>גני שעשועים, גינות ופארקים.</li>
   <li>{shel} מקלטים ציבוריים ו־{bins} מיגוניות, לפי העירייה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>ל־{gan_noph} גנים לא מוצג טלפון. ברוב הגנים העירייה מפרסמת מספר בן 7 ספרות בלי קידומת, ולא הצלחנו לאמת אותה. פנו למדור הגיל הרך, <span dir="ltr" style="white-space:nowrap">04-8789773</span>.</li>
   <li>5 גנים (צור שלום, בייבי לנד 4, רפאל, בית מרדכי ואסתר, וגן יסמין של החינוך המיוחד) מופיעים רק במאגר משרד החינוך ולא ברשימת העירייה. לכן אין להם כתובת, גיל או טלפון.</li>
   <li>גם בגני החינוך המיוחד לא מוצג גיל.</li>
   <li>{gan_ap} גנים ומעון אחד ממוקמים במקום משוער, וזה מצוין בכרטיס.</li>
   <li>בטבלת אזורי הרישום יש רחובות בלי גן: שדרות ויצמן, ביל״ו, התקומה וסמטת הקוממיות, ובגני חובה גם חלק מהבתים בפנחס ספיר, בהנרייטה סולד וביעקב נמרי. בכתובות האלה לא מוצג אזור, או מוצג רק אחד מהשניים.</li>
   <li>גן חצב מופיע בטבלת האזורים אבל לא ברשימת הגנים, ולכן הוא לא מוצג. גן יסמין לגיל חובה מופיע ברשימה אבל לא בטבלה.</li>
   <li>במאגר משרד החינוך רשומים עוד שני מעונות שלא מופיעים ברשימת המעונות שבפיקוח, ולכן הם לא מוצגים.</li>
   <li>לא מצאנו לוח חופשות עירוני. הלוח המוצג הוא של משרד החינוך.</li>
   <li>גני שעשועים שבתוך חצרות בתי ספר לא מוצגים.</li>
  </ul>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>אזורי הרישום הם של תשפ״ז, ויכולים להשתנות בתשפ״ח. האזור על המפה חושב מטבלת הרחובות, ולכן הגבולות שלו משוערים. הקובע הוא השיבוץ של העירייה.</li>
   <li>שם האזור הוא שם הגנים שהכתובת משויכת אליהם. הגנים אתרוג, אדווה, אגם, זית, תאנה וגפן מקבלים מכל העיר.</li>
   <li>הגיל בכרטיס הגן הוא לפי הרשימה של העירייה: טרום חובה לגילי 3 עד 4, וחובה לגיל 5. ההרכב יכול להשתנות משנה לשנה.</li>
   <li>צהרונים: ב־{gan_aft} גנים מצוין צהרון של רשת המתנ״סים, לפי הרשימה לתשפ״ז. צהרון נפתח רק כשיש מספיק נרשמים.</li>
   <li>לפי העירייה, צריך להירשם מחדש גם לילד שכבר לומד בגן עירוני.</li>
   <li>לפני רישום למעון בדקו מחיר, זמינות מקום ורישיון עדכני.</li>
   <li>בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">עיריית קריית ים: מאתר העירייה, רשימת הגנים וטבלת אזורי הרישום לתשפ״ז, רשימת המקלטים (אפריל 2026) ופרטי הקשר; מהמפה המקוונת, מיקום של חלק מהגנים, {play_g} גני שעשועים, {gard_g} גינות, מקלטים, מיגוניות, שכונות, גבול העיר ומספרי בתים. רשת המתנ״סים: מרכזים קהילתיים וצהרונים. משרד החינוך: מעונות יום בפיקוח ({dc}, מהם {dc_rec} מוכרים לסבסוד) ומאגר מוסדות החינוך ב־data.gov.il, לזרם, לסמל ולמיקום. משרד הבריאות: טיפות חלב. GovMap, המרכז למיפוי ישראל: השלמה של מספרי בתים ({nums:,} בסך הכול) ו־{play_v} גני שעשועים. OpenStreetMap: מפת הרקע, {gard_o} גינות ופארקים וגן שעשועים אחד; © תורמי OpenStreetMap, ברישיון ODbL. הנתונים נאספו ב־31.12.2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'קריית ים', 'lat0': 32.8480, 'lon0': 35.0720,
    'src': {'g': 'עיריית קריית ים, מאתר העירייה, מהמפה שלה ומאתר רשת המתנ״סים', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'e2': 'משרד החינוך, מאגר מוסדות החינוך', 'v': 'GovMap, המרכז למיפוי ישראל',
            'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'kymkids1', 'theme': 'pp-theme', 'intro': 'kymkids-intro'},
    'code': 'KYM1', 'main': 'r', 'names': {'r': 'קריית ים'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום', 't': 'אזור רישום, טרום חובה', 'h': 'אזור רישום, חובה'},
    'zoneLabel': {'t': 'טרום חובה', 'h': 'חובה'},
    'inCity': 'בקריית ים',
    'introSrc': 'המידע מגיע מעיריית קריית ים, ממשרדי הממשלה, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מדור הגיל הרך, אגף החינוך', 'rows': [
            ['טלפון', {'tel': '04-8789773'}],
            ['טלפון נוסף', {'tel': '04-8789772'}],
            ['מוקד רישום', {'tel': '072-2457314'}],
            ['שעות המוקד', 'א׳-ה׳ 08:00-16:00'],
            ['קבלת קהל', 'א׳-ה׳ 08:30-13:00. ביום ג׳ אחר הצהריים בתיאום מראש'],
            ['רישום לגנים', {'href': SITE + '333/', 'label': 'רישום לגני ילדים, באתר העירייה'}],
            ['אזורי רישום', {'href': q('649-1785842126-אזורי-רישום'), 'label': 'טבלת אזורי הרישום לתשפ״ז, באתר העירייה'}],
            ['רשימת הגנים', {'href': q('רשימת-גני-ילדים-תשפז'), 'label': 'רשימת גני הילדים לתשפ״ז, באתר העירייה'}]]},
        {'t': 'חינוך מיוחד בגיל הרך', 'rows': [
            ['טלפון', {'tel': '04-8789819'}]]},
        {'t': 'לידה עד שלוש ומעונות יום', 'rows': [
            ['טלפון', {'tel': '04-8809068'}],
            ['מידע', {'href': SITE + 'daycares/', 'label': 'מעונות יום, באתר העירייה'}]]},
        {'t': 'רשת המתנ״סים, צהרונים וחוגים', 'rows': [
            ['טלפון', {'tel': '04-8750678'}],
            ['אתר', {'href': MATNAS, 'label': 'צהרונים וחוגים, באתר רשת המתנ״סים'}]]},
        {'t': 'מרכז להורים וילדים בגיל הרך', 'rows': [
            ['טלפון', {'tel': '04-8751360'}]]},
        {'t': 'שירות פסיכולוגי חינוכי', 'rows': [
            ['טלפון', {'tel': '04-8751909'}],
            ['כתובת', 'ההסתדרות 13']]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ומאתר רשת המתנ״סים ב־31.12.2026.']},
    'info': INFO, 'slug': 'kiryat-yam', 'site': 'https://parentsportal.org.il/kiryat-yam/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'קריית ים').replace('/kiryat-malakhi/', '/kiryat-yam/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'קריית ים')
rep('/kiryat-malakhi/', '/kiryat-yam/')
rep('למשל ויצמן 20', 'למשל אגוזים 7', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'מלאכי' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'kiryat-malakhi' not in head
os.makedirs('kiryat-yam', exist_ok=True)
open('kiryat-yam/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
