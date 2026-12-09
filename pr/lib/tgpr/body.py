"""The pull request's description: the summary the person or agent passed in, then the Checks
section tg-pr writes between two markers. Updating a pull request rewrites only that
section; a description without the markers (written by hand) gets the section at its end."""
from __future__ import annotations

START = "<!-- tg-pr:checks -->"
END = "<!-- /tg-pr:checks -->"
MAX_BODY = 60_000          # characters; GitHub takes up to 65536


def duration(seconds) -> str:
    if not isinstance(seconds, (int, float)):
        return ""
    if seconds < 60:
        return f"{seconds:.1f} s"
    m, s = divmod(int(round(seconds)), 60)
    return f"{m} min {s} s" if m < 60 else f"{m // 60} h {m % 60} min"


def result(c: dict, head_time: float = 0) -> str:
    """One check's result in words: "passed in 12.3 s", "failed in 4.0 s (exit 2)", ..."""
    st, d = c["status"], duration(c.get("duration"))
    if st == "passed":
        text = f"passed in {d}" if d else "passed"
    elif st == "failed":
        text = (f"failed in {d}" if d else "failed") + (f" (exit {c['exit']})" if c.get("exit") is not None else "")
    elif st == "timed out":
        text = f"timed out after {d}" if d else "timed out"
    elif st == "not run":
        text = "not run" + (f": {c['note']}" if c.get("note") else "")
    else:
        text = st
    fin = c.get("finished")
    if st in ("passed", "failed", "timed out") and head_time and isinstance(fin, (int, float)) and fin < head_time:
        text += ", before the branch's last commit"
    return text


def section(st: dict, head: str = "", head_time: float = 0) -> str:
    """The Checks section for the checks' state (checks.state)."""
    lines = [START, "### Checks", ""]
    if not st["checks"]:
        lines.append("This repository has no Tiny Guy checks ([checks] in .tinyguy.toml).")
    else:
        for c in st["checks"]:
            lines.append(f"- {c['name']}{' (required)' if c['required'] else ''}: {result(c, head_time)}")
        if head:
            lines += ["", f"The last results in Tiny Guy when tg-pr ran, at commit {head[:12]}."]
    lines.append(END)
    return "\n".join(lines)


def compose(summary: str, sec: str) -> str:
    summary = (summary or "").strip()
    return f"{summary}\n\n{sec}" if summary else sec


def replace(body: str, sec: str) -> str:
    """<body> with its Checks section replaced by <sec> (added at the end when it has none)."""
    body = (body or "").replace("\r\n", "\n")
    i = body.find(START)
    j = body.find(END, i + len(START)) if i >= 0 else -1
    if i >= 0 and j >= 0:
        return body[:i] + sec + body[j + len(END):]
    return compose(body, sec)


def fits(text: str) -> bool:
    return len(text) <= MAX_BODY
