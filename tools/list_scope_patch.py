"""Shared code (all cities), 18.12.2026: results counter and a "בכל העיר / באזור המפה" switch in the list tab.
- The list tab opens with a short line: how many places are listed, and two buttons to choose the scope.
- "באזור המפה" keeps only places inside the part of the map that is on screen, and the list follows the map
  (refreshed a moment after the map stops moving, not while the keyboard focus is inside the list).
- Open categories stay open when the list is redrawn (before, a filter click inside a category closed it).
Idempotent. Run from the repository root: python3 tools/list_scope_patch.py"""
import glob, sys

OLD_LIST = """  if(state.tab==='list'){
    body.append(el('h2',{class:'sr'},'רשימת המקומות'));
    body.append(contactsBox());
    CATS.forEach(c=>{ if(!state.on[c.id]) return; const list=P.filter(p=>p.c===c.id&&visible(p)).sort((a,b)=>state.home?dist(a,state.home)-dist(b,state.home):a.n.localeCompare(b.n,'he'));
      const sw=swatch(c.id,14);sw.className='sw'; const det=el('details',{class:'sec'}); det.append(el('summary',{style:'cursor:pointer'},el('h3',{style:'display:inline-flex'},sw,c.name+' ('+list.length+')')));det.append(el('div',{style:'margin:6px 0'},suggestBtn(c.id)));
      if(c.id==='gan') det.append(ganFilters()); if(c.id==='daycare') det.append(dcFilters());
      list.forEach(p=>det.append(row(p))); body.append(det); });
    return;
  }"""

NEW_LIST = """  if(state.tab==='list'){
    body.append(el('h2',{class:'sr'},'רשימת המקומות'));
    body.append(contactsBox());
    const inArea=state.scope==='map';LS.sig=viewSig();
    const secs=[];let tot=0;
    CATS.forEach(c=>{ if(!state.on[c.id]) return; const list=P.filter(p=>p.c===c.id&&visible(p)&&(!inArea||inMapView(p))).sort((a,b)=>state.home?dist(a,state.home)-dist(b,state.home):a.n.localeCompare(b.n,'he'));tot+=list.length;
      const sw=swatch(c.id,14);sw.className='sw'; const det=el('details',{class:'sec'});if(LS.open[c.id])det.open=true;det.addEventListener('toggle',()=>{LS.open[c.id]=det.open;}); det.append(el('summary',{style:'cursor:pointer'},el('h3',{style:'display:inline-flex'},sw,c.name+' ('+list.length+')')));det.append(el('div',{style:'margin:6px 0'},suggestBtn(c.id)));
      if(c.id==='gan') det.append(ganFilters()); if(c.id==='daycare') det.append(dcFilters());
      list.forEach(p=>det.append(row(p))); secs.push(det); });
    const sc=el('div',{class:'lscope'});
    const cnt=tot===1?'מקום אחד':tot+' מקומות';
    sc.append(el('p',{class:'lcount',id:'lcount'},el('b',{},cnt),inArea?' באזור שמוצג במפה':' בכל העיר'));
    const bx=el('div',{class:'filters',role:'group','aria-label':'אילו מקומות להציג ברשימה'});
    [['city','בכל העיר'],['map','באזור המפה']].forEach(([v,t])=>{const b=el('button',{class:'f',type:'button',id:'lsc-'+v,'aria-pressed':String((state.scope||'city')===v),'aria-describedby':'lcount'},t);b.onclick=()=>{state.scope=v;render();const f=document.getElementById('lsc-'+v);if(f)f.focus({preventScroll:true});};bx.append(b);});
    sc.append(bx);
    if(inArea){const n=el('div',{class:'gstat'},el('span',{},'הזיזו או הגדילו את המפה, והרשימה תתעדכן.'));if(isMobile()){const b=el('button',{class:'iconbtn',type:'button'},'↑ הצגה במפה');b.onclick=()=>{toMap()};n.append(b);}sc.append(n);}
    body.append(sc);secs.forEach(d=>body.append(d));
    if(inArea&&!tot)body.append(el('p',{class:'note'},'אין מקומות באזור שמוצג במפה לפי הבחירה הנוכחית. אפשר להקטין את המפה, או לבחור "בכל העיר".'));
    return;
  }"""

OLD_DRAW = "function draw(){\n  if(!W) return;\n"
NEW_DRAW = ("/* list tab: scope of the list (whole city or the part of the map on screen) */\n"
            "const LS={open:{},sig:'',t:0};\n"
            "const viewSig=()=>state.scope==='map'?[Math.round(view.x),Math.round(view.y),view.s.toFixed(3),W,H].join(','):'';\n"
            "const inMapView=p=>{if(p.noLoc)return false;if(!W||!H)return true;const [sx,sy]=w2s(p.x,p.y);return sx>=0&&sx<=W&&sy>=0&&sy<=H;};\n"
            "function schedList(){if(state.scope!=='map'||state.tab!=='list'||state.sel!=null||state.form)return;clearTimeout(LS.t);LS.t=setTimeout(()=>{if(state.scope!=='map'||state.tab!=='list'||state.sel!=null||state.form||viewSig()===LS.sig)return;const b=document.getElementById('body');if(b&&b.contains(document.activeElement))return;const pb=document.querySelector('.panelbody');const st=pb?pb.scrollTop:0;render();if(pb)pb.scrollTop=st;},300);}\n"
            "function draw(){\n  if(!W) return;\n  schedList();\n")

OLD_CSS = ".gstat{"
NEW_CSS = (".lscope{margin-top:8px;padding:10px 12px;border:1px solid var(--line);border-radius:10px;background:var(--surface)}\n"
           ".lcount{margin:0;font-size:.95rem}.lscope .filters .f{min-height:36px;padding:6px 14px}\n"
           ".gstat{")
OLD_G = "el('span',{},'במפה מוצגים עכשיו '+n+' גני ילדים'"
NEW_G = "el('span',{},(state.tab==='list'&&state.scope==='map'?'בכל העיר מוצגים עכשיו ':'במפה מוצגים עכשיו ')+n+' גני ילדים'"
MARK = "function schedList()"

n = 0
for f in sorted(glob.glob('*/index.html')):
    s = open(f, encoding='utf-8').read()
    if 'id="city"' not in s:
        continue
    if MARK in s and OLD_G not in s:
        print(f, 'already patched'); continue
    if MARK in s:  # earlier run of this script, before the gan line step
        s = s.replace(OLD_G, NEW_G); open(f, 'w', encoding='utf-8').write(s); n += 1; print(f, 'gan line'); continue
    for a, b in ((OLD_LIST, NEW_LIST), (OLD_DRAW, NEW_DRAW), (OLD_CSS, NEW_CSS), (OLD_G, NEW_G)):
        if s.count(a) != 1:
            sys.exit(f'{f}: anchor found {s.count(a)} times: {a[:60]!r}')
        s = s.replace(a, b)
    open(f, 'w', encoding='utf-8').write(s); n += 1
    print(f, 'patched')
print('patched', n)
