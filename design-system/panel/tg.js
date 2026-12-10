// A client for Tiny Guy's panel messages (tg.v1). A plugin panel runs in a sandboxed frame
// with no network access; it talks to the dashboard only through these messages:
//   tg.call(request)        the plugin's handler, run as the person: resolves with its answer
//   tg.context()            {login, role, session, copy, view, agents, theme, plugin, location}
//   tg.openAgent(id)        switch the agent terminal to that agent's tab
//   tg.notify(text)         a short note on the dashboard (at most 200 characters)
//   tg.resize(height)       ask for this height, in pixels (cards)
//   tg.fullscreen(state)    show this panel full screen; its page opens with #<state>
//   tg.filesUrl(path, copy) the address of a file of the copy (default: the context's copy),
//                           served by Tiny Guy's files route for a plugin with [files] serve
//   tg.on(name, fn)         events the dashboard sends ("context" when the theme or agents change)
// Only messages from the dashboard window (window.parent) with the tg.v1 shape are read.
"use strict";
const tg = (() => {
  const PROTOCOL = "tg.v1";
  const TIMEOUT_MS = 30000;
  let next = 1;
  let last = null;                      // the last context, for filesUrl
  const waiting = new Map();
  const listeners = new Map();

  window.addEventListener("message", (e) => {
    if (e.source !== window.parent) return;
    const m = e.data;
    if (!m || typeof m !== "object" || m.tg !== PROTOCOL || typeof m.type !== "string") return;
    if (m.type === "reply" && Number.isInteger(m.id) && waiting.has(m.id)) {
      const w = waiting.get(m.id);
      waiting.delete(m.id);
      clearTimeout(w.timer);
      if (m.ok === true) w.ok(m.value);
      else w.fail(new Error(typeof m.error === "string" ? m.error : "the dashboard refused it"));
    } else if (m.type === "event" && typeof m.name === "string") {
      if (m.name === "context" && m.value && typeof m.value === "object") last = m.value;
      for (const fn of listeners.get(m.name) || []) fn(m.value);
    }
  });

  function send(type, fields) {
    return new Promise((ok, fail) => {
      const id = next++;
      const timer = setTimeout(() => { waiting.delete(id); fail(new Error("the dashboard didn't answer")); }, TIMEOUT_MS);
      waiting.set(id, { ok, fail, timer });
      window.parent.postMessage({ tg: PROTOCOL, id, type, ...fields }, "*");
    });
  }

  // A handler's answer with an "error" is a refusal: it rejects.
  async function call(request) {
    const v = await send("call", { request });
    if (v && typeof v === "object" && typeof v.error === "string") throw new Error(v.error);
    return v;
  }

  async function context() {
    const c = await send("context", {});
    if (c && typeof c === "object") last = c;
    return c;
  }

  function filesUrl(path, copy) {
    const c = last || {};
    const p = c.plugin || {};
    const name = copy || c.copy;
    if (!p.id || !p.version || !name) return "";
    const enc = (s) => encodeURIComponent(s);
    return `/plugins/${enc(p.id)}/${enc(p.version)}/files/${enc(name)}/${String(path).split("/").map(enc).join("/")}`;
  }

  return {
    call,
    context,
    filesUrl,
    openAgent: (agent) => send("openAgent", { agent: String(agent) }),
    notify: (text) => send("notify", { text: String(text).slice(0, 200) }),
    resize: (height) => send("resize", { height: Math.round(Number(height) || 0) }),
    fullscreen: (state) => send("fullscreen", { state: String(state || "").slice(0, 200) }),
    on(name, fn) { if (!listeners.has(name)) listeners.set(name, []); listeners.get(name).push(fn); },
  };
})();
