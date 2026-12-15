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
At 80 columns and 14 rows the lists and reminders appear side by side.
In smaller windows, use ← and → to switch between them. At 19 rows or
more, a details preview appears below the task list while Tasks has focus.
Focusing Lists hides the preview and gives the task list the full height.
List colors use the closest available terminal palette colors.

| Keys | Action |
| --- | --- |
| ↑ ↓ or j k | Move vertically in the focused pane |
| ← | Focus lists |
| → or Enter | Focus reminders |
| Tab or Shift-Tab | Cycle views and lists |
| a / e | Add or edit a title and due date |
| p | Set priority to None, Low (!), Medium (!!), or High (!!!) |
| n | Edit multiline notes. Enter adds a line, Ctrl-G saves, Esc cancels |
| s | Postpone by one day or one week |
| b | Set or clear an alert relative to the due time |
| t | Repeat daily, weekly, monthly, or never |
| Space | Complete or reopen |
| i | Expand details when Tasks has focus. Scroll with ↑ ↓ and close with Esc or i |
| c | Show or hide completed items outside Completed and Overdue |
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

Adding in a list saves there. Smart views use your default list. Today
and Scheduled pre-fill today's date. A new task may be outside the current
filter.

- **Today** includes overdue reminders. The progress bar counts completed
  tasks out of all tasks due today, independent of filters or search.
- **Scheduled** shows reminders with a due date.
- **Overdue** shows unfinished reminders past their due time. All-day
  reminders become overdue the following day.
- **Completed** shows finished reminders. Press Space to reopen one.

The task list uses relative dates. Details show the exact date and time.
EventKit does not expose
Apple's flags, so this app leaves them untouched.

## Scheduling

Select a task with → and use ↑ or ↓ to choose a menu option. Press Enter
to apply it or Esc to cancel. Press `i` to review the saved settings.

- **Postpone** shifts the original due date and keeps its local time. If
  there is no date, the shift starts from today. Check the preview for
  overdue tasks, which may still be overdue after a shift.
- **Alerts** require a timed due date. Choose the due time, 15 minutes,
  one hour, or one day before it. macOS controls notification delivery.
- **Repeat** requires a date. Set it after creating a reminder with `a`.
  Apple Reminders manages future occurrences.
- Turn off alerts before removing the time and turn off repeat before
  clearing a recurring task's date. Edit custom alert or repeat rules in
  Apple Reminders. The TUI leaves those rules intact.

Demo mode previews the settings in memory. It doesn't send alerts or
generate new occurrences.

## Sync

Python uses EventKit through PyObjC. The app reloads after writes and
receives native notifications when the store changes. Apple manages account
and iCloud sync. There is no separate database. Press `r` to refresh manually.

## Source layout

- `reminders` launches the checkout from any directory.
- `src/reminders_tui/__main__.py` handles arguments and terminal setup.
- `src/reminders_tui/ui.py` handles navigation, edits and synchronization.
- `src/reminders_tui/editors.py` handles choices and multiline note editing.
- `src/reminders_tui/layout.py` draws the panes, progress bar and shortcuts.
- `src/reminders_tui/model.py` handles dates, filters, sorting and demo data.
- `src/reminders_tui/macos.py` uses EventKit to read and update Reminders.
- `pyproject.toml` defines the package and command for Python installers.

Run offline tests with `.venv/bin/python -m unittest`.
