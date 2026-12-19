"""Shared code, all cities (19.12.2026):
1. Task 101: a gan with zn shows that registration zone in its card, instead of the zone under its location.
2. Task 61(c), option chosen by Shami: afternoon care (aft) in the gan card, early-childhood classes (chug: a link or text)
   in the community centre card. Shown only when the field has a value. No ninth place type.
3. Task 61(d): "הורדת הנתונים" in the About tab: a CSV built in the browser from the page's own data.
   Left out: businesses (ads), operator names, daycare phones (often private), Wi-Fi details.
Usage: python3 tools/data_fields_patch.py   (repository root; safe to run again)"""
import json

CITIES = [c['slug'] for c in json.load(open('cities.json', encoding='utf-8'))]
R = [
    ("  if(p.c==='gan'||p.c==='daycare'){zonesAt(p.x,p.y).forEach(z=>add(",
     "  if(p.c==='gan')add('צהרון',p.aft);\n"
     "  if(p.c==='gan'&&p.zn){add(CFG.zoneKind[CFG.main]||'אזור רישום',p.zn);}else if(p.c==='gan'||p.c==='daycare'){zonesAt(p.x,p.y).forEach(z=>add("),
    ("  if(p.c==='play'||p.c==='comm'||p.c==='garden'){add('שעות',p.h);}\n",
     "  if(p.c==='play'||p.c==='comm'||p.c==='garden'){add('שעות',p.h);}\n"
     "  if(p.c==='comm'&&p.chug)add('חוגים לגיל הרך',/^https:\\/\\//.test(p.chug)?el('a',{href:p.chug,rel:'noopener noreferrer'},'רשימת החוגים באתר המרכז'):p.chug);\n"),
    ("const c=d.querySelector('.copy');if(c)d.append(c);}}\n  return d;\n}\n",
     "const c=d.querySelector('.copy');d.append(dataBox());if(c)d.append(c);}}\n  return d;\n}\n"
     "function dataRows(){const q=v=>{v=v==null?'':String(v);return /[\",\\n\\r]/.test(v)?'\"'+v.replace(/\"/g,'\"\"')+'\"':v;};\n"
     "  const H=['סוג','שם','כתובת','עיר','קו רוחב','קו אורך','גילאים','זרם','אזור רישום','מספר גן או סמל מעון','רישוי','מוכר לסבסוד','טלפון','מיקום','מקור'];\n"
     "  const rows=[H];BASE.filter(p=>p.c!=='biz'&&!p.noLoc).forEach(p=>{const zn=p.c==='gan'||p.c==='daycare'?(p.c==='gan'&&p.zn?p.zn:zonesAt(p.x,p.y).map(z=>z.n).join('; ')):'';\n"
     "    rows.push([(CAT[p.c]||{}).one||p.c,p.n,p.a||'',p.out?(p.oc||'מחוץ לעיר'):cityName(p),(+p.lat).toFixed(6),(+p.lon).toFixed(6),p.age?ageTxt(p.age):(p.ages||''),p.meg||'',zn,p.num||p.sem||'',p.c==='daycare'?(p.st||''):'',p.rec?'כן':'',p.c==='daycare'?'':(p.ph||''),p.approx?'משוער':'',SRC[p.src]||p.src||'']);});\n"
     "  return rows.map(r=>r.map(q).join(',')).join('\\r\\n');}\n"
     "function dataBox(){const b=el('div',{class:'databox'});b.append(el('h3',{},'הורדת הנתונים'));\n"
     "  b.append(el('p',{class:'note'},'כל המקומות במפה של '+CFG.full+' בקובץ אחד (CSV, נפתח באקסל), עם קואורדינטות ומקור לכל שורה. בלי עסקים, בלי שמות של גופים מפעילים ובלי טלפונים של מעונות. נתוני OpenStreetMap: © תורמי OpenStreetMap, ברישיון ODbL.'));\n"
     "  const bt=el('button',{class:'iconbtn',type:'button',style:'margin:2px 0 18px'},'הורדת קובץ הנתונים');bt.onclick=()=>{try{const u=URL.createObjectURL(new Blob(['\\ufeff'+dataRows()],{type:'text/csv;charset=utf-8'}));const a=el('a',{href:u,download:'parentsportal-'+CFG.slug+'.csv'});document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),4000);track('data',null,CFG.slug);}catch(e){toast('ההורדה לא הצליחה בדפדפן הזה');}};\n"
     "  b.append(bt);return b;}\n"),
]
for slug in CITIES:
    f = f'{slug}/index.html'
    s = open(f, encoding='utf-8').read()
    if 'function dataBox(' in s:
        print(slug, 'already patched'); continue
    for a, b in R:
        assert s.count(a) == 1, (slug, a[:60], s.count(a))
        s = s.replace(a, b)
    open(f, 'w', encoding='utf-8').write(s)
    print(slug, 'patched')
