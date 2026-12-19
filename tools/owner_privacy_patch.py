"""Shared code (all cities), 19.12.2026: no private names in the "גוף מפעיל" (operator) line.
The Education Ministry lists the owner of many daycares and family daycares (משפחתונים) by a person's
private name. The project rule is not to copy people's names, so the operator is shown only when it is
clearly an organization: a registered association (ע"ר, עמותה), a municipality,
a network, a health fund, a movement or an institution. Anything else (a private name, a trade name
that repeats the place name, an id number) is hidden.
19.12.2026 (שמי): a company (בע"מ) is not enough by itself, since many carry a person's name. It is
shown only when its name also has one of the organization words below.
Two steps, both safe to run again:
1. The card code checks ownOk(p.own) before showing the line (covers every future data refresh).
2. The "own" value is cleared in the data block when it does not pass, so the names are not in the
   page source either. Run again after every data refresh or new city.
Usage, from the repository root: python3 tools/owner_privacy_patch.py"""
import glob, json, re

Q = '["\'\u05f4]'           # " ' ״
B = '(?:^|[\\s\\-\u2013"\'\u05f4(])'
E = '(?=$|[\\s\\-\u2013"\'\u05f4),.])'
PARTS = ['\u05e2' + Q + '{1,2}\u05e8',             # ע"ר
         '^\u05e8\u05e9\u05ea' + E, B + '\u05e8\u05e9\u05ea' + E,  # רשת
         '^\u05e2\u05d9\u05e8\u05d9\u05d9?\u05ea ',  # עירית / עיריית
         '\u05e0\u05e2\u05de' + Q + '{1,2}\u05ea',  # נעמ"ת
         '\u05d7\u05d1' + Q + '{1,2}\u05d3',        # חב"ד
         '\u05de\u05ea\u05e0' + Q + '?\u05e1',      # מתנ"ס
         ' \u05e2\u05e8$']                          # ער at the end
WORDS = ['עמות', 'מועצה', 'החברה ', 'ויצו', 'אמונה', 'קופת חולים', 'שירותי בריאות', 'מכבי', 'משרד ה',
         'מוסדות', 'הסתדרות', 'איגוד', 'אגודת', 'אגודה', 'ארגון', 'מעונות', '^ועד ', 'מפעלי', 'ישיבת',
         'ישיבה', 'קהילה', 'קהילתי', 'אוניברסיטה', 'בישראל', 'חינוך']
PATTERN = '|'.join(PARTS + WORDS)
ORG = re.compile(PATTERN)

def ok(v):
    return bool(v) and bool(ORG.search(v))

JS = "const OWN_ORG=new RegExp(" + json.dumps(PATTERN, ensure_ascii=False) + ");const ownOk=v=>!!v&&OWN_ORG.test(v);\n"
MARK = 'const OWN_ORG='
ANCHOR = 'function detail(p){'
OLD = "add('גוף מפעיל',p.own)"
NEW = "add('גוף מפעיל',ownOk(p.own)?p.own:'')"
DATA = re.compile(r'(<script id="data" type="application/json">)(.*?)(</script>)', re.S)

total = 0
for f in sorted(glob.glob('*/index.html')):
    s = open(f, encoding='utf-8').read()
    if OLD not in s and NEW not in s:
        continue
    changed = []
    old_js = re.search(r'const OWN_ORG=new RegExp\(.*?\);const ownOk=v=>!!v&&OWN_ORG\.test\(v\);\n', s)
    if old_js and old_js.group(0) != JS:
        s = s[:old_js.start()] + JS + s[old_js.end():]
        changed.append('rule')
    if MARK not in s:
        i = s.find(ANCHOR)
        if i < 0:
            raise SystemExit(f + ': anchor not found')
        s = s[:i] + JS + s[i:]
        changed.append('code')
    if OLD in s:
        s = s.replace(OLD, NEW)
        changed.append('card')
    m = DATA.search(s)
    d = json.loads(m.group(2))
    n = 0
    for p in d.get('pts', []):
        if p.get('own') and not ok(p['own']):
            p['own'] = ''
            n += 1
    if n:
        body = json.dumps(d, ensure_ascii=False, separators=(',', ':'))
        s = s[:m.start(2)] + body + s[m.end(2):]
        changed.append(f'data ({n} cleared)')
    total += n
    open(f, 'w', encoding='utf-8').write(s)
    print(f, ', '.join(changed) or 'already patched')
print('cleared', total)
