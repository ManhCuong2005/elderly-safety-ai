"""Multi-person YOLOv8-Pose detection and stateful target tracking."""
import importlib.util
import threading

import numpy as np

from .pose import Observation, TORSO
from .storage import safe

YOLO_MODEL = "models/yolov8n-pose.pt"


def yolo_available() -> bool:
    """Return True if YOLOv8-Pose weights and ultralytics package are present."""
    return safe(YOLO_MODEL).is_file() and importlib.util.find_spec("ultralytics") is not None


class YoloPose:
    """Thread-safe wrapper around YOLOv8-Pose for multi-person keypoint detection."""

    def __init__(self, model_path: str = YOLO_MODEL):
        path = safe(model_path)
        if not path.is_file():
            raise ValueError(f"Thiếu trọng số YOLOv8-pose: {model_path}")
        import os
        import torch
        from ultralytics import YOLO

        torch.set_num_threads(min(4, os.cpu_count() or 4))
        self.lock = threading.Lock()
        self.model = YOLO(str(path))

    def detect(self, image, conf: float = 0.18, imgsz: int = 640) -> list[dict]:
        """Detect people in an image and filter out non-human false positives."""
        w, h = image.size
        with self.lock:
            result = self.model.predict(image, verbose=False, conf=conf, imgsz=imgsz)[0]
        if result.boxes is None or len(result.boxes) == 0 or result.keypoints is None:
            return []

        boxes = result.boxes.xyxy.cpu().numpy()
        confs = result.boxes.conf.cpu().numpy()
        kpts_all = result.keypoints.data.cpu().numpy()

        detections = []
        for i in range(len(boxes)):
            kp = kpts_all[i]
            valid_kp = int((kp[:, 2] >= 0.25).sum())
            torso_ok = int((kp[TORSO, 2] >= 0.20).sum())
            if valid_kp < 4 or (torso_ok < 2 and float(kp[:, 2].mean()) < 0.25):
                continue

            x1 = float(np.clip(boxes[i][0] / w, 0.0, 1.0))
            y1 = float(np.clip(boxes[i][1] / h, 0.0, 1.0))
            x2 = float(np.clip(boxes[i][2] / w, 0.0, 1.0))
            y2 = float(np.clip(boxes[i][3] / h, 0.0, 1.0))
            area = max(0.0, (x2 - x1) * (y2 - y1))
            if area < 0.002:
                continue

            pose_quality = 0.6 * float(kp[TORSO, 2].mean()) + 0.4 * float(kp[:, 2].mean())
            detections.append({
                "box": [x1, y1, x2, y2],
                "conf": float(confs[i]),
                "area": float(area),
                "pose_quality": pose_quality,
                "center": ((x1 + x2) / 2.0, (y1 + y2) / 2.0),
                "points": np.asarray(kp, dtype=np.float32).copy(),
            })
        return detections


def _box_iou(a: list[float], b: list[float]) -> float:
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    if inter <= 0.0:
        return 0.0
    area_a = max(0.0, (a[2] - a[0]) * (a[3] - a[1]))
    area_b = max(0.0, (b[2] - b[0]) * (b[3] - b[1]))
    union = area_a + area_b - inter
    return inter / union if union > 0.0 else 0.0


def _prominence(tr: dict) -> float:
    return (
        (tr["area"] ** 0.75)
        * (0.4 + 0.6 * tr["pose_quality"])
        * (0.5 + 0.5 * tr["conf"])
        * (1.0 + min(0.8, tr["motion"] * 8.0))
    )


class TargetTracker:
    """Stateful per-session/video tracker that locks onto and follows one primary person."""

    def __init__(self, lock_miss_limit: int = 20):
        self.tracks: dict[int, dict] = {}
        self.next_id: int = 1
        self.target_id: int | None = None
        self.locked: bool = False
        self.lock_miss_limit: int = lock_miss_limit
        self.pending_lock: tuple[float, float] | None = None
        self.challenger_id: int | None = None
        self.challenger_streak: int = 0
        self._last_active_target_id: int | None = None

    def _find_track_at(self, nx: float, ny: float, active_only: bool = True) -> int | None:
        candidates = [
            tr for tr in self.tracks.values() if (not active_only or tr["missed"] == 0)
        ]
        containing = [
            tr for tr in candidates
            if tr["box"][0] <= nx <= tr["box"][2] and tr["box"][1] <= ny <= tr["box"][3]
        ]
        if containing:
            return min(
                containing,
                key=lambda tr: np.hypot(tr["center"][0] - nx, tr["center"][1] - ny),
            )["id"]
        nearest = None
        best_dist = 0.25
        for tr in candidates:
            dist = float(np.hypot(tr["center"][0] - nx, tr["center"][1] - ny))
            if dist <= best_dist:
                best_dist = dist
                nearest = tr["id"]
        return nearest

    def lock_at(self, nx: float, ny: float) -> int | None:
        """Manually lock onto the person at normalized coordinates (nx, ny)."""
        tid = self._find_track_at(nx, ny, active_only=True)
        self.challenger_id = None
        self.challenger_streak = 0
        if tid is not None:
            self.target_id = tid
            self.locked = True
            self.pending_lock = None
            return tid
        self.pending_lock = (float(nx), float(ny))
        self.locked = True
        return None

    def unlock(self) -> None:
        """Return to automatic target selection."""
        self.locked = False
        self.pending_lock = None
        self.challenger_id = None
        self.challenger_streak = 0

    def update(self, t: float, width: int, height: int, detections: list[dict]) -> tuple[Observation, dict]:
        """Associate detections with tracks and emit the selected target's Observation."""
        pairs = []
        for tid, tr in self.tracks.items():
            for di, det in enumerate(detections):
                dist = float(np.hypot(det["center"][0] - tr["center"][0], det["center"][1] - tr["center"][1]))
                if dist < 0.20:
                    iou = _box_iou(det["box"], tr["box"])
                    pairs.append((dist - 0.12 * iou, dist, tid, di))

        matched_t, matched_d = set(), set()
        for _, dist, tid, di in sorted(pairs):
            if tid in matched_t or di in matched_d:
                continue
            matched_t.add(tid)
            matched_d.add(di)
            tr = self.tracks[tid]
            det = detections[di]
            tr["motion"] = 0.7 * tr["motion"] + 0.3 * dist
            tr.update(
                box=det["box"],
                conf=det["conf"],
                area=det["area"],
                pose_quality=det["pose_quality"],
                center=det["center"],
                points=det["points"],
                missed=0,
            )
            tr["age"] += 1

        for tid in list(self.tracks):
            if tid not in matched_t:
                self.tracks[tid]["missed"] += 1
                limit = self.lock_miss_limit if (self.locked and tid == self.target_id) else 8
                if self.tracks[tid]["missed"] > limit:
                    if tid == self.target_id:
                        self.target_id = None
                        self.locked = False
                        self.challenger_id = None
                        self.challenger_streak = 0
                    del self.tracks[tid]

        for di, det in enumerate(detections):
            if di not in matched_d:
                tid = self.next_id
                self.next_id += 1
                self.tracks[tid] = dict(id=tid, missed=0, age=1, motion=0.0, **det)

        active = [tr for tr in self.tracks.values() if tr["missed"] == 0]
        if not active:
            return Observation(t, width, height, np.zeros((17, 3), dtype=np.float32)), {
                "target_id": self.target_id,
                "switched": False,
                "target": None,
                "persons": [],
            }

        if self.pending_lock is not None:
            tid = self._find_track_at(self.pending_lock[0], self.pending_lock[1], active_only=True)
            if tid is not None:
                self.target_id = tid
                self.locked = True
                self.pending_lock = None
                self.challenger_id = None
                self.challenger_streak = 0

        best = max(active, key=_prominence)
        if self.target_id not in self.tracks:
            self.target_id = best["id"]
            self.locked = False
            self.challenger_id = None
            self.challenger_streak = 0
        elif not self.locked and self.tracks[self.target_id]["missed"] == 0 and best["id"] != self.target_id:
            cur = self.tracks[self.target_id]
            if _prominence(best) > 2.2 * _prominence(cur):
                if self.challenger_id == best["id"]:
                    self.challenger_streak += 1
                else:
                    self.challenger_id = best["id"]
                    self.challenger_streak = 1
                if self.challenger_streak >= 3:
                    self.target_id = best["id"]
                    self.challenger_id = None
                    self.challenger_streak = 0
            else:
                self.challenger_id = None
                self.challenger_streak = 0

        target_tr = self.tracks.get(self.target_id)
        if target_tr is None or target_tr["missed"] > 0:
            persons = [
                {
                    "id": tr["id"],
                    "box": [round(float(v), 4) for v in tr["box"]],
                    "conf": round(float(tr["conf"]), 3),
                    "target": False,
                }
                for tr in active
            ]
            return Observation(t, width, height, np.zeros((17, 3), dtype=np.float32)), {
                "target_id": self.target_id,
                "switched": False,
                "target": None,
                "persons": persons,
            }

        active_tid = target_tr["id"]
        switched = (
            self._last_active_target_id is not None
            and active_tid != self._last_active_target_id
        )
        self._last_active_target_id = active_tid

        persons = [
            {
                "id": tr["id"],
                "box": [round(float(v), 4) for v in tr["box"]],
                "conf": round(float(tr["conf"]), 3),
                "target": tr["id"] == active_tid,
            }
            for tr in active
        ]
        target_meta = {
            "id": active_tid,
            "box": [round(float(v), 4) for v in target_tr["box"]],
            "conf": round(float(target_tr["conf"]), 3),
            "locked": self.locked,
        }
        return Observation(t, width, height, target_tr["points"].copy()), {
            "target_id": active_tid,
            "switched": switched,
            "target": target_meta,
            "persons": persons,
        }
