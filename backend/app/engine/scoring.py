from app.engine.context import DEFAULT_CONTEXT, ServeContext
from app.models import AnalyzeResponse, Detection, Frame, GoalResult, PhaseDetection, ServePhase
from app.engine.goal_cues import directional_spoken_cue, pro_gap_spoken_cue
from app.engine.phases import detect_phases
from app.engine.pros import PROFILES, compare_to_pro, in_band, validate_pro
from app.engine.rules import RULE_IDS, RULES_BY_ID, compute_rule_value, evaluate_rules, skipped_in_shadow

_GOAL_PASS_MESSAGE = {"court": "Nice serve — goal met!", "shadow": "Nice swing — goal met!"}
_CLEAN_SERVE_SUMMARY = {
    "court": "No major issues detected — good serve!",
    "shadow": "No major issues detected — good swing!",
}


class UnknownGoalRuleId(ValueError):
    """Raised when a request's goal_rule_id doesn't match a rule that is switched on in rules.json."""


def validate_goal_rule_id(goal_rule_id: str, context: ServeContext) -> None:
    """Reject a goal that names no rule, or a rule of another view: it would never fire in this
    view and so read as a pass. Every endpoint that accepts a goal calls this before doing work."""
    if goal_rule_id not in RULE_IDS:
        raise UnknownGoalRuleId(f"unknown goal_rule_id: {goal_rule_id!r}")
    if RULES_BY_ID[goal_rule_id].view != context.view:
        raise UnknownGoalRuleId(f"goal_rule_id {goal_rule_id!r} does not apply to view {context.view!r}")
    if context.shadow and skipped_in_shadow(RULES_BY_ID[goal_rule_id]):
        raise UnknownGoalRuleId(f"goal_rule_id {goal_rule_id!r} needs the ball, so it does not apply to a shadow swing")


def without_ball(detections: list[list[Detection]] | None) -> list[list[Detection]] | None:
    """Every frame's detections minus its ball boxes. A shadow swing has no tossed ball; a box that
    is found is a ball held in the hand or lying in the room, and would place release and contact
    as if it were tossed."""
    if detections is None:
        return None
    return [[d for d in dets if d.label != "ball"] for dets in detections]


def _pro_goal_entry(goal_rule_id: str, context: ServeContext) -> dict | None:
    """The picked pro's profile entry for the goal's rule, or None when no pro is picked or the
    profile leaves the rule out (the goal then scores as it does for Standard)."""
    if context.pro is None:
        return None
    entry = PROFILES[context.pro]["views"][context.view]["rules"].get(goal_rule_id)
    return entry if entry is not None and entry["included"] else None


def _unmeasured_cue(rule_metric: str, noun: str) -> str:
    if rule_metric.startswith("racket"):
        return "Couldn't see your racket at racket drop — keep it in view."
    if rule_metric.startswith("ball"):
        return "Couldn't see the ball — keep it in view."
    return f"Couldn't read that {noun} — keep your whole body in view."


def score_segment(
    frames: list[Frame],
    detections: list[list[Detection]] | None = None,
    goal_rule_id: str | None = None,
    context: ServeContext = DEFAULT_CONTEXT,
) -> AnalyzeResponse:
    """One serve segment's full scoring: phase detection, rule evaluation, and (when
    goal_rule_id is set) the pass/fail goal check. Called by both POST /v1/analyze (one segment
    per request) and the goal session chunk endpoint (one call per newly-confirmed segment) —
    the single scoring code path both share.
    """
    if goal_rule_id is not None:
        validate_goal_rule_id(goal_rule_id, context)
    validate_pro(context)

    if context.shadow:
        detections = without_ball(detections)

    phase_frames = detect_phases(frames, detections, context)
    if context.shadow:
        # Release is still found from the tossing hand inside detect_phases, where it bounds the
        # trophy pose search, but a shadow swing has no ball to release, so it is not reported.
        phase_frames[ServePhase.release] = None

    # Both joins below key on object identity rather than timestamp: detect_phases returns the
    # very Frame objects it was handed, and two frames sharing a timestamp would otherwise
    # collide — the later one silently winning for both, so a phase could be scored against a
    # different frame's ball position.
    frame_indices = {id(frame): i for i, frame in enumerate(frames)}
    id_to_detections = {id(frame): dets for frame, dets in zip(frames, detections or [])}
    phase_detections = {
        phase: id_to_detections.get(id(frame))
        for phase, frame in phase_frames.items()
        if frame is not None
    }
    cues = evaluate_rules(
        phase_frames, phase_detections, view=context.view, swing=context.swing, frames=frames, goal_rule_id=goal_rule_id
    )

    # Where each detected phase landed, in ServePhase declaration order.
    phases = [
        PhaseDetection(phase=phase, frame_index=index, timestamp=frame.timestamp)
        for phase in ServePhase
        if (frame := phase_frames.get(phase)) is not None
        and (index := frame_indices.get(id(frame))) is not None
    ]

    trophy_detected = phase_frames.get(ServePhase.trophy_pose) is not None
    summary = _CLEAN_SERVE_SUMMARY[context.swing] if (not cues and trophy_detected) else None

    goal_result = None
    if goal_rule_id is not None:
        firing = next((c for c in cues if c.rule_id == goal_rule_id), None)
        goal_rule = RULES_BY_ID[goal_rule_id]
        measured = firing is not None or (
            compute_rule_value(goal_rule, phase_frames, phase_detections, frames) is not None
        )
        if not measured:
            spoken_cue = _unmeasured_cue(goal_rule.metric, "swing" if context.shadow else "serve")
        elif firing is None:
            spoken_cue = _GOAL_PASS_MESSAGE[context.swing]
        elif firing.measured_value is not None:
            spoken_cue = directional_spoken_cue(
                goal_rule, firing.measured_value, phase_frames.get(goal_rule.phase)
            )
        else:
            spoken_cue = firing.message
        passed = measured and firing is None
        # A pro with a target for this goal's rule moves the pass line to the pro's match band: the
        # rule's own threshold no longer decides, and a miss names the gap to the pro's median.
        pro_entry = _pro_goal_entry(goal_rule_id, context)
        value = compute_rule_value(goal_rule, phase_frames, phase_detections, frames) if pro_entry else None
        if value is not None:
            passed = in_band(value, pro_entry)
            if passed:
                spoken_cue = _GOAL_PASS_MESSAGE[context.swing]
            else:
                spoken_cue = pro_gap_spoken_cue(
                    goal_rule_id, goal_rule.metric, value, pro_entry["median"], PROFILES[context.pro]["name"]
                )
        goal_result = GoalResult(
            passed=passed,
            measured=measured,
            spoken_cue=spoken_cue,
            phase=goal_rule.phase,
            cue=None if passed else firing,
        )

    pro_comparison = compare_to_pro(phase_frames, phase_detections, context, frames) if context.pro else None
    return AnalyzeResponse(
        cues=cues, summary=summary, phases=phases, goal_result=goal_result, pro_comparison=pro_comparison
    )
