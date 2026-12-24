"""Create netanya/index.html from the Kiryat Ono page (shared code), with Netanya's three JSON blocks and fixed strings.
Usage: python3 tools/netanya_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
import json, re, sys, urllib.parse, os

SRC = 'kiryat-ono/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
in_tipa = sum(1 for p in D['pts'] if p['c'] == 'tipa' and not p.get('out'))
gan_sp = cnt('gan', sp=1)
gan_mu = sum(1 for p in D['pts'] if p['c'] == 'gan' and (p.get('meg', '').startswith('מוכר') or p.get('meg') == 'עצמאי'))
gan_reg = cnt('gan') - gan_sp - gan_mu
gan_noage = sum(1 for p in D['pts'] if p['c'] == 'gan' and not p.get('age'))
gan_prot = sum(1 for p in D['pts'] if p['c'] == 'gan' and p.get('prot'))
out_tipa = cnt('tipa', out=1)
dc_e, dc_g = cnt('daycare', src='e'), cnt('daycare', src='g')
dc_rec = cnt('daycare', rec=1)
dc_approx = sum(1 for p in D['pts'] if p['c'] == 'daycare' and p.get('approx'))
gard_g, gard_o = cnt('garden', src='g'), cnt('garden', src='o')
play_o = cnt('play', src='o')
comm_g, comm_o = cnt('comm', src='g'), cnt('comm', src='o')
sh_n = lambda w: sum(1 for p in D['pts'] if p['c'] == 'shelter' and p['n'].startswith(w))
migun, park = sh_n('מיגונית'), sh_n('חניון מוגן')
shel = cnt('shelter') - migun - park
nums = sum(len(v) for v in D['addr'].values())
assert not dc_approx, dc_approx
oc = sorted({p.get('oc') for p in D['pts'] if p['c'] == 'tipa' and p.get('out')})
OUT_TIPA = f', ועוד {out_tipa} סמוכות מחוץ לעיר (' + ', '.join(oc) + ')' if out_tipa else ''
OSM_COMM = f' ו־{comm_o} מרכזים קהילתיים וספריות' if comm_o else ''
REGP = 'https://www.netanya.muni.il/Residents/Education/Preschool/KRegistration/Pages/'

INFO = f'''
  <p>הפורטל מרכז לתושבי נתניה עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>גני ילדים, לפי מפת העירייה: {gan_reg} גנים רשמיים (ממלכתיים, ממלכתיים דתיים וממלכתיים חרדיים), {gan_sp} גני חינוך מיוחד ו־{gan_mu} גנים מוכרים שאינם רשמיים או עצמאיים.</li>
   <li>מעונות יום ומשפחתונים: {dc_e} בפיקוח משרד החינוך, ועוד {dc_g} שמופיעים רק במפת העירייה, בהם מעונות שיקומיים.</li>
   <li>שלושת המרכזים העירוניים לגיל הרך, מתנ"סים, מרכזים קהילתיים, ספריות ומוסדות תרבות.</li>
   <li>טיפות חלב: {in_tipa} תחנות בעיר, לפי משרד הבריאות{OUT_TIPA}.</li>
   <li>גינות ופארקים, כולל גינות כלבים וגינות קהילתיות, וגני שעשועים.</li>
   <li>{shel} מקלטים ציבוריים, {migun} מיגוניות ו־{park} חניונים תת־קרקעיים שהעירייה מגדירה לשעת חירום.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הגיל של כל גן נקבע לפי נתוני העירייה, שרובם עודכנו באוקטובר 2024, ולכן ייתכן שהשתנה. ל־{gan_noage} גנים אין גיל בנתונים, והם מופיעים בלי גיל. רשימת הגנים הקובעת לתשפ״ח תתפרסם באתר העירייה בתקופת הרישום.</li>
   <li>ב־{gan_prot} גנים מופיע בכרטיס גם סוג המיגון, לפי העירייה. חלק מהנתונים על הגנים המוכרים שאינם רשמיים הם משנת 2016.</li>
   <li>העירייה לא מפרסמת אזורי רישום לגני הילדים. לפי אתר העירייה השיבוץ מתחשב בזרם שבחרתם, בקרבת הבית לגן או בשכונה, באיזון בין בנים לבנות, בגיל ובהמשכיות.</li>
   <li>ברשימת משרד החינוך אין מיקום למעונות, רק כתובת. המיקום במפה נקבע לפי מפת המעונות של העירייה ולפי מספרי הבתים. כשהכתובת במפת העירייה רחוקה מזו שברשימת המשרד, שתי הכתובות מופיעות בכרטיס.</li>
   <li>{dc_g} המסגרות שמופיעות רק במפת העירייה לא נמצאו ברשימת משרד החינוך. חלקן ותיקות, וייתכן שנסגרו או ששמן השתנה. לפני רישום בדקו רישיון, מחיר וזמינות מקום.</li>
   <li>לעירייה אין מפה פתוחה של גני שעשועים, והם מוצגים לפי OpenStreetMap בלבד. ייתכן שחסרים גנים.</li>
   <li>בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
   <li>תורים לטיפת חלב: מוקד משרד הבריאות ‎*5400.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות. <a href="/privacy/">מדיניות הפרטיות המלאה</a></p>
  <h3>מקורות המידע</h3>
  <p class="note">המפות הפתוחות של עיריית נתניה (ArcGIS Online): גני ילדים, מעונות ({dc_g} מהם רק שם), גינות ופארקים ({gard_g}), מתנ"סים, ספריות ומוסדות תרבות ({comm_g}), מקלטים, מיגוניות וחניונים מוגנים ({cnt('shelter')}), שכונות, גבול העיר ומספרי בתים ({nums} בסך הכול, עם השלמות מ־OpenStreetMap). אתר העירייה: מועדי הרישום ופרטי הקשר. משרד החינוך (מעונות יום בפיקוח: {dc_e}, מהם {dc_rec} מוכרים לסבסוד), משרד הבריאות (טיפות חלב) ו־OpenStreetMap (מפת הרקע, {play_o} גני שעשועים, {gard_o} גינות{OSM_COMM}; © תורמי OpenStreetMap, ברישיון ODbL). הנתונים נאספו ב־24 בדצמבר 2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'נתניה', 'lat0': 32.305, 'lon0': 34.865,
    'src': {'g': 'עיריית נתניה, מהמפות הפתוחות של העירייה', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'ntkids1', 'theme': 'pp-theme', 'intro': 'ntkids-intro'},
    'code': 'NTN1', 'main': 'r', 'names': {'r': 'נתניה'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בנתניה',
    'introSrc': 'המידע מגיע מעיריית נתניה, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'רישום לגני ילדים, עיריית נתניה', 'rows': [
            ['רישום לשנת הלימודים תשפ״ח', '10.1.2027 עד 30.1.2027, באתר העירייה בלבד'],
            ['מוקד עירוני', {'tel': '106'}],
            ['WhatsApp של העירייה', {'href': 'https://wa.me/972526333106', 'label': '052-6333106'}],
            ['ילידי 2022', 'בחירת זרם וגן בשלב אחד'],
            ['ילידי 2023 ו־2024', 'שלב א׳: בחירת זרם. שלב ב׳: בחירת גנים באזור המגורים, לפי הודעה מהעירייה'],
            ['פטור מגן לילדי 3', 'בקשה עד 28.2.2027'],
            ['מידע ורישום', {'href': REGP + 'GeneralInfo.aspx', 'label': 'רישום לגני ילדים באתר העירייה'}]]},
        {'t': 'מוקדי סיוע ברישום, בתקופת הרישום, 9:00 עד 13:00', 'rows': [
            ['מתנ"ס נאות גנים', {'tel': '09-8619911'}],
            ['מתנ"ס רבין, עמליה', {'tel': '09-8627101'}],
            ['מתנ"ס רמת ידין (דורה)', {'tel': '09-8652762'}],
            ['המרכז לגיל הרך נאות שקד', {'tel': '09-8859218'}],
            ['המרכז לגיל הרך, קרית נורדאו', {'tel': '09-8857166'}],
            ['מתנ"ס נאות הרצל', {'tel': '09-8625059'}],
            ['המרכז לגיל הרך, בית גינסבורג', {'tel': '09-8346847'}],
            ['רשימת המוקדים המלאה', {'href': REGP + 'OnlineRegistration.aspx', 'label': 'רישום אונליין, באתר העירייה'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה (נבדק 24.12.2026). טלפון ישיר למחלקת הרישום לא מופיע שם.']},
    'info': INFO, 'slug': 'netanya', 'site': 'https://parentsportal.org.il/netanya/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית אונו', 'נתניה').replace('/kiryat-ono/', '/netanya/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('גני ילדים ומעונות יום, עם אזור הרישום שלכם', 'גני ילדים ומעונות יום, ומה הכי קרוב לבית', 1)
rep('בקריית אונו', 'בנתניה')
rep('קריית אונו', 'נתניה')
rep('/kiryat-ono/', '/netanya/')
rep('למשל הזמיר 12', 'למשל הרצל 20', 1)
assert 'קריית אונו' not in head and 'kiryat-ono' not in head, [m.start() for m in re.finditer('kiryat-ono|קריית אונו', head)]
os.makedirs('netanya', exist_ok=True)
open('netanya/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
