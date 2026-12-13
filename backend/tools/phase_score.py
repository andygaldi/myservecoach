#!/usr/bin/env python3
"""
phase_score.py — scores detect_phases against hand-labeled phase timestamps, per phase.

Reads label files in the segmentation_ground_truth.json / behind_server_phase_labels.json shape
and runs the real pose model and object detector over the clips in backend/tools/calibration_data/
(gitignored). Pose keypoints and detections are cached per clip (detections per weights and size) so a heuristic
change is re-scored without re-running either model.

Usage:
    python backend/tools/phase_score.py --view open_side  --labels backend/tools/segmentation_ground_truth.json
    python backend/tools/phase_score.py --view behind_server \\
        --labels backend/tools/behind_server_phase_labels.json --clips-dir backend/tools/calibration_data/behind_server
    --weights yolo11m.pt / --image-size 640 select the detector under test; --cache-dir keeps keypoints.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.engine.context import ServeContext
from app.engine.phases import detect_phases, segment_serves, slice_detections_by_segments
from app.models import Detection, Frame, ServePhase
from tools.left_right_check import load_fixture, write_detections, write_fixture

_TOOLS_DIR = Path(__file__).parent
STRIDE = 2


def score_clip(
    frames: list[Frame],
    detections: list[list[Detection]],
    serves: list[dict],
    tolerances: dict[str, float],
    context: ServeContext,
) -> tuple[int, list[str]]:
    """Detected serve count, and one line per labeled phase outside its tolerance."""
    segments = segment_serves(frames, context=context)
    if len(segments) != len(serves):
        return len(segments), [f"expected {len(serves)} serve(s), detected {len(segments)}"]
    misses: list[str] = []
    per_segment = slice_detections_by_segments(detections, segments)
    for serve, segment, dets in zip(serves, segments, per_segment):
        phases = detect_phases(segment, dets, context=context)
        for name, expected in serve["phases"].items():
            if expected is None:
                continue
            frame = phases[ServePhase(name)]
            if frame is None:
                misses.append(f"serve {serve['serve_index']} {name}: got None, labeled {expected:.3f}")
                continue
            delta = frame.timestamp - expected
            if abs(delta) > tolerances[name]:
                misses.append(f"serve {serve['serve_index']} {name}: {delta:+.3f}s (tolerance {tolerances[name]})")
    return len(segments), misses


def load_detections(path: Path) -> list[list[Detection]]:
    import gzip

    with gzip.open(path, "rt") as f:
        return [[Detection.model_validate(d) for d in frame] for frame in json.load(f)]


# From behind, release is read at the hand-speed peak, which runs up to 0.1 s ahead of the frame
# where the ball visibly leaves the hand, so release is widened past the label file's 0.075 s.
# tests/test_behind_server.py scores against the same value.
BEHIND_RELEASE_TOLERANCE = 0.15


def _tolerances(labels: dict, view: str = "open_side") -> dict[str, float]:
    base = labels.get("phase_tolerances") or labels["tolerances"]
    tolerances = {**{p.value: labels.get("tolerance_seconds", 0.15) for p in ServePhase}, **base}
    if view == "behind_server":
        tolerances["release"] = BEHIND_RELEASE_TOLERANCE
    return tolerances


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--view", choices=["open_side", "behind_server"], required=True)
    p.add_argument("--labels", type=Path, required=True)
    p.add_argument("--clips-dir", type=Path, default=_TOOLS_DIR / "calibration_data")
    p.add_argument("--cache-dir", type=Path, required=True, help="Keypoint cache; filled on first run.")
    p.add_argument("--weights", default="yolo11n.pt")
    p.add_argument("--image-size", type=int, default=None, help="Detector input size; default is the app's.")
    args = p.parse_args()

    from app.services.object_detection import DETECTION_IMAGE_SIZE, ObjectDetectionModel
    from app.services.pose_model import get_pose_model, image_aspect_ratio
    from app.services.video_sampler import sample_video_frames

    detector = ObjectDetectionModel(weights=args.weights, image_size=args.image_size or DETECTION_IMAGE_SIZE)
    labels = json.loads(args.labels.read_text())
    tolerances = _tolerances(labels, args.view)
    context = ServeContext(view=args.view)
    args.cache_dir.mkdir(parents=True, exist_ok=True)

    total = missed = 0
    for name, serves in labels["videos"].items():
        video = args.clips_dir / name if Path(name).suffix else next(args.clips_dir.glob(f"{name}.*"))
        sampled = sample_video_frames(video, STRIDE)
        cache = args.cache_dir / f"{video.stem}.json.gz"
        if cache.exists():
            frames = load_fixture(cache)
        else:
            pose = get_pose_model()
            frames = [Frame(timestamp=ts, keypoints=pose.infer(img), aspect_ratio=image_aspect_ratio(img)) for ts, img in sampled]
            write_fixture(frames, cache)
        det_cache = args.cache_dir / f"{video.stem}.{Path(args.weights).stem}-{detector.image_size}.dets.json.gz"
        if det_cache.exists():
            detections = load_detections(det_cache)
        else:
            detections = [detector.infer(img) for _, img in sampled]
            write_detections(detections, det_cache)
        count, misses = score_clip(frames, detections, serves, tolerances, context)
        labeled = sum(1 for s in serves for v in s["phases"].values() if v is not None)
        total += labeled
        missed += len(misses)
        print(f"{video.stem}: {len(misses)} miss(es) of {labeled} labels")
        for m in misses:
            print(f"    {m}")
    print(f"TOTAL {missed} miss(es) of {total} labels")
    return 0


if __name__ == "__main__":
    sys.exit(main())
