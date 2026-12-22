from src.exercises.base.exercise import Exercise
from src.exercises.base.exercise_analyzer import ExerciseAnalyzer
from src.exercises.lunge.lunge_session_analyzer import LungeSessionAnalyzer
from src.models.viewpoint import Viewpoint


class LungeExercise(Exercise):

    @property
    def id(self) -> str:
        return "lunge"

    @property
    def name(self) -> str:
        return "Выпады"

    @property
    def description(self) -> str:
        return "Анализ техники выполнения выпадов."

    @property
    def supported_viewpoints(self) -> list[Viewpoint]:
        return [Viewpoint.SIDE, Viewpoint.FRONT, Viewpoint.DIAGONAL]

    @property
    def landmark_hold_threshold(self) -> float:
        return 0.3

    def create_analyzer(self) -> ExerciseAnalyzer:
        return ExerciseAnalyzer(analyzers=[LungeSessionAnalyzer()])
