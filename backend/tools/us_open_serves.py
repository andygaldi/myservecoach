#!/usr/bin/env python3
"""
us_open_serves.py — reads the 2024 US Open 3D serve dataset and measures it the way
analyze_angles.py measures our court-level pro fixtures.

Source: Wang et al., "Large-Scale 3D Pose Estimation of Professional Tennis Serves from Broadcast
Video", CVPR 2026 workshop, University of Virginia; licensed CC BY 4.0
(https://github.com/jasnwag/tennis_serve_dataset). The files stay out of git, under
tools/calibration_data/us_open_2024/: metadata.parquet (or the same table as metadata.csv) and
keypoints/<filename>.npy, one array per serve.

The files do not match the dataset's own documentation (which describes COCO order and 0-to-1
image coordinates). What they hold, as measured:

- Shape (frames, 17, 3) at 60 fps, ending about 0.27 s after contact. Joints in Human3.6M order,
  pelvis first (`H36M_JOINTS`). The 2D keypoints came from RTMPose and were lifted to 3D with a
  MotionBERT model the authors fine-tuned on broadcast tennis.
- The pelvis is at 0 on the first two axes in every frame, so the server's travel is gone. The
  third axis is height, shifted per frame so the lowest joint sits at 0; a standing server is
  about 1.3 tall (no unit).
- Every serve is the near-end server, filmed from behind by the broadcast camera high behind the
  baseline. The skeletons are mirror images (their axes are left-handed): `court_frame` flips the
  first axis, which gives x to the server's right, y toward the net and z up, a real body. Checked
  on the clean serves: the knees bend toward the chest in 99.8% once flipped, and the toss
  shoulder and front foot sit toward the net in 87% and 85%.
- The camera looks down, so a server standing still leans toward the camera: `level` turns that
  look away, by each match's own median lean (`measure_pitch`): the matches' medians run from 16
  to 23 degrees, and one match's serves spread 2.3 degrees around theirs.
- The lifter gives only about a third of the depth a rigid skeleton needs (`depth_recovery`):
  bones pointing along the camera's look come out short. The view from behind the server is the
  broadcast image itself and reads well; the view from the open side and anything measured along
  the camera's look (knee bend toward the net, hip and shoulder turn) read smaller than they are.
- The lifter puts the nose toward the camera in every serve, which from behind is wrong; no reading
  here uses the nose's depth.
- No handedness column: `LEFT_HANDED` is entered by hand. Left-handed serves are mirrored to read
  right-handed, as P7h mirrored Shelton's frames.

Usage:
    python backend/tools/us_open_serves.py --data backend/tools/calibration_data/us_open_2024
    python backend/tools/us_open_serves.py --data ... --json out.json   # every reading per serve
"""

import argparse
import csv
import json
import math
import statistics
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

# Allow running from the repo root or from inside backend/.
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.engine.context import ServeContext
from app.engine.phases import detect_phases
from app.engine.rules import compute_metric_value
from app.models import Frame, Keypoint, ServePhase
from tools.analyze_angles import (
    CandidateMetric,
    _RULE_UNIT,
    fit_rule_range,
    one_frame_error_p90,
    rule_metrics,
)

FPS = 60.0

H36M_JOINTS: tuple[str, ...] = (
    "pelvis", "right_hip", "right_knee", "right_ankle", "left_hip", "left_knee", "left_ankle",
    "spine", "neck", "nose", "head",
    "left_shoulder", "left_elbow", "left_wrist", "right_shoulder", "right_elbow", "right_wrist",
)
J = {name: i for i, name in enumerate(H36M_JOINTS)}


def _other_side(name: str) -> str:
    if name.startswith("left_"):
        return "right_" + name.removeprefix("left_")
    if name.startswith("right_"):
        return "left_" + name.removeprefix("right_")
    return name


_MIRRORED_ORDER = [J[_other_side(name)] for name in H36M_JOINTS]

# The joints a Frame carries, as the app's pose model names them (neck and pelvis are derived as
# shoulder and hip midpoints there too).
FRAME_JOINTS = (
    "nose", "left_shoulder", "right_shoulder", "left_elbow", "right_elbow", "left_wrist", "right_wrist",
    "left_hip", "right_hip", "left_knee", "right_knee", "left_ankle", "right_ankle",
)

# Servers in the dataset who serve left-handed, from their tour profiles. Checked against the
# files: Haddad Maia's 5 clean serves all peak the left wrist last; Shapovalov has no clean serve.
LEFT_HANDED = frozenset({"Beatriz Haddad Maia", "Denis Shapovalov"})

# Frames at least this long before contact count as standing still for the pitch estimate:
# release comes 0.63 to 0.97 s before contact in our labeled pro serves.
QUIET_STANCE_BEFORE_CONTACT = 1.2


def read_metadata(path: Path) -> list[dict]:
    """The dataset's metadata table as one dict per serve. Parquet needs pyarrow or polars, which
    the backend does not install; a CSV of the same table reads with the standard library."""
    if path.suffix == ".parquet":
        try:
            import pyarrow.parquet as pq

            return pq.read_table(path).to_pylist()
        except ImportError:
            pass
        try:
            import polars as pl

            return pl.read_parquet(path).to_dicts()
        except ImportError as e:
            raise SystemExit(f"{path} needs pyarrow or polars installed, or pass the table as CSV") from e
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        for key in ("quality_label", "serve_number", "speed_kmh", "n_frames", "height_cm"):
            if row.get(key) not in (None, ""):
                row[key] = float(row[key])
    return rows


def court_frame(raw: np.ndarray) -> np.ndarray:
    """The file's mirrored axes as a real body: x to the server's right, y toward the net, z up
    (the camera's up, still tilted by its downward look; see `level`)."""
    out = np.array(raw, dtype=float)
    out[..., 0] = -out[..., 0]
    return out


def mirror(k: np.ndarray) -> np.ndarray:
    """A left-handed serve as its right-handed mirror image: x flips and left and right joints
    trade places, so the hitting arm reads as the right arm."""
    out = k[:, _MIRRORED_ORDER].copy()
    out[..., 0] = -out[..., 0]
    return out


def quiet_stance_lean(k: np.ndarray, contact: int, fps: float = FPS) -> float | None:
    """How far (degrees) the pelvis leans toward the camera over the midpoint of the ankles, median
    over the frames at least QUIET_STANCE_BEFORE_CONTACT before contact. A server standing still
    keeps the pelvis over the feet, so this is the camera's downward look. `k` is in `court_frame`
    axes, before `level`. None when the clip starts too late to hold such a frame."""
    last = contact - round(QUIET_STANCE_BEFORE_CONTACT * fps)
    if last < 0:
        return None
    pelvis = k[: last + 1, J["pelvis"]]
    feet = (k[: last + 1, J["left_ankle"]] + k[: last + 1, J["right_ankle"]]) / 2
    v = pelvis - feet
    return float(np.median(np.degrees(np.arctan2(-v[:, 1], v[:, 2]))))


def estimate_pitch(leans: list[float]) -> float:
    """The camera's downward look (degrees) from many serves' `quiet_stance_lean`: their median."""
    return float(statistics.median(leans))


def level(k: np.ndarray, pitch_deg: float) -> np.ndarray:
    """Turn the camera's downward look away (about the x axis) so z is true up, then shift each
    frame so its lower ankle sits at height 0."""
    t = math.radians(pitch_deg)
    out = k.copy()
    y, z = k[..., 1], k[..., 2]
    out[..., 1] = y * math.cos(t) + z * math.sin(t)
    out[..., 2] = -y * math.sin(t) + z * math.cos(t)
    ground = np.minimum(out[:, J["left_ankle"], 2], out[:, J["right_ankle"], 2])
    out[..., 2] -= ground[:, None]
    return out


def reads_right_handed(k: np.ndarray) -> bool:
    """True when the right wrist peaks after the left wrist: the toss arm rises first and the
    hitting arm reaches highest at contact. A serve that fails this after mirroring has its arms'
    labels swapped somewhere in the clip and is left out."""
    return int(np.argmax(k[:, J["right_wrist"], 2])) > int(np.argmax(k[:, J["left_wrist"], 2]))


def contact_index(k: np.ndarray) -> int:
    """Contact: the frame where the hitting (right) wrist is highest."""
    return int(np.argmax(k[:, J["right_wrist"], 2]))


# Image units per skeleton unit when a skeleton becomes a Frame: a 1.3-tall server spans about a
# third of a square frame, centred, like a server filmed from 4 to 5 m.
_FRAME_SCALE = 0.25


def to_frames(k: np.ndarray, view: str, fps: float = FPS) -> list[Frame]:
    """The skeleton as seen by a level virtual camera, one Frame per sample, in the app's keypoint
    convention (x right, y up, square aspect). `behind_server` stands behind the server looking at
    the net (image x is the server's right); `open_side` stands at the server's right looking at
    the chest (image x is toward the net). The projection is orthographic: a camera 4 to 5 m away
    sees the body within a few percent of that."""
    horizontal = {"behind_server": 0, "open_side": 1}[view]
    frames = []
    for i, pose in enumerate(k):
        points = {
            name: Keypoint(
                x=0.5 + _FRAME_SCALE * float(pose[J[name], horizontal]),
                y=0.5 + _FRAME_SCALE * (float(pose[J[name], 2]) - 0.65),
                confidence=1.0,
            )
            for name in FRAME_JOINTS
        }
        points["neck"] = _midpoint(points["left_shoulder"], points["right_shoulder"])
        points["pelvis"] = _midpoint(points["left_hip"], points["right_hip"])
        frames.append(Frame(timestamp=round(i / fps, 4), keypoints=points, aspect_ratio=1.0))
    return frames


def _midpoint(a: Keypoint, b: Keypoint) -> Keypoint:
    return Keypoint(x=(a.x + b.x) / 2, y=(a.y + b.y) / 2, confidence=min(a.confidence, b.confidence))


PHASES = ("release", "trophy_pose", "racket_drop", "contact")


def knee_angle(pose: np.ndarray, side: str = "left") -> float:
    """The knee's angle in 3D (180 = straight). The left knee is the front knee of a right-handed
    serve, the one P7h's labeled trophy poses line up with."""
    return _angle_3d(pose[J[f"{side}_hip"]], pose[J[f"{side}_knee"]], pose[J[f"{side}_ankle"]])


def serve_events(k: np.ndarray, contact: int | None = None) -> dict[str, int | None]:
    """The four phase frames, placed by what the body does so they match how P7h labeled our pro
    fixtures (checked on its 20 labeled behind-the-server serves):

    - release: the toss wrist rising past the nose, the last such crossing before the toss wrist's
      highest point (labels sit within 0.07 s of it). None when the wrist is already above the
      nose as the clip starts.
    - trophy_pose: the front knee's deepest bend between release and contact (labels sit within
      0.04 s of the image's lowest hips and most-bent front knee).
    - racket_drop: the app's own detector on the behind-the-server projection, kept when it falls
      between trophy pose and contact. With no racket seen there is no body event to read it from.
    - contact: the hitting wrist's highest frame.

    The app's detector places trophy pose by the hips' lowest point in the image; the dataset
    removed the server's height above the court (each frame is shifted to put the lowest joint at 0),
    so on these skeletons that signal lands about 0.15 s early and is not used."""
    c = contact_index(k) if contact is None else contact
    toss, nose = k[: c + 1, J["left_wrist"], 2], k[: c + 1, J["nose"], 2]
    release = None
    for i in range(int(np.argmax(toss)), 0, -1):
        if toss[i] > nose[i] and toss[i - 1] <= nose[i - 1]:
            release = i
            break
    first = release if release is not None else 0
    trophy = first + int(np.argmin([knee_angle(k[i]) for i in range(first, c + 1)]))
    drop = engine_racket_drop(to_frames(k, "behind_server"))
    if drop is not None and not trophy < drop < c:
        drop = None
    return {"release": release, "trophy_pose": trophy, "racket_drop": drop, "contact": c}


def engine_racket_drop(frames: list[Frame]) -> int | None:
    """The racket-drop frame the app's detector picks with no ball or racket seen."""
    picked = detect_phases(frames, None, ServeContext(view="behind_server"))[ServePhase.racket_drop]
    if picked is None:
        return None
    return next(i for i, f in enumerate(frames) if f.timestamp == picked.timestamp)


# A knee read more bent than this anywhere from release to contact is a lifting error, not a serve:
# 39 of the 3,361 clean right-handed-reading serves have one (down to 12 degrees).
MIN_PLAUSIBLE_KNEE_ANGLE = 60.0


def plausible(k: np.ndarray, events: dict[str, int | None]) -> bool:
    """False when the skeleton folds a knee past MIN_PLAUSIBLE_KNEE_ANGLE between release (or the
    clip's start) and contact."""
    first = events["release"] or 0
    return all(knee_angle(k[i], side) >= MIN_PLAUSIBLE_KNEE_ANGLE
               for i in range(first, events["contact"] + 1) for side in ("left", "right"))


def body_rules(view: str) -> list[CandidateMetric]:
    """The rules of `view` a skeleton can read: every rule that needs no ball or racket box."""
    return [
        m for m in rule_metrics(view)
        if not m.metric.removesuffix("_torso") in ("ball_offset_x", "ball_offset_y", "ball_outside_span_x", "racket_low_offset_y")
    ]


def read_rules_2d(
    frames: list[Frame], phases: dict[str, int | None], metrics: list[CandidateMetric], step: int = 2,
) -> dict[str, dict[str, float]]:
    """Each rule's reading at its phase frame (`value`) and the largest change from reading `step`
    frames earlier or later (`error`): at 60 fps a step of 2 is one 1/30 s frame, P7h's measuring
    error on our 30 fps fixtures."""
    out: dict[str, dict[str, float]] = {}
    for m in metrics:
        i = phases.get(m.phase)
        if i is None:
            continue
        value = compute_metric_value(frames[i], m.metric, m.joints)
        if value is None:
            continue
        near = [compute_metric_value(frames[j], m.metric, m.joints) for j in (i - step, i + step) if 0 <= j < len(frames)]
        out[m.id] = {"value": value, "error": max((abs(v - value) for v in near if v is not None), default=0.0)}
    return out


def _angle_3d(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> float:
    u, v = a - b, c - b
    cos = float(np.dot(u, v) / (np.linalg.norm(u) * np.linalg.norm(v)))
    return math.degrees(math.acos(max(-1.0, min(1.0, cos))))


def torso_3d(pose: np.ndarray) -> float:
    """Shoulder midpoint to hip midpoint, in 3D: the ruler `torso_length` is in 2D."""
    shoulders = (pose[J["left_shoulder"]] + pose[J["right_shoulder"]]) / 2
    hips = (pose[J["left_hip"]] + pose[J["right_hip"]]) / 2
    return float(np.linalg.norm(shoulders - hips))


_IMAGE_X_AXIS = {"behind_server": 0, "open_side": 1}


def metric_3d(pose: np.ndarray, metric: str, joints: list[str], view: str = "behind_server") -> float:
    """A body rule's reading taken in 3D instead of on the image: the true angle at the joint, the
    segment's true angle from vertical, or a height or sideways difference over the 3D torso, with
    sideways meaning the image x of `view`."""
    p = [pose[J[j]] for j in joints]
    base = metric.removesuffix("_torso")
    if base == "angle":
        return _angle_3d(p[0], p[1], p[2])
    if base == "angle_from_vertical":
        return _angle_3d(p[0] + np.array([0.0, 0.0, 1.0]), p[0], p[1])
    axis = 2 if base == "y_diff" else _IMAGE_X_AXIS[view]
    raw = float(p[0][axis] - p[1][axis])
    return raw / torso_3d(pose) if metric.endswith("_torso") else raw


def read_rules_3d(k: np.ndarray, phases: dict[str, int | None], metrics: list[CandidateMetric], view: str) -> dict[str, float]:
    return {m.id: metric_3d(k[phases[m.phase]], m.metric, m.joints, view) for m in metrics if phases.get(m.phase) is not None}


VIEWS = ("behind_server", "open_side")


@dataclass
class ServeReading:
    """One dataset serve, read: where its phases fall and each body rule's reading there, on each
    view's projection (value and one-frame error) and in 3D."""

    id: str
    pro: str
    match: str
    pitch: float
    handedness: str
    serve_number: int | None
    phases: dict[str, int | None]
    readings: dict[str, dict[str, dict[str, float]]] = field(default_factory=dict)  # view -> rule -> value/error
    readings_3d: dict[str, dict[str, float]] = field(default_factory=dict)  # view -> rule -> value


def load_court_serve(path: Path, pro: str, pitch_deg: float | None) -> np.ndarray:
    """A serve file in court axes, mirrored when the server is left-handed and levelled when a
    pitch is given."""
    k = court_frame(np.load(path))
    if pro in LEFT_HANDED:
        k = mirror(k)
    return k if pitch_deg is None else level(k, pitch_deg)


# A match needs this many serves with a quiet stance to get its own pitch; others use the median
# over all serves.
MIN_SERVES_FOR_MATCH_PITCH = 5


@dataclass
class Pitch:
    """The camera's downward look: over all serves, and per match where enough serves show it."""

    overall: float
    per_match: dict[str, float]
    serves: int

    def of(self, match: str) -> float:
        return self.per_match.get(match, self.overall)


def measure_pitch(rows: list[dict], keypoints_dir: Path) -> Pitch:
    """Each match's camera pitch: the median quiet-stance lean of its serves."""
    leans: dict[str, list[float]] = {}
    for row in rows:
        path = keypoints_dir / row["filename"]
        if not path.exists():
            continue
        k = load_court_serve(path, row["server"], None)
        if reads_right_handed(k) and (lean := quiet_stance_lean(k, contact_index(k))) is not None:
            leans.setdefault(row.get("match_id", ""), []).append(lean)
    every = [v for vs in leans.values() for v in vs]
    if not every:
        raise SystemExit(f"no serve starts {QUIET_STANCE_BEFORE_CONTACT} s before contact to estimate the pitch from; pass --pitch")
    per_match = {m: estimate_pitch(vs) for m, vs in leans.items() if len(vs) >= MIN_SERVES_FOR_MATCH_PITCH}
    return Pitch(estimate_pitch(every), per_match, len(every))


def measure_serve(path: Path, row: dict, pitch_deg: float) -> ServeReading | str:
    """Every body rule of each view read on the skeleton's projection at `serve_events`' phase
    frames, and the same rules read in 3D; or why the serve is left out."""
    k = load_court_serve(path, row["server"], pitch_deg)
    if not reads_right_handed(k):
        return "arm labels swapped"
    phases = serve_events(k)
    if not plausible(k, phases):
        return "knee folded past 60 degrees"
    reading = ServeReading(
        id=row["filename"], pro=row["server"], match=row.get("match_id", ""), pitch=pitch_deg,
        handedness="left" if row["server"] in LEFT_HANDED else "right",
        serve_number=int(row["serve_number"]) if row.get("serve_number") is not None else None,
        phases=phases,
    )
    for view in VIEWS:
        reading.readings[view] = read_rules_2d(to_frames(k, view), phases, body_rules(view))
        reading.readings_3d[view] = read_rules_3d(k, phases, body_rules(view), view)
    return reading


def fixture_readings(labels: dict, fixtures_dir: Path, pro: str, view: str) -> dict[str, list[dict[str, float]]]:
    """Our court-level fixture readings of one pro at the labeled phase frames, per rule:
    `analyze_angles.measure_fixtures` restricted to the body rules."""
    from tools.analyze_angles import measure_fixtures

    results = measure_fixtures(labels, fixtures_dir, None, body_rules(view), view)
    out: dict[str, list[dict[str, float]]] = {}
    for serve in results.get(pro, {}).values():
        for rule_id, r in serve.items():
            out.setdefault(rule_id, []).append(r)
    return out


def quantiles(values: list[float], qs: tuple[float, ...] = (0.1, 0.5, 0.9)) -> list[float]:
    """Linear-interpolated quantiles (numpy's default), for a range read off many serves."""
    return [float(q) for q in np.quantile(np.array(values, dtype=float), qs)]


def agreement(dataset: list[float], fixture: list[float], fixture_errors: list[float]) -> dict[str, float | bool]:
    """Whether a rule reads the same on the dataset's serves of a pro as on our fixtures of that
    pro: the two medians differ by no more than the fixtures' 90th-percentile one-frame error, P7h's
    measuring error and the margin it put around every pro range."""
    gap = statistics.median(dataset) - statistics.median(fixture)
    error = one_frame_error_p90(fixture_errors)
    return {"median_gap": gap, "one_frame_error_p90": error, "agrees": abs(gap) <= error}


def share_outside(values: list[float], rule: dict) -> float:
    """Share of `values` a rules.json rule would flag."""
    def passes(v: float) -> bool:
        if rule["comparison"] == "gte":
            return v >= rule["threshold"]
        if rule["comparison"] == "lte":
            return v <= rule["threshold"]
        return rule["threshold_min"] <= v <= rule["threshold_max"]

    return sum(not passes(v) for v in values) / len(values) if values else 0.0


def depth_recovery(serves: list[np.ndarray], bones: list[tuple[str, str]]) -> float:
    """How much of the depth a rigid skeleton needs the lifter gave, for `bones` over `serves` (raw
    camera axes): the least-squares slope of each frame's lifted depth (|bone along the camera's
    look|) on the depth that would keep the bone at its full length (its 95th-percentile length)
    given its length on the image. 1 is a rigid skeleton; a lifter that leans on the 2D image
    and guesses little depth reads well under 1. Frames where the bone is near full length on the
    image (over 90%) are left out: they need almost no depth either way."""
    needed, lifted = [], []
    for k in serves:
        for a, b in bones:
            v = k[:, J[a]] - k[:, J[b]]
            on_image = np.hypot(v[:, 0], v[:, 2])
            full = np.quantile(np.linalg.norm(v, axis=1), 0.95)
            keep = on_image < 0.9 * full
            needed.append(np.sqrt(full**2 - on_image[keep] ** 2))
            lifted.append(np.abs(v[keep, 1]))
    x, y = np.concatenate(needed), np.concatenate(lifted)
    return float(np.dot(x, y) / np.dot(x, x))


DEPTH_BONES = {
    "upper arms": [("left_shoulder", "left_elbow"), ("right_shoulder", "right_elbow")],
    "forearms": [("left_elbow", "left_wrist"), ("right_elbow", "right_wrist")],
    "thighs": [("left_hip", "left_knee"), ("right_hip", "right_knee")],
    "shins": [("left_knee", "left_ankle"), ("right_knee", "right_ankle")],
}

NAMED_PROS = ("Carlos Alcaraz", "Jannik Sinner", "Novak Djokovic", "Taylor Fritz", "Alexander Zverev")


def _unit(m: CandidateMetric) -> str:
    return "torso lengths" if m.metric.endswith("_torso") else _RULE_UNIT.get(m.metric, "")


def print_alcaraz_check(readings: list[ServeReading], labels: dict, fixtures_dir: Path, pro: str = "Carlos Alcaraz") -> None:
    """MYSE-73's gate: each body rule on the dataset's serves of `pro` against our court-level
    fixtures of `pro`, read at the labeled phases."""
    mine = [r for r in readings if r.pro == pro]
    for view in VIEWS:
        fixture = fixture_readings(labels, fixtures_dir, pro, view)
        n_fix = max((len(v) for v in fixture.values()), default=0)
        print(f"\n===== {pro} at the 2024 US Open ({len(mine)} serves) vs our {n_fix} court-level {view} fixtures =====")
        for m in body_rules(view):
            data = [r.readings[view][m.id]["value"] for r in mine if m.id in r.readings[view]]
            data3 = [r.readings_3d[view][m.id] for r in mine if m.id in r.readings_3d[view]]
            fix = fixture.get(m.id, [])
            if not data or not fix:
                print(f"  {m.id}: dataset n={len(data)}, fixtures n={len(fix)}; not compared")
                continue
            a = agreement(data, [f["value"] for f in fix], [f["error"] for f in fix])
            a3 = agreement(data3, [f["value"] for f in fix], [f["error"] for f in fix])
            d10, d50, d90 = quantiles(data)
            print(f"  {m.id} ({_unit(m)}): fixtures median {statistics.median(f['value'] for f in fix):.2f}, one-frame error "
                  f"{a['one_frame_error_p90']:.2f} | image n={len(data)} median {d50:.2f} (p10 {d10:.2f}, p90 {d90:.2f}) "
                  f"gap {a['median_gap']:+.2f} {'agrees' if a['agrees'] else 'DIFFERS'} | 3D median "
                  f"{statistics.median(data3):.2f} gap {a3['median_gap']:+.2f} {'agrees' if a3['agrees'] else 'DIFFERS'}")


def robust_range(metric: str, values: list[float], errors: list[float]) -> tuple[float, float]:
    """P7h's range (`fit_rule_range`: the spread widened each side by the one-frame error, rounded
    outward) over the 5th to 95th percentile instead of the whole spread: across thousands of
    serves the extremes are lifting errors, not pros."""
    p5, p95 = quantiles(values, (0.05, 0.95))
    return fit_rule_range(metric, [p5, p95], [], errors)


def print_ranges(readings: list[ServeReading], rules: dict, min_serves: int, view: str = "behind_server") -> None:
    """Each body rule's p10, median and p90 per pro on the `view` projection, the named pros first,
    and the share of serves rules.json flags."""
    by_pro: dict[str, list[ServeReading]] = {}
    for r in readings:
        by_pro.setdefault(r.pro, []).append(r)
    pros = [p for p in NAMED_PROS if p in by_pro] + sorted(
        (p for p, rs in by_pro.items() if len(rs) >= min_serves and p not in NAMED_PROS), key=lambda p: (-len(by_pro[p]), p))
    rules_by_id = {r["id"]: r for r in rules["rules"]}
    print(f"\n===== {view} ranges per pro: {len(pros)} pros with {min_serves}+ serves (named pros always) =====")
    for m in body_rules(view):
        rule = rules_by_id[m.id]
        bound = f">= {rule['threshold']}" if rule["comparison"] == "gte" else (
            f"<= {rule['threshold']}" if rule["comparison"] == "lte" else f"{rule['threshold_min']} to {rule['threshold_max']}")
        everyone = [r.readings[view][m.id]["value"] for p in pros for r in by_pro[p] if m.id in r.readings[view]]
        medians = [statistics.median(v) for p in pros if len(v := [r.readings[view][m.id]["value"] for r in by_pro[p] if m.id in r.readings[view]]) >= 3]
        errors = [r.readings[view][m.id]["error"] for p in pros for r in by_pro[p] if m.id in r.readings[view]]
        e10, e50, e90 = quantiles(everyone)
        m10, m90 = quantiles(medians, (0.1, 0.9))
        low, high = robust_range(m.metric, everyone, errors)
        print(f"\n{m.id} ({_unit(m)}, rules.json {bound}): all {len(everyone)} serves p10 {e10:.2f} median {e50:.2f} "
              f"p90 {e90:.2f}, rules.json flags {100 * share_outside(everyone, rule):.1f}%; pro medians p10 {m10:.2f} to "
              f"p90 {m90:.2f}; p5 to p95 widened by the one-frame error ({one_frame_error_p90(errors):.2f}): {low:g} to {high:g}")
        for p in pros[: len([q for q in NAMED_PROS if q in by_pro])]:
            vals = [r.readings[view][m.id]["value"] for r in by_pro[p] if m.id in r.readings[view]]
            if len(vals) >= 3:
                q10, q50, q90 = quantiles(vals)
                print(f"  {p}: n={len(vals)} p10 {q10:.2f} median {q50:.2f} p90 {q90:.2f}; flagged {100 * share_outside(vals, rule):.0f}%")


def read_dataset(data: Path, quality: float, pitch: float | None) -> tuple[list[ServeReading], dict[str, int], Pitch]:
    """Every serve of at least `quality`, read; the reasons and counts of serves left out; the
    pitch used, measured per match unless `pitch` gives one for all."""
    meta_path = data / "metadata.parquet"
    if not meta_path.exists():
        meta_path = data / "metadata.csv"
    rows = [r for r in read_metadata(meta_path) if (r.get("quality_label") or 0) >= quality]
    keypoints_dir = data / "keypoints"
    pitches = measure_pitch(rows, keypoints_dir) if pitch is None else Pitch(pitch, {}, 0)
    readings: list[ServeReading] = []
    skipped: dict[str, int] = {}
    for row in rows:
        path = keypoints_dir / row["filename"]
        result = measure_serve(path, row, pitches.of(row.get("match_id", ""))) if path.exists() else "no keypoint file"
        if isinstance(result, str):
            skipped[result] = skipped.get(result, 0) + 1
        else:
            readings.append(result)
    return readings, skipped, pitches


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure the US Open 3D serve dataset against the app's body rules.")
    parser.add_argument("--data", type=Path, required=True, help="Folder with metadata.parquet (or .csv) and keypoints/.")
    parser.add_argument("--quality", type=float, default=3.0, help="Lowest quality label read (3 = no tracking errors).")
    parser.add_argument("--pitch", type=float, help="Camera pitch in degrees; estimated from the serves when left out.")
    parser.add_argument("--labels", type=Path, default=Path(__file__).parent / "pro_phase_labels.json")
    parser.add_argument("--fixtures", type=Path, default=Path(__file__).parent.parent / "tests/fixtures/pro_serves")
    parser.add_argument("--min-serves", type=int, default=10, help="Pros with at least this many serves get a range.")
    parser.add_argument("--json", type=Path, help="Write every serve's phases and readings here.")
    args = parser.parse_args()

    readings, skipped, pitch = read_dataset(args.data, args.quality, args.pitch)
    if pitch.serves:
        spread = quantiles(list(pitch.per_match.values()), (0.0, 1.0)) if pitch.per_match else [pitch.overall] * 2
        print(f"camera pitch: {pitch.overall:.1f} degrees over {pitch.serves} serves; {len(pitch.per_match)} matches "
              f"with their own, {spread[0]:.1f} to {spread[1]:.1f}")
    else:
        print(f"camera pitch: {pitch.overall:.1f} degrees (given)")
    print(f"serves read: {len(readings)}; left out: " + (", ".join(f"{k} {v}" for k, v in skipped.items()) or "none"))
    raw = [np.load(args.data / "keypoints" / r.id) for r in readings[::5]]
    print("depth the lifter gave, as a share of what a rigid skeleton needs: " + ", ".join(
        f"{name} {depth_recovery(raw, bones):.2f}" for name, bones in DEPTH_BONES.items()))

    labels = json.loads(args.labels.read_text())
    rules = json.loads((Path(__file__).parent.parent / "rules.json").read_text())
    print_alcaraz_check(readings, labels, args.fixtures)
    print_ranges(readings, rules, args.min_serves)
    if args.json:
        args.json.write_text(json.dumps({"pitch": pitch.__dict__, "serves": [r.__dict__ for r in readings]}, indent=1))


if __name__ == "__main__":
    main()
