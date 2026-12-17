"""Reproducible, isolated CameraAI experiment. See reports/v3/protocol.md."""
import argparse
import hashlib
import io
import json
import math
import platform
from collections import Counter
from importlib.metadata import version

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .inference import Engine, SCHEMA, TRACKING
from .keypoints import metadata
from .pose import CONFIG, MODEL, Observation
from .retrain_scan import BASE, key
from .review import ANNOTATIONS, VIDEOS, annotation
from .storage import atomic, read_json, rows, safe, sha, write_json, write_rows
from .train import (SPLIT, THRESHOLDS, assert_split, assign_splits, connected_people,
                    load_model, related_videos, replay, score_events, window_label)

OUT = safe("reports/v3")
ART = safe("models/v3")
CODES = dict(Trip_n_Fall="T", Walk_n_Fall="W", Sit_n_Fall="S", Jogging="J",
             Stair_Climbing="U", Stair_Descending="D", Sitting="A", Standing="B", Walking="C")
NOTES = {
    "chair": "Gần ghế hoặc hạ người, chưa phân biệt được ngã và chủ động ngồi.",
    "rotation": "Hình xoay ngang, chưa xác nhận lại hướng.",
    "edge": "Người hoặc điểm tiếp xúc khuất hay sát mép ảnh.",
    "unclear": "Chưa thấy đủ bằng chứng về mất thăng bằng và điểm chạm sàn.",
    "repeat": "Nhiều lần diễn hoặc nghi trùng sự kiện, chưa tách được.",
    "multi": "Có nhiều người, không xác định chắc đối tượng.",
    "quality": "Chưa xác nhận được hoạt động hoặc chất lượng hình.",
    "identity": "Bối cảnh hoặc trang phục giống clip mang mã khác, cần xác minh metadata.",
    "kneel": "Hạ thấp người, chưa phân biệt được chủ động quỳ hoặc ngồi xổm.",
}


def review_decisions():
    decisions = {}
    # Ghép kết quả từ các đợt duyệt clip theo mã rút gọn.
    for file in sorted(OUT.glob("*-review-*.txt")):
        for line in file.read_text(encoding="utf-8-sig").splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            code, *parts = line.split(maxsplit=3)
            if code in decisions:
                raise ValueError(f"Duplicate review for {code}")
            decisions[code] = parts
    return decisions


def marked(row, decision, previous):
    kind = decision[0]
    if kind in NOTES:
        return None, NOTES[kind]
    # Chỉ dùng lại nhãn cũ khi quyết định duyệt cho phép.
    if kind == "prior":
        if previous["video_sha256"] != row["sha256"] or previous["subject_id"] != row["subject_id"]:
            raise ValueError(row["video_id"])
        return previous, "pilot"
    if kind == "adl":
        if row["expected_label"] != "No_Fall":
            raise ValueError("ADL requires an activity source")
        end = math.floor((float(row["duration_s"])-0.5)*10)/10
        return {"label": "No_Fall", "negative": [[0.5, end]],
                "note": "Nhãn hoạt động gốc và rà ảnh mẫu, bỏ 0,5 giây ở hai biên."}, "sampled_adl"
    if len(decision) != 3 or row["expected_label"] != "Fall":
        raise ValueError(decision)
    onset, impact = map(float, decision[:2])
    return {"label": "Fall", "onset_s": onset, "impact_s": impact,
            "negative": [], "note": decision[2]}, "sampled_fall"


def cache_for(row):
    path = BASE / (key(row) + ".npz")
    # Đối chiếu thông tin trích xuất trước khi dùng lại điểm khớp đã lưu.
    with np.load(path, allow_pickle=False) as arr:
        if json.loads(str(arr["metadata"])) != metadata(row, CONFIG):
            raise ValueError(f"Stale scan for {row['video_id']}")
        w, h = int(arr["width"]), int(arr["height"])
        return [Observation(float(t), w, h, points) for t, points in zip(arr["t"], arr["joints"])]


def prepare():
    decisions = review_decisions()
    old = read_json(ANNOTATIONS)
    history = rows(SPLIT) + rows(safe("reports/pilot_01/split.csv"))
    related = related_videos()
    groups = connected_people(related)
    # Để riêng toàn bộ nhóm người từng xuất hiện trong các tập test cũ.
    blocked = {groups[r["subject_id"]] for r in history if r["split"] == "test"}
    known = {r["subject_id"] for r in history}
    selected, inventory = [], []
    for row in rows(VIDEOS):
        vid = row["video_id"]
        code = CODES[row["original_label"]] + vid[-2:]
        item = {k: row[k] for k in ("video_id", "subject_id", "relative_path", "sha256",
                                     "expected_label", "duplicate_of")}
        item.update(group=groups.get(row["subject_id"], ""), decision="duplicate",
                    label="", onset_s="", impact_s="", split="", reason=row["reason"],
                    frames="", visible_pct="")
        inventory.append(item)
        if row["status"] == "exclude":
            if not row["duplicate_of"]:
                raise ValueError(vid)
            continue
        obs = cache_for(row)
        item["frames"] = len(obs)
        item["visible_pct"] = round(100 * sum(o.state(CONFIG["confidence"]) == "visible"
                                               for o in obs) / len(obs), 2)
        # Ghi lý do loại clip chưa rõ thay vì tự gán nhãn bình thường.
        mark, source = marked(row, decisions.pop(code), old.get(vid))
        if not mark:
            item.update(decision="uncertain", reason=source)
            continue
        mark = annotation(mark, float(row["duration_s"]))
        item.update(decision=source, label=mark["label"], onset_s=mark["onset_s"],
                    impact_s=mark["impact_s"], reason=mark["note"])
        if not item["group"] or item["group"] in blocked:
            item["split"] = "reserved"
            continue
        selected.append({**row, **mark, "source_label": source})
    if decisions:
        raise ValueError(decisions)
    assignment = assign_splits(selected, CONFIG["seed"], sorted(known), related)
    for r in selected:
        r["split"] = assignment[r["subject_id"]]
    assert_split(selected, related)
    used = {r["video_id"]: r["split"] for r in selected}
    for row in inventory:
        row["split"] = used.get(row["video_id"], row["split"])
    split = [{k:r[k] for k in ("video_id", "subject_id", "recording_id", "sha256",
                                "relative_path", "split", "label", "onset_s", "impact_s",
                                "source_label")} for r in selected]
    if (OUT/"classifier.json").exists():
        raise RuntimeError("Selection frozen. Use a separate version for new data.")
    write_rows(OUT/"audit.csv", inventory)
    write_rows(OUT/"split.csv", split)
    write_json(OUT/"clips.json", selected)
    print(Counter(r["decision"] for r in inventory))
    print(Counter((r["split"], r["label"]) for r in selected))


def samples(clips, cache, cfg):
    features, labels, names = [], [], []
    counts = []
    for clip in clips:
        vid = clip["video_id"]
        c = Counter()
        for row in replay(cache[vid], cfg):
            y = window_label(clip, row["t"], cfg)
            if y is None or row["features"] is None:
                continue
            features.append(row["features"])
            labels.append(y)
            names.append((vid, y))
            c[y] += 1
        counts.append(dict(video_id=vid, label=clip["label"], Fall=c[1], No_Fall=c[0]))
    totals = Counter(names)
    per_class = Counter(y for vid, y in totals)
    if set(per_class) != {0, 1}:
        raise ValueError("Missing training class")
    # Chia đều trọng số cho hai lớp rồi cho từng video trong mỗi lớp.
    weights = [len(labels)/(2 * per_class[y] * totals[vid, y]) for vid, y in names]
    return np.stack(features), np.array(labels), np.array(weights), counts


def metric(result):
    hits, misses, fp = result["detected"], result["missed"], result["false_alarms"]
    p = hits/(hits+fp) if hits+fp else None
    n = hits + misses
    r = hits / n
    # Tính khoảng tin cậy Wilson 95% cho tỷ lệ phát hiện ngã.
    z = 1.959964
    a, b = r + z*z/(2*n), z*math.sqrt(r*(1-r)/n + z*z/(4*n*n))
    return {**result, "precision": p, "f1": 2*hits/(2*hits+misses+fp),
            "recall_wilson_95": [(a-b)/(1+z*z/n), min(1., (a+b)/(1+z*z/n))]}


def compact(stats):
    return {k:v for k, v in stats.items()
            if k not in {"per_video", "mistakes", "latency_s", "recall_wilson_95"}}


def scored_frames(clips, cfg, cache):
    return {c["video_id"]:replay(cache[c["video_id"]], cfg) for c in clips}


def score_many(clips, frames, cfg, model, thresholds):
    # Compute scores once, but reapply the same alarm state machine per threshold.
    for trace in frames.values():
        active = [r for r in trace if r["features"] is not None]
        if active:
            proba = model.predict_proba(np.stack([r["features"] for r in active]))[:, 1]
            for r, p in zip(active, proba):
                r["score"] = float(p)
    for threshold in thresholds:
        for trace in frames.values():
            engine = Engine(cfg, threshold=threshold)
            prev = None
            for r in trace:
                if r["state"] != TRACKING or (prev is not None and r["t"]-prev > cfg["max_gap_s"]):
                    engine.streak, engine.active, engine.below_since = 0, False, None
                prev = r["t"]
                r["alarm"] = r["score"] is not None and engine.update_alarm(r["t"], r["score"])
        yield metric(score_events(clips, frames, cfg))


def rank(row):
    rate = row["false_per_hour"]
    delay = row["median_latency_s"]
    # Ưu tiên giới hạn một báo sai mỗi giờ trước khi so số ca phát hiện.
    return (rate > 1, rate if rate > 1 else 0, -row["detected"], row["false_alarms"],
            row["other_unmatched"], delay if delay is not None else math.inf,
            abs(row["threshold"] - 0.5))


def verify_replay(clips, cache, cfg, model, threshold, expected):
    traces = {}
    for c in clips:
        vid = c["video_id"]
        raw = replay(cache[vid], cfg)
        active = [r for r in raw if r["features"] is not None]
        probs = {}
        if active:
            pred = model.predict_proba(np.stack([r["features"] for r in active]))[:, 1]
            probs = dict(zip([r["t"] for r in active], pred.tolist()))
        traces[vid] = replay(cache[vid], cfg, threshold=threshold, probabilities=probs)
    actual = metric(score_events(clips, traces, cfg))
    if actual != expected:
        raise ValueError("Alarm sweep differs from application replay")

def fit():
    if (OUT/"classifier.json").exists():
        raise RuntimeError("Already frozen")
    clips = read_json(OUT/"clips.json")
    assert_split(clips, related_videos())
    train = [c for c in clips if c["split"] == "train"]
    val = [c for c in clips if c["split"] == "validation"]
    cache = {c["video_id"]:cache_for(c) for c in train+val}
    choice, best, runs = None, None, []
    # Thử các độ dài cửa sổ và khoảng cách giữa hai lần dự đoán.
    for span, step in [(2., .25), (2., .1), (1., .1)]:
        cfg = dict(CONFIG, step_s=step, window_s=span)
        x, y, weights, counts = samples(train, cache, cfg)
        frames = scored_frames(val, cfg, cache)
        models = {
            "Logistic Regression": make_pipeline(SimpleImputer(keep_empty_features=True),
                                                   StandardScaler(), LogisticRegression(
                                                       max_iter=1000, random_state=cfg["seed"])),
            "Random Forest": make_pipeline(SimpleImputer(keep_empty_features=True),
                                            RandomForestClassifier(n_estimators=100,
                                             min_samples_leaf=3, random_state=cfg["seed"])),
            "HistGradientBoosting": make_pipeline(HistGradientBoostingClassifier(
                max_iter=90, max_leaf_nodes=12, l2_regularization=1, early_stopping=False,
                random_state=cfg["seed"])),
        }
        for name, model in models.items():
            model.fit(x, y, **{model.steps[-1][0]+"__sample_weight": weights})
            for threshold, res in zip(THRESHOLDS, score_many(val, frames, cfg, model, THRESHOLDS)):
                row = dict(classifier=name, window_s=span, step_s=step, threshold=threshold,
                           positive_train_clips=sum(c["Fall"] > 0 for c in counts),
                           positive_windows=int(y.sum()), negative_windows=int(len(y)-y.sum()),
                           **compact(res))
                runs.append(row)
                if best is None or rank(row) < rank(best):
                    best, choice = row, (model, cfg, counts, res)
        print("validation", span, step, len(runs), flush=True)
    model, cfg, counts, result = choice
    # Kiểm tra cấu hình đã chọn bằng cách phát lại tuần tự từng khung.
    verify_replay(val, cache, cfg, model, best["threshold"], result)
    buf = io.BytesIO()
    joblib.dump(model, buf, compress=3)
    digest = hashlib.sha256(buf.getvalue()).hexdigest()
    info = {"model_id":"v3-"+digest[:12], "classifier":best["classifier"],
            "config":cfg, "threshold":best["threshold"], "feature_schema":SCHEMA,
            "artifact_sha256":digest, "movenet":MODEL, "split_sha256":sha(OUT/"split.csv"),
            "clips_sha256":sha(OUT/"clips.json"), "validation_detected":result["detected"],
            "validation_budget_met":result["false_per_hour"] <= 1, "selected":best,
            "versions":dict(python=platform.python_version(), **{k:version(k) for k in
                          ("numpy","scikit-learn","av","ai-edge-litert","Pillow","joblib")})}
    write_rows(OUT/"validation.csv", runs)
    write_rows(OUT/"train_windows.csv", counts)
    write_json(OUT/"validation.json", result)
    atomic(ART/"classifier.joblib", buf.getvalue())
    write_json(OUT/"classifier.json", info)
    print(best, flush=True)


def load_frozen():
    info = read_json(OUT/"classifier.json")
    if not info or info["movenet"]["sha256"] != MODEL["sha256"] or info["feature_schema"] != SCHEMA:
        raise ValueError("Model v3 chưa sẵn sàng hoặc không khớp đặc trưng.")
    # Kiểm tra cả mô hình, danh sách clip và cách chia tập đã chốt.
    for path, field in [(ART/"classifier.joblib", "artifact_sha256"),
                        (OUT/"clips.json","clips_sha256"), (OUT/"split.csv","split_sha256")]:
        if sha(path) != info[field]:
            raise ValueError("Frozen inputs have changed")
    return info, joblib.load(ART/"classifier.joblib"), read_json(OUT/"clips.json")


def evaluate():
    info, candidate, clips = load_frozen()
    test = [c for c in clips if c["split"] == "test"]
    cache = {c["video_id"]:cache_for(c) for c in test}
    baseline = load_model()
    results = {}
    # So sánh v3 và pilot trên cùng video kiểm thử.
    for label, (run, model) in [("v3", (info, candidate)),
                                ("pilot", baseline)]:
        cfg, threshold = run["config"], run["threshold"]
        frames = scored_frames(test, cfg, cache)
        res = next(score_many(test, frames, cfg, model, [threshold]))
        verify_replay(test, cache, cfg, model, threshold, res)
        results[label] = dict(model_id=run["model_id"], **res)
        print(label, compact(res))
    write_json(OUT/"test.json", results)
    write_rows(OUT/"test_cases.csv", [dict(model=k, **row) for k, v in results.items()
                                       for row in v["per_video"]])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["prepare", "fit", "evaluate"])
    args = parser.parse_args()
    {"prepare":prepare, "fit":fit, "evaluate":evaluate}[args.stage]()
