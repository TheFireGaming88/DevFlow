// Repertoire: the styles DevFlow can work in, with their pictures, and the library of
// things Claude made that go from project to project.
"use strict";

const STYLE_KINDS = { model: "cube", vfx: "spark", animation: "motion", world: "world", light: "sun", ui: "layout", sound: "sound" };
const ITEM_ICONS = { code: "code", model: "cube", material: "palette", vfx: "spark", animation: "motion", world: "world", light: "sun", sound: "sound", ui: "layout", video: "play", other: "file" };
const repertoire = { tab: local.get("repertoire", "model"), query: "", kind: "", styles: [], notes: [], items: [] };
const inLanguage = (words) => words[Prefs.language()] || words.en;
const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

// The same words with or without accents and capital letters.
const plainWords = (text) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
const matches = (query, ...texts) => {
  const text = plainWords(texts.flat().join(" "));
  return plainWords(query).split(/\s+/).every((word) => text.includes(word));
};
const styleMatches = (s) => matches(repertoire.query, s.title.en, s.title.it, s.about.en, s.about.it, s.keywords);
const itemMatches = (i) => (!repertoire.kind || i.kind === repertoire.kind)
  && matches(repertoire.query, i.title, i.about, i.id, i.tags, label("library", i.kind));

// --- words into the chat -------------------------------------------------------------

// Puts words after what is written already. In an empty box they come last too: the cursor
// waits before them, where what to make is missing.
function addToPrompt(words) {
  const box = $("prompt");
  const typed = box.value.trimEnd();
  box.value = `${typed} ${words}`;
  show("chat");
  fitPrompt();
  box.focus();
  const at = typed ? box.value.length : 0;
  box.setSelectionRange(at, at);
}

async function practise(style) {
  const text = t("repertoire.practice", { title: inLanguage(style.title) });
  const ok = await askConfirm({ title: t("repertoire.practise"), ok: t("repertoire.practise_ok"),
    text: [text, el("span", { class: "remark" }, icon("info"), el("span", {}, t("repertoire.practise_note")))] });
  if (!ok) return;
  newConversation();
  if (await sendRequest(text)) return;
  $("prompt").value = text; // why it was not sent is shown already
  fitPrompt();
}

// --- styles --------------------------------------------------------------------------

// The picture, with the clip over it while somebody looks at it.
function styleMedia(style) {
  const frame = el("div", { class: "style-media" }, style.picture
    ? el("img", { src: style.picture, alt: "", loading: "lazy", decoding: "async", width: 400, height: 300, onerror: (e) => e.target.replaceWith(icon(STYLE_KINDS[style.kind])) })
    : icon(STYLE_KINDS[style.kind]));
  let video = null;
  const play = (on) => {
    if (on && !video) {
      video = el("video", { src: style.clip, loop: true, playsinline: true, preload: "auto", "aria-hidden": "true", tabindex: -1 });
      video.muted = true; // the attribute alone does not count for a video made here
      video.addEventListener("playing", () => frame.classList.add("playing"));
      frame.append(video);
    }
    if (on) video.play().catch(() => {});
    else if (video) { video.pause(); frame.classList.remove("playing"); }
  };
  return { frame, play };
}

// One sound at a time, and only when somebody asks for it: a second press or another card
// stops it, and so does leaving the page.
let heard = null;
function stopSound() {
  if (!heard) return;
  heard.audio.pause();
  heard.toggle.replaceChildren(icon("play"));
  heard.toggle.setAttribute("aria-pressed", "false");
  heard = null;
}
function soundToggle(style, title, cls = "style-play") {
  const toggle = el("button", { type: "button", class: cls, "aria-pressed": "false", "aria-label": t("repertoire.listen", { title }), title: t("repertoire.listen", { title }) }, icon("play"));
  toggle.addEventListener("click", () => {
    const again = heard?.toggle === toggle;
    stopSound();
    if (again) return;
    const audio = new Audio(style.sound);
    heard = { audio, toggle };
    toggle.replaceChildren(icon("stop"));
    toggle.setAttribute("aria-pressed", "true");
    audio.addEventListener("ended", stopSound);
    audio.play().catch(stopSound);
  });
  return toggle;
}

// The words a card shows first: what was searched for, then those of the reader's language
// (a style lists the English ones first).
function wordsToShow(keywords) {
  const words = Prefs.language() === "it" ? [...keywords].reverse() : keywords;
  const wanted = (k) => Boolean(repertoire.query) && plainWords(k).includes(plainWords(repertoire.query));
  return [...words].sort((a, b) => Number(wanted(b)) - Number(wanted(a)));
}

function styleCard(style) {
  const { frame, play } = styleMedia(style);
  const title = inLanguage(style.title);
  const open = el("button", { type: "button", class: "style-open", onclick: () => openStyle(style) }, title);
  const more = style.keywords.length - 3;
  const card = el("article", { class: "style-card" }, frame,
    style.own ? chip(t("repertoire.own"), "accent own") : null,
    el("div", { class: "style-text" }, el("h3", {}, open), el("p", { class: "clamp" }, inLanguage(style.about)),
      el("div", { class: "chips" }, wordsToShow(style.keywords).slice(0, 3).map((k) => chip(k)), more > 0 ? chip(`+${more}`) : null)));
  if (style.clip) {
    const toggle = el("button", { type: "button", class: "style-play", "aria-label": t("repertoire.clip", { title }), title: t("repertoire.clip", { title }) }, icon("play"));
    toggle.addEventListener("click", () => play(!frame.classList.contains("playing")));
    card.append(toggle);
    const look = (on) => () => { if (!on || !calm()) play(on); };
    card.addEventListener("mouseenter", look(true));
    card.addEventListener("mouseleave", look(false));
    open.addEventListener("focus", look(true));
    open.addEventListener("blur", look(false));
  }
  if (style.sound) card.append(soundToggle(style, title));
  return card;
}

function openStyle(style) {
  stopSound();
  const title = inLanguage(style.title);
  const { frame } = styleMedia({ ...style, clip: "" });
  if (style.clip) {
    const video = el("video", { src: style.clip, poster: style.picture, loop: true, playsinline: true, controls: true, "aria-label": title });
    video.muted = true; // its sound, if it has one, is one press on the speaker away
    frame.replaceChildren(video);
    if (!calm()) video.play().catch(() => {});
  }
  const box = openDialog({
    title, wide: true,
    body: el("div", { class: "style-view" }, frame, el("div", { class: "style-facts" },
      el("div", { class: "chips" }, chip(label("style", style.kind), "area", STYLE_KINDS[style.kind]), style.own ? chip(t("repertoire.own"), "accent") : null),
      el("p", { class: "why" }, inLanguage(style.about)),
      style.sound ? el("audio", { src: style.sound, controls: true, preload: "none", "aria-label": title }) : null,
      el("div", {}, el("h4", {}, t("repertoire.keywords")), muted(t("repertoire.keywords_text"))),
      el("div", { class: "chips" }, style.keywords.map((k) =>
        el("button", { type: "button", class: "chip pick", title: t("common.copy"), onclick: () => copyText(k) }, k))),
      el("div", {}, el("h4", {}, t("repertoire.in_prompt")), el("p", { class: "say" }, `"${inLanguage(style.say)}"`)))),
    actions: [
      style.own ? button(t("repertoire.remove"), () => removeStyle(style, box), { small: false, kind: "quiet danger", icon: "trash" }) : null,
      el("span", { class: "spacer" }),
      button(t("repertoire.practise"), () => { box.close(); return practise(style); }, { small: false, icon: "refresh" }),
      button(t("repertoire.copy"), () => copyText(style.keywords.join(", ")), { small: false, icon: "copy" }),
      button(t("repertoire.use"), () => { box.close(); addToPrompt(inLanguage(style.say)); }, { small: false, kind: "primary", icon: "send" }),
    ],
  });
}

async function removeStyle(style, box) {
  const title = inLanguage(style.title);
  if (!(await askConfirm({ title: t("repertoire.remove_title", { title }), text: t("repertoire.remove_text"), ok: t("repertoire.remove"), danger: true }))) return;
  await api(`/api/styles/${style.id}`, { method: "DELETE" });
  box.close();
  toast(t("repertoire.removed", { title }));
  await renderRepertoire();
}

// --- the library ---------------------------------------------------------------------

function itemCard(item) {
  const version = item.versions[0];
  const { project, at } = item.origin;
  const origin = !item.own ? t("library.shipped") : project ? t("library.from", { name: project, day: day(at) }) : at ? t("library.saved", { day: day(at) }) : "";
  const names = item.styles.map((id) => repertoire.styles.find((s) => s.id === id)).filter(Boolean);
  return el("article", { class: "card item" },
    el("div", { class: "card-head" }, icon(ITEM_ICONS[item.kind]), el("h3", {}, item.title), chip(label("library", item.kind)),
      version > 1 ? chip(t("skills.version", { n: version }), "accent") : null),
    el("p", {}, item.about),
    names.length || item.tags.length ? el("div", { class: "chips" }, names.map((s) => chip(inLanguage(s.title), "area")), item.tags.map((tag) => chip(tag))) : null,
    el("details", {}, el("summary", {}, t("library.how")), el("pre", {}, item.use)),
    el("details", {}, el("summary", {}, `${tn("skills.files", item.files.length)}, ${humanSize(item.bytes)}`),
      el("ul", { class: "file-list" }, item.files.map((f) => el("li", {}, el("code", {}, f))))),
    el("div", { class: "facts-row" }, origin ? el("span", { class: "fact" }, icon(item.own ? "folder" : "star"), origin) : null,
      el("span", { class: "fact" }, icon("clock"), item.uses ? tn("library.uses", item.uses) : t("library.unused")),
      item.rating ? el("span", { class: `fact ${item.rating > 0 ? "" : "warn"}`, title: t("library.rating") }, icon(item.rating > 0 ? "up" : "down"), Math.abs(item.rating)) : null,
      item.versions.length > 1 ? el("span", { class: "fact" }, icon("undo"), tn("library.versions", item.versions.length)) : null),
    el("div", { class: "actions" },
      button(t("repertoire.use"), () => addToPrompt(t("library.say", { title: item.title, id: item.id })), { icon: "send" }),
      item.own ? button(t("repertoire.remove"), () => removeItem(item), { kind: "quiet danger", icon: "trash" }) : null));
}

async function removeItem(item) {
  if (!(await askConfirm({ title: t("repertoire.remove_title", { title: item.title }), text: t("library.remove_text"), ok: t("repertoire.remove"), danger: true }))) return;
  await api(`/api/library/${item.id}`, { method: "DELETE" });
  toast(t("repertoire.removed", { title: item.title }));
  await renderRepertoire();
}

function libraryTab() {
  const kinds = Object.keys(ITEM_ICONS).filter((k) => repertoire.items.some((i) => i.kind === k));
  const found = repertoire.items.filter(itemMatches);
  if (!repertoire.items.length) return [empty("book", t("library.none"), t("library.none_text"))];
  const pick = (kind, text) => el("button", { type: "button", class: "chip pick", "aria-pressed": String(repertoire.kind === kind), onclick: () => { repertoire.kind = kind; drawRepertoire(); } }, text);
  return [
    kinds.length > 1 ? el("div", { class: "chips", role: "group", "aria-label": t("library.filter") }, pick("", t("library.all")), kinds.map((k) => pick(k, label("library", k)))) : null,
    found.length ? el("div", { class: "grid" }, found.map(itemCard)) : empty("search", t("repertoire.nothing"), t("repertoire.nothing_text")),
  ].filter(Boolean);
}

// --- the page ------------------------------------------------------------------------

function drawRepertoire() {
  stopSound();
  const { tab, styles, items } = repertoire;
  const tabs = [...Object.entries(STYLE_KINDS).map(([kind, picture]) =>
    [kind, label("style", kind), picture, styles.filter((s) => s.kind === kind && styleMatches(s)).length]),
  ["library", t("library.title"), "book", items.filter(itemMatches).length]];
  const row = segments("repertoire", tabs, tab, (key) => {
    repertoire.tab = key;
    local.set("repertoire", key);
    drawRepertoire();
    $("repertoire-tabs").querySelector(":checked").focus();
  });
  [...row.children].forEach((node, i) => node.append(el("span", { class: "tab-count" }, count(tabs[i][3]))));
  $("repertoire-tabs").replaceChildren(row);
  row.querySelector(":checked").parentNode.scrollIntoView({ block: "nearest", inline: "center" });
  const found = styles.filter((s) => s.kind === tab && styleMatches(s));
  $("repertoire-list").replaceChildren(...(tab === "library" ? libraryTab()
    : found.length ? [el("div", { class: "style-grid" }, found.map(styleCard))]
      : [empty("search", t("repertoire.nothing"), t("repertoire.nothing_text"))]));
}

async function renderRepertoire() {
  const view = $("view-repertoire");
  if (!view.children.length) view.replaceChildren(loading(t("common.loading")));
  const [found, items] = await Promise.all([api("/api/styles"), api("/api/library")]);
  Object.assign(repertoire, { styles: found.styles, notes: found.notes, items });
  if (!STYLE_KINDS[repertoire.tab] && repertoire.tab !== "library") repertoire.tab = "model";
  if (!items.some((i) => i.kind === repertoire.kind)) repertoire.kind = "";
  const input = el("input", { type: "search", value: repertoire.query, placeholder: t("repertoire.search"), "aria-label": t("repertoire.search"),
    oninput: () => { repertoire.query = input.value.trim(); drawRepertoire(); } });
  view.replaceChildren(...[
    pageHead(t("view.repertoire"), t("repertoire.intro")),
    el("div", { class: "repertoire-bar" }, el("div", { id: "repertoire-tabs" }), el("div", { class: "search-box" }, icon("search"), input)),
    found.notes.length ? el("div", { class: "remark warn" }, icon("warn"), el("span", {}, t("repertoire.broken", { list: found.notes.join("; ") }))) : null,
    el("div", { id: "repertoire-list", "aria-live": "polite" }),
  ].filter(Boolean));
  drawRepertoire();
}
