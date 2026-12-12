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
rule's reading per serve in the form the rule scores in (torso lengths for distances), the
measuring error from labeling one sampled frame early or late, the range per pro, and the range a
rule would take from the fitted pros (rules read by at least MIN_FITTED_SERVES serves), plus
candidates for two checks no rule has yet (chest up from behind, read as the torso at racket drop over the standing torso; racket drop with no ball).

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

from app.engine.angles import torso_length
from app.engine.rules import _RULES, compute_metric_value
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
_LENGTH_METRICS = {"y_diff", "x_diff", "ball_offset_x", "ball_offset_y", "racket_low_offset_y", "ball_outside_span_x"}


def measure_serve_fixture(
    frames: list[Frame], detections: list[list[Detection]], phases: dict[str, float],
    metrics: list[CandidateMetric],
) -> dict[str, dict[str, float | None]]:
    """Per metric: the reading at the sampled frame nearest the label (`value`), its torso-length
    form (`torso`, None for angles) and the largest change from reading one sampled frame earlier
    or later (`error`, and `torso_error` for the torso form): what mislabeling the phase by one
    frame would do."""
    by_ts = {f.timestamp: d for f, d in zip(frames, detections)}
    index = {f.timestamp: i for i, f in enumerate(frames)}
    out: dict[str, dict[str, float | None]] = {}
    for m in metrics:
        target = phases.get(m.phase)
        if target is None:
            continue
        frame = nearest_frame(frames, target)
        i = index[frame.timestamp]

        def read(f: Frame, metric: str = m.metric) -> float | None:
            return compute_metric_value(f, metric, m.joints, by_ts.get(f.timestamp))

        def one_frame_error(metric: str, centre: float) -> float:
            neighbours = [read(frames[j], metric) for j in (i - 1, i + 1) if 0 <= j < len(frames)]
            return max((abs(n - centre) for n in neighbours if n is not None), default=0.0)

        value = read(frame)
        if value is None:
            continue
        torso = read(frame, f"{m.metric}_torso") if m.metric in _LENGTH_METRICS else None
        out[m.id] = {
            "value": value,
            "error": one_frame_error(m.metric, value),
            "torso": torso,
            "torso_error": one_frame_error(f"{m.metric}_torso", torso) if torso is not None else None,
        }
    return out


def one_frame_error_p90(errors: list[float]) -> float:
    """The 90th percentile of the one-frame errors: the margin P7h puts around a pro range.
    The maximum is dominated by a single mislabeled or occluded frame (41 degrees on one contact
    shoulder reading), the median undershoots serves that sit near a limit."""
    ordered = sorted(errors)
    rank = (len(ordered) - 1) * 0.9
    low = int(rank)
    return ordered[low] + (ordered[min(low + 1, len(ordered) - 1)] - ordered[low]) * (rank - low)


# A rule is only fitted when at least this many pro serves, outside the held-out ones, read it.
MIN_FITTED_SERVES = 10


def fit_pro_range(
    fit: list[float], held_out: list[float], errors: list[float], *,
    floor: float | None = None, ceiling: float | None = None,
) -> tuple[float, float]:
    """The range a rule accepts: the fitted pro serves' spread widened each side by the one-frame
    error (90th percentile). A held-out serve is a check on that range, not part of it: if one
    still falls outside, the margin widens to the largest one-frame error. `floor` and `ceiling`
    clip a bound the metric cannot pass (an unsigned angle is within 0 and 180)."""
    def bounds(margin: float) -> tuple[float, float]:
        low, high = min(fit) - margin, max(fit) + margin
        return low if floor is None else max(low, floor), high if ceiling is None else min(high, ceiling)

    low, high = bounds(one_frame_error_p90(errors))
    if any(not low <= v <= high for v in held_out):
        low, high = bounds(max(errors))
    return low, high


def fit_rule_range(metric: str, fit: list[float], held_out: list[float], errors: list[float]) -> tuple[float, float]:
    """`fit_pro_range` for one rule's metric, rounded outward as rules.json stores it: whole
    degrees for angles (clipped to 0 to 180), two decimals for distances in torso lengths."""
    import math

    if metric in ("angle", "angle_from_vertical"):
        low, high = fit_pro_range(fit, held_out, errors, floor=0.0, ceiling=180.0)
        return float(math.floor(low)), float(math.ceil(high))
    low, high = fit_pro_range(fit, held_out, errors)
    return math.floor(low * 100) / 100, math.ceil(high * 100) / 100


def measure_fixtures(
    labels: dict, fixtures_dir: Path, detections_dir: Path | None, metrics: list[CandidateMetric] | None = None,
    view: str | None = None,
) -> dict[str, dict[str, dict[str, dict[str, float | None]]]]:
    """`{pro: {serve_id: {metric_id: {value, error, torso}}}}` for every labeled serve whose
    fixture exists, only serves filmed from `view` when it is given. Held-out serves are measured
    too; callers pick what to fit on."""
    from tools.left_right_check import load_fixture  # local: pulls in the segmentation stack

    metrics = metrics or (_CANDIDATE_METRICS + _NEW_CHECK_CANDIDATES)
    results: dict[str, dict[str, dict[str, dict[str, float | None]]]] = {}
    for serve in labels["serves"]:
        path = fixtures_dir / f"{serve['id']}.json.gz"
        if not path.exists() or (view is not None and serve["view"] != view):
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


# Frames before release that count as the server standing: from this long before release to
# `_STANDING_GAP` before it, so the toss preparation does not count.
_STANDING_WINDOW = 2.0
_STANDING_GAP = 0.3
_MIN_STANDING_FRAMES = 5


def chest_up_ratio(frames: list[Frame], phases: dict[str, float]) -> dict[str, float] | None:
    """The approved plan's chest-up reading from behind: torso length at racket drop over the
    server's standing torso length (median over the frames from `_STANDING_WINDOW` to
    `_STANDING_GAP` before release). `value` is the ratio at the sampled frame nearest the label,
    `error` the largest change from reading one sampled frame earlier or later, and
    `standing_spread` the standing torso's standard deviation over its median: a high one means the
    camera or the server moved, so the reference is not one length. None when the serve has too few
    readable standing frames or the racket-drop torso is unreadable."""
    release = phases["release"]
    standing = [
        t for f in frames
        if release - _STANDING_WINDOW <= f.timestamp <= release - _STANDING_GAP and (t := torso_length(f))
    ]
    if len(standing) < _MIN_STANDING_FRAMES:
        return None
    reference = statistics.median(standing)
    index = frames.index(nearest_frame(frames, phases["racket_drop"]))
    torsos = [torso_length(frames[j]) if 0 <= j < len(frames) else None for j in (index - 1, index, index + 1)]
    if torsos[1] is None:
        return None
    centre = torsos[1] / reference
    return {
        "value": centre,
        "error": max((abs(t / reference - centre) for t in (torsos[0], torsos[2]) if t), default=0.0),
        "standing_spread": statistics.pstdev(standing) / reference,
    }


def print_chest_up_report(labels: dict, fixtures_dir: Path) -> None:
    from tools.left_right_check import load_fixture  # local: pulls in the segmentation stack

    held = {s["id"] for s in labels["serves"] if s.get("held_out")}
    rows = []
    for serve in labels["serves"]:
        path = fixtures_dir / f"{serve['id']}.json.gz"
        if path.exists() and (r := chest_up_ratio(load_fixture(path), serve["phases"])):
            rows.append((serve["id"], r))
    print("\nchest_up_ratio (torso length at racket drop over standing torso length)")
    for sid, r in rows:
        tag = " (held out)" if sid in held else ""
        print(f"  {sid}: {r['value']:.3f}{tag} +/-{r['error']:.3f} for one frame, standing torso spread {r['standing_spread']:.3f}")
    if rows:
        errors = [r["error"] for _, r in rows]
        values = [r["value"] for sid, r in rows if sid not in held]
        print(f"  fitted serves {len(values)}: range [{min(values):.3f}, {max(values):.3f}]; one-frame error median "
              f"{statistics.median(errors):.3f}, 90th percentile {one_frame_error_p90(errors):.3f}, max {max(errors):.3f}")


def rule_metrics(view: str) -> list[CandidateMetric]:
    """Every rule of `view` as a metric to measure, in the torso-length form it scores in (the
    fixture report reads `value` in the form the rule uses and, for the older frame-fraction
    form, the same reading before dividing by torso length)."""
    return [CandidateMetric(r.id, r.phase.value, r.metric, r.joints, r.comparison) for r in _RULES if r.view == view and r.window is None]


def print_fixture_report(results: dict, labels: dict, view: str = "behind_server") -> None:
    held = {s["id"] for s in labels["serves"] if s.get("held_out")}
    metrics = rule_metrics(view) + _NEW_CHECK_CANDIDATES
    for m in metrics:
        base = m.metric.removesuffix("_torso")
        in_torso = m.metric.endswith("_torso")
        unit = "torso lengths" if in_torso else _RULE_UNIT.get(base, "")
        print(f"\n{m.id} ({m.metric}, {unit}, phase={m.phase})")
        errors: list[float] = []
        fit_all: list[float] = []
        held_all: list[float] = []
        for pro, serves in results.items():
            rows = [(sid, r[m.id]) for sid, r in serves.items() if m.id in r]
            if not rows:
                print(f"  {pro}: no values measured")
                continue
            fit = [r["value"] for sid, r in rows if sid not in held]
            errors += [r["error"] for _, r in rows]
            fit_all += fit
            held_all += [r["value"] for sid, r in rows if sid in held]
            line = f"  {pro}: n={len(rows)}"
            if fit:
                line += f" fit-range [{min(fit):.3f}, {max(fit):.3f}] mean {statistics.mean(fit):.3f}"
            print(line)
            for sid, r in rows:
                tag = " (held out)" if sid in held else ""
                print(f"    {sid}: {r['value']:.3f}{tag} +/-{r['error']:.3f} for one frame")
        if errors:
            print(f"  one-frame measuring error: median {statistics.median(errors):.3f}, "
                  f"90th percentile {one_frame_error_p90(errors):.3f}, max {max(errors):.3f}")
        if len(fit_all) >= MIN_FITTED_SERVES:
            low, high = fit_rule_range(m.metric, fit_all, held_all, errors)
            print(f"  pro-fitted range (spread plus error, held-out checked): [{low:g}, {high:g}]")
        else:
            print(f"  too few serves to calibrate: {len(fit_all)} fitted, at least {MIN_FITTED_SERVES} needed")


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
        # Each view is measured against its own rules; a label file may hold several views.
        for view in dict.fromkeys(s["view"] for s in labels["serves"]):
            print(f"\n===== {view} =====")
            metrics = rule_metrics(view) + _NEW_CHECK_CANDIDATES
            print_fixture_report(measure_fixtures(labels, args.fixtures, args.detections, metrics, view), labels, view)
            if view == "behind_server":
                # The chest-up ratio is the plan's reading from behind, so only behind serves take it.
                print_chest_up_report(
                    {**labels, "serves": [s for s in labels["serves"] if s["view"] == view]}, args.fixtures
                )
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
