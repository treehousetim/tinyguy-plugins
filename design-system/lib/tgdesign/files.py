"""The "file" action: one file of a copy, base64, for Tiny Guy's files route
(/plugins/design-system/<version>/files/<copy>/<path>) and for the panel's own reading of
Markdown files.

A component preview (an .html file whose first line has <!-- @dsCard ... -->) is a fragment
that uses the design system's CSS variables. It is answered as a page: a doctype, a link
to the tokens.css of the nearest folder above it that has one (relative, so the files
route serves it too), a script that sets data-theme on <html> from `#theme=<id>` in the
frame's address, and then the file as it is.
"""
from __future__ import annotations

import base64
import os
import stat
from pathlib import Path

from tinyguy import pluginapi as api

from . import common, copies

MAX_BYTES = 15 * 1024 * 1024
THEME_SCRIPT = ("<script>(function(){var m=/(?:^#|[#&])theme=([A-Za-z0-9_-]+)/.exec(location.hash);"
                "if(m)document.documentElement.setAttribute('data-theme',m[1]);})();</script>")


def tokens_css(base: Path, p: Path) -> str | None:
    """The relative address of the tokens.css nearest above <p>, inside <base>."""
    d, up = p.parent, ""
    while True:
        if (d / "tokens.css").is_file() and not (d / "tokens.css").is_symlink():
            return f"{up}tokens.css"
        if d == base:
            return None
        d, up = d.parent, up + "../"


def wrap_preview(base: Path, p: Path, data: bytes) -> bytes:
    if not data.lstrip()[:200].startswith(b"<!--") or b"@dsCard" not in data[:2000].split(b"\n", 1)[0]:
        return data
    head = '<!doctype html>\n<meta charset="utf-8">\n'
    css = tokens_css(base, p)
    if css:
        head += f'<link rel="stylesheet" href="{css}">\n'
    return (head + THEME_SCRIPT + "\n").encode() + data


def read(base: Path, rel) -> dict:
    """{"ok": true, "type", "data"} for the file <rel> inside the copy folder <base>."""
    p = copies.inside(base, rel)
    try:
        fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0))
    except OSError:
        raise api.Refused("no such file in the copy") from None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise api.Refused("that isn't a file")
        if st.st_size > MAX_BYTES:
            raise api.Refused("that file is larger than 15 MiB")
        with os.fdopen(fd, "rb", closefd=False) as f:
            data = f.read(MAX_BYTES + 1)
    finally:
        os.close(fd)
    if len(data) > MAX_BYTES:
        raise api.Refused("that file is larger than 15 MiB")
    typ = common.media_type(p.name)
    if typ == "text/html":
        data = wrap_preview(base, p, data)
    return {"ok": True, "type": typ, "data": base64.b64encode(data).decode()}
