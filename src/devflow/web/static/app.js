// DevFlow local chat UI: navigation, preferences, notifications and wiring.
// All server text is inserted as text nodes, never as HTML.
"use strict";

const VIEWS = {
  chat: null, skills: renderSkills, repertoire: renderRepertoire, approvals: renderApprovals, experience: renderExperience,
  projects: renderProjects, runtimes: renderRuntimes, settings: renderSettings, phone: renderPhone,
};

function show(view) {
  state.view = view;
  stopSound();
  for (const name of Object.keys(VIEWS)) $(`view-${name}`).hidden = name !== view;
  for (const b of document.querySelectorAll("[data-view]")) {
    if (b.dataset.view === view) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  }
  setSidebar(false);
  updateTitle();
  updateSetupNote();
  if (VIEWS[view]) Promise.resolve(VIEWS[view]()).catch(report);
}

function updateTitle() {
  const chat = state.view === "chat";
  const title = chat ? state.conversation?.title || t("nav.new_chat") : t(`view.${state.view}`);
  $("view-title").textContent = title;
  document.title = chat && !state.conversation ? "DevFlow" : `${title} - DevFlow`;
  const project = chat ? projectName(currentProject()) : "";
  $("view-project").hidden = !project;
  $("view-project").textContent = project;
  for (const id of ["rename-chat", "delete-chat"]) $(id).hidden = !(chat && state.conversation);
}

async function renameConversation() {
  const { id, title } = state.conversation;
  const wanted = await askText({ title: t("nav.rename"), label: t("nav.rename_label"), ok: t("common.save"), value: title });
  if (!wanted || wanted === title) return;
  const changed = await api(`/api/conversations/${id}`, { method: "PATCH", body: { title: wanted } });
  if (state.conversation?.id === id) state.conversation = changed;
  updateTitle();
  await loadConversations();
}

async function deleteConversation() {
  const { id, title } = state.conversation;
  if (!(await askConfirm({ title: t("nav.delete"), text: t("nav.delete_text", { title }), ok: t("nav.delete_ok"), danger: true }))) return;
  await api(`/api/conversations/${id}`, { method: "DELETE" });
  if (state.conversation?.id === id) newConversation();
  await loadConversations();
  toast(t("nav.deleted"));
}

function setSidebar(open) {
  $("sidebar").classList.toggle("open", open);
  $("scrim").hidden = !open;
}

async function loadStatus() {
  state.status = await api("/api/status");
  fillOptions();
  $("stepwise").checked = Boolean(state.status.planning?.stepwise);
  $("review-plan").checked = Boolean(state.status.planning?.review);
  updatePlanOptions();
  updateOptionNote();
  renderUsage(state.status.plan_usage);
  renderSlots(state.status.execution);
}

async function loadAreas() {
  state.areas = await api("/api/areas").catch(() => []); // an older server does not have them
  fillOptions();
}

// --- preferences: theme and language ---------------------------------------------------

async function syncPreferences() {
  try {
    if (Prefs.set(await api("/api/preferences"))) redraw();
  } catch { /* the browser's own copy is used */ }
}

function changePreferences(change) {
  const before = Prefs.language();
  if (!Prefs.set(change)) return;
  if (Prefs.language() !== before) redraw(); else updateThemeToggle();
  api("/api/preferences", { method: "PUT", body: change }).catch((err) => { if (err.status !== 404) report(err); });
}

function updateThemeToggle() {
  const next = Prefs.theme() === "dark" ? "light" : "dark";
  $("theme-icon").setAttribute("href", next === "dark" ? "#i-moon" : "#i-sun");
  $("theme-toggle").title = t(`theme.to_${next}`);
  $("theme-toggle").setAttribute("aria-label", t(`theme.to_${next}`));
  const chosen = document.querySelector(`#view-settings input[name="theme"][value="${Prefs.values.theme}"]`);
  if (chosen) chosen.checked = true;
}

// Everything visible again in the chosen language, without losing what the user typed.
function redraw() {
  translatePage();
  updateThemeToggle();
  updateSendHint();
  setActivityOpen(!$("activity-log").hidden);
  setConnection(state.connection || "");
  updateTitle();
  fillProjects();
  renderConversations();
  fillOptions();
  fillWorkflows();
  updateOptionNote();
  loadMcpChoices().catch(() => {});
  renderPending();
  if (state.status) { renderUsage(state.status.plan_usage); renderSlots(state.status.execution); }
  updateSetupNote();
  renderClaudeUpdate();
  if (state.activity) setActivity(state.activeTask, state.activity.interrupted, state.activity.awaiting);
  redrawLog();
  if (state.ready) renderMessages(state.lastMessages || []);
  if (state.view !== "chat") show(state.view);
}

// --- notifications (MOB-003) -----------------------------------------------------------

function setNotify(on) {
  $("notify").setAttribute("aria-pressed", on ? "true" : "false");
  if (state.notices) { state.notices.stop(); state.notices = null; }
  if (!on) return;
  let open = true;
  let source = null;
  let release = () => {};
  const listen = () => {
    if (!open) return null;
    // Start from now: notices for events before this page opened are not shown.
    source = new EventSource("/api/notices/stream");
    source.onmessage = (msg) => showNotice(JSON.parse(msg.data));
    return new Promise((done) => { release = done; });
  };
  state.notices = { stop() { open = false; source?.close(); release(); } };
  // One window listens for all of them; the next one takes over when it closes.
  if (navigator.locks) navigator.locks.request("devflow.notices", listen).catch(() => {});
  else listen();
}

function showNotice(notice) {
  // The open conversation already shows its own events while the page is visible.
  if (!document.hidden && state.conversation && state.conversation.id === notice.conversation_id) return;
  // The label already says what kind of notice it is.
  const detail = ["approval", "question", "paused"].includes(notice.kind)
    ? `: ${notice.text.replace(/^(needs your approval|waiting for your answer|paused at)\b:?\s*/, "")}` : "";
  const n = new Notification(`DevFlow: ${label("notice", notice.kind)}`, {
    body: `${notice.title}${detail}`, tag: `${notice.task_id}:${notice.kind}` });
  n.onclick = () => {
    window.focus();
    if (notice.conversation_id) openConversation(notice.conversation_id).catch(report);
    n.close();
  };
}

async function toggleNotify() {
  if (!("Notification" in window)) { toast(t("notify.unsupported")); return; }
  const on = $("notify").getAttribute("aria-pressed") !== "true";
  if (on && Notification.permission !== "granted") {
    const answer = await Notification.requestPermission();
    if (answer !== "granted") { toast(t("notify.blocked")); return; }
  }
  local.set("notify", on ? "1" : "0");
  setNotify(on);
  toast(on ? t("notify.on") : t("notify.off"));
}

// --- wiring ----------------------------------------------------------------------------

function wireComposer() {
  $("composer").addEventListener("submit", send);
  $("prompt").addEventListener("keydown", (e) => {
    if (e.key !== "Enter" || e.isComposing) return;
    if (e.altKey && canSendLive()) { send(e, { queue: true }); return; }
    if (e.ctrlKey || e.metaKey || (sendsOnEnter() && !e.shiftKey)) { e.preventDefault(); $("composer").requestSubmit(); }
  });
  $("send-queue").addEventListener("click", (e) => { if ($("composer").reportValidity()) send(e, { queue: true }); });
  $("mode").addEventListener("change", () => changeMode().catch(report));
  $("go-on").addEventListener("change", () => changeLimit($("go-on").checked ? Number(local.get("windows")) || 3 : 1).catch(report));
  $("windows").addEventListener("change", () => changeLimit(Number($("windows").value)).catch(report));
  $("prompt").addEventListener("input", fitPrompt);
  $("prompt").addEventListener("paste", (e) => {
    const files = [...(e.clipboardData?.files || [])];
    if (files.length) { e.preventDefault(); addPending(files); }
  });
  $("attach").addEventListener("click", () => $("attach-input").click());
  $("attach-input").addEventListener("change", (e) => { addPending(e.target.files); e.target.value = ""; });
  const chat = $("view-chat");
  chat.addEventListener("dragover", (e) => {
    if ([...(e.dataTransfer?.types || [])].includes("Files")) { e.preventDefault(); chat.classList.add("dropping"); }
  });
  chat.addEventListener("dragleave", (e) => { if (!chat.contains(e.relatedTarget)) chat.classList.remove("dropping"); });
  chat.addEventListener("drop", (e) => {
    chat.classList.remove("dropping");
    if (e.dataTransfer?.files.length) { e.preventDefault(); addPending(e.dataTransfer.files); }
  });
}

function wireOptions() {
  $("options-toggle").addEventListener("click", () => setOptionsOpen($("options").hidden));
  $("options-close").addEventListener("click", () => { setOptionsOpen(false); $("options-toggle").focus(); });
  document.addEventListener("pointerdown", (e) => {
    if (!$("options").hidden && !$("options").contains(e.target) && !$("options-toggle").contains(e.target)) setOptionsOpen(false);
  });
  $("runtime").addEventListener("change", updateOptionNote);
  $("runtime").addEventListener("change", updateSetupNote);
  $("runtime").addEventListener("change", () => loadWorkflows().catch(report));
  $("workflow").addEventListener("change", () => { updateWorkflowInputs(); updatePlanOptions(); });
  $("plan-first").addEventListener("change", updatePlanOptions);
  $("model").addEventListener("change", () => { local.set("model", $("model").value); updateOptionNote(); });
  $("effort").addEventListener("change", () => { local.set("effort", $("effort").value); updateOptionNote(); });
  $("advice").addEventListener("change", () => local.set("advice", $("advice").value));
  $("suggest-skills").checked = local.get("skills", "1") !== "0";
  $("suggest-skills").addEventListener("change", (e) => local.set("skills", e.target.checked ? "1" : "0"));
  $("options").addEventListener("input", updateOptionCount);
}

function wireSidebar() {
  $("search-form").addEventListener("submit", (e) => runSearch(e).catch(report));
  $("search").addEventListener("input", (e) => { if (!e.target.value) $("search-results").hidden = true; });
  $("new-chat").addEventListener("click", newConversation);
  $("rename-chat").addEventListener("click", () => renameConversation().catch(report));
  $("delete-chat").addEventListener("click", () => deleteConversation().catch(report));
  $("add-project").addEventListener("click", () => { state.addingProject = true; show("projects"); });
  $("project-filter").addEventListener("change", (e) => {
    chooseProject(e.target.value);
    loadConversations().then(() => { if (!state.conversation) renderMessages([]); }).catch(report);
    if (!state.conversation) loadMcpChoices().catch(report);
    updateTitle();
    if (state.view !== "chat") show(state.view); else loadSkillCount().catch(() => {});
  });
  $("open-sidebar").addEventListener("click", () => setSidebar(true));
  $("close-sidebar").addEventListener("click", () => setSidebar(false));
  $("scrim").addEventListener("click", () => setSidebar(false));
  $("theme-toggle").addEventListener("click", () => changePreferences({ theme: Prefs.theme() === "dark" ? "light" : "dark" }));
  document.querySelectorAll("[data-view]").forEach((b) => b.addEventListener("click", () => show(b.dataset.view)));
}

function init() {
  translatePage();
  updateThemeToggle();
  updateSendHint();
  updateTitle();
  setActivityOpen(local.get("activity") === "open");
  followEnd();
  wireComposer();
  wireOptions();
  wireSidebar();
  Prefs.onSystemTheme(updateThemeToggle);
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || document.querySelector("dialog[open]")) return;
    if (!$("options").hidden) { setOptionsOpen(false); $("options-toggle").focus(); } else setSidebar(false);
  });
  $("activity-toggle").addEventListener("click", () => setActivityOpen($("activity-log").hidden));
  $("cancel-task").addEventListener("click", () => cancelTask().catch(report));
  $("resume-task").addEventListener("click", () => resumeTask().catch(report));
  $("run-queue").addEventListener("click", () => runQueue().catch(report));
  $("notify").addEventListener("click", () => toggleNotify().catch(report));
  if (local.get("notify") === "1" && "Notification" in window && Notification.permission === "granted") setNotify(true);
  setActivity(null);
  watchVisibility();
  watchClaudeUpdate();
  syncPreferences();
  Promise.all([loadStatus(), loadProjects(), loadAreas()]).then(async () => {
    await loadWorkflows().catch(report);
    restoreProject();
    await loadConversations();
    state.ready = true;
    updateApprovalCount().catch(() => {});
    loadSkillCount().catch(() => {});
    const id = location.hash.slice(1);
    if (id) await openConversation(id).catch(() => renderMessages([]));
    else renderMessages([]);
    updateSetupNote();
    updateTitle();
  }).catch(report);
}

init();
