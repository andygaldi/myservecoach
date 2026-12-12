#!/usr/bin/env python3
"""
pro_profile.py — P7i part 2: build a pro's profile from the committed pro-serve fixtures.

A profile holds only numbers and skeleton points: per view and rule id the sample size, median,
spread, match band, close band and an included flag; per phase a median skeleton in torso units.
Footage stays out of git; so do source links.

Usage:
    python backend/tools/pro_profile.py --view behind_server            # writes backend/pros/<pro_id>.json
    python backend/tools/pro_profile.py --view behind_server --report phases/.../step-zero.md
Profiles are always written, one view merged into any existing file; exits 1 after printing STOP when fewer than MIN_SEPARATING
checkpoints separate the pros.
"""

import argparse
import json
import re
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.engine.angles import angle_xy, torso_length
from app.engine.pros import grade, in_band
from app.engine.rules import STANDARD_ONLY
from tools.analyze_angles import nearest_frame, one_frame_error_p90, measure_fixtures, rule_metrics

_BACKEND = Path(__file__).parent.parent
DEFAULT_LABELS = Path(__file__).parent / "pro_phase_labels.json"
DEFAULT_FIXTURES = _BACKEND / "tests" / "fixtures" / "pro_serves"
DEFAULT_DETECTIONS = _BACKEND / "tests" / "fixtures" / "pro_serves_detections"
DEFAULT_OUT = _BACKEND / "pros"

SCHEMA_VERSION = 1
# A rule is marked `included` when at least this many fitted serves of the pro read it; every rule
# any fitted serve reads still carries its numbers. Below it the median and spread are a few
# serves' luck: the 2 ball rules and racket depth fall under it.
MIN_PROFILE_SERVES = 5
# A pair of pros must separate on this many included checkpoints, or the positions do not tell
# them apart and P7i stops before any app screen.
MIN_SEPARATING = 2
PHASES = ["release", "trophy_pose", "racket_drop", "contact"]
_ANGLE_METRICS = {"angle", "angle_from_vertical"}


def pro_id(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def make_bands(fit: list[float], errors: list[float], metric: str) -> dict:
    """Median, spread and the two bands of one rule for one pro. The match band is the median
    plus or minus the larger of the spread and the one-frame error, so it is never narrower than
    what labeling a phase one sampled frame off would move the reading; the close band doubles it.
    Angles clip to 0 to 180."""
    median = statistics.median(fit)
    spread = statistics.stdev(fit) if len(fit) > 1 else 0.0
    error = one_frame_error_p90(errors)
    half = max(spread, error)

    def band(width: float) -> list[float]:
        low, high = median - width, median + width
        if metric in _ANGLE_METRICS:
            low, high = max(low, 0.0), min(high, 180.0)
        return [round(low, 4), round(high, 4)]

    return {
        "n": len(fit), "median": round(median, 4), "spread": round(spread, 4), "error": round(error, 4),
        "match_band": band(half), "close_band": band(2 * half), "included": len(fit) >= MIN_PROFILE_SERVES,
    }


def median_skeleton(frames_by_serve: list[tuple[list, float]]) -> dict | None:
    """Per-joint median over serves of the joint's position at the phase frame, relative to the
    mid-hip and divided by torso length (x scaled by aspect, as angle_xy does), so serves filmed
    at different distances overlay. Takes (frames, phase timestamp) per serve."""
    per_joint: dict[str, list[tuple[float, float]]] = {}
    used = 0
    for frames, target in frames_by_serve:
        frame = nearest_frame(frames, target)
        torso = torso_length(frame)
        hips = [angle_xy(frame, j) for j in ("left_hip", "right_hip")]
        if torso is None or any(h is None for h in hips):
            continue
        used += 1
        hx, hy = (hips[0][0] + hips[1][0]) / 2, (hips[0][1] + hips[1][1]) / 2
        for name in frame.keypoints:
            p = angle_xy(frame, name)
            if p is not None:
                per_joint.setdefault(name, []).append(((p[0] - hx) / torso, (p[1] - hy) / torso))
    if not used:
        return None
    return {
        "n": used,
        "joints": {
            name: [round(statistics.median(x for x, _ in pts), 4), round(statistics.median(y for _, y in pts), 4)]
            for name, pts in sorted(per_joint.items()) if len(pts) >= MIN_PROFILE_SERVES
        },
    }


def pro_metrics(view: str) -> list:
    """The view's rules a pro profile bands: every rule but the Standard-only fundamentals."""
    return [m for m in rule_metrics(view) if m.id not in STANDARD_ONLY]


def build_profiles(
    labels: dict, fixtures_dir: Path, detections_dir: Path | None, view: str = "behind_server"
) -> dict[str, dict]:
    from tools.left_right_check import load_fixture  # local: pulls in the segmentation stack

    metrics = pro_metrics(view)
    results = measure_fixtures(labels, fixtures_dir, detections_dir, metrics, view=view)
    serves = {s["id"]: s for s in labels["serves"]}
    profiles: dict[str, dict] = {}
    for name, per_serve in results.items():
        fit_ids = [sid for sid in per_serve if not serves[sid].get("held_out")]
        held_ids = [sid for sid in per_serve if serves[sid].get("held_out")]
        rules = {}
        for m in metrics:
            fit = [per_serve[s][m.id]["value"] for s in fit_ids if m.id in per_serve[s]]
            # Held-out serves stay out of everything that sets a band, the measuring error included.
            errors = [per_serve[s][m.id]["error"] for s in fit_ids if m.id in per_serve[s]]
            if not fit:
                continue
            rules[m.id] = {"phase": m.phase, "metric": m.metric, **make_bands(fit, errors, m.metric)}
        skeleton = {}
        for phase in PHASES:
            sk = median_skeleton([
                (load_fixture(fixtures_dir / f"{s}.json.gz"), serves[s]["phases"][phase]) for s in fit_ids
            ])
            if sk:
                skeleton[phase] = sk
        first = serves[next(iter(per_serve))]
        profiles[pro_id(name)] = {
            "schema": SCHEMA_VERSION,
            "pro_id": pro_id(name),
            "name": name,
            "source_handedness": first["handedness"],
            "mirrored": first["mirrored"],
            "views": {view: {
                "footage_dates": sorted({serves[s]["date"] for s in per_serve}),
                "serves_fitted": len(fit_ids),
                "serves_held_out": len(held_ids),
                "rules": rules,
                "skeleton": skeleton,
            }},
        }
    return profiles


def held_out_grades(profiles: dict[str, dict], labels: dict, fixtures_dir: Path, detections_dir: Path | None,
                    view: str) -> dict[str, dict[str, dict[str, str]]]:
    """{pro_id: {serve_id: {rule_id: grade}}} for each pro's held-out serves, against their own pro's profile."""
    held = {**labels, "serves": [s for s in labels["serves"] if s.get("held_out")]}
    out: dict[str, dict] = {}
    for name, per_serve in measure_fixtures(held, fixtures_dir, detections_dir, pro_metrics(view), view=view).items():
        profile = profiles[pro_id(name)]
        rules = profile["views"][view]["rules"]
        out[profile["pro_id"]] = {
            sid: {rid: grade(r["value"], rules[rid]) for rid, r in reads.items()
                  if rules.get(rid, {}).get("included")}
            for sid, reads in per_serve.items()
        }
    return out


def separating(a: dict, b: dict) -> dict[str, dict]:
    """Per rule included in both profiles: the gap between medians and two readings of "the pros
    differ beyond their bands". `separates` (the gate): each pro's median falls outside the other's
    match band, so picking the other pro would change the grade of a pro's typical serve.
    `disjoint` (stricter, reported beside it): the two match bands do not overlap at all."""
    out = {}
    for rid, ra in a["rules"].items():
        rb = b["rules"].get(rid)
        if not rb or not ra["included"] or not rb["included"]:
            continue
        gap = abs(ra["median"] - rb["median"])
        disjoint = ra["match_band"][1] < rb["match_band"][0] or rb["match_band"][1] < ra["match_band"][0]
        outside = not in_band(rb["median"], ra) and not in_band(ra["median"], rb)
        out[rid] = {"gap": round(gap, 4), "separates": outside, "disjoint": disjoint}
    return out


def step_zero_report(
    profiles: dict[str, dict], held: dict | None = None, view: str = "behind_server"
) -> tuple[str, bool]:
    """The step-zero text and whether the pros separate on at least MIN_SEPARATING checkpoints."""
    a, b = (profiles[k] for k in sorted(profiles))
    va, vb = a["views"][view], b["views"][view]
    sep = separating(va, vb)
    lines = [f"Step zero, {view}: {a['name']} ({va['serves_fitted']} fitted, {va['serves_held_out']} held out) "
             f"against {b['name']} ({vb['serves_fitted']} fitted, {vb['serves_held_out']} held out)", ""]
    lines.append("| Checkpoint | Phase | " + " | ".join(f"{p['name']} median [match band]" for p in (a, b)) + " | Separates | Bands disjoint |")
    lines.append("|---|---|---|---|---|---|")
    for rid, ra in va["rules"].items():
        rb = vb["rules"].get(rid)
        if rb is None:
            continue
        cells = [
            f"{r['median']:g} {r['match_band']}" if r["included"] else f"not included (n={r['n']})" for r in (ra, rb)
        ]
        yes_no = lambda key: "n/a" if rid not in sep else ("yes" if sep[rid][key] else "no")  # noqa: E731
        lines.append(f"| `{rid}` | {ra['phase']} | {cells[0]} | {cells[1]} | {yes_no('separates')} | {yes_no('disjoint')} |")
    count = sum(1 for v in sep.values() if v["separates"])
    ok = count >= MIN_SEPARATING
    disjoint = sum(1 for v in sep.values() if v["disjoint"])
    lines += ["", f"Checkpoints that separate the pros: {count} of {len(sep)} included "
              f"({disjoint} when the match bands may not overlap at all)."]
    lines.append("CONTINUE: at least %d separate." % MIN_SEPARATING if ok
                 else f"STOP: fewer than {MIN_SEPARATING} checkpoints separate the pros; report before any app screen.")
    if held:
        lines += ["", "Held-out serves graded against their own pro (included rules only):"]
        for pid, serves in held.items():
            tally = {"match": 0, "close": 0, "off": 0}
            for grades in serves.values():
                for g in grades.values():
                    tally[g] += 1
            lines.append(f"- {pid}: {tally['match']} match, {tally['close']} close, {tally['off']} off over {len(serves)} serves")
    return "\n".join(lines), ok


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--view", default="behind_server", choices=["behind_server", "open_side"])
    p.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    p.add_argument("--fixtures", type=Path, default=DEFAULT_FIXTURES)
    p.add_argument("--detections", type=Path, default=DEFAULT_DETECTIONS)
    p.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    p.add_argument("--report", type=Path, default=None, help="Also write the step-zero report here.")
    args = p.parse_args()

    labels = json.loads(args.labels.read_text())
    profiles = build_profiles(labels, args.fixtures, args.detections, args.view)
    if len(profiles) < 2:
        print(f"STOP: need two pros with {args.view} fixtures, found {len(profiles)}")
        return 1
    report, ok = step_zero_report(
        profiles, held_out_grades(profiles, labels, args.fixtures, args.detections, args.view), args.view
    )
    print(report)
    if args.report:
        args.report.write_text(report + "\n")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for pid, profile in profiles.items():
        path = args.out_dir / f"{pid}.json"
        if path.exists():
            # A run for one view must leave the other views' numbers as committed, and the view's
            # own movement curves, which pro_movement.py owns.
            existing = json.loads(path.read_text()).get("views", {})
            for view, built in profile["views"].items():
                if "movement" in existing.get(view, {}):
                    built["movement"] = existing[view]["movement"]
            profile["views"] = {**existing, **profile["views"]}
        path.write_text(json.dumps(profile, indent=1) + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
