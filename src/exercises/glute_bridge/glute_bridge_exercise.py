from src.exercises.base.exercise import Exercise
from src.exercises.base.exercise_analyzer import ExerciseAnalyzer
from src.exercises.glute_bridge.glute_bridge_session_analyzer import (
    GluteBridgeSessionAnalyzer,
)
from src.models.viewpoint import Viewpoint


class GluteBridgeExercise(Exercise):

    @property
    def id(self) -> str:
        return "glute_bridge"

    @property
    def name(self) -> str:
        return "Ягодичный мостик"

    @property
    def description(self) -> str:
        return "Анализ техники выполнения ягодичного мостика."

    @property
    def supported_viewpoints(self) -> list[Viewpoint]:
        return [Viewpoint.SIDE, Viewpoint.DIAGONAL, Viewpoint.FRONT]

    @property
    def landmark_hold_threshold(self) -> float:
        return 0.4

    def create_analyzer(self) -> ExerciseAnalyzer:
        return ExerciseAnalyzer(analyzers=[GluteBridgeSessionAnalyzer()])
