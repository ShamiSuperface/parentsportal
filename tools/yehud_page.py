"""Create yehud/index.html from the Rosh HaAyin page (shared code), with Yehud-Monosson's three JSON blocks and fixed strings.
Usage: python3 tools/yehud_page.py DATA_JSON WALK_JSON   (run from the repository root)"""
import json, re, sys, urllib.parse, os

SRC = 'rosh-haayin/index.html'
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
gan_lvl = sum(1 for p in D['pts'] if p['c'] == 'gan' and ('טרום חובה' in p.get('meg', '') or 'חובה (גיל 5)' in p.get('meg', '')))
gard_g, gard_o = cnt('garden', src='g'), cnt('garden', src='o')
dc_noloc = [p['n'] for p in D['pts'] if p['c'] == 'daycare' and p.get('noLoc')]

INFO = f"""
  <p>הפורטל מרכז לתושבי יהוד-מונוסון עם ילדים מלידה ועד גיל 4 את המקומות הרלוונטיים בעיר, כולל נווה מונוסון.</p>
  <h3>מה תמצאו בפורטל</h3>
  <ul>
   <li>גני ילדים עירוניים, לפי מערכת ה־GIS של העירייה: {gan_reg} גנים רגילים ו־{gan_sp} גני חינוך מיוחד.</li>
   <li>מעונות יום ומשפחתונים בפיקוח משרד החינוך.</li>
   <li>מתנ"סים, ספריות ובתי תרבות.</li>
   <li>{tipa_line}</li>
   <li>גינות ציבוריות, חורשות ופארקים.</li>
   <li>גני שעשועים, עם סימון מתקנים לפעוטות, הצללה ונגישות לפי העירייה.</li>
   <li>מקלטים ציבוריים, מיגוניות ומחסה המוני.</li>
  </ul>
  <p>במעונות היום מסומנים המעונות המוכרים לסבסוד, לפי רשימת משרד החינוך. אפשר לשמור גנים ומעונות ב"רשימה שלי" כדי להשוות ולהתקשר.</p>
  <h3>מה כדאי לדעת</h3>
  <ul>
   <li>לפי מחלקת גני הילדים, רוב הגנים בעיר דו־גיליים, וההרכב הגילאי של כל גן נקבע בסוף תקופת הרישום. לכן אין בפורטל סינון לפי גיל. כשהעירייה מציינת אם גן הוא טרום חובה או חובה, זה מופיע בכרטיס ({gan_lvl} גנים).</li>
   <li>אזורי הרישום שבמפת העירייה הם של בתי הספר היסודיים, ולכן לא הוצגו. השיבוץ לגן נעשה במחלקת גני הילדים לפי הכתובת.</li>
   <li>ברשימת משרד החינוך אין מיקום למעונות, רק כתובת. המיקום במפה נקבע לפי מספרי הבתים במפת העירייה. {dc_approx} מעונות ממוקמים לפי מספר בית סמוך, וזה מצוין בכרטיס.{(' ' + str(len(dc_noloc)) + ' מעון (' + ', '.join(dc_noloc) + ') לא אותר במפה, כי הרחוב שלו לא מופיע עדיין במפת העירייה. הוא מופיע ברשימה.') if dc_noloc else ''}</li>
   <li>"בתהליך רישוי" פירושו שהמעון עדיין לא קיבל רישיון בתוקף. לפני רישום בדקו מחיר, זמינות מקום וסטטוס עדכני.</li>
   <li>המקלטים לפי העירייה ({shel}): מקלטים ציבוריים ביהוד ובנווה מונוסון, מיגוניות ומחסה המוני. מקלטים בבתי ספר, בגנים ומקלטים פרטיים לא הוצגו. בשעת חירום פעלו לפי הנחיות פיקוד העורף ועדכוני העירייה.</li>
   <li>חלק מהגינות מגיעות מסקר הגינון של העירייה ({gard_g}) וחלק מ־OpenStreetMap ({gard_o}). ייתכן שחסרות גינות, בעיקר בשכונות החדשות.</li>
   <li>תורים לטיפת חלב: מוקד משרד הבריאות ‎*5400.</li>
  </ul>
  <h3>מדידת מרחק</h3>
  <p>כפתור "מדידה" בצד המפה מפעיל מדידת מרחק בין נקודות ציון. כל לחיצה על המפה מוסיפה נקודה, ומוצגים המרחק של כל קטע, המרחק הכולל וזמן הליכה משוער. המרחק בכל קטע מחושב כמסלול הליכה לפי רשת הרחובות. כשנקודה רחוקה מרחוב, הקטע שלה נמדד בקו אווירי, ותיבת המדידה מציינת זאת. המסלול משוער ולא מתחשב במעברי חצייה וברמזורים.</p>
  <h3>הוספת מקומות</h3>
  <p>חסר מקום? בכל קטגוריה יש כפתור "הציעו מקום". ההצעה נשלחת בהודעת WhatsApp למנהל המפה, ומקומות שאושרו מתווספים למפה בעדכון הבא ומסומנים במקור "הצעת גולשים".</p>
  <h3>פרטיות</h3>
  <p>הפורטל סופר כניסות ושימוש באופן אנונימי, כדי לדעת מה מועיל להורים: כמה נכנסו, אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת שאתם מזינים והמיקום שלכם נשארים במכשיר שלכם ולא נשלחים לשום מקום. לא נאספים שמות או מספרי טלפון, ואין עוגיות.</p>
  <h3>מקורות המידע</h3>
  <p class="note">מערכת ה־GIS של עיריית יהוד-מונוסון: גני ילדים, גני שעשועים ({play_g}), מקלטים ומיגוניות, מתנ"סים וספריות, סקר הגינון, שכונות, מספרי בתים וגבול העיר. פורטל החינוך של העירייה: פרטי קשר ומידע על הרישום. משרד החינוך (מעונות יום בפיקוח: {dc_e}, מהם {dc_rec} מוכרים לסבסוד), משרד הבריאות (טיפות חלב) ו־OpenStreetMap דרך Overture Maps (מפת הרקע, גינות ופארקים, {play_o} גני שעשועים נוספים; © תורמי OpenStreetMap, ברישיון ODbL). הנתונים נאספו ב־18 בדצמבר 2026.</p>
  <p class="copy">© כל הזכויות שמורות ל־SuperFace שמי אוסטרובסקי 2026</p>"""

CITY = {
    'full': 'יהוד-מונוסון', 'lat0': 32.0335, 'lon0': 34.888,
    'src': {'g': 'עיריית יהוד-מונוסון, מה־GIS העירוני', 'm': 'משרד הבריאות, מאתר טיפות החלב', 'o': 'OpenStreetMap',
            'e': 'משרד החינוך, איתור מעונות יום בפיקוח', 'u': 'הצעת גולשים, אושרה על ידי מנהל המפה'},
    'keys': {'state': 'yhkids1', 'theme': 'pp-theme', 'intro': 'yhkids-intro'},
    'code': 'YHD1', 'main': 'r', 'names': {'r': 'יהוד-מונוסון'}, 'multi': False,
    'zoneKind': {'r': 'אזור רישום'},
    'inCity': 'ביהוד-מונוסון',
    'introSrc': 'המידע מגיע מעיריית יהוד-מונוסון, ממשרדי הממשלה ומ־OpenStreetMap. השימוש בפורטל חינם.',
    'devNote': '',
    'contacts': {'cards': [
        {'t': 'מחלקת גני ילדים, אגף החינוך, עיריית יהוד-מונוסון', 'rows': [
            ['טלפון', {'tel': '03-5391279'}],
            ['קבלת קהל ומענה טלפוני', 'ב׳ 15:30-18:00, ה׳ 9:00-12:00'],
            ['דוא"ל', {'ltr': 'Secganim@ye-mo.org.il'}],
            ['מידע', {'href': 'https://ye-mo-edu.org.il/3-6/', 'label': 'דף המחלקה בפורטל החינוך העירוני'}]]},
        {'t': 'רישום לגני ילדים', 'rows': [
            ['רישום', 'מקוון, באתר הרישום של העירייה'],
            ['מידע', {'href': 'https://ye-mo-edu.org.il/הנחיות-וטפסים-לרישום/', 'label': 'הנחיות וטפסים לרישום'}]]},
        {'t': 'מחלקת הגיל הרך (לידה עד 3)', 'rows': [
            ['קבלת קהל ומענה טלפוני', 'א׳, ב׳ וה׳ 8:00-15:00'],
            ['מידע', {'href': 'https://ye-mo-edu.org.il/0-3/', 'label': 'דף המחלקה בפורטל החינוך העירוני'}]]}],
        'notes': ['הפרטים נלקחו מפורטל החינוך של העירייה ב־18.12.2026. מועדי הרישום לתשפ״ח לא הופיעו שם בבדיקה. גני הילדים פועלים בימים א׳-ה׳ 07:30-14:00 וביום ו׳ 07:30-12:45.']},
    'info': INFO, 'slug': 'yehud', 'site': 'https://parentsportal.org.il/yehud/'}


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
txt = urllib.parse.unquote(fab.split('text=', 1)[1]).replace('ראש העין', 'יהוד-מונוסון').replace('/rosh-haayin/', '/yehud/')
head = head.replace(fab, 'https://wa.me/?text=' + urllib.parse.quote(txt, safe=''))


def rep(a, b, n=None):
    global head
    c = head.count(a)
    assert c and (n is None or c == n), (a, c)
    head = head.replace(a, b)


rep('גני ילדים ומעונות יום, עם סינון לפי גיל', 'גני ילדים ומעונות יום, עם מרחק הליכה מהבית', 1)
rep('בראש העין', 'ביהוד-מונוסון')
rep('ראש העין', 'יהוד-מונוסון')
rep('/rosh-haayin/', '/yehud/')
rep('למשל שבזי 10', 'למשל ויצמן 7', 1)
assert 'ראש העין' not in head and 'rosh-haayin' not in head, [m.start() for m in re.finditer('rosh-haayin|ראש העין', head)]
os.makedirs('yehud', exist_ok=True)
open('yehud/index.html', 'w', encoding='utf-8').write(head + rest)
print('ok', len(head + rest))
