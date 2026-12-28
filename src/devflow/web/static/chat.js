// The conversation: messages, live activity, approvals in place and the composer.
"use strict";

const RUNNING = ["received", "interpreting", "researching", "planning", "executing", "validating"];
const FINISHED = ["completed", "failed", "cancelled"];

// --- conversations -------------------------------------------------------------------

async function loadConversations() {
  const query = state.project ? `?project=${encodeURIComponent(state.project)}` : "";
  const items = await api(`/api/conversations${query}`);
  state.conversations = items;
  renderConversations();
}

function renderConversations() {
  const items = state.conversations || [];
  const now = new Date();
  const ageOf = (iso) => {
    const days = (now - new Date(iso)) / 86400000;
    if (new Date(iso).toDateString() === now.toDateString()) return "today";
    return days < 7 ? "week" : "older";
  };
  const nodes = [];
  let group = null;
  for (const c of items) {
    const age = ageOf(c.updated_at || c.created_at);
    if (age !== group) { nodes.push(el("h3", { class: "age" }, t(`nav.${age}`))); group = age; }
    nodes.push(el("button", {
      type: "button", class: c.id === state.conversation?.id ? "active" : "", title: c.title,
      "aria-current": c.id === state.conversation?.id ? "true" : null, onclick: () => openConversation(c.id).catch(report),
    }, c.title));
  }
  $("conversations").replaceChildren(...(nodes.length ? nodes : [el("p", { class: "muted" }, t("nav.no_conversations"))]));
}

async function openConversation(id, thread = null) {
  const data = await api(`/api/conversations/${id}`);
  const other = state.conversation?.id !== data.conversation.id;
  state.conversation = data.conversation;
  state.thread = thread;
  loadMcpChoices().catch(report);
  state.queued = data.queued_task_ids || [];
  if (other) state.drawn = null;
  updateMode();
  setActivity(data.active_task, data.active_task_interrupted, data.active_task_awaiting_input, data.active_task_limit);
  renderMessages(data.messages);
  show("chat");
  loadConversations().catch(report);
  closeStream();
  if (data.active_task) await replayActivity(data.active_task.id, data.last_event_id);
  if (state.conversation?.id !== data.conversation.id) return;
  connectStream(data.last_event_id);
  history.replaceState(null, "", `#${id}`);
}

function newConversation() {
  state.conversation = null;
  state.mode = null;
  state.windows = null;
  state.thread = null;
  state.queued = [];
  state.guided = null;
  loadMcpChoices().catch(report);
  closeStream();
  setConnection("");
  setActivity(null);
  $("queue-bar").hidden = true;
  renderMessages([]);
  show("chat");
  renderConversations();
  history.replaceState(null, "", location.pathname);
  $("prompt").focus();
}

// Search over finished tasks (title, request, result summary) and messages (CHAT-009).
async function runSearch(event) {
  event.preventDefault();
  const q = $("search").value.trim();
  const box = $("search-results");
  if (!q) { box.hidden = true; box.replaceChildren(); return; }
  const params = new URLSearchParams({ q });
  if (state.project) params.set("project", state.project);
  const [tasks, messages] = await Promise.all([
    api(`/api/search/tasks?${params}`), api(`/api/search?${params}`),
  ]);
  const hit = (kind, text, title, onclick) => el("button", { type: "button", title, onclick },
    el("span", { class: "kind" }, kind), el("span", { class: "hit" }, text));
  const items = [
    ...tasks.filter((k) => k.conversation_id).map((k) => hit(`${t("search.task")}, ${label("task", k.state)}`, k.title,
      k.summary || "", () => openConversation(k.conversation_id, k.task_id).catch(report))),
    ...messages.map((m) => hit(m.role === "user" ? t("search.yours") : t("search.reply"), m.content.slice(0, 120),
      m.content.slice(0, 500), () => openConversation(m.conversation_id, m.task_id || null).catch(report))),
  ];
  box.replaceChildren(el("h2", { class: "side-label" }, t("nav.search_results")),
    ...(items.length ? items : [el("p", { class: "muted" }, t("search.nothing"))]));
  box.hidden = false;
}

// --- messages ------------------------------------------------------------------------

function renderMessages(messages) {
  const box = $("messages");
  state.lastMessages = messages;
  if (!messages.length) {
    state.drawn = null;
    box.classList.add("start");
    box.replaceChildren(needsWelcome() ? renderWelcome() : renderStart());
    box.scrollTop = 0;
    return;
  }
  box.classList.remove("start");
  const tasks = new Set(messages.filter((m) => m.task_id).map((m) => m.task_id));
  if (state.thread && !tasks.has(state.thread)) state.thread = null;
  const shown = state.thread ? messages.filter((m) => m.task_id === state.thread) : messages;
  // Messages that did not change keep their nodes, so an open diff stays open and the
  // page does not jump while a task reports.
  const before = state.drawn || new Map();
  const first = !state.drawn;
  const drawn = new Map();
  const last = new Map(messages.map((m) => [m.task_id, m.id])); // of each task
  const nodes = shown.map((m) => {
    const context = {
      queuedAt: state.queued.indexOf(m.task_id), thread: tasks.size > 1 && !state.thread, last: last.get(m.task_id) === m.id,
      active: state.activeTask?.id === m.task_id && m.task_id ? state.activeTask.state : "",
      intake: state.intake[m.task_id] || null, lang: Prefs.language(), areas: state.areas.length,
      asking: state.asking === m.task_id && m.rating === -1,
    };
    const signature = JSON.stringify([m, context]);
    const old = before.get(m.id);
    const node = old?.signature === signature ? old.node : messageNode(m, context);
    drawn.set(m.id, { signature, node });
    return node;
  });
  state.drawn = drawn;
  if (state.thread) {
    nodes.unshift(el("div", { class: "thread-bar" }, icon("thread"),
      el("span", {}, t("thread.only", { task: state.thread })),
      button(t("thread.all"), () => showThread(null))));
  }
  const same = nodes.length === box.children.length && nodes.every((n, i) => n === box.children[i]);
  if (!same) box.replaceChildren(...nodes);
  if (state.thread) box.scrollTop = 0;
  else if (first || (state.atEnd && !same)) toEnd();
}

function toEnd() {
  const box = $("messages");
  state.atEnd = true;
  box.scrollTop = box.scrollHeight;
}

// Someone reading the last message keeps seeing it when the panels below grow.
function followEnd() {
  const box = $("messages");
  box.addEventListener("scroll", () => { state.atEnd = box.scrollHeight - box.scrollTop - box.clientHeight < 80; }, { passive: true });
  new ResizeObserver(() => { if (state.atEnd && state.drawn && !state.thread) box.scrollTop = box.scrollHeight; }).observe(box);
}

function messageNode(m, context) {
  const meta = m.metadata || {};
  const mine = m.role === "user";
  const queued = mine && context.queuedAt >= 0;
  const failed = ["failed", "cancelled"].includes(meta.task_state);
  const head = el("div", { class: "meta" },
    el("strong", {}, mine ? t("msg.you") : m.role === "assistant" ? "DevFlow" : t("msg.system")),
    el("time", { datetime: m.created_at, title: m.created_at }, when(m.created_at)),
    queued ? chip(t("msg.queued", { n: context.queuedAt + 1 }), "warn", "clock") : null,
    meta.live === "sent" ? chip(t("msg.live_sent"), "accent", "send") : meta.live === "read" ? chip(t("msg.live_read"), "good", "check") : null,
    meta.task_state && (failed || m.role !== "system")
      ? chip(capital(label("task", meta.task_state)), failed ? "bad" : meta.task_state === "completed" ? "good" : "") : null,
    meta.awaiting_input ? chip(meta.review ? t("msg.plan") : t("msg.question"), "accent") : null,
    meta.answer ? chip(t("msg.answer")) : null);

  const facts = [];
  if (meta.effective_models?.length) facts.push(t("msg.model", { name: meta.effective_models.join(", ") }));
  if (meta.requested_effort) facts.push(t("msg.effort", { level: label("effort", meta.requested_effort) }));
  // Said only when something was checked: a run that merely ended has passed no check.
  if (["failed", "unverified"].includes(meta.validation)) facts.push(label("validation", meta.validation));
  else if (meta.checks) facts.push(label("validation", meta.checks));
  if (typeof meta.workflow === "string") facts.push(t("msg.workflow", { name: meta.workflow }));
  else if (meta.workflow?.id) facts.push(t("msg.workflow", { name: `${meta.workflow.id} v${meta.workflow.version}` }));

  const areas = mine && !meta.live ? (context.intake?.areas || meta.areas || []) : [];
  const content = mine ? m.content : serverMessage(m.content);
  const text = el("div", { class: "content md" }, window.renderMarkdown ? window.renderMarkdown(content) : content);
  if (!mine) linkDocuments(text, m.conversation_id);
  const shots = m.images || [];
  const asked = mine && !meta.live ? (context.intake?.asked || meta.asked || []) : [];
  const node = el("article", { class: `msg ${m.role}${meta.awaiting_input ? " question" : ""}${queued ? " queued" : ""}` },
    head, el("div", { class: "bubble" }, text, m.attachments?.length ? renderAttachments(m.attachments) : null),
    m.made?.length ? renderMade(m.made) : null,
    m.documents?.length ? documentChips(m.conversation_id, m.documents) : null,
    shots.length ? el("div", { class: "shots-box" }, el("p", { class: "fine" }, tn("msg.shots", shots.length)), el("div", { class: "shots" }, pictureStrip(shots))) : null,
    areas.length && !meta.answer ? el("div", { class: "chips" }, areas.map((a) => chip(areaTitle(a), "area"))) : null,
    asked.length ? el("details", { class: "asked" }, el("summary", {}, tn("msg.asked", asked.length)), el("ol", {}, asked.map((a) => el("li", {}, a)))) : null,
    (meta.warnings || []).map((w) => el("div", { class: "remark warn" }, icon("warn"), el("span", {}, serverText(w)))),
    meta.folder ? el("div", { class: "remark" }, icon("folder"), el("span", { title: meta.folder }, t("msg.folder")),
      button(t("projects.open_folder"), () => post("/api/folders/open", { conversation_id: m.conversation_id }), { kind: "quiet" })) : null);

  const changes = el("div", { class: "changes" });
  const actions = [];
  if (queued) actions.push(button(t("msg.remove"), () => removeQueued(m.task_id), { icon: "close" }));
  if (meta.review && context.last && context.active) {
    actions.push(button(t("msg.go_ahead"), () => sendRequest("ok", { answerTo: m.task_id }), { kind: "primary", icon: "play" }),
      button(t("msg.change_plan"), () => $("prompt").focus()));
  }
  if (meta.approvals?.length && m.role !== "user" && context.active) {
    actions.push(button(t("msg.review_approvals"), () => show("approvals"), { icon: "shield" }));
  }
  if (meta.external_url) actions.push(link(t("msg.cloud"), meta.external_url, { class: "button small" }));
  if (meta.status === "dispatched" && context.active) {
    actions.push(button(t("msg.check_result"), () => collectResult(m.task_id), { icon: "refresh" }));
  }
  if (m.role === "assistant" && m.task_id && FINISHED.includes(meta.task_state)) {
    actions.push(button(t("changes.show"), () => showChanges(m.task_id, changes), { icon: "file", kind: "quiet" }));
  }
  if (m.role === "assistant") actions.push(button(t("common.copy"), () => copyText(m.content), { icon: "copy", kind: "quiet" }));
  if (m.rating !== undefined) actions.push(thumb(m, 1), thumb(m, -1));
  if (mine && m.task_id && context.thread && !meta.live) {
    actions.push(button(t("thread.show"), () => showThread(m.task_id), { icon: "thread", kind: "quiet", title: t("thread.title") }));
  }
  if (actions.length || facts.length) {
    node.append(el("div", { class: "actions" }, actions, facts.length ? el("span", { class: "facts-line" }, facts.join("  ·  ")) : null));
  }
  if (context.asking) node.append(askWhatWasWrong(m));
  if (m.saved?.length) node.append(el("p", { class: "learned" }, icon("book"), el("span", {}, t("msg.saved", { names: m.saved.join(", ") })),
    button(t("msg.see_library"), () => { repertoire.tab = "library"; show("repertoire"); }, { kind: "quiet" })));
  node.append(...(m.learned || []).map(learnedLine), changes);
  return node;
}

// --- what the user thinks of an answer, and what DevFlow learns from it -----------------

// A second click on the same thumb takes the opinion back.
function thumb(m, value) {
  const on = m.rating === value;
  return button("", async () => {
    await post(`/api/tasks/${m.task_id}/rating`, { rating: on ? 0 : value });
    m.rating = on ? 0 : value;
    state.asking = m.rating === -1 ? m.task_id : null;
    renderMessages(state.lastMessages || []);
    if (state.asking) document.querySelector(".what-was-wrong input")?.focus();
    else if (m.rating) toast(t("msg.rated_good"));
  }, { icon: value > 0 ? "up" : "down", kind: "quiet rate", title: t(value > 0 ? "msg.good" : "msg.bad"),
    attrs: { "aria-label": t(value > 0 ? "msg.good" : "msg.bad"), "aria-pressed": String(on) } });
}

function askWhatWasWrong(m) {
  const input = el("input", { type: "text", maxlength: 2000, placeholder: t("msg.what_was_wrong"), "aria-label": t("msg.what_was_wrong") });
  const close = () => { state.asking = null; renderMessages(state.lastMessages || []); };
  const tell = button(t("msg.tell"), async () => {
    const text = input.value.trim();
    if (!text) return close();
    const { learned } = await post(`/api/tasks/${m.task_id}/rating`, { rating: -1, text });
    close();
    if (learned.length) refreshConversation();
    else toast(t("msg.noted"));
  }, { kind: "primary" });
  return el("form", { class: "what-was-wrong", onsubmit: (e) => { e.preventDefault(); tell.click(); } },
    input, tell, button(t("msg.skip"), close, { kind: "quiet" }));
}

const learnedLine = (lesson) => el("p", { class: "learned" }, icon("bulb"),
  el("span", { title: t("msg.your_words", { text: lesson.quote }) }, t("msg.learned", { text: lesson.statement })),
  button(t("msg.undo"), async () => {
    await post(`/api/experience/${lesson.id}/invalidate`, { reason: "taken back in the conversation" });
    toast(t("msg.forgotten"));
    refreshConversation();
  }, { kind: "quiet" }));

function showThread(taskId) {
  state.thread = taskId;
  renderMessages(state.lastMessages || []);
}

// What a task made, ready to look at and to play.
function renderMade(files) {
  const pictures = files.filter((f) => f.kind === "picture").map((f) => ({ url: f.url, name: f.name }));
  const show = (f) => f.kind === "video" ? el("video", { src: f.url, controls: true, preload: "metadata", playsinline: true })
    : f.kind === "sound" ? el("audio", { src: f.url, controls: true, preload: "metadata" })
      : el("button", { type: "button", class: "made-picture", "aria-label": f.name, onclick: () => openViewer(pictures, pictures.findIndex((p) => p.url === f.url)) },
        el("img", { src: f.url, alt: "", loading: "lazy" }));
  return el("div", { class: "made" }, files.map((f) => el("figure", { class: f.kind }, show(f),
    el("figcaption", {}, el("span", { class: "made-name", title: f.name }, f.name), el("span", {}, humanSize(f.size_bytes)),
      el("a", { href: f.url, download: f.name.split("/").pop() }, t("made.save"))))));
}

function renderAttachments(items) {
  const pictures = items.filter((a) => a.image && !a.removed_at).map((a) => ({ url: a.url, name: a.filename }));
  return el("div", { class: "attachments" }, items.map((a) => a.removed_at
    ? chip(t("attach.removed", { name: a.filename, day: day(a.removed_at) }), "muted", "file")
    : a.image
      ? el("button", { type: "button", class: "thumb-btn", title: a.filename, onclick: () => openViewer(pictures, pictures.findIndex((p) => p.url === a.url)) },
        el("img", { class: "thumb", src: a.url, alt: a.filename }))
      : el("a", { class: "chip", href: a.url, download: a.filename }, icon("file"), `${a.filename} (${humanSize(a.size_bytes)})`)));
}

// The files a task changed and a revert that refuses to
// overwrite files edited again after the task.
async function showChanges(taskId, box) {
  try {
    const c = await api(`/api/tasks/${taskId}/changes`);
    if (!c.files.length) { box.replaceChildren(muted(t("changes.none"))); return; }
    const revert = async () => {
      const ok = await askConfirm({ title: t("changes.revert_title"), danger: true, ok: t("changes.revert"), no: t("changes.keep"),
        text: tn("changes.revert_text", c.files.length) });
      if (!ok) return;
      let r;
      try {
        r = await post(`/api/tasks/${taskId}/revert`);
      } catch (err) {
        if (err.type !== "ChangedSinceError") throw err;
        const sure = await askConfirm({ title: t("changes.overwrite_title"), danger: true, ok: t("changes.overwrite"), no: t("changes.keep"),
          text: `${err.message} ${t("changes.overwrite_text")}` });
        if (!sure) return;
        r = await post(`/api/tasks/${taskId}/revert`, { overwrite: true });
      }
      toast(tn("changes.reverted", r.restored.length));
      await showChanges(taskId, box);
    };
    box.replaceChildren(el("div", { class: "card flat" },
      el("div", { class: "card-head" }, el("strong", {}, tn("changes.files", c.files.length)),
        c.reverted ? chip(t("changes.since_reverted"), "warn") : null, el("span", { class: "spacer" }),
        c.reverted ? null : button(t("changes.revert"), revert, { kind: "danger", icon: "undo" }),
        button(t("common.hide"), () => box.replaceChildren(), { kind: "quiet" })),
      el("ul", { class: "file-list" }, c.files.map((f) => el("li", {},
        el("span", { class: `file-state ${f.status}` }, label("file", f.status)), el("code", {}, f.path)))),
      el("details", {}, el("summary", {}, t("changes.diff")), renderDiff(c.patch),
        c.patch_cut ? muted(t("changes.cut")) : null),
      c.kept?.length ? muted(t("changes.kept", { files: c.kept.join(", ") })) : null,
      c.taken_away ? el("div", { class: "actions" }, muted(t("changes.taken_away")),
        button(t("projects.open_folder"), () => post("/api/folders/open", { undone_task_id: taskId }), { kind: "quiet", icon: "folder" })) : null));
  } catch (err) {
    box.replaceChildren(muted(err.message));
  }
}

// --- live activity -------------------------------------------------------------------

const limitWait = (w) => ({ time: when(new Date(w.until * 1000).toISOString()), n: w.window, of: w.windows });

function activityTitle() {
  const a = state.activity || {};
  if (a.asking) return t("activity.approval");
  if (a.interrupted) return t("activity.interrupted");
  if (a.limit) return t("activity.limit", limitWait(a.limit));
  if (a.awaiting) return t("activity.answer");
  return label("activity", state.activeTask?.state || "executing");
}

function setActivity(task, interrupted = false, awaiting = false, limit = null) {
  if (task?.id !== state.activeTask?.id) {
    // The first events can arrive before the answer to the message does.
    state.log = task ? state.log.filter((e) => e.task_id === task.id) : [];
    state.shots = [];
    state.log.forEach(takeShots);
    renderShots();
    state.writing.clear();
    showWritten([]);
    state.log.forEach(takeDocuments);
    redrawLog();
  }
  state.activeTask = task || null;
  const running = Boolean(task && RUNNING.includes(task.state));
  state.activity = { interrupted, awaiting, limit, asking: state.activity?.asking && running };
  $("activity").hidden = !running;
  $("activity").classList.toggle("waiting", Boolean(interrupted || awaiting || limit));
  // Messages sent while a task runs are queued behind it (CHAT-008).
  $("queue-bar").hidden = Boolean(task) || state.queued.length === 0;
  $("queue-count").textContent = tn("queue.waiting", state.queued.length);
  $("resume-task").hidden = !(running && interrupted);
  $("activity-label").textContent = running ? activityTitle() : "";
  $("activity-task").textContent = running ? task.id : "";
  $("activity-task").title = running ? t("activity.task_id") : "";
  if (!running) { state.log = []; state.shots = []; renderShots(); showWritten([]); redrawLog(); }
  updateSend();
  renderIntake();
  renderChatApprovals().catch(() => {});
}

function renderIntake() {
  const intake = state.activeTask && state.intake[state.activeTask.id];
  const areas = $("activity-areas"), notices = $("activity-notices");
  areas.hidden = !intake?.areas?.length;
  areas.replaceChildren(...(intake?.areas || []).map((a) => chip(areaTitle(a), "area")));
  notices.hidden = !intake?.notices?.length;
  notices.replaceChildren(...(intake?.notices || []).map((n) => el("div", { class: "remark" }, icon("info"), el("span", {}, n))));
}

// Pictures of the running task, as they arrive.
function takeShots(event) {
  const fresh = (event.kind === "runtime.tool_result" && event.payload?.images || []).filter((id) => !state.shots.includes(id));
  state.shots.push(...fresh);
  return fresh.length > 0;
}

function renderShots() {
  const box = $("activity-shots");
  box.hidden = !state.shots.length;
  box.replaceChildren(...pictureStrip(state.shots));
  box.scrollLeft = box.scrollWidth;
}

// The Markdown files the running task has written so far: asked for as soon as a call that
// writes one is done.
function takeDocuments(event) {
  const p = event.payload || {};
  if (event.kind === "runtime.tool_use" && DOC_NAME.test(p.input?.file_path || "")) state.writing.add(p.tool_use_id);
  else if (event.kind === "runtime.tool_result" && state.writing.delete(p.tool_use_id)) askWritten(event.task_id);
}

let writtenTimer = null;
function askWritten(taskId) {
  clearTimeout(writtenTimer);
  writtenTimer = setTimeout(async () => {
    if (state.activeTask?.id !== taskId) return;
    const found = await api(`/api/tasks/${taskId}/documents`).catch(() => null);
    if (found && state.activeTask?.id === taskId) showWritten(found);
  }, 200);
}

function showWritten(documents) {
  const box = $("activity-docs");
  box.hidden = !documents.length;
  box.replaceChildren(...(documents.length ? [documentChips(state.conversation?.id, documents)] : []));
}

function toolLine(p) {
  const input = p.input || {};
  const detail = ["Agent", "Task"].includes(p.name) && input.description ? `${input.subagent_type || ""} · ${input.description}`.replace(/^ · /, "") : input.command || input.file_path || input.pattern || input.url || input.query || input.skill || input.description || "";
  const known = has(`tool.${p.name}`);
  const mcp = /^mcp__(.+?)__(.+)$/.exec(p.name || "");
  const name = known ? t(`tool.${p.name}`) : mcp ? `${mcp[1].replaceAll("_", " ")}: ${mcp[2]}` : p.name;
  const line = detail ? `${name}: ${detail}` : name;
  return p.subagent ? t("event.helper", { text: line }) : line;
}

function describeEvent(event) {
  const p = event.payload || {};
  const bad = (text) => ["err", text];
  const list = (items) => (items || []).join("; ");
  switch (event.kind) {
    case "context.built": return t(p.truncated ? "event.context_cut" : "event.context", { n: count(p.chars) });
    case "task.plan": return t("event.settings", {
      model: p.model || t("common.default"), effort: p.effort ? label("effort", p.effort) : t("common.default"), runtime: label("runtime", p.runtime) });
    case "workspace.copying": return t(p.phase === "before" ? "event.copying" : "event.copying_after", { n: p.limit });
    case "workspace.snapshot": return p.skipped ? bad(t("event.no_copy", { why: serverText(p.skipped) })) : null;
    case "runtime.process": return t("event.starting");
    case "runtime.waiting": return p.servers?.length ? t("event.start_waits", { names: p.servers.join(", ") }) : t("event.start_slow");
    case "task.stopping": return t("task.stopping");
    case "runtime.started": return t("event.started", { model: p.model, version: p.claude_code_version });
    case "runtime.tool_use": return p.name === "StructuredOutput" ? null : ["tool", toolLine(p)];
    case "runtime.text": return ["say", (p.text || "").slice(0, 300)];
    case "runtime.permission_denied": return bad(t("event.denied", { name: p.tool_name }));
    case "runtime.warning": return bad(t("event.warning", { text: serverText(p.message || p.code) }));
    case "runtime.message_read": return t("event.message_read");
    case "runtime.tool_result": return p.images?.length ? tn("event.shots", p.images.length) : null;
    case "task.continues_session": return t("event.continues");
    case "run.finishes_points": return t("event.finishes", { what: list(p.points) });
    case "context.more_room": return t("event.more_room", { more: count(p.more) });
    case "media.made": return t("event.made", { name: p.file });
    case "runtime.error":
      if (/^Autocompact is thrashing/.test(p.message || "")) return null; // context.more_room says what DevFlow does
      return bad(t("event.error", { text: p.message || p.error }));
    case "runtime.api_retry": return t("event.retry", { n: p.attempt });
    case "runtime.dispatched": return t("event.dispatched", { where: p.url || p.external_session_id });
    case "result.collected": return t("event.collected", { branch: p.branch, n: p.commit_count });
    case "session.detached": return bad(p.note);
    case "task.intake": return p.areas?.length ? t("event.intake", { areas: p.areas.map(areaTitle).join(", ") }) : null;
    case "model.advice": return t(p.used ? "event.advice_used" : "event.advice_kept", { name: modelName(p.model, p.effort) });
    case "skills.search": return t("event.skills_search", { what: (p.queries || []).join(", ") });
    case "skills.found": return p.proposed?.length ? t("event.skills_proposed", { n: p.found, names: p.proposed.join(", ") })
      : t("event.skills_none", { n: p.found || 0 });
    case "skills.used": return t("event.skills_used", { names: (p.names || []).join(", ") });
    case "skill.installed": return t("event.skill_installed", { name: p.name, source: p.source });
    case "task.queued": return t("event.queued", { n: p.position });
    case "task.waiting": return p.reason === "after" ? t("event.wait_after", { task: p.task, state: label("task", p.state) })
      : p.reason === "work_tree" ? t("event.wait_folder", { task: p.holder })
        : t("event.wait_slot", { n: p.running, limit: p.limit });
    case "task.slot_taken": return t("event.slot");
    case "session.tools": return t("event.tools", { list: Object.entries(p.tools || {}).map(([n, c]) => `${n} x${c}`).join(", ") });
    case "task.brief": return p.blocking_questions?.length
      ? `${t("event.brief", { text: p.summary })} (${tn("event.questions", p.blocking_questions.length)})` : t("event.brief", { text: p.summary });
    case "interpretation.failed": return bad(t("event.no_brief", { why: list(p.reasons) }));
    case "task.awaiting_input": return t("event.awaiting");
    case "programs.checked": return [p.answer?.length ? t("event.programs", { names: p.answer.join(", ") }) : null, p.without?.length ? t("event.programs_without", { names: p.without.join(", ") }) : null].filter(Boolean).join(". ");
    case "task.input_received": return t("event.answered");
    case "task.routed": return p.rule ? t("event.routed", { why: list(p.reasons) }) : null;
    case "research.started": return t("event.research", { what: (p.question || "").slice(0, 200) });
    case "research.bundle": return t("event.research_done", { sources: p.sources, fetched: p.fetched, findings: p.findings });
    case "research.failed": return bad(t("event.research_failed", { why: list(p.reasons) }));
    case "approval.requested": return ["err", t("event.approval", { what: p.target })];
    case "approval.decided": return t(p.for_task ? "event.decided_task" : "event.decided", { what: label("decision", p.decision) });
    case "plan.created": return tn("event.plan", (p.steps || []).length);
    case "plan.revised": return p.revised ? t("event.plan_revised") : bad(t("event.plan_not_revised", { why: list(p.warnings) }));
    case "plan.approved": return t("event.plan_approved");
    case "workflow.started": return t("event.workflow", { name: `${p.workflow_id} v${p.version}`, steps: (p.order || []).join(", ") });
    case "workflow.step": return [p.status === "failed" ? "err" : "",
      `${t("event.step", { name: p.step, state: label("step", p.status) })}${p.detail ? `: ${p.detail}` : ""}`];
    case "workflow.paused": return t("event.paused", { step: p.step, why: p.detail || "" });
    case "workflow.resumed": return t("event.workflow_resumed");
    case "task.dequeued": return t("event.dequeued");
    case "limit.waiting": return t("event.limit_wait", limitWait(p));
    case "limit.over": return t("event.limit_over");
    case "task.interrupted": return bad(t("event.interrupted"));
    case "task.resume": return t(p.after === "interrupted" ? "event.resumed_after" : "event.resumed");
    case "task.state_changed": return t("event.state", { state: label("task", p.to) });
    case "learning.done": return p.created?.length ? tn("event.lessons", p.created.length)
      : p.validated?.length ? tn("event.lessons_hold", p.validated.length) : null;
    case "lessons.learned": return p.lessons?.length ? t("msg.learned", { text: p.lessons.map((l) => l.statement).join("; ") }) : null;
    case "library.saved": return t("msg.saved", { names: p.title });
    default: return null;
  }
}

function logEvent(event) {
  const line = describeEvent(event);
  if (!line) return;
  const [cls, text] = Array.isArray(line) ? line : ["", line];
  if (!text) return;
  const list = $("activity-log");
  const follow = list.scrollHeight - list.scrollTop - list.clientHeight < 40;
  list.append(el("li", { class: cls }, el("time", {}, when(event.created_at)), el("span", {}, text)));
  while (list.children.length > 400) list.firstChild.remove();
  if (follow) list.scrollTop = list.scrollHeight;
  // A queued message reports too; the line above the composer is about the running one.
  if (event.task_id && state.activeTask && event.task_id !== state.activeTask.id) return;
  $("activity-now").textContent = text;
  $("activity-now").title = text;
}

function redrawLog() {
  $("activity-log").replaceChildren();
  $("activity-now").textContent = "";
  state.log.forEach(logEvent);
}

function takeEvent(event) {
  if (event.kind === "task.intake" && event.task_id) state.intake[event.task_id] = event.payload || {};
  state.log.push(event);
  if (state.log.length > 1000) state.log.splice(0, 300);
  logEvent(event);
  if (event.task_id === state.activeTask?.id) {
    takeDocuments(event);
    if (takeShots(event)) renderShots();
  }
}

// A page opened while a task runs catches up with what it did so far.
async function replayActivity(taskId, upTo) {
  let after = 0;
  state.log = [];
  redrawLog();
  try {
    for (let page = 0; page < 20 && after < upTo; page += 1) {
      const events = await api(`/api/events?task_id=${encodeURIComponent(taskId)}&after=${after}`);
      if (state.activeTask?.id !== taskId) return;
      events.filter((e) => e.id <= upTo).forEach(takeEvent);
      if (events.length < 500) break;
      after = events[events.length - 1].id;
    }
    renderIntake();
    if (state.intake[taskId]) renderMessages(state.lastMessages || []);
  } catch { /* the live events still arrive */ }
}

function setActivityOpen(open) {
  $("activity-log").hidden = !open;
  $("activity-now").hidden = open;
  $("activity-toggle").setAttribute("aria-expanded", String(open));
  $("activity-toggle").textContent = open ? t("activity.less") : t("activity.more");
  local.set("activity", open ? "open" : "closed");
  if (open) $("activity-log").scrollTop = $("activity-log").scrollHeight;
}

function setConnection(kind) {
  const box = $("connection");
  state.connection = kind;
  box.hidden = !kind;
  box.className = `connection ${kind}`;
  box.textContent = kind ? t(`connection.${kind}`) : "";
}

const REFRESH_ON = ["task.state_changed", "limit.waiting", "limit.over", "approval.requested", "task.response", "workflow.paused", "task.interrupted",
  "task.resume", "task.queued", "task.dequeued", "task.brief", "task.awaiting_input", "task.input_received",
  "research.bundle", "research.failed", "plan.revised", "chat.reply", "runtime.message_read", "lessons.learned"];

function closeStream() {
  if (state.source) state.source.close();
  state.source = null;
}

function connectStream(after) {
  closeStream();
  if (!state.conversation) return;
  state.lastEventId = after || 0;
  if (document.hidden) return; // opened when someone looks at the page again
  const url = `/api/stream?conversation_id=${encodeURIComponent(state.conversation.id)}&after=${state.lastEventId}`;
  const source = new EventSource(url);
  state.source = source;
  source.onopen = () => setConnection("live");
  source.onerror = () => { if (state.source === source) setConnection("reconnecting"); };
  source.onmessage = (msg) => {
    const event = JSON.parse(msg.data);
    if (event.kind === "stream.end") return;
    state.lastEventId = event.id;
    if (event.kind === "runtime.rate_limit") {
      api("/api/status").then((s) => { state.status.plan_usage = s.plan_usage; renderUsage(s.plan_usage); }).catch(() => {});
    }
    if (["task.waiting", "task.slot_taken", "task.state_changed"].includes(event.kind)) {
      api("/api/status").then((s) => { state.status.execution = s.execution; renderSlots(s.execution); }).catch(() => {});
    }
    takeEvent(event);
    if (event.kind === "task.intake") { renderIntake(); renderMessages(state.lastMessages || []); }
    if (event.kind === "skill.installed") loadSkillCount().catch(() => {});
    if (["approval.requested", "approval.decided"].includes(event.kind)) renderChatApprovals().catch(() => {});
    if (REFRESH_ON.includes(event.kind)) refreshConversation();
  };
}

// A browser allows six connections to one server: windows nobody looks at keep none, so
// that any number of them can be open. What happened meanwhile arrives when they are back.
function watchVisibility() {
  document.addEventListener("visibilitychange", () => {
    if (!state.conversation) return;
    if (document.hidden) {
      closeStream();
    } else if (!state.source) {
      connectStream(state.lastEventId);
      refreshConversation();
    }
  });
}

let refreshTimer = null;
function refreshConversation() {
  clearTimeout(refreshTimer);
  refreshTimer = setTimeout(async () => {
    const id = state.conversation?.id;
    if (!id) return;
    try {
      const data = await api(`/api/conversations/${id}`);
      if (state.conversation?.id !== id) return;
      state.queued = data.queued_task_ids || [];
      setActivity(data.active_task, data.active_task_interrupted, data.active_task_awaiting_input, data.active_task_limit);
      renderMessages(data.messages);
      updateApprovalCount().catch(() => {});
      const { title } = state.conversation;
      state.conversation = data.conversation;
      updateMode();
      if (title !== data.conversation.title) {
        updateTitle();
        loadConversations().catch(() => {});
      }
    } catch { /* the stream reconnects and asks again */ }
  }, 300);
}

// --- running tasks and plan usage ----------------------------------------------------

function renderSlots(execution) {
  const box = $("run-slots");
  const tasks = [...(execution?.running || []), ...(execution?.waiting || [])];
  $("after-tasks").replaceChildren(...tasks.map((r) => el("option", { value: r.task_id }, (r.title || r.task_id).slice(0, 80))));
  if (!tasks.length) { box.hidden = true; return; }
  const name = (r) => {
    const folder = r.workspace ? r.workspace.split(/[\\/]/).pop() : "";
    return folder ? `${(r.title || r.task_id).slice(0, 40)} (${folder})` : (r.title || r.task_id).slice(0, 40);
  };
  let text = execution.max_parallel
    ? t("slots.running_of", { n: execution.running.length, limit: execution.max_parallel })
    : t("slots.running", { n: execution.running.length });
  if (execution.running.length) text += `: ${execution.running.map(name).join(", ")}`;
  if (execution.waiting.length) text += `; ${tn("slots.waiting", execution.waiting.length)}`;
  box.textContent = text;
  box.hidden = false;
}

function usageText(reading) {
  if (!reading) return t("usage.none");
  const parts = Object.entries(reading.windows || {}).map(([name, w]) => {
    const window = has(`usage.${name}`) ? t(`usage.${name}`) : name;
    if (w.reset_since) return t("usage.reset", { window });
    if (w.utilization == null) return null;
    const used = `${window} ${Math.round(w.utilization * 100)}%`;
    return w.resets_at ? `${used} (${t("usage.resets", { when: when(w.resets_at) })})` : used;
  }).filter(Boolean);
  const flag = reading.status && reading.status !== "allowed" ? ` [${label("usage_status", reading.status)}]` : "";
  return `${t("usage.label")}: ${parts.join("; ") || t("usage.no_windows")}${flag}, ${t("usage.as_of", { when: when(reading.reported_at) })}`;
}

function renderUsage(reading) {
  const box = $("plan-usage");
  box.hidden = !reading;
  box.textContent = reading ? usageText(reading) : "";
  box.classList.toggle("warn", Boolean(reading?.status && reading.status !== "allowed"));
}

// --- composer ------------------------------------------------------------------------

function addPending(files) {
  for (const file of files) state.pending.push({ file, uploaded: null });
  renderPending();
}

function renderPending() {
  const box = $("pending-files");
  box.hidden = !state.pending.length;
  box.replaceChildren(...state.pending.map((p, i) => {
    const name = p.file.name || t("attach.pasted");
    return el("span", { class: "chip" }, icon("file"), `${name} (${humanSize(p.file.size)})`,
      button("", () => removePending(i), { kind: "icon-btn tiny", icon: "close", attrs: { "aria-label": t("attach.remove", { name }) } }));
  }));
}

async function removePending(index) {
  const [item] = state.pending.splice(index, 1);
  renderPending();
  if (item?.uploaded) await api(`/api/attachments/${item.uploaded.id}`, { method: "DELETE" }).catch(() => {});
}

async function uploadPending(conversationId, files) {
  for (const p of files) {
    if (p.uploaded && p.uploadedTo === conversationId) continue;
    const name = p.file.name || `pasted-${Date.now()}.png`;
    const res = await fetch(
      `/api/conversations/${conversationId}/attachments?filename=${encodeURIComponent(name)}`,
      { method: "POST", body: p.file,
        headers: { "X-DevFlow-Client": "web", "Content-Type": p.file.type || "application/octet-stream" } });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(`${name}: ${serverText(data.error || data.detail?.[0]?.msg || `HTTP ${res.status}`)}`);
    p.uploaded = data;
    p.uploadedTo = conversationId;
  }
  return files.map((p) => p.uploaded.id);
}

// Whether what is written now can reach the work that is running.
function canSendLive() {
  const task = state.activeTask, a = state.activity || {};
  return Boolean(task && RUNNING.includes(task.state) && !a.awaiting && !a.interrupted && selectedRuntime()?.capabilities.live_messages);
}

function updateSend() {
  const live = canSendLive(), a = state.activity || {};
  $("send-label").textContent = t(live ? "composer.live" : "composer.send");
  $("send").title = live ? `${t("composer.live_hint")} (${t(sendsOnEnter() ? "composer.enter" : "composer.ctrl_enter")})` : "";
  $("send-queue").hidden = !live;
  $("prompt").placeholder = a.awaiting ? t("composer.answer") : live ? t("composer.live_placeholder") : state.activeTask ? t("composer.queue") : t("composer.placeholder");
  updateSendHint();
}

async function send(event, { queue = false } = {}) {
  event.preventDefault();
  const typed = $("prompt").value;
  if (!(await sendRequest(typed.trim(), { live: canSendLive() && !queue }))) return;
  // What was typed while the request was on its way stays.
  const now = $("prompt").value;
  $("prompt").value = now.startsWith(typed) ? now.slice(typed.length).trimStart() : now;
  fitPrompt();
}

// Sends a request, or the answer to one that waits (answerTo); true once it is accepted.
async function sendRequest(text, { answerTo = null, live = false } = {}) {
  if (!text || state.sending) return false;
  state.sending = true;
  $("send").disabled = $("send-queue").disabled = true;
  try {
    // Claude Code may have been installed since the page was opened: look once more.
    if (!selectedRuntime()?.available) await checkClaude();
    if (!selectedRuntime()?.available) throw new Error(t("setup.note"));
    if (!state.conversation) {
      state.conversation = await api("/api/conversations", { method: "POST", body: { project: state.project || null } });
      state.drawn = null;
      connectStream(0);
      history.replaceState(null, "", `#${state.conversation.id}`);
      updateTitle();
    }
    const files = answerTo ? [] : [...state.pending];
    const attachments = await uploadPending(state.conversation.id, files);
    const res = await api(`/api/conversations/${state.conversation.id}/messages`, {
      method: "POST",
      body: {
        text, runtime: $("runtime").value, model: $("model").value || null,
        effort: $("effort").value || null, plan: $("plan-first").checked,
        workflow: $("workflow").value || null, inputs: parseInputs($("workflow-inputs").value),
        stepwise: $("plan-first").checked && !$("workflow").value ? $("stepwise").checked : null,
        review: $("plan-first").checked ? $("review-plan").checked : null,
        attachments, mcp_servers: mcpChoice(), after: parseAfter($("after").value),
        areas: $("area").value ? [$("area").value] : null,
        skills: $("suggest-skills").checked ? null : false, advice: $("advice").value || null,
        answer_to: answerTo, live, permission_mode: state.mode, limit_windows: state.windows,
      },
    });
    state.thread = null; // the new message belongs to the whole conversation
    if (state.mode) { state.conversation.permission_mode = state.mode; state.mode = null; }
    if (state.windows) { state.conversation.limit_windows = state.windows; state.windows = null; }
    if (!answerTo) $("after").value = "";
    state.pending = state.pending.filter((p) => !files.includes(p));
    renderPending();
    setOptionsOpen(false);
    updateOptionCount();
    if (res.live) toast(t("send.live"));
    else if (res.queued) toast(t("send.queued", { n: res.position }));
    else if (res.answer) toast(t("send.answered"));
    else setActivity(res.task);
    refreshConversation();
    loadConversations().catch(() => {});
    return true;
  } catch (err) {
    report(err);
    if (answerTo) refreshConversation();
    return false;
  } finally {
    state.sending = false;
    $("send").disabled = $("send-queue").disabled = false;
  }
}

function parseAfter(text) {
  const ids = text.split(/[\s,]+/).filter(Boolean);
  return ids.length ? ids : null;
}

function parseInputs(text) {
  const inputs = {};
  for (const part of text.split(";")) {
    const at = part.indexOf("=");
    if (at > 0) inputs[part.slice(0, at).trim()] = part.slice(at + 1).trim();
  }
  return inputs;
}

// The text box grows with the text where the browser does not do it by itself.
function fitPrompt() {
  if (window.CSS?.supports?.("field-sizing", "content")) return;
  const box = $("prompt");
  box.classList.add("fit");
  box.style.height = "auto";
  box.style.height = `${box.scrollHeight + 2}px`;
}

const sendsOnEnter = () => local.get("enter", "0") === "1";
function updateSendHint() {
  const enter = sendsOnEnter();
  $("send-hint").textContent = canSendLive() ? "" : t(enter ? "composer.enter_hint" : "composer.ctrl_hint");
}

// --- how far Claude goes by itself: a choice of the conversation -----------------------

function updateMode() {
  const select = $("mode");
  const now = state.mode || state.conversation?.permission_mode || state.status?.permission_mode || "auto";
  const modes = ["auto", "acceptEdits"];
  if (!modes.includes(now)) modes.push(now); // set by hand in the configuration file
  select.replaceChildren(...modes.map((m) => el("option", { value: m, title: has(`mode.${m}_hint`) ? t(`mode.${m}_hint`) : "" }, has(`mode.${m}`) ? t(`mode.${m}`) : m)));
  select.value = now;
  select.title = has(`mode.${now}_hint`) ? t(`mode.${now}_hint`) : now;
  select.classList.toggle("careful", now !== "auto");
  const rt = selectedRuntime();
  select.hidden = Boolean(rt) && !rt.capabilities.runs_on_host;
  $("limit-choice").hidden = select.hidden;
  updateLimit();
}

// --- what happens at the usage limit: also a choice of the conversation -----------------

function updateLimit() {
  const now = state.windows || state.conversation?.limit_windows || state.status?.limit_windows || 3;
  const choices = [2, 3, 4, 5, 6, 8, 10];
  if (now > 1 && !choices.includes(now)) choices.push(now);
  choices.sort((a, b) => a - b);
  $("go-on").checked = now > 1;
  $("windows").hidden = now <= 1;
  $("windows").replaceChildren(...choices.map((n) => el("option", { value: n }, t("limit.up_to", { n }))));
  if (now > 1) $("windows").value = now;
}

async function changeLimit(windows) {
  if (windows > 1) local.set("windows", windows);
  if (state.conversation) {
    const { id } = state.conversation;
    try {
      const changed = await api(`/api/conversations/${id}`, { method: "PATCH", body: { limit_windows: windows } });
      if (state.conversation?.id === id) state.conversation = changed;
    } finally { updateMode(); }
  } else { state.windows = windows; updateMode(); }
  toast(windows > 1 ? t("limit.on", { n: windows }) : t("limit.off"));
}

async function changeMode() {
  const mode = $("mode").value;
  if (state.conversation) {
    const { id } = state.conversation;
    try {
      const changed = await api(`/api/conversations/${id}`, { method: "PATCH", body: { permission_mode: mode } });
      if (state.conversation?.id === id) state.conversation = changed;
    } finally { updateMode(); }
  } else { state.mode = mode; updateMode(); }
  const running = state.activeTask && RUNNING.includes(state.activeTask.state);
  toast(`${t(`mode.${mode}_hint`)}${running ? ` ${t("mode.next_run")}` : ""}`);
}

// --- options for a message -----------------------------------------------------------

function setOptionsOpen(open) {
  $("options").hidden = !open;
  $("options-toggle").setAttribute("aria-expanded", String(open));
}

function updateOptionCount() {
  const planning = state.status?.planning || {};
  const chosen = [
    $("area").value, !$("suggest-skills").checked, mcpChoice() !== null, $("plan-first").checked, $("workflow").value,
    $("after").value.trim(), $("runtime").selectedIndex > 0,
    $("plan-first").checked && $("review-plan").checked !== Boolean(planning.review),
    $("plan-first").checked && $("stepwise").checked !== Boolean(planning.stepwise),
  ].filter(Boolean).length;
  $("options-count").hidden = !chosen;
  $("options-count").textContent = chosen;
}

function keepOptions(select, options, wanted) {
  select.replaceChildren(...options);
  if ([...select.options].some((o) => o.value === wanted && !o.disabled)) select.value = wanted;
}

function fillOptions() {
  const status = state.status;
  if (!status) return;
  keepOptions($("runtime"), status.runtimes.map((r) => el("option", { value: r.name, disabled: !r.available },
    r.available ? label("runtime", r.name) : t("options.unavailable", { name: label("runtime", r.name) }))), $("runtime").value);
  keepOptions($("model"), status.models.aliases.map((a) => el("option", { value: a }, a)),
    $("model").value || local.get("model") || status.models.default_model);
  keepOptions($("effort"), [el("option", { value: "" }, t("options.default_effort")),
    ...status.models.effort_levels.map((e) => el("option", { value: e }, label("effort", e)))],
    $("effort").value || local.get("effort", status.models.default_effort));
  keepOptions($("advice"), ["ask", "always", "never"].map((m) => el("option", { value: m }, t(`advice.${m}`))),
    $("advice").value || local.get("advice") || status.models.advice);
  keepOptions($("area"), [el("option", { value: "" }, t("options.area_auto")),
    ...state.areas.map((a) => el("option", { value: a.id }, areaTitle(a.id)))], $("area").value);
  $("area").closest(".field").hidden = !state.areas.length;
  updateMode();
  updateSend();
}

function updatePlanOptions() {
  const plan = $("plan-first").checked;
  $("review-plan").disabled = !plan;
  // A request runs either a registered workflow or a step-by-step plan.
  $("stepwise").disabled = !plan || Boolean($("workflow").value);
  updateOptionCount();
}

function selectedRuntime() {
  return state.status?.runtimes.find((r) => r.name === $("runtime").value);
}

async function updateOptionNote() {
  const rt = selectedRuntime();
  const note = $("option-note");
  updateOptionCount();
  if (!rt) { note.textContent = t("options.no_runtime"); return; }
  const caps = rt.capabilities;
  updateMode();
  updateSend();
  const fixed = caps.model_selection !== "per_run";
  $("model").disabled = fixed;
  $("effort").disabled = caps.effort_selection !== "per_run";
  if (fixed) { note.textContent = t("options.fixed"); return; }
  try {
    const params = new URLSearchParams({ runtime: rt.name, model: $("model").value, effort: $("effort").value });
    const check = await api(`/api/models/check?${params}`);
    note.textContent = check.warnings.join(" ") || (check.effort ? t("options.effort_note") : "");
  } catch (err) {
    note.textContent = err.message;
  }
}

// The project's approved MCP servers, for the per-message choice (SKL-006).
async function loadMcpChoices() {
  const select = $("mcp");
  const project = currentProject();
  const keep = select.value;
  const hide = (hidden) => { select.hidden = hidden; $("mcp-field").hidden = hidden; };
  select.replaceChildren();
  if (!project) { hide(true); updateOptionCount(); return; }
  const caps = await api(`/api/capabilities?project=${encodeURIComponent(project)}`);
  const approved = caps.filter((c) => c.kind === "mcp_server" && c.status === "approved" && c.present);
  hide(approved.length === 0);
  if (approved.length) {
    keepOptions(select, [el("option", { value: "" }, t("options.mcp_all")), el("option", { value: "-" }, t("options.mcp_none")),
      ...approved.map((c) => el("option", { value: c.name }, t("options.mcp_only", { name: c.name })))], keep);
  }
  updateOptionCount();
}

function mcpChoice() {
  const value = $("mcp").hidden ? "" : $("mcp").value;
  if (!value) return null;
  return value === "-" ? [] : [value];
}

async function loadWorkflows() {
  const select = $("workflow");
  const items = await api(`/api/workflows?runtime=${encodeURIComponent($("runtime").value || "claude-cli")}`);
  state.workflows = Object.fromEntries(items.map((w) => [w.id, w]));
  fillWorkflows(items, select.value);
}

function fillWorkflows(items = Object.values(state.workflows || {}), current = $("workflow").value) {
  keepOptions($("workflow"), [el("option", { value: "" }, t("options.no_workflow")), ...items.map((w) =>
    el("option", { value: w.id, disabled: !w.runnable,
      title: w.runnable ? w.description : t("options.cannot_run_why", { why: w.issues.join("; ") }) },
    w.runnable ? `${w.id} v${w.version}` : t("options.cannot_run", { name: `${w.id} v${w.version}` })))], current);
  updateWorkflowInputs();
}

function updateWorkflowInputs() {
  const wf = state.workflows?.[$("workflow").value];
  const field = $("workflow-inputs");
  field.hidden = !wf || !wf.inputs.length;
  if (wf && wf.inputs.length) {
    field.placeholder = wf.inputs.map((i) => `${i.name}=...`).join("; ");
    field.title = wf.inputs.map((i) => `${i.name}${i.required ? ` (${t("options.required")})` : ""}: ${i.description || ""}`).join("\n");
  } else field.value = "";
}

// --- actions on tasks ----------------------------------------------------------------

async function resumeTask() {
  if (!state.activeTask) return;
  await post(`/api/tasks/${state.activeTask.id}/resume`);
  toast(t("task.resumed"));
  refreshConversation();
}

function strandedNote(res) {
  const n = res?.waiting?.length || 0;
  return n ? ` ${tn("task.stranded", n)} ${res.waiting.join(", ")}` : "";
}

async function removeQueued(taskId) {
  const res = await post(`/api/tasks/${taskId}/cancel`);
  if (res.waiting?.length) toast(`${t("task.removed")}${strandedNote(res)}`);
  refreshConversation();
}

async function runQueue() {
  if (!state.conversation) return;
  await post(`/api/conversations/${state.conversation.id}/queue/run`);
  refreshConversation();
}

async function cancelTask() {
  if (!state.activeTask) return;
  const res = await post(`/api/tasks/${state.activeTask.id}/cancel`);
  toast(`${t("task.stopping")}${strandedNote(res)}`);
  if (res.cancel === "done") refreshConversation();
}

async function collectResult(taskId) {
  const res = await post(`/api/tasks/${taskId}/collect`);
  if (res.status === "not_ready") {
    toast(t("task.no_result", { branch: res.branch }));
  } else {
    toast(t("task.collected", { validation: label("validation", res.validation) }));
    refreshConversation();
  }
}

// --- approvals -----------------------------------------------------------------------

async function updateApprovalCount() {
  const pending = await api("/api/approvals?state=pending");
  const badge = $("approval-count");
  badge.textContent = pending.length;
  badge.hidden = pending.length === 0;
  return pending;
}

// Maya or Roblox Studio is missing: the work waits instead of doing without it.
const modelName = (model, effort) => [model ? model[0].toUpperCase() + model.slice(1) : t("composer.default_model"),
  effort ? label("effort", effort).toLowerCase() : null].filter(Boolean).join(" · ");

// Another model or effort suits the request better: the user's answer counts for this one.
function adviceCard(a, advice, decide) {
  const better = modelName(advice.model, advice.effort);
  const mine = modelName(...(advice.chosen || []));
  const always = () => { local.set("advice", "always"); $("advice").value = "always"; return decide(true)(); };
  return el("div", { class: "card approval" },
    el("div", { class: "card-head" }, icon("options"), el("h3", {}, t("advice.title", { name: better }))),
    el("p", {}, `${t("advice.instead", { name: mine })}. ${advice.why || ""}`),
    muted(t("advice.note", { n: state.status?.models.advice_minutes ?? 3 })),
    el("div", { class: "actions" },
      button(t("advice.use", { name: better }), decide(true), { kind: "primary", icon: "check" }),
      button(t("advice.keep", { name: mine }), decide(false)),
      button(t("advice.always_use"), always)));
}

function programCard(a, { name, state: how, said }, decide) {
  const connect = how === "not_connected";
  const [title, note] = connect ? [t("program.connect_title", { name }), t("program.connect_note")]
    : ["unpublished", "no_uploads"].includes(how) ? [t("program.blocked_title", { name }), t("program.blocked_note")]
    : [t("program.title", { name }), t("program.note", { name })];
  return el("div", { class: "card approval" },
    el("div", { class: "card-head" }, icon("shield"), el("h3", {}, title)),
    el("p", {}, serverText(a.description.split("\n")[0])),
    muted(note),
    said ? el("details", {}, el("summary", {}, t("program.said")), el("pre", {}, said)) : null,
    el("div", { class: "actions" },
      button(t(connect ? "program.connect" : "program.again"), decide(true), { kind: "primary", icon: "check" }),
      button(t("program.without", { name }), decide(false))));
}

function approvalCard(a, done) {
  const hint = a.resolution_hint || {};
  const note = el("input", { type: "text", placeholder: t("approval.note"), "aria-label": t("approval.note") });
  const decide = (approve, forTask) => async () => {
    let answer = null;
    try {
      // A run that ended to ask goes on once its last question is answered.
      answer = await post(`/api/approvals/${a.id}/decision`, { approve, for_task: Boolean(forTask), note: note.value || null, resume: true });
    } catch (err) { report(err); }
    await done(Boolean(answer?.resumed));
  };
  if (hint.advice) return adviceCard(a, hint.advice, decide);
  if (hint.program) return programCard(a, hint.program, decide);
  if (hint.skill) return skillProposalCard(hint.skill, { onAccept: decide(true), onDecline: decide(false), projectId: currentProject() });
  return el("div", { class: "card approval" },
    el("div", { class: "card-head" }, icon("shield"),
      el("h3", {}, hint.inline ? t("approval.waiting", { what: a.target }) : `${label("category", a.category)}: ${a.target}`)),
    el("pre", {}, a.description),
    muted(serverText(a.consequences)),
    el("div", { class: "actions" },
      button(t("approval.allow"), decide(true), { kind: "primary", icon: "check" }),
      hint.remember_label ? button(serverText(hint.remember_label), decide(true, true)) : null,
      button(t("approval.deny"), decide(false), { kind: "danger" }), note),
    el("p", { class: "fine" }, t("approval.asked", { task: a.task_id, when: when(a.requested_at) })));
}

// The open conversation's questions, right where the work is followed.
async function renderChatApprovals() {
  const box = $("chat-approvals");
  const taskId = state.activeTask?.id;
  const items = taskId ? await api(`/api/approvals?state=pending&task_id=${encodeURIComponent(taskId)}`) : [];
  if (taskId !== state.activeTask?.id) return;
  const lang = Prefs.language();
  const known = new Set([...box.children].filter((n) => n.dataset.lang === lang).map((n) => n.dataset.id));
  const now = new Set(items.map((a) => a.id));
  for (const node of [...box.children]) if (!now.has(node.dataset.id) || !known.has(node.dataset.id)) node.remove();
  let added = false;
  for (const a of items.reverse()) {
    if (known.has(a.id)) continue; // keep a note the user is typing
    const card = approvalCard(a, async (resumed) => {
      updateApprovalCount().catch(() => {});
      await renderChatApprovals();
      if (resumed) refreshConversation();
    });
    card.dataset.id = a.id;
    card.dataset.lang = lang;
    box.append(card);
    added = true;
  }
  box.hidden = items.length === 0;
  if (state.activity) state.activity.asking = items.some((a) => a.resolution_hint?.inline);
  if (!$("activity").hidden) $("activity-label").textContent = activityTitle();
  $("activity").classList.toggle("waiting", Boolean(state.activity?.asking || state.activity?.interrupted || state.activity?.awaiting || state.activity?.limit));
  if (added) box.scrollTop = 0;
}
