"""Download only the pinned videos, labels and license from the authors' repository."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import re
import time
from urllib.parse import quote
from urllib.request import urlopen

from .storage import safe, atomic, write_rows

REPO = "ekramalam/GMDCSA24-A-Dataset-for-Human-Fall-Detection-in-Videos"
REV = "5abac7693229900cf80f722e878fbb119211fc1c"
RAW = safe("data/raw/gmdcsa24")
REPORT = safe("reports/v4")


def read(url, limit):
    for i in range(4):
        try:
            with urlopen(url, timeout=60) as resp:
                data = resp.read(limit+1)
                if len(data) > limit:
                    raise ValueError("Oversize response")
                return data
        except OSError:
            if i == 3:
                raise
            time.sleep(2**i)


def download(item):
    name, size = item["path"], item["size"]
    path = safe(name, RAW)
    url = f"https://raw.githubusercontent.com/{REPO}/{REV}/{quote(name)}"
    data = path.read_bytes() if path.exists() else read(url, size)
    # Git tính mã đối tượng từ cả phần đầu chứa kích thước và nội dung tệp.
    obj = hashlib.sha1(f"blob {size}\0".encode()+data).hexdigest()
    if len(data) != size or obj != item["sha"]:
        raise ValueError("Content mismatch: "+name)
    if not path.exists():
        atomic(path, data)
    return dict(name=name, size=size, sha256=hashlib.sha256(data).hexdigest(), source=url)


def main(demo=False):
    RAW.mkdir(exist_ok=True, parents=True)
    tree = json.loads(read(f"https://api.github.com/repos/{REPO}/git/trees/{REV}?recursive=1", 1000000))
    # Chỉ chọn video, nhãn và thông tin nguồn của đúng phiên bản đã ghim.
    files = [f for f in tree["tree"] if f["type"] == "blob" and re.fullmatch(
        r"LICENSE|README\.md|Subject [1-4]/(?:ADL|Fall)(?:\.csv|/\d\d\.mp4)", f["path"])]
    total = sum(f["size"] for f in files)
    print("Files",len(files),total,flush=True)
    if tree.get("truncated") or len(files)!=170 or total>2_500_000_000:
        raise ValueError("Unexpected tree")
    # Chế độ demo chỉ cần năm clip kiểm thử và thông tin nguồn.
    if demo:
        wanted = {"LICENSE", "README.md", "Subject 4/Fall/07.mp4"}
        wanted.update(f"Subject 4/ADL/{num}.mp4" for num in ("08", "10", "15", "16"))
        files = [f for f in files if f["path"] in wanted]
        if len(files) != len(wanted):
            raise ValueError("Incomplete demo file list")
        print("Demo", len(files), sum(f["size"] for f in files), flush=True)
    files.sort(key=lambda f:(f["path"].endswith(".mp4"), "/ADL/" in f["path"], f["path"]))
    results = []
    with ThreadPoolExecutor(4) as pool:
        futures = [pool.submit(download, f) for f in files]
        for f, task in zip(files, futures):
            try:
                results.append(task.result())
            except Exception as e:
                print(f["path"],repr(e),flush=True)
            if len(results)%20==0:
                print("Verified",len(results),flush=True)
    if len(results)!=len(files):
        raise RuntimeError("Incomplete. Rerun to resume.")
    # Giữ nguyên danh sách đầy đủ khi chỉ tải bộ demo.
    if not demo:
        write_rows(REPORT/"downloads.csv", results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true", help="Only fetch the five MP4s used by the tests and source notices")
    main(parser.parse_args().demo)
