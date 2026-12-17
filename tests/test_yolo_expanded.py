import io
import pathlib
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from src.fall_expanded import ExpandedFallMonitor
from src.inference import Body, Engine, FALL_WARNING, TRACKING
from src.motion_v4 import V4_SCHEMA
from src.pose import CONFIG, Observation
from src.posture import PostureSmoother, extended_posture, load_posture
from src.server import create_app
from src.storage import safe
from src.yolo_pose import TargetTracker, YoloPose, yolo_available


def _det(box, conf=0.9, pose_quality=0.85, points=None):
    x1, y1, x2, y2 = box
    area = max(0.0, (x2 - x1) * (y2 - y1))
    if points is None:
        points = np.tile([320.0, 240.0, 0.9], (17, 1)).astype(np.float32)
        points[[5, 6], :2] = [[300.0, 150.0], [340.0, 150.0]]
        points[[11, 12], :2] = [[305.0, 240.0], [335.0, 240.0]]
    return {
        "box": list(box),
        "conf": conf,
        "area": area,
        "pose_quality": pose_quality,
        "center": ((x1 + x2) / 2.0, (y1 + y2) / 2.0),
        "points": points,
    }


def _standing_obs(t=0.0, conf_left_sh=0.9, conf_right_sh=0.9, conf_left_hip=0.9, conf_right_hip=0.9,
                  conf_knees=0.9, conf_ankles=0.9):
    pts = np.tile([320.0, 200.0, 0.9], (17, 1)).astype(np.float32)
    pts[5] = [300.0, 120.0, conf_left_sh]
    pts[6] = [340.0, 120.0, conf_right_sh]
    pts[11] = [305.0, 210.0, conf_left_hip]
    pts[12] = [335.0, 210.0, conf_right_hip]
    pts[13] = [305.0, 300.0, conf_knees]
    pts[14] = [335.0, 300.0, conf_knees]
    pts[15] = [305.0, 390.0, conf_ankles]
    pts[16] = [335.0, 390.0, conf_ankles]
    return Observation(t, 640, 480, pts)


class YoloExpandedUnitTests(unittest.TestCase):
    def test_tracker_rejects_doorframe_and_locks_foreground(self):
        # Verify YoloPose filtering rejects low-keypoint doorframe false positive.
        class FakeTensor:
            def __init__(self, arr):
                self._arr = np.asarray(arr, dtype=np.float32)

            def cpu(self):
                return self

            def numpy(self):
                return self._arr

            def __getitem__(self, item):
                return FakeTensor(self._arr[item])

            def __len__(self):
                return len(self._arr)

        class FakeResult:
            def __init__(self):
                self.boxes = type("Boxes", (), {
                    "xyxy": FakeTensor([[510, 10, 635, 470], [220, 100, 380, 450]]),
                    "conf": FakeTensor([0.59, 0.90]),
                    "__len__": lambda s: 2,
                })()
                door_kp = np.zeros((17, 3), dtype=np.float32)
                door_kp[:, 2] = 0.04
                door_kp[0, 2] = 0.55
                person_kp = np.tile([300.0, 240.0, 0.88], (17, 1)).astype(np.float32)
                self.keypoints = type("Kpts", (), {"data": FakeTensor([door_kp, person_kp])})()

        yp = object.__new__(YoloPose)
        import threading
        yp.lock = threading.Lock()
        yp.model = type("M", (), {"predict": lambda *a, **kw: [FakeResult()]})()
        dets = yp.detect(Image.new("RGB", (640, 480)))
        self.assertEqual(len(dets), 1)
        self.assertAlmostEqual(dets[0]["conf"], 0.90, places=3)

        # Verify TargetTracker auto-switches from tiny distant bystander to foreground person after 3 frames.
        tracker = TargetTracker()
        bystander = _det([0.71, 0.06, 0.76, 0.19], conf=0.45, pose_quality=0.80)
        foreground = _det([0.45, 0.25, 0.68, 0.90], conf=0.88, pose_quality=0.85)

        _, m0 = tracker.update(0.0, 640, 480, [bystander])
        initial_id = m0["target_id"]
        self.assertFalse(m0["switched"])

        switched_seen = False
        for idx in range(1, 5):
            _, meta = tracker.update(idx * 0.1, 640, 480, [bystander, foreground])
            if meta["switched"]:
                switched_seen = True
                self.assertNotEqual(meta["target_id"], initial_id)
                fg_id = meta["target_id"]
        self.assertTrue(switched_seen)

        # Manual lock onto bystander should hold onto bystander even when foreground is larger.
        locked_id = tracker.lock_at(0.73, 0.12)
        self.assertEqual(locked_id, initial_id)
        for idx in range(5, 10):
            _, meta = tracker.update(idx * 0.1, 640, 480, [bystander, foreground])
            self.assertEqual(meta["target_id"], initial_id)
            self.assertTrue(meta["target"]["locked"])

        tracker.unlock()
        for idx in range(10, 15):
            _, meta = tracker.update(idx * 0.1, 640, 480, [bystander, foreground])
        self.assertEqual(meta["target_id"], fg_id)
        self.assertFalse(meta["target"]["locked"])

    def test_flexible_torso_handles_side_view_occlusion(self):
        # Occlude right shoulder (6) and left hip (11).
        obs = _standing_obs(0.0, conf_left_sh=0.85, conf_right_sh=0.05,
                            conf_left_hip=0.05, conf_right_hip=0.85)
        self.assertEqual(obs.state(0.23, flexible=False), "partial")
        self.assertEqual(obs.state(0.23, flexible=True), "visible")
        body = Body.from_pose(obs, 0.23, flexible=True)
        self.assertIsNotNone(body)

        eng_flex = Engine(dict(CONFIG, flexible_torso=True))
        res = eng_flex.step(obs)
        self.assertEqual(res["state"], TRACKING)

        eng_strict = Engine(dict(CONFIG, flexible_torso=False))
        res_strict = eng_strict.step(obs)
        self.assertNotEqual(res_strict["state"], TRACKING)

    def test_extended_posture_covers_occluded_ankles_and_overhead_lying(self):
        base = load_posture()
        self.assertIsNotNone(base)

        # Standing behind desk (ankles occluded -> base classifier returns None).
        obs_stand = _standing_obs(0.0, conf_ankles=0.0)
        self.assertIsNone(base(obs_stand))
        self.assertEqual(extended_posture(base, obs_stand, [0.45, 0.20, 0.62, 0.90]), "Đứng")

        # Bending forward with occluded ankles.
        obs_bend = _standing_obs(0.0, conf_ankles=0.0)
        obs_bend.points[[5, 6], :2] = [[375.0, 185.0], [385.0, 185.0]]
        obs_bend.points[[11, 12], :2] = [[305.0, 210.0], [335.0, 210.0]]
        self.assertEqual(extended_posture(base, obs_bend, [0.45, 0.30, 0.72, 0.92]), "Cúi người")

        # Sitting with occluded ankles.
        obs_sit = _standing_obs(0.0, conf_ankles=0.0)
        obs_sit.points[[13, 14], :2] = [[370.0, 215.0], [380.0, 215.0]]
        self.assertEqual(extended_posture(base, obs_sit, [0.45, 0.25, 0.68, 0.80]), "Ngồi")

        # Squatting with high knee/shin and partial hip occlusion.
        obs_squat = _standing_obs(0.0, conf_right_hip=0.05, conf_ankles=0.8)
        obs_squat.points[[5, 6], :2] = [[300.0, 150.0], [340.0, 150.0]]
        obs_squat.points[[11, 12], :2] = [[305.0, 250.0], [335.0, 250.0]]
        obs_squat.points[[13, 14], :2] = [[270.0, 245.0], [370.0, 245.0]]
        obs_squat.points[[15, 16], :2] = [[305.0, 330.0], [335.0, 330.0]]
        self.assertEqual(extended_posture(base, obs_squat, [0.45, 0.30, 0.65, 0.80]), "Ngồi xổm")

        # Overhead lying with horizontal bbox even if torso partially occluded.
        obs_lie = _standing_obs(0.0, conf_left_sh=0.0, conf_right_sh=0.0, conf_left_hip=0.8,
                                conf_right_hip=0.8, conf_knees=0.8, conf_ankles=0.0)
        self.assertEqual(extended_posture(base, obs_lie, [0.20, 0.60, 0.70, 0.80]), "Nằm")

        # PostureSmoother suppresses single-frame jitter.
        smoother = PostureSmoother(maxlen=3)
        self.assertEqual(smoother.update("Ngồi"), "Ngồi")
        self.assertEqual(smoother.update("Ngồi"), "Ngồi")
        self.assertEqual(smoother.update("Cúi người"), "Ngồi")
        smoother.reset()
        self.assertEqual(smoother.update("Đứng"), "Đứng")

    def test_expanded_fall_monitor_detects_slumps_and_rejects_upright_sitting(self):
        class FakeClf:
            def __init__(self, prob):
                self.prob = prob

            def predict_proba(self, x):
                return np.tile([1.0 - self.prob, self.prob], (len(x), 1))

        cfg = dict(CONFIG, window_s=1.5, step_s=0.1, min_history_s=0.39, motion_v4=True)

        def make_feat(raw_drop400, desc, sh_drop, ang_deg):
            f = np.zeros(len(V4_SCHEMA), dtype=np.float64)
            f[1] = sh_drop
            f[7] = ang_deg / 90.0
            f[13] = raw_drop400
            f[16] = desc
            return f

        # Path B1: angled medium collapse fires after 2 consecutive frames; upright sitting does not.
        clf = FakeClf(0.95)
        eng = Engine(cfg, None, 0.975)
        mon = ExpandedFallMonitor(clf, cfg)
        for idx, (ang, exp_alarm) in enumerate([(8.0, False), (8.0, False), (52.0, False), (55.0, True)]):
            step_res = {"t": idx * 0.1, "state": TRACKING, "alarm": False, "score": 0.0,
                        "features": make_feat(0.28, 0.45, 0.50, ang)}
            fired, reason = mon.evaluate(eng, step_res, "Cúi người", [0.4, 0.3, 0.6, 0.9])
            self.assertEqual(fired, exp_alarm)
            if fired:
                self.assertEqual(eng.state, FALL_WARNING)
                self.assertIsNotNone(reason)

        # Path B2: sustained stroke slump fires after >=0.6s non-recovery, but cancels if standing back up.
        eng2 = Engine(cfg, None, 0.975)
        mon2 = ExpandedFallMonitor(FakeClf(0.96), cfg)
        for idx in range(6):
            step_res = {"t": idx * 0.1, "state": TRACKING, "alarm": False, "score": 0.0,
                        "features": make_feat(0.10, 0.27, 0.42, 64.0)}
            fired, _ = mon2.evaluate(eng2, step_res, "Cúi người", [0.4, 0.3, 0.6, 0.9])
            self.assertFalse(fired)
        # Recovering to standing cancels pending slump.
        step_stand = {"t": 0.7, "state": TRACKING, "alarm": False, "score": 0.0,
                      "features": make_feat(0.05, 0.10, 0.0, 10.0)}
        fired, _ = mon2.evaluate(eng2, step_stand, "Đứng", [0.4, 0.2, 0.6, 0.9])
        self.assertFalse(fired)
        self.assertIsNone(mon2.pending_slump)

        # Now stay slumped >= 0.6s -> must trigger.
        eng3 = Engine(cfg, None, 0.975)
        mon3 = ExpandedFallMonitor(FakeClf(0.96), cfg)
        triggered = False
        for idx in range(15):
            step_res = {"t": idx * 0.1, "state": TRACKING, "alarm": False, "score": 0.0,
                        "features": make_feat(0.10, 0.27, 0.42, 64.0)}
            fired, _ = mon3.evaluate(eng3, step_res, "Cúi người", [0.4, 0.3, 0.6, 0.9])
            if fired:
                triggered = True
                break
        self.assertTrue(triggered)

    @unittest.skipUnless(yolo_available() and safe("reports/v4/guarded.json").is_file(), "YOLOv8-pose and v4-motion required")
    def test_server_yolo_routes_and_target_lock(self):
        with patch("src.server.load_supabase", return_value=None), patch("src.server.load_telegram", return_value=None):
            app = create_app(start_sweeper=False, model_version="v4-yolo")
        client = app.test_client()
        with client.session_transaction() as sess:
            sess.update(login_id="local", user={"id": "local"})

        status = client.get("/api/status").json
        self.assertTrue(status["ready"])
        self.assertEqual(status["detector"], "yolo")
        self.assertTrue(status["expanded_ai"])

        with client.get("/") as r1:
            self.assertEqual(r1.status_code, 200)
        with client.get("/assets/app.js") as r2:
            self.assertEqual(r2.status_code, 200)

        with patch("src.server.YoloPose") as mock_cls:
            mock_cls.return_value.detect.return_value = [_det([0.35, 0.20, 0.65, 0.90])]
            token = client.post("/api/session").json["token"]
            buf = io.BytesIO()
            Image.new("RGB", (320, 240)).save(buf, format="JPEG")
            frame_res = client.post(
                f"/api/frame/{token}",
                data=buf.getvalue(),
                content_type="image/jpeg",
                headers={"X-Frame-Time": "0.1"},
            )
            self.assertEqual(frame_res.status_code, 200)
            payload = frame_res.json
            self.assertIsNotNone(payload["target"])
            self.assertEqual(len(payload["persons"]), 1)

            lock_res = client.post(f"/api/session/{token}/target", json={"x": 0.5, "y": 0.5})
            self.assertEqual(lock_res.status_code, 200)
            self.assertTrue(lock_res.json["locked"])

            unlock_res = client.post(f"/api/session/{token}/target", json={"auto": True})
            self.assertEqual(unlock_res.status_code, 200)
            self.assertFalse(unlock_res.json["locked"])
            client.delete(f"/api/session/{token}")


class StrokeSampleIntegrationTests(unittest.TestCase):
    @unittest.skipUnless(
        yolo_available()
        and safe("reports/v4/guarded.json").is_file()
        and len(list(safe("data/raw/saved_local_videos/stroke_samples").glob("*.mp4"))) == 5,
        "Requires YOLOv8-pose, v4-motion, and 5 local stroke_samples videos",
    )
    def test_stroke_samples_detection_and_alarms(self):
        with patch("src.server.load_supabase", return_value=None), patch("src.server.load_telegram", return_value=None):
            app = create_app(start_sweeper=False, model_version="v4-yolo")
        client = app.test_client()
        with client.session_transaction() as sess:
            sess.update(login_id="local", user={"id": "local"})

        samples = sorted(pathlib.Path("data/raw/saved_local_videos/stroke_samples").glob("*.mp4"))
        for sample in samples:
            with self.subTest(video=sample.name):
                res = client.post("/api/analyze-video", data=sample.read_bytes(),
                                  content_type="application/octet-stream")
                self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
                data = res.json
                trace = data["trace"]
                detected_frames = sum(1 for f in trace if f.get("target") is not None)
                posture_frames = sum(1 for f in trace if f.get("activity") is not None or f.get("state") == FALL_WARNING)
                self.assertGreaterEqual(detected_frames, 130, f"{sample.name} low detection: {detected_frames}")
                self.assertGreaterEqual(posture_frames, 130, f"{sample.name} low posture: {posture_frames}")
                self.assertTrue(data["alarms"], f"{sample.name} missed fall alarm")
