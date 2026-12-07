#!/usr/bin/env python3
"""
analyze_angles.py — Developer tool for rule-threshold calibration (Phase P5).

Samples each of the 5 reference-serve videos, runs the real off-device pose model
(RTMPoseModel, Phase P1) and object detector (ObjectDetectionModel, Phase P2), locates the
sampled frame nearest each hand-labeled ground-truth timestamp
(backend/tools/segmentation_ground_truth.json), and computes every candidate rule metric
(app.engine.rules.compute_metric_value) at that frame. Prints a per-serve table plus
aggregate min/max/mean/stdev per metric — the basis for setting backend/rules.json's
thresholds by hand. Margins are chosen by inspection, not computed here — see
phases/2026-07-09-p5-rule-calibration-2d/requirements.md's Key Decisions.

P7h adds a second mode that measures committed keypoint fixtures instead of videos: any label
file in the pro_phase_labels.json shape, any fixture and detection folder. It reports every
rule's reading per serve in the rule's own units and in torso lengths, the measuring error from
labeling one sampled frame early or late, and the range per pro, plus candidates for two checks
no rule has yet (chest up from behind; racket drop with no ball).

Usage:
    python backend/tools/analyze_angles.py
    python backend/tools/analyze_angles.py --videos serve_2.mov serve_3.mov
    python backend/tools/analyze_angles.py --labels backend/tools/pro_phase_labels.json \
        --fixtures backend/tests/fixtures/pro_serves --detections backend/tests/fixtures/pro_serves_detections
"""

import argparse
import json
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path

# Allow running from the repo root or from inside backend/.
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.engine.angles import joint_xy
from app.engine.rules import compute_metric_value
from app.models import Detection, Frame
from app.services.object_detection import get_object_detection_model
from app.services.pose_model import get_pose_model
from tools.pose_benchmark import _TOOLS_DIR
from tools.segmentation_report import build_frame_sequence


_DEFAULT_VIDEOS: list[str] = [
    "serve_2.mov",
    "serve_3.mov",
    "serve_4.mov",
    "vesa_slow_mo.mov",
    "alcaraz_serve_1.mov",
]

_DEFAULT_GROUND_TRUTH = _TOOLS_DIR / "segmentation_ground_truth.json"
_DEFAULT_CALIBRATION_DIR = _TOOLS_DIR / "calibration_data"

@dataclass(frozen=True)
class CandidateMetric:
    id: str
    phase: str
    metric: str
    joints: list[str]
    shape: str  # eventual comparison direction ("gte"/"lte"/"range") — a print_report hint only,
                # not used for computation.


# One entry per rule this phase calibrates — mirrors
# phases/2026-07-09-p5-rule-calibration-2d/requirements.md's rule table exactly.
_CANDIDATE_METRICS: list[CandidateMetric] = [
    CandidateMetric("release_toss_arm_straight", "release", "angle",
                     ["left_shoulder", "left_elbow", "left_wrist"], "gte"),
    CandidateMetric("release_toss_hand_eye_height", "release", "y_diff",
                     ["left_wrist", "nose"], "range"),
    CandidateMetric("trophy_hitting_elbow_shoulder_line", "trophy_pose", "angle",
                     ["left_shoulder", "right_shoulder", "right_elbow"], "range"),
    CandidateMetric("trophy_toss_arm_straight", "trophy_pose", "angle",
                     ["left_shoulder", "left_elbow", "left_wrist"], "gte"),
    CandidateMetric("trophy_toss_arm_vertical", "trophy_pose", "angle_from_vertical",
                     ["left_shoulder", "left_wrist"], "lte"),
    CandidateMetric("racket_drop_ball_height", "racket_drop", "ball_offset_y",
                     ["left_shoulder"], "range"),
    CandidateMetric("racket_drop_ball_front", "racket_drop", "ball_offset_x",
                     ["left_shoulder"], "range"),
    CandidateMetric("contact_left_hip_angle", "contact", "angle",
                     ["left_shoulder", "left_hip", "left_knee"], "range"),
    CandidateMetric("contact_shoulders_stacked", "contact", "x_diff",
                     ["right_shoulder", "left_shoulder"], "range"),
]


# Candidates for the two checks P7h's plan names that no rule covers yet. Both are read at the
# phase the check would judge.
_NEW_CHECK_CANDIDATES: list[CandidateMetric] = [
    CandidateMetric("candidate_trophy_chest_up_from_behind", "trophy_pose", "angle_from_vertical",
                     ["left_hip", "left_shoulder"], "range"),
    CandidateMetric("candidate_racket_drop_hitting_wrist_below_shoulder", "racket_drop", "y_diff",
                     ["right_wrist", "right_shoulder"], "range"),
]

_RULE_UNIT = {
    "angle": "degrees", "angle_from_vertical": "degrees",
    "y_diff": "frame height", "x_diff": "frame width",
    "ball_offset_x": "frame width", "ball_offset_y": "frame height",
}
# Metrics that are lengths read off the frame; they divide by torso length to compare across people.
_LENGTH_METRICS = {"y_diff", "x_diff", "ball_offset_x", "ball_offset_y"}


def torso_length(frame: Frame) -> float | None:
    """Mean-shoulder to mean-hip distance, in joint_xy's aspect-corrected units."""
    pts = [joint_xy(frame, j) for j in ("left_shoulder", "right_shoulder", "left_hip", "right_hip")]
    if any(p is None for p in pts):
        return None
    sx, sy = (pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2
    hx, hy = (pts[2][0] + pts[3][0]) / 2, (pts[2][1] + pts[3][1]) / 2
    length = ((sx - hx) ** 2 + (sy - hy) ** 2) ** 0.5
    return length or None


def measure_serve_fixture(
    frames: list[Frame], detections: list[list[Detection]], phases: dict[str, float],
    metrics: list[CandidateMetric],
) -> dict[str, dict[str, float | None]]:
    """Per metric: the reading at the sampled frame nearest the label (`value`), its torso-length
    form (`torso`, None for angles) and the largest change from reading one sampled frame earlier
    or later (`error`): what mislabeling the phase by one frame would do."""
    by_ts = {f.timestamp: d for f, d in zip(frames, detections)}
    index = {f.timestamp: i for i, f in enumerate(frames)}
    out: dict[str, dict[str, float | None]] = {}
    for m in metrics:
        target = phases.get(m.phase)
        if target is None:
            continue
        frame = nearest_frame(frames, target)
        i = index[frame.timestamp]

        def read(f: Frame) -> float | None:
            return compute_metric_value(f, m.metric, m.joints, by_ts.get(f.timestamp))

        value = read(frame)
        if value is None:
            continue
        neighbours = [read(frames[j]) for j in (i - 1, i + 1) if 0 <= j < len(frames)]
        error = max((abs(n - value) for n in neighbours if n is not None), default=0.0)
        torso = torso_length(frame)
        out[m.id] = {
            "value": value,
            "error": error,
            "torso": value / torso if m.metric in _LENGTH_METRICS and torso else None,
        }
    return out


def measure_fixtures(
    labels: dict, fixtures_dir: Path, detections_dir: Path | None, metrics: list[CandidateMetric] | None = None,
) -> dict[str, dict[str, dict[str, dict[str, float | None]]]]:
    """`{pro: {serve_id: {metric_id: {value, error, torso}}}}` for every labeled serve whose
    fixture exists. Held-out serves are measured too; callers pick what to fit on."""
    from tools.left_right_check import load_fixture  # local: pulls in the segmentation stack

    metrics = metrics or (_CANDIDATE_METRICS + _NEW_CHECK_CANDIDATES)
    results: dict[str, dict[str, dict[str, dict[str, float | None]]]] = {}
    for serve in labels["serves"]:
        path = fixtures_dir / f"{serve['id']}.json.gz"
        if not path.exists():
            continue
        frames = load_fixture(path)
        detections: list[list[Detection]] = [[] for _ in frames]
        if detections_dir is not None and (detections_dir / path.name).exists():
            import gzip

            with gzip.open(detections_dir / path.name, "rt") as f:
                detections = [[Detection.model_validate(d) for d in frame] for frame in json.load(f)]
        results.setdefault(serve["pro"], {})[serve["id"]] = measure_serve_fixture(
            frames, detections, serve["phases"], metrics
        )
    return results


def print_fixture_report(results: dict, labels: dict) -> None:
    held = {s["id"] for s in labels["serves"] if s.get("held_out")}
    metrics = _CANDIDATE_METRICS + _NEW_CHECK_CANDIDATES
    for m in metrics:
        unit = _RULE_UNIT.get(m.metric, "")
        print(f"\n{m.id} ({m.metric}, {unit}, phase={m.phase})")
        errors: list[float] = []
        for pro, serves in results.items():
            rows = [(sid, r[m.id]) for sid, r in serves.items() if m.id in r]
            if not rows:
                print(f"  {pro}: no values measured")
                continue
            fit = [r["value"] for sid, r in rows if sid not in held]
            errors += [r["error"] for _, r in rows]
            line = f"  {pro}: n={len(rows)}"
            if fit:
                line += f" fit-range [{min(fit):.3f}, {max(fit):.3f}] mean {statistics.mean(fit):.3f}"
            torsos = [r["torso"] for sid, r in rows if sid not in held and r["torso"] is not None]
            if torsos:
                line += f" | torso lengths [{min(torsos):.3f}, {max(torsos):.3f}]"
            print(line)
            for sid, r in rows:
                tag = " (held out)" if sid in held else ""
                print(f"    {sid}: {r['value']:.3f}{tag} +/-{r['error']:.3f} for one frame")
        if errors:
            print(f"  one-frame measuring error: median {statistics.median(errors):.3f}, max {max(errors):.3f}")


def nearest_frame(frames: list[Frame], target_ts: float) -> Frame:
    """The sampled frame whose timestamp is closest to `target_ts`."""
    return min(frames, key=lambda f: abs(f.timestamp - target_ts))


def measure_video(
    video_path: Path, ground_truth: dict, pose_model, detection_model, stride: int = 2
) -> dict[str, dict[str, float]]:
    """Sample `video_path`, run pose+detection, and measure every candidate metric at the
    sampled frame nearest each hand-labeled phase timestamp.

    Returns `{metric_id: {serve_label: value}}`, skipping a metric/serve pair when the value
    can't be computed (e.g. no ball detected in the nearest frame) rather than raising.
    """
    video_entries = ground_truth.get("videos", {}).get(video_path.name, [])
    if not video_entries:
        return {}

    frames, detections, _images = build_frame_sequence(video_path, stride, pose_model, detection_model)
    detections_by_ts = {frame.timestamp: dets for frame, dets in zip(frames, detections)}

    results: dict[str, dict[str, float]] = {metric.id: {} for metric in _CANDIDATE_METRICS}
    for serve_entry in video_entries:
        serve_label = f"{video_path.stem}#{serve_entry['serve_index']}"
        phases = serve_entry.get("phases", {})
        for metric in _CANDIDATE_METRICS:
            target_ts = phases.get(metric.phase)
            if target_ts is None:
                continue
            frame = nearest_frame(frames, target_ts)
            frame_detections = detections_by_ts.get(frame.timestamp)
            value = compute_metric_value(frame, metric.metric, metric.joints, frame_detections)
            if value is None:
                continue
            results[metric.id][serve_label] = value

    return results


def _merge_results(
    a: dict[str, dict[str, float]], b: dict[str, dict[str, float]]
) -> dict[str, dict[str, float]]:
    merged = {metric.id: dict(a.get(metric.id, {})) for metric in _CANDIDATE_METRICS}
    for metric_id, values in b.items():
        merged.setdefault(metric_id, {}).update(values)
    return merged


def print_report(results: dict[str, dict[str, float]]) -> None:
    """Print every serve's raw signed value per metric, plus aggregate stats and a
    suggested-threshold hint. Margins are chosen by inspection, not computed here.
    """
    for metric in _CANDIDATE_METRICS:
        values = results.get(metric.id, {})
        print(f"\n{metric.id} ({metric.metric}, phase={metric.phase})")
        if not values:
            print("  no values measured")
            continue
        for serve_label, value in values.items():
            print(f"  {serve_label}: {value:.4f}")
        raw = list(values.values())
        lo, hi = min(raw), max(raw)
        mean = statistics.mean(raw)
        spread = statistics.pstdev(raw)  # defined for n=1 (0.0), unlike statistics.stdev
        print(f"  min={lo:.4f} max={hi:.4f} mean={mean:.4f} stdev={spread:.4f}")
        if metric.shape == "gte":
            print(f"  suggested: gte, threshold <= {lo:.4f} (subtract your chosen margin)")
        elif metric.shape == "lte":
            print(f"  suggested: lte, threshold >= {hi:.4f} (add your chosen margin)")
        else:
            print(f"  suggested: range, [{lo:.4f}, {hi:.4f}] (widen by your chosen margin)")


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Measure candidate rule metrics against hand-labeled reference-serve phase frames."
    )
    parser.add_argument(
        "--videos", nargs="+", default=_DEFAULT_VIDEOS,
        help="Reference-serve video filenames (resolved under --calibration-dir).",
    )
    parser.add_argument(
        "--calibration-dir", type=Path, default=_DEFAULT_CALIBRATION_DIR,
        help="Directory containing the reference-serve video files.",
    )
    parser.add_argument(
        "--ground-truth", type=Path, default=_DEFAULT_GROUND_TRUTH,
        help="Path to segmentation_ground_truth.json.",
    )
    parser.add_argument("--stride", type=int, default=2, help="Sample every Nth video frame.")
    parser.add_argument("--labels", type=Path, help="Label file in pro_phase_labels.json shape: measures fixtures, not videos.")
    parser.add_argument("--fixtures", type=Path, help="Folder of <serve id>.json.gz keypoint fixtures (with --labels).")
    parser.add_argument("--detections", type=Path, help="Folder of <serve id>.json.gz detection fixtures (with --labels).")
    return parser


def main() -> None:
    parser = _build_arg_parser()
    args = parser.parse_args()

    if args.labels:
        if not args.fixtures:
            parser.error("--labels needs --fixtures")
        labels = json.loads(args.labels.read_text())
        print_fixture_report(measure_fixtures(labels, args.fixtures, args.detections), labels)
        return

    ground_truth = json.loads(args.ground_truth.read_text())
    pose_model = get_pose_model()
    detection_model = get_object_detection_model()

    results: dict[str, dict[str, float]] = {}
    for video_name in args.videos:
        video_path = args.calibration_dir / video_name
        print(f"Measuring {video_path.name}...")
        video_results = measure_video(video_path, ground_truth, pose_model, detection_model, args.stride)
        results = _merge_results(results, video_results)

    print_report(results)


if __name__ == "__main__":
    main()
