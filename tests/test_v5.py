import unittest
from unittest.mock import patch

from sklearn.ensemble import RandomForestClassifier

from src.guarded_v5 import INFO as V51_INFO, load_v51
from src.retrain_v5 import ART, INFO, load_v5
from src.server import create_app
from src.storage import safe


class RandomForestVideoTests(unittest.TestCase):
    def client(self, version):
        # Kiểm tra các API trong bộ nhớ, không mở cổng hay gửi cảnh báo thật.
        with patch("src.server.load_supabase", return_value=None), patch("src.server.load_telegram", return_value=None):
            app = create_app(model_version=version, start_sweeper=False)
        client = app.test_client()
        with client.session_transaction() as session:
            session.update(login_id="local", user={"id": "local"})
        return client

    def test_missing_v5_does_not_switch_models(self):
        with patch("src.retrain_v5.load_v5", side_effect=ValueError("missing v5")):
            client = self.client("v5")
        status = client.get("/api/status").json
        self.assertFalse(status["ready"])
        self.assertEqual(status["message"], "missing v5")
        self.assertEqual(client.post("/api/session").status_code, 503)
        self.assertEqual(client.post("/api/analyze-video").status_code, 503)

    def test_missing_v51_does_not_switch_models(self):
        with patch("src.guarded_v5.read_json", return_value=None):
            client = self.client("v5.1")
        self.assertFalse(client.get("/api/status").json["ready"])
        self.assertEqual(client.post("/api/session").status_code, 503)
        self.assertEqual(client.post("/api/analyze-video").status_code, 503)

    @unittest.skipUnless(INFO.is_file() and ART.is_file(), "Train v5 first")
    def test_v5_camera_and_upload(self):
        self.check_camera_and_upload("v5", load_v5())

    @unittest.skipUnless(V51_INFO.is_file() and ART.is_file(), "Select v5.1 first")
    def test_v51_camera_and_upload(self):
        base, _, _ = load_v5()
        info, model, clips = load_v51()
        self.assertEqual(info["artifact_sha256"], base["artifact_sha256"])
        self.assertEqual(base["config"]["alarm_streak"], 2)
        self.assertEqual(info["config"], dict(base["config"], alarm_streak=1))
        self.check_camera_and_upload("v5.1", (info, model, clips))

    def check_camera_and_upload(self, version, loaded):
        info, model, clips = loaded
        client = self.client(version)
        status = client.get("/api/status").json
        self.assertTrue(status["ready"], status["message"])
        self.assertEqual(status["model_id"], info["model_id"])
        self.assertEqual(status["model_version"], version)
        token = client.post("/api/session").json["token"]
        engine = client.application.extensions["sessions"].find(token).engine
        self.assertIsInstance(engine.classifier.classifier[-1], RandomForestClassifier)
        self.assertEqual(engine.threshold, info["threshold"])
        self.assertEqual(engine.cfg["alarm_streak"], info["config"]["alarm_streak"])
        self.assertEqual(engine.classifier.min_drop, model.min_drop)
        client.delete("/api/session/" + token)

        # Xác nhận video đi qua cùng bộ phân loại với phiên camera.
        clip = next(c for c in clips if c["video_id"] == "GMDCSA24/S4/Fall/07")
        path = safe(clip["relative_path"])
        if not path.is_file():
            self.skipTest("Missing demo MP4")
        with patch.object(engine.classifier, "predict_proba", wraps=engine.classifier.predict_proba) as predict:
            result = client.post("/api/analyze-video", data=path.read_bytes(),
                                 content_type="application/octet-stream")
        self.assertEqual(result.status_code, 200)
        self.assertTrue(predict.called)
        self.assertTrue(result.json["has_predictions"])
        self.assertFalse(result.json["matches_train"])
