"""Create binyamina/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with Binyamina-Giv'at Ada's
three JSON blocks and fixed strings.
Usage: python3 tools/binyamina_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, reg_dates_patch.py, city_text_patch.py, rishum_pages.py, make_share_images.py binyamina and sync_cities.py."""
import json, re, sys, urllib.parse, os

SRC = 'kiryat-malakhi/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
gan, gan_m, gan_e = cnt('gan'), cnt('gan', src='g'), cnt('gan', src='e2')
dc, dc_rec = cnt('daycare'), cnt('daycare', rec=1)
play, play_v, garden, shel = cnt('play'), cnt('play', src='v'), cnt('garden'), cnt('shelter')
approx = lambda c: sum(1 for p in D['pts'] if p['c'] == c and p.get('approx'))
tipa_in = sum(1 for p in D['pts'] if p['c'] == 'tipa' and not p.get('out'))
nums = sum(map(len, D['addr'].values()))
assert (gan_m, gan_e, dc, tipa_in, cnt('tipa'), shel) == (21, 4, 10, 2, 4, 21)

SITE = 'https://www.bin-ada.co.il/'
q = lambda p: SITE + urllib.parse.quote(p) + '/'
INFO = f'''
  <p>הפורטל מרכז לתושבי בנימינה וגבעת עדה עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בשתי המושבות.</p>
  <h3>רישום לשנת הלימודים תשפ״ח</h3>
  <ul>
   <li>הרישום באינטרנט בלבד, מ־10.1.2027 עד 30.1.2027, לפי חוברת הרישום של המועצה (נבדק ב־31.12.2026).</li>
   <li>הודעות השיבוץ יפורסמו עד 21.6.2027. השיבוץ לפי אזור הרישום של כתובת המגורים, ומערכת הרישום מציגה את האפשרויות לפי הכתובת.</li>
   <li>הרישום לצהרון נפרד, במרכז הקהילתי. לפי המועצה, בלי רישום שם לא נשמר מקום.</li>
  </ul>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan} גני ילדים: {gan_m} גנים מרשימת המועצה, ועוד {gan_e} ממאגר משרד החינוך. שניים מהם הם הגנים האנתרופוסופיים של עמותת יסמין.</li>
   <li>הגיל והזרם של הגנים, מחוברת הרישום של המועצה לתשפ״ח.</li>
   <li>{dc} מעונות יום ומשפחתונים בפיקוח משרד החינוך, מהם {dc_rec} מוכרים לסבסוד.</li>
   <li>טיפות חלב של משרד הבריאות: {tipa_in} ביישוב, ועוד שתיים בזכרון יעקב ובאור עקיבא.</li>
   <li>{play} גני שעשועים, {garden} גינות ופארקים, ו־{shel} מקלטים ציבוריים מרשימת המועצה.</li>
   <li>המתנ״ס, שתי הספריות ומרכז פיס קהילתי.</li>
  </ul>
  <p>אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>רחובות רבים נקראים באותו שם בבנימינה ובגבעת עדה. בחיפוש, רחוב כזה בגבעת עדה מופיע עם "(גבעת עדה)" אחרי השם.</li>
   <li>טיפת חלב בנימינה: באתר משרד הבריאות היא רשומה בדרך העצמאות 90, עם הערה שמ־1.2.2022 הקבלה היא באור עקיבא, הכרמל 10. התקשרו לפני שמגיעים.</li>
   <li>גן הדס וגן נורית מופיעים בחוברת הרישום לתשפ״ח בכתובת אחרת מזו שברשימה לתשפ״ז. במפה מוצגת הכתובת של השנה הנוכחית, והכתובת השנייה מצוינת בכרטיס.</li>
   <li>הגנים פועלים בימים א׳-ה׳ 07:30-14:00, וביום ו׳ 07:30-12:45. פתיחה וסגירה של גנים נקבעות לפי מספר הנרשמים.</li>
   <li>"בתהליך רישוי" פירושו שהמעון עדיין לא קיבל רישיון בתוקף. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>המקלטים נפתחים רק לפי הנחיות פיקוד העורף.</li>
  </ul>
  <h3>מה חסר</h3>
  <ul>
   <li>גן עינב וגן תות מופיעים במאגר משרד החינוך כפעילים, אבל לא ברשימת המועצה. המיקום שלהם משוער, וכדאי לברר מול המועצה אם הם פעילים.</li>
   <li>לא מצאנו רשימת רחובות או מפה של אזורי הרישום, ולכן לא מוצג אזור לפי כתובת.</li>
   <li>המועצה מונה גם מקלטים בבתי ספר ובמרכז ההפעלה. הם לא מוצגים, כי לא כתוב שהם פתוחים לציבור.</li>
   <li>{approx('gan')} גנים, {approx('daycare')} מעונות ו־{approx('shelter')} מקלטים ממוקמים בקירוב, וזה מצוין בכרטיס.</li>
   <li>גני השעשועים והגינות מגיעים מ־OpenStreetMap ומ־GovMap, כי לא מצאנו רשימה של המועצה.</li>
   <li>לא מצאנו כתובת מדויקת של המתנ״ס והספריות באתר המועצה. המיקום שלהם מ־GovMap.</li>
   <li>לא מצאנו לוח חופשות של המועצה. הלוח המוצג הוא של משרד החינוך.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">המועצה המקומית בנימינה-גבעת עדה: רשימת גני הילדים לתשפ״ז, חוברת הרישום לתשפ״ח, רשימת המקלטים, שעות הספריות ופרטי קשר, מאתר המועצה. משרד החינוך: מעונות יום בפיקוח ({dc}) ומאגר מוסדות החינוך ב־data.gov.il. משרד הבריאות: טיפות חלב. GovMap, המרכז למיפוי ישראל: {nums:,} מספרי בתים, שכונות, מיקום גנים ומוסדות ו־{play_v} גני שעשועים. OpenStreetMap: מפת הרקע, גבול היישוב, גינות ו־{play - play_v} גני שעשועים; © תורמי OpenStreetMap, ברישיון ODbL. הנתונים נאספו ב־31.12.2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'בנימינה-גבעת עדה', 'lat0': 32.5205, 'lon0': 34.9660,
    'src': {'g': 'המועצה המקומית בנימינה-גבעת עדה, מאתר המועצה', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'e2': 'משרד החינוך, מאגר מוסדות החינוך', 'v': 'GovMap, המרכז למיפוי ישראל',
            'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'bgakids1', 'theme': 'pp-theme', 'intro': 'bgakids-intro'},
    'code': 'BGA1', 'main': 'r', 'names': {'r': 'בנימינה-גבעת עדה'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בבנימינה-גבעת עדה',
    'introSrc': 'המידע מגיע מהמועצה המקומית בנימינה-גבעת עדה, ממשרדי הממשלה, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'המחלקה לגיל הרך, המועצה', 'rows': [
            ['טלפון', {'tel': '04-6186434'}],
            ['טלפון נוסף', {'tel': '04-6186412'}],
            ['רישום לגנים', {'href': 'https://edu.onecity.co.il/edu-registration-site/intro?customerId=698000', 'label': 'מערכת הרישום המקוונת של המועצה'}],
            ['חוברת הרישום', {'href': q('חוברת-רישום-לגני-הילדים-לשנת-הלימודים-תשפ-ח'), 'label': 'חוברת הרישום לתשפ״ח, באתר המועצה'}],
            ['רשימת הגנים', {'href': q('חינוך-הגיל-הרך'), 'label': 'חינוך הגיל הרך, באתר המועצה'}]]},
        {'t': 'צהרונים, המרכז הקהילתי', 'rows': [
            ['טלפון', {'tel': '04-6288391'}]]},
        {'t': 'חינוך מיוחד, המועצה', 'rows': [
            ['טלפון', {'tel': '04-6091548'}]]},
        {'t': 'שירות פסיכולוגי חינוכי', 'rows': [
            ['טלפון', {'tel': '04-6380173'}]]},
        {'t': 'מוקד המועצה', 'rows': [
            ['טלפון', {'tel': '04-6389746'}],
            ['קיצור', '106'],
            ['מרכזיית המועצה', {'tel': '04-6186400'}]]}],
        'notes': ['הפרטים נלקחו מאתר המועצה ב־31.12.2026.']},
    'info': INFO, 'slug': 'binyamina', 'site': 'https://parentsportal.org.il/binyamina/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'בנימינה-גבעת עדה').replace('/kiryat-malakhi/', '/binyamina/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'בנימינה-גבעת עדה')
rep('/kiryat-malakhi/', '/binyamina/')
rep('מפת העיר עם', 'מפת היישוב עם')
rep('למשל ויצמן 20', 'למשל המייסדים 20', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'מלאכי' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'kiryat-malakhi' not in head
os.makedirs('binyamina', exist_ok=True)
open('binyamina/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
