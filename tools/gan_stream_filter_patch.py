"""Shared code (all cities), 28.12.2026: kindergartens can be filtered by stream from the list itself, next to the age buttons and the
special education button, and not only read on the card.
- streamOf() sorts the source's own wording into state, state religious, Arab, Haredi, Chabad or Torani. Special education classes are
  sorted by the stream their text names. A text that names no stream stays unsorted: shown under "all", with a count under the buttons.
- The buttons appear only in a city with at least two streams, where the source names the stream of at least half the kindergartens,
  and only for the streams it has.
Idempotent. Run from the repository root, also after a new city and after gan_stream_patch.py: python3 tools/gan_stream_filter_patch.py"""
import json, sys

JS = """/* the stream of a kindergarten, for the filter. '' when the source names none */
const STREAMS=[['m','ממלכתי'],['d','ממלכתי דתי'],['a','ערבי'],['h','חרדי'],['c','חב״ד'],['t','תורני']];
const streamOf=p=>{const m=p.meg||'';return /ערבי/.test(m)?'a':/חרדי|אגודת ישראל/.test(m)?'h':/ממלכתי[ \\-־]דתי|ממ["״]ד|^דתי/.test(m)?'d':/ממלכתי/.test(m)?'m':/חב["״]ד/.test(m)?'c':/תורני/.test(m)?'t':'';};
const streamName=k=>(STREAMS.find(s=>s[0]===k)||['',''])[1];
"""
A = "const visible=p=>{"
AGE = "if(state.age && !(p.age||'').split(',').includes(String(state.age))) return false;"
SP = "draw();render()};box.append(sp);\n"
EDITS = [
    (A, JS + A),
    ("age:null, special:true,", "age:null, stream:null, special:true,"),
    (AGE, AGE + " if(state.stream && streamOf(p)!==state.stream) return false;"),
    ("  const box=el('div',{class:'filters'});\n  (P.some(p=>p.c==='gan'&&p.age)?",
     "  const box=el('div',{class:'filters',role:'group','aria-label':'סינון לפי גיל וחינוך מיוחד'});\n  (P.some(p=>p.c==='gan'&&p.age)?"),
    (SP, SP +
     "  const G=P.filter(p=>p.c==='gan'),has=STREAMS.filter(s=>G.some(p=>streamOf(p)===s[0])),sbox=has.length>1&&G.filter(p=>streamOf(p)).length*2>=G.length?el('div',{class:'filters',role:'group','aria-label':'סינון לפי זרם'}):null;\n"
     "  if(sbox)[[null,'כל הזרמים'],...has].forEach(([v,t])=>{const b=el('button',{class:'f',type:'button','data-stream':v||'all','aria-pressed':String(state.stream===v)},t);b.onclick=()=>{state.stream=v;draw();render()};sbox.append(b)});\n"
     "  const noS=state.stream?G.filter(p=>!streamOf(p)).length:0;\n"),
    ("(state.age?' לגיל '+state.age:'')+(state.special?'':', בלי חינוך מיוחד')+'.'));",
     "(state.age?' לגיל '+state.age:'')+(state.stream?', זרם '+streamName(state.stream):'')+(state.special?'':', בלי חינוך מיוחד')+'.'+(noS?' ב־'+noS+' גנים הזרם לא צוין במקור, והם מופיעים רק תחת \"כל הזרמים\".':'')));"),
    ("state.on.gan&&(state.age||!state.special)", "state.on.gan&&(state.age||state.stream||!state.special)"),
    ("(state.age?'גיל '+state.age:'כל הגילאים')+", "(state.age?'גיל '+state.age:'כל הגילאים')+(state.stream?', זרם '+streamName(state.stream):'')+"),
    ("onclick=()=>{state.age=null;state.special=true;", "onclick=()=>{state.age=null;state.stream=null;state.special=true;"),
]
for c in json.load(open('cities.json', encoding='utf-8')):
    f = f"{c['slug']}/index.html"
    s = open(f, encoding='utf-8').read()
    if 'const streamOf=' in s:
        continue
    for a, b in EDITS:
        if s.count(a) != 1:
            sys.exit(f'{f}: anchor found {s.count(a)} times: {a[:70]!r}')
        s = s.replace(a, b)
    # the daycare filters end with the same line, so only the one inside ganFilters changes
    i = s.index('function ganFilters(){')
    s = s[:i] + s[i:].replace("const wrap=el('div',{},box,st);", "const wrap=el('div',{},box,sbox,st);", 1)
    open(f, 'w', encoding='utf-8').write(s)
    print(c['slug'], 'patched')
