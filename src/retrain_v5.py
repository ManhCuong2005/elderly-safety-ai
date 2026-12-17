"""Random Forest cho video, dùng chung đặc trưng và quy tắc cảnh báo với v4-motion."""
import argparse
import hashlib
import io
from importlib.metadata import version

import joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline

from .motion_v4 import MotionModel, V4_SCHEMA
from .pose import CONFIG, MODEL
from .retrain_v4 import (cache_for_set, cases, dataset, evaluate_model, metrics,
                         predict, traces_for, training)
from .storage import atomic, read_json, safe, sha, write_json, write_rows


REPORT = safe("reports/v5")
INFO = REPORT / "classifier.json"
ART = safe("models/v5/classifier.joblib")
SPLIT = REPORT / "split.csv"
ORIGINAL = safe("reports/v3/clips.json")
EXTERNAL = safe("reports/v4/external.json")


def select_threshold(model, clips, cache, cfg, drops=(.3, .4, .5, .6, .7, .8)):
    # Chỉ dùng validation để chọn độ hạ thân người và ngưỡng cảnh báo.
    traces = traces_for(clips, cache, cfg)
    points, x, probabilities = predict(traces, model)
    trials = []
    for drop in drops:
        scores = MotionModel.filter(x, probabilities, drop)
        for frame, score in zip(points, scores[:, 1]):
            frame["score"] = float(score)
        for threshold in [i / 20 for i in range(1, 20)] + [.975, .99]:
            result = metrics(cases(clips, traces, cfg, threshold))
            tp = result["detected"]
            f1 = 2 * tp / (result["falls"] + tp + result["false"] + result["other"])
            trials.append(dict(min_drop=drop, threshold=threshold, event_f1=f1, **result))

    # Ưu tiên không báo khi ngủ rồi so F1 theo sự kiện như v4-motion.
    best = min(trials, key=lambda r: (r["sleep_alerted"] > 0, -r["event_f1"], r["false"],
                                      -r["min_drop"], -r["threshold"]))
    return best, trials


def train():
    if INFO.exists() or ART.exists():
        raise ValueError("Đã có mô hình v5. Dừng để giữ nguyên kết quả đã huấn luyện.")
    clips = dataset()
    train_set = [c for c in clips if c["split"] == "train"]
    val = [c for c in clips if c["split"] == "validation"]
    cfg = dict(CONFIG, window_s=1.5, step_s=.1, min_history_s=.39,
               confidence=.23, motion_v4=True, max_gap_s=.36)
    cache = cache_for_set(train_set + val)
    x, y, weights, counts = training(train_set, cache, cfg)
    print(f"Train v5: {len(train_set)} video, {len(y)} cửa sổ, {int(y.sum())} mẫu ngã", flush=True)

    # Giữ cấu hình cây của notebook, dùng một luồng để dự đoán từng khung camera.
    classifier = make_pipeline(SimpleImputer(strategy="median"),
        RandomForestClassifier(n_estimators=120, min_samples_leaf=3, random_state=37, n_jobs=1))
    classifier.fit(x, y, randomforestclassifier__sample_weight=weights)
    selected, trials = select_threshold(classifier, val, cache, cfg)
    model = MotionModel(classifier, selected["min_drop"])
    info = dict(config=cfg, classifier="Random Forest", threshold=selected["threshold"],
                selected=selected, validation_detected=selected["detected"], feature_schema=V4_SCHEMA,
                movenet=MODEL, sklearn=version("scikit-learn"), exploratory=True,
                original_sha256=sha(ORIGINAL), external_sha256=sha(EXTERNAL))

    # Phát lại theo thời gian để đối chiếu cảnh báo trước khi lưu.
    details = evaluate_model(info, model, val, cache)
    if any(selected[k] != v for k, v in metrics(details).items()):
        raise ValueError("Kết quả phát lại v5 khác kết quả chọn ngưỡng.")
    buf = io.BytesIO()
    joblib.dump(model, buf, compress=3)
    digest = hashlib.sha256(buf.getvalue()).hexdigest()
    write_rows(REPORT / "train_windows.csv", counts)
    write_rows(REPORT / "validation.csv", trials)
    write_rows(REPORT / "validation_cases.csv", details)
    fields = ("video_id", "relative_path", "subject_id", "sha256", "split", "label",
              "onset_s", "impact_s", "source_label")
    write_rows(SPLIT, [{k: c[k] for k in fields} for c in clips])
    info.update(model_id="v5-" + digest[:12], artifact_sha256=digest, split_sha256=sha(SPLIT))
    atomic(ART, buf.getvalue())
    write_json(INFO, info)
    print(info["model_id"], "validation", selected, flush=True)


def load_v5():
    info = read_json(INFO)
    if not info or not ART.is_file():
        raise ValueError("Chưa có mô hình v5. Chạy Train -ModelVersion v5 trước.")
    if info["feature_schema"] != V4_SCHEMA or info["movenet"]["sha256"] != MODEL["sha256"]:
        raise ValueError("Đặc trưng hoặc phiên bản MoveNet không khớp với v5.")
    for path, field in [(ART, "artifact_sha256"), (SPLIT, "split_sha256"),
                        (ORIGINAL, "original_sha256"), (EXTERNAL, "external_sha256")]:
        if sha(path) != info[field]:
            raise ValueError(f"Tệp không khớp với phiên bản v5: {path.name}")
    return info, joblib.load(ART), dataset()


def evaluate_test(info, model, clips, report, model_version):
    # Giữ nguyên mô hình và ngưỡng khi chuyển sang tập test.
    test = [c for c in clips if c["split"] == "test"]
    details = evaluate_model(info, model, test, cache_for_set(test))
    result = {"all": metrics(details)}
    for source in ("GMDCSA24", "VARISHTA"):
        result[source] = metrics([r for r in details if r["dataset"] == source])
    write_rows(report / "test_cases.csv", [dict(model=model_version, **r) for r in details])
    write_json(report / "test.json", {model_version: result})
    print(info["model_id"], "test", result["all"], flush=True)


def evaluate():
    evaluate_test(*load_v5(), REPORT, "v5")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("train", "evaluate"))
    args = parser.parse_args()
    if args.action == "train":
        train()
    else:
        evaluate()
