// The Design panel's model: everything that doesn't touch the page, so the tests can run it
// in node. Colors and contrast, sizes, captions, the sections a design system has, the
// panel's place (location.hash), search, and a small Markdown parser that returns a tree
// (panel.js builds the nodes from it with textContent; file content is never parsed as HTML).
"use strict";

// ------------------------------------------------------------------ colors
const NAMED = { white: [255, 255, 255, 1], black: [0, 0, 0, 1], transparent: [0, 0, 0, 0] };

// A CSS color as {r, g, b, a} (0-255, alpha 0-1): hex, rgb(), rgba(), hsl(), hsla() and
// white/black/transparent. null for anything else (other color spaces).
function parseColor(text) {
  if (typeof text !== "string") return null;
  const s = text.trim().toLowerCase();
  if (NAMED[s]) { const [r, g, b, a] = NAMED[s]; return { r, g, b, a }; }
  let m = /^#([0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})$/.exec(s);
  if (m) {
    let h = m[1];
    if (h.length <= 4) h = h.split("").map((c) => c + c).join("");
    const n = (i) => parseInt(h.slice(i, i + 2), 16);
    return { r: n(0), g: n(2), b: n(4), a: h.length === 8 ? Math.round((n(6) / 255) * 1000) / 1000 : 1 };
  }
  m = /^(rgba?|hsla?)\((.*)\)$/.exec(s);
  if (!m) return null;
  const parts = m[2].replace(/\s*\/\s*/, " / ").split(/[\s,]+/).filter((x) => x && x !== "/");
  if (parts.length < 3 || parts.length > 4) return null;
  const alpha = parts.length === 4 ? (parts[3].endsWith("%") ? parseFloat(parts[3]) / 100 : parseFloat(parts[3])) : 1;
  if (Number.isNaN(alpha)) return null;
  if (m[1].startsWith("rgb")) {
    const ch = parts.slice(0, 3).map((p) => (p.endsWith("%") ? (parseFloat(p) * 255) / 100 : parseFloat(p)));
    if (ch.some(Number.isNaN)) return null;
    const [r, g, b] = ch.map((x) => Math.max(0, Math.min(255, Math.round(x))));
    return { r, g, b, a: Math.max(0, Math.min(1, alpha)) };
  }
  const h = parseFloat(parts[0]), sat = parseFloat(parts[1]) / 100, l = parseFloat(parts[2]) / 100;
  if ([h, sat, l].some(Number.isNaN)) return null;
  const k = (n) => (n + h / 30) % 12;
  const f = (n) => l - sat * Math.min(l, 1 - l) * Math.max(-1, Math.min(k(n) - 3, 9 - k(n), 1));
  return { r: Math.round(f(0) * 255), g: Math.round(f(8) * 255), b: Math.round(f(4) * 255), a: Math.max(0, Math.min(1, alpha)) };
}

// "#RRGGBB" (with alpha "#RRGGBBAA"), or "" when the color can't be read.
function hex(text) {
  const c = parseColor(text);
  if (!c) return "";
  const two = (n) => n.toString(16).padStart(2, "0");
  return ("#" + two(c.r) + two(c.g) + two(c.b) + (c.a < 1 ? two(Math.round(c.a * 255)) : "")).toUpperCase();
}

function over(fg, bg) {
  const a = fg.a;
  return { r: fg.r * a + bg.r * (1 - a), g: fg.g * a + bg.g * (1 - a), b: fg.b * a + bg.b * (1 - a), a: 1 };
}

function luminance(c) {
  const lin = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
  return 0.2126 * lin(c.r) + 0.7152 * lin(c.g) + 0.0722 * lin(c.b);
}

// WCAG contrast of two CSS colors (the first drawn over the second); null when unreadable.
function contrast(fgText, bgText) {
  let fg = parseColor(fgText), bg = parseColor(bgText);
  if (!fg || !bg) return null;
  if (bg.a < 1) bg = over(bg, { r: 255, g: 255, b: 255, a: 1 });
  if (fg.a < 1) fg = over(fg, bg);
  const [x, y] = [luminance(fg), luminance(bg)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
}

// "15:1", "4.6:1"
function ratioText(r) {
  if (r === null || r === undefined) return "";
  return (r >= 10 ? String(Math.floor(r)) : (Math.floor(r * 10) / 10).toFixed(1).replace(/\.0$/, "")) + ":1";
}

const TEXT_RE = /^(text|fg|foreground|muted|subtle|heading|body|caption|placeholder|link|label)(\b|-|$)|^on-|(-|^)(text|fg|foreground)$/i;
const BG_NAMES = ["bg", "background", "surface", "canvas", "page", "base"];

// Is the color token one that text is set in (so its contrast matters)?
function isText(name) { return TEXT_RE.test(String(name || "")); }

// The color token a text token is read on: for on-<x>, <x>; else bg, background, surface,
// canvas, page or base; else the lightest color of the theme. {name, value} or null.
function backgroundFor(colors, theme, name) {
  const val = (t) => t && t.value && (t.value[theme] !== undefined ? t.value[theme] : Object.values(t.value)[0]);
  const byName = new Map(colors.map((t) => [t.name, t]));
  const m = /^on-(.+)$/i.exec(name || "");
  if (m && byName.has(m[1])) return { name: m[1], value: val(byName.get(m[1])) };
  for (const n of BG_NAMES) if (byName.has(n) && n !== name) return { name: n, value: val(byName.get(n)) };
  let best = null, lum = -1;
  for (const t of colors) {
    const c = parseColor(val(t));
    if (!c || c.a < 1 || t.name === name) continue;
    const l = luminance(c);
    if (l > lum) { lum = l; best = { name: t.name, value: val(t) }; }
  }
  return best;
}

// {ratio, text, ok, on} for a text token on its background in a theme; null when not a
// text token or not measurable.
function readability(colors, theme, token) {
  if (!isText(token.name)) return null;
  const bg = backgroundFor(colors, theme, token.name);
  if (!bg) return null;
  const v = token.value[theme] !== undefined ? token.value[theme] : Object.values(token.value)[0];
  const r = contrast(v, bg.value);
  if (r === null) return null;
  return { ratio: r, text: ratioText(r), ok: r >= 4.5, on: bg.name };
}

// ------------------------------------------------------------------ sizes and captions
function bytes(n) {
  if (typeof n !== "number" || !(n >= 0)) return "";
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${Math.max(1, Math.round(n / 1024))} KB`;
  return `${(n / 1024 / 1024).toFixed(1).replace(/\.0$/, "")} MB`;
}

// "4px" -> ["4", "px"]; "1.5rem" -> ["1.5", "rem"]; anything else -> [value, ""].
function splitUnit(v) {
  const m = /^\s*(-?[\d.]+)\s*([a-z%]*)\s*$/i.exec(String(v));
  return m ? [m[1], m[2]] : [String(v), ""];
}

// A length as pixels (px, rem and em at 16px); null otherwise.
function toPx(v) {
  const [n, u] = splitUnit(v);
  const x = parseFloat(n);
  if (Number.isNaN(x)) return null;
  if (u === "px" || u === "") return x;
  if (u === "rem" || u === "em") return x * 16;
  return null;
}

// The caption under a shadow: "0, 1 · 2px   6%" (x, y · blur, then the color's alpha).
function shadowCaption(v) {
  const first = String(v || "").split(/,(?![^(]*\))/)[0].trim();
  const parts = first.replace(/^inset\s+/, "").match(/(rgba?\([^)]*\)|hsla?\([^)]*\)|#[0-9a-f]+|[^\s]+)/gi) || [];
  const lens = parts.filter((p) => /^-?[\d.]+(px|rem|em)?$/.test(p));
  const col = parts.find((p) => parseColor(p));
  if (lens.length < 2) return String(v || "");
  const n = (p) => p.replace(/px$/, "");
  let s = `${n(lens[0])}, ${n(lens[1])}`;
  if (lens[2] !== undefined) s += ` · ${/px|rem|em/.test(lens[2]) ? lens[2] : lens[2] + "px"}`;
  if (lens[3] !== undefined && parseFloat(lens[3]) !== 0) s += ` +${n(lens[3])}`;
  const c = col && parseColor(col);
  if (c) s += `   ${Math.round(c.a * 100)}%`;
  return s;
}

// The first family of a font-family stack, without quotes.
function familyName(stack) {
  const first = String(stack || "").split(",")[0].trim();
  return first.replace(/^["']|["']$/g, "");
}

// The chip under a type preview: "Inter · 56".
function fontChip(style) {
  const fam = familyName(style.family) || "inherited";
  const size = style.fontSize ? splitUnit(style.fontSize) : null;
  return size ? `${fam} · ${size[1] === "px" ? size[0] : size.join("")}` : fam;
}

const SYSTEM_FONTS = new Set(["arial", "helvetica", "helvetica neue", "georgia", "times", "times new roman",
  "courier", "courier new", "verdana", "tahoma", "trebuchet ms", "menlo", "monaco", "consolas", "sf mono",
  "sfmono-regular", "segoe ui", "system-ui", "ui-sans-serif", "ui-serif", "ui-monospace", "ui-rounded",
  "-apple-system", "blinkmacsystemfont", "sans-serif", "serif", "monospace", "cursive", "fantasy", "inherit",
  "initial", "apple color emoji", "segoe ui emoji", "noto color emoji", "lucida grande", "liberation mono"]);

// The families to ask Google Fonts for: the first family of each stack the design system
// uses that isn't a system or generic font and isn't one of its own font files.
function googleFamilies(model) {
  const own = new Set((model.type.fonts || []).map((f) => f.family.toLowerCase()));
  const stacks = [...Object.values(model.type.families || {})];
  for (const g of model.type.groups || []) for (const s of g.styles) stacks.push(s.family);
  const out = [];
  for (const st of stacks) {
    const f = familyName(st);
    if (!f || / fallback$/i.test(f) || !/^[A-Za-z0-9 ]{2,60}$/.test(f)) continue;
    if (SYSTEM_FONTS.has(f.toLowerCase()) || own.has(f.toLowerCase()) || out.includes(f)) continue;
    out.push(f);
  }
  return out.slice(0, 8);
}

// ------------------------------------------------------------------ sections and place
const SECTIONS = [
  ["overview", "Overview"], ["colors", "Colors"], ["typography", "Typography"], ["spacing", "Spacing"],
  ["radius", "Corner radius"], ["shadows", "Shadows"], ["blur", "Blur"], ["container", "Container"],
  ["other", "Other tokens"], ["components", "Components"], ["assets", "Assets"],
];

// The sections with content: [{id, label, count}]; Files last, apart.
function sections(m) {
  const count = {
    overview: (m.readme || m.cover || (m.sections || []).length || (m.problems || []).length) ? 1 : 0,
    colors: m.color.length,
    typography: (m.type.groups || []).reduce((n, g) => n + g.styles.length, 0),
    spacing: m.spacing.length, radius: m.radius.length, shadows: m.shadow.length, blur: m.blur.length,
    container: m.container.length, other: (m.other || []).reduce((n, f) => n + f.tokens.length, 0),
    components: m.components.length, assets: m.assets.reduce((n, g) => n + g.files.length, 0),
  };
  const out = SECTIONS.filter(([id]) => count[id] > 0 || id === "overview").map(([id, label]) => ({ id, label, count: count[id] }));
  if (m.files.length) out.push({ id: "files", label: "Files", count: m.files.length });
  return out;
}

// The panel's place from location.hash: "colors" or "card:Button", then ";ds=<root>" (one of
// several design systems) and ";copy=<name>" (one of a group's copies), each %-escaped.
function parseHash(hash) {
  const out = { section: "", card: "", root: null, copy: "" };
  const s = String(hash || "").replace(/^#/, "");
  const dec = (x) => { try { return decodeURIComponent(x); } catch (e) { return null; } };
  for (const part of s.split(";")) {
    if (part.startsWith("ds=")) out.root = dec(part.slice(3));
    else if (part.startsWith("copy=")) out.copy = dec(part.slice(5)) || "";
    else if (part.startsWith("card:")) out.card = dec(part.slice(5)) || "";
    else if (/^[a-z]+$/.test(part)) out.section = part;
  }
  return out;
}

// The state for tg.fullscreen (at most 200 characters): the place, the design system's root
// when the copy has several, the copy when the panel picked one of a group's.
function stateOf(place, root, many, copy) {
  let s = place.card ? `card:${encodeURIComponent(place.card)}` : place.section || "overview";
  const extra = [];
  if (many && root !== null && root !== undefined) extra.push(`;ds=${encodeURIComponent(root)}`);
  if (copy) extra.push(`;copy=${encodeURIComponent(copy)}`);
  for (const x of extra) if (s.length + x.length <= 200) s += x;
  return s.slice(0, 200);
}

// ------------------------------------------------------------------ search
// What matches <q> (any case) in names, values and usage notes: [{section, label, detail, key}].
function search(m, q) {
  q = String(q || "").trim().toLowerCase();
  if (!q) return [];
  const has = (...xs) => xs.some((x) => typeof x === "string" && x.toLowerCase().includes(q));
  const out = [];
  for (const t of m.color) if (has(t.name, t.usage, ...Object.values(t.value))) out.push({ section: "colors", label: t.name, detail: Object.values(t.value)[0], key: t.name });
  for (const g of m.type.groups || []) for (const s of g.styles) if (has(s.name, s.family, s.usage)) out.push({ section: "typography", label: s.name, detail: fontChip(s), key: s.name });
  for (const [fam, sec] of [["spacing", "spacing"], ["radius", "radius"], ["shadow", "shadows"], ["blur", "blur"], ["container", "container"]]) {
    for (const t of m[fam]) if (has(t.name, t.value, t.usage)) out.push({ section: sec, label: t.name, detail: t.value, key: t.name });
  }
  for (const f of m.other || []) for (const t of f.tokens) if (has(t.name, t.value, t.usage)) out.push({ section: "other", label: t.name, detail: t.value, key: t.name });
  for (const c of m.components) if (has(c.name, c.group, c.summary)) out.push({ section: "components", label: c.name, detail: c.group, key: c.name });
  for (const g of m.assets) for (const f of g.files) if (has(f.name, g.group)) out.push({ section: "assets", label: f.name, detail: g.group, key: f.path });
  for (const f of m.files) if (has(f.path)) out.push({ section: "files", label: f.path, detail: bytes(f.bytes), key: f.path });
  return out.slice(0, 200);
}

// ------------------------------------------------------------------ Markdown
// A tree of blocks: {t: "h", level, c}, {t: "p", c}, {t: "ul" | "ol", start, items: [[block]]},
// {t: "code", lang, text}, {t: "table", head: [inl], align: [], rows: [[inl]]}, {t: "hr"},
// {t: "quote", c: [block]}. Inline nodes: {t: "text", v}, {t: "code", v}, {t: "strong", c},
// {t: "em", c}, {t: "link", href, c}, {t: "img", src, alt}, {t: "br"}.
function markdown(text, depth) {
  depth = depth || 0;
  const lines = String(text || "").replace(/\r\n?/g, "\n").split("\n");
  const blocks = [];
  let i = 0;
  const isList = (l) => /^ {0,3}([-*+]|\d{1,9}[.)])\s+/.test(l);
  const isFence = (l) => /^ {0,3}(```|~~~)/.test(l);
  const isTableSep = (l) => /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/.test(l) && l.includes("|");
  const starts = (l) => /^ {0,3}#{1,6}(\s|$)/.test(l) || isFence(l) || /^ {0,3}>/.test(l) || isList(l) ||
    /^ {0,3}([-*_])(\s*\1){2,}\s*$/.test(l) || /^\s*<!--/.test(l);
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }
    if (/^\s*<!--/.test(line)) {                               // a comment: left out
      while (i < lines.length && !lines[i].includes("-->")) i++;
      i++;
      continue;
    }
    let m = /^ {0,3}(#{1,6})\s+(.*?)\s*#*\s*$/.exec(line);
    if (m) { blocks.push({ t: "h", level: m[1].length, c: inline(m[2]) }); i++; continue; }
    if (/^ {0,3}([-*_])(\s*\1){2,}\s*$/.test(line)) { blocks.push({ t: "hr" }); i++; continue; }
    m = /^( {0,3})(```+|~~~+)\s*([^\s`]*)/.exec(line);
    if (m) {
      const fence = m[2], body = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith(fence)) body.push(lines[i++]);
      i++;
      blocks.push({ t: "code", lang: m[3] || "", text: body.join("\n") });
      continue;
    }
    if (/^ {0,3}>/.test(line)) {
      const body = [];
      while (i < lines.length && /^ {0,3}>/.test(lines[i])) body.push(lines[i++].replace(/^ {0,3}>\s?/, ""));
      blocks.push({ t: "quote", c: depth < 8 ? markdown(body.join("\n"), depth + 1) : [] });
      continue;
    }
    if (line.includes("|") && i + 1 < lines.length && isTableSep(lines[i + 1])) {
      const cells = (l) => l.trim().replace(/^\|/, "").replace(/\|$/, "").split(/(?<!\\)\|/).map((c) => c.trim().replace(/\\\|/g, "|"));
      const head = cells(line);
      const align = cells(lines[i + 1]).map((c) => (c.startsWith(":") && c.endsWith(":") ? "center" : c.endsWith(":") ? "right" : c.startsWith(":") ? "left" : ""));
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].trim() && lines[i].includes("|")) rows.push(cells(lines[i++]).map(inline));
      blocks.push({ t: "table", head: head.map(inline), align, rows });
      continue;
    }
    m = /^( {0,3})([-*+]|(\d{1,9})[.)])\s+/.exec(line);
    if (m) {
      const ordered = m[3] !== undefined;
      const list = { t: ordered ? "ol" : "ul", start: ordered ? parseInt(m[3], 10) : 1, items: [] };
      while (i < lines.length) {
        const im = /^( {0,3})([-*+]|(\d{1,9})[.)])(\s+)(.*)$/.exec(lines[i]);
        if (!im || (im[3] !== undefined) !== ordered) break;
        const indent = im[1].length + im[2].length + im[4].length;
        const body = [im[5]];
        i++;
        while (i < lines.length) {
          const l = lines[i];
          if (!l.trim()) {
            if (i + 1 < lines.length && /^\s+\S/.test(lines[i + 1]) && lines[i + 1].search(/\S/) >= Math.min(indent, 2)) { body.push(""); i++; continue; }
            break;
          }
          if (/^\s+\S/.test(l) && l.search(/\S/) >= Math.min(indent, 2)) { body.push(l.slice(Math.min(indent, l.search(/\S/)))); i++; continue; }
          if (isList(l) || starts(l)) break;
          body.push(l); i++;                                    // a lazy continuation line
        }
        list.items.push(depth < 8 ? markdown(body.join("\n"), depth + 1) : [{ t: "p", c: inline(body.join(" ")) }]);
        if (i < lines.length && !lines[i].trim()) {
          let j = i;
          while (j < lines.length && !lines[j].trim()) j++;
          const nm = j < lines.length && /^( {0,3})([-*+]|(\d{1,9})[.)])\s+/.exec(lines[j]);
          if (nm && (nm[3] !== undefined) === ordered) { i = j; continue; }
          break;
        }
      }
      blocks.push(list);
      continue;
    }
    const para = [];
    while (i < lines.length && lines[i].trim() && !(para.length && starts(lines[i])) &&
           !(lines[i].includes("|") && i + 1 < lines.length && isTableSep(lines[i + 1]))) {
      para.push(lines[i++]);
      if (para.length === 1 && starts(para[0])) break;
    }
    blocks.push({ t: "p", c: inline(para.join("\n")) });
  }
  return blocks;
}

function inline(src) {
  const out = [];
  let buf = "";
  const flush = () => { if (buf) { out.push({ t: "text", v: buf }); buf = ""; } };
  let i = 0;
  const s = String(src);
  while (i < s.length) {
    const ch = s[i];
    if (ch === "\\" && i + 1 < s.length && /[\\`*_{}\[\]()#+\-.!|<>~]/.test(s[i + 1])) { buf += s[i + 1]; i += 2; continue; }
    if (ch === "\n") {
      if (/ {2,}$/.test(buf)) { buf = buf.replace(/ +$/, ""); flush(); out.push({ t: "br" }); }
      else buf += " ";
      i++; continue;
    }
    if (ch === "`") {
      const run = /^`+/.exec(s.slice(i))[0];
      const end = s.indexOf(run, i + run.length);
      if (end > 0) {
        flush();
        out.push({ t: "code", v: s.slice(i + run.length, end).replace(/\n/g, " ").replace(/^ (.+) $/, "$1") });
        i = end + run.length; continue;
      }
      buf += run; i += run.length; continue;
    }
    if (ch === "!" && s[i + 1] === "[") {
      const l = link(s, i + 1);
      if (l) { flush(); out.push({ t: "img", src: l.href, alt: plain(inline(l.text)) }); i = l.end; continue; }
    }
    if (ch === "[") {
      const l = link(s, i);
      if (l) { flush(); out.push({ t: "link", href: l.href, c: inline(l.text) }); i = l.end; continue; }
    }
    if (ch === "<") {
      const m = /^<((?:https?:\/\/|mailto:)[^\s<>]+)>/.exec(s.slice(i));
      if (m) { flush(); out.push({ t: "link", href: m[1], c: [{ t: "text", v: m[1] }] }); i += m[0].length; continue; }
    }
    if (ch === "*" || ch === "_") {
      const dbl = s[i + 1] === ch;
      const mark = dbl ? ch + ch : ch;
      const prev = i > 0 ? s[i - 1] : " ";
      const next = s[i + mark.length];
      const opens = next !== undefined && !/\s/.test(next) && !(ch === "_" && /[A-Za-z0-9]/.test(prev));
      if (opens) {
        let end = -1;
        for (let j = i + mark.length + 1; j <= s.length - mark.length; j++) {
          if (!s.startsWith(mark, j) || /\s/.test(s[j - 1]) || s[j - 1] === "\\") continue;
          if (!dbl && s[j + 1] === ch) { j++; continue; }       // a ** inside a single *
          if (ch === "_" && /[A-Za-z0-9]/.test(s[j + mark.length] || "")) continue;
          end = j; break;
        }
        if (end > 0) {
          flush();
          out.push({ t: dbl ? "strong" : "em", c: inline(s.slice(i + mark.length, end)) });
          i = end + mark.length; continue;
        }
      }
      buf += mark; i += mark.length; continue;
    }
    buf += ch; i++;
  }
  flush();
  return out;
}

// [text](href "title") at s[i] === "[": {text, href, end}, or null.
function link(s, i) {
  let depth = 0, j = i;
  for (; j < s.length; j++) {
    if (s[j] === "\\") { j++; continue; }
    if (s[j] === "[") depth++;
    else if (s[j] === "]" && --depth === 0) break;
  }
  if (j >= s.length || s[j + 1] !== "(") return null;
  const m = /^\(\s*<?([^\s()<>]*(?:\([^\s()]*\)[^\s()<>]*)*)>?(?:\s+("[^"]*"|'[^']*'))?\s*\)/.exec(s.slice(j + 1));
  if (!m) return null;
  return { text: s.slice(i + 1, j), href: m[1], end: j + 1 + m[0].length };
}

// The text of inline nodes.
function plain(nodes) {
  return nodes.map((n) => (n.t === "text" || n.t === "code" ? n.v : n.t === "br" ? " " : n.c ? plain(n.c) : n.alt || "")).join("");
}

// A link's address when it may be followed: http(s) and mailto as they are, "#..." anchors;
// a relative address is resolved against <base> (a folder in the copy) and returned as
// {file: path}. null for anything else (javascript:, data:, ...).
function linkTarget(href, base) {
  const h = String(href || "").trim();
  if (/^(https?:|mailto:)/i.test(h)) return { url: h };
  if (h.startsWith("#")) return { anchor: h.slice(1) };
  if (/^[a-z][a-z0-9+.-]*:/i.test(h) || h.startsWith("//") || h.startsWith("/")) return null;
  const path = h.split("#")[0].split("?")[0];
  if (!path) return null;
  const parts = (base ? base.split("/") : []).filter(Boolean);
  for (const p of path.split("/")) {
    if (p === "" || p === ".") continue;
    if (p === "..") { if (!parts.length) return null; parts.pop(); continue; }
    let d;
    try { d = decodeURIComponent(p); } catch (e) { return null; }
    if (d.startsWith(".") || /[\\\0]/.test(d)) return null;
    parts.push(d);
  }
  return parts.length ? { file: parts.join("/") } : null;
}

// A token name in an inline code span: "bg", "--bg", "var(--bg)" all name bg.
function tokenRef(code) {
  const m = /^(?:var\()?(?:--)?([A-Za-z0-9][\w.-]*)\)?$/.exec(String(code || "").trim());
  return m ? m[1] : null;
}

if (typeof module !== "undefined") {
  module.exports = { parseColor, hex, contrast, ratioText, isText, backgroundFor, readability, bytes, splitUnit,
    toPx, shadowCaption, familyName, fontChip, googleFamilies, sections, parseHash, stateOf, search, markdown,
    inline, plain, linkTarget, tokenRef };
}
