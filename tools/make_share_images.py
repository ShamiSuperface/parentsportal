"""Build the link-preview images (og:image) for every city and for the landing page.
Usage: python3 tools/make_share_images.py   (run from the repository root)
Reads the city map from each city's data block, so the image follows the data.
Writes <slug>/share.jpg and share.jpg at the root (pass 'home' alone to render only the root one), 1200x630, JPEG, well under 300KB (WhatsApp)."""
import json, re, os, sys, tempfile, subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# every city in cities.json (the one list of cities). Another name only where the full one is too long for the card, or unclear alone
SHORT = {'modiin': 'מודיעין מכבים רעות', 'azor': 'מועצת אזור'}
CITIES = [(c['slug'], SHORT.get(c['slug'], c['name'])) for c in json.load(open(os.path.join(ROOT, 'cities.json'), encoding='utf-8'))]
# two towns with fields between them: the image is framed on this one (the hood field of the places)
FRAME = {'binyamina': 'בנימינה'}
COLORS = {'gan': '#d1495b', 'daycare': '#e07a1f', 'tipa': '#2f7fc1', 'play': '#c99400', 'garden': '#2e9e4f',
          'comm': '#7a4fb5', 'shelter': '#3b3f46', 'biz': '#c2417a'}
LOGO = ''.join(f'<g transform="rotate({r} 50 50)"><path d="M54 46 L54 26 A20 20 0 0 1 74 6 A20 20 0 0 1 94 26 A20 20 0 0 1 74 46 Z" fill="{c}"/><circle cx="74" cy="26" r="6.5" fill="#fff"/></g>'
               for r, c in [(0, '#d1495b'), (90, '#2f7fc1'), (180, '#c99400'), (270, '#2e9e4f')]) + '<circle cx="50" cy="50" r="3" fill="#1f6b52"/>'
W, H = 1200, 630
LOGO2 = LOGO.replace('#d1495b', '#e0566b').replace('#2f7fc1', '#3a86c8').replace('#c99400', '#f0b323').replace('#2e9e4f', '#3aa05c')


def dec(a):
    o = [(a[0], a[1])]
    for i in range(2, len(a), 2):
        o.append((o[-1][0] + a[i], o[-1][1] + a[i + 1]))
    return o


def city_svg(slug):
    """The city map, scaled to cover the whole image (the card in the middle hides its centre)."""
    s = open(os.path.join(ROOT, slug, 'index.html'), encoding='utf-8').read()
    m = re.search(r'<script id="data" type="application/json">(.*?)</script>', s, re.S)
    d = json.loads(m.group(1).replace('<\\/', '</'))
    rings = [dec(r) for r in d['boundary']]
    xs = [x for r in rings for x, _ in r]; ys = [y for r in rings for _, y in r]
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    # frame the built-up area (where the places are), not the whole municipal boundary
    P = sorted(p['x'] for p in d['pts'] if not p.get('noLoc') and not p.get('out') and FRAME.get(slug, p.get('hood')) == p.get('hood'))
    Q = sorted(p['y'] for p in d['pts'] if not p.get('noLoc') and not p.get('out') and FRAME.get(slug, p.get('hood')) == p.get('hood'))
    q = lambda v, f: v[int(f * (len(v) - 1))]
    x0, x1, y0, y1 = q(P, .03), q(P, .97), q(Q, .03), q(Q, .97)
    sc = max(W / (x1 - x0), H / (y1 - y0))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    T = lambda x, y: (round(W / 2 + (x - cx) * sc, 1), round(H / 2 - (y - cy) * sc, 1))
    path = lambda pts, close: 'M' + 'L'.join(f'{a},{b}' for a, b in (T(x, y) for x, y in pts)) + ('Z' if close else '')
    bd = ''.join(path(r, True) for r in rings)
    greens = ''.join(path(dec(g[1:]), True) for g in d['green'] if g[0] in (0, 3))
    water = ''.join(path(dec(g[1:]), True) for g in d['green'] if g[0] == 1)
    main = ''.join(path(dec(r[1:]), False) for r in d['roads'] if r[0] <= 1)
    sec = ''.join(path(dec(r[1:]), False) for r in d['roads'] if r[0] in (2, 3))
    order = ['shelter', 'comm', 'garden', 'play', 'tipa', 'daycare', 'gan', 'biz']
    dots = []
    for c in order:
        ps = [T(p['x'], p['y']) for p in d['pts'] if p.get('c') == c and not p.get('noLoc') and not p.get('out')]
        dots.append(f'<g fill="{COLORS.get(c, "#888")}" stroke="#fff" stroke-width="1.2">' + ''.join(f'<circle cx="{x}" cy="{y}" r="5.5"/>' for x, y in ps) + '</g>')
    return (f'<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg">'
            f'<defs><clipPath id="cb"><path d="{bd}" clip-rule="evenodd"/></clipPath></defs>'
            f'<path d="{bd}" fill="#f7f8f4" fill-rule="evenodd"/>'
            f'<g clip-path="url(#cb)"><path d="{greens}" fill="#cfe3c4"/><path d="{water}" fill="#bcd8e6"/>'
            f'<path d="{sec}" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<path d="{main}" fill="none" stroke="#f0dc9f" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/></g>'
            f'<path d="{bd}" fill="none" stroke="#8aa596" stroke-width="2.5" stroke-dasharray="8 6"/>'
            + ''.join(dots) + '</svg>')


def counts(slug):
    s = open(os.path.join(ROOT, slug, 'index.html'), encoding='utf-8').read()
    d = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', s, re.S).group(1).replace('<\\/', '</'))
    n = {}
    for p in d['pts']:
        n[p['c']] = n.get(p['c'], 0) + 1
    return n


def page(name, url_text, map_svg, n):
    """Same "numbers poster" style as the home page. Everything that matters sits in the centre square
    (285..915), because WhatsApp status and small previews crop a square from the middle.
    The wide view shows the city map around the card."""
    size = 96 if len(name) <= 8 else 80 if len(name) <= 11 else 64
    return f'''<!doctype html><html lang="he" dir="rtl"><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Rubik:wght@500;700;800&display=swap" rel="stylesheet">
<style>
*{{box-sizing:border-box;margin:0}}
html,body{{width:{W}px;height:{H}px;overflow:hidden}}
body{{background:#e9ece4;font-family:Rubik,sans-serif;color:#1d2a24;position:relative}}
.bg{{position:absolute;inset:0}}
.card{{position:absolute;left:{(W - 600) // 2}px;top:15px;width:600px;height:600px;background:#f6f4ee;border-radius:44px;
  box-shadow:0 10px 40px rgba(20,40,30,.3);display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:0 36px}}
.brand{{display:flex;align-items:center;gap:12px;font-size:30px;font-weight:700}}
.brand svg{{width:54px;height:54px}}
.city{{font-size:{size}px;line-height:1.02;font-weight:800;letter-spacing:-.02em;margin-top:18px}}
.tag{{font-size:40px;line-height:1.1;font-weight:800;margin-top:10px}}.tag .c1{{color:#d1435a}}.tag .c2{{color:#2f78b8}}
.nums{{display:flex;gap:12px;margin-top:24px;width:100%}}
.b{{flex:1;border-radius:24px;padding:12px 16px;text-align:right}}
.b b{{display:block;font-size:46px;font-weight:800;line-height:1}}.b span{{font-size:22px;font-weight:700}}
.url{{font-size:24px;font-weight:700;color:#2f6f5e;direction:ltr;margin-top:20px}}
</style></head><body>
<div class="bg">{map_svg}</div>
<div class="card">
<div class="brand"><svg viewBox="0 0 100 100">{LOGO2}</svg>פורטל הגיל הרך</div>
<div class="city">{name}</div>
<div class="tag"><span class="c1">ליד הבית.</span> <span class="c2">במפה אחת.</span></div>
<div class="nums"><div class="b" style="background:#e0566b;color:#2a0710"><b>{n.get('gan', 0):,}</b><span>גני ילדים</span></div>
<div class="b" style="background:#3a86c8;color:#06192c"><b>{n.get('daycare', 0):,}</b><span>מעונות יום</span></div>
<div class="b" style="background:#f0b323;color:#2a1d00"><b>{n.get('play', 0):,}</b><span>גני שעשועים</span></div></div>
<div class="url">{url_text}</div>
</div></body></html>'''


def home_page():
    """The landing page in the same "numbers poster" style as the home page itself.
    The centre square (285..915) holds the title and the address, so the WhatsApp status crop keeps them.
    The colored number blocks sit on the two sides and show only in the wide preview.
    Totals are read from the home page (sync_cities.py writes them), so the image follows the data."""
    s = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
    nums = re.findall(r'<li class="band b-(\w+)"><b data-to="(\d+)">[^<]*</b><span>([^<]+)</span>', s)
    n_cities = len(json.load(open(os.path.join(ROOT, 'cities.json'), encoding='utf-8')))
    ink = {'red': '#2a0710', 'blue': '#06192c', 'yellow': '#2a1d00', 'green': '#03200c', 'purple': '#140733'}
    bg = {'red': '#e0566b', 'blue': '#3a86c8', 'yellow': '#f0b323', 'green': '#3aa05c', 'purple': '#8a6ae0'}
    blk = lambda c, v, t: f'<div class="b" style="background:{bg[c]};color:{ink[c]}"><b>{int(v):,}</b><span>{t}</span></div>'
    right = ''.join(blk(*x) for x in nums[0:2])   # in RTL the first blocks read first, on the right
    left = ''.join(blk(*x) for x in nums[2:4])
    logo = LOGO2
    return f'''<!doctype html><html lang="he" dir="rtl"><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Rubik:wght@500;700;800&display=swap" rel="stylesheet">
<style>
*{{box-sizing:border-box;margin:0}}
html,body{{width:{W}px;height:{H}px;overflow:hidden}}
body{{background:#f6f4ee;font-family:Rubik,sans-serif;color:#1d2a24;position:relative}}
.side{{position:absolute;top:24px;bottom:24px;width:245px;display:flex;flex-direction:column;gap:14px}}
.side.r{{right:24px}}.side.l{{left:24px}}
.b{{flex:1;border-radius:30px;padding:20px 22px;display:flex;flex-direction:column;justify-content:space-between}}
.b b{{font-size:64px;font-weight:800;line-height:1;letter-spacing:-.01em}}
.b span{{font-size:28px;font-weight:700}}
.mid{{position:absolute;left:{(W - 630) // 2}px;top:0;width:630px;height:{H}px;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center}}
.brand{{display:flex;align-items:center;gap:14px;font-size:34px;font-weight:700}}
.brand svg{{width:62px;height:62px}}
h1{{font-size:104px;line-height:.98;font-weight:800;letter-spacing:-.02em;margin-top:26px}}
h1 span{{display:block}}.c1{{color:#d1435a}}.c2{{color:#2f78b8}}
.sub{{font-size:29px;font-weight:500;color:#56645c;margin-top:22px}}
.url{{font-size:30px;font-weight:700;color:#2f6f5e;direction:ltr;margin-top:12px}}
</style></head><body>
<div class="side r">{right}</div><div class="side l">{left}</div>
<div class="mid"><div class="brand"><svg viewBox="0 0 100 100">{logo}</svg>פורטל הגיל הרך</div>
<h1><span>הכול</span><span class="c1">ליד הבית.</span><span class="c2">במפה אחת.</span></h1>
<div class="sub">גנים, מעונות וגני שעשועים ב־{n_cities} ערים</div>
<div class="url">parentsportal.org.il</div></div></body></html>'''


def main():
    only = set(sys.argv[1:])  # optional: slugs to render, so a new city does not rewrite the other images
    jobs = [(os.path.join(ROOT, slug, 'share.jpg'), page(name, f'parentsportal.org.il/{slug}', city_svg(slug), counts(slug))) for slug, name in CITIES if not only or slug in only]
    if not only or 'home' in only:
        jobs.append((os.path.join(ROOT, 'share.jpg'), home_page()))
    tmp = tempfile.mkdtemp()
    todo = []
    for i, (out, html) in enumerate(jobs):
        f = os.path.join(tmp, f'{i}.html')
        open(f, 'w', encoding='utf-8').write(html)
        todo.append([f, out])
    # Chromium through the Node Playwright that is installed with the browser
    js = ("const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();"
          f"const pg=await b.newPage({{viewport:{{width:{W},height:{H}}},deviceScaleFactor:1}});"
          "for(const [f,o] of JSON.parse(process.argv[1])){await pg.goto('file://'+f,{waitUntil:'networkidle'});"
          "await pg.evaluate(()=>document.fonts.ready);await pg.screenshot({path:o,type:'jpeg',quality:88});}await b.close();})();")
    subprocess.run(['node', '-e', js, json.dumps(todo)], check=True)
    for _, out in todo:
        print(out, os.path.getsize(out), 'bytes')

if __name__ == '__main__':
    main()
