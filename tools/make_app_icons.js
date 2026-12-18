// App icons for the installable site (manifest, Apple touch icon) and the Google Play listing.
// Usage (repository root): NODE_PATH=$(npm root -g) node tools/make_app_icons.js
// Writes icons/*.png from the same logo as the favicon. Run again only if the logo changes.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const ROOT = path.dirname(__dirname);
const OUT = path.join(ROOT, 'icons');
const PETALS = [[0, '#e0566b'], [90, '#3a86c8'], [180, '#d9a21b'], [270, '#3aa05c']];
const LOGO = PETALS.map(([r, c]) =>
  `<g transform="rotate(${r} 50 50)"><path d="M54 46 L54 26 A20 20 0 0 1 74 6 A20 20 0 0 1 94 26 A20 20 0 0 1 74 46 Z" fill="${c}"/><circle cx="74" cy="26" r="6.5" fill="#fff"/></g>`
).join('') + '<circle cx="50" cy="50" r="3" fill="#2f6f5e"/>';
const BG = '#f6f4ee';

// scale: share of the icon the logo box takes. The logo reaches radius 50 of its 100 box,
// so 0.72 keeps it inside the 80% safe circle of a maskable icon with room to spare.
const ICONS = [
  { file: 'icon-192.png', size: 192, scale: 0.84, bg: BG },
  { file: 'icon-512.png', size: 512, scale: 0.84, bg: BG },
  { file: 'maskable-192.png', size: 192, scale: 0.72, bg: BG },
  { file: 'maskable-512.png', size: 512, scale: 0.72, bg: BG },
  { file: 'apple-touch-icon.png', size: 180, scale: 0.8, bg: BG },
];

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch();
  const page = await browser.newPage({ deviceScaleFactor: 1 });
  for (const ic of ICONS) {
    const s = ic.size, l = Math.round(s * ic.scale), o = Math.round((s - l) / 2);
    const logo = LOGO;
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${s}" height="${s}" viewBox="0 0 ${s} ${s}">` +
      (ic.bg ? `<rect width="${s}" height="${s}" fill="${ic.bg}"/>` : '') +
      `<svg x="${o}" y="${o}" width="${l}" height="${l}" viewBox="0 0 100 100">${logo}</svg></svg>`;
    await page.setViewportSize({ width: s, height: s });
    await page.setContent(`<html><body style="margin:0;background:transparent">${svg}</body></html>`);
    await page.screenshot({ path: path.join(OUT, ic.file), omitBackground: !ic.bg, clip: { x: 0, y: 0, width: s, height: s } });
    console.log(ic.file);
  }
  await browser.close();
})();
