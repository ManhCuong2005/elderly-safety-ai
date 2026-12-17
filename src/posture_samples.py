"""Static samples only. Times select individual labelled images, never motion features."""
import csv

import numpy as np
from PIL import Image

from .keypoints import get_keypoints
from .pose import CONFIG, Observation, Pose
from .posture import TRAIN_PEOPLE, TEST_PEOPLE
from .retrain_v3 import cache_for
from .review import VIDEOS
from .storage import read_json, rows, safe, sha
from .train import connected_people, load_split, related_videos

# (actor, ADL number, start, end) in GMDCSA24. Avoid transitions and mixed-action intervals.
STILLS = {
    "Standing": [(1,12,3.9,4.6),(2,7,.5,12),(2,18,3,10),(4,14,4.3,7.5),(4,19,3.7,5.8)],
    "Sitting": [(1,5,4,9),(1,7,.5,6),(1,11,4,8),(1,13,4,5.8),(1,15,4.6,6.8),
                (2,1,.5,6),(2,14,5.5,10),(2,15,1,9),(2,23,.6,6),
                (2,9,4.4,9),(2,13,1.4,3.8),(2,19,1.5,10),(2,20,4.5,10),
                (4,1,1,10),(4,3,1,7),(4,4,1,11),(4,13,.5,4.5)],
    "Lying": [(1,1,3,7.8),(1,2,2.2,5.8),(1,3,2,5.5),(1,4,0,1),
              (2,3,8.7,10.8),(2,12,3.5,6.5),(2,16,9.6,10.7),
              (4,8,0,.8),(4,10,5.8,11.8),(4,15,1.9,4.9),(4,16,3.6,6.8)],
    "Bending": [(1,15,1.9,2.25),(2,4,1.4,4.5),(2,6,2.6,3.5),(2,8,1.5,3.7),
                (2,8,7,9.2),(2,21,1.7,3.9),(4,14,2.8,3.2),(4,17,1.95,2.75),(4,19,1.8,2.8)]
}

# Extra check after model selection, held out from posture tuning.
CHECK = {"Standing": [(3,2,1,8),(3,10,1,10),(3,11,3,11)],
         "Sitting": [(3,1,1,7),(3,12,1.3,7.5),(3,13,.5,7.5),(3,17,1,11),(3,20,1,8)],
         "Lying": [(3,3,0,.7),(3,8,1.6,3.8),(3,9,0,1.8)],
         "Bending": [(3,4,1,2.2),(3,5,2,2.9)]}


def samples():
    clips = [c for c in rows(VIDEOS) if c["original_label"] in ("Standing","Sitting")
             and c["subject_id"] in TRAIN_PEOPLE | TEST_PEOPLE and c["status"] != "exclude"]
    # Gom các mã cùng người trước khi đối chiếu với tập train té ngã.
    groups = connected_people([*clips, *related_videos()])
    main = {groups[c["subject_id"]]: c["split"] for c in load_split()}
    if not all(main[groups[p]] == "train" for p in TRAIN_PEOPLE):
        raise ValueError("Unexpected train split")
    for c in clips:
        person = c["subject_id"]
        split = "train" if person in TRAIN_PEOPLE else "test"
        # Lấy mẫu thưa từ các khung đã trích, mỗi ảnh là một mẫu độc lập.
        for obs in cache_for(c)[::5]:
            if 1 <= obs.t <= 25:
                yield split,groups[person],c["video_id"],c["original_label"],obs

    # Chỉ lấy ảnh nằm trong các khoảng đã gán nhãn tư thế.
    external = {c["video_id"]:c for c in read_json(safe("reports/v4/external.json"))}
    for label, intervals in STILLS.items():
        for actor, num, start, end in intervals + CHECK[label]:
            vid = f"GMDCSA24/S{actor}/ADL/{num:02}"
            c = external[vid]
            if c["split"] != {1:"train",2:"train",3:"validation",4:"test"}[actor]:
                raise ValueError(vid)
            for obs in get_keypoints(c, CONFIG)[::2]:
                if start <= obs.t <= end:
                    yield c["split"],c["subject_id"],vid,label,obs

    # Google ML Kit image landmark samples. Map BlazePose indices to MoveNet in 2D.
    path = safe("data/raw/static_pose/google_squats.csv")
    if sha(path) != "954adb4ccab4363f3e2cd83d0123bca193ac6d806731995d65283006658e9b3e":
        raise ValueError("Check Google ML Kit squat samples")
    with path.open(encoding="utf-8",newline="") as f:
        for name, action, *coords in csv.reader(f):
            xyz = np.array(coords, dtype=float).reshape(33,3)
            # Chọn 17 điểm theo thứ tự MoveNet và thay trục sâu bằng độ tin cậy.
            points = xyz[[0,2,5,7,8,11,12,13,14,15,16,23,24,25,26,27,28]]
            points[:,2] = 1
            size = int(np.ptp(points[:,:2],axis=0).max())
            yield "train","MLKit","MLKit/"+action,"Squatting",Observation(0,size,size,points)

    pose = Pose()
    hashes = set()
    for split, count in (("train",120), ("test",45)):
        files = sorted(safe("data/raw/static_pose/zenodo/" + split).glob("*.jpg"))
        if len(files) != count:
            raise ValueError("Check Zenodo squat images")
        for path in files:
            path = safe(path.name, path.parent)
            # So mã băm để phát hiện ảnh trùng giữa các tập.
            digest = sha(path)
            if digest in hashes:
                raise ValueError("Duplicate squat image")
            hashes.add(digest)
            with Image.open(path) as img:
                # Zenodo provides split folders, not person IDs.
                yield split,None,"Zenodo/"+split+"/"+path.name,"Squatting",pose.observe(0,img)

    # Stills of a single actor, excluding partial squats and transitions.
    for label, names in {"Squatting":["squat-arms-up","squat2","squat3","squat4","squat5"],
                         "Bending":["bend-2","bend-touch-toes","bend","stand-bend-forward"],
                         "Sitting":["sit"],"Lying":["lie"]}.items():
        for name in names:
            with Image.open(safe(f"data/raw/static_pose/{name}.jpg")) as img:
                yield "test","Ogbuitepu","static_pose/"+name,label,pose.observe(0,img)
