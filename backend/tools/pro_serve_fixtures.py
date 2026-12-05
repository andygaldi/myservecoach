#!/usr/bin/env python3
"""
pro_serve_fixtures.py — P7h piece 1: turn serves found in public pro footage into the committed
keypoint and detection fixtures that tools/pro_phase_labels.json describes.

Each serve is one short window of a downloaded clip (git-ignored, tools/calibration_data/pros/).
Frames are read one at a time with OpenCV, never all at once: a 7-minute 1080p clip is tens of
gigabytes decoded. Frames of left-handers are mirrored before the pose model runs, so the model
reads them as right-handed and the joint names are not swapped a second time.

Usage:
    python backend/tools/pro_serve_fixtures.py CANDIDATES.json
    python backend/tools/pro_serve_fixtures.py CANDIDATES.json --only alcaraz_behind_ua54_0534

CANDIDATES.json is a list of {"id", "video", "peak", "mirrored"}; peak is the clip time (seconds)
near contact. Writes tests/fixtures/pro_serves/<id>.json.gz and
tests/fixtures/pro_serves_detections/<id>.json.gz, timestamps in clip time.
"""

import argparse
import json
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).parent.parent))

from tools.left_right_check import write_detections, write_fixture  # noqa: E402

FIXTURE_DIR = Path(__file__).parent.parent / "tests" / "fixtures" / "pro_serves"
DETECTION_DIR = Path(__file__).parent.parent / "tests" / "fixtures" / "pro_serves_detections"

# Seconds of clip kept before and after the peak: release to follow-through fits well inside it.
WINDOW_BEFORE = 2.2
WINDOW_AFTER = 1.2
# The app samples every second frame of a 30 or 60 fps clip; 60 fps pro clips use the same stride
# so a sampled frame is 1/30 s.
FRAME_STRIDE = 2


def iter_window_frames(video: Path, start: float, end: float, stride: int, mirrored: bool):
    """Yield (timestamp, image) every `stride`-th frame in [start, end], one frame in memory."""
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise ValueError(f"could not open video: {video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    first = max(0, int(start * fps))
    # Sampling is anchored to absolute frame numbers so every serve of a clip lands on the same grid.
    first += (-first) % stride
    cap.set(cv2.CAP_PROP_POS_FRAMES, first)
    idx = first
    try:
        while idx / fps <= end:
            ok, frame = cap.read()
            if not ok:
                break
            if idx % stride == 0:
                yield idx / fps, (cv2.flip(frame, 1) if mirrored else frame)
            idx += 1
    finally:
        cap.release()


def build_serve_fixture(video: Path, peak: float, mirrored: bool):
    # Imported here so the pure reader above stays importable without the models.
    from app.models import Frame
    from app.services.object_detection import get_object_detection_model
    from app.services.pose_model import get_pose_model, image_aspect_ratio

    pose, detector = get_pose_model(), get_object_detection_model()
    frames, detections = [], []
    for ts, img in iter_window_frames(video, peak - WINDOW_BEFORE, peak + WINDOW_AFTER, FRAME_STRIDE, mirrored):
        frames.append(Frame(timestamp=ts, keypoints=pose.infer(img), aspect_ratio=image_aspect_ratio(img)))
        detections.append(detector.infer(img))
    return frames, detections


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("candidates", type=Path)
    p.add_argument("--only", help="Only this serve id.")
    args = p.parse_args()

    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    DETECTION_DIR.mkdir(parents=True, exist_ok=True)
    for row in json.loads(args.candidates.read_text()):
        if args.only and row["id"] != args.only:
            continue
        out = FIXTURE_DIR / f"{row['id']}.json.gz"
        if out.exists():
            continue
        frames, detections = build_serve_fixture(Path(row["video"]), row["peak"], row["mirrored"])
        write_fixture(frames, out)
        write_detections(detections, DETECTION_DIR / f"{row['id']}.json.gz")
        print(f"wrote {row['id']}: {len(frames)} frames", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
