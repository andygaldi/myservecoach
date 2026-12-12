#!/usr/bin/env python3
"""
serve_fundamentals.py — P7m: step zero for the two serve-fundamental Standard checks.

Both checks read the hitting wrist's height above the nose in torso lengths (`y_diff_torso`) from
behind the server: `behind_server_trophy_hitting_hand_low` at trophy pose and
`behind_server_contact_full_reach` at contact. This tool reads them with the app's own phases
(`detect_phases`) on the 20 labeled court-level pro serves and the player's 18 labeled serves,
derives the two bands P7m's plan sets, reads the share of 2024 US Open pros each check passes,
and checks how far a phone 3 to 8 m behind and 0.8 to 1.5 m high moves each reading.

Bands (the numbers rules.json holds; `--write` records them in pros/standards/fundamentals.json,
and `test_serve_fundamentals.py` ties rules.json to that file):
- hand low at trophy pose, `lte`: the 90th percentile of the US Open pros' median readings (pros
  with at least `MIN_US_OPEN_SERVES` serves), widened above by the margin.
- full reach at contact, `gte`: the lowest of the court-level pro serves, widened below by the margin.
  The US Open data cannot set this band: its lifter puts a contact hand about 0.45 torso lengths
  lower than the court clips show for the same pro.
- hand low's margin is P7h's measuring error (the 90th percentile of the pro serves' one-frame
  error). Full reach's margin is the shift a phone's position causes (`phone_shift`): the hand
  moves 0.2 to 0.6 torso lengths between sampled frames at contact, so P7h's error would put the
  floor below every serve of the player's; the 20 pro readings already hold the engine's own
  contact misplacement, so only the phone's shift widens it.
- the phone-position check is a separate gate the tool reports for both checks: the worst corner's
  95th-percentile shift against the margin, and the share of readings that move past it. For hand
  low it sets no band, and a shift above the margin is reported OVER. Reach's margin is the shift
  itself, so its gate is at the margin by construction.

Usage:
    python backend/tools/serve_fundamentals.py --data backend/tools/calibration_data/us_open_2024
"""

import argparse
import gzip
import json
import math
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

# Allow running from the repo root or from inside backend/.
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.engine.context import ServeContext
from app.engine.phases import detect_phases, segment_serves, slice_detections_by_segments
from app.engine.rules import RULES_BY_ID, compute_metric_value
from app.models import Detection, Frame, Keypoint, ServePhase
from tools.analyze_angles import one_frame_error_p90
from tools.left_right_check import load_fixture
from tools.us_open_serves import FRAME_JOINTS, J, _midpoint, quantiles, read_dataset, to_frames

TOOLS = Path(__file__).parent
TESTS = Path(__file__).parent.parent / "tests" / "fixtures"
PRO_LABELS = TOOLS / "pro_phase_labels.json"
PLAYER_LABELS = TOOLS / "behind_server_phase_labels.json"
STANDARDS = TOOLS.parent / "pros" / "standards"
FUNDAMENTALS = STANDARDS / "fundamentals.json"

HAND_LOW = "behind_server_trophy_hitting_hand_low"
FULL_REACH = "behind_server_contact_full_reach"
CHECK_IDS = (HAND_LOW, FULL_REACH)
# A pro's median counts toward a US Open band only with this many serves behind it.
MIN_US_OPEN_SERVES = 10
VIEW = "behind_server"
CONTEXT = ServeContext(view=VIEW)

# The dataset's skeletons have no unit; a standing server is about 1.3 tall (us_open_serves.py).
# A 1.85 m server makes one skeleton unit 1.42 m, which sets how far a phone stands from the body.
METERS_PER_UNIT = 1.85 / 1.3
# Where the phone looks, in metres above the ground at the server's position: the middle of the body.
AIM_HEIGHT_M = 1.0
PHONE_DISTANCES_M = (3.0, 5.0, 8.0)
PHONE_HEIGHTS_M = (0.8, 1.1, 1.5)


@dataclass(frozen=True)
class Reading:
    """One serve's reading of a check at the frame `detect_phases` picks: the value and the largest
    change from reading one sampled frame earlier or later (P7h's measuring error)."""

    serve: str
    value: float
    error: float
    labeled_value: float | None = None


def _load_detections(path: Path) -> list[list[Detection]]:
    with gzip.open(path, "rt") as f:
        return [[Detection.model_validate(d) for d in frame] for frame in json.load(f)]


def _nearest(frames: list[Frame], ts: float) -> int:
    return min(range(len(frames)), key=lambda i: abs(frames[i].timestamp - ts))


def read_check(frames: list[Frame], index: int, rule_id: str) -> tuple[float, float] | None:
    """The check's reading at `frames[index]` and its one-frame error, or None when unreadable."""
    rule = RULES_BY_ID[rule_id]
    value = compute_metric_value(frames[index], rule.metric, rule.joints)
    if value is None:
        return None
    near = [compute_metric_value(frames[j], rule.metric, rule.joints) for j in (index - 1, index + 1) if 0 <= j < len(frames)]
    return value, max((abs(v - value) for v in near if v is not None), default=0.0)


def read_serve(
    frames: list[Frame], detections: list[list[Detection]], serve_id: str, labeled: dict[str, float] | None,
) -> dict[str, Reading]:
    """Both checks on one serve's frames at the app's own phases (and the hand-labeled ones, when given)."""
    picked = detect_phases(frames, detections, CONTEXT)
    out: dict[str, Reading] = {}
    for rule_id in CHECK_IDS:
        phase = RULES_BY_ID[rule_id].phase
        if picked[phase] is None:
            continue
        read = read_check(frames, frames.index(picked[phase]), rule_id)
        if read is None:
            continue
        mark = None
        if labeled is not None:
            by_label = read_check(frames, _nearest(frames, labeled[phase.value]), rule_id)
            mark = by_label[0] if by_label else None
        out[rule_id] = Reading(serve_id, read[0], read[1], mark)
    return out


def read_pro_serves(labels: dict | None = None, fixtures: Path = TESTS / "pro_serves",
                    detections: Path = TESTS / "pro_serves_detections") -> dict[str, dict[str, Reading]]:
    """`{serve id: {check id: Reading}}` for every labeled court-level behind-the-server pro serve."""
    labels = labels or json.loads(PRO_LABELS.read_text())
    return {
        s["id"]: read_serve(load_fixture(fixtures / f"{s['id']}.json.gz"), _load_detections(detections / f"{s['id']}.json.gz"), s["id"], s["phases"])
        for s in labels["serves"] if s["view"] == VIEW
    }


def read_player_serves(labels: dict | None = None, fixtures: Path = TESTS / "behind_server",
                       detections: Path = TESTS / "behind_server_detections") -> dict[str, dict[str, Reading]]:
    """The same for the player's 18 labeled serves, found in each clip as the app finds them."""
    labels = labels or json.loads(PLAYER_LABELS.read_text())
    out: dict[str, dict[str, Reading]] = {}
    for stem, serves in labels["videos"].items():
        frames = load_fixture(fixtures / f"{stem}.json.gz")
        segments = segment_serves(frames, context=CONTEXT)
        per_segment = slice_detections_by_segments(_load_detections(detections / f"{stem}.json.gz"), segments)
        for serve, segment, dets in zip(serves, segments, per_segment):
            sid = f"{stem}#{serve['serve_index']}"
            out[sid] = read_serve(segment, dets, sid, serve["phases"])
    return out


def one_frame_margin(readings: dict[str, dict[str, Reading]], rule_id: str) -> float:
    """P7h's measuring error for a check: the 90th percentile of the pro serves' one-frame error."""
    return one_frame_error_p90([r[rule_id].error for r in readings.values() if rule_id in r])


def phone_shift(shifts: list[list[float]]) -> float:
    """The shift a phone's position causes: the 95th percentile, over serves, of the reading's change
    at the grid corner where that is largest. `shifts` holds one list of per-serve shifts per corner."""
    return max(quantiles(corner, (0.95,))[0] for corner in shifts)


def margins(pros: dict[str, dict[str, Reading]], phone: dict[str, float]) -> dict[str, float]:
    """Each check's widening: P7h's one-frame error for hand low, the phone shift for full reach."""
    return {
        HAND_LOW: one_frame_margin(pros, HAND_LOW),
        FULL_REACH: phone[FULL_REACH],
    }


# The 6-digit rounding keeps a bound that is exact on paper (0.9645 - 0.1145 = 0.85) from landing a
# hair under it in floating point and rounding outward a whole step.
def floor2(x: float) -> float:
    return math.floor(round(x * 100, 6)) / 100


def ceil2(x: float) -> float:
    return math.ceil(round(x * 100, 6)) / 100


def hand_low_band(p90_of_pro_medians: float, margin: float) -> float:
    """The `lte` bound of check 1: the 90th percentile of the US Open pros' medians plus the margin."""
    return ceil2(p90_of_pro_medians + margin)


def full_reach_band(lowest_pro_reading: float, margin: float) -> float:
    """The `gte` bound of check 2: the lowest court-level pro serve less the margin."""
    return floor2(lowest_pro_reading - margin)


def passes(rule_id: str, value: float) -> bool:
    rule = RULES_BY_ID[rule_id]
    return value <= rule.threshold if rule.comparison == "lte" else value >= rule.threshold


def us_open_pro_medians(readings, rule_id: str, min_serves: int) -> dict[str, float]:
    """Each US Open pro's median reading of a check, for pros with at least `min_serves` serves."""
    by_pro: dict[str, list[float]] = {}
    for r in readings:
        if rule_id in r.readings[VIEW]:
            by_pro.setdefault(r.pro, []).append(r.readings[VIEW][rule_id]["value"])
    return {p: statistics.median(v) for p, v in by_pro.items() if len(v) >= min_serves}


def pinhole_frame(pose: np.ndarray, distance_m: float, height_m: float) -> Frame:
    """The skeleton (court axes: x to the server's right, y toward the net, z up) as a phone sees
    it standing `distance_m` behind the server and `height_m` above the ground, aimed at the body's
    middle. Image units are those of a focal length of 1; torso-length readings do not depend on it."""
    cam = np.array([0.0, -distance_m, height_m])
    forward = np.array([0.0, distance_m, AIM_HEIGHT_M - height_m])
    forward /= np.linalg.norm(forward)
    right = np.array([1.0, 0.0, 0.0])
    up = np.cross(right, forward)
    points = {}
    for name in FRAME_JOINTS:
        p = pose[J[name]] * METERS_PER_UNIT - cam
        depth = float(p @ forward)
        points[name] = Keypoint(x=0.5 + float(p @ right) / depth, y=0.5 + float(p @ up) / depth, confidence=1.0)
    points["neck"] = _midpoint(points["left_shoulder"], points["right_shoulder"])
    points["pelvis"] = _midpoint(points["left_hip"], points["right_hip"])
    return Frame(timestamp=0.0, keypoints=points, aspect_ratio=1.0)


def perspective_shifts(data: Path, readings, rule_ids=CHECK_IDS) -> dict[str, list[list[float]]]:
    """How far each check's reading moves when the dataset's skeleton is seen by a phone on the
    distance and height grid instead of by the level orthographic camera the bands were read from:
    `{check id: [per-serve |perspective - orthographic| for each grid corner]}` over every read serve."""
    from tools.us_open_serves import load_court_serve

    corners = [(d, h) for d in PHONE_DISTANCES_M for h in PHONE_HEIGHTS_M]
    shifts: dict[str, list[list[float]]] = {rid: [[] for _ in corners] for rid in rule_ids}
    for r in readings:
        k = load_court_serve(data / "keypoints" / r.id, r.pro, r.pitch)
        for rid in rule_ids:
            rule, i = RULES_BY_ID[rid], r.phases[RULES_BY_ID[rid].phase.value]
            if i is None or rid not in r.readings[VIEW]:
                continue
            base = r.readings[VIEW][rid]["value"]
            for c, (d, h) in enumerate(corners):
                v = compute_metric_value(pinhole_frame(k[i], d, h), rule.metric, rule.joints)
                if v is not None:
                    shifts[rid][c].append(abs(v - base))
    return shifts


def counts(readings: dict[str, dict[str, Reading]], rule_id: str, labeled: bool = False) -> tuple[int, int]:
    """How many serves pass a check, of how many read, at the app's phases or the hand-labeled ones."""
    values = [(r[rule_id].labeled_value if labeled else r[rule_id].value) for r in readings.values() if rule_id in r]
    values = [v for v in values if v is not None]
    return sum(passes(rule_id, v) for v in values), len(values)


def build(data: Path) -> dict:
    """Everything step zero reads, as the dict `--write` records and `report` prints."""
    pros, player = read_pro_serves(), read_player_serves()
    readings, skipped, _ = read_dataset(data, 3.0, None)
    medians = us_open_pro_medians(readings, HAND_LOW, MIN_US_OPEN_SERVES)
    p10, p50, p90 = quantiles(list(medians.values()))
    shifts = perspective_shifts(data, readings)
    phone = {rid: phone_shift(shifts[rid]) for rid in CHECK_IDS}
    margin = margins(pros, phone)
    share_over = {
        rid: sum(v > margin[rid] for c in shifts[rid] for v in c) / sum(len(c) for c in shifts[rid]) for rid in CHECK_IDS
    }
    lowest = min(r[FULL_REACH].value for r in pros.values())
    return {
        "pros": pros, "player": player, "us_open_serves": len(readings), "us_open_pros": len(medians),
        "medians": medians, "p10": p10, "p50": p50, "p90": p90, "shifts": shifts, "phone": phone,
        "margin": margin, "share_over": share_over, "lowest_pro_reach": lowest,
        "bands": {HAND_LOW: hand_low_band(p90, margin[HAND_LOW]), FULL_REACH: full_reach_band(lowest, margin[FULL_REACH])},
        "one_frame": {rid: one_frame_margin(pros, rid) for rid in CHECK_IDS},
    }


def report(b: dict) -> str:
    pros, player = b["pros"], b["player"]
    out = ["P7m step zero: hitting wrist height above the nose, in torso lengths, from behind", ""]
    out.append("Readings at the app's own phases:")
    for rid in CHECK_IDS:
        for name, group in (("pro", pros), ("player", player)):
            vals = [r[rid].value for r in group.values() if rid in r]
            out.append(f"  {rid} {name}: n={len(vals)} min {min(vals):.2f} median {statistics.median(vals):.2f} max {max(vals):.2f}")
        out.append(f"  {rid} P7h one-frame error, p90 of the pro serves: {b['one_frame'][rid]:.2f}")
    out += ["", f"US Open: {b['us_open_serves']} serves read, {b['us_open_pros']} pros with {MIN_US_OPEN_SERVES}+ serves",
            f"  hand low at trophy pose, pro medians p10 {b['p10']:.2f} median {b['p50']:.2f} p90 {b['p90']:.2f}",
            f"  lowest court-level pro reach at contact: {b['lowest_pro_reach']:.2f}"]
    out += ["", "Phone position: 3 to 8 m behind, 0.8 to 1.5 m high (reading moves, torso lengths, by grid corner: p95)"]
    for rid in CHECK_IDS:
        if rid == FULL_REACH:
            verdict = "its margin by construction, and equals"
        else:
            verdict = "under the margin" if b["phone"][rid] <= b["margin"][rid] else "OVER the margin"
        out.append(f"  {rid}: worst corner p95 {b['phone'][rid]:.3f} is {verdict} {b['margin'][rid]:.3f}; largest single move {max(max(c) for c in b['shifts'][rid]):.3f}; "
                   f"median move {statistics.median(v for c in b['shifts'][rid] for v in c):.3f}")
    out += ["", "Margins and bands:"]
    for rid in CHECK_IDS:
        out.append(f"  {rid}: margin {b['margin'][rid]:.3f} -> {'lte' if rid == HAND_LOW else 'gte'} {b['bands'][rid]:g} (rules.json holds "
                   f"{RULES_BY_ID[rid].threshold:g}); {100 * b['share_over'][rid]:.1f}% of phone-position readings move more than the margin")
    out.append(f"  not used: P7h's one-frame error as the contact margin would give gte "
               f"{full_reach_band(b['lowest_pro_reach'], b['one_frame'][FULL_REACH]):g}")
    out += ["", "Pass counts with the thresholds in rules.json:"]
    for rid in CHECK_IDS:
        rule = RULES_BY_ID[rid]
        for name, group in (("20 labeled pro serves", pros), ("player's 18 labeled serves", player)):
            a, n = counts(group, rid)
            c, _ = counts(group, rid, labeled=True)
            out.append(f"  {rid} ({rule.comparison} {rule.threshold:g}) {name}: {a} of {n} pass at the app's phases, {c} of {n} at the hand-labeled frames")
    shares = sum(passes(HAND_LOW, v) for v in b["medians"].values())
    out.append(f"  {HAND_LOW} US Open pros (median reading): {shares} of {b['us_open_pros']} pass")
    return "\n".join(out)


def record(b: dict) -> dict:
    """The numbers rules.json's two thresholds come from, as pros/standards/fundamentals.json keeps them."""
    return {
        "version": 1,
        "credit": json.loads((STANDARDS / "timing.json").read_text())["credit"],
        "unit": "torso lengths (hitting wrist above the nose)",
        "us_open_pro_medians_at_trophy_pose": {
            "pros": b["us_open_pros"], "serves": b["us_open_serves"], "min_serves_per_pro": MIN_US_OPEN_SERVES,
            "p10": round(b["p10"], 4), "median": round(b["p50"], 4), "p90": round(b["p90"], 4),
        },
        "lowest_court_pro_reading_at_contact": round(b["lowest_pro_reach"], 4),
        "phone_shift_p95": {rid: round(v, 4) for rid, v in b["phone"].items()},
        "one_frame_error_p90": {rid: round(v, 4) for rid, v in b["one_frame"].items()},
        "margin": {rid: round(v, 4) for rid, v in b["margin"].items()},
        "bands": b["bands"],
    }


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", type=Path, required=True, help="Folder with the US Open dataset's metadata and keypoints/.")
    p.add_argument("--write", action="store_true", help="Record the bands in pros/standards/fundamentals.json.")
    args = p.parse_args()
    b = build(args.data)
    print(report(b))
    if args.write:
        FUNDAMENTALS.write_text(json.dumps(record(b), indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
