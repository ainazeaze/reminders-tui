<h1 align="center">
  <img src="docs/assets/title.svg" alt="Reminders TUI" width="680">
</h1>

<p align="center">Manage Apple Reminders from your Mac’s terminal with keyboard shortcuts, color themes, and live sync.</p>

![Catppuccin demo showing seven sample reminders, colored lists, due dates, and notes for the selected reminder](docs/assets/demo.png)

Try the demo without accessing your reminders.

```sh
reminders --demo --theme catppuccin
```

Press `c` to include completed reminders as shown above. Run `reminders`
to open your own lists.

## Command line

Run `reminders` without arguments for the interactive app. Use a command
for a single operation. Add `--demo` to try any command with fresh sample
data. Demo changes last for one invocation.

```sh
reminders list
reminders list -l Work --all --json
reminders today
reminders overdue
reminders search "meeting"
reminders add "Buy milk tomorrow at 5pm" -l Home
reminders add "Send invoice" --due "next Friday at noon"
reminders add "Plan tomorrow" --literal
reminders done "<full ID from the first column>"
```

Queries show open reminders by default. Use `--all` with list, today or
search to include completed items. Today includes overdue reminders.
Shell search matches a case-insensitive substring. Each query accepts
`-l` or `--list` with a list name or ID. Add uses the default list unless
you specify one. If names collide, use the list ID from JSON.

Quick add recognizes a trailing date in English. Use today, tomorrow,
next Friday (or another weekday), in 3 days, in 2 weeks, or YYYY-MM-DD.
Optionally append a local time such as 17:00, at 5pm, noon or midnight.
Other wording stays in the title. Use `--literal` to skip parsing or
`--due` to supply a separate date and keep the whole title.

Every command accepts `--json` and prints an array, including for a single
write. Each entry contains the reminder ID, list ID (`list`), list name
(`list_name`), title, notes, due date, completion flag (`done`), priority,
alert and repeat settings. Errors go to stderr with a nonzero exit code.
Use the full reminder ID for `done`. It never uses the row position.

## Installation

Requires macOS, Python 3.9+ with curses, and a UTF-8 terminal. Live sync
uses PyObjC and EventKit.

The install commands below create a symlink from `~/.local/bin/reminders` to the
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

## Personalization

Try a theme without saving preferences or accessing Apple Reminders.

```sh
reminders --demo --theme catppuccin
reminders --demo --theme gruvbox
reminders --demo --theme tokyo-night
reminders --demo --theme nord
```

The `default` palette keeps your terminal colors. The four named themes use
a dark background in 256-color terminals. In eight-color terminals they
keep the terminal background and approximate the accents. Native list
colors are still shown when possible.

The TUI reads `~/.config/reminders/config.toml` at startup. Without a file it
opens All reminders with completed tasks hidden. To preview the
[example configuration](config.example.toml) from a checkout, run
`reminders --demo --config config.example.toml`. To install the example
without overwriting an existing file, run

```sh
mkdir -p ~/.config/reminders
cp -n config.example.toml ~/.config/reminders/config.toml
```

A minimal example opens Today, includes completed tasks and binds two
shortcuts to details.

```toml
theme = "nord"
start_view = "today"
show_completed = true

[keys]
details = ["v", "i"]
delete = "d"
```

- `start_view` accepts `all`, `today`, `scheduled`, `overdue`, or `completed`.
- `--config PATH` selects a file for one launch. `--theme NAME` overrides its
  palette. Shell subcommands ignore the preferences file.
- Each entry in `[keys]` replaces all shortcuts for that action. Use one
  character, a two-character sequence, or a list of alternatives. Letter
  case matters. Named keys are Up, Down, Left, Right, Tab, Shift-Tab,
  Enter, Esc and Space. See the example file for every action.
- The first shortcut appears in hints. Press the help key to see all
  bindings or advance to the next page. Text editors and choice dialogs
  retain their own controls.
- Duplicate bindings and ambiguous prefixes (such as `g` and `gg`) produce
  a startup error with the file path. Press Esc to cancel a pending
  sequence, or wait one second for it to expire. If sync changes which
  reminder is selected between keystrokes, the sequence is canceled.

## Default shortcuts

| Keys | Action |
| --- | --- |
| ↑ ↓ or j k | Move vertically in the focused pane |
| ← or h | Focus lists |
| →, l or Enter | Focus reminders |
| gg / G | Jump to the first or last item in the focused pane, or top/bottom of details |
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
| dd | Request deletion of the selected task. Type yes and press Enter to confirm |
| r / ? / q | Refresh / help / quit |

Press / to preview fuzzy matches while typing. For example, `cffbn` matches
“Pick up coffee beans”. Enter keeps the filter. Esc cancels an edit or
clears an applied filter.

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

The date field accepts the same date phrases as the CLI. For a reminder
with a named time zone, the task list shows local time while details and
editing use the original zone. Postponing preserves the original wall time.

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
  Apple Reminders. Relative alerts tied to a separate start date count
  as custom. Change those dates in Apple Reminders so you can review
  the alert time too.

Demo mode previews the settings in memory. It doesn't send alerts or
generate new occurrences.

## Sync

Python uses EventKit through PyObjC. The app reloads after writes and
receives native notifications when the store changes. Apple manages account
and iCloud sync. There is no separate database. Press `r` by default to
refresh manually. After an error, the footer shows your refresh shortcut first.

Before editing or deleting, the app re-reads the reminder and compares
it with the version you opened. If another device changed it, refresh,
review the updated task, then reapply your edit. This check cannot
detect an update that arrives between the final read and write.

Saves run in the background. Navigation remains available while a save is
pending. Wait for it to finish before making another edit or quitting.
If the terminal shrinks during editing, resize it to resume the draft.

## Source layout

- `reminders` launches the checkout from any directory.
- `src/reminders_tui/__main__.py` handles startup and terminal setup.
- `src/reminders_tui/cli.py` handles shell commands and JSON output.
- `src/reminders_tui/dates.py` handles shared date parsing, display and scheduling.
- `src/reminders_tui/ui.py` handles navigation, edits and synchronization.
- `src/reminders_tui/editors.py` handles choices and multiline note editing.
- `src/reminders_tui/layout.py` draws the panes, progress bar and shortcuts.
- `src/reminders_tui/model.py` defines typed records, filters and ranking.
- `src/reminders_tui/config.py` loads and validates TUI preferences.
- `src/reminders_tui/keys.py` defines commands and shortcut descriptions.
- `src/reminders_tui/theme.py` manages terminal colors and layout thresholds.
- `src/reminders_tui/service.py` coordinates writes and checks persisted results.
- `src/reminders_tui/demo.py` supplies the in-memory backend.
- `src/reminders_tui/macos.py` uses EventKit to read and update Reminders.
- `pyproject.toml` defines the package and command for Python installers.

## Development

From the repository root with the virtual environment created above, run

```sh
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/python -m unittest
.venv/bin/ruff check
.venv/bin/ruff format --check
.venv/bin/ty check
```

The automated tests use sample data and mocks for writes. They do not
create, update or delete personal reminders.
