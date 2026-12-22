from src.exercises.base.phase import ExercisePhase
from src.exercises.base.phase_detector import PhaseDetector
from src.exercises.plank.phase.plank_angle_calculator import (
    PlankAngleCalculator,
)
from src.exercises.plank.phase.plank_phase_algorithm import (
    PlankPhaseAlgorithm,
)


class PlankPhaseDetector(PhaseDetector):
    PHASES = {
        PlankPhaseAlgorithm.READY: ExercisePhase(
            "ready",
            "Исходное положение",
        ),
        PlankPhaseAlgorithm.HOLD: ExercisePhase(
            "hold",
            "Удержание планки",
        ),
        PlankPhaseAlgorithm.NO_POSE: ExercisePhase(
            "no_pose",
            "Поза не обнаружена",
        ),
    }

    def __init__(self):
        self._calculator = PlankAngleCalculator()
        self._algorithm = PlankPhaseAlgorithm()

    def update(self, landmarks, frame_shape=None) -> ExercisePhase | None:
        metrics = self._calculator.calculate(landmarks, frame_shape)
        phase = self._algorithm.update(metrics)
        return self.PHASES.get(phase)

    def reset(self):
        self._algorithm.reset()
