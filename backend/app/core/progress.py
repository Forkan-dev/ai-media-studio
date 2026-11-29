"""Live progress: long steps call report("Writing draft 1") so the UI can show what is happening.
replace=True updates the last line instead of adding one (a counter like "Downloading · 42%")."""
from typing import Protocol


class Report(Protocol):
    def __call__(self, line: str, replace: bool = False) -> None: ...


def noop(_: str, replace: bool = False) -> None:
    """Default when nobody listens (CLI, tests)."""
