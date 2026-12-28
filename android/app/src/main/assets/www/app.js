// The screens of the phone app. The native side (MainActivity.kt) keeps the connection and
// the key; this page asks it with post() and gets everything back through receive().
"use strict";

const REFRESH_AFTER_APPROVAL = 7000; // an approval was announced, but its text did not come
const IMAGES_KEPT = 30;

let phone = {}; // what the app knows about itself, see MainActivity.sendState
let news = null; // the snapshot of docs/mobile-protocol.md, null before the first answer
let stack = [{ name: "home" }]; // the open screens, the last one is shown
const works = new Map(); // task id -> what this app holds of its details
const talks = new Map(); // conversation id (or "new") -> what this app holds of it
const answers = new Map(); // approval id -> { sending } or { problem }
const unfolded = new Set(); // approvals whose long text is shown whole
const images = new Map(); // image id -> data address
let pairing = { working: false, problem: "" };
let unpairing = false;

// --- the native side --------------------------------------------------------------------

const post = (call, fields = {}) => window.Phone.post(JSON.stringify({ call, ...fields }));

let asked = 0;
const asks = new Map();

/** Asks the PC. `done` can be called twice: for "no answer", and for an answer that comes late. */
function ask(type, fields, done = () => {}) {
  asked += 1;
  asks.set(asked, done);
  post("ask", { ask: asked, type, fields });
}

const EVENTS = {
  state(event) {
    const first = phone.paired === undefined;
    const was = phone.paired;
    phone = event;
    italian = (phone.settings.language === "system" ? phone.language : phone.settings.language) === "it";
    document.documentElement.lang = italian ? "it" : "en";
    if (!phone.paired) news = null;
    if (!first && was !== phone.paired && stack.at(-1).name !== "connected") stack = [{ name: "home" }];
    draw();
  },
  snapshot(event) {
    news = event.snapshot;
    const open = new Set((news.approvals || []).map((a) => a.id));
    for (const id of answers.keys()) if (!open.has(id)) answers.delete(id);
    draw();
  },
  message(event) {
    const talk = talks.get(event.conversation_id);
    if (!talk?.messages) return;
    const at = talk.messages.findIndex((m) => m.id === event.message.id);
    if (at >= 0) talk.messages[at] = event.message;
    else talk.messages.push(event.message);
    if (event.message.role === "user") {
      const own = talk.sent.findIndex((s) => s.text === event.message.text && s.state !== "failed");
      if (own >= 0) talk.sent.splice(own, 1);
    }
    if (stack.at(-1).name === "talk") draw(); // through draw(), which waits for a pressing finger
  },
  work(event) {
    const work = works.get(event.task_id);
    if (!work?.task) return;
    addSteps(work, event);
    if (stack.at(-1).name === "work") draw();
  },
  notify(event) {
    if (event.kind !== "approval") return;
    setTimeout(() => {
      if (!(news?.approvals || []).some((a) => a.id === event.approval_id)) post("refresh");
    }, REFRESH_AFTER_APPROVAL);
  },
  answer(event) {
    const done = asks.get(event.ask);
    if (event.code !== "unreachable") asks.delete(event.ask);
    done?.(event);
  },
  /** The app is on screen again: the PC forgot which conversation is open. */
  shown() {
    const top = stack.at(-1);
    if (top.name === "talk" && top.id !== "new") load(top.id);
    if (top.name === "work") follow(top.id);
  },
  go(event) { openTalk(event.conversation_id); },
  back,
  paired(event) {
    pairing = { working: false, problem: event.ok ? "" : t(`pair.fail.${event.code}`) };
    if (event.ok) stack = [{ name: "home" }, { name: "connected" }];
    draw();
  },
  unpaired(event) {
    unpairing = false;
    toast(t(event.ok ? "settings.unpaired" : "settings.unpaired_alone"));
  },
  scanned(event) {
    if (event.text) pair(event.text);
    else if (event.denied) { pairing.problem = t("pair.camera"); draw(); }
  },
  async link(event) {
    const relay = /[?&]r=([^&]*)/.exec(event.text)?.[1];
    const lines = [t("pair.link_text")];
    if (relay && relay !== "https%3A%2F%2Fntfy.sh") lines.push(t("pair.link_relay", { relay: decode(relay) }));
    if (phone.paired) lines.push(t("pair.link_replace", { host: phone.host }));
    if (await confirm(t("pair.link_title"), lines.join(" "), t("pair.connect"))) pair(event.text);
  },
};

function receive(event) { EVENTS[event.event]?.(event); }

// --- small parts ------------------------------------------------------------------------

const $ = (id) => document.getElementById(id);

function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (value === null || value === undefined || value === false) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name === "value") node.value = value;
    else node.setAttribute(name, value === true ? "" : value);
  }
  node.append(...children.flat(Infinity).filter((child) => child !== null && child !== undefined && child !== false && child !== ""));
  return node;
}

function icon(name, cls = "") {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", `icon ${cls}`);
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", `#i-${name}`);
  svg.append(use);
  return svg;
}

const button = (text, onclick, { kind = "", symbol = "", disabled = false } = {}) =>
  el("button", { type: "button", class: kind, onclick, disabled }, symbol && icon(symbol), el("span", {}, text));
const iconButton = (symbol, text, onclick) =>
  el("button", { type: "button", class: "icon-btn", "aria-label": text, onclick }, icon(symbol));
const remark = (kind, symbol, ...children) => el("div", { class: `remark ${kind}` }, icon(symbol), el("div", {}, ...children));
const loading = (text) => el("div", { class: "loading", role: "status" }, el("span", { class: "spinner" }), text);
const muted = (text) => el("p", { class: "muted" }, text);

const decode = (text) => { try { return decodeURIComponent(text); } catch { return text; } };

function when(iso) {
  const at = new Date(iso);
  if (Number.isNaN(at.getTime())) return "";
  const language = italian ? "it" : "en";
  const time = at.toLocaleTimeString(language, { hour: "2-digit", minute: "2-digit" });
  if (at.toDateString() === new Date().toDateString()) return time;
  return `${at.toLocaleDateString(language, { day: "numeric", month: "short" })}, ${time}`;
}

// The PC writes its errors in English, so they follow a sentence of this app.
const why = (answer) => (has(`fail.${answer.code}`) ? t(`fail.${answer.code}`)
  : [t("fail.other"), pcText(answer.error)].filter(Boolean).join(" "));

let toastTimer = 0;
function toast(text) {
  $("toast").textContent = text;
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { $("toast").hidden = true; }, 6000);
}

function confirm(title, text, yes, kind = "primary") {
  const box = $("dialog");
  if (box.open) box.close();
  return new Promise((resolve) => {
    const answer = (value) => () => { resolve(value); box.close(); };
    box.replaceChildren(
      el("h2", {}, title), el("p", {}, text),
      el("div", { class: "pair" }, button(t("common.cancel"), answer(false)), button(yes, answer(true), { kind })),
    );
    box.addEventListener("close", () => { resolve(false); tellScreen(); }, { once: true });
    box.showModal();
    tellScreen();
  });
}

// --- moving between screens ---------------------------------------------------------------

function open(screen) {
  stack.push(screen);
  draw();
  $("screen").querySelector(".body")?.scrollTo(0, 0);
}

function back() {
  if ($("dialog").open) $("dialog").close();
  else if (!$("viewer").hidden) closeViewer();
  else if (stack.length > 1) {
    if (stack.pop().name === "work") ask("work", { task_id: null });
    draw();
  }
}

/** Tells the native side what the back button does and which colours the bars need. */
function tellScreen() {
  const viewing = !$("viewer").hidden;
  const top = stack.at(-1);
  post("screen", {
    back: viewing || $("dialog").open || stack.length > 1,
    conversation: top.name === "talk" && top.id !== "new" ? top.id : top.name === "work" ? works.get(top.id)?.task?.conversation_id || "" : "",
    colour: viewing ? "#000000" : getComputedStyle(document.body).getPropertyValue("--bg").trim(),
    dark: viewing || document.documentElement.dataset.theme === "dark",
  });
}

const SCREENS = { home: drawHome, talk: drawTalk, work: drawWork, settings: drawSettings, connected: drawConnected, pairing: drawPairing };

// The PC sends news every few seconds: nothing is built again under a finger that is
// pressing, or when it would look the same (a selected text would be lost).
let pressing = false, late = false, drawn = "";
addEventListener("pointerdown", () => { pressing = true; }, true);
addEventListener("click", () => { pressing = false; }, true);
for (const end of ["pointerup", "pointercancel"]) {
  addEventListener(end, () => setTimeout(() => {
    pressing = false;
    if (late) draw();
  }, 50), true);
}
const same = (what) => { const before = drawn; drawn = JSON.stringify(what); return drawn === before; };

function draw() {
  if (phone.paired === undefined) return;
  late = pressing;
  if (late) return;
  const theme = phone.settings.theme;
  document.documentElement.dataset.theme = theme === "system" ? (phone.dark ? "dark" : "light") : theme;
  let { name } = stack.at(-1);
  if (!phone.paired && name !== "settings") name = "pairing";
  SCREENS[name](stack.at(-1));
  tellScreen();
}

/** Puts a screen on the page. The same screen keeps its place in the list and its open parts. */
function show(name, head, body, foot = null) {
  const screen = $("screen");
  const at = screen.dataset.name === name ? screen.querySelector(".body").scrollTop : 0;
  screen.dataset.name = name;
  screen.replaceChildren(el("header", {}, head), el("div", { class: "body" }, body), ...(foot ? [el("footer", {}, foot)] : []));
  screen.querySelector(".body").scrollTop = at;
}

const backButton = () => iconButton("back", t("common.back"), back);

// --- pairing ------------------------------------------------------------------------------

function pair(text) {
  pairing = { working: true, problem: "" };
  stack = [{ name: "home" }];
  draw();
  post("pair", { text, relay: $("relay")?.value || "" });
}

function drawPairing() {
  const [code, relay, advanced] = $("screen").dataset.name === "pairing" ? [$("code")?.value, $("relay")?.value, $("advanced")?.open] : ["", "", false];
  const input = el("input", {
    id: "code", type: "text", value: code || "", autocomplete: "off", autocapitalize: "characters", spellcheck: "false",
    placeholder: "ABCD EFGH 1234 5678 90XY", maxlength: 200, "aria-label": t("pair.type"),
    oninput: () => { go.disabled = !input.value.trim(); },
    onchange: () => { if (/^[\w\s-]*$/.test(input.value)) input.value = (input.value.replace(/[\s-]/g, "").toUpperCase().match(/.{1,4}/g) || []).join(" "); },
  });
  const go = button(t("pair.connect"), () => pair(input.value), { kind: "primary", disabled: !code });
  show("pairing", [el("span", { class: "spacer" }), iconButton("gear", t("home.settings"), () => open({ name: "settings" }))], [
    el("div", { class: "welcome" }, el("img", { src: "icon.svg", alt: "", width: 64, height: 64 }), el("h1", {}, t("pair.title")), muted(t("pair.intro"))),
    pairing.problem ? remark("bad", "warn", pairing.problem) : null,
    pairing.working ? loading(t("pair.working")) : [
      el("ol", { class: "steps" }, el("li", {}, t("pair.step1")), el("li", {}, t("pair.step2"))),
      button(t("pair.scan"), () => post("scan"), { kind: "primary wide", symbol: "scan" }),
      el("section", {},
        el("label", { for: "code" }, t("pair.type")),
        el("div", { class: "input-row" }, input, go)),
      el("details", { id: "advanced", open: advanced },
        el("summary", {}, t("pair.advanced")),
        el("label", { for: "relay" }, t("pair.relay")),
        el("input", { id: "relay", type: "url", value: relay || "", placeholder: "https://ntfy.sh", autocapitalize: "off", spellcheck: "false" }),
        el("p", { class: "fine" }, t("pair.relay_text"))),
    ],
  ]);
}

function drawConnected() {
  const ready = phone.notifications && phone.battery;
  show("connected", [], [
    el("div", { class: "welcome" }, el("span", { class: "done-mark" }, icon("check")), el("h1", {}, t("pair.done", { host: phone.host })),
      muted(t(ready ? "pair.done_ready" : "pair.done_text"))),
    healthRow("notifications"), healthRow("battery"),
    phone.samsung ? el("p", { class: "fine" }, t("health.samsung")) : null,
  ], button(t("common.continue"), back, { kind: ready ? "primary wide" : "wide" }));
}

/** One of the two things the phone must allow: fine, or what is wrong and a button for it. */
function healthRow(what) {
  const symbol = what === "battery" ? "battery" : "bell";
  if (phone[what]) return el("div", { class: "health good" }, icon("check"), t(`health.${what}_ok`));
  return el("div", { class: "card attention" },
    el("div", { class: "card-head" }, icon(symbol), el("h3", {}, t(`health.${what}`))),
    muted(t(`health.${what}_text`)),
    button(t(`health.${what}_fix`), () => post("fix", { what }), { kind: "primary" }));
}

// --- home ---------------------------------------------------------------------------------

/** "yes", "asking", "no", "offline" or "limit": what stands between this screen and the PC. */
function reach() {
  if (phone.connection === "limited" || phone.reach === "limit") return "limit";
  if (phone.connection === "offline" || phone.reach === "offline") return "offline";
  return phone.reach;
}

const reachLine = () => el("p", { class: `reach ${reach()}`, role: "status" }, t(`reach.${reach()}`, { host: phone.host }));

function reachCard() {
  const now = reach();
  if (now === "yes" || now === "asking") return null;
  return remark("warn", "warn", t(`reach.${now}_text`), el("div", { class: "actions" },
    button(t("common.retry"), () => post("refresh"), { kind: "small", symbol: "refresh" })));
}

function drawHome() {
  if (same([news, phone, [...answers], [...unfolded]]) && $("screen").dataset.name === "home") return;
  const { approvals = [], questions = [], running = [], conversations = [], limit } = news || {};
  const part = (title, rows) => (rows.length ? el("section", {}, el("h2", {}, title), rows) : null);
  const percent = (share) => (typeof share === "number" ? `${Math.round(share * 100)}%` : "?");
  show("home", [
    el("img", { src: "icon.svg", alt: "", width: 34, height: 34 }),
    el("div", { class: "head-text" }, el("h1", {}, "DevFlow"), reachLine()),
    iconButton("refresh", t("home.refresh"), () => post("refresh")),
    iconButton("gear", t("home.settings"), () => open({ name: "settings" })),
  ], [
    reachCard(),
    phone.notifications ? null : healthRow("notifications"),
    phone.battery ? null : healthRow("battery"),
    part(t("home.approvals"), approvals.map((a) => approvalCard(a, true))),
    part(t("home.questions"), questions.map(questionCard)),
    part(t("home.running"), running.map((r) => el("article", { class: "card running" },
      el("div", { class: "card-head" }, el("span", { class: r.state === "awaiting_approval" ? "pulse still" : "pulse" }),
        el("h3", {}, r.title), r.since ? el("small", { "data-since": r.since }, spent(r.since)) : null),
      el("p", { class: "now" }, activity(r)),
      el("div", { class: "pair" },
        button(t("work.open"), () => openTalk(r.conversation_id), { symbol: "thread" }),
        button(t("home.running_steps"), () => openWork(r.task_id), { kind: "primary", symbol: "eye" }))))),
    pcCard(limit, percent),
    news === null && ["yes", "asking"].includes(reach()) ? loading(t("common.loading")) : null,
    news && !conversations.length ? el("div", { class: "empty" }, icon("thread"), el("strong", {}, t("home.none")), muted(t("home.none_text"))) : null,
    part(t("home.conversations"), conversations.length ? conversationList(conversations) : []),
  ], news?.permissions?.submit === false ? null : button(t("home.new"), () => openTalk("new"), { kind: "primary wide", symbol: "plus" }));
}

function conversationList(conversations) {
  const rows = el("div", { class: "card list" });
  const fill = () => {
    const words = plain(searched).split(/\s+/);
    const found = conversations.filter((c) => words.every((w) => plain(`${c.title} ${c.project || ""}`).includes(w)));
    rows.replaceChildren(...(found.length ? found.map((c) => el("button", { type: "button", class: "row", onclick: () => openTalk(c.id) },
      el("span", { class: "row-text" }, el("strong", {}, c.title), el("small", {}, [c.project, when(c.at)].filter(Boolean).join(" · "))),
      c.busy ? el("span", { class: "pulse", role: "img", "aria-label": t("home.busy") }) : null)) : [el("p", { class: "muted row" }, t("home.found_none"))]));
  };
  fill();
  return [conversations.length > 6 ? el("input", { type: "text", id: "search", value: searched, placeholder: t("home.search"), "aria-label": t("home.search"),
    oninput: (e) => { searched = e.target.value; fill(); } }) : null, rows].filter(Boolean);
}
let searched = "";
const plain = (text) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().trim();

/** The programs on the PC and how much of the plan is used. */
function pcCard(limit, percent) {
  const programs = Object.entries(news?.programs || {});
  const share = (name, value) => (typeof value === "number" ? el("div", { class: "share" },
    el("span", {}, t(`home.${name}`)), el("span", { class: "bar", role: "img", "aria-label": percent(value) },
      el("i", { class: value > 0.9 ? "full" : "", style: `width:${Math.min(100, Math.round(value * 100))}%` })), el("b", {}, percent(value))) : null);
  const shares = limit ? [share("five", limit.five_hour), share("seven", limit.seven_day)].filter(Boolean) : [];
  if (!programs.length && !shares.length) return null;
  return el("section", {}, el("h2", {}, t("home.pc")), el("div", { class: "card pc" },
    programs.length ? el("div", { class: "programs" }, programs.map(([name, state]) => el("span", { class: `program ${state}` },
      t(`program.${name}`), el("small", {}, t(`program.${state}`))))) : null,
    shares.length ? el("div", { class: "shares" }, el("strong", {}, t("home.plan")), shares) : null));
}

const activity = (r) => (r.state === "awaiting_approval" ? t("home.waiting") : pcText(r.activity) || label("task", r.state));

function decide(a, approve, forTask = false) {
  answers.set(a.id, { sending: true });
  draw();
  ask("decide", { approval_id: a.id, approve, for_task: forTask }, (answer) => {
    if (answer.ok) return; // the native side takes it out of the snapshot
    const gone = answer.code === "conflict" || answer.code === "not_found";
    if (gone) toast(t("approval.gone"));
    else answers.set(a.id, { problem: `${t("approval.nothing")} ${why(answer)}` });
    draw();
  });
}

const named = (model, effort) => [model ? model[0].toUpperCase() + model.slice(1) : t("write.as_pc"),
  effort ? t(`write.effort_${effort}`).toLowerCase() : null].filter(Boolean).join(" · ");

/** A question that is no permission: which model, or a program that does not answer. */
function askCard(a, state, may) {
  const better = a.advice && named(a.advice.model, a.advice.effort);
  const mine = a.advice && named(...(a.advice.chosen || []));
  return el("article", { class: "card approval" },
    el("div", { class: "card-head" }, icon(a.advice ? "info" : "warn"), el("h3", {}, a.advice ? t("advice.title", { name: better }) : t("ask.program", { name: a.program.name })), el("small", {}, when(a.at))),
    el("p", {}, a.advice ? `${t("advice.instead", { name: mine })} ${a.advice.why || ""}` : pcText(a.description.split("\n")[0])),
    state.problem ? remark("bad", "warn", state.problem) : null,
    !may ? muted(t("approval.not_allowed")) : state.sending ? loading(t("approval.sending")) : el("div", { class: "pair" },
      button(a.advice ? t("advice.keep", { name: mine }) : t("ask.without"), () => decide(a, false), { kind: "wrap" }),
      button(a.advice ? t("advice.use", { name: better }) : t("ask.again"), () => decide(a, true), { kind: "primary wrap" })));
}

function approvalCard(a, withLink = false) {
  const state = answers.get(a.id) || {};
  const may = news?.permissions?.approve !== false;
  if (a.advice || a.program) return askCard(a, state, may);
  return el("article", { class: "card approval" },
    el("div", { class: "card-head" }, icon("shield"), el("h3", {}, label("category", a.category)), el("small", {}, when(a.at))),
    a.target ? el("p", { class: "target" }, a.target) : null,
    withLink && a.conversation_id
      ? el("button", { type: "button", class: "link", onclick: () => openTalk(a.conversation_id) }, t("approval.from", { title: a.title })) : null,
    a.description ? longText(a) : null,
    a.consequences ? muted(pcText(a.consequences)) : null,
    a.cut ? remark("warn", "info", t("approval.cut")) : null,
    state.problem ? remark("bad", "warn", state.problem) : null,
    !may ? muted(t("approval.not_allowed")) : state.sending ? loading(t("approval.sending")) : [
      el("div", { class: "pair" },
        button(t("approval.refuse"), () => decide(a, false), { kind: "danger" }),
        a.cut ? null : button(t("approval.allow"), () => decide(a, true), { kind: "primary", symbol: "check" })),
      a.remember && !a.cut ? button(pcText(a.remember), () => decide(a, true, true), { kind: "wide wrap" }) : null,
    ]);
}

function longText(a) {
  const text = el("pre", {}, a.description);
  if (a.description.split("\n").length <= 12 && a.description.length <= 500) return text;
  if (!unfolded.has(a.id)) text.classList.add("folded");
  return [text, button(t(unfolded.has(a.id) ? "approval.less" : "approval.more"), () => {
    if (!unfolded.delete(a.id)) unfolded.add(a.id);
    draw();
  }, { kind: "small quiet" })];
}

const questionCard = (q) => el("article", { class: "card question" },
  el("div", { class: "card-head" }, icon("question"), el("h3", {}, q.title)),
  el("div", { class: "md clamp" }, renderMarkdown(pcText(q.text))),
  button(t("question.answer"), () => openTalk(q.conversation_id, true), { kind: "primary" }));

// --- a conversation -------------------------------------------------------------------------

function talkOf(id) {
  if (!talks.has(id)) {
    talks.set(id, { messages: null, queued: 0, sent: [], problem: "", loading: false, stopping: "", draft: "", project: "", model: "", effort: "", windows: "", mode: "", delivery: "queue" });
  }
  return talks.get(id);
}

function openTalk(id, writing = false) {
  if (!id) return;
  if (stack.at(-1).name === "talk") stack.pop();
  open({ name: "talk", id });
  if (id !== "new") load(id);
  if (writing || id === "new") $("prompt")?.focus();
}

function load(id) {
  const talk = talkOf(id);
  talk.loading = true;
  drawMessages(id);
  ask("open", { conversation_id: id }, (answer) => {
    talk.loading = false;
    talk.problem = answer.ok ? "" : why(answer);
    if (answer.ok) {
      talk.messages = answer.data.messages || [];
      talk.queued = answer.data.queued || 0;
      talk.title = answer.data.conversation?.title;
      talk.sent = talk.sent.filter((s) => ["sending", "unanswered", "failed"].includes(s.state));
    }
    if (stack.at(-1).id === id) draw();
  });
}

function drawTalk({ id }) {
  const screen = $("screen");
  if (screen.dataset.name !== "talk" || screen.dataset.id !== id) {
    // Built once and then only filled in, so that the text being written is never touched.
    show("talk", [], [], null);
    screen.dataset.id = id;
    screen.append(el("div", { id: "dock" }));
    const body = screen.querySelector(".body");
    body.classList.add("messages");
    // The end stays in sight when the keyboard or a line above the composer takes room.
    let atEnd = true;
    body.addEventListener("scroll", () => { atEnd = body.scrollHeight - body.scrollTop - body.clientHeight < 60; }, { passive: true });
    new ResizeObserver(() => { if (atEnd) body.scrollTop = body.scrollHeight; }).observe(body);
  }
  const talk = talkOf(id);
  const known = (news?.conversations || []).find((c) => c.id === id);
  screen.querySelector("header").replaceChildren(backButton(),
    el("div", { class: "head-text" },
      el("h1", {}, id === "new" ? t("chat.new") : known?.title || talk.title || "DevFlow"),
      reach() === "yes" && known?.project ? el("p", { class: "reach plain" }, known.project) : reachLine()));
  drawDock(id);
  drawMessages(id);
}

function drawMessages(id) {
  if ($("screen").dataset.name !== "talk" || $("screen").dataset.id !== id) return;
  const talk = talkOf(id);
  const body = $("screen").querySelector(".body");
  const approvals = (news?.approvals || []).filter((a) => a.conversation_id === id);
  if (same([id, talk.messages, talk.sent, talk.loading, talk.problem, approvals, [...answers], [...unfolded], [...images.keys()], italian, news?.projects, news?.permissions]) && body.childElementCount) return;
  const atEnd = body.scrollHeight - body.scrollTop - body.clientHeight < 80;
  const first = !body.dataset.filled;
  body.replaceChildren(...[
    id === "new" ? newTalk(talk) : null,
    talk.messages?.length >= 20 ? el("p", { class: "fine centre" }, t("chat.older")) : null,
    (talk.messages || []).map(messageView),
    talk.messages && !talk.messages.length && !talk.sent.length ? muted(t("chat.empty")) : null,
    talk.loading && !talk.messages ? loading(t("common.loading")) : null,
    talk.problem ? remark("bad", "warn", talk.problem, el("div", { class: "actions" }, button(t("common.retry"), () => load(id), { kind: "small", symbol: "refresh" }))) : null,
    talk.sent.map((s) => sentView(id, s)),
    approvals.map((a) => approvalCard(a)),
  ].flat().filter(Boolean));
  if (atEnd || first) body.scrollTop = body.scrollHeight;
  if (talk.messages) body.dataset.filled = "yes";
}

function newTalk(talk) {
  if (talk.sent.length) return null;
  const projects = news?.projects || [];
  return el("div", { class: "welcome" },
    el("h2", {}, t("chat.start")), muted(t("chat.start_text")),
    projects.length ? el("label", { class: "field" }, t("chat.project"),
      select("project", [["", t("chat.no_project")], ...projects.map((p) => [p.id, p.name])], talk.project, (value) => { talk.project = value; })) : null);
}

function select(id, choices, value, onchoice) {
  const node = el("select", { id, onchange: () => onchoice(node.value) }, choices.map(([key, text]) => el("option", { value: key }, text)));
  node.value = choices.some(([key]) => key === value) ? value : "";
  return node;
}

const CHIPS = { completed: "good", failed: "bad", cancelled: "warn", awaiting_approval: "warn", queued: "warn" };

function messageView(m) {
  const own = m.role === "user";
  const chip = m.state && (m.role === "assistant" || m.state === "queued") && has(`enum.task.${m.state}`);
  return el("article", { class: `msg ${own ? "user" : m.role === "system" ? "system" : "assistant"}` },
    el("div", { class: "meta" }, own ? null : el("strong", {}, m.role === "system" ? t("chat.note") : "DevFlow"),
      when(m.at), chip ? el("span", { class: `chip ${CHIPS[m.state] || ""}` }, label("task", m.state)) : null,
      m.role === "assistant" && m.task_id ? button(t("work.details"), () => openWork(m.task_id), { kind: "link details" }) : null),
    el("div", { class: "bubble md" }, renderMarkdown(own ? m.text : pcText(m.text)),
      m.images?.length ? el("div", { class: "thumbs" }, m.images.map(thumb)) : null));
}

// --- what was sent from here ------------------------------------------------------------------

function send(id, text, talk) {
  const own = { text, state: "sending", delivery: talk.delivery };
  talk.sent.push(own);
  own.fields = {
    text, conversation_id: id === "new" ? null : id, project_id: (id === "new" && talk.project) || null,
    delivery: talk.delivery, model: talk.model || null, permission_mode: talk.mode || null,
    effort: talk.effort || null, limit_windows: Number(talk.windows) || null,
  };
  transmit(id, own, talk);
}

function transmit(id, own, talk) {
  own.state = "sending";
  drawMessages(id);
  $("screen").querySelector(".body.messages")?.scrollTo(0, 1e9);
  ask("send", own.fields, (answer) => {
    own.state = answer.ok ? answer.data.delivery : answer.code === "unreachable" ? "unanswered" : "failed";
    own.problem = answer.ok ? "" : why(answer);
    // Without an answer the text goes back to the box. If the answer comes late, it leaves it again.
    if (own.state === "unanswered" && !talk.draft) write(id, own.text);
    else if (answer.ok && talk.draft === own.text) write(id, "");
    if (answer.ok && id === "new") {
      // The conversation exists now: go on in it.
      const real = answer.data.conversation_id;
      talks.delete("new");
      talks.set(real, Object.assign(talkOf(real), { sent: [own], model: talk.model, effort: talk.effort, windows: talk.windows, mode: talk.mode }));
      if (stack.at(-1).name === "talk" && stack.at(-1).id === "new") openTalk(real);
    } else {
      drawMessages(id);
    }
  });
}

/** Puts a text in the box of a conversation. */
function write(id, text) {
  talkOf(id).draft = text;
  if (stack.at(-1).id !== id || !$("prompt")) return;
  $("prompt").value = text;
  $("prompt").dispatchEvent(new Event("input"));
}

function sentView(id, own) {
  const talk = talkOf(id);
  const edit = () => {
    talk.sent = talk.sent.filter((s) => s !== own);
    write(id, own.text);
    drawMessages(id);
    $("prompt").focus();
  };
  return el("article", { class: `msg user ${own.state}` },
    el("div", { class: "bubble md" }, renderMarkdown(own.text)),
    own.state === "unanswered" ? remark("warn", "warn", t("sent.unanswered")) : own.state === "failed" ? remark("bad", "warn", el("strong", {}, t("sent.failed")), " ", own.problem, el("div", { class: "actions" },
      button(t("common.retry"), () => transmit(id, own, talk), { kind: "small", symbol: "refresh" }),
      button(t("sent.edit"), edit, { kind: "small", symbol: "edit" })))
      : el("div", { class: "meta", role: "status" }, own.state === "sending" ? el("span", { class: "spinner" }) : icon("check", "tiny"), t(`sent.${own.state}`)));
}

// --- above and in the composer ------------------------------------------------------------------

function drawDock(id) {
  const talk = talkOf(id);
  const dock = $("dock");
  const running = (news?.running || []).find((r) => r.conversation_id === id);
  if (talk.stopping && talk.stopping !== running?.task_id) talk.stopping = "";
  const busy = Boolean(running || (news?.conversations || []).find((c) => c.id === id)?.busy);
  const may = news?.permissions?.submit !== false;
  const line = running ? el("div", { class: "activity" },
    el("span", { class: running.state === "awaiting_approval" ? "pulse still" : "pulse" }),
    el("span", { class: "row-text" }, talk.stopping ? t("chat.stopping") : activity(running)),
    iconButton("eye", t("home.running_steps"), () => openWork(running.task_id)),
    may && !talk.stopping ? button(t("chat.stop"), () => stop(running, talk), { kind: "danger small", symbol: "stop" }) : null) : null;
  const queued = talk.queued ? el("p", { class: "fine queued" }, icon("clock", "tiny"), t(`chat.queued.${talk.queued === 1 ? "one" : "other"}`, { n: talk.queued })) : null;
  if (!may) return dock.replaceChildren(...[line, queued, muted(t("chat.no_submit"))].filter(Boolean));

  if (!$("composer")) {
    const prompt = el("textarea", {
      id: "prompt", rows: 1, value: talk.draft, enterkeyhint: "enter", "aria-label": t("write.placeholder"),
      oninput: () => { talk.draft = prompt.value; fit(); },
    });
    const fit = () => {
      prompt.style.height = "auto";
      prompt.style.height = `${prompt.scrollHeight}px`;
      $("send").disabled = !prompt.value.trim();
    };
    const go = el("button", { type: "button", id: "send", class: "primary", onclick: () => {
      const text = prompt.value.trim();
      if (!text) return;
      prompt.value = talk.draft = "";
      fit();
      send(stack.at(-1).id, text, talk);
    } }, icon("send"));
    dock.replaceChildren(el("div", { id: "above" }), el("div", { id: "composer" }, el("div", { id: "delivery" }), prompt, el("div", { id: "choices" }), go));
    fit();
  }
  $("above").replaceChildren(...[line, queued].filter(Boolean));
  $("prompt").placeholder = t((news?.questions || []).some((q) => q.conversation_id === id) ? "write.placeholder_answer" : "write.placeholder");
  $("send").setAttribute("aria-label", t("write.send"));
  $("delivery").replaceChildren(...(busy ? [
    segments("delivery-choice", t("write.when"), [["queue", t("write.queue"), "clock"], ["live", t("write.live"), "send"]], talk.delivery, (value) => {
      talk.delivery = value;
      $("delivery-text").textContent = t(`write.${value}_text`);
    }),
    el("small", { id: "delivery-text" }, t(`write.${talk.delivery}_text`)),
  ] : []));
  const models = (news?.models || []).map((m) => [m, m[0].toUpperCase() + m.slice(1)]);
  const modes = ["auto", "acceptEdits"].map((m) => [m, t(`write.mode_${m}`)]);
  if ($("choices").contains(document.activeElement)) return; // a list is open
  $("choices").replaceChildren(
    choice("model", t("write.model"), models, talk.model, (value) => { talk.model = value; }, news?.chosen?.model),
    choice("effort", t("write.effort"), (news?.efforts || []).map((e) => [e, t(`write.effort_${e}`)]), talk.effort, (value) => { talk.effort = value; }, news?.chosen?.effort),
    choice("windows", t("write.limit"), [["1", t("write.limit_stop")], ...[2, 3, 5, 8].map((n) => [String(n), t("write.limit_go", { n })])], talk.windows, (value) => { talk.windows = value; }),
    choice("mode", t("write.mode"), modes, talk.mode, (value) => { talk.mode = value; }));
}

/** A list that shows its name until something else than "as on the PC" is chosen. */
function choice(id, title, choices, value, onchoice, usual = "") {
  const usually = choices.find(([key]) => key === usual)?.[1];
  const all = [["", usually ? `${t("write.as_pc")} (${usually})` : t("write.as_pc")], ...choices];
  const shown = el("span", {}, "");
  const tell = (key) => { shown.textContent = key ? all.find(([k]) => k === key)?.[1] || title : title; };
  const list = select(id, all, value, (key) => { onchoice(key); tell(key); list.blur(); });
  list.setAttribute("aria-label", title);
  tell(list.value);
  return el("label", { class: "choice" }, shown, list);
}

async function stop(running, talk) {
  if (!await confirm(t("chat.stop_title"), t("chat.stop_text"), t("chat.stop"), "danger solid")) return;
  talk.stopping = running.task_id;
  draw();
  ask("cancel", { task_id: running.task_id }, (answer) => {
    if (answer.ok) return;
    talk.stopping = "";
    toast(why(answer));
    draw();
  });
}

// --- the details of a piece of work, live ---------------------------------------------------

const STEPS_KEPT = 200;
const STEP_ICONS = { say: "thread", helper: "helper", shots: "image", tool: "bolt" };
const BAD_STEPS = ["runtime.error", "runtime.permission_denied", "task.interrupted"];
const HAND_STEPS = ["approval.requested", "limit.waiting"];

/** How long since `from`, short: "4 min". */
function spent(from, to = null) {
  const minutes = Math.max(0, Math.floor(((to ? Date.parse(to) : Date.now()) - Date.parse(from)) / 60000));
  return minutes < 1 ? "< 1 min" : minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}
setInterval(() => { for (const node of document.querySelectorAll("[data-since]")) node.textContent = spent(node.dataset.since); }, 15000);

function openWork(id) {
  if (!id) return;
  if (stack.at(-1).name === "work") stack.pop();
  open({ name: "work", id });
  follow(id);
}

function addSteps(work, told) {
  const last = work.steps.at(-1)?.id || 0;
  work.steps = [...work.steps, ...told.steps.filter((s) => s.id > last)].slice(-STEPS_KEPT);
  work.task = told.task;
  work.last = told.last;
}

/** Opens the details: the PC sends the next steps by itself until they are closed. */
function follow(id) {
  if (!works.has(id)) works.set(id, { task: null, steps: [], last: 0, live: false, loading: false, problem: "", stopping: false });
  const work = works.get(id);
  work.loading = true;
  drawWork({ id });
  ask("work", { task_id: id, after: work.last }, (answer) => {
    work.loading = false;
    work.problem = answer.ok ? "" : why(answer);
    if (answer.ok) {
      work.live = answer.data.live;
      addSteps(work, answer.data);
    }
    drawWork({ id });
  });
}

function stepText(s) {
  if (s.k === "tool") {
    const own = has(`tool.${s.name}`) ? t(`tool.${s.name}`) : null;
    const [, server, tool] = /^mcp__(.+?)__(.+)$/.exec(s.name) || [];
    return [own || (server ? `${server.replaceAll("_", " ")}: ${tool.replaceAll("_", " ")}` : t("work.tool", { name: s.name })), s.detail];
  }
  if (s.k === "helper") return [`${t("work.helper")}${s.name ? ` ${s.name}` : ""}`, s.detail];
  if (s.k === "shots") return [t("step.shots", { n: s.n }), ""];
  if (s.k === "model.advice") return [t(s.used ? "step.advice_used" : "step.advice_kept", { name: named(s.model, s.effort) }), ""];
  if (!has(`step.${s.k}`)) return null; // a newer DevFlow tells more than this app knows
  const values = { servers: "", message: "", error: "", answer: "" };
  for (const [key, value] of Object.entries(s)) values[key] = Array.isArray(value) ? value.join(", ") : value;
  if (s.until) values.until = new Date(s.until * 1000).toLocaleTimeString(italian ? "it" : "en", { hour: "2-digit", minute: "2-digit" });
  return [t(`step.${s.k}`, values), ""];
}

function stepView(s) {
  if (s.k === "say") return el("li", { class: "step say" }, icon("thread"), el("div", { class: "md" }, renderMarkdown(s.text)), el("time", {}, clock(s.at)));
  const said = stepText(s);
  if (!said) return null;
  const kind = BAD_STEPS.includes(s.k) ? "bad" : HAND_STEPS.includes(s.k) ? "hand" : s.by ? "by" : "";
  return el("li", { class: `step ${kind}` }, icon(kind === "bad" ? "warn" : kind === "hand" ? "shield" : STEP_ICONS[s.k] || "check"),
    el("div", {}, el("strong", {}, said[0]), said[1] ? el("span", {}, said[1]) : null), el("time", {}, clock(s.at)));
}
const clock = (iso) => new Date(iso).toLocaleTimeString(italian ? "it" : "en", { hour: "2-digit", minute: "2-digit" });

function drawWork({ id }) {
  if (stack.at(-1).name !== "work" || stack.at(-1).id !== id) return;
  const screen = $("screen"), work = works.get(id);
  if (!work) return;
  const { task } = work;
  const fresh = screen.dataset.name !== "work" || screen.dataset.id !== id;
  if (fresh) {
    show("work", [], [], null);
    screen.dataset.id = id;
    screen.append(el("div", { id: "work-dock" }));
    screen.querySelector(".body").addEventListener("scroll", () => {
      const body = screen.querySelector(".body");
      work.away = body.scrollHeight - body.scrollTop - body.clientHeight > 120;
      $("to-end")?.toggleAttribute("hidden", !work.away);
    }, { passive: true });
  }
  const approvals = (news?.approvals || []).filter((a) => a.task_id === id);
  if (!fresh && same(["work", id, work.task, work.last, work.live, work.loading, work.problem, work.stopping, reach(), approvals, [...answers], [...images.keys()], italian])) return;
  const body = screen.querySelector(".body");
  const live = work.live && !task?.done && reach() === "yes";
  screen.querySelector("header").replaceChildren(backButton(),
    el("div", { class: "head-text" }, el("h1", {}, task?.title || t("work.title")),
      el("p", { class: `reach ${live ? "yes live" : "plain"}` }, live ? t("work.live") : task?.done ? label("task", task.state) : work.loading ? t("common.loading") : t("work.not_live"))),
    iconButton("refresh", t("home.refresh"), () => follow(id)));
  const open = body.querySelector("details")?.open;
  const steps = work.steps.map(stepView).filter(Boolean);
  if (steps.length && !task?.done) steps.at(-1).classList.add("newest");
  body.replaceChildren(...[
    task ? el("div", { class: "card facts" },
      el("div", { class: "chips" },
        el("span", { class: `chip ${CHIPS[task.state] || ""}` }, label("task", task.state)),
        el("span", { class: "chip plain", "data-since": task.done ? null : task.since }, spent(task.since, task.until)),
        task.actions ? el("span", { class: "chip plain" }, t("work.actions", { n: task.actions })) : null,
        task.model ? el("span", { class: "chip plain" }, named(task.model, task.effort)) : null,
        task.areas.map((a) => el("span", { class: "chip" }, italian ? a.it : a.en))),
      task.asked.length ? el("details", { open }, el("summary", {}, t("work.asked", { n: task.asked.length })), el("ul", {}, task.asked.map((point) => el("li", {}, point)))) : null) : null,
    task && !task.done && !work.live && !work.loading ? remark("warn", "info", t("work.many")) : null,
    task?.images.length ? el("section", {}, el("h2", {}, t("work.images")), el("div", { class: "strip" }, task.images.map(thumb))) : null,
    work.problem ? remark("bad", "warn", work.problem, el("div", { class: "actions" }, button(t("common.retry"), () => follow(id), { kind: "small", symbol: "refresh" }))) : null,
    task ? el("section", {}, el("h2", {}, t("work.steps")),
      work.steps.length >= 60 ? el("p", { class: "fine" }, t("work.earlier")) : null,
      steps.length ? el("ol", { class: "timeline" }, steps) : muted(t("work.none"))) : work.loading ? loading(t("common.loading")) : null,
    approvals.map((a) => approvalCard(a)),
  ].flat().filter(Boolean));
  if (!work.away) body.scrollTop = body.scrollHeight;
  tellScreen(); // the conversation is known only now
  const may = news?.permissions?.submit !== false;
  $("work-dock").replaceChildren(...[
    el("button", { type: "button", id: "to-end", class: "small", hidden: !work.away, onclick: () => { work.away = false; body.scrollTo({ top: body.scrollHeight, behavior: "smooth" }); } }, icon("down"), t("work.to_end")),
    task ? el("div", { class: "pair" },
      button(t("work.open"), () => openTalk(task.conversation_id), { symbol: "thread" }),
      !task.done && may ? work.stopping ? loading(t("chat.stopping")) : button(t("chat.stop"), () => stopWork(id, work), { kind: "danger", symbol: "stop" }) : null) : null,
  ].filter(Boolean));
}

async function stopWork(id, work) {
  if (!await confirm(t("chat.stop_title"), t("chat.stop_text"), t("chat.stop"), "danger solid")) return;
  work.stopping = true;
  drawWork({ id });
  ask("cancel", { task_id: id }, (answer) => {
    work.stopping = false;
    if (!answer.ok) toast(why(answer));
    follow(id);
  });
}

function segments(name, title, choices, value, onchoice) {
  return el("div", { class: "segments", role: "radiogroup", "aria-label": title }, choices.map(([key, text, symbol]) =>
    el("label", {}, el("input", { type: "radio", name, checked: key === value, onchange: () => onchoice(key) }), symbol && icon(symbol), text)));
}

// --- images ---------------------------------------------------------------------------------------

function keepImage(id, data) {
  images.set(id, `data:${/^image\/(png|jpeg|webp|gif)$/.test(data.media_type) ? data.media_type : "image/jpeg"};base64,${data.data}`);
  if (images.size > IMAGES_KEPT) images.delete(images.keys().next().value);
}

/** An image costs messages of the day, so it is fetched when it is wanted. */
function thumb(id) {
  const known = images.get(id);
  return el("button", { type: "button", class: "thumb", "data-image": id, "aria-label": t("image.show"), onclick: () => openViewer(id) },
    known ? el("img", { src: known, alt: "" }) : [icon("image"), el("span", {}, t("image.show"))]);
}

function openViewer(id) {
  const talk = talkOf(stack.at(-1).id);
  const all = [...new Set(talk.messages.flatMap((m) => m.images || []))];
  const count = el("span", {}, "");
  const track = el("div", { class: "track" }, all.map((image) => el("div", { class: "slide", "data-slide": image })));
  let current = -1;
  const settle = () => {
    const at = Math.round(track.scrollLeft / track.clientWidth) || 0;
    if (at === current) return;
    if (current >= 0) fillSlide(track.children[current], all[current]); // back to its full size
    current = at;
    count.textContent = t("image.of", { n: at + 1, all: all.length });
    fillSlide(track.children[at], all[at]);
  };
  track.addEventListener("scroll", settle, { passive: true });
  $("viewer").replaceChildren(el("header", {}, count, el("span", { class: "spacer" }), iconButton("close", t("common.close"), closeViewer)), track);
  $("viewer").hidden = false;
  track.scrollLeft = all.indexOf(id) * track.clientWidth;
  settle();
  tellScreen();
}

function closeViewer() {
  $("viewer").hidden = true;
  $("viewer").replaceChildren();
  draw();
}

function fillSlide(slide, id) {
  if (images.has(id)) return slide.replaceChildren(zoomable(el("img", { src: images.get(id), alt: "", draggable: "false" })));
  slide.replaceChildren(loading(t("common.loading")));
  ask("image", { image_id: id }, (answer) => {
    if (answer.ok) keepImage(id, answer.data);
    if (!slide.isConnected) return;
    if (answer.ok) fillSlide(slide, id);
    else if (answer.code === "invalid") slide.replaceChildren(el("p", {}, t("image.too_large")));
    else slide.replaceChildren(el("p", {}, `${t("image.failed")} ${why(answer)}`), button(t("common.retry"), () => fillSlide(slide, id), { symbol: "refresh" }));
  });
}

/** Two fingers or a double tap make an image larger; while it is, one finger moves it. */
function zoomable(img) {
  const fingers = new Map();
  let scale = 1, x = 0, y = 0, lastTap = 0, moved = false;
  const place = () => {
    const [w, h] = [img.clientWidth * (scale - 1) / 2, img.clientHeight * (scale - 1) / 2];
    x = Math.max(-w, Math.min(w, x));
    y = Math.max(-h, Math.min(h, y));
    img.style.transform = `translate(${x}px, ${y}px) scale(${scale})`;
    img.classList.toggle("large", scale > 1); // then the page no longer swipes to the next image
  };
  const spread = () => { const [a, b] = [...fingers.values()]; return Math.hypot(a.x - b.x, a.y - b.y); };
  img.addEventListener("pointerdown", (e) => {
    fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    img.setPointerCapture(e.pointerId);
    moved = fingers.size > 1;
  });
  img.addEventListener("pointermove", (e) => {
    const finger = fingers.get(e.pointerId);
    if (!finger) return;
    const [dx, dy, before] = [e.clientX - finger.x, e.clientY - finger.y, fingers.size === 2 ? spread() : 0];
    if (Math.abs(dx) + Math.abs(dy) > 3) moved = true;
    fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (fingers.size === 2) scale = Math.max(1, Math.min(6, scale * spread() / before));
    else if (scale > 1) { x += dx; y += dy; } else return;
    place();
  });
  const lift = (e) => { fingers.delete(e.pointerId); };
  img.addEventListener("pointercancel", lift);
  img.addEventListener("pointerup", (e) => {
    lift(e);
    if (moved) return;
    if (e.timeStamp - lastTap < 300) {
      scale = scale > 1 ? 1 : 3;
      x = (img.getBoundingClientRect().left + img.clientWidth / 2 - e.clientX) * 2;
      y = (img.getBoundingClientRect().top + img.clientHeight / 2 - e.clientY) * 2;
      place();
    }
    lastTap = e.timeStamp;
  });
  return img;
}

// --- settings ----------------------------------------------------------------------------------------

function drawSettings() {
  const { settings } = phone;
  const change = (part) => post("settings", { settings: part });
  const part = (title, ...children) => el("section", {}, el("h2", {}, title), ...children);
  const choice = (name, title, choices) => el("div", { class: "setting" }, el("span", {}, title),
    segments(name, title, choices, settings[name], (value) => change({ [name]: value })));
  show("settings", [backButton(), el("div", { class: "head-text" }, el("h1", {}, t("settings.title")))], [
    phone.paired ? part(t("settings.notify"), healthRow("notifications"),
      el("div", { class: "card settings" }, Object.keys(settings.notify).map((kind) => el("label", { class: "setting" }, t(`settings.notify.${kind}`),
        el("input", { type: "checkbox", class: "switch", role: "switch", checked: settings.notify[kind],
          onchange: (e) => change({ notify: { ...phone.settings.notify, [kind]: e.target.checked } }) }))),
      phone.notifications ? button(t("settings.sounds"), () => post("fix", { what: "sounds" }), { kind: "quiet wide" }) : null)) : null,
    phone.paired ? part(t("settings.background"), healthRow("battery"), phone.samsung ? el("p", { class: "fine" }, t("health.samsung")) : null) : null,
    part(t("settings.look"), el("div", { class: "card settings" },
      choice("theme", t("settings.theme"), [["system", t("settings.system")], ["light", t("settings.light")], ["dark", t("settings.dark")]]),
      choice("language", t("settings.language"), [["system", t("settings.system")], ["it", "Italiano"], ["en", "English"]]))),
    phone.paired ? part(t("settings.pc"), el("div", { class: "card" },
      el("div", { class: "card-head" }, icon("monitor"), el("h3", {}, phone.host), news?.version ? el("small", {}, t("settings.pc_version", { version: news.version })) : null),
      reachLine(), el("p", { class: "fine" }, t("settings.relay", { relay: phone.relay })),
      unpairing ? loading(t("settings.unpairing")) : button(t("settings.unpair"), unpair, { kind: "danger" }))) : null,
    el("p", { class: "fine centre" }, t("settings.version", { version: phone.version })),
  ]);
}

async function unpair() {
  if (!await confirm(t("settings.unpair_title", { host: phone.host }), t("settings.unpair_text"), t("settings.unpair"), "danger solid")) return;
  unpairing = true;
  draw();
  post("unpair");
}

post("ready");
