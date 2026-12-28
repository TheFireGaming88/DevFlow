// The button above the navigation that updates Claude Code. It is there only when there is
// a newer version, and goes away once that is installed.
"use strict";

const UPDATE_FIRST_MS = 15_000;  // DevFlow asks for the newest version just after its start
const UPDATE_AGAIN_MS = 15 * 60_000;
const UPDATE_STEP_MS = 1500;
const UPDATE_DONE_MS = 10_000;

const claudeUpdate = { now: { state: "none" }, timer: 0, shown: "" };
const updateWorks = () => ["waiting", "running"].includes(claudeUpdate.now.state);

async function followClaudeUpdate() {
  clearTimeout(claudeUpdate.timer);
  const worked = updateWorks();
  try {
    claudeUpdate.now = await api("/api/claude/update");
  } catch { /* asked again below */ }
  if (claudeUpdate.now.state === "done" && !worked) claudeUpdate.now = { state: "none" };  // old news
  renderClaudeUpdate();
  if (worked && !updateWorks()) loadStatus().catch(() => {});  // the new version, everywhere
  const pause = updateWorks() ? UPDATE_STEP_MS : claudeUpdate.now.state === "done" ? UPDATE_DONE_MS : UPDATE_AGAIN_MS;
  claudeUpdate.timer = setTimeout(followClaudeUpdate, pause);
}

async function startClaudeUpdate() {
  claudeUpdate.now = await post("/api/claude/update");
  await followClaudeUpdate();
}

function renderClaudeUpdate() {
  const now = claudeUpdate.now;
  const shown = JSON.stringify([Prefs.language(), now]);
  if (shown === claudeUpdate.shown) return;  // drawn again only when something is new to say
  claudeUpdate.shown = shown;
  const versions = `${now.installed} → ${now.newest}`;
  const row = (mark, title, ...more) => el("div", { class: "update-row" }, mark, el("div", {}, el("strong", {}, title), more));
  const spinner = () => el("span", { class: "spinner", "aria-hidden": "true" });
  const content = {
    available: () => el("button", { type: "button", class: "update-row", onclick: () => startClaudeUpdate().catch(report) },
      icon("download"), el("div", {}, el("strong", {}, t("claude_update.button")), el("small", {}, versions))),
    waiting: () => row(spinner(), t("claude_update.waiting"), el("small", {}, t("claude_update.waiting_text"))),
    running: () => row(spinner(), t("claude_update.running"), el("small", {}, versions)),
    done: () => row(icon("check"), t("claude_update.done", { v: now.installed })),
    failed: () => row(icon("warn"), t("claude_update.failed"),
      el("small", {}, t("claude_update.failed_text")), el("code", {}, now.command),
      now.detail ? el("small", {}, t("claude_update.said", { text: now.detail })) : null,
      button(t("claude_update.again"), startClaudeUpdate)),
  }[now.state];
  const box = $("claude-update");
  box.className = now.state;
  box.replaceChildren(...(content ? [content()] : []));
  box.hidden = !content;
}

// Whether Roblox Studio and Maya are within reach right now, for those that are in use.
async function followPrograms() {
  try {
    const now = await api("/api/programs");
    const used = [["studio", "Roblox Studio"], ["maya", "Maya"]].filter(([key]) => now[key] !== "off");
    const box = $("programs");
    box.replaceChildren(...used.map(([key, name]) => {
      const said = t(`programs.${key === "maya" && now[key] === "waiting" ? "waiting_maya" : now[key]}`, { name });
      return el("span", { class: now[key], title: said, "aria-label": said }, name);
    }));
    box.hidden = !used.length;
  } catch { /* asked again below */ }
  setTimeout(followPrograms, 10_000);
}

function watchClaudeUpdate() {
  followPrograms();
  followClaudeUpdate().then(() => {
    if (claudeUpdate.now.state !== "none") return;
    clearTimeout(claudeUpdate.timer);
    claudeUpdate.timer = setTimeout(followClaudeUpdate, UPDATE_FIRST_MS);
  });
}
