"""The issues plugin's entry point: `python3 -I run.py <tg-issue's arguments>`.

python3 -I puts nothing from the environment on sys.path, so this adds exactly one folder:
this one (the plugin's own package, tgissues). The plugin uses nothing from Tiny Guy's code.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    from tgissues import cli
    return cli.main(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
