import unittest
from unittest.mock import patch

import numpy as np

from src.pose import CONFIG, Observation
from src.retrain_v3 import (OUT, assert_split, load_frozen, marked, rank,
                            related_videos, samples, score_many, scored_frames, verify_replay)
from src.server import create_app
from src.storage import rows, safe
from src.train import SPLIT, connected_people


def clip(name, label):
    return dict(video_id=name, subject_id=name, relative_path=name, label=label, duration_s=7.0,
                onset_s=3.0 if label == "Fall" else None,
                impact_s=3.8 if label == "Fall" else None,
                negative=[] if label == "Fall" else [[0.2, 6.8]])


def sequence(dropout=False):
    result = []
    for i in range(70):
        xy = np.tile([100., 100. + i/3, 1.], (17, 1))
        xy[11:13, 1] += 50
        # Giả lập mất dấu người đúng lúc ngã.
        if dropout and 30 <= i <= 40:
            xy[:, 2] = 0
        result.append(Observation(i / 10, 200, 300, xy))
    return result


class Constant:
    def predict_proba(self, x):
        return np.tile([.2, .8], (len(x), 1))


class TrialTests(unittest.TestCase):
    def status(self, app):
        client = app.test_client()
        with client.session_transaction() as session:
            session.update(login_id="v3-test", user={"id":"v3-test"})
        response = client.get("/api/status")
        self.assertEqual(response.status_code, 200)
        return response.get_json()

    def test_review_never_assigns_ambiguous_fall_as_adl(self):
        r = dict(expected_label="Fall")
        self.assertIsNone(marked(r, ["unclear"], None)[0])
        with self.assertRaises(ValueError):
            marked(r, ["adl"], None)

    def test_weights_equalize_classes_and_clips(self):
        clips = [clip("a","Fall"), clip("b","No_Fall"), clip("c","No_Fall")]
        _, y, w, counts = samples(clips, {k:sequence(k=="b") for k in "abc"}, CONFIG)
        self.assertAlmostEqual(w[y==0].sum(), w[y==1].sum())
        n = counts[1]["No_Fall"]
        self.assertGreater(n, 0)
        self.assertAlmostEqual(w[y==0][:n].sum(), w[y==0][n:].sum())

    def test_threshold_search_replays_exactly_and_keeps_missed_falls(self):
        clips = [clip("a", "Fall"), clip("b", "No_Fall")]
        cache = {"a":sequence(True), "b":sequence()}
        frames = scored_frames(clips, CONFIG, cache)
        # Đối chiếu kết quả tìm ngưỡng với việc phát lại ở từng ngưỡng.
        for threshold, result in zip([.6, .99], score_many(clips, frames, CONFIG, Constant(), [.6, .99])):
            verify_replay(clips, cache, CONFIG, Constant(), threshold, result)
            self.assertEqual(result["events"], 1)
            self.assertEqual(result["missed"], 1)

    def test_budget_precedes_recall(self):
        # Cấu hình ít báo sai được ưu tiên dù phát hiện ít ca hơn.
        safe_choice = dict(false_per_hour=0, false_alarms=0, detected=1, other_unmatched=0,
                           median_latency_s=.5, threshold=.4)
        self.assertLess(rank(safe_choice), rank(dict(safe_choice, detected=5, false_per_hour=10)))

    def test_v3_never_silently_falls_back_to_pilot(self):
        with patch("src.retrain_v3.load_frozen", side_effect=ValueError("not ready")):
            app = create_app(start_sweeper=False, model_version="v3")
            self.assertFalse(self.status(app)["ready"])

    @unittest.skipUnless((OUT/"classifier.json").exists(), "Train v3 first")
    def test_locked_model_no_leakage_and_web_status(self):
        info, _, clips = load_frozen()
        related = related_videos()
        assert_split(clips, related)
        groups = connected_people(related)
        previous = rows(SPLIT) + rows(safe("reports/pilot_01/split.csv"))
        known = {groups[c["subject_id"]] for c in previous}
        old_test = {groups[c["subject_id"]] for c in previous if c["split"] == "test"}
        for c in clips:
            group = groups[c["subject_id"]]
            self.assertNotIn(group, old_test)
            if c["split"] == "test":
                self.assertNotIn(group, known)
        app = create_app(start_sweeper=False, model_version="v3")
        status = self.status(app)
        self.assertTrue(status["ready"])
        self.assertEqual(status["model_id"], info["model_id"])
