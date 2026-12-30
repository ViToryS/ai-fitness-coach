import time

ARMS = {
    "upper_arms": [(11, 13), (12, 14)],
    "forearms": [(13, 15), (14, 16)],
}

PARTS = {
    "neck": [(11, 7), (12, 8)],
    "torso": [(11, 23), (12, 24), (11, 12), (23, 24)],
    "upper_arms": ARMS["upper_arms"],
    "forearms": ARMS["forearms"],
    "arms": ARMS["upper_arms"] + ARMS["forearms"],
    "thighs": [(23, 25), (24, 26)],
    "shins": [(25, 27), (26, 28)],
    "legs": [(23, 25), (25, 27), (24, 26), (26, 28)],
    "feet": [(27, 29), (29, 31), (27, 31), (28, 30), (30, 32), (28, 32)],
    "left_leg": [(23, 25), (25, 27)],
    "right_leg": [(24, 26), (26, 28)],
    "front_leg": [(23, 25), (25, 27), (24, 26), (26, 28)],
    "rear_leg": [(23, 25), (25, 27), (24, 26), (26, 28)],
}


class SkeletonHighlighter:

    MIN_VISIBLE_SEC = 1.0

    def __init__(self, rules, clock=None):
        self._clock = clock or time.monotonic
        self._parts = {
            rule["code"]: tuple(rule.get("highlight", ())) for rule in rules
        }
        self._active = {}

    def detected(self, code, aliases=None):
        aliases = aliases or {}
        segments = set()

        for part in self._parts.get(code, ()):
            segments.update(PARTS.get(aliases.get(part, part), ()))

        self._active[code] = {
            "segments": segments,
            "since": self._clock(),
            "cleared": False,
        }

    def cleared(self, code):
        if code in self._active:
            self._active[code]["cleared"] = True

    def segments(self) -> set:
        now = self._clock()
        result = set()

        for code, item in list(self._active.items()):
            if item["cleared"] and now - item["since"] >= self.MIN_VISIBLE_SEC:
                del self._active[code]
                continue

            result.update(item["segments"])

        return result
