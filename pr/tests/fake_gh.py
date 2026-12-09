"""A fake gh for the tests: pr list, pr create, pr edit and repo view, against a JSON file
($FAKE_GH_STATE: {"prs": [...], "default": "main"}). Each call is logged to $FAKE_GH_LOG as
one JSON line: {"args", "stdin", "token"}."""
import json
import os
import sys

args = sys.argv[1:]
stdin = sys.stdin.read() if "--body-file" in args else ""
with open(os.environ["FAKE_GH_LOG"], "a") as log:
    log.write(json.dumps({"args": args, "stdin": stdin, "token": os.environ.get("GH_TOKEN", "")}) + "\n")
path = os.environ["FAKE_GH_STATE"]
with open(path) as fh:
    st = json.load(fh)


def opt(name, default=None):
    return args[args.index(name) + 1] if name in args else default


if st.get("fail"):
    print(st["fail"], file=sys.stderr)
    sys.exit(1)
if args[:2] == ["repo", "view"]:
    print(st.get("default", "main"))
elif args[:2] == ["pr", "list"]:
    head = opt("--head")
    print(json.dumps([p for p in reversed(st["prs"]) if p["headRefName"] == head]))
elif args[:2] == ["pr", "create"]:
    n = len(st["prs"]) + 1
    url = f"https://github.com/{opt('--repo')}/pull/{n}"
    st["prs"].append({"number": n, "title": opt("--title"), "url": url, "state": "OPEN", "isDraft": "--draft" in args,
                      "reviewDecision": "", "latestReviews": [], "statusCheckRollup": [],
                      "headRefName": opt("--head"), "baseRefName": opt("--base"), "isCrossRepository": False,
                      "headRepositoryOwner": {"login": opt("--repo").split("/")[0]}, "body": stdin, "updatedAt": ""})
    print("Creating pull request\n" + url)
elif args[:2] == ["pr", "edit"]:
    n = int(args[2])
    for p in st["prs"]:
        if p["number"] == n:
            p["body"] = stdin
    print(f"https://github.com/{opt('--repo')}/pull/{n}")
else:
    print(f"fake gh: no {args}", file=sys.stderr)
    sys.exit(2)
with open(path, "w") as fh:
    json.dump(st, fh)
