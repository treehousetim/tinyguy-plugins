// The Fix errors panel, on a copy's (or group's) card: the copy's errors (the handler's
// "errors" action: `dev errors <copy> --json`), each with a button that types
// `/fix-errors <n>` into the copy's agent terminal (the handler's "fix" action), then opens
// that agent's tab. Uses tg.js (the dashboard's messages) and model.js (the text).
"use strict";
(() => {
  const $ = (id) => document.getElementById(id);
  let ctx = null;
  let data = null;                    // the last "errors" answer
  let copy = "";                      // the copy shown (a group's card has several)
  let agent = null;                   // {id, label}: where Fix sends the error
  let busy = false;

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

  function fit() {
    requestAnimationFrame(() => tg.resize(Math.min(2000, Math.max(120, Math.ceil(document.body.getBoundingClientRect().height)))).catch(() => {}));
  }

  function showError(text) {
    $("error").textContent = text || "";
    $("error").hidden = !text;
    fit();
  }

  function applyContext(c) {
    if (!c || typeof c !== "object") return;
    ctx = c;
    document.documentElement.dataset.theme = c.theme === "dark" ? "dark" : "light";
    const agents = Array.isArray(c.agents) ? c.agents : [];
    agent = defaultAgent(agents, agent && agent.id);
    const sel = $("agent");
    sel.replaceChildren(...agents.map((a) => el("option", { value: a.id, text: a.label })));
    if (agent) sel.value = agent.id;
    $("agent-pick").hidden = agents.length < 2;
    if (data) render();
  }

  function renderNotRunning() {
    const off = !!(data && agent && data.declared && data.total && !data.running.includes(agent.id));
    $("not-running").hidden = !off;
    if (off) {
      $("not-running-text").textContent = `${agent.label} isn't running in this card's agent terminal. Open it, then come back here to send it an error.`;
      $("open-agent").textContent = `Open ${agent.label}`;
    }
  }

  function item(g) {
    const fix = el("button", { type: "button", class: "fix", text: agent ? `Fix with ${agent.label}` : "Fix",
      title: agent ? `Types /fix-errors ${data.group ? `${copy} ` : ""}${g.n} into ${agent.label}'s window in this card's agent terminal` : "",
      disabled: !agent || busy, onclick: () => send(g, fix) });
    const li = el("li", { class: "err" },
      el("div", { class: "head" },
        el("span", { class: "n", text: `${g.n}.` }),
        el("div", { class: "what" },
          el("div", { class: "message", text: g.cut ? `${g.message}…` : g.message, title: g.message }),
          el("div", { class: `meta level-${g.level}`, text: meta(g, Date.now() / 1000) })),
        fix));
    if (g.frames.length) li.append(el("pre", { class: "frames", text: g.frames.join("\n") }));
    return li;
  }

  function render() {
    $("summary").textContent = summary(data);
    $("list").replaceChildren(...(data.declared ? data.groups.map(item) : []));
    $("notes").replaceChildren(...data.notes.map((n) => el("li", { text: n })));
    const sel = $("copy");
    if (sel.options.length !== data.copies.length) sel.replaceChildren(...data.copies.map((c) => el("option", { value: c, text: c })));
    sel.value = copy;
    $("copy-pick").hidden = !data.group;
    renderNotRunning();
    fit();
  }

  async function read() {
    const again = $("again");
    again.disabled = true;
    again.textContent = "Reading…";
    try {
      const r = await tg.call({ action: "errors", ...(copy ? { copy } : {}) });
      data = { ...r, notes: r.notes || [], groups: r.groups || [], running: r.running || [], copies: r.copies || [] };
      copy = data.copy;
      showError("");
      render();
    } catch (e) {
      if (!data) $("summary").textContent = "";
      showError(e.message);
    } finally {
      again.disabled = false;
      again.textContent = "Read again";
    }
  }

  async function send(g, button) {
    if (busy || !agent) return;
    busy = true;
    for (const b of document.querySelectorAll("button.fix")) b.disabled = true;
    button.textContent = "Sending…";
    try {
      const r = await tg.call({ action: "fix", copy, agent: agent.id, n: g.n, message: g.message, source: g.source });
      await tg.notify(`Sent ${r.typed} to ${agent.label}.`).catch(() => {});
      await tg.openAgent(agent.id);           // the dashboard closes this dialog and shows the agent
    } catch (e) {
      if (data && /isn't running/.test(e.message)) {        // the note above the list says so, with Open
        data.running = data.running.filter((a) => a !== agent.id);
        showError("");
      } else showError(e.message);
    } finally {
      busy = false;
      if (data) render();
    }
  }

  $("again").addEventListener("click", read);
  $("copy").addEventListener("change", (e) => { copy = e.target.value; data = null; $("list").replaceChildren(); read(); });
  $("agent").addEventListener("change", (e) => {
    agent = defaultAgent((ctx && ctx.agents) || [], e.target.value);
    if (data) render();
  });
  $("open-agent").addEventListener("click", () => { if (agent) tg.openAgent(agent.id).catch((e) => showError(e.message)); });
  tg.on("context", applyContext);

  tg.context().then(applyContext).catch((e) => showError(e.message)).finally(read);
})();
