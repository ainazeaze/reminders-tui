"""Read-only preferences for interactive sessions."""

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

from .model import VIEWS


@dataclass(frozen=True)
class Preferences:
    start_view: str = "all"
    show_completed: bool = False


def parse(data: dict) -> Preferences:
    unknown = data.keys() - {"start_view", "show_completed"}
    if unknown:
        raise ValueError(f"Unknown setting: {sorted(unknown)[0]}")
    view = data.get("start_view", "all")
    if not isinstance(view, str) or view not in VIEWS:
        raise ValueError(f"start_view must be one of {', '.join(VIEWS)}")
    completed = data.get("show_completed", False)
    if not isinstance(completed, bool):
        raise ValueError("show_completed must be true or false")
    return Preferences(start_view=view, show_completed=completed)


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
