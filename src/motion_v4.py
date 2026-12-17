"""Causal motion cues for v4. Coordinates increase downwards."""
import numpy as np
from .inference import SCHEMA

V4_SCHEMA = SCHEMA + [
    "torso_down_400ms", "hip_down_400ms", "shoulder_down_400ms",
    "torso_descent", "hip_descent", "shoulder_descent",
    "change_in_scale", "initial_angle", "peak_angle", "horizontal_range",
    "vertical_torso_end", "late_speed", "hip_shoulder_lag", "torso_tilt_start",
]


def motion_features(samples, original, scale, hip, shoulder, times):
    # Use pairs 0.20–0.55 s apart. A single unstable keypoint cannot
    # establish simultaneous shoulder and pelvis descent.
    duration = times[:, None] - times[None, :]
    later, earlier = np.where((duration >= .19) & (duration <= .55))
    if not len(later):
        return None
    # Đo độ hạ của vai và hông theo chiều dài thân, trục y hướng xuống.
    y = np.column_stack([hip[:,1], shoulder[:,1]]) / scale
    drops = y[later] - y[earlier]
    rate = drops / (times[later]-times[earlier])[:,None]
    # Lấy mức hạ nhỏ hơn để cả vai và hông đều phải đi xuống.
    joint = np.minimum(drops[:,0], drops[:,1])
    robust_drop = np.median(y[-2:],axis=0) - np.min((y[1:]+y[:-1])/2,axis=0)
    angles = np.array([b.angle for b in samples])/90
    size = np.median([b.scale for b in samples[-2:]]) / scale
    extras = [np.max(joint), np.max(drops[:,0]), np.max(drops[:,1]),
              np.mean(robust_drop), *robust_drop, size, np.median(angles[:2]),
              np.max(angles), np.ptp(hip[:,0])/scale,
              (hip[-1,1]-shoulder[-1,1])/scale,
              np.mean(rate[later==later.max()]), original[1]-original[0],
              (hip[0,1]-shoulder[0,1])/scale]
    # Nối đặc trưng mới sau các cột cũ theo thứ tự V4_SCHEMA.
    return np.concatenate((original, extras))


class MotionModel:
    """Apply the same motion requirement to batched evaluation and live frames."""
    def __init__(self, classifier, min_drop):
        self.classifier = classifier
        self.min_drop = min_drop

    def predict_proba(self, x):
        data = np.asarray(x)
        scores = self.classifier.predict_proba(data)
        return self.filter(data, scores, self.min_drop)

    @staticmethod
    def filter(data, scores, min_drop):
        scores = scores.copy()
        # A static horizontal body, or reclining shoulders while the pelvis
        # stays supported, is insufficient evidence of a fall.
        # Cột 13 đo mức hạ đồng thời, cột 16 đo mức hạ trung bình của thân.
        keep = (data[:,13] >= min_drop) & (data[:,16] >= .18)
        scores[~keep] = [1., 0.]
        return scores
