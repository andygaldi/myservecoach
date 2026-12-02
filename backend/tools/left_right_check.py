#!/usr/bin/env python3
"""
left_right_check.py — P7b step zero: does the pose model keep left and right straight from
behind the server?

Every rule and phase detector keys off anatomical joint names (left_wrist, right_shoulder).
From behind, the face and front-of-body cues that disambiguate sides are gone, so a model that
swaps sides on some frames would make everything downstream quietly wrong. This tool measures
that on real clips with two independent signals:

1. Identity swaps: between consecutive sampled frames, a joint pair "swaps" when pairing each
   joint with the *other* side's previous position explains the motion much better than pairing
   it with its own. A frame where three or more pairs swap at once is a flip frame.
2. Serve role: in every counted serve the toss (left) wrist must peak before the hitting
   (right) wrist. A model that had swapped roles would invert this.

Usage:
    python backend/tools/left_right_check.py CLIP.MOV [CLIP.MOV ...]
    python backend/tools/left_right_check.py --keypoints-dir DIR     # reuse cached keypoints
    python backend/tools/left_right_check.py CLIP.MOV --write-fixtures backend/tests/fixtures/behind_server
    python backend/tools/left_right_check.py CLIP.MOV --write-detections backend/tests/fixtures/behind_server_detections

Exits non-zero when any clip fails.
"""

import argparse
import gzip
import json
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.engine.angles import MIN_CONFIDENCE
from app.engine.phases import segment_serves_with_peaks
from app.models import Detection, Frame, Keypoint

JOINT_PAIRS = ("shoulder", "elbow", "wrist", "hip", "knee", "ankle")

# Pairs closer than this (normalized units) are touching or overlapping — which side is which is
# not observable, so they say nothing about identity.
MIN_PAIR_SEPARATION = 0.03
# A swap is flagged when the crossed pairing explains the motion this much better than the
# straight one.
SWAP_RATIO = 0.5
FLIP_FRAME_MIN_PAIRS = 3
# Real behind-server footage showed 19 flagged pairs in ~31,000 checked and no flip frame, so 1%
# of checked pairs flags a clear regression without tripping on tracker jitter.
MAX_SWAP_RATE = 0.01
# Frames the keypoints were sampled at (stride 2 on a 30fps clip) quantize the timing gap; any
# positive gap means the toss arm peaked first.
MIN_TOSS_LEAD_SECONDS = 0.0


@dataclass
class ClipResult:
    frames: int
    checked_pairs: int
    swapped_pairs: int
    flip_frames: int
    toss_leads: list[float] = field(default_factory=list)

    @property
    def swap_rate(self) -> float:
        return self.swapped_pairs / self.checked_pairs if self.checked_pairs else 0.0

    @property
    def passed(self) -> bool:
        return (
            self.flip_frames == 0
            and self.swap_rate <= MAX_SWAP_RATE
            and all(lead > MIN_TOSS_LEAD_SECONDS for lead in self.toss_leads)
        )


def _usable(frame: Frame, name: str) -> Keypoint | None:
    kp = frame.keypoints.get(name)
    return kp if kp is not None and kp.confidence >= MIN_CONFIDENCE else None


def _dist(a: Keypoint, b: Keypoint) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


def count_swaps(frames: list[Frame]) -> tuple[int, int, int]:
    """(pairs checked, pairs swapped, flip frames) over consecutive frames."""
    checked = swapped = flips = 0
    for prev, cur in zip(frames, frames[1:]):
        flagged = 0
        for joint in JOINT_PAIRS:
            l0, r0 = _usable(prev, f"left_{joint}"), _usable(prev, f"right_{joint}")
            l1, r1 = _usable(cur, f"left_{joint}"), _usable(cur, f"right_{joint}")
            if not (l0 and r0 and l1 and r1) or _dist(l0, r0) < MIN_PAIR_SEPARATION:
                continue
            checked += 1
            straight = _dist(l1, l0) + _dist(r1, r0)
            crossed = _dist(l1, r0) + _dist(r1, l0)
            if crossed < SWAP_RATIO * straight:
                swapped += 1
                flagged += 1
        if flagged >= FLIP_FRAME_MIN_PAIRS:
            flips += 1
    return checked, swapped, flips


def toss_leads(frames: list[Frame]) -> list[float]:
    """Per counted serve: seconds the toss (left) wrist's highest point precedes the hitting
    (right) wrist's. Negative means the hitting wrist peaked first."""
    leads = []
    for segment, _peak in segment_serves_with_peaks(frames):
        def top_time(name: str) -> float | None:
            pts = [(f.keypoints[name].y, f.timestamp) for f in segment if _usable(f, name)]
            return max(pts)[1] if pts else None

        toss_t, hit_t = top_time("left_wrist"), top_time("right_wrist")
        if toss_t is not None and hit_t is not None:
            leads.append(hit_t - toss_t)
    return leads


def check_left_right(frames: list[Frame]) -> ClipResult:
    checked, swapped, flips = count_swaps(frames)
    return ClipResult(len(frames), checked, swapped, flips, toss_leads(frames))


def load_fixture(path: Path) -> list[Frame]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt") as f:
        return [Frame.model_validate(raw) for raw in json.load(f)]


def write_fixture(frames: list[Frame], path: Path) -> None:
    """Compact fixture: coordinates rounded to 3 places, confidence to 2 — small enough to commit
    and precise enough that the serve count on it matches the unrounded keypoints."""
    rows = []
    for frame in frames:
        rows.append({
            "timestamp": round(frame.timestamp, 4),
            "aspect_ratio": frame.aspect_ratio,
            "keypoints": {
                name: {"x": round(kp.x, 3), "y": round(kp.y, 3), "confidence": round(kp.confidence, 2)}
                for name, kp in frame.keypoints.items()
            },
        })
    with gzip.open(path, "wt") as f:
        json.dump(rows, f, separators=(",", ":"))


def write_detections(detections: list[list[Detection]], path: Path) -> None:
    """Compact detection fixture, one list per sampled frame in step with `write_fixture`'s
    frames: confidence rounded to 2 places, box coordinates to 3."""
    rows = [
        [
            {
                "label": d.label,
                "confidence": round(d.confidence, 2),
                "bbox": {k: round(v, 3) for k, v in d.bbox.model_dump().items()},
            }
            for d in frame
        ]
        for frame in detections
    ]
    with gzip.open(path, "wt") as f:
        json.dump(rows, f, separators=(",", ":"))


def _detect_clip(video: Path) -> list[list[Detection]]:
    from app.services.object_detection import get_object_detection_model
    from app.services.video_sampler import sample_video_frames

    model = get_object_detection_model()
    return [model.infer(img) for _, img in sample_video_frames(video, 2)]


def _infer_clip(video: Path) -> list[Frame]:
    # Imported here so the pure checks above stay importable without the pose model.
    from app.services.pose_model import get_pose_model, image_aspect_ratio
    from app.services.video_sampler import sample_video_frames

    pose = get_pose_model()
    return [
        Frame(timestamp=ts, keypoints=pose.infer(img), aspect_ratio=image_aspect_ratio(img))
        for ts, img in sample_video_frames(video, 2)
    ]


def _build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("videos", nargs="*", type=Path, help="Clips to run the pose model over.")
    p.add_argument("--keypoints-dir", type=Path, help="Check cached .json/.json.gz keypoints instead of videos.")
    p.add_argument("--write-fixtures", type=Path, help="Also write each clip's compact keypoints here.")
    p.add_argument(
        "--write-detections",
        type=Path,
        help="Also run the object detector over each video and write its compact detections here.",
    )
    return p


def main() -> int:
    args = _build_arg_parser().parse_args()
    sources: list[tuple[str, list[Frame]]] = []
    clip_paths = {video.stem: video for video in args.videos}
    if args.keypoints_dir:
        for path in sorted(args.keypoints_dir.glob("*.json*")):
            sources.append((path.name.split(".")[0], load_fixture(path)))
    for video in args.videos:
        sources.append((video.stem, _infer_clip(video)))
    if not sources:
        print("nothing to check: pass clips or --keypoints-dir", file=sys.stderr)
        return 2

    failed = 0
    for name, frames in sources:
        result = check_left_right(frames)
        leads = ", ".join(f"{lead:+.2f}s" for lead in result.toss_leads) or "no serves"
        verdict = "PASS" if result.passed else "FAIL"
        print(
            f"{verdict} {name}: {result.frames} frames, swaps {result.swapped_pairs}/{result.checked_pairs}, "
            f"flip frames {result.flip_frames}, toss leads hit by {leads}"
        )
        failed += not result.passed
        if args.write_fixtures:
            args.write_fixtures.mkdir(parents=True, exist_ok=True)
            write_fixture(frames, args.write_fixtures / f"{name}.json.gz")
        if args.write_detections and name in clip_paths:
            args.write_detections.mkdir(parents=True, exist_ok=True)
            write_detections(_detect_clip(clip_paths[name]), args.write_detections / f"{name}.json.gz")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
