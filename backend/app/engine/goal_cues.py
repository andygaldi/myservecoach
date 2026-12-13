from app.engine.angles import joint_xy
from app.engine.rules import _Rule
from app.models import Frame

# rule_id -> phrase(s), used only when a rule's comparison direction can be determined for the
# failing value. Not every rule maps cleanly to "too low"/"too high" — the phrase is worded per
# rule, not templated generically. A `gte`/`lte` rule only ever misses in one direction (a `gte`
# miss is always low, an `lte` miss is always high), so it gets a single bare phrase; a `range`
# rule can miss on either side and gets a (low_phrase, high_phrase) pair.
#
# trophy_hitting_elbow_shoulder_line is a special case: its "angle" metric is an unsigned vertex
# angle (angles.compute_angle, via math.acos, clamped to [0, 180]), and its range's threshold_max
# is 180 — the metric's own ceiling. A miss is always `value < threshold_min` regardless of
# whether the elbow is actually too high or too low relative to the line, so the generic
# value-vs-threshold direction logic below can't be used for it. See `_trophy_elbow_direction`.
_DIRECTION_PHRASES: dict[str, str | tuple[str, str]] = {
    "release_toss_arm_straight": "Straighten your tossing arm more at release.",
    "trophy_toss_arm_straight": "Straighten your tossing arm more at the trophy pose.",
    "trophy_toss_arm_vertical": "Bring your tossing arm more vertical.",
    "release_toss_hand_eye_height": ("Release the ball a bit higher, closer to eye level.", "Release the ball a bit lower, closer to eye level."),
    "trophy_hitting_elbow_shoulder_line": ("Raise your hitting elbow to line up with your shoulders.", "Lower your hitting elbow to line up with your shoulders."),
    "racket_drop_ball_height": ("Toss the ball a bit higher above your shoulder.", "Toss the ball a bit lower above your shoulder."),
    "racket_drop_ball_front": ("Toss further in front: a toss behind you jams the shoulder.", "Toss less far in front: a toss you reach for loses the whip."),
    "chest_to_the_sky": "Throw your chest up to the sky as you drive up, if your back allows.",
    "behind_server_trophy_hitting_elbow_torso": ("Lift your hitting elbow out from your body, toward a right angle.", "Lower your hitting elbow a little, toward a right angle with your torso."),
    "behind_server_racket_drop_ball_height": ("Toss the ball a bit higher above your shoulder.", "Toss the ball a bit lower above your shoulder."),
    # Seen from behind, image right is the server's right, so a ball past the high bound is too far
    # to the server's right and the cue sends it left. Cues say left and right, never in front.
    "behind_server_racket_drop_ball_left_right": ("Toss the ball a bit more to your right.", "Toss the ball a bit more to your left."),
    "behind_server_racket_drop_racket_depth": "Let your racket drop lower down your back.",
    "behind_server_contact_shoulder_angle": ("Tilt your trunk so the hitting shoulder sits above the other, without shrugging.", "Ease your hitting shoulder down a little at contact."),
    "contact_shoulders_stacked": ("Tilt your trunk so the hitting shoulder sits above the other, without shrugging.", "Lower your hitting shoulder to stack over your non-hitting shoulder."),
}


def _trophy_elbow_direction(frame: Frame | None) -> str | None:
    """Which side of the shoulder line (left_shoulder -> right_shoulder, extended) the hitting
    elbow sits on, via the 2D cross product of that line against the shoulder-to-elbow vector.
    Unlike the rule's own unsigned vertex angle (math.acos, always >= 0), the cross product's
    sign survives — positive means the elbow is above the line (too high), negative means below
    (too low). Returns None when a required joint is missing/low-confidence.
    """
    if frame is None:
        return None
    b = joint_xy(frame, "right_shoulder")
    a = joint_xy(frame, "left_shoulder")
    c = joint_xy(frame, "right_elbow")
    if a is None or b is None or c is None:
        return None
    ba = (a[0] - b[0], a[1] - b[1])
    bc = (c[0] - b[0], c[1] - b[1])
    cross = ba[0] * bc[1] - ba[1] * bc[0]
    return "high" if cross >= 0 else "low"


def directional_spoken_cue(rule: _Rule, value: float, frame: Frame | None = None) -> str:
    """Returns a more specific spoken-cue phrase for a failed rule when one is defined, else
    `rule.message` unchanged. `value` is the metric value that failed `rule`'s comparison —
    direction is derived from which bound it violated (gte: below threshold means "low"; lte:
    above threshold means "high"; range: below min means "low", above max means "high"), reusing
    the calibrated threshold rather than a new one.

    `frame` is only used for trophy_hitting_elbow_shoulder_line, whose direction can't be read
    off `value` (see `_trophy_elbow_direction`) — ignored for every other rule.
    """
    phrases = _DIRECTION_PHRASES.get(rule.id)
    if phrases is None:
        return rule.message
    low, high = phrases if isinstance(phrases, tuple) else (phrases, phrases)

    if rule.id == "trophy_hitting_elbow_shoulder_line":
        direction = _trophy_elbow_direction(frame)
        return rule.message if direction is None else (high if direction == "high" else low)

    if rule.comparison == "gte":
        return low if value < rule.threshold else high  # type: ignore[operator]
    if rule.comparison == "lte":
        return high if value > rule.threshold else low  # type: ignore[operator]
    if rule.comparison == "range":
        if value < rule.threshold_min:  # type: ignore[operator]
            return low
        return high
    raise AssertionError(f"unreachable comparison: {rule.comparison!r}")


# What a pro-relative goal cue calls each reading the pro profiles cover. A reading is named by its
# rule id because the same metric (an angle) is a different part of the body in each rule.
_PRO_GAP_LABELS: dict[str, str] = {
    "release_toss_arm_straight": "Toss arm at release",
    "release_toss_hand_eye_height": "Toss hand at release",
    "trophy_toss_arm_straight": "Toss arm at trophy pose",
    "trophy_toss_arm_vertical": "Toss arm lean at trophy pose",
    "trophy_hitting_elbow_torso": "Elbow",
    "contact_shoulder_angle": "Shoulder angle at contact",
    "contact_left_hip_angle": "Hip angle at contact",
}


def pro_gap_spoken_cue(rule_id: str, metric: str, value: float, target: float, pro_name: str) -> str:
    """The cue for a reading outside the pro's match band: how far, which way, and whose target,
    for example "Elbow 14 degrees lower than Alcaraz". The gap is to the pro's median, the target
    the goal list shows, and the name is the pro's surname."""
    label = _PRO_GAP_LABELS.get(rule_id.removeprefix("behind_server_"), "That reading")
    gap = value - target
    direction = "higher" if gap > 0 else "lower"
    surname = pro_name.split()[-1]
    if metric.startswith("angle"):
        degrees = max(1, round(abs(gap)))
        return f"{label} {degrees} {'degree' if degrees == 1 else 'degrees'} {direction} than {surname}"
    lengths = max(0.1, round(abs(gap), 1))
    return f"{label} {lengths:g} torso lengths {direction} than {surname}"
