"""Set Goal targets that ask for a pro's movement (P7i part 6c): one goal per stretch, for example
"Move like Alcaraz, start to trophy pose".

A movement goal is a goal id, `move_like_<stretch>`, scored from the pro comparison's movement
section (`app.engine.movement`) rather than from one rule's reading. A pass is every graded feature
of the stretch inside the pro's match band; a miss names the feature furthest outside it, in plain
words and with the pro's surname, for example "Knees bend later than Alcaraz".
"""

from app.engine.movement import STRETCHES
from app.models import MovementFeature, MovementStretch

GOAL_PREFIX = "move_like_"
# The only view with movement profiles.
GOAL_VIEW = "behind_server"
# The stretch whose end is contact. Its racket drop is not found on a swing without a racket
# (Linear MYS-88), so a shadow swing offers it only with a racket in hand.
RACKET_STRETCH = "trophy_pose_to_contact"
# What the goal's phase is for the response: the still the app draws is the stretch's last event.
END_PHASE = {"start_to_trophy_pose": "trophy_pose", "release_to_trophy_pose": "trophy_pose", "trophy_pose_to_contact": "contact"}


def is_movement_goal(goal_rule_id: str) -> bool:
    return goal_rule_id.startswith(GOAL_PREFIX)


def goal_id(stretch: str) -> str:
    return GOAL_PREFIX + stretch


def stretch_of(goal_rule_id: str) -> str | None:
    """The stretch a movement goal id names, or None when it names no known stretch."""
    stretch = goal_rule_id.removeprefix(GOAL_PREFIX)
    return stretch if is_movement_goal(goal_rule_id) and stretch in STRETCHES else None


def graded_features(stretch: MovementStretch) -> list[MovementFeature]:
    """The features with a grade: the profile leaves a drawn feature's grade None."""
    return [f for f in stretch.features if f.grade is not None]


def passed(stretch: MovementStretch) -> bool:
    """Every graded feature inside the pro's match band, and at least one was read."""
    graded = graded_features(stretch)
    return bool(graded) and all(f.grade == "match" for f in graded)


def _signed_gap(feature: MovementFeature) -> float:
    """Player minus pro: at the curve's worst point for a curve, as given for a single reading."""
    return feature.largest_gap.gap if feature.largest_gap is not None else feature.gap


# feature -> (phrase when the player's reading is higher, phrase when lower), for the stretches
# that load up to trophy pose and for the one that drives up to contact. {pro} is the surname. The
# direction is the sign of player minus pro; what a higher reading means is each feature's own
# (its unit and sign convention are in `app.engine.movement`), so each phrase is worded per feature.
_LOAD = "load"
_DRIVE = "drive"
_PHRASES: dict[tuple[str, str | None], tuple[str, str]] = {
    # A higher knee angle is a straighter knee at the same moment: the bend comes later.
    ("front knee angle", _LOAD): ("Knees bend later than {pro}", "Knees bend earlier than {pro}"),
    ("back knee angle", _LOAD): ("Back knee bends later than {pro}", "Back knee bends earlier than {pro}"),
    ("front knee angle", _DRIVE): ("Legs drive up earlier than {pro}", "Legs drive up later than {pro}"),
    ("back knee angle", _DRIVE): ("Back leg drives up earlier than {pro}", "Back leg drives up later than {pro}"),
    # Feet apart is the gap between the ankles: a smaller gap means the back foot has come in.
    ("feet apart", _LOAD): ("Back foot comes in later than {pro}", "Back foot comes in earlier than {pro}"),
    ("feet apart", _DRIVE): ("Feet further apart than {pro}", "Feet closer together than {pro}"),
    ("trunk side lean", None): ("Trunk leans more to your left than {pro}", "Trunk leans more to your right than {pro}"),
    ("hips over the front foot", None): (
        "Hips sit further right of your front foot than {pro}", "Hips sit further left of your front foot than {pro}"),
    ("toss arm from vertical", None): ("Toss arm leans further from vertical than {pro}", "Toss arm stays more vertical than {pro}"),
    # Shoulder line width is positive square to the camera and shrinks as the shoulders turn.
    ("shoulder coil", None): ("Shoulders turn less than {pro}", "Shoulders turn more than {pro}"),
    ("hip-shoulder separation", None): (
        "Less shoulder turn against your hips than {pro}", "More shoulder turn against your hips than {pro}"),
    ("hitting forearm from vertical", None): (
        "Hitting forearm further from vertical than {pro}", "Hitting forearm more upright than {pro}"),
    ("hitting elbow height", None): ("Hitting elbow higher than {pro}", "Hitting elbow lower than {pro}"),
    ("body lean over the front foot", None): (
        "Body leans more to your left over the front foot than {pro}", "Body leans more to your right over the front foot than {pro}"),
    ("release to trophy pose time", None): (
        "Slower from toss release to trophy pose than {pro}", "Quicker from toss release to trophy pose than {pro}"),
}


def feature_phrase(feature: MovementFeature, stretch: str, pro_name: str) -> str:
    kind = _DRIVE if stretch == RACKET_STRETCH else _LOAD
    phrases = _PHRASES.get((feature.feature, kind)) or _PHRASES.get((feature.feature, None))
    surname = pro_name.split()[-1]
    if phrases is None:
        return f"{feature.feature.capitalize()} differs from {surname}"
    return phrases[0 if _signed_gap(feature) > 0 else 1].format(pro=surname)


def largest_gap_cue(stretch: MovementStretch, pro_name: str) -> str:
    """The cue for a stretch that missed: the graded feature furthest outside the pro's band
    (largest gap over the pro's own spread), in plain words."""
    worst = max(graded_features(stretch), key=lambda f: f.ratio)
    return feature_phrase(worst, stretch.stretch, pro_name)
