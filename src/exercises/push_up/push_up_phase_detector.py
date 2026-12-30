from src.exercises.base.phase import ExercisePhase
from src.exercises.base.phase_detector import PhaseDetector
from src.exercises.push_up.phase.push_up_phase_algorithm import PushUpPhaseAlgorithm
from src.exercises.push_up.phase.elbow_angle_calculator import ElbowAngleCalculator
from src.models.viewpoint import Viewpoint


class PushUpPhaseDetector(PhaseDetector):
    PHASES = {
        PushUpPhaseAlgorithm.READY: ExercisePhase("ready", "Исходное положение"),
        PushUpPhaseAlgorithm.DESCENT: ExercisePhase("descent", "Опускание"),
        PushUpPhaseAlgorithm.BOTTOM: ExercisePhase("bottom", "Нижняя точка"),
        PushUpPhaseAlgorithm.ASCENT: ExercisePhase("ascent", "Подъём"),
    }

    def __init__(self, clock=None, config=None):
        self._algorithm = PushUpPhaseAlgorithm(clock=clock, config=config)
        self._legacy_angle = ElbowAngleCalculator()

    @property
    def algorithm(self):
        return self._algorithm

    def update_angle(self, angle, posture_valid=True):
        phase = self._algorithm.update(
            angle,
            posture_valid=posture_valid,
        )
        if phase == PushUpPhaseAlgorithm.NO_POSE:
            return None
        return self.PHASES.get(phase)

    def update(self, landmarks) -> ExercisePhase | None:
        angle = self._legacy_angle.calculate(
            landmarks,
            viewpoint=Viewpoint.SIDE,
        )
        return self.update_angle(angle)

    def reset(self):
        self._algorithm.reset()
