#!/usr/bin/env python3
"""
shoulder_tilt_perspective.py — P7i part 6a2: does a phone's height and distance move shoulder tilt?

Shoulder tilt (front minus back shoulder height, in torsos) is read from behind the server. The
US Open skeletons are projected through a pinhole camera 3 to 8 m behind the server and 0.8 to
1.5 m high, looking at the server's chest, and the tilt at trophy pose is read on each view and on
the level orthographic view the profiles are built from. The tilt is graded only if the change
stays below the pros' own spread at trophy pose (the smaller of the two profiles').

Usage (from backend/):
    python -I tools/shoulder_tilt_perspective.py --data tools/calibration_data/us_open_2024
"""

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.engine import movement as mv
from app.models import Frame, Keypoint
from tools import us_open_serves as uo

DISTANCES_M = (3.0, 5.0, 8.0)
HEIGHTS_M = (0.8, 1.5)
# A standing server is about 1.3 dataset units tall, 1.85 m.
METRES_PER_UNIT = 1.85 / 1.3
CHEST_M = 1.25
# The lifter recovers about a third of the depth a rigid skeleton needs, so the depth axis is
# stretched back before projecting, as the phone-turn lab did.
DEPTH_STRETCH = 3.0
PROS_DIR = Path(__file__).parent.parent / "pros"


def project(pose: np.ndarray, distance_m: float, height_m: float) -> Frame:
    """One pose (joints by xyz in court-frame dataset units, x the server's right, y toward the net,
    z up) as a pinhole camera `distance_m` behind the pelvis and `height_m` above the ground sees
    it (depth stretched, see `DEPTH_STRETCH`), aimed at the chest, as a Frame in the app's convention."""
    pts = (pose - pose[uo.J["pelvis"]]) * METRES_PER_UNIT
    pts[:, 1] *= DEPTH_STRETCH
    pelvis_height = (float(pose[uo.J["pelvis"], 2]) - float(pose[:, 2].min())) * METRES_PER_UNIT
    # Points are relative to the pelvis, so a phone `height_m` above the ground sits that much
    # less above the pelvis.
    camera = np.array([0.0, -distance_m, height_m - pelvis_height])
    target = np.array([0.0, 0.0, CHEST_M - pelvis_height])
    forward = (target - camera) / np.linalg.norm(target - camera)
    right = np.cross(forward, [0.0, 0.0, 1.0])
    right /= np.linalg.norm(right)
    up = np.cross(right, forward)
    rel = pts - camera
    depth = rel @ forward
    keypoints = {
        name: Keypoint(x=0.5 + float(rel[uo.J[name]] @ right) / float(depth[uo.J[name]]),
                       y=0.5 + float(rel[uo.J[name]] @ up) / float(depth[uo.J[name]]), confidence=1.0)
        for name in uo.FRAME_JOINTS
    }
    keypoints["neck"] = uo._midpoint(keypoints["left_shoulder"], keypoints["right_shoulder"])
    keypoints["pelvis"] = uo._midpoint(keypoints["left_hip"], keypoints["right_hip"])
    return Frame(timestamp=0.0, keypoints=keypoints, aspect_ratio=1.0)


def pros_spread() -> float:
    """The smaller of the pros' spreads of shoulder tilt at trophy pose."""
    spreads = []
    for path in sorted(PROS_DIR.glob("*.json")):
        curve = json.loads(path.read_text())["views"]["behind_server"]["movement"]["stretches"]["start_to_trophy_pose"]
        spreads.append(curve["features"]["shoulder tilt"]["spread"][-1])
    return min(spreads)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--every", type=int, default=4, help="Read every n-th serve.")
    args = p.parse_args()
    feature = next(f for f in mv.FEATURES if f.name == "shoulder tilt")
    readings, _, _ = uo.read_dataset(args.data, 3.0, None)
    shifts: dict[tuple[float, float], list[float]] = {(d, h): [] for d in DISTANCES_M for h in HEIGHTS_M}
    for n, r in enumerate(readings):
        i = r.phases.get("trophy_pose")
        if n % args.every or i is None:
            continue
        pose = uo.load_court_serve(args.data / "keypoints" / r.id, r.pro, r.pitch)
        if i >= len(pose):
            continue
        level = feature.read(uo.to_frames(pose[i:i + 1], "behind_server")[0])
        if level is None:
            continue
        for (d, h), out in shifts.items():
            seen = feature.read(project(pose[i], d, h))
            if seen is not None and math.isfinite(seen):
                out.append(seen - level)
    spread = pros_spread()
    print(f"Shoulder tilt at trophy pose, perspective minus level view, torso lengths (pros' spread {spread:.3f}):")
    worst = 0.0
    for (d, h), v in shifts.items():
        a = np.abs(v)
        worst = max(worst, float(np.percentile(a, 90)))
        print(f"- {d:.0f} m behind, {h} m high: median shift {np.median(v):+.3f}, 90th percentile of |shift| {np.percentile(a, 90):.3f} ({len(v)} serves)")
    ok = worst < spread
    print(f"Largest 90th percentile |shift| {worst:.3f} {'<' if ok else '>='} spread {spread:.3f}: "
          + ("shoulder tilt stays graded." if ok else "draw shoulder tilt ungraded."))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
