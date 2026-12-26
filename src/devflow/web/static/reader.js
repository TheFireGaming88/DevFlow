// Markdown files, read in the page: the chips under an answer, the names in its text that
// open the file, and the reader itself. A file's text only ever becomes text nodes.
"use strict";

const DOC_NAME = /\.(md|markdown)$/i;
// A link written out, or a path or name ending in .md in running text.
const DOC_MENTION = /\[([^[\]\n]+)\]\(\s*<?([^()<>\n]+?\.(?:md|markdown))(?:#[^()\s]*)?>?\s*\)|(?:[A-Za-z]:)?[\p{L}\p{N}_\-./\\~@+]+\.(?:md|markdown)(?![\p{L}\p{N}_\\/-]|\.[\p{L}\p{N}])/giu;
const PICTURE_NAME = /\.(png|jpe?g|gif|webp)$/i;

function documentChips(conversationId, documents) {
  return el("div", { class: "doc-chips", role: "group", "aria-label": t("docs.files") }, documents.map((d) => {
    const fresh = d.state === "new";
    return el("button", { type: "button", class: "doc-chip", title: d.folder === "." ? d.name : `${d.folder}/`, "data-path": d.path,
      onclick: () => openDocument(conversationId, d.path) },
    icon("file"), el("span", { class: "doc-name" }, d.name), el("span", { class: `doc-state ${d.state}` }, t(fresh ? "docs.new" : "docs.changed")));
  }));
}

const docButton = (conversationId, path, children, title) =>
  el("button", { type: "button", class: "doc-link", title, onclick: () => openDocument(conversationId, path) }, children);

// --- names in an answer ----------------------------------------------------------------

let docMentions = [];

// Marks what names a Markdown file in a message; it opens the reader once the server says
// the file is there, and stays plain text otherwise.
function linkDocuments(root, conversationId) {
  if (!conversationId) return;
  const before = docMentions.length;
  const mark = (node, name, label) => docMentions.push({ node, name, label, conversationId });
  const walk = (parent) => {
    for (const node of [...parent.childNodes]) {
      if (node.nodeName === "CODE") {
        const name = node.textContent.trim().replace(/:\d+(:\d+)?$/, "");
        if (DOC_NAME.test(name) && !name.includes("://")) mark(node, name, null);
      } else if (node.nodeType === Node.ELEMENT_NODE) {
        if (!["PRE", "A", "BUTTON"].includes(node.nodeName)) walk(node);
      } else if (/\.(md|markdown)/i.test(node.textContent)) {
        const text = node.textContent;
        const parts = [];
        let last = 0;
        for (const m of text.matchAll(DOC_MENTION)) {
          const name = m[2] || m[0];
          if (name.includes("://") || /^(\/\/|\\\\)/.test(name) || text.slice(0, m.index).endsWith(":")) continue;
          const span = el("span", {}, m[0]);
          parts.push(text.slice(last, m.index), span);
          mark(span, m[2] ? decodedPath(name) : name, m[1] || null);
          last = m.index + m[0].length;
        }
        if (parts.length) node.replaceWith(...parts, text.slice(last));
      }
    }
  };
  walk(root);
  if (!before && docMentions.length) queueMicrotask(() => askDocuments().catch(() => {}));
}

async function askDocuments() {
  const marks = docMentions;
  docMentions = [];
  for (const id of new Set(marks.map((m) => m.conversationId))) {
    const mine = marks.filter((m) => m.conversationId === id);
    const names = [...new Set(mine.map((m) => m.name))];
    const found = {};
    for (let at = 0; at < names.length; at += 40) {
      const query = new URLSearchParams(names.slice(at, at + 40).map((n) => ["name", n]));
      Object.assign(found, await api(`/api/conversations/${id}/documents?${query}`));
    }
    for (const { node, name, label } of mine) {
      if (!Object.hasOwn(found, name)) continue;
      const button = docButton(id, found[name], [], t("docs.open", { name }));
      node.replaceWith(button);
      button.append(label || node);
    }
  }
}

function decodedPath(text) {
  try { return decodeURIComponent(text); } catch { return text; }
}

// --- the reader ------------------------------------------------------------------------

// Where a link or a picture of a file points: from the file's folder, else from the project.
function fromDocument(path, target) {
  const rel = decodedPath(target.split(/[?#]/)[0]);
  if (/^([\\/]{2}|[A-Za-z]:)/.test(rel)) return rel;
  if (/^[\\/]/.test(rel)) return rel.slice(1);
  return `${path.replace(/[\\/][^\\/]*$/, "")}/${rel}`;
}

function renderDocument(doc, conversationId, open, article) {
  const scheme = /^[a-z][a-z0-9+.-]+:/i; // one letter is a Windows drive
  const address = `/api/conversations/${encodeURIComponent(conversationId)}/document/picture?path=`;
  return window.renderMarkdown(doc.text, {
    link: (target, label) => {
      if (target.startsWith("#")) {
        return el("button", { type: "button", class: "doc-link", onclick: () => {
          const wanted = decodedPath(target.slice(1)).toLowerCase();
          [...article.querySelectorAll("[data-anchor]")].find((h) => h.dataset.anchor === wanted)?.scrollIntoView({ block: "start" });
        } }, label);
      }
      if (scheme.test(target) || !DOC_NAME.test(target.split(/[?#]/)[0])) return null;
      return el("button", { type: "button", class: "doc-link", title: target, onclick: () => open(fromDocument(doc.path, target)) }, label);
    },
    image: (target, alt) => {
      // Nothing is loaded from the web: a picture there is a link to it.
      if (/^https?:\/\//i.test(target)) return link(alt || target, target);
      if (scheme.test(target) || !PICTURE_NAME.test(target.split(/[?#]/)[0])) return null;
      const picture = el("img", { src: address + encodeURIComponent(fromDocument(doc.path, target)), alt: alt || "", loading: "lazy",
        onerror: () => picture.replaceWith(el("span", { class: "doc-missing" }, t("docs.picture_missing", { name: alt || target }))) });
      return picture;
    },
  });
}

function openDocument(conversationId, path) {
  document.querySelector("dialog.docview")?.close();
  const back = [];
  let doc = null;
  let mode = local.get("docview") === "original" ? "original" : "formatted";
  const title = el("h2", {});
  const where = el("p", { class: "doc-where" });
  const note = el("div", { class: "remark warn", role: "status", hidden: true });
  const article = el("article", { class: "md doc" });
  const scroll = el("div", { class: "doc-body", tabindex: "0", autofocus: true }, article);
  const dialog = el("dialog", { class: "docview", "aria-label": t("docs.title") });
  const base = `/api/conversations/${encodeURIComponent(conversationId)}/document`;
  const iconButton = (name, text, onclick) => button("", onclick, { kind: "icon-btn", icon: name, title: text, small: false, attrs: { "aria-label": text } });
  const goBack = iconButton("chevron", t("docs.back"), () => load(back.pop()));
  goBack.classList.add("doc-back");
  const copy = iconButton("copy", t("common.copy"), () => doc && copyText(doc.text));
  const folder = iconButton("folder", t("projects.open_folder"), () => doc && post(`${base}/folder?path=${encodeURIComponent(doc.path)}`));

  const say = (text) => {
    note.hidden = !text;
    note.replaceChildren(...(text ? [icon("warn"), el("span", {}, text)] : []));
  };
  function draw() {
    article.classList.toggle("raw", mode === "original");
    article.replaceChildren(...(mode === "original" ? [el("pre", { class: "doc-raw" }, doc.text)]
      : renderDocument(doc, conversationId, (to) => { back.push(doc.path); load(to); }, article)));
    goBack.hidden = !back.length;
    say(doc.truncated ? t("docs.truncated") : "");
  }
  async function load(to) {
    try {
      doc = await api(`${base}?path=${encodeURIComponent(to)}`);
    } catch (err) {
      if (back.at(-1) === doc?.path) back.pop(); // the link that led nowhere
      if (err.status !== 404) return report(err);
      if (doc) return toast(t("docs.gone"), "bad");
      title.textContent = to.split(/[\\/]/).pop();
      return say(t("docs.gone"));
    }
    title.textContent = doc.name;
    where.textContent = where.title = doc.relative.slice(0, -doc.name.length); // the folder, if any
    where.hidden = !where.textContent;
    draw();
    scroll.scrollTop = 0;
  }
  // The file as it is now, without losing the place where someone is reading.
  async function look() {
    if (!doc || document.hidden) return;
    const shown = doc.path;
    try {
      const now = await api(`${base}?path=${encodeURIComponent(shown)}&known=${encodeURIComponent(doc.version)}`);
      if (shown !== doc.path) return;
      if (now.unchanged) return say(doc.truncated ? t("docs.truncated") : ""); // back again
      const at = scroll.scrollTop;
      doc = now;
      draw();
      scroll.scrollTop = at;
    } catch (err) {
      if (err.status === 404 && shown === doc.path) say(t("docs.gone"));
    }
  }
  const timer = setInterval(look, 2500);
  const views = segments("docview", [["formatted", t("docs.formatted")], ["original", t("docs.original")]], mode, (value) => {
    mode = value;
    local.set("docview", value);
    if (doc) draw();
    scroll.scrollTop = 0;
  });
  views.setAttribute("aria-label", t("docs.view"));
  dialog.append(el("div", { class: "doc-head" }, goBack, el("div", { class: "doc-titles" }, title, where), views,
    el("div", { class: "doc-tools" }, copy, folder, iconButton("close", t("common.close"), () => dialog.close()))), note, scroll);
  goBack.hidden = true;
  dialog.addEventListener("click", (e) => { if (e.target === dialog) dialog.close(); });
  dialog.addEventListener("close", () => { clearInterval(timer); dialog.remove(); });
  document.body.append(dialog);
  dialog.showModal();
  load(path).catch(report);
}
