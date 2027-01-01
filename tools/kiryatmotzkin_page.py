"""Create kiryat-motzkin/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with Kiryat Motzkin's
three JSON blocks and fixed strings.
Usage: python3 tools/kiryatmotzkin_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, reg_dates_patch.py, rishum_pages.py, city_text_patch.py, big_pages.py, make_share_images.py kiryat-motzkin
and sync_cities.py."""
import json, re, sys, urllib.parse, os

SRC = 'kiryat-malakhi/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
gans = [p for p in D['pts'] if p['c'] == 'gan']
gan_all, gan_sp = len(gans), cnt('gan', sp=1)
gan_noage = sum(1 for p in gans if not p.get('age') and not p.get('sp'))
gan_noaddr = sum(1 for p in gans if not p.get('a'))
gan_approx = sum(1 for p in gans if p.get('approx'))
gan_aft = sum(1 for p in gans if p.get('aft'))
dc, dc_rec = cnt('daycare'), cnt('daycare', rec=1)
dc_approx = sum(1 for p in D['pts'] if p['c'] == 'daycare' and p.get('approx'))
parks = sum(1 for p in D['pts'] if p['c'] == 'garden' and p['src'] == 'g' and p['n'] != 'חי פארק')
play_g, play_o, play_v = (cnt('play', src=k) for k in 'gov')
gard_o, gard_v = cnt('garden', src='o'), cnt('garden', src='v')
shel = cnt('shelter')
assert (gan_all, dc, parks, shel, cnt('tipa'), cnt('tipa', out=1)) == (80, 17, 23, 26, 7, 6)
assert gard_v == 1
nums = sum(len(v) for v in D['addr'].values())
print('gans', gan_all, 'special', gan_sp, 'no age', gan_noage, 'no address', gan_noaddr, 'approx', gan_approx, 'afternoon', gan_aft, 'daycares', dc, dc_rec, dc_approx)

SITE = 'https://www.kiryat-motzkin.muni.il/'
q = lambda p: SITE + urllib.parse.quote(p) + '/'
MATNAS = 'https://www.mozkin.org.il/'
INFO = f'''
  <p>הפורטל מרכז לתושבי קריית מוצקין עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר. חלק מהנתונים חסרים או משוערים, והם מפורטים כאן תחת "מה חסר".</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_all} גני ילדים, מהם {gan_sp} גני חינוך מיוחד, עם הזרם וסמל המוסד של כל גן.</li>
   <li>{dc} מעונות יום בפיקוח משרד החינוך.</li>
   <li>מתנ״סים, הספרייה העירונית ומשחכייף, מרכז ההעשרה לגיל הרך שבספרייה.</li>
   <li>טיפת חלב אחת בעיר, ועוד 6 סמוכות: בקריית ביאליק, בקריית ים ובחיפה.</li>
   <li>{parks} הפארקים שברשימת העירייה עם המתקנים שבהם, ועוד גינות וגני שעשועים ממפות אחרות.</li>
   <li>{shel} מקלטים ציבוריים, מרשימת העירייה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>הגילים והכתובות של הגנים נלקחו מרשימת הנגישות של מוסדות העירייה, שאין בה תאריך. ההרכב יכול להשתנות משנה לשנה, ולכן בדקו מול מחלקת גני ילדים לפני רישום.</li>
   <li>ל־{gan_noage} גנים רגילים לא מצאנו גיל, ול־{gan_noaddr} גנים לא מצאנו כתובת. גם בגני החינוך המיוחד לא מוצג גיל.</li>
   <li>לא מצאנו רשימת טלפונים של הגנים. פנו למחלקת גני ילדים, 04-8780294.</li>
   <li>{gan_approx} גנים ו־{dc_approx} מעונות ממוקמים במקום משוער, וזה מצוין בכרטיס.</li>
   <li>שני גנים נקראים בשם אחד במאגר משרד החינוך ובשם אחר אצל העירייה: דקל (גבירצמן) וברק (שטייר). ההתאמה היא לפי הכתובת והזרם, והיא משוערת.</li>
   <li>חמישה גנים (אלון א׳, יקינטון, נרקיס, פירס ב׳ ותאנה) מופיעים ברשימת העירייה אבל לא במאגר משרד החינוך. ייתכן שנסגרו או ששמם השתנה, ולכן הם לא מוצגים.</li>
   <li>שלושה מעונות רשומים במאגר משרד החינוך אבל לא ברשימת המעונות שבפיקוח, ולכן הם לא מוצגים.</li>
   <li>לא מצאנו מפה או רשימה של אזורי הרישום, ולכן לא מוצג אזור לפי כתובת.</li>
   <li>לא מצאנו לוח חופשות עירוני. הלוח המוצג הוא של משרד החינוך.</li>
   <li>המקלטים ממוקמים לפי הכתובת שברשימת העירייה, ולא לפי מפה.</li>
  </ul>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הגיל בכרטיס הגן הוא לפי השלב ברשימת העירייה: צעירים לגיל 3, טרום חובה לגיל 4 וחובה לגיל 5.</li>
   <li>צהרונים: ב־{gan_aft} גנים מצוין צהרון של רשת המתנ״סים, לפי הרשימה שלה לתשפ״ח. המחיר ברשימה הוא 1,040 ש״ח לחודש.</li>
   <li>קבלת הקהל במחלקת גני ילדים היא בתיאום מראש בלבד.</li>
   <li>לפני רישום למעון בדקו מחיר, זמינות מקום ורישיון עדכני.</li>
   <li>לא מצוין אם המקלטים נגישים או פתוחים בשגרה. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
   <li>תורים לטיפת חלב: מוקד משרד הבריאות ‎*5400.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">משרד החינוך: מאגר מוסדות החינוך ב־data.gov.il ({gan_all} גנים) ומעונות יום בפיקוח ({dc}, מהם {dc_rec} מוכרים לסבסוד). עיריית קריית מוצקין: גיל וכתובת של הגנים (רשימת הנגישות), {parks} פארקים, {shel} מקלטים, הספרייה ופרטי הקשר. רשת המתנ״סים: צהרוני הגנים ופרטי הקשר. משרד הבריאות: טיפות חלב. GovMap, המרכז למיפוי ישראל: {nums:,} מספרי בתים, שמות השכונות, מיקום רוב הגנים, {play_v} גני שעשועים וגינה אחת. OpenStreetMap: גבול העיר, מפת הרקע, {gard_o} גינות ו־{play_o} גני שעשועים; © תורמי OpenStreetMap, ברישיון ODbL. הנתונים נאספו ב־31.12.2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'קריית מוצקין', 'lat0': 32.8405, 'lon0': 35.0820,
    'src': {'g': 'עיריית קריית מוצקין', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'e2': 'משרד החינוך, מאגר מוסדות החינוך', 'v': 'GovMap, המרכז למיפוי ישראל',
            'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'kmzkids1', 'theme': 'pp-theme', 'intro': 'kmzkids-intro'},
    'code': 'KMZ1', 'main': 'r', 'names': {'r': 'קריית מוצקין'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בקריית מוצקין',
    'introSrc': 'המידע מגיע מעיריית קריית מוצקין, ממשרדי הממשלה, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מחלקת גני ילדים', 'rows': [
            ['טלפון', {'tel': '04-8780294'}],
            ['רישום', {'tel': '04-8780120'}],
            ['קבלת קהל, בתיאום מראש', 'א׳, ב׳, ה׳ 08:00-12:30 | ד׳ 08:00-12:00, 16:00-18:00'],
            ['כתובת', 'שדרות בן גוריון 80'],
            ['אתר', {'href': q('מחלקת-גני-ילדים'), 'label': 'מחלקת גני ילדים, באתר העירייה'}]]},
        {'t': 'חינוך מיוחד', 'rows': [
            ['טלפון', {'tel': '04-8780291'}],
            ['טלפון נוסף', {'tel': '04-9874401'}],
            ['קבלת קהל, בתיאום מראש', 'א׳-ה׳ 08:30-12:30']]},
        {'t': 'השירות הפסיכולוגי החינוכי', 'rows': [
            ['טלפון', {'tel': '04-8780248'}],
            ['טלפון נוסף', {'tel': '04-8702236'}],
            ['שעות', 'א׳-ה׳ 08:00-13:00'],
            ['כתובת', 'רנ"ס 22']]},
        {'t': 'צהרונים וחוגים, רשת המתנ״סים', 'rows': [
            ['טלפון', {'tel': '04-8306666'}],
            ['שעות', '08:00-16:00'],
            ['כתובת', 'מורדי הגטאות 17'],
            ['אתר', {'href': MATNAS, 'label': 'אתר רשת המתנ״סים'}]]},
        {'t': 'המוקד העירוני', 'rows': [
            ['טלפון', {'tel': '04-8780900'}],
            ['WhatsApp', {'href': 'https://wa.me/972542223352', 'label': '054-2223352'}],
            ['שעות', '24 שעות ביממה']]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ומאתר רשת המתנ״סים ב־31.12.2026.']},
    'info': INFO, 'slug': 'kiryat-motzkin', 'site': 'https://parentsportal.org.il/kiryat-motzkin/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'קריית מוצקין').replace('/kiryat-malakhi/', '/kiryat-motzkin/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'קריית מוצקין')
rep('/kiryat-malakhi/', '/kiryat-motzkin/')
rep('למשל ויצמן 20', 'למשל קדיש לוז 10', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'מלאכי' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'kiryat-malakhi' not in head
os.makedirs('kiryat-motzkin', exist_ok=True)
open('kiryat-motzkin/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
