
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.core.pose_estimator import MODEL_PATH, PoseEstimator
from src.exercises.squat.phase.joint_angle_calculator import (
    JointAngleCalculator,
)
from src.exercises.squat.phase.knee_angle_calculator import (
    KneeAngleCalculator,
)
from src.exercises.squat.phase.squat_phase_algorithm import (
    SquatPhaseAlgorithm,
)
from src.exercises.squat.squat_profile import SquatProfile
from src.exercises.squat.squat_viewpoint_detector import (
    SquatViewpointDetector,
)
from src.exercises.squat.viewpoint_detectors.base import (
    extract_squat_features,
)
from src.infra.profile_repository import ProfileRepository


VIEWPOINTS = ("front", "side", "diagonal")
SIDES = ("left", "right")

LABEL_KEYS = {
    ord("1"): "front",
    ord("2"): "side",
    ord("3"): "diagonal",
}

LABEL_NAMES = {
    "front": "Передний",
    "side": "Боковой",
    "diagonal": "Диагональный",
    "unknown": "Не определён",
}


def rounded(value, digits=3):
    if value is None:
        return None

    if not np.isfinite(value):
        return None

    return round(float(value), digits)


def create_calculators(profile, metric_definition):
    calculators = {}

    for viewpoint in VIEWPOINTS:
        calculators[viewpoint] = JointAngleCalculator(
            metric_definition=metric_definition,
            viewpoint_policy=profile.viewpoint_policy[
                "viewpoints"
            ][viewpoint],
            visibility_threshold=(
                profile.pose_requirements[
                    "required_landmarks_visibility_min"
                ]
            ),
        )

    return calculators


def create_phase_algorithms(profile, clock_state):
    clock = lambda: clock_state["time"]

    return {
        viewpoint: SquatPhaseAlgorithm(
            clock=clock,
            config=profile.phase_detection,
        )
        for viewpoint in VIEWPOINTS
    }


def calculate_side_data(
    calculator,
    world_landmarks,
    metric_definition,
):
    result = {}

    for side in SIDES:
        if world_landmarks is None:
            angle = None
            visibility = 0.0
        else:
            angle, visibility = calculator._calculate_side(
                world_landmarks,
                metric_definition["landmark_sets"][side],
            )

        result[f"{side}_angle_deg"] = rounded(angle)
        result[f"{side}_visibility"] = rounded(visibility)

    return result


def create_csv_columns():
    columns = [
        "expected_viewpoint",
        "frame",
        "time_sec",
        "pose_detected",
        "readiness_angle_2d",
        "detected_viewpoint",
        "detector_confidence",
        "torso_width_ratio",
        "torso_depth_ratio",
        "left_angle_deg",
        "left_visibility",
        "right_angle_deg",
        "right_visibility",
    ]

    for viewpoint in VIEWPOINTS:
        columns.extend([
            f"{viewpoint}_angle_deg",
            f"{viewpoint}_phase",
            f"{viewpoint}_baseline_deg",
            f"{viewpoint}_rep_min_deg",
            f"{viewpoint}_rep_amplitude_deg",
            f"{viewpoint}_rep_duration_sec",
            f"{viewpoint}_bottom_reached",
            f"{viewpoint}_rep_finished",
            f"{viewpoint}_rep_aborted",
        ])

    return columns


def draw_overlay(
    frame,
    expected_viewpoint,
    detected_viewpoint,
    confidence,
    row,
):
    lines = [
        (
            "Фактический ракурс: "
            f"{LABEL_NAMES.get(expected_viewpoint, 'Не указан')}"
        ),
        (
            "Распознанный ракурс: "
            f"{LABEL_NAMES.get(detected_viewpoint, 'Не определён')} "
            f"({confidence:.2f})"
        ),
        (
            "Левое колено: "
            f"{row.get('left_angle_deg')} "
            f"(видимость {row.get('left_visibility')})"
        ),
        (
            "Правое колено: "
            f"{row.get('right_angle_deg')} "
            f"(видимость {row.get('right_visibility')})"
        ),
    ]

    for viewpoint in VIEWPOINTS:
        lines.append(
            f"{viewpoint}: "
            f"угол={row.get(f'{viewpoint}_angle_deg')}, "
            f"фаза={row.get(f'{viewpoint}_phase')}, "
            f"минимум={row.get(f'{viewpoint}_rep_min_deg')}, "
            f"амплитуда={row.get(f'{viewpoint}_rep_amplitude_deg')}"
        )

    lines.extend([
        "1 - передний ракурс",
        "2 - боковой ракурс",
        "3 - диагональный ракурс",
        "Q / Esc - завершить",
    ])

    y = 28

    for line in lines:
        cv2.putText(
            frame,
            line,
            (15, y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (40, 240, 40),
            1,
            cv2.LINE_AA,
        )
        y += 25


def run_diagnostics(camera_index, output_dir, width, height):
    repository = ProfileRepository()

    profile = SquatProfile(
        repository.load_exercise_profile("squat")
    )

    catalog = repository.load_metric_catalog()

    metric_code = profile.pose_requirements[
        "phase_signal_metric"
    ]

    metric_definition = next(
        metric
        for metric in catalog["metrics"]
        if metric["code"] == metric_code
    )

    calculators = create_calculators(
        profile,
        metric_definition,
    )

    clock_state = {"time": 0.0}

    phase_algorithms = create_phase_algorithms(
        profile,
        clock_state,
    )

    readiness_calculator = KneeAngleCalculator(
        visibility_threshold=profile.readiness[
            "knee_angle_visibility_min"
        ]
    )

    viewpoint_detector = SquatViewpointDetector()

    model_path = PROJECT_ROOT / MODEL_PATH

    pose_estimator = PoseEstimator(
        model_path=model_path,
        visibility_threshold=0.6,
        smoothing_alpha=0.5,
    )

    if os.name == "nt":
        cap = cv2.VideoCapture(
            camera_index,
            cv2.CAP_DSHOW,
        )
    else:
        cap = cv2.VideoCapture(camera_index)

    if not cap.isOpened():
        pose_estimator.close()
        raise RuntimeError(
            f"Не удалось открыть веб-камеру с индексом {camera_index}."
        )

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)

    actual_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    actual_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    csv_path = output_dir / "squat_webcam_diagnostics.csv"
    json_path = output_dir / "squat_webcam_summary.json"

    columns = create_csv_columns()

    frame_index = 0
    pose_frames = 0
    expected_viewpoint = "front"

    angle_values = {
        viewpoint: []
        for viewpoint in VIEWPOINTS
    }

    repetitions = {
        viewpoint: []
        for viewpoint in VIEWPOINTS
    }

    aborted_repetitions = {
        viewpoint: 0
        for viewpoint in VIEWPOINTS
    }

    detected_viewpoints = Counter()

    start_time = time.monotonic()

    print()
    print("Диагностика приседаний через веб-камеру")
    print("----------------------------------------")
    print("1 - передний ракурс")
    print("2 - боковой ракурс")
    print("3 - диагональный ракурс")
    print("Q или Esc - завершить")
    print()
    print(
        f"Камера: {camera_index}, "
        f"разрешение: {actual_width}x{actual_height}"
    )
    print("Начальный фактический ракурс: передний")
    print()

    try:
        with csv_path.open(
            "w",
            newline="",
            encoding="utf-8-sig",
        ) as csv_file:

            writer = csv.DictWriter(
                csv_file,
                fieldnames=columns,
            )

            writer.writeheader()

            while True:
                success, frame = cap.read()

                if not success:
                    print("Не удалось получить кадр с камеры.")
                    break

                elapsed = time.monotonic() - start_time
                clock_state["time"] = elapsed

                timestamp_ms = int(elapsed * 1000)

                landmarks = pose_estimator.process_frame(
                    frame,
                    timestamp_ms=timestamp_ms,
                )

                world_landmarks = (
                    pose_estimator.get_world_landmarks()
                )

                row = {
                    "expected_viewpoint": expected_viewpoint,
                    "frame": frame_index,
                    "time_sec": rounded(elapsed),
                    "pose_detected": landmarks is not None,
                }

                if landmarks is None:
                    viewpoint_detector.reset()
                    detected_viewpoint = "unknown"
                    detector_confidence = 0.0
                    features = None
                else:
                    pose_frames += 1

                    detection = viewpoint_detector.update(
                        landmarks,
                        frame.shape,
                    )

                    detected_viewpoint = (
                        detection.viewpoint.name.lower()
                    )

                    detector_confidence = detection.confidence

                    detected_viewpoints[
                        detected_viewpoint
                    ] += 1

                    features = extract_squat_features(
                        landmarks,
                        frame.shape,
                    )

                row["detected_viewpoint"] = detected_viewpoint
                row["detector_confidence"] = rounded(
                    detector_confidence
                )

                if features is None:
                    row["torso_width_ratio"] = None
                    row["torso_depth_ratio"] = None
                else:
                    row["torso_width_ratio"] = rounded(
                        features.width_ratio
                    )
                    row["torso_depth_ratio"] = rounded(
                        features.depth_ratio
                    )

                readiness_angle = (
                    readiness_calculator.calculate(landmarks)
                    if landmarks is not None
                    else None
                )

                row["readiness_angle_2d"] = rounded(
                    readiness_angle
                )

                side_data = calculate_side_data(
                    calculators["front"],
                    world_landmarks,
                    metric_definition,
                )

                row.update(side_data)

                for viewpoint in VIEWPOINTS:
                    calculator = calculators[viewpoint]

                    angle = calculator.calculate(
                        world_landmarks
                    )

                    algorithm = phase_algorithms[viewpoint]

                    phase = algorithm.update(angle)

                    debug = algorithm.debug_state()

                    row[f"{viewpoint}_angle_deg"] = rounded(
                        angle
                    )

                    row[f"{viewpoint}_phase"] = phase

                    row[f"{viewpoint}_baseline_deg"] = rounded(
                        debug["baseline"]
                    )

                    row[f"{viewpoint}_rep_min_deg"] = rounded(
                        algorithm.rep_min_raw
                    )

                    row[
                        f"{viewpoint}_rep_amplitude_deg"
                    ] = rounded(
                        algorithm.rep_amplitude
                    )

                    row[
                        f"{viewpoint}_rep_duration_sec"
                    ] = rounded(
                        algorithm.rep_duration
                    )

                    row[
                        f"{viewpoint}_bottom_reached"
                    ] = algorithm.bottom_reached

                    row[
                        f"{viewpoint}_rep_finished"
                    ] = algorithm.rep_finished

                    row[
                        f"{viewpoint}_rep_aborted"
                    ] = algorithm.rep_aborted

                    if angle is not None:
                        angle_values[viewpoint].append(
                            float(angle)
                        )

                    if algorithm.rep_finished:
                        repetitions[viewpoint].append({
                            "time_sec": rounded(elapsed),
                            "expected_viewpoint": expected_viewpoint,
                            "min_angle": rounded(
                                algorithm.rep_min_raw
                            ),
                            "baseline": rounded(
                                debug["baseline"]
                            ),
                            "amplitude": rounded(
                                algorithm.rep_amplitude
                            ),
                            "duration_sec": rounded(
                                algorithm.rep_duration
                            ),
                        })

                    if algorithm.rep_aborted:
                        aborted_repetitions[viewpoint] += 1

                writer.writerow(row)
                csv_file.flush()

                display_frame = frame.copy()

                draw_overlay(
                    display_frame,
                    expected_viewpoint,
                    detected_viewpoint,
                    detector_confidence,
                    row,
                )

                cv2.imshow(
                    "Диагностика приседаний",
                    display_frame,
                )

                key = cv2.waitKey(1) & 0xFF

                if key in LABEL_KEYS:
                    expected_viewpoint = LABEL_KEYS[key]

                    print(
                        f"[{rounded(elapsed)} сек.] "
                        f"Установлен фактический ракурс: "
                        f"{expected_viewpoint}"
                    )

                elif key in (ord("q"), 27):
                    break

                frame_index += 1

    finally:
        cap.release()
        pose_estimator.close()
        cv2.destroyAllWindows()

    summary = {
        "camera_index": camera_index,
        "camera_resolution": {
            "width": actual_width,
            "height": actual_height,
        },
        "total_frames": frame_index,
        "frames_with_pose": pose_frames,
        "detected_viewpoints": dict(detected_viewpoints),
        "viewpoints": {},
    }

    for viewpoint in VIEWPOINTS:
        values = angle_values[viewpoint]

        median_angle = (
            float(np.median(values))
            if values
            else None
        )

        summary["viewpoints"][viewpoint] = {
            "median_knee_angle": rounded(median_angle),
            "completed_repetitions": len(
                repetitions[viewpoint]
            ),
            "aborted_repetitions": (
                aborted_repetitions[viewpoint]
            ),
            "repetitions": repetitions[viewpoint],
        }

    with json_path.open(
        "w",
        encoding="utf-8",
    ) as json_file:
        json.dump(
            summary,
            json_file,
            ensure_ascii=False,
            indent=2,
        )

    print()
    print("Диагностика завершена")
    print("----------------------")
    print(f"Кадров обработано: {frame_index}")
    print(f"Кадров с обнаруженной позой: {pose_frames}")
    print(
        "Распределение определённых ракурсов: "
        f"{dict(detected_viewpoints)}"
    )

    print()
    print("Результаты по вариантам расчёта:")

    for viewpoint in VIEWPOINTS:
        data = summary["viewpoints"][viewpoint]

        print(
            f"{viewpoint}: "
            f"медианный угол = {data['median_knee_angle']}, "
            f"завершено повторений = "
            f"{data['completed_repetitions']}, "
            f"отброшено = {data['aborted_repetitions']}"
        )

    print()
    print(f"CSV: {csv_path}")
    print(f"JSON: {json_path}")

    return csv_path, json_path


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Диагностика углов коленей и определения фаз "
            "приседания в реальном времени через веб-камеру."
        )
    )

    parser.add_argument(
        "--camera",
        type=int,
        default=0,
        help="Индекс веб-камеры. По умолчанию 0.",
    )

    parser.add_argument(
        "--width",
        type=int,
        default=1280,
        help="Желаемая ширина изображения.",
    )

    parser.add_argument(
        "--height",
        type=int,
        default=720,
        help="Желаемая высота изображения.",
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Папка для результатов диагностики.",
    )

    args = parser.parse_args()

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

    output_dir = (
        args.output_dir
        if args.output_dir is not None
        else PROJECT_ROOT
        / "diagnostics"
        / f"webcam_{timestamp}"
    )

    run_diagnostics(
        camera_index=args.camera,
        output_dir=output_dir,
        width=args.width,
        height=args.height,
    )


if __name__ == "__main__":
    main()
