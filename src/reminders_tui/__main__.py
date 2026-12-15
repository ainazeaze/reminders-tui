"""A terminal view of Apple Reminders."""
import argparse
import curses as c
from concurrent.futures import ThreadPoolExecutor

from .ui import App


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo",action="store_true",help="use sample reminders in memory")
    args = parser.parse_args()
    backend = None
    if not args.demo:
        try:
            from .macos import Reminders
        except ImportError as exc:
            parser.error(f"{exc}. Install pyobjc-framework-EventKit or use --demo.")
        backend = Reminders()
    c.set_escdelay(30)
    with ThreadPoolExecutor(max_workers=1) as pool:
        try:
            c.wrapper(lambda screen: App(screen,backend,pool).run())
        except KeyboardInterrupt:
            pass
        finally:
            if backend:
                backend.close()


if __name__ == "__main__":
    main()
