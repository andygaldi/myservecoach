#!/usr/bin/env python3
"""
p7g_court_score.py — scores the six P7g on-court clips from their committed keypoint and detection
fixtures (tests/fixtures/p7g_court, p7g_court_detections; no pose model run).

Prints, per clip and serve: the engine's phase times and these readings,
  toss          the behind-server toss left/right rule's reading at racket drop (torso lengths)
  racket_up     MYS-67 candidate: the most confident racket box's centre height above the nose at
                trophy pose, in torso lengths, read at the trophy frame and one frame either side
                (a racket box is often missing at the exact frame)
  chest         MYS-68: the chest_to_the_sky reading (degrees back) from the open side
then the Assessment cues the app would show for the two clips the captain imports at home.

Regenerate the fixtures with tools/left_right_check.py --write-fixtures --write-detections.

Usage:
    python backend/tools/p7g_court_score.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.engine.angles import frame_aspect, torso_length
from app.engine.context import ServeContext
from app.engine.phases import detect_phases, segment_serves, slice_detections_by_segments
from app.engine.rules import RULES_BY_ID, compute_rule_value
from app.engine.scoring import score_segment
from app.models import Detection, Frame, ServePhase
from tools.left_right_check import load_fixture
from tools.phase_score import load_detections

_TESTS = Path(__file__).parent.parent / "tests" / "fixtures"
FIXTURES = _TESTS / "p7g_court"
DETECTIONS = _TESTS / "p7g_court_detections"

CLIPS = (
    "behind_right_flat_4serve",
    "behind_right_tossleft_4serve",
    "behind_right_tossright_4serve",
    "behind_right_racketacross_3serve",
    "open_right_flat_3serve",
    "open_right_chestflat_3serve",
)
# Clips the captain imports into Assessment at home (P7d's check): one normal serve clip per angle.
ASSESSMENT_IMPORTS = ("behind_right_flat_4serve", "open_right_flat_3serve")

TOSS_RULE = "behind_server_racket_drop_ball_left_right"
CHEST_RULE = "chest_to_the_sky"
_NOSE_CONFIDENCE = 0.3


def view_of(stem: str) -> str:
    return "behind_server" if stem.startswith("behind") else "open_side"


def load_clip(stem: str) -> tuple[list[Frame], list[list[Detection]]]:
    return load_fixture(FIXTURES / f"{stem}.json.gz"), load_detections(DETECTIONS / f"{stem}.json.gz")


def racket_height_above_nose(frame: Frame, detections: list[Detection]) -> float | None:
    """MYS-67 candidate. Image y grows upward here, so a racket held up beside the head reads
    positive and one held low across the body reads negative. None with no racket box or nose."""
    rackets = [d for d in detections if d.label == "racket"]
    nose = frame.keypoints.get("nose")
    torso = torso_length(frame)
    if not rackets or nose is None or nose.confidence < _NOSE_CONFIDENCE or not torso:
        return None
    box = max(rackets, key=lambda d: d.confidence).bbox
    return ((box.y_min + box.y_max) / 2 - nose.y) / torso


def racket_up_near_trophy(segment: list[Frame], dets: list[list[Detection]], trophy: Frame | None) -> list[float | None]:
    """The reading at the trophy frame and one frame either side, in time order."""
    if trophy is None:
        return []
    i = segment.index(trophy)
    return [racket_height_above_nose(segment[j], dets[j]) for j in (i - 1, i, i + 1) if 0 <= j < len(segment)]


def serves_of(stem: str):
    """Per serve: (segment frames, detections, engine phases, phase detections)."""
    frames, dets = load_clip(stem)
    ctx = ServeContext(view=view_of(stem))
    segments = segment_serves(frames, context=ctx)
    out = []
    for segment, seg_dets in zip(segments, slice_detections_by_segments(dets, segments)):
        phases = detect_phases(segment, seg_dets, context=ctx)
        phase_dets = {p: seg_dets[segment.index(f)] for p, f in phases.items() if f is not None}
        out.append((segment, seg_dets, phases, phase_dets))
    return out


def rule_reading(rule_id: str, segment, phases, phase_dets) -> float | None:
    return compute_rule_value(RULES_BY_ID[rule_id], phases, phase_dets, segment)


def _fmt(v: float | None) -> str:
    return "none" if v is None else f"{v:+.3f}"


def main() -> int:
    for stem in CLIPS:
        serves = serves_of(stem)
        print(f"{stem} ({view_of(stem)}): {len(serves)} serves counted")
        for n, (segment, dets, phases, phase_dets) in enumerate(serves, 1):
            trophy = phases[ServePhase.trophy_pose]
            when = f"trophy {trophy.timestamp:.2f}s" if trophy else "no trophy"
            if view_of(stem) == "behind_server":
                toss = rule_reading(TOSS_RULE, segment, phases, phase_dets)
                up = ", ".join(_fmt(v) for v in racket_up_near_trophy(segment, dets, trophy))
                print(f"  serve {n} {when}: toss {_fmt(toss)}  racket_up [{up}]")
            else:
                chest = rule_reading(CHEST_RULE, segment, phases, phase_dets)
                print(f"  serve {n} {when}: chest back {_fmt(chest)} degrees")
    print()
    for stem in ASSESSMENT_IMPORTS:
        print(f"Assessment of {stem} as the app sends it:")
        for n, (segment, dets, _, _) in enumerate(serves_of(stem), 1):
            result = score_segment(segment, dets, context=ServeContext(view=view_of(stem)))
            print(f"  serve {n}: {len(result.cues)} cue(s): {[c.rule_id for c in result.cues]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
