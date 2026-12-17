"""v5.1 dùng trọng số v5 và phát cảnh báo sau một lần đạt ngưỡng."""
import argparse

from .retrain_v4 import cache_for_set, evaluate_model, metrics
from .retrain_v5 import evaluate_test, load_v5, select_threshold
from .storage import read_json, safe, write_json, write_rows


REPORT = safe("reports/v5.1")
INFO = REPORT / "classifier.json"


def select():
    if INFO.exists():
        raise ValueError("Đã chốt cấu hình v5.1. Dùng Evaluate để đánh giá lại.")
    base, model, clips = load_v5()
    val = [c for c in clips if c["split"] == "validation"]
    cache = cache_for_set(val)
    # Giữ nguyên bộ lọc chuyển động để chỉ so sánh ngưỡng và số lần đạt ngưỡng.
    cfg = dict(base["config"], alarm_streak=1)
    best, trials = select_threshold(model.classifier, val, cache, cfg, drops=(model.min_drop,))
    info = dict(base, config=cfg, selected=best, threshold=best["threshold"],
                validation_detected=best["detected"], base_model_id=base["model_id"],
                model_id=f"v5.1-{base['artifact_sha256'][:12]}-{round(1000 * best['threshold'])}")
    details = evaluate_model(info, model, val, cache)
    if any(best[k] != v for k, v in metrics(details).items()):
        raise ValueError("Kết quả phát lại v5.1 khác kết quả chọn ngưỡng.")
    write_rows(REPORT / "validation.csv", trials)
    write_rows(REPORT / "validation_cases.csv", details)
    write_json(INFO, info)
    print(info["model_id"], "validation", best, flush=True)


def load_v51():
    info = read_json(INFO)
    if not info:
        raise ValueError("Chưa có cấu hình v5.1. Chạy Train -ModelVersion v5.1 trước.")
    base, model, clips = load_v5()
    # Không dùng cấu hình đã chốt nếu trọng số, dữ liệu hoặc cách trích đặc trưng thay đổi.
    keys = ("artifact_sha256", "split_sha256", "original_sha256", "external_sha256",
            "feature_schema", "movenet", "classifier")
    if (any(info[k] != base[k] for k in keys)
            or info["config"] != dict(base["config"], alarm_streak=1)
            or info["selected"]["min_drop"] != model.min_drop
            or info["threshold"] != info["selected"]["threshold"]
            or not 0 < info["threshold"] <= 1):
        raise ValueError("Cấu hình v5.1 không khớp với mô hình hoặc dữ liệu đã chốt.")
    return info, model, clips


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("train", "evaluate"))
    if parser.parse_args().action == "train":
        select()
    else:
        evaluate_test(*load_v51(), REPORT, "v5.1")
