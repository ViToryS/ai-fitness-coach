from src.core.repetition_counter import RepetitionCounter
from src.feedback.audio_feedback import AudioFeedback
from src.feedback.voice_announcer import VoiceAnnouncer
from src.feedback.visual_feedback import VisualFeedback


class FeedbackManager:

    def __init__(self, profile: dict, announcer: VoiceAnnouncer):
        reps = profile.get("repetitions", {})
        fb = profile.get("feedback", {})

        self.counter = RepetitionCounter(
            target_reps=reps.get("target_reps", 10),
            target_sets=reps.get("target_sets", 3),
        )
        self.announce_every = max(1, reps.get("announce_every", 1))
        self.visual = VisualFeedback(
            min_depth_angle=fb.get("min_depth_angle", 110.0),
            max_torso_lean=fb.get("max_torso_lean", 35.0),
            knee_tracking_threshold=fb.get("knee_tracking_threshold", 0.12),
        )
        self.audio = AudioFeedback(announcer)

    def process(self, frame, landmarks, phase_code):
        issues = self.visual.analyze(landmarks, phase_code)
        frame = self.visual.draw(frame, landmarks, issues)

        state = self.counter.update(phase_code)

        if state.event == "rep":
            if state.reps % self.announce_every == 0:
                self.audio.rep(state.reps, state.target_reps)
        elif state.event == "set":
            self.audio.set_done(state.sets, state.target_sets)

        if issues:
            self.audio.error(issues[0].message)
        else:
            self.audio.clear_error()

        return frame, state, issues