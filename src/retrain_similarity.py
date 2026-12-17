"""Flag similar moving sequences for inspection. No automatic relabeling."""
import numpy as np
from PIL import Image, ImageOps

from .retrain_scan import BASE, key
from .review import VIDEOS
from .storage import rows, safe, write_rows


def signature(row):
    with np.load(BASE / (key(row) + ".npz")) as a:
        ts = a["t"][::int(a["stride"])]
    with Image.open(BASE / (key(row) + ".jpg")) as img:
        w, h = (104, 144) if row["expected_label"] == "Fall" else (70, 90)
        samples = []
        # Mỗi giây lấy ảnh gần mốc nhất từ bảng ảnh xem trước.
        for t in np.arange(0, ts[-1]+0.01, 1.0):
            idx = int(np.argmin(abs(ts-t)))
            x, y = idx%12*w, idx//12*h
            frame = img.crop((x, y, x+w, y+h))
            thumb = ImageOps.fit(frame, (10, 16))
            samples.append(np.asarray(thumb, dtype=np.float32))
    return np.stack(samples).reshape(len(samples), -1)


def compare(items):
    # At 1 Hz, nearest matches must persist for 5 consecutive seconds.
    names, data = [], []
    for i, (name, clip) in enumerate(items):
        if len(clip) < 5:
            continue
        names.extend([i]*len(clip))
        data.append(clip)
    features = np.vstack(data)
    group = np.array(names)
    ok = np.arange(len(names)-4)
    # Loại các cửa sổ năm giây kéo dài sang video kế tiếp.
    ok = ok[group[ok]==group[ok+4]]
    ss = np.sum(features**2, axis=1)
    pairs = {}
    # So sánh theo lô để giới hạn bộ nhớ khi tính khoảng cách.
    for start in range(0, len(ok), 96):
        indices = ok[start:start+96]
        dist = np.zeros((len(indices), len(ok)), dtype=np.float32)
        for offset in range(5):
            a, b = indices+offset, ok+offset
            dist += ss[a,None]+ss[b]-2*(features[a]@features[b].T)
        # Bỏ so sánh một clip với chính nó và các cặp đã xét theo chiều ngược lại.
        dist[group[indices,None] >= group[ok]] = np.inf
        for i, j in zip(*np.where(dist < 5 * features.shape[1] * 12**2)):
            a, b = indices[i], ok[j]
            pair = (group[a],group[b])
            val = max(0, float(dist[i,j])/(5*features.shape[1]))**.5
            # Giữ đoạn giống nhất của mỗi cặp video để kiểm tra thủ công.
            if pair not in pairs or val < pairs[pair][0]:
                pairs[pair] = (val, a, b)
    result = []
    for (i,j), (val,a,b) in sorted(pairs.items(),key=lambda p:p[1]):
        result.append(dict(first=items[i][0], second=items[j][0],
                           t1=int(a-np.searchsorted(group,i)), t2=int(b-np.searchsorted(group,j)),
                           rmse=round(val,3)))
    return result


if __name__ == "__main__":
    clips = [r for r in rows(VIDEOS) if r["status"] != "exclude"]
    matches = compare([(r["video_id"],signature(r)) for r in clips])
    write_rows(safe("reports/v3/similar.csv"), matches, ["first","second","t1","t2","rmse"])
    print(len(matches), matches[:12])
