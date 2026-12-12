"""The pro layer (P7i part 3): grades a session's checkpoint readings against a pro's profile.

Rule-variant layout, chosen here as the first variant lands (the P10 and P14 notes ask for one):
rules.json holds one copy of each rule per view, and every other axis is a lookup, never a copy of
the rules. Variants resolve in the order view, mode, serve type, then pro. The view and the swing
pick the rules (`rules.active_rules`); a mode (P10, Pro 2D or 3D) or a serve type (P14) would pick a
threshold set the same way; the pro is a layer on top, `pros/<pro_id>.json` keyed by view and rule id, so a profile can leave a
checkpoint out where the pro is inconsistent. A pro never changes which rules run or whether a cue
fires; it adds `pro_comparison` beside them.
"""

import json
from pathlib import Path

from app.engine.context import ServeContext
from app.engine.movement import compare_movement
from app.engine.rules import active_rules, compute_metric_value
from app.models import Detection, Frame, MovementComparison, ProCheckpoint, ProComparison, ServePhase

_PROS_DIR = Path(__file__).parent.parent.parent / "pros"


class UnknownPro(ValueError):
    """Raised when a request's pro_id names no profile, or one with no profile for its view."""


def _load() -> dict[str, dict]:
    # standards/ holds P7k's timing numbers and P7m's fundamentals numbers, not profiles, and has no top-level pro files.
    profiles = [json.loads(p.read_text()) for p in sorted(_PROS_DIR.glob("*.json"))]
    return {p["pro_id"]: p for p in profiles}


PROFILES: dict[str, dict] = _load()


def in_band(value: float, entry: dict) -> bool:
    low, high = entry["match_band"]
    return low <= value <= high


def grade(value: float, entry: dict) -> str:
    """match inside the match band, close inside the close band, else off."""
    if in_band(value, entry):
        return "match"
    low, high = entry["close_band"]
    return "close" if low <= value <= high else "off"


def validate_pro(context: ServeContext) -> None:
    """Reject a pro that has no profile, or none for the session's view. Every endpoint that
    accepts a pro calls this before doing work, as it does for a goal's view."""
    if context.pro is None:
        return
    profile = PROFILES.get(context.pro)
    if profile is None:
        raise UnknownPro(f"unknown pro_id: {context.pro!r}")
    if context.view not in profile["views"]:
        raise UnknownPro(f"pro_id {context.pro!r} has no profile for view {context.view!r}")


def compare_to_pro(
    phase_frames: dict[ServePhase, Frame | None],
    phase_detections: dict[ServePhase, list[Detection] | None],
    context: ServeContext,
    frames: list[Frame] | None = None,
) -> ProComparison:
    """Every included checkpoint of the pro's profile that this swing can read, passing ones too,
    and, when the whole segment's `frames` are given and the profile holds the view's movement,
    how the serve moves between the body-placed events (`app.engine.movement`).

    Walks `active_rules` so a shadow swing keeps skipping the checkpoints that read the ball or
    release; a checkpoint whose phase or joints were not seen is left out rather than guessed.
    """
    profile = PROFILES[context.pro]
    entries = profile["views"][context.view]["rules"]
    checkpoints = []
    for rule in active_rules(context.view, context.swing):
        entry = entries.get(rule.id)
        frame = phase_frames.get(rule.phase)
        if entry is None or not entry["included"] or frame is None:
            continue
        value = compute_metric_value(frame, rule.metric, rule.joints, phase_detections.get(rule.phase))
        if value is None:
            continue
        low, high = entry["match_band"]
        checkpoints.append(ProCheckpoint(
            rule_id=rule.id,
            phase=rule.phase,
            metric=rule.metric,
            measured_value=value,
            target=entry["median"],
            match_band=entry["match_band"],
            close_band=entry["close_band"],
            grade=grade(value, entry),
            gap=value - entry["median"],
            direction="below" if value < low else "above" if value > high else "within",
        ))
    movement = None
    pro_movement = profile["views"][context.view].get("movement")
    if frames is not None and pro_movement is not None:
        movement = MovementComparison.model_validate(compare_movement(frames, pro_movement, context.hitting, context.toss))
    return ProComparison(pro_id=profile["pro_id"], name=profile["name"], checkpoints=checkpoints, movement=movement)
