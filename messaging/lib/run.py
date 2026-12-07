"""The messaging plugin's entry point: `python3 -I run.py tell|ask|reply|read|handle ...`.

python3 -I puts nothing from the environment on sys.path, so this adds exactly two folders:
this one (the plugin's own package, tgmessaging) and Tiny Guy's lib/ (for
tinyguy.pluginapi, the only Tiny Guy module the plugin uses): $TINYGUY_CORE/lib, or
/opt/tinyguy/core/lib.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CORE = os.environ.get("TINYGUY_CORE") or "/opt/tinyguy/core"
sys.path[:0] = [HERE, os.path.join(CORE, "lib")]


def main() -> int:
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    if what == "handle":
        from tgmessaging import handle
        return handle.main()
    from tgmessaging import tell
    return tell.main(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
