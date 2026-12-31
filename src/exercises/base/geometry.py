import numpy as np


def to_points(landmarks):
    if landmarks is None:
        return None

    points = np.asarray(landmarks, dtype=np.float64)

    if points.ndim != 2 or points.shape[0] < 33 or points.shape[1] < 4:
        return None

    return points


def to_pixels(points, frame_shape):
    height, width = frame_shape[:2]
    return points[:, :2] * np.array([width, height], dtype=np.float64)


def visibility(points, indices):
    joints = points[list(indices), :4]

    if not np.all(np.isfinite(joints)):
        return 0.0

    return float(np.min(joints[:, 3]))


def joint_angle(first, vertex, last):
    a = first - vertex
    b = last - vertex
    denominator = float(np.linalg.norm(a) * np.linalg.norm(b))

    if denominator <= 1e-8:
        return None

    cosine = float(np.dot(a, b) / denominator)
    return float(np.degrees(np.arccos(np.clip(cosine, -1.0, 1.0))))
