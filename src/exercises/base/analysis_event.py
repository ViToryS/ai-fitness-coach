from dataclasses import dataclass

from src.exercises.base.phase import ExercisePhase
from src.models.viewpoint import Viewpoint


@dataclass(frozen=True)
class PhaseChanged:
    phase: ExercisePhase


@dataclass(frozen=True)
class ViewpointChanged:
    viewpoint: Viewpoint
    count: int


@dataclass(frozen=True)
class SessionStatusChanged:
    message: str
    state: str
    countdown: int


@dataclass(frozen=True)
class TechniqueErrorDetected:
    code: str
    message: str
    phase: str
    viewpoint: str
    value: float
    unit: str


@dataclass(frozen=True)
class TechniqueErrorCleared:
    code: str


AnalysisEvent = (
    PhaseChanged
    | ViewpointChanged
    | SessionStatusChanged
    | TechniqueErrorDetected
    | TechniqueErrorCleared
)