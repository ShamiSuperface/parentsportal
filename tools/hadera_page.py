"""Create hadera/index.html from the Kiryat Ono page (shared code), with Hadera's three JSON blocks and fixed strings.
Usage: python3 tools/hadera_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
import json, re, sys, urllib.parse, os

SRC = 'kiryat-ono/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
gans = [p for p in D['pts'] if p['c'] == 'gan']
gan_only = sum(1 for p in gans if 'רק במפת' in p['meg'])
gan_book = len(gans) - gan_only
gan_sp = sum(1 for p in gans if p.get('sp'))
gan_ind = sum(1 for p in gans if 'שאינו רשמי' in p['meg'])
gan_reg = gan_book - gan_sp - gan_ind
gan_aft = sum(1 for p in gans if p.get('aft'))
gan_appr = sum(1 for p in gans if p.get('approx'))
in_tipa = sum(1 for p in D['pts'] if p['c'] == 'tipa' and not p.get('out'))
assert not cnt('tipa', out=1)
dc_e, dc_g, dc_rec = cnt('daycare', src='e'), cnt('daycare', src='g'), cnt('daycare', rec=1)
dc_approx = sum(1 for p in D['pts'] if p['c'] == 'daycare' and p.get('approx'))
gard_g, gard_o = cnt('garden', src='g'), cnt('garden', src='o')
play_g, play_o = cnt('play', src='g'), cnt('play', src='o')
comm_g, comm_o = cnt('comm', src='g'), cnt('comm', src='o')
sh_t = lambda w: sum(1 for p in D['pts'] if p['c'] == 'shelter' and p['t'].startswith(w))
shel, under = sh_t('מקלט ציבורי'), sh_t('מחסה')
school = cnt('shelter') - shel - under
nums = sum(len(v) for v in D['addr'].values())
NOTICE = 'https://www.hadera.muni.il/%D7%94%D7%95%D7%93%D7%A2%D7%94-%D7%9C%D7%94%D7%95%D7%A8%D7%99%D7%9D-%D7%9C%D7%A7%D7%A8%D7%90%D7%AA-%D7%A4%D7%AA%D7%99%D7%97%D7%AA-%D7%94%D7%A8%D7%99%D7%A9%D7%95%D7%9D-%D7%9C%D7%9E%D7%95%D7%A1%D7%93/'
BOOKLET = 'https://digitaler.cld.bz/hadera5'

INFO = f'''
  <p>הפורטל מרכז לתושבי חדרה עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_book} גני ילדים מחוברת הרישום של העירייה לתשפ״ז: {gan_reg} גנים ממלכתיים, ממלכתיים דתיים וממלכתיים חרדיים, {gan_sp} גני חינוך מיוחד ו־{gan_ind} כיתות גן חרדיות במוסדות מוכרים שאינם רשמיים. עוד {gan_only} גנים מופיעים רק במפת העירייה ומסומנים כך בכרטיס.</li>
   <li>מעונות יום ומשפחתונים: {dc_e} בפיקוח משרד החינוך, ועוד {dc_g} שמופיעים רק במפת העירייה.</li>
   <li>מרכזי הפנאי העירוניים, מתנ"ס גבעת אולגה, מרכזים קהילתיים וספריות.</li>
   <li>טיפות חלב: {in_tipa} תחנות בעיר, לפי משרד הבריאות.</li>
   <li>{play_g + play_o} גני שעשועים, עם סוג המשטח ברוב הגנים, וגם גינות ופארקים.</li>
   <li>{shel} מקלטים ציבוריים, {school} מקלטים בבתי ספר ובמתנ"ס ו־{under} מחסות תת־קרקעיים.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הגיל, הזרם והכתובת של כל גן הם לפי חוברת הרישום לתשפ״ז. גן חובה מסומן בה לגילאי 4 עד 5, וטרום חובה לגילאי 3 עד 4. החוברת לתשפ״ח עוד לא פורסמה, וייתכנו שינויים.</li>
   <li>הטלפונים של הגנים הם ממפת העירייה, וחלקם יכולים להיות ישנים. לגנים חדשים אין טלפון.</li>
   <li>ל־{gan_appr} גנים אין בנתונים מספר בית מדויק, והמיקום שלהם משוער ומסומן כך בכרטיס.</li>
   <li>בחדרה הרישום לפי אזורי רישום, אבל העירייה לא מפרסמת מפה או רשימת רחובות. לפי החוברת, הגנים הקרובים לכתובת שלכם יוצגו במערכת הרישום.</li>
   <li>צהרון מצוין ב־{gan_aft} גנים, לפי מפת העירייה. לפני ההרשמה בדקו מול פנאי העיר או מתנ"ס גבעת אולגה שהצהרון פועל השנה.</li>
   <li>ברשימת משרד החינוך אין מיקום למעונות, רק כתובת. המיקום נקבע לפי מפת העירייה ולפי מספרי הבתים, ול־{dc_approx} מעונות הוא לפי מספר בית סמוך. כשהכתובת במפת העירייה רחוקה מזו שברשימת המשרד, שתי הכתובות מופיעות בכרטיס.</li>
   <li>{dc_g} המסגרות שמופיעות רק במפת העירייה לא נמצאו ברשימת משרד החינוך, וייתכן שנסגרו או ששמן השתנה. לפני רישום בדקו רישיון, מחיר וזמינות מקום.</li>
   <li>במפת העירייה מופיעות עוד שלוש תחנות טיפת חלב, ברחובות מלחמת ששת הימים, ביאליק והנציב. הן לא מופיעות ברשימת משרד הבריאות, ולכן לא הוצגו.</li>
   <li>נגישות מצוינת במקלטים שהעירייה הגדירה נגישים. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
   <li>תורים לטיפת חלב: מוקד משרד הבריאות ‎*5400.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות. <a href="/privacy/">מדיניות הפרטיות המלאה</a></p>
  <h3>מקורות המידע</h3>
  <p class="note">עיריית חדרה, חוברת הרישום לתשפ״ז: רשימת הגנים. מפת ה־GIS של העירייה: מיקום וטלפון של הגנים, מעונות ({dc_g} מהם רק שם), גני שעשועים ({play_g}), גינות ופארקים ({gard_g}), מרכזי פנאי ({comm_g}), מקלטים ({cnt('shelter')}), שכונות, גבול העיר ומספרי בתים ({nums} בסך הכול, עם השלמות מ־OpenStreetMap). אתר העירייה: מועדי הרישום, פרטי הקשר ונגישות המקלטים. משרד החינוך (מעונות יום בפיקוח: {dc_e}, מהם {dc_rec} מוכרים לסבסוד), משרד הבריאות (טיפות חלב) ו־OpenStreetMap (מפת הרקע, {play_o} גני שעשועים, {gard_o} גינות ו־{comm_o} מרכזים קהילתיים וספריות; © תורמי OpenStreetMap, ברישיון ODbL). הנתונים נאספו ב־25 בדצמבר 2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'חדרה', 'lat0': 32.436, 'lon0': 34.915,
    'src': {'g': 'עיריית חדרה, מהמפה ומחוברת הרישום', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'hdrkids1', 'theme': 'pp-theme', 'intro': 'hdrkids-intro'},
    'code': 'HDR1', 'main': 'r', 'names': {'r': 'חדרה'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בחדרה',
    'introSrc': 'המידע מגיע מעיריית חדרה, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'רישום לגני ילדים, עיריית חדרה', 'rows': [
            ['רישום לתשפ״ח', '10.1.2027 עד 31.1.2027'],
            ['רישום לגנים', {'tel': '04-6129608'}],
            ['חרדי וחינוך מיוחד', {'tel': '04-6129630'}],
            ['מענה טלפוני', 'א׳-ה׳ 8:00-14:00, ג׳ גם 16:00-18:00'],
            ['קבלת קהל', 'א׳-ה׳ 8:00-13:00, ג׳ גם 15:00-17:30'],
            ['כתובת', 'הלל יפה 20, קומה 7'],
            ['הודעת העירייה', {'href': NOTICE, 'label': 'לקראת הרישום לתשפ״ח, באתר העירייה'}],
            ['חוברת הרישום', {'href': BOOKLET, 'label': 'חוברת הגנים לתשפ״ז'}]]},
        {'t': 'מוקדים נוספים', 'rows': [
            ['מוקד עירוני', {'tel': '106'}],
            ['WhatsApp של העירייה', {'href': 'https://wa.me/972534000106', 'label': '053-4000106'}],
            ['מחלקת לידה עד שלוש', {'tel': '04-8704266'}],
            ['צהרונים', {'href': 'https://www.pnay.org.il/', 'label': 'פנאי העיר'}],
            ['צהרונים בגבעת אולגה', {'href': 'https://www.matnas-golga.co.il/', 'label': 'מתנ"ס גבעת אולגה'}]]}],
        'notes': ['המועד נלקח מהודעת העירייה (נבדק 25.12.2026). הטלפונים והשעות הם מחוברת הרישום לתשפ״ז, וייתכן שיתעדכנו. '
                  'הרישום פתוח רק לילדים שכתובתם במרשם האוכלוסין היא בחדרה, ולכן כדאי לעדכן כתובת לפני הרישום.']},
    'info': INFO, 'slug': 'hadera', 'site': 'https://parentsportal.org.il/hadera/'}


def block(s, bid, content):
    pat = re.compile(r'(<script id="%s" type="application/json">)(.*?)(</script>)' % bid, re.S)
    assert len(pat.findall(s)) == 1, bid
    return pat.sub(lambda m: m.group(1) + content.replace('</', '<\\/') + m.group(3), s)


s = block(s, 'data', data)
s = block(s, 'walk', walk)
s = block(s, 'city', json.dumps(CITY, ensure_ascii=False))

cut = s.index('<script id="data"')
head, rest = s[:cut], s[cut:]
fab = re.search(r'id="shareFab" class="fab" href="([^"]+)"', head).group(1)
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית אונו', 'חדרה').replace('/kiryat-ono/', '/hadera/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('גני ילדים ומעונות יום, עם אזור הרישום שלכם', 'גני ילדים ומעונות יום, ומה הכי קרוב לבית', 1)
rep('בקריית אונו', 'בחדרה')
rep('קריית אונו', 'חדרה')
rep('/kiryat-ono/', '/hadera/')
rep('למשל הזמיר 12', 'למשל הרצל 20', 1)
assert 'קריית אונו' not in head and 'kiryat-ono' not in head, [m.start() for m in re.finditer('kiryat-ono|קריית אונו', head)]
os.makedirs('hadera', exist_ok=True)
open('hadera/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
