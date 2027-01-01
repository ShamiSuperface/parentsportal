"""Create nof-hagalil/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with Nof HaGalil's
three JSON blocks and fixed strings.
Usage: python3 tools/nofhagalil_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, holiday_sector_patch.py, reg_dates_patch.py, city_text_patch.py, rishum_pages.py,
make_share_images.py nof-hagalil, sync_cities.py and big_pages.py."""
import json, re, sys, urllib.parse, os

SRC = 'kiryat-malakhi/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
of = lambda c: [p for p in D['pts'] if p['c'] == c]
gans = of('gan')
sp = sum(1 for p in gans if p.get('sp'))
har = sum('חרדי' in p['meg'] for p in gans)
arab = [p for p in gans if p['meg'].startswith('ממלכתי ערבי')]
sp_noaddr = sum(1 for p in gans if p.get('sp') and not p.get('a'))
noage = sum(1 for p in gans if not p.get('age') and not p.get('sp'))
noph = sum(1 for p in gans if not p.get('ph'))
dc, dc_rec = cnt('daycare', src='e'), cnt('daycare', rec=1)
dc_g = cnt('daycare', src='g')
tin, tout = sum(1 for p in of('tipa') if not p.get('out')), cnt('tipa', out=1)
play_g, play_o, gard_g, gard_o = cnt('play', src='g'), cnt('play', src='o'), cnt('garden', src='g'), cnt('garden', src='o')
acc = sum(p.get('t', '').startswith('מונגש') for p in of('play'))
dogs = sum(p['n'].startswith('גינת כלבים') for p in of('garden'))
shel = cnt('shelter')
nums = sum(len(v) for v in D['addr'].values())
assert len(arab) == 5 and noage == 6 and tin == 4 and dc_g == 3 and shel == 59

SITE = 'https://www.nof-hagalil.muni.il/'
U = lambda path: SITE + urllib.parse.quote(path)
BOOK = U('חוברת-רישום-גני-ילדים-2027/')
KG = U('18-01-2018-גני-ילדים/')
EDU = U('מנהל-חינוך-וקהילה/')
COMM = U('רשת-המרכזים-הקהילתיים/')
ONLINE = 'https://education.metropolinet.co.il/#/home?muniCode=1061&appId=1'
SAFE = SITE + 'herum/'
INFO = f'''
  <p>הפורטל מרכז לתושבי נוף הגליל עם ילדים מלידה ועד גיל 5 את המקומות הרלוונטיים בעיר. חלק מהנתונים חסרים או משוערים, והם מפורטים כאן תחת "מה חסר".</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{len(gans)} גני ילדים, מהם {sp} של חינוך מיוחד ו־{har} חרדיים. בכל כרטיס מצוינים הזרם והגיל, אם פורסם.</li>
   <li>{len(arab)} גנים של החינוך הערבי: עליה, שני גני כרמים, ניצן וצלף.</li>
   <li>אזור הרישום לפי הכתובת שלכם: ממלכתי, ממלכתי־דתי וממלכתי ערבי.</li>
   <li>{dc} מעונות יום ומשפחתונים בפיקוח משרד החינוך, ועוד {dc_g} מעונות שמופיעים רק במפת העירייה.</li>
   <li>מרכזים קהילתיים, ספריות, ג׳ימבורי, ותוכניות להורים ולגיל הרך.</li>
   <li>{tin} טיפות חלב בעיר, ועוד {tout} תחנות ביישובים שכנים במרחק של עד 1.2 ק״מ מגבול העיר, מסומנות "מחוץ לעיר". לקביעת תור: <span dir="ltr">*5400</span>.</li>
   <li>גני שעשועים, גינות, פארקים ו־{dogs} גינות כלבים.</li>
   <li>{shel} מקלטים ציבוריים, לפי העירייה.</li>
  </ul>
  <p>במעונות היום מסומנים {dc_rec} מעונות שמוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>בחוברת הרישום אין אזור ממלכתי לחלק מהרחובות, ובהם יעל, ניצן, נופר, קישון, מורן, עדעד, רותם, כליל החורש, סחלב ולבנה. בכתובות האלה לא מוצג אזור ממלכתי. בררו מול יחידת הרישום, 04-6478947.</li>
   <li>גני החינוך המיוחד לא מופיעים בחוברת הרישום, ולכן לא מוצג בהם גיל. ל־{sp_noaddr} מהם לא מצאנו כתובת, והמיקום במפה הוא לפי משרד החינוך.</li>
   <li>ל־{noage} גנים נוספים לא מוצג גיל: חמישה גנים של אגודת ישראל בהר יונה, וגן ברוש (157693). בחוברת כתוב שגן ברוש הוא גן חובה, אבל מודפס בו גיל 3 עד 4.</li>
   <li>ל־{noph} גנים לא מצאנו טלפון.</li>
   <li>במפת העירייה מסומנים גם גנים בשמות דולב, כרכום, גפן וכלנית. הם לא מופיעים בחוברת או במאגר משרד החינוך, ולכן הם לא מוצגים.</li>
   <li>{dc_g} מעונות (תכלת מרדכי, גאולה והמעון השיקומי) מופיעים במפת העירייה מ־2025, אבל לא ברשימת המעונות שבפיקוח. זה מצוין בכרטיס.</li>
   <li>ברשימת טיפות החלב יש שלוש תחנות בנצרת בלי כתובת ובאותה נקודה על המפה. המיקום שלהן לא ידוע, ולכן הן לא מוצגות.</li>
   <li>לא מצאנו רשימת צהרונים או משחקיות עם ימים ושעות. הגנים העירוניים פועלים עד 16:00, וחלקם עד 17:00 במסגרת של״מ.</li>
   <li>לרוב הגינות שהגיעו מ־OpenStreetMap אין שם.</li>
  </ul>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>בחוברת כתוב שהרישום המקוון נמשך עד 31.3.2027, אבל במערכת הרישום מופיע 30.1.2027. כדאי לסיים עד 30.1.2027.</li>
   <li>כשיש יותר נרשמים ממקומות, העדיפות היא לפי תאריך הרישום. צריך להירשם מחדש בכל שנה, גם אם הילד כבר לומד בגן.</li>
   <li>אזורי הרישום נבנו מ<a href="{BOOK}" rel="noreferrer">חוברת הרישום לתשפ״ח</a>. הממלכתי לפי רשימת רחובות, והדתי והערבי לפי חלוקה כללית להר יונה ולשאר העיר. גבול האזור במפה משוער, ובכתובת שעל הגבול בדקו בחוברת.</li>
   <li>בחוברת מופיעים שמות ישנים של רחובות: דרך העמק היא היום דרך אריאל שרון, ותבור וגלבוע הם שדרות מנחם אריאב. בפורטל מוצגים השמות של היום.</li>
   <li>שעות הגנים לפי החוברת: א׳ עד ה׳ 07:30-16:00. ביום ו׳ חובה עד 12:00 וטרום חובה עד 12:45.</li>
   <li>תשלומי הורים לפי החוברת: 1,229 ש״ח לשנה לגילים הגדולים ו־579 ש״ח לצעירים, ועוד 10 תשלומים של 250 ש״ח לתוכנית ניצנים. ייתכנו שינויים.</li>
   <li>בגני צבר וסייפן יש מסגרת של״מ עד 17:00, גם בחופשות ועד אמצע אוגוסט, בכ־800 ש״ח לחודש. היא נפתחת רק כשיש מספיק נרשמים.</li>
   <li>"בתהליך רישוי" פירושו שהמעון עדיין לא קיבל רישיון בתוקף. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>{acc} גני שעשועים מסומנים כמונגשים לפי מפת העירייה מ־2020. ייתכן שיש היום יותר.</li>
   <li>מקלט 20, מאחורי חרמון 1, מסומן במפת העירייה כחסום. בשעת חירום פעלו לפי הנחיות פיקוד העורף ו<a href="{SAFE}" rel="noreferrer">עמוד החירום של העירייה</a>.</li>
  </ul>
  <h3>לוח החופשות</h3>
  <p>בעיר יש גנים ומעונות של החברה היהודית ושל החברה הערבית, והחופשות בהם שונות. לכן ב"מתי נרשמים ומתי יש חופש?" יש שני לוחות, לפי משרד החינוך. כדאי לוודא את הימים מול הגן או המעון.</p>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">עיריית נוף הגליל: מהמפה העירונית (ArcGIS Online), מיקומי גנים, {play_g} גני שעשועים, {gard_g} גינות, פארקים וגינות כלבים, מרכזים קהילתיים, מקלטים, שכונות וכתובות ({nums:,} מספרי בתים); מחוברת הרישום לתשפ״ח ומאתר העירייה, רשימת הגנים, אזורי הרישום ופרטי הקשר. משרד החינוך: מעונות יום בפיקוח ({dc}) ומאגר מוסדות החינוך ב־data.gov.il, לזרם ולחינוך מיוחד. משרד הבריאות: טיפות חלב. OpenStreetMap: מפת הרקע, גבול העיר, {gard_o} גינות ו־{play_o} גני שעשועים; © תורמי OpenStreetMap, ברישיון ODbL. הנתונים נאספו ב־1.1.2027.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'נוף הגליל', 'lat0': 32.7120, 'lon0': 35.3240,
    'src': {'g': 'עיריית נוף הגליל, מהמפה העירונית, מחוברת הרישום ומאתר העירייה', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'e2': 'משרד החינוך, מאגר מוסדות החינוך', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'nghkids1', 'theme': 'pp-theme', 'intro': 'nghkids-intro'},
    'code': 'NGH1', 'main': 'r', 'names': {'r': 'נוף הגליל'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום', 'd': 'אזור רישום, ממלכתי־דתי', 'a': 'אזור רישום, ממלכתי ערבי'},
    'zoneLabel': {'r': 'ממלכתי', 'd': 'ממלכתי־דתי', 'a': 'ממלכתי ערבי'},
    'inCity': 'בנוף הגליל',
    'introSrc': 'המידע מגיע מעיריית נוף הגליל, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'רישום לגני ילדים', 'rows': [
            ['יחידת הרישום', {'tel': '04-6478947'}],
            ['גני של״מ וכוח', {'tel': '04-6478942'}],
            ['רישום במשרדי העירייה', '17.1.2027 עד 29.1.2027, א׳-ו׳ 09:00-12:00, ובימים א׳, ג׳ גם 16:00-18:00'],
            ['רישום מוקדם ונגיש', '10.1.2027 עד 17.1.2027'],
            ['בקשות העברה', 'עד 30.5.2027'],
            ['תשובות שיבוץ', 'באוגוסט 2027'],
            ['רישום מקוון', {'href': ONLINE, 'label': 'מערכת הרישום של העירייה'}],
            ['מידע לנרשמים', {'href': BOOK, 'label': 'חוברת רישום לגני ילדים, באתר העירייה'}]]},
        {'t': 'מחלקת גני ילדים', 'rows': [
            ['טלפון', {'tel': '04-6478941'}],
            ['חינוך דתי וחרדי', {'tel': '04-6011426'}],
            ['שירות פסיכולוגי', {'tel': '04-6554644'}],
            ['אתר', {'href': KG, 'label': 'גני ילדים, באתר העירייה'}]]},
        {'t': 'רשת המרכזים הקהילתיים', 'rows': [
            ['טלפון', {'tel': '04-6467468'}],
            ['אתר', {'href': COMM, 'label': 'המרכזים הקהילתיים, באתר העירייה'}]]},
        {'t': 'עיריית נוף הגליל', 'rows': [
            ['מוקד עירוני', {'tel': '106'}],
            ['חינוך וקהילה', {'href': EDU, 'label': 'מינהל חינוך וקהילה, באתר העירייה'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ומחוברת הרישום ב־1.1.2027.']},
    'info': INFO, 'slug': 'nof-hagalil', 'site': 'https://parentsportal.org.il/nof-hagalil/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'נוף הגליל').replace('/kiryat-malakhi/', '/nof-hagalil/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'נוף הגליל')
rep('/kiryat-malakhi/', '/nof-hagalil/')
rep('למשל ויצמן 20', 'למשל סביון 10', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'מלאכי' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'kiryat-malakhi' not in head
os.makedirs('nof-hagalil', exist_ok=True)
open('nof-hagalil/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
