// The icons of the kit out of its sheets, for pages: icon("gem", x, y, size) is a piece of SVG,
// iconAt("gem") tells the sheet and the cell. icons.json has the words to search them by.
const SHEETS = {
  "icons-small": `
    coin coins cash gem gems currency basket gift crown trophy star heart egg paw gear rebirth book index
    bag backpack ticket potion clover bolt flame sword shield lock key clock check close plus minus arrow
    back close-white plus-white info warning search menu friends invite chat bell mail home shop cart tag
    vip chest lucky-block daily wheel upgrade portal speed magnet aura codes playtime dino cash-gold
    coin-silver gold-bar gem-pink gem-green gift-red box crate scroll map calendar compass hourglass dice
    target flag swords axe pickaxe hammer staff bow bomb dynamite rocket helm armour ring shovel
    watering-can tools wrench flame-blue bolt-blue water snow ice leaf clover-gold clover-purple clover-blue
    crystal ore ore-gold stone wood moon sun potion-green potion-red potion-blue potion-gold potion-purple
    egg-gold egg-dino egg-rainbow dino-foot bone meat skull ghost wings medal podium seed sprout wheat apple
    carrot strawberry mushroom burger pizza donut candy fish tree sunflower volcano tornado unlock refresh
    fast confirm up down trade play pause player music sound mute eye shirt trash dog cat fox panda lion
    unicorn dragon shark t-rex sauropod robot car boat plane ufo castle camera controller phone globe planet
    like party balloon palette bulb teddy football rainbow sparkles explosion devil`,
  "icons-big": "coins cash gems gift chest lucky-block crown egg dino potion sword clover trophy rocket crystal star",
  "icons-flat": `
    coin cash gem basket cart bag gift crown trophy star heart egg paw gear rebirth book scroll backpack
    ticket potion clover bolt flame sword swords shield lock key clock check close plus minus arrow back
    info warning search menu friends player invite chat bell mail home chest calendar dice upgrade portal
    speed fast target map flag skull bow staff helm snow moon eye sound`,
};
const AT = {};
for (const [sheet, words] of Object.entries(SHEETS)) {
  const big = sheet === "icons-big", side = big ? 256 : 128, row = big ? 4 : 8;
  AT[sheet] = Object.fromEntries(words.trim().split(/\s+/).map((name, i) => [name, { sheet: sheet === "icons-small" ? `icons-${1 + (i >> 6)}` : sheet, x: ((i % 64) % row) * side, y: Math.floor((i % 64) / row) * side, side }]));
}
AT["icons-pixel"] = Object.fromEntries(Object.keys(AT["icons-small"]).map((name, i) => [name, { sheet: "icons-pixel", x: (i % 16) * 32, y: (i >> 4) * 32, side: 32 }]));
const NAMES = Object.keys(AT["icons-small"]);
const SHEET = (name) => `devflow/library/ui-kit/textures/${name}.png`;
for (const name of ["icons-1", "icons-2", "icons-3", "icons-big", "icons-flat", "icons-pixel"]) document.write(`<img src="${SHEET(name)}" width="1" height="1" style="position:absolute;opacity:0" alt="">`); // the page waits for them
const iconAt = (name, look = "colour", big = false) => (look !== "colour" && AT[`icons-${look}`][name]) || (big && AT["icons-big"][name]) || AT["icons-small"][name];

let ids = 0;
const tone = (hex, by) => { // by > 0: lighter, a little warm; < 0: darker, warm colours towards red, greens towards sea green, cool ones towards blue
  const n = parseInt(hex.slice(1), 16), c = [n >> 16, (n >> 8) & 255, n & 255], k = Math.abs(by);
  const to = by > 0 ? [255, 255, 238] : c[1] > c[0] * 1.15 && c[1] > c[2] ? [2, 52, 48] : c[0] > c[2] + 30 ? [122, 8, 26] : [18, 10, 92];
  return `#${c.map((v, i) => Math.round(v + (to[i] - v) * k).toString(16).padStart(2, "0")).join("")}`;
};
// Options: look ("colour", "pixel", or "flat": a white sign that takes `tint`), turn.
const icon = (name, x, y, size, o = {}) => {
  const { look = "colour", tint = "#fff", turn = 0 } = o, at = iconAt(name, look, size > 110);
  if (!at) throw new Error(`no icon ${name}`);
  const cut = `<svg x="${x}" y="${y}" width="${size}" height="${size}" viewBox="${at.x} ${at.y} ${at.side} ${at.side}"><image href="${SHEET(at.sheet)}" ${at.side === 32 ? 'width="512" height="384" style="image-rendering:pixelated"' : 'width="1024" height="1024"'} decoding="sync"/></svg>`;
  const spin = turn ? ` transform="rotate(${turn} ${x + size / 2} ${y + size / 2})"` : "";
  if (at.sheet !== "icons-flat") return `<g${spin}>${cut}</g>`;
  const id = `ic${ids++}`;
  return `<g${spin}><mask id="${id}" maskUnits="userSpaceOnUse" x="${x}" y="${y}" width="${size}" height="${size}">${cut}</mask><rect x="${x}" y="${y}" width="${size}" height="${size}" fill="${tint}" mask="url(#${id})"/></g>`;
};
