// What every part of the page uses: state, server calls, DOM building, dialogs, dates.
// Plain JavaScript, no build step. Server text is only ever inserted as text nodes.
"use strict";

const state = {
  project: "", projects: [], conversation: null, conversations: null, activeTask: null, lastEventId: 0,
  source: null, status: null, view: "chat", queued: [],
  pending: [],  // files to send with the next message: { file, uploaded }
  thread: null,  // a task id: show only that task's messages (CHAT-009)
  areas: [],  // the areas of work the server knows
  intake: {},  // task id -> what DevFlow understood of the request
  mode: null,  // the permission mode chosen for a conversation that does not exist yet
  windows: null,  // the same for the five-hour windows a request may use
  shots: [],  // pictures the running task has taken so far, as image ids
  writing: new Set(),  // tool calls of the running task that write a Markdown file
  log: [],  // the running task's events, kept to draw them again in another language
};
const $ = (id) => document.getElementById(id);

async function api(path, options = {}) {
  const init = { method: options.method || "GET", headers: { "X-DevFlow-Client": "web" } };
  if (options.body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(options.body);
  }
  let res;
  try {
    res = await fetch(path, init);
  } catch {
    throw new Error(t("error.offline"));
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const error = new Error(serverText(data.error || data.detail?.[0]?.msg || `HTTP ${res.status}`));
    error.status = res.status;
    error.type = data.type;
    throw error;
  }
  return data;
}
const post = (path, body = {}) => api(path, { method: "POST", body });
const report = (err) => toast(err.message, "bad");

// What this browser remembers for itself (the server keeps theme and language).
const local = {
  get(key, fallback = "") {
    try { return localStorage.getItem(`devflow.${key}`) ?? fallback; } catch { return fallback; }
  },
  set(key, value) {
    try { localStorage.setItem(`devflow.${key}`, value); } catch { /* not remembered, still works */ }
  },
};

// --- building the page ---------------------------------------------------------------

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === undefined || value === null || value === false) continue;
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat(3)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

function icon(name, cls = "") {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", `icon ${cls}`.trim());
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", `#i-${name}`);
  svg.append(use);
  return svg;
}

const logo = () => el("img", { class: "logo", src: "/static/icon.svg", alt: "", width: 48, height: 48 });

// A button that cannot be pressed twice while its work runs.
function button(label, onclick, { kind = "", icon: name, title, small = true, disabled, attrs } = {}) {
  const node = el("button", {
    type: "button", class: [small ? "small" : "", kind].filter(Boolean).join(" "), title, disabled, ...attrs,
  }, name ? icon(name) : null, label ? el("span", {}, label) : null);
  node.addEventListener("click", async (event) => {
    const work = onclick(event);
    if (!(work instanceof Promise)) return;
    node.disabled = true;
    node.classList.add("busy");
    try { await work; } catch (err) { report(err); } finally {
      node.disabled = false;
      node.classList.remove("busy");
    }
  });
  return node;
}

const link = (text, href, attrs = {}) =>
  el("a", { href, target: "_blank", rel: "noopener noreferrer", ...attrs }, text, icon("external", "tiny"));
const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1);
const chip = (text, cls = "", name = null) => el("span", { class: `chip ${cls}`.trim() }, name ? icon(name) : null, text);
const muted = (...children) => el("p", { class: "muted" }, ...children);
const switchBox = (checked, label, onchange) => {
  const box = el("input", { type: "checkbox", class: "switch", role: "switch", "aria-label": label });
  box.checked = checked;
  box.addEventListener("change", () => onchange(box.checked, box));
  return box;
};
const pageHead = (title, text, ...actions) => el("div", { class: "page-head" },
  el("div", {}, el("h2", {}, title), text ? muted(text) : null),
  actions.length ? el("div", { class: "actions" }, actions) : null);
const empty = (name, title, text) => el("div", { class: "empty" },
  icon(name), el("strong", {}, title), text ? muted(text) : null);
const loading = (text) => el("div", { class: "loading", role: "status" }, el("span", { class: "spinner", "aria-hidden": "true" }), text);

function toast(text, kind = "") {
  const box = $("toast");
  box.textContent = text;
  box.className = kind;
  box.hidden = false;
  // Shown again each time, so that it is also above a dialog opened meanwhile.
  if (box.showPopover) { if (box.matches(":popover-open")) box.hidePopover(); box.showPopover(); }
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { box.hidePopover?.(); box.hidden = true; }, kind === "bad" ? 9000 : 5000);
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    toast(t("common.copied"));
  } catch { toast(t("common.copy_failed"), "bad"); }
}

// --- dialogs -------------------------------------------------------------------------

function openDialog({ title, body, actions = [], wide = false, onclose }) {
  const dialog = el("dialog", { class: wide ? "wide" : "", "aria-label": title });
  const close = () => dialog.close();
  const content = el("div", { class: "dialog-body" }, body);
  const foot = el("div", { class: "dialog-foot" }, actions);
  dialog.append(el("div", { class: "dialog-frame" },
    el("div", { class: "dialog-head" }, el("h2", {}, title),
      button("", close, { kind: "icon-btn", icon: "close", small: false, attrs: { "aria-label": t("common.close") } })),
    content, foot));
  dialog.addEventListener("click", (e) => { if (e.target === dialog) close(); });
  dialog.addEventListener("close", () => { dialog.remove(); if (onclose) onclose(); });
  document.body.append(dialog);
  dialog.showModal();
  return { close, content, foot, dialog };
}

// Pictures on the whole window: arrows and the strip below move, a click shows it full size.
function openViewer(pictures, at = 0) {
  let index = at;
  const picture = el("img", { alt: "" });
  const stage = el("div", { class: "viewer-stage" }, picture);
  const counter = el("strong", { role: "status" });
  const original = link(t("viewer.original"), "", { class: "button small" });
  const strip = el("div", { class: "viewer-strip" }, pictures.length < 2 ? null : pictures.map((p, i) =>
    el("button", { type: "button", "aria-label": t("viewer.picture", { n: i + 1 }), onclick: () => go(i) }, el("img", { src: p.url, alt: "", loading: "lazy" }))));
  const close = () => dialog.close();
  const step = (by, text) => pictures.length < 2 ? null
    : el("button", { type: "button", class: `icon-btn ${by < 0 ? "viewer-previous" : "viewer-next"}`, "aria-label": text, title: text, onclick: () => go(index + by) }, icon("chevron"));
  const dialog = el("dialog", { class: "viewer", "aria-label": t("viewer.title") },
    el("div", { class: "viewer-head" }, counter, el("span", { class: "spacer" }), original,
      button("", close, { kind: "icon-btn", icon: "close", small: false, attrs: { "aria-label": t("common.close"), autofocus: true } })),
    el("div", { class: "viewer-body" }, step(-1, t("viewer.previous")), stage, step(1, t("viewer.next"))), strip);
  function go(to) {
    index = (to + pictures.length) % pictures.length;
    const { url, name } = pictures[index];
    stage.classList.remove("full");
    picture.src = url;
    picture.alt = name || t("viewer.picture", { n: index + 1 });
    original.href = url;
    counter.textContent = [`${index + 1} / ${pictures.length}`, name].filter(Boolean).join("  ·  ");
    [...strip.children].forEach((b, i) => {
      if (i === index) { b.setAttribute("aria-current", "true"); b.scrollIntoView({ block: "nearest", inline: "center" }); }
      else b.removeAttribute("aria-current");
    });
  }
  picture.addEventListener("click", () => stage.classList.toggle("full"));
  picture.addEventListener("error", () => { picture.alt = t("viewer.gone"); });
  dialog.addEventListener("click", (e) => { if (e.target === dialog || e.target === stage) close(); });
  dialog.addEventListener("keydown", (e) => {
    const to = { ArrowLeft: index - 1, ArrowRight: index + 1, Home: 0, End: pictures.length - 1 }[e.key];
    if (to === undefined || stage.classList.contains("full")) return;
    e.preventDefault();
    go(to);
  });
  dialog.addEventListener("close", () => dialog.remove());
  document.body.append(dialog);
  dialog.showModal();
  go(index);
}

// Small pictures in a row that open the viewer on the one pressed.
function pictureStrip(ids) {
  const pictures = ids.map((id) => ({ url: `/api/images/${encodeURIComponent(id)}` }));
  return pictures.map((p, i) => {
    const node = el("button", { type: "button", class: "shot", "aria-label": t("viewer.open", { n: i + 1, total: ids.length }), onclick: () => openViewer(pictures, i) });
    node.append(el("img", { src: p.url, alt: "", loading: "lazy", onerror: () => node.remove() }));
    return node;
  });
}

function askConfirm({ title, text, ok, no = t("common.cancel"), danger = false }) {
  return new Promise((resolve) => {
    let answer = false;
    const box = openDialog({
      title, body: el("p", {}, text), onclose: () => resolve(answer),
      actions: [
        button(no, () => box.close(), { small: false }),
        button(ok, () => { answer = true; box.close(); }, { small: false, kind: danger ? "danger solid" : "primary" }),
      ],
    });
  });
}

function askText({ title, label, ok, value = "", danger = false }) {
  return new Promise((resolve) => {
    let answer = null;
    const input = el("textarea", { rows: 3, "aria-label": label, placeholder: label });
    input.value = value;
    const box = openDialog({
      title, body: el("label", { class: "field" }, el("span", {}, label), input), onclose: () => resolve(answer),
      actions: [
        button(t("common.cancel"), () => box.close(), { small: false }),
        button(ok, () => {
          if (!input.value.trim()) { input.focus(); return; }
          answer = input.value.trim();
          box.close();
        }, { small: false, kind: danger ? "danger solid" : "primary" }),
      ],
    });
    input.focus();
  });
}

// --- showing values ------------------------------------------------------------------

function when(iso) {
  const date = new Date(iso);
  if (!iso || Number.isNaN(date.getTime())) return iso || "";
  const now = new Date();
  const options = { hour: "2-digit", minute: "2-digit", hourCycle: "h23" };
  if (date.toDateString() !== now.toDateString()) Object.assign(options, { day: "numeric", month: "short" });
  if (date.getFullYear() !== now.getFullYear()) options.year = "numeric";
  return new Intl.DateTimeFormat(Prefs.language(), options).format(date);
}

function day(iso) {
  const date = new Date(iso);
  if (!iso || Number.isNaN(date.getTime())) return iso || "";
  return new Intl.DateTimeFormat(Prefs.language(), { day: "numeric", month: "short", year: "numeric" }).format(date);
}

const count = (n) => new Intl.NumberFormat(Prefs.language(), { notation: n >= 10000 ? "compact" : "standard" }).format(n);

function humanSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

// A unified diff, with added and removed lines told apart.
function renderDiff(text) {
  return el("pre", { class: "diff" }, String(text || "").split("\n").map((line) => {
    const kind = /^(\+\+\+|---|diff |index )/.test(line) ? "file" : line.startsWith("@@") ? "hunk"
      : line.startsWith("+") ? "add" : line.startsWith("-") ? "del" : "";
    return el("span", { class: kind }, `${line}\n`);
  }));
}

const projectName = (id) => state.projects.find((p) => p.id === id)?.name || "";
const currentProject = () => state.conversation?.project_id || state.project || "";
const areaTitle = (id) => {
  const area = state.areas.find((a) => a.id === id);
  if (!area) return id;
  return (Prefs.language() === "it" && area.title_it) || area.title;
};
