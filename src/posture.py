import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .pose import CONFIG, MODEL, TORSO
from .storage import read_json, safe, write_json

ARTIFACT = "models/posture_static.json"
LABELS = {"Sitting": "Ngồi", "Standing": "Đứng", "Lying": "Nằm",
          "Bending": "Cúi người", "Squatting": "Ngồi xổm"}
MIN_POSTURE_SCORE = 0.65
TRAIN_PEOPLE = {"Person02", "Person03", "Person05", "Person06", "Person21", "Person22",
                "Person24", "Person29", "Person35", "Person36"}
TEST_PEOPLE = {"Person27", "Person30", "Person31", "Person32"}
FEATURES = ["upright", "thigh_y", "shin_y", "hip_cos", "knee_cos", "foot_y",
            "knee_width", "ankle_width", "horizontal", "folded", "straight",
            "wide_stance", "seated", "tucked", "side_squat"]


def posture_features(obs):
    """One image. Unitless angles and distances are invariant to horizontal mirroring."""
    points = obs.points
    good = points[:, 2] >= .18
    if not good[TORSO].all() or not np.isfinite(points[5:7]).all() or not np.isfinite(points[11:]).all():
        return None
    xy = points[:, :2].astype(float)
    # Dùng đoạn nối trung điểm vai và hông làm chuẩn cho kích thước cơ thể.
    trunk = xy[[11, 12]].mean(axis=0) - xy[[5, 6]].mean(axis=0)
    scale = np.linalg.norm(trunk)
    if scale < .018 * max(obs.width, obs.height) or scale == 0:
        return None
    up = trunk[1] / scale
    # Ankles often overlap in side views of a reclining person.
    leg_confidence = .09 if abs(up) < .45 else .15
    legs = []
    for hip, knee, ankle in ((11, 13, 15), (12, 14, 16)):
        if min(points[knee,2], points[ankle,2]) < leg_confidence:
            continue
        # Tính hướng đùi và cẳng chân cho từng bên nhìn rõ.
        thigh, shin = (xy[knee] - xy[hip]) / scale, (xy[ankle] - xy[knee]) / scale
        lengths = np.linalg.norm([thigh, shin], axis=1)
        if min(lengths) < .055 or max(lengths) > 3.5:
            continue
        legs.append([thigh[1], shin[1],
                     np.dot(thigh, trunk / scale) / lengths[0], np.dot(thigh, shin) / np.prod(lengths)])
    if not legs:
        return None
    # Gộp các chân hợp lệ rồi đo khoảng cách giữa hai gối và hai cổ chân.
    thigh, shin, hip_cos, knee_cos = np.mean(legs, axis=0)
    kw, aw = [abs(xy[i,0]-xy[i+1,0])/scale if (points[i:i+2,2] >= .14).all() else 0
              for i in (13,15)]
    foot = thigh + shin
    return np.array([up, thigh, shin, hip_cos, knee_cos, foot, kw, aw,
                     up < .5 and foot < .95 and shin < .6,
                     up < .72 and foot >= 1 and thigh > .35,
                     up > .70 and thigh > .5 and foot > 1.15 and knee_cos > .5,
                     up > .55 and thigh < .48 and (kw > .85 or (thigh < 0 and shin > .55 and knee_cos < -.1)),
                     up > .5 and thigh < .48 and kw < .8 and knee_cos > -.2,
                     up > .5 and shin < .52 and kw < .65 and foot < .8,
                     .55 < up < .95 and kw < .45 and .43 < shin < .9 and foot < 1.12 and hip_cos < .2])


def plausible(features):
    # A chair is invisible to keypoints. Require leg evidence before showing a squat.
    up, thigh, shin, hip, knee, foot, width = features[:7]
    extended = hip > .92 and knee > .92 and thigh > .4 and foot > .8
    # Dùng hình học khớp để loại các tư thế không phù hợp với ảnh.
    return {"Bending": up < .8 and foot > .75, "Lying": up < .52 and foot < 1,
            "Sitting": up > .45, "Standing": up > .75 and (extended or (thigh > .35 and foot > 1)),
            "Squatting": up > .42 and thigh < .5 and
            (features[-1] or width > .85 or (thigh < .15 and knee < -.5 and shin > .45)
             or (width > .6 and foot < .55))}


def load_posture():
    try:
        data = read_json(safe(ARTIFACT))
        # Kiểm tra phiên bản MoveNet và thứ tự các cột trước khi đọc trọng số.
        if (not data or data["movenet_sha256"] != MODEL["sha256"] or data["schema"] != 2
                or data["features"] != FEATURES or data["classes"] != sorted(LABELS)):
            return None
        weights = np.asarray(data["weights"], dtype=float)
        bias = np.asarray(data["intercept"], dtype=float)
        if (weights.shape != (len(LABELS), len(FEATURES)) or bias.shape != (len(LABELS),)
                or not np.isfinite(weights).all() or not np.isfinite(bias).all()):
            return None
    except (OSError, TypeError, KeyError, ValueError):
        return None

    def classify(obs):
        features = posture_features(obs)
        if features is None:
            return None
        # Đổi điểm của năm lớp thành xác suất bằng softmax.
        logits = weights @ features + bias
        scores = np.exp(logits - logits.max())
        scores /= scores.sum()
        allowed = plausible(features)
        scores *= [allowed[label] for label in data["classes"]]
        winner = int(scores.argmax())
        # Nhãn phải đủ điểm gốc và chiếm ưu thế trong các lớp còn phù hợp.
        if scores[winner] >= max(.08, MIN_POSTURE_SCORE * scores.sum()):
            return LABELS[data["classes"][winner]]
        return None

    return classify


def train():
    from collections import Counter
    from .posture_samples import samples

    data = list(samples())
    train_set = [r for r in data if r[0] == "train"]
    test_set = [r for r in data if r[0] == "test"]
    if {r[1] for r in train_set if r[1]} & {r[1] for r in data if r[0] != "train"}:
        raise ValueError("Shared training and testing subject")
    usable = [(label, features) for _,_,_,label,obs in train_set
              if (features := posture_features(obs)) is not None]
    y, x = zip(*usable)
    if set(y) != set(LABELS):
        raise ValueError("Missing training class")
    # Cân bằng trọng số giữa các tư thế có số mẫu khác nhau.
    model = make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", C=.3, max_iter=1000,
                                                               random_state=CONFIG["seed"]))
    model.fit(x, y)
    scaler, estimator = model.steps[0][1], model.steps[1][1]
    # Gộp phép chuẩn hóa vào hệ số để ứng dụng chỉ cần đọc tệp JSON.
    weights = estimator.coef_ / scaler.scale_
    bias = estimator.intercept_ - weights @ scaler.mean_
    if not np.allclose(model.decision_function(x), np.asarray(x) @ weights.T + bias):
        raise ValueError("Trọng số đã xuất không khớp model tư thế.")
    write_json(safe(ARTIFACT), {"schema": 2, "movenet_sha256": MODEL["sha256"], "features": FEATURES,
                               "weights": weights.tolist(), "intercept": bias.tolist(),
                               "classes": estimator.classes_.tolist()})
    classify = load_posture()
    if classify is None:
        raise ValueError("Invalid exported posture model")
    # Đếm cả những ảnh không đủ thông tin để hiển thị nhãn.
    results = {}
    for key, label in LABELS.items():
        predictions = Counter(classify(obs) or "unknown" for _,_,_,target,obs in test_set if target == key)
        results[label] = dict(train=y.count(key), tested=sum(predictions.values()),
                              correct=predictions[label], unknown=predictions["unknown"], predictions=predictions)
        print(label,results[label],flush=True)
    checks = {}
    for cohort, subset in [("GMD-S3", [r for r in data if r[0] == "validation"]),
                           ("Zenodo", [r for r in test_set if r[2].startswith("Zenodo/")]),
                           ("HF", [r for r in test_set if r[1] == "Ogbuitepu"])]:
        checks[cohort] = {LABELS[k]: Counter(classify(obs) or "unknown" for _,_,_,target,obs in subset
                                             if target == k) for k in sorted({r[3] for r in subset})}
        print(cohort, checks[cohort])
    write_json(safe("reports/posture_static.json"), {
        "checks": checks,
        "classes": results, "threshold": MIN_POSTURE_SCORE, "train_total": len(train_set),
        "train_used": len(y), "test_total": len(test_set),
        "train_sources": Counter(r[2] for r in train_set), "test_sources": Counter(r[2] for r in test_set)})


if __name__ == "__main__":
    train()
