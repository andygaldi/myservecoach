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
near contact. Optional "start" and "end" (clip seconds) cut the window short where an edited clip
cuts to another shot inside it, so no frame of the next shot lands in the fixture. Optional
"server_xy" ([x, y], fractions of the frame from its top left, after mirroring) marks where the
server stands in the window's first frame: the pose model then follows the person nearest that
point frame to frame instead of taking the largest person, which in side-on footage can be a
spectator sitting closer to the camera. Writes tests/fixtures/pro_serves/<id>.json.gz and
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


def serve_window(peak: float, start: float | None = None, end: float | None = None) -> tuple[float, float]:
    """The clip-time window kept around `peak`, narrowed to [start, end] where given."""
    low, high = peak - WINDOW_BEFORE, peak + WINDOW_AFTER
    return (low if start is None else max(low, start)), (high if end is None else min(high, end))


# Keypoints below this score do not count toward a person's centre when following the server.
TRACK_MIN_SCORE = 0.3


def nearest_person(people_xy: list[tuple[float, float] | None], centre: tuple[float, float]) -> int | None:
    """Index of the person whose centre (frame fractions) is nearest `centre`; None if no person
    has a centre."""
    found = [(i, xy) for i, xy in enumerate(people_xy) if xy is not None]
    if not found:
        return None
    return min(found, key=lambda p: (p[1][0] - centre[0]) ** 2 + (p[1][1] - centre[1]) ** 2)[0]


def build_serve_fixture(
    video: Path, peak: float, mirrored: bool, start: float | None = None, end: float | None = None,
    server_xy: tuple[float, float] | None = None,
):
    # Imported here so the pure reader above stays importable without the models.
    import numpy as np
    from rtmlib import Body

    from app.models import Frame
    from app.services.object_detection import get_object_detection_model
    from app.services.pose_model import get_pose_model, image_aspect_ratio, map_coco17_to_backend_schema

    pose, detector = get_pose_model(), get_object_detection_model()
    # Same detector and pose checkpoint as pose.infer; only the choice among the people differs.
    body = Body(backend=pose.backend, device=pose.device) if server_xy is not None else None
    centre = server_xy
    frames, detections = [], []
    low, high = serve_window(peak, start, end)
    for ts, img in iter_window_frames(video, low, high, FRAME_STRIDE, mirrored):
        if body is None:
            keypoints = pose.infer(img)
        else:
            h, w = img.shape[:2]
            people, scores = body(img)
            centres = [
                (float(np.mean(k[sc > TRACK_MIN_SCORE, 0])) / w, float(np.mean(k[sc > TRACK_MIN_SCORE, 1])) / h)
                if (sc > TRACK_MIN_SCORE).any() else None
                for k, sc in zip(people, scores)
            ]
            i = nearest_person(centres, centre)
            keypoints = {} if i is None else map_coco17_to_backend_schema(people[i], scores[i], w, h)
            if i is not None:
                centre = centres[i]
        frames.append(Frame(timestamp=ts, keypoints=keypoints, aspect_ratio=image_aspect_ratio(img)))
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
        frames, detections = build_serve_fixture(
            Path(row["video"]), row["peak"], row["mirrored"], row.get("start"), row.get("end"), row.get("server_xy")
        )
        write_fixture(frames, out)
        write_detections(detections, DETECTION_DIR / f"{row['id']}.json.gz")
        print(f"wrote {row['id']}: {len(frames)} frames", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
