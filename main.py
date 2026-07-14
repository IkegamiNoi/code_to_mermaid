





from __future__ import annotations

import sys


def main() -> int:
    argv = sys.argv[1:]
    if argv:
        from src.ui.cli import main as cli_main

        return cli_main(argv)
    from src.ui.gui import main as gui_main

    return gui_main()


if __name__ == "__main__":
    raise SystemExit(main())
