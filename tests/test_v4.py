import unittest
from unittest.mock import patch
import numpy as np

from src.guarded_v4 import GUARD, load_guarded
from src.inference import Engine
from src.motion_v4 import MotionModel, V4_SCHEMA
from src.pose import CONFIG, Observation
from src.prepare_v4 import onset_for
from src.server import create_app
from src.storage import safe


class MotionTests(unittest.TestCase):
    def test_onset_cannot_cross_into_sitting(self):
        self.assertEqual(onset_for("Falling (FW) from bed, Falling (FW); Sitting[0 to 1.7]"),1.7)
        self.assertEqual(onset_for("Falling (BW[5.9 to 10]; Walking[0 to 1.3]"),5.9)
        with self.assertRaises(ValueError):
            onset_for("Fall (SW); Sitting[0 to 2]")

    def test_static_and_reclining_do_not_pass_motion_gate(self):
        def features(mode):
            engine = Engine(dict(CONFIG,window_s=1.5,min_history_s=.39,motion_v4=True,step_s=.1))
            for i in range(8):
                points = np.tile([125.,165.,1.],(17,1))
                # Thay đổi tọa độ vai và hông để mô phỏng nằm yên, ngả lưng và hạ người.
                points[[11,12],:2] = [125,165+(10*i if mode=="drop" else 0)]
                points[[5,6],:2] = {"drop":[125,85+10*i],"lie":[205,165],
                                     "recline":[125+10*i,85+10*i]}[mode]
                frame = engine.step(Observation(i*.1,320,300,points))
            return frame["features"]
        x = np.stack([features(k) for k in ("lie","recline","drop")])
        self.assertEqual(x.shape,(3,len(V4_SCHEMA)))
        # Cho ba trường hợp cùng điểm đầu vào để kiểm tra riêng bộ lọc chuyển động.
        scores = MotionModel.filter(x,np.tile([0.,1.],(3,1)),.30)
        np.testing.assert_array_equal(scores[:,1],[0.,0.,1.])

    def client(self,version):
        with patch("src.server.load_supabase",return_value=None), patch("src.server.load_telegram",return_value=None):
            app = create_app(start_sweeper=False,model_version=version)
        client = app.test_client()
        with client.session_transaction() as session:
            session.update(login_id="local",user={"id":"local"})
        return app,client

    def test_unavailable_never_falls_back(self):
        with patch("src.guarded_v4.load_guarded",side_effect=ValueError("missing")):
            app,client = self.client("v4-motion")
            self.assertFalse(client.get("/api/status").json["ready"])
            self.assertEqual(client.post("/api/session").status_code,503)

    @unittest.skipUnless(GUARD.exists(),"v4-motion required")
    def test_guarded_upload_camera_and_library(self):
        info,model,clips = load_guarded()
        app,client = self.client("v4-motion")
        status = client.get("/api/status").json
        self.assertTrue(status["ready"],status["message"])
        self.assertEqual(status["model_id"],info["model_id"])
        # Kiểm tra phiên camera dùng đúng ngưỡng điểm và độ hạ của mô hình.
        token = client.post("/api/session").json["token"]
        engine = app.extensions["sessions"].find(token).engine
        self.assertEqual(engine.threshold,info["threshold"])
        self.assertEqual(engine.classifier.min_drop,model.min_drop)
        client.delete("/api/session/"+token)
        videos = {v["video_id"]:v for v in client.get("/api/videos").json}
        self.assertTrue(all(safe(v["relative_path"]).is_file() for v in videos.values()))
        self.assertEqual(len({c["sha256"] for c in clips}),len(clips))
        # Thử cả cảnh ngủ và cảnh ngã trên các video thuộc tập test.
        targets = [c for c in clips if c["split"]=="test" and
                   (c.get("sleep") or c["video_id"]=="GMDCSA24/S4/Fall/07")]
        self.assertEqual(len(targets),5)
        for clip in targets:
            with self.subTest(clip=clip["video_id"]):
                if not safe(clip["relative_path"]).is_file():
                    self.skipTest("Missing test video. Run python -m src.download_v4 --demo")
                self.assertEqual(videos[clip["video_id"]]["split"],"test")
                response = client.post("/api/analyze-video",data=safe(clip["relative_path"]).read_bytes(),
                                       content_type="application/octet-stream")
                self.assertEqual(response.status_code,200)
                result = response.json
                self.assertTrue(result["has_predictions"])
                self.assertFalse(result["matches_train"])
                self.assertEqual(bool(result["alarms"]),clip["label"]=="Fall")
                self.assertFalse(any(f.get("activity") for f in result["trace"] if f["alarm"]))
                if clip["video_id"].endswith("/ADL/15"):
                    self.assertIn("Nằm", [f.get("activity") for f in result["trace"]])
                # So sánh từng khung giữa video tải lên và bản phát lại từ thư viện.
                playback = client.get("/api/replay",query_string={"id":clip["video_id"]}).json
                self.assertEqual(result["trace"],playback["trace"])
