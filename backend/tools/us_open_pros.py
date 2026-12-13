#!/usr/bin/env python3
"""
us_open_pros.py — P7i part 7: profiles for the 2024 US Open pros, from the toss release on.

Reads the dataset through us_open_serves.py (files git-ignored; Wang et al., University of
Virginia, CC BY 4.0) on the same levelled behind-the-server projection MYSE-74 measured, and writes
`backend/pros/<pro_id>.json` for every pro with MIN_PRO_SERVES or more grade-3 serves that read
cleanly (not mislabeled, no folded knee, keypoint file present). Left-handers are mirrored first,
as P7h mirrored Shelton, so every profile reads right-handed.

What a profile holds, and what it leaves out:
- Positions: only the AGREED_RULES, the 5 of 7 behind-server checkpoints whose US Open readings
  agreed with Alcaraz's court-level clips in MYSE-74 (trophy elbow-to-torso and contact hip angle
  did not). Bands are `pro_profile.make_bands`, as for the court-level pros, with the one-frame
  error read at the dataset's 60 poses a second (1/30 s, P7h's measuring error).
- Movement: the engine's own events and features (`app.engine.movement`), over the stretches
  `RELEASE_STRETCHES`: release to trophy pose and trophy pose to contact. There is no start
  stretch: US Open clips cover the 0.4 s before the toss in a small share of serves, so only
  comparisons that begin at the release or later are offered.
- Credit: the profile carries the dataset's authors and licence.

A serve in every fifth place (by file name, after the unreadable ones are dropped) is held out: it
shapes no number in a profile and is graded against it in the report. A pro that already has a
court-level profile (Alcaraz) is left as it is: court footage reaches before the toss, which the
dataset's does not, and part 2's numbers stay as they were. The report reads Alcaraz's dataset
profile against his court-level one, so the movement features get the same check the checkpoints
got in MYSE-74.

Usage:
    python backend/tools/us_open_pros.py --data backend/tools/calibration_data/us_open_2024 [--report out.md]
"""

import argparse
import json
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.engine import movement as mv
from app.engine.pros import grade
from app.models import Frame
from tools import us_open_serves as uo
from tools.pro_movement import build_movement, graded_readings, median_curves_vs
from tools.pro_profile import DEFAULT_OUT, PHASES, SCHEMA_VERSION, make_bands, median_skeleton, pro_id
from tools.pro_timing_standards import CREDIT

# The checkpoints that agreed with Alcaraz's court-level clips in MYSE-74: image-read dataset
# medians within the court fixtures' one-frame error. Left out: trophy_hitting_elbow_torso (the
# dataset reads it 11.5 degrees lower) and contact_left_hip_angle (15.1 degrees higher).
AGREED_RULES = (
    "behind_server_release_toss_arm_straight",
    "behind_server_release_toss_hand_eye_height",
    "behind_server_trophy_toss_arm_straight",
    "behind_server_trophy_toss_arm_vertical",
    "behind_server_contact_shoulder_angle",
)
VIEW = "behind_server"
SOURCE = "us_open_2024"
# A pro needs this many serves that read cleanly before a profile is built: the held-out fifth
# leaves at least 24 serves to set a band.
MIN_PRO_SERVES = 30
HELD_OUT_EVERY = 5
# A stretch needs this many fitted serves covering it; fewer leave it out of the profile.
MIN_STRETCH_SERVES = 20
# The dataset's own spelling where it is plainly off.
NAME_FIXES = {"Botic van De Zandschulp": "Botic van de Zandschulp"}


@dataclass
class Serve:
    id: str
    frames: list[Frame]
    phase_times: dict[str, float | None]  # serve_events' phases, in clip seconds
    rules: dict[str, dict[str, float]]  # rule id -> value and one-frame error


def read_serve(path: Path, row: dict, pitch_deg: float) -> Serve | str:
    """One serve's frames, phase times and AGREED_RULES readings; or why it is left out."""
    k = uo.load_court_serve(path, row["server"], pitch_deg)
    if not uo.reads_right_handed(k):
        return "arm labels swapped"
    phases = uo.serve_events(k)
    if not uo.plausible(k, phases):
        return "knee folded past 60 degrees"
    frames = uo.to_frames(k, VIEW)
    metrics = [m for m in uo.body_rules(VIEW) if m.id in AGREED_RULES]
    return Serve(
        id=row["filename"],
        frames=frames,
        phase_times={p: None if i is None else frames[i].timestamp for p, i in phases.items()},
        rules=uo.read_rules_2d(frames, phases, metrics),
    )


def build_profile(name: str, serves: list[Serve]) -> tuple[dict, list[Serve]]:
    """The profile of one pro from `serves` (sorted by id) and the held-out serves. Every fifth
    serve is held out and shapes no number."""
    fit = [s for i, s in enumerate(serves) if i % HELD_OUT_EVERY != HELD_OUT_EVERY - 1]
    held = [s for i, s in enumerate(serves) if i % HELD_OUT_EVERY == HELD_OUT_EVERY - 1]
    metrics = [m for m in uo.body_rules(VIEW) if m.id in AGREED_RULES]
    rules = {}
    for m in metrics:
        reads = [s.rules[m.id] for s in fit if m.id in s.rules]
        if reads:
            rules[m.id] = {"phase": m.phase, "metric": m.metric,
                           **make_bands([r["value"] for r in reads], [r["error"] for r in reads], m.metric)}
    skeleton = {}
    for phase in PHASES:
        sk = median_skeleton([(s.frames, t) for s in fit if (t := s.phase_times.get(phase)) is not None])
        if sk:
            skeleton[phase] = sk
    left = name in uo.LEFT_HANDED
    profile = {
        "schema": SCHEMA_VERSION,
        "pro_id": pro_id(name),
        "name": NAME_FIXES.get(name, name),
        "source_handedness": "left" if left else "right",
        "mirrored": left,
        "credit": CREDIT,
        "views": {VIEW: {
            "source": SOURCE,
            "covers": "from the toss release on",
            "serves_fitted": len(fit),
            "serves_held_out": len(held),
            "rules": rules,
            "skeleton": skeleton,
            "movement": build_movement([s.frames for s in fit], mv.RELEASE_STRETCHES, MIN_STRETCH_SERVES),
        }},
    }
    return profile, held


def rows_by_pro(rows: list[dict], keypoints_dir: Path) -> dict[str, list[dict]]:
    """Each pro's rows with a keypoint file, in file-name order. The serves are read per pro, so
    only one pro's frames are in memory at a time."""
    by_pro: dict[str, list[dict]] = defaultdict(list)
    for row in sorted(rows, key=lambda r: r["filename"]):
        if (keypoints_dir / row["filename"]).exists():
            by_pro[row["server"]].append(row)
    return by_pro


def read_pro(rows: list[dict], keypoints_dir: Path, pitches: uo.Pitch) -> tuple[list[Serve], dict[str, int]]:
    serves, skipped = [], {}
    for row in rows:
        result = read_serve(keypoints_dir / row["filename"], row, pitches.of(row.get("match_id", "")))
        if isinstance(result, str):
            skipped[result] = skipped.get(result, 0) + 1
        else:
            serves.append(result)
    return serves, skipped


def grade_held_out(profile: dict, held: list[Serve]) -> dict[str, list[str]]:
    """Each held-out serve's grades against its own pro: {"positions": [...], "movement": [...]}."""
    view = profile["views"][VIEW]
    positions = [grade(s.rules[rid]["value"], entry) for s in held for rid, entry in view["rules"].items()
                 if entry["included"] and rid in s.rules]
    movement = [g for s in held for g in graded_readings(s.frames, view["movement"]).values()]
    return {"positions": positions, "movement": movement}


def _tally(grades: list[str]) -> str:
    return ", ".join(f"{grades.count(g)} {g}" for g in ("match", "close", "off")) if grades else "none"


def court_check(us_open: dict, court: dict) -> list[str]:
    """Alcaraz's dataset movement read against his court-level profile's, trophy pose to contact
    only (the stretch both cover): each graded feature's median curve graded against the court
    profile's median and spread."""
    ours = us_open["views"][VIEW]["movement"]
    theirs = court["views"][VIEW].get("movement")
    if theirs is None:
        return ["The court-level profile holds no movement to check against."]
    grades = {k: g for k, g in median_curves_vs(ours, theirs).items() if k[0] == "trophy_pose_to_contact"}
    lines = [f"- {feature}: {g}" for (_, feature), g in sorted(grades.items())]
    tally = [g for g in grades.values()]
    return [f"Dataset Alcaraz, trophy pose to contact, each graded feature's median curve against the court-level profile: "
            f"{_tally(tally)} of {len(tally)}", *lines]


def run(data: Path, out_dir: Path, pitch: float | None = None, min_serves: int = MIN_PRO_SERVES) -> tuple[str, list[str]]:
    """Build and write every qualifying pro's profile; the report text and the ids written."""
    meta = data / "metadata.parquet"
    rows = [r for r in uo.read_metadata(meta if meta.exists() else data / "metadata.csv")
            if (r.get("quality_label") or 0) >= 3]
    keypoints_dir = data / "keypoints"
    pitches = uo.measure_pitch(rows, keypoints_dir) if pitch is None else uo.Pitch(pitch, {}, 0)
    by_pro = rows_by_pro(rows, keypoints_dir)

    # A file without a dataset `source` in its behind view is court footage's: never overwritten.
    court_files = {}
    for path in out_dir.glob("*.json"):
        profile = json.loads(path.read_text())
        if "source" not in profile["views"].get(VIEW, {}):
            court_files[profile["pro_id"]] = path
    lines = [f"Pitch {pitches.overall:.1f} degrees; grade-3 serves of {len(by_pro)} pros read; a pro needs {min_serves} "
             f"that read cleanly. Positions: {len(AGREED_RULES)} checkpoints. Movement: {', '.join(mv.RELEASE_STRETCHES)}.", ""]
    lines += ["| Pro | Read | Fitted | Held out | Release to trophy serves | Trophy to contact serves | Positions held out | Movement held out |",
              "|---|---|---|---|---|---|---|---|"]
    written: list[str] = []
    short: list[str] = []
    court_lines: list[str] = []
    for name in sorted(by_pro):
        serves, _ = read_pro(by_pro[name], keypoints_dir, pitches)
        if len(serves) < min_serves:
            short.append(f"{name} ({len(serves)})")
            continue
        profile, held = build_profile(name, serves)
        if profile["pro_id"] in court_files:
            court = json.loads(court_files[profile["pro_id"]].read_text())
            court_lines = [f"{name} has a court-level profile and keeps it ({len(serves)} dataset serves).", *court_check(profile, court)]
            continue
        stretches = profile["views"][VIEW]["movement"]["stretches"]
        graded = grade_held_out(profile, held)
        lines.append(f"| {profile['name']} | {len(serves)} | {len(serves) - len(held)} | {len(held)} | "
                     f"{stretches.get('release_to_trophy_pose', {}).get('serves', 0)} | "
                     f"{stretches.get('trophy_pose_to_contact', {}).get('serves', 0)} | "
                     f"{_tally(graded['positions'])} | {_tally(graded['movement'])} |")
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"{profile['pro_id']}.json").write_text(json.dumps(profile, indent=1) + "\n")
        written.append(profile["pro_id"])
    lines += ["", f"Profiles written: {len(written)}.",
              f"Left out for fewer than {min_serves} serves that read cleanly: " + (", ".join(short) or "none") + ".", *court_lines]
    return "\n".join(lines), written


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, required=True, help="Folder with metadata.parquet (or .csv) and keypoints/.")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--pitch", type=float, help="Camera pitch in degrees; estimated from the serves when left out.")
    parser.add_argument("--min-serves", type=int, default=MIN_PRO_SERVES)
    parser.add_argument("--report", type=Path, help="Also write the report here.")
    args = parser.parse_args()
    text, _ = run(args.data, args.out_dir, args.pitch, args.min_serves)
    print(text)
    if args.report:
        args.report.write_text(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
