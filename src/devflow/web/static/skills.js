// Skills: searching the public ones, reading them, installing, updating and removing,
// and the proposals DevFlow makes for a task (in the chat and on this page).
"use strict";

const skillSearch = { query: "", busy: false, result: null, error: "" };
const HAS_DANGER = (item) => (item.flags || []).some((f) => f.level === "danger");

async function loadSkillCount() {
  const data = await api(`/api/skills?project=${encodeURIComponent(state.project)}`);
  state.skills = data.installed;
  const badge = $("skill-count");
  badge.textContent = data.proposals.length;
  badge.hidden = !data.proposals.length;
  return data;
}

// --- pieces shared by candidates, proposals and installed skills ---------------------

function skillFacts(c) {
  const facts = [link(c.repo, c.url, { class: "fact" })];
  if (c.stars != null) facts.push(el("span", { class: "fact", title: t("skills.stars_title") }, icon("star"), count(c.stars)));
  if (c.installs != null) facts.push(el("span", { class: "fact", title: t("skills.installs_title") }, icon("download"), count(c.installs)));
  facts.push(el("span", { class: `fact ${c.license ? "" : "warn"}` }, icon("file"), c.license || t("skills.no_license")));
  if (c.pushed_at) facts.push(el("span", { class: "fact", title: t("skills.changed_title") }, icon("clock"), day(c.pushed_at)));
  if (c.archived) facts.push(chip(t("skills.archived"), "warn"));
  return el("div", { class: "facts-row" }, facts);
}

function skillFlags(flags) {
  if (!flags?.length) return null;
  const names = { danger: "warn", run: "play", info: "info" };
  return el("ul", { class: "flags" }, flags.map((f) => el("li", { class: f.level },
    icon(names[f.level] || "info"),
    el("span", {}, f.level === "danger" ? el("strong", {}, `${t("skills.danger")}: `) : null, serverText(f.text)))));
}

function skillChanges(changes) {
  if (!changes?.length) return null;
  return el("details", { class: "changes-note" }, el("summary", {}, tn("skills.changes", changes.length)),
    el("ul", {}, changes.map((c) => el("li", {}, serverText(c)))));
}

function skillFiles(files) {
  if (!files?.length) return null;
  return el("details", {}, el("summary", {}, tn("skills.files", files.length)),
    el("ul", { class: "file-list" }, files.map((f) => el("li", {}, el("code", {}, f.path),
      f.executable ? chip(t("skills.executable"), "warn") : null))));
}

// The frontmatter is shown as written, the rest as formatted text.
function skillText(text) {
  const match = /^---\s*\n([\s\S]*?)\n---\s*\n?([\s\S]*)$/.exec(String(text || "").replace(/\r\n?/g, "\n"));
  const body = match ? match[2] : text;
  return el("div", { class: "reader" },
    match ? el("details", {}, el("summary", {}, t("skills.frontmatter")), el("pre", {}, match[1])) : null,
    el("div", { class: "md" }, window.renderMarkdown ? window.renderMarkdown(body) : body));
}

// Resolves to whether the user accepts the dangers listed (true without any).
function acceptDanger(item) {
  if (!HAS_DANGER(item)) return Promise.resolve(true);
  return new Promise((resolve) => {
    let answer = false;
    const box = el("input", { type: "checkbox" });
    const go = button(t("skills.install_anyway"), () => { answer = true; dialog.close(); }, { small: false, kind: "danger solid", disabled: true });
    box.addEventListener("change", () => { go.disabled = !box.checked; });
    const dialog = openDialog({
      title: t("skills.danger_title", { name: item.name || "" }), onclose: () => resolve(answer),
      body: [el("p", {}, t("skills.danger_text")), skillFlags(item.flags.filter((f) => f.level === "danger")),
        el("label", { class: "check" }, box, t("skills.danger_check"))],
      actions: [button(t("common.cancel"), () => dialog.close(), { small: false }), go],
    });
  });
}

// --- searching and installing --------------------------------------------------------

async function installSkill(candidate, project) {
  if (!(await acceptDanger(candidate))) return false;
  let skill;
  try {
    skill = await post("/api/skills/install", {
      ref: candidate.ref, commit: candidate.commit, project: project || null, accept_danger: HAS_DANGER(candidate) });
  } catch (err) {
    // The search reads only the first page: the whole skill can bring more to look at.
    if (candidate.whole) throw err;
    await readSkill(candidate, null, err.message);
    return false;
  }
  toast(t("skills.installed_toast", { name: skill.name }));
  if (state.view === "skills") await renderSkills();
  return true;
}

function installButtons(candidate, after) {
  const project = currentProject();
  const same = (s) => s.repo === candidate.repo && s.path === candidate.path && (!s.project_id || s.project_id === project);
  if (state.skills?.some(same)) return [chip(t("skills.already"), "good", "check")];
  const run = (target) => async () => { if (await installSkill(candidate, target)) after?.(); };
  const kind = HAS_DANGER(candidate) ? "danger" : "primary";
  if (!project) return [button(t("skills.install_all"), run(null), { kind, icon: "download" })];
  return [button(t("skills.install_project", { name: projectName(project) }), run(project), { kind, icon: "download" }),
    button(t("skills.install_also"), run(null))];
}

async function readSkill(candidate, actions, why = "") {
  const reader = openDialog({ title: candidate.name, wide: true, body: loading(t("skills.reading")), actions: [] });
  try {
    const data = await post("/api/skills/inspect", { ref: candidate.ref });
    const full = { ...candidate, ...data.candidate, whole: true };
    reader.content.replaceChildren(
      ...[why ? el("div", { class: "remark warn" }, icon("warn"), el("span", {}, why)) : null, el("p", {}, full.description), skillFacts(full),
        skillFlags(full.flags), skillChanges(full.changes), skillFiles(full.files)].filter(Boolean), skillText(data.text));
    reader.foot.replaceChildren(...(actions ? actions(reader) : installButtons(full, reader.close)));
  } catch (err) {
    reader.content.replaceChildren(el("div", { class: "remark bad" }, icon("warn"), el("span", {}, err.message)));
  }
}

function candidateCard(c) {
  return el("article", { class: "card skill" },
    el("div", { class: "card-head" }, icon("skill"), el("h3", {}, c.name)),
    el("p", { class: "clamp", title: c.description }, c.description || t("skills.no_description")),
    skillFacts(c), skillFlags(c.flags),
    c.copies?.length ? muted(tn("skills.copies", c.copies.length)) : null,
    el("div", { class: "actions" }, installButtons(c), button(t("skills.read"), () => readSkill(c), { kind: "quiet", icon: "book" })));
}

// A skill DevFlow found for the task at hand: why it helps comes first.
function skillProposalCard(c, { onAccept, onDecline, projectId, choice = null }) {
  return el("article", { class: "card approval skill" },
    el("div", { class: "card-head" }, icon("skill"),
      el("div", {}, el("p", { class: "eyebrow" }, t("skills.suggested")), el("h3", {}, c.name)),
      c.part ? chip(c.part, "area") : null, c.adapt_to || c.adapted ? chip(t("skills.for_maya"), "area") : null),
    c.reason ? el("p", { class: "why" }, c.reason) : null,
    c.description ? el("details", {}, el("summary", {}, t("skills.what_it_says")), el("p", {}, c.description)) : null,
    skillFacts(c), skillFlags(c.flags), skillChanges(c.changes), choice,
    el("div", { class: "actions" },
      button(t("skills.install"), onAccept, { kind: "primary", icon: "download" }),
      button(t("skills.no_thanks"), onDecline),
      button(t("skills.read"), () => readSkill(c, (reader) => [
        button(t("skills.no_thanks"), async () => { await onDecline(); reader.close(); }, { small: false }),
        button(t("skills.install"), async () => { await onAccept(); reader.close(); }, { small: false, kind: "primary", icon: "download" }),
      ]), { kind: "quiet", icon: "book" })),
    el("p", { class: "fine" }, projectId ? t("skills.for_project", { name: projectName(projectId) }) : t("skills.for_all")));
}

function openProposal(p) {
  const every = el("input", { type: "checkbox" });
  const decide = (accept) => async () => {
    await post(`/api/skills/proposals/${p.id}/decision`, { accept, every_project: accept && every.checked });
    if (accept) toast(t("skills.installed_toast", { name: p.candidate.name }));
    await renderSkills();
  };
  return skillProposalCard({ ...p.candidate, reason: p.reason, part: p.part }, {
    onAccept: decide(true), onDecline: decide(false), projectId: p.project_id,
    choice: p.project_id ? el("label", { class: "check" }, every, t("skills.every_project_check")) : null,
  });
}

async function searchSkills(query) {
  Object.assign(skillSearch, { query, busy: true, result: null, error: "" });
  drawSkillResults();
  try {
    skillSearch.result = await post("/api/skills/search", { query });
  } catch (err) {
    skillSearch.error = err.message;
  }
  skillSearch.busy = false;
  drawSkillResults();
}

function drawSkillResults() {
  const box = $("skill-results");
  if (!box) return;
  const { busy, error, result } = skillSearch;
  if (busy) {
    box.replaceChildren(el("div", { class: "progress" }, loading(t("skills.searching")), el("div", { class: "bar", "aria-hidden": "true" }, el("i"))));
    return;
  }
  if (error) { box.replaceChildren(el("div", { class: "remark bad" }, icon("warn"), el("span", {}, error))); return; }
  if (!result) { box.replaceChildren(); return; }
  box.replaceChildren(
    el("div", { class: "result-head" }, el("strong", {}, tn("skills.found", result.candidates.length)),
      muted(t("skills.sources", { list: result.sources.join(", ") })), el("span", { class: "spacer" }),
      button(t("skills.clear"), () => { skillSearch.result = null; skillSearch.query = ""; renderSkills(); }, { kind: "quiet" })),
    ...result.notes.map((n) => el("div", { class: "remark" }, icon("info"), el("span", {}, serverText(n)))),
    result.candidates.length ? el("div", { class: "grid" }, result.candidates.map(candidateCard))
      : empty("search", t("skills.nothing"), t("skills.nothing_text")));
}

// --- installed skills ----------------------------------------------------------------

async function readInstalled(skill) {
  const reader = openDialog({ title: skill.name, wide: true, body: loading(t("skills.reading")), actions: [] });
  try {
    const data = await api(`/api/skills/${skill.id}`);
    const s = data.skill;
    reader.content.replaceChildren(...[el("p", {}, s.description), skillFacts({ ...s, stars: null, installs: null }),
      skillFlags(s.current.flags), skillChanges(s.current.changes), skillFiles(s.current.files), skillText(data.text)].filter(Boolean));
  } catch (err) {
    reader.content.replaceChildren(el("div", { class: "remark bad" }, icon("warn"), el("span", {}, err.message)));
  }
}

async function updateSkill(skill) {
  const box = openDialog({ title: t("skills.update_title", { name: skill.name }), wide: true, body: loading(t("skills.comparing")), actions: [] });
  try {
    const update = await api(`/api/skills/${skill.id}/update`);
    box.content.replaceChildren(...[el("p", {}, t("skills.update_text")), skillFlags(update.flags), skillChanges(update.changes),
      renderDiff(update.diff)].filter(Boolean));
    box.foot.replaceChildren(button(t("common.cancel"), box.close, { small: false }),
      button(t("skills.update"), async () => {
        const item = { name: skill.name, flags: update.flags };
        if (!(await acceptDanger(item))) return;
        await post(`/api/skills/${skill.id}/update`, { commit: update.commit, accept_danger: HAS_DANGER(item) });
        box.close();
        toast(t("skills.updated", { name: skill.name }));
        await renderSkills();
      }, { small: false, kind: "primary" }));
  } catch (err) {
    box.content.replaceChildren(el("div", { class: "remark bad" }, icon("warn"), el("span", {}, err.message)));
  }
}

function skillVersions(skill) {
  const box = openDialog({ title: t("skills.versions_title", { name: skill.name }), actions: [button(t("common.close"), () => box.close(), { small: false })],
    body: [el("p", {}, t("skills.versions_text")), el("ul", { class: "rows" }, [...skill.versions].reverse().map((v) => el("li", {},
      el("div", {}, el("strong", {}, t("skills.version", { n: v.version })), " ",
        el("span", { class: "muted" }, `${day(v.installed_at)}, ${v.commit.slice(0, 7)}`)),
      v.version === skill.version ? chip(t("skills.in_use"), "good") : button(t("skills.use_version"), async () => {
        await post(`/api/skills/${skill.id}/rollback`, { version: v.version });
        box.close();
        toast(t("skills.rolled_back", { name: skill.name, n: v.version }));
        await renderSkills();
      }))))] });
}

async function removeSkill(skill) {
  const ok = await askConfirm({ title: t("skills.remove_title", { name: skill.name }), text: t("skills.remove_text"), ok: t("skills.remove"), danger: true });
  if (!ok) return;
  await api(`/api/skills/${skill.id}`, { method: "DELETE" });
  toast(t("skills.removed", { name: skill.name }));
  await renderSkills();
}

function installedRow(s) {
  const toggle = switchBox(s.enabled, t("skills.enabled_label", { name: s.name }), async (on, box) => {
    try {
      await post(`/api/skills/${s.id}/enabled`, { enabled: on });
      row.classList.toggle("off", !on);
    } catch (err) { box.checked = !on; report(err); }
  });
  const used = s.uses ? `${tn("skills.uses", s.uses)}, ${t("skills.last_used", { when: when(s.last_used_at) })}` : t("skills.never_used");
  const row = el("article", { class: `card skill installed${s.enabled ? "" : " off"}` },
    el("div", { class: "card-head" }, toggle, el("h3", {}, s.name),
      chip(t("skills.version", { n: s.version })), chip(s.project_id ? projectName(s.project_id) || t("skills.one_project") : t("skills.every_project")),
      s.update_available ? chip(t("skills.update_available"), "accent") : null),
    el("p", { class: "clamp", title: s.description }, s.description),
    s.reason ? muted(t("skills.why", { text: s.reason })) : null,
    el("div", { class: "facts-row" }, link(s.repo, s.url, { class: "fact" }), el("span", { class: "fact" }, icon("file"), s.license || t("skills.no_license")),
      el("span", { class: "fact" }, icon("clock"), used)),
    skillFlags((s.current?.flags || []).filter((f) => f.level !== "info")),
    el("div", { class: "actions" },
      s.update_available ? button(t("skills.see_update"), () => updateSkill(s), { kind: "primary", icon: "refresh" }) : null,
      button(t("skills.read"), () => readInstalled(s), { kind: "quiet", icon: "book" }),
      s.versions.length > 1 ? button(t("skills.versions"), () => skillVersions(s), { kind: "quiet", icon: "undo" }) : null,
      button(t("skills.remove"), () => removeSkill(s), { kind: "quiet danger", icon: "trash" })));
  return row;
}

async function checkSkillUpdates() {
  const skills = await post("/api/skills/check-updates");
  const n = skills.filter((s) => s.update_available).length;
  toast(n ? tn("skills.updates_found", n) : t("skills.no_updates"));
  await renderSkills();
}

// --- the page ------------------------------------------------------------------------

const SKILL_IDEAS = ["skills.idea_roblox", "skills.idea_maya", "skills.idea_ui", "skills.idea_tests"];

async function renderSkills() {
  const view = $("view-skills");
  if (!view.children.length) view.replaceChildren(loading(t("common.loading")));
  let data;
  try {
    data = await loadSkillCount();
  } catch (err) {
    view.replaceChildren(pageHead(t("view.skills"), t("skills.intro")), el("div", { class: "remark bad" }, icon("warn"), el("span", {}, err.message)));
    return;
  }
  const project = currentProject();
  const input = el("input", { id: "skill-query", type: "search", value: skillSearch.query, placeholder: t("skills.search_placeholder"), "aria-label": t("skills.search_label") });
  const form = el("form", { class: "search-box", onsubmit: (e) => {
    e.preventDefault();
    if (input.value.trim() && !skillSearch.busy) searchSkills(input.value.trim());
  } }, icon("search"), input, el("button", { type: "submit", class: "primary" }, t("skills.search")));
  const ideas = el("div", { class: "chips" }, SKILL_IDEAS.map((key) =>
    el("button", { type: "button", class: "chip pick", onclick: () => { input.value = t(key); searchSkills(t(key)); } }, t(key))));
  const installed = [...data.installed].sort((a, b) => Number(b.update_available) - Number(a.update_available) || a.name.localeCompare(b.name));
  view.replaceChildren(...[
    pageHead(t("view.skills"), t("skills.intro")),
    data.directory_ready ? null : el("div", { class: "remark warn" }, icon("warn"),
      el("span", {}, t("skills.no_node"), " ", link("nodejs.org", "https://nodejs.org"))),
    data.proposals.length ? el("section", {}, el("h3", { class: "section" }, t("skills.proposals")),
      el("div", { class: "grid" }, data.proposals.map(openProposal))) : null,
    el("section", { class: "card" }, el("h3", {}, t("skills.find")),
      muted(project ? t("skills.find_project", { name: projectName(project) }) : t("skills.find_all")), form, ideas,
      el("div", { id: "skill-results", "aria-live": "polite" })),
    el("section", {},
      el("div", { class: "section-head" }, el("h3", { class: "section" }, t("skills.installed", { n: installed.length })),
        installed.length ? button(t("skills.check_updates"), checkSkillUpdates, { icon: "refresh" }) : null),
      installed.length ? el("div", { class: "grid" }, installed.map(installedRow))
        : empty("skill", t("skills.none_installed"), t("skills.none_installed_text"))),
    data.project_skills.length ? el("section", {}, el("h3", { class: "section" }, t("skills.own")), muted(t("skills.own_text")),
      el("ul", { class: "rows card" }, data.project_skills.map((s) => el("li", {},
        el("div", {}, el("strong", {}, s.name), el("p", { class: "muted" }, s.description)), el("code", {}, s.source))))) : null,
  ].filter(Boolean));
  drawSkillResults();
}
