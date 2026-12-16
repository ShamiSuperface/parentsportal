"""Shared code (all cities), 16.12.2026: the "מיקום" line on a card is shown for every kind of place that has approx,
not only daycares, and approx 4 means a location by the address in the municipal kindergarten list.
Values: 2 nearby house number, 3 (and 1) street midpoint, 4 address from the municipal list (not the municipal map).
Idempotent. Run from the repository root: python3 tools/approx_note_patch.py"""
import glob, sys
OLD_DC = "add('סמל מעון',p.sem);if(p.approx)add('מיקום',p.approx===2?'לפי מספר בית סמוך':'משוער, לפי הרחוב');}"
NEW_DC = "add('סמל מעון',p.sem);}\n  if(p.approx)add('מיקום',p.approx===4?'משוער, לפי הכתובת ברשימת הגנים של העירייה':p.approx===2?'לפי מספר בית סמוך':'משוער, לפי הרחוב');"
n = 0
for f in sorted(glob.glob('*/index.html')):
    s = open(f, encoding='utf-8').read()
    if "p.approx===4" in s:
        continue
    if s.count(OLD_DC) != 1:
        if 'id="city"' in s:
            sys.exit('anchor not found in ' + f)
        continue
    open(f, 'w', encoding='utf-8').write(s.replace(OLD_DC, NEW_DC)); n += 1
print('patched', n)
