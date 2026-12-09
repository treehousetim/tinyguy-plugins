// The Pull request panel on a copy's card: the pull request from the copy's branch (the
// handler's "view": title, number, address, state, review, CI), Refresh, and Open draft pull
// request when there is none. On a group's card, one section per copy in the group.
// Uses tg.js (the dashboard's messages) and model.js (the rows' words).
"use strict";
(() => {
  const $ = (id) => document.getElementById(id);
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
    // the content's own height (the document's would be at least the frame's, and grow with it)
    requestAnimationFrame(() => tg.resize(Math.ceil(document.body.getBoundingClientRect().height) + 2).catch(() => {}));
  }

  function showError(text) {
    $("error").textContent = text || "";
    $("error").hidden = !text;
    fit();
  }

  function applyContext(c) {
    if (c && typeof c === "object") document.documentElement.dataset.theme = c.theme === "dark" ? "dark" : "light";
  }

  function copyButton(url) {
    const b = el("button", { type: "button", text: "Copy link" });
    b.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(url);
        b.textContent = "Copied";
        setTimeout(() => { b.textContent = "Copy link"; }, 2000);
      } catch {
        tg.notify("Select the address and copy it: the clipboard refused").catch(() => {});
      }
    });
    return b;
  }

  function prBlock(pr) {
    const box = el("div", { class: "pr" });
    box.append(el("p", { class: "title" }, el("span", { class: "number", text: `#${pr.number} ` }), document.createTextNode(pr.title)));
    box.append(el("p", { class: "link" }, el("code", { text: pr.url }), copyButton(pr.url)));
    const dl = el("dl", { class: "rows" });
    for (const r of prRows(pr)) {
      const dd = el("dd", {}, r.bad ? el("span", { class: "badge bad", text: r.text }) : document.createTextNode(r.text));
      if (r.detail) dd.append(el("span", { class: "detail", text: ` ${r.detail}` }));
      if (r.list && r.list.length) dd.append(el("ul", { class: "list" }, ...r.list.map((x) => el("li", { text: x }))));
      dl.append(el("dt", { text: r.label }), dd);
    }
    box.append(dl);
    return box;
  }

  function openButton(view, section, inGroup) {
    const wrap = el("div", { class: "open" });
    const b = el("button", { type: "button", class: "primary", text: "Open draft pull request" });
    const out = el("p", { class: "done", "aria-live": "polite", hidden: true });
    b.addEventListener("click", async () => {
      if (busy) return;
      busy = true;
      b.disabled = true;
      b.textContent = "Opening…";
      showError("");
      try {
        const r = await tg.call({ action: "open", ...(inGroup ? { copy: view.copy } : {}) });
        out.textContent = (r.lines || []).join("\n");
        out.hidden = false;
        busy = false;
        await refreshCopy(view.copy, section, inGroup, out.textContent);
      } catch (e) {
        showError(e.message || "Opening it failed");
        b.disabled = false;
        b.textContent = "Open draft pull request";
      } finally {
        busy = false;
        fit();
      }
    });
    wrap.append(b, el("p", { class: "muted", text: "The description gets only the checks' results. For a summary of the change, run /pr in the copy's agent terminal." }), out);
    return wrap;
  }

  function renderCopy(view, section, inGroup, done) {
    section.replaceChildren();
    if (inGroup) section.append(el("h2", { text: view.copy }));
    if (view.github_error) section.append(el("p", { class: "error", text: view.github_error }));
    if (view.pr) section.append(prBlock(view.pr));
    if (!view.pr || view.pr.state !== "open") {
      if (!view.github_error) {
        const branch = view.branch ? `${view.branch}` : "this copy (HEAD is detached)";
        const none = view.pr ? `No open pull request for ${branch}.` : `No pull request for ${branch}.`;
        section.append(el("p", { class: "none", text: none }));
      }
      if ((view.blocked || []).length) {
        section.append(el("ul", { class: "blocked" }, ...view.blocked.map((x) => el("li", { text: x }))));
      } else if (canOpen(view)) {
        section.append(openButton(view, section, inGroup));
      }
    }
    if (done) section.append(el("p", { class: "done", text: done }));
  }

  async function refreshCopy(copy, section, inGroup, done) {
    const view = await tg.call({ action: "view", ...(inGroup ? { copy } : {}) });
    renderCopy(view, section, inGroup, done);
  }

  function stamp() {
    const t = new Date();
    $("status").textContent = `Read at ${String(t.getHours()).padStart(2, "0")}:${String(t.getMinutes()).padStart(2, "0")}`;
  }

  async function load() {
    if (busy) return;
    busy = true;
    $("refresh").disabled = true;
    $("status").textContent = "Reading GitHub…";
    showError("");
    const box = $("copies");
    try {
      const first = await tg.call({ action: "view" });
      box.replaceChildren();
      if (first.kind === "group") {
        if (!first.members.length) box.append(el("p", { class: "none", text: "No copies in this group yet." }));
        for (const copy of first.members) {
          const section = el("section", { class: "copy", "aria-label": copy }, el("h2", { text: copy }), el("p", { class: "muted", text: "Reading…" }));
          box.append(section);
          fit();
          try { await refreshCopy(copy, section, true); } catch (e) {
            section.replaceChildren(el("h2", { text: copy }), el("p", { class: "error", text: e.message }));
          }
        }
      } else {
        const section = el("section", { class: "copy" });
        box.append(section);
        renderCopy(first, section, false);
      }
      stamp();
    } catch (e) {
      $("status").textContent = "";
      showError(e.message || "Reading GitHub failed");
    } finally {
      busy = false;
      $("refresh").disabled = false;
      fit();
    }
  }

  $("refresh").addEventListener("click", load);
  tg.on("context", applyContext);
  tg.context().then(applyContext).catch(() => {}).finally(load);
})();
