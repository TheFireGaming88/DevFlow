// DevFlow local chat UI. Plain JavaScript, no build step. All server text is inserted
// with textContent, never as HTML.
"use strict";

const state = {
  project: "", conversation: null, activeTask: null, lastEventId: 0,
  source: null, status: null, view: "chat", queued: [],
  pending: [],  // files to send with the next message: { file, uploaded }
  thread: null,  // a task id: show only that task's messages (CHAT-009)
};
const $ = (id) => document.getElementById(id);

async function api(path, options = {}) {
  const init = { method: options.method || "GET", headers: { "X-DevFlow-Client": "web" } };
  if (options.body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(options.body);
  }
  const res = await fetch(path, init);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || data.detail?.[0]?.msg || `HTTP ${res.status}`);
  return data;
}

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value !== undefined && value !== null) node.setAttribute(key, value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

function toast(text) {
  const t = $("toast");
  t.textContent = text;
  t.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { t.hidden = true; }, 5000);
}

// --- views ---------------------------------------------------------------------------

function show(view) {
  state.view = view;
  for (const name of ["chat", "approvals", "experience", "projects", "runtimes"]) {
    $(`view-${name}`).hidden = name !== view;
  }
  $("sidebar").classList.remove("open");
  if (view === "approvals") renderApprovals();
  if (view === "experience") renderExperience();
  if (view === "projects") renderProjects();
  if (view === "runtimes") renderRuntimes();
  if (view !== "chat") $("view-title").textContent = view[0].toUpperCase() + view.slice(1);
  else $("view-title").textContent = state.conversation?.title || "DevFlow";
}

// --- status, projects, conversations ------------------------------------------------

async function loadStatus() {
  state.status = await api("/api/status");
  const runtime = $("runtime");
  runtime.replaceChildren(...state.status.runtimes.map((r) =>
    el("option", { value: r.name, disabled: r.available ? null : "disabled" },
      `${r.name}${r.available ? "" : " (unavailable)"}`)));
  const model = $("model");
  model.replaceChildren(el("option", { value: "" }, "default model"),
    ...state.status.models.aliases.map((a) => el("option", { value: a }, a)));
  const effort = $("effort");
  effort.replaceChildren(el("option", { value: "" }, "default effort"),
    ...state.status.models.effort_levels.map((e) => el("option", { value: e }, e)));
  $("stepwise").checked = Boolean(state.status.planning?.stepwise);
  $("review-plan").checked = Boolean(state.status.planning?.review);
  updatePlanOptions();
  updateOptionNote();
  renderUsage(state.status.plan_usage);
  renderSlots(state.status.execution);
}

function renderSlots(execution) {
  const box = $("run-slots");
  if (!execution || (!execution.running.length && !execution.waiting.length)) {
    box.hidden = true;
    return;
  }
  const limit = execution.max_parallel || "no limit";
  const name = (r) => (r.title || r.task_id).slice(0, 40);
  const folder = (r) => (r.workspace ? r.workspace.split(/[\\/]/).pop() : "no folder");
  const running = execution.running.map((r) => `${name(r)} in ${folder(r)}`).join(", ");
  let text = `Running ${execution.running.length} of ${limit}${running ? `: ${running}` : ""}`;
  if (execution.waiting.length) text += `; ${execution.waiting.length} waiting to start`;
  box.textContent = text;
  box.hidden = false;
}

function renderUsage(reading) {
  const box = $("plan-usage");
  if (!reading) {
    box.textContent = "Plan usage: not reported yet (Claude Code reports it during a run)";
    box.classList.remove("warn");
    return;
  }
  const labels = { five_hour: "5-hour", seven_day: "7-day" };
  const parts = Object.entries(reading.windows || {}).map(([name, w]) => {
    const label = labels[name] || name;
    if (w.reset_since) return `${label} reset since`;
    if (w.utilization == null) return null;
    const resets = w.resets_at ? `, resets ${w.resets_at.slice(0, 16).replace("T", " ")} UTC` : "";
    return `${label} ${Math.round(w.utilization * 100)}%${resets}`;
  }).filter(Boolean);
  const flag = reading.status && reading.status !== "allowed" ? ` [${reading.status}]` : "";
  const when = (reading.reported_at || "").slice(0, 16).replace("T", " ");
  box.textContent = `Plan usage: ${parts.join("; ") || "no windows reported"}${flag} (as of ${when} UTC, last run)`;
  box.classList.toggle("warn", Boolean(flag));
}

function updatePlanOptions() {
  const plan = $("plan-first").checked;
  $("review-plan").disabled = !plan;
  // A request runs either a registered workflow or a step-by-step plan.
  $("stepwise").disabled = !plan || Boolean($("workflow").value);
}

function selectedRuntime() {
  return state.status?.runtimes.find((r) => r.name === $("runtime").value);
}

async function updateOptionNote() {
  const rt = selectedRuntime();
  const note = $("option-note");
  if (!rt) { note.textContent = "no runtime available"; return; }
  const caps = rt.capabilities;
  const fixed = caps.model_selection !== "per_run";
  $("model").disabled = fixed;
  $("effort").disabled = caps.effort_selection !== "per_run";
  if (fixed) { note.textContent = "model and effort are fixed by this routine on claude.ai"; return; }
  try {
    const params = new URLSearchParams({ runtime: rt.name, model: $("model").value, effort: $("effort").value });
    const check = await api(`/api/models/check?${params}`);
    note.textContent = check.warnings.join(" ") ||
      (check.effort ? `effort ${check.effort} is passed to the CLI; the applied level is not reported back` : "");
  } catch (err) {
    note.textContent = err.message;
  }
}

async function loadProjects() {
  const projects = await api("/api/projects");
  const select = $("project-filter");
  select.replaceChildren(el("option", { value: "" }, "All projects"),
    ...projects.map((p) => el("option", { value: p.id }, p.name)));
  select.value = state.project;
  return projects;
}

async function loadConversations() {
  const query = state.project ? `?project=${encodeURIComponent(state.project)}` : "";
  const items = await api(`/api/conversations${query}`);
  $("conversations").replaceChildren(...items.map((c) =>
    el("button", {
      class: c.id === state.conversation?.id ? "active" : "",
      title: c.title, onclick: () => openConversation(c.id),
    }, c.title)));
}

// The project's approved MCP servers, for the per-message choice (SKL-006).
async function loadMcpChoices() {
  const select = $("mcp");
  const project = state.conversation?.project_id || state.project;
  const keep = select.value;
  select.replaceChildren();
  if (!project) { select.hidden = true; return; }
  const caps = await api(`/api/capabilities?project=${encodeURIComponent(project)}`);
  const approved = caps.filter((c) => c.kind === "mcp_server" && c.status === "approved" && c.present);
  select.hidden = approved.length === 0;
  if (!approved.length) return;
  select.append(el("option", { value: "" }, "approved MCP servers"));
  select.append(el("option", { value: "-" }, "no MCP servers"));
  approved.forEach((c) => select.append(el("option", { value: c.name }, `only ${c.name}`)));
  select.value = [...select.options].some((o) => o.value === keep) ? keep : "";
}

function mcpChoice() {
  const value = $("mcp").hidden ? "" : $("mcp").value;
  if (!value) return null;
  return value === "-" ? [] : [value];
}

async function openConversation(id, thread = null) {
  const data = await api(`/api/conversations/${id}`);
  state.conversation = data.conversation;
  state.thread = thread;
  loadMcpChoices().catch((err) => toast(err.message));
  state.activeTask = data.active_task;
  state.queued = data.queued_task_ids || [];
  renderMessages(data.messages);
  setActivity(data.active_task, data.active_task_interrupted, data.active_task_awaiting_input);
  show("chat");
  loadConversations();
  connectStream(data.last_event_id);
  history.replaceState(null, "", `#${id}`);
}

function renderMessages(messages) {
  const box = $("messages");
  state.lastMessages = messages;
  const tasks = new Set(messages.filter((m) => m.task_id).map((m) => m.task_id));
  if (state.thread && !tasks.has(state.thread)) state.thread = null;
  const shown = state.thread ? messages.filter((m) => m.task_id === state.thread) : messages;
  if (!messages.length) {
    box.replaceChildren(el("p", { class: "muted" },
      "Describe a task in plain language. DevFlow adds project context, runs it on the selected runtime, and keeps the history here."));
    return;
  }
  const nodes = shown.map((m) => {
    const meta = m.metadata || {};
    const bits = [m.role === "user" ? "You" : m.role === "assistant" ? "DevFlow" : "System",
      m.created_at.slice(0, 19).replace("T", " ")];
    const queuedAt = state.queued.indexOf(m.task_id);
    if (m.role === "user" && queuedAt >= 0) bits.push(`queued #${queuedAt + 1}`);
    if (meta.task_state) bits.push(meta.task_state);
    if (meta.effective_models?.length) bits.push(`model ${meta.effective_models.join(", ")}`);
    if (meta.requested_effort) bits.push(`effort ${meta.requested_effort} (requested)`);
    if (meta.validation) bits.push(`validation ${meta.validation}`);
    if (typeof meta.workflow === "string") bits.push(`workflow ${meta.workflow}`);
    else if (meta.workflow?.id) bits.push(`workflow ${meta.workflow.id} v${meta.workflow.version}`);
    if (meta.awaiting_input) bits.push("question");
    if (meta.answer) bits.push("answer");
    const node = el("div", { class: `msg ${m.role}${meta.awaiting_input ? " question" : ""}` },
      el("div", { class: "meta" }, bits.map((b) => el("span", {}, b))),
      el("div", { class: "content md" }, window.renderMarkdown ? window.renderMarkdown(m.content) : m.content));
    if (m.attachments?.length) node.append(renderAttachments(m.attachments));
    for (const w of meta.warnings || []) node.append(el("div", { class: "warn" }, `warning: ${w}`));
    if (m.role === "user" && queuedAt >= 0) {
      node.classList.add("queued");
      node.append(el("div", { class: "actions" },
        el("button", { class: "small", onclick: () => removeQueued(m.task_id) }, "Remove")));
    }
    if (meta.approvals?.length) {
      node.append(el("div", { class: "actions" },
        el("button", { class: "small", onclick: () => show("approvals") }, "Review approvals")));
    }
    if (meta.external_url) {
      node.append(el("a", { href: meta.external_url, target: "_blank", rel: "noopener" }, "Open cloud session"));
    }
    if (m.role === "assistant" && m.task_id && ["completed", "failed", "cancelled"].includes(meta.task_state)) {
      const box = el("div", { class: "changes" });
      node.append(el("div", { class: "actions" },
        el("button", { class: "small", onclick: () => showChanges(m.task_id, box) }, "Changes")), box);
    }
    if (meta.status === "dispatched" && state.activeTask && state.activeTask.id === m.task_id) {
      node.append(el("div", { class: "actions" },
        el("button", { class: "small", onclick: () => collectResult(m.task_id) }, "Check for result")));
    }
    if (m.role === "user" && m.task_id && tasks.size > 1 && !state.thread) {
      node.append(el("div", { class: "actions" },
        el("button", { class: "small", title: "Show only this task's messages", onclick: () => showThread(m.task_id) }, "Thread")));
    }
    return node;
  });
  if (state.thread) {
    nodes.unshift(el("div", { class: "thread-bar" },
      el("span", {}, `Only task ${state.thread}`),
      el("button", { class: "small", onclick: () => showThread(null) }, "Show all")));
  }
  box.replaceChildren(...nodes);
  box.scrollTop = state.thread ? 0 : box.scrollHeight;
}

function showThread(taskId) {
  state.thread = taskId;
  renderMessages(state.lastMessages || []);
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
  const hit = (kind, text, title, onclick) => el("button", { title, onclick },
    el("span", { class: "kind" }, kind), el("span", { class: "hit" }, text));
  const items = [
    ...tasks.filter((t) => t.conversation_id).map((t) => hit(`task, ${t.state}`, t.title,
      t.summary || "", () => openConversation(t.conversation_id, t.task_id))),
    ...messages.map((m) => hit(m.role === "user" ? "your message" : "reply", m.content.slice(0, 120),
      m.content.slice(0, 500), () => openConversation(m.conversation_id, m.task_id || null))),
  ];
  box.replaceChildren(...(items.length ? items : [el("span", { class: "muted" }, "nothing found")]));
  box.hidden = false;
}

// --- live activity ------------------------------------------------------------------

function setActivity(task, interrupted = false, awaitingInput = false) {
  state.activeTask = task;
  const running = task && ["received", "interpreting", "planning", "executing", "validating"].includes(task.state);
  $("activity").hidden = !running;
  // Messages sent while a task runs are queued behind it (CHAT-008).
  $("queue-bar").hidden = Boolean(task) || state.queued.length === 0;
  $("queue-count").textContent = `${state.queued.length} queued request(s) waiting`;
  $("resume-task").hidden = !(running && interrupted);
  $("activity-label").textContent = !running ? "Running"
    : interrupted ? "Interrupted"
    : awaitingInput ? "Waiting for your answer (reply below)"
    : task.state === "interpreting" ? "Planning" : "Running";
  if (running) {
    $("activity-task").textContent = `${task.id} (${task.state})`;
  } else {
    $("activity-log").replaceChildren();
  }
  renderChatApprovals().catch(() => {});
}

// The files a task changed (git work trees only) and a revert that refuses to
// overwrite files edited again after the task.
async function showChanges(taskId, box) {
  try {
    const c = await api(`/api/tasks/${taskId}/changes`);
    const names = { A: "added", M: "modified", D: "deleted", T: "type changed" };
    if (!c.files.length) { box.replaceChildren(el("div", { class: "muted" }, "No files changed.")); return; }
    const revertButton = el("button", { class: "small danger", onclick: async () => {
      if (!confirm(`Put back the ${c.files.length} file(s) this task changed, as they were before it ran?`)) return;
      try {
        const r = await api(`/api/tasks/${taskId}/revert`, { method: "POST", body: {} });
        toast(`Restored ${r.restored.length} file(s)`);
        showChanges(taskId, box);
      } catch (err) { toast(err.message); }
    } }, "Revert");
    box.replaceChildren(
      el("div", { class: "muted" }, `${c.stat}${c.reverted ? " (reverted since)" : ""}`),
      el("ul", { class: "facts" }, ...c.files.map((f) => el("li", {}, `${names[f.status] || f.status}: ${f.path}`))),
      el("details", {}, el("summary", {}, "Diff"), el("pre", {}, c.patch + (c.patch_cut ? "\n[diff cut]" : ""))),
      ...(c.reverted ? [] : [el("div", { class: "actions" }, revertButton)]));
  } catch (err) {
    box.replaceChildren(el("div", { class: "muted" }, err.message));
  }
}

function describeEvent(event) {
  const p = event.payload || {};
  switch (event.kind) {
    case "context.built": return `context ${p.chars} chars${p.truncated ? " (trimmed)" : ""}`;
    case "task.plan": return `runtime ${p.runtime}, model ${p.model || "default"}, effort ${p.effort || "default"}`;
    case "runtime.started": return `session started: model ${p.model}, Claude Code ${p.claude_code_version}`;
    case "runtime.tool_use":
      if (p.name === "StructuredOutput") return null;
      return `${p.name}: ${(p.input && (p.input.command || p.input.file_path || p.input.pattern || p.input.url || p.input.query || p.input.description)) || ""}`;
    case "runtime.text": return (p.text || "").slice(0, 300);
    case "runtime.permission_denied": return ["err", `not run without your approval: ${p.tool_name}`];
    case "runtime.warning": return ["err", `warning: ${p.message || p.code}`];
    case "runtime.error": return ["err", `error: ${p.message || p.error}`];
    case "runtime.api_retry": return `API retry ${p.attempt}`;
    case "runtime.dispatched": return `dispatched to cloud session ${p.url || p.external_session_id}`;
    case "result.collected": return `result collected from ${p.branch} (${p.commit_count} commit(s))`;
    case "session.detached": return ["err", p.note];
    case "task.queued": return `queued at position ${p.position}`;
    case "task.waiting": return p.reason === "after"
      ? `waiting: runs after task ${p.task} (${p.state})`
      : p.reason === "work_tree"
      ? `waiting: task ${p.holder} is running in this work tree`
      : `waiting: ${p.running} tasks are running (max_parallel ${p.limit})`;
    case "task.slot_taken": return "started after waiting";
    case "session.tools": return `tools used: ${Object.entries(p.tools || {}).map(([n, c]) => `${n} x${c}`).join(", ")}`;
    case "task.brief": return `brief: ${p.summary}${p.blocking_questions?.length ? ` (${p.blocking_questions.length} question(s))` : ""}`;
    case "interpretation.failed": return ["err", `no usable brief: ${(p.reasons || []).join("; ")}`];
    case "task.awaiting_input": return "waiting for your answer";
    case "task.input_received": return "answer received; continuing";
    case "task.routed": return p.rule ? `routing: ${(p.reasons || []).join("; ")}` : null;
    case "research.started": return `researching: ${(p.question || "").slice(0, 200)}`;
    case "research.bundle": return `research: ${p.sources} source(s), ${p.fetched} fetched, ${p.findings} finding(s)`;
    case "research.failed": return ["err", `research gave nothing usable: ${(p.reasons || []).join("; ")}`];
    case "approval.requested": return ["err", `needs your approval: ${p.target}`];
    case "approval.decided": return `approval: ${p.decision}${p.for_task ? " for the rest of this task" : ""}`;
    case "plan.created": return `plan: ${(p.steps || []).length} step(s) from the brief`;
    case "plan.revised": return p.revised ? "plan revised with your changes" : ["err", `could not revise the plan: ${(p.warnings || []).join("; ")}`];
    case "plan.approved": return "plan approved; running";
    case "workflow.started": return `workflow ${p.workflow_id} v${p.version}: ${(p.order || []).join(" -> ")}`;
    case "workflow.step": return [p.status === "failed" ? "err" : "", `step ${p.step} ${p.status}${p.detail ? `: ${p.detail}` : ""}`];
    case "workflow.paused": return `paused at ${p.step}: ${p.detail}`;
    case "workflow.resumed": return "workflow resumed after an interruption";
    case "task.dequeued": return "starting the next queued request";
    case "task.interrupted": return ["err", "interrupted: DevFlow stopped during this run"];
    case "task.resume": return `resumed${p.after === "interrupted" ? ` after interruption (${p.mode})` : ""}`;
    case "task.state_changed": return `state: ${p.from} -> ${p.to}`;
    case "learning.done": return `learning: ${(p.created || []).length} candidate lesson(s)`;
    default: return null;
  }
}

function connectStream(after) {
  if (state.source) state.source.close();
  if (!state.conversation) return;
  state.lastEventId = after || 0;
  const url = `/api/stream?conversation_id=${encodeURIComponent(state.conversation.id)}&after=${state.lastEventId}`;
  const source = new EventSource(url);
  state.source = source;
  source.onopen = () => { $("connection").textContent = "live"; $("connection").classList.add("live"); };
  source.onerror = () => { $("connection").textContent = "reconnecting"; $("connection").classList.remove("live"); };
  source.onmessage = (msg) => {
    const event = JSON.parse(msg.data);
    if (event.kind === "stream.end") return;
    state.lastEventId = event.id;
    if (event.kind === "runtime.rate_limit") {
      api("/api/status").then((s) => { state.status.plan_usage = s.plan_usage; renderUsage(s.plan_usage); }).catch(() => {});
    }
    if (["task.waiting", "task.slot_taken", "task.state_changed"].includes(event.kind)) {
      api("/api/status").then((s) => renderSlots(s.execution)).catch(() => {});
    }
    const line = describeEvent(event);
    if (line) {
      const [cls, text] = Array.isArray(line) ? line : ["", line];
      $("activity-log").append(el("li", { class: cls }, text));
      $("activity").scrollTop = $("activity").scrollHeight;
    }
    if (["approval.requested", "approval.decided"].includes(event.kind)) renderChatApprovals().catch(() => {});
    if (["task.state_changed", "approval.requested", "task.response", "workflow.paused", "task.interrupted", "task.resume", "task.queued", "task.dequeued", "task.brief", "task.awaiting_input", "task.input_received", "research.bundle", "research.failed", "plan.revised"].includes(event.kind)) {
      refreshConversation();
    }
  };
}

let refreshTimer = null;
function refreshConversation() {
  clearTimeout(refreshTimer);
  refreshTimer = setTimeout(async () => {
    if (!state.conversation) return;
    const data = await api(`/api/conversations/${state.conversation.id}`);
    state.queued = data.queued_task_ids || [];
    setActivity(data.active_task, data.active_task_interrupted, data.active_task_awaiting_input);
    renderMessages(data.messages);
    updateApprovalCount();
    if (state.conversation.title !== data.conversation.title) {
      state.conversation = data.conversation;
      $("view-title").textContent = data.conversation.title;
      loadConversations();
    }
  }, 300);
}

function humanSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function renderAttachments(items) {
  return el("div", { class: "attachments" }, items.map((a) => a.removed_at
    ? el("span", { class: "chip muted" }, `${a.filename} (removed ${a.removed_at.slice(0, 10)})`)
    : a.image
      ? el("a", { href: a.url, target: "_blank", rel: "noopener", title: a.filename },
        el("img", { class: "thumb", src: a.url, alt: a.filename }))
      : el("a", { class: "chip", href: a.url, download: a.filename }, `${a.filename} (${humanSize(a.size_bytes)})`)));
}

// --- composer -----------------------------------------------------------------------

function addPending(files) {
  for (const file of files) state.pending.push({ file, uploaded: null });
  renderPending();
}

function renderPending() {
  const box = $("pending-files");
  box.hidden = !state.pending.length;
  box.replaceChildren(...state.pending.map((p, i) => el("span", { class: "chip" },
    `${p.file.name || "pasted image"} (${humanSize(p.file.size)})`,
    el("button", { type: "button", class: "small", title: "Remove", "aria-label": `Remove ${p.file.name}`,
      onclick: () => removePending(i) }, "x"))));
}

async function removePending(index) {
  const [item] = state.pending.splice(index, 1);
  renderPending();
  if (item?.uploaded) {
    await api(`/api/attachments/${item.uploaded.id}`, { method: "DELETE" }).catch(() => {});
  }
}

async function uploadPending(conversationId) {
  for (const p of state.pending) {
    if (p.uploaded && p.uploadedTo === conversationId) continue;
    const name = p.file.name || `pasted-${Date.now()}.png`;
    const res = await fetch(
      `/api/conversations/${conversationId}/attachments?filename=${encodeURIComponent(name)}`,
      { method: "POST", body: p.file,
        headers: { "X-DevFlow-Client": "web", "Content-Type": p.file.type || "application/octet-stream" } });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(`${name}: ${data.error || data.detail?.[0]?.msg || `HTTP ${res.status}`}`);
    p.uploaded = data;
    p.uploadedTo = conversationId;
  }
  return state.pending.map((p) => p.uploaded.id);
}

async function send(event) {
  event.preventDefault();
  const text = $("prompt").value.trim();
  if (!text) return;
  try {
    if (!state.conversation) {
      state.conversation = await api("/api/conversations", {
        method: "POST", body: { project: state.project || null },
      });
      connectStream(0);
    }
    const attachments = await uploadPending(state.conversation.id);
    const res = await api(`/api/conversations/${state.conversation.id}/messages`, {
      method: "POST",
      body: {
        text, runtime: $("runtime").value, model: $("model").value || null,
        effort: $("effort").value || null, plan: $("plan-first").checked,
        workflow: $("workflow").value || null, inputs: parseInputs($("workflow-inputs").value),
        stepwise: $("plan-first").checked && !$("workflow").value ? $("stepwise").checked : null,
        review: $("plan-first").checked ? $("review-plan").checked : null,
        attachments, mcp_servers: mcpChoice(), after: parseAfter($("after").value),
      },
    });
    $("prompt").value = "";
    $("after").value = "";
    state.pending = [];
    renderPending();
    if (res.queued) toast(`queued (position ${res.position}); it runs after the current task`);
    else if (res.answer) toast("answer sent; the task continues");
    else setActivity(res.task);
    refreshConversation();
    loadConversations();
  } catch (err) {
    toast(err.message);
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

async function loadWorkflows() {
  const select = $("workflow");
  const items = await api(`/api/workflows?runtime=${encodeURIComponent($("runtime").value || "claude-cli")}`);
  state.workflows = Object.fromEntries(items.map((w) => [w.id, w]));
  const current = select.value;
  select.replaceChildren(el("option", { value: "" }, "no workflow"), ...items.map((w) =>
    el("option", { value: w.id, disabled: w.runnable ? null : "disabled",
      title: w.runnable ? w.description : `cannot run: ${w.issues.join("; ")}` },
      `${w.id} v${w.version}${w.runnable ? "" : " (cannot run)"}`)));
  if (state.workflows[current]?.runnable) select.value = current;
  updateWorkflowInputs();
}

function updateWorkflowInputs() {
  const wf = state.workflows?.[$("workflow").value];
  const field = $("workflow-inputs");
  field.hidden = !wf || !wf.inputs.length;
  if (wf && wf.inputs.length) {
    field.placeholder = wf.inputs.map((i) => `${i.name}=...`).join("; ");
    field.title = wf.inputs.map((i) => `${i.name}${i.required ? " (required)" : ""}: ${i.description || ""}`).join("\n");
  } else field.value = "";
}

async function resumeTask() {
  if (!state.activeTask) return;
  try {
    await api(`/api/tasks/${state.activeTask.id}/resume`, { method: "POST" });
    toast("resumed");
    refreshConversation();
  } catch (err) { toast(err.message); }
}

function strandedNote(res) {
  const n = res?.waiting?.length || 0;
  return n ? `; ${n} task(s) that run after it will now fail without running: ${res.waiting.join(", ")}` : "";
}

async function removeQueued(taskId) {
  try {
    const res = await api(`/api/tasks/${taskId}/cancel`, { method: "POST" });
    if (res.waiting?.length) toast(`removed${strandedNote(res)}`);
    refreshConversation();
  } catch (err) { toast(err.message); }
}

async function runQueue() {
  if (!state.conversation) return;
  try {
    await api(`/api/conversations/${state.conversation.id}/queue/run`, { method: "POST" });
    refreshConversation();
  } catch (err) { toast(err.message); }
}

async function cancelTask() {
  if (!state.activeTask) return;
  try {
    const res = await api(`/api/tasks/${state.activeTask.id}/cancel`, { method: "POST" });
    toast(`cancel requested${strandedNote(res)}`);
  } catch (err) { toast(err.message); }
}

async function collectResult(taskId) {
  try {
    const res = await api(`/api/tasks/${taskId}/collect`, { method: "POST", body: {} });
    if (res.status === "not_ready") {
      toast(`no result yet: ${res.branch} has not been pushed`);
    } else {
      toast(`result collected (validation ${res.validation})`);
      refreshConversation();
    }
  } catch (err) { toast(err.message); }
}

// --- approvals ----------------------------------------------------------------------

async function updateApprovalCount() {
  const pending = await api("/api/approvals?state=pending");
  const badge = $("approval-count");
  badge.textContent = pending.length;
  badge.hidden = pending.length === 0;
  return pending;
}

function approvalCard(a, done) {
  const note = el("input", { type: "text", placeholder: "note (optional)", "aria-label": "Note" });
  const label = a.resolution_hint?.remember_label;
  const decide = (approve, forTask) => async () => {
    try {
      await api(`/api/approvals/${a.id}/decision`, { method: "POST", body: { approve, for_task: Boolean(forTask), note: note.value || null } });
    } catch (err) { toast(err.message); }
    done();
  };
  return el("div", { class: "card approval" },
    el("h3", {}, a.resolution_hint?.inline ? `Claude is waiting: ${a.target}` : `${a.category}: ${a.target}`),
    el("pre", {}, a.description),
    el("div", { class: "muted" }, a.consequences),
    el("div", { class: "muted" }, `task ${a.task_id} - requested ${a.requested_at.slice(0, 19).replace("T", " ")}`),
    el("div", { class: "actions" }, note,
      el("button", { class: "primary", type: "button", onclick: decide(true) }, "Approve"),
      label ? el("button", { type: "button", onclick: decide(true, true) }, label) : null,
      el("button", { class: "danger", type: "button", onclick: decide(false) }, "Deny")));
}

// The open conversation's questions, right where the work is followed.
async function renderChatApprovals() {
  const box = $("chat-approvals");
  const taskId = state.activeTask?.id;
  const items = taskId ? await api(`/api/approvals?state=pending&task_id=${encodeURIComponent(taskId)}`) : [];
  if (taskId !== state.activeTask?.id) return;
  const known = new Set([...box.children].map((n) => n.dataset.id));
  const now = new Set(items.map((a) => a.id));
  for (const node of [...box.children]) if (!now.has(node.dataset.id)) node.remove();
  for (const a of items.reverse()) {
    if (known.has(a.id)) continue; // keep a note the user is typing
    const card = approvalCard(a, async () => {
      updateApprovalCount();
      await renderChatApprovals();
      // A run that ended to ask goes on once its last question is answered.
      if (!a.resolution_hint?.inline && box.hidden && state.activeTask?.id === taskId) {
        api(`/api/tasks/${taskId}/resume`, { method: "POST" }).then(refreshConversation).catch((e) => toast(e.message));
      }
    });
    card.dataset.id = a.id;
    box.append(card);
  }
  box.hidden = items.length === 0;
  if (items.some((a) => a.resolution_hint?.inline)) $("activity-label").textContent = "Waiting for your approval";
  else if ($("activity-label").textContent === "Waiting for your approval") $("activity-label").textContent = "Running";
  if (items.length) box.scrollIntoView({ block: "nearest" });
}

async function renderApprovals() {
  const view = $("view-approvals");
  const pending = await updateApprovalCount();
  const waiting = await api("/api/approvals?state=approved");
  const denied = await api("/api/approvals?state=denied");
  const cards = pending.map((a) => approvalCard(a, renderApprovals));
  const resumable = new Set([...waiting, ...denied].map((a) => a.task_id));
  const pendingTasks = new Set(pending.map((a) => a.task_id));
  const resumeCards = [];
  for (const taskId of resumable) {
    if (pendingTasks.has(taskId)) continue;
    const info = await api(`/api/tasks/${taskId}`);
    if (info.task.state !== "awaiting_approval") continue;
    resumeCards.push(el("div", { class: "card" },
      el("h3", {}, info.task.title),
      el("div", { class: "muted" }, `All approvals for ${taskId} are decided.`),
      el("div", { class: "actions" },
        el("button", { class: "primary", onclick: async () => {
          try {
            await api(`/api/tasks/${taskId}/resume`, { method: "POST" });
            toast("resumed");
            if (info.task.conversation_id) openConversation(info.task.conversation_id);
          } catch (err) { toast(err.message); }
        } }, "Resume task"),
        el("button", { class: "danger", onclick: async () => {
          const res = await api(`/api/tasks/${taskId}/cancel`, { method: "POST" }).catch((e) => toast(e.message));
          if (res?.waiting?.length) toast(`cancelled${strandedNote(res)}`);
          renderApprovals();
        } }, "Cancel task"))));
  }
  view.replaceChildren(
    el("h2", {}, "Pending approvals"),
    ...(cards.length ? cards : [el("p", { class: "muted" }, "Nothing waiting for approval.")]),
    ...(resumeCards.length ? [el("h2", {}, "Ready to resume"), ...resumeCards] : []));
}

// --- experience ---------------------------------------------------------------------

async function renderExperience() {
  const view = $("view-experience");
  const candidates = await api("/api/experience?status=candidate");
  const validated = await api("/api/experience?status=validated");
  const card = (r, actions) => el("div", { class: "card" },
    el("h3", {}, r.statement),
    el("div", { class: "muted" }, `${r.kind}, ${r.scope}, confidence ${r.confidence.toFixed(1)}, from task ${r.provenance.task_id || "-"}`),
    el("pre", {}, (r.evidence || []).join("\n")),
    el("div", { class: "actions" }, actions));
  const candidateCards = candidates.map((r) => {
    const scope = el("select", {}, ["", "project", "task", "domain", "global"].map((s) =>
      el("option", { value: s }, s || "keep scope")));
    return card(r, [scope,
      el("button", { class: "primary", onclick: async () => {
        await api(`/api/experience/${r.id}/promote`, { method: "POST", body: { scope: scope.value || null } })
          .catch((e) => toast(e.message));
        renderExperience();
      } }, "Validate"),
      el("button", { class: "danger", onclick: async () => {
        const reason = prompt("Why reject this lesson?");
        if (!reason) return;
        await api(`/api/experience/${r.id}/reject`, { method: "POST", body: { reason } }).catch((e) => toast(e.message));
        renderExperience();
      } }, "Reject")]);
  });
  const validatedCards = validated.map((r) => card(r, [
    el("button", { class: "danger small", onclick: async () => {
      const reason = prompt("Why is this no longer valid?");
      if (!reason) return;
      await api(`/api/experience/${r.id}/invalidate`, { method: "POST", body: { reason } }).catch((e) => toast(e.message));
      renderExperience();
    } }, "Invalidate")]));
  view.replaceChildren(
    el("h2", {}, "Candidate lessons"),
    el("p", { class: "muted" }, "Lessons proposed by completed tasks. Only validated lessons are used as context for later tasks."),
    ...(candidateCards.length ? candidateCards : [el("p", { class: "muted" }, "No candidates.")]),
    el("h2", {}, "Validated"),
    ...(validatedCards.length ? validatedCards : [el("p", { class: "muted" }, "None yet.")]));
}

// --- projects and runtimes -------------------------------------------------------------

const POLICY_LABELS = {
  ask: "ask before every tool",
  read: "run tools that only read, ask for the rest",
  all: "run every tool without asking",
};
const SCRIPT_POLICY_LABELS = { ask: "ask before every script", all: "run scripts without asking" };

async function renderProjects() {
  const view = $("view-projects");
  const projects = await loadProjects();
  const apps = await api("/api/apps");
  const name = el("input", { type: "text", placeholder: "name", required: "required" });
  const path = el("input", { type: "text", placeholder: "folder path on this computer" });
  const instructions = el("textarea", { rows: 3, placeholder: "project instructions (optional)" });
  const form = el("form", { class: "card", onsubmit: async (e) => {
    e.preventDefault();
    try {
      await api("/api/projects", { method: "POST", body: { name: name.value, path: path.value || null, instructions: instructions.value } });
      renderProjects();
    } catch (err) { toast(err.message); }
  } }, el("h3", {}, "Add project"), name, path, instructions, el("button", { class: "primary", type: "submit" }, "Add"));
  const caps = await api("/api/capabilities");
  view.replaceChildren(form, ...projects.map((p) => el("div", { class: "card" },
    el("h3", {}, p.name), el("div", { class: "muted" }, p.root_path || "no folder"),
    p.instructions ? el("pre", {}, p.instructions) : null,
    ...p.checks.map((c) => el("div", { class: "muted", title: "DevFlow runs this itself after work in this project (set with devflow project set-check)" },
      `check ${c.name}: ${c.command.join(" ")} (timeout ${c.timeout_seconds}s)`)),
    renderProfile(p),
    renderCapabilities(p, caps.filter((c) => c.project_id === p.id), apps))));
}

// Roblox Studio and Maya: what to do in the application, then one button that writes the
// project's .mcp.json, approves the server and tries the connection.
function renderConnect(project, apps) {
  const body = el("div", { class: "connect", hidden: "hidden" });
  const show = (app) => {
    body.hidden = false;
    const entry = el("textarea", { rows: 6, placeholder: "the mcp.json entry copied in Maya", spellcheck: "false" });
    const port = el("input", { type: "number", placeholder: "port (7002)", min: "1024", max: "65535" });
    const replace = el("input", { type: "checkbox" });
    const result = el("div", { class: "muted", role: "status" });
    const go = el("button", { class: "small primary", type: "button", onclick: async () => {
      go.disabled = true;
      result.textContent = "Connecting...";
      try {
        const done = await api(`/api/projects/${project.id}/connect`, { method: "POST", body: {
          app: app.id, entry: app.needs_entry ? entry.value : null, port: Number(port.value) || null, replace: replace.checked,
        } });
        toast(done.test?.ready ? `${app.title} connected` : `${app.title} saved, but not connected yet`);
        renderProjects();
      } catch (err) { result.textContent = err.message; go.disabled = false; }
    } }, "Connect");
    body.replaceChildren(...[
      el("strong", {}, app.title), el("div", { class: "muted" }, app.summary),
      el("ol", { class: "facts" }, ...app.steps.map((s) => el("li", {}, s))),
      app.needs_entry ? entry : null,
      app.id === "maya-scripts" ? port : null,
      el("label", { class: "muted" }, replace, ` replace an entry named ${app.server} that I wrote myself`),
      el("div", { class: "actions" }, go, el("a", { href: app.docs, target: "_blank", rel: "noreferrer noopener" }, "documentation")),
      result].filter(Boolean));
  };
  return [el("div", { class: "actions" }, ...apps.map((a) => el("button", {
    class: "small", type: "button", onclick: () => show(a),
    ...(a.supported_here ? {} : { disabled: "disabled", title: "not available on this operating system" }),
  }, `Connect ${a.title}`))), body];
}

function renderProbe(c) {
  if (!c.enabled) return null;
  if (!c.probe) return el("div", { class: "muted" }, "never tested");
  const when = c.probed_at.slice(0, 16).replace("T", " ");
  const p = c.probe;
  if (!p.ok) return el("div", { class: "err" }, `not connected (${when}): ${p.error}`);
  if (p.call_failed) return el("div", { class: "err" }, `the application is not ready (${when}): ${p.call_text || "no details"}`);
  const names = p.tools.map((t) => `${t.name}${t.read_only === true ? " (reads)" : ""}`).join(", ");
  return el("details", {}, el("summary", {}, `connected (${when}), ${p.tools.length} tools`), el("div", { class: "muted" }, names || "none"));
}

// What DevFlow read from the project's files; it goes into the context of runs here.
// Suggested checks are shown, not set: only the CLI sets a check command.
function renderProfile(project) {
  const box = el("div", { class: "caps" }, el("h4", {}, "Files and tools"));
  if (project.root_path) {
    box.append(el("button", { class: "small", onclick: async () => {
      try { await api(`/api/projects/${project.id}/inspect`, { method: "POST", body: {} }); renderProjects(); } catch (err) { toast(err.message); }
    } }, "Inspect"));
  }
  const p = project.profile;
  if (!p) { box.append(el("div", { class: "muted" }, "not inspected")); return box; }
  box.append(el("div", { class: "muted" }, `${p.kinds.join(", ") || "nothing recognized"} (inspected ${p.inspected_at.slice(0, 16).replace("T", " ")})`));
  if (p.facts.length) box.append(el("ul", { class: "facts" }, ...p.facts.map((f) => el("li", {}, f))));
  if (p.tools.length) {
    box.append(el("div", { class: "muted" }, "Tools here: " + p.tools.map((t) => {
      const state = t.version && t.version.toLowerCase().startsWith(t.name) ? t.version : `${t.name} ${t.version || (t.path ? "installed" : "not installed")}`;
      return `${state}${t.pinned ? ` (pinned ${t.pinned})` : ""}`;
    }).join("; ")));
  }
  for (const c of p.suggested_checks) {
    box.append(el("div", { class: "muted", title: c.reason }, "suggested check: ",
      el("code", {}, `devflow project set-check ${project.name} --name ${c.name} -- ${c.command.join(" ")}`)));
  }
  for (const w of p.warnings) box.append(el("div", { class: "muted err" }, w));
  return box;
}

// MCP servers from the project's .mcp.json. Nothing runs until approved here or
// with `devflow capability approve`; an edited definition needs approval again.
function renderCapabilities(project, caps, apps) {
  const act = (path, body) => async () => {
    try { await api(path, { method: "POST", body }); renderProjects(); } catch (err) { toast(err.message); }
  };
  const box = el("div", { class: "caps" }, el("h4", {}, "MCP servers"));
  if (project.root_path) {
    box.append(...renderConnect(project, apps));
    box.append(el("button", { class: "small", onclick: act(`/api/projects/${project.id}/capabilities/scan`) }, "Scan .mcp.json"));
  }
  if (!caps.length) box.append(el("div", { class: "muted" }, "none recorded"));
  for (const c of caps) {
    const s = c.summary || {};
    const what = s.command ? [s.command, ...(s.args || [])].join(" ") : (s.url || c.transport);
    const state = !c.present ? `${c.status} (missing)` : c.enabled ? "approved (enabled)" : c.status;
    const details = [`${c.transport}${s.executable ? ", runs a local program" : ""}`];
    if (s.package) details.push(`package ${s.package}${s.package_pinned ? "" : " (not pinned)"}`);
    if (s.env_names?.length) details.push(`env: ${s.env_names.join(", ")}`);
    if (s.header_names?.length) details.push(`headers: ${s.header_names.join(", ")}`);
    if (c.status_reason) details.push(c.status_reason);
    const buttons = [];
    if (c.present && !c.enabled) buttons.push(el("button", { class: "small primary", onclick: act(`/api/capabilities/${c.id}/approve`, {}) }, "Approve"));
    if (c.enabled) {
      const test = el("button", { class: "small", onclick: async () => {
        test.disabled = true;
        test.textContent = "Testing...";
        await act(`/api/capabilities/${c.id}/test`)();
        test.disabled = false;
        test.textContent = "Test";
      } }, "Test");
      buttons.push(test);
      const labels = c.name === "devflow_maya" ? SCRIPT_POLICY_LABELS : POLICY_LABELS;
      const policy = el("select", { "aria-label": `What tasks may do with ${c.name}` },
        ...Object.entries(labels).map(([value, label]) => el("option", { value, ...(value === c.tool_policy ? { selected: "selected" } : {}) }, label)));
      policy.addEventListener("change", () => act(`/api/capabilities/${c.id}/policy`, { policy: policy.value })());
      buttons.push(policy);
      buttons.push(el("button", { class: "small", onclick: act(`/api/capabilities/${c.id}/disable`, {}) }, "Disable"));
    }
    if (c.status !== "rejected") buttons.push(el("button", { class: "small danger", onclick: act(`/api/capabilities/${c.id}/reject`, { reason: "rejected in the web UI" }) }, "Reject"));
    box.append(el("div", { class: "cap" },
      el("div", {}, el("strong", {}, c.name), ` - ${state}`),
      el("code", {}, what),
      el("div", { class: "muted" }, details.join("; ")),
      renderProbe(c),
      el("div", { class: "actions" }, ...buttons)));
  }
  return box;
}

async function renderRuntimes() {
  const view = $("view-runtimes");
  view.replaceChildren(el("p", { class: "muted" }, "Probing runtimes..."));
  const [status, checks] = await Promise.all([api("/api/status?refresh=true"), api("/api/doctor")]);
  state.status = status;
  view.replaceChildren(el("div", { class: "card" }, el("h3", {}, "Setup check"),
    ...checks.map((c) => el("div", { class: c.level === "ok" ? "muted" : "err" },
      `${c.level === "ok" ? "OK" : c.level === "warning" ? "Warning" : "Problem"} - ${c.name}: ${c.detail}${c.fix ? ` Fix: ${c.fix}` : ""}`))),
    ...status.runtimes.map((r) => el("div", { class: "card" },
    el("h3", {}, `${r.name} - ${r.available ? "available" : "unavailable"}`),
    el("div", {}, r.detail),
    el("div", { class: "muted" }, `version ${r.version || "-"}; billing: ${r.capabilities.billing}`),
    el("div", { class: "muted" }, `streaming ${r.capabilities.streaming}, approvals ${r.capabilities.approvals}, results ${r.capabilities.result_retrieval}`),
    ...r.capabilities.notes.map((n) => el("div", { class: "muted" }, n)),
    ...r.warnings.map((w) => el("div", { class: "note" }, w)))),
    el("p", { class: "muted" }, `Model table from ${status.models.source} (${status.models.date}).`));
}

// --- wiring -------------------------------------------------------------------------

function init() {
  $("composer").addEventListener("submit", send);
  $("prompt").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) $("composer").requestSubmit();
  });
  $("attach").addEventListener("click", () => $("attach-input").click());
  $("attach-input").addEventListener("change", (e) => { addPending(e.target.files); e.target.value = ""; });
  $("prompt").addEventListener("paste", (e) => {
    const files = [...(e.clipboardData?.files || [])];
    if (files.length) { e.preventDefault(); addPending(files); }
  });
  $("search-form").addEventListener("submit", (e) => runSearch(e).catch((err) => toast(err.message)));
  $("search").addEventListener("input", (e) => { if (!e.target.value) { $("search-results").hidden = true; } });
  $("cancel-task").addEventListener("click", cancelTask);
  $("resume-task").addEventListener("click", resumeTask);
  $("run-queue").addEventListener("click", runQueue);
  $("new-chat").addEventListener("click", () => {
    state.conversation = null;
    state.thread = null;
    loadMcpChoices().catch((err) => toast(err.message));
    if (state.source) state.source.close();
    renderMessages([]);
    setActivity(null);
    show("chat");
    loadConversations();
    $("prompt").focus();
  });
  $("project-filter").addEventListener("change", (e) => {
    state.project = e.target.value;
    loadConversations();
    if (!state.conversation) loadMcpChoices().catch((err) => toast(err.message));
  });
  $("runtime").addEventListener("change", updateOptionNote);
  $("runtime").addEventListener("change", () => loadWorkflows().catch((err) => toast(err.message)));
  $("workflow").addEventListener("change", () => { updateWorkflowInputs(); updatePlanOptions(); });
  $("plan-first").addEventListener("change", updatePlanOptions);
  $("model").addEventListener("change", updateOptionNote);
  $("effort").addEventListener("change", updateOptionNote);
  $("open-sidebar").addEventListener("click", () => $("sidebar").classList.add("open"));
  $("close-sidebar").addEventListener("click", () => $("sidebar").classList.remove("open"));
  document.querySelectorAll("[data-view]").forEach((b) => b.addEventListener("click", () => show(b.dataset.view)));
  Promise.all([loadStatus(), loadProjects()]).then(async () => {
    await loadWorkflows().catch((err) => toast(err.message));
    await loadConversations();
    updateApprovalCount();
    const id = location.hash.slice(1);
    if (id) openConversation(id).catch(() => renderMessages([]));
    else renderMessages([]);
  }).catch((err) => toast(err.message));
}

// --- notifications (MOB-003) -------------------------------------------------------

const NOTICE_LABELS = {
  completed: "Task finished", failed: "Task failed", cancelled: "Task cancelled",
  approval: "Approval needed", question: "Question for you", paused: "Workflow paused",
};

function setNotify(on) {
  $("notify").setAttribute("aria-pressed", on ? "true" : "false");
  if (state.notices) { state.notices.close(); state.notices = null; }
  if (!on) return;
  // Start from now: notices for events before this page opened are not shown.
  const source = new EventSource("/api/notices/stream");
  state.notices = source;
  source.onmessage = (msg) => showNotice(JSON.parse(msg.data));
}

function showNotice(notice) {
  // The open conversation already shows its own events while the page is visible.
  if (!document.hidden && state.conversation && state.conversation.id === notice.conversation_id) return;
  const title = `DevFlow: ${NOTICE_LABELS[notice.kind] || notice.kind}`;
  const body = `${notice.title}: ${notice.text}`;
  const n = new Notification(title, { body, tag: `${notice.task_id}:${notice.kind}` });
  n.onclick = () => {
    window.focus();
    if (notice.conversation_id) openConversation(notice.conversation_id).catch((err) => toast(err.message));
    n.close();
  };
}

async function toggleNotify() {
  if (!("Notification" in window)) {
    toast("This browser cannot show notifications");
    return;
  }
  const on = $("notify").getAttribute("aria-pressed") !== "true";
  if (on && Notification.permission !== "granted") {
    const answer = await Notification.requestPermission();
    if (answer !== "granted") {
      toast("Notifications are blocked for this page in the browser settings");
      return;
    }
  }
  localStorage.setItem("devflow.notify", on ? "1" : "0");
  setNotify(on);
}

$("notify").addEventListener("click", () => toggleNotify().catch((err) => toast(err.message)));
if (localStorage.getItem("devflow.notify") === "1" && "Notification" in window
    && Notification.permission === "granted") {
  setNotify(true);
}

init();
