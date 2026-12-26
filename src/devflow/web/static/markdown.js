// A small Markdown subset for chat messages, built from DOM nodes only.
//
// Every piece of text becomes a text node and every element is made with
// document.createElement, so nothing in a message is ever parsed as HTML. Links are
// kept only for http(s) URLs. Supported: fenced code blocks, headings, bullet and
// numbered lists, block quotes, simple pipe tables, paragraphs (line breaks kept),
// inline code, bold, single-asterisk emphasis and links. Anything else stays as written.
//
// A whole file (`doc`, given to renderMarkdown by the reader) also gets all six heading
// levels, nested and task lists, rules, struck text, images and links to other files. What
// a link or an image becomes is up to `doc.link(target, children)` and `doc.image(src, alt)`,
// which answer null when it is to stay as written. HTML in a file is shown as text.

(function () {
  const CODE_BOLD_LINK = /(`[^`\n]+`)|(\*\*[^*\n]+\*\*)|(\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\))/;
  // The asterisks touch the text and stand apart from words and paths, so sums, file
  // patterns and list bullets stay as they are.
  const EMPHASIS = /(?<![\p{L}\p{N}_*\\/])\*(?![\s*.,/)])((?:`[^`\n]+`|[^*`\n])+)(?<!\s)\*(?![\p{L}\p{N}_*])/;
  const INLINE = new RegExp(`${CODE_BOLD_LINK.source}|${EMPHASIS.source}`, "gu");

  // In a file: any link or image target, __bold__ and ~~struck~~ too.
  const TARGET = /(<[^<>\n]*>|(?:[^\s()]|\([^\s()]*\))+)(?:\s+"[^"\n]*")?/.source;
  const DOC_INLINE = new RegExp([
    /(`[^`\n]+`)/.source,
    /(?:\*\*([^*\n]+)\*\*|(?<![\p{L}\p{N}_])__([^_\n]+)__(?![\p{L}\p{N}_]))/.source,
    `(!?)\\[((?:[^\\[\\]\\n]|\\[[^\\[\\]\\n]*\\])*)\\]\\(\\s*${TARGET}\\s*\\)`,
    /~~([^~\n]+)~~/.source,
    EMPHASIS.source,
  ].join("|"), "gu");
  const LONG_LINE = 20000; // longer ones are not searched: the patterns would be too slow
  const DEEPEST = 8; // of lists and quotes inside one another
  const ITEM = /^(\s*)([-*+]|\d{1,9}[.)])(\s+|$)(.*)$/;
  const FENCE = /^\s*(`{3,}|~{3,})\s*([^`]*)$/;
  const RULE = /^\s{0,3}([-*_])(\s*\1){2,}\s*$/;

  function make(tag, cls, children) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    for (const child of children || []) node.append(child);
    return node;
  }

  function anchor(href, children) {
    const a = make("a", null, children);
    a.href = href;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    return a;
  }

  function docInline(text, doc) {
    if (text.length > LONG_LINE) return [document.createTextNode(text)];
    const out = [];
    let last = 0;
    for (const m of text.matchAll(DOC_INLINE)) {
      let node = null;
      if (m[1]) node = make("code", null, [document.createTextNode(m[1].slice(1, -1))]);
      else if (m[2] ?? m[3]) node = make("strong", null, docInline(m[2] ?? m[3], doc));
      else if (m[6] !== undefined) {
        const target = m[6].replace(/^<|>$/g, "");
        const web = /^https?:\/\//i.test(target);
        if (m[4]) node = doc.image(target, m[5]);
        else {
          const label = docInline(m[5] || target, doc);
          node = web ? anchor(target, label) : doc.link(target, label);
        }
      } else if (m[7]) node = make("del", null, docInline(m[7], doc));
      else node = make("em", null, docInline(m[8], doc));
      if (!node) continue;
      if (m.index > last) out.push(document.createTextNode(text.slice(last, m.index)));
      out.push(node);
      last = m.index + m[0].length;
    }
    if (last < text.length) out.push(document.createTextNode(text.slice(last)));
    return out;
  }

  function inline(text, doc) {
    if (doc) return docInline(text, doc);
    const out = [];
    let last = 0;
    for (const m of text.matchAll(INLINE)) {
      if (m.index > last) out.push(document.createTextNode(text.slice(last, m.index)));
      if (m[1]) out.push(make("code", null, [document.createTextNode(m[1].slice(1, -1))]));
      else if (m[2]) out.push(make("strong", null, [document.createTextNode(m[2].slice(2, -2))]));
      else if (m[6]) out.push(make("em", null, inline(m[6])));
      else out.push(anchor(m[5], [document.createTextNode(m[4])]));
      last = m.index + m[0].length;
    }
    if (last < text.length) out.push(document.createTextNode(text.slice(last)));
    return out;
  }

  function withBreaks(lines, doc) {
    const out = [];
    lines.forEach((line, i) => {
      // In a file a single line break is only a space, as usual in Markdown.
      if (i) out.push(doc && !/( {2,}|\\)$/.test(lines[i - 1]) ? document.createTextNode(" ") : document.createElement("br"));
      out.push(...inline(doc ? line.replace(/\\$/, "") : line, doc));
    });
    return out;
  }

  function cells(line) {
    return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
  }

  const indentOf = (line) => line.length - line.trimStart().length;

  // A list of a file with what is inside its items; answers where it ends.
  function list(lines, from, doc, depth) {
    const first = ITEM.exec(lines[from]);
    const ordered = /\d/.test(first[2]);
    const items = [];
    let i = from;
    while (i < lines.length) {
      const m = ITEM.exec(lines[i]);
      if (!m || m[1].length > first[1].length + 1 || /\d/.test(m[2]) !== ordered) break;
      const inner = [m[4]];
      const width = m[1].length + m[2].length + 1;
      for (i += 1; i < lines.length; i += 1) {
        const line = lines[i];
        if (!line.trim()) {
          // A blank line belongs to the item when more of it follows.
          let next = i + 1;
          while (next < lines.length && !lines[next].trim()) next += 1;
          if (next >= lines.length || indentOf(lines[next]) <= m[1].length) break;
          inner.push("");
          continue;
        }
        if (indentOf(line) <= m[1].length + 1 && (ITEM.test(line) || /^\s*(#|>|\||```|~~~)/.test(line) || !inner.at(-1))) break;
        inner.push(line.slice(Math.min(indentOf(line), width)));
      }
      const task = /^\[([ xX])\](?:\s+|$)/.exec(inner[0]);
      if (task) inner[0] = inner[0].slice(task[0].length);
      let body = blocksOf(inner, doc, depth + 1);
      if (body[0]?.tagName === "P") body = [...body[0].childNodes, ...body.slice(1)];
      if (task) {
        const box = make("input", null, []);
        box.type = "checkbox";
        box.disabled = true;
        box.checked = task[1] !== " ";
        body = [box, ...body];
      }
      items.push(make("li", task ? "task" : null, body));
      while (i < lines.length && !lines[i].trim() && ITEM.test(lines[i + 1] || "")) i += 1;
    }
    const node = make(ordered ? "ol" : "ul", null, items);
    if (ordered) node.start = parseInt(first[2], 10);
    return [node, i];
  }

  // The words of a heading as a link inside the file names them.
  const slug = (text) => text.toLowerCase().replace(/[^\p{L}\p{N}\s_-]/gu, "").trim().replace(/\s/g, "-");

  function render(text, doc) {
    const lines = String(text || "").replace(/\r\n?/g, "\n").split("\n");
    const head = [];
    if (doc) {
      // Settings at the top of a file (front matter) are shown as they are.
      const end = lines[0] === "---" ? lines.indexOf("---", 1) : -1;
      if (end > 0) head.push(make("pre", "front", [make("code", null, [document.createTextNode(lines.splice(0, end + 1).slice(1, -1).join("\n"))])]));
    }
    return [...head, ...blocksOf(lines, doc, 0)];
  }

  function blocksOf(lines, doc, depth) {
    if (depth > DEEPEST) return [make("p", null, [document.createTextNode(lines.join("\n"))])];
    const blocks = [];
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      const fence = doc ? line.match(FENCE) : line.match(/^\s*```\s*([\w+-]*)\s*$/);
      if (fence) {
        const body = [];
        const mark = doc ? fence[1] : "```";
        const closes = (l) => l.trim().startsWith(mark) && !l.trim().replaceAll(mark[0], "");
        const indent = doc ? indentOf(line) : 0;
        i += 1;
        while (i < lines.length && !closes(lines[i])) body.push(lines[i++].slice(Math.min(indentOf(lines[i - 1]), indent)));
        i += 1; // the closing fence (or the end)
        const language = /^[\w+-]*/.exec((doc ? fence[2] : fence[1]).trim())[0];
        const code = make("code", language ? `language-${language}` : null,
          [document.createTextNode(body.join("\n"))]);
        blocks.push(make("pre", null, [code]));
        continue;
      }
      if (!line.trim()) { i += 1; continue; }
      if (doc && /^\s*<!--/.test(line)) { // a comment is for who edits the file
        while (i < lines.length && !lines[i].includes("-->")) i += 1;
        const rest = (lines[i] || "").split("-->").slice(1).join("-->");
        if (rest.trim()) lines = lines.with(i, rest);
        else i += 1;
        continue;
      }
      if (doc && RULE.test(line)) { blocks.push(make("hr", null, [])); i += 1; continue; }
      const heading = line.match(/^(#{1,6})\s+(.*)$/);
      if (heading) {
        const level = Math.min(heading[1].length, 3);
        const words = doc ? heading[2].replace(/\s+#+\s*$/, "") : heading[2];
        const node = make(doc ? `h${heading[1].length}` : `h${level + 2}`, "md-heading", inline(words, doc));
        if (doc) node.dataset.anchor = slug(node.textContent);
        blocks.push(node);
        i += 1;
        continue;
      }
      const bullet = /^\s*[-*+]\s+/;
      const number = /^\s*\d+[.)]\s+/;
      if (doc && ITEM.test(line)) {
        const [node, next] = list(lines, i, doc, depth);
        blocks.push(node);
        i = next;
        continue;
      }
      if (bullet.test(line) || number.test(line)) {
        const ordered = number.test(line) && !bullet.test(line);
        const pattern = ordered ? number : bullet;
        const items = [];
        while (i < lines.length && pattern.test(lines[i])) {
          items.push(make("li", null, inline(lines[i].replace(pattern, ""))));
          i += 1;
        }
        blocks.push(make(ordered ? "ol" : "ul", null, items));
        continue;
      }
      if (/^\s*>/.test(line)) {
        const quoted = [];
        while (i < lines.length && /^\s*>/.test(lines[i])) quoted.push(lines[i++].replace(/^\s*>\s?/, ""));
        blocks.push(make("blockquote", null, doc ? blocksOf(quoted, doc, depth + 1) : withBreaks(quoted)));
        continue;
      }
      if (/^\s*\|.*\|\s*$/.test(line)) {
        const rows = [];
        while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) rows.push(lines[i++]);
        const isRule = (r) => cells(r).every((c) => /^:?-{2,}:?$/.test(c));
        const body = rows.filter((r) => !isRule(r));
        const head = rows.length > 1 && isRule(rows[1]) ? body.shift() : null;
        const tr = (r, tag) => make("tr", null, cells(r).map((c) => make(tag, null, inline(c, doc))));
        const table = make("table", "md-table", [
          ...(head ? [make("thead", null, [tr(head, "th")])] : []),
          make("tbody", null, body.map((r) => tr(r, "td"))),
        ]);
        blocks.push(make("div", "md-table-wrap", [table]));
        continue;
      }
      const para = [];
      const special = /^\s*(```|#{1,6}\s|[-*+]\s|\d+[.)]\s|>|\|.*\|\s*$)/;
      const other = (l) => special.test(l) || (doc && (FENCE.test(l) || RULE.test(l) || /^\s*<!--/.test(l)));
      while (i < lines.length && lines[i].trim() && !other(lines[i])) para.push(lines[i++]);
      if (!para.length) { para.push(lines[i]); i += 1; }
      blocks.push(make("p", null, withBreaks(para, doc)));
    }
    return blocks;
  }

  window.renderMarkdown = render;
})();
