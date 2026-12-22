// The Phone page: installing the app, pairing with a QR code, and the paired phones.
"use strict";

const phone = {
  data: null,   // the last state from the server
  drawn: "",    // what is on the page, to leave it alone while nothing changed
  code: null,   // the open pairing code: { code, qr, until }
  timer: null,
};

async function renderPhone() {
  phone.drawn = "";
  await refreshPhone();
}

// Asks again while the page is open, so that a new phone shows up by itself.
async function refreshPhone() {
  clearTimeout(phone.timer);
  try {
    phone.data = await api("/api/mobile");
    drawPhone();
  } finally {
    if (state.view === "phone") phone.timer = setTimeout(() => refreshPhone().catch(() => {}), 2000);
  }
}

function drawPhone() {
  const { used_today, pairing, ...rest } = phone.data;
  if (pairing?.state !== "waiting") phone.code = null;
  const now = JSON.stringify([rest, pairing?.state, pairing?.device_id, phone.code?.code]);
  if (now !== phone.drawn) {
    phone.drawn = now;
    const { devices } = phone.data;
    $("view-phone").replaceChildren(...[
      pageHead(t("view.phone"), t("phone.intro")),
      phoneConnection(),
      phoneInstall(),
      phonePairing(),
      devices.length ? el("h3", { class: "section" }, t("phone.devices")) : null,
      ...devices.map(phoneCard),
      el("p", { class: "fine" }, t("phone.privacy", { relay: phoneRelay() }), " ", el("span", { id: "phone-used" })),
    ].filter(Boolean));
  }
  $("phone-used").textContent = t("phone.used", { n: used_today, max: phone.data.daily_limit });
  tickPhone();
}

const phoneRelay = () => new URL(phone.data.relay).host;

function phoneConnection() {
  const { enabled, connection, problem, devices } = phone.data;
  const relay = phoneRelay();
  const remark = (kind, name, text) => el("div", { class: `remark ${kind}`, role: "status" }, icon(name), el("span", {}, text));
  if (!enabled) return remark("warn", "warn", t("phone.disabled"));
  if (connection === "other") return remark("warn", "warn", t("phone.other"));
  if (problem?.kind === "limit") return remark("warn", "warn", t("phone.limit"));
  if (problem?.kind === "server") return remark("bad", "warn", t("phone.server_problem", { relay, detail: problem.detail }));
  if (problem) return remark("bad", "warn", t("phone.no_network", { relay }));
  if (!devices.length) return null;
  return connection === "connected" ? remark("good", "check", t("phone.connected")) : remark("", "clock", t("phone.connecting"));
}

const phoneStep = (mark, done, ...body) => el("div", { class: `step ${done ? "done" : ""}`.trim() },
  el("span", { class: "step-mark" }, done ? icon("check") : mark), el("div", { class: "step-body" }, body));
const phoneQr = (src, alt, ...beside) => el("div", { class: "qr-row" },
  el("img", { class: "qr", src, alt }), el("div", { class: "qr-text" }, beside));

function phoneInstall() {
  const address = phone.data.app_link;
  return phoneStep("1", false,
    el("h3", {}, t("phone.install")),
    phoneQr("/api/mobile/app.svg", t("phone.install_qr"),
      el("p", {}, t("phone.install_text")),
      muted(t("phone.install_samsung")),
      el("div", { class: "actions" },
        link(t("phone.install_link"), address),
        button(t("phone.copy_link"), () => copyText(address), { icon: "copy" }))));
}

function phonePairing() {
  const { enabled, pairing, devices, connection } = phone.data;
  const start = (label, kind = "primary") => button(label, async () => {
    const made = await post("/api/mobile/pairing");
    phone.code = { ...made, until: Date.now() + made.seconds_left * 1000 };
    await refreshPhone();
  }, { kind, icon: "phone", small: false, disabled: !enabled || connection === "other" });
  const paired = pairing?.state === "paired" && devices.find((d) => d.id === pairing.device_id);
  if (phone.code) {
    return phoneStep("2", false,
      el("h3", {}, t("phone.pair")),
      phoneQr(`data:image/svg+xml,${encodeURIComponent(phone.code.qr)}`, t("phone.pair_qr"),
        el("p", {}, t("phone.scan")),
        muted(t("phone.type_code")),
        el("p", { class: "pair-code" }, phone.code.code),
        el("p", { class: "fine", id: "phone-left" }),
        el("div", { class: "actions" }, button(t("common.cancel"), async () => {
          await api("/api/mobile/pairing", { method: "DELETE" });
          phone.code = null;
          await refreshPhone();
        }))));
  }
  const said = {
    expired: () => t("phone.expired"), locked: () => t("phone.locked"), waiting: () => t("phone.elsewhere"),
  }[pairing?.state];
  return phoneStep("2", Boolean(paired),
    el("h3", {}, paired ? t("phone.paired", { name: paired.name }) : t("phone.pair")),
    el("p", { role: "status" }, paired ? t("phone.paired_text") : said ? said() : t("phone.pair_text")),
    el("div", { class: "actions" }, paired || devices.length ? start(t("phone.pair_another"), "") : start(t("phone.pair"))));
}

// The time left runs between two answers of the server.
function tickPhone() {
  const left = $("phone-left");
  clearInterval(tickPhone.timer);
  if (!left) return;
  const show = () => {
    const seconds = Math.max(0, Math.round((phone.code?.until - Date.now()) / 1000) || 0);
    left.textContent = t("phone.left", { time: `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}` });
  };
  show();
  tickPhone.timer = setInterval(show, 1000);
}

function phoneCard(device) {
  const path = `/api/mobile/devices/${device.id}`;
  const change = async (body) => { await api(path, { method: "PATCH", body }); await refreshPhone(); };
  const permission = (key, title, text) => el("div", { class: "setting" },
    el("div", {}, el("strong", {}, title), muted(text)),
    switchBox(device.permissions[key], title, (on, box) => change({ [key]: on }).catch((err) => { box.checked = !on; report(err); })));
  return el("div", { class: "card" },
    el("div", { class: "card-head" }, icon("phone"), el("h3", {}, device.name),
      el("span", { class: "spacer" }),
      button(t("phone.rename"), async () => {
        const name = await askText({ title: t("phone.rename"), label: t("phone.name"), ok: t("common.save"), value: device.name });
        if (name && name !== device.name) await change({ name: name.slice(0, 60) });
      }, { kind: "quiet", icon: "edit" }),
      button(t("phone.remove"), async () => {
        const sure = await askConfirm({ title: t("phone.remove_title", { name: device.name }), text: t("phone.remove_text"), ok: t("phone.remove"), danger: true });
        if (!sure) return;
        await api(path, { method: "DELETE" });
        toast(t("phone.removed", { name: device.name }));
        await refreshPhone();
      }, { kind: "quiet danger", icon: "trash" })),
    el("div", { class: "facts-row" },
      device.model ? el("span", {}, device.model) : null,
      el("span", {}, t("phone.since", { when: day(device.created_at) })),
      el("span", {}, device.seen_at ? t("phone.seen", { when: when(device.seen_at) }) : t("phone.never_seen"))),
    el("div", {},
      permission("submit", t("phone.submit"), t("phone.submit_text")),
      permission("approve", t("phone.approve"), t("phone.approve_text"))));
}
