"""Train on actors 1/2, select on actor 3, evaluate once on actor 4.
The original v3 split remains the same. Its assessment uses cached poses.
"""
import argparse
import hashlib
import io
from collections import Counter
from importlib.metadata import version

import joblib
import numpy as np
from sklearn.ensemble import ExtraTreesClassifier, HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .download_v4 import REPORT
from .inference import Engine, TRACKING
from .keypoints import get_keypoints
from .motion_v4 import MotionModel, V4_SCHEMA
from .pose import CONFIG, MODEL
from .retrain_v3 import cache_for, load_frozen
from .storage import safe, read_json, rows, write_json, write_rows, sha, atomic
from .train import assert_split, related_videos, load_model, replay, window_label

ART = safe("models/v4/classifier.joblib")
INFO = REPORT / "classifier.json"
SPLIT = REPORT / "split.csv"
ALT_ART = safe("models/v4/balanced.joblib")
ALT_INFO = REPORT / "balanced.json"


def external(c):
    return c["source_label"] == "GMDCSA24"


def dataset():
    # Giữ cách chia tập cũ khi bổ sung dữ liệu GMDCSA24.
    original = read_json(safe("reports/v3/clips.json"))
    new = read_json(REPORT/"external.json")
    data = original + new
    if len(data) != 394 or len({c["sha256"] for c in data}) != len(data):
        raise ValueError("Check split or duplicates")
    assert_split(data, related_videos())
    # Mỗi người của bộ mới chỉ xuất hiện trong một tập.
    for c in new:
        if c["split"] != {"GMD-S1":"train","GMD-S2":"train","GMD-S3":"validation",
                          "GMD-S4":"test"}[c["subject_id"]]:
            raise ValueError("Unexpected external split")
    return data


def cache_for_set(clips):
    # Dùng điểm khớp đã lưu cho clip v3, lấy điểm theo cấu hình gốc cho clip mới.
    return {c["video_id"]:get_keypoints(c, CONFIG) if external(c) else cache_for(c) for c in clips}


def label(c, t, cfg):
    if not external(c):
        return window_label(c, t, cfg)
    if c["label"] == "No_Fall":
        return 0
    # Với GMDCSA24, tính nhãn theo thời gian kể từ lúc bắt đầu ngã.
    offset = t-c["onset_s"]
    if .20 <= offset <= 1.45:
        return 1
    if offset < -.2:
        return 0
    return None


def training(clips, cache, cfg):
    features, targets, keys, counts = [], [], [], []
    for c in clips:
        vid = c["video_id"]
        n = Counter()
        for r in replay(cache[vid], cfg):
            y = label(c, r["t"], cfg)
            if y is None or r["features"] is None:
                continue
            features.append(r["features"])
            targets.append(y)
            keys.append((vid,y))
            n[y] += 1
        counts.append(dict(video_id=vid, label=c["label"], Fall=n[1], No_Fall=n[0]))
    # Đếm số cửa sổ theo từng cặp video và nhãn để clip dài không lấn át clip ngắn.
    totals = Counter(keys)
    sleep = {c["video_id"] for c in clips if c.get("sleep")}
    # Tăng trọng số mẫu có cảnh ngủ trước khi cân bằng tổng trọng số hai lớp.
    weights = np.array([(6. if vid in sleep else 1.)/totals[vid,y] for vid,y in keys])
    y = np.asarray(targets)
    for cls in [0,1]:
        weights[y==cls] *= len(y)/2/weights[y==cls].sum()
    return np.stack(features), y, weights, counts


def traces_for(clips, cache, cfg):
    return {c["video_id"]: replay(cache[c["video_id"]], cfg) for c in clips}


def predict(traces, model):
    points = [r for trace in traces.values() for r in trace if r["features"] is not None]
    x = np.stack([r["features"] for r in points])
    return points, x, model.predict_proba(x)


def alarms(trace, cfg, threshold):
    # Dùng cùng quy tắc phát cảnh báo như khi xử lý camera.
    engine = Engine(cfg, threshold=threshold)
    times = []
    prev = None
    for r in trace:
        t = r["t"]
        if r["state"] != TRACKING or (prev is not None and t-prev>cfg["max_gap_s"]):
            engine.streak, engine.active, engine.below_since = 0, False, None
        prev = t
        if r["score"] is not None and engine.update_alarm(t, r["score"]):
            times.append(t)
    return times


def cases(clips, traces, cfg, threshold):
    result = []
    for c in clips:
        vid = c["video_id"]
        trace = traces[vid]
        alerts = alarms(trace,cfg,threshold)
        fall = c["label"] == "Fall"
        matched = None
        if fall:
            # GMDCSA provides an action start, not an impact. Do not invent a contact time.
            end = c["onset_s"]+2.25 if external(c) else c["impact_s"]+1.5
            matched = next((t for t in alerts if c["onset_s"]-.25<=t<=end), None)
        # Chỉ tính báo sai trong những khoảng sinh hoạt bình thường đã gán nhãn.
        false = [t for t in alerts if not fall and any(a<=t<=b for a,b in c["negative"])]
        negative_s = 0 if fall else sum(b-a for a,b in c["negative"])
        result.append(dict(video_id=vid, dataset="GMDCSA24" if external(c) else "VARISHTA",
                           subject=c["subject_id"], fall=fall, sleep=bool(c.get("sleep")),
                           onset_s=c["onset_s"], impact_s=c["impact_s"],
                           scored_s=negative_s, matched_s=matched, false=len(false),
                           other=len(alerts)-len(false)-int(matched is not None), alarms_s=alerts,
                           predictions=sum(r["features"] is not None for r in trace)))
    return result


def metrics(records):
    true = sum(r["matched_s"] is not None for r in records)
    positives = sum(r["fall"] for r in records)
    false = sum(r["false"] for r in records)
    other = sum(r["other"] for r in records)
    # Tách nhóm clip có cảnh ngủ để kiểm tra riêng lỗi nhầm nằm với ngã.
    sleep = [r for r in records if r["sleep"]]
    seconds = sum(r["scored_s"] for r in records)
    return dict(clips=len(records), falls=positives, detected=true, missed=positives-true,
                recall=true/positives, false=false, other=other, no_fall_s=seconds,
                false_per_hour=3600*false/seconds, precision=true/(true+false) if true+false else None,
                f1=2*true/(true+false+positives), sleep_clips=len(sleep),
                sleep_alerted=sum(bool(r["alarms_s"]) for r in sleep),
                sleep_scored=sum(r["predictions"]>0 for r in sleep),
                no_predictions=sum(r["predictions"]==0 for r in records))


def rank(r):
    # Prefer a decision that protects bed activities without ignoring missed falls.
    return (r["sleep_alerted"]>0, r["detected"]==0, r["false"]>1,
            -(r["detected"]-2*r["false"]-r["other"]), -r["detected"], r["false"],
            r["other"], -r["threshold"])


def evaluate_model(info, model, clips, cache):
    cfg = info["config"]
    frames = traces_for(clips,cache,cfg)
    points, _, proba = predict(frames,model)
    for r,p in zip(points,proba[:,1]):
        r["score"] = float(p)
    details = cases(clips,frames,cfg,info["threshold"])
    # Đối chiếu mốc báo theo lô với kết quả xử lý lần lượt từng khung.
    for c,r in zip(clips,details):
        vid = c["video_id"]
        scores = {f["t"]:f["score"] for f in frames[vid] if f["score"] is not None}
        actual = replay(cache[vid],cfg,threshold=info["threshold"],probabilities=scores)
        if [f["t"] for f in actual if f["alarm"]]!=r["alarms_s"]:
            raise ValueError("Mismatch with streaming logic: "+vid)
    return details


def classifiers():
    return {
        "Logistic Regression": make_pipeline(SimpleImputer(keep_empty_features=True), StandardScaler(),
                                             LogisticRegression(max_iter=1500, random_state=37)),
        "Extra Trees": make_pipeline(SimpleImputer(keep_empty_features=True),
            ExtraTreesClassifier(n_estimators=128, min_samples_leaf=3, random_state=37, n_jobs=1)),
        "HistGradientBoosting": make_pipeline(HistGradientBoostingClassifier(
            max_iter=90, max_leaf_nodes=10, l2_regularization=1, early_stopping=False, random_state=37))}


def train():
    if INFO.exists():
        raise ValueError("Frozen v4 exists. Keep this experiment intact.")
    data = dataset()
    train_set = [c for c in data if c["split"]=="train"]
    val = [c for c in data if c["split"]=="validation"]
    cache = cache_for_set(train_set+val)
    best = None
    trials = []
    # Thử hai độ dài cửa sổ, chỉ dùng validation để chọn cấu hình.
    for span in [.9, 1.5]:
        cfg = dict(CONFIG, window_s=span, step_s=.1, min_history_s=.39,
                   confidence=.23, motion_v4=True, max_gap_s=.36)
        x,y,w,counts = training(train_set,cache,cfg)
        frames = traces_for(val,cache,cfg)
        print("train",span,len(y),sum(y), "fall videos",sum(row["Fall"]>0 for row in counts),flush=True)
        for name, model in classifiers().items():
            model.fit(x,y,**{model.steps[-1][0]+"__sample_weight":w})
            points, fx, proba = predict(frames,model)
            # Thử nhiều mức hạ cơ thể và ngưỡng dự đoán trên cùng bộ điểm.
            for drop in [.06,.14,.24]:
                values = MotionModel.filter(fx,proba,drop)
                for point,p in zip(points,values[:,1]):
                    point["score"] = float(p)
                for thresh in [i/20 for i in range(1,20)]+[.975,.99]:
                    details = cases(val,frames,cfg,thresh)
                    trial = dict(classifier=name, window_s=span, min_drop=drop,
                                 threshold=thresh, **metrics(details))
                    trials.append(trial)
                    if best is None or rank(trial)<rank(best):
                        best = trial
                        chosen = (MotionModel(model,drop),cfg,counts,details)
            print("validation",len(trials),flush=True)
    model,cfg,counts,details = chosen
    info = dict(config=cfg, classifier=best["classifier"], threshold=best["threshold"],
                selected=best, validation_detected=best["detected"], feature_schema=V4_SCHEMA,
                movenet=MODEL, sklearn=version("scikit-learn"))
    if evaluate_model(info,model,val,cache)!=details:
        raise ValueError("Validation mismatch")
    buf = io.BytesIO()
    joblib.dump(model,buf,compress=3)
    digest = hashlib.sha256(buf.getvalue()).hexdigest()
    write_rows(REPORT/"validation.csv",trials)
    write_rows(REPORT/"train_windows.csv",counts)
    write_rows(REPORT/"validation_cases.csv",details)
    write_rows(SPLIT,[{k:c[k] for k in ("video_id","relative_path","subject_id","sha256","split","label",
                                      "onset_s","impact_s","source_label")} for c in data])
    atomic(ART,buf.getvalue())
    info.update(model_id="v4-"+digest[:12], artifact_sha256=digest, split_sha256=sha(SPLIT),
                original_sha256=sha(safe("reports/v3/clips.json")), external_sha256=sha(REPORT/"external.json"))
    write_json(INFO, info)
    print(best,flush=True)


def sensitivity_rank(row):
    tp, fp, extra = (int(row[k]) for k in ("detected", "false", "other"))
    # F2 ưu tiên giảm bỏ sót và tính cả cảnh báo ngoài khoảng chấm.
    f2 = 5*tp / (4*int(row["falls"]) + tp + fp + extra)
    return (int(row["sleep_alerted"]) > 0, -f2, fp, extra, -float(row["threshold"]))


def balanced():
    """Exploratory sensitivity analysis using only the existing validation grid."""
    if ALT_INFO.exists():
        raise ValueError("Frozen sensitivity experiment exists")
    base, _, data = load_v4()
    # Chọn lại từ bảng validation rồi huấn luyện riêng phiên bản ưu tiên độ nhạy.
    selected = min(rows(REPORT/"validation.csv"), key=sensitivity_rank)
    train_set = [c for c in data if c["split"]=="train"]
    val = [c for c in data if c["split"]=="validation"]
    cache = cache_for_set(train_set+val)
    cfg = dict(base["config"], window_s=float(selected["window_s"]))
    x,y,w,counts = training(train_set,cache,cfg)
    clf = classifiers()[selected["classifier"]]
    clf.fit(x,y,**{clf.steps[-1][0]+"__sample_weight":w})
    model = MotionModel(clf,float(selected["min_drop"]))
    info = dict(base, classifier=selected["classifier"], config=cfg,
                threshold=float(selected["threshold"]), exploratory=True,
                selection="validation F2 including other alarms, prefer zero sleep alerts")
    details = evaluate_model(info,model,val,cache)
    results = metrics(details)
    for key in ("detected","false","other","sleep_alerted","sleep_scored"):
        if results[key] != int(selected[key]):
            raise ValueError("Validation mismatch: "+key)
    buf = io.BytesIO()
    joblib.dump(model,buf,compress=3)
    digest = hashlib.sha256(buf.getvalue()).hexdigest()
    info.update(model_id="v4-balanced-"+digest[:12], artifact_sha256=digest,
                validation_detected=results["detected"],
                selected=dict(classifier=info["classifier"],window_s=cfg["window_s"],
                              min_drop=model.min_drop,threshold=info["threshold"],**results))
    write_rows(REPORT/"balanced_validation_cases.csv",details)
    write_rows(REPORT/"balanced_train_windows.csv",counts)
    atomic(ALT_ART,buf.getvalue())
    write_json(ALT_INFO,info)
    print(info["selected"],flush=True)
    test(True)


def load_v4(use_balanced=False):
    artifact = ALT_ART if use_balanced else ART
    info = read_json(ALT_INFO if use_balanced else INFO)
    if not info or info["feature_schema"] != V4_SCHEMA or info["movenet"]["sha256"]!=MODEL["sha256"]:
        raise ValueError("Model v4 chưa sẵn sàng hoặc không khớp đặc trưng")
    # Xác nhận mã băm của trọng số và các tệp dữ liệu trước khi nạp.
    for path,k in [(artifact,"artifact_sha256"),(SPLIT,"split_sha256"),(REPORT/"external.json","external_sha256"),
                   (safe("reports/v3/clips.json"),"original_sha256")]:
        if sha(path)!=info[k]:
            raise ValueError("Không khớp dữ liệu v4")
    return info,joblib.load(artifact),dataset()


def test(use_balanced=False):
    info,model,data = load_v4(use_balanced)
    test_set = [c for c in data if c["split"]=="test"]
    cache = cache_for_set(test_set)
    summary,records = {},[]
    candidates = ([("v4-balanced",(info,model))] if use_balanced else
                  [("pilot",load_model()),("v3",load_frozen()[:2]),("v4",(info,model))])
    for name,(meta,clf) in candidates:
        details = evaluate_model(meta,clf,test_set,cache)
        records.extend(dict(model=name,**r) for r in details)
        summary[name] = {"all":metrics(details), **{source:metrics([r for r in details if r["dataset"]==source])
                                                  for source in ["GMDCSA24","VARISHTA"]}}
        print(name,summary[name]["all"],flush=True)
    # Lưu kết quả bản thử nghiệm riêng để giữ nguyên báo cáo ban đầu.
    prefix = "balanced_" if use_balanced else ""
    write_rows(REPORT/(prefix+"test_cases.csv"),records)
    write_json(REPORT/(prefix+"test.json"),summary)


if __name__=="__main__":
    p = argparse.ArgumentParser()
    steps = {"train":train,"test":test,"balanced":balanced,"balanced-test":lambda: test(True)}
    p.add_argument("step",choices=list(steps))
    steps[p.parse_args().step]()
