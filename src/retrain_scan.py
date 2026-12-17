"""Build resumable, local audit data. No changes to accepted labels or models."""
import argparse
import io
import json
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

import numpy as np
from PIL import Image, ImageOps

from .keypoints import metadata
from .pose import CONFIG, Pose, video_frames
from .review import VIDEOS, rotation_for
from .storage import atomic, rows, safe, sha

BASE = safe("data/processed/audit_v3")
POSE = None


def key(row):
    return row["video_id"].replace("/", "_")


def scan(row):
    global POSE
    path = safe(row["relative_path"])
    name = key(row)
    dest = BASE / (name + ".npz")
    preview = BASE / (name + ".jpg")
    meta = json.dumps(metadata(row, CONFIG), sort_keys=True)
    # Chỉ bỏ qua clip đã xử lý khi cả ảnh xem trước và dữ liệu khớp còn phù hợp.
    if dest.exists() and preview.exists():
        with np.load(dest) as cached:
            if str(cached["metadata"]) == meta:
                return "cached"
    if sha(path) != row["sha256"]:
        raise ValueError("checksum")
    if POSE is None:
        POSE = Pose()
    # Lấy ảnh xem trước dày hơn cho clip có khả năng ngã.
    stride = 2 if row["expected_label"] == "Fall" else 10
    observations, thumbs = [], []
    for i, (t, image) in enumerate(video_frames(path, CONFIG["sample_hz"], rotation_for(row))):
        observations.append(POSE.observe(t, image))
        if i % stride == 0:
            size = (104, 144) if stride == 2 else (70, 90)
            thumb = image.copy() if image.width < 128 else image.reduce(max(1, image.width // 250))
            thumbs.append(ImageOps.pad(thumb, size, color="#131820"))
    # Kiểm tra đã đọc tới gần cuối video trước khi lưu kết quả.
    if not observations or abs(observations[-1].t - float(row["duration_s"])) > 0.6:
        raise ValueError("duration")
    w, h = size
    sheet = Image.new("RGB", (w * 12, h * ((len(thumbs)+11)//12)))
    for i, im in enumerate(thumbs):
        sheet.paste(im, ((i%12)*w, (i//12)*h))
    data = io.BytesIO()
    sheet.save(data, format="JPEG", quality=88)
    atomic(preview, data.getvalue())
    buf = io.BytesIO()
    np.savez_compressed(buf, metadata=meta, stride=stride,
                        t=[o.t for o in observations], width=observations[0].width,
                        height=observations[0].height, joints=[o.points for o in observations])
    atomic(dest, buf.getvalue())
    return len(observations)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    BASE.mkdir(parents=True, exist_ok=True)
    videos = sorted((r for r in rows(VIDEOS) if r["status"] != "exclude"),
                    key=lambda r: (r["expected_label"], r["subject_id"], r["video_id"]))
    start = time.monotonic()
    errors = []
    # Chia video cho các tiến trình và ghi lại từng lỗi để có thể chạy tiếp.
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(scan, v):v for v in videos}
        for i, future in enumerate(as_completed(futures), 1):
            v = futures[future]
            try:
                n = future.result()
            except Exception as ex:
                errors.append((key(v), str(ex)))
                print(errors[-1], flush=True)
                continue
            if i < 5 or i % 10 == 0:
                print(i, key(v), n, round(time.monotonic()-start), flush=True)
    if errors:
        raise RuntimeError(errors)


if __name__ == "__main__":
    main()
