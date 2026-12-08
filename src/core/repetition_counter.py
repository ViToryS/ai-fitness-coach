from dataclasses import dataclass
from typing import Optional


@dataclass
class RepetitionState:
    reps: int = 0
    sets: int = 0
    target_reps: int = 10
    target_sets: int = 3
    event: Optional[str] = None   # "rep" | "set" | None
    last_phase: Optional[str] = None
    in_rep: bool = False


class RepetitionCounter:
    """Считает повторы и подходы по кодам фаз."""

    def __init__(self, target_reps: int = 10, target_sets: int = 3):
        self.target_reps = target_reps
        self.target_sets = target_sets
        self.reset()

    def reset(self):
        self.reps = 0
        self.sets = 0
        self.in_rep = False
        self.last_phase = None

    def update(self, phase_code: Optional[str]) -> RepetitionState:
        event = None

        if phase_code is None:
            return self._state(None)

        if phase_code == "descent":
            self.in_rep = True

        if phase_code == "complete" and self.in_rep:
            self.in_rep = False
            self.reps += 1
            event = "rep"

            if self.reps >= self.target_reps:
                self.sets += 1
                self.reps = 0
                event = "set"

        self.last_phase = phase_code
        return self._state(event)

    def _state(self, event: Optional[str]) -> RepetitionState:
        return RepetitionState(
            reps=self.reps,
            sets=self.sets,
            target_reps=self.target_reps,
            target_sets=self.target_sets,
            event=event,
            last_phase=self.last_phase,
            in_rep=self.in_rep,
        )
