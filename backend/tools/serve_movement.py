#!/usr/bin/env python3
"""
serve_movement.py — how pro serves move over time: per-serve trajectories of body features
from release through trophy pose and racket drop to contact, the timing of those events, which
features hold steady within a pro and which tell pros apart, and Carlos Alcaraz at the 2024 US Open
against our court-level clips of him over the whole window.

Reads the 2024 US Open 3D serve dataset through `us_open_serves` (see that module for its axes,
levelling and phase placement) and our labeled pro fixtures. Every serve is time-normalized: each
stretch between two events is resampled to `POINTS_PER_SEGMENT` points, so the same point means
the same moment of the motion in every serve. The stretch before release (`LEAD_SECONDS`) is
kept where the clip covers it.

Features come in two sets:
- `FEATURES_3D`, read on the levelled 3D skeleton. The dataset's lifter gives about a third of the
  depth a rigid skeleton needs (`us_open_serves.depth_recovery`), so a feature that moves along
  the broadcast camera's line of sight (knee bend toward the net, forward trunk lean, hip and
  shoulder turn) reads smaller than it is; its timing holds better than its size.
- `FEATURES_2D`, read on a behind-the-server image as the app reads its frames: the dataset's
  projection or one of our fixtures. These are what the app can compare with a player's clip.

Usage:
    python backend/tools/serve_movement.py --data backend/tools/calibration_data/us_open_2024
    python backend/tools/serve_movement.py --data ... --plot alcaraz.png   # Alcaraz trajectories
"""

import argparse
import json
import math
import statistics
import sys
import warnings
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.engine.angles import angle_xy, compute_angle, segment_angle_from_vertical, torso_length
from app.engine.movement import resample
from app.models import Frame
from tools import us_open_serves as uo
from tools.us_open_serves import J

EVENTS = ("lead", "release", "trophy_pose", "racket_drop", "contact")
SEGMENTS = tuple(zip(EVENTS, EVENTS[1:]))
POINTS_PER_SEGMENT = 20
# The stretch before release kept as the first segment: the toss arm's lift and the first knee bend.
LEAD_SECONDS = 0.4


# ---------------------------------------------------------------------------
# Features
# ---------------------------------------------------------------------------

def _turn(pose: np.ndarray, left: str, right: str) -> float:
    """How far a left-to-right line (hips or shoulders) is turned from square to the net, seen from
    above: 0 square, 90 side-on, more when turned past side-on. Which way it turned is not kept:
    the lifter often puts a hip or shoulder on the wrong side of the other along the camera's look
    (at trophy pose, 1 serve in 8 reads the hips turned the wrong way), which flips the sign."""
    d = pose[J[right]] - pose[J[left]]
    return abs(math.degrees(math.atan2(-d[1], d[0])))


def _tilt_3d(pose: np.ndarray, axis: int) -> float:
    """The pelvis-to-neck line's lean from vertical along `axis` (0: toward the server's left is
    positive; 1: toward the net is positive)."""
    v = pose[J["neck"]] - pose[J["pelvis"]]
    sign = -1.0 if axis == 0 else 1.0
    return math.degrees(math.atan2(sign * v[axis], v[2]))


def _from_vertical_3d(pose: np.ndarray, a: str, b: str) -> float:
    return uo._angle_3d(pose[J[a]] + np.array([0.0, 0.0, 1.0]), pose[J[a]], pose[J[b]])


FEATURES_3D: dict[str, Callable[[np.ndarray], float]] = {
    "front knee angle": lambda p: uo.knee_angle(p, "left"),
    "back knee angle": lambda p: uo.knee_angle(p, "right"),
    "trunk lean to the left": lambda p: _tilt_3d(p, 0),
    "trunk lean to the net": lambda p: _tilt_3d(p, 1),
    "hip turn": lambda p: _turn(p, "left_hip", "right_hip"),
    "shoulder turn": lambda p: _turn(p, "left_shoulder", "right_shoulder"),
    "hip-shoulder separation": lambda p: _turn(p, "left_shoulder", "right_shoulder") - _turn(p, "left_hip", "right_hip"),
    "hitting upper arm from torso": lambda p: uo._angle_3d(p[J["right_hip"]], p[J["right_shoulder"]], p[J["right_elbow"]]),
    "hitting elbow angle": lambda p: uo._angle_3d(p[J["right_shoulder"]], p[J["right_elbow"]], p[J["right_wrist"]]),
    "toss elbow angle": lambda p: uo._angle_3d(p[J["left_shoulder"]], p[J["left_elbow"]], p[J["left_wrist"]]),
    "toss arm from vertical": lambda p: _from_vertical_3d(p, "left_shoulder", "left_wrist"),
    "back ankle above front ankle": lambda p: (p[J["right_ankle"], 2] - p[J["left_ankle"], 2]) / uo.torso_3d(p),
}

UNITS = {name: ("torso lengths" if "ankle" in name else "degrees") for name in FEATURES_3D}


def _angle_2d(frame: Frame, a: str, b: str, c: str) -> float | None:
    pts = [angle_xy(frame, j) for j in (a, b, c)]
    return None if None in pts else compute_angle(*pts)


def _side_lean_2d(frame: Frame) -> float | None:
    neck, pelvis = angle_xy(frame, "neck"), angle_xy(frame, "pelvis")
    if neck is None or pelvis is None:
        return None
    return math.degrees(math.atan2(-(neck[0] - pelvis[0]), neck[1] - pelvis[1]))


def _ankle_rise_2d(frame: Frame) -> float | None:
    back, front, torso = angle_xy(frame, "right_ankle"), angle_xy(frame, "left_ankle"), torso_length(frame)
    return None if back is None or front is None or torso is None else (back[1] - front[1]) / torso


FEATURES_2D: dict[str, Callable[[Frame], float | None]] = {
    "front knee angle": lambda f: _angle_2d(f, "left_hip", "left_knee", "left_ankle"),
    "back knee angle": lambda f: _angle_2d(f, "right_hip", "right_knee", "right_ankle"),
    "trunk lean to the left": _side_lean_2d,
    "hitting upper arm from torso": lambda f: _angle_2d(f, "right_hip", "right_shoulder", "right_elbow"),
    "hitting elbow angle": lambda f: _angle_2d(f, "right_shoulder", "right_elbow", "right_wrist"),
    "toss elbow angle": lambda f: _angle_2d(f, "left_shoulder", "left_elbow", "left_wrist"),
    "toss arm from vertical": lambda f: segment_angle_from_vertical(f, "left_shoulder", "left_wrist"),
    "back ankle above front ankle": _ankle_rise_2d,
}


def series_3d(k: np.ndarray) -> dict[str, np.ndarray]:
    return {name: np.array([fn(pose) for pose in k]) for name, fn in FEATURES_3D.items()}


def series_2d(frames: list[Frame]) -> dict[str, np.ndarray]:
    out = {}
    for name, fn in FEATURES_2D.items():
        out[name] = np.array([v if (v := fn(f)) is not None else np.nan for f in frames], dtype=float)
    return out


# ---------------------------------------------------------------------------
# Time normalization
# ---------------------------------------------------------------------------

def event_times(phases: dict[str, float | None]) -> dict[str, float | None]:
    """Event times (seconds) with the lead-in start added: `LEAD_SECONDS` before release."""
    out = dict(phases)
    out["lead"] = phases["release"] - LEAD_SECONDS if phases.get("release") is not None else None
    return out


def normalize(times: np.ndarray, values: np.ndarray, events: dict[str, float | None]) -> np.ndarray:
    """`values` (sampled at `times`) resampled to POINTS_PER_SEGMENT points per segment between
    consecutive EVENTS, each segment from its start up to (not including) its end, then the
    contact value last. A segment whose ends are missing or fall outside the clip is NaN."""
    out = np.full(len(SEGMENTS) * POINTS_PER_SEGMENT + 1, np.nan)
    for s, (a, b) in enumerate(SEGMENTS):
        ta, tb = events.get(a), events.get(b)
        if ta is None or tb is None or ta < times[0] - 1e-9 or tb > times[-1] + 1e-9 or tb <= ta:
            continue
        at = ta + (tb - ta) * np.arange(POINTS_PER_SEGMENT) / POINTS_PER_SEGMENT
        out[s * POINTS_PER_SEGMENT:(s + 1) * POINTS_PER_SEGMENT] = resample(times, values, at)
    if events.get("contact") is not None:
        out[-1] = resample(times, values, np.array([events["contact"]]))[0]
    return out


def point_of(event: str) -> int:
    """The index of `event` on a normalized trajectory."""
    return EVENTS.index(event) * POINTS_PER_SEGMENT if event != "contact" else len(SEGMENTS) * POINTS_PER_SEGMENT


# ---------------------------------------------------------------------------
# Event timing
# ---------------------------------------------------------------------------

# The back ankle counts as up once it rises this far above the front ankle (about 5 cm on a pro)
# and stays up for BACK_FOOT_UP_FRAMES in a row. An ankle joint cannot tell a heel lift from the
# foot leaving the court, and when both feet leave together neither rises above the other.
BACK_FOOT_UP_TORSO = 0.1
BACK_FOOT_UP_FRAMES = 3


def back_foot_up(rise: np.ndarray, start: int) -> int | None:
    """The first frame from `start` on where the back ankle's rise over the front ankle (torso
    lengths) passes BACK_FOOT_UP_TORSO and stays past it for BACK_FOOT_UP_FRAMES."""
    above = rise > BACK_FOOT_UP_TORSO
    for i in range(start, len(rise) - BACK_FOOT_UP_FRAMES + 1):
        if above[i: i + BACK_FOOT_UP_FRAMES].all():
            return i
    return None


def most_closed(turn: np.ndarray, start: int, end: int) -> int:
    """The frame from `start` to `end` where a line (hips or shoulders) is turned furthest away
    from the net: where turning toward the net begins."""
    return start + int(np.argmax(turn[start: end + 1]))


@dataclass
class ServeMotion:
    """One serve's trajectories, event times and timing measures."""

    id: str
    pro: str
    source: str  # "us_open" or "fixture"
    times: dict[str, float | None]  # event -> seconds from the clip's start
    trajectories: dict[str, np.ndarray] = field(default_factory=dict)  # "3d:<feature>" / "2d:<feature>"
    timing: dict[str, float] = field(default_factory=dict)  # measure -> seconds


def timing_measures(times: dict[str, float | None], s3: dict[str, np.ndarray], fps: float) -> dict[str, float]:
    """Phase durations, when the back foot comes up and when the legs and trunk start driving,
    each in seconds; `s3` gives the 3D feature series."""
    out: dict[str, float] = {}
    for a, b in (("release", "trophy_pose"), ("trophy_pose", "racket_drop"), ("racket_drop", "contact"), ("release", "contact")):
        if times.get(a) is not None and times.get(b) is not None:
            out[f"{a} to {b}"] = times[b] - times[a]
    contact = round(times["contact"] * fps)
    start = round(times["release"] * fps) if times.get("release") is not None else 0
    up = back_foot_up(s3["back ankle above front ankle"], start)
    if up is not None:
        out["back foot up, before contact (negative: after)"] = times["contact"] - up / fps
    legs = round(times["trophy_pose"] * fps)
    out["leg drive start, before contact"] = times["contact"] - times["trophy_pose"]
    for line in ("shoulder", "hip"):
        turn = most_closed(s3[f"{line} turn"], start, contact)
        out[f"{line} turn start, before contact"] = times["contact"] - turn / fps
        out[f"{line} turn start minus leg drive start"] = (turn - legs) / fps
    if times.get("racket_drop") is not None:
        out["leg drive start, before racket drop"] = times["racket_drop"] - times["trophy_pose"]
    return out


def us_open_motion(k: np.ndarray, reading: uo.ServeReading) -> ServeMotion:
    """A dataset serve (levelled court axes) as trajectories and timing."""
    fps = uo.FPS
    t = np.arange(len(k)) / fps
    times = {e: (i / fps if (i := reading.phases.get(e)) is not None else None) for e in uo.PHASES}
    events = event_times(times)
    s3 = series_3d(k)
    s2 = series_2d(uo.to_frames(k, "behind_server"))
    motion = ServeMotion(reading.id, reading.pro, "us_open", events)
    motion.trajectories = {f"3d:{n}": normalize(t, v, events) for n, v in s3.items()}
    motion.trajectories |= {f"2d:{n}": normalize(t, v, events) for n, v in s2.items()}
    motion.timing = timing_measures(times, s3, fps)
    return motion


def fixture_motion(frames: list[Frame], serve: dict) -> ServeMotion:
    """One of our labeled fixtures as 2D trajectories (its frames' timestamps, its labels)."""
    t = np.array([f.timestamp for f in frames])
    events = event_times(serve["phases"])
    motion = ServeMotion(serve["id"], serve["pro"], "fixture", events)
    motion.trajectories = {f"2d:{n}": normalize(t, v, events) for n, v in series_2d(frames).items()}
    return motion


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------

def icc(groups: list[list[float]]) -> float:
    """ICC(1): the share of a measure's variance that lies between groups (pros) rather than within
    them, from a one-way random-effects ANOVA with the unbalanced-groups size correction. 1 = every
    serve of a pro reads alike and pros differ; 0 = pros differ no more than serves of one pro."""
    groups = [g for g in groups if len(g) >= 2]
    n = sum(len(g) for g in groups)
    k = len(groups)
    grand = sum(sum(g) for g in groups) / n
    ss_between = sum(len(g) * (statistics.fmean(g) - grand) ** 2 for g in groups)
    ss_within = sum(sum((v - statistics.fmean(g)) ** 2 for v in g) for g in groups)
    ms_between, ms_within = ss_between / (k - 1), ss_within / (n - k)
    n0 = (n - sum(len(g) ** 2 for g in groups) / n) / (k - 1)
    denominator = ms_between + (n0 - 1) * ms_within
    return (ms_between - ms_within) / denominator if denominator > 0 else 0.0


def within_pro_sd(groups: list[list[float]]) -> float:
    """The pooled standard deviation of serves around their own pro's mean."""
    groups = [g for g in groups if len(g) >= 2]
    ss = sum(sum((v - statistics.fmean(g)) ** 2 for v in g) for g in groups)
    return math.sqrt(ss / (sum(len(g) for g in groups) - len(groups)))


def leave_one_out_accuracy(vectors: np.ndarray, labels: list[str]) -> float:
    """How often a serve's nearest pro mean, with the serve left out of its own pro's mean, is its
    own pro. `vectors` are serves by (z-scored) values; NaN entries are skipped in distances."""
    pros = sorted(set(labels))
    index = np.array([pros.index(p) for p in labels])
    sums = np.zeros((len(pros), vectors.shape[1]))
    counts = np.zeros((len(pros), vectors.shape[1]))
    valid = ~np.isnan(vectors)
    filled = np.where(valid, vectors, 0.0)
    for g in range(len(pros)):
        sums[g] = filled[index == g].sum(axis=0)
        counts[g] = valid[index == g].sum(axis=0)
    right = 0
    for i in range(len(vectors)):
        s, c = sums.copy(), counts.copy()
        s[index[i]] -= filled[i]
        c[index[i]] -= valid[i]
        means = np.divide(s, c, out=np.full_like(s, np.nan), where=c > 0)
        d = np.nanmean((means - vectors[i]) ** 2, axis=1)
        right += int(np.nanargmin(d) == index[i])
    return right / len(vectors)


def zscore_columns(m: np.ndarray) -> np.ndarray:
    mean, sd = np.nanmean(m, axis=0), np.nanstd(m, axis=0)
    return (m - mean) / np.where(sd > 0, sd, 1.0)


def stack(motions: list[ServeMotion], key: str) -> np.ndarray:
    return np.array([m.trajectories[key] for m in motions])


# A trajectory point is compared only where both sets have at least this many serves covering it.
MIN_SERVES_PER_POINT = 5


def trajectory_gap(a: np.ndarray, b: np.ndarray) -> dict[str, float]:
    """How two sets of trajectories (serves by points) differ: the RMS over points of the gap
    between their mean trajectories, the largest gap and where it falls, and the typical spread
    of either set around its own mean (pooled SD), all in the feature's unit. Points fewer than
    MIN_SERVES_PER_POINT serves of either set cover are left out."""
    covered = (np.sum(~np.isnan(a), axis=0) >= MIN_SERVES_PER_POINT) & (np.sum(~np.isnan(b), axis=0) >= MIN_SERVES_PER_POINT)
    with warnings.catch_warnings():  # all-NaN columns of uncovered points are expected
        warnings.simplefilter("ignore", RuntimeWarning)
        gap = np.where(covered, np.nanmean(a, axis=0) - np.nanmean(b, axis=0), np.nan)
    spread = math.sqrt(np.nanmean(np.concatenate([np.nanvar(a, axis=0)[covered], np.nanvar(b, axis=0)[covered]])))
    worst = int(np.nanargmax(np.abs(gap)))
    return {"rms_gap": float(np.sqrt(np.nanmean(gap[covered] ** 2))), "max_gap": float(gap[worst]),
            "max_gap_point": worst, "spread": spread}


def describe_point(point: int) -> str:
    """Where a trajectory point falls, in words: an event or the share of the way between two."""
    s, rest = divmod(point, POINTS_PER_SEGMENT)
    if s >= len(SEGMENTS):
        return "contact"
    a, b = SEGMENTS[s]
    return a if rest == 0 else f"{100 * rest // POINTS_PER_SEGMENT}% of {a} to {b}"


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

def load_us_open(data: Path, quality: float, pitch: float | None) -> list[ServeMotion]:
    readings, _, _ = uo.read_dataset(data, quality, pitch)
    return [us_open_motion(uo.load_court_serve(data / "keypoints" / r.id, r.pro, r.pitch), r) for r in readings]


def load_fixtures(labels: dict, fixtures_dir: Path, view: str = "behind_server") -> list[ServeMotion]:
    from tools.left_right_check import load_fixture  # local: pulls in the segmentation stack

    return [fixture_motion(load_fixture(fixtures_dir / f"{s['id']}.json.gz"), s)
            for s in labels["serves"] if s["view"] == view and (fixtures_dir / f"{s['id']}.json.gz").exists()]


def print_steadiness(motions: list[ServeMotion], min_serves: int) -> None:
    """Per feature at each event and per timing measure: ICC across pros with `min_serves`+
    serves, the pooled within-pro SD and the SD of pro means; then how often a whole trajectory
    picks out its own pro."""
    by_pro: dict[str, list[ServeMotion]] = {}
    for m in motions:
        by_pro.setdefault(m.pro, []).append(m)
    pros = sorted(p for p, ms in by_pro.items() if len(ms) >= min_serves)
    kept = [m for p in pros for m in by_pro[p]]
    print(f"\n===== steady within a pro, different between pros: {len(pros)} pros with {min_serves}+ serves, {len(kept)} serves =====")
    print("ICC = share of the variance between pros (1: each pro repeats and pros differ). SDs in the feature's unit.")
    for key in sorted(kept[0].trajectories):
        unit = UNITS[key.split(":", 1)[1]]
        cells = []
        for event in EVENTS[1:]:
            i = point_of(event)
            groups = [[v for m in by_pro[p] if not math.isnan(v := float(m.trajectories[key][i]))] for p in pros]
            if sum(len(g) >= 2 for g in groups) < 2:
                continue
            means = [statistics.fmean(g) for g in groups if g]
            cells.append(f"{event} ICC {icc(groups):.2f} within {within_pro_sd(groups):.1f} between {statistics.pstdev(means):.1f}")
        print(f"  {key} ({unit}): " + "; ".join(cells))
    print("\n  timing (seconds):")
    for measure in sorted({k for m in kept for k in m.timing}):
        groups = [[m.timing[measure] for m in by_pro[p] if measure in m.timing] for p in pros]
        values = [v for g in groups for v in g]
        q10, q50, q90 = uo.quantiles(values)
        means = [statistics.fmean(g) for g in groups if g]
        print(f"  {measure}: n={len(values)} median {q50:.3f} (p10 {q10:.3f}, p90 {q90:.3f}); ICC {icc(groups):.2f}, "
              f"within {within_pro_sd(groups):.3f}, between {statistics.pstdev(means):.3f}")

    labels = [m.pro for m in kept]
    print(f"\n  whole trajectory picks out its own pro (leave one out, nearest pro mean; chance {1 / len(pros):.3f}):")
    groups = {"3D, all features": [k for k in kept[0].trajectories if k.startswith("3d:")],
              "behind image, all features": [k for k in kept[0].trajectories if k.startswith("2d:")]}
    groups |= {f"3D {name}": [f"3d:{name}"] for name in FEATURES_3D}
    for title, keys in groups.items():
        vectors = np.hstack([zscore_columns(stack(kept, key)) for key in keys])
        print(f"    {title}: {leave_one_out_accuracy(vectors, labels):.3f}")


def print_alcaraz(us_open: list[ServeMotion], fixtures: list[ServeMotion], pro: str = "Carlos Alcaraz") -> None:
    a = [m for m in us_open if m.pro == pro]
    b = [m for m in fixtures if m.pro == pro]
    print(f"\n===== {pro}: {len(a)} US Open serves vs {len(b)} court-level fixtures, behind-the-server image, whole window =====")
    for name in FEATURES_2D:
        key = f"2d:{name}"
        g = trajectory_gap(stack(a, key), stack(b, key))
        print(f"  {name} ({UNITS[name]}): RMS gap {g['rms_gap']:.2f}, largest {g['max_gap']:+.2f} at "
              f"{describe_point(g['max_gap_point'])}; spread within a set {g['spread']:.2f}")
    for event in ("release", "trophy_pose", "racket_drop"):
        da = [m.times["contact"] - m.times[event] for m in a if m.times.get(event) is not None]
        db = [m.times["contact"] - m.times[event] for m in b if m.times.get(event) is not None]
        print(f"  {event} before contact: US Open median {statistics.median(da):.3f} s (n={len(da)}), "
              f"fixtures median {statistics.median(db):.3f} s (n={len(db)})")


def plot_alcaraz(us_open: list[ServeMotion], fixtures: list[ServeMotion], out: Path, pro: str = "Carlos Alcaraz") -> None:
    """Mean and middle-80% band of each behind-image feature, US Open vs fixtures, on the
    normalized time axis with the events marked; points fewer than MIN_SERVES_PER_POINT serves
    cover are left blank."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    a = [m for m in us_open if m.pro == pro]
    b = [m for m in fixtures if m.pro == pro]
    names = list(FEATURES_2D)
    fig, axes = plt.subplots(2, 4, figsize=(16, 7.5))
    x = np.arange(len(SEGMENTS) * POINTS_PER_SEGMENT + 1)
    for ax, name in zip(axes.flat, names):
        for motions, label, color in ((a, f"2024 US Open (n={len(a)})", "#2a6fdb"), (b, f"our court clips (n={len(b)})", "#e0662b")):
            m = stack(motions, f"2d:{name}")
            m[:, np.sum(~np.isnan(m), axis=0) < MIN_SERVES_PER_POINT] = np.nan
            with warnings.catch_warnings():  # all-NaN columns (blanked points) are expected
                warnings.simplefilter("ignore", RuntimeWarning)
                ax.plot(x, np.nanmean(m, axis=0), color=color, lw=2, label=label)
                ax.fill_between(x, np.nanquantile(m, 0.1, axis=0), np.nanquantile(m, 0.9, axis=0), color=color, alpha=0.18, lw=0)
        for event in EVENTS[1:]:
            ax.axvline(point_of(event), color="#888", lw=0.8, ls=":")
        ax.set_xticks([point_of(e) for e in EVENTS[1:]], ["release", "trophy", "drop", "contact"], fontsize=8)
        ax.set_title(f"{name} ({UNITS[name]})", fontsize=10)
        ax.tick_params(labelsize=8)
    axes.flat[0].legend(fontsize=8, loc="best")
    fig.suptitle(f"{pro} seen from behind: mean and middle 80% of serves, time-normalized between events "
                 f"(first stretch: {LEAD_SECONDS} s before release)", fontsize=11)
    fig.tight_layout()
    fig.savefig(out, dpi=90)


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve trajectories, event timing and pro-to-pro differences.")
    parser.add_argument("--data", type=Path, required=True, help="US Open dataset folder (metadata and keypoints/).")
    parser.add_argument("--quality", type=float, default=3.0)
    parser.add_argument("--pitch", type=float, help="Camera pitch in degrees; estimated when left out.")
    parser.add_argument("--labels", type=Path, default=Path(__file__).parent / "pro_phase_labels.json")
    parser.add_argument("--fixtures", type=Path, default=Path(__file__).parent.parent / "tests/fixtures/pro_serves")
    parser.add_argument("--min-serves", type=int, default=10)
    parser.add_argument("--plot", type=Path, help="Draw Alcaraz's US Open and court-clip trajectories here (needs matplotlib).")
    args = parser.parse_args()

    us_open = load_us_open(args.data, args.quality, args.pitch)
    fixtures = load_fixtures(json.loads(args.labels.read_text()), args.fixtures)
    print(f"serves: {len(us_open)} from the US Open, {len(fixtures)} behind-the-server fixtures")
    covered = {e: sum(m.times.get(e) is not None and (e != "lead" or m.times[e] >= 0) for m in us_open) for e in EVENTS}
    print("US Open serves covering each event: " + ", ".join(f"{e} {n}" for e, n in covered.items()))
    print_steadiness(us_open, args.min_serves)
    print_alcaraz(us_open, fixtures)
    if args.plot:
        plot_alcaraz(us_open, fixtures, args.plot)


if __name__ == "__main__":
    main()
