"""One-line drills under cues (P7n part 2), read from `backend/drills.json`.

A drill is attached per rule, not per serve: the same drill id and text come back with every cue of
that rule. The chest-to-the-sky drill waits for a chest goal, so `chest_to_the_sky` has none.
"""

import json
from pathlib import Path

DRILLS_FILE = Path(__file__).resolve().parents[2] / "drills.json"

_DOCUMENT = json.loads(DRILLS_FILE.read_text())
DRILL_TEXT: dict[str, str] = _DOCUMENT["drills"]
RULE_DRILL: dict[str, str] = _DOCUMENT["rules"]


def drill_for_rule(rule_id: str) -> tuple[str, str] | None:
    """(drill id, drill text) for a rule, or None when it has no drill."""
    drill_id = RULE_DRILL.get(rule_id)
    return None if drill_id is None else (drill_id, DRILL_TEXT[drill_id])
