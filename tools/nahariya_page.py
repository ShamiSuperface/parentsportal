"""Create nahariya/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with Nahariya's
three JSON blocks and fixed strings.
Usage: python3 tools/nahariya_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, reg_dates_patch.py, city_text_patch.py, rishum_pages.py, make_share_images.py nahariya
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
gan_reg = cnt('gan', src='e2')
gan_reg_reg = sum(1 for p in gans if p['src'] == 'e2' and not p.get('sp'))
dc, dc_rec = cnt('daycare'), cnt('daycare', rec=1)
play_o, play_v, play_g = (cnt('play', src=q) for q in 'ovg')
gard_o, gard_v, gard_g = (cnt('garden', src=q) for q in 'ovg')
bins = sum(1 for p in D['pts'] if p['c'] == 'shelter' and p['n'].startswith('מיגונית'))
shel = cnt('shelter') - bins
SH_ALL, BIN_ALL, PL_ALL = 163, 144, 61   # rows in the municipal lists
assert gan_all - gan_reg == 101
nums = sum(len(v) for v in D['addr'].values())

SITE = 'https://www.nahariya.muni.il/'
REGPDF = SITE + 'uploads/n/1798366993.5347.pdf'
MKN = 'https://www.mkn.org.il/'
INFO = f'''
  <p>הפורטל מרכז לתושבי נהריה עם ילדים מלידה ועד גיל 5 את המקומות הרלוונטיים בעיר. חלק מהנתונים חסרים או משוערים, והם מפורטים כאן תחת "מה חסר".</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_all} גני ילדים, מהם {gan_sp} גני חינוך מיוחד, עם הגיל, הטלפון והזרם של כל גן.</li>
   <li>{dc} מעונות יום ומשפחתונים בפיקוח משרד החינוך, מהם {dc_rec} מוכרים לסבסוד.</li>
   <li>שתי טיפות חלב בעיר, ועוד שלוש ביישובים הסמוכים.</li>
   <li>המרכז לגיל הרך, מרכזים קהילתיים והספרייה העירונית.</li>
   <li>{play_o + play_v + play_g} גני שעשועים, וגם פארקים, טיילות, גינות וגינות כלבים.</li>
   <li>{shel} מקלטים, עם המספר שלהם, ו־{bins} מיגוניות, לפי העירייה.</li>
  </ul>
  <p>אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>העירייה משבצת לגן לפי אזורי רישום, אבל לא מצאנו מפה או טבלה שלהם, ולכן לא מוצג אזור לפי כתובת.</li>
   <li>{gan_reg} גנים רשומים כפעילים במשרד החינוך, אבל לא מופיעים ברשימת העירייה. בכרטיס שלהם זה כתוב, והגיל והטלפון חסרים. לפני רישום בדקו מול מחלקת גני הילדים, 04‑9879856.</li>
   <li>בגני החינוך המיוחד לא מוצג גיל.</li>
   <li>ברשימת העירייה גן שוהם הוא ממלכתי דתי, ובמשרד החינוך הוא ממלכתי. מוצג הזרם שלפי העירייה, וכדאי לברר לפני הרישום.</li>
   <li>לחלק מהגנים יש במשרד החינוך מיקום רחוק מהכתובת שבאתר העירייה. הכתובת המוצגת היא של העירייה.</li>
   <li>{SH_ALL - shel} מקלטים של בתי ספר ו־{BIN_ALL - bins} מיגוניות לא מוצגים, כי לפי התיאור של העירייה אי אפשר לקבוע היכן בדיוק הם. <a href="{SITE}913/" rel="noopener noreferrer">רשימת המקלטים המלאה</a> ו<a href="{SITE}1001/" rel="noopener noreferrer">רשימת המיגוניות המלאה</a> נמצאות באתר העירייה.</li>
   <li>לגני שעשועים רבים אין שם. ברשימה העירונית יש {PL_ALL} גנים ציבוריים עם מתקנים, ולחלקם אין בה כתובת מדויקת, ולכן השם שלהם לא מופיע במפה.</li>
   <li>סימון נגישות מוצג רק בגני שעשועים שהעירייה ציינה כמונגשים, לפי רשימה מ־2024. גן בלי סימון אינו בהכרח לא נגיש.</li>
   <li>את שעות הפתיחה של הספרייה לא מצאנו.</li>
   <li>לא מצאנו לוח חופשות עירוני. הלוח המוצג הוא של משרד החינוך.</li>
  </ul>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הגיל בכרטיס הגן הוא לפי השלב ברשימת העירייה: טרום חובה לגילי 3 ו־4, חובה לגיל 5, ורב גילאי לגילי 3 עד 5.</li>
   <li>אין יתרון למי שנרשם מוקדם בתוך תקופת הרישום. אחרי 31.1.2027 משבצים רק לפי מקום פנוי.</li>
   <li>בעמוד הרישום של העירייה כתוב בטעות שהרישום גם מסתיים ב־10 בינואר. לפי התאריך העברי ולפי ההודעה של העירייה, הסיום הוא ב־31.1.2027.</li>
   <li>הצהרונים הם של המתנ״ס, לגני טרום חובה בלבד, עד 17:00. המחיר לתשפ״ז הוא 900 ₪ לחודש. הצהרון נפתח רק כשיש מספיק נרשמים.</li>
   <li>המרכז לגיל הרך עבר לדרך השלום 10. אפשר לקבל בו ערכת "צעדים ראשונים" ליולדות, עד 3 חודשים אחרי הלידה.</li>
   <li>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה, במוקד 106.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">עיריית נהריה: רשימת הגנים, מקלטים, מיגוניות, גנים ציבוריים ופרטי קשר, מאתר העירייה; {gard_g} פארקים וטיילות, שכונות ומיקום המקלטים, מהמפה העירונית. רשת המתנ״סים נהריה: צהרונים ומרכזים קהילתיים. משרד החינוך: מעונות יום בפיקוח ({dc}) ומאגר מוסדות החינוך ב־data.gov.il, לזרם ולחלק מהמיקומים. משרד הבריאות: טיפות חלב. מספרי בתים: {nums:,}, מהמפה העירונית ומ־GovMap, המרכז למיפוי ישראל. GovMap: גם {play_v} גני שעשועים, {gard_v} גינות וחלק מהמרכזים הקהילתיים. OpenStreetMap: מפת הרקע, {play_o} גני שעשועים ו־{gard_o} גינות; © תורמי OpenStreetMap, ברישיון ODbL. הנתונים נאספו ב־1.1.2027.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'נהריה', 'lat0': 33.0080, 'lon0': 35.0980,
    'src': {'g': 'עיריית נהריה, מאתר העירייה ומהמפה העירונית, ואתר רשת המתנ״סים', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'e2': 'משרד החינוך, מאגר מוסדות החינוך', 'v': 'GovMap, המרכז למיפוי ישראל',
            'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'nahkids1', 'theme': 'pp-theme', 'intro': 'nahkids-intro'},
    'code': 'NAH1', 'main': 'r', 'names': {'r': 'נהריה'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בנהריה',
    'introSrc': 'המידע מגיע מעיריית נהריה, ממשרדי הממשלה, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'רישום לגני ילדים', 'rows': [
            ['מוקד הרישום', {'tel': '04-9879316'}],
            ['טלפון נוסף', {'tel': '04-9879861'}],
            ['שעות מענה', 'א׳-ה׳ 13:00-15:00'],
            ['רישום מקוון', {'href': 'https://www.edu-reg.co.il/login', 'label': 'מערכת הרישום'}],
            ['מידע על הרישום', {'href': SITE + '595/', 'label': 'רישום לגני ילדים, באתר העירייה'}]]},
        {'t': 'מחלקת גני ילדים', 'rows': [
            ['טלפון', {'tel': '04-9879856'}],
            ['כתובת', 'שדרות הגעתון 19, קומה 5'],
            ['רשימת הגנים', {'href': SITE + '594/', 'label': 'רשימת גני הילדים, באתר העירייה'}]]},
        {'t': 'צהרונים, רשת המתנ״סים', 'rows': [
            ['טלפון', {'tel': '073-3326960'}],
            ['וואטסאפ', {'href': 'https://wa.me/972552502510', 'label': '055-2502510'}],
            ['אתר', {'href': MKN, 'label': 'רשת המתנ״סים נהריה'}]]},
        {'t': 'המרכז לגיל הרך', 'rows': [
            ['טלפון', {'tel': '04-9879345'}],
            ['כתובת', 'דרך השלום 10'],
            ['אתר', {'href': SITE + '1099/', 'label': 'המרכז לגיל הרך, באתר העירייה'}]]},
        {'t': 'מוקד עירוני', 'rows': [
            ['טלפון', {'tel': '106'}],
            ['טלפון נוסף', {'tel': '04-6666777'}],
            ['וואטסאפ', {'href': 'https://wa.me/972524130600', 'label': '052-4130600'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ומאתר רשת המתנ״סים ב־1.1.2027.']},
    'info': INFO, 'slug': 'nahariya', 'site': 'https://parentsportal.org.il/nahariya/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'נהריה').replace('/kiryat-malakhi/', '/nahariya/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'נהריה')
rep('/kiryat-malakhi/', '/nahariya/')
rep('למשל ויצמן 20', 'למשל הרצל 18', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'מלאכי' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'kiryat-malakhi' not in head
os.makedirs('nahariya', exist_ok=True)
open('nahariya/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
