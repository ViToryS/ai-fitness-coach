from src.exercises.base.phase import ExercisePhase
from src.exercises.base.phase_detector import PhaseDetector
from src.exercises.squat.phase.knee_angle_calculator import (
    KneeAngleCalculator,
)
from src.exercises.squat.phase.squat_phase_algorithm import (
    SquatPhaseAlgorithm,
)


class SquatPhaseDetector(PhaseDetector):
    """Адаптер алгоритма приседаний для общей архитектуры упражнений.

    Основной вход — update_angle(angle): угол колена считает сессия
    (по 3D world landmarks, как требует профиль). Метод update(landmarks)
    оставлен для совместимости и использует старый 2D-угол.
    """

    PHASES = {
        SquatPhaseAlgorithm.READY: ExercisePhase(
            "ready", "Исходное положение"
        ),
        SquatPhaseAlgorithm.DESCENT: ExercisePhase(
            "descent", "Опускание"
        ),
        SquatPhaseAlgorithm.BOTTOM: ExercisePhase(
            "bottom", "Нижняя точка"
        ),
        SquatPhaseAlgorithm.ASCENT: ExercisePhase(
            "ascent", "Подъём"
        ),
    }

    def __init__(self, clock=None, config=None):
        self._algorithm = SquatPhaseAlgorithm(
            clock=clock,
            config=config,
        )
        self._legacy_angle = KneeAngleCalculator()
    @property
    def algorithm(self) -> SquatPhaseAlgorithm:
        return self._algorithm

    def update_angle(self, angle) -> ExercisePhase | None:
        phase = self._algorithm.update(angle)

        if phase == SquatPhaseAlgorithm.NO_POSE:
            return None

        return self.PHASES.get(phase)

    def update(self, landmarks) -> ExercisePhase | None:
        angle = (
            self._legacy_angle.calculate(landmarks)
            if landmarks is not None
            else None
        )

        return self.update_angle(angle)

    def reset(self):
        self._algorithm.reset()