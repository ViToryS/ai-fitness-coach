from __future__ import annotations

import argparse
import json
import math
import platform
import sys
import time
import zipfile
from collections import Counter
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.core.pose_estimator import PoseEstimator
from src.core.skeleton_visualizer import draw_skeleton
from src.exercises.squat.squat_session_analyzer import SquatSessionAnalyzer
from src.exercises.squat.viewpoint_detectors.base import extract_squat_features


def clean(value, depth=0):
    if depth > 5:
        return str(value)
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, (float, np.floating)):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.ndarray):
        return clean(value.tolist(), depth + 1)
    if isinstance(value, dict):
        return {str(k): clean(v, depth + 1) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [clean(v, depth + 1) for v in value]
    if hasattr(value, "value"):
        return clean(value.value, depth + 1)
    if hasattr(value, "__dict__"):
        return {
            k: clean(v, depth + 1)
            for k, v in vars(value).items()
            if not k.startswith("__")
        }
    return str(value)


def knee_angle(points, hip, knee, ankle, threshold):
    if points is None:
        return None
    points = np.asarray(points)
    if points.ndim != 2 or points.shape[0] < 29 or points.shape[1] < 4:
        return None
    joints = points[[hip, knee, ankle]]
    if not np.all(np.isfinite(joints)) or float(np.min(joints[:, 3])) < threshold:
        return None
    a, b, c = joints[:, :2]
    ba, bc = a - b, c - b
    denominator = float(np.linalg.norm(ba) * np.linalg.norm(bc))
    if denominator < 1e-6:
        return None
    cosine = float(np.clip(np.dot(ba, bc) / denominator, -1.0, 1.0))
    return float(np.degrees(np.arccos(cosine)))


def phase_state(analyzer):
    algorithm = getattr(analyzer.phase_detector, "_algorithm", None)
    if algorithm is None:
        return {}
    state = algorithm.debug_state()
    state["signal_angle_3d"] = getattr(analyzer, "last_signal_angle", None)
    return state

def counter_state(analyzer):
    counter = analyzer.repetition_counter
    return {
        "count": counter.count,
        "stage": counter._stage,
        "lost_since": counter._lost_since,
        "return_since": counter._return_since,
        "regression_since": counter._regression_since,
        "incomplete_return_since": counter._incomplete_return_since,
    }


def session_state(analyzer):
    return {
        "is_ready": analyzer.is_ready,
        "ready_since": analyzer.ready_since,
        "viewpoint": getattr(analyzer.viewpoint, "name", str(analyzer.viewpoint)),
        "viewpoint_label": getattr(analyzer.viewpoint, "value", str(analyzer.viewpoint)),
        "viewpoint_count": analyzer.viewpoint_count,
        "last_phase": clean(analyzer.last_phase),
        "last_status": clean(analyzer.last_status),
    }


def trace_resets(analyzer):
    calls = []
    targets = [
        (analyzer.viewpoint_detector, "reset", "viewpoint_detector"),
        (analyzer.phase_detector, "reset", "phase_detector"),
        (analyzer.repetition_counter, "reset_current", "repetition_counter"),
        (analyzer.depth_analyzer, "reset", "depth_analyzer"),
    ]
    algorithm = getattr(analyzer.phase_detector, "_algorithm", None)
    if algorithm is not None:
        targets.append((algorithm, "reset", "phase_algorithm"))
    for instance, method_name, component in targets:
        original = getattr(instance, method_name)
        def make_wrapper(original_method, component_name, name):
            def wrapped(*args, **kwargs):
                result = original_method(*args, **kwargs)
                calls.append({
                    "component": component_name,
                    "method": name,
                    "time_monotonic": time.monotonic(),
                })
                return result
            return wrapped
        setattr(instance, method_name, make_wrapper(original, component, method_name))
    return calls



def open_camera(camera_index):
    backends = [
        ("DirectShow", cv2.CAP_DSHOW),
        ("Media Foundation", cv2.CAP_MSMF),
        ("Automatic", cv2.CAP_ANY),
    ]

    for backend_name, backend in backends:
        print(f"Пробую камеру {camera_index}: {backend_name}")

        capture = cv2.VideoCapture(camera_index, backend)

        if not capture.isOpened():
            capture.release()
            continue

        capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        for attempt in range(10):
            ret, frame = capture.read()

            if ret and frame is not None:
                print(
                    f"Камера открыта: {backend_name}, "
                    f"размер {frame.shape[1]}x{frame.shape[0]}"
                )
                return capture

            time.sleep(0.2)

        capture.release()

    raise RuntimeError(
        f"Не удалось получить изображение с камеры {camera_index}. "
        "Проверены DirectShow, Media Foundation и Automatic."
    )



def main():
    parser = argparse.ArgumentParser(description="Подробная диагностика приседаний с веб-камеры.")
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--output", default="")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--no-video", action="store_true")
    args = parser.parse_args()

    label = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = Path(args.output) if args.output else PROJECT_ROOT / "experiments" / "results"
    output_dir.mkdir(parents=True, exist_ok=True)
    telemetry_path = output_dir / f"squat_live_{label}.jsonl"
    summary_path = output_dir / f"squat_live_{label}_summary.json"
    video_path = output_dir / f"squat_live_{label}.mp4"

    cap = open_camera(args.camera)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, args.width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, args.height)
    ok, frame = cap.read()
    if not ok or frame is None:
        cap.release()
        raise RuntimeError("Камера открылась, но не удалось получить кадр.")

    height, width = frame.shape[:2]
    fps = cap.get(cv2.CAP_PROP_FPS)
    if not math.isfinite(fps) or fps <= 0:
        fps = 30.0

    writer = None
    if not args.no_video:
        writer = cv2.VideoWriter(
            str(video_path),
            cv2.VideoWriter_fourcc(*"mp4v"),
            fps,
            (width, height),
        )
        if not writer.isOpened():
            cap.release()
            raise RuntimeError("Не удалось создать диагностическое видео.")

    pose = None
    frames = 0
    missing_pose = 0
    phase_counts = Counter()
    phase_transitions = []
    viewpoint_transitions = []
    status_transitions = []
    error_events = []
    last_phase = None
    last_viewpoint = None
    last_status = None
    max_repetitions = 0
    started_at = datetime.now().astimezone().isoformat()
    started = time.monotonic()

    print("Диагностика запущена. Выполните несколько приседаний.")
    print("Нажмите Q в окне видео для завершения.")
    print(f"Телеметрия будет записана в: {telemetry_path}")

    try:
        pose = PoseEstimator(smoothing_alpha=0.8)
        analyzer = SquatSessionAnalyzer()
        reset_calls = trace_resets(analyzer)
        viewpoint_result_holder = {"last": None}
        original_viewpoint_update = analyzer.viewpoint_detector.update

        def traced_viewpoint_update(points, frame_shape):
            result = original_viewpoint_update(points, frame_shape)
            viewpoint_result_holder["last"] = result
            return result

        analyzer.viewpoint_detector.update = traced_viewpoint_update

        metadata = {
            "record_type": "metadata",
            "started_at": started_at,
            "camera_index": args.camera,
            "camera_resolution": [width, height],
            "camera_fps_reported": fps,
            "pose_estimator": "PoseEstimator(smoothing_alpha=0.8)",
            "analyzer": "SquatSessionAnalyzer",
            "python_version": sys.version,
            "opencv_version": cv2.__version__,
            "numpy_version": np.__version__,
            "video_saved": writer is not None,
            "landmarks_note": "Записываются все 33 сглаженные точки и world landmarks, если MediaPipe их вернул.",
        }

        with telemetry_path.open("w", encoding="utf-8") as log:
            log.write(json.dumps(metadata, ensure_ascii=False) + "\n")

            while True:
                frame_started = time.monotonic()
                elapsed = frame_started - started
                timestamp_ms = time.monotonic_ns() // 1_000_000
                landmarks = pose.process_frame(frame, timestamp_ms)
                world = pose.get_world_landmarks()
                analyzer.set_world_landmarks(world)

                before_session = session_state(analyzer)
                before_phase = phase_state(analyzer)
                before_counter = counter_state(analyzer)

                features = extract_squat_features(landmarks, frame.shape) if landmarks is not None else None
                viewpoint_scores = {}
                if features is not None:
                    for viewpoint, candidate in analyzer.viewpoint_detector._detectors.items():
                        viewpoint_scores[viewpoint.name] = candidate.score(features)

                viewpoint_result_holder["last"] = None
                events = analyzer.update(landmarks, frame.shape)

                after_session = session_state(analyzer)
                after_phase = phase_state(analyzer)
                after_counter = counter_state(analyzer)
                current_phase = after_phase.get("phase")
                current_viewpoint = after_session["viewpoint"]
                current_status = analyzer.last_status

                if landmarks is None:
                    missing_pose += 1
                if current_phase is not None:
                    phase_counts[str(current_phase)] += 1

                if current_phase != last_phase:
                    phase_transitions.append({
                        "frame": frames,
                        "time_sec": round(elapsed, 4),
                        "from": last_phase,
                        "to": current_phase,
                    })
                    last_phase = current_phase

                if current_viewpoint != last_viewpoint:
                    viewpoint_transitions.append({
                        "frame": frames,
                        "time_sec": round(elapsed, 4),
                        "from": last_viewpoint,
                        "to": current_viewpoint,
                        "history": [getattr(v, "name", str(v)) for v in analyzer.viewpoint_detector._history],
                    })
                    last_viewpoint = current_viewpoint

                if current_status != last_status:
                    status_transitions.append({
                        "frame": frames,
                        "time_sec": round(elapsed, 4),
                        "status": clean(current_status),
                    })
                    last_status = current_status

                max_repetitions = max(max_repetitions, int(after_counter.get("count") or 0))
                frame_events = []
                for event in events:
                    event_data = {"event_type": type(event).__name__}
                    if hasattr(event, "__dict__"):
                        event_data.update(clean(vars(event)))
                    frame_events.append(event_data)
                    if type(event).__name__ in ("TechniqueErrorDetected", "TechniqueErrorCleared"):
                        error_events.append({"frame": frames, "time_sec": round(elapsed, 4), **event_data})

                threshold = analyzer.angle_calculator.visibility_threshold
                left_angle = knee_angle(landmarks, 23, 25, 27, threshold)
                right_angle = knee_angle(landmarks, 24, 26, 28, threshold)
                mean_angle = analyzer.angle_calculator.calculate(landmarks) if landmarks is not None else None
                depth = analyzer.depth_analyzer
                frame_reset_calls = list(reset_calls)
                reset_calls.clear()

                record = {
                    "record_type": "frame",
                    "frame": frames,
                    "time_sec": round(elapsed, 6),
                    "processing_duration_sec": round(time.monotonic() - frame_started, 6),
                    "frame_shape": list(frame.shape),
                    "pose_detected": landmarks is not None,
                    "landmarks_2d": clean(landmarks),
                    "landmarks_world": clean(world),
                    "landmark_visibility": clean(landmarks[:, 3]) if landmarks is not None else None,
                    "knee_angles": {"left": left_angle, "right": right_angle, "mean_used_by_analyzer": mean_angle},
                    "viewpoint": {
                        "detector_result": clean(viewpoint_result_holder["last"]),
                        "selected": after_session["viewpoint"],
                        "selected_label": after_session["viewpoint_label"],
                        "count": after_session["viewpoint_count"],
                        "features": clean(features),
                        "candidate_scores": clean(viewpoint_scores),
                        "history": [getattr(v, "name", str(v)) for v in analyzer.viewpoint_detector._history],
                    },
                    "session_before": before_session,
                    "session_after": after_session,
                    "phase_before": before_phase,
                    "phase_after": after_phase,
                    "repetition_counter_before": before_counter,
                    "repetition_counter_after": after_counter,
                    "depth_analyzer": {
                        "active": getattr(depth, "_active", None),
                        "outside_since": getattr(depth, "_outside_since", None),
                        "calculator_viewpoint": getattr(depth, "_calculator_viewpoint", None),
                    },
                    "reset_calls": clean(frame_reset_calls),
                    "events": frame_events,
                    "status": clean(current_status),
                }
                log.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
                log.flush()

                display = frame.copy()
                if landmarks is not None:
                    display = draw_skeleton(display, landmarks, visibility_threshold=0.6)
                angle_text = f"{mean_angle:.1f}" if mean_angle is not None else "N/A"
                lines = [
                    f"Phase: {current_phase or 'NO_PHASE'}",
                    f"Viewpoint: {after_session['viewpoint_label']}",
                    f"Knee angle: {angle_text}",
                    f"Reps: {after_counter.get('count', 0)} | {'READY' if after_session['is_ready'] else 'WAITING'}",
                    f"Pose: {'OK' if landmarks is not None else 'LOST'}",
                ]
                for index, line in enumerate(lines):
                    cv2.putText(display, line, (15, 30 + index * 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2, cv2.LINE_AA)
                if writer is not None:
                    writer.write(display)
                cv2.imshow("Squat diagnostics - press Q to stop", display)
                frames += 1

                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
                ok, next_frame = cap.read()
                if not ok or next_frame is None:
                    break
                frame = next_frame

        summary = {
            "record_type": "summary",
            "started_at": started_at,
            "finished_at": datetime.now().astimezone().isoformat(),
            "duration_sec": round(time.monotonic() - started, 3),
            "frames": frames,
            "frames_without_pose": missing_pose,
            "pose_loss_percent": round(missing_pose / frames * 100, 2) if frames else 0.0,
            "phase_frame_counts": dict(phase_counts),
            "phase_transitions": phase_transitions,
            "viewpoint_transitions": viewpoint_transitions,
            "status_transitions": status_transitions,
            "technique_error_events": error_events,
            "maximum_repetition_count": max_repetitions,
            "telemetry_file": str(telemetry_path),
            "repetitions": clean(analyzer.repetition_counter.repetitions),
            "video_file": str(video_path) if writer is not None else None,
        }
        summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

        archive_path = output_dir / f"squat_live_{label}_diagnostics.zip"
        with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.write(telemetry_path, telemetry_path.name)
            archive.write(summary_path, summary_path.name)
            if writer is not None:
                archive.write(video_path, video_path.name)

        print("\nЗапись завершена.")
        print(f"Кадров: {frames}; потеря позы: {missing_pose}; переходов фаз: {len(phase_transitions)}")
        print(f"Смен ракурса: {len(viewpoint_transitions)}; максимальный счётчик: {max_repetitions}")
        print(f"Телеметрия: {telemetry_path}")
        print(f"Сводка: {summary_path}")
        print(f"Архив для Dropbox: {archive_path}")
        if writer is not None:
            print(f"Видео: {video_path}")

    finally:
        if pose is not None:
            pose.close()
        if writer is not None:
            writer.release()
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
