"""Create kiryat-ata/index.html from the Or Akiva page (shared code, with every patch so far), with Kiryat Ata's
three JSON blocks and fixed strings.
Usage: python3 tools/kiryatata_page.py DATA_JSON WALK_JSON   (run from the repository root)
Afterwards run the patch scripts, reg_dates_patch.py, city_text_patch.py, rishum_pages.py, make_share_images.py kiryat-ata
and sync_cities.py."""
import json, re, sys, urllib.parse, os

SRC = 'or-akiva/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
gans = [p for p in D['pts'] if p['c'] == 'gan']
gan_all, gan_sp = len(gans), sum(1 for p in gans if p.get('sp'))
gan_m, gan_e2 = cnt('gan', src='g'), cnt('gan', src='e2')
gan_rec = sum(1 for p in gans if 'שאינו רשמי' in p['meg'])
assert (gan_m, gan_e2, gan_rec) == (93, 23, 19), (gan_m, gan_e2, gan_rec)
dc, dc_rec = cnt('daycare'), cnt('daycare', rec=1)
assert cnt('tipa') == 5 and cnt('tipa', out=1) == 2
play_g, play_o, gard_o = cnt('play', src='g'), cnt('play', src='o'), cnt('garden', src='o')
dogs = cnt('garden', t='גינת כלבים')
gard_g = cnt('garden', src='g') - dogs
bins = cnt('shelter', n='מיגונית')
shel = cnt('shelter') - bins
nums = sum(len(v) for v in D['addr'].values())

SITE = 'https://www.kiryat-ata.org.il/'
REGF = SITE + 'edu/rishum-ganim/'
ONLINE = 'https://edu.onecity.co.il/edu-registration-site/intro?customerId=468000'
EARLY = SITE + urllib.parse.quote('גיל-רך-ומרכז-מהוט') + '/'
MATNAS = 'https://www.matnasata.org.il/'
INFO = f'''
  <p>הפורטל מרכז לתושבי קריית אתא עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר. חלק מהנתונים חסרים או משוערים, והם מפורטים כאן תחת "מה חסר".</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>{gan_all} גני ילדים, מהם {gan_sp} גני חינוך מיוחד, עם הזרם של כל גן: ממלכתי, ממלכתי דתי או חרדי.</li>
   <li>{dc} מעונות יום, פעוטונים ומשפחתונים בפיקוח משרד החינוך.</li>
   <li>המתנ״ס וסניפיו, הספרייה העירונית ומהו״ט, המרכז לגיל הרך.</li>
   <li>3 טיפות חלב בעיר, ועוד שתיים סמוכות: בקריית חיים וברמת יוחנן.</li>
   <li>גני שעשועים, גינות, פארקים ו־{dogs} גינות כלבים.</li>
   <li>{shel} מקלטים ציבוריים ו־{bins} מיגוניות, לפי העירייה.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה חסר</h3>
  <ul>
   <li>{gan_e2} גנים מופיעים במאגר משרד החינוך ולא ברשימת העירייה, רובם גנים חרדיים מוכרים שאינם רשמיים. למאגר אין גיל, טלפון או כתובת, ולכן הכתובת שלהם היא מספר הבית הקרוב למיקום הרשום. לפרטים פנו לגן, ובגנים הרשמיים למחלקת גני ילדים, 04-8478455.</li>
   <li>חלק מפרטי הגנים באתר העירייה עודכנו לאחרונה ב־2022 או ב־2023. השלב, הכתובת והטלפון יכולים להשתנות, ולכן בדקו אותם מול העירייה לפני רישום.</li>
   <li>גן לבונה רשום באתר העירייה כגן טרום חובה, ובמאגר משרד החינוך כחינוך מיוחד. גן זית רשום באתר העירייה כגן חובה בלי ציון ממ״ד, ובמאגר כממלכתי דתי. מוצג הרישום של משרד החינוך.</li>
   <li>בגנים שבחטיבות הצעירות אין באתר העירייה מספר בית, והמיקום של חלקם משוער. זה מצוין בכרטיס.</li>
   <li>לא מצאנו מפה או רשימה של אזורי הרישום, ולכן לא מוצג אזור לפי כתובת.</li>
   <li>לא מצאנו לוח חופשות עירוני. הלוח המוצג הוא של משרד החינוך.</li>
   <li>במאגר משרד החינוך רשומים עוד חמישה מעונות שלא מופיעים ברשימת המעונות שבפיקוח, ולכן הם לא מוצגים.</li>
   <li>חלק מהגינות, השדרות והטיילות רשומות אצל העירייה לפי רחוב, והמיקום שלהן על המפה משוער. ארבע טיילות לאורך כבישים לא מוצגות, כי לא נמצא להן מיקום. את גן השקדים העירייה תכננה לפרק ב־2024, ולא ידוע לנו אם פורק.</li>
   <li>המיגונית שליד סניף הצופים בגבעת רם לא מוצגת, כי לא נמצא לה מיקום.</li>
  </ul>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>הגיל בכרטיס הגן הוא לפי השלב באתר העירייה: טרום חובה לגילי 3 עד 4, וחובה לגיל 5. בגני החינוך המיוחד לא מוצג גיל.</li>
   <li>לשנת תשפ״ח נרשמים מחדש גם ילדים שכבר לומדים בגן עירוני. הרישום הוא לפי כתובת משלם הארנונה. לגנים מוכרים שאינם רשמיים נרשמים מול הבעלות של הגן בלבד.</li>
   <li>את צהרוני הגנים מפעילה רשת המתנ״סים, טלפון 073-3236844.</li>
   <li>מהו״ט, המרכז לגיל הרך, מיועד למשפחות עם ילדים מלידה עד גיל 6: המכבים 3, וסניף ברחוב האסיף 2, נווה חן.</li>
   <li>"בתהליך רישוי" פירושו שהמעון עדיין לא קיבל רישיון בתוקף. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
  </ul>
'''
info0 = json.loads(re.search(r'<script id="city" type="application/json">(.*?)</script>', s, re.S).group(1).replace('<\\/', '</'))['info']
# measuring, suggestions and privacy: the same text in every city
INFO += '  ' + info0[info0.index('<h3>מדידת מרחק</h3>'):info0.index('<h3>מקורות המידע</h3>')] + f'''<h3>מקורות המידע</h3>
  <p class="note">עיריית קריית אתא, מאתר העירייה: {gan_m} גנים עם שלב, כתובת וטלפון, {play_g} גני שעשועים, {gard_g} גינות, פארקים, שדרות וטיילות, {dogs} גינות כלבים, מקלטים, מיגוניות ופרטי קשר. רשת המתנ״סים בקריית אתא: סניפים, שעות וצהרונים. משרד החינוך: מעונות יום בפיקוח ({dc}, מהם {dc_rec} מוכרים לסבסוד) ומאגר מוסדות החינוך ב־data.gov.il, לזרם, לחינוך מיוחד ול־{gan_e2} גנים נוספים. משרד הבריאות: טיפות חלב. GovMap, המרכז למיפוי ישראל: {nums:,} מספרי בתים. OpenStreetMap: מפת הרקע, גבול העיר, גן שעשועים אחד ו־{gard_o} גינות ופארקים; © תורמי OpenStreetMap, ברישיון ODbL. הנתונים נאספו ב־31.12.2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''
assert play_o == 1

CITY = {
    'full': 'קריית אתא', 'lat0': 32.8060, 'lon0': 35.1100,
    'src': {'g': 'עיריית קריית אתא ורשת המתנ״סים, מהאתרים שלהן', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'e2': 'משרד החינוך, מאגר מוסדות החינוך', 'v': 'GovMap, המרכז למיפוי ישראל',
            'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'katkids1', 'theme': 'pp-theme', 'intro': 'katkids-intro'},
    'code': 'KAT1', 'main': 'r', 'names': {'r': 'קריית אתא'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בקריית אתא',
    'introSrc': 'המידע מגיע מעיריית קריית אתא, ממשרדי הממשלה, מ־GovMap ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מחלקת גני ילדים, אגף החינוך', 'rows': [
            ['טלפון', {'tel': '04-8478455'}],
            ['טלפון נוסף', {'tel': '04-8478456'}],
            ['חינוך מיוחד', {'tel': '04-8478458'}],
            ['קבלת קהל', 'ב׳ 08:00-12:00, 16:00-18:00 | ד׳, ה׳ 08:00-13:00'],
            ['מידע ורישום', {'href': REGF, 'label': 'רישום לגני ילדים, באתר העירייה'}],
            ['רישום מקוון', {'href': ONLINE, 'label': 'מערכת הרישום של העירייה'}]]},
        {'t': 'מהו״ט, המרכז לגיל הרך', 'rows': [
            ['טלפון', {'tel': '04-9129876'}],
            ['כתובת', 'המכבים 3'],
            ['סניף', 'האסיף 2, נווה חן'],
            ['אתר', {'href': EARLY, 'label': 'הגיל הרך ומהו״ט, באתר העירייה'}]]},
        {'t': 'צהרוני גני הילדים, רשת המתנ״סים', 'rows': [
            ['טלפון', {'tel': '073-3236844'}],
            ['טלפון נוסף', {'tel': '073-3236837'}],
            ['אתר', {'href': MATNAS, 'label': 'צהרונים וחוגים, באתר רשת המתנ״סים'}]]},
        {'t': 'המתנ״ס העירוני', 'rows': [
            ['טלפון', {'tel': '04-8456712'}],
            ['כתובת', 'פלמ״ח 11']]},
        {'t': 'מוקד עירוני', 'rows': [
            ['טלפון', {'ltr': '109'}],
            ['קיצור', {'ltr': '*9368'}],
            ['WhatsApp', {'tel': '052-3744102'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ומאתר רשת המתנ״סים ב־31.12.2026.']},
    'info': INFO, 'slug': 'kiryat-ata', 'site': 'https://parentsportal.org.il/kiryat-ata/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('אור עקיבא', 'קריית אתא').replace('/or-akiva/', '/kiryat-ata/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('אור עקיבא', 'קריית אתא')
rep('/or-akiva/', '/kiryat-ata/')
rep('למשל הרצל 24', 'למשל הרצל 34', 1)
# the static text for search engines is rebuilt by city_text_patch.py
assert 'עקיבא' not in re.sub(r'<!--citytext-->.*?<!--/citytext-->', '', head, flags=re.S) and 'or-akiva' not in head
os.makedirs('kiryat-ata', exist_ok=True)
open('kiryat-ata/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest), shel, bins, play_g, gard_g, dogs, gard_o)
