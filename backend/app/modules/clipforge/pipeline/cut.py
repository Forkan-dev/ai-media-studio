"""A clip's cut: start..end of the source, minus the parts the human removed. Every step after the cut gate
plays only the kept parts, joined; `to_output` turns a second of the source into a second of the joined video."""
from dataclasses import dataclass

from pydantic import BaseModel, Field

MIN_REMOVAL = 0.3  # seconds: a shorter removed part is a slip of the mouse


class Removal(BaseModel):
    start: float = Field(ge=0)  # seconds in the source video
    end: float = Field(gt=0)


@dataclass(frozen=True)
class Cut:
    start: float
    end: float
    removed: tuple[tuple[float, float], ...] = ()  # in time order, not overlapping, inside start..end

    @classmethod
    def of(cls, start: float, end: float, removals: list[Removal]) -> "Cut":
        """The removed parts inside start..end, overlapping ones joined (parts outside a moved cut are left out)."""
        merged: list[tuple[float, float]] = []
        for a, b in sorted((max(start, r.start), min(end, r.end)) for r in removals):
            if b <= a:
                continue
            if merged and a <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
            else:
                merged.append((a, b))
        return cls(start, end, tuple(merged))

    @property
    def kept(self) -> list[tuple[float, float]]:
        """The parts that stay, in source seconds."""
        out, at = [], self.start
        for a, b in self.removed:
            if a > at:
                out.append((at, a))
            at = b
        if self.end > at:
            out.append((at, self.end))
        return out

    @property
    def length(self) -> float:
        return round(sum(b - a for a, b in self.kept), 2)

    def covers(self, t: float) -> bool:
        """A source second that is in the joined video."""
        return any(a <= t <= b for a, b in self.kept)

    def to_output(self, t: float) -> float:
        """Seconds into the joined video of source second `t` (inside a removed part: where it was cut)."""
        out = 0.0
        for a, b in self.kept:
            if t <= a:
                break
            out += min(t, b) - a
        return round(out, 2)

    def select(self) -> str | None:
        """FFmpeg expression, true for the kept parts (`t` from the cut's start); None when nothing is removed."""
        if not self.removed:
            return None
        return "+".join(f"gte(t,{a - self.start:.3f})*lt(t,{b - self.start:.3f})" for a, b in self.kept)
