#!/usr/bin/env python3
"""
pro_engine_grades.py — P7i part 3: grade each pro's held-out serves through the engine.

pro_profile.py grades the held-out serves at the hand-labeled phase frames. This tool sends the
same serves through `score_segment` with `pro` set, so the phases come from the engine's own
detection, and reports each pro's grades against their own profile and against the other pro's.

Usage:
    python backend/tools/pro_engine_grades.py [--view behind_server]
"""

import argparse
import gzip
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.engine.context import ServeContext
from app.engine.pros import PROFILES
from app.engine.scoring import score_segment
from app.models import Detection
from tools.left_right_check import load_fixture
from tools.pro_profile import DEFAULT_DETECTIONS, DEFAULT_FIXTURES, DEFAULT_LABELS, pro_id


def engine_grades(labels: dict, view: str, fixtures: Path = DEFAULT_FIXTURES,
                  detections_dir: Path = DEFAULT_DETECTIONS) -> dict[str, dict[str, dict[str, dict]]]:
    """{serve_id: {pro_id: {rule_id: checkpoint}}} for every held-out serve of `view`, scored
    against every pro that has a profile for it. A checkpoint is the response's pro_comparison row."""
    out: dict[str, dict] = {}
    for serve in labels["serves"]:
        if serve["view"] != view or not serve.get("held_out"):
            continue
        frames = load_fixture(fixtures / f"{serve['id']}.json.gz")
        with gzip.open(detections_dir / f"{serve['id']}.json.gz", "rt") as f:
            detections = [[Detection.model_validate(d) for d in frame] for frame in json.load(f)]
        out[serve["id"]] = {}
        for pid, profile in PROFILES.items():
            if view not in profile["views"]:
                continue
            scored = score_segment(frames, detections, context=ServeContext(view=view, pro=pid))
            out[serve["id"]][pid] = {c.rule_id: c for c in scored.pro_comparison.checkpoints}
    return out


def report(labels: dict, view: str) -> str:
    by_serve = engine_grades(labels, view)
    owner = {s["id"]: pro_id(s["pro"]) for s in labels["serves"]}
    lines = [f"Held-out serves through the engine, {view} (phases detected by the engine, not hand-labeled)", ""]
    for own in (True, False):
        lines.append("Against their own pro:" if own else "Against the other pro (shows the pros are told apart):")
        totals: dict[str, Counter] = {}
        for sid, per_pro in by_serve.items():
            for pid, checkpoints in per_pro.items():
                if (pid == owner[sid]) != own:
                    continue
                totals.setdefault(owner[sid], Counter()).update(c.grade for c in checkpoints.values())
        for pid, tally in sorted(totals.items()):
            n = sum(tally[g] for g in ("match", "close", "off"))
            lines.append(f"- {pid}: {tally['match']} match, {tally['close']} close, {tally['off']} off of {n} readings")
    lines += ["", "Per serve, own pro (rule: grade):"]
    for sid, per_pro in by_serve.items():
        cps = per_pro[owner[sid]]
        lines.append(f"- {sid}: " + ", ".join(f"{rid.removeprefix(view + '_')}: {c.grade}" for rid, c in cps.items()))
    return "\n".join(lines)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--view", default="behind_server")
    args = p.parse_args()
    print(report(json.loads(DEFAULT_LABELS.read_text()), args.view))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
