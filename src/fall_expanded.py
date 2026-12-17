"""Causal expanded fall and stroke-collapse monitor paired with v4-motion."""
from collections import deque

from .inference import FALL_WARNING, NO_PERSON


class ExpandedFallMonitor:
    """Extends v4-motion with causal detection for slow slumps and occluded collapses."""

    def __init__(self, base_classifier, cfg):
        self.base_classifier = getattr(base_classifier, "classifier", base_classifier)
        self.cfg = cfg
        self.med_streak = 0
        self.slump_window = deque(maxlen=8)
        self.pending_slump = None
        self.upright_history = deque(maxlen=30)
        self.recent_drop_peak = None
        self.down_since = None

    def reset(self):
        """Reset temporal state on target switch or prolonged absence."""
        self.med_streak = 0
        self.slump_window.clear()
        self.pending_slump = None
        self.upright_history.clear()
        self.recent_drop_peak = None
        self.down_since = None

    def _trigger(self, engine, step_result, t: float, score: float):
        engine.last_alarm = t
        engine.active = True
        engine.below_since = None
        engine.state = FALL_WARNING
        step_result["alarm"] = True
        step_result["state"] = FALL_WARNING
        prev_score = step_result.get("score")
        step_result["score"] = max(float(prev_score) if prev_score is not None else 0.0, float(score))
        self.med_streak = 0
        self.slump_window.clear()
        self.pending_slump = None
        self.down_since = None

    def evaluate(self, engine, step_result: dict, activity: str | None, box: list[float] | None) -> tuple[bool, str | None]:
        """Evaluate causal expanded fall cues on top of Engine.step output."""
        t = step_result["t"]
        cooldown_s = float(engine.cfg["cooldown_s"])

        if step_result["alarm"]:
            self.slump_window.clear()
            self.pending_slump = None
            self.med_streak = 0
            self.down_since = None
            return True, "Té ngã nhanh"

        if step_result["state"] == NO_PERSON:
            self.reset()
            return False, None

        f = step_result.get("features")
        raw_p = None
        ang_end = None
        if f is not None and self.base_classifier is not None and len(f) >= 17:
            raw_p = float(self.base_classifier.predict_proba(f[None])[0, 1])
            drop400 = float(f[13])
            desc = float(f[16])
            sh_drop = float(f[1])
            ang_end = float(f[7]) * 90.0

            if raw_p >= 0.70:
                prev_peak = (
                    self.recent_drop_peak[1]
                    if (self.recent_drop_peak is not None and t - self.recent_drop_peak[0] <= 3.0)
                    else 0.0
                )
                self.recent_drop_peak = (t, max(raw_p, prev_peak))

            # Path B1: medium-speed angled collapse (rejects upright sitting).
            if raw_p >= 0.88 and drop400 >= 0.20 and desc >= 0.32 and ang_end >= 32.0:
                self.med_streak += 1
            else:
                self.med_streak = 0

            if self.med_streak >= 2 and (t - engine.last_alarm >= cooldown_s) and not engine.active:
                self._trigger(engine, step_result, t, raw_p)
                return True, "Ngã / khuỵu đột ngột"

            # Path B2: sustained stroke slump with non-recovery confirmation.
            slump_ok = raw_p >= 0.85 and ang_end >= 55.0 and sh_drop >= 0.35 and desc >= 0.22
            self.slump_window.append((t, raw_p, slump_ok))
            if sum(1 for _, _, ok in self.slump_window if ok) >= 5:
                peak_p = max(rp for _, rp, _ in self.slump_window)
                if peak_p >= 0.94 and self.pending_slump is None:
                    self.pending_slump = {"t": t, "peak_p": peak_p}

        if self.pending_slump is not None:
            if activity == "Đứng" or (ang_end is not None and ang_end < 30.0):
                self.pending_slump = None
            elif t - self.pending_slump["t"] >= 0.6:
                if (t - engine.last_alarm >= cooldown_s) and not engine.active:
                    peak_p = self.pending_slump["peak_p"]
                    self.slump_window.clear()
                    self._trigger(engine, step_result, t, peak_p)
                    return True, "Gục / trượt ngã chậm"

        # Path C: upright-to-floor collapse fallback when impact frames are partially occluded.
        if box is not None:
            bw = box[2] - box[0]
            bh = box[3] - box[1]
            top_y = box[1]
            if activity == "Đứng" and bh > 1.25 * max(bw, 1e-6):
                self.upright_history.append((t, bh, top_y))
                self.down_since = None
            elif activity == "Nằm" or bw > 1.25 * max(bh, 1e-6):
                dropped_from_upright = any(
                    (t - prev_t <= 3.5) and (top_y - prev_top_y >= 0.38 * prev_bh)
                    for prev_t, prev_bh, prev_top_y in self.upright_history
                )
                has_recent_drop = (
                    self.recent_drop_peak is not None
                    and (t - self.recent_drop_peak[0] <= 3.0)
                    and self.recent_drop_peak[1] >= 0.70
                )
                if dropped_from_upright and has_recent_drop:
                    if self.down_since is None:
                        self.down_since = t
                    if (
                        (t - self.down_since >= 1.0)
                        and (t - engine.last_alarm >= cooldown_s)
                        and not engine.active
                    ):
                        score = self.recent_drop_peak[1]
                        self._trigger(engine, step_result, t, score)
                        return True, "Ngã nằm bất động"
                else:
                    self.down_since = None
            else:
                self.down_since = None

        return False, None
