"""Read-only preferences for interactive sessions."""

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

from .keys import KeyMap
from .model import VIEWS
from .theme import THEME_NAMES


@dataclass(frozen=True)
class Preferences:
    keys: KeyMap = field(default_factory=KeyMap)
    theme: str = "default"
    start_view: str = "all"
    show_completed: bool = False


def parse(data: dict) -> Preferences:
    unknown = data.keys() - {"start_view", "show_completed", "theme", "keys"}
    if unknown:
        raise ValueError(f"Unknown setting: {sorted(unknown)[0]}")
    theme = data.get("theme", "default")
    if theme not in THEME_NAMES:
        raise ValueError(f"theme must be one of {', '.join(THEME_NAMES)}")
    view = data.get("start_view", "all")
    if not isinstance(view, str) or view not in VIEWS:
        raise ValueError(f"start_view must be one of {', '.join(VIEWS)}")
    completed = data.get("show_completed", False)
    if not isinstance(completed, bool):
        raise ValueError("show_completed must be true or false")
    return Preferences(
        keys=KeyMap.from_config(data.get("keys", {})),
        theme=theme,
        start_view=view,
        show_completed=completed,
    )


def load(path: Optional[str] = None) -> Preferences:
    source = Path(path).expanduser() if path else Path.home() / ".config/reminders/config.toml"
    try:
        with source.open("rb") as stream:
            return parse(tomllib.load(stream))
    except FileNotFoundError as exc:
        if path:
            raise ValueError(f"Config file not found: {source}") from exc
        return Preferences()
    except (OSError, ValueError) as exc:
        raise ValueError(f"{source}: {exc}") from exc
