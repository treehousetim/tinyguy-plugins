"""The Design panel's handler: Tiny Guy runs `handle` as the person using the panel, with one
call on stdin (pluginapi.handler). Every path is relative to the copy's folder
(~/projects/<copy>).

    copies              {"copies": [names], "group": bool}: the copies of the panel's card or
                        agent terminal (context.session.name: a copy, or a group's members)
    find {copy}         {"systems": [{root, format: "claude" | "dtcg", name}], "partial": bool}
    load {copy, root}   the design system at <root> as one model (common.py)
    file {copy, path}   {"ok": true, "type": <media type>, "data": <base64>} (files.py)
"""
from __future__ import annotations

import os

from tinyguy import pluginapi as api

from . import claude, copies, dtcg, files, find


def copies_action(request: dict, context: dict) -> dict:
    s = context.get("session") if isinstance(context, dict) else None
    name = s.get("name") if isinstance(s, dict) else None
    found = copies.of_card(name)
    return {"copies": found, "group": bool(found) and found != [name]}


def find_action(request: dict, context: dict) -> dict:
    return find.find(copies.folder(request.get("copy")))


def load_action(request: dict, context: dict) -> dict:
    base = copies.folder(request.get("copy"))
    root = copies.inside(base, request.get("root"))
    hit = find.detect(base, root)
    if hit is None:
        raise api.Refused("there is no design system there (select Find again)")
    if hit["format"] == "claude":
        return claude.load(base, root)
    return dtcg.load(base, root, hit["name"])


def file_action(request: dict, context: dict) -> dict:
    return files.read(copies.folder(request.get("copy")), request.get("path"))


ACTIONS = {"copies": copies_action, "find": find_action, "load": load_action, "file": file_action}


def main(stdin=None, stdout=None) -> int:
    os.umask(0o077)
    return api.handler(ACTIONS, stdin, stdout)
