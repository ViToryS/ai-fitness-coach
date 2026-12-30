from collections import Counter, deque

from src.exercises.base.viewpoint_detector import ViewpointDetector
from src.exercises.push_up.viewpoint_detectors.base import (
    extract_push_up_features,
)
from src.exercises.push_up.viewpoint_detectors.diagonal import (
    DiagonalViewpointDetector,
)
from src.exercises.push_up.viewpoint_detectors.front import (
    FrontViewpointDetector,
)
from src.exercises.push_up.viewpoint_detectors.side import (
    SideViewpointDetector,
)
from src.models.viewpoint import Viewpoint, ViewpointResult


class PushUpViewpointDetector(ViewpointDetector):
    """Устойчивое определение ракурса по нескольким геометрическим признакам."""

    HISTORY_SIZE = 9
    REQUIRED_VOTES = 6
    MIN_SCORE = 0.35
    MIN_SCORE_DIFFERENCE = 0.12

    def __init__(self):
        self._detectors = {
            Viewpoint.FRONT: FrontViewpointDetector(),
            Viewpoint.SIDE: SideViewpointDetector(),
            Viewpoint.DIAGONAL: DiagonalViewpointDetector(),
        }
        self._history = deque(maxlen=self.HISTORY_SIZE)

    def update(self, landmarks, frame_shape) -> ViewpointResult:
        features = extract_push_up_features(landmarks, frame_shape)
        if features is None:
            self._history.append(Viewpoint.UNKNOWN)
            return ViewpointResult(Viewpoint.UNKNOWN, 0.0)

        scores = {
            viewpoint: detector.score(features)
            for viewpoint, detector in self._detectors.items()
        }
        ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
        best_viewpoint, best_score = ranked[0]
        second_score = ranked[1][1]

        if (
            best_score < self.MIN_SCORE
            or best_score - second_score < self.MIN_SCORE_DIFFERENCE
        ):
            self._history.append(Viewpoint.UNKNOWN)
            return ViewpointResult(Viewpoint.UNKNOWN, 0.0)

        self._history.append(best_viewpoint)
        viewpoint, count = Counter(self._history).most_common(1)[0]

        if viewpoint == Viewpoint.UNKNOWN or count < self.REQUIRED_VOTES:
            return ViewpointResult(Viewpoint.UNKNOWN, 0.0)

        return ViewpointResult(
            viewpoint=viewpoint,
            confidence=float(count / len(self._history)),
        )

    def reset(self):
        self._history.clear()
