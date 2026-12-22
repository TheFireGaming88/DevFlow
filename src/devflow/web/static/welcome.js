// The first screens: getting ready (Claude Code, a project, connections) and the start
// of a new conversation with examples to try.
"use strict";

const EXAMPLES = [
  { key: "example.code", icon: "code" }, { key: "example.roblox", icon: "game" },
  { key: "example.maya", icon: "cube" }, { key: "example.ui", icon: "layout" },
];

// Someone new is guided while there is no project, and on until the first conversation.
function needsWelcome() {
  if (state.conversation || !state.ready) return false;
  return !state.projects.length || Boolean(state.guided && !state.conversations?.length);
}

function exampleButtons() {
  return el("div", { class: "examples" }, EXAMPLES.map((x) => el("button", { type: "button", class: "example", onclick: () => {
    $("prompt").value = t(x.key);
    fitPrompt();
    $("prompt").focus();
  } }, icon(x.icon), el("span", { class: "eyebrow" }, t(`${x.key}_title`)), el("span", {}, t(x.key)))));
}

function renderStart() {
  const project = projectName(currentProject());
  return el("div", { class: "start-page" },
    logo(),
    el("h2", {}, project ? t("start.title_project", { name: project }) : t("start.title")),
    muted(t("start.text")),
    !project && state.projects.length ? projectChoice() : null,
    exampleButtons());
}

// Nothing is chosen above the conversations: say where the work would go, and offer to choose.
function projectChoice() {
  return el("div", { class: "start-projects" }, el("p", {}, t("start.which_project")),
    el("div", { class: "actions" }, state.projects.slice(0, 6).map((p) => button(p.name, () => {
      chooseProject(p.id);
      loadConversations().catch(report);
      loadMcpChoices().catch(report);
      loadSkillCount().catch(() => {});
      updateTitle();
      renderMessages([]);
    }, { icon: "folder" }))));
}

// --- Claude Code: installed and signed in? --------------------------------------------

const claudeRuntime = () => state.status?.runtimes.find((r) => r.name === "claude-cli");

function claudeState() {
  const checks = (state.doctor || []).filter((c) => c.name === "Claude Code");
  const runtime = claudeRuntime();
  if (!state.doctor && !runtime) return "checking";
  if (checks.length ? checks.some((c) => c.level === "problem") : !runtime?.available) {
    return { signed_out: "login", outdated: "outdated", no_answer: "no_answer" }[runtime?.problem] || "install";
  }
  return "ready";
}

const claudeText = (now) => ({
  ready: () => t("setup.ready_text", { v: claudeRuntime()?.version || "" }),
  login: () => t("setup.login_text"),
  outdated: () => t("setup.outdated_text", { v: claudeRuntime()?.version || "" }),
  no_answer: () => t("setup.no_answer_text"),
}[now] || (() => t("setup.missing_text")))();

function setupButtons(again) {
  const status = el("div", { class: "setup-status", role: "status" });
  const now = claudeState();
  const run = (action) => async () => {
    const res = await post("/api/setup/claude", { action });
    status.replaceChildren(...[
      el("p", {}, res.started ? t(`setup.${action}_started`) : t("setup.by_hand")),
      res.detail ? muted(res.detail) : null,
      !res.started && res.command ? el("div", { class: "command" }, el("code", {}, res.command), button(t("common.copy"), () => copyText(res.command), { icon: "copy" })) : null,
    ].filter(Boolean));
  };
  // A sign-in can end while Claude Code still counts it as there, so it stays within reach.
  if (now === "ready") return [el("div", { class: "actions" }, button(t("setup.login_again"), run("login"), { kind: "quiet" })), status];
  return [el("div", { class: "actions" },
    button(t(now === "outdated" ? "setup.update" : "setup.install"), run("install"), { small: false, kind: ["install", "outdated"].includes(now) ? "primary" : "", icon: "download" }),
    button(t("setup.login"), run("login"), { small: false, kind: now === "login" ? "primary" : "", icon: "check" }),
    button(t("setup.again"), again, { small: false, kind: now === "no_answer" ? "primary" : "quiet", icon: "refresh" })), status];
}

// The card on the System page.
function claudeCard(again) {
  const now = claudeState();
  const ready = now === "ready";
  return el("div", { class: `card claude ${ready ? "" : "attention"}` },
    el("div", { class: "card-head" }, icon(ready ? "check" : "warn"), el("h3", {}, "Claude Code"), chip(t(`setup.state_${now}`), ready ? "good" : "bad")),
    muted(claudeText(now)), setupButtons(again));
}

async function checkClaude() {
  const [status, checks] = await Promise.all([api("/api/status?refresh=true"), api("/api/doctor")]);
  state.status = status;
  state.doctor = checks;
  fillOptions();
  updateSetupNote();
}

function updateSetupNote() {
  const box = $("setup-note");
  const runtime = claudeRuntime();
  const needed = Boolean(state.status && !selectedRuntime()?.available && runtime && !runtime.available && !needsWelcome());
  box.hidden = !needed;
  if (needed) {
    box.replaceChildren(icon("warn"), el("span", {}, t("setup.note")), button(t("setup.fix"), () => show("runtimes")));
  }
}

// --- the guide -----------------------------------------------------------------------

function step(number, title, done, ...children) {
  return el("section", { class: `step${done ? " done" : ""}` },
    el("div", { class: "step-mark", "aria-hidden": "true" }, done ? icon("check") : String(number)),
    el("div", { class: "step-body" }, el("h3", {}, title, done ? el("span", { class: "sr" }, ` (${t("welcome.done")})`) : null), children));
}

function renderWelcome() {
  const box = el("div", { class: "welcome" });
  const project = state.projects.find((p) => p.id === state.guided) || state.projects[0];

  const claude = () => {
    const now = claudeState();
    if (now === "checking") return step(1, t("welcome.claude"), false, loading(t("setup.checking")));
    if (now === "ready") return step(1, t("welcome.claude"), true, muted(claudeText(now)));
    return step(1, t("welcome.claude"), false, el("p", {}, claudeText(now)),
      setupButtons(async () => { await checkClaude(); draw(); }));
  };
  const add = () => (project
    ? step(2, t("welcome.project"), true, muted(t("welcome.project_done", { name: project.name })))
    : step(2, t("welcome.project"), false, muted(t("welcome.project_text")), projectForm(async (added) => {
      state.guided = added.id;
      chooseProject(added.id);
      updateTitle();
      renderMessages([]);
    }, { full: false })));
  const connections = el("div", {});
  const connect = () => step(3, t("welcome.connect"), Boolean(state.connected), muted(project?.root_path || !project ? t("welcome.connect_text") : t("caps.need_folder")), connections);
  const draw = () => box.replaceChildren(
    el("div", { class: "welcome-head" }, logo(), el("div", {}, el("h2", {}, t("welcome.title")), muted(t("welcome.text")))),
    claude(), add(), connect(),
    step(4, t("welcome.try"), false, muted(t("welcome.try_text")), exampleButtons()));
  draw();

  if (!state.doctor) {
    api("/api/doctor").then((checks) => { state.doctor = checks; draw(); }).catch(() => {});
  }
  if (project?.root_path) {
    api("/api/apps").then((apps) => connections.replaceChildren(...renderConnect(project, apps, async (done) => {
      if (done.test?.ready) state.connected = true;
      draw();
    }))).catch(report);
  }
  return box;
}
