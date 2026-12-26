// The other pages: approvals, experience, projects with their connections, system, settings.
"use strict";

// --- approvals -----------------------------------------------------------------------

async function renderApprovals() {
  const view = $("view-approvals");
  const pending = await updateApprovalCount();
  const waiting = await api("/api/approvals?state=approved");
  const denied = await api("/api/approvals?state=denied");
  const cards = pending.map((a) => approvalCard(a, async (resumed) => {
    if (resumed) toast(t("task.resumed"));
    await renderApprovals();
  }));
  const resumable = new Set([...waiting, ...denied].map((a) => a.task_id).filter(Boolean));
  const pendingTasks = new Set(pending.map((a) => a.task_id));
  const resumeCards = [];
  for (const taskId of resumable) {
    if (pendingTasks.has(taskId)) continue;
    const info = await api(`/api/tasks/${taskId}`);
    if (info.task.state !== "awaiting_approval") continue;
    resumeCards.push(el("div", { class: "card" },
      el("h3", {}, info.task.title), muted(t("approval.all_decided", { task: taskId })),
      el("div", { class: "actions" },
        button(t("approval.resume_task"), async () => {
          await post(`/api/tasks/${taskId}/resume`);
          toast(t("task.resumed"));
          if (info.task.conversation_id) await openConversation(info.task.conversation_id);
        }, { kind: "primary", icon: "play" }),
        button(t("approval.cancel_task"), async () => {
          const res = await post(`/api/tasks/${taskId}/cancel`);
          if (res?.waiting?.length) toast(`${t("task.cancelled")}${strandedNote(res)}`);
          await renderApprovals();
        }, { kind: "danger" }))));
  }
  view.replaceChildren(
    pageHead(t("view.approvals"), t("approval.intro")),
    ...(cards.length ? cards : [empty("shield", t("approval.none"), t("approval.none_text"))]),
    ...(resumeCards.length ? [el("h3", { class: "section" }, t("approval.ready")), ...resumeCards] : []));
}

// --- experience ----------------------------------------------------------------------

// Why a lesson holds, as experience/service.py notes it.
const WHY_IT_HOLDS = {
  "the answer was rated good": "experience.why_rated", "another task found the same": "experience.why_twice",
  "DevFlow's checks passed": "experience.why_checks", web: "experience.why_you", cli: "experience.why_you",
};

async function renderExperience() {
  const view = $("view-experience");
  const [candidates, validated, { styles }] = await Promise.all([
    api("/api/experience?status=candidate"), api("/api/experience?status=validated"), api("/api/styles")]);
  const styleTitle = (id) => { const s = styles.find((x) => x.id === id); return s ? s.title[Prefs.language()] : id; };
  const said = (r) => r.provenance?.quote || "";

  // Gone with one click; the line that takes its place brings it back.
  const remove = (r, card) => button(t("experience.remove"), async () => {
    await post(`/api/experience/${r.id}/${r.status === "candidate" ? "reject" : "invalidate"}`, { reason: "removed on the Experience page" });
    const gone = el("div", { class: "remark" }, icon("trash"), el("span", {}, t("experience.removed", { text: r.statement })),
      button(t("msg.undo"), async () => {
        await post(`/api/experience/${r.id}/restore`);
        gone.replaceWith(card());
      }, { kind: "quiet", icon: "undo" }));
    view.querySelector(`[data-lesson="${r.id}"]`).replaceWith(gone);
    gone.querySelector("button").focus();
  }, { kind: "quiet danger", icon: "trash" });

  const lessonCard = (r) => {
    const { areas = [], styles: ids = [], task_id: task, validated_via: via } = r.provenance || {};
    const evidence = (r.evidence || []).filter((line) => line !== said(r));
    const waiting = r.status === "candidate";
    const scope = waiting ? el("select", { "aria-label": t("experience.scope") }, ["project", "task", "domain", "global"]
      .filter((s) => s !== "project" || r.project_id)
      .map((s) => el("option", { value: s, selected: s === r.scope }, t("experience.scope_to", { scope: label("scope", s) })))) : null;
    return el("article", { class: "card lesson", "data-lesson": r.id },
      el("h3", {}, r.statement),
      said(r) ? el("blockquote", { class: "your-words" }, el("span", { class: "fine" }, t("experience.your_words")), said(r)) : null,
      el("div", { class: "chips" }, r.kind === "lesson" ? null : chip(label("lesson", r.kind), "warn"), areas.map((a) => chip(areaTitle(a), "area")),
        ids.map((id) => chip(styleTitle(id), "accent", "palette")), waiting ? null : chip(t("experience.scope_to", { scope: label("scope", r.scope) }))),
      evidence.length ? el("details", {}, el("summary", {}, t("experience.evidence")), el("pre", {}, evidence.join("\n"))) : null,
      el("div", { class: "actions" },
        waiting ? button(t("experience.validate"), async () => {
          await post(`/api/experience/${r.id}/promote`, { scope: scope.value === r.scope ? null : scope.value });
          await renderExperience();
        }, { kind: "primary", icon: "check" }) : null,
        remove(r, () => lessonCard(r)), el("span", { class: "spacer" }),
        scope || el("span", { class: "fine", title: task ? t("experience.from", { task }) : null },
          [WHY_IT_HOLDS[via] ? t(WHY_IT_HOLDS[via]) : null, day(r.created_at)].filter(Boolean).join(", "))));
  };

  // What the user said counts most, here as in the work.
  const inUse = [...validated].sort((a, b) => Number(Boolean(said(b))) - Number(Boolean(said(a))));
  view.replaceChildren(...[
    pageHead(t("view.experience"), t("experience.intro")),
    candidates.length ? el("section", {}, el("h3", { class: "section" }, t("experience.candidates", { n: candidates.length })),
      muted(t("experience.candidates_text")), candidates.map(lessonCard)) : null,
    inUse.length ? el("section", {}, el("h3", { class: "section" }, t("experience.validated", { n: inUse.length })), inUse.map(lessonCard)) : null,
    candidates.length || inUse.length ? null : empty("bulb", t("experience.none"), t("experience.none_text")),
  ].filter(Boolean));
}

// --- projects ------------------------------------------------------------------------

async function loadProjects() {
  state.projects = await api("/api/projects");
  fillProjects();
  return state.projects;
}

function fillProjects() {
  const select = $("project-filter");
  select.replaceChildren(el("option", { value: "" }, t("nav.all_projects")),
    ...state.projects.map((p) => el("option", { value: p.id }, p.name)));
  select.value = state.project;
}

// The project new conversations belong to, kept for the next time the page opens.
function chooseProject(id) {
  state.project = id;
  local.set("project", id);
  fillProjects();
}

function restoreProject() {
  const saved = local.get("project", null);
  const known = state.projects.some((p) => p.id === saved);
  if (known || saved === "") state.project = saved;
  else state.project = state.projects.length === 1 ? state.projects[0].id : "";
  fillProjects();
}

// Windows copies paths with quotes around them.
const cleanPath = (text) => text.trim().replace(/^["'\u201c\u201d]+|["'\u201c\u201d]+$/g, "").trim();
const folderName = (path) => path.split(/[\\/]/).filter(Boolean).pop() || "";

function projectForm(onadded, { full = true } = {}) {
  const name = el("input", { type: "text", maxlength: 100, autocomplete: "off" });
  const path = el("input", { type: "text", autocomplete: "off", spellcheck: "false", placeholder: t("projects.path_placeholder") });
  const instructions = el("textarea", { rows: 3, placeholder: t("projects.instructions_placeholder") });
  let typed = false;
  name.addEventListener("input", () => { typed = Boolean(name.value.trim()); });
  const suggest = () => { if (!typed) name.value = folderName(cleanPath(path.value)); };
  path.addEventListener("input", suggest);
  const pick = button(t("projects.choose"), async () => {
    const res = await post("/api/pick-folder").catch((err) => {
      if (err.status === 404) return { available: false };
      throw err;
    });
    if (!res.available) { toast(t("projects.no_dialog")); pick.hidden = true; path.focus(); return; }
    if (res.path) { path.value = res.path; suggest(); }
  }, { small: false, icon: "folder" });
  const error = el("div", { class: "remark bad", role: "alert", hidden: true });
  const submit = el("button", { type: "submit", class: "primary" }, t("projects.add"));
  return el("form", { class: "project-form", onsubmit: async (e) => {
    e.preventDefault();
    const folder = cleanPath(path.value);
    const title = name.value.trim() || folderName(folder);
    error.hidden = true;
    if (!title) { error.textContent = t("projects.need_name"); error.hidden = false; return; }
    submit.disabled = true;
    try {
      const project = await post("/api/projects", { name: title, path: folder || null, instructions: instructions.value });
      await loadProjects();
      toast(t("projects.added", { name: project.name }));
      await onadded(project);
    } catch (err) { error.textContent = err.message; error.hidden = false; }
    submit.disabled = false;
  } },
  el("label", { class: "field" }, el("span", {}, t("projects.folder")), el("div", { class: "input-row" }, path, pick), el("small", {}, t("projects.folder_hint"))),
  el("label", { class: "field" }, el("span", {}, t("projects.name")), name),
  full ? el("label", { class: "field" }, el("span", {}, t("projects.instructions")), instructions, el("small", {}, t("projects.instructions_hint"))) : null,
  error, el("div", { class: "actions" }, submit));
}

const openProjects = new Set();

async function renderProjects() {
  const view = $("view-projects");
  const [projects, apps, caps] = await Promise.all([loadProjects(), api("/api/apps"), api("/api/capabilities")]);
  const add = el("details", { class: "card fold", open: !projects.length || state.addingProject },
    el("summary", {}, icon("plus"), el("h3", {}, t("projects.add_title"))),
    projectForm(async (project) => {
      state.addingProject = false;
      openProjects.add(project.id);
      await renderProjects();
    }));
  state.addingProject = false;
  if (projects.length === 1) openProjects.add(projects[0].id);
  if (state.project) openProjects.add(state.project);
  const top = view.scrollTop;
  view.replaceChildren(pageHead(t("view.projects"), t("projects.intro")), add,
    ...projects.map((p) => projectCard(p, caps.filter((c) => c.project_id === p.id), apps)));
  view.scrollTop = top;
}

function projectCard(p, caps, apps) {
  const card = el("details", { class: "card fold project", open: openProjects.has(p.id) },
    el("summary", {}, icon("folder"), el("div", {}, el("h3", {}, p.name), el("p", { class: "muted path" }, p.root_path || t("projects.no_folder")))),
    el("div", { class: "actions" }, button(t("projects.work_here"), () => {
      chooseProject(p.id);
      loadConversations().catch(report);
      newConversation();
    }, { kind: "primary", icon: "thread" }),
    p.root_path ? button(t("projects.open_folder"), () => post("/api/folders/open", { project_id: p.id }), { icon: "folder" }) : null,
    button(t("projects.edit"), () => editProject(p), { icon: "edit" }),
    button(t("projects.remove"), () => removeProject(p), { icon: "trash", kind: "quiet danger" })),
    p.instructions ? el("section", {}, el("h4", {}, t("projects.instructions")), el("pre", {}, p.instructions)) : null,
    renderCapabilities(p, caps, apps),
    renderProfile(p));
  card.addEventListener("toggle", () => { if (card.open) openProjects.add(p.id); else openProjects.delete(p.id); });
  return card;
}

function editProject(p) {
  const name = el("input", { type: "text", maxlength: 100, autocomplete: "off", value: p.name });
  const path = el("input", { type: "text", autocomplete: "off", spellcheck: "false", value: p.root_path || "", placeholder: t("projects.path_placeholder") });
  const instructions = el("textarea", { rows: 4, placeholder: t("projects.instructions_placeholder") });
  instructions.value = p.instructions || "";
  const field = (label, input) => el("label", { class: "field" }, el("span", {}, label), input);
  const box = openDialog({
    title: t("projects.edit_title", { name: p.name }),
    body: el("div", { class: "dialog-form" }, field(t("projects.name"), name), field(t("projects.folder"), path), field(t("projects.instructions"), instructions)),
    actions: [
      button(t("common.cancel"), () => box.close(), { small: false }),
      button(t("common.save"), async () => {
        await api(`/api/projects/${p.id}`, { method: "PATCH", body: {
          name: name.value.trim() || null, path: cleanPath(path.value) || null, instructions: instructions.value.trim() } });
        box.close();
        await loadProjects();
        updateTitle();
        await renderProjects();
      }, { small: false, kind: "primary" }),
    ],
  });
  name.focus();
}

async function removeProject(p) {
  if (!(await askConfirm({ title: t("projects.remove"), text: t("projects.remove_text", { name: p.name }), ok: t("projects.remove_ok"), danger: true }))) return;
  await api(`/api/projects/${p.id}`, { method: "DELETE" });
  if (state.project === p.id) chooseProject("");
  if (state.conversation?.project_id === p.id) state.conversation.project_id = null;
  await loadProjects();
  await loadConversations();
  await renderProjects();
}

// The steps of the known applications in the page's language; anything else is the server's text.
function appTexts(app) {
  const command = /: (import maya[\s\S]+)$/.exec(app.steps[app.steps.length - 1] || "")?.[1];
  const steps = app.steps.map((s, i) => (has(`app.${app.id}.${i + 1}`) ? t(`app.${app.id}.${i + 1}`, { command: command || "" }) : s));
  const complete = !has(`app.${app.id}.${app.steps.length + 1}`);
  return {
    summary: has(`app.${app.id}`) ? t(`app.${app.id}`) : app.summary,
    steps: complete ? steps : app.steps, command,
  };
}

// One switch per installed Maya: its connection opens by itself, with nothing to paste.
function mayaStartup() {
  const box = el("div", { class: "maya-auto" });
  const draw = (data) => box.replaceChildren(...(data.versions.length ? [
    ...data.versions.map((v) => el("label", { class: "switch-field" },
      switchBox(v.enabled, `${t("connect.maya_auto")} (Maya ${v.version})`, async (enabled, input) => {
        try {
          draw(await post("/api/setup/maya", { version: v.version, enabled }));
          toast(t(enabled ? "connect.maya_on" : "connect.maya_off"));
        } catch (err) { input.checked = !enabled; report(err); }
      }), el("span", { title: v.file }, `${t("connect.maya_auto")} (Maya ${v.version})`))),
    el("div", { class: "remark warn" }, icon("warn"), el("span", {}, t("connect.maya_auto_text")))] : [muted(t("connect.maya_none"))]));
  api("/api/setup/maya").then(draw).catch(() => {}); // an older server: the steps by hand remain
  return box;
}

// Roblox Studio and Maya: what to do in the application, then one button that writes the
// project's .mcp.json, approves the server and tries the connection.
function renderConnect(project, apps, ondone = renderProjects) {
  const body = el("div", { class: "connect", hidden: true });
  const open = (app) => {
    const texts = appTexts(app);
    body.hidden = false;
    const entry = el("textarea", { rows: 6, placeholder: t("connect.entry"), "aria-label": t("connect.entry"), spellcheck: "false", class: "mono" });
    const port = el("input", { type: "number", placeholder: "7002", min: "1024", max: "65535" });
    const replace = el("input", { type: "checkbox" });
    const result = el("div", { class: "connect-result", role: "status" });
    // The outcome stays here: on the first screen there is no other place that shows it.
    const tell = (id, probe) => {
      const why = !probe ? "" : probe.ok ? probe.call_text || t("probe.no_details") : probe.error;
      result.replaceChildren(...(probe?.ready
        ? [el("div", { class: "remark good" }, icon("check"), el("span", {}, t("connect.done", { name: app.title })))]
        : [el("div", { class: "remark warn" }, icon("warn"), el("span", {}, serverText(why || t("connect.saved", { name: app.title })))),
          el("div", { class: "actions" }, button(t("caps.test"), async () => {
            result.replaceChildren(waiting());
            try {
              const again = await post(`/api/capabilities/${id}/test`);
              tell(id, again);
              if (again.ready) await ondone({ test: again });
            } catch (err) { result.textContent = err.message; }
          }, { icon: "refresh" }))]));
    };
    const waiting = () => loading(t(app.id === "maya" ? "connect.connecting_maya" : "connect.connecting"));
    const go = button(t("connect.go"), async () => {
      result.replaceChildren(waiting());
      try {
        const done = await post(`/api/projects/${project.id}/connect`, {
          app: app.id, entry: app.needs_entry ? entry.value : null, port: Number(port.value) || null, replace: replace.checked,
        });
        tell(done.capability.id, done.test);
        if (done.test?.ready) toast(t("connect.done", { name: app.title }));
        await ondone(done);
      } catch (err) { result.textContent = err.message; }
    }, { kind: "primary" });
    body.replaceChildren(...[
      el("div", { class: "card-head" }, el("strong", {}, app.title), el("span", { class: "spacer" }),
        button("", () => { body.hidden = true; }, { kind: "icon-btn", icon: "close", attrs: { "aria-label": t("common.close") } })),
      muted(texts.summary),
      el("ol", { class: "steps" }, texts.steps.map((s) => el("li", {}, s))),
      app.id === "maya-scripts" ? mayaStartup() : null,
      texts.command ? el("div", { class: "command" }, el("code", {}, texts.command),
        button(t("common.copy"), () => copyText(texts.command), { icon: "copy" })) : null,
      app.needs_entry ? entry : null,
      app.id === "maya-scripts" ? el("label", { class: "field narrow" }, el("span", {}, t("connect.port")), port) : null,
      el("label", { class: "check" }, replace, t("connect.replace", { name: app.server })),
      el("div", { class: "actions" }, go, link(t("connect.docs"), app.docs)),
      result].filter(Boolean));
  };
  const icons = { "roblox-studio": "game" };
  return [el("div", { class: "actions" }, apps.map((a) => {
    const choose = button(t("connect.button", { name: a.title }), () => open(a), {
      icon: icons[a.id] || "cube", disabled: !a.supported_here, title: a.supported_here ? null : t("connect.unsupported"),
    });
    if (a.id === "maya-scripts") choose.append(chip(t("connect.recommended"), "good"));
    return choose;
  })), body];
}

function renderProbe(c) {
  if (!c.enabled) return null;
  if (!c.probe) return muted(t("probe.never"));
  const at = when(c.probed_at);
  const p = c.probe;
  if (!p.ok) return el("div", { class: "remark bad" }, icon("warn"), el("span", {}, t("probe.failed", { when: at, why: serverText(p.error) })));
  if (p.call_failed) {
    return el("div", { class: "remark warn" }, icon("warn"), el("span", {}, t("probe.not_ready", { when: at, why: serverText(p.call_text) || t("probe.no_details") })));
  }
  const names = p.tools.map((k) => `${k.name}${k.read_only === true ? ` (${t("probe.reads")})` : ""}`).join(", ");
  return el("details", {}, el("summary", {}, t("probe.connected", { when: at, n: p.tools.length })), muted(names || t("common.none")));
}

// What DevFlow read from the project's files; it goes into the context of runs here.
// Suggested checks are shown, not set: only the CLI sets a check command.
function renderProfile(project) {
  const p = project.profile;
  const head = el("div", { class: "section-head" }, el("h4", {}, t("profile.title")),
    project.root_path ? button(t("profile.inspect"), async () => {
      await post(`/api/projects/${project.id}/inspect`);
      await renderProjects();
    }, { icon: "refresh" }) : null);
  const checks = project.checks.map((c) => el("p", { class: "muted", title: t("profile.check_title") },
    t("profile.check", { name: c.name, seconds: c.timeout_seconds }), " ", el("code", {}, c.command.join(" "))));
  if (!p) return el("section", {}, head, checks, muted(t("profile.none")));
  const tools = p.tools.map((k) => {
    const text = k.version && k.version.toLowerCase().startsWith(k.name) ? k.version
      : `${k.name} ${k.version || (k.path ? t("profile.installed") : t("profile.missing"))}`;
    return k.pinned ? `${text} (${t("profile.pinned", { v: k.pinned })})` : text;
  });
  return el("section", {}, head,
    muted(`${p.kinds.join(", ") || t("profile.unknown")} (${t("profile.read_at", { when: when(p.inspected_at) })})`),
    p.facts.length ? el("ul", { class: "plain" }, p.facts.map((f) => el("li", {}, f))) : null,
    tools.length ? muted(t("profile.tools", { list: tools.join("; ") })) : null, checks,
    p.suggested_checks.map((c) => el("p", { class: "muted", title: c.reason }, `${t("profile.suggested")} `,
      el("code", {}, `devflow project set-check ${project.name} --name ${c.name} -- ${c.command.join(" ")}`))),
    p.warnings.map((w) => el("div", { class: "remark warn" }, icon("warn"), el("span", {}, w))));
}

// MCP servers from the project's .mcp.json. Nothing runs until approved here or
// with `devflow capability approve`; an edited definition needs approval again.
function renderCapabilities(project, caps, apps) {
  const act = (path, body) => async () => { await post(path, body); await renderProjects(); };
  const box = el("section", {},
    el("div", { class: "section-head" }, el("h4", {}, t("caps.title")),
      project.root_path ? button(t("caps.scan"), act(`/api/projects/${project.id}/capabilities/scan`), { icon: "refresh", title: t("caps.scan_title") }) : null),
    muted(project.root_path ? t("caps.intro") : t("caps.need_folder")));
  if (project.root_path) box.append(...renderConnect(project, apps));
  if (caps.some((c) => c.enabled)) box.append(muted(t("caps.policy_note")));
  for (const c of caps) {
    const s = c.summary || {};
    const what = s.command ? [s.command, ...(s.args || [])].join(" ") : (s.url || c.transport);
    const details = [s.executable ? t("caps.runs_program", { transport: c.transport || "" }) : c.transport].filter(Boolean);
    if (s.package) details.push(t(s.package_pinned ? "caps.package" : "caps.package_unpinned", { name: s.package }));
    if (s.env_names?.length) details.push(t("caps.env", { names: s.env_names.join(", ") }));
    if (s.header_names?.length) details.push(t("caps.headers", { names: s.header_names.join(", ") }));
    if (c.status_reason) details.push(c.status_reason);
    const buttons = [];
    if (c.present && !c.enabled) buttons.push(button(t("caps.approve"), act(`/api/capabilities/${c.id}/approve`, {}), { kind: "primary", icon: "check" }));
    if (c.enabled) {
      buttons.push(button(t("caps.test"), act(`/api/capabilities/${c.id}/test`), { icon: "refresh" }));
      const choices = c.name === "devflow_maya" ? ["ask", "all"] : ["ask", "read", "all"];
      const kind = c.name === "devflow_maya" ? "script_policy" : "policy";
      const policy = el("select", { "aria-label": t("caps.policy", { name: c.name }), title: t("caps.policy", { name: c.name }) },
        choices.map((value) => el("option", { value }, label(kind, value))));
      policy.value = c.tool_policy;
      policy.addEventListener("change", () => act(`/api/capabilities/${c.id}/policy`, { policy: policy.value })().catch(report));
      buttons.push(policy, button(t("caps.disable"), act(`/api/capabilities/${c.id}/disable`, {})));
    }
    if (c.status !== "rejected") buttons.push(button(t("caps.reject"), act(`/api/capabilities/${c.id}/reject`, { reason: "rejected in the web UI" }), { kind: "quiet danger" }));
    const known = apps.find((a) => a.server === c.name);
    box.append(el("div", { class: "cap" },
      el("div", { class: "card-head" }, el("strong", {}, known ? known.title : c.name),
        c.present ? chip(label("cap", c.enabled ? "enabled" : c.status), c.enabled ? "good" : "") : chip(t("caps.missing"), "warn")),
      el("details", {}, el("summary", {}, t("caps.details")), el("code", {}, what), muted(details.join("; "))),
      renderProbe(c),
      el("div", { class: "actions" }, buttons)));
  }
  if (!caps.length && project.root_path) box.append(muted(t("caps.none")));
  return box;
}

// --- system --------------------------------------------------------------------------

const MCP_CHECK = "MCP server ";

function checkName(name) {
  if (name.startsWith(MCP_CHECK)) return t("check.mcp", { name: name.slice(MCP_CHECK.length) });
  return has(`check.${name}`) ? t(`check.${name}`) : name;
}

// What works needs no details, except the version and the data folder; the rest does.
function checkText(check) {
  if (check.level !== "ok" || ["DevFlow", "data"].includes(check.name)) return serverText(check.detail);
  if (check.name.startsWith(MCP_CHECK)) return t("check.mcp_ok");
  return has(`check.${check.name}.ok`) ? t(`check.${check.name}.ok`) : t("check.ok");
}

async function renderRuntimes() {
  const view = $("view-runtimes");
  view.replaceChildren(pageHead(t("view.runtimes"), t("system.intro")), loading(t("system.checking")));
  const [status, checks] = await Promise.all([api("/api/status?refresh=true"), api("/api/doctor")]);
  state.status = status;
  state.doctor = checks;
  fillOptions();
  updateSetupNote();
  const marks = { ok: ["check", "good"], warning: ["warn", "warn"], problem: ["warn", "bad"] };
  const ready = checks.every((c) => c.level !== "problem");
  view.replaceChildren(
    pageHead(t("view.runtimes"), t("system.intro"), button(t("system.again"), renderRuntimes, { icon: "refresh" })),
    claudeCard(renderRuntimes),
    el("div", { class: "card" }, el("div", { class: "card-head" }, el("h3", {}, t("system.checks")), chip(ready ? t("system.ready") : t("system.not_ready"), ready ? "good" : "bad")),
      el("ul", { class: "checks" }, checks.map((c) => {
        const [name, cls] = marks[c.level] || marks.warning;
        return el("li", { class: cls }, icon(name), el("div", {},
          el("strong", {}, checkName(c.name)), el("span", { class: "sr" }, ` ${label("level", c.level)} `),
          el("p", { class: "muted" }, checkText(c)), c.fix ? el("p", { class: "fix" }, `${t("system.fix")}: ${serverText(c.fix)}`) : null));
      }))),
    el("div", { class: "card" }, el("h3", {}, t("system.usage")), muted(usageText(status.plan_usage)), el("p", { class: "fine" }, t("usage.title"))),
    ...status.runtimes.map((r) => el("details", { class: "card fold" },
      el("summary", {}, icon("system"), el("h3", {}, label("runtime", r.name)), chip(r.available ? t("system.available") : t("system.unavailable"), r.available ? "good" : "")),
      el("p", {}, r.detail),
      el("dl", { class: "facts-table" },
        ...[["version", r.version || "-"], ["billing", r.capabilities.billing], ["streaming", r.capabilities.streaming ? t("common.yes") : t("common.no")],
          ["approvals", label("cap_approvals", r.capabilities.approvals)], ["results", label("cap_results", r.capabilities.result_retrieval)],
        ].flatMap(([key, value]) => [el("dt", {}, t(`system.${key}`)), el("dd", {}, value)])),
      r.capabilities.notes.map((n) => muted(n)),
      r.warnings.map((w) => el("div", { class: "remark warn" }, icon("warn"), el("span", {}, w))))),
    el("p", { class: "fine" }, t("system.models", { source: status.models.source, day: day(status.models.date) }),
      ` ${t("system.version", { v: status.version })}`));
}

// --- settings ------------------------------------------------------------------------

function segments(name, options, value, onchange) {
  return el("div", { class: "segments", role: "radiogroup", "aria-label": name }, options.map(([key, text, picture]) => {
    const input = el("input", { type: "radio", name, value: key });
    input.checked = key === value;
    input.addEventListener("change", () => onchange(key));
    return el("label", {}, input, picture ? icon(picture) : null, el("span", {}, text));
  }));
}

// The user's own icons, which interfaces may use where they are good enough.
function iconsCard() {
  const said = el("p", { class: "muted", role: "status" }, "");
  const path = el("input", { type: "text", autocomplete: "off", spellcheck: "false", "aria-label": t("settings.icons"), placeholder: t("settings.icons_auto") });
  const show = async () => {
    const now = await api("/api/icons");
    path.value = now.chosen;
    said.textContent = now.folders.length
      ? now.folders.map((f) => t("settings.icons_found", { n: f.icons, path: f.path })).join(" ")
      : t("settings.icons_none");
  };
  const save = async () => {
    await api("/api/preferences", { method: "PUT", body: { icons: cleanPath(path.value) } });
    await show();
    toast(t("settings.icons_saved"));
  };
  const pick = button(t("projects.choose"), async () => {
    const res = await post("/api/pick-folder").catch((err) => {
      if (err.status === 404) return { available: false };
      throw err;
    });
    if (!res.available) { toast(t("projects.no_dialog")); pick.hidden = true; path.focus(); return; }
    if (res.path) { path.value = res.path; await save(); }
  }, { small: false, icon: "folder" });
  show().catch(report);
  return el("div", { class: "card" },
    el("strong", {}, t("settings.icons")), muted(t("settings.icons_text")),
    el("div", { class: "input-row" }, path, pick, button(t("settings.icons_save"), save, { small: false })), said);
}

function renderSettings() {
  const row = (title, text, control) => el("div", { class: "setting" }, el("div", {}, el("strong", {}, title), text ? muted(text) : null), control);
  const notify = switchBox($("notify").getAttribute("aria-pressed") === "true", t("notify.label"), async (_, box) => {
    await toggleNotify().catch(report);
    box.checked = $("notify").getAttribute("aria-pressed") === "true";
  });
  $("view-settings").replaceChildren(
    pageHead(t("view.settings"), t("settings.intro")),
    el("div", { class: "card settings" },
      row(t("settings.theme"), t("settings.theme_text"), segments("theme",
        [["system", t("theme.system"), "monitor"], ["light", t("theme.light"), "sun"], ["dark", t("theme.dark"), "moon"]],
        Prefs.values.theme, (theme) => changePreferences({ theme }))),
      row(t("settings.language"), t("settings.language_text"), segments("language",
        [["system", t("language.system")], ["it", "Italiano"], ["en", "English"]],
        Prefs.values.language, (language) => changePreferences({ language })))),
    el("div", { class: "card settings" },
      row(t("settings.enter"), t("settings.enter_text"), switchBox(sendsOnEnter(), t("settings.enter"), (on) => { local.set("enter", on ? "1" : "0"); updateSendHint(); })),
      row(t("settings.notify"), t("notify.title"), notify)),
    iconsCard(),
    el("p", { class: "fine" }, t("settings.local"), state.status ? ` ${t("system.version", { v: state.status.version })}` : ""));
}
