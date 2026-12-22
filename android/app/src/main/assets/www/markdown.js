// The same file as src/devflow/web/static/markdown.js: keep the two equal.
// A small Markdown subset for chat messages, built from DOM nodes only.
//
// Every piece of text becomes a text node and every element is made with
// document.createElement, so nothing in a message is ever parsed as HTML. Links are
// kept only for http(s) URLs. Supported: fenced code blocks, headings, bullet and
// numbered lists, block quotes, simple pipe tables, paragraphs (line breaks kept),
// inline code, bold, single-asterisk emphasis and links. Anything else stays as written.

(function () {
  const CODE_BOLD_LINK = /(`[^`\n]+`)|(\*\*[^*\n]+\*\*)|(\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\))/;
  // The asterisks touch the text and stand apart from words and paths, so sums, file
  // patterns and list bullets stay as they are.
  const EMPHASIS = /(?<![\p{L}\p{N}_*\\/])\*(?![\s*.,/)])((?:`[^`\n]+`|[^*`\n])+)(?<!\s)\*(?![\p{L}\p{N}_*])/;
  const INLINE = new RegExp(`${CODE_BOLD_LINK.source}|${EMPHASIS.source}`, "gu");

  function make(tag, cls, children) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    for (const child of children || []) node.append(child);
    return node;
  }

  function inline(text) {
    const out = [];
    let last = 0;
    for (const m of text.matchAll(INLINE)) {
      if (m.index > last) out.push(document.createTextNode(text.slice(last, m.index)));
      if (m[1]) out.push(make("code", null, [document.createTextNode(m[1].slice(1, -1))]));
      else if (m[2]) out.push(make("strong", null, [document.createTextNode(m[2].slice(2, -2))]));
      else if (m[6]) out.push(make("em", null, inline(m[6])));
      else {
        const a = make("a", null, [document.createTextNode(m[4])]);
        a.href = m[5];
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        out.push(a);
      }
      last = m.index + m[0].length;
    }
    if (last < text.length) out.push(document.createTextNode(text.slice(last)));
    return out;
  }

  function withBreaks(lines) {
    const out = [];
    lines.forEach((line, i) => {
      if (i) out.push(document.createElement("br"));
      out.push(...inline(line));
    });
    return out;
  }

  function cells(line) {
    return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
  }

  function render(text) {
    const lines = String(text || "").replace(/\r\n?/g, "\n").split("\n");
    const blocks = [];
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      const fence = line.match(/^\s*```\s*([\w+-]*)\s*$/);
      if (fence) {
        const body = [];
        i += 1;
        while (i < lines.length && !/^\s*```\s*$/.test(lines[i])) body.push(lines[i++]);
        i += 1; // the closing fence (or the end)
        const code = make("code", fence[1] ? `language-${fence[1]}` : null,
          [document.createTextNode(body.join("\n"))]);
        blocks.push(make("pre", null, [code]));
        continue;
      }
      if (!line.trim()) { i += 1; continue; }
      const heading = line.match(/^(#{1,6})\s+(.*)$/);
      if (heading) {
        const level = Math.min(heading[1].length, 3);
        blocks.push(make(`h${level + 2}`, "md-heading", inline(heading[2])));
        i += 1;
        continue;
      }
      const bullet = /^\s*[-*+]\s+/;
      const number = /^\s*\d+[.)]\s+/;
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
        blocks.push(make("blockquote", null, withBreaks(quoted)));
        continue;
      }
      if (/^\s*\|.*\|\s*$/.test(line)) {
        const rows = [];
        while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) rows.push(lines[i++]);
        const isRule = (r) => cells(r).every((c) => /^:?-{2,}:?$/.test(c));
        const body = rows.filter((r) => !isRule(r));
        const head = rows.length > 1 && isRule(rows[1]) ? body.shift() : null;
        const tr = (r, tag) => make("tr", null, cells(r).map((c) => make(tag, null, inline(c))));
        const table = make("table", "md-table", [
          ...(head ? [make("thead", null, [tr(head, "th")])] : []),
          make("tbody", null, body.map((r) => tr(r, "td"))),
        ]);
        blocks.push(make("div", "md-table-wrap", [table]));
        continue;
      }
      const para = [];
      const special = /^\s*(```|#{1,6}\s|[-*+]\s|\d+[.)]\s|>|\|.*\|\s*$)/;
      while (i < lines.length && lines[i].trim() && !special.test(lines[i])) para.push(lines[i++]);
      if (!para.length) { para.push(lines[i]); i += 1; }
      blocks.push(make("p", null, withBreaks(para)));
    }
    return blocks;
  }

  window.renderMarkdown = render;
})();
