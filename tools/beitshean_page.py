"""Create beit-shean/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with Beit She'an's
three JSON blocks and fixed strings.
Usage: python3 tools/beitshean_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, reg_dates_patch.py, city_text_patch.py, rishum_pages.py, make_share_images.py beit-shean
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
gard_o = cnt('garden', src='o')
shel, shel_v = cnt('shelter'), cnt('shelter', src='v')
gan_apx = sum(1 for p in gans if p.get('approx'))
gan_new = cnt('gan', src='mu')
play_all = cnt('play')
comm_v = cnt('comm', src='v')
tipa_out = cnt('tipa', out=1)
tipa_in = cnt('tipa') - tipa_out
nums = sum(len(v) for v in D['addr'].values())

SITE = 'https://bet-shean.org.il/'
GANPAGE = 'https://bet-shean.org.il/%D7%90%D7%92%D7%A3-%D7%97%D7%99%D7%A0%D7%95%D7%9A/%D7%92%D7%A0%D7%99-%D7%99%D7%9C%D7%93%D7%99%D7%9D/'
REGSYS = 'https://education.metropolinet.co.il/#/home?muniCode=9200&appId=1'
MATNAS = 'https://matnas-bs.org.il/'
gan_ph, gan_old = sum(1 for p in gans if p.get('ph')), sum(1 for p in gans if 'תשפ״ו)' in p.get('meg', ''))
gan_spage = sum(1 for p in gans if p.get('sp') and not p.get('age'))
play_t = sum(1 for p in D['pts'] if p['c'] == 'play' and 'טבלת' in p.get('t', ''))
shel_n = sum(1 for p in D['pts'] if p['c'] == 'shelter' and re.search(r'\d', p['n']))
INFO = f"""
  <p>הפורטל מרכז לתושבי בית שאן עם ילדים מלידה ועד גיל 5 את המקומות הרלוונטיים בעיר. חלק מהנתונים חסרים או משוערים, והם מפורטים כאן תחת "מה חסר".</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_all} גני ילדים, מהם {gan_sp} גני חינוך מיוחד, עם הכתובת, הגיל והזרם: ממלכתי, ממלכתי דתי או חרדי.</li>
   <li>{dc} מעונות יום ומשפחתונים בפיקוח משרד החינוך, מהם {dc_rec} מוכרים לסבסוד.</li>
   <li>{tipa_in} טיפות חלב בעיר, של כללית ומכבי, ועוד {tipa_out} ביישובים סמוכים.</li>
   <li>מתנ״ס, ספרייה עירונית, מרכז הורות וקהילה, קונסרבטוריון ומרכזים קהילתיים.</li>
   <li>{play_all} גני שעשועים, {play_t} מהם לפי טבלת העירייה מאוקטובר 2026, וגם גינות ופארקים.</li>
   <li>{shel} מקלטים ציבוריים.</li>
  </ul>
  <p>אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>כתובות הגנים והגילים לקוחים מחוברת הרישום של העירייה לתשפ״ז. חוברת לתשפ״ח לא נמצאה באתר, נכון ל־1.1.2027. הרבה גנים עברו מקום, ולכן כשהכתובת בעירייה שונה מהנקודה במשרד החינוך, מוצגת הכתובת של העירייה.</li>
   <li>{gan_old} גנים מוכרים שאינם רשמיים מופיעים רק ברשימת העירייה לתשפ״ו: מעלה יוסף, מרגלית, גן ישראל, מאיר, אביר יעקב והדסה. הכתובת והגיל שלהם לא עודכנו מאז.</li>
   <li>הגנים תמר, יער ובראשית מופיעים אצל העירייה ולא נמצאו במאגר משרד החינוך. הזרם של גן תמר לא ידוע. גן תאנה עבר לשכונת קריית רבין, והרחוב לא פורסם.</li>
   <li>ל־{gan_apx} גנים המיקום משוער, וזה מצוין בכרטיס.</li>
   <li>טלפון מוצג ל־{gan_ph} גנים, לפי רשימת העירייה לתשפ״ו. לשאר פורסם מספר נייד בלבד או מספר שנראה שגוי, והם לא הועתקו. אפשר לברר במחלקת גני הילדים, <span dir="ltr">04-6489439</span>. לגני אורנים ורותם רשום אותו מספר.</li>
   <li>ל־{gan_spage} גני החינוך המיוחד לא מוצג גיל. השיבוץ אליהם נעשה דרך ועדה, ולא ברישום הרגיל.</li>
   <li>לא מצאנו אזורי רישום באתר העירייה. לוח החופשות המוצג הוא של משרד החינוך.</li>
   <li>המקלטים לקוחים מ־GovMap ולא אומתו מול העירייה. רשימת המקלטים במפה העירונית לא נטענה כשנבדקה ב־1.1.2027. מספר מוצג רק ל־{shel_n} מקלטים, כי חלק מהמספרים ב־GovMap חוזרים בשני מקומות. בשעת חירום בדקו במוקד העירוני, 106.</li>
   <li>שבעה גני שעשועים מטבלת העירייה לא מסומנים בשמם, כי הכתובת לא נמצאה: אפרסק (העמק 814), משה שרת (509), משה שרת ליד הדואר (חיים הרצוג 500), גולדה הגדול (משה שרת 469), סוף רחוב משה שרת (399), שדרות רבין פינת מעפילי אגוז, ומרגולית. ייתכן שחלקם מוצגים במפה בלי שם.</li>
   <li>בטבלת העירייה מופיע גם גן נוף גלעד, שדרות מנחם בגין 13, עם הערה שירד מתחזוקה, ולכן הוא לא מוצג.</li>
   <li>במאגר משרד החינוך רשומים עוד מעון שיכון א׳ ומשפחתון בוטיק דיקלה. הם לא מופיעים ברשימת המעונות שבפיקוח, ולכן לא מוצגים.</li>
   <li>לחלק מהמעונות רשומה בעירייה כתובת אחרת (רשימת תשפ״ו): אוורסט, רבין, רבין שני, נויה והקטקטים, והאפרוחים של אילנית. מוצגת הכתובת של משרד החינוך. לפני הגעה בדקו בטלפון.</li>
   <li>לספרייה פורסמו שעות שונות באתר העירייה (א׳-ה׳ 9:00-19:00) ובאתר הספרייה, והמוצגות הן של הספרייה. שעות המתנ״ס לא פורסמו.</li>
   <li>שמות השכונות במפה הם נקודות ציון, בלי גבולות.</li>
  </ul>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הרישום לגני הילדים לתשפ״ח נפתח ב־10.1.2027 בשעה 8:00 ומסתיים ב־30.1.2027, לפי מערכת הרישום של העירייה. הרישום מקוון.</li>
   <li>גן שקד מיועד לדוברי ערבית, לפי חוברת הרישום. לא ידוע לפי איזה לוח חופשות הוא פועל, ולכן בררו בגן.</li>
   <li>לשכונות האקליפטוס וקריית רבין נוספו גנים חדשים ב־2026, לפי העירייה. ייתכן שלחלק מהגנים הכתובת השתנתה שוב.</li>
   <li>מעונות המתנ״ס מקבלים ילדים מגיל 3 חודשים עד 3 שנים. לבירור: <span dir="ltr">04-6060550</span>.</li>
   <li>בספרייה העירונית מתקיימת פעילות "קסם של סיפורים" לפעוטות עד גיל 3. בדקו מועדים בטלפון.</li>
   <li>לפני רישום למעון בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">משרד החינוך: מאגר מוסדות החינוך ב־data.gov.il, לגני הילדים, ומעונות יום בפיקוח ({dc}, מהם {dc_rec} מוכרים לסבסוד). עיריית בית שאן: כתובות, גילים וטלפונים של גני הילדים, {gan_new} גנים נוספים, מועד הרישום וטבלת גני המשחקים. משרד הבריאות: טיפות חלב. מתנ״ס בית שאן: פרטי המתנ״ס. GovMap, המרכז למיפוי ישראל: {nums:,} מספרי בתים, {play_v} גני שעשועים, {comm_v} מרכזים קהילתיים ו־{shel_v} מקלטים. OpenStreetMap: מפת הרקע, שמות השכונות, {play_o} גני שעשועים ו־{gard_o} גינות ופארקים; © תורמי OpenStreetMap, ברישיון ODbL. הנתונים נאספו ב־1.1.2027.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>"""

CITY = {
    'full': 'בית שאן', 'lat0': 32.4960, 'lon0': 35.4970,
    'src': {'g': 'אתר העירייה ואתר המתנ״ס', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'mu': 'עיריית בית שאן, מאתר העירייה', 'eu': 'משרד החינוך, מאגר מוסדות החינוך. הכתובת, הגיל והטלפון מאתר העירייה',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'v': 'GovMap, המרכז למיפוי ישראל',
            'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'bshkids1', 'theme': 'pp-theme', 'intro': 'bshkids-intro'},
    'code': 'BSH1', 'main': 'r', 'names': {'r': 'בית שאן'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בבית שאן',
    'introSrc': 'המידע מגיע ממשרדי הממשלה, מעיריית בית שאן, ממתנ״ס בית שאן, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מחלקת גני ילדים בעירייה', 'rows': [
            ['טלפון', {'tel': '04-6489439'}],
            ['אגף החינוך', {'tel': '04-6489416'}],
            ['כתובת', 'ירושלים הבירה 11'],
            ['רישום מקוון', {'href': REGSYS, 'label': 'מערכת הרישום של העירייה'}],
            ['מידע', {'href': GANPAGE, 'label': 'גני ילדים, באתר העירייה'}]]},
        {'t': 'חינוך מיוחד בעירייה', 'rows': [['טלפון', {'tel': '04-6489404'}]]},
        {'t': 'מתנ״ס בית שאן', 'rows': [
            ['טלפון', {'tel': '04-6060550'}],
            ['כתובת', 'שדרות הארבעה 1, אולם מופ״ת'],
            ['אתר', {'href': MATNAS, 'label': 'מתנ״ס בית שאן'}]]},
        {'t': 'טיפת חלב', 'rows': [
            ['כללית', {'tel': '04-6061200'}],
            ['מכבי', {'tel': '04-6481180'}]]},
        {'t': 'מוקד עירוני', 'rows': [['טלפון', {'tel': '106'}], ['מטלפון אחר', {'tel': '04-6587525'}]]}],
        'notes': ['']},
    'info': INFO, 'slug': 'beit-shean', 'site': 'https://parentsportal.org.il/beit-shean/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'בית שאן').replace('/kiryat-malakhi/', '/beit-shean/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'בית שאן')
rep('/kiryat-malakhi/', '/beit-shean/')
rep('למשל ויצמן 20', 'למשל שאול המלך 20', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'מלאכי' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'kiryat-malakhi' not in head
os.makedirs('beit-shean', exist_ok=True)
open('beit-shean/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
