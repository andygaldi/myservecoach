#!/usr/bin/env python3
"""
pro_timing_standards.py — how pros time a serve, as numbers the app can grade a player against.

Reads the 2024 US Open 3D serves through us_open_serves.py (files git-ignored; Wang et al.,
University of Virginia, CC BY 4.0), places each serve's events from the body, measures six timings on
the serve as seen from behind, and writes the middle 80% of pro medians per tour and gather style to
pros/standards/timing.json. With --check-labels it also measures the same six timings on our hand-
labeled serves twice, on the labels and on body-placed events, and reports the difference as each
measure's error, and whether the tours differ by more than that error.

Measures (seconds):
- knee_pause: how long the front knee stays within KNEE_NEAR_DEGREES of its deepest bend, from
  FEET_LOOKBACK_SECONDS before release to contact. The US Open serves are read at the app's 15 poses
  a second, and a serve whose pause run touches the window's first frame is left out: its start is
  unseen. Graded on a session's median, and only a pause longer than the band is a fault.
- back_foot_arrival: how long before contact the back foot's ankle comes within FEET_TOGETHER_TORSO
  torso lengths of the front foot's in the behind image, looking from 0.4 s before release on. The
  serve's style is pinpoint when that is PINPOINT_SECONDS or more before contact, late otherwise. A
  serve whose feet start already together, or never come together, has no arrival and joins neither.
- release_to_trophy, trophy_to_racket_drop, release_to_contact: event to event.
- shoulders_start_before_contact: the shoulder line is most turned away from the net between release
  and contact; the turn toward the net starts there.
- shoulders_start_minus_leg_drive: that moment minus the trophy pose, where the legs start driving.

Usage:
    python backend/tools/pro_timing_standards.py --data backend/tools/calibration_data/us_open_2024
    python backend/tools/pro_timing_standards.py --data ... --check-labels
"""

import argparse
import json
import math
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

# Allow running from the repo root or from inside backend/.
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.engine.angles import angle_xy, compute_angle, knee_flexion_angle, torso_length
from app.models import Frame
from tools import us_open_serves as uo
from tools.left_right_check import load_fixture

BACKEND = Path(__file__).parent.parent
DEFAULT_OUT = BACKEND / "pros" / "standards" / "timing.json"

FEET_TOGETHER_TORSO = 0.35
PINPOINT_SECONDS = 0.3
# The feet are looked at from this long before release, where the stance is still set.
FEET_LOOKBACK_SECONDS = 0.4
MIN_SERVES_PER_PRO = 10
# A pro's median needs this many readings of the measure.
MIN_READINGS_PER_PRO = 5
# A band over fewer pros than this is two or three people's habits, not a standard: no band.
MIN_PROS_PER_BAND = 5
BAND_PERCENTILES = (10, 90)
# The app samples 15 poses a second; a band narrower than one pose could not be told from the
# step between two samples.
POSE_SECONDS = 0.067
# One serve's knee pause moves by up to 0.133 s (p90; median 0.067 s) with where the 15 Hz samples
# fall, so its band is at least two poses wide.
KNEE_PAUSE_BAND_FLOOR = 0.133
APP_POSES_PER_SECOND = 15
# The front knee counts as paused while within this many degrees of its deepest bend.
KNEE_NEAR_DEGREES = 8.0

MEASURES = (
    "back_foot_arrival",
    "release_to_trophy",
    "trophy_to_racket_drop",
    "release_to_contact",
    "shoulders_start_before_contact",
    "shoulders_start_minus_leg_drive",
    "knee_pause",
)
# Bands narrower than this are widened; a measure not listed uses POSE_SECONDS.
BAND_FLOORS = {"knee_pause": KNEE_PAUSE_BAND_FLOOR}
# Measures that do not depend on how a serve is gathered also get a band over every serve of a
# tour, under this style key, so serves with unreadable feet still count.
ANY_STYLE = "any"
ANY_STYLE_MEASURES = ("knee_pause",)
STYLES = ("pinpoint", "late")
TOURS = ("men", "women")
TOUR_OF_GENDER = {"M": "men", "F": "women"}

CREDIT = {
    "source": "2024 US Open 3D serve dataset",
    "authors": "Wang et al., University of Virginia",
    "paper": "Large-Scale 3D Pose Estimation of Professional Tennis Serves from Broadcast Video (CVPR 2026 workshop)",
    "url": "https://github.com/jasnwag/tennis_serve_dataset",
    "license": "CC BY 4.0",
}

# Hand-labeled serves sit in clips of up to several serves; a serve's window for body placement
# runs from this long before its labeled release to this long after its labeled contact.
WINDOW_BEFORE_RELEASE = 1.0
WINDOW_AFTER_CONTACT = 0.3


# ---------------------------------------------------------------------------
# Per-serve measures
# ---------------------------------------------------------------------------

def _per_frame(frames: list[Frame], fn) -> np.ndarray:
    return np.array([v if (v := fn(f)) is not None else np.nan for f in frames], dtype=float)


def _across_torso(frame: Frame, a: str, b: str, axis: int = 0) -> float | None:
    pa, pb, torso = angle_xy(frame, a), angle_xy(frame, b), torso_length(frame)
    if pa is None or pb is None or not torso:
        return None
    return (pb[axis] - pa[axis]) / torso


def feet_apart(frames: list[Frame]) -> np.ndarray:
    """How far apart the ankles are across the behind image, in torso lengths."""
    return _per_frame(frames, lambda f: None if (v := _across_torso(f, "left_ankle", "right_ankle")) is None else abs(v))


def shoulders_across(frames: list[Frame]) -> np.ndarray:
    """The shoulder line's width across the behind image in torso lengths: widest square to the
    camera, narrowest when turned away."""
    return _per_frame(frames, lambda f: _across_torso(f, "left_shoulder", "right_shoulder"))


def back_foot_arrival(times: np.ndarray, apart: np.ndarray, release: float, contact: float) -> tuple[float | None, str | None]:
    """(seconds before contact the feet first come within FEET_TOGETHER_TORSO, style). The style is
    pinpoint or late; (None, "together from start") when the feet are already together at the window's
    start and (None, "never") when they never come together by contact."""
    idx = np.where((times >= release - FEET_LOOKBACK_SECONDS - 1e-9) & (times <= contact + 1e-9))[0]
    idx = idx[~np.isnan(apart[idx])]
    if not len(idx):
        return None, None
    if apart[idx[0]] < FEET_TOGETHER_TORSO:
        return None, "together from start"
    hit = [i for i in idx if apart[i] < FEET_TOGETHER_TORSO]
    if not hit:
        return None, "never"
    arrival = contact - float(times[hit[0]])
    return arrival, "pinpoint" if arrival >= PINPOINT_SECONDS - 1e-9 else "late"


def knee_pause(frames: list[Frame], release: float, contact: float) -> float | None:
    """Seconds the front (left) knee stays within KNEE_NEAR_DEGREES of its deepest bend, from
    FEET_LOOKBACK_SECONDS before release to contact: the first to the last sample of the run around
    the deepest bend. None when the window has fewer than 4 readable poses, or when the run reaches
    the window's first pose, since the pause then began earlier than the clip shows."""
    window = [f for f in frames if release - FEET_LOOKBACK_SECONDS - 1e-6 <= f.timestamp <= contact + 1e-6]
    readings = [(f.timestamp, v) for f in window if (v := knee_flexion_angle(f, "left")) is not None]
    if len(readings) < 4:
        return None
    deepest = min(range(len(readings)), key=lambda i: readings[i][1])
    limit = readings[deepest][1] + KNEE_NEAR_DEGREES
    first = last = deepest
    while first > 0 and readings[first - 1][1] <= limit:
        first -= 1
    while last < len(readings) - 1 and readings[last + 1][1] <= limit:
        last += 1
    if first == 0:
        return None
    return readings[last][0] - readings[first][0]


@dataclass
class ServeMeasures:
    style: str | None  # pinpoint, late, "together from start", "never" or None (feet unreadable)
    values: dict[str, float]  # measure -> seconds; only those the serve's events and joints allow


def measure_serve(frames: list[Frame], events: dict[str, float | None]) -> ServeMeasures:
    """The seven timings of one serve seen from behind. `events` holds release, trophy_pose,
    racket_drop and contact as clip seconds; the first and last are required for any reading."""
    release, trophy, drop, contact = (events.get(e) for e in uo.PHASES)
    values: dict[str, float] = {}
    if release is None or contact is None:
        return ServeMeasures(None, values)
    times = np.array([f.timestamp for f in frames])
    arrival, style = back_foot_arrival(times, feet_apart(frames), release, contact)
    if arrival is not None:
        values["back_foot_arrival"] = arrival
    values["release_to_contact"] = contact - release
    if trophy is not None:
        values["release_to_trophy"] = trophy - release
    if trophy is not None and drop is not None:
        values["trophy_to_racket_drop"] = drop - trophy
    if (pause := knee_pause(frames, release, contact)) is not None:
        values["knee_pause"] = pause
    across = shoulders_across(frames)
    inside = np.where((times >= release - 1e-9) & (times <= contact + 1e-9) & ~np.isnan(across))[0]
    if len(inside):
        turned = float(times[inside[int(np.argmin(across[inside]))]])
        values["shoulders_start_before_contact"] = contact - turned
        if trophy is not None:
            values["shoulders_start_minus_leg_drive"] = turned - trophy
    return ServeMeasures(style, values)


# ---------------------------------------------------------------------------
# Body-placed events on 2D keypoints
# ---------------------------------------------------------------------------

def _heights(frames: list[Frame], joint: str) -> np.ndarray:
    return _per_frame(frames, lambda f: None if (p := angle_xy(f, joint)) is None else p[1])


def _front_knee_angle(frame: Frame) -> float | None:
    hip, knee, ankle = (angle_xy(frame, f"left_{j}") for j in ("hip", "knee", "ankle"))
    return None if hip is None or knee is None or ankle is None else compute_angle(hip, knee, ankle)


def body_events_2d(frames: list[Frame]) -> dict[str, float | None]:
    """us_open_serves.serve_events' four events placed on a 2D serve (a right-handed reading, as
    our fixtures are): contact where the hitting wrist is highest; release where the toss wrist last
    rises past the nose before it peaks; trophy pose at the front knee's deepest bend after release;
    racket drop from the app's detector, kept between trophy pose and contact."""
    out: dict[str, float | None] = {e: None for e in uo.PHASES}
    right = _heights(frames, "right_wrist")
    if np.isnan(right).all():
        return out
    contact = int(np.nanargmax(right))
    out["contact"] = frames[contact].timestamp
    toss, nose = _heights(frames, "left_wrist")[: contact + 1], _heights(frames, "nose")[: contact + 1]
    if np.isnan(toss).all():
        return out
    release = None
    for i in range(int(np.nanargmax(toss)), 0, -1):
        if toss[i] > nose[i] and toss[i - 1] <= nose[i - 1]:
            release = i
            break
    if release is None:
        return out
    out["release"] = frames[release].timestamp
    knees = _per_frame(frames[release: contact + 1], _front_knee_angle)
    if np.isnan(knees).all():
        return out
    trophy = release + int(np.nanargmin(knees))
    out["trophy_pose"] = frames[trophy].timestamp
    drop = uo.engine_racket_drop(frames)
    if drop is not None and trophy < drop < contact:
        out["racket_drop"] = frames[drop].timestamp
    return out


# ---------------------------------------------------------------------------
# Standards
# ---------------------------------------------------------------------------

def band(medians: list[float], floor: float = POSE_SECONDS) -> dict[str, float]:
    """The 10th to 90th percentile of pro medians, at least `floor` wide (widened evenly about
    its middle), rounded outward to milliseconds so rounding never narrows it."""
    low, high = (float(np.percentile(medians, p)) for p in BAND_PERCENTILES)
    if high - low < floor:
        middle = (low + high) / 2
        low, high = middle - floor / 2, middle + floor / 2
    return {
        "low": math.floor(round(low, 6) * 1000) / 1000,
        "median": round(float(np.median(medians)), 3),
        "high": math.ceil(round(high, 6) * 1000) / 1000,
    }


def build_standards(rows: list[dict]) -> dict:
    """Standards per tour and style from serve rows `{pro, tour, style, values}`: for each pro with
    MIN_SERVES_PER_PRO serves of a style, the median of each measure; then each measure's band over
    those pros. A group with fewer than MIN_PROS_PER_BAND such pros keeps its counts and gets no
    measures."""
    out: dict[str, dict[str, dict]] = {}
    left_out = {"together from start": 0, "never": 0, "unreadable": 0}
    for row in rows:
        if row["style"] not in STYLES:
            left_out[row["style"] if row["style"] in left_out else "unreadable"] += 1
    for tour in TOURS:
        out[tour] = {}
        for style in (*STYLES, ANY_STYLE):
            serves = [r for r in rows if r["tour"] == tour and (style == ANY_STYLE or r["style"] == style)]
            by_pro: dict[str, list[dict]] = {}
            for r in serves:
                by_pro.setdefault(r["pro"], []).append(r["values"])
            pros = {p: v for p, v in by_pro.items() if len(v) >= MIN_SERVES_PER_PRO}
            measures = {}
            names = ANY_STYLE_MEASURES if style == ANY_STYLE else MEASURES
            for name in names if len(pros) >= MIN_PROS_PER_BAND else ():
                medians = [
                    statistics.median(vals)
                    for v in pros.values()
                    if len(vals := [m[name] for m in v if name in m]) >= MIN_READINGS_PER_PRO
                ]
                if medians:
                    measures[name] = {**band(medians, BAND_FLOORS.get(name, POSE_SECONDS)), "pros": len(medians)}
            out[tour][style] = {"serves": len(serves), "pros": len(pros), "measures": measures}
    return {
        "version": 1,
        "credit": CREDIT,
        "unit": "seconds",
        "band": f"percentiles {BAND_PERCENTILES[0]} to {BAND_PERCENTILES[1]} of pro medians, at least {POSE_SECONDS} wide ({KNEE_PAUSE_BAND_FLOOR} for knee_pause)",
        "knee_pause": f"front knee within {KNEE_NEAR_DEGREES:g} degrees of its deepest bend, from {FEET_LOOKBACK_SECONDS} s before release to contact, read at {APP_POSES_PER_SECOND} poses a second; style {ANY_STYLE} is every serve of the tour",
        "min_serves_per_pro": MIN_SERVES_PER_PRO,
        "min_pros_per_band": MIN_PROS_PER_BAND,
        "pinpoint": f"back foot within {FEET_TOGETHER_TORSO} torso lengths of the front foot {PINPOINT_SECONDS} s or more before contact",
        "left_out": left_out,
        "standards": out,
    }


def read_us_open(data: Path) -> list[dict]:
    """One row per readable US Open serve: pro, tour, style and timings."""
    meta_path = data / "metadata.parquet"
    if not meta_path.exists():
        meta_path = data / "metadata.csv"
    tour_of = {r["filename"]: TOUR_OF_GENDER.get(r.get("gender")) for r in uo.read_metadata(meta_path)}
    readings, _, _ = uo.read_dataset(data, 3.0, None)
    rows = []
    for rd in readings:
        k = uo.load_court_serve(data / "keypoints" / rd.id, rd.pro, rd.pitch)
        events = {e: (i / uo.FPS if (i := rd.phases.get(e)) is not None else None) for e in uo.PHASES}
        frames = uo.to_frames(k, "behind_server")
        m = measure_serve(frames, events)
        # The app reads 15 poses a second; the pause is read at that rate, the rest at 60.
        m.values.pop("knee_pause", None)
        if events["release"] is not None and events["contact"] is not None:
            stride = round(uo.FPS / APP_POSES_PER_SECOND)
            if (pause := knee_pause(frames[::stride], events["release"], events["contact"])) is not None:
                m.values["knee_pause"] = pause
        if tour_of.get(rd.id):
            rows.append({"pro": rd.pro, "tour": tour_of[rd.id], "style": m.style, "values": m.values})
    return rows


# ---------------------------------------------------------------------------
# Step zero: error against hand labels
# ---------------------------------------------------------------------------

def labeled_serves(backend: Path = BACKEND) -> list[dict]:
    """The 20 labeled pro serves and the 18 labeled behind-server serves (frames, labeled events)."""
    out = []
    pro = json.loads((backend / "tools/pro_phase_labels.json").read_text())
    for s in pro["serves"]:
        if s["view"] != "behind_server":
            continue
        frames = load_fixture(backend / "tests/fixtures/pro_serves" / f"{s['id']}.json.gz")
        out.append({"id": s["id"], "group": "pro", "frames": frames, "labels": s["phases"]})
    own = json.loads((backend / "tools/behind_server_phase_labels.json").read_text())
    for video, serves in own["videos"].items():
        frames = load_fixture(backend / "tests/fixtures/behind_server" / f"{video}.json.gz")
        for s in serves:
            out.append({"id": f"{video}#{s['serve_index']}", "group": "player", "frames": frames, "labels": s["phases"]})
    return out


def serve_window(frames: list[Frame], labels: dict[str, float]) -> list[Frame]:
    lo, hi = labels["release"] - WINDOW_BEFORE_RELEASE, labels["contact"] + WINDOW_AFTER_CONTACT
    return [f for f in frames if lo <= f.timestamp <= hi]


def label_errors(serves: list[dict]) -> dict[str, dict[str, list[float]]]:
    """Per group and measure (or event), the body-placed value minus the hand-labeled one, in
    seconds, for every serve where both exist. Events appear under `event:<name>`."""
    errors: dict[str, dict[str, list[float]]] = {}
    for s in serves:
        window = serve_window(s["frames"], s["labels"])
        placed = body_events_2d(window)
        labeled, body = measure_serve(window, s["labels"]), measure_serve(window, placed)
        group = errors.setdefault(s["group"], {})
        for e in uo.PHASES:
            if placed.get(e) is not None:
                group.setdefault(f"event:{e}", []).append(placed[e] - s["labels"][e])
        for name in MEASURES:
            if name in labeled.values and name in body.values:
                group.setdefault(name, []).append(body.values[name] - labeled.values[name])
    return errors


def error_summary(errs: list[float]) -> dict[str, float]:
    a = np.abs(errs)
    return {"n": len(a), "median": float(np.median(a)), "p90": float(np.percentile(a, 90)), "max": float(a.max())}


def tour_gaps(standards: dict) -> list[dict]:
    """Per style and measure, the men's band minus the women's: the medians and each band edge."""
    gaps = []
    for style in STYLES:
        # Knee pause's error against labels is zero (it reads no placed event beyond release and
        # contact); its real error is the sampling one, which the band floor covers.
        for name in (m for m in MEASURES if m != "knee_pause"):
            m, w = (standards["standards"][t][style]["measures"].get(name) for t in TOURS)
            if m and w:
                gaps.append({"style": style, "measure": name, "median": m["median"] - w["median"],
                             "low": m["low"] - w["low"], "high": m["high"] - w["high"]})
    return gaps


def print_check(errors: dict[str, dict[str, list[float]]], standards: dict) -> None:
    print("\n== step zero: body-placed minus hand-labeled, absolute seconds (n / median / p90 / max) ==")
    pooled: dict[str, list[float]] = {}
    for group, per in errors.items():
        for name, errs in per.items():
            pooled.setdefault(name, []).extend(errs)
            s = error_summary(errs)
            print(f"  {group:6s} {name:34s} {s['n']:3d} {s['median']:.3f} {s['p90']:.3f} {s['max']:.3f}")
    print("\n== tours: men minus women, beside the pooled p90 error ==")
    for g in tour_gaps(standards):
        err = error_summary(pooled[g["measure"]])["p90"] if g["measure"] in pooled else float("nan")
        verdict = "beyond error" if abs(g["median"]) > err else "within error"
        print(f"  {g['style']:8s} {g['measure']:34s} median {g['median']:+.3f} low {g['low']:+.3f} high {g['high']:+.3f}  p90 error {err:.3f}  {verdict}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Write pro timing standards from the 2024 US Open 3D serves.")
    parser.add_argument("--data", type=Path, required=True, help="Folder with metadata.parquet (or .csv) and keypoints/.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--check-labels", action="store_true", help="Also report each measure's error against hand labels.")
    args = parser.parse_args()

    rows = read_us_open(args.data)
    standards = build_standards(rows)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(standards, indent=2) + "\n")
    print(f"serves measured: {len(rows)}; left out of both styles: {standards['left_out']}; wrote {args.out}")
    for tour in TOURS:
        for style in (*STYLES, ANY_STYLE):
            g = standards["standards"][tour][style]
            print(f"\n{tour} {style}: {g['serves']} serves, {g['pros']} pros with {MIN_SERVES_PER_PRO}+")
            for name, b in g["measures"].items():
                print(f"  {name:34s} {b['low']:+.3f} to {b['high']:+.3f}  median {b['median']:+.3f}  ({b['pros']} pros)")
    if args.check_labels:
        print_check(label_errors(labeled_serves()), standards)


if __name__ == "__main__":
    main()
