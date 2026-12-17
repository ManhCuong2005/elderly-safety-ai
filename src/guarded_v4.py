"""Exploratory operating point for the trained gradient boosting model."""
from .retrain_v4 import (REPORT, cache_for_set, cases, evaluate_model, load_v4, metrics,
                         predict, traces_for)
from .storage import read_json, write_json, write_rows

GUARD = REPORT/"guarded.json"


def select():
    if GUARD.exists():
        raise ValueError("Frozen operating point exists.")
    info, model, data = load_v4(True)
    val = [c for c in data if c["split"] == "validation"]
    cfg = info["config"]
    cache = cache_for_set(val)
    # Lấy điểm từ bộ phân loại trước bước lọc chuyển động.
    frames = traces_for(val,cache,cfg)
    points, x, proba = predict(frames,model.classifier)
    trials = []
    # Require shoulders and hips to descend at least 30% of torso scale
    # together within 0.55s. Rank on validation only, penalizing extra events.
    for drop in [.3,.4,.5,.6,.7,.8]:
        for r,p in zip(points,model.filter(x,proba,drop)[:,1]):
            r["score"] = float(p)
        for threshold in [.5,.6,.7,.8,.85,.9,.95,.975,.99]:
            stats = metrics(cases(val,frames,cfg,threshold))
            f1 = 2*stats["detected"]/(stats["falls"]+stats["detected"]+stats["false"]+stats["other"])
            trials.append(dict(min_drop=drop,threshold=threshold,event_f1=f1,**stats))
    # Ưu tiên cấu hình không báo ở clip có cảnh ngủ, sau đó so F1 theo sự kiện.
    best = min(trials,key=lambda r:(r["sleep_alerted"]>0,-r["event_f1"],r["false"],-r["min_drop"],-r["threshold"]))
    model.min_drop = best["min_drop"]
    info.update(threshold=best["threshold"],selected=best,validation_detected=best["detected"],
                model_id="v4-motion-"+info["artifact_sha256"][:12]+"-"+str(int(100*best["min_drop"]))+"-"+str(int(1000*best["threshold"])),
                selection="validation event F1, strong descent and prefer zero sleep alerts")
    details = evaluate_model(info,model,val,cache)
    assert all(best[k] == v for k,v in metrics(details).items())
    write_rows(REPORT/"guarded_validation.csv",trials)
    write_rows(REPORT/"guarded_validation_cases.csv",details)
    write_json(GUARD,info)
    print("validation",best,flush=True)


def load_guarded():
    # Dùng lại trọng số v4-balanced với ngưỡng riêng của v4-motion.
    base, model, data = load_v4(True)
    info = read_json(GUARD)
    if not info or any(info[k]!=base[k] for k in ("artifact_sha256","split_sha256","config","feature_schema")):
        raise ValueError("Missing or inconsistent v4-motion settings")
    model.min_drop = info["selected"]["min_drop"]
    return info,model,data


def evaluate():
    info,model,data = load_guarded()
    clips = [c for c in data if c["split"]=="test"]
    details = evaluate_model(info,model,clips,cache_for_set(clips))
    write_rows(REPORT/"guarded_test_cases.csv",[dict(model="v4-motion",**r) for r in details])
    # Tính kết quả chung và tách riêng từng nguồn dữ liệu.
    result = {"all":metrics(details),**{s:metrics([r for r in details if r["dataset"]==s])
                                      for s in ["GMDCSA24","VARISHTA"]}}
    write_json(REPORT/"guarded_test.json",{"v4-motion":result})
    print("test",result["all"],flush=True)


if __name__=="__main__":
    if not GUARD.exists():
        select()
    evaluate()
