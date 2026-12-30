POINT_PHASES = {
    "BOTTOM": ("Нижняя точка", "Верхняя точка"),
}
POINT_ERROR_MIN_SHARE = 0.25

GRADES = (
    (85, "хорошо", "#62E6C4"),
    (60, "средне", "#FFD166"),
    (0, "плохо", "#FF8298"),
)


def grade(score):
    return next(
        (label, color)
        for threshold, label, color in GRADES
        if score >= threshold
    )


def repetition_score(samples, errors, point_rules, end_time) -> int:
    codes = {item["code"] for item in errors}

    if not codes:
        return 100

    continuous = codes - set(point_rules)
    point_phases = {point_rules[code] for code in codes if code in point_rules}
    total = 0.0
    bad = 0.0
    phase_time = {phase: 0.0 for phase in point_phases}

    for index, (started, phase, violating) in enumerate(samples):
        next_time = (
            samples[index + 1][0] if index + 1 < len(samples) else end_time
        )
        duration = max(next_time - started, 0.0)
        total += duration

        if continuous.intersection(violating):
            bad += duration

        for point_phase in point_phases:
            if phase in POINT_PHASES.get(point_phase, ()):
                phase_time[point_phase] += duration

    if total <= 0:
        share = POINT_ERROR_MIN_SHARE * len(point_phases)
    else:
        share = bad / total + sum(
            max(spent / total, POINT_ERROR_MIN_SHARE)
            for spent in phase_time.values()
        )

    return max(0, min(99, round(100 * (1 - share))))


def average_score(scores):
    values = [score for score in scores if score is not None]

    if not values:
        return None

    return round(sum(values) / len(values))


def hold_score(total_sec, correct_sec):
    if not total_sec:
        return None

    return round(100 * min(correct_sec, total_sec) / total_sec)
