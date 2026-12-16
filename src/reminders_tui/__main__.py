"""A terminal view of Apple Reminders."""

from concurrent.futures import ThreadPoolExecutor

from . import cli
from .service import ReminderService


def main():
    parser = cli.parser()
    args = parser.parse_args()
    backend = None
    try:
        if args.command:
            if args.config is not None or args.theme is not None:
                parser.error("--config and --theme apply only to the interactive app")
        else:
            from .config import load

            preferences = load(args.config)
            if args.theme is not None:
                from dataclasses import replace

                from .theme import THEME_NAMES

                if args.theme not in THEME_NAMES:
                    parser.error(f"--theme must be one of {', '.join(THEME_NAMES)}")
                preferences = replace(preferences, theme=args.theme)
        if args.demo:
            from .demo import DemoBackend

            backend = DemoBackend()
        else:
            from .macos import Reminders

            backend = Reminders()
        if args.command:
            cli.run(args, ReminderService(backend))
            return
        import curses as c

        from .theme import ESCAPE_MS
        from .ui import App

        c.set_escdelay(ESCAPE_MS)
        with ThreadPoolExecutor(max_workers=1) as pool:
            c.wrapper(
                lambda screen: App(screen, backend, None if args.demo else pool, preferences).run()
            )
    except KeyboardInterrupt:
        raise SystemExit(130) from None
    except ImportError as exc:
        if exc.name == "tomli":
            parser.error("Python 3.9 and 3.10 need tomli. Reinstall the project dependencies.")
        parser.error(f"{exc}. Install pyobjc-framework-EventKit or use --demo.")
    except (ValueError, RuntimeError, PermissionError) as exc:
        parser.exit(1, f"reminders: {exc}\n")
    finally:
        if backend:
            backend.close()


if __name__ == "__main__":
    main()
