// The screens in Chromium at the size of a Galaxy S24 Ultra, with a stand-in for the native
// side and for the PC: node android/screens-test/screens.js [folder for the pictures]
"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const WWW = path.join(__dirname, "../app/src/main/assets/www");
const OUT = process.argv[2];
const ORIGIN = "https://devflow.invalid";
const TYPES = { ".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".svg": "image/svg+xml" };

/** Runs in the page: what MainActivity and the PC would answer. */
function standIn(options) {
  const now = Date.now();
  const at = (minutes) => new Date(now - minutes * 60000).toISOString();
  const state = {
    event: "state", paired: true, host: "PC-DI-MARCO", relay: "https://ntfy.sh", connection: "online", reach: "yes",
    settings: { theme: "system", language: "system", notify: { approval: true, all_done: true, failed: true, question: true } },
    version: "1.1.0", dark: false, language: "it", notifications: true, battery: true, samsung: true, ...options.state,
  };
  const snapshot = {
    host: "PC-DI-MARCO", version: "1.1.0", permissions: { submit: true, approve: true },
    running: [
      { task_id: "t1", conversation_id: "c1", title: "Salvataggio delle monete con DataStore", state: "executing", activity: "Modifica src/server/CoinsSaver.server.luau", since: at(7) },
    ],
    approvals: [
      { id: "a1", task_id: "t2", conversation_id: "c2", title: "Modella una cassa di legno low poly", category: "runtime_tool_permission", target: "Bash: git push origin main", description: "git push origin main\n\nPubblica 3 commit su github.com/marco/isola-delle-monete", consequences: "Claude is waiting and goes on as soon as you answer.", remember: "Allow this exact command for the rest of this task", at: at(2) },
    ],
    questions: [{ task_id: "t3", conversation_id: "c3", title: "Negozio del gioco", text: "Before I start, I need to know:\n1. Il negozio vende solo oggetti estetici?\n2. I prezzi sono in monete o in Robux?" }],
    conversations: [
      { id: "c1", title: "Salvataggio delle monete con DataStore", project_id: "p1", project: "isola-delle-monete", at: at(3), busy: true },
      { id: "c2", title: "Modella una cassa di legno low poly", project_id: "p2", project: "maya-props", at: at(12), busy: true },
      { id: "c3", title: "Negozio del gioco: griglia di oggetti, prezzi, pulsante di acquisto, leggibile anche da telefono", project_id: "p1", project: "isola-delle-monete", at: at(65), busy: false },
      { id: "c4", title: "Correggi gli avvisi di Selene", project_id: "p1", project: "isola-delle-monete", at: at(60 * 26), busy: false },
      { id: "c5", title: "Idee per il livello 3", project_id: null, project: null, at: at(60 * 50), busy: false },
    ],
    projects: [{ id: "p1", name: "isola-delle-monete" }, { id: "p2", name: "maya-props" }], models: ["opus", "sonnet", "haiku"],
    limit: { five_hour: 0.42, seven_day: 0.31 }, efforts: ["low", "medium", "high", "xhigh", "max"],
    chosen: { model: "opus", effort: "high", windows: 3 }, programs: { studio: "connected", maya: "waiting" }, ...options.snapshot,
  };
  const messages = [
    { id: "m1", role: "user", text: "Crea in `src/server` uno script Luau che salvi e carichi le monete dei giocatori", at: at(9), images: [] },
    { id: "m2", role: "system", text: "Installate per questo lavoro: roblox-luau, roblox-datastores.", at: at(9), images: [] },
    { id: "m3", role: "assistant", state: "completed", task_id: "t0", at: at(5), images: ["i1", "i2", "i3"],
      text: "Ho creato `src/server/CoinsSaver.server.luau`, che salva e carica le monete con un DataStore.\n\n### Come funziona\n\n- **Store e chiave:** `\"PlayerCoins\"`, una chiave per giocatore.\n- **Caricamento:** prende un *session lock* con `UpdateAsync`.\n- **Dati corrotti:** i valori negativi o non numerici vengono scartati.\n\n```lua\nlocal store = DataStoreService:GetDataStore(\"PlayerCoins\")\n```\n\nGuarda le schermate del test. Documentazione: [DataStore](https://create.roblox.com/docs)." },
    { id: "m4", role: "user", text: "Bene. Adesso fai lo stesso per l'inventario", at: at(3), images: [] },
  ];
  const work = {
    live: true, last: 9,
    task: { id: "t1", conversation_id: "c1", title: "Salvataggio delle monete con DataStore", state: "executing", done: false, since: at(7), until: null, model: "opus", effort: "high", actions: 14,
      areas: [{ en: "Programming", it: "Programmazione" }], asked: ["Salva le monete quando il giocatore esce", "Caricale quando entra", "Stesso sistema per l'inventario"], images: ["i1", "i2"] },
    steps: [
      { id: 1, at: at(7), k: "workspace.copying", phase: "before" },
      { id: 2, at: at(7), k: "runtime.started", model: "opus" },
      { id: 3, at: at(6), k: "say", text: "Leggo prima come sono salvate le monete, poi faccio lo stesso per l'**inventario**." },
      { id: 4, at: at(6), k: "tool", name: "Read", detail: "src/server/CoinsSaver.server.luau" },
      { id: 5, at: at(5), k: "helper", name: "sonnet", detail: "Scrive i test del salvataggio" },
      { id: 6, at: at(4), k: "tool", name: "Write", detail: "tests/inventory.spec.luau", by: "helper" },
      { id: 7, at: at(3), k: "tool", name: "mcp__roblox_studio__run_code", detail: "" },
      { id: 8, at: at(2), k: "shots", n: 2 },
      { id: 9, at: at(1), k: "from.the.future" },
    ],
  };
  const picture = (text, colour) => {
    const canvas = Object.assign(document.createElement("canvas"), { width: 960, height: 540 });
    const pen = canvas.getContext("2d");
    pen.fillStyle = colour; pen.fillRect(0, 0, 960, 540);
    pen.fillStyle = "#fff"; pen.font = "48px sans-serif"; pen.fillText(text, 60, 120);
    return canvas.toDataURL("image/jpeg").split(",")[1];
  };
  const tell = (event) => setTimeout(() => window.receive(event), 0);
  const fake = window.fake = { state, snapshot, messages, calls: [], silent: false, tell };
  const reply = (call, data) => tell({ event: "answer", ask: call.ask, ok: true, data });
  const PC = {
    open: (call) => reply(call, { conversation: snapshot.conversations.find((c) => c.id === call.fields.conversation_id), messages: call.fields.conversation_id === "c1" ? messages : [{ ...messages[0], text: fake.written || messages[0].text }], queued: call.fields.conversation_id === "c1" ? 1 : 0 }),
    send: (call) => (fake.written = call.fields.text) && reply(call, { conversation_id: call.fields.conversation_id || "c9", task_id: "t9", delivery: call.fields.conversation_id === "c1" ? { queue: "queued", live: "live" }[call.fields.delivery] : "started" }),
    decide(call) {
      reply(call, {});
      snapshot.approvals = snapshot.approvals.filter((a) => a.id !== call.fields.approval_id);
      tell({ event: "snapshot", snapshot });
    },
    cancel: (call) => reply(call, {}),
    work: (call) => reply(call, call.fields.task_id ? work : {}),
    image: (call) => reply(call, { media_type: "image/jpeg", data: picture(`Schermata ${call.fields.image_id}`, { i1: "#23415f", i2: "#3f2f63", i3: "#1f4d3a" }[call.fields.image_id]) }),
  };
  window.Phone = {
    post(text) {
      const call = JSON.parse(text);
      fake.calls.push(call);
      if (call.call === "ready") {
        tell(structuredClone(state));
        if (state.paired && options.snapshot !== null) tell({ event: "snapshot", snapshot });
      } else if (call.call === "settings") {
        Object.assign(state.settings, call.settings);
        tell(structuredClone(state));
      } else if (call.call === "ask" && !fake.silent) PC[call.type](call);
    },
  };
}

async function main() {
  const browser = await chromium.launch();
  const problems = [];

  async function start(options = {}, scale = 1) {
    const context = await browser.newContext({ viewport: { width: 412, height: 880 }, deviceScaleFactor: scale, isMobile: true, hasTouch: true, reducedMotion: "reduce" });
    const page = await context.newPage();
    page.on("console", (m) => { if (m.type() === "error" || m.type() === "warning") problems.push(m.text()); });
    page.on("pageerror", (e) => problems.push(String(e)));
    page.setDefaultTimeout(5000);
    await page.route("**/*", (route) => {
      const url = new URL(route.request().url());
      const file = path.join(WWW, path.basename(url.pathname));
      if (url.origin !== ORIGIN || !fs.existsSync(file)) return route.fulfill({ status: 404, body: "" });
      return route.fulfill({ contentType: TYPES[path.extname(file)], body: fs.readFileSync(file) });
    });
    await page.addInitScript(standIn, options);
    await page.goto(`${ORIGIN}/index.html`);
    await page.waitForSelector("#screen header");
    return page;
  }
  /** Nothing may be wider than the screen, and the picture is kept for a look. */
  async function look(page, name) {
    await page.waitForTimeout(80);
    const wide = await page.evaluate(() => [...document.querySelectorAll("#screen *, #dialog *")]
      .filter((n) => n.getBoundingClientRect().right > innerWidth + 1 && !n.closest("pre, #choices, .strip, .md-table-wrap, .segments input")).map((n) => n.outerHTML.slice(0, 120)));
    assert.deepEqual(wide, [], `${name}: wider than the screen`);
    if (OUT) await page.screenshot({ path: path.join(OUT, `${name}.png`) });
  }
  const calls = (page, name) => page.evaluate((n) => window.fake.calls.filter((c) => c.call === n || c.type === n), name);
  const tell = (page, event) => page.evaluate((e) => window.receive(e), event);

  // --- home: everything that waits, and an approval that is refused, allowed, or not delivered
  let page = await start();
  await look(page, "home");
  assert.equal(await page.getByText("Aspettano la tua approvazione").count(), 1);
  await page.evaluate(() => { window.fake.silent = true; });
  await page.getByRole("button", { name: "Rifiuta" }).tap();
  let [asked] = await calls(page, "decide");
  assert.deepEqual(asked.fields, { approval_id: "a1", approve: false, for_task: false });
  await page.getByText("Invio la tua risposta").waitFor();
  await tell(page, { event: "answer", ask: asked.ask, ok: false, code: "unreachable" });
  await page.getByText("Per ora non è stato deciso niente.").waitFor();
  await look(page, "home-not-decided");
  await page.evaluate(() => { window.fake.silent = false; });
  await page.getByRole("button", { name: "Consenti proprio questo comando fino alla fine dell'attività" }).tap();
  await page.getByText("Aspettano la tua approvazione").waitFor({ state: "detached" });
  asked = (await calls(page, "decide")).at(-1);
  assert.deepEqual(asked.fields, { approval_id: "a1", approve: true, for_task: true });

  // --- the details of the work, live
  await page.getByRole("button", { name: "Segui in diretta" }).tap();
  await page.getByText("Scrive i test del salvataggio").waitFor();
  await page.locator(".strip .thumb").first().waitFor();
  await look(page, "work");
  assert.equal(await page.locator(".step").count(), 8, "a step this app does not know was shown");
  assert.equal((await calls(page, "screen")).at(-1).conversation, "c1");
  await tell(page, { event: "work", task_id: "t1", last: 15, steps: [10, 11, 12, 13, 14, 15].map((id) => ({ id, at: new Date().toISOString(), k: "tool", name: "Bash", detail: id === 15 ? "lune run tests" : `lune run step ${id}` })),
    task: await page.evaluate(() => ({ ...works.get("t1").task, actions: 15 })) });
  await page.getByText("lune run tests").waitFor();
  await page.getByText("15 azioni").waitFor();
  assert.ok(await page.evaluate(() => { const b = document.querySelector(".body"); return b.scrollHeight - b.scrollTop - b.clientHeight < 2; }), "the newest step is not in sight");
  await page.evaluate(() => document.querySelector(".body").scrollTo(0, 0));
  await page.getByRole("button", { name: "Ultime novità" }).waitFor();
  await look(page, "work-top");
  // A step that arrives while a finger presses Stop does not take the tap away.
  const stop = await page.getByRole("button", { name: "Ferma" }).boundingBox();
  await page.mouse.move(stop.x + stop.width / 2, stop.y + stop.height / 2);
  await page.mouse.down();
  await tell(page, { event: "work", task_id: "t1", last: 16, steps: [{ id: 16, at: new Date().toISOString(), k: "tool", name: "Bash", detail: "while pressing" }],
    task: await page.evaluate(() => ({ ...works.get("t1").task, actions: 16 })) });
  await page.waitForTimeout(100);
  await page.mouse.up();
  await page.getByText("Fermare questo lavoro?").waitFor({ timeout: 3000 });
  await page.locator("#dialog").getByRole("button", { name: "Annulla" }).click();
  await page.getByText("while pressing").waitFor();
  await tell(page, { event: "back" });
  assert.equal((await calls(page, "work")).at(-1).fields.task_id, null, "the PC goes on telling");

  // --- a question that is no permission has its own buttons
  await page.evaluate(() => {
    const { snapshot } = window.fake;
    snapshot.approvals = [{ id: "a5", task_id: "t1", conversation_id: "c1", title: "Cambia un colore", category: "choice", target: "haiku", description: "", consequences: "", remember: null, at: new Date().toISOString(),
      advice: { model: "haiku", effort: "low", why: "Basta cambiare un valore.", chosen: ["opus", "high"] } }];
    window.receive({ event: "snapshot", snapshot });
  });
  await look(page, "home-advice");
  await page.getByRole("button", { name: "Usa Haiku · basso" }).tap();
  asked = (await calls(page, "decide")).at(-1);
  assert.deepEqual(asked.fields, { approval_id: "a5", approve: true, for_task: false });
  await page.getByText("Aspettano la tua approvazione").waitFor({ state: "detached" });

  // --- a conversation: read, look at the images, write, stop
  await page.getByRole("button", { name: /Salvataggio delle monete.*isola/ }).tap();
  await page.getByText("Come funziona").waitFor();
  await look(page, "talk");
  assert.ok(await page.evaluate(() => { const b = document.querySelector(".body"); return b.scrollHeight - b.scrollTop - b.clientHeight < 2; }), "the last message is not in sight");
  assert.equal((await calls(page, "screen")).at(-1).conversation, "c1");
  await page.locator(".thumb").nth(1).tap();
  await page.locator(".slide img").waitFor();
  await page.getByText("2 di 3").waitFor();
  assert.deepEqual((await calls(page, "image")).map((c) => c.fields.image_id), ["i2"]);
  await look(page, "viewer");
  await page.evaluate(() => { const track = document.querySelector(".track"); track.scrollTo({ left: track.clientWidth * 2, behavior: "instant" }); });
  await page.getByText("3 di 3").waitFor();
  const image = page.locator('[data-slide="i3"] img');
  await image.waitFor();
  await image.dblclick({ position: { x: 40, y: 40 } });
  assert.match(await image.getAttribute("class"), /large/);
  assert.equal((await calls(page, "screen")).at(-1).back, true);
  await tell(page, { event: "back" });
  assert.equal(await page.locator("#viewer").isVisible(), false);
  await page.locator(".thumb img").nth(1).waitFor();

  await page.getByText("In diretta").tap();
  await page.getByText("Claude lo legge appena possibile").waitFor();
  await page.locator("#model").selectOption("sonnet");
  await page.locator("#effort").selectOption("low");
  await page.locator("#windows").selectOption("2");
  await page.locator("#mode").selectOption("acceptEdits");
  await page.locator("#prompt").fill("Usa anche tu <b>UpdateAsync</b>\nper l'inventario");
  await look(page, "talk-writing");
  await page.getByRole("button", { name: "Invia", exact: true }).tap();
  [asked] = await calls(page, "send");
  assert.deepEqual(asked.fields, { text: "Usa anche tu <b>UpdateAsync</b>\nper l'inventario", conversation_id: "c1", project_id: null, delivery: "live", model: "sonnet", permission_mode: "acceptEdits", effort: "low", limit_windows: 2 });
  await page.getByText("Consegnato: Claude lo legge mentre lavora").waitFor();
  assert.equal(await page.locator(".bubble b").count(), 0, "text of a message became markup");
  assert.equal(await page.locator("#prompt").inputValue(), "");
  await tell(page, { event: "message", conversation_id: "c1", message: { id: "m5", role: "user", text: asked.fields.text, at: new Date().toISOString(), images: [] } });
  assert.equal(await page.getByText("UpdateAsync</b>").count(), 1, "the PC's copy replaces the one written here");
  await page.locator("#prompt").fill("testo in corso");
  await tell(page, { event: "snapshot", snapshot: await page.evaluate(() => ({ ...window.fake.snapshot, limit: { five_hour: 0.5, seven_day: 0.3 } })) });
  assert.equal(await page.locator("#prompt").inputValue(), "testo in corso", "news took away what was being written");
  await page.locator("#prompt").fill("");
  await page.getByRole("button", { name: "Ferma" }).tap();
  await page.getByText("Fermare questo lavoro?").waitFor();
  await look(page, "talk-stop");
  await page.locator("#dialog").getByRole("button", { name: "Ferma" }).tap();
  assert.deepEqual((await calls(page, "cancel")).map((c) => c.fields.task_id), ["t1"]);
  await page.getByText("Lo fermo...").waitFor();

  // --- a request that does not arrive says so, and its text can be used again
  await page.evaluate(() => { window.fake.silent = true; });
  await page.locator("#prompt").fill("Aggiungi i test");
  await page.getByRole("button", { name: "Invia", exact: true }).tap();
  await page.getByText("Invio...", { exact: true }).waitFor();
  asked = (await calls(page, "send")).at(-1);
  await tell(page, { event: "answer", ask: asked.ask, ok: false, code: "unreachable" });
  await page.getByText("la richiesta può ancora partire: controlla prima di inviarla di nuovo").waitFor();
  assert.equal(await page.locator("#prompt").inputValue(), "Aggiungi i test", "the text went back to the box");
  await look(page, "talk-unanswered");
  await tell(page, { event: "answer", ask: asked.ask, ok: true, data: { conversation_id: "c1", task_id: "t", delivery: "queued" } });
  await page.getByText("Consegnato: aspetta in coda").waitFor();
  assert.equal(await page.locator("#prompt").inputValue(), "", "a late answer takes the text away again");
  assert.equal(await page.getByText("controlla prima di inviarla").count(), 0);
  await page.locator("#prompt").fill("Aggiungi anche la guida");
  await page.getByRole("button", { name: "Invia", exact: true }).tap();
  asked = (await calls(page, "send")).at(-1);
  await tell(page, { event: "answer", ask: asked.ask, ok: false, code: "offline" });
  await page.getByText("Non consegnato: non è partito niente.").waitFor();
  await look(page, "talk-not-delivered");
  await page.getByRole("button", { name: "Modifica" }).tap();
  assert.equal(await page.locator("#prompt").inputValue(), "Aggiungi anche la guida");
  assert.equal(await page.getByText("Non consegnato").count(), 0);

  // --- a new conversation
  await page.evaluate(() => { window.fake.silent = false; });
  await page.getByRole("button", { name: "Indietro" }).tap();
  await page.getByRole("button", { name: "Nuova conversazione" }).tap();
  await look(page, "new");
  await page.locator("#project").selectOption("p2");
  await page.locator("#prompt").fill("Modella una botte");
  await page.getByRole("button", { name: "Invia", exact: true }).tap();
  await page.locator(".msg.user:not(.sending, .started)", { hasText: "Modella una botte" }).waitFor();
  assert.equal(await page.locator(".msg").count(), 1);
  asked = (await calls(page, "send")).at(-1);
  assert.deepEqual([asked.fields.conversation_id, asked.fields.project_id, asked.fields.delivery], [null, "p2", "queue"]);
  assert.equal((await calls(page, "open")).at(-1).fields.conversation_id, "c9");

  // --- a notification opens its conversation; the settings; the end of the connection
  await tell(page, { event: "go", conversation_id: "c2" });
  await page.getByRole("heading", { name: "Modella una cassa di legno low poly" }).waitFor();
  await tell(page, { event: "back" });
  await page.getByRole("button", { name: "Impostazioni" }).tap();
  await look(page, "settings");
  await page.getByRole("switch", { name: "Quando ha finito tutto" }).tap();
  assert.deepEqual((await calls(page, "settings")).at(-1).settings, { notify: { approval: true, all_done: false, failed: true, question: true } });
  await page.getByText("English").tap();
  await page.getByRole("heading", { name: "Settings" }).waitFor();
  await page.getByText("Dark").tap();
  await page.locator('html[data-theme="dark"]').waitFor();
  await look(page, "settings-english-dark");
  await page.getByRole("button", { name: "Disconnect" }).tap();
  await page.locator("#dialog").getByRole("button", { name: "Disconnect" }).tap();
  assert.equal((await calls(page, "unpair")).length, 1);
  await page.evaluate(() => window.receive({ ...window.fake.state, paired: false }));
  await tell(page, { event: "unpaired", ok: false });
  await page.getByText("remove this phone there too").waitFor();
  await look(page, "pairing-english-dark");

  // --- pairing
  page = await start({ state: { paired: false, reach: "asking" } });
  await look(page, "pairing");
  await page.locator("#code").fill("7k3m9qx2abcdefgh0123");
  await page.getByRole("button", { name: "Collega", exact: true }).tap();
  assert.equal((await calls(page, "pair"))[0].text.replaceAll(" ", ""), "7K3M9QX2ABCDEFGH0123");
  await page.getByText("Mi collego al PC").waitFor();
  await tell(page, { event: "paired", ok: false, code: "unreachable" });
  await page.getByText("Il PC non ha risposto.").waitFor();
  await look(page, "pairing-failed");
  await tell(page, { event: "link", text: "devflow://pair?v=1&c=7K3M9QX2ABCDEFGH0123&r=https%3A%2F%2Frelay.example" });
  await page.getByText("Usa il relay https://relay.example.").waitFor();
  await look(page, "pairing-link");
  await page.locator("#dialog").getByRole("button", { name: "Annulla" }).tap();
  assert.equal((await calls(page, "pair")).length, 1);
  await page.evaluate(() => window.receive({ ...window.fake.state, paired: true, notifications: false, battery: false }));
  await tell(page, { event: "paired", ok: true });
  await page.getByText("Connesso a PC-DI-MARCO").waitFor();
  await look(page, "connected");
  await page.getByRole("button", { name: "Attiva" }).tap();
  assert.equal((await calls(page, "fix"))[0].what, "notifications");

  // --- the PC is off; this phone may only read; a text too long to be allowed here
  const long = { id: "a9", task_id: "t", conversation_id: "c1", title: "Pulizia", category: "destructive_file_operation", target: "Bash", description: "rm -rf build\n".repeat(60), consequences: "", remember: null, at: new Date().toISOString(), cut: true };
  page = await start({ state: { reach: "no", dark: true, notifications: false }, snapshot: { approvals: [long] } });
  await page.getByText("PC-DI-MARCO non risponde").waitFor();
  assert.equal(await page.getByRole("button", { name: "Consenti", exact: true }).count(), 0);
  await look(page, "home-dark-unreachable");
  await page.getByRole("button", { name: "Mostra tutto" }).tap();
  await page.getByRole("button", { name: "Mostra meno" }).waitFor();
  assert.ok(await page.locator("pre").evaluate((n) => n.clientHeight) > 900);
  page = await start({ snapshot: { permissions: { submit: false, approve: false } } });
  assert.equal(await page.getByRole("button", { name: "Rifiuta" }).count(), 0);
  assert.equal(await page.getByRole("button", { name: "Nuova conversazione" }).count(), 0);
  await page.getByRole("button", { name: /Salvataggio delle monete.*isola/ }).tap();
  await page.getByText("Questo telefono può solo leggere").waitFor();
  assert.equal(await page.locator("#prompt").count(), 0);
  page = await start({ snapshot: null });
  await page.getByText("Caricamento...").waitFor();
  page = await start({ snapshot: { running: [], approvals: [], questions: [], conversations: [] }, state: { language: "en" } });
  await page.getByText("No conversations yet").waitFor();
  await look(page, "home-empty-english");

  // --- what the pages may do
  page = await start();
  const blocked = await page.evaluate(async () => {
    const tries = [];
    await fetch("https://ntfy.sh/x").catch(() => tries.push("fetch"));
    const script = document.createElement("script");
    script.textContent = "window.ran = true";
    document.head.append(script);
    if (!window.ran) tries.push("inline script");
    return tries;
  });
  assert.deepEqual(blocked, ["fetch", "inline script"]);
  problems.splice(0, problems.length, ...problems.filter((p) => !/Content Security Policy|Failed to fetch/.test(p)));
  assert.deepEqual(problems, []);

  // --- the pictures of docs/telefono.md
  if (OUT) {
    const picture = (page, name) => page.screenshot({ path: path.join(OUT, `phone-${name}.png`) });
    page = await start({}, 2);
    await page.evaluate(() => { const s = window.fake.snapshot; s.questions = []; window.receive({ event: "snapshot", snapshot: s }); });
    await picture(page, "home");
    await page.getByRole("button", { name: /Salvataggio delle monete.*isola/ }).tap();
    await page.getByText("Come funziona").waitFor();
    await picture(page, "chat");
    page = await start({}, 2);
    await page.getByRole("button", { name: "Segui in diretta" }).tap();
    await page.getByText("Scrive i test del salvataggio").waitFor();
    await page.waitForTimeout(300);
    await picture(page, "lavoro");
    page = await start({ state: { paired: false } }, 2);
    await picture(page, "collega");
    page = await start({ state: { dark: true } }, 2);
    await page.getByRole("button", { name: /Salvataggio delle monete.*isola/ }).tap();
    await page.getByText("Come funziona").waitFor();
    await picture(page, "scuro");
  }
  await browser.close();
  console.log("screens: all checks passed");
}

main().catch((error) => { console.error(error); process.exit(1); });
