"""Installable app (PWA) layer for every page: manifest, icons, service worker, one-tap install,
and opening the last city when the app starts. Shared code, all cities together.
Usage: python3 tools/pwa_patch.py   (repository root). Safe to run again: each step checks for its marker.
A new city copied from a patched page already has all of this; running the script again does no harm."""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEAD = '<link rel="manifest" href="/manifest.webmanifest">\n<link rel="apple-touch-icon" href="/icons/apple-touch-icon.png">\n'
THEME = '<meta name="theme-color" content="#2f6f5e">'
SW = "if('serviceWorker' in navigator&&location.protocol==='https:')addEventListener('load',()=>navigator.serviceWorker.register('/sw.js').catch(()=>{}));"

CITY_BLOCK = """/* ---------- installed app (PWA) ---------- */
const PP_APP=matchMedia('(display-mode: standalone)').matches||matchMedia('(display-mode: fullscreen)').matches||navigator.standalone===true||/^android-app:/.test(document.referrer)||/[?&]utm_source=app/.test(location.search);
let ppPrompt=null;addEventListener('beforeinstallprompt',e=>{e.preventDefault();ppPrompt=e;});
addEventListener('appinstalled',()=>{ppPrompt=null;});
try{localStorage.setItem('pp-last',CFG.slug);}catch(e){}
""" + SW + "\n"
MARK_INSTALL = '/* ---------- add to home screen ---------- */'
NOTE = "box.append(el('p',{class:'note'},'כך הפורטל ייפתח בלחיצה אחת, כמו אפליקציה. השלב הראשון: לפתוח את קישור הפורטל בדפדפן עצמו, ולא מתוך אפליקציה אחרת.'));"
ONE_TAP = """if(ppPrompt){const go=el('button',{class:'iconbtn',type:'button',style:'background:var(--accent);color:var(--surface);border-color:var(--accent)'},'התקנת הפורטל במכשיר');
    go.onclick=async()=>{const p=ppPrompt;ppPrompt=null;try{await p.prompt();const c=await p.userChoice;track('install','prompt',null,c&&c.outcome);if(c&&c.outcome==='accepted')closeModal();}catch(e){}};
    box.append(el('div',{class:'actions'},go),el('p',{class:'note'},'או בדרך הידנית:'));}"""
MENU_OLD = "L.append(b('הוספה למסך הבית',()=>openModal(installView())));"
MENU_NEW = "if(!PP_APP)L.append(b('הוספה למסך הבית',()=>openModal(installView())));"
HOMEBTN_OLD = "document.getElementById('homeBtn').onclick=()=>openModal(installView());"
PRIV_OLD = 'ואין עוגיות.<\\/p>'
PRIV_NEW = 'ואין עוגיות. <a href=\\"/privacy/\\">מדיניות הפרטיות המלאה<\\/a><\\/p>'
HOMEBTN_NEW = HOMEBTN_OLD + "if(PP_APP)document.getElementById('homeBtn').style.display='none';"

# landing page: the app starts at /?utm_source=app and goes straight to the last city opened
HOME_HEAD = HEAD + """<script>try{if(/[?&]utm_source=app/.test(location.search)&&!/[?&]home=1/.test(location.search)){const c=localStorage.getItem('pp-last');if(c&&/^[a-z][a-z-]{1,40}$/.test(c))location.replace('/'+c+'/?utm_source=app');}}catch(e){}</script>
"""


def sub_once(s, old, new, name, path):
    if s.count(old) != 1:
        sys.exit(f'{path}: expected one "{name}", found {s.count(old)}')
    return s.replace(old, new)


def patch_city(path):
    s = open(path, encoding='utf-8').read()
    if 'rel="manifest"' not in s:
        s = sub_once(s, THEME, THEME + '\n' + HEAD.rstrip('\n'), 'theme-color', path)
    if 'const PP_APP=' not in s:
        s = sub_once(s, MARK_INSTALL, CITY_BLOCK + MARK_INSTALL, 'install marker', path)
    if 'if(ppPrompt){' not in s:
        s = sub_once(s, NOTE, NOTE + '\n  ' + ONE_TAP, 'install note', path)
    if MENU_NEW not in s:
        s = sub_once(s, MENU_OLD, MENU_NEW, 'menu item', path)
    if HOMEBTN_NEW not in s:
        s = sub_once(s, HOMEBTN_OLD, HOMEBTN_NEW, 'home button', path)
    if 'href=\\"/privacy/' not in s:  # any wording that already links to the policy is fine
        s = sub_once(s, PRIV_OLD, PRIV_NEW, 'privacy paragraph', path)
    open(path, 'w', encoding='utf-8').write(s)


def patch_home(path):
    s = open(path, encoding='utf-8').read()
    if 'rel="manifest"' not in s:
        s = sub_once(s, THEME, THEME + '\n' + HOME_HEAD.rstrip('\n'), 'theme-color', path)
    if 'href="/privacy/"' not in s:
        s = sub_once(s, '<p class="copy">', '<p class="copy"><a href="/privacy/">מדיניות פרטיות</a></p>\n  <p class="copy">', 'copyright line', path)
    if "register('/sw.js')" not in s:
        i = s.rfind('</body>')
        s = s[:i] + '<script>' + SW + '</script>\n' + s[i:]
    open(path, 'w', encoding='utf-8').write(s)


if __name__ == '__main__':
    cities = [c['slug'] for c in json.load(open(os.path.join(ROOT, 'cities.json'), encoding='utf-8'))]
    for slug in cities:
        patch_city(os.path.join(ROOT, slug, 'index.html'))
        print(slug)
    patch_home(os.path.join(ROOT, 'index.html'))
    print('index.html')
