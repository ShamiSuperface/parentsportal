"""Shared code (all cities), 25.12.2026: a second holiday calendar, for kindergartens and daycares of the Arab society.
The calendar the portal had so far is the one of the Jewish society. In a mixed city it must not look as if it applies to all.
- The code and the dates are the same in every city. Only a city with a "hol" field in its city block shows the choice
  between the two calendars; everywhere else nothing changes on screen.
- CFG.hol = {"note": "..."}: a line about the local calendar, shown above the Arab society calendar.
Sources, read on 25.12.2026:
- State kindergartens: https://apps.education.gov.il/mankal/Hodaa.aspx?siduri=365 (circular 0366)
- Recognized unofficial kindergartens: https://apps.education.gov.il/mankal/Hodaa.aspx?siduri=366 (circular 0367)
- Daycares: https://meyda.education.gov.il/files/PreSchool/maonot/not-jewish2026-2027.pdf
Update the dates here (AR) and run again: python3 tools/holiday_sector_patch.py   (repository root; safe to run again).
Run it also after adding a city."""
import json, re

NOTE = ('בעיר מעורבת הרשות המקומית יכולה לקבוע לוח משותף, באישור משרד החינוך. לא מצאנו לוח מקומי באתר העירייה, '
        'ולכן ודאו את הימים מול הגן או המעון.')
# Tel Aviv-Yafo, read on 25.12.2026: https://www.tel-aviv.gov.il/Residents/Education/Pages/KindergartenList.aspx links to the
# ministry calendar, and the city calendar for afternoon care (same page, PDF) follows the Jewish holidays only.
TLV = ('הלוח הזה מתאים לגנים ולמעונות של החינוך הערבי ביפו. העירייה מפנה ללוח של משרד החינוך, ולא מצאנו באתר שלה לוח נפרד ליפו. '
       'לוח הצהרונים של העירייה בנוי לפי חגי ישראל, ולכן ודאו מול הגן גם את ימי הצהרון.')
# Haifa, read on 31.12.2026: https://www.haifa.muni.il/education/kinder-gardens/ (opening days in the questions and answers)
HFA = ('הלוח הזה מתאים לגנים ולמעונות של החינוך הערבי. לפי העירייה, גני החברה הערבית פועלים בימים ב׳ עד ו׳, ובכבאביר בימים א׳ עד ה׳. '
       'בעיר מעורבת אפשר לקבוע לוח משותף, ולכן ודאו את הימים מול הגן או המעון.')
# Safed: one Arab neighbourhood, Akbara, with one kindergarten. No local calendar was found on the municipal site on 1.1.2027
ZFT = ('הלוח הזה מתאים לגן הפרפרים בעכברה, שלפי משרד החינוך שייך לחברה הערבית. לא מצאנו לוח מקומי באתר העירייה, ולכן ודאו את הימים מול הגן.')
# Ma'alot-Tarshiha: the opening days are on the municipal page of the early-childhood department, read on 1.1.2027. The calendar there is of תשפ"א
MLT = ('הלוח הזה מתאים לגנים ולמעונות של החינוך הערבי בתרשיחא. לפי העירייה, הגנים בתרשיחא פועלים בימים ב׳ עד ו׳. '
       'לא מצאנו באתר העירייה לוח עדכני, ולכן ודאו את הימים מול הגן או המעון.')
HOL = {'maalot-tarshiha': {'note': MLT}, 'lod': {'note': NOTE}, 'ramla': {'note': NOTE}, 'tel-aviv': {'note': TLV}, 'haifa': {'note': HFA}, 'nof-hagalil': {'note': NOTE}, 'akko': {'note': NOTE}, 'zefat': {'note': ZFT}}

# [name, first day, last day, note]. all: every kindergarten or daycare. mus: Muslim holidays.
# chr: Christian holidays, [name, Western from, to, Eastern from, to]
CHR = [['חג הצלב', '2026-09-14', '2026-09-14', '2026-09-27', '2026-09-27'],
       ['חג המולד', '2026-12-24', '2026-12-26', '2027-01-06', '2027-01-08'],
       ['ראש השנה האזרחי', '2027-01-01', '2027-01-01', '2027-01-14', '2027-01-14'],
       ['ההתגלות', '2027-01-06', '2027-01-06', '2027-01-19', '2027-01-19'],
       ['יום ראשון של הדקלים', '2027-03-21', '2027-03-21', '2027-04-25', '2027-04-25'],
       ['יום שישי הטוב', '2027-03-26', '2027-03-26', '2027-04-30', '2027-04-30'],
       ['חג הפסחא', '2027-03-28', '2027-03-30', '2027-05-02', '2027-05-04'],
       ['עליית ישו', '2027-05-06', '2027-05-06', '2027-06-10', '2027-06-10'],
       ['חג השבועות הנוצרי', '2027-05-16', '2027-05-17', '2027-06-20', '2027-06-21']]
CHR_DAY = [['חג המולד', '2026-12-25', '2026-12-26', '2027-01-07', '2027-01-08']] + CHR[2:5] + \
          [['חג הפסחא', '2027-03-26', '2027-03-29', '2027-04-30', '2027-05-03']] + CHR[7:]
AR = {
    'gan': {
        'all': [['חופשת החורף', '2026-12-24', '2027-01-08', ''],
                ['חופשת האביב', '2027-03-28', '2027-04-11',
                 'בשבוע של 6 ימים עד 13.4. בגן מוכר שאינו רשמי: עד 13.4, ובשבוע של 6 ימים עד 15.4'],
                ['יום העצמאות', '2027-05-12', '2027-05-12', ''],
                ['החופש הגדול', '2027-07-01', '2027-08-31', 'יום הלימודים האחרון: 30.6.2027']],
        'mus': [['הולדת הנביא', '2026-08-25', '2026-08-26', 'בחופש הגדול'],
                ['עליית הנביא (אל־אסראא ואל־מעראג׳)', '2027-01-05', '2027-01-06', 'בתוך חופשת החורף'],
                ['עיד אל־פיטר', '2027-03-09', '2027-03-12', ''],
                ['עיד אל־אדחא', '2027-05-16', '2027-05-20', ''],
                ['ראש השנה ההיג׳רי', '2027-06-05', '2027-06-06', '']],
        'chr': CHR,
        'ram': 'ברמדאן, החל ב־8.2.2027, יום הלימודים בגנים מסתיים ב־13:00, וביום לימודים ארוך ב־14:00.',
        'src': [['לוח החופשות של משרד החינוך לגנים ולבתי ספר בחברה הערבית', 'https://apps.education.gov.il/mankal/Hodaa.aspx?siduri=365'],
                ['הלוח למוסדות מוכרים שאינם רשמיים', 'https://apps.education.gov.il/mankal/Hodaa.aspx?siduri=366']]},
    'day': {
        'all': [['יום העצמאות', '2027-05-12', '2027-05-12', 'ביום הזיכרון, 11.5, הפעילות עד 12:00'],
                ['חופשת הקיץ', '2027-08-11', '2027-08-31', 'שנת הפעילות מסתיימת ב־10.8.2027']],
        'mus': [['עליית הנביא (אל־אסראא ואל־מעראג׳)', '2027-01-05', '2027-01-05', ''],
                ['עיד אל־פיטר', '2027-03-09', '2027-03-12', ''],
                ['עיד אל־אדחא', '2027-05-16', '2027-05-20', ''],
                ['ראש השנה ההיג׳רי', '2027-06-05', '2027-06-05', '']],
        'chr': CHR_DAY,
        'ram': 'ברמדאן, החל ב־8.2.2027, יום הפעילות מסתיים ב־14:00, ובמעון עם שעות נוספות ב־15:00.',
        'src': [['לוח משרד החינוך למעונות יום בחברה הלא יהודית', 'https://meyda.education.gov.il/files/PreSchool/maonot/not-jewish2026-2027.pdf']]}}

START, END = '/* holidays: Arab society */', '/* end holidays: Arab society */\n'
CODE = START + '\nconst HOLI_AR=' + json.dumps(AR, ensure_ascii=False, separators=(',', ':')) + """;
function vacArab(k){const A=HOLI_AR[k],w=el('div',{});const now=new Date();now.setHours(0,0,0,0);
  const tbl=(heads,rows,last)=>{let nx=false;const t=el('table',{class:'vactbl'},el('tr',{},heads.map(h=>el('th',{},h))));
    rows.forEach(r=>{const past=vD(last(r))<now,n=!past&&!nx;if(n)nx=true;t.append(el('tr',{class:past?'past':n?'next':''},el('td',{},el('b',{},r[0]),r.length===4&&r[3]?el('span',{class:'rs'},r[3]):null),el('td',{},vR(r[1],r[2])),r.length===5?el('td',{},vR(r[3],r[4])):null));});return t;};
  w.append(el('p',{class:'note'},CFG.hol.note));
  w.append(el('h5',{class:'vach'},k==='gan'?'בכל הגנים':'בכל המעונות'),tbl(['חופשה','ימי החופש'],A.all,r=>r[2]));
  w.append(el('h5',{class:'vach'},'חגים מוסלמיים'),tbl(['חג','ימי החופש'],A.mus,r=>r[2]),el('p',{},A.ram));
  w.append(el('h5',{class:'vach'},'חגים נוצריים'),tbl(['חג','לוח מערבי','לוח מזרחי'],A.chr,r=>r[4]>r[2]?r[4]:r[2]));
  if(k==='gan')w.append(el('p',{class:'note'},'ביפו, ברמלה ובלוד יש גם יום חופש לנוצרים במאר ג׳רייס, 16.11.2026.'));
  w.append(el('p',{class:'note'},'החגים ניתנים לפי העדה, ולכן הימים משתנים בין מסגרות. מועדי החגים המוסלמיים כפופים להודעה סופית.'));
  A.src.forEach(([t,h])=>w.append(el('p',{},el('a',{href:h,rel:'noopener noreferrer'},t+' ↗'))));return w;}
""" + END

R = [
    ("function vacBox(){const w=el('div',{class:'vacbox',id:'vacbox'});w.append(el('h4',{},'חופשות בשנת תשפ״ז'));\n",
     "function vacBox(){const w=el('div',{class:'vacbox',id:'vacbox'});w.append(el('h4',{},'חופשות בשנת תשפ״ז'));let sec='he';\n"),
    ("const draw=()=>{tb.replaceChildren();const now=new Date();",
     "const draw=()=>{tb.replaceChildren();if(sec==='ar'){tb.append(vacArab(cur));return;}const now=new Date();"),
    ("tb.append(tbl);tb.append(el('p',{class:'note'},cur==='gan'?",
     "tb.append(tbl);if(CFG.hol)tb.append(el('p',{class:'note'},'הלוח הזה הוא של החברה היהודית. בגנים ובמעונות של החברה הערבית הימים שונים.'));tb.append(el('p',{class:'note'},cur==='gan'?"),
    ("  draw();w.append(tg,tb);return w;}\nfunction renderVacBar()",
     "  if(CFG.hol){const sg=el('div',{class:'yrs',role:'group','aria-label':'לוח חופשות'});\n"
     "    [['he','חברה יהודית'],['ar','חברה ערבית']].forEach(([k,l])=>{const b=el('button',{class:'f',type:'button','aria-pressed':String(k===sec)},l);b.onclick=()=>{sec=k;sg.querySelectorAll('button').forEach(o=>o.setAttribute('aria-pressed',String(o===b)));draw();};sg.append(b);});\n"
     "    w.append(el('p',{},'בעיר יש שני לוחות חופשה שונים. בחרו את הלוח של הגן או המעון:'),sg);}\n"
     "  draw();w.append(tg,tb);return w;}\nfunction renderVacBar()"),
    ("const g=pick(HOLI.gan),d=pick(HOLI.day);if(!g&&!d){bar.hidden=true;return;}\n",
     "const g=pick(HOLI.gan),d=pick(HOLI.day);\n"
     "  const ar=k=>CFG.hol?pick([...HOLI_AR[k].all,...HOLI_AR[k].mus].sort((a,b)=>vD(a[1])-vD(b[1]))):null,ag=ar('gan'),ad=ar('day');if(!g&&!d&&!ag&&!ad){bar.hidden=true;return;}\n"),
    ("  const first=[g,d].filter(Boolean).sort((a,b)=>vD(a[1])-vD(b[1]))[0];\n"
     "  const parts=[];if(g)parts.push('בגנים '+vR(g[1],g[2]));if(d)parts.push('במעונות '+vR(d[1],d[2]));\n"
     "  const nm=(g&&d&&g[0]!==d[0])?g[0]+' / '+d[0]:first[0];\n",
     "  const line=(g,d)=>{const first=[g,d].filter(Boolean).sort((a,b)=>vD(a[1])-vD(b[1]))[0];\n"
     "    const parts=[];if(g)parts.push('בגנים '+vR(g[1],g[2]));if(d)parts.push('במעונות '+vR(d[1],d[2]));\n"
     "    const nm=(g&&d&&g[0]!==d[0])?g[0]+' / '+d[0]:first[0];return [el('b',{},lead(first)+': '+(/^חופשת |^החופש /.test(nm)?'':'חופשת ')+nm),' · '+parts.join(' · ')];};\n"
     "  const one=(t,x,rest)=>el('span',{class:'vacsec'},el('b',{},t+', '+lead(x)+': '),x[0]+' '+rest);\n"
     "  const sec=(t,g,d)=>g&&d&&g[0]===d[0]&&g[1]===d[1]?[one(t,g,g[2]===d[2]?vR(g[1],g[2]):'· בגנים '+vR(g[1],g[2])+' · במעונות '+vR(d[1],d[2]))]:[g&&one(t,g,'בגנים '+vR(g[1],g[2])),d&&one(t,d,'במעונות '+vR(d[1],d[2]))].filter(Boolean);\n"
     "  const L=CFG.hol?el('span',{},sec('חברה יהודית',g,d),sec('חברה ערבית',ag,ad)):el('span',{},...line(g,d));\n"),
    ("el('span',{},el('b',{},lead(first)+': חופשת '+nm),' · '+parts.join(' · ')),more);bar.hidden=false;}",
     "L,more);bar.hidden=false;}"),
    (".vacbox{margin-top:14px;", ".vacsec{display:block}.vach{margin:12px 0 2px;font-size:.92rem}\n.vacbox{margin-top:14px;"),
]


def main():
    for c in [c['slug'] for c in json.load(open('cities.json', encoding='utf-8'))]:
        f = f'{c}/index.html'
        s = open(f, encoding='utf-8', newline='').read()
        if START in s:
            a = s.index(START); b = s.index(END) + len(END)
            s = s[:a] + CODE + s[b:]
        else:
            for old, new in R:
                assert s.count(old) == 1, (c, s.count(old), old[:90])
                s = s.replace(old, new)
            s = s.replace('function vacBox()', CODE + 'function vacBox()', 1)
        m = re.search(r'(<script id="city" type="application/json">)(.*?)(</script>)', s, re.S)
        C = json.loads(m[2])
        if C.get('hol') != HOL.get(c):
            C.pop('hol', None)
            if c in HOL:
                C['hol'] = HOL[c]
            s = s[:m.start(2)] + json.dumps(C, ensure_ascii=False).replace('</', '<\\/') + s[m.end(2):]
        open(f, 'w', encoding='utf-8', newline='').write(s)
        print(c, 'two calendars' if c in HOL else 'ok')


if __name__ == '__main__':
    main()
