"""Reads back what test_dvr_time recorded: python check_dvr_time.py DIR (needs ffmpeg and ffprobe on PATH)."""
import json, pathlib, subprocess, sys
from concurrent.futures import ThreadPoolExecutor


def check(meta_file):
    meta = json.loads(meta_file.read_text())
    mp4 = meta_file.with_suffix("")
    pts = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "frame=pts_time", "-of", "csv=p=0", mp4],
                         capture_output=True, text=True, check=True).stdout.split()
    # 11 x 4 pixels: each one a block of the picture, so a bit of its time
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", mp4, "-vf", "scale=11:4:flags=area,format=gray", "-fps_mode", "passthrough",
                          "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    off = []
    for i, t in enumerate(pts):
        ms = sum((raw[i * 44 + b] > 125) << b for b in range(44))
        if ms > 1e12:  # not one of the black pictures of the hold
            off.append((float(t.strip(",")) , meta["start_ms"] + float(t.strip(",")) * 1000 - ms))
    # the first second of a file: starting the encoder takes up to 0.6 s, and the picture after it stands in for that time
    d = sorted(o for t, o in off if t > 1)
    late = [o for t, o in off if t > off[-1][0] - 3]
    return meta["slot"], (f"slot {meta['slot']}: {len(d)} of {len(pts)} pictures, {float(pts[-1].strip(',')):.1f} s; video time minus true time, after the first second, ms: "
                          f"min {d[0]:.0f}, median {d[len(d) // 2]:.0f}, max {d[-1]:.0f}, last 3 s {sum(late) / len(late):.0f}"), max(-d[0], d[-1])


files = sorted(pathlib.Path(sys.argv[1]).rglob("*.mp4.json"))
with ThreadPoolExecutor() as pool:
    results = sorted(pool.map(check, files))
for _, text, _ in results:
    print(text)
worst = max(w for _, _, w in results)
print(f"worst: {worst:.0f} ms")
sys.exit(worst > 100)
