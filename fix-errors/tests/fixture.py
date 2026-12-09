"""The tests' Tiny Guy: imported by every test module before the plugin's code.

The plugin's code reads Tiny Guy's machine files through tinyguy.pluginapi (the config,
plugins.json, the person's list for their agent terminals) and runs `dev errors <copy>
--json`. This points each of them at a temporary folder (removed when the tests end):

- a config with Codex CLI turned on beside Claude Code, and the plugin on;
- a person's list (lists/<this account>.json): the copy web, and the group shop of the
  copies api and docs;
- a home folder: ~/projects/web, ~/projects/shop/{api,docs} with links ~/projects/api and
  ~/projects/docs, as Tiny Guy makes them;
- python3 (this Python) and a `dev` first on PATH that prints errors/<copy>.json (set with errors()) for
  `dev errors <copy> --json`, or fails as dev does.

Tiny Guy's checkout: $TINYGUY_CORE, else ../tinyguy beside this repository. Without one,
every test module is skipped.
"""
import atexit
import json
import os
import pwd
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
REPO = PLUGIN.parent
CORE = Path(os.environ.get("TINYGUY_CORE") or REPO.parent / "tinyguy").resolve()
if not (CORE / "lib" / "tinyguy" / "pluginapi.py").is_file():
    raise unittest.SkipTest(f"no Tiny Guy checkout with plugin API 1 at {CORE} (set TINYGUY_CORE)")

TMP = Path(tempfile.mkdtemp(prefix="tinyguy-fix-errors-tests-"))
atexit.register(shutil.rmtree, TMP, True)
CONFIG = TMP / "config.toml"
STATE = TMP / "plugins.json"
PLUGINS = TMP / "plugins"
LISTS = TMP / "lists"
HOME = TMP / "home"
ERRORS = TMP / "errors"
BIN = TMP / "bin"
for d in ("projects.d", "groups.d", "catalog.d", "lists", "errors", "bin", "home/projects/web/.git",
          "home/projects/shop/api/.git", "home/projects/shop/docs/.git", "home/projects/web/app"):
    (TMP / d).mkdir(parents=True, exist_ok=True)
for m in ("api", "docs"):
    (HOME / "projects" / m).symlink_to(f"shop/{m}")
(PLUGINS / "fix-errors").mkdir(parents=True)
(PLUGINS / "fix-errors" / "1.0.0").symlink_to(PLUGIN)
(PLUGINS / "fix-errors" / "current").symlink_to("1.0.0")

ME = pwd.getpwuid(os.getuid()).pw_name
(LISTS / f"{ME}.json").write_text(json.dumps({"version": 1, "copies": [
    {"name": "web", "repo": "acme/web"}, {"name": "api", "repo": "acme/api"}, {"name": "docs", "repo": "acme/docs"}],
    "groups": [{"name": "shop", "label": "Shop", "copies": ["api", "docs"]}]}))

# `dev errors <copy> --json [--since-start]`: errors/<copy>.json; the arguments it got go to
# errors/<copy>.args.
DEV = BIN / "dev"
DEV.write_text(f"""#!/bin/bash
[ "$1" = errors ] || {{ echo "fake dev: $1" >&2; exit 2; }}
f="{ERRORS}/$2.json"
[ -d "$HOME/projects/$2/.git" ] || {{ echo "no copy called '$2' in $HOME/projects" >&2; exit 1; }}
echo "$@" > "{ERRORS}/$2.args"
[ -f "$f" ] && cat "$f" || echo '{{"copy": "'"$2"'", "declared": false, "groups": [], "count": 0, "sources": [], "notes": []}}'
""")
DEV.chmod(0o755)
(BIN / "python3").symlink_to(sys.executable)          # the programs run `python3 -I`: this Python

ENV = {"TINYGUY_CORE": str(CORE), "TINYGUY_CONFIG": str(CONFIG), "TINYGUY_PLUGINS_STATE": str(STATE),
       "TINYGUY_PLUGINS_DIR": str(PLUGINS), "TINYGUY_PROJECTS_D": str(TMP / "projects.d"),
       "TINYGUY_GROUPS_D": str(TMP / "groups.d"), "TINYGUY_CATALOG_D": str(TMP / "catalog.d"), "TINYGUY_CATALOG_GROUPS_D": str(TMP / "catalog-groups.d"),
       "TINYGUY_LISTS_DIR": str(LISTS), "TINYGUY_MACHINE_CONFIG": str(TMP / "none.toml"),
       "HOME": str(HOME), "PATH": f"{BIN}:{os.environ.get('PATH', '/usr/bin:/bin')}"}
os.environ.update(ENV)
sys.path[:0] = [str(PLUGIN / "lib"), str(CORE / "lib")]

CONFIG.write_text('domain = "example.com"\n\n[agents]\ncodex = true\n\n[plugins]\non = ["fix-errors"]\n')
STATE.write_text(json.dumps({"installed": {"fix-errors": {"version": "1.0.0", "commit": "0" * 40,
                                                          "source": "file:///tests", "path": "fix-errors"}},
                             "settings": {}}))

NOW = 1_765_300_000.0

# A PHP application's errors as Tiny Guy 0.18.25 lists them (newest first).
PHP = {"copy": "web", "declared": True, "read_bytes": 2 * 1024 * 1024, "since": None,
       "sources": ["storage/logs/laravel.log", "service php"], "count": 14, "notes": [],
       "groups": [
           {"source": "service php", "format": "php-fpm", "count": 2, "first_seen": NOW - 900, "last_seen": NOW - 60,
            "level": "warning", "message": "Warning: Undefined array key \"total\" in /var/www/html/app/Cart.php on line 12",
            "detail": []},
           {"source": "service php", "format": "php-fpm", "count": 9, "first_seen": NOW - 3000, "last_seen": NOW - 240,
            "level": "fatal",
            "message": "Fatal error: Uncaught RuntimeException: Payment gateway timeout for order 1042 in /var/www/html/app/Payments.php:3",
            "detail": ["Stack trace:",
                       "#0 /var/www/html/vendor/guzzlehttp/guzzle/src/Client.php(187): GuzzleHttp\\Client->send()",
                       "#1 /var/www/html/app/Payments.php(3): GuzzleHttp\\Client->post()",
                       "#2 [internal function]: App\\Payments->charge()",
                       "#3 /var/www/html/vendor/laravel/framework/src/Pipeline.php(52): call_user_func()",
                       "#4 /var/www/html/app/Checkout.php(41): App\\Payments->charge()",
                       "#5 /var/www/html/app/Http/Controllers/CheckoutController.php(18): App\\Checkout->run()",
                       "#6 /var/www/html/app/Http/Kernel.php(9): handle()",
                       "#7 /var/www/html/public/index.php(55): Kernel->handle()",
                       "#8 /var/www/html/public/index.php(70): run()",
                       "#9 {main}",
                       "  thrown in /var/www/html/app/Payments.php on line 3"]},
           {"source": "storage/logs/laravel.log", "format": "plain", "count": 3, "first_seen": None, "last_seen": None,
            "level": "error", "message": "local.ERROR: SQLSTATE[42S02]: Base table or view not found: 1146 Table 'app.orders'",
            "detail": ["[stacktrace]", "#0 /var/www/html/vendor/laravel/framework/src/Connection.php(760): run()",
                       "#1 /var/www/html/app/Orders.php(22): select()"]},
       ]}

# A Python traceback (plain format).
PY = {"copy": "api", "declared": True, "read_bytes": 2 * 1024 * 1024, "since": None, "sources": ["logs/app.log"],
      "count": 1, "notes": ["service worker: the site hasn't been started yet"],
      "groups": [{"source": "logs/app.log", "format": "plain", "count": 1, "first_seen": NOW - 10, "last_seen": NOW - 10,
                  "level": "error", "message": "KeyError: 'sku'",
                  "detail": ["Traceback (most recent call last):",
                             '  File "/usr/lib/python3.12/site-packages/flask/app.py", line 880, in full_dispatch_request',
                             "    rv = self.dispatch_request()",
                             '  File "/app/api/views.py", line 31, in order',
                             "    item = lookup(payload)",
                             '  File "/app/api/catalog.py", line 8, in lookup',
                             "    return CATALOG[payload['sku']]"]}]}


def errors(copy: str, res: dict | None) -> None:
    """What `dev errors <copy> --json` prints (None: a copy with no [errors] table)."""
    f = ERRORS / f"{copy}.json"
    if res is None:
        f.unlink(missing_ok=True)
    else:
        f.write_text(json.dumps(res))


def args(copy: str) -> str:
    """The arguments the fake dev got for <copy>."""
    return (ERRORS / f"{copy}.args").read_text().strip()
