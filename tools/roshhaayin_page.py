"""Create rosh-haayin/index.html from the Kiryat Ono page (shared code), with Rosh HaAyin's three JSON blocks and fixed strings.
Usage: python3 tools/roshhaayin_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
import json, re, sys, urllib.parse, os

SRC = 'kiryat-ono/index.html'
s = open(SRC, encoding='utf-8').read()
data = open(sys.argv[1], encoding='utf-8').read()
walk = open(sys.argv[2], encoding='utf-8').read()
D = json.loads(data)
cnt = lambda c, **kw: sum(1 for p in D['pts'] if p['c'] == c and all(p.get(k) == v for k, v in kw.items()))
out_tipa = sorted({p['oc'] for p in D['pts'] if p['c'] == 'tipa' and p.get('out')})
in_tipa = sum(1 for p in D['pts'] if p['c'] == 'tipa' and not p.get('out'))
gan_sp = cnt('gan', sp=1)
gan_reg = cnt('gan') - gan_sp
gan_ph = sum(1 for p in D['pts'] if p['c'] == 'gan' and p.get('ph'))
dc_e = cnt('daycare', src='e')
dc_rec = cnt('daycare', rec=1)
dc_approx = sum(1 for p in D['pts'] if p['c'] == 'daycare' and p.get('approx'))
play_g, play_o = cnt('play', src='g'), cnt('play', src='o')
shel = cnt('shelter')


def heb_list(xs):
    return xs[0] if len(xs) == 1 else ', '.join(xs[:-1]) + ' ו' + xs[-1]


tipa_line = f'טיפות חלב: {in_tipa} תחנות בעיר' + (f', וגם תחנות סמוכות ב{heb_list(out_tipa)}.' if out_tipa else ', לפי משרד הבריאות.')

INFO = f'''
  <p>הפורטל מרכז לתושבי ראש העין עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>גני ילדים עירוניים, לפי מערכת ה־GIS הפתוחה של העירייה: {gan_reg} גנים רגילים ו־{gan_sp} גני חינוך מיוחד.</li>
   <li>מעונות יום ומשפחתונים בפיקוח משרד החינוך.</li>
   <li>מרכזים קהילתיים, ספריות ומוסדות תרבות.</li>
   <li>{tipa_line}</li>
   <li>גינות ציבוריות ופארקים.</li>
   <li>גני שעשועים, עם סימון מתקנים לפעוטות.</li>
   <li>מקלטים ציבוריים ומרחבים מוגנים.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>בנתוני העירייה הגנים מחולקים לגני חובה (גיל 5) ולגני טרום חובה, בלי הפרדה בין גיל 3 לגיל 4. לכן גני טרום חובה מופיעים בסינון גם לגיל 3 וגם לגיל 4. השיבוץ בפועל נעשה במחלקת החינוך הקדם יסודי.</li>
   <li>מספרי הטלפון של הגנים מופיעים בנתוני העירייה בלי קידומת. בפורטל מוצג טלפון רק כשהקידומת ודאית ({gan_ph} גנים). לשאר הגנים פנו למחלקה.</li>
   <li>לעירייה אין מפת אזורי רישום פתוחה. השיבוץ לגן נעשה לפי הכתובת, ומתפרסם באתר העירייה.</li>
   <li>ברשימת משרד החינוך אין מיקום למעונות, רק כתובת. המיקום במפה נקבע לפי חיפוש הכתובות של GovMap. {dc_approx} מעונות ממוקמים לפי מספר בית סמוך או לפי הרחוב, וזה מצוין בכרטיס.</li>
   <li>"בתהליך רישוי" פירושו שהמעון עדיין לא קיבל רישיון בתוקף. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>המקלטים והמרחבים המוגנים לפי העירייה ({shel}), כולל מרחבים מוגנים במוסדות חינוך ומיגוניות. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
   <li>הגינות והפארקים מגיעים מ־OpenStreetMap. ייתכן שחסרות גינות חדשות, בעיקר בשכונות החדשות.</li>
   <li>תורים לטיפת חלב: מוקד משרד הבריאות ‎*5400.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">מערכת ה־GIS הפתוחה של עיריית ראש העין (ArcGIS Online): גני ילדים, מקלטים ומרחבים מוגנים, גני שעשועים ({play_g}), שכונות ורחובות. אתר העירייה: מרכזים קהילתיים, פרטי קשר ומועדי רישום. משרד החינוך (מעונות יום בפיקוח: {dc_e}, מהם {dc_rec} מוכרים לסבסוד), משרד הבריאות (טיפות חלב), GovMap (איתור כתובות) ו־OpenStreetMap (גבול העיר ומפת הרקע, גינות, {play_o} גני שעשועים נוספים ומרכזים קהילתיים; © תורמי OpenStreetMap, ברישיון ODbL). הנתונים נאספו ב־4 בדצמבר 2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>'''

CITY = {
    'full': 'ראש העין', 'lat0': 32.0924, 'lon0': 34.9638,
    'src': {'g': 'עיריית ראש העין, מה־GIS העירוני ומאתר העירייה', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'rhkids1', 'theme': 'pp-theme', 'intro': 'rhkids-intro'},
    'code': 'RHA1', 'main': 'r', 'names': {'r': 'ראש העין'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'בראש העין',
    'introSrc': 'המידע מגיע מעיריית ראש העין, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'המחלקה לחינוך קדם יסודי (גני ילדים), עיריית ראש העין', 'rows': [
            ['טלפון', {'tel': '03-9007327'}],
            ['מענה טלפוני', 'א׳-ה׳ 08:30-12:00'],
            ['קבלת קהל', 'ב׳ 08:30-10:00, דב גרונר 3 פינת המתמיד 9'],
            ['מידע', {'href': 'https://www.rosh-haayin.muni.il/המחלקה-לחינוך-קדם-יסודי/', 'label': 'דף המחלקה באתר העירייה'}]]},
        {'t': 'רישום לגני ילדים', 'rows': [
            ['רישום לתשפ״ח', '10.1.2027 עד 31.1.2027, מקוון בלבד באתר העירייה'],
            ['מידע', {'href': 'https://www.rosh-haayin.muni.il/476/', 'label': 'רישום למוסדות חינוך, באתר העירייה'}]]},
        {'t': 'מחלקת לידה עד שלוש (מעונות יום)', 'rows': [
            ['טלפון', {'tel': '074-7910447'}],
            ['מענה טלפוני', 'א׳-ה׳ 08:30-12:00'],
            ['מידע', {'href': 'https://www.rosh-haayin.muni.il/מחלקת-לידה-עד-שלוש/', 'label': 'דף המחלקה באתר העירייה'}]]}],
        'notes': ['הפרטים נלקחו מאתר העירייה ב־4.12.2026. לפי אתר העירייה, הרישום לגני הילדים לשנת תשפ״ח מתקיים בין 10.1.2027 ל־31.1.2027, באופן מקוון. חובת הרישום חלה גם על ילדים שכבר לומדים בגן עירוני.']},
    'info': INFO, 'slug': 'rosh-haayin', 'site': 'https://parentsportal.org.il/rosh-haayin/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('קריית אונו', 'ראש העין').replace('/kiryat-ono/', '/rosh-haayin/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('גני ילדים ומעונות יום, עם אזור הרישום שלכם', 'גני ילדים ומעונות יום, עם סינון לפי גיל', 1)
rep('בקריית אונו', 'בראש העין')
rep('קריית אונו', 'ראש העין')
rep('/kiryat-ono/', '/rosh-haayin/')
rep('למשל הזמיר 12', 'למשל שבזי 10', 1)
assert 'קריית אונו' not in head and 'kiryat-ono' not in head, [m.start() for m in re.finditer('kiryat-ono|קריית אונו', head)]
os.makedirs('rosh-haayin', exist_ok=True)
open('rosh-haayin/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
