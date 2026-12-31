from src.exercises.push_up.viewpoint_detectors.base import (
    PushUpViewpointCandidate,
    PushUpViewpointFeatures,
    normalize_score,
)


class DiagonalViewpointDetector(PushUpViewpointCandidate):
    def score(self, features: PushUpViewpointFeatures) -> float:
        orientation = normalize_score(
            1.0 - abs(features.horizontal_ratio - 0.50) / 0.35
        )
        consistency = normalize_score(
            1.0 - features.pair_consistency / 0.42
        )
        return orientation * consistency
