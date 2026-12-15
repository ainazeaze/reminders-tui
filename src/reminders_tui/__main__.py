"""A terminal view of Apple Reminders."""
import curses as c
from concurrent.futures import ThreadPoolExecutor

from . import cli
from .ui import App


def main():
    parser = cli.parser()
    args = parser.parse_args()
    backend = None
    try:
        if not args.demo:
            from .macos import Reminders
            backend = Reminders()
        if args.command:
            cli.run(args, backend)
            return
        c.set_escdelay(30)
        with ThreadPoolExecutor(max_workers=1) as pool:
            c.wrapper(lambda screen: App(screen, backend, pool).run())
    except KeyboardInterrupt:
        raise SystemExit(130) from None
    except ImportError as exc:
        parser.error(f"{exc}. Install pyobjc-framework-EventKit or use --demo.")
    except (ValueError, RuntimeError, PermissionError) as exc:
        parser.exit(1, f"reminders: {exc}\n")
    finally:
        if backend:
            backend.close()


if __name__ == "__main__":
    main()
