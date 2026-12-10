// The Design panel: a copy's design system, laid out like Claude's Design System view. The
// handler finds the design systems in the copy ("find") and reads one as a model ("load");
// component previews, images and font files come from Tiny Guy's files route
// (tg.filesUrl), in frames sandboxed like this page. Every node is built with textContent;
// no file content is parsed as HTML in this page. Uses tg.js and model.js.
"use strict";
(() => {
  const $ = (id) => document.getElementById(id);
  const SVG = "http://www.w3.org/2000/svg";
  const S = {
    ctx: null, copies: [], copy: "", systems: [], root: null, model: null,
    section: "overview", card: "", file: "", query: "", hit: "", ctheme: "", zoom: "fit",
  };

  // ---------------------------------------------------------------- nodes
  function el(tag, attrs = {}, ...kids) {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "text") n.textContent = v;
      else if (k === "class") n.className = v;
      else if (k === "style") Object.assign(n.style, v);
      else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
      else n.setAttribute(k, v === true ? "" : v);
    }
    for (const kid of kids) if (kid !== null && kid !== undefined && kid !== false) n.append(kid);
    return n;
  }

  const ICONS = {
    overview: "M2.5 7.5 8 3l5.5 4.5V13h-11z",
    colors: "M8 2.5c2.4 2.9 4 5 4 7a4 4 0 0 1-8 0c0-2 1.6-4.1 4-7z",
    typography: "M3 4h10M8 4v9M6 13h4",
    spacing: "M2 8h12M4.5 5.5 2 8l2.5 2.5M11.5 5.5 14 8l-2.5 2.5",
    radius: "M3 13V8a5 5 0 0 1 5-5h5",
    shadows: "M2.5 2.5h8v8h-8zM13 5.5v7.5H5.5",
    blur: "M8 2.5a5.5 5.5 0 1 0 0 11 5.5 5.5 0 0 0 0-11zM8 6a2 2 0 1 0 0 4 2 2 0 0 0 0-4z",
    container: "M2 3.5h12v9H2zM5 3.5v9M11 3.5v9",
    other: "M3 5h10M3 8h10M3 11h6",
    components: "M2.5 2.5h4.5v4.5H2.5zM9 2.5h4.5v4.5H9zM2.5 9h4.5v4.5H2.5zM9 9h4.5v4.5H9z",
    assets: "M2 3h12v10H2zM2 11l3.5-3.5 3 3 2-2L14 12",
    files: "M4 2h5l3 3v9H4zM9 2v3h3",
    expand: "M9.5 2.5h4v4M6.5 13.5h-4v-4M13.5 2.5 9 7M2.5 13.5 7 9",
    back: "M10 3 5 8l5 5",
  };
  function icon(name) {
    const s = document.createElementNS(SVG, "svg");
    s.setAttribute("viewBox", "0 0 16 16");
    s.setAttribute("width", "16");
    s.setAttribute("height", "16");
    s.setAttribute("aria-hidden", "true");
    s.setAttribute("class", "icon");
    const p = document.createElementNS(SVG, "path");
    p.setAttribute("d", ICONS[name] || "");
    s.append(p);
    return s;
  }

  function status(text, kind = "") {
    $("status").textContent = text || "";
    $("status").className = `status ${kind}`;
  }

  // ---------------------------------------------------------------- context and theme
  function applyContext(c) {
    if (!c || typeof c !== "object") return;
    S.ctx = c;
    document.documentElement.dataset.theme = c.theme === "dark" ? "dark" : "light";
    document.documentElement.dataset.view = c.view || "";
  }
  const isFull = () => !!(S.ctx && S.ctx.view === "full");

  function fit() {
    if (S.ctx && S.ctx.view === "card") tg.resize(Math.min(2000, Math.max(640, Math.round(window.screen.height * 0.8)))).catch(() => {});
  }

  // ---------------------------------------------------------------- place
  function readHash() {
    let raw = location.hash.slice(1);
    try { raw = decodeURIComponent(raw); } catch (e) { /* as it is */ }
    return parseHash(raw);
  }

  function go(section, opts = {}) {
    S.section = section || "overview";
    S.card = opts.card || "";
    S.file = opts.file || "";
    S.hit = opts.hit || "";
    if (opts.clearSearch) { S.query = ""; $("search").value = ""; $("search-narrow").value = ""; }
    render();
    $("main").scrollTop = 0;
  }

  function expand(place) {
    const state = stateOf(place, S.root, S.systems.length > 1, S.ctx && S.ctx.copy ? "" : S.copy);
    if (isFull()) { go(place.card ? "components" : place.section, { card: place.card }); return; }
    tg.fullscreen(state).catch((e) => {
      go(place.card ? "components" : place.section, { card: place.card });
      status(`Full screen isn't available here (${e.message}).`);
    });
  }

  function expandButton(place, label) {
    return el("button", { type: "button", class: "icon-btn expand", title: `Full screen: ${label}`,
      "aria-label": `Full screen: ${label}`, onclick: () => expand(place) }, icon("expand"));
  }

  // ---------------------------------------------------------------- sidebar
  function renderNav() {
    const m = S.model;
    const list = m ? sections(m) : [];
    const mk = (s) => el("li", {}, el("button", { type: "button", class: "nav-row", "aria-current": !S.query && S.section === s.id ? "page" : null,
      onclick: () => go(s.id, { clearSearch: true }) }, icon(s.id), el("span", { class: "label", text: s.label }),
      s.id === "files" ? el("span", { class: "count", text: String(s.count) }) : null));
    $("nav").replaceChildren(...list.filter((s) => s.id !== "files").map(mk));
    $("nav-files").replaceChildren(...list.filter((s) => s.id === "files").map(mk));
    $("nav-files").hidden = !list.some((s) => s.id === "files");
    const sel = $("nav-select");
    sel.replaceChildren(...list.map((s) => el("option", { value: s.id, text: s.id === "files" ? `Files (${s.count})` : s.label })));
    if (S.query) sel.prepend(el("option", { value: "", text: "Search results" }));
    sel.value = S.query ? "" : S.section;
  }

  // ---------------------------------------------------------------- Markdown
  function tokenIndex() {
    const m = S.model, idx = new Map();
    if (!m) return idx;
    for (const t of m.color) idx.set(t.name, { section: "colors", color: valueIn(t) });
    for (const g of m.type.groups) for (const s of g.styles) if (!idx.has(s.name)) idx.set(s.name, { section: "typography" });
    for (const [fam, sec] of [["spacing", "spacing"], ["radius", "radius"], ["shadow", "shadows"], ["blur", "blur"], ["container", "container"]]) {
      for (const t of m[fam]) if (!idx.has(t.name)) idx.set(t.name, { section: sec });
    }
    return idx;
  }

  function valueIn(t, theme) {
    const th = theme || (S.model.themes[0] || {}).id;
    return t.value[th] !== undefined ? t.value[th] : Object.values(t.value)[0];
  }

  function slug(text) { return "h-" + text.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, ""); }

  // Markdown as nodes. <base>: the folder (in the copy) its relative links start from.
  function md(text, base, opts = {}) {
    const idx = tokenIndex();
    const frag = document.createDocumentFragment();
    const blocks = markdown(text);
    let leadDone = !opts.lead;
    const inl = (nodes) => nodes.map((n) => {
      if (n.t === "text") return document.createTextNode(n.v);
      if (n.t === "br") return el("br");
      if (n.t === "strong") return el("strong", {}, ...inl(n.c));
      if (n.t === "em") return el("em", {}, ...inl(n.c));
      if (n.t === "code") {
        const ref = tokenRef(n.v);
        const tok = ref && idx.get(ref);
        if (!tok) return el("code", { text: n.v });
        return el("button", { type: "button", class: "chip", title: `${ref}: show it in ${tok.section}`,
          onclick: () => go(tok.section, { hit: ref, clearSearch: true }) },
          tok.color ? el("span", { class: "dot", style: { background: tok.color } }) : null, el("code", { text: n.v }));
      }
      if (n.t === "img") {
        const to = linkTarget(n.src, base);
        const url = to && to.file ? tg.filesUrl(to.file, S.copy) : "";
        return url ? el("img", { src: url, alt: n.alt, class: "md-img" }) : el("span", { class: "muted", text: n.alt ? `[${n.alt}]` : "" });
      }
      if (n.t === "link") {
        const to = linkTarget(n.href, base);
        if (to && to.url) return el("a", { href: to.url, target: "_blank", rel: "noopener noreferrer" }, ...inl(n.c));
        if (to && to.file) return el("a", { href: "#", onclick: (e) => { e.preventDefault(); go("files", { file: to.file, clearSearch: true }); } }, ...inl(n.c));
        if (to && to.anchor) return el("a", { href: "#", onclick: (e) => { e.preventDefault(); const h = document.getElementById(slug(to.anchor)); if (h) h.scrollIntoView(); } }, ...inl(n.c));
        return el("span", {}, ...inl(n.c));
      }
      return document.createTextNode("");
    });
    const block = (b) => {
      if (b.t === "h") {
        const lvl = Math.min(6, b.level + (opts.shift || 0));
        return el(`h${lvl}`, { id: slug(plain(b.c)) }, ...inl(b.c));
      }
      if (b.t === "p") {
        const p = el("p", {}, ...inl(b.c));
        if (!leadDone) { p.className = "lead"; leadDone = true; }
        return p;
      }
      if (b.t === "ul" || b.t === "ol") {
        return el(b.t, { start: b.t === "ol" && b.start !== 1 ? String(b.start) : null },
          ...b.items.map((item) => {
            // a single paragraph in an item: its text, without a <p>
            if (item.length === 1 && item[0].t === "p") return el("li", {}, ...inl(item[0].c));
            return el("li", {}, ...item.map(block));
          }));
      }
      if (b.t === "code") return el("pre", { class: "code" }, el("code", { text: b.text }));
      if (b.t === "hr") return el("hr");
      if (b.t === "quote") return el("blockquote", {}, ...b.c.map(block));
      if (b.t === "table") {
        const cell = (tag, c, i) => el(tag, { style: b.align[i] ? { textAlign: b.align[i] } : null }, ...inl(c));
        return el("div", { class: "table-wrap" }, el("table", { class: "md-table" },
          el("thead", {}, el("tr", {}, ...b.head.map((c, i) => cell("th", c, i)))),
          el("tbody", {}, ...b.rows.map((r) => el("tr", {}, ...r.map((c, i) => cell("td", c, i)))))));
      }
      return document.createTextNode("");
    };
    for (const b of blocks) {
      if (opts.lead && b.t === "h" && b.level === 1) { frag.append(block(b)); continue; }
      frag.append(block(b));
    }
    return frag;
  }

  // ---------------------------------------------------------------- frames
  // A component's preview in a frame. Its natural width is the @dsCard width (or 960 for the
  // cover); scaled down to fit the box unless <zoom> is a number.
  function preview(c, opts = {}) {
    const url = tg.filesUrl(c.path, S.copy);
    const wrap = el("div", { class: "frame-wrap" + (opts.flush ? " flush" : "") });
    if (!url) { wrap.append(el("p", { class: "muted pad", text: "The preview can't be shown: this Tiny Guy doesn't serve copies' files to panels." })); return wrap; }
    const theme = S.ctheme || "";
    const frame = el("iframe", { src: url + (theme ? `#theme=${encodeURIComponent(theme)}` : ""), sandbox: "allow-scripts",
      referrerpolicy: "no-referrer", loading: "lazy", title: `${c.name}: preview` });
    const H = c.height || 240;
    const W = c.width || (opts.cover ? 960 : 0);
    wrap.append(frame);
    const size = () => {
      const avail = wrap.clientWidth || 1;
      const zoom = typeof opts.zoom === "number" ? opts.zoom : null;
      if (W) {
        const s = zoom !== null ? zoom : Math.min(1, avail / W);
        Object.assign(frame.style, { width: `${W}px`, height: `${H}px`, transform: `scale(${s})` });
        wrap.style.height = `${Math.ceil(H * s)}px`;
        wrap.style.overflowX = zoom !== null && W * s > avail ? "auto" : "hidden";
      } else {
        const s = zoom !== null ? zoom : 1;
        Object.assign(frame.style, { width: `${avail / s}px`, height: `${H}px`, transform: `scale(${s})` });
        wrap.style.height = `${Math.ceil(H * s)}px`;
      }
    };
    if (typeof ResizeObserver === "function") new ResizeObserver(size).observe(wrap);
    requestAnimationFrame(size);
    return wrap;
  }

  // ---------------------------------------------------------------- pieces
  function card(title, opts, ...kids) {
    return el("section", { class: "card" + (opts.class ? ` ${opts.class}` : "") },
      el("header", { class: "card-head" }, el("h2", { class: "serif", text: title }),
        opts.place && !isFull() ? expandButton(opts.place, title) : null),
      ...kids);
  }

  function pill(...kids) { return el("span", { class: "pill" }, ...kids); }

  function nameCell(t) {
    return el("td", { class: "name" }, el("code", { text: t.name }), t.usage ? el("div", { class: "usage", text: t.usage }) : null);
  }

  function table(head, rows) {
    return el("div", { class: "table-wrap" }, el("table", { class: "tokens" },
      el("thead", {}, el("tr", {}, ...head.map((h) => el("th", { text: h })))), el("tbody", {}, ...rows)));
  }

  function row(key, ...cells) {
    return el("tr", { "data-key": key, class: S.hit === key ? "hit" : null }, ...cells);
  }

  function groupBy(list, key) {
    const out = new Map();
    for (const x of list) {
      const k = key(x) || "";
      if (!out.has(k)) out.set(k, []);
      out.get(k).push(x);
    }
    return out;
  }

  // ---------------------------------------------------------------- sections
  function overview() {
    const m = S.model, out = [];
    if (m.cover) {
      out.push(el("section", { class: "card cover" }, preview(m.cover, { cover: true, flush: true }),
        !isFull() ? expandButton({ card: m.cover.name }, "Cover") : null));
    }
    const base = m.root;
    if (m.readme) out.push(el("article", { class: "doc" }, md(m.readme, base, { lead: true })));
    else if (!m.cover) out.push(el("article", { class: "doc" }, el("h1", { class: "serif", text: m.name }),
      el("p", { class: "lead", text: `No README.md in ${m.root || "the copy's folder"}.` })));
    for (const s of m.sections) {
      const dir = s.path.includes("/") ? s.path.slice(0, s.path.lastIndexOf("/")) : "";
      out.push(el("article", { class: "doc" }, md(s.markdown, dir)));
    }
    if (m.problems.length) {
      out.push(card("Problems", {}, el("p", { class: "muted", text: "These tokens couldn't be read and are left out." }),
        el("ul", { class: "problems" }, ...m.problems.map((p) => el("li", { text: p })))));
    }
    if (m.cut) out.push(el("p", { class: "muted", text: "This design system is large: some of it is left out of this view." }));
    return out;
  }

  function colors() {
    const m = S.model, out = [];
    for (const [group, toks] of groupBy(m.color, (t) => t.group)) {
      const rows = toks.map((t) => {
        const warn = [];
        const cells = m.themes.map((th) => {
          const v = t.value[th.id];
          if (v === undefined) return el("td", { class: "muted", text: "—" });
          const r = readability(m.color, th.id, t);
          if (r && !r.ok) warn.push(`${m.themes.length > 1 ? `${th.name}: ` : ""}hard to read on ${r.on} (${r.text})`);
          return el("td", {}, pill(el("span", { class: "swatch", style: { background: v } }),
            el("span", { class: "hex", text: hex(v) || v }),
            r ? el("span", { class: r.ok ? "ratio" : "ratio warn", title: `Contrast on ${r.on}`, text: `${r.ok ? "✓" : "⚠"} ${r.text}` }) : null));
        });
        const name = nameCell(t);
        for (const w of warn) name.append(el("div", { class: "warn-line", text: w }));
        return row(t.name, name, ...cells);
      });
      out.push(card(group || "Colors", { place: { section: "colors" } }, table(["Name", ...m.themes.map((t) => t.name)], rows)));
    }
    return out;
  }

  function typography() {
    const m = S.model;
    return m.type.groups.map((g) => card(g.name, { place: { section: "typography" } }, table(["Name", "Preview"], g.styles.map((s) => {
      const style = { fontFamily: s.family || "", fontSize: s.fontSize || "", lineHeight: s.lineHeight || "",
        fontWeight: s.fontWeight || "", letterSpacing: s.letterSpacing || "", fontStyle: s.fontStyle || "", textTransform: s.textTransform || "" };
      return row(s.name, nameCell(s), el("td", { class: "type-cell" },
        el("div", { class: "type-preview", style, text: "The quick brown fox jumps over the lazy dog" }),
        el("span", { class: "pill small", text: fontChip(s), title: [s.family, s.fontSize, s.lineHeight && `line ${s.lineHeight}`, s.fontWeight && `weight ${s.fontWeight}`, s.letterSpacing && `tracking ${s.letterSpacing}`].filter(Boolean).join(" · ") })));
    }))));
  }

  function valuePill(v) {
    const [n, u] = splitUnit(v);
    return pill(el("span", { class: "num", text: n }), u ? el("span", { class: "unit", text: u }) : null);
  }

  function lengths(title, list, section, draw) {
    const max = Math.max(1, ...list.map((t) => toPx(t.value) || 0));
    return [card(title, { place: { section } }, table(["Name", "Value", ""], list.map((t) =>
      row(t.name, nameCell(t), el("td", {}, valuePill(t.value)), el("td", { class: "draw" }, draw(t, max))))))];
  }

  function spacing() {
    return lengths("Spacing", S.model.spacing, "spacing", (t) => {
      const px = toPx(t.value);
      return px === null ? null : el("div", { class: "bar", style: { width: `${Math.min(px, 320)}px` } });
    });
  }

  function radius() {
    return lengths("Corner radius", S.model.radius, "radius", (t) => el("div", { class: "radius-box", style: { borderTopLeftRadius: t.value } }));
  }

  function blur() {
    return lengths("Blur", S.model.blur, "blur", (t) => el("div", { class: "blur-box" }, el("div", { class: "blur-dot", style: { filter: `blur(${t.value})` } })));
  }

  function container() {
    return lengths("Container", S.model.container, "container", (t, max) => {
      const px = toPx(t.value);
      return px === null ? null : el("div", { class: "bar", style: { width: `${Math.max(2, Math.round((px / max) * 320))}px` } });
    });
  }

  function shadows() {
    return [card("Shadows", { place: { section: "shadows" } }, el("div", { class: "shadow-grid" }, ...S.model.shadow.map((t) =>
      el("figure", { class: "shadow" + (S.hit === t.name ? " hit" : ""), "data-key": t.name },
        el("div", { class: "shadow-tile" }, el("div", { class: "shadow-card", style: { boxShadow: t.value } })),
        el("figcaption", {}, el("code", { text: t.name }), el("span", { class: "pill small", title: t.value, text: shadowCaption(t.value) }),
          t.usage ? el("div", { class: "usage", text: t.usage }) : null)))))];
  }

  function other() {
    return S.model.other.map((f) => card(f.name, { place: { section: "other" } }, table(["Name", "Value"],
      f.tokens.map((t) => row(t.name, nameCell(t), el("td", {}, el("code", { class: "value", text: t.value })))))));
  }

  function themeSwitch() {
    const themes = S.model.themes;
    if (themes.length < 2) return null;
    return el("div", { class: "seg", role: "group", "aria-label": "Theme of the previews" }, ...themes.map((t) =>
      el("button", { type: "button", "aria-pressed": S.ctheme === t.id ? "true" : "false", text: t.name,
        onclick: () => { S.ctheme = t.id; render(); } })));
  }

  function componentCard(c) {
    return el("article", { class: "comp" + (S.hit === c.name ? " hit" : ""), "data-key": c.name },
      preview(c, {}),
      el("div", { class: "comp-meta" },
        el("div", { class: "comp-title" }, el("strong", { text: c.name }), expandButton({ card: c.name }, c.name)),
        c.group || c.subtitle ? el("div", { class: "muted small", text: [c.group, c.subtitle].filter(Boolean).join(" · ") }) : null,
        c.summary ? el("p", { class: "small", text: c.summary }) : null));
  }

  function components() {
    const m = S.model, out = [];
    const sw = themeSwitch();
    if (sw) out.push(el("div", { class: "toolbar" }, sw));
    for (const [group, list] of groupBy(m.components, (c) => c.group)) {
      out.push(card(group || "Components", { place: { section: "components" } }, el("div", { class: "comp-grid" }, ...list.map(componentCard))));
    }
    return out;
  }

  function cardPage() {
    const m = S.model;
    const c = (m.cover && m.cover.name === S.card) ? m.cover : m.components.find((x) => x.name === S.card);
    if (!c) return [el("p", { class: "muted", text: `There is no component called ${S.card} in this design system.` })];
    const zooms = [["fit", "Fit"], [1, "100%"], [2, "200%"]];
    const bar = el("div", { class: "toolbar" },
      el("button", { type: "button", class: "back", onclick: () => go(c === m.cover ? "overview" : "components") }, icon("back"), el("span", { text: c === m.cover ? "Overview" : "Components" })),
      el("h2", { class: "serif inline", text: c.name }),
      el("div", { class: "seg", role: "group", "aria-label": "Zoom" }, ...zooms.map(([z, label]) =>
        el("button", { type: "button", "aria-pressed": S.zoom === z ? "true" : "false", text: label, onclick: () => { S.zoom = z; render(); } }))),
      themeSwitch());
    const out = [bar, el("div", { class: "stage" }, preview(c, { cover: c === m.cover, zoom: S.zoom === "fit" ? undefined : S.zoom }))];
    if (c.readme) out.push(el("article", { class: "doc" }, md(c.readme, c.path.slice(0, c.path.lastIndexOf("/")))));
    return out;
  }

  const KINDS = { "image/svg+xml": "SVG", "image/png": "PNG", "image/jpeg": "JPEG", "image/gif": "GIF", "image/webp": "WebP",
    "image/avif": "AVIF", "font/woff2": "WOFF2", "font/woff": "WOFF", "font/ttf": "TTF", "font/otf": "OTF",
    "video/mp4": "MP4", "video/webm": "WebM", "application/pdf": "PDF" };

  function assets() {
    return S.model.assets.filter((g) => g.files.length).map((g) => {
      const total = g.files.reduce((n, f) => n + (f.bytes || 0), 0);
      const tile = g.tile === "l" ? "tile large" : g.tile === "s" ? "tile small" : "tile";
      return card(g.group, { place: { section: "assets" } },
        g.readme ? el("div", { class: "doc small-doc" }, md(g.readme, g.files[0].path.slice(0, g.files[0].path.lastIndexOf("/")), { shift: 2 })) : null,
        table(["Name", "Preview", "Type"], g.files.map((f) => row(f.path, el("td", { class: "name" }, el("code", { text: f.name })),
          el("td", {}, el("div", { class: tile }, f.type.startsWith("image/") && tg.filesUrl(f.path, S.copy)
            ? el("img", { src: tg.filesUrl(f.path, S.copy), alt: f.name, loading: "lazy" }) : el("span", { class: "muted", text: "—" }))),
          el("td", { class: "muted", text: `${KINDS[f.type] || f.type} · ${bytes(f.bytes)}` })))),
        el("p", { class: "muted small foot", text: `${g.files.length} ${g.files.length === 1 ? "file" : "files"} · ${bytes(total)}` }));
    });
  }

  function files() {
    const m = S.model;
    if (S.file) return [fileView(S.file)];
    return [card("Files", { place: { section: "files" } }, table(["File", "Size"], m.files.map((f) =>
      row(f.path, el("td", { class: "name" }, el("button", { type: "button", class: "link", text: m.root && f.path.startsWith(m.root + "/") ? f.path.slice(m.root.length + 1) : f.path,
        onclick: () => go("files", { file: f.path }) })), el("td", { class: "muted", text: bytes(f.bytes) })))),
      m.files_cut ? el("p", { class: "muted small", text: "Only the first 500 files are listed." }) : null)];
  }

  function decode(b64) {
    const bin = atob(b64);
    const buf = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) buf[i] = bin.charCodeAt(i);
    return new TextDecoder("utf-8").decode(buf);
  }

  function fileView(path) {
    const box = el("div", { class: "file-body" }, el("p", { class: "muted", text: "Reading…" }));
    const name = path.slice(path.lastIndexOf("/") + 1);
    const dir = path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : "";
    const ext = name.includes(".") ? name.slice(name.lastIndexOf(".") + 1).toLowerCase() : "";
    const url = tg.filesUrl(path, S.copy);
    const show = (...kids) => box.replaceChildren(...kids);
    if (ext === "html" || ext === "htm") {
      show(url ? preview({ name, path, height: 600 }, {}) : el("p", { class: "muted", text: "This Tiny Guy doesn't serve copies' files to panels." }));
    } else if (["png", "jpg", "jpeg", "gif", "webp", "avif", "svg"].includes(ext) && url) {
      show(el("div", { class: "image-view" }, el("img", { src: url, alt: name })));
    } else if (["md", "markdown", "txt", "json", "css", "js", "ts", "toml", "yaml", "yml", "xml", "tokens"].includes(ext)) {
      tg.call({ action: "file", copy: S.copy, path }).then((ans) => {
        const text = decode(ans.data || "");
        show(ext === "md" || ext === "markdown" ? el("article", { class: "doc" }, md(text, dir)) : el("pre", { class: "code" }, el("code", { text: text.slice(0, 400000) })));
      }).catch((e) => show(el("p", { class: "error", text: `Couldn't read ${name}: ${e.message}` })));
    } else {
      show(el("p", { class: "muted", text: "No preview for this type of file." }));
    }
    return el("section", { class: "card" },
      el("div", { class: "toolbar" }, el("button", { type: "button", class: "back", onclick: () => go("files") }, icon("back"), el("span", { text: "Files" })),
        el("code", { class: "path", text: path })),
      box);
  }

  function results() {
    const hits = search(S.model, S.query);
    if (!hits.length) return [el("p", { class: "muted pad", text: `Nothing matches “${S.query}”.` })];
    const label = Object.fromEntries(sections(S.model).map((s) => [s.id, s.label]));
    const out = [];
    for (const [sec, list] of groupBy(hits, (h) => h.section)) {
      out.push(card(label[sec] || sec, {}, el("ul", { class: "results" }, ...list.map((h) => el("li", {},
        el("button", { type: "button", class: "result", onclick: () => go(sec, sec === "files" ? { file: h.key, clearSearch: true } : { hit: h.key, clearSearch: true }) },
          el("code", { text: h.label }), h.detail ? el("span", { class: "muted", text: h.detail }) : null))))));
    }
    return out;
  }

  const PAGES = { overview, colors, typography, spacing, radius, shadows, blur, container, other, components, assets, files };

  // ---------------------------------------------------------------- render
  function render() {
    renderNav();
    const page = $("page");
    if (!S.model) return;
    let kids;
    if (S.query) kids = results();
    else if (S.card) kids = cardPage();
    else kids = (PAGES[S.section] || overview)();
    page.replaceChildren(...kids);
    page.dataset.section = S.query ? "search" : S.card ? "card" : S.section;
    if (S.hit) {
      const hit = page.querySelector(`[data-key="${CSS.escape(S.hit)}"]`);
      if (hit) requestAnimationFrame(() => hit.scrollIntoView({ block: "center" }));
    }
  }

  // ---------------------------------------------------------------- fonts
  const loadedFonts = new Set();
  function loadFonts(m) {
    for (const f of m.type.fonts) {
      const url = tg.filesUrl(f.path, S.copy);
      const key = `${f.family}|${f.path}`;
      if (!url || loadedFonts.has(key) || typeof FontFace !== "function") continue;
      loadedFonts.add(key);
      try {
        const face = new FontFace(f.family, `url("${url.replace(/"/g, "%22")}")`, { weight: f.weight, style: f.style });
        face.load().then((x) => document.fonts.add(x)).catch(() => {});
      } catch (e) { /* a font the browser can't read */ }
    }
    for (const fam of googleFamilies(m)) {
      if (loadedFonts.has(fam)) continue;
      loadedFonts.add(fam);
      const q = encodeURIComponent(fam).replace(/%20/g, "+");
      const plainLink = () => document.head.append(el("link", { rel: "stylesheet", href: `https://fonts.googleapis.com/css2?family=${q}&display=swap` }));
      // A family without these weights answers 400: then the family at its default weight.
      document.head.append(el("link", { rel: "stylesheet", href: `https://fonts.googleapis.com/css2?family=${q}:wght@400;500;600;700&display=swap`, onerror: plainLink }));
    }
  }

  // ---------------------------------------------------------------- loading
  async function loadSystem(root) {
    S.root = root;
    S.model = null;
    status("Reading the design system…");
    $("page").replaceChildren();
    try {
      S.model = await tg.call({ action: "load", copy: S.copy, root });
    } catch (e) {
      status(`Couldn't read the design system: ${e.message}`, "error");
      renderNav();
      return;
    }
    status("");
    const themes = S.model.themes.map((t) => t.id);
    if (!themes.includes(S.ctheme)) S.ctheme = themes.includes(S.ctx && S.ctx.theme) ? S.ctx.theme : themes[0] || "";
    loadFonts(S.model);
    render();
  }

  async function findSystems() {
    S.systems = [];
    S.model = null;
    $("page").replaceChildren();
    renderNav();
    status(`Looking for design systems in ${S.copy}…`);
    let ans;
    try {
      ans = await tg.call({ action: "find", copy: S.copy });
    } catch (e) {
      status(`Couldn't look in ${S.copy}: ${e.message}`, "error");
      return;
    }
    S.systems = ans.systems || [];
    const sel = $("ds");
    sel.replaceChildren(...S.systems.map((s) => el("option", { value: s.root, text: `${s.name} (${s.root || S.copy})` })));
    $("ds-pick").hidden = S.systems.length < 2;
    $("pickers").hidden = $("ds-pick").hidden && $("copy-pick").hidden;
    if (!S.systems.length) {
      status("");
      $("page").replaceChildren(el("section", { class: "card empty" },
        el("h2", { class: "serif", text: "No design system" }),
        el("p", { text: `${S.copy} has no design system this panel can read${ans.partial ? " in the folders it had time to look in" : ""}.` }),
        el("p", { class: "muted", text: "It reads a folder exported from Claude's Design System type (tokens.json with manifest.json beside it), and Design Tokens Community Group files: *.tokens.json, a tokens.json whose tokens have $value, or a tokens/ folder of them." }),
        el("button", { type: "button", class: "btn", onclick: () => findSystems(), text: "Look again" })));
      return;
    }
    const want = S.systems.find((s) => s.root === S.wantRoot) || S.systems[0];
    S.wantRoot = null;
    sel.value = want.root;
    await loadSystem(want.root);
  }

  async function start() {
    tg.on("context", (c) => { applyContext(c); if (S.model) render(); });
    try {
      applyContext(await tg.context());
    } catch (e) {
      status("This page is a Tiny Guy panel: open it from a copy's card or the agent terminal.", "error");
      return;
    }
    fit();
    const place = readHash();
    S.wantRoot = place.root;
    if (place.card) { S.card = place.card; S.section = "components"; }
    else if (place.section && (PAGES[place.section])) S.section = place.section;

    S.copy = S.ctx.copy || "";
    if (!S.copy) {
      try {
        const ans = await tg.call({ action: "copies" });
        S.copies = ans.copies || [];
      } catch (e) {
        S.copies = [];
      }
      S.copy = S.copies.includes(place.copy) ? place.copy : S.copies[0] || "";
      if (S.copies.length > 1) {
        $("copy").replaceChildren(...S.copies.map((c) => el("option", { value: c, text: c })));
        $("copy").value = S.copy;
        $("copy-pick").hidden = false;
        $("pickers").hidden = false;
      }
    }
    if (!S.copy) {
      status("This panel shows a copy's design system; there is no copy here.", "error");
      return;
    }
    await findSystems();
  }

  // ---------------------------------------------------------------- controls
  function onSearch(e) {
    S.query = e.target.value;
    for (const id of ["search", "search-narrow"]) if ($(id) !== e.target) $(id).value = S.query;
    if (S.model) render();
  }
  $("search").addEventListener("input", onSearch);
  $("search-narrow").addEventListener("input", onSearch);
  $("nav-select").addEventListener("change", (e) => { if (e.target.value) go(e.target.value, { clearSearch: true }); });
  $("ds").addEventListener("change", (e) => { S.section = "overview"; S.card = ""; loadSystem(e.target.value); });
  $("copy").addEventListener("change", (e) => { S.copy = e.target.value; S.section = "overview"; S.card = ""; findSystems(); });
  window.addEventListener("hashchange", () => {
    const p = readHash();
    if (p.card) go("components", { card: p.card });
    else if (p.section && PAGES[p.section]) go(p.section);
  });

  start();
})();
