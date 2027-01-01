"""Create migdal-haemek/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with Migdal HaEmek's
three JSON blocks and fixed strings.
Usage: python3 tools/migdalhaemek_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, reg_dates_patch.py, city_text_patch.py, rishum_pages.py, make_share_images.py migdal-haemek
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
dc, dc_rec = cnt('daycare'), cnt('daycare', rec=1)
play_o, play_v = cnt('play', src='o'), cnt('play', src='v')
gard_o, gard_v = cnt('garden', src='o'), cnt('garden', src='v')
shel, shel_m, shel_v = cnt('shelter'), cnt('shelter', src='mk'), cnt('shelter', src='v')
shel_apx = sum(1 for p in D['pts'] if p['c'] == 'shelter' and p.get('approx'))
gan_apx = sum(1 for p in gans if p.get('approx'))
gan_adr, gan_new = sum(1 for p in gans if p.get('a')), cnt('gan', src='mu')
play_all, play_adr = cnt('play'), sum(1 for p in D['pts'] if p['c'] == 'play' and p.get('a'))
play_mu = cnt('play', src='mu')
comm_v = cnt('comm', src='v')
tipa_out = cnt('tipa', out=1)
tipa_in = cnt('tipa') - tipa_out
nums = sum(len(v) for v in D['addr'].values())

SITE = 'https://www.migdal-haemeq.muni.il/'
GANPAGE = SITE + 'Education/Pages/KinderGardens.aspx'
REGSYS = 'https://edu.onecity.co.il/edu-registration-site/intro?customerId=508740'
MATNAS = 'https://www.matnasmh.org.il/'
INFO = f'''
  <p>הפורטל מרכז לתושבי מגדל העמק עם ילדים מלידה ועד גיל 5 את המקומות הרלוונטיים בעיר. חלק מהנתונים חסרים או משוערים, והם מפורטים כאן תחת "מה חסר".</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_all} גני ילדים, מהם {gan_sp} גני חינוך מיוחד, עם הזרם של כל גן: ממלכתי, ממלכתי דתי או חרדי.</li>
   <li>{dc} מעונות יום ומשפחתונים בפיקוח משרד החינוך, מהם {dc_rec} מוכרים לסבסוד.</li>
   <li>{tipa_in} טיפות חלב בעיר, של משרד הבריאות, כללית ומכבי, ועוד {tipa_out} ביישובים סמוכים.</li>
   <li>מתנ״ס, משחקייה, מרכז לגיל הרך, ספרייה עירונית ומרכזים קהילתיים.</li>
   <li>{play_all} גני שעשועים, ל־{play_adr} מהם שם, כתובת ומספר מתקנים לפי העירייה, וגם גינות, פארקים וגינת כלבים.</li>
   <li>{shel} מקלטים ציבוריים.</li>
  </ul>
  <p>אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>גיל וטלפון של גני הילדים לא מפורסמים אצל העירייה או במאגר משרד החינוך. כתובת יש ל־{gan_adr} מתוך {gan_all} גנים, אלה שברשימת העירייה. הרשימה לא נושאת תאריך.</li>
   <li>{gan_new} גנים מופיעים רק ברשימת העירייה ולא נמצאו במאגר המשרד: דרורים, יסמין, מרגנית, חרוב ונורית. לפני רישום בדקו מול העירייה שהם פעילים.</li>
   <li>ל־{gan_apx} גנים המיקום משוער, וזה מצוין בכרטיס. גן לביא רשום בעירייה בכתובת העצמאות 214, שלא נמצאה ברחוב, ולכן הוא מוצג בנקודה של משרד החינוך ובלי כתובת.</li>
   <li>העירייה עוד לא פרסמה מועד רישום לתשפ״ח, נכון ל־1.1.2027. הרישום לגנים הוא לפי אזורים, אבל לא מצאנו את חלוקת האזורים. לוח החופשות המוצג הוא של משרד החינוך.</li>
   <li>רשימת המקלטים לקוחה ברובה מאתר miklat.co.il (עודכן במרץ 2026), שמציין כמקור את פיקוד העורף ואת הרשויות המקומיות. לא אימתנו אותה מול העירייה. ל־{shel_apx} מקלטים המיקום משוער, ומקלט 11 ברחוב הנפח ומקלט 87 ברחוב הצאלון לא מוצגים במפה, כי לא נמצא להם מיקום בעיר. בשעת חירום בדקו במוקד העירוני, 106.</li>
   <li>במאגר משרד החינוך רשומים עוד שלושה מעונות, שניים בשם "צעצועים שמחים" ומעון מצפה. הם לא מופיעים ברשימת המעונות שבפיקוח, ולכן לא מוצגים.</li>
   <li>באתר המתנ״ס מופיע מעון שבלול נוף העמק, ברחוב חבצלת 21. ברשימת משרד החינוך רשום במקומו מעון שבלול מצפה, ברחוב אחד העם 1, וזה המוצג. לבירור: <span dir="ltr">04-6054050</span>.</li>
   <li>לכוכב הילדים מופיעות באתר המתנ״ס שתי כתובות: זבולון 29 וחיים ויצמן 3. מוצגת זבולון 29. לפני הגעה בדקו בטלפון.</li>
   <li>טבלת גני השעשועים של העירייה היא מיוני 2024. {play_mu} גני שעשועים מופיעים בה ולא במפות, ולכן רובם מוצגים ליד הכתובת ולא במקום המדויק. {play_all - play_adr} גני שעשועים מופיעים רק במפות, וייתכן שחלקם הם אותם מקומות בשם אחר.</li>
   <li>שמות השכונות במפה הם נקודות ציון, בלי גבולות.</li>
  </ul>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הרישום הארצי לגני הילדים לתשפ״ח מתקיים מ־10.1.2027 עד 29.1.2027, לפי משרד החינוך. העירייה יכולה לקבוע מועד אחר.</li>
   <li>צריך להירשם מחדש בכל שנה, גם ילד שממשיך באותו גן. בקשת העברה מוגשת רק בתקופת הרישום, לפי העירייה.</li>
   <li>בעיר יש גנים מורחבים, עם יום לימודים ארוך וקייטנות בחופשות. לפי פרסום העירייה לתשפ״ו: חצב, חורש, לוטם, תמר ושושן לטרום חובה, ויסמין, רקפת, חרוב וסחלב לחובה, בתשלום של 1,000 ש״ח לחודש. בדקו מול העירייה מה המצב לתשפ״ח.</li>
   <li>מעונות שבלול של המתנ״ס מקבלים ילדים מגיל 3 חודשים עד 3 שנים, בימים א׳-ה׳ 7:00-16:00 וביום ו׳ 7:00-12:45, לפי אתר המתנ״ס.</li>
   <li>משחקיית ילדודס במתנ״ס מיועדת לילדים עד גיל 6, ופתוחה בימים ב׳ וד׳ 16:00-19:00.</li>
   <li>רחובות שהשם שלהם השתנה אפשר לחפש גם בשם הישן, למשל הגפן והרב עובדיה יוסף.</li>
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
  <p class="note">משרד החינוך: מאגר מוסדות החינוך ב־data.gov.il, לגני הילדים, ומעונות יום בפיקוח ({dc}, מהם {dc_rec} מוכרים לסבסוד). עיריית מגדל העמק: כתובות של {gan_adr} גני ילדים, {gan_new} גנים נוספים, פרטי הרישום, וטבלת גני השעשועים מ־16.6.2024. משרד הבריאות: טיפות חלב. מתנ״ס מגדל העמק: מרכזים קהילתיים, טלפונים ושעות. GovMap, המרכז למיפוי ישראל: {nums:,} מספרי בתים, {play_v} גני שעשועים, {gard_v} גינות, {comm_v} מרכזים קהילתיים, {shel_v} מקלטים ושמות השכונות. miklat.co.il: {shel_m} מקלטים. OpenStreetMap: מפת הרקע, {play_o} גני שעשועים ו־{gard_o} גינות ופארקים; © תורמי OpenStreetMap, ברישיון ODbL. הנתונים נאספו ב־1.1.2027.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'מגדל העמק', 'lat0': 32.6775, 'lon0': 35.2405,
    'src': {'g': 'מתנ״ס מגדל העמק, מאתר המתנ״ס', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'mu': 'עיריית מגדל העמק, מאתר העירייה', 'eu': 'משרד החינוך, מאגר מוסדות החינוך. הכתובת מאתר העירייה',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'e2': 'משרד החינוך, מאגר מוסדות החינוך', 'v': 'GovMap, המרכז למיפוי ישראל',
            'mk': 'אתר miklat.co.il, מרץ 2026. לא אומת מול העירייה',
            'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'mhekids1', 'theme': 'pp-theme', 'intro': 'mhekids-intro'},
    'code': 'MHE1', 'main': 'r', 'names': {'r': 'מגדל העמק'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'במגדל העמק',
    'introSrc': 'המידע מגיע ממשרדי הממשלה, מעיריית מגדל העמק, ממתנ״ס מגדל העמק, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מדור גני ילדים בעירייה', 'rows': [
            ['טלפון', {'tel': '04-6443080'}],
            ['טלפון נוסף', {'tel': '04-6507790'}],
            ['קבלת קהל', 'א׳ 08:00-12:00, 16:00-18:00 | ב׳ 13:00-16:00 | ג׳-ה׳ 08:00-12:00'],
            ['כתובת', 'ניצנים 39, קומה 2'],
            ['רישום מקוון', {'href': REGSYS, 'label': 'מערכת הרישום של העירייה'}],
            ['מידע', {'href': GANPAGE, 'label': 'גני ילדים, באתר העירייה'}]]},
        {'t': 'חינוך מיוחד בעירייה', 'rows': [
            ['טלפון', {'tel': '04-6507793'}],
            ['טלפון נוסף', {'tel': '04-6507789'}]]},
        {'t': 'צהרונים, "מותק של צהרון"', 'rows': [
            ['המתנ״ס', {'tel': '04-6417009'}],
            ['אתר', {'href': MATNAS, 'label': 'מתנ״ס מגדל העמק'}]]},
        {'t': 'מתנ״ס מגדל העמק', 'rows': [
            ['טלפון', {'tel': '04-6417001'}],
            ['שעות', 'א׳-ד׳ 08:00-19:00 | ה׳ 08:00-13:00'],
            ['כתובת', 'רמת יזרעאל 5']]},
        {'t': 'מרכז לגיל הרך והתפתחות הילד', 'rows': [
            ['כוכב הילדים', {'tel': '04-6540082'}],
            ['טלפון נוסף', {'tel': '04-6541184'}],
            ['כתובת', 'זבולון 29']]},
        {'t': 'מוקד עירוני', 'rows': [['טלפון', {'tel': '106'}]]}],
        'notes': ['']},
    'info': INFO, 'slug': 'migdal-haemek', 'site': 'https://parentsportal.org.il/migdal-haemek/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'מגדל העמק').replace('/kiryat-malakhi/', '/migdal-haemek/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'מגדל העמק')
rep('/kiryat-malakhi/', '/migdal-haemek/')
rep('גני ילדים ומעונות יום, עם סינון לפי גיל', 'גני ילדים ומעונות יום, עם סינון לפי זרם', 1)
rep('למשל ויצמן 20', 'למשל הנשיאים 20', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'מלאכי' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'kiryat-malakhi' not in head
os.makedirs('migdal-haemek', exist_ok=True)
open('migdal-haemek/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
