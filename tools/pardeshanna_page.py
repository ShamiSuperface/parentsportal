"""Create pardes-hanna/index.html from the Kiryat Malakhi page (shared code, with every patch so far), with Pardes Hanna-Karkur's
three JSON blocks and fixed strings.
Usage: python3 tools/pardeshanna_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, reg_dates_patch.py, rishum_pages.py, city_text_patch.py, big_pages.py, make_share_images.py pardes-hanna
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
gan_priv = sum('מוכר שאינו רשמי' in p['meg'] for p in gans)
gan_age = sum(1 for p in gans if p.get('age'))
assert gan_age == gan_all - gan_priv == 79
gan_approx = sum(1 for p in gans if p.get('approx'))
dc, dc_rec = cnt('daycare'), cnt('daycare', rec=1)
dc_approx = sum(1 for p in D['pts'] if p['c'] == 'daycare' and p.get('approx'))
play_o, play_v = cnt('play', src='o'), cnt('play', src='v')
gard_o, gard_v = cnt('garden', src='o'), cnt('garden', src='v')
sch = sum(p['c'] == 'shelter' and 'מוסד חינוך' in p['t'] for p in D['pts'])
shel = cnt('shelter') - sch
assert (shel, sch, cnt('tipa'), cnt('daycare', src='e')) == (62, 14, 3, dc)
nums = sum(len(v) for v in D['addr'].values())

SITE = 'https://www.pardes-hanna-karkur.muni.il/'
REGP = SITE + 'edu/registration/kindergarten-registration/'
INFO = f'''
  <p>הפורטל מרכז לתושבי פרדס חנה-כרכור עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים ביישוב. חלק מהנתונים חסרים או משוערים, והם מפורטים כאן תחת "מה חסר".</p>
  <h3>רישום לשנת הלימודים תשפ״ח</h3>
  <ul>
   <li>הרישום לגני הילדים באתר המועצה: 10.1.2027 עד 30.1.2027 (נבדק ב־31.12.2026).</li>
   <li>הרישום מקוון. מחלקת גני הילדים: 053-2410667, בימים א׳, ב׳, ג׳ ו־ה׳ 11:30-14:00.</li>
  </ul>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_all} גני ילדים מרשימת משרד החינוך, עם הזרם וסמל המוסד. ב־{gan_age} הגנים הרשמיים מופיעים גם גיל הילדים, הכתובת והטלפון, מחוברת הגנים של המועצה. מתוך כל הגנים, {gan_sp} גני חינוך מיוחד ו־{gan_priv} גנים מוכרים שאינם רשמיים.</li>
   <li>{dc} מעונות יום ומשפחתונים בפיקוח משרד החינוך.</li>
   <li>המרכז לגיל הרך, שלושת סניפי הספרייה ומרכזים קהילתיים.</li>
   <li>שלוש טיפות חלב של משרד הבריאות.</li>
   <li>גני שעשועים, גינות, גינות קהילתיות וגינות כלבים.</li>
   <li>{shel} מקלטים ציבוריים ו־{sch} מקלטים במוסדות חינוך ובמתנ"ס, מרשימת המועצה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>גיל הילדים, כתובת וטלפון ב־{gan_priv} הגנים המוכרים שאינם רשמיים. הם לא מופיעים בחוברת המועצה. בחלקם כתוב "סמוך ל" ומספר הבית הקרוב במפה, וזו לא הכתובת הרשמית.</li>
   <li>הגילים הם לפי החוברת לשנת תשפ״ז. המועצה קובעת את הרכב הגילים מחדש בסוף כל תקופת רישום. חוברת לתשפ״ח לא נמצאה עד 31.12.2026.</li>
   <li>{gan_approx} גנים ו־{dc_approx} מעונות ממוקמים במקום משוער, וזה מצוין בכרטיס.</li>
   <li>המעון "אצלנו בחצר", סמטת יודפת 5, מופיע ברשימת משרד החינוך, אבל הסמטה לא נמצאה במפות ולכן הוא לא מוצג.</li>
   <li>במפת GovMap מופיעים עוד גנים שאינם ברשימת משרד החינוך. ייתכן שנסגרו או ששמם השתנה, ולכן הם לא מוצגים.</li>
   <li>לא מצאנו מפה או רשימה של אזורי הרישום לגנים, ולכן לא מוצג אזור לפי כתובת.</li>
   <li>לא מצאנו רשימה של גני השעשועים שאפשר לקרוא באתר המועצה, ולכן הם ממפות אחרות.</li>
   <li>לא מצאנו לוח חופשות של המועצה. הלוח המוצג הוא של משרד החינוך.</li>
  </ul>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>השיבוץ לגן של המועצה נקבע לפי אזור המגורים, ולא בהכרח לגן הקרוב לבית. בגנים הייחודיים נערכת הגרלה כשיש יותר נרשמים ממקומות, לפי חוברת המועצה לתשפ״ז.</li>
   <li>לפני רישום למעון בדקו מחיר, זמינות מקום ורישיון עדכני.</li>
   <li>שירותי הטיפול במרכז לגיל הרך הם לתושבי היישוב, ודורשים אבחון התפתחותי מקופת החולים והפניה.</li>
   <li>נגישות מצוינת רק במקלטים שהמועצה הגדירה נגישים. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני המועצה.</li>
   <li>תורים לטיפת חלב: מוקד משרד הבריאות ‎*5400.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">משרד החינוך: מאגר מוסדות החינוך ב־data.gov.il ({gan_all} גנים) ומעונות יום בפיקוח ({dc}, מהם {dc_rec} מוכרים לסבסוד). המועצה המקומית פרדס חנה-כרכור: חוברת גני הילדים לתשפ״ז (גיל, כתובת וטלפון של {gan_age} גנים), מפת המקלטים ורשימת המקלטים, מועד הרישום, הספריות, המרכז לגיל הרך ופרטי הקשר. משרד הבריאות: טיפות חלב. GovMap, המרכז למיפוי ישראל: {nums:,} מספרי בתים, שמות השכונות, מיקום רוב הגנים, {play_v} גני שעשועים, {gard_v} גינות ומרכזים קהילתיים. OpenStreetMap: גבול היישוב, מפת הרקע, {gard_o} גינות ו־{play_o} גני שעשועים; © תורמי OpenStreetMap, ברישיון ODbL. הנתונים נאספו ב־31.12.2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'פרדס חנה-כרכור', 'lat0': 32.4735, 'lon0': 34.9760,
    'src': {'g': 'המועצה המקומית פרדס חנה-כרכור', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'e2': 'משרד החינוך, מאגר מוסדות החינוך', 'v': 'GovMap, המרכז למיפוי ישראל',
            'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'phkkids1', 'theme': 'pp-theme', 'intro': 'phkkids-intro'},
    'code': 'PHK1', 'main': 'r', 'names': {'r': 'פרדס חנה-כרכור'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בפרדס חנה-כרכור',
    'introSrc': 'המידע מגיע מהמועצה המקומית פרדס חנה-כרכור, ממשרדי הממשלה, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מחלקת גני ילדים, אגף החינוך', 'rows': [
            ['טלפון', {'tel': '053-2410667'}],
            ['WhatsApp', {'href': 'https://wa.me/972532410667', 'label': '053-2410667'}],
            ['מענה טלפוני', 'א׳, ב׳, ג׳, ה׳ 11:30-14:00'],
            ['קבלת קהל', 'א׳, ד׳, ה׳ 08:30-11:30, ג׳ 16:00-18:00'],
            ['כתובת', 'דרך הבנים 20'],
            ['רישום לגנים', {'href': REGP, 'label': 'רישום לגני ילדים, באתר המועצה'}]]},
        {'t': 'חינוך מיוחד, אגף החינוך', 'rows': [
            ['WhatsApp', {'href': 'https://wa.me/972532411692', 'label': '053-2411692'}]]},
        {'t': 'המרכז לגיל הרך', 'rows': [
            ['טלפון', {'tel': '04-6371153'}],
            ['כתובת', 'ההדרים 106'],
            ['שעות', 'א׳-ה׳ 08:00-16:00, ב׳-ד׳ עד 18:00'],
            ['אתר', {'href': SITE + 'edu/gil-rach/', 'label': 'המרכז לגיל הרך, באתר המועצה'}]]},
        {'t': 'מוקדים נוספים', 'rows': [
            ['המועצה', {'tel': '077-9779700'}],
            ['WhatsApp של המוקד', {'href': 'https://wa.me/972534846176', 'label': '053-4846176'}],
            ['ספריות', {'tel': '04-8833565'}]]}],
        'notes': ['הפרטים נלקחו מאתר המועצה ב־31.12.2026.']},
    'info': INFO, 'slug': 'pardes-hanna', 'site': 'https://parentsportal.org.il/pardes-hanna/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית מלאכי', 'פרדס חנה-כרכור').replace('/kiryat-malakhi/', '/pardes-hanna/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('קריית מלאכי', 'פרדס חנה-כרכור')
rep('/kiryat-malakhi/', '/pardes-hanna/')
rep('למשל ויצמן 20', 'למשל הגליל 15', 1)
assert 'קריית מלאכי' not in head and 'kiryat-malakhi' not in head
os.makedirs('pardes-hanna', exist_ok=True)
open('pardes-hanna/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
