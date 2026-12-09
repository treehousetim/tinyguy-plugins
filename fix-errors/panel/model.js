// The Fix errors panel's text, as pure functions (tests/test_panel.py runs them in node).
"use strict";

function plural(n, one, many) { return `${n} ${n === 1 ? one : many}`; }

// "4 min ago", from seconds since the epoch; "" when the log line had no time.
function ago(t, now) {
  if (typeof t !== "number") return "";
  const s = Math.max(0, now - t);
  if (s < 90) return `${Math.round(s)} s ago`;
  if (s < 90 * 60) return `${Math.round(s / 60)} min ago`;
  if (s < 36 * 3600) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} days ago`;
}

// The line above the list: how many errors, in how many groups, read from where.
function summary(r) {
  if (!r.declared) return "This copy's .tinyguy.toml has no [errors] table, so Tiny Guy doesn't know where its errors are written. Tiny Guy's docs/REPO-CONFIG.md describes [errors].";
  if (!r.total) return `No errors in ${r.sources.join(", ")}.`;
  const shown = r.groups.length < r.total ? ` The newest ${r.groups.length} are shown.` : "";
  return `${plural(r.count, "error", "errors")} in ${plural(r.total, "group", "groups")}, newest first, from ${r.sources.join(", ")}.${shown}`;
}

// The line under an error's message: its level, how many times, when last, its source.
function meta(g, now) {
  const when = ago(g.last_seen, now);
  return [g.level, g.count === 1 ? "once" : `${g.count} times`, when ? `last ${when}` : "no time in the log", g.source].join(" · ");
}

// The agent the Fix buttons send to: <current> while it is turned on, else the first
// turned-on agent (Claude Code first).
function defaultAgent(agents, current) {
  if (!Array.isArray(agents) || !agents.length) return null;
  return agents.find((a) => a.id === current) || agents[0];
}

if (typeof module !== "undefined") module.exports = { plural, ago, summary, meta, defaultAgent };
