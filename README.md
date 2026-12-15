# Reminders TUI

A color terminal interface for Apple Reminders on macOS. Requires Python 3.9+
with curses and a UTF-8 terminal. Live sync uses PyObjC and EventKit.

```sh
reminders --demo   # sample data, no access to Reminders
reminders            # live Apple Reminders
```

The command on this Mac is a symlink from `~/.local/bin/reminders` to the
checkout's launcher. Edits take effect at the next launch. Keep the checkout
in place or update the link if you move it.

For a new checkout, install the package and its dependencies
from the repository root, assuming `~/.local/bin` is on your PATH.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
mkdir -p "$HOME/.local/bin"
ln -s "$PWD/reminders" "$HOME/.local/bin/reminders"
```

Allow full Reminders access when macOS prompts you. If denied, enable access
in System Settings → Privacy & Security → Reminders, then restart the app.
Use at least 48 columns and 12 rows.
The list sidebar appears at 80 columns and 14 rows.

| Keys | Action |
| --- | --- |
| ↑ ↓ or j k | Move vertically in the focused pane |
| ← | Focus lists |
| → or Enter | Focus reminders |
| Tab or Shift-Tab | Cycle views and lists |
| a / e | Add or edit a title and due date |
| Space | Complete or reopen |
| c | Show or hide completed items |
| / or Esc | Search titles in the current view / clear search |
| d | Delete after typing yes and pressing Enter |
| r / ? / q | Refresh / help / quit |

The header shows which pane has focus. In an empty view, ↑ and ↓ navigate
lists automatically. Press → to select reminders in a populated view.

Press Enter after each field. Esc cancels and Ctrl-U clears the input.
Leave the date empty for a new unscheduled item, or enter `today`,
`tomorrow`, or `YYYY-MM-DD` with an optional local time like `tomorrow 09:30`.
To remove a due date, clear the date field with Ctrl-U and press Enter.
Midnight times display as 00:00. All-day reminders display only the date.

Adding in a list saves there. All reminders, Today and Scheduled use your
default list. Today includes overdue items. Scheduled shows every dated
reminder. Both date views pre-fill today's date. EventKit does not expose
Apple's flags, so this app leaves them untouched.

## Sync

Python uses EventKit through PyObjC. The app reloads after writes and
receives native notifications when the store changes. Apple manages account
and iCloud sync. There is no separate database. Press `r` to refresh manually.

## Source layout

- `reminders` launches the checkout from any directory.
- `src/reminders_tui/__main__.py` handles arguments and terminal setup.
- `src/reminders_tui/ui.py` draws the interface and handles keyboard input.
- `src/reminders_tui/model.py` handles dates, filters, sorting and demo data.
- `src/reminders_tui/macos.py` uses EventKit to read and update Reminders.
- `pyproject.toml` defines the package and command for Python installers.

Run offline tests with `.venv/bin/python -m unittest`.
