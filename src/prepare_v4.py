"""Prepare GMDCSA24 with author-provided onset times and actor-disjoint splits."""
import csv
import re
from concurrent.futures import ProcessPoolExecutor, as_completed
from .download_v4 import RAW, REPORT
from .keypoints import get_keypoints
from .pose import Pose, CONFIG, video_info
from .storage import ROOT, rows, safe, write_json, write_rows

POSE = None


def onset_for(note):
    # Tìm mốc bắt đầu ngã trong cùng một mục nhãn để tránh đọc nhầm mốc ngồi.
    start = re.search(r"Fall(?:ing)?\s*\([^;,\[]*\[\s*([\d.]+)", note, re.I)
    if start:
        return float(start[1])
    # S4/15: missing onset. Use the annotated end of sitting as an estimate.
    sitting = re.search(r"Falling \(FW\);\s*Sitting\[0 to ([\d.]+)\]", note, re.I)
    if sitting:
        return float(sitting[1])
    raise ValueError(note)


def build_clip(item):
    global POSE
    name = item["name"]
    folder, activity, filename = name.split("/")
    actor = int(folder[-1])
    path = safe(name, RAW)
    # Ghép tên MP4 với đúng một dòng chú thích của người tham gia.
    with safe(f"{folder}/{activity}.csv", RAW).open(encoding="utf-8-sig", newline="") as f:
        records = [r for r in csv.reader(f) if r and r[0].strip().lower() == filename.lower()]
    if len(records) != 1:
        raise ValueError(name)
    record = records[0]
    meta = video_info(path)
    duration = meta["duration_s"]
    note = ",".join(record[4:]).strip()
    fall = activity == "Fall"
    onset = None
    if fall:
        onset = onset_for(note)
        if not 0 <= onset < duration:
            raise ValueError((name, onset, duration))
    vid = f"GMDCSA24/S{actor}/{activity}/{filename[:-4]}"
    # Chia theo người để một người không xuất hiện ở nhiều tập.
    clip = dict(**meta, video_id=vid, relative_path=path.relative_to(ROOT).as_posix(),
                subject_id=f"GMD-S{actor}", sha256=item["sha256"], recording_id=vid,
                original_label=activity, label="Fall" if fall else "No_Fall",
                split={1:"train",2:"train",3:"validation",4:"test"}[actor],
                note=note, onset_s=onset, impact_s=None, negative=[] if fall else [[0.,duration]],
                sleep=bool(not fall and "sleep" in note.lower()),
                source_label="GMDCSA24", source=item["source"])
    # Mỗi tiến trình chỉ khởi tạo MoveNet một lần cho các clip được giao.
    if POSE is None:
        POSE = Pose()
    obs = get_keypoints(clip, CONFIG, POSE)
    # Phát hiện trường hợp quá trình đọc video dừng sớm.
    if abs(obs[-1].t-duration) > .6:
        raise ValueError((name, duration, obs[-1].t))
    clip["frames"] = len(obs)
    return clip


def main():
    files = [r for r in rows(REPORT/"downloads.csv") if r["name"].endswith(".mp4")]
    if len(files)!=160 or len({f["sha256"] for f in files})!=160:
        raise ValueError("Check downloaded set and duplicates")
    result, failed = [], []
    with ProcessPoolExecutor(4) as pool:
        tasks = {pool.submit(build_clip, f):f for f in files}
        for task in as_completed(tasks):
            try:
                result.append(task.result())
                if len(result)%20==0:
                    print(len(result), "clips processed",flush=True)
            except Exception as ex:
                print(tasks[task]["name"], str(ex),flush=True)
                failed.append(tasks[task]["name"])
    if failed:
        raise ValueError(failed)
    result.sort(key=lambda c:c["video_id"])
    write_json(REPORT/"external.json", result)
    write_rows(REPORT/"external.csv", result)


if __name__ == "__main__":
    main()
