"""Create nesher/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with Nesher's
three JSON blocks and fixed strings.
Usage: python3 tools/nesher_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, reg_dates_patch.py, city_text_patch.py, rishum_pages.py, make_share_images.py nesher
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
nophone = [p['n'].replace('גן ', '', 1) for p in gans if not p.get('ph')]
dc, dc_rec = cnt('daycare'), cnt('daycare', rec=1)
assert (gan_all, gan_sp, dc, dc_rec) == (32, 9, 12, 4) and not any(p.get('age') for p in gans)
assert set(nophone) == {'אתרוג', 'דקל', 'שקד', 'האשל', 'חזון עובדיה', 'סחלב'}, nophone
assert cnt('tipa') == 2 and cnt('tipa', out=1) == 1
play_g, play_v, play_o = (cnt('play', src=k) for k in 'gvo')
assert play_g + play_v + play_o == cnt('play') and play_v == 1
gard_g, gard_o, gard_v = (cnt('garden', src=k) for k in 'gov')
shel = cnt('shelter')
nums = sum(len(v) for v in D['addr'].values())

SITE = 'https://www.nesher.muni.il/'
q = lambda p: SITE + urllib.parse.quote(p) + '/'
MATNAS = 'https://www.matnasnesher.org.il/'
INFO = f'''
  <p>הפורטל מרכז לתושבי נשר עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר. חלק מהנתונים חסרים או משוערים, והם מפורטים כאן תחת "מה חסר".</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_all} גני ילדים, מהם {gan_sp} גני חינוך מיוחד, עם הזרם של כל גן: ממלכתי, ממלכתי דתי או חרדי.</li>
   <li>{dc} מעונות יום ומשפחתונים בפיקוח משרד החינוך.</li>
   <li>טיפת חלב אחת בעיר, ועוד אחת סמוכה בחיפה.</li>
   <li>סניפי המתנ״ס, הספרייה העירונית ומשחקייה קהילתית לגיל הרך.</li>
   <li>גני שעשועים, גינות, פארקים וגינות כלבים.</li>
   <li>{shel} מקלטים ציבוריים, לפי העירייה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>העירייה לא מפרסמת את גילי הילדים בכל גן, ולכן לא מוצג גיל. בררו מול מחלקת החינוך, 04-8299210.</li>
   <li>לגנים {', '.join(nophone[:-1])} ו{nophone[-1]} לא מצאנו טלפון. פנו למחלקת החינוך.</li>
   <li>גן סחלב מופיע במאגר משרד החינוך ולא ברשימה שבאתר העירייה. גן השקמה מופיע ברשימה של העירייה ולא במאגר. שניהם מוצגים.</li>
   <li>המעון "גן ביחד" מופיע במפת העירייה, אבל לא ברשימת המעונות שבפיקוח, ולכן הוא לא מוצג.</li>
   <li>שמחת ילדים מוצג באשכולות 6, לפי משרד החינוך ואתר העירייה. במפת העירייה מ־2023 הוא מופיע ברחוב המתמיד. התקשרו לפני שמגיעים.</li>
   <li>לתינוקיית דבש שני סמלי מעון באותה כתובת, דרך הטכניון 9. ייתכן שאחד מהם הוא הסניף ברחוב המתמיד 23. בררו בטלפון.</li>
   <li>לא מצאנו מפה או רשימה של אזורי הרישום, ולכן לא מוצג אזור לפי כתובת.</li>
   <li>לא מצאנו לוח חופשות עירוני לגנים. הלוח המוצג הוא של משרד החינוך.</li>
   <li>ברחוב החרוב לא מצאנו מספרי בתים. הגנים שם ממוקמים לפי מפת העירייה.</li>
  </ul>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>צהרוני הגנים הם של המתנ״ס: ימים א׳-ה׳ 14:00-17:00, ובימי קייטנה מ־07:30. המחיר באתר המתנ״ס: 1,040 ש״ח לחודש (נבדק 31.12.2026). <a href="{MATNAS}uploads/n/1771316815.8127.pdf" rel="noopener noreferrer">לוח החופשות של הצהרונים לתשפ״ז</a>.</li>
   <li>טיפת חלב בהתפוז 23 נסגרה לצמיתות ב־15.11.2026, לפי משרד הבריאות. השירות עבר לתחנה בהוורדים 22.</li>
   <li>לנדודס, בבית לנדאו, היא משחקייה קהילתית לגיל הרך בהפעלת הורים מתנדבים. שעות הפתיחה משתנות, ולכן בדקו לפני שמגיעים.</li>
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
  <p class="note">עיריית נשר: ממפת העיר, מיקום הגנים, {play_g} גני שעשועים, {gard_g} גינות כלבים, מקלטים, שכונות וסניפי המתנ״ס; מאתר העירייה, רשימת הגנים, טלפונים, כתובות המקלטים ופרטי קשר. מתנ״ס נשר: צהרונים, ספרייה ומשחקייה. משרד החינוך: מעונות יום בפיקוח ({dc}, מהם {dc_rec} מוכרים לסבסוד) ומאגר מוסדות החינוך ב־data.gov.il, לזרם ולחינוך מיוחד. משרד הבריאות: טיפות חלב. GovMap, המרכז למיפוי ישראל: {nums:,} מספרי בתים, גן שעשועים אחד, {gard_v} גינות ומרכז קהילתי אחד. OpenStreetMap: מפת הרקע, גבול העיר, {play_o} גני שעשועים ו־{gard_o} גינות ופארקים; © תורמי OpenStreetMap, ברישיון ODbL. הנתונים נאספו ב־31.12.2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'נשר', 'lat0': 32.7690, 'lon0': 35.0390,
    'src': {'g': 'עיריית נשר ומתנ״ס נשר, ממפת העיר ומהאתרים', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'e2': 'משרד החינוך, מאגר מוסדות החינוך', 'v': 'GovMap, המרכז למיפוי ישראל',
            'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'nshkids1', 'theme': 'pp-theme', 'intro': 'nshkids-intro'},
    'code': 'NSH1', 'main': 'r', 'names': {'r': 'נשר'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בנשר',
    'introSrc': 'המידע מגיע מעיריית נשר, ממשרדי הממשלה, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מחלקת החינוך, גני ילדים', 'rows': [
            ['טלפון', {'tel': '04-8299210'}],
            ['טלפון נוסף', {'tel': '04-8299274'}],
            ['דואר אלקטרוני', {'href': 'mailto:gan.nesher@nesher.muni.il', 'label': 'gan.nesher@nesher.muni.il'}],
            ['שעות', 'א׳-ה׳ 8:00-12:00, וביום ד׳ גם 16:00-18:00'],
            ['מידע', {'href': q('מחלקת-החינוך'), 'label': 'מחלקת החינוך, באתר העירייה'}],
            ['שיבוץ לגנים', {'href': 'https://education.metropolinet.co.il/', 'label': 'מערכת השיבוץ לגנים'}],
            ['רשימת הגנים', {'href': q('רשימת-מוסדות-החינוך-בעיר-נשר'), 'label': 'מוסדות החינוך, באתר העירייה'}]]},
        {'t': 'מעונות יום', 'rows': [
            ['מידע', {'href': q('רישום-למעונות-היום-מידע-ונהלים'), 'label': 'רישום למעונות היום, באתר העירייה'}],
            ['לידה עד 3', {'href': q('חינוך-לגיל-הרך-גילאי-לידה-עד-3'), 'label': 'חינוך לגיל הרך, באתר העירייה'}]]},
        {'t': 'מתנ״ס נשר, צהרונים וחוגים', 'rows': [
            ['טלפון', {'tel': '04-8105510'}],
            ['WhatsApp', {'href': 'https://wa.me/972507060002', 'label': '050-7060002'}],
            ['שלוחות', 'מזכירות הצהרונים 227, רכזת צהרוני הגנים 236'],
            ['אתר', {'href': MATNAS, 'label': 'צהרונים, חוגים ומרכז ההורים "הקן"'}]]},
        {'t': 'טיפת חלב נשר', 'rows': [
            ['טלפון', {'tel': '04-8218214'}],
            ['זימון תורים', {'ltr': '*5400'}],
            ['כתובת', 'הוורדים 22']]},
        {'t': 'מוקד עירוני', 'rows': [
            ['טלפון', {'tel': '106'}],
            ['WhatsApp של העירייה', {'href': 'https://wa.me/972526718000', 'label': '052-6718000'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ומאתר המתנ״ס ב־31.12.2026.']},
    'info': INFO, 'slug': 'nesher', 'site': 'https://parentsportal.org.il/nesher/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'נשר').replace('/kiryat-malakhi/', '/nesher/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'נשר')
rep('/kiryat-malakhi/', '/nesher/')
rep('למשל ויצמן 20', 'למשל דרך השלום 20', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'מלאכי' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'kiryat-malakhi' not in head
os.makedirs('nesher', exist_ok=True)
open('nesher/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
