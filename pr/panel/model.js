// The Pull request panel's words: what each row says about a pull request (the handler's
// github.summary), and which rows show a state that isn't the normal one (bad: failing CI,
// changes requested). No DOM here: the tests run it in node.
"use strict";

const REVIEW_WORDS = { approved: "approved", changes_requested: "changes requested", commented: "commented",
  dismissed: "dismissed", pending: "pending", review_required: "review required" };

function stateText(pr) {
  if (pr.state === "merged") return "Merged";
  if (pr.state === "closed") return "Closed";
  return pr.draft ? "Open, draft" : "Open, ready for review";
}

function reviewRow(pr) {
  const who = (pr.reviews || []).map((r) => `${r.author}: ${REVIEW_WORDS[r.state] || r.state}`).join("; ");
  const decision = pr.review === "approved" ? "Approved" : pr.review === "changes_requested" ? "Changes requested"
    : pr.review === "review_required" ? "Review required" : (pr.reviews || []).length ? "" : "No reviews";
  return { label: "Review", text: decision || who, detail: decision ? who : "", bad: pr.review === "changes_requested" };
}

function ciRow(pr) {
  const ci = pr.ci || { state: "none", failing: [], pending: [], passing: 0, total: 0 };
  if (ci.state === "none") return { label: "CI", text: "No checks reported", detail: "", bad: false, list: [] };
  if (ci.state === "failing") {
    return { label: "CI", text: "Failing", bad: true,
      detail: `${ci.failing.length} of ${ci.total} failing` + (ci.pending.length ? `, ${ci.pending.length} running` : ""),
      list: ci.failing.map((x) => x.name) };
  }
  if (ci.state === "pending") {
    return { label: "CI", text: `Running: ${ci.pending.length} of ${ci.total}`, detail: "", bad: false, list: [] };
  }
  return { label: "CI", text: `Passing (${ci.total})`, detail: "", bad: false, list: [] };
}

// The rows of the panel for one pull request: [{label, text, detail, bad, list}].
function prRows(pr) {
  return [
    { label: "State", text: stateText(pr), detail: "", bad: false, list: [] },
    { label: "Branch", text: `${pr.head} into ${pr.base}`, detail: "", bad: false, list: [] },
    { ...reviewRow(pr), list: [] },
    ciRow(pr),
  ];
}

// Can the panel open one for this copy: no pull request open, and nothing in the way.
function canOpen(view) {
  return !!view.branch && !(view.blocked || []).length && !(view.pr && view.pr.state === "open") && !view.github_error;
}
