#!/usr/bin/env python3
"""
pro_movement.py — P7i part 6a: build each pro's movement profile and run step zero.

Per pro, from the serves not held out, the engine's own event placement (`app.engine.movement`)
cuts each serve into two stretches, start to trophy pose and trophy pose to contact, resamples
every feature to STRETCH_POINTS points, and writes into `backend/pros/<pro_id>.json`, under
`views[<view>]["movement"]`: per stretch and feature a median curve with a spread per point, and
the pro's median moving skeleton in torso lengths; plus the median and spread of the toss release
to trophy pose time. A spread is the larger of the pro's own standard deviation and the measuring
error, what one pose in time (1/15 s, the app's sampling) moves the reading at that point, so a
band is never narrower than the error. Footage never enters the profile, only numbers.

Step zero (the report this prints; stops before 6b when it says STOP):
- each pro's held-out serves, read at the engine's own events, grade match or close against
  their own profile on the graded features;
- at least MIN_SEPARATING graded readings grade off between Alcaraz and Shelton: each pro's median
  curve (and its trophy-pose point, for the features graded there) graded against the other's
  profile, off in both directions.
It also compares the body-placed events with the hand labels and with the current detector's
release, which is what the release-timing gate (MYSE-62) needs to know.

Usage:
    python backend/tools/pro_movement.py --view behind_server [--report out.md]
"""

import argparse
import gzip
import json
import statistics
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.engine import movement as mv
from app.engine.context import ServeContext
from app.engine.phases import detect_phases
from app.models import Detection, Frame, ServePhase
from tools.analyze_angles import one_frame_error_p90
from tools.left_right_check import load_fixture
from tools.pro_profile import DEFAULT_DETECTIONS, DEFAULT_FIXTURES, DEFAULT_LABELS, DEFAULT_OUT, MIN_PROFILE_SERVES, pro_id

# Graded features that must grade off between the two pros, or the movement does not tell them
# apart and the builder stops before the replay.
MIN_SEPARATING = 2
# The labels' precision and the fixtures' sampling interval.
ONE_FRAME = 1 / 30 + 1e-6


def _round(values: np.ndarray, digits: int = 4) -> list[float | None]:
    return [None if np.isnan(v) else round(float(v), digits) for v in values]


def _per_point(stack: np.ndarray, error: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Median and spread per point of serves by points; a point fewer than MIN_PROFILE_SERVES
    serves read is NaN. The spread is the standard deviation floored at the measuring error."""
    n = len(stack)
    median, spread = np.full(mv.STRETCH_POINTS, np.nan), np.full(mv.STRETCH_POINTS, np.nan)
    for i in range(mv.STRETCH_POINTS):
        column = stack[:, i][~np.isnan(stack[:, i])]
        if len(column) < min(MIN_PROFILE_SERVES, n):
            continue
        errors = error[:, i][~np.isnan(error[:, i])]
        median[i] = np.median(column)
        spread[i] = max(float(np.std(column, ddof=1)), one_frame_error_p90(list(errors)) if len(errors) else 0.0)
    return median, spread


# Racket drop is read from the forearm's furthest swing from vertical, which comes 0.25 to 0.30 s
# before the hand label on 9 of Shelton's 11 serves (P7i validation.md, "Part 6a"; Alcaraz is within
# 0.04 s). The replay's timeline must not tick it for him, so his profile carries no racket drop.
UNTRUSTED_EVENTS: dict[str, tuple[str, ...]] = {"ben_shelton": ("racket_drop",)}


def event_offsets(placed: list[tuple[list[Frame], mv.Events, dict]], omit: tuple[str, ...] = ()) -> dict[str, float]:
    """Median seconds of each event from the toss release, over the serves that placed both, for the
    replay's pro timeline. An event fewer than MIN_PROFILE_SERVES serves placed is left out."""
    offsets: dict[str, float] = {}
    for name in mv.EVENTS:
        if name in omit:
            continue
        values = [e.get(name) - e.release for _, e, _ in placed if e.release is not None and e.get(name) is not None]
        if len(values) >= MIN_PROFILE_SERVES:
            offsets[name] = round(statistics.median(values), 4)
    return offsets


def build_movement(
    serves: list[list[Frame]], stretches_of_pro: tuple[str, ...] = mv.COURT_STRETCHES, min_serves: int = MIN_PROFILE_SERVES,
    omit_events: tuple[str, ...] = (),
) -> dict:
    """The movement profile of a pro from serve segments (frames, one list per serve), over the
    stretches `stretches_of_pro` names, each read from at least `min_serves` serves. `omit_events`
    leaves events out of the profile's replay offsets."""
    stretches: dict[str, dict] = {}
    releases_to_trophy: list[float] = []
    placed = [(frames, events, mv.stretch_curves(frames, events)) for frames, events in
              ((frames, mv.place_events(frames)) for frames in serves)]
    for _, events, _ in placed:
        if events.release is not None and events.trophy_pose is not None:
            releases_to_trophy.append(events.trophy_pose - events.release)
    for stretch in stretches_of_pro:
        covered = [(f, e, c) for f, e, c in placed if stretch in c]
        if len(covered) < min_serves:
            continue
        features: dict[str, dict] = {}
        for feature in mv.FEATURES:
            if stretch not in feature.stretches:
                continue
            curves = np.array([c[stretch][feature.name] for _, _, c in covered])
            errors = np.array([mv.pose_shift_error(f, e, stretch, feature) for f, e, _ in covered])
            median, spread = _per_point(curves, errors)
            if np.isnan(median).all():
                continue
            features[feature.name] = {"median": _round(median), "spread": _round(spread)}
        skeletons = [mv.skeleton_curves(f, e)[stretch] for f, e, _ in covered]
        skeleton = {}
        for joint in mv.SKELETON_JOINTS:
            stack = np.array([s[joint] for s in skeletons if joint in s])
            with np.errstate(all="ignore"):
                counts = (~np.isnan(stack)).sum(axis=0)
                med = np.where(counts >= MIN_PROFILE_SERVES, np.nanmedian(np.where(np.isnan(stack), np.nan, stack), axis=0), np.nan)
            skeleton[joint] = [_round(p) for p in med]
        stretches[stretch] = {"serves": len(covered), "features": features, "skeleton": skeleton}
    timing = {}
    if len(releases_to_trophy) >= min_serves:
        timing[mv.TIMING_FEATURE] = {
            "n": len(releases_to_trophy),
            "median": round(statistics.median(releases_to_trophy), 4),
            "spread": round(max(statistics.stdev(releases_to_trophy), mv.POSE_SECONDS), 4),
        }
    return {
        "points": mv.STRETCH_POINTS, "pose_seconds": round(mv.POSE_SECONDS, 4), "stretches": stretches,
        "timing": timing, "events": event_offsets(placed, omit_events),
    }


def pro_serves(labels: dict, view: str, fixtures_dir: Path) -> dict[str, dict[str, list]]:
    """{pro name: {"fit": [(id, frames)], "held": [(id, frames)]}} for `view`."""
    out: dict[str, dict[str, list]] = {}
    for s in labels["serves"]:
        path = fixtures_dir / f"{s['id']}.json.gz"
        if s["view"] != view or not path.exists():
            continue
        out.setdefault(s["pro"], {"fit": [], "held": []})["held" if s.get("held_out") else "fit"].append(
            (s["id"], load_fixture(path)))
    return out


def build_profiles(labels: dict, view: str, fixtures_dir: Path) -> tuple[dict[str, dict], dict[str, dict[str, list]]]:
    serves = pro_serves(labels, view, fixtures_dir)
    return {
        pro_id(name): build_movement([f for _, f in groups["fit"]], omit_events=UNTRUSTED_EVENTS.get(pro_id(name), ()))
        for name, groups in serves.items()
    }, serves


# ---------------------------------------------------------------------------
# Step zero
# ---------------------------------------------------------------------------

def graded_readings(frames: list[Frame], movement: dict) -> dict[tuple[str, str], str]:
    """{(stretch, feature): grade} of one serve against a profile's movement, graded readings only;
    a trophy-pose reading is keyed `<feature> at trophy pose`."""
    out = {}
    for stretch in mv.compare_movement(frames, movement)["stretches"]:
        for f in stretch["features"]:
            if f["graded"]:
                out[(stretch["stretch"], _reading_name(f["feature"], f["point"]))] = f["grade"]
    return out


def _reading_name(feature: str, point: str | None) -> str:
    return feature if point is None else f"{feature} at trophy pose"


def median_curves_vs(movement_a: dict, movement_b: dict) -> dict[tuple[str, str], str]:
    """Each graded feature's median curve, and trophy-pose point where graded there, in `a` graded against `b`'s profile."""
    out = {}
    for stretch, pa in movement_a["stretches"].items():
        pb = movement_b["stretches"].get(stretch)
        for name, entry in pa["features"].items():
            feature = next(f for f in mv.FEATURES if f.name == name)
            if pb is None or name not in pb["features"]:
                continue
            curve = np.array([np.nan if v is None else v for v in entry["median"]])
            if feature.curve_graded(stretch):
                result = mv.compare_curve(curve, pb["features"][name])
                if result:
                    out[(stretch, name)] = result["grade"]
            if feature.trophy_graded and stretch in mv.TROPHY_END_STRETCHES:
                result = mv.compare_trophy_pose(curve, pb["features"][name])
                if result:
                    out[(stretch, _reading_name(name, mv.TROPHY_POINT))] = result["grade"]
    ta, tb = movement_a["timing"].get(mv.TIMING_FEATURE), movement_b["timing"].get(mv.TIMING_FEATURE)
    if ta and tb and (stretch := mv.timing_stretch(movement_a)):
        out[(stretch, mv.TIMING_FEATURE)] = mv.compare_timing(ta["median"], tb)["grade"]
    return out


def cross_grades(profiles: dict[str, dict]) -> dict[tuple[str, str], tuple[str, str]]:
    """{(stretch, feature): (first pro's median against the second's profile, and the reverse)}
    over the graded features, the pros taken in id order."""
    a, b = (profiles[k] for k in sorted(profiles)[:2])
    ab, ba = median_curves_vs(a, b), median_curves_vs(b, a)
    return {k: (ab[k], ba[k]) for k in ab if k in ba}


def separation(profiles: dict[str, dict]) -> tuple[dict, dict]:
    """The features that separate the pros, on two readings: `both`, each pro's median grades off
    against the other's profile (the gate, as part 2's checkpoint gate reads it: picking the
    other pro would change the grade of a typical serve of either), and `either`, at least one
    does (looser: the spreads differ, so the same gap can grade off one way and close the other)."""
    grades = cross_grades(profiles)
    return ({k: g for k, g in grades.items() if g == ("off", "off")},
            {k: g for k, g in grades.items() if "off" in g})


def event_errors(labels: dict, view: str, fixtures_dir: Path, detections_dir: Path) -> dict[str, list[float | None]]:
    """Per event, body-placed time minus hand label for every labeled serve, and for release also
    the app's current detector with the ball boxes (the court path)."""
    out: dict[str, list[float | None]] = {e: [] for e in ("release", "trophy_pose", "racket_drop", "contact", "detector release")}
    for s in labels["serves"]:
        if s["view"] != view:
            continue
        frames = load_fixture(fixtures_dir / f"{s['id']}.json.gz")
        placed = mv.place_events(frames)
        for e in ("release", "trophy_pose", "racket_drop", "contact"):
            v = placed.get(e)
            out[e].append(None if v is None else v - s["phases"][e])
        with gzip.open(detections_dir / f"{s['id']}.json.gz", "rt") as f:
            detections = [[Detection.model_validate(d) for d in frame] for frame in json.load(f)]
        rel = detect_phases(frames, detections, ServeContext(view=view))[ServePhase.release]
        out["detector release"].append(None if rel is None else rel.timestamp - s["phases"]["release"])
    return out


def _tally(values: list[str]) -> str:
    return ", ".join(f"{values.count(g)} {g}" for g in ("match", "close", "off"))


def report(profiles: dict[str, dict], serves: dict, labels: dict, view: str, fixtures_dir: Path, detections_dir: Path) -> tuple[str, bool]:
    lines = [f"Step zero, movement, {view}", ""]
    own_ok = True
    for name, groups in sorted(serves.items()):
        pid = pro_id(name)
        other = next(p for p in profiles if p != pid)
        lines.append(f"{name}: {len(groups['fit'])} fitted, {len(groups['held'])} held out. Held-out serves, graded features:")
        for target, label in ((pid, "own profile"), (other, "other pro's profile")):
            readings = [graded_readings(frames, profiles[target]) for _, frames in groups["held"]]
            tally = [g for r in readings for g in r.values()]
            lines.append(f"- against {label}: {_tally(tally)} of {len(tally)} readings")
            if target == pid:
                own_ok = own_ok and bool(tally) and "off" not in tally
                for (sid, _), r in zip(groups["held"], readings):
                    off = [f"{f} ({s})" for (s, f), g in r.items() if g == "off"]
                    lines.append(f"  - {sid}: {_tally(list(r.values()))}" + (f"; off: {', '.join(off)}" if off else ""))
    both, either = separation(profiles)
    first, second = sorted(profiles)[:2]
    lines += ["", f"Graded features, each pro's median curve graded against the other's profile ({first} against {second}, then the reverse):"]
    lines += [f"- {stretch}: {feature}: {g[0]}, {g[1]}" for (stretch, feature), g in sorted(cross_grades(profiles).items())]
    separate_ok = len(both) >= MIN_SEPARATING
    lines += ["", f"Held-out serves of each pro grade match or close on every graded feature against their own profile: {'yes' if own_ok else 'NO'}.",
              f"Features off in both directions (the gate): {len(both)} (need {MIN_SEPARATING}): "
              + (", ".join(f"{f} ({s})" for s, f in sorted(both)) or "none") + ".",
              f"Features off in either direction (the looser reading): {len(either)}: "
              + (", ".join(f"{f} ({s})" for s, f in sorted(either)) or "none") + "."]
    ok = own_ok and separate_ok
    lines.append("CONTINUE to 6b." if ok else "STOP: report before 6b.")

    errs = event_errors(labels, view, fixtures_dir, detections_dir)
    lines += ["", "Events against hand labels, all labeled serves (absolute seconds):", "",
              "| Event | placed | median | p90 | max | within one frame (1/30 s) |", "|---|---|---|---|---|---|"]
    for event, values in errs.items():
        a = np.abs([v for v in values if v is not None])
        lines.append(f"| {event} | {len(a)} of {len(values)} | {np.median(a):.3f} | {np.percentile(a, 90):.3f} | {a.max():.3f} | {int((a <= ONE_FRAME).sum())} of {len(a)} |")
    return "\n".join(lines), ok


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--view", default="behind_server", choices=["behind_server"])
    p.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    p.add_argument("--fixtures", type=Path, default=DEFAULT_FIXTURES)
    p.add_argument("--detections", type=Path, default=DEFAULT_DETECTIONS)
    p.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    p.add_argument("--report", type=Path, default=None, help="Also write the step-zero report here.")
    args = p.parse_args()

    labels = json.loads(args.labels.read_text())
    profiles, serves = build_profiles(labels, args.view, args.fixtures)
    if len(profiles) < 2:
        print(f"STOP: need two pros with {args.view} fixtures, found {len(profiles)}")
        return 1
    text, ok = report(profiles, serves, labels, args.view, args.fixtures, args.detections)
    print(text)
    if args.report:
        args.report.write_text(text + "\n")
    for pid, movement in profiles.items():
        path = args.out_dir / f"{pid}.json"
        profile = json.loads(path.read_text())
        profile["views"][args.view]["movement"] = movement
        path.write_text(json.dumps(profile, indent=1) + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
