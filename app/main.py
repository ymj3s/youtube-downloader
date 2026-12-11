"""실행 시작점.

  python -m app.main            → GUI 실행
  python -m app.main URL [옵션] → 터미널 버전 실행 (app.cli와 같음)
"""

import sys


def main() -> int:
    if len(sys.argv) > 1:
        from .cli import main as cli_main
        return cli_main()
    from .ui.main_window import run
    run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
