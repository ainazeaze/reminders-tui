"""Operations shared by the shell commands and the interactive UI."""

from typing import Optional, Protocol

from .model import Reminder, Snapshot, schedule_error


class ConflictError(RuntimeError):
    """The snapshot being edited is no longer current."""


def check_current(expected: Reminder, current: Optional[Reminder]) -> None:
    if current != expected:
        raise ConflictError("Reminder changed or was removed. Refresh before editing again.")


class Backend(Protocol):
    def catalog(self) -> Snapshot: ...
    def read(self, completed: bool = True, list_id: Optional[str] = None) -> Snapshot: ...
    def get(self, identifier: str) -> Optional[Reminder]: ...
    def save(self, action: str, expected: Optional[Reminder], fields: dict) -> Optional[str]: ...
    def poll(self) -> bool: ...
    def close(self) -> None: ...


class ReminderService:
    def __init__(self, backend: Backend):
        self.backend = backend

    def save(self, action: str, row: Optional[Reminder], **fields) -> Optional[Reminder]:
        if action not in ("add", "edit", "delete") or (action == "add") != (row is None):
            raise ValueError("Invalid reminder operation")
        if action == "add" and not fields.get("list"):
            raise ValueError("No default list available. Choose a list.")
        if "title" in fields and not fields["title"].strip():
            raise ValueError("A reminder needs a title")
        error = schedule_error(row or {}, fields)
        if error:
            raise ValueError(error)
        identifier = self.backend.save(action, row, fields)
        if action == "delete":
            return None
        # A successful commit may normalize fields. Never invent the result.
        saved = self.backend.get(identifier) if identifier else None
        if saved is None:
            raise RuntimeError(
                "Write succeeded but could not be verified. Check Reminders before retrying."
            )
        return saved

    def complete(self, identifier: str) -> Reminder:
        row = self.backend.get(identifier)
        if row is None:
            raise ValueError("Unknown ID. Use the full ID printed by reminders list.")
        if row["done"]:
            return row
        saved = self.save("edit", row, done=True)
        if not saved or not saved["done"]:
            raise RuntimeError("Completion could not be verified. Check Reminders.")
        return saved
