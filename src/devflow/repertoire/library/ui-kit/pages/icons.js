// The icons of the kit: 64 own shapes on a grid of 64, drawn by code. An icon is a row of
// layers [tone, path, line?]: the tones a, b, c, d are its colours, x is cut out; with `line` the
// path is a round line of that width. `icon()` gives them in three finishes: "sticker" (ink
// outline, gradient, lit and dark edge, gloss), "flat" (white, to be tinted) and "ghost" (line).
const C = (x, y, r) => `M${x - r},${y}a${r},${r} 0 1 0 ${2 * r},0a${r},${r} 0 1 0 ${-2 * r},0Z`;
const E = (x, y, r, s) => `M${x - r},${y}a${r},${s} 0 1 0 ${2 * r},0a${r},${s} 0 1 0 ${-2 * r},0Z`;
const R = (x, y, w, h, r = 0) => `M${x + r},${y}h${w - 2 * r}${r ? `a${r},${r} 0 0 1 ${r},${r}` : ""}v${h - 2 * r}${r ? `a${r},${r} 0 0 1 ${-r},${r}` : ""}h${2 * r - w}${r ? `a${r},${r} 0 0 1 ${-r},${-r}` : ""}v${2 * r - h}${r ? `a${r},${r} 0 0 1 ${r},${-r}` : ""}Z`;
const L = (points) => `M${points.split(" ").join("L")}`;
const P = (points) => `${L(points)}Z`;
const S = (n, x, y, far, near, turn = -90) => P(Array.from({ length: n * 2 }, (_, i) => {
  const a = ((turn + (i * 180) / n) * Math.PI) / 180, r = i % 2 ? near : far;
  return `${(x + r * Math.cos(a)).toFixed(2)},${(y + r * Math.sin(a)).toFixed(2)}`;
}).join(" "));
// A path of absolute points, turned about a point.
const turned = (d, by, x = 32, y = 32) => {
  const [c, s] = [Math.cos((by * Math.PI) / 180), Math.sin((by * Math.PI) / 180)];
  return d.replace(/(-?[\d.]+),(-?[\d.]+)/g, (_, a, b) => `${(x + (a - x) * c - (b - y) * s).toFixed(2)},${(y + (a - x) * s + (b - y) * c).toFixed(2)}`);
};
const cog = (n, x, y, far, near) => P(Array.from({ length: n * 4 }, (_, i) => {
  const a = ((i + [0.1, -0.1, 0.1, -0.1][i % 4] * 2 - 0.5) / (n * 4)) * 2 * Math.PI, r = i % 4 < 2 ? far : near;
  return `${(x + r * Math.cos(a)).toFixed(2)},${(y + r * Math.sin(a)).toFixed(2)}`;
}).join(" "));
const disc = (x, y, r = 14) => [["b", `M${x - r},${y}v7a${r},${r * 0.43} 0 0 0 ${2 * r},0v-7Z`], ["a", E(x, y, r, r * 0.43)]];
const LEAF = "M32,30C16,21 16,7 25,6C29,5.6 31,8 32,12C33,8 35,5.6 39,6C48,7 48,21 32,30Z";
const four = (d, x, y) => [0, 90, 180, 270].map((by) => turned(d, by, x, y));

const ICONS = {
  cart: { tones: ["#ffb400", "#e9eef8", "#5b6580"], layers: [["b", L("7,13 14,13 21,46 50,46"), 5.5], ["a", P("16,19 57,19 51,39 20,39")], ["x", L("28,25 29,33"), 3], ["x", L("37,25 37,33"), 3], ["x", L("46,25 45,33"), 3], ["c", C(26, 54, 5)], ["c", C(45, 54, 5)]] },
  basket: { tones: ["#ff2f5f", "#d7dcea", "#ff6d8d"], layers: [["b", "M17,27C19,7 45,7 47,27", 5], ["a", "M10,28H54L49,52Q48,57 43,57H21Q16,57 15,52Z"], ["c", R(6, 23, 52, 10, 4)], ["x", L("24,40 25,50"), 3.6], ["x", L("32,40 32,50"), 3.6], ["x", L("40,40 39,50"), 3.6]] },
  bag: { tones: ["#ff7a2f", "#ffa55e", "#ffe08a"], layers: [["b", "M24,13C24,4 40,4 40,13", 5], ["a", "M11,53V30C11,16 20,11 32,11S53,16 53,30V53Q53,58 48,58H16Q11,58 11,53Z"], ["x", L("19,28 45,28"), 3], ["b", R(17, 36, 30, 18, 5)], ["c", R(28, 31, 8, 11, 2)]] },
  coin: { tones: ["#ffb300", "#ffd84a", "#fff2a6"], layers: [["a", C(32, 32, 26)], ["b", C(32, 32, 19)], ["c", S(5, 32, 33, 12.5, 5.6)]] },
  coins: { tones: ["#ffd84a", "#f09a00"], layers: [...disc(22, 45, 15), ...disc(22, 36, 15), ...disc(22, 27, 15), ...disc(44, 49, 14), ...disc(44, 40, 14)] },
  gem: { tones: ["#2fb4ff", "#a8f0ff", "#0b6ee0", "#58d2ff"], layers: [["a", P("19,11 45,11 58,28 32,58 6,28")], ["c", P("42,28 58,28 32,58")], ["d", P("22,28 42,28 32,58")], ["b", P("19,11 45,11 42,28 22,28")], ["a", P("45,11 58,28 42,28")]] },
  bolt: { tones: ["#ffc800"], layers: [["a", P("37,4 11,36 27,36 21,60 54,25 36,25 46,4")]] },
  star: { tones: ["#ffc21a"], layers: [["a", S(5, 32, 34, 28, 13)]] },
  trophy: { tones: ["#ffc21a", "#ff9d00", "#8a5a3a", "#fff0a0"], layers: [["b", "M18,14H9C9,25 13,30 20,31", 5], ["b", "M46,14H55C55,25 51,30 44,31", 5], ["b", R(28, 38, 8, 11)], ["a", "M17,8H47V23C47,36 40,41 32,41S17,36 17,23Z"], ["c", R(17, 47, 30, 10, 3)], ["d", S(5, 32, 22, 8.5, 3.8)]] },
  heart: { tones: ["#ff2d55"], layers: [["a", "M32,57C12,42 5,32 5,22C5,13 12,7 20,7C26,7 30,10 32,15C34,10 38,7 44,7C52,7 59,13 59,22C59,32 52,42 32,57Z"]] },
  sword: { tones: ["#eef4ff", "#a9b9dc", "#ffb400", "#7a4a2f"], layers: [["d", L("22,42 11,53"), 7], ["a", P("58,6 58,17 29,46 18,35 47,6")], ["b", P("58,6 58,17 29,46 23.5,40.5")], ["c", P("11,32 17,26 38,47 32,53")], ["c", C(10, 54, 5)]] },
  shield: { tones: ["#2f8cff", "#1763d6", "#ffd84a"], layers: [["a", "M32,5C40,10 48,12 57,12C58,34 51,50 32,59C13,50 6,34 7,12C16,12 24,10 32,5Z"], ["b", "M32,5C40,10 48,12 57,12C58,34 51,50 32,59Z"], ["c", S(4, 32, 31, 15, 6)]] },
  book: { tones: ["#8a4dff", "#f3ecdc", "#ffd84a", "#ff3a5e"], layers: [["b", "M16,46H52V57H16Q11,57 11,51.5T16,46Z"], ["d", P("37,50 45,50 45,62 41,58 37,62")], ["a", "M11,13Q11,6 18,6H52V48H17Q11,48 11,53Z"], ["x", L("19,8 19,46"), 2.6], ["c", S(4, 36, 27, 11, 4.4)]] },
  gear: { tones: ["#8fa3c4", "#c9d6ec"], layers: [["a", cog(8, 32, 32, 28, 21)], ["b", C(32, 32, 13.5)], ["x", C(32, 32, 7)]] },
  gift: { tones: ["#ff3a6e", "#ff6d94", "#ffd23a"], layers: [["a", R(11, 29, 42, 29, 4)], ["c", R(27, 29, 10, 29)], ["b", R(6, 19, 52, 13, 4)], ["c", R(26, 19, 12, 13)], ["c", "M32,19C24,2 7,5 14,15Q19,21 32,19Z"], ["c", "M32,19C40,2 57,5 50,15Q45,21 32,19Z"]] },
  lock: { tones: ["#ffb81f", "#c9d3e8"], layers: [["b", "M19,31V21C19,3 45,3 45,21V31", 7], ["a", R(9, 27, 46, 32, 9)], ["x", "M32,34a5.6,5.6 0 0 1 3,10.3l2,7.7h-10l2,-7.7a5.6,5.6 0 0 1 3,-10.3Z"]] },
  key: { tones: ["#ffc21a", "#ff9d00"], layers: [["b", L("44,45 51,38"), 6.5], ["b", L("51,52 58,45"), 6.5], ["a", L("28,30 54,56"), 7.5], ["a", C(20, 21, 14.5)], ["x", C(19, 20, 6)]] },
  arrow: { tones: ["#ffffff"], layers: [["a", P("7,23 31,23 31,9 58,32 31,55 31,41 7,41")]] },
  back: { tones: ["#ffffff"], layers: [["a", "M25,5L5,21L25,37V28H40C46,28 48,31 48,35S45,42 40,42H14V56H41C54,56 62,46 62,35S54,14 41,14H25Z"]] },
  upgrade: { tones: ["#7dff4a", "#22c23a"], layers: [["b", P("32,28 58,49 58,60 32,41 6,60 6,49")], ["a", P("32,4 58,26 58,41 32,20 6,41 6,26")]] },
  potion: { tones: ["#ff3fa4", "#dff4ff", "#a8683c", "#ffc2e6"], layers: [["b", "M25,12H39V26C51,30 57,39 55,48C53,57 44,60 32,60S11,57 9,48C7,39 13,30 25,26Z"], ["a", "M12,41Q22,36 32,41T52,41C55,51 49,57 32,57S9,51 12,41Z"], ["c", R(22, 4, 20, 10, 3)], ["d", C(25, 49, 3.6)], ["d", C(38, 47, 2.6)]] },
  paw: { tones: ["#ff9f4a"], layers: [["a", "M32,30C43,30 51,41 49,50C47,59 38,55 32,55S17,59 15,50C13,41 21,30 32,30Z"], ["a", E(12, 28, 6, 8)], ["a", E(25, 15, 6.5, 9)], ["a", E(39, 15, 6.5, 9)], ["a", E(52, 28, 6, 8)]] },
  rebirth: { tones: ["#ff2f5f", "#eef2fb"], layers: [["a", "M10,33A22,22 0 0 1 44,14", 9.5], ["a", P("41,3 59,18 38,28")], ["b", "M54,31A22,22 0 0 1 20,50", 9.5], ["b", P("23,61 5,46 26,36")]] },
  portal: { tones: ["#a04bff", "#e2b8ff", "#5a2bd0", "#6b7490"], layers: [["d", "M8,52C8,46 56,46 56,52V56C56,62 8,62 8,56Z"], ["a", E(32, 28, 19, 24)], ["c", E(32, 28, 12.5, 17)], ["b", "M34,17C42,20 41,34 33,36C27,37 25,29 30,27", 4]] },
  close: { tones: ["#ffffff"], layers: [["a", P("15,6 32,23 49,6 58,15 41,32 58,49 49,58 32,41 15,58 6,49 23,32 6,15")]] },
  check: { tones: ["#5dff3a"], layers: [["a", P("6,34 17,23 27,33 48,9 59,20 27,55")]] },
  plus: { tones: ["#ffffff"], layers: [["a", P("24,7 40,7 40,24 57,24 57,40 40,40 40,57 24,57 24,40 7,40 7,24 24,24")]] },
  minus: { tones: ["#ffffff"], layers: [["a", R(7, 24, 50, 16, 2)]] },
  info: { tones: ["#2f9dff", "#ffffff"], layers: [["a", C(32, 32, 26)], ["b", C(32, 18.5, 4.6)], ["b", R(27.5, 27, 9, 21, 3)]] },
  eye: { tones: ["#2fb4ff", "#ffffff"], layers: [["b", "M4,32C16,10 48,10 60,32C48,54 16,54 4,32Z"], ["a", C(32, 32, 13)], ["x", C(32, 32, 6.4)], ["b", C(37, 27, 3.4)]] },
  clock: { tones: ["#ff9d1f", "#fff6e4", "#5b4a6e"], layers: [["a", C(32, 32, 26)], ["b", C(32, 32, 19)], ["c", L("32,20 32,33 41,38"), 5]] },
  flame: { tones: ["#ff5a1f", "#ffb01f", "#fff0a0"], layers: [["a", "M34,3C36,16 53,22 53,40C53,52 44,61 32,61S11,52 11,40C11,31 16,27 18,18C24,20 26,24 26,29C32,23 35,14 34,3Z"], ["b", "M34,28C35,35 44,39 44,47C44,54 39,58 32,58S20,54 20,47C20,42 23,40 24,35C28,37 29,39 30,41C33,37 34,33 34,28Z"], ["c", "M32,43C34,47 38,48 38,52C38,56 35,58 32,58S26,56 26,52C26,49 30,48 32,43Z"]] },
  skull: { tones: ["#f1f3fb"], layers: [["a", "M32,5C48,5 57,16 57,29C57,37 53,42 48,45V53Q48,58 43,58H21Q16,58 16,53V45C11,42 7,37 7,29C7,16 16,5 32,5Z"], ["x", E(21.5, 30, 6.5, 7.5)], ["x", E(42.5, 30, 6.5, 7.5)], ["x", P("32,37 36,44 28,44")], ["x", L("27,51 27,59"), 2.6], ["x", L("37,51 37,59"), 2.6]] },
  crown: { tones: ["#ffc21a", "#ff9d00", "#ff3a6e"], layers: [["a", P("7,17 20,30 32,10 44,30 57,17 52,49 12,49")], ["b", R(11, 45, 42, 11, 3)], ["c", C(7, 15, 4.5)], ["c", C(32, 9, 5)], ["c", C(57, 15, 4.5)], ["c", C(32, 50.5, 3)]] },
  map: { tones: ["#8fe06a", "#5cc455", "#ff3a4e", "#f5ead0"], layers: [["a", P("5,15 23,8 23,50 5,57")], ["b", P("23,8 41,15 41,57 23,50")], ["a", P("41,15 59,8 59,50 41,57")], ["d", L("12,46 22,38 31,42"), 3.4], ["c", "M42,40C33,30 31,26 31,22A11,11 0 0 1 53,22C53,26 51,30 42,40Z"], ["d", C(42, 22, 4)]] },
  chat: { tones: ["#2fc4ff"], layers: [["a", "M15,7H49Q59,7 59,17V34Q59,44 49,44H33L17,58V44H15Q5,44 5,34V17Q5,7 15,7Z"], ["x", C(19, 25.5, 4)], ["x", C(32, 25.5, 4)], ["x", C(45, 25.5, 4)]] },
  friends: { tones: ["#4ad0ff", "#1f8ae0"], layers: [["b", C(44, 19, 9)], ["b", "M29,52C29,38 35,31 44,31S60,38 60,52Q60,55 57,55H32Q29,55 29,52Z"], ["a", C(23, 21, 11.5)], ["a", "M4,55C4,41 12,36 23,36S42,41 42,55Q42,58 39,58H7Q4,58 4,55Z"]] },
  speed: { tones: ["#3ad8ff", "#1f8ae0"], layers: [["b", P("6,10 31,32 6,54")], ["a", P("30,10 58,32 30,54")]] },
  clover: { tones: ["#3fdc4a", "#1a9a35"], layers: [["b", "M33,32C35,46 40,53 47,59", 5.5], ...four(LEAF, 32, 30).map((d) => ["a", d]), ["b", C(32, 30, 3)]] },
  bell: { tones: ["#ffc21a", "#ff9d00"], layers: [["b", "M23,50H41C41,62 23,62 23,50Z"], ["b", C(32, 8, 4.5)], ["a", "M32,8C45,8 50,17 50,28C50,38 53,42 57,46V50H7V46C11,42 14,38 14,28C14,17 19,8 32,8Z"]] },
  warning: { tones: ["#ffc21a"], layers: [["a", P("32,7 60,55 4,55")], ["x", P("28,22 36,22 34.6,40 29.4,40")], ["x", C(32, 47.5, 3.8)]] },
  calendar: { tones: ["#ff3a5e", "#f6f8ff", "#8f9cbc"], layers: [["b", R(7, 12, 50, 46, 7)], ["a", "M7,19Q7,12 14,12H50Q57,12 57,19V28H7Z"], ["c", R(17, 5, 7, 14, 3)], ["c", R(40, 5, 7, 14, 3)], ...[17, 28, 39].flatMap((x) => [34, 45].map((y) => ["x", R(x, y, 7, 6, 1)]))] },
  ticket: { tones: ["#ffb81f", "#fff0b0"], layers: [["a", "M6,15H58V25A7,7 0 0 0 58,39V49H6V39A7,7 0 0 0 6,25Z"], ["x", L("43,20 43,23"), 3], ["x", L("43,30.5 43,33.5"), 3], ["x", L("43,41 43,44"), 3], ["b", S(5, 25, 33, 11, 4.8)]] },
  bow: { tones: ["#c9733a", "#e9eef8", "#8fa3c4", "#ff4a5e"], layers: [["c", L("13,8 56,51"), 2.4], ["a", "M13,8C42,9 55,22 56,51", 7], ["b", L("10,54 46,18"), 4.6], ["d", P("56,8 51,25 39,13")], ["d", P("8,46 18,46 18,56 8,56")]] },
  staff: { tones: ["#5fe0ff", "#9a6238", "#ffb81f"], layers: [["b", L("12,59 36,28"), 7], ["a", C(43, 19, 11.5)], ["c", "M29,27C25,14 33,4 45,4", 5], ["c", "M37,35C50,38 60,30 59,17", 5]] },
  hammer: { tones: ["#b8c6e4", "#9a6238", "#ffb81f"], layers: [["b", L("12,58 36,28"), 8.5], ["a", P("27.8,3.5 60,29 48.5,43.5 16,18.5")], ["c", P("34,8.4 40.5,13.6 29.2,28 22.5,22.9")]] },
  moon: { tones: ["#ffe27a", "#ffffff"], layers: [["a", "M41,5C24,7 10,19 10,35C10,49 22,60 36,60C46,60 54,54 58,46C41,50 27,40 29,23C30,14 35,8 41,5Z"], ["b", S(4, 47, 21, 9.5, 3.4)]] },
  target: { tones: ["#ff2d4d", "#ffffff"], layers: [["a", C(32, 32, 27)], ["b", C(32, 32, 19)], ["a", C(32, 32, 11.5)], ["b", C(32, 32, 4.5)]] },
  home: { tones: ["#fff0d4", "#ff4a4e", "#a8683c"], layers: [["a", P("13,30 32,15 51,30 51,57 13,57")], ["c", R(25, 38, 14, 19, 2)], ["b", P("32,5 61,30 54,38 32,20 10,38 3,30")]] },
  sound: { tones: ["#eef2fb", "#3ad0ff"], layers: [["a", P("5,23 16,23 31,9 31,55 16,41 5,41")], ["b", "M40,23C45,28 45,36 40,41", 5.5], ["b", "M48,14C59,25 59,39 48,50", 5.5]] },
  cash: { tones: ["#5fdc4a", "#1f9a35", "#38b83c", "#ffd84a", "#ffb000"], layers: [["b", P("4,29 24,43 24,57 4,43")], ["c", P("24,43 60,25 60,39 24,57")], ["a", P("4,29 40,11 60,25 24,43")], ["b", E(32, 27, 8.5, 5)], ["d", P("16,23 24,19 44,33 36,37")], ["e", P("36,37 44,33 44,47 36,51")]] },
  egg: { tones: ["#ffe9c8", "#ff7ab0", "#7fd4ff"], layers: [["a", "M32,4C45,4 55,24 55,38C55,52 45,60 32,60S9,52 9,38C9,24 19,4 32,4Z"], ["b", C(23, 25, 6.5)], ["c", C(41, 34, 7.5)], ["b", C(26, 46, 5.5)]] },
  spark: { tones: ["#ffffff"], layers: [["a", "M32,3Q35.5,28.5 61,32Q35.5,35.5 32,61Q28.5,35.5 3,32Q28.5,28.5 32,3Z"]] },
  snow: { tones: ["#8fe6ff"], layers: [["a", [0, 60, 120].flatMap((by) => [turned("M32,5L32,59", by), turned("M23,11L32,19L41,11", by), turned("M23,53L32,45L41,53", by)]).join(""), 6]] },
  leaf: { tones: ["#4fd84a", "#1f9a35"], layers: [["b", L("22,42 9,57"), 6], ["a", "M14,48C6,24 24,7 57,7C59,38 42,57 14,48Z"], ["x", L("22,41 42,22"), 3]] },
  play: { tones: ["#ffffff"], layers: [["a", P("13,7 58,32 13,57")]] },
  scroll: { tones: ["#ffe0a3", "#d99a4a", "#fff3d6"], layers: [["c", R(13, 11, 38, 44, 2)], ["x", L("22,24 42,24"), 3.2], ["x", L("22,32 42,32"), 3.2], ["x", L("22,40 34,40"), 3.2], ["a", R(6, 5, 52, 12, 6)], ["a", R(6, 47, 52, 12, 6)], ["b", C(12, 11, 3)], ["b", C(52, 53, 3)]] },
  helm: { tones: ["#b9c6e2", "#7f90b8", "#ff3a4e"], layers: [["c", "M31,17C31,5 44,2 54,8C48,9 44,13 41,19Z"], ["a", "M31,10C46,10 53,20 53,33V52L38,60V38H25V60L10,52V33C10,20 17,10 31,10Z"], ["b", R(28, 10, 7, 27)], ["x", L("16,34 26,36"), 5], ["x", L("47,34 37,36"), 5]] },
  dice: { tones: ["#ffffff"], layers: [["a", R(7, 7, 50, 50, 11)], ...[[20, 20], [44, 20], [32, 32], [20, 44], [44, 44]].map(([x, y]) => ["x", C(x, y, 4.6)])] },
  search: { tones: ["#9fe4ff", "#dfe6f6", "#a8683c"], layers: [["c", L("41,41 55,55"), 9.5], ["b", C(26, 26, 21)], ["a", C(26, 26, 14)]] },
  menu: { tones: ["#ffffff"], layers: [["a", R(7, 9, 50, 11, 4)], ["a", R(7, 27, 50, 11, 4)], ["a", R(7, 45, 50, 11, 4)]] },
};
const NAMES = Object.keys(ICONS);

let ids = 0;
const tone = (hex, by) => { // by > 0: lighter, a little warm; < 0: darker, warm colours towards red, greens towards sea green, cool ones towards blue
  const n = parseInt(hex.slice(1), 16), c = [n >> 16, (n >> 8) & 255, n & 255], k = Math.abs(by);
  const to = by > 0 ? [255, 255, 238] : c[1] > c[0] * 1.15 && c[1] > c[2] ? [2, 52, 48] : c[0] > c[2] + 30 ? [122, 8, 26] : [18, 10, 92];
  return `#${c.map((v, i) => Math.round(v + (to[i] - v) * k).toString(16).padStart(2, "0")).join("")}`;
};
// One icon as SVG, `size` wide with its corner at x, y.
// Options: look, ink, line (outline in units of the grid), tones (own colours), tint (flat, ghost).
const icon = (name, x, y, size, o = {}) => {
  const { look = "sticker", ink = "#17131f", line = 4.2, tint = "#fff", tones = ICONS[name]?.tones, gloss = true, turn = 0 } = o;
  if (!ICONS[name]) throw new Error(`no icon ${name}`);
  const { layers } = ICONS[name], id = `ic${ids++}`;
  const part = ([, d, w], more = "", grow = 2) => `<path d="${d}" stroke-linejoin="round" stroke-linecap="round" ${w ? `fill="none" stroke-width="${w + grow - 2}"` : `stroke-width="${grow}"`} ${more}/>`;
  const both = (paint, w) => (w ? `stroke="${paint}"` : `fill="${paint}" stroke="${paint}"`);
  const place = `transform="translate(${x} ${y}) scale(${size / 64})${turn ? ` rotate(${turn} 32 32)` : ""}"`;
  if (look !== "sticker") {
    const cut = layers.map((l, i) => (l[0] === "x" ? part(l, both("#000", l[2])) : (i ? part(l, both("#000", l[2]), 7) : "") + part(l, both("#fff", l[2])))).join("");
    const mask = `<mask id="${id}" maskUnits="userSpaceOnUse" x="-4" y="-4" width="72" height="72">${cut}</mask>`;
    if (look === "flat") return `<g ${place}>${mask}<rect x="-4" y="-4" width="72" height="72" fill="${tint}" mask="url(#${id})"/></g>`;
    // ghost: a thin line around every layer and a breath of colour inside
    const inside = `<mask id="${id}g" maskUnits="userSpaceOnUse" x="-4" y="-4" width="72" height="72">${layers.map((l) => part(l, both(l[0] === "x" ? "#000" : "#fff", l[2])) + (l[0] === "x" ? "" : part(l, both("#000", l[2]), -0.6))).join("")}</mask>`;
    return `<g ${place}>${mask}${inside}<rect x="-4" y="-4" width="72" height="72" fill="${tint}" opacity=".22" mask="url(#${id})"/><rect x="-4" y="-4" width="72" height="72" fill="${tint}" mask="url(#${id}g)"/></g>`;
  }
  const solid = layers.filter((l) => l[0] !== "x");
  let out = `<g ${place}>${solid.map((l) => part(l, both(ink, l[2]), 2 + 2 * line)).join("")}`;
  layers.forEach((l, i) => {
    if (l[0] === "x") { out += part(l, both(tone(ink, 0.06), l[2])); return; }
    const own = tones["abcde".indexOf(l[0])], me = `${id}_${i}`, edge = l[2] ? 0.75 : 1;
    const box = `maskUnits="userSpaceOnUse" x="-6" y="-6" width="76" height="76"`;
    out += `<linearGradient id="${me}f" gradientUnits="userSpaceOnUse" x1="0" y1="4" x2="0" y2="60"><stop offset="0" stop-color="${tone(own, 0.3)}"/><stop offset=".45" stop-color="${own}"/><stop offset="1" stop-color="${tone(own, -0.2)}"/></linearGradient>`
      + `<mask id="${me}m" ${box}>${part(l, both("#fff", l[2]))}</mask>`
      + `<mask id="${me}h" ${box}>${part(l, both("#fff", l[2]))}<g transform="translate(${1.3 * edge} ${1.9 * edge})">${part(l, both("#000", l[2]))}</g></mask>`
      + (i ? part(l, `${both(tone(own, -0.72), l[2])}`, 4.6) : "")
      + `<g mask="url(#${me}m)">${part(l, both(tone(own, -0.42), l[2]))}<g transform="translate(${-1.4 * edge} ${-2.3 * edge})">${part(l, l[2] ? `stroke="url(#${me}f)"` : `fill="url(#${me}f)" stroke="url(#${me}f)"`)}</g></g>`
      + `<rect x="-6" y="-6" width="76" height="76" fill="${tone(own, 0.72)}" mask="url(#${me}h)"/>`;
  });
  if (gloss) out += `<mask id="${id}g" maskUnits="userSpaceOnUse" x="-6" y="-6" width="76" height="76">${layers.map((l) => part(l, both(l[0] === "x" ? "#000" : "#fff", l[2]))).join("")}</mask><g mask="url(#${id}g)" fill="#fff"><path d="M14,-4H27L3,68H-14Z" opacity=".2"/><path d="M33,-4H38L14,68H9Z" opacity=".16"/></g>`;
  return `${out}</g>`;
};
