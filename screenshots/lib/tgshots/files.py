"""Where screenshots go, and removing old ones.

By default a screenshot is saved in the plugin's folder for the person's lasting files
(pluginapi.state_dir: ~/.local/state/tinyguy/plugins/screenshots, mode 700), in a folder per
copy: <copy>/<YYYYmmdd-HHMMSS>-<page>-<width>[-full].png, mode 600. That is never inside a
repository. Each run first removes screenshots older than KEEP_HOURS, and keeps at most
KEEP_PER_COPY per copy (the newest).
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

KEEP_HOURS = 24
KEEP_PER_COPY = 60


def slug(page: str) -> str:
    """/admin/users?tab=2 -> admin-users-tab-2; "/" -> home."""
    s = re.sub(r"[^a-z0-9]+", "-", page.split("#", 1)[0].lower()).strip("-")
    return s[:40].strip("-") or "home"


def name(page: str, width: int, full: bool, when: float | None = None) -> str:
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(when if when is not None else time.time()))
    return f"{stamp}-{slug(page)}-{width}{'-full' if full else ''}.png"


def out_paths(out: str, widths: list[int]) -> list[Path]:
    """--out file.png: that file for one width; file-<width>.png for each of several."""
    p = Path(out).expanduser()
    if p.suffix.lower() != ".png":
        p = p.with_name(p.name + ".png")
    if len(widths) == 1:
        return [p]
    return [p.with_name(f"{p.stem}-{w}{p.suffix}") for w in widths]


def write(path: Path, data: bytes, mode: int = 0o600) -> None:
    """Writes data to path (replacing a file there, never following a link)."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, mode)
    try:
        os.write(fd, data)
    finally:
        os.close(fd)


def clean(root: Path, now: float | None = None) -> int:
    """Removes screenshots older than KEEP_HOURS and those over KEEP_PER_COPY in each copy's
    folder, then empty copy folders. Returns how many files it removed."""
    now = time.time() if now is None else now
    gone = 0
    for d in [p for p in root.iterdir() if p.is_dir() and not p.is_symlink()] if root.is_dir() else []:
        shots = []
        for f in d.iterdir():
            if f.suffix == ".png" and f.is_file() and not f.is_symlink():
                try:
                    shots.append((f.stat().st_mtime, f))
                except OSError:
                    pass
        shots.sort(reverse=True)
        for i, (mtime, f) in enumerate(shots):
            if i >= KEEP_PER_COPY or now - mtime > KEEP_HOURS * 3600:
                try:
                    f.unlink()
                    gone += 1
                except OSError:
                    pass
        try:
            d.rmdir()       # only when empty
        except OSError:
            pass
    return gone
