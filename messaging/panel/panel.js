// The Messages panel: the thread of messages between the agents in one agent terminal, from
// the person's message log (the handler's "thread" action, every 3 seconds while shown).
// Uses tg.js (the dashboard's messages) and model.js (rows, states, loops, Markdown).
"use strict";
(() => {
  const POLL_MS = 3000;
  const $ = (id) => document.getElementById(id);
  let ctx = null;
  let data = { messages: [], pending: 0, paused: false, machine_paused: false, now: Date.now() / 1000 };
  let rendered = false;
  let skew = 0;                       // the handler's clock minus this page's, in seconds
  const open = new Set();             // ids of messages shown in full
  const full = new Map();             // id -> the whole text, fetched with "message"

  function el(tag, attrs = {}, ...kids) {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === "text") n.textContent = v;
      else if (k === "class") n.className = v;
      else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
      else if (v !== null && v !== undefined && v !== false) n.setAttribute(k, v === true ? "" : v);
    }
    for (const kid of kids) if (kid) n.append(kid);
    return n;
  }
  const now = () => Date.now() / 1000 + skew;

  function showError(text) {
    $("error").textContent = text || "";
    $("error").hidden = !text;
  }

  function applyContext(c) {
    if (!c || typeof c !== "object") return;
    ctx = c;
    document.documentElement.dataset.theme = c.theme === "dark" ? "dark" : "light";
  }

  function textOf(rec) { return full.get(rec.id) || rec.text || ""; }

  // The text of a message, folded when long, with Expand (the whole text) and Copy.
  function body(rec) {
    if (!rec.text) return null;
    const isOpen = open.has(rec.id);
    const fold = (rec.cut || folded(rec.text)) && !isOpen;
    const wrap = el("div", {});
    wrap.append(el("pre", { class: fold ? "text folded" : "text", text: textOf(rec) }));
    const tools = el("div", { class: "tools" });
    if (rec.cut || folded(rec.text)) {
      tools.append(el("button", { type: "button", "aria-expanded": String(isOpen), text: isOpen ? "Fold" : "Expand",
        onclick: () => expand(rec) }));
    }
    tools.append(el("button", { type: "button", text: "Copy", onclick: () => copyText(textOf(rec), rec.cut && !full.has(rec.id) ? rec : null) }));
    wrap.append(tools);
    return wrap;
  }

  async function wholeText(rec) {
    if (!rec.cut || full.has(rec.id)) return textOf(rec);
    const r = await tg.call({ action: "message", id: rec.id });
    full.set(rec.id, r.message.text || "");
    return full.get(rec.id);
  }

  async function expand(rec) {
    try {
      if (!open.has(rec.id)) await wholeText(rec);
      if (open.has(rec.id)) open.delete(rec.id); else open.add(rec.id);
      render();
    } catch (e) { showError(e.message); }
  }

  function rowItem(row) {
    const r = row.rec;
    const who = el("button", { type: "button", class: "who", title: `Open ${r.to}'s tab`,
      onclick: () => tg.openAgent(r.to).catch((e) => showError(e.message)) },
      el("span", { class: "time", text: timeOf(r.t) }),
      el("span", { class: "route", text: `${r.from} → ${r.to}` }),
      el("span", { class: `state ${row.state.kind}`, text: row.state.text, "data-t": row.state.kind === "waiting" ? String(r.t) : null }));
    const li = el("li", { class: "msg" }, who, body(r));
    if (row.answer) {
      li.append(el("div", { class: "answer" },
        el("div", { class: "label", text: `${row.answer.kind === "late" ? "Late answer" : "Answer"} from ${row.answer.from}, ${timeOf(row.answer.t)}` }),
        body(row.answer)));
    }
    return li;
  }

  function render() {
    rendered = true;
    const t = now();
    const list = rows(data.messages, t);
    $("thread").replaceChildren(...list.map(rowItem));
    $("empty").hidden = list.length > 0;
    const waitingN = list.filter((row) => row.state.kind === "waiting").length;
    $("status").textContent = waitingN ? `${waitingN} waiting for an answer` : "";
    $("pause").textContent = data.paused ? "Resume" : "Pause";
    $("pause").setAttribute("aria-pressed", String(!!data.paused));
    $("pause").title = data.paused ? "Messaging is paused in this terminal; resume it" : "Pause messaging in this terminal";
    $("machine").hidden = !data.machine_paused;
    const l = loops(data.messages, t);
    $("loop").hidden = !l.length || data.paused;
    if (l.length) {
      $("loop-text").textContent = l.map((x) => `${x.agents[0]} and ${x.agents[1]} exchanged ${x.count} messages in the last 2 minutes.`).join(" ")
        + " Pausing stops every message in this terminal until you resume it.";
    }
  }

  async function refresh() {
    try {
      const r = await tg.call({ action: "thread" });
      if (typeof r.now === "number") skew = r.now - Date.now() / 1000;
      const next = { ...data, ...r, messages: Array.isArray(r.messages) ? r.messages : [] };
      const sig = (d) => JSON.stringify([d.messages, d.paused, d.machine_paused]);
      const changed = sig(next) !== sig(data) || !rendered;
      data = next;
      showError("");
      if (changed) render();         // redrawn only when something changed, so focus stays put
    } catch (e) { showError(e.message); }
  }

  async function setPause(paused) {
    try {
      const r = await tg.call({ action: "pause", paused });
      data.paused = !!r.paused;
      render();
    } catch (e) { showError(e.message); }
  }

  // Copy: the clipboard, else a selected hidden textarea, else the text shown to copy by hand.
  async function copyText(text, cutRec) {
    if (cutRec) {
      try { text = await wholeText(cutRec); } catch (e) { showError(e.message); return; }
    }
    try {
      await navigator.clipboard.writeText(text);
      tg.notify("Copied.").catch(() => {});
      return;
    } catch { /* the sandboxed frame may not reach the clipboard */ }
    const ta = el("textarea", { readonly: true, "aria-hidden": "true" });
    ta.value = text;
    ta.style.position = "fixed"; ta.style.opacity = "0";
    document.body.append(ta);
    ta.select();
    let done = false;
    try { done = document.execCommand("copy"); } catch { done = false; }
    ta.remove();
    if (done) { tg.notify("Copied.").catch(() => {}); return; }
    const m = $("manual");
    m.value = text; m.hidden = false; m.focus(); m.select();
  }

  async function copyThread() {
    const title = ctx && ctx.session ? `Messages: ${ctx.session.label || ctx.session.name}` : "Messages";
    copyText(markdown(data.messages, now(), title));
  }

  $("pause").addEventListener("click", () => setPause(!data.paused));
  $("loop-pause").addEventListener("click", () => setPause(true));
  $("copy-thread").addEventListener("click", copyThread);
  tg.on("context", applyContext);

  let timer = null;
  function schedule() {
    clearInterval(timer);
    timer = null;
    if (!document.hidden) {
      refresh();
      timer = setInterval(refresh, POLL_MS);
    }
  }
  document.addEventListener("visibilitychange", schedule);
  // The waiting rows count up between polls (only their state text changes, so focus stays).
  setInterval(() => {
    if (document.hidden) return;
    for (const s of document.querySelectorAll(".state.waiting[data-t]")) s.textContent = `waiting ${clock(now() - Number(s.dataset.t))}`;
  }, 1000);

  tg.context().then(applyContext).catch((e) => showError(e.message)).finally(schedule);
})();
