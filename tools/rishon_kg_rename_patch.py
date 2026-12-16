"""Rishon LeZion: rename 11 kindergartens to their names in the municipal lists for תשפ״ז (approved by the user, 16.12.2026).
Each one is a map point with the same kindergarten number at the same address as a list row, under another name.
Age and stream are taken from the list too. No place is deleted; the old name is kept in the field was (not shown).
Data block only. Idempotent. Run from the repository root, after tools/rishon_new_kg_patch.py when the city is rebuilt:
    python3 tools/rishon_kg_rename_patch.py
"""
import json, re, sys
PATH = 'rishon-lezion/index.html'
MEG = {'m': 'ממלכתי', 'r': 'חינוך ממלכתי דתי', 'k': 'מוכר לא רשמי', 'h': 'חרדי / חב"ד'}
# number, address on the map, current name, new name, list section, age
ROWS = [
    ('256', 'התירוש 6', 'גן שיר שמח', 'גן בית על העץ', 'm', '3'),
    ('165', 'אברבנאל 41', "גן הג'ירף", 'גן דוכיפת', 'm', '3,4'),
    ('772', 'אלי יבלון 19', 'גן ציפור קטנה בלב', 'גן נרקיס', 'm', '4,5'),
    ('771', 'אלי יבלון 19', 'גן לרותי יום הולדת', 'גן רקפת', 'm', '3,4'),
    ('51', 'גן יבנה 3', 'גן נוצת בית החלומות', 'גן ריח של שוקולד', 'm', '3,4'),
    ('429', 'ויניק 39', 'גן המחבוא של הרוח', 'גן כחול ולבן', 'r', '4,5'),
    ('428', 'ויניק 39', 'גן סיפורים שאהבתי', 'גן סוכת שלום', 'r', '3,4'),
    ('23', 'ביל"ו 2', 'גן חיפושית', 'גן פרפר נחמד', 'r', '3,4'),
    ('438', 'אפרים קישון 14', 'גן בייגלה', 'גן שיר המעלות', 'r', '3'),
    ('277', 'אלתרמן 1', 'גן תורני', 'גן מגן אברהם בנים', 'k', '4'),
    ('80', 'מורדי הגיטאות 58', 'גן כמו סיפורים', 'גן בני מנחם חב"ד בנים (צעירים)', 'h', '3,4'),
]
s = open(PATH, encoding='utf-8').read()
m = re.search(r'(<script id="data" type="application/json">)(.*?)(</script>)', s, re.S)
d = json.loads(m.group(2).replace('<\\/', '</'))
n = 0
for num, a, old, new, sec, age in ROWS:
    hit = [p for p in d['pts'] if p['c'] == 'gan' and p.get('num') == num and p.get('a') == a and p['n'] in (old, new)]
    if len(hit) != 1:
        sys.exit('expected one kindergarten for %s %s %s, found %d' % (num, a, old, len(hit)))
    p = hit[0]
    if p['n'] == new:
        continue
    p['was'] = p['n']; p['n'] = new; p['meg'] = MEG[sec]; p['age'] = age; n += 1
s = s[:m.start(2)] + json.dumps(d, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/') + s[m.end(2):]
open(PATH, 'w', encoding='utf-8').write(s)
print('renamed', n)
