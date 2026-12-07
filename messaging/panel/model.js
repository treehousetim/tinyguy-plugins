// The Messages panel's model: pure functions over the log's records (no page, no messages),
// loaded before panel.js and tested in node (tests/test_panel.py).
"use strict";

const LOOP_COUNT = 6;          // more than this many messages ...
const LOOP_SECONDS = 120;      // ... between the same two agents in this many seconds: a loop warning
const FOLD_CHARS = 400;        // longer texts are folded, with Expand
const TALK = new Set(["tell", "ask", "reply", "late"]);

// "m:ss" for a number of seconds.
function clock(seconds) {
  const s = Math.max(0, Math.floor(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

// The thread: one row per message, each answer folded under its ask. A row is
// {rec, answer (a reply or late record, or null), state: {kind, text}}.
function rows(records, now) {
  const byAsk = new Map();
  const out = [];
  for (const r of records) {
    if (r.kind === "ask") {
      const row = { rec: r, answer: null, timeout: null };
      byAsk.set(r.ask, row);
      out.push(row);
    } else if ((r.kind === "reply" || r.kind === "late" || r.kind === "timeout") && byAsk.has(r.ask)) {
      const row = byAsk.get(r.ask);
      if (r.kind === "timeout") row.timeout = r;
      else row.answer = r;
    } else if (r.kind !== "timeout") {
      out.push({ rec: r, answer: null, timeout: null });
    }
  }
  for (const row of out) row.state = state(row, now);
  return out;
}

// A row's state: {kind, text}. kind is "sent", "answered", "waiting", "late",
// "unanswered", "refused" or "answer".
function state(row, now) {
  const r = row.rec;
  if (r.kind === "refused") {
    const why = { paused: "paused", "machine-paused": "paused on this machine", rate: "rate limit" }[r.why] || "refused";
    return { kind: "refused", text: `refused (${why})` };
  }
  if (r.kind === "tell") return { kind: "sent", text: "sent" };
  if (r.kind === "reply" || r.kind === "late") return { kind: "answer", text: r.kind === "late" ? "late answer" : "answer" };
  if (row.answer && row.answer.kind === "reply") {
    return { kind: "answered", text: `answered in ${Math.max(0, Math.round(row.answer.t - r.t))}s` };
  }
  if (row.answer && row.answer.kind === "late") return { kind: "late", text: "late" };
  if (row.timeout || typeof r.deadline !== "number" || now > r.deadline + 5) return { kind: "unanswered", text: "unanswered" };
  return { kind: "waiting", text: `waiting ${clock(now - r.t)}` };
}

// The asks still waiting.
function pendingCount(records, now) {
  return rows(records, now).filter((row) => row.state.kind === "waiting").length;
}

// Loops: pairs of agents ("a|b", sorted) with more than LOOP_COUNT messages between them in
// the last LOOP_SECONDS.
function loops(records, now) {
  const counts = new Map();
  for (const r of records) {
    if (!TALK.has(r.kind) || now - r.t > LOOP_SECONDS) continue;
    const pair = [r.from, r.to].sort().join("|");
    counts.set(pair, (counts.get(pair) || 0) + 1);
  }
  return [...counts].filter(([, n]) => n > LOOP_COUNT).map(([pair, n]) => ({ agents: pair.split("|"), count: n }));
}

// Is this text folded at first?
function folded(text) {
  return typeof text === "string" && (text.length > FOLD_CHARS || text.split("\n").length > 8);
}

// "HH:MM:SS" (local time) of a Unix time.
function timeOf(t) {
  const d = new Date(t * 1000);
  return [d.getHours(), d.getMinutes(), d.getSeconds()].map((n) => String(n).padStart(2, "0")).join(":");
}

// Markdown quote of a text (each line after "> ").
function quote(text) {
  return String(text || "").split("\n").map((l) => (l ? `> ${l}` : ">")).join("\n");
}

// The thread as Markdown.
function markdown(records, now, title) {
  const out = [`# ${title || "Messages"}`, ""];
  for (const row of rows(records, now)) {
    const r = row.rec;
    out.push(`- ${timeOf(r.t)} ${r.from} → ${r.to}${r.ask ? ` (ask ${r.ask})` : ""}: ${row.state.text}`, "");
    if (r.text) out.push(quote(r.text).replace(/^/gm, "  "), "");
    if (row.answer) {
      out.push(`  Answer from ${row.answer.from} at ${timeOf(row.answer.t)}${row.answer.kind === "late" ? " (late)" : ""}:`, "");
      out.push(quote(row.answer.text).replace(/^/gm, "  "), "");
    }
  }
  return out.join("\n").replace(/\n+$/, "\n");
}

if (typeof module !== "undefined") module.exports = { clock, rows, state, pendingCount, loops, folded, timeOf, quote, markdown, LOOP_COUNT, LOOP_SECONDS };
