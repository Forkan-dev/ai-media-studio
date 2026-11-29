"""One step of a pipeline. Add a step = add a Stage class; the pipeline service does not change."""
from abc import ABC, abstractmethod
from pathlib import Path

NOTES_FILE = "notes.txt"  # the human's redo instructions, used for one run only


class Stage[Ctx](ABC):
    """`Ctx` is what the module's stages need (Studio: brand, topic, ...; ClipForge: source, clip, ...)."""
    name: str
    gate: bool = False  # pause for human approval after this stage
    redo_clean: tuple[str, ...] = ()  # file patterns deleted before a redo, so they are made again
    outputs: tuple[str, ...] = ()  # files this stage makes; deleted when an earlier step is reopened

    @abstractmethod
    def run(self, ctx: Ctx) -> list[str]:
        """Do the work, write the output files. Returns flags for the human (never stops the item)."""

    def has_result(self, folder: Path) -> bool:
        """True if the stage's main output (its first output pattern) exists."""
        return bool(self.outputs) and any(folder.glob(self.outputs[0]))

    def run_action(self, ctx: Ctx, action: dict) -> None:
        """A small change requested at the gate (e.g. redraw one image). Stages that offer one override this."""
        raise ValueError(f"The {self.name} step has no action {action.get('type')}")
