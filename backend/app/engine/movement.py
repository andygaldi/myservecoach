"""The movement layer (P7i part 6a): how a serve's body moves between events, compared with a pro.

Five events are placed from the body alone, so a shadow swing (no ball) is read the same way as a
court serve and the pro's court clips and the player's clip compare like for like:

- start: `LEAD_SECONDS` before release, where the toss arm's lift and the first knee bend begin.
- release: the toss wrist rising past the nose.
- trophy pose: the front knee's deepest bend between release and contact.
- racket drop: the hitting forearm furthest from vertical between trophy pose and contact.
- contact: the hitting wrist's highest point.

Two stretches are compared, start to trophy pose and trophy pose to contact, each resampled to
`STRETCH_POINTS` points so the same point is the same moment of the motion in every serve. A pro
whose footage begins at the toss release (the US Open pros, part 7) has no start, so its profile
holds release to trophy pose in place of start to trophy pose. Racket
drop to contact lasts about 0.08 s, one or two poses at the app's 15 poses a second, so it is not a
stretch of its own and not timed. The checkpoint rules keep their own detector (`phases.py`); this
module never changes which frame a checkpoint reads.

Features are read on the image as the app sees it, with no 3D lifting: the lifter recovers about a
third of the depth and the behind view reads shoulder coil as well without it.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from app.engine.angles import (
    angle_xy,
    compute_angle,
    forearm_angle_from_vertical,
    keypoint_y,
    knee_flexion_angle,
    segment_angle_from_vertical,
    torso_length,
)
from app.models import Frame

LEAD_SECONDS = 0.4
STRETCH_POINTS = 21
# The app samples 15 poses a second; one pose in time is the least a curve or a time can be
# trusted to, so no pro's spread is allowed below what one pose moves a reading.
POSE_SECONDS = 1 / 15
# A stretch is graded by its RMS gap over the pro's RMS spread: a ratio of 1 or less is a match,
# up to 2 is close, beyond is off. Each curve point counts once, so a long flat stretch cannot
# hide a gap.
MATCH_RATIO = 1.0
CLOSE_RATIO = 2.0

EVENTS = ("start", "release", "trophy_pose", "racket_drop", "contact")
STRETCHES: dict[str, tuple[str, str]] = {
    "start_to_trophy_pose": ("start", "trophy_pose"),
    "release_to_trophy_pose": ("release", "trophy_pose"),
    "trophy_pose_to_contact": ("trophy_pose", "contact"),
}
# The stretches a profile may hold. Court-level pros (P7i part 2) have footage from before the toss,
# so they cover start to trophy pose. The US Open pros (part 7) have it from the toss release on,
# so they cover release to trophy pose instead: a profile never holds both.
COURT_STRETCHES = ("start_to_trophy_pose", "trophy_pose_to_contact")
RELEASE_STRETCHES = ("release_to_trophy_pose", "trophy_pose_to_contact")
# The stretches that end at trophy pose, where a feature's last point is graded alone and where
# the toss release to trophy pose time is graded.
TROPHY_END_STRETCHES = ("start_to_trophy_pose", "release_to_trophy_pose")
TIMING_FEATURE = "release to trophy pose time"
# `point` of a feature's reading that is the start stretch's last point alone; None for a curve.
TROPHY_POINT = "trophy_pose"

# The joints the pro's moving skeleton carries: the ones the app's pose model reports.
SKELETON_JOINTS = (
    "nose", "left_shoulder", "right_shoulder", "left_elbow", "right_elbow", "left_wrist", "right_wrist",
    "left_hip", "right_hip", "left_knee", "right_knee", "left_ankle", "right_ankle",
)


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Events:
    """Event times in the clip's own seconds; None where the body did not give one."""

    start: float | None = None
    release: float | None = None
    trophy_pose: float | None = None
    racket_drop: float | None = None
    contact: float | None = None

    def get(self, name: str) -> float | None:
        return getattr(self, name)

    def as_dict(self) -> dict[str, float | None]:
        return {name: self.get(name) for name in EVENTS}


def _series(frames: list[Frame], fn: Callable[[Frame], float | None]) -> np.ndarray:
    return np.array([v if (v := fn(f)) is not None else np.nan for f in frames], dtype=float)


def place_events(frames: list[Frame], hitting: str = "right", toss: str = "left") -> Events:
    """The five events of one serve segment, from the body. A joint below the pose model's
    confidence reads as missing and cannot be the extreme; an event that cannot be placed is None
    and so is every event that is placed from it."""
    if len(frames) < 3:
        return Events()
    hit = _series(frames, lambda f: keypoint_y(f, f"{hitting}_wrist"))
    if np.isnan(hit).all():
        return Events()
    contact = int(np.nanargmax(hit))

    toss_wrist = _series(frames[: contact + 1], lambda f: keypoint_y(f, f"{toss}_wrist"))
    nose = _series(frames[: contact + 1], lambda f: keypoint_y(f, "nose"))
    release: int | None = None
    if not np.isnan(toss_wrist).all():
        for i in range(int(np.nanargmax(toss_wrist)), 0, -1):
            if toss_wrist[i] > nose[i] and toss_wrist[i - 1] <= nose[i - 1]:
                release = i
                break

    first = release if release is not None else 0
    knees = _series(frames[first: contact + 1], lambda f: knee_flexion_angle(f, toss))
    trophy = first + int(np.nanargmin(knees)) if not np.isnan(knees).all() else None

    drop: int | None = None
    if trophy is not None:
        arm = _series(frames[trophy + 1: contact], lambda f: forearm_angle_from_vertical(f, hitting))
        if arm.size and not np.isnan(arm).all():
            drop = trophy + 1 + int(np.nanargmax(arm))

    def at(i: int | None) -> float | None:
        return None if i is None else frames[i].timestamp

    start = None if release is None else frames[release].timestamp - LEAD_SECONDS
    return Events(start=start, release=at(release), trophy_pose=at(trophy), racket_drop=at(drop), contact=at(contact))


# ---------------------------------------------------------------------------
# Features
# ---------------------------------------------------------------------------

def _scaled(frame: Frame, fn: Callable[[Frame, float], float | None]) -> float | None:
    torso = torso_length(frame)
    return None if torso is None else fn(frame, torso)


def _knee(side: str) -> Callable[[Frame], float | None]:
    return lambda f: knee_flexion_angle(f, side)


def _angle(a: str, b: str, c: str) -> Callable[[Frame], float | None]:
    def read(frame: Frame) -> float | None:
        pts = [angle_xy(frame, j) for j in (a, b, c)]
        return None if None in pts else compute_angle(*pts)

    return read


def _feet_apart(frame: Frame, torso: float) -> float | None:
    left, right = angle_xy(frame, "left_ankle"), angle_xy(frame, "right_ankle")
    return None if left is None or right is None else abs(right[0] - left[0]) / torso


def _hips_over_front_foot(frame: Frame, torso: float) -> float | None:
    """The mid-hip's sideways offset from the front (toss-side) ankle, in torsos; positive when
    the hips sit toward the image's right of the foot."""
    hips = [angle_xy(frame, j) for j in ("left_hip", "right_hip")]
    ankle = angle_xy(frame, "left_ankle")
    if ankle is None or None in hips:
        return None
    return ((hips[0][0] + hips[1][0]) / 2 - ankle[0]) / torso


def _line_width(left: str, right: str) -> Callable[[Frame, float], float | None]:
    """A left-to-right line's signed width in the image, in torsos: positive when square to the
    camera, shrinking to 0 as it turns side-on and negative once turned past it. Read this way
    the shoulder line gives coil and the hip line gives the hips' turn, as seen from behind."""
    def read(frame: Frame, torso: float) -> float | None:
        a, b = angle_xy(frame, left), angle_xy(frame, right)
        return None if a is None or b is None else (b[0] - a[0]) / torso

    return read


def _separation(frame: Frame, torso: float) -> float | None:
    shoulders = _line_width("left_shoulder", "right_shoulder")(frame, torso)
    hips = _line_width("left_hip", "right_hip")(frame, torso)
    return None if shoulders is None or hips is None else shoulders - hips


def _side_lean(frame: Frame) -> float | None:
    """The neck-to-pelvis line's lean from vertical in degrees, positive toward the image's left."""
    neck, pelvis = angle_xy(frame, "neck"), angle_xy(frame, "pelvis")
    if neck is None or pelvis is None:
        return None
    return math.degrees(math.atan2(-(neck[0] - pelvis[0]), neck[1] - pelvis[1]))


def _body_lean(frame: Frame) -> float | None:
    """The front (toss-side) ankle-to-nose line's lean from vertical in degrees, positive toward
    the image's left like `_side_lean`. Seen from behind it reads the whole body leaning over the
    front foot, which the trunk alone does not: the pros differ in where the head sits over the
    foot, not in how the trunk tilts."""
    ankle, nose = angle_xy(frame, "left_ankle"), angle_xy(frame, "nose")
    if ankle is None or nose is None:
        return None
    return math.degrees(math.atan2(-(nose[0] - ankle[0]), nose[1] - ankle[1]))


def _elbow_height(frame: Frame, torso: float) -> float | None:
    """The hitting elbow's height above the hitting shoulder in torsos (negative when below)."""
    elbow, shoulder = angle_xy(frame, "right_elbow"), angle_xy(frame, "right_shoulder")
    return None if elbow is None or shoulder is None else (elbow[1] - shoulder[1]) / torso


def _shoulder_tilt(frame: Frame, torso: float) -> float | None:
    """The front (toss-side) shoulder's height above the back one in torsos."""
    front, back = angle_xy(frame, "left_shoulder"), angle_xy(frame, "right_shoulder")
    return None if front is None or back is None else (front[1] - back[1]) / torso


def _ankle_rise(frame: Frame, torso: float) -> float | None:
    back, front = angle_xy(frame, "right_ankle"), angle_xy(frame, "left_ankle")
    return None if back is None or front is None else (back[1] - front[1]) / torso


@dataclass(frozen=True)
class Feature:
    name: str
    unit: str
    graded: bool
    read: Callable[[Frame], float | None]
    stretches: tuple[str, ...] = tuple(STRETCHES)
    # Stretches where a graded feature's curve is only drawn.
    drawn_in: tuple[str, ...] = ()
    # Also graded at trophy pose: the start stretch's last point against the pro's median and
    # spread there.
    trophy_graded: bool = False

    def curve_graded(self, stretch: str) -> bool:
        return self.graded and stretch not in self.drawn_in


_ARMS = ("trophy_pose_to_contact",)
# A phone 3 to 8 m behind and 0.8 to 1.5 m high shifts shoulder tilt at trophy pose by up to 0.14
# torsos at its median (0.24 at the 90th percentile), more than the pros' 0.08 spread: a low phone
# makes the near shoulder look higher, a high one lower. It is drawn, not graded
# (tools/shoulder_tilt_perspective.py). Turn on only when that check passes.
SHOULDER_TILT_GRADED = False

# The pro comparison lists these after every arm and toss row (P7n part 2: legs after the arm).
# The coaching video this follows argues against leg cues, and the hip drive check is switched off,
# so the leg rows read as background, not as the first thing to fix.
LEG_FEATURES = frozenset({"front knee angle", "back knee angle", "feet apart", "hips over the front foot"})


# Graded: the features that repeat within a pro and differ between pros in the 2024 US Open
# measuring (ICC 0.35 or more). Ankle rise and the arms after racket drop are drawn but not graded:
# they repeat too little within a pro to say a player is off.
FEATURES: tuple[Feature, ...] = (
    Feature("front knee angle", "degrees", True, _knee("left")),
    Feature("back knee angle", "degrees", True, _knee("right")),
    Feature("feet apart", "torso lengths", True, lambda f: _scaled(f, _feet_apart)),
    Feature("trunk side lean", "degrees", True, _side_lean),
    Feature("hips over the front foot", "torso lengths", True, lambda f: _scaled(f, _hips_over_front_foot)),
    Feature("toss arm from vertical", "degrees", True, lambda f: segment_angle_from_vertical(f, "left_shoulder", "left_wrist")),
    Feature("hip-shoulder separation", "torso lengths", True, lambda f: _scaled(f, _separation)),
    Feature("shoulder coil", "torso lengths", True, lambda f: _scaled(f, _line_width("left_shoulder", "right_shoulder"))),
    Feature("hitting forearm from vertical", "degrees", True, lambda f: forearm_angle_from_vertical(f, "right"),
            drawn_in=("trophy_pose_to_contact",)),
    Feature("hitting elbow height", "torso lengths", False, lambda f: _scaled(f, _elbow_height), TROPHY_END_STRETCHES,
            trophy_graded=True),
    Feature("body lean over the front foot", "degrees", True, _body_lean, TROPHY_END_STRETCHES, trophy_graded=True),
    Feature("shoulder tilt", "torso lengths", SHOULDER_TILT_GRADED, lambda f: _scaled(f, _shoulder_tilt),
            TROPHY_END_STRETCHES, trophy_graded=SHOULDER_TILT_GRADED),
    Feature("ankle rise", "torso lengths", False, lambda f: _scaled(f, _ankle_rise)),
    Feature("hitting upper arm from torso", "degrees", False, _angle("right_hip", "right_shoulder", "right_elbow"), _ARMS),
    Feature("hitting elbow angle", "degrees", False, _angle("right_shoulder", "right_elbow", "right_wrist"), _ARMS),
)


# ---------------------------------------------------------------------------
# Resampling
# ---------------------------------------------------------------------------

def stretch_times(t0: float, t1: float) -> np.ndarray:
    """`STRETCH_POINTS` times from `t0` to `t1`, both included."""
    return np.linspace(t0, t1, STRETCH_POINTS)


def resample(times: np.ndarray, values: np.ndarray, at: np.ndarray) -> np.ndarray:
    """`values` (sampled at `times`) read at `at`; a missing sample is bridged from its neighbours.
    NaN throughout when the stretch falls outside the clip or fewer than two samples are present."""
    ok = ~np.isnan(values)
    if ok.sum() < 2 or at[0] < times[0] - 1e-9 or at[-1] > times[-1] + 1e-9:
        return np.full(len(at), np.nan)
    return np.interp(at, times[ok], values[ok])


def stretch_window(events: Events, stretch: str) -> tuple[float, float] | None:
    a, b = (events.get(e) for e in STRETCHES[stretch])
    return (a, b) if a is not None and b is not None and b > a else None


def stretch_curves(frames: list[Frame], events: Events) -> dict[str, dict[str, np.ndarray]]:
    """{stretch: {feature: curve}} for each stretch the clip covers; NaN where a feature is unseen."""
    times = np.array([f.timestamp for f in frames])
    out: dict[str, dict[str, np.ndarray]] = {}
    for stretch in STRETCHES:
        window = stretch_window(events, stretch)
        if window is None or window[0] < times[0] - 1e-9 or window[1] > times[-1] + 1e-9:
            continue
        at = stretch_times(*window)
        out[stretch] = {
            f.name: resample(times, _series(frames, f.read), at) for f in FEATURES if stretch in f.stretches
        }
    return out


def skeleton_curves(frames: list[Frame], events: Events) -> dict[str, dict[str, np.ndarray]]:
    """{stretch: {joint: array(STRETCH_POINTS, 2)}}: each joint relative to the mid-hip in torso
    lengths (x scaled by the image's aspect, as `angle_xy` does), so serves filmed at different
    distances overlay. The ruler is the stretch's median torso, not each frame's own, which a bent
    trunk would shrink."""
    times = np.array([f.timestamp for f in frames])
    out: dict[str, dict[str, np.ndarray]] = {}
    for stretch in STRETCHES:
        window = stretch_window(events, stretch)
        if window is None or window[0] < times[0] - 1e-9 or window[1] > times[-1] + 1e-9:
            continue
        torsos = _series(frames, torso_length)
        if np.isnan(torsos).all():
            continue
        inside = (times >= window[0]) & (times <= window[1]) & ~np.isnan(torsos)
        torso = float(np.median(torsos[inside] if inside.any() else torsos[~np.isnan(torsos)]))
        at = stretch_times(*window)
        hip_x = _series(frames, lambda f: _mid_hip(f, 0))
        hip_y = _series(frames, lambda f: _mid_hip(f, 1))
        joints = {}
        for joint in SKELETON_JOINTS:
            x = _series(frames, lambda f, j=joint: _xy(f, j, 0))
            y = _series(frames, lambda f, j=joint: _xy(f, j, 1))
            rel = np.stack([(resample(times, x - hip_x, at)) / torso, (resample(times, y - hip_y, at)) / torso], axis=1)
            joints[joint] = rel
        out[stretch] = joints
    return out


def _xy(frame: Frame, joint: str, axis: int) -> float | None:
    p = angle_xy(frame, joint)
    return None if p is None else p[axis]


def _mid_hip(frame: Frame, axis: int) -> float | None:
    a, b = angle_xy(frame, "left_hip"), angle_xy(frame, "right_hip")
    return None if a is None or b is None else (a[axis] + b[axis]) / 2


def pose_shift_error(frames: list[Frame], events: Events, stretch: str, feature: Feature) -> np.ndarray:
    """How far one pose in time moves a feature's curve at each point: the larger change from
    reading the curve `POSE_SECONDS` earlier or later. The measuring error a pro's spread may not
    fall below."""
    window = stretch_window(events, stretch)
    times = np.array([f.timestamp for f in frames])
    values = _series(frames, feature.read)
    at = stretch_times(*window)
    base = resample(times, values, at)
    shifted = [resample(times, values, np.clip(at + d, times[0], times[-1])) for d in (-POSE_SECONDS, POSE_SECONDS)]
    return np.maximum(np.abs(shifted[0] - base), np.abs(shifted[1] - base))


# ---------------------------------------------------------------------------
# Comparison with a pro's movement profile
# ---------------------------------------------------------------------------

def grade_ratio(ratio: float) -> str:
    return "match" if ratio <= MATCH_RATIO else "close" if ratio <= CLOSE_RATIO else "off"


def _nan(values: list[float | None]) -> np.ndarray:
    return np.array([np.nan if v is None else v for v in values], dtype=float)


def compare_curve(curve: np.ndarray, entry: dict) -> dict | None:
    """One feature's curve against the pro's median and spread per point. Gap is the RMS of the
    differences over the points both read, spread the RMS of the pro's own spread over the same
    points, and the largest gap the signed difference at its worst point. None when fewer than
    half the curve's points can be compared."""
    median, spread = _nan(entry["median"]), _nan(entry["spread"])
    usable = ~np.isnan(curve) & ~np.isnan(median) & ~np.isnan(spread)
    if usable.sum() * 2 < STRETCH_POINTS:
        return None
    diff = curve[usable] - median[usable]
    gap = float(np.sqrt(np.mean(diff ** 2)))
    pro_spread = float(np.sqrt(np.mean(spread[usable] ** 2)))
    worst = int(np.argmax(np.abs(diff)))
    point = int(np.flatnonzero(usable)[worst])
    ratio = gap / pro_spread if pro_spread > 0 else math.inf
    return {
        "gap": gap,
        "spread": pro_spread,
        "ratio": ratio,
        "grade": grade_ratio(ratio),
        "largest_gap": {"point": point, "fraction": point / (STRETCH_POINTS - 1), "gap": float(diff[worst])},
    }


def compare_trophy_pose(curve: np.ndarray, entry: dict) -> dict | None:
    """A start-stretch curve's last point, trophy pose itself, against the pro's median and spread
    there: signed gap in the feature's unit. None when the curve's last point is NaN (a missing
    pose is bridged from its neighbours, so only a stretch end the clip cannot reach or one with
    too few readings is) or the pro's median or spread there is missing."""
    value, median, spread = curve[-1], _nan(entry["median"])[-1], _nan(entry["spread"])[-1]
    if np.isnan(value) or np.isnan(median) or np.isnan(spread):
        return None
    gap = float(value - median)
    ratio = abs(gap) / float(spread) if spread > 0 else math.inf
    return {"gap": gap, "spread": float(spread), "ratio": ratio, "grade": grade_ratio(ratio), "largest_gap": None}


def compare_timing(value: float, entry: dict) -> dict:
    """A scalar time against the pro's median and spread: signed gap in seconds."""
    gap = value - entry["median"]
    ratio = abs(gap) / entry["spread"]
    return {"gap": gap, "spread": entry["spread"], "ratio": ratio, "grade": grade_ratio(ratio), "largest_gap": None}


def timing_stretch(movement: dict) -> str | None:
    """The stretch of a profile that carries the release to trophy pose time: the one ending at
    trophy pose that the profile holds."""
    return next((s for s in TROPHY_END_STRETCHES if s in movement["stretches"]), None)


def compare_movement(frames: list[Frame], movement: dict, hitting: str = "right", toss: str = "left") -> dict:
    """The player's serve segment against a pro's movement profile (the `movement` section of one
    view): events, and per stretch the graded and ungraded features and the pro's skeleton.
    A stretch the clip does not cover, or a feature the pose model did not see, is left out."""
    events = place_events(frames, hitting, toss)
    curves = stretch_curves(frames, events)
    stretches = []
    for stretch, (a, b) in STRETCHES.items():
        pro = movement["stretches"].get(stretch)
        if pro is None or stretch not in curves:
            continue
        features = []
        for feature in FEATURES:
            entry = pro["features"].get(feature.name)
            if entry is None or feature.name not in curves[stretch]:
                continue
            result = compare_curve(curves[stretch][feature.name], entry)
            if result is None:
                continue
            graded = feature.curve_graded(stretch)
            result["grade"] = result["grade"] if graded else None
            features.append({"feature": feature.name, "unit": feature.unit, "graded": graded, "point": None, **result})
            if feature.trophy_graded and stretch in TROPHY_END_STRETCHES:
                at_trophy = compare_trophy_pose(curves[stretch][feature.name], entry)
                if at_trophy is not None:
                    features.append({"feature": feature.name, "unit": feature.unit, "graded": True, "point": TROPHY_POINT,
                                     **at_trophy})
        if stretch == timing_stretch(movement) and events.release is not None and events.trophy_pose is not None \
                and movement.get("timing", {}).get(TIMING_FEATURE):
            features.append({
                "feature": TIMING_FEATURE, "unit": "seconds", "graded": True, "point": None,
                **compare_timing(events.trophy_pose - events.release, movement["timing"][TIMING_FEATURE]),
            })
        # Stable, so arm and toss rows keep their order and so do the leg rows among themselves.
        features.sort(key=lambda f: f["feature"] in LEG_FEATURES)
        stretches.append({
            "stretch": stretch, "start_event": a, "end_event": b,
            "start_time": events.get(a), "end_time": events.get(b),
            "features": features, "skeleton": pro["skeleton"],
        })
    return {"events": events.as_dict(), "stretches": stretches, "pro_events": dict(movement.get("events", {}))}
